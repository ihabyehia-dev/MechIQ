"""Synthetic local account records; no real credentials or HTTP services."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from contextlib import closing
from unittest.mock import patch

from mechiq.accounts import AccountError, AccountStore, RateLimited


PASSWORD = "synthetic password 123"


class AccountStoreTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "accounts.sqlite3"
        self.now = 1000
        self.store = AccountStore(self.path, clock=lambda: self.now)

    def test_registration_and_sessions_survive_reopening(self):
        account = self.store.register("Example.User", PASSWORD)
        login = self.store.login("EXAMPLE.USER", PASSWORD)
        reopened = AccountStore(self.path, clock=lambda: self.now)
        self.assertEqual(account, login.account)
        self.assertEqual(reopened.account_for(login.token), account)
        self.assertNotIn(login.token, repr(login))
        reopened.logout(login.token)
        self.assertIsNone(self.store.account_for(login.token))
        reopened.logout(login.token)

    def test_credentials_are_salted_and_tokens_are_not_stored_raw(self):
        first = self.store.register("first", PASSWORD)
        self.store.register("second", PASSWORD)
        login = self.store.login("first", PASSWORD)
        with closing(sqlite3.connect(self.path)) as db:
            rows = db.execute("SELECT salt, password_hash FROM accounts ORDER BY id").fetchall()
            self.assertNotEqual(rows[0][0], rows[1][0])
            self.assertNotEqual(rows[0][1], rows[1][1])
            self.assertEqual([len(v) for v in rows[0]], [16, 32])
            self.assertEqual(db.execute("SELECT token_hash, account_id FROM account_sessions").fetchone(),
                             (hashlib.sha256(login.token.encode("ascii")).digest(), first.id))
        self.assertNotIn(PASSWORD.encode(), self.path.read_bytes())
        self.assertNotIn(login.token.encode(), self.path.read_bytes())

    def test_login_failure_and_duplicate_registration(self):
        self.store.register("first", PASSWORD)
        with self.assertRaises(AccountError):
            self.store.register("FIRST", "another synthetic password")
        for user, password in (("first", "wrong synthetic password"), ("unknown", PASSWORD)):
            with self.subTest(user=user), self.assertRaisesRegex(AccountError, "Invalid username or password"):
                self.store.login(user, password)
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM account_sessions").fetchone()[0], 0)

    def test_invalid_credentials_and_tokens(self):
        for user, password in (("x", PASSWORD), ("x' OR 1=1", PASSWORD), ("first", "short"),
                               ("first", "x" * 129), ("first", "x" * 15 + "\ud800")):
            with self.subTest(user=user), self.assertRaises(AccountError):
                self.store.register(user, password)
        for token in (None, 123, "x", "!" * 43):
            self.assertIsNone(self.store.account_for(token))
            self.store.logout(token)

    def test_session_expiry_and_independent_logout(self):
        self.store.register("first", PASSWORD)
        one = self.store.login("first", PASSWORD)
        two = self.store.login("first", PASSWORD)
        self.assertNotEqual(one.token, two.token)
        self.store.logout(one.token)
        self.assertIsNone(self.store.account_for(one.token))
        for _ in range(31):
            self.now += 900
            self.assertEqual(self.store.account_for(two.token), two.account)
        self.now += 899
        self.assertEqual(self.store.account_for(two.token), two.account)
        self.now += 1
        self.assertIsNone(self.store.account_for(two.token))
        self.store.login("first", PASSWORD)
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM account_sessions").fetchone()[0], 1)

    def test_attempt_budget_is_shared_and_persistent(self):
        # Cheap derivation only here: budget accounting is independent of scrypt.
        with patch("mechiq.accounts._derive", return_value=b"x" * 32) as derive:
            for _ in range(10):
                with self.assertRaisesRegex(AccountError, "Invalid username or password"):
                    self.store.login("unknown", PASSWORD)
            other = AccountStore(self.path, clock=lambda: self.now)
            with self.assertRaises(RateLimited):
                other.login("different", PASSWORD)
            self.assertEqual(derive.call_count, 10)
            self.now += 60
            with self.assertRaisesRegex(AccountError, "Invalid username or password"):
                other.login("unknown", PASSWORD)
            self.assertEqual(derive.call_count, 11)

    def test_concurrent_duplicate_registration_creates_one_account(self):
        def register(_):
            try:
                return self.store.register("first", PASSWORD)
            except AccountError:
                return None
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(register, range(2)))
        self.assertEqual(sum(result is not None for result in results), 1)

    def test_unknown_database_version_is_not_overwritten(self):
        with closing(sqlite3.connect(self.path)) as db:
            db.execute("PRAGMA user_version = 99")
        with self.assertRaisesRegex(AccountError, "Unsupported"):
            AccountStore(self.path)
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 99)

    def test_expired_session_cannot_reappear_after_clock_rollback(self):
        self.store.register("first", PASSWORD)
        first = self.store.login("first", PASSWORD)
        self.now += 60
        second = self.store.login("first", PASSWORD)
        for _ in range(31):
            self.now += 900
            self.assertEqual(self.store.account_for(first.token), first.account)
            self.assertEqual(self.store.account_for(second.token), second.account)
        self.now += 840
        self.assertIsNone(self.store.account_for(first.token))
        self.assertEqual(self.store.account_for(second.token), second.account)
        self.now -= 1
        other = AccountStore(self.path, clock=lambda: self.now)
        self.assertIsNone(other.account_for(first.token))
        self.assertIsNone(other.account_for(second.token))
        self.now += 1
        self.assertIsNone(self.store.account_for(second.token))
        fresh = self.store.login("first", PASSWORD)
        self.assertEqual(other.account_for(fresh.token), fresh.account)

    def test_rollback_during_login_commits_revocation(self):
        self.store.register("first", PASSWORD)
        first = self.store.login("first", PASSWORD)
        from mechiq.accounts import _derive

        def rollback(password, salt):
            self.now -= 1
            return _derive(password, salt)

        with patch("mechiq.accounts._derive", side_effect=rollback):
            with self.assertRaises(RateLimited):
                self.store.login("first", PASSWORD)
        self.now += 1
        self.assertIsNone(self.store.account_for(first.token))

    def test_rollback_does_not_reset_persistent_attempt_budget(self):
        with patch("mechiq.accounts._derive", return_value=b"x" * 32) as derive:
            for _ in range(10):
                with self.assertRaises(AccountError):
                    self.store.login("unknown", PASSWORD)
            self.now += 30
            with self.assertRaises(RateLimited):
                self.store.login("unknown", PASSWORD)
            self.now -= 31
            other = AccountStore(self.path, clock=lambda: self.now)
            with self.assertRaises(RateLimited):
                other.login("unknown", PASSWORD)
            self.now += 31
            with self.assertRaises(RateLimited):
                other.login("unknown", PASSWORD)
            self.assertEqual(derive.call_count, 10)
            self.now += 30
            with self.assertRaisesRegex(AccountError, "Invalid username or password"):
                other.login("unknown", PASSWORD)
            self.assertEqual(derive.call_count, 11)

    def test_v1_migration_preserves_accounts_and_revokes_legacy_sessions(self):
        account = self.store.register("first", PASSWORD)
        old = self.store.login("first", PASSWORD)
        with closing(sqlite3.connect(self.path)) as db:
            db.execute("DROP TABLE account_clock")
            db.execute("PRAGMA user_version = 1")
            db.commit()
        migrated = AccountStore(self.path, clock=lambda: self.now)
        self.assertIsNone(migrated.account_for(old.token))
        self.assertEqual(migrated.login("first", PASSWORD).account, account)
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 3)
            self.assertEqual(db.execute("SELECT attempts FROM credential_attempts WHERE operation = 'login'").fetchone()[0], 2)

    def test_idle_expiry_is_per_session_and_persists_across_reopen(self):
        account = self.store.register("first", PASSWORD)
        inactive = self.store.login("first", PASSWORD)
        active = self.store.login("first", PASSWORD)
        self.now += 1799
        self.assertEqual(self.store.account_for(active.token), account)
        self.now += 1
        reopened = AccountStore(self.path, clock=lambda: self.now)
        self.assertIsNone(reopened.account_for(inactive.token))
        self.assertEqual(reopened.account_for(active.token), account)
        self.now += 1800
        self.assertIsNone(reopened.account_for(active.token))
        self.now -= 1
        self.assertIsNone(self.store.account_for(active.token))

    def test_v2_migration_preserves_accounts_and_revokes_sessions(self):
        account = self.store.register("first", PASSWORD)
        old = self.store.login("first", PASSWORD)
        with closing(sqlite3.connect(self.path)) as db:
            db.execute("DROP INDEX account_session_idle_expiry")
            db.execute("ALTER TABLE account_sessions DROP COLUMN idle_expires_at")
            db.execute("PRAGMA user_version = 2")
            db.commit()
        migrated = AccountStore(self.path, clock=lambda: self.now)
        self.assertIsNone(migrated.account_for(old.token))
        self.assertEqual(migrated.login("first", PASSWORD).account, account)
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 3)
            self.assertEqual(db.execute("SELECT attempts FROM credential_attempts WHERE operation = 'login'").fetchone()[0], 2)
