"""What the page of `ota.py web` acts on travels as events of the job (rows, progress, questions, results), not as words
in the messages: a reworded message changes nothing on the page. All devices and packages here are made up."""

import contextlib
import io
import os
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import ota  # noqa: E402
from shelly_ota import logview, profile, sender, webjob, webview  # noqa: E402
from shelly_ota.errors import OtaError  # noqa: E402
from test_sender import FakeShelly  # noqa: E402
from test_web import made_up_official, made_up_package  # noqa: E402


@contextlib.contextmanager
def in_a_job():
    """The events a job would send, as (kind, value)."""
    events = []
    with mock.patch.dict(os.environ, {webjob.MARK_ENV: "m"}), \
            mock.patch.object(webjob, "emit", side_effect=lambda kind, value: events.append((kind, value))):
        yield events


class SendEventTests(unittest.TestCase):
    def send(self, shelly=None, padding=0, asked=None, **kw):
        with tempfile.TemporaryDirectory() as tmp:
            package = made_up_package(Path(tmp))
            if padding:
                with zipfile.ZipFile(package, "a") as z:
                    z.writestr("padding.bin", bytes(padding))
            shelly = shelly or FakeShelly(ver="2.2.0")
            self.addCleanup(shelly.addCleanup)

            def ask(question):
                asked.append(question)
                return "yes"

            kw.setdefault("assume_yes", asked is None)
            with in_a_job() as events, made_up_official(Path(tmp)):
                sender.send(profile.load_profile("DuoBulbG3"), package, shelly.addr, port=0, out=lambda line: None,
                            level=sender.Level.normal, timeout=60, sleep=lambda seconds: None, ask=ask,
                            log_port=0, **kw)
        return events

    @staticmethod
    def rows(events):
        return {value["key"]: value["state"] for kind, value in events if kind == "row"}

    def test_a_dry_run_names_the_rows(self):
        rows = self.rows(self.send(dry_run=True))
        self.assertEqual(rows["device"], "ok")
        self.assertEqual(rows["layout"], "ok")
        self.assertEqual(rows["reach"], "warn")      # the made-up device has no HTTP.GET

    def test_a_flash_reports_progress_and_that_it_was_sent(self):
        events = self.send(shelly=FakeShelly(rate=4_000_000, ver="2.2.0"), padding=16_000_000)
        self.assertIn(("progress", 100), events)
        self.assertIn(("result", {"sent": True}), events)

    def test_the_question_says_its_kind(self):
        asked = []
        self.send(asked=asked)
        self.assertEqual([getattr(q, "kind", None) for q in asked if "flash" in q], ["flash"])

    def test_the_log_of_the_device_reports_progress(self):
        session = logview.Session(level=logview.Level.quiet, out=lambda line: None)
        with in_a_job() as events, mock.patch.object(logview, "classify", return_value=logview.Entry(
                "progress", logview.Level.normal, "any words", percent=40)):
            session._take(mock.Mock(spec=logview.LogRecord, raw="x", message="x"))
        self.assertEqual(events, [("progress", 40)])


class JobEventTests(unittest.TestCase):
    """The server keeps the events of a job; the page's view is made of them alone."""

    def events(self, *messages):
        store = webjob.Events()
        for message in messages:
            store.take(message)
        return store.snapshot()

    def states(self, events, done=True, passed=True, failed=""):
        return [r["state"] for r in webview.check_rows(events, done, passed, failed)]

    def test_a_warning_is_not_undone_by_a_later_ok(self):
        events = self.events({"row": {"key": "layout", "state": "warn", "note": "why"}},
                             {"row": {"key": "layout", "state": "ok", "note": ""}})
        self.assertEqual(events["rows"]["layout"], {"state": "warn", "note": "why"})

    def test_rows(self):
        passed = self.events({"row": {"key": "reach", "state": "warn", "note": "timeout"}})
        self.assertEqual(self.states(passed), ["ok", "ok", "ok", "skip", "warn"])
        self.assertEqual(webview.check_rows(passed, True, True)[4]["note"], "timeout")
        nothing = self.events()
        self.assertEqual(self.states(nothing, passed=False), [""] * 5)
        self.assertEqual(self.states(nothing, passed=False, failed="device"), ["bad", "", "", "", ""])

    def test_flash_phases(self):
        self.assertEqual(webview.flash_phase(self.events()), {"at": 0, "percent": None, "confirmed": False})
        self.assertEqual(webview.flash_phase(self.events({"progress": 40}))["at"], 1)
        self.assertEqual(webview.flash_phase(self.events({"progress": 40}, {"downloaded": True}))["at"], 1)
        self.assertEqual(webview.flash_phase(self.events({"downloaded": True}))["at"], 2)
        done = self.events({"progress": 40}, {"downloaded": True}, {"confirmed": True})
        self.assertEqual(webview.flash_phase(done), {"at": 2, "percent": 40, "confirmed": True})


class CauseTests(unittest.TestCase):
    def test_a_job_reports_the_cause_beside_the_message(self):
        def fail(args):
            raise OtaError("worded any way", cause="slot")

        parser = mock.Mock()
        parser.parse_args.return_value = mock.Mock(func=fail, color="never", quiet=True)
        out = io.StringIO()
        with mock.patch.dict(os.environ, {webjob.MARK_ENV: "m"}), mock.patch.object(ota, "build_parser", return_value=parser), \
                mock.patch.object(webjob, "handle_cancel"), contextlib.redirect_stdout(out), \
                contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            ota.main()
        self.assertIn('\x1em {"result": {"failed": "slot"}}', out.getvalue())


if __name__ == "__main__":
    unittest.main()
