"""Real Chromium smoke test, separate from dependency-free unit tests."""
from pathlib import Path
from threading import Thread

from playwright.sync_api import expect, sync_playwright
from mechiq.makai_web import MakaiServer


def run():
    output = Path("browser-results")
    output.mkdir(exist_ok=True)
    with MakaiServer(0) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch()
                try:
                    page = browser.new_page(viewport={"width": 1440, "height": 1000})
                    errors = []
                    page.on("pageerror", lambda error: errors.append(str(error)))
                    page.goto("http://" + server.host + "/?utm_source=chatgpt.com")
                    expect(page.locator("h1")).to_contain_text("BUILT FOR THE DRIVE.")
                    expect(page.locator("#hero-banner img")).to_be_visible()
                    page.wait_for_function("document.querySelector('#hero-banner img').complete && document.querySelector('#hero-banner img').naturalWidth > 0")
                    # Verify that all installed public photographs decode in Chromium.
                    photo_status = page.evaluate("""async () => {
                        const catalog = await (await fetch('/catalog.json')).json();
                        return Promise.all(catalog.photos.map(async photo => {
                            const image = new Image();
                            image.src = '/photos/' + photo.id + '.jpg';
                            try { await image.decode(); return [photo.id, image.naturalWidth > 0]; }
                            catch { return [photo.id, false]; }
                        }));
                    }""")
                    assert all(ok for _, ok in photo_status), photo_status
                    page.screenshot(path=str(output / "desktop-home.png"), full_page=True)
                    page.get_by_role("link", name="Shop Parts", exact=True).click()
                    expect(page).to_have_url("http://" + server.host + "/parts")
                    expect(page.locator(".part")).to_have_count(15)
                    page.locator("#catalog img").evaluate_all("images => images.forEach(i => i.loading = 'eager')")
                    page.wait_for_function("Array.from(document.querySelectorAll('#catalog img')).every(i => i.complete && i.naturalWidth > 0)")
                    page.screenshot(path=str(output / "desktop-parts.png"), full_page=True)
                    page.locator("#search").fill("turbo")
                    expect(page.locator(".part")).to_have_count(1)
                    page.get_by_role("link", name="Explore component").click()
                    expect(page).to_have_url("http://" + server.host + "/parts/turbo")
                    expect(page.locator("h1")).to_have_text("Turbocharger")
                    page.get_by_role("button", name="Favorite Turbocharger").click()
                    page.get_by_role("button", name="Compare Turbocharger").click()
                    page.screenshot(path=str(output / "desktop-component.png"), full_page=True)
                    page.get_by_role("link", name="Favorites", exact=True).click()
                    expect(page.locator(".part")).to_have_count(1)
                    page.get_by_role("link", name="Compare (1)", exact=True).click()
                    expect(page.locator(".compare-table")).to_contain_text("Turbocharger")
                    page.get_by_role("link", name="Shop Parts", exact=True).click()
                    page.get_by_role("link", name="Brakes", exact=True).click()
                    expect(page).to_have_url("http://" + server.host + "/parts/category/brakes")
                    expect(page.locator(".part")).to_have_count(2)
                    page.reload()
                    expect(page.locator(".part")).to_have_count(2)
                    page.screenshot(path=str(output / "desktop-category.png"), full_page=True)
                    page.locator("#global-query").fill("alternator")
                    page.get_by_role("button", name="Search", exact=True).click()
                    expect(page.locator(".part")).to_have_count(1)
                    expect(page.locator("h1")).to_have_text("Search results")
                    page.screenshot(path=str(output / "desktop-search.png"), full_page=True)
                    page.go_back()
                    expect(page.locator(".part")).to_have_count(2)
                    page.locator("#primary-nav").get_by_role("link", name="Performance", exact=True).click()
                    expect(page.locator("h1")).to_contain_text("PRECISION BEFORE")
                    page.screenshot(path=str(output / "desktop-performance.png"), full_page=True)
                    page.locator("#primary-nav").get_by_role("link", name="My Garage", exact=True).click()
                    expect(page.locator("#garage-form")).to_be_visible()
                    page.screenshot(path=str(output / "desktop-garage.png"), full_page=True)

                    page.locator("#garage-form input[name=make]").fill("Example")
                    page.locator("#garage-form input[name=model]").fill("Synthetic")
                    page.locator("#garage-form input[name=model_year]").fill("1996")
                    page.get_by_role("button", name="Use vehicle in Mech AI").click()
                    expect(page.locator("#chat")).to_be_visible()
                    expect(page.locator("#chat-welcome")).to_contain_text("Welcome to Mech AI.")
                    for selector in ("#question", "#answer-form", "#proposals", "#case-tools", "#hazard-form", "#diagnostic-safety"):
                        expect(page.locator(selector)).to_be_hidden()
                    expect(page.locator("#message")).to_be_editable()
                    expect(page.locator("#message")).to_be_focused()
                    page.locator("#safety-toggle").click()
                    expect(page.locator("#hazard-form")).to_be_visible()
                    page.locator("#safety-toggle").click()
                    expect(page.locator("#hazard-form")).to_be_hidden()
                    page.screenshot(path=str(output / "desktop-chat.png"))

                    page.locator("#message").fill("Unsent automotive question")
                    page.locator("#global-query").click()
                    expect(page.locator("#chat")).to_be_hidden()
                    expect(page.locator("#global-query")).to_be_focused()
                    page.locator("#launcher").click()
                    expect(page.locator("#message")).to_have_value("Unsent automotive question")
                    page.keyboard.press("Escape")
                    expect(page.locator("#chat")).to_be_hidden()
                    page.locator("#launcher").click()
                    page.locator("#message").fill("Who won the football match?")
                    page.get_by_role("button", name="Send message", exact=True).click()
                    expect(page.locator("#history")).to_contain_text("dedicated automotive assistant")
                    page.locator("#message").fill("What is a turbocharger?")
                    page.locator("#message").press("Enter")
                    expect(page.locator("#history")).to_contain_text("exhaust energy")
                    expect(page.locator("#question")).to_be_hidden()
                    page.locator("#message").fill("My car won\'t start")
                    page.locator("#message").press("Enter")
                    expect(page.locator("#question")).to_contain_text("safely parked")

                    def question(key):
                        expect(page.locator("#question")).to_have_attribute("data-question-id", key)

                    def choose(key, value):
                        question(key)
                        page.locator("#choices").get_by_role("button", name=value, exact=True).click()

                    def answer(key, value, expected_draft=None):
                        question(key)
                        if expected_draft is not None:
                            expect(page.locator("#answer")).to_have_value(expected_draft)
                        page.locator("#answer").fill(value)
                        page.get_by_role("button", name="Confirm answer", exact=True).click()

                    question("parked")
                    page.locator("#message").fill("yes")
                    page.locator("#message").press("Enter")
                    for key in ("fire_or_smoke","braking_loss","steering_loss","critical_oil_pressure","overheating_warning"):
                        choose(key,"absent")
                    answer("make","Example","Example")
                    answer("model","Synthetic","Synthetic")
                    answer("model_year","1996","1996")
                    question("market")
                    page.locator("#message").fill("Answer: unknown")
                    page.locator("#message").press("Enter")
                    choose("powertrain","gasoline")
                    answer("engine","unknown")
                    choose("transmission","automatic")
                    answer("mileage","unknown")
                    answer("description","Synthetic starting problem <img src=x onerror=alert(1)>")
                    choose("category","starting")
                    choose("cranking","slow crank")
                    choose("start_sound","rapid clicking")
                    choose("warning","no")
                    expect(page.locator("#question")).to_contain_text("not confirmed faults")
                    expect(page.locator("#question")).to_contain_text("starting circuit")
                    expect(page.locator("#history")).to_contain_text("<img src=x onerror=alert(1)>")
                    expect(page.locator("#history img")).to_have_count(0)
                    page.locator("#expand").click()
                    expect(page).to_have_url("http://" + server.host + "/diagnostics")
                    expect(page.locator("#areas")).to_contain_text("starting circuit")
                    expect(page.locator("#context")).to_contain_text("Synthetic")
                    page.screenshot(path=str(output / "desktop-diagnostics.png"))
                    page.locator("#close-chat").click()
                    expect(page.locator("#chat")).to_be_hidden()
                    page.locator("#launcher").click()
                    expect(page.locator("#question")).to_contain_text("starting circuit")
                    page.locator("#message").fill("My brakes don’t work")
                    page.get_by_role("button", name="Send message", exact=True).click()
                    expect(page.locator("#question")).to_contain_text("Do not continue")
                    expect(page.locator("#reset")).to_be_disabled()
                    page.locator("#close-chat").click()
                    expect(page.locator("#urgent-banner")).to_be_visible()
                    page.locator("#launcher").click()
                    expect(page.locator("#question")).to_contain_text("Do not continue")
                    expect(page.locator("#resume")).to_be_disabled()
                    assert not errors, errors

                    mobile = browser.new_page(viewport={"width":390,"height":844}, is_mobile=True,
                                              has_touch=True, device_scale_factor=1)
                    mobile.goto("http://" + server.host)
                    expect(mobile.locator("h1")).to_be_visible()
                    assert mobile.evaluate("document.documentElement.scrollWidth <= innerWidth")
                    mobile.screenshot(path=str(output / "mobile-home.png"), full_page=True)
                    mobile.locator("#mobile-menu").click()
                    expect(mobile.locator("#primary-nav")).to_be_visible()
                    mobile.screenshot(path=str(output / "mobile-menu.png"))
                    mobile.get_by_role("link", name="Shop Parts", exact=True).click()
                    expect(mobile.locator(".part")).to_have_count(15)
                    assert mobile.evaluate("document.documentElement.scrollWidth <= innerWidth")
                    mobile.screenshot(path=str(output / "mobile-parts.png"), full_page=True)
                    mobile.locator("#launcher").click()
                    expect(mobile.locator("#chat-welcome")).to_be_visible()
                    expect(mobile.locator("#question")).to_be_hidden()
                    expect(mobile.locator("#hazard-form")).to_be_hidden()
                    mobile.locator("#message").fill("My car won\'t start")
                    mobile.get_by_role("button", name="Send message", exact=True).click()
                    expect(mobile.locator("#question")).to_contain_text("safely parked")
                    mobile.locator("#expand").click()
                    expect(mobile.locator("#chat")).to_be_visible()
                    assert mobile.locator("#chat").evaluate("e => e.scrollWidth <= e.clientWidth")
                    mobile.screenshot(path=str(output / "mobile-diagnostics.png"))
                    print("MAKAI Chromium desktop and mobile smoke tests passed.")
                finally:
                    browser.close()
        finally:
            server.shutdown()
            thread.join(timeout=5)


if __name__ == "__main__":
    run()
