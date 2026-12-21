"""Run from ShellyOTA/: python -m unittest discover tests"""

import argparse
import hashlib
import http.client
import http.server
import json
import re
import shutil
import socket
import sys
import tempfile
import threading
import time
import unittest
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import ota  # noqa: E402
from needs_fw import base_zip, needs_fw  # noqa: E402
from shelly_ota import builder, devicegen, firmware, lint, logwatch, profile, rpc, sender  # noqa: E402


class FakeRpcShelly:
    """Shelly simulator with RPC, optional digest auth (SHA-256) and UDP debug log."""

    def __init__(self, password=None, slot=1, app="DuoBulbG3", target_slot=None, core_dump_target=None, uptime=None,
                 update_refusals=(), send_log=True, getconfig_fails=False, restore_fails=False, ota_events=None,
                 device_id=None, rssi=None, slow=None):
        self.app = app
        self.rssi = rssi  # if set, Wifi.GetStatus reports it (dBm)
        self.slow = slow  # (bytes, seconds): the download reads that much, then waits, like a device on a weak Wi-Fi
        self.ota_events = ota_events  # None, "success" or "error": the update then reports progress in the log like a real device
        self.device_id = device_id    # reported by Shelly.GetDeviceInfo; log entries use it (a made-up one if None)
        self.password = password
        self.slot = slot
        self.target_slot = target_slot  # if set, the debug log announces "Storing core dumps to app_<n>" like a real updater
        self.uptime = uptime  # if set, Sys.GetStatus reports it (seconds since start)
        self.update_refusals = list(update_refusals)  # one per Shelly.Update call, answered with HTTP 500: dict = JSON body, str = raw
        self.send_log = send_log  # False: no log datagram ever reaches the PC, like a blocking firewall
        self.getconfig_fails = getconfig_fails
        self.restore_fails = restore_fails  # the call that puts the old log setting back is refused
        self.core_dump_target = core_dump_target  # if set instead: "Storing core dumps to <name>", like the Plug M Gen3 on 1.8.99 ("scratch")
        self.udp_addr = None
        self.setconfig_calls = []  # every debug.udp.addr value written with Sys.SetConfig
        self.updates = []
        outer = self

        class H(http.server.BaseHTTPRequestHandler):
            def _authorized(self, method):
                if not outer.password:
                    return True
                header = self.headers.get("Authorization", "")
                if header.startswith("Digest"):
                    f = dict(p.strip().split("=", 1) for p in header[7:].split(","))
                    f = {k: v.strip('"') for k, v in f.items()}
                    h = lambda t: hashlib.sha256(t.encode()).hexdigest()
                    ha1 = h(f"admin:fake:{outer.password}")
                    ha2 = h(f"{method}:{f['uri']}")
                    if f["response"] == h(f"{ha1}:n0nce:{f['nc']}:{f['cnonce']}:auth:{ha2}") and f["uri"] == self.path:
                        return True
                self.send_response(401)
                self.send_header("WWW-Authenticate", 'Digest qop="auth", realm="fake", nonce="n0nce", algorithm=SHA-256')
                self.send_header("Content-Length", "0")
                self.end_headers()
                return False

            def _reply(self, obj):
                body = json.dumps(obj).encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                u = urllib.parse.urlparse(self.path)
                if u.path == "/rpc/Shelly.GetDeviceInfo":
                    info = {"app": outer.app, "ver": "2.0.1", "slot": outer.slot, "auth_en": bool(outer.password)}
                    if outer.device_id:
                        info["id"] = outer.device_id
                    return self._reply(info)
                if u.path == "/rpc/Shelly.Update":
                    if not self._authorized("GET"):
                        return
                    if outer.update_refusals:
                        refusal = outer.update_refusals.pop(0)
                        body = (json.dumps(refusal) if isinstance(refusal, dict) else refusal).encode()
                        self.send_response(500)
                        self.send_header("Content-Length", str(len(body)))
                        self.end_headers()
                        self.wfile.write(body)
                        return
                    url = urllib.parse.parse_qs(u.query)["url"][0]
                    outer.updates.append(url)
                    if outer.ota_events and outer.udp_addr and outer.send_log:
                        outer.emit_log([{"event": "ota_begin", "msg": "idle"}, {"event": "ota_progress", "msg": "in_progress",
                                                                                 "progress_percent": 0}])
                        threading.Thread(target=outer.finish_update, args=(url,)).start()
                    else:
                        threading.Thread(target=outer.download, args=(url,)).start()
                    return self._reply({})
                self.send_error(404)

            def do_POST(self):
                if not self._authorized("POST"):
                    return
                req = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                if req["method"] == "Sys.GetStatus" and outer.uptime is not None:
                    return self._reply({"id": 1, "result": {"uptime": outer.uptime}})
                if req["method"] == "Wifi.GetStatus" and outer.rssi is not None:
                    return self._reply({"id": 1, "result": {"status": "got ip", "ssid": "home", "rssi": outer.rssi}})
                if req["method"] == "Sys.GetConfig":
                    if outer.getconfig_fails:
                        return self._reply({"id": 1, "error": {"code": -105, "message": "cannot read the config"}})
                    return self._reply({"id": 1, "result": {"debug": {"udp": {"addr": outer.udp_addr}}}})
                if req["method"] == "Sys.SetConfig":
                    new_addr = req["params"]["config"]["debug"]["udp"]["addr"]
                    if new_addr is None and outer.restore_fails:
                        return self._reply({"id": 1, "error": {"code": -103, "message": "busy"}})
                    outer.setconfig_calls.append(new_addr)
                    outer.udp_addr = new_addr
                    if outer.udp_addr and outer.send_log:
                        host, port = outer.udp_addr.rsplit(":", 1)
                        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                        sock.sendto(b"OTA: hello from fake shelly\n", (host, int(port)))
                        if outer.target_slot is not None:
                            sock.sendto(f"shos_ota_esp32_back:949 Storing core dumps to app_{outer.target_slot} "
                                        f"(0x200000)\n".encode(), (host, int(port)))
                        elif outer.core_dump_target:
                            sock.sendto(f"a_esp32_backend.cpp:815 Storing core dumps to {outer.core_dump_target} "
                                        f"(0x720000)\n".encode(), (host, int(port)))
                        sock.close()
                    return self._reply({"id": 1, "result": {"restart_required": False}})
                self._reply({"id": 1, "error": {"code": -105, "message": "unknown"}})

            def log_message(self, *a):
                pass

        self.httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.addr = f"127.0.0.1:{self.httpd.server_address[1]}"
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def emit_log(self, events):
        """Send sys events as log entries to the PC, glued into one datagram like the real device does."""
        host, port = self.udp_addr.rsplit(":", 1)
        device = self.device_id or "fakeshelly-aabbccddeeff"
        entries = []
        for event in events:
            self._seq = getattr(self, "_seq", 100) + 1
            entries.append(f"{device} {self._seq} {self._seq / 10:.3f} 2 2|y_notifications.cpp:213 Event from sys: "
                           f"{json.dumps(event)}")
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.sendto("".join(entries).encode(), (host, int(port)))
        sock.close()

    def download(self, url):
        """Fetch the ZIP; with `slow` in small steps and pauses."""
        if not self.slow:
            with urllib.request.urlopen(url) as resp:
                resp.read()
            return
        step, pause = self.slow
        u = urllib.parse.urlsplit(url)
        conn = http.client.HTTPConnection(u.hostname, u.port)
        conn.sock = sock = socket.socket()
        # a small receive window like a device: else the PC's kernel takes much of the ZIP ahead of what was read (Linux)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 32 * 1024)
        try:
            sock.connect((u.hostname, u.port))
            conn.request("GET", u.path)
            with conn.getresponse() as resp:
                while resp.read(step):
                    time.sleep(pause)
        except OSError:
            pass   # the PC stopped serving
        finally:
            conn.close()

    def finish_update(self, url):
        """Like the real device: the download takes a moment, progress is reported, then success (or an error)."""
        time.sleep(0.3)              # the PC has the first events by now and knows an update is running
        urllib.request.urlopen(url).read()
        self.emit_log([{"event": "ota_progress", "msg": "in_progress", "progress_percent": 50}])
        time.sleep(0.1)
        if self.ota_events == "error":
            self.emit_log([{"event": "ota_error", "msg": "flash write failed"}])
        else:
            self.emit_log([{"event": "ota_progress", "msg": "in_progress", "progress_percent": 100},
                           {"event": "ota_success", "msg": "success"}])

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()


