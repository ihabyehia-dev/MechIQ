"""Local account persistence; not exposed over HTTP until origin/CSRF integration.

Use a dedicated database in an operator-owned private directory. No account
records or credentials belong in diagnostic context or external search requests.
"""
from contextlib import contextmanager, closing
from dataclasses import dataclass, field
import hashlib
import hmac
import os
from pathlib import Path
import re
import secrets
import sqlite3
import time


class AccountError(ValueError):
    """Invalid account operation; callers must not expose database errors."""


class RateLimited(AccountError):
    """The local credential-attempt budget has been exhausted."""


@dataclass(frozen=True, slots=True)
class Account:
    id: int
    username: str


@dataclass(frozen=True, slots=True)
class Login:
    account: Account
    token: str = field(repr=False)


_SCHEMA = 2
_APPLICATION_ID = 0x4D4B4143  # MKAC; SQLite account file format, not authentication.
# Exact historical DDL, including SQLite-generated indexes. Reject unexpected
# tables, views, triggers and changed definitions before migration or clock writes.
_V1_SCHEMA = {
    "accounts": "CREATE TABLE accounts (id INTEGER PRIMARY KEY, username TEXT NOT NULL UNIQUE, "
                "salt BLOB NOT NULL, password_hash BLOB NOT NULL)",
    "account_sessions": "CREATE TABLE account_sessions (token_hash BLOB PRIMARY KEY NOT NULL, "
                        "account_id INTEGER NOT NULL REFERENCES accounts(id) ON DELETE CASCADE, "
                        "expires_at INTEGER NOT NULL)",
    "account_session_expiry": "CREATE INDEX account_session_expiry ON account_sessions(expires_at)",
    "credential_attempts": "CREATE TABLE credential_attempts (operation TEXT PRIMARY KEY, "
                           "window_start INTEGER NOT NULL, attempts INTEGER NOT NULL)",
    "sqlite_autoindex_accounts_1": None,
    "sqlite_autoindex_account_sessions_1": None,
    "sqlite_autoindex_credential_attempts_1": None,
}
_CLOCK_DDL = "CREATE TABLE account_clock (id INTEGER PRIMARY KEY CHECK(id = 1), last_seen INTEGER NOT NULL)"
_V2_SCHEMA = dict(_V1_SCHEMA, account_clock=_CLOCK_DDL)
_SESSION_SECONDS = 8 * 60 * 60
_WINDOW_SECONDS = 60
_LIMITS = {"register": 5, "login": 10}


def _username(value):
    if type(value) is not str or re.fullmatch(r"[A-Za-z0-9_.-]{3,64}", value) is None:
        raise AccountError("Use a username of 3-64 ASCII letters, digits, dots, underscores or hyphens.")
    return value.lower()


def _password(value):
    if type(value) is not str or not 15 <= len(value) <= 128:
        raise AccountError("Use a password of 15-128 characters.")
    try:
        return value.encode("utf-8")
    except UnicodeEncodeError as exc:
        raise AccountError("Invalid password text.") from exc


def _derive(password, salt):
    # OWASP scrypt alternative: N=2**15, r=8, p=3 (32 MiB per invocation).
    return hashlib.scrypt(password, salt=salt, n=2**15, r=8, p=3,
                          maxmem=64 * 1024 * 1024, dklen=32)


def _token_hash(token):
    if type(token) is not str or re.fullmatch(r"[A-Za-z0-9_-]{43}", token) is None:
        return None
    return hashlib.sha256(token.encode("ascii")).digest()


