"""Jobs of `ota.py web`: every job is an `ota.py` process of its own, so the page runs the same commands as the terminal.

The job writes its normal output into a pipe. What the page has to act on (a question, a result) is one line that starts
with a mark only this job and the server know, so a line from a device's log cannot pose as one. A question is answered
on the job's stdin. Cancelling is Ctrl+C for the job alone, then a hard stop if it does not end.
"""

from __future__ import annotations

import json
import os
import re
import secrets
import signal
import subprocess
import sys
import threading

from . import MODULE_DIR, ui

MARK_ENV = "FREE_SHELLY_WEB_JOB"             # set for a job: the random mark of its marked lines
PASSWORD_ENV = "FREE_SHELLY_WEB_PASSWORD"    # the device password: not in the argument list, which other programs can read

GRACE = 10.0          # seconds a cancelled job gets to clean up (the device's debug log is switched off again)
MAX_LINES = 20000     # output kept for the page
ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")


# --- inside the job --------------------------------------------------------------------------------------------------

def active() -> bool:
    return bool(os.environ.get(MARK_ENV))


def emit(kind: str, value) -> None:
    """One marked line for the server. Does nothing outside a job."""
    mark = os.environ.get(MARK_ENV)
    if not mark:
        return
    ui.write_raw(f"\x1e{mark} {json.dumps({kind: value})}\n")      # the device log is printed from another thread


class Question(str):
    """A question with its kind, so that the page knows which buttons it needs: "flash" (type yes), "yesno" or "seconds"."""

    def __new__(cls, text: str, kind: str):
        question = super().__new__(cls, text)
        question.kind = kind
        return question


def row(key: str, state: str, note: str = "") -> None:
    """A row of the page's check: "ok", or "warn" with the note to show under it."""
    emit("row", {"key": key, "state": state, "note": note})


def ask(question: str) -> str:
    """input() of a job: the page shows the question, the answer comes on stdin. A closed stdin is a cancel."""
    emit("ask", {"text": question, "kind": getattr(question, "kind", "")})
    line = sys.stdin.readline()
    if not line:
        raise KeyboardInterrupt
    return line.rstrip("\r\n")


def take_password() -> str | None:
    """The password the server handed over, removed so that programs the job starts do not get it."""
    return os.environ.pop(PASSWORD_ENV, None) if active() else None


def handle_cancel() -> None:
    """In a job: the signal the server cancels with raises KeyboardInterrupt, so the clean-up runs."""
    if not active():
        return
    for name in ("SIGINT", "SIGBREAK"):      # SIGBREAK: Windows
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), signal.default_int_handler)


# --- in the server ---------------------------------------------------------------------------------------------------

class Events:
    """What a run has reported for the page's view (webview)."""

    def __init__(self):
        self.rows: dict[str, dict] = {}
        self.percent: int | None = None
        self.downloaded = False
        self.confirmed = False

    def take(self, message: dict) -> None:
        if "row" in message:
            row = message["row"]
            if self.rows.get(row["key"], {}).get("state") != "warn":      # a later "ok" does not undo a warning
                self.rows[row["key"]] = {"state": row["state"], "note": row["note"]}
        if "progress" in message:
            self.percent = min(100, int(message["progress"]))
        self.downloaded = self.downloaded or "downloaded" in message
        self.confirmed = self.confirmed or "confirmed" in message

    def snapshot(self) -> dict:
        return {"rows": dict(self.rows), "percent": self.percent, "downloaded": self.downloaded, "confirmed": self.confirmed}


class Busy(Exception):
    """Only one job runs at a time: two would fight over the ports."""


