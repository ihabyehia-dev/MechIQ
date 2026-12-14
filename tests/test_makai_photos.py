import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock

from mechiq.makai_photos import CATALOG, PHOTOS, download_all, photo_bytes, urls, valid_jpeg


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
            self.assertEqual(download_all(folder, opener), [])
            self.assertEqual(opener.open.call_count, len(PHOTOS))
            opener.reset_mock()
            self.assertEqual(download_all(folder, opener), [])
            opener.open.assert_not_called()