class SlotAndChipTests(unittest.TestCase):
    def test_c6_image_accepted_and_wrong_chip_rejected(self):
        hdr = bytearray(24)
        hdr[0], hdr[1] = 0xE9, 2
        hdr[12:14] = (0x000D).to_bytes(2, "little")
        body = bytearray(100)
        body[8:12] = builder.APP_DESC_MAGIC
        img = bytes(hdr) + bytes(body)
        self.assertEqual(builder.check_app_image(img, "esp32c6", 1 << 20, "app_0"), [])
        with self.assertRaises(builder.OtaError):
            builder.check_app_image(img, "esp32c3", 1 << 20, "app_0")

    @needs_fw
    def test_send_shows_the_reported_slot_without_warning_about_it(self):
        """The old 'device runs from slot 0' warning was wrong for H&T and Plus Plug S; the target slot is probed instead."""
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        z = tmp / "t.zip"
        shutil.copy(base_zip("DuoBulbG3"), z)
        for slot in (0, 1):
            s = FakeRpcShelly(slot=slot)
            self.addCleanup(s.close)
            lines = []
            sender.send(profile.load_profile("DuoBulbG3"), z, s.addr, port=0, dry_run=True, out=lines.append)
            self.assertTrue(any(f"reported slot {slot}" in l for l in lines), lines)
            self.assertFalse(any("WARNING" in l for l in lines), lines)


