import json
import unittest
from threading import Event
from unittest.mock import patch

from mechiq.mech_search import BraveSearchProvider, SearchError, minimize_query, public_url


class Response:
    def __init__(self, payload=None, status=200, raw=None):
        self.status = status
        self.raw = json.dumps(payload).encode() if raw is None else raw

    def read(self, limit):
        return self.raw[:limit]


class Connection:
    def __init__(self, response):
        self.response = response
        self.requests = []
        self.closed = False

    def request(self, *args, **kwargs):
        self.requests.append((args, kwargs))

    def getresponse(self):
        return self.response

    def close(self):
        self.closed = True


class SearchTests(unittest.TestCase):
    def setUp(self):
        self.provider = BraveSearchProvider("synthetic-test-key")

    def invoke(self, payload=None, status=200, raw=None):
        connection = Connection(Response(payload, status, raw))
        with patch("mechiq.mech_search.http.client.HTTPSConnection", return_value=connection) as factory:
            result = self.provider.search("2015 Toyota Corolla Lebanon recalls")
        factory.assert_called_once_with("api.search.brave.com", timeout=10)
        self.assertTrue(connection.closed)
        return result, connection

    def test_bounded_sources_have_public_metadata_and_stable_ids(self):
        item = {"url": "https://www.toyota.com/recalls#details", "title": "Toyota <b>recalls</b>",
                "description": "Check <strong>official</strong> eligibility.",
                "extra_snippets": ["Market and VIN eligibility differ.", "Check <strong>official</strong> eligibility."]}
        result, connection = self.invoke({"web": {"results": [item, item]}})
        self.assertEqual(len(result), 1)
        source = result[0]
        self.assertEqual(source.url, "https://www.toyota.com/recalls")
        self.assertEqual(source.title, "Toyota recalls")
        self.assertNotIn("<", source.content)
        self.assertEqual(source.kind, "search_snippet")
        self.assertNotIn("content", source.public())
        self.assertIn("retrieved_at", source.public())
        self.assertTrue(source.id.startswith("src_"))
        again, _ = self.invoke({"web": {"results": [item]}})
        self.assertEqual(source.id, again[0].id)
        args, kwargs = connection.requests[0]
        self.assertEqual(args[0], "GET")
        self.assertIn("country=ALL", args[1])
        self.assertIn("count=5", args[1])
        self.assertEqual(kwargs["headers"]["X-Subscription-Token"], "synthetic-test-key")

    def test_invalid_and_private_links_never_become_sources(self):
        blocked = ["javascript:alert(1)", "data:text/html,hi", "file:///tmp/x",
                   "http://localhost/x", "http://127.0.0.1/x", "https://10.0.0.1/",
                   "https://169.254.169.254/", "https://172.16.4.5/", "https://192.168.1.2/",
                   "http://[::1]/", "http://2130706433/", "http://127.1/", "https://router.local/",
                   "http://0x7f.0.0.1/admin", "http://0x7f.1/admin", "http://0x7f.0x1/admin",
                   "https://a:password@example.com/", "https://example.com:11434/",
                   "https://example.com/\nsecret", "https://example.com\\@127.0.0.1/", "//example.com/"]
        for value in blocked:
            with self.subTest(value=value):
                self.assertIsNone(public_url(value))
        result, _ = self.invoke({"web": {"results": [{"url": x, "title": "x", "description": "x"} for x in blocked]}})
        self.assertEqual(result, [])

    def test_query_minimizes_identifiers_preserves_vehicle_qualifiers(self):
        query = minimize_query("Search 2015 Toyota Corolla in Lebanon VIN: 1HGCM82633A004352 email me a@example.com phone +961 71 123 456")
        self.assertIn("2015 Toyota Corolla in Lebanon", query)
        for private in ("1HGCM82633A004352", "a@example.com", "123 456"):
            self.assertNotIn(private, query)
        self.assertLessEqual(len(minimize_query("car " * 1000)), 600)
        self.assertIn("2012-2015", minimize_query("Compare BMW engines from 2012-2015"))
        self.assertIn("2012 2015", minimize_query("2012 2015 Toyota Camry recall"))
        self.assertNotIn("AB12345", minimize_query("My plate AB12345: latest Toyota recalls"))
        for invalid in (None, "", " ", 42):
            with self.assertRaises(SearchError):
                minimize_query(invalid)

    def test_absent_and_unusable_results_are_honest_empty_results(self):
        for payload in ({}, {"web": {}}, {"web": {"results": []}},
                        {"web": {"results": [None, {"url": "https://example.com/"}]}}):
            result, _ = self.invoke(payload)
            self.assertEqual(result, [])

    def test_provider_failures_do_not_expose_keys_or_response_bodies(self):
        for status in (301, 401, 403, 422, 429, 500):
            connection = Connection(Response(status=status, raw=b"sensitive provider details"))
            with patch("mechiq.mech_search.http.client.HTTPSConnection", return_value=connection) as factory:
                with self.assertRaises(SearchError) as caught:
                    self.provider.search("car recalls")
            factory.assert_called_once()
            self.assertTrue(connection.closed)
            self.assertNotIn("sensitive", str(caught.exception))
            self.assertNotIn("synthetic-test-key", str(caught.exception))

    def test_only_transient_gateway_failures_retry_once(self):
        first = Connection(Response(status=503))
        second = Connection(Response({"web": {"results": []}}))
        with patch("mechiq.mech_search.http.client.HTTPSConnection", side_effect=[first, second]) as factory:
            self.assertEqual(self.provider.search("car recalls"), [])
        self.assertEqual(factory.call_count, 2)
        self.assertTrue(first.closed and second.closed)

    def test_invalid_json_schema_and_size_are_rejected(self):
        for raw in (b"not json", b"[]", b'{"web": []}', b'{"web":{"results":1}}',
                    b" " * (self.provider.MAX_RESPONSE + 1)):
            with self.assertRaises(SearchError):
                self.invoke(raw=raw)

    def test_no_key_or_header_injection_is_accepted(self):
        for key in ("", None, "\r\nAuthorization: x", "a" * 513):
            with self.assertRaises(ValueError):
                BraveSearchProvider(key)

    def test_cancelled_search_does_not_make_network_requests(self):
        cancelled = Event()
        cancelled.set()
        with patch("mechiq.mech_search.http.client.HTTPSConnection") as connection:
            with self.assertRaises(SearchError):
                self.provider.search_cancellable("car recalls", cancelled)
            connection.assert_not_called()


if __name__ == "__main__":
    unittest.main()
