"""Synthetic account database format and migration boundary tests."""
from contextlib import closing
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from mechiq.accounts import AccountError, AccountStore


PASSWORD = "synthetic password 123"
APPLICATION_ID = 0x4D4B4143  # MKAC


class AccountStorageBoundaryTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "accounts.sqlite3"

    def open_store(self):
        return AccountStore(self.path, clock=lambda: 1000)

    def reject_without_changes(self):
        before = self.path.read_bytes()
        with self.assertRaises(AccountError):
            self.open_store()
        self.assertEqual(self.path.read_bytes(), before)

    def test_foreign_empty_database_is_not_initialized(self):
        with closing(sqlite3.connect(self.path)) as db:
            db.execute("PRAGMA application_id = 12345")
        self.reject_without_changes()

    def test_foreign_marked_legacy_database_is_not_migrated(self):
        store = self.open_store()
        store.register("first", PASSWORD)
        store.login("first", PASSWORD)
        with closing(sqlite3.connect(self.path)) as db:
            db.execute("DROP TABLE account_clock")
            db.execute("PRAGMA user_version = 1")
            db.execute("PRAGMA application_id = 12345")
            db.commit()
        self.reject_without_changes()

    def test_unmarked_database_with_extra_table_is_rejected(self):
        self.open_store()
        with closing(sqlite3.connect(self.path)) as db:
            db.execute("PRAGMA application_id = 0")
            db.execute("CREATE TABLE unrelated (value TEXT)")
            db.execute("INSERT INTO unrelated VALUES ('synthetic data')")
            db.commit()
        self.reject_without_changes()

    def test_unmarked_database_with_colliding_schema_is_rejected(self):
        self.open_store()
        with closing(sqlite3.connect(self.path)) as db:
            db.execute("PRAGMA application_id = 0")
            db.execute("DROP INDEX account_session_expiry")
            db.execute("CREATE INDEX account_session_expiry ON account_sessions(account_id)")
            db.commit()
        self.reject_without_changes()

    def test_unmarked_database_with_trigger_is_rejected(self):
        self.open_store()
        with closing(sqlite3.connect(self.path)) as db:
            db.execute("PRAGMA application_id = 0")
            db.execute("CREATE TRIGGER unrelated AFTER UPDATE ON account_clock "
                       "BEGIN DELETE FROM accounts; END")
            db.commit()
        self.reject_without_changes()

    def test_new_database_is_marked_and_reopens(self):
        store = self.open_store()
        account = store.register("first", PASSWORD)
        login = store.login("first", PASSWORD)
        self.assertEqual(self.open_store().account_for(login.token), account)
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(db.execute("PRAGMA application_id").fetchone()[0], APPLICATION_ID)

    def test_exact_unmarked_v2_preserves_account_session_and_budget(self):
        store = self.open_store()
        account = store.register("first", PASSWORD)
        login = store.login("first", PASSWORD)
        with closing(sqlite3.connect(self.path)) as db:
            db.execute("PRAGMA application_id = 0")
        reopened = self.open_store()
        self.assertEqual(reopened.account_for(login.token), account)
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(db.execute("PRAGMA application_id").fetchone()[0], APPLICATION_ID)
            self.assertEqual(db.execute("SELECT attempts FROM credential_attempts WHERE operation = 'login'").fetchone()[0], 1)

    def test_exact_unmarked_v1_preserves_account_and_budget_but_revokes_session(self):
        store = self.open_store()
        account = store.register("first", PASSWORD)
        login = store.login("first", PASSWORD)
        with closing(sqlite3.connect(self.path)) as db:
            db.execute("DROP TABLE account_clock")
            db.execute("PRAGMA user_version = 1")
            db.execute("PRAGMA application_id = 0")
            db.commit()
        reopened = self.open_store()
        self.assertIsNone(reopened.account_for(login.token))
        self.assertEqual(reopened.login("first", PASSWORD).account, account)
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(db.execute("PRAGMA application_id").fetchone()[0], APPLICATION_ID)
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 2)
            self.assertEqual(db.execute("SELECT attempts FROM credential_attempts WHERE operation = 'login'").fetchone()[0], 2)
