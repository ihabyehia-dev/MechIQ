"""Explicit, one-time installation of licensed public photographs.

No vehicle data, search terms or chat messages leave the local app. The
installer contacts only Wikimedia's media host for fixed public filenames.
"""
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import hashlib
import json
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile
import time
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

CATALOG = json.loads(Path(__file__).with_name("makai_assets").joinpath("catalog.json").read_text(encoding="utf-8"))
PHOTO_CACHE = Path(".local") / "makai-photos"
PHOTOS = {p["id"]: p for p in CATALOG["photos"]}
MAX_PHOTO = 13 * 1024 * 1024
_HOST = "upload.wikimedia.org"
_REQUEST_INTERVAL = 3
_BACKOFF = (30, 60, 120)
_MAX_WAIT = 120


def urls(photo):
    filename = photo["file"].replace(" ", "_")
    digest = hashlib.md5(filename.encode("utf-8"), usedforsecurity=False).hexdigest()
    path = f"{digest[0]}/{digest[:2]}/{quote(filename, safe='')}"
    original = f"https://{_HOST}/wikipedia/commons/{path}"
    if photo["width"]:
        yield f"https://{_HOST}/wikipedia/commons/thumb/{path}/{photo['width']}px-{quote(filename, safe='')}"
    yield original


class WikimediaOnly(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        target = urlsplit(newurl)
        if target.scheme != "https" or target.netloc != _HOST:
            raise ValueError("Unexpected photo redirect.")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def valid_jpeg(data):
    return 4 <= len(data) <= MAX_PHOTO and data.startswith(b"\xff\xd8\xff") and data.endswith(b"\xff\xd9")


def photo_bytes(directory, photo_id):
    if photo_id not in PHOTOS:
        return None
    path = Path(directory) / (photo_id + ".jpg")
    try:
        with path.open("rb") as stream:
            data = stream.read(MAX_PHOTO + 1)
    except OSError:
        return None
    return data if valid_jpeg(data) else None


def retry_delay(header, attempt, *, now=None):
    """Honor Retry-After; return None rather than retry sooner than requested."""
    fallback = _BACKOFF[attempt]
    if header:
        try:
            seconds = int(header.strip())
            if seconds < 0:
                seconds = fallback
        except (ValueError, AttributeError):
            try:
                date = parsedate_to_datetime(header)
                if date.tzinfo is None:
                    date = date.replace(tzinfo=timezone.utc)
                seconds = (date - (now or datetime.now(timezone.utc))).total_seconds()
            except (ValueError, TypeError, OverflowError, AttributeError):
                seconds = fallback
        if seconds > _MAX_WAIT:
            return None
        return max(fallback, seconds)
    return fallback


def download_all(directory=PHOTO_CACHE, opener=None, *, sleep=time.sleep):
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    opener = opener or build_opener(WikimediaOnly())
    failed = []
    requested = False
    retries = 0
    for photo_id, photo in PHOTOS.items():
        if photo_bytes(directory, photo_id) is not None:
            print(f"Cached: {photo_id}", flush=True)
            continue
        installed = False
        for url in urls(photo):
            while True:
                if requested:
                    sleep(_REQUEST_INTERVAL)
                requested = True
                try:
                    req = Request(url, headers={
                        "User-Agent": "MAKAI-LocalPhotoInstaller/0.1 (https://github.com/ihabyehia-dev/MechIQ)",
                        "Accept": "image/jpeg",
                    })
                    with opener.open(req, timeout=15) as response:
                        if response.headers.get_content_type() != "image/jpeg":
                            raise ValueError("Unexpected photo format.")
                        data = response.read(MAX_PHOTO + 1)
                    if not valid_jpeg(data):
                        raise ValueError("Invalid or oversized JPEG.")
                    target = directory / (photo_id + ".jpg")
                    temporary = None
                    try:
                        # Use a private file in the same directory for atomic
                        # replacement, even when two installers run at once.
                        with NamedTemporaryFile(dir=directory, prefix=f".{photo_id}-",
                                                suffix=".tmp", delete=False) as stream:
                            temporary = Path(stream.name)
                            stream.write(data)
                        try:
                            temporary.replace(target)
                        except PermissionError:
                            # Windows can deny replacement while another installer
                            # or reader holds the target. Accept only a cache entry
                            # that passes the same validation as an existing photo.
                            for attempt in range(3):
                                if photo_bytes(directory, photo_id) is not None:
                                    break
                                if attempt < 2:
                                    sleep(0.05)
                            else:
                                raise
                    finally:
                        if temporary is not None:
                            temporary.unlink(missing_ok=True)
                    print(f"Installed: {photo_id}", flush=True)
                    installed = True
                    break
                except HTTPError as exc:
                    if exc.code == 429:
                        delay = (retry_delay(exc.headers.get("Retry-After") if exc.headers else None, retries)
                                 if retries < len(_BACKOFF) else None)
                        exc.close()
                        if delay is None:
                            print("Rate-limit retry budget exceeded or server requested a longer wait. "
                                  "Existing photos are retained; retry later.", flush=True)
                            return [key for key in PHOTOS if photo_bytes(directory, key) is None]
                        retries += 1
                        print(f"Wikimedia rate limit: waiting {delay:.0f} seconds before retry.", flush=True)
                        sleep(delay)
                        continue
                    print(f"{photo_id}: HTTP {exc.code}", flush=True)
                    exc.close()
                    break
                except (URLError, OSError, ValueError) as exc:
                    print(f"{photo_id}: {exc}", flush=True)
                    break
            if installed:
                break
        if not installed:
            failed.append(photo_id)
    return failed


def main():
    failed = download_all()
    if failed:
        print("Photos unavailable: " + ", ".join(failed), flush=True)
        return 1
    print(f"Installed all {len(PHOTOS)} licensed photographs.", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
