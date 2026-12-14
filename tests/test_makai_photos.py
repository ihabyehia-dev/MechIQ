from datetime import datetime, timezone
from email.message import Message
from io import BytesIO
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, Mock, patch
from urllib.error import HTTPError

from mechiq.makai_photos import CATALOG, PHOTOS, download_all, photo_bytes, retry_delay, urls, valid_jpeg


class PhotoTests(unittest.TestCase):
    def test_manifest_is_complete_and_attributed(self):
        ids = {p["id"] for p in CATALOG["products"]}
        self.assertEqual(len(ids), len(CATALOG["products"]))
        categories = {c["id"] for c in CATALOG["categories"]}
        for product in CATALOG["products"]:
            self.assertIn(product["category"], categories)
            self.assertIn(product["photo"], PHOTOS)
        for category in CATALOG["categories"]:
            self.assertIn(category["photo"], PHOTOS)
            self.assertTrue(any(p["category"] == category["id"] for p in CATALOG["products"]))
        for p in PHOTOS.values():
            self.assertTrue(p["author"] and p["license"] and p["alt"])
            self.assertTrue(p["source"].startswith("https://commons.wikimedia.org/wiki/File:"))
            for url in urls(p):
                self.assertTrue(url.startswith("https://upload.wikimedia.org/wikipedia/commons/"))

    def test_cache_rejects_unknown_ids_and_invalid_content(self):
        with tempfile.TemporaryDirectory() as folder:
            directory = Path(folder)
            (directory / "hero.jpg").write_bytes(b"<html>not a jpeg</html>")
            self.assertIsNone(photo_bytes(directory, "hero"))
            self.assertIsNone(photo_bytes(directory, "../hero"))
            data = b"\xff\xd8\xff\x00\xff\xd9"
            self.assertTrue(valid_jpeg(data))
            (directory / "hero.jpg").write_bytes(data)
            self.assertEqual(photo_bytes(directory, "hero"), data)

    def test_download_uses_fixed_manifest_and_reuses_cache(self):
        with tempfile.TemporaryDirectory() as folder:
            opener = MagicMock()
            response = opener.open.return_value.__enter__.return_value
            response.headers.get_content_type.return_value = "image/jpeg"
            response.read.return_value = b"\xff\xd8\xff\x00\xff\xd9"
            self.assertEqual(download_all(folder, opener, sleep=Mock()), [])
            self.assertEqual(opener.open.call_count, len(PHOTOS))
            opener.reset_mock()
            self.assertEqual(download_all(folder, opener, sleep=Mock()), [])
            opener.open.assert_not_called()

    def test_retry_after_honors_header_and_budget(self):
        now = datetime(2026, 1, 1, tzinfo=timezone.utc)
        self.assertEqual(retry_delay(None, 0), 30)
        self.assertEqual(retry_delay("invalid", 1), 60)
        self.assertEqual(retry_delay("75", 0), 75)
        self.assertEqual(retry_delay("Thu, 01 Jan 2026 00:01:15 GMT", 0, now=now), 75)
        self.assertIsNone(retry_delay("300", 0))
        self.assertEqual(retry_delay("0", 0), 30)

    def test_rate_limit_waits_and_retries_same_url(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(
                PHOTOS, {"hero": PHOTOS["hero"]}, clear=True):
            opener = MagicMock()
            response = MagicMock()
            response.__enter__.return_value.headers.get_content_type.return_value = "image/jpeg"
            response.__enter__.return_value.read.return_value = b"\xff\xd8\xff\x00\xff\xd9"
            headers = Message()
            headers["Retry-After"] = "75"
            opener.open.side_effect = [
                HTTPError("https://upload.wikimedia.org", 429, "Too many requests", headers, BytesIO()),
                response,
            ]
            sleeper = Mock()
            self.assertEqual(download_all(folder, opener, sleep=sleeper), [])
            self.assertEqual(opener.open.call_count, 2)
            self.assertEqual(opener.open.call_args_list[0].args[0].full_url,
                             opener.open.call_args_list[1].args[0].full_url)
            sleeper.assert_any_call(75)
            self.assertIsNotNone(photo_bytes(folder, "hero"))

    def test_long_retry_after_stops_without_another_request(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(
                PHOTOS, {"hero": PHOTOS["hero"]}, clear=True):
            headers = Message()
            headers["Retry-After"] = "300"
            opener = MagicMock()
            opener.open.side_effect = HTTPError(
                "https://upload.wikimedia.org", 429, "Too many requests", headers, BytesIO())
            sleeper = Mock()
            self.assertEqual(download_all(folder, opener, sleep=sleeper), ["hero"])
            opener.open.assert_called_once()
            sleeper.assert_not_called()

    def test_retries_are_bounded(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(
                PHOTOS, {"hero": PHOTOS["hero"]}, clear=True):
            opener = MagicMock()
            opener.open.side_effect = [
                HTTPError("https://upload.wikimedia.org", 429, "Too many requests",
                          Message(), BytesIO()) for _ in range(4)
            ]
            sleeper = Mock()
            self.assertEqual(download_all(folder, opener, sleep=sleeper), ["hero"])
            self.assertEqual(opener.open.call_count, 4)
            for delay in (30, 60, 120):
                sleeper.assert_any_call(delay)
