"""Send an OTA ZIP to a Shelly: serve it over HTTP and tell the device to download it.

The Shelly pulls the file itself (RPC Shelly.Update with a url), so this PC must be
reachable from the device, e.g. connected to the Shelly's own access point.
"""

from __future__ import annotations

import contextlib
import fnmatch
import http.server
import json
import re
import socket
import socketserver
import threading
import time
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path
from typing import Callable, NamedTuple

from . import buildinfo, firmware, logview, logwatch, rpc, secrets_check, slotswap, tasmota, ui, webjob
from .builder import OtaError, read_official_manifest, replaces_boot, require_zip, variant_for_zip
from .logview import Level
from .profile import Profile
from .versions import has_layout

DEFAULT_IP = "192.168.33.1"  # Shelly access-point default

# After a start the stock firmware refuses Shelly.Update ("Not committed") until it has confirmed itself. Observed: the
# refusal at an uptime of about 60 s (Multicolor Bulb Gen3) and a commit delay of about 90 s in a device log. This is what
# was seen, not a documented Shelly value, so the margin is generous.
SETTLE_SECONDS = 120
DEFAULT_WAIT = 120      # seconds to wait before the next pass after a refusal (--wait)
MAX_PASSES = 3          # how often send() offers to try again after a "Not committed" refusal
RESULT_WAIT = 30        # seconds to wait for the device's own "update succeeded" after it has downloaded the ZIP
# A weak Wi-Fi signal slows the download down to a crawl: a Mini 1 Gen3 at -68 dBm took about 1 % per 5 to 10 s and was at 28 % after
# the default 300 s (one report). Where exactly it starts to hurt is not known, so this is a guess from that one report.
WEAK_RSSI = -67         # dBm; at or below this send() says so and offers a longer wait
ETA_MIN_SPAN = 10.0     # seconds of download needed before the end is estimated
MAX_WAIT = 3600         # the longest the wait for a download is extended on its own (--max-wait)
SLOW_TIMEOUT = 1200     # the wait suggested for a weak signal (that report finished with --timeout 1200)


def device_info(addr: str, timeout: float = 10) -> dict:
    """Shelly.GetDeviceInfo of the device at addr ('host' or 'host:port')."""
    url = f"http://{addr}/rpc/Shelly.GetDeviceInfo"
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            return json.loads(resp.read())
    except (OSError, ValueError) as e:
        raise rpc.DeviceUnreachable(f"No answer from the Shelly at {addr}: {e}") from e


def device_uptime(addr: str, **auth) -> int | None:
    """Seconds since the device started (Sys.GetStatus), or None if it cannot be told.

    Not every device or firmware may report it; a missing answer is not an error, the check is only a hint.
    """
    try:
        uptime = rpc.call(addr, "Sys.GetStatus", timeout=5, **auth).get("uptime")
    except OtaError:
        return None
    return int(uptime) if isinstance(uptime, (int, float)) and not isinstance(uptime, bool) else None


def device_wifi_rssi(addr: str, **auth) -> int | None:
    """Signal strength of the device's Wi-Fi in dBm (Wifi.GetStatus), or None if it cannot be told.

    Like the uptime, only a hint: a device or firmware that does not answer is not an error.
    """
    try:
        rssi = rpc.call(addr, "Wifi.GetStatus", timeout=5, **auth).get("rssi")
    except OtaError:
        return None
    return int(rssi) if isinstance(rssi, (int, float)) and not isinstance(rssi, bool) and rssi < 0 else None


def ask_seconds(ask: Callable[[str], str], question: str, suggested: float) -> float | None:
    """Ask for a wait in seconds: Enter takes the suggested one, a number another one, 's' / 'skip' skips (returns None: go on as it
    is), 'c' / 'cancel' cancels (OtaError). Anything else is asked again."""
    while True:
        answer = ask(webjob.Question(
            f"{question} [{suggested:.0f} s]  Enter = that, a number = other seconds, s = skip, c = cancel: ", "seconds")).strip().lower()
        if answer == "":
            return suggested
        if answer in ("s", "skip"):
            return None
        if answer in ("c", "cancel"):
            raise OtaError("Cancelled.")
        try:
            seconds = float(answer)
        except ValueError:
            continue
        if seconds > 0:
            return seconds


class Refusal(NamedTuple):
    """What the device said when it refused Shelly.Update, in words for the user."""
    text: str
    retryable: bool


def explain_update_refusal(e: rpc.RpcError) -> Refusal:
    """Turn the device's refusal of Shelly.Update into advice. Matches on the message: code -109 covers several reasons."""
    message = e.device_message or str(e)
    lowered = message.lower()
    if "not committed" in lowered:
        return Refusal(
            f"The device refused the update: \"{message}\". After a start the stock firmware does not accept an update until "
            f"it has confirmed itself (seen after about 90 s to a few minutes). Keep the device powered and send again "
            f"after a couple of minutes.", True)
    if "battery" in lowered:
        return Refusal(
            f"The device refused the update: \"{message}\". Charge the battery (the stock updater wants at least 30 %) and "
            f"make sure the device is awake.", False)
    return Refusal(f"The device refused the update: \"{message}\"" + (f" (code {e.code})" if e.code is not None else "") + ".",
                   False)


def _wait_with_countdown(seconds: float, out: Callable[[str], None], sleep: Callable[[float], None], live: bool = False) -> None:
    """Wait with a countdown: one line that updates in place on a terminal (live), otherwise a line every 30 s."""
    ui.countdown(seconds, "Waiting", sleep=sleep, out=None if live else out)


def _settle(addr: str, auth: dict, *, say: Callable[[Level, str], None], ask: Callable[[str], str],
            sleep: Callable[[float], None], dry_run: bool, assume_yes: bool, live: bool = False) -> None:
    """Right after a start the stock firmware refuses an update. If the device says it has just started, tell the user
    and offer to wait. Never waits on its own: not with --dry-run and not with --yes (then it only says so)."""
    uptime = device_uptime(addr, **auth)
    if uptime is None or uptime >= SETTLE_SECONDS:
        return
    pause = SETTLE_SECONDS - uptime + 5
    say(Level.normal, f"NOTE: the device has been running for only {uptime} s. Right after a start the stock firmware refuses "
                      f"an update (\"Not committed\"); about {SETTLE_SECONDS} s has been enough so far.")
    if dry_run or assume_yes:
        return
    if ask(webjob.Question(f"Wait about {pause} s before sending? Type 'yes' to wait: ", "yesno")).strip().lower() != "yes":
        say(Level.normal, "Not waiting; the device may refuse the update.")
        return
    _wait_with_countdown(pause, lambda text: say(Level.normal, text), sleep, live)


