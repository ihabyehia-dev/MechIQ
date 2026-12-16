"""Regression coverage for dedicated storage and read-only lock behavior."""
from contextlib import closing
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from mechiq.blata import RequestError, TransportStore


class StorageBoundaryTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "transport.sqlite3"
        self.store = TransportStore(self.path)
        self.record = self.store.create(1, pickup="Synthetic A", destination="Synthetic B",
                                        vehicle="Synthetic car", contact="Synthetic contact",
                                        consent=True)

    def test_foreign_database_versions_are_rejected_without_writes(self):
        for version, app_id in ((1, 0), (0, 12345), (1, 12345)):
            with self.subTest(version=version, app_id=app_id):
                path = self.path.with_name(f"foreign-{version}-{app_id}.sqlite3")
                path.touch(mode=0o600)
                with closing(sqlite3.connect(path)) as db:
                    if version:
                        db.execute("CREATE TABLE unrelated (data TEXT)")
                        db.execute("INSERT INTO unrelated VALUES ('synthetic')")
                    db.execute(f"PRAGMA user_version = {version}")
                    db.execute(f"PRAGMA application_id = {app_id}")
                    db.commit()
                before = path.read_bytes()
                with self.assertRaises(RequestError):
                    TransportStore(path)
                self.assertEqual(path.read_bytes(), before)

    def test_unmarked_preview_database_is_not_silently_relabelled(self):
        with closing(sqlite3.connect(self.path)) as db:
            db.execute("PRAGMA application_id = 0")
            db.commit()
        before = self.path.read_bytes()
        with self.assertRaises(RequestError):
            TransportStore(self.path)
        self.assertEqual(self.path.read_bytes(), before)

    def test_new_database_has_distinct_format_marker(self):
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(db.execute("PRAGMA application_id").fetchone()[0], 0x4D424C54)
        self.assertEqual(TransportStore(self.path).get(1, self.record.id), self.record)

    def test_read_during_reserved_writer_sees_committed_record(self):
        with closing(sqlite3.connect(self.path, isolation_level=None)) as writer:
            writer.execute("BEGIN IMMEDIATE")
            try:
                writer.execute("UPDATE transport_requests SET pickup = 'Uncommitted'")
                self.assertEqual(self.store.get(1, self.record.id), self.record)
                self.assertIsNone(self.store.get(2, self.record.id))
            finally:
                writer.rollback()
        self.assertEqual(self.store.get(1, self.record.id), self.record)
