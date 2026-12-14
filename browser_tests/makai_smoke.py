"""Real Chromium acceptance checks for MAKAI's local website.

Catalog, navigation, modal behavior, offline replies, and urgent-state behavior
use the actual HTTP server. Explicitly named synthetic browser fixtures exercise
source rendering, network retry, and stale-response isolation only. This suite
does not evaluate a live language model or a real web-search provider.

Requires Playwright, Chromium, and the source-credited local photograph cache.
Set MAKAI_CHROMIUM_PATH to use an externally supplied compatible browser binary.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from threading import Thread

from playwright.sync_api import Browser, Page, expect, sync_playwright

from mechiq.makai_photos import CATALOG
from mechiq.makai_web import MakaiServer

WELCOME = "Hi, I’m MECH AI. Ask me anything about cars."
SOURCE_ID = "src_12abcd34ef56"
SOURCE_URL = "https://www.nhtsa.gov/vehicle-safety/tires"
SYNTHETIC_SOURCE_QUESTION = "Synthetic browser source-rendering example"
SYNTHETIC_RETRY_QUESTION = "Synthetic browser retry example"
SYNTHETIC_PENDING_QUESTION = "Synthetic browser delayed response"
SYNTHETIC_LATE_REPLY = "SYNTHETIC LATE REPLY MUST NEVER ENTER THE TRANSCRIPT"


def decoded_images(page: Page, selector: str, *, allow_hidden: bool = False) -> None:
    """Use native decode promises, not a main-world string-evaluation poller.

    Playwright's wait_for_function can evaluate its expression inside a page
    timer, where MAKAI's strict script-src policy correctly rejects unsafe-eval.
    Native image promises preserve the same readiness assertions under that CSP.
    """
    status = page.locator(selector).evaluate_all("""async (images, allowHidden) => {
        images.forEach(image => image.loading = 'eager');
        let timer;
        const decoded = Promise.all(images.map(async image => {
            if (allowHidden && image.hidden) return;
            try { await image.decode(); } catch {}
        }));
        await Promise.race([
            decoded,
            new Promise(resolve => {timer = setTimeout(resolve, 10000);})
        ]);
        clearTimeout(timer);
        return images.map(image => ({
            src: image.currentSrc || image.src,
            ready: image.complete && ((allowHidden && image.hidden) || image.naturalWidth > 0)
        }));
    }""", allow_hidden)
    assert all(image["ready"] for image in status), status


def screenshot(page: Page, output: Path, name: str, *, full_page: bool = False) -> None:
    if full_page:
        decoded_images(page, "img", allow_hidden=True)
    page.screenshot(path=str(output / (name + ".png")), full_page=full_page)


def watch_errors(page: Page, errors: list[str], label: str) -> None:
    page.on("pageerror", lambda error: errors.append(label + ": " + str(error)))

    def unexpected_dialog(dialog):
        errors.append(label + ": unexpected browser dialog: " + dialog.message)
        dialog.dismiss()

    page.on("dialog", unexpected_dialog)


def no_horizontal_overflow(page: Page) -> None:
    assert page.evaluate("() => document.documentElement.scrollWidth <= innerWidth + 1")


def single_launcher(page: Page) -> None:
    expect(page.locator("#launcher")).to_have_count(1)
    expect(page.locator("#launcher")).to_contain_text("Ask MECH AI")
    assert page.evaluate("() => [...document.querySelectorAll('button')].filter(b => b.textContent.includes('Ask MECH AI')).length") == 1
    expect(page.locator("a[href='/diagnostics'], .nav-ai, #expand")).to_have_count(0)


def open_chat(page: Page) -> None:
    page.locator("#launcher").click()
    expect(page.locator("#chat")).to_have_attribute("data-state", "open")
    assert page.locator("#chat").evaluate("e => e.matches(':modal')")
    expect(page.locator("#assistant-mode")).not_to_have_text("Connecting…")
    expect(page.locator("#message")).to_be_editable()


def close_chat(page: Page, *, escape: bool = False) -> None:
    if escape:
        page.keyboard.press("Escape")
    else:
        page.locator("#close-chat").click()
    expect(page.locator("#chat")).to_be_hidden()
    expect(page.locator("#chat")).to_have_attribute("data-state", "closed")
    expect(page.locator("#launcher")).to_have_attribute("aria-expanded", "false")
    assert not page.evaluate("() => document.body.classList.contains('chat-open')")


def send_message(page: Page, text: str, expected: str | None = None) -> None:
    page.locator("#message").fill(text)
    expect(page.locator("#send-message")).to_be_enabled()
    page.locator("#send-message").click()
    expect(page.locator("#stop-response")).to_be_hidden()
    expect(page.locator("#history .pending")).to_have_count(0)
    if expected is not None:
        expect(page.locator("#history")).to_contain_text(expected)
    expect(page.locator("#chat-error")).to_be_hidden()


def fresh_conversation(page: Page) -> None:
    new_chat = page.get_by_role("button", name="Start a new conversation", exact=True)
    expect(new_chat).to_be_enabled()
    with page.expect_response(lambda response: response.url.endswith("/api/session") and
                              response.request.method == "POST") as created:
        new_chat.click()
    assert created.value.ok, "Starting a new conversation must succeed on the server."
    expect(page.locator("#chat-welcome")).to_have_text(WELCOME)
    expect(page.locator("#history .bubble")).to_have_count(0)
    expect(page.locator("#message")).to_have_value("")


def assert_modal_geometry(page: Page, *, centered: bool = False) -> None:
    result = page.evaluate("""() => {
        const modal = document.querySelector('#chat');
        const message = document.querySelector('#message');
        const send = document.querySelector('#send-message');
        const r = modal.getBoundingClientRect();
        const m = message.getBoundingClientRect();
        const s = send.getBoundingClientRect();
        const style = getComputedStyle(modal);
        const background = style.backgroundColor.match(/[\\d.]+/g).map(Number);
        const backdrop = getComputedStyle(modal, '::backdrop');
        const viewport = window.visualViewport;
        return {
            viewportWidth: innerWidth, viewportHeight: viewport?.height || innerHeight,
            viewportTop: viewport?.offsetTop || 0,
            x: r.x, y: r.y, width: r.width, height: r.height,
            bottom: r.bottom, right: r.right,
            messageBottom: m.bottom, messageHeight: m.height,
            sendBottom: s.bottom, sendWidth: s.width, sendHeight: s.height,
            alpha: background.length === 4 ? background[3] : 1,
            opacity: Number(style.opacity),
            blurred: (backdrop.backdropFilter || '').includes('blur(') ||
                (backdrop.webkitBackdropFilter || '').includes('blur('),
            supportsBlur: CSS.supports('backdrop-filter', 'blur(1px)'),
            overflow: modal.scrollWidth > modal.clientWidth + 1,
            feedHeight: document.querySelector('#chat-feed').clientHeight
        };
    }""")
    assert result["alpha"] == 1 and result["opacity"] == 1, result
    assert not result["overflow"], result
    assert result["x"] >= -1 and result["right"] <= result["viewportWidth"] + 1, result
    assert result["y"] >= result["viewportTop"] - 1, result
    assert result["bottom"] <= result["viewportTop"] + result["viewportHeight"] + 1, result
    assert result["messageBottom"] <= result["bottom"] and result["messageHeight"] >= 44, result
    assert result["sendBottom"] <= result["bottom"], result
    assert result["sendWidth"] >= 44 and result["sendHeight"] >= 44, result
    assert result["feedHeight"] > 0, result
    if result["supportsBlur"]:
        assert result["blurred"], result
    if centered:
        assert abs(result["x"] + result["width"] / 2 - result["viewportWidth"] / 2) <= 2, result
        assert abs(result["y"] + result["height"] / 2 -
                   (result["viewportTop"] + result["viewportHeight"] / 2)) <= 2, result


def verify_photographs(page: Page) -> None:
    """Decode real installed public photos, never substitute synthetic imagery."""
    photo_status = page.evaluate("""async () => {
        const catalog = await (await fetch('/catalog.json')).json();
        return Promise.all(catalog.photos.map(async photo => {
            const image = new Image();
            image.src = '/photos/' + photo.id + '.jpg';
            try { await image.decode(); return [photo.id, image.naturalWidth > 0]; }
            catch { return [photo.id, false]; }
        }));
    }""")
    assert len(photo_status) == len(CATALOG["photos"])
    assert all(ok for _, ok in photo_status), photo_status
    expect(page.locator("#hero-banner img")).to_be_visible()
    decoded_images(page, "#hero-banner img")


def catalog_checks(page: Page, base: str, output: Path) -> None:
    page.goto(base + "/?utm_source=chatgpt.com")
    expect(page.locator("h1")).to_contain_text("BUILT FOR THE DRIVE.")
    single_launcher(page)
    assert page.evaluate("() => getComputedStyle(document.body).backgroundColor") == "rgb(0, 0, 0)"
    verify_photographs(page)
    screenshot(page, output, "desktop-home", full_page=True)

    page.locator("#primary-nav").get_by_role("link", name="Shop Parts", exact=True).click()
    expect(page).to_have_url(base + "/parts")
    expect(page.locator(".part")).to_have_count(len(CATALOG["products"]))
    decoded_images(page, "#catalog img")
    screenshot(page, output, "desktop-parts", full_page=True)
    page.locator("#search").fill("turbo")
    expect(page.locator(".part")).to_have_count(1)
    page.get_by_role("link", name="Explore component", exact=False).click()
    expect(page).to_have_url(base + "/parts/turbo")
    expect(page.locator("h1")).to_have_text("Turbocharger")
    single_launcher(page)
    page.get_by_role("button", name="Favorite Turbocharger", exact=True).click()
    page.get_by_role("button", name="Compare Turbocharger", exact=True).click()
    screenshot(page, output, "desktop-component", full_page=True)

    page.get_by_role("link", name="Favorites", exact=True).click()
    expect(page.locator(".part")).to_have_count(1)
    page.locator("#primary-nav").get_by_role("link", name="Compare (1)", exact=True).click()
    expect(page.locator(".compare-table")).to_contain_text("Turbocharger")
    screenshot(page, output, "desktop-compare", full_page=True)

    page.locator("#primary-nav").get_by_role("link", name="Shop Parts", exact=True).click()
    page.locator(".filter-links").get_by_role("link", name="Brakes", exact=True).click()
    expect(page).to_have_url(base + "/parts/category/brakes")
    expect(page.locator(".part")).to_have_count(2)
    page.reload()
    expect(page.locator(".part")).to_have_count(2)
    expect(page.locator("#favorite-count")).to_have_text("1")
    expect(page.locator("#compare-count")).to_have_text("(1)")
    screenshot(page, output, "desktop-category", full_page=True)
    page.locator("#global-query").fill("alternator")
    page.get_by_role("button", name="Search", exact=True).click()
    expect(page.locator(".part")).to_have_count(1)
    expect(page.locator("h1")).to_have_text("Search results")
    screenshot(page, output, "desktop-search", full_page=True)
    page.go_back()
    expect(page.locator(".part")).to_have_count(2)
    page.locator("#primary-nav").get_by_role("link", name="Performance", exact=True).click()
    expect(page.locator("h1")).to_contain_text("PRECISION BEFORE")
    screenshot(page, output, "desktop-performance", full_page=True)
    page.locator("#primary-nav").get_by_role("link", name="My Garage", exact=True).click()
    expect(page.locator("#garage-form")).to_be_visible()
    page.locator("#garage-form input[name=make]").fill("Example")
    page.locator("#garage-form input[name=model]").fill("Synthetic")
    page.locator("#garage-form input[name=model_year]").fill("1996")
    page.get_by_role("button", name="Save vehicle", exact=True).click()
    expect(page.locator("#garage-status")).to_contain_text("Vehicle saved")
    expect(page.locator("#vehicle-label")).to_have_text("Example Synthetic 1996")
    expect(page.locator("#chat")).to_be_hidden()
    single_launcher(page)
    screenshot(page, output, "desktop-garage", full_page=True)


def modal_checks(page: Page, base: str, output: Path) -> None:
    page.evaluate("() => window.scrollTo({top: 350, behavior: 'instant'})")
    original_scroll = page.evaluate("() => scrollY")
    original_url = page.url
    open_chat(page)
    expect(page).to_have_url(original_url)
    expect(page.locator("#chat-welcome")).to_have_text(WELCOME)
    expect(page.locator("#message")).to_be_focused()
    for selector in ("#question", "#answer-form", "#proposals", "#hazard-form",
                     "#guided-check", "#chat-options"):
        expect(page.locator(selector)).to_be_hidden()
    assert_modal_geometry(page, centered=True)
    assert page.evaluate("""() => {
        document.querySelector('#global-query').focus();
        return document.querySelector('#chat').contains(document.activeElement);
    }"""), "A background control must remain inert."
    for _ in range(12):
        page.keyboard.press("Tab")
        assert page.evaluate("() => document.querySelector('#chat').contains(document.activeElement)")
    page.locator("#message").focus()
    page.keyboard.press("Shift+Tab")
    assert page.evaluate("() => document.querySelector('#chat').contains(document.activeElement)")
    screenshot(page, output, "desktop-chat")
    page.locator("#safety-toggle").click()
    expect(page.locator("#hazard-form")).to_be_visible()
    page.locator("#safety-toggle").click()
    expect(page.locator("#hazard-form")).to_be_hidden()

    page.locator("#message").fill("Unsent automotive question")
    close_chat(page, escape=True)
    expect(page.locator("#launcher")).to_be_focused()
    assert abs(page.evaluate("() => scrollY") - original_scroll) <= 1
    open_chat(page)
    expect(page.locator("#message")).to_have_value("Unsent automotive question")
    # Inspect the immediate event result to prove exit is not an instant close.
    exit_state = page.evaluate("""() => {
        document.querySelector('#close-chat').click();
        const chat = document.querySelector('#chat');
        return {open: chat.open, state: chat.dataset.state};
    }""")
    assert exit_state == {"open": True, "state": "closing"}, exit_state
    expect(page.locator("#chat")).to_be_hidden()

    # Queued clicks deliberately interrupt both animation directions.
    page.evaluate("""() => {
        document.querySelector('#launcher').click();
        document.querySelector('#close-chat').click();
        document.querySelector('#launcher').click();
    }""")
    expect(page.locator("#chat")).to_have_attribute("data-state", "open")
    page.evaluate("""async () => {
        // Outlive the old exit's maximum duration; a stale callback must not close the new modal.
        await new Promise(resolve => setTimeout(resolve, 470));
    }""")
    assert page.locator("#chat").evaluate("e => e.open && e.matches(':modal')")
    assert page.evaluate("() => document.body.classList.contains('chat-open')")
    expect(page.locator("#message")).to_have_value("Unsent automotive question")
    page.mouse.click(3, 3)
    expect(page.locator("#chat")).to_be_hidden()
    expect(page.locator("#launcher")).to_be_focused()

    open_chat(page)
    page.locator("#message").fill("Line one")
    page.locator("#message").press("Shift+Enter")
    expect(page.locator("#message")).to_have_value("Line one\n")
    expect(page.locator("#history .bubble")).to_have_count(0)
    page.locator("#message").fill("Composition draft")
    page.locator("#message").dispatch_event("keydown", {"key": "Enter", "code": "Enter", "isComposing": True})
    expect(page.locator("#message")).to_have_value("Composition draft")
    expect(page.locator("#history .bubble")).to_have_count(0)

    send_message(page, "What is a turbocharger?", "exhaust energy")
    expect(page.locator("#question")).to_be_hidden()
    page.locator("#message").fill("Keep this draft across pages")
    close_chat(page)
    page.locator("#primary-nav").get_by_role("link", name="Shop Parts", exact=True).click()
    open_chat(page)
    expect(page.locator("#message")).to_have_value("Keep this draft across pages")
    expect(page.locator("#history")).to_contain_text("exhaust energy")
    page.go_back()
    expect(page).to_have_url(base + "/garage")
    expect(page.locator("#chat")).to_be_visible()
    expect(page.locator("#message")).to_have_value("Keep this draft across pages")
    expect(page.locator("#history")).to_contain_text("exhaust energy")

    send_message(page, "My car won't start", "optional guided check")
    expect(page.locator("#question")).to_be_hidden()
    expect(page.locator("#guided-check")).to_be_hidden()
    screenshot(page, output, "desktop-chat-offline-conversation")


def guided_check_and_urgency(page: Page, output: Path) -> None:
    page.locator("#chat-options > summary").click()
    page.get_by_role("button", name="Start guided check", exact=True).click()
    expect(page.locator("#question")).to_have_attribute("data-question-id", "parked")

    def choose(key: str, value: str) -> None:
        expect(page.locator("#question")).to_have_attribute("data-question-id", key)
        page.locator("#choices").get_by_role("button", name=value, exact=True).click()

    def answer(key: str, value: str, draft: str | None = None) -> None:
        expect(page.locator("#question")).to_have_attribute("data-question-id", key)
        if draft is not None:
            expect(page.locator("#answer")).to_have_value(draft)
        page.locator("#answer").fill(value)
        page.get_by_role("button", name="Confirm answer", exact=True).click()

    page.locator("#message").fill("yes")
    page.locator("#message").press("Enter")
    for key in ("fire_or_smoke", "braking_loss", "steering_loss",
                "critical_oil_pressure", "overheating_warning"):
        choose(key, "absent")
    answer("make", "Example", "Example")
    answer("model", "Synthetic", "Synthetic")
    answer("model_year", "1996", "1996")
    answer("market", "unknown")
    choose("powertrain", "gasoline")
    answer("engine", "unknown")
    choose("transmission", "automatic")
    answer("mileage", "unknown")
    answer("description", "Synthetic starting problem <img src=x onerror=alert(1)>")
    choose("category", "starting")
    choose("cranking", "slow crank")
    choose("start_sound", "rapid clicking")
    choose("warning", "no")
    expect(page.locator("#question")).to_contain_text("not confirmed faults")
    expect(page.locator("#areas")).to_contain_text("starting circuit")
    expect(page.locator("#context")).to_contain_text("Synthetic")
    expect(page.locator("#history")).to_contain_text("<img src=x onerror=alert(1)>")
    expect(page.locator("#history img")).to_have_count(0)
    screenshot(page, output, "desktop-guided-check")
    page.get_by_role("button", name="Hide guided check", exact=True).click()
    expect(page.locator("#guided-check")).to_be_hidden()
    expect(page.locator("#message")).to_be_editable()
    page.locator("#chat-options > summary").click()

    send_message(page, "My brakes don't work", "Do not continue")
    expect(page.locator("#chat-urgent")).to_be_visible()
    expect(page.locator("#message")).to_be_editable()
    page.locator("#message").fill("What should I tell roadside assistance?")
    expect(page.locator("#send-message")).to_be_enabled()
    page.locator("#send-message").click()
    expect(page.locator("#history")).to_contain_text("Tell roadside assistance")
    expect(page.locator("#stop-response")).to_be_hidden()
    screenshot(page, output, "desktop-chat-urgent")
    close_chat(page)
    expect(page.locator("#urgent-banner")).to_be_visible()
    open_chat(page)
    expect(page.locator("#chat-urgent")).to_be_visible()
    fresh_conversation(page)
    expect(page.locator("#chat-urgent")).to_be_visible()
    expect(page.locator("#message")).to_be_editable()
    send_message(page, "What should I tell a tow service?", "Tell roadside assistance")


def actual_snapshot(server: MakaiServer, payload: dict) -> dict:
    return server.store.action({
        "session": payload["session"], "revision": payload["revision"],
        "kind": "read", "question_id": "", "value": "",
    })


def synthetic_response(server: MakaiServer, payload: dict, reply: str) -> dict:
    return {
        "state": actual_snapshot(server, payload),
        "intent": "education", "reply": reply, "mode": "synthetic_browser_fixture",
        "facts": [], "source": None, "sources": [], "citations": [], "notices": [],
        "request_id": payload["request_id"],
    }


def synthetic_source_and_retry_checks(page: Page, server: MakaiServer, output: Path) -> None:
    """Transport fixtures test rendering/error recovery, never actual AI quality."""
    received = []

    def source_fixture(route):
        payload = route.request.post_data_json
        received.append(payload)
        response = synthetic_response(
            server, payload,
            "Synthetic browser source example. Literal HTML: "
            "<img src=x onerror=alert(1)> and <script>alert(1)</script>.\n\n"
            "A supplied source supports this example [" + SOURCE_ID + "]."
        )
        response["sources"] = [
            {"id": SOURCE_ID, "title": "Synthetic source label — NHTSA tire safety",
             "url": SOURCE_URL, "kind": "snippet", "retrieved_at": "2026-12-14T12:00:00Z"},
            {"id": "src_unsafe_ignored", "title": "Unsafe synthetic URL",
             "url": "javascript:alert(1)", "kind": "snippet", "retrieved_at": ""},
        ]
        response["citations"] = [SOURCE_ID, "src_unsafe_ignored"]
        response["notices"] = ["Synthetic browser fixture; no live web search was performed."]
        route.fulfill(status=200, content_type="application/json", body=json.dumps(response))

    page.route("**/api/chat", source_fixture)
    try:
        send_message(page, SYNTHETIC_SOURCE_QUESTION, "Synthetic browser source example")
        assert len(received) == 1
        expect(page.locator("#history img, #history script")).to_have_count(0)
        expect(page.locator("#history")).to_contain_text("<img src=x onerror=alert(1)>")
        expect(page.locator("#history .citation")).to_have_count(1)
        expect(page.locator("#history .citation")).to_have_text("[1]")
        expect(page.locator("#history .citation")).to_have_attribute("href", SOURCE_URL)
        expect(page.locator("#history .citation")).to_have_attribute("target", "_blank")
        expect(page.locator("#history .citation")).to_have_attribute("rel", "noopener noreferrer")
        expect(page.locator("#history a[href^='javascript:']")).to_have_count(0)
        expect(page.locator("#history")).not_to_contain_text("[" + SOURCE_ID + "]")
        page.locator(".message-sources summary").last.click()
        expect(page.locator(".source-list li")).to_have_count(1)
        expect(page.locator(".source-meta")).to_contain_text("Search snippet")
        screenshot(page, output, "desktop-chat-synthetic-sources")
    finally:
        page.unroute("**/api/chat", source_fixture)

    attempts = []

    def retry_fixture(route):
        payload = route.request.post_data_json
        attempts.append(payload)
        if len(attempts) == 1:
            route.fulfill(status=503, content_type="application/json",
                          body=json.dumps({"error": "Synthetic temporary transport failure."}))
        else:
            route.fulfill(status=200, content_type="application/json", body=json.dumps(
                synthetic_response(server, payload, "Synthetic browser retry succeeded.")))

    page.route("**/api/chat", retry_fixture)
    try:
        page.locator("#message").fill(SYNTHETIC_RETRY_QUESTION)
        page.locator("#send-message").click()
        expect(page.locator("#chat-error")).to_contain_text("Synthetic temporary transport failure")
        expect(page.locator("#message")).to_have_value(SYNTHETIC_RETRY_QUESTION)
        expect(page.locator("#retry-message")).to_be_enabled()
        screenshot(page, output, "desktop-chat-synthetic-error")
        page.locator("#retry-message").click()
        expect(page.locator("#history")).to_contain_text("Synthetic browser retry succeeded.")
        expect(page.locator("#chat-error")).to_be_hidden()
        expect(page.locator(".bubble.user").filter(has_text=SYNTHETIC_RETRY_QUESTION)).to_have_count(1)
        assert len(attempts) == 2
        assert attempts[0]["request_id"] == attempts[1]["request_id"], "A network retry must preserve its idempotency key."
    finally:
        page.unroute("**/api/chat", retry_fixture)


def install_synthetic_pending_fetch(page: Page) -> None:
    """Ignore AbortSignal deliberately to exercise the frontend's stale guards."""
    page.evaluate("""({question, lateReply}) => {
        const originalFetch = window.fetch.bind(window);
        const fixture = {originalFetch, release: null, ready: false, aborted: false, delivered: false};
        window.__makaiSyntheticPending = fixture;
        delete document.documentElement.dataset.makaiSyntheticReady;
        window.fetch = (url, options = {}) => {
            const payload = typeof options.body === 'string' ? JSON.parse(options.body) : null;
            if (String(url) !== '/api/chat' || payload?.text !== question) {
                return originalFetch(url, options);
            }
            fixture.payload = payload;
            options.signal?.addEventListener('abort', () => {fixture.aborted = true;}, {once: true});
            const snapshot = originalFetch('/api/action', {
                method: 'POST', headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({
                    session: payload.session, revision: payload.revision,
                    kind: 'read', question_id: '', value: ''
                })
            }).then(response => response.json());
            return new Promise(resolve => {
                snapshot.then(state => {
                    fixture.ready = true;
                    fixture.release = () => {
                        fixture.delivered = true;
                        resolve(new Response(JSON.stringify({
                            state, request_id: payload.request_id,
                            intent: 'education', reply: lateReply,
                            mode: 'synthetic_browser_fixture', facts: [],
                            source: null, sources: [], citations: [], notices: []
                        }), {status: 200, headers: {'Content-Type': 'application/json'}}));
                    };
                    document.documentElement.dataset.makaiSyntheticReady = 'true';
                });
            });
        };
    }""", {"question": SYNTHETIC_PENDING_QUESTION, "lateReply": SYNTHETIC_LATE_REPLY})