class AccountStore:
    """Versioned SQLite account and absolute-expiry session store.

    Each operation owns its connection. Credential attempts are reserved in a
    database-wide fixed window before password hashing, including failed attempts.
    This intentionally conservative budget is for the single-machine preview.
    A persisted clock high-water mark is shared across connections and restarts.
    A detected rollback revokes all sessions and blocks new credential attempts
    until the clock catches up; it never resets the existing attempt budgets.
    """
    def __init__(self, path, *, clock=time.time):
        self.path = Path(path).absolute()
        self.clock = clock
        # The caller owns the private parent directory and selects this path.
        # Avoid sqlite's default file mode on initial creation on POSIX.
        try:
            fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError:
            pass
        else:
            os.close(fd)
        with self._transaction() as db:
            application_id = db.execute("PRAGMA application_id").fetchone()[0]
            if application_id not in (0, _APPLICATION_ID):
                raise AccountError("Use a dedicated account database; foreign application format.")
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version not in (0, 1, _SCHEMA):
                raise AccountError("Unsupported account database version.")
            expected = {0: {}, 1: _V1_SCHEMA, 2: _V2_SCHEMA}[version]
            actual = dict(db.execute("SELECT name, sql FROM sqlite_master"))
            if actual != expected:
                raise AccountError("Use a dedicated account database; unexpected schema.")
            if version == 0:
                for ddl in _V1_SCHEMA.values():
                    if ddl is not None:
                        db.execute(ddl)
            if version in (0, 1):
                # Version 1 did not track observed time. Revoke legacy tokens
                # rather than guessing whether they already expired.
                db.execute("DELETE FROM account_sessions")
                db.execute(_CLOCK_DDL)
                latest = db.execute("SELECT max(window_start) FROM credential_attempts").fetchone()[0]
                now = int(self.clock())
                db.execute("INSERT INTO account_clock VALUES (1, ?)",
                           (max(now, latest) if latest is not None else now,))
                db.execute("PRAGMA user_version = 2")
            if application_id == 0:
                db.execute(f"PRAGMA application_id = {_APPLICATION_ID}")
            self._observe_clock(db)

    @contextmanager
    def _transaction(self):
        with closing(sqlite3.connect(self.path, isolation_level=None)) as db:
            db.execute("PRAGMA foreign_keys = ON")
            db.execute("BEGIN IMMEDIATE")
            try:
                yield db
            except BaseException:
                db.rollback()
                raise
            else:
                db.commit()

    def _observe_clock(self, db):
        # Sample under BEGIN IMMEDIATE so concurrent callers cannot publish an
        # earlier observation after a later one. Persist expiry before returning.
        now = int(self.clock())
        last = db.execute("SELECT last_seen FROM account_clock WHERE id = 1").fetchone()[0]
        if now < last:
            db.execute("DELETE FROM account_sessions")
            return None
        db.execute("UPDATE account_clock SET last_seen = ? WHERE id = 1", (now,))
        db.execute("DELETE FROM account_sessions WHERE expires_at <= ?", (now,))
        return now

    def _reserve(self, operation):
        denied = False
        with self._transaction() as db:
            now = self._observe_clock(db)
            if now is None:
                denied = True
            else:
                row = db.execute("SELECT window_start, attempts FROM credential_attempts WHERE operation = ?",
                                 (operation,)).fetchone()
                if row is None or now >= row[0] + _WINDOW_SECONDS:
                    db.execute("INSERT INTO credential_attempts VALUES (?, ?, 1) "
                               "ON CONFLICT(operation) DO UPDATE SET window_start = excluded.window_start, attempts = 1",
                               (operation, now))
                elif row[1] >= _LIMITS[operation]:
                    denied = True
                else:
                    db.execute("UPDATE credential_attempts SET attempts = attempts + 1 WHERE operation = ?",
                               (operation,))
        # Commit revocation/clock observation even when the attempt is denied.
        if denied:
            raise RateLimited("Too many local account attempts or clock moved backwards. Try again later.")

    def register(self, username, password):
        username, password = _username(username), _password(password)
        self._reserve("register")
        salt = secrets.token_bytes(16)
        digest = _derive(password, salt)
        with self._transaction() as db:
            cursor = db.execute("INSERT INTO accounts(username, salt, password_hash) VALUES (?, ?, ?) "
                                "ON CONFLICT(username) DO NOTHING", (username, salt, digest))
            if cursor.rowcount != 1:
                raise AccountError("Account could not be registered.")
            return Account(cursor.lastrowid, username)

    def login(self, username, password):
        username, password = _username(username), _password(password)
        self._reserve("login")
        with self._transaction() as db:
            row = db.execute("SELECT id, salt, password_hash FROM accounts WHERE username = ?",
                             (username,)).fetchone()
        # Unknown users incur the same expensive derivation as known users.
        salt, expected = (row[1], row[2]) if row else (bytes(16), bytes(32))
        matches = hmac.compare_digest(_derive(password, salt), expected)
        if row is None or not matches:
            raise AccountError("Invalid username or password.")
        token = secrets.token_urlsafe(32)
        with self._transaction() as db:
            now = self._observe_clock(db)
            if now is not None:
                db.execute("INSERT INTO account_sessions VALUES (?, ?, ?)",
                           (_token_hash(token), row[0], now + _SESSION_SECONDS))
        if now is None:
            raise RateLimited("Local clock moved backwards. Try again later.")
        return Login(Account(row[0], username), token)

    def account_for(self, token):
        digest = _token_hash(token)
        if digest is None:
            return None
        with self._transaction() as db:
            now = self._observe_clock(db)
            if now is None:
                return None
            row = db.execute("SELECT a.id, a.username FROM accounts a JOIN account_sessions s "
                             "ON a.id = s.account_id WHERE s.token_hash = ? AND s.expires_at > ?",
                             (digest, now)).fetchone()
        return Account(*row) if row else None

    def logout(self, token):
        digest = _token_hash(token)
        if digest is not None:
            with self._transaction() as db:
                self._observe_clock(db)
                db.execute("DELETE FROM account_sessions WHERE token_hash = ?", (digest,))