class Job:
    def __init__(self, number: int, action: str, argv: list[str], *, password: str | None = None,
                 command: list[str] | None = None, grace: float = GRACE):
        self.number = number
        self.action = action
        self.grace = grace
        self.mark = secrets.token_hex(16)
        env = dict(os.environ, **{MARK_ENV: self.mark, "PYTHONIOENCODING": "utf-8:replace"})
        env.pop(PASSWORD_ENV, None)
        if password:
            env[PASSWORD_ENV] = password
        own_group = ({"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt"
                     else {"start_new_session": True})
        command = command or [sys.executable, "-u", str(MODULE_DIR / "ota.py")]
        self.proc = subprocess.Popen([*command, *argv], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=subprocess.STDOUT, env=env, **own_group)
        self._lock = threading.RLock()
        self._lines: list[str] = []
        self._dropped = 0                   # lines removed from the start of _lines
        self._question: tuple[int, str, str] | None = None
        self._events = Events()
        self._asked = 0
        self.result: dict = {}
        self.returncode: int | None = None
        self.cancelled = False
        self.cancellable = True             # False once the device has the whole package
        self.done = threading.Event()
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self) -> None:
        mark = f"\x1e{self.mark} "
        while raw := self.proc.stdout.readline(65536):
            text = raw.decode("utf-8", errors="replace").rstrip("\r\n")
            before, found, marked = text.partition(mark)
            if found:
                if before:
                    self._add(before)
                self._marked(marked)
            else:
                self._add(text)
        code = self.proc.wait()
        with self._lock:
            self.returncode = code
            self._question = None
        for pipe in (self.proc.stdin, self.proc.stdout):
            try:
                pipe.close()
            except OSError:
                pass
        self.done.set()

    def _add(self, text: str) -> None:
        text = ANSI.sub("", text.split("\r")[-1])
        with self._lock:
            self._lines.append(text)
            if len(self._lines) > MAX_LINES:
                extra = len(self._lines) - MAX_LINES
                del self._lines[:extra]
                self._dropped += extra

    def _marked(self, payload: str) -> None:
        try:
            message = json.loads(payload)
        except ValueError:
            return
        with self._lock:
            self._events.take(message)
            if "ask" in message:
                self._asked += 1
                self._question = (self._asked, str(message["ask"]["text"]), str(message["ask"]["kind"]))
            if "result" in message:
                self.result.update(message["result"])
            if "downloaded" in message:
                self.cancellable = False

    def answer(self, number: int, text: str) -> bool:
        """The answer to the question with this number; False if that question is not waiting (any more)."""
        with self._lock:
            if self._question is None or self._question[0] != number:
                return False
            self._question = None
            try:
                self.proc.stdin.write((" ".join(text.splitlines()) + "\n").encode("utf-8"))
                self.proc.stdin.flush()
            except (OSError, ValueError):
                return False
        return True

    def cancel(self) -> bool:
        """Stop the job; False if it has ended or must not be stopped any more."""
        with self._lock:
            if self.returncode is not None or not self.cancellable:
                return False
            if self.cancelled:
                return True
            self.cancelled = True
            waiting = self._question is not None
            self._question = None
        if waiting:      # Windows does not interrupt a read from a pipe: closing it does
            try:
                self.proc.stdin.close()
            except OSError:
                pass
        else:
            self._interrupt()
        timer = threading.Timer(self.grace, self._kill)
        timer.daemon = True
        timer.start()
        return True

    def _interrupt(self) -> None:
        try:
            if os.name == "nt":
                self.proc.send_signal(signal.CTRL_BREAK_EVENT)
            else:
                os.killpg(self.proc.pid, signal.SIGINT)
        except (OSError, ValueError):      # ended meanwhile, or no console to signal through: the hard stop follows
            pass

    def _kill(self) -> None:
        if self.done.is_set():
            return
        try:
            if os.name == "nt":      # /T: the programs the job started too (ESPHome, docker)
                subprocess.run(["taskkill", "/T", "/F", "/PID", str(self.proc.pid)], capture_output=True, check=False)
            else:
                os.killpg(self.proc.pid, signal.SIGKILL)
        except OSError:
            pass

    def lines(self) -> list[str]:
        with self._lock:
            return list(self._lines)

    def events(self) -> dict:
        with self._lock:
            return self._events.snapshot()

    def state(self, since: int = 0) -> dict:
        """What the page shows: the output from line `since` on, the open question, and how it ended."""
        with self._lock:
            start = max(since - self._dropped, 0)
            return {
                "job": self.number,
                "action": self.action,
                "lines": self._lines[start:],
                "next": self._dropped + len(self._lines),
                "question": None if self._question is None
                else dict(zip(("number", "text", "kind"), self._question)),
                "percent": self._events.percent,
                "done": self.returncode is not None,
                "returncode": self.returncode,
                "cancelled": self.cancelled,
                "cancellable": self.cancellable and self.returncode is None,
                "result": dict(self.result),
            }


class Jobs:
    """The one job of a server; the last one stays readable until the next starts."""

    def __init__(self, **job_options):
        self.current: Job | None = None
        self._count = 0
        self._lock = threading.Lock()
        self._options = job_options

    def start(self, action: str, argv: list[str], password: str | None = None) -> Job:
        with self._lock:
            if self.current is not None and not self.current.done.is_set():
                raise Busy("Another job is still running.")
            self._count += 1
            self.current = Job(self._count, action, argv, password=password, **self._options)
            return self.current

    def stop(self) -> None:
        """The server ends: stop the job and wait for its clean-up."""
        job = self.current
        if job is None or job.done.is_set():
            return
        if job.cancel():
            job.done.wait(job.grace + 5)
        else:            # the device installs the package now: let the job report how it went
            job.done.wait()