def _check_wifi(addr: str, auth: dict, *, say: Callable[[Level, str], None], ask: Callable[[str], str], timeout: float,
                dry_run: bool, assume_yes: bool) -> float:
    """Read the Wi-Fi signal; if it is weak, say what that does to the download and offer a longer wait. Returns the wait for
    the download in seconds. Never changes anything on its own: with --dry-run or --yes it only says so."""
    rssi = device_wifi_rssi(addr, **auth)
    if rssi is None:
        return timeout
    say(Level.verbose, f"Wi-Fi signal of the device: {rssi} dBm.")
    if rssi > WEAK_RSSI:
        return timeout
    say(Level.normal, f"NOTE: weak Wi-Fi signal of the device ({rssi} dBm). It downloads the ZIP over Wi-Fi, which can be very slow: a "
                      f"Mini 1 Gen3 at -68 dBm needed about 20 minutes. The wait for the download is {timeout:.0f} s "
                      f"(--timeout); moving the device or the access point closer helps more.")
    if dry_run or assume_yes:
        return timeout
    chosen = ask_seconds(ask, "Wait for the download for", max(timeout, SLOW_TIMEOUT))
    return timeout if chosen is None else chosen


def local_ip_for(addr: str) -> str:
    """Local address this PC would use to reach addr (no packet is sent)."""
    host = addr.rsplit(":", 1)[0] if addr.count(":") == 1 else addr
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect((host, 9))
            return s.getsockname()[0]
        except OSError as e:
            raise OtaError(f"Cannot find a local address towards {host}: {e}. Use --host.") from e


class DownloadWatch:
    """Estimates when the download ends, from what the file server has handed out (works without the device's log).

    The speed is measured over the last `window` seconds, so a slow start or a stall shows up and the estimate follows it."""

    def __init__(self, size: int, window: float = 60.0, min_span: float | None = None):
        self.size = size
        self.window = window
        self.min_span = ETA_MIN_SPAN if min_span is None else min_span
        self.samples: list[tuple[float, int]] = []

    def add(self, now: float, sent: int) -> None:
        self.samples.append((now, sent))
        while len(self.samples) > 2 and now - self.samples[1][0] >= self.window:
            self.samples.pop(0)

    def percent(self) -> int:
        return min(100, 100 * self.samples[-1][1] // max(self.size, 1)) if self.samples else 0

    def eta(self) -> float | None:
        """Seconds until the last byte at the speed of the window; None while there is too little to tell."""
        if len(self.samples) < 2:
            return None
        (t0, b0), (t1, b1) = self.samples[0], self.samples[-1]
        if t1 - t0 < self.min_span or b1 <= b0:
            return None
        return (self.size - b1) / ((b1 - b0) / (t1 - t0))


# Send buffer of the file server. Without a limit the kernel can take megabytes ahead of the receiver (seen on Linux loopback:
# most of a 3.2 MB ZIP), and "sent" then says little about what the device has: progress, estimate and the wait for a slow
# download all rest on it.
SEND_BUFFER = 64 * 1024


class _QuickServer(http.server.ThreadingHTTPServer):
    """ThreadingHTTPServer without the reverse lookup of its own address.

    HTTPServer.server_bind calls socket.getfqdn() for a name nothing here uses; on a slow resolver (a VPN, an
    unreachable DNS server) that held `send` up for many seconds before the server started.
    """

    def server_bind(self) -> None:
        self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, SEND_BUFFER)   # the accepted connections inherit it
        socketserver.TCPServer.server_bind(self)
        host, port = self.server_address[:2]
        self.server_name, self.server_port = str(host), port


class FileServer:
    """Serves exactly one file; `served` is set once a client received all of it."""

    def __init__(self, path: Path, port: int = 8000, bind: str = "0.0.0.0"):
        self.path = path
        self.name = path.name
        self.served = threading.Event()
        self.size = path.stat().st_size
        self.bytes_sent = 0   # handed to the socket so far, all requests together: about as far as the device has read
        outer = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def _headers(self) -> bool:
                if urllib.parse.unquote(self.path.split("?")[0]) != "/" + outer.name:
                    self.send_error(404)
                    return False
                self.send_response(200)
                self.send_header("Content-Type", "application/zip")
                self.send_header("Content-Length", str(outer.path.stat().st_size))
                self.end_headers()
                return True

            def do_HEAD(self):
                self._headers()

            def do_GET(self):
                if not self._headers():
                    return
                try:
                    with outer.path.open("rb") as f:
                        while chunk := f.read(64 * 1024):
                            self.wfile.write(chunk)
                            outer.bytes_sent += len(chunk)
                    self.wfile.flush()
                    outer.served.set()
                except OSError:
                    pass  # client dropped the connection; not served

            def log_message(self, *args):
                pass

        try:
            self.httpd = _QuickServer((bind, port), Handler)
        except OSError as e:
            webjob.emit("result", {"port": port})
            raise OtaError(f"Cannot start the web server on port {port}: {e}. Try --port.", cause="port") from e
        self.port = self.httpd.server_address[1]

    def start(self) -> None:
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def stop(self) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()

    def url(self, host: str) -> str:
        return f"http://{host}:{self.port}/{urllib.parse.quote(self.name)}"


# The updater logs the slot it will write to as soon as the debug log is switched on, e.g.
# "shos_ota_esp32_back:949 Storing core dumps to app_1 (0x200000)". In six runs (H&T, Power Strip, Plus Plug S x4) it matched the
# later "Will write to slot 1" line. That is the slot the stock firmware is NOT running from.
# Not every firmware names an app slot there: the Plug M Gen3 on stock 1.8.99 logs "Storing core dumps to scratch (0x720000)"
# and still wrote to slot 0 (running from slot 1). Such a line arrives, but it does not reveal the slot.
CORE_DUMP_RE = re.compile(r"Storing core dumps to (\w+)")
APP_SLOT_RE = re.compile(r"app_(\d)")


class SlotProbe(NamedTuple):
    slot: int | None               # the slot the updater will write to; None if the log does not name one
    core_dump_target: str | None   # what the "Storing core dumps to ..." line named ("app_1", "scratch"); None: no such line
    datagrams: int = 0             # UDP datagrams received meanwhile: 0 means the log does not reach this PC at all


def probe_slot(addr: str, host: str, log_port: int, *, wait: float = 8.0, tick: Callable[[float], None] | None = None,
               **auth) -> SlotProbe:
    """Ask the device which slot its updater would write to, without updating.

    SlotProbe(None, None) if no matching log line arrived (log blocked, or an old firmware); SlotProbe(None, "scratch")
    if it arrived but names something other than app_N. `datagrams` counts what arrived meanwhile. `tick(seconds left)` is
    called about once a second while it waits."""
    found: list[SlotProbe] = []

    def sink(text: str) -> None:
        m = CORE_DUMP_RE.search(text)
        if m and not found:
            app = APP_SLOT_RE.fullmatch(m.group(1))
            found.append(SlotProbe(int(app.group(1)) if app else None, m.group(1)))

    with logwatch.udp_log(addr, host, log_port, sink, **auth) as stats:
        deadline = time.monotonic() + wait
        shown = None
        while not found and time.monotonic() < deadline:
            left = int(deadline - time.monotonic()) + 1
            if tick and left != shown:
                shown = left
                tick(left)
            time.sleep(0.1)
    return (found[0] if found else SlotProbe(None, None))._replace(datagrams=stats.datagrams)


