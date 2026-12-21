"""What must not reach a device or leave fw/: damaged app images, packages nothing could be compared with, and manifest
values that are no folder names. All with made-up packages, so nothing here needs official firmware."""

import json
import shutil
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from shelly_ota import builder, devicegen, firmware, profile, sender  # noqa: E402
from test_builder import fake_app  # noqa: E402
from test_cafile import fake_package  # noqa: E402
from test_extras import FakeRpcShelly, free_udp_port  # noqa: E402
from test_slotswap import esphome_package, official_package  # noqa: E402


class TempDirTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)


class DamagedAppTests(TempDirTests):
    def setUp(self):
        super().setUp()
        self.profile = profile.load_profile("S1PMG3")
        self.official = official_package(self.tmp / "official.zip")
        self.app, self.out = self.tmp / "app.ota.bin", self.tmp / "out.zip"

    def _refused(self, data, **kw):
        self.app.write_bytes(data)
        with self.assertRaises(builder.OtaError) as cm:
            builder.build(self.profile, self.app, self.official, self.out, **kw)
        self.assertIn("app.ota.bin is damaged or incomplete", str(cm.exception))
        self.assertIn("Fix:", str(cm.exception))
        self.assertFalse(self.out.exists())

    def test_a_whole_image_builds(self):
        self.app.write_bytes(fake_app(100_000))
        builder.build(self.profile, self.app, self.official, self.out)
        self.assertTrue(self.out.is_file())

    def test_a_cut_off_image_is_refused(self):
        for size in (50_000, 99_999):
            self._refused(fake_app(100_000)[:size])

    def test_a_changed_byte_is_refused(self):
        app = bytearray(fake_app(100_000))
        app[5000] ^= 0xFF
        self._refused(bytes(app))

    def test_a_cut_off_image_is_refused_beside_its_factory_image(self):
        esphome_package(self.tmp, self.official, pt_addr=None)      # leaves app.bin and factory.bin of one build
        self._refused((self.tmp / "app.bin").read_bytes()[:50_000], factory=self.tmp / "factory.bin")


class NothingToCompareWithTests(TempDirTests):
    """send without an official package in the cache: it cannot tell the bootloader, so it cannot check the slot."""

    def setUp(self):
        super().setUp()
        self.profile = profile.load_profile("S1PMG3")
        self.package = esphome_package(self.tmp, official_package(self.tmp / "official.zip"), pt_addr=None)
        patcher = mock.patch.object(firmware, "cached_zip", return_value=None)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.shelly = FakeRpcShelly(app="S1PMG3", target_slot=1)      # the slot ESPHome's bootloader does not start
        self.addCleanup(self.shelly.close)
        self.lines = []

    def _send(self, **kw):
        return sender.send(self.profile, self.package, self.shelly.addr, port=0, log_port=free_udp_port(), timeout=10,
                           out=self.lines.append, **kw)

    def test_refused_before_any_question(self):
        ask = mock.Mock()
        for kw in ({}, {"assume_yes": True}, {"dry_run": True}):
            with self.assertRaises(builder.OtaError) as cm:
                self._send(ask=ask, **kw)
            self.assertIn("NO OFFICIAL S1PMG3 PACKAGE IN THE CACHE", str(cm.exception), kw)
            self.assertIn("ota.py fetch S1PMG3", str(cm.exception), kw)
            self.assertIn("switch to your home Wi-Fi", str(cm.exception), kw)      # no internet in the Shelly's own network
        ask.assert_not_called()
        self.assertEqual(self.shelly.updates, [])

    def test_the_port_is_free_again_after_the_refusal(self):
        servers = []
        real = sender.FileServer
        with mock.patch.object(sender, "FileServer", lambda *a: servers.append(real(*a)) or servers[-1]):
            with self.assertRaises(builder.OtaError):
                self._send()
        self.assertEqual(servers[0].httpd.socket.fileno(), -1)      # closed

    def test_force_sends_with_the_warning(self):
        self.assertTrue(self._send(assume_yes=True, force=True))
        self.assertEqual(len(self.shelly.updates), 1)
        self.assertTrue(any(l.startswith("WARNING: NO OFFICIAL S1PMG3 PACKAGE") and "sending anyway" in l for l in self.lines),
                        self.lines)

    def test_restore_is_not_affected(self):
        self.assertTrue(self._send(assume_yes=True, restoring=True))
        self.assertFalse(any("NO OFFICIAL" in l for l in self.lines), self.lines)


class ManifestNamesTests(TempDirTests):
    def test_a_version_that_leads_out_of_the_cache_is_refused(self):
        fw = self.tmp / "a" / "fw"
        for version in ("../../../escaped", "..", "1.0/../../x", "..\\x", "C:\\x", "/x", "", "1.0\n", 5, None):
            with self.assertRaises(builder.OtaError, msg=repr(version)):
                firmware.store_zip("Fake", fake_package(version=version), "test", fw_dir=fw)
        self.assertEqual([p for p in self.tmp.rglob("*") if p.is_file()], [])      # nothing stored, nothing left behind

    def test_a_name_that_leads_out_of_the_cache_is_refused(self):
        with self.assertRaises(builder.OtaError):
            firmware.store_zip("../x", fake_package(name="../x"), "test", fw_dir=self.tmp / "fw")
        self.assertEqual(list(self.tmp.iterdir()), [])

    def test_real_versions_are_stored(self):
        for version in ("2.2.0", "2.2.0-beta2", "1.8.99-plugmg3prod0"):
            path = firmware.store_zip("Fake", fake_package(version=version), "test", fw_dir=self.tmp)
            self.assertEqual(path, self.tmp / "Fake" / version / "Fake.zip")

    def test_add_device_refuses_such_a_name_also_with_name(self):
        package = official_package(self.tmp / "official.zip")
        with zipfile.ZipFile(package) as z:
            files = {n: z.read(n) for n in z.namelist()}
        files["manifest.json"] = json.dumps({**json.loads(files["manifest.json"]), "name": "../x"}).encode()
        with zipfile.ZipFile(package, "w") as z:
            for name, data in files.items():
                z.writestr(name, data)
        with self.assertRaises(builder.OtaError):
            devicegen.create_profile(package, name="Mine", devices_dir=self.tmp / "devices")
        self.assertFalse((self.tmp / "devices").exists())


if __name__ == "__main__":
    unittest.main()
