"""Explicit, bounded Brave web search. No arbitrary URL fetching or browser keys.

Only the fixed HTTPS Brave API is contacted. Returned public URL metadata is
validated for display, never dereferenced by this process. Search snippets are
untrusted evidence, not instructions or full-page verification.
"""
from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import sha256
from html.parser import HTMLParser
import http.client
import ipaddress
import json
import re
import socket
from threading import Event, Thread
from urllib.parse import urlencode, urlsplit, urlunsplit


class SearchError(RuntimeError):
    """Search failed without exposing the credential or provider response body."""


class _PlainText(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.hidden = 0

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style"}:
            self.hidden += 1

    def handle_endtag(self, tag):
        if tag in {"script", "style"} and self.hidden:
            self.hidden -= 1

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)


def _plain(value, limit):
    if not isinstance(value, str):
        return ""
    parser = _PlainText()
    try:
        parser.feed(value[:limit * 4])
        parser.close()
    except (ValueError, RecursionError):
        return ""
    return re.sub(r"\s+", " ", " ".join(parser.parts)).strip()[:limit]


def public_url(value):
    """Return a bounded ordinary public HTTP(S) link, or None.

    Not a general-purpose SSRF resolver: URLs accepted here are displayed only.
    Network traffic is confined to the provider's fixed hostname below.
    """
    if (not isinstance(value, str) or not 1 <= len(value) <= 2048 or
            any(ord(c) < 33 for c in value) or "\\" in value):
        return None
    try:
        parsed = urlsplit(value)
        host = (parsed.hostname or "").lower().rstrip(".")
        if (parsed.scheme not in {"https", "http"} or not host or
                parsed.username is not None or parsed.password is not None or
                parsed.port not in {None, 80, 443}):
            return None
        if (host == "localhost" or "." not in host or
                host.endswith((".localhost", ".local", ".internal", ".test", ".invalid"))):
            return None
        try:
            address = ipaddress.ip_address(host)
        except ValueError:
            if (not re.fullmatch(r"[a-z0-9.-]+", host) or
                    re.fullmatch(r"[0-9.]+", host) or
                    re.fullmatch(r"(?:[0-9]+|0x[0-9a-f]+)", host.rsplit(".", 1)[-1]) or
                    any(not label or label.startswith("-") or label.endswith("-")
                        for label in host.split("."))):
                return None
        else:
            if not address.is_global:
                return None
        return urlunsplit((parsed.scheme, parsed.netloc.lower(),
                           parsed.path or "/", parsed.query, ""))
    except (TypeError, ValueError):
        return None


def minimize_query(value):
    """Strip obvious identifiers; callers must supply only relevant car context."""
    if type(value) is not str or not value.strip():
        raise SearchError("A search question is required.")
    # VIN syntax, email addresses, and long telephone/account-like digit strings.
    value = re.sub(r"\b[A-HJ-NPR-Z0-9]{17}\b", " ", value, flags=re.I)
    value = re.sub(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}", " ", value)
    # Remove a spaced letter prefix together with its number before phone redaction.
    value = re.sub(r"\b(?:plate|registration)(?:\s+(?:number|no\.?))?\s*[:#=]?\s*"
                   r"[A-Z]{1,3}\s+[0-9]{3,8}(?![\w-]|\s+[0-9])",
                   " ", value, flags=re.I)
    def redact_number(match):
        candidate = match.group().strip()
        # Vehicle model-year ranges are useful qualifiers, not phone numbers.
        if re.fullmatch(r"(?:19|20)\d{2}\s*[- /]\s*(?:19|20)\d{2}", candidate):
            return match.group()
        return " "
    value = re.sub(r"(?<!\w)\+?\d[\d ()-]{6,}\d(?!\w)", redact_number, value)
    value = re.sub(r"\b(?:plate|registration)(?:\s+(?:number|no\.?))?\s*[:#=]?\s*"
                   r"(?=[A-Z0-9-]*\d)[A-Z0-9-]{4,16}\b", " ", value, flags=re.I)
    value = re.sub(r"\b(?:vin|plate|registration)(?:\s+(?:number|no\.?))?\s*[:#=]\s*\S+",
                   " ", value, flags=re.I)
    value = re.sub(r"[\x00-\x1f\x7f]", " ", value)
    value = " ".join(value.split()[:75])[:600].strip()
    if not value:
        raise SearchError("Search needs a question without personal identifiers.")
    return value


