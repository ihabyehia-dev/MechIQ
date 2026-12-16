"""Launch MAKAI on loopback for local research; never expose to the network."""
import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import sqlite3
from pathlib import Path

from mechiq.account_http import ACCOUNT_ROUTES, AccountHTTP, open_private_store
from mechiq.makai_api import CaseStore, RequestError
from mechiq.mech_chat import ChatService
from mechiq.mech_model import OllamaProvider
from mechiq.mech_search import BraveSearchProvider, SearchError
from mechiq.makai_photos import CATALOG, PHOTO_CACHE, PHOTOS, download_all, photo_bytes
from mechiq.session_lifecycle import SessionPolicy

_ASSETS = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/styles.css": ("styles.css", "text/css; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/case-client.js": ("case-client.js", "text/javascript; charset=utf-8"),
    "/hero.svg": ("hero.svg", "image/svg+xml"),
    "/catalog.json": ("catalog.json", "application/json; charset=utf-8"),
}
_ROOT = Path(__file__).with_name("makai_assets")
_MAX_BODY = 16384
_PAGES = frozenset({"/", "/parts", "/performance", "/garage", "/diagnostics",
                    "/favorites", "/compare", "/search", "/about", "/credits"}
                   | {"/parts/category/" + c["id"] for c in CATALOG["categories"]}
                   | {"/parts/" + p["id"] for p in CATALOG["products"]})
_PHOTO_ROUTES = {"/photos/" + key + ".jpg": key for key in PHOTOS}


def _unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON key")
        result[key] = value
    return result


class MakaiServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, port=8765, photo_dir=PHOTO_CACHE, provider=None, search_provider=None,
                 *, store=None, account_store=None):
        self.store = store if store is not None else CaseStore()
        self.accounts = AccountHTTP(account_store) if account_store is not None else None
        self.chat = ChatService(self.store, provider, search_provider)
        self.photo_dir = Path(photo_dir)
        self._model_ready = None
        super().__init__(("127.0.0.1", port), Handler)

    def service_actions(self):
        # serve_forever invokes this even when no requests arrive.
        self.store.cleanup()

    def shutdown(self):
        self.store.close()
        super().shutdown()

    def server_close(self):
        self.store.close()
        super().server_close()

    def readiness(self, refresh=False):
        provider = self.chat.provider
        if provider is None:
            self._model_ready = False
        elif refresh and hasattr(provider, "health"):
            self._model_ready = bool(provider.health())
        return {"model_configured": provider is not None,
                "model_ready": self._model_ready,
                "search_configured": self.chat.search_provider is not None}

    @property
    def host(self):
        return f"127.0.0.1:{self.server_port}"


