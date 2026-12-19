"""Run from the repository root: python -m unittest tests.test_tasmota   (synthetic packages, no fw/ folder needed)"""

import hashlib
import json
import shutil
import struct
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from shelly_ota import bootswap, builder, logview, sender, slotswap, tasmota  # noqa: E402
from shelly_ota.builder import OtaError  # noqa: E402
from shelly_ota.devicegen import ENTRY, MAGIC, parse_partitions  # noqa: E402
from shelly_ota.profile import Profile  # noqa: E402

C6 = 0x000D


def make_image(*, chip=C6, mode=2, size_freq=0x30, app=False, data_len=2000, fill=0x11, min_rev=0) -> bytes:
    """A valid ESP image (checksum and appended SHA-256); app=True gives it the app descriptor magic."""
    hdr = bytearray(24)
    hdr[0], hdr[1], hdr[2], hdr[3] = 0xE9, 1, mode, size_freq
    hdr[12:14] = chip.to_bytes(2, "little")
    hdr[14], hdr[15:17] = min_rev, min_rev.to_bytes(2, "little")
    hdr[23] = 1
    data = bytearray([fill]) * data_len
    if app:
        data[0:4] = builder.APP_DESC_MAGIC
    seg = struct.pack("<II", 0x42000020, len(data)) + bytes(data)
    chk = 0xEF
    for x in data:
        chk ^= x
    body = bytes(hdr) + seg
    pad = (len(body) + 1 + 15) // 16 * 16 - len(body)
    body += b"\x00" * (pad - 1) + bytes([chk])
    return body + hashlib.sha256(body).digest()


def make_pt(entries) -> bytes:
    out = b""
    for name, ptype, subtype, offset, size in entries:
        out += ENTRY.pack(MAGIC, ptype, subtype, offset, size, name.encode().ljust(16, b"\0"), 0)
    return out.ljust(4096, b"\xff")


STOCK = [("otadata", 1, 0, 0x11000, 0x2000), ("nvs", 1, 2, 0x14000, 0xC000), ("app_0", 0, 0x10, 0x20000, 0x300000),
         ("fs_0", 1, 0x82, 0x320000, 0xE0000), ("app_1", 0, 0x11, 0x400000, 0x300000),
         ("fs_1", 1, 0x82, 0x700000, 0xE0000)]


def make_official(path: Path, *, name="Tst", pt_entries=STOCK, pt_addr=0x10000, boot=None) -> None:
    boot = boot or make_image(app=False)
    files = {"boot.bin": boot, "pt.bin": make_pt(pt_entries), "otadata.bin": b"SH0S" + b"\x00" * 8188,
             "app.bin": make_image(app=True, data_len=5000, fill=0x22), "fs.img": b"\x33" * 4096}
    sha = lambda b: hashlib.sha256(b).hexdigest()
    manifest = {"name": name, "platform": "esp32c6", "version": "2.0.1", "build_id": "x", "parts": {
        "boot": {"src": "boot.bin", "addr": 0, "size": len(boot), "cs_sha256": sha(boot), "min_version": "1.0.2"},
        "pt": {"src": "pt.bin", "addr": pt_addr, "size": 4096, "cs_sha256": sha(files["pt.bin"])},
        "otadata": {"src": "otadata.bin", "size": 8192, "cs_sha256": sha(files["otadata.bin"]), "ptn": "otadata"},
        "nvs": {"size": 49152, "fill": 255, "ptn": "nvs"},
        "app": {"src": "app.bin", "size": len(files["app.bin"]), "cs_sha256": sha(files["app.bin"]), "ptn": "app_0"},
        "fs": {"src": "fs.img", "size": 4096, "cs_sha256": sha(files["fs.img"]), "ptn": "fs_0"}}}
    with zipfile.ZipFile(path, "w", zipfile.ZIP_STORED) as z:
        z.writestr("manifest.json", json.dumps(manifest))
        for n, d in files.items():
            z.writestr(n, d)


def profile(**kw) -> Profile:
    base = dict(name="Tst", display_name="Test", platform="esp32c6", update_id="Tst", app_ptn="app_0",
                app_slot_size=0x300000, pt_offset=0x10000, boot_min_version="1.0.9")
    base.update(kw)
    return Profile(**base)


class ProjectTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def _project(self, text, secrets=None):
        (self.tmp / "t.yaml").write_text(text, encoding="utf-8")
        if secrets:
            (self.tmp / "secrets.yaml").write_text(secrets, encoding="utf-8")
        return tasmota.load_project(self.tmp / "t.yaml")

    def test_wifi_static_ip_mqtt_header(self):
        p = self._project("wifi:\n  ssid: !secret s\n  password: !secret p\nstatic_ip:\n  address: 10.0.0.5\n  gateway: 10.0.0.1\n"
                          "  subnet: 255.255.255.0\nmqtt:\n  host: broker\n  port: 1884\n  user: u\n  password: pw\n"
                          "backlog: Rule1 1\n", "s: My Net\np: 'a\"b'\n")
        h = tasmota.override_header(p)
        self.assertIn('#define STA_SSID1 "My Net"', h)
        self.assertIn('#define STA_PASS1 "a\\"b"', h)
        self.assertIn('#define WIFI_IP_ADDRESS "10.0.0.5"', h)
        self.assertIn('#define WIFI_DNS "10.0.0.1"', h)       # DNS falls back to the gateway
        self.assertIn("#define MQTT_PORT 1884", h)
        self.assertIn('#define USER_BACKLOG "Rule1 1"', h)
        self.assertIn("#undef STA_SSID1", h)

    def test_empty_project_gives_a_harmless_header(self):
        h = tasmota.override_header(self._project("environment: tasmota32c6\n"))
        self.assertNotIn("#define STA_", h)

    def test_static_ip_needs_gateway_and_subnet(self):
        with self.assertRaises(OtaError) as e:
            self._project("wifi:\n  ssid: x\nstatic_ip:\n  address: 10.0.0.5\n")
        self.assertIn("gateway", str(e.exception))

    def test_unknown_keys_and_missing_secret(self):
        with self.assertRaises(OtaError):
            self._project("wifi:\n  ssid: x\n  pass: y\n")
        with self.assertRaises(OtaError):
            self._project("foo: 1\n")
        with self.assertRaises(OtaError) as e:
            self._project("wifi:\n  ssid: !secret nope\n")
        self.assertIn("nope", str(e.exception))

    def test_line_break_in_a_value_is_refused(self):
        p = tasmota.Project(wifi={"ssid": "a\nb"})
        with self.assertRaises(OtaError):
            tasmota.override_header(p)

    def test_other_chips_are_refused(self):
        with self.assertRaises(OtaError):
            tasmota.default_environment(profile(platform="esp32"))
        self.assertEqual(tasmota.default_environment(profile()), "tasmota32c6")
        self.assertEqual(tasmota.default_environment(profile(platform="esp32c3")), "tasmota32c3")


class DeviceTests(unittest.TestCase):
    def test_a_slot_too_small_for_tasmota_is_refused_also_with_the_override(self):
        for allow in (False, True):
            with self.assertRaisesRegex(OtaError, "does not fit"):
                tasmota.check_device(profile(app_slot_size=0x190000), allow)

    def test_unsuitable_devices_need_the_override(self):
        for name in tasmota.UNSUITABLE:
            with self.assertRaisesRegex(OtaError, "--allow-unsuitable"):
                tasmota.check_device(profile(name=name))
            self.assertIn(name, tasmota.check_device(profile(name=name), True)[0])

    def test_other_devices_pass_without_a_warning(self):
        self.assertEqual(tasmota.check_device(profile()), [])

    def test_unsuitable_names_are_real_profiles(self):
        devices = Path(__file__).resolve().parent.parent / "devices"
        self.assertEqual([n for n in tasmota.UNSUITABLE if not (devices / f"{n}.yaml").is_file()], [])

    def test_wifi_opens_the_access_point_on_failure_unless_switched_off(self):
        on = tasmota.override_header(tasmota.Project(wifi={"ssid": "x"}))
        off = tasmota.override_header(tasmota.Project(wifi={"ssid": "x", "ap_on_failure": False}))
        self.assertIn("#define WIFI_CONFIG_TOOL WIFI_MANAGER", on)
        self.assertNotIn("WIFI_CONFIG_TOOL", off)
        self.assertNotIn("WIFI_CONFIG_TOOL", tasmota.override_header(tasmota.Project()))


