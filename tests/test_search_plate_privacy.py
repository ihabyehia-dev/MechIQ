import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from mechiq.mech_search import BraveSearchProvider, SearchError, minimize_query


class PlatePrivacyTests(unittest.TestCase):
    def test_labelled_spaced_and_abbreviated_plate_numbers_are_removed(self):
        for label in ("plate AB 12345", "plate: AB 12345", "plate no. AB 12345",
                      "registration number AB 12345", "registration no. AB12345",
                      "plate no. 12345", "PLATE NO. AB-12345"):
            with self.subTest(label=label):
                self.assertEqual(minimize_query(f"2015 Toyota Corolla Lebanon {label}"),
                                 "2015 Toyota Corolla Lebanon")

    def test_grouped_digits_remain_subject_to_existing_phone_redaction(self):
        for identifier in ("plate 123456 7890", "plate AB 123456 7890"):
            with self.subTest(identifier=identifier):
                query = minimize_query(f"Toyota recalls {identifier}")
                self.assertIn("Toyota recalls", query)
                self.assertNotIn("123456", query)
                self.assertNotIn("7890", query)

    def test_identifier_only_query_is_rejected(self):
        with self.assertRaises(SearchError):
            minimize_query("plate no. AB 12345")

    def test_outbound_query_preserves_car_context_but_not_plate(self):
        provider = BraveSearchProvider("synthetic-test-key")
        with patch("mechiq.mech_search.http.client.HTTPSConnection") as factory:
            connection = factory.return_value
            connection.getresponse.return_value.status = 200
            connection.getresponse.return_value.read.return_value = b'{"web":{"results":[]}}'
            self.assertEqual(provider.search("2012-2015 Toyota Lebanon plate no. AB 12345 recalls"), [])
            path = connection.request.call_args.args[1]
            self.assertEqual(parse_qs(urlsplit(path).query)["q"],
                             ["2012-2015 Toyota Lebanon recalls"])


    def test_unicode_decimal_plates_are_removed_from_outbound_query(self):
        provider = BraveSearchProvider("synthetic-test-key")
        for digits in ("\u0661\u0662\u0663\u0664\u0665", "\u06f1\u06f2\u06f3\u06f4\u06f5"):
            for label in (f"plate {digits}", f"plate AB{digits}", f"plate: AB {digits}",
                          f"registration no. AB-{digits}"):
                with self.subTest(label=label):
                    with patch("mechiq.mech_search.http.client.HTTPSConnection") as factory:
                        connection = factory.return_value
                        connection.getresponse.return_value.status = 200
                        connection.getresponse.return_value.read.return_value = b'{"web":{"results":[]}}'
                        self.assertEqual(provider.search(f"2012-2015 Toyota Lebanon {label} recalls"), [])
                        path = connection.request.call_args.args[1]
                        self.assertEqual(parse_qs(urlsplit(path).query)["q"],
                                         ["2012-2015 Toyota Lebanon recalls"])

    def test_unlabelled_multilingual_context_is_preserved(self):
        query = "Toyota \u0662\u0660\u0661\u0665 \u0645\u0634\u0643\u0644\u0629 recalls"
        self.assertEqual(minimize_query(query), query)


if __name__ == "__main__":
    unittest.main()
