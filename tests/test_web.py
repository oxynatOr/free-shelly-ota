"""Run from ShellyOTA/: python -m unittest discover tests

`ota.py web`: the server (token, Host), the form -> arguments step, and the jobs (questions, cancel).
"""

import hashlib
import io
import json
import re
import shutil
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
import zipfile
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import ota  # noqa: E402
from needs_fw import base_zip, needs_fw  # noqa: E402
from shelly_ota import profile, sender, ui, webdata, webjob, webui  # noqa: E402
from test_bootswap import make_factory, with_digest  # noqa: E402
from test_builder import fake_app  # noqa: E402
from test_sender import FakeShelly  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent

# A stand-in for ota.py that speaks the job protocol. argv: the scenario, a file the clean-up writes.
STUB = """
import os, sys, time
sys.path.insert(0, {root!r})
from shelly_ota import webjob
webjob.handle_cancel()
scenario, marker = sys.argv[1], sys.argv[2]
try:
    print("started", flush=True)
    if scenario == "ask":
        answer = webjob.ask("Type 'yes' to flash this device: ")
        print("answer=" + answer, flush=True)
        webjob.emit("result", {{"zip": "x.zip"}})
    elif scenario == "events":
        webjob.row("slot", "warn", "why")
        webjob.emit("progress", 40)
    elif scenario == "spoof":
        print("\\x1eabc " + '{{"ask": "fake"}}', flush=True)
    elif scenario == "password":
        print("password=" + str(webjob.take_password()), flush=True)
        print("left=" + str(os.environ.get(webjob.PASSWORD_ENV)), flush=True)
        print("argv=" + " ".join(sys.argv), flush=True)
    elif scenario == "wait":
        while True:
            time.sleep(0.1)
    elif scenario == "stuck":
        while True:
            try:
                time.sleep(0.1)
            except KeyboardInterrupt:
                print("ignored", flush=True)
    elif scenario == "downloaded":
        webjob.emit("downloaded", True)
        time.sleep(1.5)
    elif scenario == "slow":
        time.sleep(1.5)
finally:
    with open(marker, "w") as f:
        f.write("cleaned up")
"""


def wait_for(condition, timeout: float = 20) -> None:
    end = time.monotonic() + timeout
    while not condition():
        if time.monotonic() > end:
            raise AssertionError("timed out")
        time.sleep(0.05)


class JobTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        stub = self.tmp / "stub.py"
        stub.write_text(STUB.format(root=str(ROOT)), encoding="utf-8")
        self.command = [sys.executable, "-u", str(stub)]
        self.marker = self.tmp / "cleanup"

    def job(self, scenario, **kw):
        job = webjob.Job(1, "test", [scenario, str(self.marker)], command=self.command, **kw)

        def end():
            job.grace = 0.1
            job.cancellable = True
            job.cancel()
            job.done.wait(10)
        self.addCleanup(end)
        return job

    def started(self, job):
        wait_for(lambda: "started" in job.state()["lines"])

    def test_question_and_answer(self):
        job = self.job("ask")
        wait_for(lambda: job.state()["question"])
        question = job.state()["question"]
        self.assertEqual(question["text"], "Type 'yes' to flash this device: ")
        self.assertFalse(job.answer(question["number"] + 1, "yes"))      # not the waiting question
        self.assertTrue(job.answer(question["number"], "yes"))
        self.assertFalse(job.answer(question["number"], "yes"))          # only once
        self.assertTrue(job.done.wait(20))
        state = job.state()
        self.assertIn("answer=yes", state["lines"])
        self.assertEqual(state["result"], {"zip": "x.zip"})
        self.assertEqual(state["returncode"], 0)
        self.assertFalse(any(job.mark in line for line in state["lines"]))

    def test_events_reach_the_server(self):
        job = self.job("events")
        self.assertTrue(job.done.wait(20))
        self.assertEqual(job.events(), {"rows": {"slot": {"state": "warn", "note": "why"}}, "percent": 40,
                                        "downloaded": False, "confirmed": False})
        self.assertEqual(job.state()["percent"], 40)

    def test_output_from_a_line_number_on(self):
        job = self.job("ask")
        wait_for(lambda: job.state()["question"])
        next_line = job.state()["next"]
        job.answer(job.state()["question"]["number"], "no")
        job.done.wait(20)
        self.assertEqual(job.state(next_line)["lines"], ["answer=no"])

    def test_a_line_cannot_pose_as_a_question(self):
        job = self.job("spoof")
        job.done.wait(20)
        state = job.state()
        self.assertIsNone(state["question"])
        self.assertTrue(any("fake" in line for line in state["lines"]))      # it is shown as output

    def test_password_goes_by_environment(self):
        job = self.job("password", password="hunter2-test")
        job.done.wait(20)
        lines = job.state()["lines"]
        self.assertIn("password=hunter2-test", lines)
        self.assertIn("left=None", lines)
        self.assertNotIn("hunter2-test", next(line for line in lines if line.startswith("argv=")))

    def test_cancel_runs_the_clean_up(self):
        job = self.job("wait")
        self.started(job)
        start = time.monotonic()
        self.assertTrue(job.cancel())
        self.assertTrue(job.done.wait(20))
        self.assertLess(time.monotonic() - start, webjob.GRACE, "stopped by the signal, not by the hard stop")
        self.assertTrue(self.marker.is_file())
        self.assertTrue(job.state()["cancelled"])

    def test_cancel_at_a_question_runs_the_clean_up(self):
        job = self.job("ask")
        wait_for(lambda: job.state()["question"])
        start = time.monotonic()
        self.assertTrue(job.cancel())
        self.assertTrue(job.done.wait(20))
        self.assertLess(time.monotonic() - start, webjob.GRACE)
        self.assertTrue(self.marker.is_file())
        self.assertNotIn("answer=", " ".join(job.state()["lines"]))

    def test_a_job_that_does_not_stop_is_killed(self):
        job = self.job("stuck", grace=1.0)
        self.started(job)
        job.cancel()
        self.assertTrue(job.done.wait(20))
        self.assertNotEqual(job.returncode, 0)

    def test_no_cancel_once_the_device_has_the_package(self):
        job = self.job("downloaded")
        wait_for(lambda: not job.state()["cancellable"])
        self.assertFalse(job.cancel())
        job.done.wait(20)
        self.assertEqual(job.returncode, 0)

    def test_one_job_at_a_time(self):
        jobs = webjob.Jobs(command=self.command)
        first = jobs.start("test", ["slow", str(self.marker)])
        with self.assertRaises(webjob.Busy):
            jobs.start("test", ["slow", str(self.marker)])
        self.assertTrue(first.done.wait(20))
        second = jobs.start("test", ["slow", str(self.marker)])
        self.assertEqual(second.number, 2)
        jobs.stop()
        self.assertTrue(second.done.is_set())

    def test_send_asks_through_the_job_and_flashes_only_after_yes(self):
        shelly = FakeShelly(ver="2.2.0")
        self.addCleanup(shelly.addCleanup)
        package = made_up_package(self.tmp)
        (self.tmp / "official").mkdir()
        official = made_up_package(self.tmp / "official", parts=("app", "boot"))
        # the real ota.py in a process of its own, with a made-up official package in place of the firmware cache
        runner = self.tmp / "run_ota.py"
        runner.write_text(f"import sys\nfrom pathlib import Path\nsys.path.insert(0, {str(ROOT)!r})\nimport ota\n"
                          f"ota.sender.official_zip_for = lambda *a, **k: Path({str(official)!r})\nsys.exit(ota.main())\n",
                          encoding="utf-8")
        for answer, sent in (("no", 0), ("yes", 1)):
            job = webjob.Job(1, "flash", ["send", "DuoBulbG3", str(package), f"--ip={shelly.addr}", "--port=0",
                                          "--log-port=0", "--timeout=20", "--host=127.0.0.1"],
                             command=[sys.executable, "-u", str(runner)])
            self.addCleanup(job.cancel)
            wait_for(lambda: job.state()["question"] or job.done.is_set(), 60)
            question = job.state()["question"]
            self.assertIsNotNone(question, job.state()["lines"])
            self.assertIn("Type 'yes' to flash", question["text"])
            job.answer(question["number"], answer)
            self.assertTrue(job.done.wait(60))
            self.assertEqual(len(shelly.updates), sent, job.state()["lines"])
        self.assertFalse(job.cancellable)


class ArgumentTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        for name in ("app.ota.bin", "app.factory.bin", "app.yaml", "p.zip"):
            (self.tmp / name).write_bytes(b"x")
        self.app, self.factory, self.yaml, self.zip = (str((self.tmp / n).resolve())
                                                       for n in ("app.ota.bin", "app.factory.bin", "app.yaml", "p.zip"))

    def parsed(self, action, form):
        argv = webui.job_arguments(action, form)
        return argv, ota.build_parser().parse_args(argv)

    def test_build_from_the_factory_image_alone(self):
        argv, args = self.parsed("build", {"device": "PlugMG3", "factory": self.factory})
        self.assertEqual(argv, ["build", "PlugMG3", "--esphome-factory=" + self.factory])
        self.assertIsNone(args.app)

    def test_build_with_everything(self):
        _, args = self.parsed("build", {"device": "PlugMG3", "app": self.app, "factory": self.factory, "yaml": self.yaml,
                                        "tag": "test", "replace": True})
        self.assertEqual((str(args.app), str(args.esphome_yaml), args.tag, args.force), (self.app, self.yaml, "test", True))

    def test_check_flash_and_restore(self):
        form = {"device": "PlugMG3", "zip": self.zip, "ip": "192.168.33.1"}
        _, check = self.parsed("check", form)
        _, flash = self.parsed("flash", form)
        _, restore = self.parsed("restore", form)
        self.assertTrue(check.dry_run)
        self.assertFalse(flash.dry_run)
        self.assertEqual(flash.log_file, ota.LOG_FILE_AUTO)
        for args in (check, flash, restore):
            self.assertEqual((args.ip, args.yes, args.force, args.ignore_slot), ("192.168.33.1", False, False, False))

    def test_refused_forms(self):
        good = {"device": "PlugMG3", "zip": self.zip, "ip": "192.168.33.1", "factory": self.factory}
        for action, change in (("flash", {"device": "--yes"}), ("flash", {"ip": "--yes"}), ("flash", {"ip": ""}),
                               ("flash", {"ip": "a b"}), ("flash", {"zip": self.app}), ("flash", {"zip": "--yes"}),
                               ("build", {"factory": ""}), ("build", {"factory": str(self.tmp / "no.bin")}),
                               ("build", {"tag": "../x"}), ("clean", {})):
            with self.subTest(action=action, change=change), self.assertRaises(webui.BadRequest):
                webui.job_arguments(action, {**good, **change})


