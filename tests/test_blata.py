"""Synthetic transport records only; no real addresses or contacts."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from mechiq.blata import RequestError, TransportStore


FIXTURE = dict(pickup="Synthetic pickup A", destination="Synthetic destination B",
               vehicle="Synthetic vehicle", contact="Synthetic contact", consent=True)


class TransportStoreTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "transport.sqlite3"
        self.store = TransportStore(self.path)

    def test_durable_local_record_and_owner_isolation(self):
        record = self.store.create(1, **FIXTURE)
        reopened = TransportStore(self.path)
        self.assertEqual(reopened.get(1, record.id), record)
        self.assertEqual(record.status, "not_dispatched")
        self.assertTrue(record.created_at.endswith("Z"))
        self.assertIsNone(reopened.get(2, record.id))
        self.assertFalse(reopened.delete(2, record.id))
        self.assertEqual(reopened.get(1, record.id), record)
        self.assertNotIn(FIXTURE["contact"], repr(record))
        self.assertNotIn(FIXTURE["pickup"], repr(record))
        self.assertTrue(reopened.delete(1, record.id))
        self.assertIsNone(TransportStore(self.path).get(1, record.id))
        self.assertFalse(reopened.delete(1, record.id))

    def test_validation_and_explicit_consent_leave_no_records(self):
        for changes in ({"consent": False}, {"consent": 1}, {"consent": "true"},
                        {"pickup": "  "}, {"destination": "x" * 241},
                        {"vehicle": "bad\ud800"}, {"contact": "bad\ntext"},
                        {"contact": []}):
            with self.subTest(changes=changes), self.assertRaises(RequestError):
                self.store.create(1, **(FIXTURE | changes))
        for owner in (True, 0, -1, 2**63, "1"):
            with self.subTest(owner=owner), self.assertRaises(RequestError):
                self.store.create(owner, **FIXTURE)
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM transport_requests").fetchone()[0], 0)

    def test_multilingual_manual_addresses_and_sql_literal(self):
        pickup = "  عنوان تجريبي A' --  "
        record = self.store.create(1, **(FIXTURE | {"pickup": pickup}))
        self.assertEqual(self.store.get(1, record.id).pickup, pickup.strip())
        with self.assertRaises(RequestError):
            self.store.get(1, "' OR 1=1 --")

    def test_concurrent_creations_are_distinct(self):
        with ThreadPoolExecutor(max_workers=4) as pool:
            records = list(pool.map(lambda _: self.store.create(1, **FIXTURE), range(8)))
        self.assertEqual(len({r.id for r in records}), 8)
        self.assertTrue(all(self.store.get(1, r.id) == r for r in records))

    def test_database_version_and_status_constraint(self):
        self.store.create(1, **FIXTURE)
        with closing(sqlite3.connect(self.path)) as db:
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("UPDATE transport_requests SET status = 'dispatched'")
            db.rollback()
            db.execute("PRAGMA user_version = 99")
            db.commit()
        with self.assertRaises(RequestError):
            TransportStore(self.path)
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 99)

    def test_private_storage_modes(self):
        with self.assertRaises(RequestError):
            TransportStore(self.path.parent / "missing" / "transport.sqlite3")
        if os.name == "posix":
            self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)
            self.path.chmod(0o644)
            with self.assertRaises(RequestError):
                TransportStore(self.path)
