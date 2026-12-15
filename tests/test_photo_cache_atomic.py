"""Exercise cache installation using synthetic bytes and no network access."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier
import unittest
from unittest.mock import MagicMock, Mock, patch

from mechiq.makai_photos import PHOTOS, download_all, photo_bytes


_PHOTO = {"synthetic": {"file": "Synthetic.jpg", "width": 0}}
_FIRST = b"\xff\xd8\xff\x01\xff\xd9"
_SECOND = b"\xff\xd8\xff\x02\xff\xd9"


def _opener(data):
    opener = MagicMock()
    response = opener.open.return_value.__enter__.return_value
    response.headers.get_content_type.return_value = "image/jpeg"
    response.read.return_value = data
    return opener


class PhotoCacheAtomicTests(unittest.TestCase):
    def test_concurrent_installers_do_not_share_temporary_paths(self):
        barrier = Barrier(2)
        original_replace = Path.replace

        def synchronized_replace(path, target):
            barrier.wait(timeout=5)
            return original_replace(path, target)

        with TemporaryDirectory() as folder, patch.dict(PHOTOS, _PHOTO, clear=True):
            with patch.object(Path, "replace", synchronized_replace):
                with ThreadPoolExecutor(max_workers=2) as pool:
                    first = pool.submit(download_all, folder, _opener(_FIRST), sleep=Mock())
                    second = pool.submit(download_all, folder, _opener(_SECOND), sleep=Mock())
                    self.assertEqual([first.result(timeout=10), second.result(timeout=10)], [[], []])
            self.assertIn(photo_bytes(folder, "synthetic"), (_FIRST, _SECOND))
            self.assertEqual(sorted(p.name for p in Path(folder).iterdir()), ["synthetic.jpg"])

    def test_failed_replace_cleans_only_its_own_temporary_file(self):
        with TemporaryDirectory() as folder, patch.dict(PHOTOS, _PHOTO, clear=True):
            directory = Path(folder)
            unrelated = directory / "synthetic.tmp"
            unrelated.write_bytes(b"unrelated data")
            with patch.object(Path, "replace", side_effect=OSError("synthetic failure")):
                self.assertEqual(download_all(folder, _opener(_FIRST), sleep=Mock()), ["synthetic"])
            self.assertEqual(unrelated.read_bytes(), b"unrelated data")
            self.assertIsNone(photo_bytes(folder, "synthetic"))
            self.assertEqual(sorted(p.name for p in directory.iterdir()), ["synthetic.tmp"])