class BuildHookTests(unittest.TestCase):
    @needs_fw
    def test_build_tells_the_page_where_the_package_is(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        official = base_zip("PlugMG3")
        (tmp / "f.bin").write_bytes(make_factory(official, with_digest(fake_app(100_000))))
        args = ota.build_parser().parse_args(["build", "PlugMG3", f"--esphome-factory={tmp / 'f.bin'}",
                                              f"--official={official}", "-o", str(tmp / "out.zip")])
        with mock.patch.object(webjob, "emit") as emit, mock.patch.object(ui, "say"):
            ota.cmd_build(args)
        emit.assert_called_once_with("result", {"zip": str((tmp / "out.zip").resolve())})


class SendHookTests(unittest.TestCase):
    """What ota.py hands to sender.send, in a job and in a terminal."""

    def run_send(self, env):
        args = ota.build_parser().parse_args(["send", "PlugMG3", "p.zip", "--password=typed"])
        with mock.patch.dict("os.environ", env), mock.patch.object(sender, "send") as send:
            ota._send(args, Path("p.zip"))
        return send.call_args.kwargs

    def test_in_a_terminal_nothing_changes(self):
        kwargs = self.run_send({webjob.MARK_ENV: ""})
        self.assertNotIn("ask", kwargs)
        self.assertNotIn("on_downloaded", kwargs)
        self.assertEqual(kwargs["password"], "typed")

    def test_in_a_job_the_page_answers(self):
        kwargs = self.run_send({webjob.MARK_ENV: "mark", webjob.PASSWORD_ENV: "from-the-page"})
        self.assertIs(kwargs["ask"], webjob.ask)
        self.assertIn("on_downloaded", kwargs)
        self.assertEqual(kwargs["password"], "from-the-page")


def made_up_package(folder: Path, device: str = "DuoBulbG3", parts=("app",)) -> Path:
    """A small made-up package, so that a test needs no official firmware."""
    app = b"not a real app " * 100
    manifest = {"name": profile.load_profile(device).package_name, "version": "0.0.0-test", "build_id": "test",
                "parts": {name: {"src": name + ".bin", "size": len(app), "cs_sha256": hashlib.sha256(app).hexdigest()}
                          for name in parts}}
    path = folder / "t.zip"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("manifest.json", json.dumps(manifest))
        for name in parts:
            z.writestr(name + ".bin", app)
    return path


def made_up_official(folder: Path):
    """Patches the cache: a made-up official package for `send` to compare with, so that a test needs no official firmware."""
    (folder / "official").mkdir()
    official = made_up_package(folder / "official", parts=("app", "boot"))
    return mock.patch.object(sender, "official_zip_for", return_value=official)


class DataTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def test_every_profile_has_its_state(self):
        rows = webdata.profiles()
        self.assertEqual([r["name"] for r in rows], profile.list_devices())
        self.assertEqual([r["name"] for r in rows if r["name"] not in webdata.states()], [])
        self.assertIn("✅", {r["state"] for r in rows})

    def test_a_gen1_shelly_is_named(self):
        def no_rpc(*a, **k):
            try:
                raise urllib.error.HTTPError("u", 404, "Not Found", {}, None)
            except urllib.error.HTTPError as e:
                raise webdata.rpc.DeviceUnreachable("no") from e
        with mock.patch.object(sender, "device_info", side_effect=no_rpc), \
                mock.patch.object(webdata, "gen1_type", return_value="SHPLG-S"):
            self.assertEqual(webdata.read_device("192.168.33.1")["gen1"], "SHPLG-S")

    def test_a_silent_address_is_not_asked_twice(self):
        with mock.patch.object(sender, "device_info", side_effect=webdata.rpc.DeviceUnreachable("no")), \
                mock.patch.object(webdata, "gen1_type") as gen1:
            self.assertIsNone(webdata.read_device("192.168.33.1")["gen1"])
        gen1.assert_not_called()

    def test_gen1_type_reads_only_a_first_generation_answer(self):
        for reply, expected in ((b'{"type":"SHSW-1","fw":"x"}', "SHSW-1"), (b'{"type":"x","gen":2}', None), (b"[]", None), (b"<html>", None)):
            with mock.patch.object(webdata.urllib.request, "urlopen", return_value=io.BytesIO(reply)):
                self.assertEqual(webdata.gen1_type("192.168.33.1"), expected, reply)

    def test_a_beta_profile_is_never_preselected(self):
        with mock.patch.object(sender, "device_info", return_value={"app": "PlugMG3", "ver": "2.2.0-beta2"}):
            d = webdata.read_device("192.168.33.1")
        self.assertEqual((d["matches"], d["pick"]), (["PlugMG3", "PlugMG3-beta"], "PlugMG3"))
        self.assertEqual([r["name"] for r in webdata.profiles() if r["beta"]], ["PlugMG3-beta"])

    def test_device_pages_only(self):
        self.assertIn(b"Plug M", webdata.device_page("PlugMG3"))
        for name in ("../commands", "..\\commands", "PlugMG3.md", "nope", ""):
            self.assertIsNone(webdata.device_page(name), name)

    def test_files_are_told_apart_by_content(self):
        app = fake_app(100_000)
        for data, kind in ((app, "app"), (b"\xe9" + bytes(0x20000), "factory"),
                           (b"\xff" * 0x1000 + b"\xe9" + bytes(0x20000), "factory"),      # classic ESP32
                           (made_up_package(self.tmp).read_bytes(), "zip")):
            self.assertEqual(webdata.kind_of(data), kind)
        for data in (b"", b"hello", b"\xe9" + bytes(100), bytes(0x20000)):
            with self.assertRaises(ValueError):
                webdata.kind_of(data)

    def test_file_names_stay_in_their_folder(self):
        for name, kind, want in (("a b.factory.bin", "factory", "a_b.factory.bin"), ("..\\..\\x.bin", "app", "x.bin"),
                                 ("../../.hidden.zip", "zip", "hidden.zip"), ("--yes.bin", "app", "yes.bin"),
                                 (".bin", "app", "upload.bin")):
            self.assertEqual(webdata.safe_name(name, kind), want, name)
        with self.assertRaises(ValueError):
            webdata.safe_name("x.bin", "zip")

    def test_read_device(self):
        shelly = FakeShelly(app="PlugMG3")
        self.addCleanup(shelly.addCleanup)
        found = webdata.read_device(shelly.addr)
        self.assertTrue(found["found"])
        self.assertIn("PlugMG3", found["matches"])
        self.assertEqual(shelly.updates, [])
        self.assertFalse(webdata.read_device("127.0.0.1:9")["found"])

    def test_package_summary(self):
        with mock.patch.object(sender, "official_zip_for", return_value=None):
            summary = webdata.package_summary(made_up_package(self.tmp, parts=("app", "nvs")), "DuoBulbG3")
        self.assertEqual((summary["wipes"], summary["replaces_boot"], summary["parts"]), (True, None, ["app", "nvs"]))
        with self.assertRaises(ota.builder.OtaError):
            webdata.package_summary(made_up_package(self.tmp), "PlugMG3")          # another model's package


class Stage3ArgumentTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        for name in ("a.yaml", "b.yml", "ca.pem", "f.bin"):
            (self.tmp / name).write_bytes(b"x")

    def parsed(self, action, form):
        return ota.build_parser().parse_args(webui.job_arguments(action, {"device": "PlugMG3", **form}))

    def test_another_port(self):
        form = {"ip": "192.168.33.1", "zip": str(self.tmp / "f.bin"), "port": "8010"}
        (self.tmp / "p.zip").write_bytes(b"x")
        form["zip"] = str(self.tmp / "p.zip")
        for action in ("check", "flash", "restore"):
            self.assertEqual(self.parsed(action, form).port, 8010, action)
            self.assertEqual(self.parsed(action, {**form, "port": ""}).port, 8000, action)
        for bad in ("80", "70000", "8000 --yes", "-1"):
            with self.assertRaises(webui.BadRequest, msg=bad):
                webui.job_arguments("check", {"device": "PlugMG3", **form, "port": bad})

    def test_compile(self):
        for name in ("a.yaml", "b.yml"):
            args = self.parsed("compile", {"yaml": str(self.tmp / name), "tag": "x", "replace": True})
            self.assertEqual((args.compile.name, args.app, args.esphome_factory, args.tag, args.force, args.download),
                             (name, None, None, "x", True, False))
        for yaml in ("", str(self.tmp / "f.bin"), "--runner=docker"):
            with self.assertRaises(webui.BadRequest):
                webui.job_arguments("compile", {"device": "PlugMG3", "yaml": yaml})

    def test_fetch_checks_tls_unless_told_not_to(self):
        plain = self.parsed("fetch", {})
        self.assertEqual((plain.insecure, plain.cafile, plain.refresh, plain.channel), (False, None, True, "stable"))
        self.assertFalse(self.parsed("fetch", {"insecure": "yes"}).insecure)          # only a real tick
        self.assertTrue(self.parsed("fetch", {"insecure": True}).insecure)
        both = self.parsed("fetch", {"insecure": True, "cafile": str(self.tmp / "ca.pem"), "beta": True,
                                     "from_version": "1.4.4"})
        self.assertEqual((both.insecure, both.cafile.name, both.channel, both.from_version),
                         (False, "ca.pem", "beta", "1.4.4"))                           # the CA file wins
        for form in ({"from_version": "--insecure"}, {"from_version": "x"}, {"cafile": str(self.tmp / "f.bin")}):
            with self.subTest(form=form), self.assertRaises(webui.BadRequest):
                webui.job_arguments("fetch", {"device": "PlugMG3", **form})

    def test_ca(self):
        self.assertEqual(webui.job_arguments("ca", {}), ["ca"])


class Stage3DataTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def test_add_on_block_for_every_profile_and_layout(self):
        for name in profile.list_devices():
            layouts = webdata.esp32(name)
            self.assertEqual(len(layouts), len(profile.load_profile(name).variants()), name)
            for layout in layouts:
                self.assertIn(f"  partitions: {layout['csv_name']}\n", layout["block"])
                self.assertIn("app_0", layout["csv"])

    def test_skeleton_writes_config_and_csv_and_replaces_nothing(self):
        made = webdata.start_skeleton("PlugMG3", str(self.tmp), "my-plug")
        self.assertEqual(Path(made["yaml"]), self.tmp.resolve() / "my-plug.yaml")
        self.assertIn("wifi_ssid", made["missing_secrets"])
        self.assertTrue((self.tmp / "PlugMG3-stock.csv").is_file())
        (self.tmp / "my-plug.yaml").write_text("mine", encoding="utf-8")
        with self.assertRaises(ValueError):
            webdata.start_skeleton("PlugMG3", str(self.tmp), "my-plug")
        self.assertEqual((self.tmp / "my-plug.yaml").read_text(encoding="utf-8"), "mine")
        (self.tmp / "secrets.yaml").write_text("wifi_ssid: a\nwifi_password: b\n", encoding="utf-8")
        self.assertEqual(webdata.start_skeleton("PlugMG3", str(self.tmp), "two")["missing_secrets"],
                         ["ap_password", "api_key"])

    def test_skeleton_stays_in_its_folder(self):
        for name in ("", "../x", "a/b", "a\\b", "secrets", ".x", "-x"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                webdata.start_skeleton("PlugMG3", str(self.tmp), name)
        with self.assertRaises(ValueError):
            webdata.start_skeleton("PlugMG3", "relative", "x")
        self.assertEqual(list(self.tmp.iterdir()), [])

    def test_csv_is_not_replaced(self):
        (self.tmp / "PlugMG3-stock.csv").write_text("mine", encoding="utf-8")
        self.assertNotIn("PlugMG3-stock.csv", webdata.copy_csv("PlugMG3", str(self.tmp)))
        self.assertEqual((self.tmp / "PlugMG3-stock.csv").read_text(encoding="utf-8"), "mine")

    def test_browse_shows_folders_and_one_kind_of_file(self):
        (self.tmp / "sub").mkdir()
        (self.tmp / ".git").mkdir()
        for name in ("a.yaml", "secrets.yaml", "b.pem", "c.txt"):
            (self.tmp / name).write_text("x", encoding="utf-8")
        for kind, files in (("yaml", ["a.yaml"]), ("pem", ["b.pem"]), ("folder", [])):
            shown = webdata.browse(str(self.tmp), kind)
            self.assertEqual(([f["name"] for f in shown["folders"]], [f["name"] for f in shown["files"]]), (["sub"], files))
        self.assertTrue(webdata.browse("", "yaml")["dir"])
        for folder, kind in ((str(self.tmp), "bin"), (str(self.tmp / "no"), "yaml")):
            with self.assertRaises(ValueError):
                webdata.browse(folder, kind)


class ServerTests(unittest.TestCase):
    def setUp(self):
        self.jobs = mock.Mock(spec=webjob.Jobs)
        self.jobs.current = None
        self.server = webui.Server(0, jobs=self.jobs)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def call(self, path, data=None, *, token=None, host=None, kind="application/json"):
        headers = {"X-Token": self.server.token if token is None else token, "Content-Type": kind}
        if host:
            headers["Host"] = host
        request = urllib.request.Request(f"http://127.0.0.1:{self.server.port}{path}", headers=headers,
                                         data=None if data is None else json.dumps(data).encode())
        try:
            with urllib.request.urlopen(request, timeout=10) as r:
                return r.status, r.read(), r.headers
        except urllib.error.HTTPError as e:
            return e.code, e.read(), e.headers

    def test_only_this_pc(self):
        self.assertEqual(self.server.server_address[0], "127.0.0.1")
        self.assertIn(f"#token={self.server.token}", self.server.url)

    def test_token(self):
        self.assertEqual(self.call("/api/job/state", {})[0], 200)
        for token in ("", "wrong"):
            self.assertEqual(self.call("/api/job/state", {}, token=token)[0], 403)
            self.assertEqual(self.call("/api/job/start", {"action": "flash", "form": {}}, token=token)[0], 403)
        self.jobs.start.assert_not_called()

    def test_foreign_host(self):
        for path, data in (("/", None), ("/api/job/state", {})):
            self.assertEqual(self.call(path, data, host="evil.example")[0], 403)

    def test_only_json(self):
        self.assertEqual(self.call("/api/job/state", {}, kind="text/plain")[0], 400)

    def test_bad_form_starts_nothing(self):
        status, body, _ = self.call("/api/job/start", {"action": "flash", "form": {"device": "--yes"}})
        self.assertEqual(status, 400)
        self.assertIn("error", json.loads(body))
        self.jobs.start.assert_not_called()

    def test_busy(self):
        self.jobs.start.side_effect = webjob.Busy("Another job is still running.")
        form = {"device": profile.list_devices()[0], "ip": "192.168.33.1"}
        self.assertEqual(self.call("/api/job/start", {"action": "restore", "form": form})[0], 409)

    def test_answer_and_cancel_name_their_job(self):
        self.jobs.current = mock.Mock(number=3)
        self.assertEqual(self.call("/api/job/cancel", {"job": 2})[0], 409)
        self.jobs.current.cancel.assert_not_called()
        self.jobs.current.cancel.return_value = True
        self.assertEqual(self.call("/api/job/cancel", {"job": 3})[0], 200)

    def test_search(self):
        devices = [{"ip": "192.168.33.1", "found": False}]
        with mock.patch.object(webdata, "find_devices", return_value=devices) as find:
            status, body, _ = self.call("/api/search", {})
            self.assertEqual((status, json.loads(body)), (200, {"devices": devices}))
            self.jobs.current = mock.Mock(number=1, done=threading.Event())
            self.assertEqual(self.call("/api/search", {})[0], 409)          # not while a job runs
            self.assertEqual(find.call_count, 1)

    def test_doctor(self):
        rows = [webui.doctor.Row("NOTE", "Compiler", "none")]
        with mock.patch.object(webui.doctor, "check", return_value=rows) as check:
            status, body, _ = self.call("/api/doctor", {})
        self.assertEqual((status, json.loads(body)), (200, {"rows": [{"state": "NOTE", "name": "Compiler", "text": "none"}]}))
        check.assert_called_once_with(web=True)
        self.assertEqual(self.call("/api/doctor", {}, token="wrong")[0], 403)

    def test_page_and_logo(self):
        status, body, headers = self.call("/")
        self.assertEqual(status, 200)
        self.assertIn("default-src 'self'", headers["Content-Security-Policy"])
        self.assertEqual(self.call("/logo.png")[0], 200)
        self.assertEqual(self.call("/../ota.py")[0], 404)

    def upload(self, data: bytes, name: str, token=None):
        headers = {"X-Token": self.server.token if token is None else token, "X-Filename": name,
                   "Content-Type": "application/octet-stream"}
        request = urllib.request.Request(f"http://127.0.0.1:{self.server.port}/api/upload", data=data, headers=headers)
        try:
            with urllib.request.urlopen(request, timeout=10) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def test_upload(self):
        status, first = self.upload(fake_app(100_000), "firmware.ota.bin")        # larger than a JSON request may be
        self.assertEqual((status, first["kind"], first["name"]), (200, "app", "firmware.ota.bin"))
        status, second = self.upload(fake_app(100_000), "firmware.ota.bin")
        self.assertNotEqual(first["path"], second["path"])
        self.assertTrue(Path(first["path"]).is_relative_to(self.server.uploads))
        self.assertEqual(self.upload(b"hello", "x.bin")[0], 400)
        self.assertEqual(self.upload(b"hello", "x.bin", token="wrong")[0], 403)

    def test_uploads_are_removed_with_the_server(self):
        server = webui.Server(0, jobs=self.jobs)
        server.store("a.ota.bin", fake_app(1000))
        server.server_close()
        self.assertFalse(server.uploads.exists())

    def test_every_element_the_script_uses_is_on_the_page(self):
        page = webui.PAGE.read_text(encoding="utf-8")
        ids = set(re.findall(r'\bid="([\w-]+)"', page))
        used = set(re.findall(r'\$\("([\w-]+)"\)', page))
        self.assertEqual(used - ids - {"why"}, set())
        self.assertNotIn("innerHTML", page)          # names from a device or a log are shown as text only

    def test_page_loads_nothing_from_elsewhere(self):
        page = webui.PAGE.read_text(encoding="utf-8")
        self.assertEqual(re.findall(r"""(?:src=|href=|url\()\s*["']?\s*(?:https?:)?//""", page), [])


if __name__ == "__main__":
    unittest.main()