class BootloaderTests(unittest.TestCase):
    def test_size_nibble_is_patched_and_digest_stays_valid(self):
        mine = make_image(size_freq=0x20, fill=0x44)
        out, notes = tasmota.patch_bootloader(mine, make_image(size_freq=0x30), "esp32c6")
        self.assertEqual(out[3], 0x30)
        bootswap.verify_image(out, "patched")
        self.assertEqual(len(notes), 1)

    def test_equal_header_needs_no_patch(self):
        out, notes = tasmota.patch_bootloader(make_image(fill=0x44), make_image(), "esp32c6")
        self.assertEqual(notes, [])

    def test_other_flash_mode_chip_or_frequency_is_refused(self):
        for bad in (dict(mode=3), dict(chip=5), dict(size_freq=0x32)):
            with self.assertRaises(OtaError, msg=str(bad)):
                tasmota.patch_bootloader(make_image(**bad), make_image(), "esp32c6")


    def test_a_lower_minimum_chip_revision_is_raised_to_the_devices(self):
        out, notes = tasmota.patch_bootloader(make_image(fill=0x44), make_image(min_rev=3), "esp32c3")
        self.assertEqual((out[14], int.from_bytes(out[15:17], "little")), (3, 3))
        bootswap.verify_image(out, "patched")
        self.assertEqual(len(notes), 1)

    def test_a_higher_minimum_chip_revision_is_refused(self):
        with self.assertRaises(OtaError) as ctx:
            tasmota.patch_bootloader(make_image(min_rev=3), make_image(), "esp32c3")
        self.assertIn("The Tasmota bootloader differs", str(ctx.exception))


class BuildTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.official = self.tmp / "official.zip"
        make_official(self.official)
        self.fw = self.tmp / "firmware.bin"
        self.fw.write_bytes(make_image(app=True, data_len=8000, fill=0x55))
        self.boot = self.tmp / "bootloader.bin"
        self.boot.write_bytes(make_image(size_freq=0x20, fill=0x66))

    def _build(self, **kw):
        return tasmota.build(profile(), self.fw, self.boot, self.official, self.tmp / "out.zip", **kw)

    def test_package_parts(self):
        result = self._build()
        with zipfile.ZipFile(result.output) as z:
            m = builder.read_official_manifest(z)   # also checks every size and hash
            self.assertEqual(m["parts"]["pt"]["addr"], 0x8000)
            self.assertEqual(m["parts"]["boot"]["min_version"], "1.0.9")
            self.assertEqual(z.read("app.bin"), self.fw.read_bytes())
            self.assertEqual(set(z.read("otadata.bin")), {0xFF})
            self.assertEqual(set(z.read("fs.img")), {0xFF})
            boot = z.read("boot.bin")
            self.assertEqual(boot[3], 0x30)
            bootswap.verify_image(boot, "boot")
            # Shelly's table is shipped unchanged, only its address moves
            self.assertEqual(parse_partitions(z.read("pt.bin")), parse_partitions(make_pt(STOCK)))
        self.assertEqual(result.options["firmware"], "tasmota")
        self.assertTrue(any("WAY BACK IS EXPERIMENTAL" in w for w in result.warnings))

    def test_credentials_in_the_image_are_found(self):
        img = make_image(app=True, data_len=8000)
        seg = bytearray(img)
        seg[40:48] = b"hunter22"
        chk = 0xEF
        for x in seg[32:32 + 8000]:
            chk ^= x
        end = (24 + 8 + 8000 + 1 + 15) // 16 * 16
        seg[end - 1] = chk
        seg[-32:] = hashlib.sha256(bytes(seg[:-32])).digest()
        self.fw.write_bytes(bytes(seg))
        result = self._build(secrets={"wifi.password": [b"hunter22"]})
        self.assertEqual(result.secrets_found, ["wifi.password"])
        with self.assertRaises(OtaError):
            tasmota.build(profile(), self.fw, self.boot, self.official, self.tmp / "o2.zip",
                          secrets={"wifi.password": [b"hunter22"]}, fail_on_secrets=True)

    def test_wrong_chip_in_the_app_is_refused(self):
        self.fw.write_bytes(make_image(app=True, chip=5))
        with self.assertRaises(OtaError):
            self._build()

    def test_other_layout_than_the_profile_is_refused(self):
        with self.assertRaises(OtaError):
            tasmota.build(profile(pt_offset=0xF000), self.fw, self.boot, self.official, self.tmp / "o3.zip")

    def test_partition_in_the_way_of_the_new_table_is_refused(self):
        make_official(self.official, pt_entries=[("otadata", 1, 0, 0x8000, 0x2000)] + STOCK[1:])
        with self.assertRaises(OtaError) as e:
            self._build()
        self.assertIn("in the way", str(e.exception))

    def test_output_must_not_be_an_input(self):
        with self.assertRaises(OtaError):
            tasmota.build(profile(), self.fw, self.boot, self.official, self.fw)

    def test_default_min_version_without_profile_value(self):
        result = tasmota.build(profile(boot_min_version=None), self.fw, self.boot, self.official, self.tmp / "o4.zip")
        self.assertEqual(result.options["boot_min_version"], tasmota.DEFAULT_BOOT_MIN_VERSION)


