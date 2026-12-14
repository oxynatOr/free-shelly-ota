"""Run from ShellyOTA/: python -m unittest discover tests

`ota.py gen1`: the official package is only taken with its known hash, the config check refuses what would lock the
device away, and the package keeps everything of the official one except the app.
"""

import contextlib
import hashlib
import io
import json
import struct
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import ota  # noqa: E402
from shelly_ota import gen1, lint  # noqa: E402
from shelly_ota.builder import OtaError  # noqa: E402

CFG = {"esphome": {"name": "plug"}, "esp8266": {"board": "esp_wroom_02"}, "wifi": {"ssid": "x", "ap": {"ssid": "y"}},
       "gen1_ota": {"password": "x" * 8, "partitions": "SHPLG-S-stock.csv"}}


def firmware_bin(extra: bytes = b"gen1_ota") -> bytes:
    """A made-up ESPHome sketch: the irom segment first, then one for IRAM."""
    out = struct.pack("<BBBBI", 0xE9, 2, 0, 0, 0x40100000)
    for addr, data in ((0x40201010, extra.ljust(64, b"\0")), (0x40100000, b"\1\2\3\4")):
        out += struct.pack("<II", addr, len(data)) + data
    return out


def official_zip(path: Path) -> str:
    """A made-up official package; returns its SHA-256."""
    parts = {"boot": {"src": "rboot.bin", "cs_sha1": hashlib.sha1(b"R" * 16).hexdigest(), "update": False},
             "fw": {"src": "app.bin"}, "fs": {"src": "fs.bin"}}
    with zipfile.ZipFile(path, "w") as z:
        for name, data in (("manifest.json", json.dumps({"build_id": "stock/1", "parts": parts})),
                           ("rboot.bin", b"R" * 16), ("app.bin", b"A" * 16), ("fs.bin", b"F" * 16)):
            z.writestr(f"SHPLG-S/{name}", data)
    return hashlib.sha256(path.read_bytes()).hexdigest()


class ModelTests(unittest.TestCase):
    def test_every_model_has_a_partition_table_that_loads(self):
        for name in gen1.MODELS:
            self.assertGreater(gen1.layout(name).max_image, 0x40000, name)

    def test_only_the_hat_and_t_has_a_table_without_a_model(self):
        tables = {p.name[:-len("-stock.csv")] for p in gen1.PARTITIONS.glob("*-stock.csv")}
        self.assertEqual(tables - set(gen1.MODELS), {"SHHT-1"})

    def test_model_names(self):
        self.assertEqual(gen1.model("shplg-s"), "SHPLG-S")
        with self.assertRaisesRegex(OtaError, "second microcontroller"):
            gen1.model("SHHT-1")
        with self.assertRaisesRegex(OtaError, "Unknown"):
            gen1.model("SHXX-1")


class ConfigTests(unittest.TestCase):
    def problems(self, **changes):
        cfg = {**CFG, **changes}
        return " | ".join(gen1.check_config({k: v for k, v in cfg.items() if v is not None}, "SHPLG-S", Path("."))[0])

    def test_good_config(self):
        self.assertEqual(gen1.check_config(CFG, "SHPLG-S", Path(".")), ([], []))

    def test_problems(self):
        self.assertIn("gen1_ota", self.problems(gen1_ota=None))
        self.assertIn("esp8266", self.problems(esp8266=None))
        self.assertIn("'ap:'", self.problems(wifi={"ssid": "x"}))
        self.assertIn("SHPLG-S-stock.csv", self.problems(gen1_ota={"partitions": "SHSW-1-stock.csv"}))
        self.assertIn("esphome_ota", self.problems(ota=[{"platform": "esphome"}]))

    def test_exclusive_ap_without_reboot_timeout_warns(self):
        cfg = {**CFG, "gen1_ota": {**CFG["gen1_ota"], "exclusive_ap": True}}
        self.assertEqual(len(gen1.check_config(cfg, "SHPLG-S", Path("."))[1]), 1)

    def test_the_example_configs_pass(self):
        seen = 0
        for path in sorted(gen1.GEN1_DIR.glob("example*.yaml")):
            cfg = lint.load_file(path)
            table = str((cfg.get("gen1_ota") or {}).get("partitions", ""))
            name = table[:-len("-stock.csv")]
            if name not in gen1.MODELS:
                continue
            self.assertEqual(gen1.check_config(cfg, name, path.parent)[0], [], path.name)
            seen += 1
        self.assertGreater(seen, 10)


class BuildTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.official = self.dir / "official.zip"
        sha = official_zip(self.official)
        patch = mock.patch.dict(gen1.MODELS, {"SHPLG-S": ("Shelly Plug S", sha)})
        patch.start()
        self.addCleanup(patch.stop)
        self.out = self.dir / "out.zip"

    def package(self, **kw):
        gen1.build_package("SHPLG-S", gen1.rboot_image("SHPLG-S", firmware_bin()), self.official, self.out, **kw)
        with zipfile.ZipFile(self.out) as z:
            self.assertEqual({i.compress_type for i in z.infolist()}, {zipfile.ZIP_STORED})
            return json.loads(z.read("manifest.json")), {n: z.read(n) for n in z.namelist()}

    def test_only_the_app_is_replaced(self):
        manifest, files = self.package()
        self.assertEqual(files["rboot.bin"], b"R" * 16)
        self.assertEqual(files["fs.bin"], b"F" * 16)
        self.assertEqual(files["fw.bin"][:2], b"\xEA\x04")
        fw = manifest["parts"]["fw"]
        self.assertEqual((fw["src"], fw["size"]), ("fw.bin", len(files["fw.bin"])))
        self.assertEqual(fw["cs_sha1"], hashlib.sha1(files["fw.bin"]).hexdigest())
        self.assertTrue(manifest["build_id"].startswith("gen1-ota/"))
        self.assertFalse(manifest["parts"]["boot"]["update"])

    def test_write_boot(self):
        self.assertTrue(self.package(write_boot=True)[0]["parts"]["boot"]["update"])

    def test_another_official_zip_is_refused(self):
        self.official.write_bytes(self.official.read_bytes() + b"x")
        with self.assertRaisesRegex(OtaError, "not the official"):
            self.package()
        self.assertFalse(self.out.exists())

    def test_fetch_refuses_a_download_with_another_hash(self):
        reply = io.BytesIO(b"something else")
        with mock.patch("urllib.request.urlopen", return_value=contextlib.closing(reply)):
            with self.assertRaisesRegex(OtaError, "not the official"):
                gen1.fetch("SHPLG-S", self.dir / "fw")
        self.assertFalse(gen1.zip_path("SHPLG-S", self.dir / "fw").exists())

    def test_image_without_receiver_is_refused(self):
        with self.assertRaisesRegex(OtaError, "no gen1_ota receiver"):
            gen1.rboot_image("SHPLG-S", firmware_bin(b"nothing"))

    def test_other_file_is_refused(self):
        with self.assertRaisesRegex(OtaError, "not an ESP8266"):
            gen1.rboot_image("SHPLG-S", b"\0" * 0x2000)


class CommandTests(unittest.TestCase):
    def run_build(self, *argv):
        args = ota.build_parser().parse_args(["gen1", "build", "SHPLG-S", *argv])
        args.func(args)

    def test_app_needs_its_config(self):
        with self.assertRaisesRegex(OtaError, "--esphome-yaml"):
            self.run_build("app.bin")

    def test_app_and_compile_exclude_each_other(self):
        for argv in ((), ("app.bin", "--compile", "a.yaml")):
            with self.assertRaisesRegex(OtaError, "either"):
                self.run_build(*argv)


if __name__ == "__main__":
    unittest.main()
