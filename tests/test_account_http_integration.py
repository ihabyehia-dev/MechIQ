"""Real loopback HTTP boundary tests using synthetic account credentials."""
from http.client import HTTPConnection
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
import unittest

from mechiq.accounts import AccountStore
from mechiq.makai_web import MakaiServer


CREDENTIALS = {"username": "synthetic.user", "password": "synthetic test password 123"}


class AccountIntegrationTests(unittest.TestCase):
    def start_server(self, enabled=True):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        store = AccountStore(Path(directory.name) / "accounts.sqlite3") if enabled else None
        server = MakaiServer(0, account_store=store)
        self.addCleanup(server.server_close)
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 5)
        self.addCleanup(server.shutdown)
        self.server = server

    def request(self, path, data=None, *, method="POST", extra=None):
        headers = {"Origin": "http://" + self.server.host,
                   "X-MAKINA-CSRF": "1", "Content-Type": "application/json"}
        for key, value in (extra or {}).items():
            if value is None:
                headers.pop(key, None)
            else:
                headers[key] = value
        body = None if method == "GET" else json.dumps(data if data is not None else {})
        connection = HTTPConnection("127.0.0.1", self.server.server_port, timeout=5)
        try:
            connection.request(method, path, body, headers)
            response = connection.getresponse()
            content = response.read()
            return response.status, dict(response.getheaders()), content
        finally:
            connection.close()

    def test_accounts_disabled_by_default(self):
        self.start_server(enabled=False)
        self.assertEqual(self.request("/api/account/register", CREDENTIALS)[0], 404)
        self.assertEqual(self.request("/api/health", method="GET")[0], 200)

    def test_real_account_roundtrip_and_cache_policy(self):
        self.start_server()
        self.assertEqual(self.request("/api/account/register", CREDENTIALS)[0], 201)
        status, headers, body = self.request("/api/account/login", CREDENTIALS)
        self.assertEqual(status, 200)
        self.assertEqual(headers["Cache-Control"], "no-store")
        self.assertNotIn("Set-Cookie", headers)
        token = json.loads(body)["token"]
        self.assertNotIn(CREDENTIALS["password"].encode(), body)
        auth = {"Authorization": "Bearer " + token}
        status, _, body = self.request("/api/account/me", extra=auth)
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body), {"account": {"username": "synthetic.user"}})
        self.assertEqual(self.request("/api/account/logout", extra=auth)[0], 200)
        self.assertEqual(self.request("/api/account/me", extra=auth)[0], 401)

    def test_account_routes_reject_invalid_boundary_requests(self):
        self.start_server()
        for extra in ({"Origin": None}, {"Origin": "http://127.0.0.1:1"},
                      {"X-MAKINA-CSRF": None}, {"Host": "evil.example"}):
            with self.subTest(extra=extra):
                self.assertEqual(self.request("/api/account/register", CREDENTIALS, extra=extra)[0], 403)
        self.assertEqual(self.request("/api/account/register", CREDENTIALS,
                                      extra={"Content-Type": "text/plain"})[0], 415)
        self.assertEqual(self.request("/api/account/login", method="GET")[0], 404)
        self.assertEqual(self.request("/api/account/login?token=synthetic", CREDENTIALS)[0], 404)
        self.assertEqual(self.request("/api/account/register", CREDENTIALS)[0], 201)