class Handler(BaseHTTPRequestHandler):
    server_version = "MAKAI-local"
    sys_version = ""

    def setup(self):
        self.request.settimeout(5)
        super().setup()

    def log_message(self, format, *args):
        # Do not retain private diagnostic details or session identifiers.
        pass

    def _send(self, status, content, content_type):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Content-Security-Policy",
                         "default-src 'none'; script-src 'self'; style-src 'self'; "
                         "img-src 'self'; connect-src 'self'; base-uri 'none'; "
                         "form-action 'self'; frame-ancestors 'none'")
        self.send_header("Connection", "close")
        self.end_headers()
        self.close_connection = True
        try:
            self.wfile.write(content)
        except (BrokenPipeError, ConnectionResetError):
            # A cancelled browser request must not create noisy server failures.
            pass

    def _json(self, status, payload):
        self._send(status, json.dumps(payload, ensure_ascii=True,
                                      allow_nan=False).encode("utf-8"),
                   "application/json; charset=utf-8")

    def _host_ok(self):
        return self.headers.get_all("Host") == [self.server.host]

    def do_GET(self):
        if not self._host_ok():
            self._json(403, {"error": "Use the printed loopback address."})
            return
        # Ignore search/tracking query strings for GET routing, not API writes.
        # Match an explicit allowlist; never interpret a request as a filesystem path.
        path = self.path.partition("?")[0]
        if path == "/api/health":
            self._json(200, self.server.readiness(refresh=True))
            return
        if path in _PHOTO_ROUTES:
            data = photo_bytes(self.server.photo_dir, _PHOTO_ROUTES[path])
            if data is None:
                self._json(404, {"error": "Photo not installed."})
            else:
                self._send(200, data, "image/jpeg")
            return
        if path in _PAGES:
            self._send(200, (_ROOT / "index.html").read_bytes(), "text/html; charset=utf-8")
            return
        asset = _ASSETS.get(path)
        if asset is None:
            self._send(404, (_ROOT / "index.html").read_bytes(), "text/html; charset=utf-8")
            return
        filename, content_type = asset
        self._send(200, (_ROOT / filename).read_bytes(), content_type)

    def do_POST(self):
        if (not self._host_ok() or
                self.headers.get_all("Origin") != ["http://" + self.server.host]):
            self._json(403, {"error": "Only same-origin local requests are accepted."})
            return
        if ((self.path not in ("/api/session", "/api/action", "/api/chat", "/api/chat/cancel")
             and self.path not in ACCOUNT_ROUTES) or
                (self.path in ACCOUNT_ROUTES and self.server.accounts is None)):
            self._json(404, {"error": "Not found."})
            return
        try:
            if (self.headers.get_all("Content-Type") != ["application/json"] or
                    self.headers.get_all("Transfer-Encoding") is not None):
                raise RequestError("Expected an application/json request.", 415)
            lengths = self.headers.get_all("Content-Length")
            if (lengths is None or len(lengths) != 1 or
                    not lengths[0].isascii() or not lengths[0].isdigit() or
                    len(lengths[0]) > 5):
                raise RequestError("Invalid request length.")
            length = int(lengths[0])
            if not 1 <= length <= _MAX_BODY:
                raise RequestError("Request exceeds the local size limit.", 413)
            body = self.rfile.read(length)
            if len(body) != length:
                raise RequestError("Incomplete request.")
            payload = json.loads(body.decode("utf-8"), object_pairs_hook=_unique_pairs)
            if self.path in ACCOUNT_ROUTES:
                status, result = self.server.accounts.handle(self.path, self.headers, payload, self.server.host)
                self._json(status, result)
                return
            if self.path == "/api/session":
                result = self.server.store.create(payload)
                result.update(self.server.readiness())
            elif self.path == "/api/chat":
                result = self.server.chat.message(payload)
            elif self.path == "/api/chat/cancel":
                result = self.server.chat.cancel(payload)
            else:
                result = self.server.store.action(payload)
        except RequestError as exc:
            self._json(exc.status, exc.public())
        except (ValueError, TypeError, RecursionError):
            self._json(400, {"error": "Invalid input. Follow the current question and its options."})
        except TimeoutError:
            self._json(408, {"error": "Request timed out."})
        else:
            self._json(200, result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--account-db", help="Optional private local account database outside the checkout.")
    parser.add_argument("--photos", action="store_true", help="Download licensed public photos once before starting.")
    parser.add_argument("--model", default=os.environ.get("MAKAI_MODEL") or None,
                        help="Installed local Ollama tag (or MAKAI_MODEL); cloud must be disabled.")
    parser.add_argument("--search", choices=("off", "brave"),
                        default=os.environ.get("MAKAI_SEARCH_PROVIDER") or
                        ("brave" if os.environ.get("BRAVE_API_KEY") else "off"),
                        help="Explicit web search provider; brave requires BRAVE_API_KEY.")
    parser.add_argument("--check", action="store_true",
                        help="Check model availability and configured web search, then exit.")
    parser.add_argument("--session-idle-seconds", type=float,
                        default=os.environ.get("MAKAI_SESSION_IDLE_SECONDS", 1800),
                        help="Expire inactive local conversations (default: 1800 seconds).")
    parser.add_argument("--session-max-seconds", type=float,
                        default=os.environ.get("MAKAI_SESSION_MAX_SECONDS", 28800),
                        help="Maximum active conversation age (default: 28800 seconds).")
    parser.add_argument("--session-recovery-seconds", type=float,
                        default=os.environ.get("MAKAI_SESSION_RECOVERY_SECONDS", 86400),
                        help="Retain bounded in-memory safety checkpoints (default: 86400 seconds).")
    parser.add_argument("--max-sessions", type=int,
                        default=os.environ.get("MAKAI_MAX_SESSIONS", 32),
                        help="Maximum active local conversations (default: 32, maximum: 256).")
    parser.add_argument("--max-recoveries", type=int,
                        default=os.environ.get("MAKAI_MAX_RECOVERIES", 128),
                        help="Maximum retired-session records (default: 128, maximum: 1024).")
    args = parser.parse_args()
    if args.search not in {"off", "brave"}:
        parser.error("MAKAI_SEARCH_PROVIDER must be off or brave.")
    try:
        policy = SessionPolicy(args.session_idle_seconds, args.session_max_seconds,
                               args.session_recovery_seconds, args.max_sessions, args.max_recoveries)
        provider = OllamaProvider(args.model) if args.model else None
        search_provider = (BraveSearchProvider(os.environ.get("BRAVE_API_KEY", ""))
                           if args.search == "brave" else None)
    except ValueError as exc:
        parser.error(str(exc))
    if not 0 <= args.port <= 65535:
        parser.error("Port must be between 0 and 65535.")
    if args.check:
        ready = provider is not None and provider.health()
        print("Language model: " + ("installed and reachable" if ready else "not ready"))
        search_ready = False
        if search_provider is None:
            print("Web search: off (set BRAVE_API_KEY and --search brave to enable)")
        else:
            try:
                results = search_provider.search("site:nhtsa.gov vehicle recalls")
                search_ready = bool(results)
                print("Web search: " + ("live response received" if search_ready else "no results received"))
            except SearchError as exc:
                print("Web search: " + str(exc))
        raise SystemExit(0 if ready and (search_provider is None or search_ready) else 1)
    account_store = None
    if args.account_db is not None:
        try:
            account_store = open_private_store(args.account_db)
        except (ValueError, OSError, sqlite3.Error):
            parser.error("Unable to open private account storage. See docs/account-api.md.")
    if args.photos:
        failed = download_all()
        if failed:
            print("Some photos are unavailable. Retry --photos later: " + ", ".join(failed), flush=True)
    with MakaiServer(args.port, provider=provider, search_provider=search_provider,
                     store=CaseStore(policy=policy), account_store=account_store) as server:
        status = server.readiness(refresh=True)
        print(f"MAKAI local research preview: http://{server.host}", flush=True)
        print("Do not deploy this development server or use while driving.", flush=True)
        print("Optional local model: " + (args.model or "not configured; offline mode"), flush=True)
        if args.model and not status["model_ready"]:
            print("Model not ready: verify Ollama is running and the selected model is installed.", flush=True)
        print("Web search: " + ("Brave enabled; minimized questions are sent to its HTTPS API."
                               if search_provider else "off"), flush=True)
        print(f"Temporary sessions: idle {policy.idle_timeout:g}s; maximum age {policy.absolute_timeout:g}s. "
              f"Safety recovery checkpoints: up to {policy.recovery_timeout:g}s in process memory; "
              "restart loses them.", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
