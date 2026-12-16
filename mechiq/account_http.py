"""Opt-in, loopback-only account API; never a public deployment boundary."""
from pathlib import Path
import os
import re
import sqlite3
import stat
from threading import BoundedSemaphore

from mechiq.accounts import AccountError, AccountStore, RateLimited


ACCOUNT_ROUTES = frozenset({"/api/account/register", "/api/account/login",
                            "/api/account/me", "/api/account/logout"})
_CREDENTIAL_ROUTES = frozenset({"/api/account/register", "/api/account/login"})
_TOKEN = re.compile(r"Bearer ([A-Za-z0-9_-]{43})", re.ASCII)


def open_private_store(filename):
    """Require an operator-selected private directory outside the source tree."""
    supplied = Path(filename).absolute()
    parent = supplied.parent.resolve(strict=True)
    path = parent / supplied.name
    if not parent.is_dir() or path.is_relative_to(Path(__file__).resolve().parents[1]):
        raise AccountError("Select an existing private directory outside the checkout.")
    if os.name == "posix":
        info = parent.stat()
        if info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise AccountError("Select an operator-owned private directory.")
    try:
        info = path.lstat()
    except FileNotFoundError:
        pass
    else:
        if not stat.S_ISREG(info.st_mode) or (os.name == "posix" and
                (info.st_uid != os.getuid() or info.st_mode & 0o077)):
            raise AccountError("Select a private regular database file.")
    return AccountStore(path)


def _profile(account):
    # No password material, token hash or internal row ID crosses the API.
    return {"username": account.username}


class AccountHTTP:
    """Separate account endpoints; never forward payloads to chat or search.

    A browser must send the exact Origin and a non-simple custom header. The
    bearer is explicit, not an ambient cookie (cookies are not port-isolated).
    Clients must keep it in page memory only, never in URLs or web storage.
    This design is for the local HTTP preview, not internet authentication.
    """
    def __init__(self, store):
        self.store = store
        self._credential_slots = BoundedSemaphore(2)

    def handle(self, path, headers, payload, host):
        if (headers.get_all("Host") != [host] or
                headers.get_all("Origin") != ["http://" + host] or
                headers.get_all("X-MAKINA-CSRF") != ["1"]):
            return 403, {"error": "Only same-origin account requests are accepted."}
        if path not in ACCOUNT_ROUTES:
            return 404, {"error": "Not found."}
        if type(payload) is not dict:
            return 400, {"error": "Invalid account request."}
        authorization = headers.get_all("Authorization")
        try:
            if path in _CREDENTIAL_ROUTES:
                if set(payload) != {"username", "password"} or authorization is not None:
                    return 400, {"error": "Invalid credential request."}
                if not self._credential_slots.acquire(blocking=False):
                    return 429, {"error": "Account service busy. Try again later."}
                try:
                    if path == "/api/account/register":
                        account = self.store.register(payload["username"], payload["password"])
                        return 201, {"account": _profile(account)}
                    login = self.store.login(payload["username"], payload["password"])
                    return 200, {"account": _profile(login.account), "token": login.token}
                finally:
                    self._credential_slots.release()
            if payload:
                return 400, {"error": "Invalid account request."}
            match = _TOKEN.fullmatch(authorization[0]) if authorization and len(authorization) == 1 else None
            if match is None:
                return 401, {"error": "Sign in to continue."}
            token = match.group(1)
            if path == "/api/account/logout":
                self.store.logout(token)
                return 200, {"logged_out": True}
            account = self.store.account_for(token)
            if account is None:
                return 401, {"error": "Sign in to continue."}
            return 200, {"account": _profile(account)}
        except RateLimited:
            return 429, {"error": "Too many local account attempts. Try again later."}
        except AccountError:
            if path == "/api/account/login":
                return 401, {"error": "Invalid username or password."}
            return 400, {"error": "Account operation could not be completed."}
        except (sqlite3.Error, OSError, OverflowError):
            return 503, {"error": "Local account storage is unavailable."}
