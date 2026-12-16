"""Local-only BLATA transport request records; no dispatch or network calls."""
from contextlib import closing, contextmanager
from dataclasses import dataclass, field
import os
from pathlib import Path
import re
import sqlite3
import stat
import unicodedata
from uuid import uuid4


class RequestError(ValueError):
    """Invalid request or storage configuration."""


_STATUS = "not_dispatched"
_SCHEMA = 1
_APPLICATION_ID = 0x4D424C54  # MBLT: format discriminator, not authentication.


@dataclass(frozen=True, slots=True)
class TransportRequest:
    id: str
    owner_id: int = field(repr=False)
    pickup: str = field(repr=False)
    destination: str = field(repr=False)
    vehicle: str = field(repr=False)
    contact: str = field(repr=False)
    created_at: str
    status: str = _STATUS


def _owner(value):
    if type(value) is not int or not 1 <= value <= 2**63 - 1:
        raise RequestError("A valid account is required.")
    return value


def _text(value, label, limit):
    if (type(value) is not str or len(value) > limit or not value.strip() or
            any(unicodedata.category(c) in ("Cc", "Cs") for c in value)):
        raise RequestError(f"Enter valid {label} (1-{limit} characters).")
    return value.strip()


def _request_id(value):
    if type(value) is not str or re.fullmatch(r"[0-9a-f]{32}", value) is None:
        raise RequestError("Invalid request identifier.")
    return value


class TransportStore:
    """Dedicated SQLite store; the caller must supply a verified account ID.

    The operator owns the private parent directory. On Windows, private ACLs
    must be configured by the operator. Do not expose the database as an asset.
    No method contacts a provider, prices a tow, or dispatches a vehicle.
    """
    def __init__(self, path):
        self.path = Path(path).absolute()
        if not self.path.parent.is_dir():
            raise RequestError("Use an existing private storage directory.")
        if os.name == "posix" and self.path.parent.stat().st_mode & 0o077:
            raise RequestError("Use a private storage directory.")
        try:
            fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError:
            mode = self.path.lstat().st_mode
            if not stat.S_ISREG(mode) or (os.name == "posix" and mode & 0o077):
                raise RequestError("Use a private regular database file.")
        else:
            os.close(fd)
        with self._transaction() as db:
            version = db.execute("PRAGMA user_version").fetchone()[0]
            application_id = db.execute("PRAGMA application_id").fetchone()[0]
            if version == 0:
                if application_id != 0 or db.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchone():
                    raise RequestError("Use a dedicated transport database.")
                db.execute("""CREATE TABLE transport_requests (
                    id TEXT PRIMARY KEY NOT NULL, owner_id INTEGER NOT NULL,
                    pickup TEXT NOT NULL, destination TEXT NOT NULL,
                    vehicle TEXT NOT NULL, contact TEXT NOT NULL,
                    consent INTEGER NOT NULL CHECK(consent = 1),
                    created_at TEXT NOT NULL,
                    status TEXT NOT NULL CHECK(status = 'not_dispatched'))""")
                db.execute("CREATE INDEX transport_owner ON transport_requests(owner_id, created_at, id)")
                db.execute(f"PRAGMA application_id = {_APPLICATION_ID}")
                db.execute("PRAGMA user_version = 1")
            elif application_id != _APPLICATION_ID:
                raise RequestError("Use a dedicated transport database; unmarked databases require explicit migration.")
            elif version != _SCHEMA:
                raise RequestError("Unsupported transport database version.")

    @contextmanager
    def _transaction(self):
        with closing(sqlite3.connect(self.path, isolation_level=None)) as db:
            db.execute("BEGIN IMMEDIATE")
            try:
                yield db
            except BaseException:
                db.rollback()
                raise
            else:
                db.commit()

    def create(self, owner_id, *, pickup, destination, vehicle, contact, consent):
        owner_id = _owner(owner_id)
        if consent is not True:
            raise RequestError("Consent to local storage is required.")
        values = (_text(pickup, "pickup address", 240),
                  _text(destination, "destination address", 240),
                  _text(vehicle, "vehicle details", 160),
                  _text(contact, "contact details", 120))
        request_id = uuid4().hex
        with self._transaction() as db:
            created_at = db.execute("SELECT strftime('%Y-%m-%dT%H:%M:%fZ', 'now')").fetchone()[0]
            db.execute("INSERT INTO transport_requests VALUES (?, ?, ?, ?, ?, ?, 1, ?, ?)",
                       (request_id, owner_id, *values, created_at, _STATUS))
        return TransportRequest(request_id, owner_id, *values, created_at)

    def get(self, owner_id, request_id):
        # A single SELECT needs no reserved writer lock.
        with closing(sqlite3.connect(self.path)) as db:
            row = db.execute("""SELECT id, owner_id, pickup, destination, vehicle, contact,
                                created_at, status FROM transport_requests
                                WHERE owner_id = ? AND id = ?""",
                             (_owner(owner_id), _request_id(request_id))).fetchone()
        return TransportRequest(*row) if row else None

    def delete(self, owner_id, request_id):
        """Delete the local record; not a dispatch cancellation or secure erase."""
        with self._transaction() as db:
            cursor = db.execute("DELETE FROM transport_requests WHERE owner_id = ? AND id = ?",
                                (_owner(owner_id), _request_id(request_id)))
            return cursor.rowcount == 1
