"""The web server of `ota.py web`: a page for this PC only, which starts jobs (see webjob).

Bound to 127.0.0.1. Every API call needs the token of this start, which the page gets in the `#` part of the address
(a browser never sends that part to a server). The Host header is checked, so a site that points its own name at
127.0.0.1 gets nothing. The page never names a command: it sends a form, and the argument list is built here.
"""

from __future__ import annotations

import hmac
import http.server
import json
import re
import secrets
import shutil
import tempfile
import threading
import urllib.parse
import webbrowser
import zipfile
from pathlib import Path

from . import MODULE_DIR, builder, doctor, profile, redact, tasmota, ui, webdata, webjob, webview

PAGE = Path(__file__).resolve().parent / "web" / "index.html"
LOGO = MODULE_DIR / "docs" / "assets" / "logo.png"
MAX_BODY = 64 * 1024
MAX_UPLOAD = 32 * 1024 * 1024
MAX_HISTORY = 4000       # lines of earlier jobs the log of the page keeps
ADDRESS = re.compile(r"[A-Za-z0-9][A-Za-z0-9.-]*(:[0-9]{1,5})?")
SECURITY_HEADERS = (
    ("Cache-Control", "no-store"),
    ("X-Content-Type-Options", "nosniff"),
    ("Referrer-Policy", "no-referrer"),
    ("Content-Security-Policy", "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; "
                                "img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"),
)


class BadRequest(ValueError):
    pass


def _device(form: dict) -> str:
    name = form.get("device")
    if name not in profile.list_devices():
        raise BadRequest("Unknown device profile.")
    return name


def _address(form: dict) -> str:
    ip = form.get("ip") or ""
    if not isinstance(ip, str) or not ADDRESS.fullmatch(ip):
        raise BadRequest("Give the Shelly's IP address.")
    return f"--ip={ip}"


def _port(form: dict) -> list[str]:
    """Another web server port for `send`, for when 8000 is taken."""
    value = str(form.get("port") or "")
    if not value:
        return []
    if not value.isdecimal() or not 1024 <= int(value) <= 65535:
        raise BadRequest("Give a port between 1024 and 65535.")
    return [f"--port={int(value)}"]


def _file(form: dict, key: str, suffix: str | tuple, required: bool = True) -> str | None:
    """An existing file, as an absolute path (so it can never be taken for an option)."""
    value = form.get(key)
    suffixes = (suffix,) if isinstance(suffix, str) else suffix
    if not value:
        if required:
            raise BadRequest(f"Choose a {suffixes[0]} file.")
        return None
    path = Path(str(value)).resolve()
    if path.suffix.lower() not in suffixes or not path.is_file():
        raise BadRequest(f"Not a {suffixes[0]} file: {value}")
    return str(path)


YAML = (".yaml", ".yml")
VERSION = re.compile(r"[0-9]+(\.[0-9]+){1,3}(-[a-z0-9]+)?")


def job_arguments(action: str, form: dict) -> list[str]:
    """The `ota.py` arguments of one step of the page. There is no way from here to --yes, --force (for send) or
    --ignore-slot: the questions of `send` stay questions."""
    if action in ("build", "compile", "tasmota", "tasmota_release"):
        argv = ["build", _device(form)]
        if action in ("tasmota", "tasmota_release"):
            try:
                tasmota.check_device(profile.load_profile(argv[1]))      # refused here, before a compile or a download
            except builder.OtaError as e:
                raise BadRequest(str(e)) from e
        if action == "compile":
            argv.append("--compile=" + _file(form, "yaml", YAML))
        elif action == "tasmota":
            argv.append("--tasmota=" + _file(form, "yaml", YAML))
        elif action == "build":
            app = _file(form, "app", ".bin", required=False)
            if app:
                argv.append(app)
            argv.append("--esphome-factory=" + _file(form, "factory", ".bin"))
            yaml = _file(form, "yaml", YAML, required=False)
            if yaml:
                argv.append("--esphome-yaml=" + yaml)
        if form.get("tag"):
            try:
                argv.append("--tag=" + builder.check_tag(str(form["tag"])))
            except builder.OtaError as e:
                raise BadRequest(str(e)) from e
        if form.get("replace") is True:
            argv.append("--force")       # for build: replace the package of the same name
        if action == "tasmota_release":
            argv.append("--tasmota-release")      # last: it takes an optional release tag, and none follows
        return argv
    if action == "fetch":
        argv = ["fetch", _device(form), "--refresh"]
        cafile = _file(form, "cafile", (".pem", ".crt"), required=False)
        if cafile:
            argv.append("--cafile=" + cafile)
        elif form.get("insecure") is True:       # only when the user ticked it
            argv.append("--insecure")
        if form.get("beta") is True:
            argv.append("--channel=beta")
        version = str(form.get("from_version") or "")
        if version:
            if not VERSION.fullmatch(version):
                raise BadRequest("Give the version as numbers, for example 1.4.4.")
            argv.append("--from-version=" + version)
        return argv
    if action == "ca":
        return ["ca"]
    if action in ("check", "flash"):
        argv = ["send", _device(form), _file(form, "zip", ".zip"), _address(form)]
        if tasmota.is_tasmota_package(Path(argv[2])):
            # Tasmota's bootloader starts app_0: the swap is what makes an install into slot 1 start. It is not a question of the
            # page: without it `send` refuses slot 1, and --accept-no-way-back (slot 0) is not offered from here.
            argv.append("--slot-swap")
        return argv + _port(form) + (["--dry-run"] if action == "check" else ["--log-file"])
    if action == "restore":
        return ["restore", _device(form), _address(form), *_port(form), "--log-file"]
    raise BadRequest("Unknown step.")