def release_synthetic_pending_fetch(page: Page) -> None:
    page.evaluate("""async () => {
        const fixture = window.__makaiSyntheticPending;
        fixture.release();
        // Allow JSON parsing, request continuation, and finalizers to settle.
        await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
        window.fetch = fixture.originalFetch;
        delete document.documentElement.dataset.makaiSyntheticReady;
    }""")


def synthetic_cancellation_checks(page: Page, output: Path) -> None:
    fresh_conversation(page)
    install_synthetic_pending_fetch(page)
    page.locator("#message").fill(SYNTHETIC_PENDING_QUESTION)
    page.locator("#send-message").click()
    expect(page.locator("html")).to_have_attribute("data-makai-synthetic-ready", "true")
    expect(page.locator("#stop-response")).to_be_visible()
    expect(page.locator("#message")).to_be_editable()
    screenshot(page, output, "desktop-chat-synthetic-pending")
    page.locator("#stop-response").click()
    expect(page.locator("#stop-response")).to_be_hidden()
    expect(page.locator("#message")).to_have_value(SYNTHETIC_PENDING_QUESTION)
    expect(page.locator("#send-message")).to_be_enabled()
    assert page.evaluate("() => window.__makaiSyntheticPending.aborted")
    release_synthetic_pending_fetch(page)
    expect(page.locator("#history")).not_to_contain_text(SYNTHETIC_LATE_REPLY)
    expect(page.locator("#history .pending")).to_have_count(0)

    fresh_conversation(page)
    install_synthetic_pending_fetch(page)
    page.locator("#message").fill(SYNTHETIC_PENDING_QUESTION)
    page.locator("#send-message").click()
    expect(page.locator("html")).to_have_attribute("data-makai-synthetic-ready", "true")
    expect(page.locator("#stop-response")).to_be_visible()
    fresh_conversation(page)
    assert page.evaluate("() => window.__makaiSyntheticPending.aborted")
    release_synthetic_pending_fetch(page)
    expect(page.locator("#chat-welcome")).to_have_text(WELCOME)
    expect(page.locator("#history")).not_to_contain_text(SYNTHETIC_LATE_REPLY)
    expect(page.locator("#history")).not_to_contain_text(SYNTHETIC_PENDING_QUESTION)
    expect(page.locator("#history .pending")).to_have_count(0)
    send_message(page, "hello", "Hello!")