class SlotSwapTests(unittest.TestCase):
    setUp = BuildTests.setUp
    _build = BuildTests._build
    """The Tasmota package moves Shelly's table to 0x8000, which is what makes the slot swap work (see slotswap.py)."""

    def test_swapped_package_keeps_everything_but_the_app_subtypes(self):
        built = self._build()
        out = self.tmp / "swapped.zip"
        res = slotswap.swap_package(built.output, out, 1)
        self.assertTrue(res.changed)
        with zipfile.ZipFile(built.output) as a, zipfile.ZipFile(out) as b:
            ma, mb = builder.read_official_manifest(a), builder.read_official_manifest(b)   # all hashes verify
            self.assertEqual(mb["parts"]["pt"]["addr"], 0x8000)
            for name in a.namelist():
                if name not in ("manifest.json", ma["parts"]["pt"]["src"]):
                    self.assertEqual(a.read(name), b.read(name), name)
            old = {e["name"]: e for e in parse_partitions(a.read(ma["parts"]["pt"]["src"]))}
            new = {e["name"]: e for e in parse_partitions(b.read(mb["parts"]["pt"]["src"]))}
        self.assertEqual((new["app_1"]["subtype"], new["app_0"]["subtype"]), (0x10, 0x11))
        for name in old:
            self.assertEqual((old[name]["offset"], old[name]["size"]), (new[name]["offset"], new[name]["size"]))

    def test_slot_0_needs_no_swap(self):
        built = self._build()
        res = slotswap.swap_package(built.output, self.tmp / "same.zip", 0)
        self.assertFalse(res.changed)


class SendTextTests(unittest.TestCase):
    """`send` words its messages for a Tasmota package: its own bootloader, and its own way back."""

    def package(self, app: bytes) -> Path:
        path = Path(tempfile.mkdtemp()) / "p.zip"
        self.addCleanup(shutil.rmtree, path.parent)
        with zipfile.ZipFile(path, "w") as z:
            z.writestr("manifest.json", json.dumps({"parts": {"app": {"src": "app.bin"}}}))
            z.writestr("app.bin", app)
        return path

    def test_a_tasmota_package_is_recognised_by_its_app(self):
        self.assertTrue(tasmota.is_tasmota_package(self.package(b"x" * 64 + tasmota.APP_MARKER)))
        self.assertFalse(tasmota.is_tasmota_package(self.package(b"an ESPHome app that talks about Tasmota")))
        self.assertFalse(tasmota.is_tasmota_package(Path("does-not-exist.zip")))

    def test_the_texts_name_tasmota_and_not_esphome(self):
        for text in (sender.TASMOTA_SLOT_SWAP_WARNING, sender.slot_swap_after_text(1, tasmota_package=True),
                     sender.slot_swap_after_text(0, swapped=False, tasmota_package=True), sender.table_not_moved_text("Tasmota")):
            self.assertNotIn("ESPHome", text)

    def test_the_way_back_depends_on_the_slot(self):
        self.assertIn("boot state record", sender.tasmota_way_back_text(1))
        self.assertIn("boot state record", sender.TASMOTA_SLOT_SWAP_WARNING)
        self.assertNotIn("only before the first Tasmota update", sender.TASMOTA_SLOT_SWAP_WARNING)
        self.assertIn("only UART", sender.TASMOTA_SLOT_0_TEXT)
        for target in (0, None):
            self.assertIn("do not try the way back over the network", sender.tasmota_way_back_text(target))

    def test_the_log_warning_about_a_kept_loader_names_the_firmware(self):
        session = logview.Session(level=logview.Level.normal, out=(lines := []).append)
        session.firmware_name = "Tasmota"
        session.device("shellytest 5 9.000 2 2|2xx_ota_backend.cpp:689 Boot: cur 010003ff, new 00000000, min 010002ff, update? 0")
        self.assertTrue(any("Tasmota's bootloader was NOT written" in l for l in lines), lines)


if __name__ == "__main__":
    unittest.main()
