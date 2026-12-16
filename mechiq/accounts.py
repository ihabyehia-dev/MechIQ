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


_SCHEMA = 3
_SESSION_SECONDS = 8 * 60 * 60
_IDLE_SECONDS = 30 * 60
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
    """Versioned SQLite account store with idle and absolute session expiry.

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
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version == 0:
                if db.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchone():
                    raise AccountError("Use a dedicated account database.")
                db.execute("CREATE TABLE accounts (id INTEGER PRIMARY KEY, username TEXT NOT NULL UNIQUE, "
                           "salt BLOB NOT NULL, password_hash BLOB NOT NULL)")
                db.execute("CREATE TABLE account_sessions (token_hash BLOB PRIMARY KEY NOT NULL, "
                           "account_id INTEGER NOT NULL REFERENCES accounts(id) ON DELETE CASCADE, "
                           "expires_at INTEGER NOT NULL)")
                db.execute("CREATE INDEX account_session_expiry ON account_sessions(expires_at)")
                db.execute("CREATE TABLE credential_attempts (operation TEXT PRIMARY KEY, "
                           "window_start INTEGER NOT NULL, attempts INTEGER NOT NULL)")
            if version in (0, 1):
                # Version 1 did not track observed time. Revoke legacy tokens
                # rather than guessing whether they already expired.
                db.execute("DELETE FROM account_sessions")
                db.execute("CREATE TABLE account_clock (id INTEGER PRIMARY KEY CHECK(id = 1), "
                           "last_seen INTEGER NOT NULL)")
                latest = db.execute("SELECT max(window_start) FROM credential_attempts").fetchone()[0]
                now = int(self.clock())
                db.execute("INSERT INTO account_clock VALUES (1, ?)",
                           (max(now, latest) if latest is not None else now,))
            if version in (0, 1, 2):
                # Earlier schemas lack idle deadlines. Revoke those sessions,
                # preserving accounts, attempt budgets and the clock watermark.
                db.execute("DROP TABLE account_sessions")
                db.execute("CREATE TABLE account_sessions (token_hash BLOB PRIMARY KEY NOT NULL, "
                           "account_id INTEGER NOT NULL REFERENCES accounts(id) ON DELETE CASCADE, "
                           "expires_at INTEGER NOT NULL, idle_expires_at INTEGER NOT NULL)")
                db.execute("CREATE INDEX account_session_expiry ON account_sessions(expires_at)")
                db.execute("CREATE INDEX account_session_idle_expiry ON account_sessions(idle_expires_at)")
                db.execute("PRAGMA user_version = 3")
            elif version != _SCHEMA:
                raise AccountError("Unsupported account database version.")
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
        db.execute("DELETE FROM account_sessions WHERE expires_at <= ? OR idle_expires_at <= ?",
                   (now, now))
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
                db.execute("INSERT INTO account_sessions VALUES (?, ?, ?, ?)",
                           (_token_hash(token), row[0], now + _SESSION_SECONDS, now + _IDLE_SECONDS))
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
            if row is not None:
                db.execute("UPDATE account_sessions SET idle_expires_at = min(expires_at, ?) "
                           "WHERE token_hash = ?", (now + _IDLE_SECONDS, digest))
        return Account(*row) if row else None

    def logout(self, token):
        digest = _token_hash(token)
        if digest is not None:
            with self._transaction() as db:
                self._observe_clock(db)
                db.execute("DELETE FROM account_sessions WHERE token_hash = ?", (digest,))
