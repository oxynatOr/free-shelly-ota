"""Run from ShellyOTA/: python -m unittest discover tests

`ota.py gen1`: the official package is only taken with its known hash, the config check refuses what would lock the
device away, and the package keeps everything of the official one except the app.
"""

import contextlib
import hashlib
import io
import json
import socket
import struct
import sys
import tempfile
import threading
import unittest
import urllib.request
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

    def test_every_partition_table_has_a_model(self):
        tables = {p.name[:-len("-stock.csv")] for p in gen1.PARTITIONS.glob("*-stock.csv")}
        self.assertEqual(tables, set(gen1.MODELS))

    def test_model_names(self):
        self.assertEqual(gen1.model("shplg-s"), "SHPLG-S")
        self.assertEqual(gen1.model("shht-1"), "SHHT-1")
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


class HtConfigTests(unittest.TestCase):
    """The H&T: its STM co-processor needs its component, cuts the power and must not see GPIO4 or GPIO5 move."""

    def check(self, ht=None, ota=None, **changes):
        cfg = {**CFG, "gen1_ota": {"password": "x" * 8, "partitions": "SHHT-1-stock.csv", "confirm_after": "2s", **(ota or {})},
               "shelly_ht_gen1": {"device": "ht", "send_done": True, "done_delay": "30s", "shutdown_mode": "stock", "shutdown_flags": 4,
                                  "button_keep_awake": "900s", "cs_pin": {"number": 15, "mode": {"output": True}}, **(ht or {})},
               **changes}
        return gen1.check_config({k: v for k, v in cfg.items() if v is not None}, "SHHT-1", Path("."))

    def test_good_config(self):
        self.assertEqual(self.check(), ([], []))
        self.assertEqual(self.check(ota={"confirm_after": "1500ms"}), ([], []))

    def test_problems(self):
        for kw, words in (({"shelly_ht_gen1": None}, "no 'shelly_ht_gen1:' block"),
                          ({"ht": {"device": "flood"}}, "set device: ht"),
                          ({"ota": {"confirm_after": "10s"}}, "set confirm_after: 2s"),
                          ({"ota": {"confirm_after": "soon"}}, "set confirm_after: 2s"),
                          ({"ht": {"done_delay": "2s"}}, "has to be longer"),
                          ({"ota": {"partitions": "SHPLG-S-stock.csv"}}, "SHHT-1-stock.csv"),
                          ({"ht": {"cs_pin": {"number": 5, "mode": {"output": True}}}}, "shelly_ht_gen1.cs_pin uses GPIO5"),
                          ({"switch": [{"pin": {"number": 4, "mode": {"output": True}}}]}, "switch.pin uses GPIO4"),
                          ({"i2c": [{"sda": "GPIO4", "scl": "GPIO14"}]}, "i2c.sda uses GPIO4")):
            with self.subTest(words):
                problems, _ = self.check(**kw)
                self.assertEqual(len(problems), 1, problems)
                self.assertIn(words, problems[0])

    def test_a_missing_confirm_after_is_the_default_of_10_s(self):
        cfg = {**CFG, "gen1_ota": {"partitions": "SHHT-1-stock.csv"}, "shelly_ht_gen1": {"send_done": False}}
        self.assertIn("confirm_after is 10s", gen1.check_config(cfg, "SHHT-1", Path("."))[0][0])

    def test_a_name_or_number_is_not_a_pin(self):
        self.assertEqual(self.check(sensor=[{"name": "GPIO4", "number": 4}]), ([], []))

    def test_warnings(self):
        self.assertIn("only by its button", self.check(ht={"shutdown_flags": 0})[1][0])
        self.assertIn("too short for an update", self.check(ht={"button_keep_awake": "0s"})[1][0])
        self.assertEqual(self.check(ht={"send_done": False, "shutdown_flags": 0, "button_keep_awake": "0s"}), ([], []))

    def test_other_models_do_not_get_these_checks(self):
        self.assertEqual(gen1.check_config({**CFG, "switch": [{"pin": "GPIO4"}]}, "SHPLG-S", Path(".")), ([], []))

    def test_times(self):
        for text, seconds in (("2s", 2), ("1500ms", 1.5), ("1min30s", 90), ("0s", 0), ("1h", 3600), ("2", None), ("x2s", None)):
            self.assertEqual(gen1._seconds(text), seconds, text)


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


class SendTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "SHPLG-S-gen1-plug-20261214.zip"
        self.write()
        self.said, self.requests = [], []

    def write(self, name="shelly-plug-s", image=b"image", listed=None):
        fw = {"src": "fw.bin", "size": len(image), "cs_sha1": hashlib.sha1(listed or image).hexdigest()}
        manifest = {"name": name, "platform": "esp8266", "build_id": "gen1-ota/abc", "parts": {"fw": fw}}
        with zipfile.ZipFile(self.path, "w") as z:
            z.writestr("manifest.json", json.dumps(manifest))
            z.writestr("fw.bin", image)

    def stock(self, kind="SHPLG-S", auth=False):
        """A stock firmware that downloads what /ota names."""
        def get(ip, path, user=None, password=None, timeout=10):
            self.requests.append(path)
            if path == "/shelly":
                return {"type": kind, "auth": auth, "fw": "v1.14.0"}
            url = path.split("url=", 1)[1]
            threading.Thread(target=lambda: urllib.request.urlopen(url).read(), daemon=True).start()
            return {"status": "updating"}
        return get

    def send(self, get, state=("esphome", "192.168.4.1"), is_open=lambda *a: False, **kw):
        with mock.patch.object(gen1, "wait_for_result", return_value=state):
            gen1.send("SHPLG-S", self.path, "127.0.0.1", host="127.0.0.1", port=0, get=get, is_open=is_open,
                      say=self.said.append, **{"assume_yes": True, **kw})

    def test_sends_and_reports_esphome(self):
        self.send(self.stock())
        self.assertTrue(self.requests[1].startswith("/ota?url=http://127.0.0.1:"))
        self.assertIn("ESPHome is running at 192.168.4.1", self.said[-1])

    def test_stock_again_and_no_answer_are_errors(self):
        with self.assertRaisesRegex(OtaError, "stock firmware answers again"):
            self.send(self.stock(), state=("stock", "127.0.0.1"))
        with self.assertRaisesRegex(OtaError, "Not confirmed"):
            self.send(self.stock(), state=("unknown", ""))

    def test_nothing_is_sent_to_another_model(self):
        with self.assertRaisesRegex(OtaError, "not a SHPLG-S"):
            self.send(self.stock(kind="SHSW-1"))
        self.assertEqual(self.requests, ["/shelly"])

    def test_dry_run_password_and_no(self):
        self.send(self.stock(), dry_run=True)
        with self.assertRaisesRegex(OtaError, "--password"):
            self.send(self.stock(auth=True))
        with self.assertRaisesRegex(OtaError, "Cancelled"):
            self.send(self.stock(), assume_yes=False, ask=lambda q: "n")
        self.assertEqual(self.requests, ["/shelly"] * 3)

    def test_a_device_that_runs_esphome(self):
        def get(*a, **kw):
            raise OSError("404")
        with self.assertRaisesRegex(OtaError, "already runs ESPHome"):
            self.send(get, is_open=lambda *a: True)

    def test_package_checks(self):
        self.write(name="switch1")
        with self.assertRaisesRegex(OtaError, "for SHSW-1, not for SHPLG-S"):
            gen1.read_package("SHPLG-S", self.path)
        self.write(listed=b"other")
        with self.assertRaisesRegex(OtaError, "damaged"):
            gen1.read_package("SHPLG-S", self.path)
        self.path.write_bytes(b"not a zip")
        with self.assertRaisesRegex(OtaError, "not a Gen1 package"):
            gen1.read_package("SHPLG-S", self.path)

    def test_every_model_has_its_manifest_name(self):
        self.assertEqual(sorted(gen1.MANIFEST_NAMES.values()), sorted(gen1.MODELS))

    def test_where_esphome_is_looked_for(self):
        self.assertEqual(gen1.esphome_hosts(self.path, "10.0.0.2", None), ["10.0.0.2", "192.168.4.1", "plug.local"])
        self.assertEqual(gen1.esphome_hosts(self.path, "10.0.0.2", "there"), ["there"])


