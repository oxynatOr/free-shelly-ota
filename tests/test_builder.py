"""Run from ShellyOTA/: python -m unittest discover tests"""

import json
import shutil
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from needs_fw import base_zip, needs_fw  # noqa: E402
from shelly_ota import builder, firmware, profile  # noqa: E402


def fake_app(size: int, chip_id: int = 5) -> bytes:
    """A complete app image of `size` bytes: one segment up to the end, with its checksum and without a digest."""
    app = bytearray(size)
    app[0], app[1] = 0xE9, 1
    app[12:14] = chip_id.to_bytes(2, "little")
    app[28:32] = (size // 16 * 16 - 36).to_bytes(4, "little")   # segment length: the data starts at 32
    app[32:36] = builder.APP_DESC_MAGIC
    return seal(app)


def seal(app: bytes) -> bytes:
    """fake_app with the checksum that fits its data (after a test has changed some of it)."""
    end = len(app) // 16 * 16
    checksum = 0xEF
    for x in bytes(app[32:end - 4]).replace(b"\0", b""):
        checksum ^= x
    return bytes(app[:end - 1]) + bytes([checksum]) + bytes(app[end:])


class BuilderTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def _build(self, device, app_bytes, **kw):
        p = profile.load_profile(device)
        official = base_zip(p.name) if p.layouts else firmware.cached_zip(p.package_name, prerelease=p.channel == "beta")
        self.assertIsNotNone(official, "seed ZIP missing in fw/shelly")
        app = self.tmp / "app.bin"
        app.write_bytes(app_bytes)
        return p, official, builder.build(p, app, official, self.tmp / "out.zip", **kw)

    @needs_fw
    def test_golden_official_app_reproduces_manifest(self):
        checked = 0
        for device in profile.list_devices():
            p = profile.load_profile(device)
            official = base_zip(p.name) if p.layouts else firmware.cached_zip(p.package_name, prerelease=p.channel == "beta")
            if official is None:  # not in the local firmware cache: nothing to compare with
                continue
            with zipfile.ZipFile(official) as z:
                manifest = json.loads(z.read("manifest.json"))
                app = z.read(manifest["parts"]["app"]["src"])
            _, _, res = self._build(device, app)
            with zipfile.ZipFile(res.output) as z:
                self.assertEqual(json.loads(z.read("manifest.json")), manifest)
            res.output.unlink()
            checked += 1
        if not checked:
            self.skipTest("no official package in the firmware cache")

    @needs_fw
    def test_drop_fs_removes_part_and_file(self):
        _, _, res = self._build("PlugMG3", fake_app(100_000), drop=("fs",))
        with zipfile.ZipFile(res.output) as z:
            self.assertNotIn("fs.img", z.namelist())
            self.assertNotIn("fs", json.loads(z.read("manifest.json"))["parts"])

    @needs_fw
    def test_rejects_bad_magic(self):
        bad = bytearray(fake_app(100_000)); bad[0] = 0x00
        with self.assertRaises(builder.OtaError):
            self._build("PlugMG3", bytes(bad))

    @needs_fw
    def test_rejects_bootloader_and_factory_images(self):
        boot = zipfile.ZipFile(base_zip("PlugMG3")).read("bootloader.bin")
        with self.assertRaises(builder.OtaError) as cm:
            self._build("PlugMG3", boot)
        self.assertIn("factory", str(cm.exception))

    @needs_fw
    def test_rejects_wrong_chip(self):
        with self.assertRaises(builder.OtaError):
            self._build("PlugMG3", fake_app(100_000, chip_id=0))

    @needs_fw
    def test_slot_sizes_differ_per_device(self):
        size = 0x2A0000  # fits PlugMG3 exactly, too big for DuoBulbG3
        self._build("PlugMG3", fake_app(size))
        with self.assertRaises(builder.OtaError):
            self._build("DuoBulbG3", fake_app(size))

    @needs_fw
    def test_rejects_unknown_drop_part(self):
        with self.assertRaises(builder.OtaError):
            self._build("PlugMG3", fake_app(100_000), drop=("app",))


if __name__ == "__main__":
    unittest.main()
