import json
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from mechiq.mech_search import BraveSearchProvider, SearchError, public_url


class SearchUnicodeTests(unittest.TestCase):
    def setUp(self):
        self.provider = BraveSearchProvider("synthetic-test-key")

    def invoke(self, items, query="car recalls"):
        with patch("mechiq.mech_search.http.client.HTTPSConnection") as factory:
            connection = factory.return_value
            response = connection.getresponse.return_value
            response.status = 200
            response.read.return_value = json.dumps({"web": {"results": items}}).encode("utf-8")
            result = self.provider.search(query)
            connection.close.assert_called_once()
            return result, connection.request.call_args.args[1]

    def test_invalid_url_cannot_abort_other_results(self):
        valid = {"url": "https://example.com/recalls", "title": "Recalls", "description": "Check eligibility."}
        invalid = dict(valid, url="https://example.com/\ud800")
        self.assertIsNone(public_url(invalid["url"]))
        sources, _ = self.invoke([invalid, valid])
        self.assertEqual([source.url for source in sources], [valid["url"]])

    def test_malformed_text_fields_are_not_retained(self):
        item = {"url": "https://example.com/recalls", "title": "Recalls", "description": "Valid snippet"}
        invalid_title = dict(item, url="https://example.com/bad", title="Bad \udfff")
        item["extra_snippets"] = ["Invalid \ud800", "Valid extra"]
        sources, _ = self.invoke([invalid_title, item])
        self.assertEqual(len(sources), 1)
        self.assertEqual(sources[0].content, "Valid snippet\nValid extra")
        sources[0].content.encode("utf-8")

    def test_malformed_query_fails_before_network_request(self):
        with patch("mechiq.mech_search.http.client.HTTPSConnection") as factory:
            with self.assertRaises(SearchError):
                self.provider.search("car \ud800 recalls")
            factory.assert_not_called()

    def test_valid_multilingual_text_and_url_are_preserved(self):
        query = "\u0633\u064a\u0627\u0631\u0629 \U0001f697"
        item = {"url": "https://example.com/\u0633\u064a\u0627\u0631\u0629",
                "title": query, "description": query}
        sources, path = self.invoke([item], query)
        self.assertEqual(parse_qs(urlsplit(path).query)["q"], [query])
        self.assertEqual(sources[0].url, item["url"])
        self.assertEqual(sources[0].title, query)
        self.assertEqual(sources[0].content, query)