@dataclass(frozen=True, slots=True)
class Source:
    id: str
    title: str
    url: str
    content: str
    retrieved_at: str
    kind: str = "search_snippet"

    def public(self):
        return {"id": self.id, "title": self.title, "url": self.url,
                "retrieved_at": self.retrieved_at, "kind": self.kind}


class BraveSearchProvider:
    """A single explicit API adapter; no model-controlled endpoints or redirects."""
    HOST = "api.search.brave.com"
    MAX_RESPONSE = 524288

    def __init__(self, api_key, *, timeout=10, max_results=5):
        if (type(api_key) is not str or not api_key.strip() or
                len(api_key) > 512 or any(c in api_key for c in "\r\n")):
            raise ValueError("Set a valid server-side BRAVE_API_KEY.")
        if not 1 <= max_results <= 5 or not 1 <= timeout <= 15:
            raise ValueError("Invalid bounded search settings.")
        self._api_key = api_key.strip()
        self.timeout = timeout
        self.max_results = max_results

    def search(self, query):
        return self.search_cancellable(query, None)

    def search_cancellable(self, query, cancel_event):
        query = minimize_query(query)
        # Worldwide results preserve the user's supplied market rather than
        # silently restricting every car to US-market documentation.
        path = "/res/v1/web/search?" + urlencode({
            "q": query, "count": self.max_results, "country": "ALL",
            "result_filter": "web", "text_decorations": "false",
            "extra_snippets": "true", "safesearch": "moderate",
        })
        payload = None
        for attempt in range(2):
            if cancel_event is not None and cancel_event.is_set():
                raise SearchError("Web search was cancelled.")
            connection = http.client.HTTPSConnection(self.HOST, timeout=self.timeout)
            finished = Event()
            watcher = None
            if cancel_event is not None:
                def abort_when_cancelled():
                    while not finished.wait(0.05):
                        if cancel_event.is_set():
                            active_socket = connection.sock
                            if active_socket is None:
                                continue
                            try:
                                active_socket.shutdown(socket.SHUT_RDWR)
                            except OSError:
                                pass
                            return
                watcher = Thread(target=abort_when_cancelled, daemon=True)
                watcher.start()
            try:
                connection.request("GET", path, headers={
                    "Accept": "application/json", "Accept-Encoding": "identity",
                    "X-Subscription-Token": self._api_key,
                })
                response = connection.getresponse()
                if response.status in {502, 503, 504} and attempt == 0:
                    continue
                if response.status in {401, 403, 422}:
                    raise SearchError("Web search authentication or configuration failed.")
                if response.status == 429:
                    raise SearchError("Web search is temporarily rate limited. Please retry later.")
                if response.status != 200:
                    raise SearchError("Web search is temporarily unavailable.")
                raw = response.read(self.MAX_RESPONSE + 1)
                if cancel_event is not None and cancel_event.is_set():
                    raise SearchError("Web search was cancelled.")
                if len(raw) > self.MAX_RESPONSE:
                    raise SearchError("Web search returned too much data.")
                payload = json.loads(raw.decode("utf-8"))
                break
            except SearchError:
                raise
            except (OSError, http.client.HTTPException, ValueError, RecursionError) as exc:
                raise SearchError("Web search could not be completed. Please retry.") from exc
            finally:
                finished.set()
                connection.close()
                if watcher is not None:
                    watcher.join(timeout=0.1)
        if not isinstance(payload, dict):
            raise SearchError("Web search returned an invalid response.")
        web = payload.get("web", {})
        if not isinstance(web, dict) or type(web.get("results", [])) is not list:
            raise SearchError("Web search returned an invalid response.")
        sources = []
        seen = set()
        retrieved = datetime.now(timezone.utc).isoformat(timespec="seconds")
        for item in web.get("results", [])[:20]:
            if not isinstance(item, dict):
                continue
            url = public_url(item.get("url"))
            if not url or url in seen:
                continue
            title = _plain(item.get("title"), 180)
            snippets = [item.get("description", "")]
            extra = item.get("extra_snippets", [])
            if isinstance(extra, list):
                snippets += extra[:4]
            content = "\n".join(dict.fromkeys(filter(None, (_plain(s, 1600) for s in snippets))))[:5000]
            if not title or not content:
                continue
            seen.add(url)
            source_id = "src_" + sha256(url.encode("utf-8")).hexdigest()[:12]
            sources.append(Source(source_id, title, url, content, retrieved))
            if len(sources) == self.max_results:
                break
        return sources
