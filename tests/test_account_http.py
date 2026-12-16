"""Synthetic credentials only; exercise the real SQLite account service."""
from email.message import Message
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from mechiq.account_http import AccountHTTP, open_private_store
from mechiq.accounts import AccountError, AccountStore


HOST = "127.0.0.1:8765"
CREDENTIALS = {"username": "synthetic.user", "password": "synthetic test password 123"}


def headers(*, origin="http://" + HOST, csrf="1", token=None):
    result = Message()
    result["Host"] = HOST
    if origin is not None:
        result["Origin"] = origin
    if csrf is not None:
        result["X-MAKINA-CSRF"] = csrf
    if token is not None:
        result["Authorization"] = "Bearer " + token
    return result


class AccountHTTPTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "accounts.sqlite3"
        self.now = 1000
        self.store = AccountStore(self.path, clock=lambda: self.now)
        self.api = AccountHTTP(self.store)

    def call(self, route, data=None, *, request_headers=None):
        return self.api.handle("/api/account/" + route,
                               headers() if request_headers is None else request_headers,
                               {} if data is None else data, HOST)

    def test_real_registration_login_profile_logout(self):
        status, data = self.call("register", CREDENTIALS)
        self.assertEqual((status, data), (201, {"account": {"username": "synthetic.user"}}))
        status, data = self.call("login", CREDENTIALS)
        self.assertEqual(status, 200)
        token = data["token"]
        self.assertEqual(len(token), 43)
        auth = headers(token=token)
        self.assertEqual(self.call("me", request_headers=auth), (200, {"account": data["account"]}))
        self.assertEqual(self.call("logout", request_headers=auth), (200, {"logged_out": True}))
        self.assertEqual(self.call("me", request_headers=auth)[0], 401)

    def test_origin_and_custom_header_required_before_hashing(self):
        invalid = [headers(origin=None), headers(origin="null"), headers(origin="http://evil.example"),
                   headers(origin="http://127.0.0.1:9999"), headers(csrf=None), headers(csrf="0")]
        duplicate = headers()
        duplicate["Origin"] = "http://" + HOST
        invalid.append(duplicate)
        duplicate = headers()
        duplicate["X-MAKINA-CSRF"] = "1"
        invalid.append(duplicate)
        with patch.object(self.store, "register") as register:
            for request in invalid:
                self.assertEqual(self.call("register", CREDENTIALS, request_headers=request)[0], 403)
            register.assert_not_called()

    def test_credentials_never_accepted_as_cookie_or_body_token(self):
        self.call("register", CREDENTIALS)
        _, result = self.call("login", CREDENTIALS)
        token = result["token"]
        cookie = headers()
        cookie["Cookie"] = "session=" + token
        self.assertEqual(self.call("me", request_headers=cookie)[0], 401)
        self.assertEqual(self.call("me", {"token": token})[0], 400)
        duplicate = headers(token=token)
        duplicate["Authorization"] = "Bearer " + token
        self.assertEqual(self.call("me", request_headers=duplicate)[0], 401)
        self.assertEqual(self.call("login", CREDENTIALS, request_headers=headers(token=token))[0], 400)
        self.assertEqual(self.call("me", request_headers=headers(token="bad"))[0], 401)

    def test_credential_budget_and_busy_slots(self):
        with patch("mechiq.accounts._derive", return_value=b"x" * 32):
            for _ in range(10):
                self.assertEqual(self.call("login", CREDENTIALS)[0], 401)
            self.assertEqual(self.call("login", CREDENTIALS)[0], 429)
        self.assertTrue(self.api._credential_slots.acquire(blocking=False))
        self.assertTrue(self.api._credential_slots.acquire(blocking=False))
        try:
            with patch.object(self.store, "register") as register:
                self.assertEqual(self.call("register", CREDENTIALS)[0], 429)
                register.assert_not_called()
        finally:
            self.api._credential_slots.release()
            self.api._credential_slots.release()

    def test_storage_errors_are_not_exposed_and_slots_are_released(self):
        with patch.object(self.store, "register", side_effect=sqlite3.OperationalError("private database path")):
            for _ in range(3):
                status, result = self.call("register", CREDENTIALS)
                self.assertEqual(status, 503)
                self.assertNotIn("private database path", str(result))
        self.assertEqual(self.call("register", CREDENTIALS)[0], 201)

    def test_private_store_rejects_public_directory_and_file(self):
        if os.name != "posix":
            self.skipTest("POSIX mode checks; Windows requires operator ACLs")
        self.path.parent.chmod(0o755)
        try:
            with self.assertRaises(AccountError):
                open_private_store(self.path)
        finally:
            self.path.parent.chmod(0o700)
        self.path.chmod(0o644)
        with self.assertRaises(AccountError):
            open_private_store(self.path)
        self.path.chmod(0o600)
        self.assertEqual(open_private_store(self.path).path, self.path)

    def test_private_store_rejects_existing_directory(self):
        with self.assertRaises(AccountError):
            open_private_store(self.path.parent)