def responsive_checks(browser: Browser, base: str, output: Path, errors: list[str]) -> None:
    for width, height, label, mobile in (
        (768, 1024, "tablet", False),
        (390, 844, "mobile", True),
        (320, 720, "mobile-narrow", True),
    ):
        page = browser.new_page(viewport={"width": width, "height": height},
                                is_mobile=mobile, has_touch=mobile, device_scale_factor=1)
        watch_errors(page, errors, label)
        try:
            page.goto(base + "/")
            expect(page.locator("h1")).to_contain_text("BUILT FOR THE DRIVE.")
            single_launcher(page)
            no_horizontal_overflow(page)
            screenshot(page, output, label + "-home", full_page=True)
            if page.locator("#mobile-menu").is_visible():
                page.locator("#mobile-menu").click()
                expect(page.locator("#primary-nav")).to_be_visible()
            page.locator("#primary-nav").get_by_role("link", name="Shop Parts", exact=True).click()
            expect(page.locator(".part")).to_have_count(len(CATALOG["products"]))
            no_horizontal_overflow(page)
            screenshot(page, output, label + "-parts", full_page=True)
            page.locator("#search").fill("turbo")
            page.get_by_role("link", name="Explore component", exact=False).click()
            expect(page.locator("h1")).to_have_text("Turbocharger")
            no_horizontal_overflow(page)
            screenshot(page, output, label + "-component", full_page=True)
            page.get_by_role("button", name="Compare Turbocharger", exact=True).click()
            if page.locator("#mobile-menu").is_visible():
                page.locator("#mobile-menu").click()
            page.locator("#primary-nav").get_by_role("link", name="Compare (1)", exact=True).click()
            expect(page.locator(".compare-table")).to_contain_text("Turbocharger")
            no_horizontal_overflow(page)
            screenshot(page, output, label + "-compare", full_page=True)
            if page.locator("#mobile-menu").is_visible():
                page.locator("#mobile-menu").click()
            page.locator("#primary-nav").get_by_role("link", name="My Garage", exact=True).click()
            expect(page.locator("#garage-form")).to_be_visible()
            no_horizontal_overflow(page)
            screenshot(page, output, label + "-garage", full_page=True)
            open_chat(page)
            expect(page.locator("#chat-welcome")).to_have_text(WELCOME)
            expect(page.locator("#question")).to_be_hidden()
            expect(page.locator("#hazard-form")).to_be_hidden()
            assert_modal_geometry(page, centered=not mobile)
            screenshot(page, output, label + "-chat")
            send_message(page, "What is a turbocharger?", "exhaust energy")
            expect(page.locator("#question")).to_be_hidden()
            send_message(page, "مرحبا", "أهلاً")
            assert page.locator(".bubble.assistant").last.evaluate("e => getComputedStyle(e).direction") == "rtl"
            assert_modal_geometry(page)
            screenshot(page, output, label + "-chat-conversation")
            if mobile:
                # A keyboard-sized viewport tests layout constraints, not a claim
                # that Playwright opened a physical mobile operating-system keyboard.
                page.set_viewport_size({"width": width, "height": 460})
                page.locator("#message").fill("Draft while the keyboard occupies the screen")
                assert_modal_geometry(page)
                screenshot(page, output, label + "-chat-keyboard-sized")
                close_chat(page)
                open_chat(page)
                expect(page.locator("#message")).to_have_value("Draft while the keyboard occupies the screen")
                assert_modal_geometry(page)
            close_chat(page)
        finally:
            page.close()

    reduced = browser.new_page(viewport={"width": 1280, "height": 900}, reduced_motion="reduce")
    watch_errors(reduced, errors, "reduced-motion")
    try:
        reduced.goto(base + "/diagnostics")
        expect(reduced).to_have_url(base + "/")
        expect(reduced.locator("#chat")).to_have_attribute("data-state", "open")
        expect(reduced.locator("#chat-welcome")).to_have_text(WELCOME)
        single_launcher(reduced)
        assert reduced.locator("#chat").evaluate("e => getComputedStyle(e).animationName") == "none"
        assert_modal_geometry(reduced, centered=True)
        screenshot(reduced, output, "desktop-chat-reduced-motion")
        close_chat(reduced, escape=True)
        open_chat(reduced)
        close_chat(reduced)
    finally:
        reduced.close()