class Server(http.server.ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, port: int = 0, jobs: webjob.Jobs | None = None):
        super().__init__(("127.0.0.1", port), Handler)
        self.token = secrets.token_urlsafe(24)
        self.jobs = jobs or webjob.Jobs()
        self.port = self.server_address[1]
        self.hosts = {f"127.0.0.1:{self.port}", f"localhost:{self.port}"}
        self.uploads = Path(tempfile.mkdtemp(prefix="free-shelly-ota-web-"))
        self.private: set[tuple[str, str]] = set()     # (kind, value) a report must not show; only in memory
        self.history: list[str] = []                   # the output of the jobs before the current one
        self._lock = threading.Lock()                  # history and private: several requests run at once

    def server_close(self):
        super().server_close()
        shutil.rmtree(getattr(self, "uploads", ""), ignore_errors=True)    # not there if the port was taken

    def store(self, name: str, data: bytes) -> dict:
        """An uploaded file, in a folder of its own, so that two files of one name do not meet."""
        kind = webdata.kind_of(data)
        name = webdata.safe_name(name, kind)
        path = Path(tempfile.mkdtemp(dir=self.uploads)) / name
        path.write_bytes(data)
        return {"kind": kind, "name": name, "path": str(path), "size": len(data)}

    def remember(self, action: str, form: dict) -> None:
        """What of this job's form a report must not show."""
        if form.get("password"):
            self.hide(("password", str(form["password"])))
        if action in ("build", "compile") and form.get("yaml"):
            self.hide(*webdata.yaml_secrets(Path(str(form["yaml"]))))

    def hide(self, *values: tuple[str, str]) -> None:
        with self._lock:
            self.private.update(values)

    def keep(self, job: webjob.Job) -> None:
        lines = job.lines()
        with self._lock:
            self.history = (self.history + lines)[-MAX_HISTORY:]

    def report(self, lines: list[str]) -> dict:
        """The log of the page: as it is ("raw") and with the user's data taken out ("lines")."""
        with self._lock:
            lines = self.history + lines
            private = list(self.private)
        names = {p.name for p in webdata.all_profiles()} | {p.package_name for p in webdata.all_profiles()}
        clean, hidden = redact.redact(lines, private, names)
        return {"lines": clean, "raw": lines, "hidden": hidden}

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}/#token={self.token}"