class VariantTests(unittest.TestCase):
    @needs_fw
    def test_zigbee_profile_has_parent_and_own_firmware(self):
        zb = profile.load_profile("PowerStripZB")
        self.assertEqual(zb.parent, "PowerStrip")
        self.assertIsNone(profile.load_profile("PowerStrip").parent)
        self.assertNotEqual(firmware.cached_zip("PowerStripZB"), firmware.cached_zip("PowerStrip"))

    def _send_dry(self, app, profile_name, **kw):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        z = tmp / "t.zip"
        shutil.copy(firmware.cached_zip(profile_name), z)
        s = FakeRpcShelly(app=app)
        self.addCleanup(s.close)
        lines = []
        sender.send(profile.load_profile(profile_name), z, s.addr, port=0, dry_run=True, out=lines.append, **kw)
        return lines

    @needs_fw
    def test_zigbee_device_accepted_by_base_package_via_compatible_pattern(self):
        lines = self._send_dry("PowerStripZB", "PowerStrip")
        self.assertTrue(any("compatible pattern" in l for l in lines), lines)

    @needs_fw
    def test_exact_match_has_no_note(self):
        lines = self._send_dry("PowerStripZB", "PowerStripZB")
        self.assertFalse(any("compatible pattern" in l for l in lines), lines)

    @needs_fw
    def test_unrelated_device_still_refused(self):
        with self.assertRaises(builder.OtaError):
            self._send_dry("PlugMG3", "PowerStrip")

    def test_compatible_value_is_a_comma_separated_list_of_patterns(self):
        match = sender.matches_compatible
        self.assertTrue(match("Pro3EMProAddon", "Pro3EM,Pro3EMProAddon"))
        self.assertTrue(match("Pro3EM", "Pro3EM, Pro3EMProAddon"))
        self.assertTrue(match("PowerStripZB", "PowerStrip*"))
        self.assertFalse(match("PlugMG3", "Pro3EM,Pro3EMProAddon"))
        self.assertFalse(match("Pro3EM", None))
        self.assertFalse(match("Pro3EM", ""))

    @needs_fw
    def test_device_named_in_a_compatible_list_is_accepted(self):
        lines = self._send_dry("Pro3EMProAddon", "Pro3EM")   # the Pro3EM package says "Pro3EM,Pro3EMProAddon"
        self.assertTrue(any("compatible pattern" in l for l in lines), lines)

    def test_alt_missing_in_reply_is_an_error(self):
        orig = firmware.query_update_api
        firmware.query_update_api = lambda uid, insecure=False, cafile=None: {"stable": {"url": "https://x/y"}, "alt": {}}
        self.addCleanup(setattr, firmware, "query_update_api", orig)
        with self.assertRaises(builder.OtaError):
            firmware.fetch("NoSuchDevice", "Base", alt="Variant", insecure=True, fw_dir=Path(tempfile.mkdtemp()))