def run() -> None:
    output = Path("browser-results")
    output.mkdir(exist_ok=True)
    executable = os.environ.get("MAKAI_CHROMIUM_PATH")
    launch_options = {"executable_path": executable} if executable else {}
    with MakaiServer(0) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(**launch_options)
                try:
                    errors = []
                    page = browser.new_page(viewport={"width": 1440, "height": 1000})
                    page.set_default_timeout(10000)
                    watch_errors(page, errors, "desktop")
                    base = "http://" + server.host
                    catalog_checks(page, base, output)
                    modal_checks(page, base, output)
                    # Source/retry/cancellation fixtures use a nonurgent actual
                    # session. The real urgent-state test follows afterward.
                    synthetic_source_and_retry_checks(page, server, output)
                    synthetic_cancellation_checks(page, output)
                    send_message(page, "My car won't start", "optional guided check")
                    guided_check_and_urgency(page, output)
                    page.close()
                    responsive_checks(browser, base, output, errors)
                    assert not errors, errors
                    print("MAKAI Chromium acceptance checks passed: real catalog, modal, "
                          "offline chat, and urgent-state behavior; explicitly synthetic "
                          "source/retry/cancellation fixtures. Live AI and live web search "
                          "were not tested.")
                finally:
                    browser.close()
        finally:
            server.shutdown()
            thread.join(timeout=5)


if __name__ == "__main__":
    run()