# What a device answers when its RPC HTTP.GET cannot connect (seen in a device report: "Connection error: -13").
CONNECTION_ERROR_RE = re.compile(r'Connection error[^"}\\(]*')   # not the "(code -103)" that RpcError appends


def check_reach(addr: str, host: str, port: int, *, timeout: float = 30, **auth) -> tuple[bool | None, str]:
    """Ask the device to fetch http://host:port/ itself (RPC HTTP.GET): can the Shelly reach this PC?

    The file server answers 404 there, which is enough: any HTTP status proves the way is open. Returns
    (True, "HTTP 404"), (False, the device's connection error) or (None, why it could not be checked)."""
    target = f"http://{host}:{port}/"
    try:
        body = rpc.request(f"http://{addr}/rpc/HTTP.GET?url={urllib.parse.quote(target, safe='')}",
                           timeout=timeout, **auth)
    except OtaError as e:
        m = CONNECTION_ERROR_RE.search(str(e))
        return (False, m.group(0).strip()) if m else (None, str(e))
    try:
        reply = json.loads(body)
    except ValueError:
        return None, "the answer is not JSON"
    if not isinstance(reply, dict):
        return None, f"unexpected answer {body[:80]!r}"
    code = reply.get("code")
    if isinstance(code, int) and code > 0:
        return True, f"HTTP {code}"
    m = CONNECTION_ERROR_RE.search(str(reply.get("message", "")))
    return (False, m.group(0).strip()) if m else (None, f"unexpected answer {body[:80]!r}")


def reach_text(state: bool | None, detail: str, host: str, port: int) -> str:
    """One line for the result of check_reach."""
    if state is True:
        return f"The device can reach this PC (its own request to http://{host}:{port}/ got {detail})."
    if state is False:
        return (f"The device cannot reach this PC at http://{host}:{port}/ ({detail}), so it cannot download the ZIP. "
                f"Check the Shelly's network: firewall (TCP port {port}), VLAN or guest-network rules; --host and "
                "--port set the address and port it is told to use.")
    return f"could not check whether the device can reach this PC ({detail})."


