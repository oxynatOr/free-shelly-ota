"""Tasmota's release images: download with checksum, cache, the bootloader out of factory.bin, and the package."""

import hashlib
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from shelly_ota import tasmota, tasmota_release  # noqa: E402
from shelly_ota.builder import OtaError  # noqa: E402
from test_tasmota import make_image, make_official, profile  # noqa: E402

URL = "https://github.com/arendst/Tasmota/releases/download/v16.0.0/"
ENV = "tasmota32c6"


class Release:
    """A stand-in for GitHub: the release listing and the two files."""

    def __init__(self, digest=True, tamper=False, host=URL):
        boot = make_image(size_freq=0x20, fill=0x66)
        self.boot = boot
        app = make_image(app=True, data_len=8000, fill=0x55)
        self.files = {f"{ENV}.bin": app, f"{ENV}.factory.bin": boot + b"\xff" * 100 + app}
        self.assets = [{"name": n, "browser_download_url": host + n,
                        "digest": ("sha256:" + hashlib.sha256(d).hexdigest()) if digest else None} for n, d in self.files.items()]
        self.tamper, self.calls = tamper, []

    def get(self, url, timeout=60, headers=None):
        self.calls.append(url)
        if url == tasmota_release.RELEASE_API.format(tag="v16.0.0"):
            return json.dumps({"assets": self.assets}).encode()
        data = self.files[url.rsplit("/", 1)[1]]
        return data[:-1] + b"x" if self.tamper else data


class FetchTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def fetch(self, release, **kw):
        return tasmota_release.fetch(ENV, "v16.0.0", cache_dir=self.tmp, get=release.get, **kw)

    def test_downloads_once_and_takes_the_bootloader_from_the_factory_image(self):
        release = Release()
        images = self.fetch(release, download=True)
        self.assertEqual(images.bootloader.read_bytes(), release.boot)
        self.assertEqual(images.app.read_bytes(), release.files[f"{ENV}.bin"])
        calls = len(release.calls)
        self.fetch(release)                       # from the cache, no --download needed
        self.assertEqual(len(release.calls), calls)

    def test_without_download_nothing_is_fetched(self):
        release = Release()
        with self.assertRaisesRegex(OtaError, "--download"):
            self.fetch(release)
        self.assertEqual(release.calls, [])

    def test_a_wrong_checksum_is_refused_and_not_kept(self):
        with self.assertRaisesRegex(OtaError, "SHA-256"):
            self.fetch(Release(tamper=True), download=True)
        self.assertEqual(list(self.tmp.rglob("*.bin")), [])

    def test_files_without_a_digest_or_from_elsewhere_are_not_taken(self):
        for release in (Release(digest=False), Release(host="https://example.org/")):
            with self.assertRaisesRegex(OtaError, "lists no file"):
                self.fetch(release, download=True)

    def test_a_changed_cache_file_is_not_used(self):
        release = Release()
        images = self.fetch(release, download=True)
        images.app.write_bytes(b"something else")
        with self.assertRaisesRegex(OtaError, "--download"):
            self.fetch(release)

    def test_only_release_tags(self):
        for bad in ("16.0.0", "v16", "v16.0.0/../..", "development"):
            with self.assertRaises(OtaError, msg=bad):
                tasmota_release.check_tag(bad)

    def test_a_factory_image_without_a_bootloader_is_refused(self):
        for bad in (b"", b"\x00" * 64, make_image()[:200]):
            with self.assertRaises(OtaError):
                tasmota_release.bootloader_of(bad)

    def test_the_package_says_that_no_wifi_is_set(self):
        images = self.fetch(Release(), download=True)
        official = self.tmp / "official.zip"
        make_official(official)
        result = tasmota.build(profile(), images.app, images.bootloader, official, self.tmp / "out.zip", release="v16.0.0")
        self.assertTrue(any("no Wi-Fi is set" in w for w in result.warnings), result.warnings)
        self.assertFalse(any("Credentials were not checked" in w for w in result.warnings))
        self.assertEqual(result.options["release"], "v16.0.0")


if __name__ == "__main__":
    unittest.main()