class RestoreNoteTests(unittest.TestCase):
    @needs_fw
    def test_restore_prints_note_and_hints_when_device_is_silent(self):
        import argparse, contextlib, io
        sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
        import ota
        args = argparse.Namespace(device="PlugMG3", version=None, ip="127.0.0.1:1", host=None, port=0, timeout=2,
                                  yes=True, dry_run=False, force=False, user="admin", password=None, watch=0,
                                  log_port=0, ignore_slot=False)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            with self.assertRaises(builder.OtaError) as cm:
                ota.cmd_restore(args)
        self.assertIn("only works while the Shelly firmware is still running", buf.getvalue())
        self.assertIn("UART", str(cm.exception))


def free_udp_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class LogSocketTests(unittest.TestCase):
    def _shelly(self, **kw):
        s = FakeRpcShelly(**kw)
        self.addCleanup(s.close)
        return s

    def test_log_port_is_free_right_after_the_block(self):
        # send binds the port for the slot probe and again for the update log right after; on Linux a socket stays bound
        # while the reader is still blocked in recvfrom(), which showed up as "Address already in use" (#133)
        s = self._shelly()
        port = free_udp_port()
        for _ in range(5):
            with logwatch.udp_log(s.addr, "127.0.0.1", port, lambda t: None):
                pass
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
                probe.bind(("0.0.0.0", port))

    def test_log_port_is_freed_when_putting_the_setting_back_fails_unexpectedly(self):
        s = self._shelly()
        port = free_udp_port()
        real_call = rpc.call

        def call(addr, method, params=None, **auth):
            if method == "Sys.SetConfig" and params["config"]["debug"]["udp"]["addr"] is None:
                raise RuntimeError("unexpected")
            return real_call(addr, method, params, **auth)

        rpc.call = call
        try:
            with self.assertRaises(RuntimeError):
                with logwatch.udp_log(s.addr, "127.0.0.1", port, lambda t: None):
                    pass
        finally:
            rpc.call = real_call
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.bind(("0.0.0.0", port))


class NetworkTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.zip = self.tmp / "t.zip"
        shutil.copy(base_zip("DuoBulbG3"), self.zip)
        self.profile = profile.load_profile("DuoBulbG3")

    def _shelly(self, **kw):
        s = FakeRpcShelly(**kw)
        self.addCleanup(s.close)
        return s

    @needs_fw
    def test_log_is_captured_and_setting_restored(self):
        s = self._shelly()
        lines = []
        logwatch.watch(s.addr, "127.0.0.1", free_udp_port(), 1.5, out=lines.append)
        self.assertTrue(any("hello from fake shelly" in l for l in lines), lines)
        self.assertIsNone(s.udp_addr)

    @needs_fw
    def test_send_with_watch(self):
        s = self._shelly()
        lines = []
        sender.send(self.profile, self.zip, s.addr, port=0, assume_yes=True, timeout=10, watch=1,
                    log_port=free_udp_port(), out=lines.append, level=sender.Level.raw)   # raw: the log as it arrives
        self.assertEqual(len(s.updates), 1)
        self.assertTrue(any("log|" in l for l in lines), lines)

    @needs_fw
    def test_send_with_password(self):
        s = self._shelly(password="secret")
        sender.send(self.profile, self.zip, s.addr, port=0, assume_yes=True, timeout=10,
                    user="admin", password="secret", out=lambda m: None)
        self.assertEqual(len(s.updates), 1)

    @needs_fw
    def test_password_missing_or_wrong(self):
        s = self._shelly(password="secret")
        with self.assertRaises(builder.OtaError):
            sender.send(self.profile, self.zip, s.addr, port=0, assume_yes=True, out=lambda m: None)
        with self.assertRaises(builder.OtaError):
            sender.send(self.profile, self.zip, s.addr, port=0, assume_yes=True, user="admin",
                        password="wrong", out=lambda m: None)
        self.assertEqual(s.updates, [])


class CachedVersionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def _cache(self, device, *versions):
        for v in versions:
            d = self.tmp / device / v
            d.mkdir(parents=True)
            (d / f"{device}.zip").write_bytes(b"")

    def test_default_is_the_newest_stable_not_a_newer_pre_release(self):
        self._cache("HTG3", "2.0.1", "2.2.0-beta1")
        self.assertEqual(firmware.cached_zip("HTG3", fw_dir=self.tmp).parent.name, "2.0.1")

    def test_a_pre_release_is_used_when_asked_for_or_when_it_is_all_there_is(self):
        self._cache("HTG3", "2.0.1", "2.2.0-beta1")
        self._cache("Only", "1.0.0-beta2")
        self.assertEqual(firmware.cached_zip("HTG3", "2.2.0-beta1", fw_dir=self.tmp).parent.name, "2.2.0-beta1")
        self.assertEqual(firmware.cached_zip("Only", fw_dir=self.tmp).parent.name, "1.0.0-beta2")

    def test_nothing_cached(self):
        self.assertIsNone(firmware.cached_zip("HTG3", fw_dir=self.tmp))


class OfflineTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    @needs_fw
    def test_add_device_reads_slot_size_from_partition_table(self):
        for name in ("PlugMG3", "DuoBulbG3"):
            path, info = devicegen.create_profile(base_zip(name), devices_dir=self.tmp)
            written = profile.load_profile(name, self.tmp)
            self.assertEqual(written.app_slot_size, profile.load_profile(name).app_slot_size)
            self.assertEqual(info["ptn"], "app_0")

    def test_lint_accepts_the_esp_idf_default_offset_for_the_classic_esp32(self):
        prof = profile.load_profile("PlusPlugS")
        self.assertEqual(prof.pt_offset, 0x8000)
        csv = "app_0, app, ota_0, 0x10000, 0x190000\n"
        unset = self._yaml("esp32:\n  partitions: p.csv\n  framework:\n    type: esp-idf\n", csv)
        self.assertEqual(lint.lint_esphome(unset, prof), [])      # option not set = ESP-IDF default 0x8000
        # Gen3 still needs the option: offset unset (0x8000) is wrong there, and the slot size differs as well
        self.assertEqual(len(lint.lint_esphome(unset, profile.load_profile("PlugMG3"))), 2)
        wrong = self._yaml(self.GOOD, csv)                        # 0x10000 would be wrong on this device
        self.assertEqual(len(lint.lint_esphome(wrong, prof)), 1)

    def test_partition_csv_matches_the_files_in_partitions_dir(self):
        # The header names the firmware version the file was read from. A newer cached package (Shelly ships 2.0.3 where
        # the file came from 2.0.2) must not fail this test as long as its partition table is the same.
        def table(text: str) -> str:
            return re.sub(r"official \S+ package", "official <version> package", text)

        for name in profile.list_devices():
            prof = profile.load_profile(name)
            for variant in prof.variants():
                committed = profile.MODULE_DIR / "partitions" / variant.csv_name
                zip_path = firmware.zip_for_layout(variant) if prof.channel != "beta" else firmware.cached_zip(name)
                if not zip_path or not committed.is_file():
                    continue
                self.assertEqual(table(devicegen.partition_csv(zip_path)), table(committed.read_text(encoding="utf-8")), variant.csv_name)

    @needs_fw
    def test_partition_csv_rows_pass_the_lint_slot_check(self):
        text = devicegen.partition_csv(firmware.cached_zip("HTG3"))
        self.assertIn("app_0, app, ota_0, 0x20000, 0x280000,", text)
        self.assertIn('"0xf000"', text)
        y = self._yaml(self.GOOD.replace("0x10000", "0xf000"), text)
        self.assertEqual(lint.lint_esphome(y, profile.load_profile("HTG3")), [])

    @needs_fw
    def test_add_device_refuses_overwrite(self):
        devicegen.create_profile(base_zip("PlugMG3"), devices_dir=self.tmp)
        with self.assertRaises(builder.OtaError):
            devicegen.create_profile(base_zip("PlugMG3"), devices_dir=self.tmp)

    def test_add_device_with_another_name_than_the_package(self):
        # issue #154: the profile was written, then storing the ZIP failed with "Package is for ..."
        source = self.tmp / "official.zip"
        with zipfile.ZipFile(source, "w") as zf:
            table = devicegen.ENTRY.pack(devicegen.MAGIC, 0, 0x10, 0x20000, 0x300000, b"app_0", 0)
            parts = {}
            for key, src, data in (("pt", "pt.bin", table), ("app", "app.bin", b"app")):
                zf.writestr(src, data)
                parts[key] = {"src": src, "size": len(data), "cs_sha256": hashlib.sha256(data).hexdigest()}
            parts["app"]["ptn"] = "app_0"
            zf.writestr("manifest.json", json.dumps({"name": "Base", "version": "1.0.0", "parts": parts}))
        fw_dir = self.tmp / "fw"
        create, store = devicegen.create_profile, firmware.store_zip
        args = argparse.Namespace(zip=source, name="Base-variant", parent=None, force=False)
        with mock.patch.object(devicegen, "create_profile", lambda *a, **kw: create(*a, devices_dir=self.tmp, **kw)),              mock.patch.object(firmware, "store_zip", lambda *a, **kw: store(*a, fw_dir=fw_dir, **kw)),              mock.patch.object(ota.ui, "say"):
            ota.cmd_add_device(args)
        self.assertEqual(profile.load_profile("Base-variant", self.tmp).package_name, "Base")
        self.assertTrue((fw_dir / "Base" / "1.0.0" / "Base.zip").is_file())
        # same name as the package: no `package:` line
        path, _ = create(source, devices_dir=self.tmp)
        self.assertNotIn("package:", path.read_text(encoding="utf-8"))

    def _yaml(self, text, csv=None):
        y = self.tmp / "app.yaml"
        y.write_text(text, encoding="utf-8")
        if csv:
            (self.tmp / "p.csv").write_text(csv, encoding="utf-8")
        return y

    GOOD = ("esp32:\n  partitions: p.csv\n  framework:\n    type: esp-idf\n    sdkconfig_options:\n"
            "      CONFIG_PARTITION_TABLE_OFFSET: \"0x10000\"\nwifi:\n  password: !secret pw\n")

    def test_lint_accepts_good_config(self):
        y = self._yaml(self.GOOD, "app_0, app, ota_0, 0x20000, 0x2a0000\n")
        self.assertEqual(lint.lint_esphome(y, profile.load_profile("PlugMG3")), [])

    def test_lint_uses_profile_pt_offset(self):
        htg3 = profile.load_profile("HTG3")
        self.assertEqual(htg3.pt_offset, 0xf000)
        self.assertEqual(profile.load_profile("PlugMG3").pt_offset, 0x10000)
        csv = "app_0, app, ota_0, 0x20000, 0x280000\n"
        good = self._yaml(self.GOOD.replace("0x10000", "0xf000"), csv)
        self.assertEqual(lint.lint_esphome(good, htg3), [])
        bad = self._yaml(self.GOOD, csv)  # Plug M's offset on the H&T
        self.assertEqual(len(lint.lint_esphome(bad, htg3)), 1)

    @needs_fw
    def test_add_device_writes_pt_offset_only_when_not_default(self):
        path, _ = devicegen.create_profile(firmware.cached_zip("HTG3"), devices_dir=self.tmp)
        self.assertEqual(profile.load_profile("HTG3", self.tmp).pt_offset, 0xf000)
        path, _ = devicegen.create_profile(base_zip("PlugMG3"), devices_dir=self.tmp)
        self.assertNotIn("pt_offset", path.read_text(encoding="utf-8"))

    def test_lint_flags_missing_offset_and_wrong_slot(self):
        y = self._yaml("esp32:\n  partitions: p.csv\n  framework:\n    type: esp-idf\n",
                       "app_0, app, ota_0, 0x20000, 0x100000\n")
        problems = lint.lint_esphome(y, profile.load_profile("PlugMG3"))
        self.assertEqual(len(problems), 2, problems)

    def test_lint_warns_without_allow_partition_access(self):
        y = self._yaml(self.GOOD + "ota:\n  - platform: esphome\n")
        self.assertEqual(len(lint.lint_warnings(y)), 1)
        y = self._yaml(self.GOOD + "ota:\n  - platform: esphome\n    allow_partition_access: true\n")
        self.assertEqual(lint.lint_warnings(y), [])
        y = self._yaml(self.GOOD)  # no ota block at all
        self.assertEqual(len(lint.lint_warnings(y)), 1)
        # with --esphome-factory the bootloader is shipped, the flag is still wanted (a later bootloader update needs it)
        shipped = lint.lint_warnings(y, bootloader_shipped=True)
        self.assertEqual(len(shipped), 1)
        self.assertIn("carries ESPHome's bootloader", shipped[0])
        y = self._yaml(self.GOOD + "ota:\n  - platform: esphome\n    allow_partition_access: true\n")
        self.assertEqual(lint.lint_warnings(y, bootloader_shipped=True), [])


if __name__ == "__main__":
    unittest.main()
