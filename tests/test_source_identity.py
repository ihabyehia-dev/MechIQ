"""Regression coverage for unambiguous provider citation identities."""
from dataclasses import replace
from threading import Event
from types import SimpleNamespace
import unittest

from mechiq.mech_chat import ChatService
from mechiq.mech_search import Source


FIRST = Source("src_first", "First excerpt", "https://example.com/first",
               "First vehicle information", "2026-12-14T12:00:00+00:00")
OTHER = Source("src_other", "Other excerpt", "https://example.com/other",
               "Other vehicle information", "2026-12-14T12:00:00+00:00")


class SourceIdentityTests(unittest.TestCase):
    def search(self, sources):
        # Isolate provider output validation from session state and live HTTP.
        service = SimpleNamespace(
            _check=lambda *args: None,
            search_provider=SimpleNamespace(search=lambda query: sources),
        )
        result, status, _ = ChatService._search(
            service, "vehicle information", None, None,
            SimpleNamespace(cancelled=Event()),
        )
        return result, status

    def test_conflicting_id_different_urls_is_removed_entirely(self):
        conflict = replace(FIRST, url="https://example.com/conflict")
        for sources in ([FIRST, conflict, OTHER], [conflict, FIRST, OTHER]):
            with self.subTest(sources=sources):
                self.assertEqual(self.search(sources), ([OTHER], "retrieved"))

    def test_same_url_with_conflicting_excerpt_is_not_a_valid_identity(self):
        conflict = replace(FIRST, content="Conflicting vehicle information")
        self.assertEqual(self.search([FIRST, conflict]), ([], "no_results"))

    def test_identical_duplicates_and_duplicate_urls_are_deduplicated(self):
        duplicate_url = replace(FIRST, id="src_alias")
        self.assertEqual(self.search([FIRST, FIRST, duplicate_url, OTHER]),
                         ([FIRST, OTHER], "retrieved"))

    def test_conflict_does_not_hide_an_unambiguous_identity_for_same_url(self):
        conflict = replace(FIRST, url=OTHER.url)
        alias = replace(FIRST, id="src_alias")
        self.assertEqual(self.search([FIRST, conflict, alias, OTHER]),
                         ([alias, OTHER], "retrieved"))

    def test_invalid_link_does_not_poison_a_valid_identity(self):
        invalid = replace(FIRST, url="javascript:alert(1)")
        self.assertEqual(self.search([invalid, FIRST]), ([FIRST], "retrieved"))


if __name__ == "__main__":
    unittest.main()