def package_info(zip_path: Path, profile: Profile) -> list[str]:
    """What the package's report says about its origin: when, by which tool state, from which profile revision."""
    try:
        data = json.loads(Path(str(zip_path) + ".report.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    try:
        tool = buildinfo.BuildInfo(**data["tool_build"]).short()
    except (KeyError, TypeError):
        tool = str(data.get("tool_version", "unknown version"))
    built = str(data.get("built", "")).replace("T", " ").replace("+00:00", " UTC")
    prof = data.get("profile") or {}
    lines = [f"Package: built {built or 'at an unknown time'} by free-shelly-ota {tool}"
             + (f", profile {prof['name']} revision {prof['revision']}" if prof.get("name") else "")]
    if prof.get("revision") and prof["revision"] != profile.revision:
        lines.append(f"NOTE: the {profile.name} profile has changed since this package was built (revision "
                     f"{prof['revision']}, now {profile.revision}); rebuild it if that change matters (see CHANGELOG).")
    return lines


def matches_compatible(app: str, pattern: str | None) -> bool:
    """Does the app name fit the manifest's `compatible` value: one fnmatch pattern or a comma separated list of them."""
    return any(fnmatch.fnmatchcase(app, p.strip()) for p in (pattern or "").split(",") if p.strip())


def official_zip_for(profile, version, fw_dir=firmware.FW_DIR):
    """The cached official ZIP a package is compared with (its bootloader, its app).

    The ZIP of the package's own base version when it is cached, so a package on a beta base is compared with the beta
    ZIP, whose bootloader differs from the stable one; otherwise the newest of the profile's channel."""
    own = firmware.cached_zip(profile.package_name, str(version), fw_dir=fw_dir) if version else None
    return own or firmware.cached_zip(profile.package_name, fw_dir=fw_dir, prerelease=profile.channel == "beta")


def quiet_about_kept_loader(boot_replaced: bool | None, keeps_loader: bool, restoring: bool) -> bool | None:
    """What logview.Session.expect_new_loader gets. ESPHome only takes OTAs after its own bootloader was written, so
    'update? 0' is a warning for every ESPHome package, also one that is unclear or was forced without the bootloader.
    Only the official Shelly package (restore, or the unchanged ZIP sent by hand) may keep Shelly's loader: False, no warning."""
    official = restoring or (boot_replaced is False and not keeps_loader)
    return False if official else None


PLAIN_PACKAGE_DOC = "docs/bootloader-and-slots.md#without-esphomes-bootloader-plain-package"


def plain_package_text(name: str, forced: bool = False) -> str:
    """The message for an ESPHome package that keeps Shelly's bootloader: the refusal, or with --force the warning."""
    ending = ("  --force given: sending anyway." if forced else
              "  Only if you want exactly this and have UART at hand: add --force.")
    return ("THIS PACKAGE KEEPS SHELLY'S BOOTLOADER, NOT ESPHOME'S (it was not built with --esphome-factory).\n"
            "  Shelly's loader starts the ESPHome image only three times, then it goes back to the other slot (the old Shelly "
            "firmware) and keeps it. An ESPHome OTA during those starts changes that once. After it, further OTAs are written "
            f"but never started, and only UART helps (Plus Uni, issue #46; see {PLAIN_PACKAGE_DOC}).\n\n"
            "  Build the package with ESPHome's bootloader instead:\n\n"
            f"  python ota.py build {name} app.ota.bin --esphome-factory app.factory.bin ...\n\n" + ending)


def unknown_package_text(name: str, forced: bool = False) -> str:
    """The message when no official ZIP is cached to compare the package with: the refusal, or with --force the warning."""
    ending = ("  --force given: sending anyway, without these checks." if forced else
              "  Then send again. Only if you are sure about the package and have UART at hand: add --force.")
    return (f"NO OFFICIAL {name} PACKAGE IN THE CACHE to compare this one with.\n"
            "  Without it send cannot tell whether the package carries ESPHome's bootloader, and it does not check whether the "
            "installer writes to the slot that bootloader starts. If one of them is wrong, only UART may help.\n\n"
            "  Get the official package (nothing is sent to the device):\n\n"
            f"  python ota.py fetch {name}\n\n"
            "  That needs the internet: if this PC is in the Shelly's own Wi-Fi, switch to your home Wi-Fi for it and back "
            "afterwards.\n" + ending)


def old_layout_text(profile: Profile, device_version: str, forced: bool = False) -> str | None:
    """Why a package must not go to a device whose firmware still has the old flash layout (None: fine or not applicable).

    Seen on a Plug M Gen3 with Shelly 1.8.99 and the PlugMG3-beta package (2026-10-28): the installer replaced the bootloader
    but wrote neither the new partition table nor the app, so a plug without a valid app in app_0 would only start from UART.
    """
    if not profile.layout_since:
        return None
    first = profile.layout_from or profile.layout_since
    if has_layout(device_version, first):
        return None
    shown = device_version or "unknown"
    return (f"The device runs Shelly {shown}, which has the old flash layout (or one that cannot be told), but this package is for the "
            f"layout of {first} and later ({profile.name}).\n"
            "  Shelly's installer would replace the bootloader with ESPHome's but skip the app and the partition table; the device "
            "then only starts if the old app is still in app_0, otherwise only UART brings it back.\n"
            f"  Fix: update to Shelly's own package of that layout first (`python ota.py restore {profile.name}`), then send this "
            "package.\n" + ("  --force given: sending anyway." if forced else "  Only with UART at hand and a flash backup: add --force."))


def unread_slot_reason(probe: SlotProbe, probe_failed: bool, log_port: int, probe_wait: float) -> str:
    """Why probe_slot found no slot line: '' (the probe itself failed, already said), or a sentence with a leading space."""
    if probe_failed:
        return ""
    if probe.datagrams == 0:
        return (f" No UDP datagram arrived from the device: check that incoming UDP on port {log_port} is "
                f"allowed (Windows Firewall: the Python program), and --log-port and --host.")
    return (f" The device log arrives, but the slot line did not show up within {probe_wait:.0f} s; a "
            f"device that has just started often needs longer. Wait a minute and send again.")


SLOT_SWAP_WARNING = (
    "--slot-swap is EXPERIMENTAL (issue #111). If the installer writes to slot 1, this send changes the package's partition "
    "table so that slot 1 is the one ESPHome's bootloader starts: the app_0/app_1 subtypes are swapped, labels and addresses "
    "stay Shelly's. The installer writes that table to the new address in the package (Shelly's own table stays where it is). "
    "If it goes wrong, a serial connection and a flash dump are needed to bring the device back. "
    "Going back to Shelly's firmware afterwards worked on two dev boards (ESPHome OTA of Shelly's app image, then restore; see the docs).")
SLOT_SWAP_DOC = "docs/slot-swap.md"
TASMOTA_DOC = "docs/tasmota.md#going-back-to-shelly-experimental"
TASMOTA_SLOT_SWAP_WARNING = (
    "--slot-swap is EXPERIMENTAL (issue #111). If the installer writes to slot 1, this send changes the package's partition "
    "table so that slot 1 is the one Tasmota's bootloader starts: the app_0/app_1 subtypes are swapped, labels and addresses "
    "stay Shelly's. The installer writes that table to the new address in the package (Shelly's own table stays where it is). "
    "If it goes wrong, a serial connection and a flash dump are needed to bring the device back. Going back to Shelly's "
    "firmware over the network worked on dev boards after an install into slot 1, and after Tasmota updates only if Shelly's boot "
    "state record was saved right after the install and put back (tried on the ESP32-C3 only); otherwise the board loops and only UART "
    f"helps. Read {TASMOTA_DOC} before you try it.")


TASMOTA_SLOT_0_TEXT = ("The installer writes to slot 0, so Tasmota will run from app_0: there is no working way back to Shelly over "
                       f"the network after this install (Tasmota takes the file system Shelly would need), only UART. See {TASMOTA_DOC}.")


def tasmota_slot_0_refusal(device: str) -> str:
    """Why send stops a Tasmota install into slot 0, and how to get slot 1 or to go on anyway."""
    return (f"{TASMOTA_SLOT_0_TEXT}\n\n"
            "Nothing was sent. For an install with a way back, install the official firmware first (that moves Shelly to the "
            "other slot), wait about two minutes, then send with --slot-swap:\n\n"
            f"  python ota.py restore {device}\n\n"
            "To install into slot 0 anyway, without a way back over the network, add --accept-no-way-back.")


def tasmota_way_back_text(target: int | None) -> str:
    """The way back from Tasmota, by the slot the installer wrote. Only slot 1 has been tried; after a Tasmota update it needs the saved boot state record."""
    if target == 1:
        return ("Way back to Shelly (experimental): over the network it worked on dev boards after this install; once Tasmota has been "
                "updated, only with Shelly's boot state record saved right after the install and put back (tried on the ESP32-C3 only), "
                f"otherwise the board loops and only UART helps. Save the record now. See {TASMOTA_DOC}.")
    where = "Tasmota runs from app_0" if target == 0 else "The slot Tasmota runs from is not known"
    return (f"{where}: do not try the way back over the network, it has not been tried from there; only UART is known to work. "
            f"See {TASMOTA_DOC}.")


def slot_swap_after_text(target: int, swapped: bool = True, tasmota_package: bool = False) -> str:
    now = (f"has app_{target} as ota_0" if swapped else f"is Shelly's table (app_{target} is ota_0)")
    if tasmota_package:
        return (f"The partition table the bootloader reads on the device now {now} (--slot-swap, experimental). "
                + tasmota_way_back_text(target))
    return (f"The partition table the bootloader reads on the device now {now} (--slot-swap, experimental). Going back to "
            f"Shelly's firmware worked on two dev boards (ESPHome OTA of Shelly's app image, then restore); if anything "
            f"goes wrong, a serial connection and a flash dump are needed. See {SLOT_SWAP_DOC}.")


def table_not_moved_text(firmware_name: str = "ESPHome") -> str:
    return ("the update log did not show the installer moving the partition table (expected: 'PT is being moved' and "
            "'Installing PT ... -> pt(0x8000)'). Without that, "
            f"{firmware_name}'s bootloader finds no table at 0x8000 or reads an old one, and the old app may start. If the device "
            f"does not start {firmware_name}, a serial connection and a flash dump are needed.")


def newer_layout_text(profile: Profile, device_version: str) -> str | None:
    """A note for a package of an older layout than the device's firmware has (not a refusal: on a dev board such a
    package ran, with Shelly's newer table left in flash)."""
    variants = profile.variants()
    mine = next((i for i, v in enumerate(variants) if v.app_slot_size == profile.app_slot_size), 0)
    later = [v for v in variants[mine + 1:] if has_layout(device_version, v.layout_from or v.layout_since)]
    if not later:
        return None
    since = later[-1].layout_from or later[-1].layout_since
    return (f"The device runs Shelly {device_version}, which has the layout of {since} and later, but this package "
            f"is built for an older one. The table in flash stays Shelly's newer one. Better: build with {later[-1].csv_name}.")


def layout_downgrade_text(device_version: str) -> str:
    """restore of a package whose flash layout is older than the device's: the first run only switches the slot."""
    return (f"The package has an older flash layout than Shelly {device_version} on the device. Shelly's installer may only "
            "switch the slot on the first run and still report success, so the version does not change (seen on a dev board "
            "going from 2.2.0 to 2.1.1). Wait until the device is back and about 2 minutes up, check its version and run the "
            "same restore again.")


class _Run(NamedTuple):
    """What the steps of one send() share: where to, how to talk to the person, how long to wait."""
    addr: str
    host: str
    port: int
    log_port: int
    probe_wait: float
    auth: dict
    session: logview.Session
    ask: Callable[[str], str]
    sleep: Callable[[float], None]
    assume_yes: bool
    timeout: float
    max_wait: float
    watch: float

    @property
    def say(self):
        return self.session.say

    @property
    def on_screen(self) -> bool:
        """The command line: it can show a live line (`ota.py web` and callers with their own `out` cannot)."""
        return self.session.out is ui.say


class _Loader(NamedTuple):
    replaced: bool | None    # None: cannot tell (no cached official ZIP to compare with)
    keeps: bool              # an ESPHome app in a package that leaves Shelly's bootloader in place (no --esphome-factory)


def _read_package(profile: Profile, zip_path: Path, *, restoring: bool, slot_swap: Path | None,
                  ignore_slot: bool) -> tuple[Profile, dict]:
    """The manifest, and the profile of the flash layout the package is for."""
    with zipfile.ZipFile(zip_path) as zf:
        manifest = read_official_manifest(zf, profile.package_name)
        if profile.variants()[1:]:   # the package says which of the device's layouts it is for
            profile = variant_for_zip(profile, zf, manifest, allow_relocated=True) or profile
        if slot_swap is not None:
            if restoring:
                raise OtaError("--slot-swap is not for restore: the official package keeps Shelly's own partition table.")
            if ignore_slot:
                raise OtaError("--slot-swap and --ignore-slot do not go together: --slot-swap needs the target slot.")
            slotswap.check_package(zf, manifest)
    return profile, manifest


def _check_device(say, addr: str, profile: Profile, manifest: dict, info: dict, *, user: str | None, password: str | None,
                  force: bool, restoring: bool) -> None:
    """Refuse a device with a password we lack, another model, or an old or newer flash layout."""
    app = str(info.get("app", "?"))
    say(Level.normal, f"Device {addr}: {app}, fw {info.get('ver')}, id {info.get('id')}")
    say(Level.verbose, f"  model {info.get('model') or 'n/a'}, reported slot {info.get('slot', 'n/a')} "
                       "(not the update target; that is read separately)")
    if info.get("auth_en") and not (user and password):
        raise OtaError("The device has a password set: use --user and --password (user is usually 'admin').", cause="device")
    exact = app.lower() in (profile.name.lower(), profile.update_id.lower())
    pattern = manifest.get("compatible")  # e.g. "PlugUSG4*" or "Pro3EM,Pro3EMProAddon": the package says which apps it fits
    by_pattern = matches_compatible(app, pattern)
    if by_pattern and not exact:
        say(Level.verbose, f"NOTE: device app {app!r} is not {profile.name!r} but matches the package's compatible pattern "
                           f"{pattern!r} (a variant of the same model).")
    elif not exact and not force:
        raise OtaError(f"Device reports app {app!r}, but this ZIP/profile is {profile.name!r}"
                       f"{f' (compatible: {pattern})' if pattern else ''}. Use --force only if you are sure.", cause="device")

    if not restoring:
        old_layout = old_layout_text(profile, str(info.get("ver") or ""), forced=force)
        newer = newer_layout_text(profile, str(info.get("ver") or ""))
        if newer:
            say(Level.quiet, "WARNING: " + newer)
            webjob.row("layout", "warn", newer)
        if old_layout and not force:
            raise OtaError(old_layout, cause="layout")
        if old_layout:
            say(Level.quiet, "WARNING: " + old_layout)
            webjob.row("layout", "warn", old_layout)
    elif newer_layout_text(profile, str(info.get("ver") or "")):
        say(Level.quiet, "WARNING: " + layout_downgrade_text(str(info.get("ver"))))


def _check_loader(say, profile: Profile, manifest: dict, official_zip: Path | None, *, force: bool, restoring: bool,
                  slot_swap: Path | None) -> _Loader:
    """What the package does to the bootloader; refuses one that keeps Shelly's (or cannot be judged) without --force."""
    boot_replaced: bool | None = None  # None: cannot tell (no cached official ZIP to compare with)
    keeps_loader = False  # an ESPHome app in a package that leaves Shelly's bootloader in place (no --esphome-factory)
    if official_zip:
        with zipfile.ZipFile(official_zip) as oz:
            official_parts = json.loads(oz.read("manifest.json"))["parts"]
        boot_replaced = replaces_boot(manifest["parts"], official_parts)
        # the official package itself (restore, or sent by hand) keeps Shelly's bootloader by definition and is fine
        app_changed = manifest["parts"].get("app", {}).get("cs_sha256") != official_parts.get("app", {}).get("cs_sha256")
        keeps_loader = not boot_replaced and app_changed and not restoring
        if keeps_loader:
            if not force:
                raise OtaError(plain_package_text(profile.name), cause="package")
            say(Level.quiet, "WARNING: " + plain_package_text(profile.name, forced=True))
        if slot_swap is not None and not boot_replaced:
            raise OtaError("--slot-swap only works with a package that carries ESPHome's bootloader (built with "
                           "--esphome-factory): the swap relies on ESPHome's bootloader starting the app marked ota_0.")
    elif not restoring:   # restore sends the official package itself: nothing to compare
        if not force:
            raise OtaError(unknown_package_text(profile.name), cause="package")
        say(Level.quiet, "WARNING: " + unknown_package_text(profile.name, forced=True))
    return _Loader(boot_replaced, keeps_loader)


def _check_target_slot(run: _Run, profile: Profile, zip_path: Path, slot_swap: Path | None, ignore_slot: bool,
                       accept_no_way_back: bool) -> Path | None:
    """For a package that carries ESPHome's bootloader: warn, ask the device which slot it will write and act on it.
    Returns the copy with the swapped table that has to be sent instead (--slot-swap), else None."""
    addr = run.addr
    host = run.host
    log_port = run.log_port
    probe_wait = run.probe_wait
    auth = run.auth
    session = run.session
    say = run.say
    fw = session.firmware_name
    say(Level.quiet, "WARNING: this package replaces Shelly's bootloader. If it does not suit the device, only UART "
                      "can bring it back. Do not interrupt the power during the update.")
    say(Level.verbose, f"NOTE: {fw}'s bootloader starts app_0 (the installer overwrites otadata), so the installer "
                       "must write to slot 0; otherwise the old app in app_0 starts instead (seen on the Power Strip "
                       "Gen4 and the Plus Plug S).")
    probe = SlotProbe(None, None)
    probe_failed = False
    try:
        probe = probe_slot(addr, host, log_port, wait=probe_wait, **auth,
                           tick=(lambda left: ui.live(f"Asking the device which slot the update will use ... {left} s")) if run.on_screen else None)
    except OtaError as e:
        probe_failed = True
        say(Level.normal, f"NOTE: could not ask the device for its update target slot ({e}).")
    if run.on_screen:
        ui.live_end()
    target = session.update_slot = probe.slot
    if fw == "Tasmota" and target == 0:
        if not accept_no_way_back:
            raise OtaError(tasmota_slot_0_refusal(profile.name), cause="tasmota_slot0")
        say(Level.quiet, f"WARNING: {TASMOTA_SLOT_0_TEXT} (sending anyway because of --accept-no-way-back).")
    if slot_swap is not None:
        if target is None:
            seen = (f" (its log says 'Storing core dumps to {probe.core_dump_target}', not app_N)"
                    if probe.core_dump_target else unread_slot_reason(probe, probe_failed, log_port, probe_wait))
            raise OtaError(f"--slot-swap needs the update target slot, and it could not be read{seen}. Nothing was "
                           "sent: the table is only swapped for a slot the device has named.", cause="slot_unread")
        swap = slotswap.swap_package(zip_path, slot_swap / f"{zip_path.stem}.slot-swap-{target}.zip", target)
        session.slot_swap_target = target
        webjob.row("package", "ok")
        webjob.row("slot", "ok")
        if not swap.changed:
            say(Level.normal, f"Update target slot: {target} (the slot {fw}'s bootloader starts). --slot-swap: "
                              "nothing to swap, the package goes out as it was built.")
        else:
            say(Level.quiet, f"WARNING: --slot-swap: the installer will write to slot {target}. This send carries a "
                              f"partition table with {slotswap.describe(swap)}; labels and addresses as Shelly's. "
                              f"Nothing else in the package changes.")
            say(Level.verbose, f"  partition table SHA-256 {swap.pt_sha256[0]} -> {swap.pt_sha256[1]}; "
                               f"package sent from {swap.output}")
            return swap.output
    elif target is None and probe.core_dump_target:
        # The log works, this firmware just does not say: do not send the user to the firewall.
        note = ("this firmware does not reveal the update target slot before the update (its log says "
                f"'Storing core dumps to {probe.core_dump_target}', not app_N), so the slot could not be checked. "
                "If the installer writes to slot 1, the old app starts instead.\n"
                "         With --watch the log line 'Will write to slot N' shows which slot it uses.")
        say(Level.normal, "WARNING: " + note)
        webjob.row("package", "ok")
        webjob.row("slot", "warn", note)
    elif target is None:
        reason = unread_slot_reason(probe, probe_failed, log_port, probe_wait)
        note = (f"the update target slot could not be read.{reason} "
                "If the installer writes to slot 1, the old app starts instead.")
        say(Level.normal, "WARNING: " + note)
        webjob.row("package", "ok")
        webjob.row("slot", "warn", note)
    elif target == 0:
        say(Level.normal, f"Update target slot: 0 (the slot {fw}'s bootloader starts).")
        webjob.row("package", "ok")
        webjob.row("slot", "ok")
    elif fw == "Tasmota" and not ignore_slot:
        raise OtaError(f"The installer would write to slot {target}, but Tasmota's bootloader starts app_0, so the old "
                       "firmware would start again. Send again with --slot-swap: it makes slot 1 the one that starts, and "
                       "that is also the install with a way back to Shelly.", cause="slot_unread")
    elif ignore_slot:
        say(Level.quiet, f"WARNING: the installer will write to slot {target}, but {fw}'s bootloader starts app_0 "
                          "(sending anyway because of --ignore-slot).")
    else:
        raise OtaError(
            f"The installer would write to slot {target}, but {fw}'s bootloader starts app_0, so the old "
            "firmware would start again. Install the official firmware first; that also puts Shelly's "
            "bootloader back and moves the stock firmware to the other slot:\n\n"
            f"  python ota.py restore {profile.name}\n\n"
            "  Then send again.", cause="slot")
    return None


def _dry_run(run: _Run, server: FileServer) -> None:
    """Start the server, let the device try to reach it, send nothing. OtaError if it cannot."""
    addr = run.addr
    host = run.host
    auth = run.auth
    say = run.say
    server.start()  # the device fetches http://host:port/ from it; the ZIP is not requested
    try:
        state, detail = check_reach(addr, host, server.port, **auth)
    finally:
        server.stop()
    text = reach_text(state, detail, host, server.port)
    if state is False:
        raise OtaError(f"Dry run: {text}", cause="reach")
    say(Level.normal, text if state else f"NOTE: {text}")
    if not state:
        webjob.row("reach", "warn", text)
    say(Level.normal, "Dry run: nothing sent.")


def _wait_for_download(run: _Run, srv: FileServer) -> int:
    """Wait until the device has the whole ZIP or reports an error; asks or extends the wait when it is slow. Returns the last
    tenth of the download that was said on a screen without a live line (-1: none)."""
    host = run.host
    session = run.session
    say = run.say
    ask = run.ask
    assume_yes = run.assume_yes
    timeout = run.timeout
    max_wait = run.max_wait
    on_screen = run.on_screen      # asked once: the output cannot change while we wait
    started = time.monotonic()
    deadline = started + timeout
    seen = 0   # bytes sent at the last deadline
    dl = DownloadWatch(srv.size)
    last_sample = 0.0
    told_cap = False
    told_step = -1   # `ota.py web` has no live line: it gets one per 10 % while the device's log gives none
    while not srv.served.wait(0.5):   # short steps, so Ctrl+C works at once (also on Windows)
        if session.result == "error":
            break
        now = time.monotonic()
        if srv.bytes_sent and now - last_sample >= 1:
            last_sample = now
            dl.add(now, srv.bytes_sent)
            eta = dl.eta()
            if webjob.active() and not session.update_seen and dl.percent() // 10 > told_step:
                told_step = dl.percent() // 10
                say(Level.normal, f"Download {dl.percent()} %")
                webjob.emit("progress", dl.percent())
            if on_screen and not session.update_seen and eta is not None:   # the device's own bar wins once it shows
                ui.live(f"Download {dl.percent()} %, about {ui.duration(eta)} left (Ctrl+C to stop)")
            if eta is not None and now + eta > deadline:
                limit_end = started + max(max_wait, timeout)
                wanted = now + eta * 1.25 + 30
                if wanted > limit_end and not told_cap and now + eta > limit_end:
                    told_cap = True
                    say(Level.normal, f"NOTE: at this speed the download needs about {ui.duration(eta)} more, which is "
                                      f"beyond the longest wait of {ui.duration(max_wait)} (--max-wait). It will stop then.")
                if min(wanted, limit_end) > deadline:
                    deadline = min(wanted, limit_end)
                    say(Level.normal, f"NOTE: the device takes the ZIP slowly ({dl.percent()} % after "
                                      f"{ui.duration(now - started)}, about {ui.duration(eta)} to go): the wait was "
                                      f"extended to {ui.duration(deadline - started)} in total (--max-wait caps it at "
                                      f"{ui.duration(max_wait)}).")
        if time.monotonic() >= deadline:
            if srv.bytes_sent > seen and not assume_yes:   # the device is still taking it: ask, never decide alone
                seen = srv.bytes_sent
                say(Level.normal, f"NOTE: after {time.monotonic() - started:.0f} s the device has taken about "
                                  f"{min(100, 100 * srv.bytes_sent // max(srv.size, 1))} % of the ZIP and is still "
                                  f"downloading (a weak Wi-Fi signal?).")
                more = ask_seconds(ask, "Wait longer for", timeout)
                deadline = time.monotonic() + (timeout if more is None else more)
                continue
            waited = time.monotonic() - started
            if srv.bytes_sent:   # it did start: slow, not unreachable
                raise OtaError(f"The device did not finish the download within {waited:.0f}s (about "
                               f"{min(100, 100 * srv.bytes_sent // max(srv.size, 1))} % of the ZIP). In the one case seen "
                               f"the device stayed on its old firmware. A weak Wi-Fi signal is the usual cause: move it closer "
                               f"or wait longer with --timeout {SLOW_TIMEOUT}.")
            raise OtaError(f"The device did not download the ZIP within {waited:.0f}s. Check that it can "
                           f"reach {host}:{srv.port} (firewall, network).")
    return told_step


def _wait_for_confirmation(run: _Run, stats) -> None:
    """After the download: wait for the device's own "update succeeded" and say how it ended. Raises on an update error."""
    watch = run.watch
    session = run.session
    say = run.say
    sleep = run.sleep
    limit = watch if watch > 0 else (RESULT_WAIT if session.update_seen else 0)
    if stats is not None and limit > 0 and not session.finished.is_set():
        say(Level.verbose, f"Waiting up to {limit:.0f} s for the device to confirm the update ...")
        give_up = time.monotonic() + limit
        while not session.finished.wait(0.5):
            if time.monotonic() >= give_up:
                break
    if session.finished.is_set():
        sleep(1)    # the last lines: the restart
    if session.result == "error":
        raise OtaError(session.error_text or "The device reported an update error.")
    webjob.emit("result", {"sent": True})
    if session.result == "ok":
        webjob.emit("confirmed", True)
        say(Level.quiet, "Done: update installed, the device confirmed it. It now reboots; if it stays silent, "
                         "disconnect it from power for at least 30 s.")
    else:
        if session.update_seen:
            say(Level.normal, f"NOTE: the device did not confirm the update within {limit:.0f} s; its log may "
                              f"have stopped because it is restarting.")
        say(Level.quiet, "Done: the device downloaded the ZIP. It now flashes and reboots; if it stays silent, "
                         "disconnect it from power for at least 30 s.")


def _say_what_boots_next(run: _Run, loader: _Loader, slot_swap: Path | None, swapped: bool) -> None:
    session = run.session
    say = run.say
    fw = session.firmware_name
    if loader.replaced:
        if fw != "Tasmota":
            say(Level.verbose, "After the first ESPHome boot: the log line 'ota data invalid, no current app. Assuming "
                               "factory' is expected. The package carried ESPHome's bootloader, so no separate "
                               "bootloader update is needed.")
        if slot_swap is not None:
            if session.table_moved:
                say(Level.normal, "The installer moved the partition table (log: 'PT is being moved').")
            elif session.update_seen:
                say(Level.quiet, "WARNING: " + table_not_moved_text(fw))
            else:
                say(Level.quiet, "NOTE: the device log did not reach this PC, so it is not known whether the installer "
                                 "moved the partition table (the package asks it to).")
            say(Level.quiet, "WARNING: " + slot_swap_after_text(session.slot_swap_target, swapped, fw == "Tasmota"))
        elif fw == "Tasmota":
            say(Level.quiet, "WARNING: " + tasmota_way_back_text(0 if session.update_slot == 0 else None))
    elif loader.keeps:
        say(Level.quiet, "WARNING: this package keeps Shelly's bootloader: ESPHome gets three starts, then Shelly's "
                         "loader goes back to the other slot (the old firmware) and keeps it. Only an ESPHome OTA "
                         f"during those starts changes that, once; see {PLAIN_PACKAGE_DOC}. For a lasting install "
                         "build with --esphome-factory. The log line 'ota data invalid, no current app. Assuming "
                         "factory' is expected.")
    else:
        say(Level.verbose, "After the first ESPHome boot: the log line 'ota data invalid, no current app. Assuming "
                           "factory' is expected. This package keeps Shelly's bootloader, which counts uncommitted "
                           "boots and may switch back to the old firmware after a few restarts. For a lasting "
                           "install build with --esphome-factory (README, 'After the first boot').")


def _run_update(run: _Run, srv: FileServer, loader: _Loader, *, slot_swap: Path | None, swapped: bool,
                on_downloaded: Callable[[], None] | None) -> bool:
    """One pass: serve the ZIP, tell the device to fetch it, wait for the download and for the device's own
    confirmation. Stops the server at the end."""
    addr, host, auth, session, say = run.addr, run.host, run.auth, run.session, run.say
    session.reset_result()
    srv.start()
    try:
        state, detail = check_reach(addr, host, srv.port, **auth)
        text = reach_text(state, detail, host, srv.port)
        say(Level.verbose if state else Level.normal,   # never blocks: the download decides
            text if state else f"{'WARNING' if state is False else 'NOTE'}: {text}")
        with contextlib.ExitStack() as stack:
            stats = None
            try:
                stats = stack.enter_context(logwatch.udp_log(
                    addr, host, run.log_port, lambda text: say(Level.normal, text), sink=session.device, **auth))
            except OtaError as e:   # the log is a bonus here: without it only the progress and the confirmation are lost
                say(Level.normal, f"NOTE: the device log is not available ({e}); there is no progress and no "
                                  f"confirmation from the device.")
            trigger = f"http://{addr}/rpc/Shelly.Update?url={urllib.parse.quote(srv.url(host), safe='')}"
            answer = rpc.request(trigger, timeout=30, **auth).decode(errors="replace").strip()
            say(Level.verbose, f"Device accepted the request: {answer or 'ok'}")
            say(Level.verbose, f"Waiting up to {run.timeout:.0f} s for the device to download the ZIP ...")
            told_step = _wait_for_download(run, srv)
            if run.on_screen:
                ui.live_end()
            if srv.served.is_set():
                if on_downloaded is not None:
                    on_downloaded()
                if 0 <= told_step < 10 and not session.update_seen:
                    say(Level.normal, "Download 100 %")
                    webjob.emit("progress", 100)   # or the page keeps showing the download
                say(Level.normal, "The device downloaded the ZIP and installs it now.")
            run.sleep(1)
            # The device confirms with its own "update succeeded" a few seconds after the download. That is only known if
            # its log shows an update at all; --watch SEC waits for it up to SEC seconds even without.
            _wait_for_confirmation(run, stats)
            _say_what_boots_next(run, loader, slot_swap, swapped)
            session.summary()
        return True
    finally:
        srv.stop()


def _run_and_report(session: logview.Session, update: Callable[[], bool]) -> bool:
    """_run_update, and after a failure the last lines of the device log (whatever the level). The refusal of the update
    itself explains itself and has nothing in the log worth showing."""
    try:
        return update()
    except rpc.RpcError as e:
        if e.method != "Shelly.Update":
            session.dump_tail()
        raise
    except (OtaError, KeyboardInterrupt):
        session.dump_tail()
        raise


def _update_with_retries(run: _Run, server: FileServer, serve_path: Path, wait: float,
                         update: Callable[[FileServer], bool]) -> bool:
    """Run `update`; after a refusal that waiting can cure, offer to wait and try again."""
    say = run.say
    ask = run.ask
    assume_yes = run.assume_yes
    passes = 1
    while True:
        try:
            return update(server)
        except rpc.RpcError as e:
            if e.method != "Shelly.Update":   # e.g. the log setup failed: not a refusal of the update
                raise
            refusal = explain_update_refusal(e)
            if not (refusal.retryable and not assume_yes and passes < MAX_PASSES):
                stopped = f" Stopped after {passes} attempts." if refusal.retryable and passes >= MAX_PASSES else ""
                raise OtaError(refusal.text + stopped) from e
            say(Level.quiet, f"WARNING: {refusal.text}")
            if ask(webjob.Question(f"Wait about {wait:.0f} s and try again? Type 'yes' to wait: ", "yesno")).strip().lower() != "yes":
                raise OtaError(refusal.text) from e
            _wait_with_countdown(wait, lambda text: say(Level.normal, text), run.sleep, run.on_screen)
            # a new pass is a new decision: the first 'yes' does not cover it
            if ask(webjob.Question("Type 'yes' to flash this device again: ", "flash")).strip().lower() != "yes":
                raise OtaError("Cancelled.") from e
            passes += 1
            server = FileServer(serve_path, run.port)   # the old one is closed; a server cannot be reused


def send(profile: Profile, zip_path: Path, addr: str = DEFAULT_IP, *, host: str | None = None,
         port: int = 8000, timeout: float = 300, max_wait: float = MAX_WAIT, assume_yes: bool = False, dry_run: bool = False,
         force: bool = False, user: str | None = None, password: str | None = None,
         watch: float = 0, log_port: int = 9514, ignore_slot: bool = False, probe_wait: float = 8.0,
         wait: float = DEFAULT_WAIT, sleep: Callable[[float], None] = time.sleep,
         ask: Callable[[str], str] = input, out: Callable[[str], None] = ui.say, restoring: bool = False,
         level: Level = Level.verbose, logfile: logview.LogFile | None = None,
         session: logview.Session | None = None, slot_swap: Path | None = None, accept_no_way_back: bool = False,
         on_downloaded: Callable[[], None] | None = None) -> bool:
    """Returns True if the device downloaded the whole ZIP (or on a successful dry run).

    A device that has only just started refuses the update ("Not committed"). send() notices that from the uptime and
    offers to wait; if the device refuses anyway it offers to wait `wait` seconds and try again, and every new pass
    needs a new confirmation. With assume_yes it never waits or retries by itself.

    `level` decides how much is shown (see logview): the tool's own messages and the device log. The default shows
    everything except the entries of the device log. The caller owns `logfile` and closes it.
    While the update runs the device log is read (it is switched on and off again); that gives the progress and the
    device's own confirmation ("update succeeded"), without --watch. If the log does not reach this PC, send() falls back
    to reporting that the device downloaded the ZIP.

    `slot_swap` (EXPERIMENTAL, issue #111): a directory the caller owns and removes. With it, a package that carries
    ESPHome's bootloader goes out with a partition table in which the slot the installer will write to is ota_0 (see
    slotswap); the swapped copy is written there. None (the default) sends the package exactly as it is.

    A Tasmota package is not sent when the installer would write to slot 0, because there is no way back from there;
    accept_no_way_back sends it anyway.

    `on_downloaded` is called once the device has the whole ZIP: from then on stopping send() does not stop the update.
    """
    session = session or logview.Session(level=level, out=out, logfile=logfile)
    say = session.say
    zip_path = require_zip(zip_path)
    profile, manifest = _read_package(profile, zip_path, restoring=restoring, slot_swap=slot_swap, ignore_slot=ignore_slot)
    is_tasmota = tasmota.is_tasmota_package(zip_path)
    session.firmware_name = fw = "Tasmota" if is_tasmota else "ESPHome"   # whose bootloader and app the messages name
    serve_path = zip_path   # what the device downloads: the package, or with --slot-swap its copy with the swapped table

    info = device_info(addr)
    session.device_id = session.device_id or info.get("id")
    _check_device(say, addr, profile, manifest, info, user=user, password=password, force=force, restoring=restoring)
    auth = {"user": user, "password": password}

    host = host or local_ip_for(addr)
    server = FileServer(zip_path, port)
    say(Level.normal, f"ZIP: {zip_path.name} ({manifest['version']})")
    webjob.row("device", "ok")
    webjob.row("layout", "ok")
    say(Level.verbose, f"  parts: {', '.join(manifest['parts'])}")
    for line in package_info(zip_path, profile):
        say(Level.normal if line.startswith(("NOTE", "WARNING")) else Level.verbose, line)
    say(Level.verbose, f"Download URL for the device: {server.url(host)}")
    if slot_swap is not None:
        say(Level.quiet, f"WARNING: {TASMOTA_SLOT_SWAP_WARNING if is_tasmota else SLOT_SWAP_WARNING}")
    official_zip = official_zip_for(profile, manifest.get("version"))
    if slot_swap is not None and not official_zip:
        server.httpd.server_close()
        raise OtaError(f"--slot-swap needs the official {profile.name} ZIP in the cache, to tell that this package carries "
                       f"{fw}'s bootloader. Fetch it first:\n\n  python ota.py fetch {profile.name}")
    run = _Run(addr, host, port, log_port, probe_wait, auth, session, ask, sleep, assume_yes, timeout, max_wait, watch)
    try:
        loader = _check_loader(say, profile, manifest, official_zip, force=force, restoring=restoring, slot_swap=slot_swap)
        if loader.replaced:
            swapped_path = _check_target_slot(run, profile, zip_path, slot_swap, ignore_slot, accept_no_way_back)
            if swapped_path:
                server.httpd.server_close()
                serve_path = swapped_path
                server = FileServer(serve_path, port)
                say(Level.verbose, f"Download URL for the device: {server.url(host)}")
        session.expect_new_loader = quiet_about_kept_loader(loader.replaced, loader.keeps, restoring)
        note = secrets_check.report_note(zip_path)
        if note:
            say(Level.quiet if note[0] == "WARNING" else Level.verbose if note[0].startswith("NOTE") else Level.normal,
                f"{note[0]}: {note[1]}")
        # last, so that a refusal (wrong slot, wrong device) does not first cost the wait
        _settle(addr, auth, say=say, ask=ask, sleep=sleep, dry_run=dry_run, assume_yes=assume_yes, live=run.on_screen)
        run = run._replace(timeout=_check_wifi(addr, auth, say=say, ask=ask, timeout=timeout, dry_run=dry_run,
                                              assume_yes=assume_yes))
        if dry_run:
            _dry_run(run, server)
            return True
        if not assume_yes:
            if "nvs" in manifest["parts"]:
                wipes = "WARNING: this wipes NVS (Wi-Fi credentials and settings) and replaces the firmware."
                say(Level.quiet, wipes)
                webjob.emit("result", {"nvs_warning": wipes})   # the page has said this itself
            if ask(webjob.Question("Type 'yes' to flash this device: ", "flash")).strip().lower() != "yes":
                raise OtaError("Cancelled.")
    except BaseException:    # nothing was sent: free the port
        server.httpd.server_close()
        raise

    def update(srv: FileServer) -> bool:
        return _run_and_report(session, lambda: _run_update(run, srv, loader, slot_swap=slot_swap,
                                                            swapped=serve_path != zip_path, on_downloaded=on_downloaded))

    return _update_with_retries(run, server, serve_path, wait, update)