class Handler(http.server.BaseHTTPRequestHandler):
    server: Server
    timeout = 30     # a client that stops sending does not keep its thread

    def log_message(self, *args):
        pass

    def _send(self, status: int, body: bytes, kind: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        for name, value in SECURITY_HEADERS:
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)

    def _json(self, status: int, data: dict) -> None:
        self._send(status, json.dumps(data).encode("utf-8"), "application/json")

    def _fail(self, status: int, message: str) -> None:
        self._json(status, {"error": message})

    def _own_host(self) -> bool:
        if self.headers.get("Host") in self.server.hosts:
            return True
        self._fail(403, "Wrong Host header.")
        return False

    def do_GET(self):
        if not self._own_host():
            return
        url = urllib.parse.urlsplit(self.path)
        if url.path == "/device-page":
            page = webdata.device_page(urllib.parse.parse_qs(url.query).get("name", [""])[0])
            if page is None:
                return self._fail(404, "Not found.")
            self._send(200, page, "text/plain; charset=utf-8")
        elif self.path == "/":
            self._send(200, PAGE.read_bytes(), "text/html; charset=utf-8")
        elif self.path == "/logo.png" and LOGO.is_file():
            self._send(200, LOGO.read_bytes(), "image/png")
        else:
            self._fail(404, "Not found.")

    def _token_ok(self) -> bool:
        return hmac.compare_digest((self.headers.get("X-Token") or "").encode(), self.server.token.encode())

    def do_POST(self):
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = -1
        upload = self.path == "/api/upload" and self.headers.get("Host") in self.server.hosts and self._token_ok()
        if not 0 <= length <= (MAX_UPLOAD if upload else MAX_BODY):
            return self._fail(413, "Request too large.")
        # read before refusing: Windows resets a connection that is closed with data still unread, and the answer is lost
        try:
            body = self.rfile.read(length)
        except OSError:          # the browser went away or stopped sending: nobody is left to answer
            return
        if not self._own_host():
            return
        if not self._token_ok():
            return self._fail(403, "Wrong or missing token: open the address that ota.py printed.")
        try:
            if upload:
                if self.headers.get_content_type() != "application/octet-stream":
                    return self._fail(400, "Send the file as it is.")
                name = urllib.parse.unquote(self.headers.get("X-Filename") or "")
                return self._json(200, self.server.store(name, body))
            data = json.loads(body or b"{}")
            if self.headers.get_content_type() != "application/json" or not isinstance(data, dict):
                return self._fail(400, "Send a JSON object.")
            self._api(data)
        except webjob.Busy as e:
            self._fail(409, str(e))
        except (BadRequest, ValueError, TypeError, builder.OtaError, profile.ProfileError, zipfile.BadZipFile) as e:
            self._fail(400, str(e))
        except OSError as e:
            self._fail(500, str(e))

    def _note_device(self, device: dict) -> None:
        if device.get("found") and device.get("id"):
            self.server.hide(("device ID", str(device["id"]).rsplit("-", 1)[-1]))

    def _api(self, data: dict) -> None:
        jobs = self.server.jobs
        if self.path == "/api/profiles":
            return self._json(200, {"profiles": webdata.profiles(str(data.get("device") or ""), str(data.get("version") or ""))})
        if self.path == "/api/device":
            _address(data)
            found = webdata.read_device(data["ip"])
            self._note_device(found)
            return self._json(200, found)
        if self.path == "/api/unlock":
            _address(data)
            password = str(data.get("password") or "")
            if not password:
                raise BadRequest("Give the password.")
            self.server.hide(("password", password))
            return self._json(200, webdata.unlock(data["ip"], password))
        if self.path == "/api/esphome":
            found = webdata.find_esphome(str(data.get("id") or ""))
            return self._json(200, found)
        if self.path == "/api/search":
            if jobs.current is not None and not jobs.current.done.is_set():
                raise webjob.Busy("A job is running; search when it is done.")
            devices = webdata.find_devices()
            for device in devices:
                self._note_device(device)
            return self._json(200, {"devices": devices})
        if self.path == "/api/doctor":
            return self._json(200, {"rows": [row._asdict() for row in doctor.check(web=True)]})
        if self.path == "/api/tools":
            return self._json(200, webdata.tools())
        if self.path == "/api/esp32":
            return self._json(200, {"layouts": webdata.esp32(_device(data))})
        if self.path == "/api/browse":
            return self._json(200, webdata.browse(data.get("dir"), str(data.get("kind"))))
        if self.path == "/api/skeleton":
            return self._json(200, webdata.start_skeleton(_device(data), data.get("folder"), data.get("name")))
        if self.path == "/api/csv":
            return self._json(200, {"written": webdata.copy_csv(_device(data), data.get("folder"))})
        if self.path == "/api/package":
            return self._json(200, webdata.package_summary(Path(_file(data, "zip", ".zip")), _device(data)))
        if self.path == "/api/job/start":
            action = str(data.get("action"))
            form = data.get("form")
            if not isinstance(form, dict):
                raise BadRequest("No form.")
            password = form.get("password")
            argv = job_arguments(action, form)
            self.server.remember(action, form)
            previous = jobs.current
            job = jobs.start(action, argv, password=str(password) if password else None)
            if previous is not None:
                self.server.keep(previous)
            return self._json(200, job.state())
        job = jobs.current
        if job is None:
            return self._json(200, {"job": None})
        if self.path == "/api/job/state":
            state = job.state(int(data.get("since") or 0))
            if job.action in webview.ACTIONS:
                state["view"] = webview.view(job.action, job.events(), state["done"], state["returncode"] == 0,
                                             str(job.result.get("failed", "")))
            return self._json(200, state)
        if self.path == "/api/report":
            return self._json(200, self.server.report(job.lines()))
        if data.get("job") != job.number:      # a page from before: not the job it means
            return self._fail(409, "That job is not the current one.")
        if self.path == "/api/job/answer":
            ok = job.answer(int(data.get("number") or 0), str(data.get("text") or ""))
            return self._json(200 if ok else 409, {"ok": ok})
        if self.path == "/api/job/cancel":
            ok = job.cancel()
            return self._json(200 if ok else 409, {"ok": ok})
        self._fail(404, "Not found.")


def run(port: int = 0, open_browser: bool = True) -> None:
    try:
        server = Server(port)
    except OSError as e:
        raise builder.OtaError(f"Cannot start the web page on port {port}: {e}. Try another --port.") from e
    ui.say("NOTE: the flash assistant is new and tested on the bench only, not yet on a complete device. The warnings of `send` apply.")
    ui.say(f"Open {server.url}")
    ui.say("Keep this window open. Ctrl+C stops the server.")
    if open_browser:
        webbrowser.open(server.url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        ui.say("Stopping ...")
    finally:
        server.jobs.stop()
        server.server_close()