class SleepingDeviceTests(unittest.TestCase):
    """The H&T is off most of the time: ask first, then wait for its button, then send without another question."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "SHHT-1-gen1-ht-20261230.zip"
        fw = {"src": "fw.bin", "size": 5, "cs_sha1": hashlib.sha1(b"image").hexdigest()}
        manifest = {"name": "ht-sensor", "platform": "esp8266", "build_id": "gen1-ota/abc",
                    "parts": {"fw": fw, "boot": {"update": True}}}
        with zipfile.ZipFile(self.path, "w") as z:
            z.writestr("manifest.json", json.dumps(manifest))
            z.writestr("fw.bin", b"image")
        self.log, self.asleep = [], 3

    def get(self, ip, path, user=None, password=None, timeout=10):
        if self.asleep:
            self.asleep -= 1
            raise OSError("asleep")
        self.log.append(path.split("=")[0])
        if path == "/shelly":
            return {"type": "SHHT-1", "auth": False, "fw": "v1.14.0"}
        threading.Thread(target=lambda: urllib.request.urlopen(path.split("url=", 1)[1]).read(), daemon=True).start()
        return {"status": "updating"}

    def ask(self, question):
        self.log.append("ask")
        return "yes"

    def send(self, state=("esphome", "ht.local"), **kw):
        with mock.patch.object(gen1, "wait_for_result", return_value=state) as wait:
            gen1.send("SHHT-1", self.path, "127.0.0.1", host="127.0.0.1", port=0, get=self.get, is_open=lambda *a: False, say=self.log.append,
                      ask=self.ask, awake=lambda there: gen1.wait_awake(there, sleep=lambda s: None), **kw)
        return wait

    def index(self, words):
        return next(i for i, line in enumerate(self.log) if words in line)

    def test_warnings_and_question_come_before_the_button(self):
        wait = self.send()
        self.assertLess(self.index("bootloader"), self.index("ask"))
        self.assertLess(self.index("ask"), self.index("Press its button"))
        self.assertLess(self.index("Press its button"), self.index("/ota?url"))
        self.assertEqual(self.log.count("ask"), 1)
        self.assertEqual(sum("Wi-Fi settings" in line for line in self.log), 1)
        self.assertEqual(wait.call_args.kwargs["settle"], gen1.SETTLE_SLEEPS)

    def test_dry_run_waits_but_asks_and_sends_nothing(self):
        self.send(dry_run=True)
        self.assertNotIn("ask", self.log)
        self.assertNotIn("/ota?url", self.log)

    def test_nobody_presses(self):
        with self.assertRaisesRegex(OtaError, "Nothing was sent"):
            with mock.patch.object(gen1, "WAKE_WAIT", 0):
                self.send()
        self.assertNotIn("/ota?url", self.log)

    def test_asleep_again_is_said(self):
        with self.assertRaisesRegex(OtaError, "already sleeps again"):
            self.send(state=("unknown", ""))

    def test_push_and_restore_wait_for_the_receiver(self):
        tool, seen = gen1._tool("gen1_ota"), []

        def reachable(host, port):
            seen.append(port)
            return len(seen) % 3 == 0
        kw = {"sleeps": True, "assume_yes": True, "say": self.log.append, "sleep": lambda s: None, "reachable": reachable,
              "awake": lambda there: gen1.wait_awake(there, sleep=lambda s: None)}
        with mock.patch.object(tool, "send", return_value="OK"), mock.patch.object(gen1, "wait_for_result",
                                                                                  return_value=("esphome", "ht.local")):
            gen1.push(b"image", "ht.local", b"secret", hosts=["ht.local"], **kw)
        self.assertEqual(seen, [gen1.ESPHOME_PORT] * 3)
        with mock.patch.object(tool, "revert", return_value="OK"):
            gen1.restore("ht.local", b"secret", get=lambda *a, **k: {"type": "SHHT-1", "fw": "v1.14.0"}, **kw)
        self.assertEqual(len(seen), 6)
        with mock.patch.object(tool, "send") as send, self.assertRaisesRegex(OtaError, "Nothing was sent"):
            gen1.push(b"image", "ht.local", b"secret", hosts=[], **{**kw, "awake": lambda there: False})
        send.assert_not_called()


class WaitTests(unittest.TestCase):
    def wait(self, stock, esphome=lambda t: False, seconds=180):
        """stock(t) / esphome(t): does it answer at second t?"""
        now = [0.0]

        def get(*a, **kw):
            if not stock(now[0]):
                raise OSError("gone")
            return {}

        def pause(s):
            now[0] += s
        return gen1.wait_for_result("ip", ["ip"], seconds, get=get, is_open=lambda h, p: esphome(now[0]),
                                    clock=lambda: now[0], sleep=pause)

    def test_esphome_that_stays(self):
        self.assertEqual(self.wait(lambda t: t < 20, lambda t: t > 30), ("esphome", "ip"))

    def test_esphome_that_falls_over(self):
        self.assertEqual(self.wait(lambda t: t > 60, lambda t: 30 < t < 40), ("stock", "ip"))

    def test_the_stock_may_come_back_on_its_own_network(self):
        now = [0.0]

        def get(host, path, **_):
            if host != "192.168.33.1" or now[0] < 30:
                raise OSError("gone")
            return {}

        def pause(s):
            now[0] += s
        found = gen1.wait_for_result("192.168.4.1", ["192.168.4.1"], 180, get=get, is_open=lambda h, p: False,
                                     clock=lambda: now[0], sleep=pause)
        self.assertEqual(found, ("stock", "192.168.33.1"))

    def test_stock_while_it_writes_does_not_count(self):
        self.assertEqual(self.wait(lambda t: True, lambda t: t > 40), ("esphome", "ip"))
        self.assertEqual(self.wait(lambda t: True), ("stock", "ip"))

    def test_nothing_answers(self):
        self.assertEqual(self.wait(lambda t: False), ("unknown", ""))


class GreetingTests(unittest.TestCase):
    def answers(self, greeting):
        with socket.socket() as server:
            server.bind(("127.0.0.1", 0))
            server.listen()

            def serve():
                client = server.accept()[0]
                client.sendall(greeting)
                client.close()
            threading.Thread(target=serve, daemon=True).start()
            return gen1.esphome_answers("127.0.0.1", server.getsockname()[1])

    def test_only_the_greeting_counts(self):
        self.assertTrue(self.answers(b"n" * 16))
        self.assertFalse(self.answers(b"short"))


class PushRestoreTests(unittest.TestCase):
    def setUp(self):
        self.said = []
        self.tool = gen1._tool("gen1_ota")

    def push(self, reply="OK", state=("esphome", "plug.local"), **kw):
        with mock.patch.object(self.tool, "send", return_value=reply) as send, \
                mock.patch.object(gen1, "wait_for_result", return_value=state):
            gen1.push(b"image", "plug.local", b"secret", hosts=["plug.local"], say=self.said.append, sleep=lambda s: None,
                      **{"assume_yes": True, **kw})
        return send

    def test_push(self):
        self.assertEqual(self.push().call_args.args, (b"image", "plug.local", gen1.ESPHOME_PORT, b"secret"))
        self.assertIn("ESPHome is running at plug.local", self.said[-1])

    def test_push_errors(self):
        with self.assertRaisesRegex(OtaError, "--password-file"):
            self.push(reply="ERR auth")
        with self.assertRaisesRegex(OtaError, "did not start"):
            self.push(state=("stock", "192.168.33.1"))
        with self.assertRaisesRegex(OtaError, "Not confirmed"):
            self.push(state=("unknown", ""))
        with self.assertRaisesRegex(OtaError, "Cancelled"):
            self.push(assume_yes=False, ask=lambda q: "no")

    def restore(self, reply="OK", answers="192.168.33.1", **kw):
        def get(host, path, **_):
            if host != answers:
                raise OSError("nothing there")
            return {"type": "SHPLG-S", "fw": "v1.14.0"}
        with mock.patch.object(self.tool, "revert", return_value=reply), mock.patch.object(gen1, "wait_for_stock",
                                                                                          wraps=gen1.wait_for_stock) as wait:
            gen1.restore("plug.local", b"secret", wait=1, say=self.said.append, get=get, sleep=lambda s: None,
                         **{"assume_yes": True, **kw})
        return wait

    def test_restore_finds_the_stock_on_its_own_network(self):
        self.assertEqual(self.restore().call_args.args[0], ["plug.local", "192.168.33.1"])
        self.assertIn("answers at 192.168.33.1", self.said[-1])

    def test_restore_errors(self):
        with self.assertRaisesRegex(OtaError, "--password-file"):
            self.restore(reply="ERR auth")
        with self.assertRaisesRegex(OtaError, "Not confirmed"):
            self.restore(answers="nowhere")
        with self.assertRaisesRegex(OtaError, "Cancelled"):
            self.restore(assume_yes=False, ask=lambda q: "")

    def test_password_order(self):
        with tempfile.TemporaryDirectory() as tmp:
            yaml = Path(tmp) / "a.yaml"
            (Path(tmp) / "secrets.yaml").write_text("g: from-the-config\n", encoding="utf-8")
            text = "gen1_ota:\n  password: !secret 'g'\n"
            file = Path(tmp) / "pw"
            file.write_bytes(b"from-the-file\n")
            args = mock.Mock(password_file=None)
            with mock.patch.dict("os.environ", {"G1OT_PASSWORD": ""}):
                self.assertEqual(ota._gen1_password(args, yaml, text), b"from-the-config")
                with mock.patch("getpass.getpass", return_value="typed"):
                    self.assertEqual(ota._gen1_password(args, None), b"typed")
            with mock.patch.dict("os.environ", {"G1OT_PASSWORD": "from-env"}):
                self.assertEqual(ota._gen1_password(args, yaml, text), b"from-env")
                args.password_file = file
                self.assertEqual(ota._gen1_password(args, yaml, text), b"from-the-file")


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
