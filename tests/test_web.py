"""Run from ShellyOTA/: python -m unittest discover tests

`ota.py web`: the server (token, Host), the form -> arguments step, and the jobs (questions, cancel).
"""

import hashlib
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
from shelly_ota import profile, sender, ui, webjob, webui  # noqa: E402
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

    def package(self) -> Path:
        """A small made-up DuoBulbG3 package, so that this test needs no official firmware."""
        app = b"not a real app " * 100
        part = {"src": "app.bin", "size": len(app), "cs_sha256": hashlib.sha256(app).hexdigest()}
        manifest = {"name": profile.load_profile("DuoBulbG3").package_name, "version": "0.0.0-test", "build_id": "test",
                    "parts": {"app": part}}
        path = self.tmp / "t.zip"
        with zipfile.ZipFile(path, "w") as z:
            z.writestr("manifest.json", json.dumps(manifest))
            z.writestr("app.bin", app)
        return path

    def test_send_asks_through_the_job_and_flashes_only_after_yes(self):
        shelly = FakeShelly(ver="2.2.0")
        self.addCleanup(shelly.addCleanup)
        package = self.package()
        for answer, sent in (("no", 0), ("yes", 1)):
            job = webjob.Job(1, "flash", ["send", "DuoBulbG3", str(package), f"--ip={shelly.addr}", "--port=0",
                                          "--log-port=0", "--timeout=20", "--host=127.0.0.1"])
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

    def test_page_and_logo(self):
        status, body, headers = self.call("/")
        self.assertEqual(status, 200)
        self.assertIn("default-src 'self'", headers["Content-Security-Policy"])
        self.assertEqual(self.call("/logo.png")[0], 200)
        self.assertEqual(self.call("/../ota.py")[0], 404)

    def test_page_loads_nothing_from_elsewhere(self):
        page = webui.PAGE.read_text(encoding="utf-8")
        self.assertEqual(re.findall(r"""(?:src=|href=|url\()\s*["']?\s*(?:https?:)?//""", page), [])


if __name__ == "__main__":
    unittest.main()
