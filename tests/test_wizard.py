"""Run from ShellyOTA/: python -m unittest discover tests

The parts behind the wizard of `ota.py web`: taking the user's data out of a log, what the page shows of a `send` run,
the password check and the search for the flashed device. All addresses and names here are made up.
"""

import json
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

from shelly_ota import discover, profile, redact, rpc, sender, webdata, webjob, webui, webview  # noqa: E402
from test_discover import name, record  # noqa: E402
from test_sender import FakeShelly  # noqa: E402
from test_web import made_up_official, made_up_package  # noqa: E402


class RedactTests(unittest.TestCase):
    def one(self, line, known=(), plain=frozenset()):
        return redact.redact([line], list(known), set(plain))[0][0]

    def test_addresses_and_ids(self):
        self.assertEqual(self.one("Device 10.1.2.3: id shellyplugmg3-a1b2c3d4e5f6, MAC A1:B2:C3:D4:E5:F6"),
                         "Device <IP address>: id shellyplugmg3-<device ID>, MAC <MAC address>")
        self.assertEqual(self.one("http://10.1.2.3:8000/x.zip"), "http://<IP address>:8000/<file name>.zip")

    def test_the_address_every_shelly_has_stays(self):
        self.assertEqual(self.one("Device 192.168.33.1: PlugMG3, fw 2.0.1"), "Device 192.168.33.1: PlugMG3, fw 2.0.1")

    def test_folders_with_names_and_spaces(self):
        self.assertEqual(self.one(r"ZIP: C:\Users\Max Muster\my house\out\PlugMG3.zip", plain={"PlugMG3"}),
                         "ZIP: <folder>PlugMG3.zip")
        self.assertEqual(self.one("YAML: /home/max/esphome/bad-zimmer.yaml"), "YAML: <folder><file name>.yaml")

    def test_wifi_and_host_names(self):
        self.assertEqual(self.one("connected to Wi-Fi 'Mueller Home' (RSSI -61 dBm)"),
                         "connected to Wi-Fi '<Wi-Fi name>' (RSSI -61 dBm)")
        self.assertEqual(self.one("found kitchen-plug.local"), "found <host name>.local")

    def test_known_values_go_first_and_are_counted(self):
        lines, hidden = redact.redact(["password s3cretpass, again s3cretpass", "10.0.0.1 and 10.0.0.2"],
                                      [("password", "s3cretpass"), ("secret", "ab")])
        self.assertEqual(lines[0], "password <password>, again <password>")
        self.assertEqual(hidden, {"password": 1, "IP address": 2})       # "ab" stands nowhere in these lines

    def test_short_secrets_go_too_but_only_where_they_stand_alone(self):
        lines, hidden = redact.redact(["pass abc, table and abc.", "x"], [("password", "abc"), ("secret", "x")])
        self.assertEqual(lines, ["pass <password>, table and <password>.", "x"])        # one letter is never taken out
        self.assertEqual(hidden, {"password": 1})

    def test_short_value_inside_a_word_stays(self):
        self.assertEqual(redact.redact(["tablet"], [("password", "tab")])[0], ["tablet"])

    def test_a_value_does_not_match_inside_a_placeholder(self):
        lines, _ = redact.redact(["key=hunter2x pass=word"], [("password", "hunter2x"), ("secret", "pass"), ("secret", "word")])
        self.assertEqual(lines, ["key=<password> <secret>=<secret>"])

    def test_versions_and_sizes_stay(self):
        line = "Shelly 2.0.1 (20260101-120000/2.0.1-g1234abc), 1234567 bytes, Update 40 %"
        self.assertEqual(self.one(line), line)


class ViewTests(unittest.TestCase):
    def states(self, lines, done=True, passed=True, failed=""):
        return [r["state"] for r in webview.check_rows(lines, done, passed, failed)]

    def test_a_passed_check(self):
        lines = ["ZIP: x.zip (2.0.1)", "Update target slot: 0 (the slot ...)", "Dry run: nothing sent."]
        self.assertEqual(self.states(lines), ["ok"] * 5)

    def test_a_check_that_could_not_ask_says_so(self):
        lines = ["ZIP: x.zip", "NOTE: could not check whether the device can reach this PC (timeout)."]
        self.assertEqual(self.states(lines), ["ok", "ok", "ok", "skip", "warn"])

    def test_the_failed_row(self):
        lines = ["ZIP: x.zip", "Update target slot: 0", "Error: Dry run: The device cannot reach this PC at http://..."]
        self.assertEqual(self.states(lines, passed=False, failed="reach"), ["ok", "ok", "ok", "ok", "bad"])
        self.assertEqual(self.states(["Error: No answer from the Shelly at 10.0.0.1: x"], passed=False, failed="device"),
                         ["bad", "", "", "", ""])

    def test_an_unknown_error_claims_nothing_more(self):
        self.assertEqual(self.states(["Error: something new"], passed=False), ["", "", "", "", ""])

    def test_flash_phases(self):
        accepted = ["Device accepted the request: ok", "Waiting up to 300 s for the device to download the ZIP ..."]
        self.assertEqual(webview.flash_phase(accepted), {"at": 0, "percent": None, "confirmed": False})
        self.assertEqual(webview.flash_phase(accepted + ["Update 40 %"])["at"], 1)
        half = accepted + ["Update 40 %", "The device downloaded the ZIP and installs it now."]
        self.assertEqual(webview.flash_phase(half), {"at": 1, "percent": 40, "confirmed": False})
        self.assertEqual(webview.flash_phase(accepted + ["The device downloaded the ZIP and installs it now."])["at"], 2)
        done = half + ["Done: update installed, the device confirmed it. It now reboots"]
        self.assertEqual(webview.flash_phase(done)["at"], 2)
        self.assertTrue(webview.flash_phase(done)["confirmed"])
        silent = accepted + ["Done: the device downloaded the ZIP. It now flashes and reboots"]
        self.assertFalse(webview.flash_phase(silent)["confirmed"])


class DeviceTests(unittest.TestCase):
    def test_unlock(self):
        with mock.patch.object(rpc, "call", return_value={}) as call:
            self.assertEqual(webdata.unlock("10.0.0.5", "pw"), {"ok": True})
            call.assert_called_once_with("10.0.0.5", "Sys.GetStatus", user="admin", password="pw")
        with mock.patch.object(rpc, "call", side_effect=rpc.RpcError("401", code=401, device_message="", method="x")):
            self.assertFalse(webdata.unlock("10.0.0.5", "pw")["ok"])

    def test_only_the_device_with_that_mac_is_the_new_one(self):
        answers = {"10.0.0.7": {"name": "other", "mac": "000000000001"},
                   "10.0.0.8": {"name": "my-plug", "mac": "a1b2c3d4e5f6"}}
        with mock.patch.object(discover, "ask", return_value=answers):
            self.assertEqual(webdata.find_esphome("shellyplugmg3-A1B2C3D4E5F6"),
                             {"found": True, "ip": "10.0.0.8", "name": "my-plug"})
            self.assertEqual(webdata.find_esphome("shellyplugmg3-ffffffffffff"), {"found": False})
        with mock.patch.object(discover, "ask") as ask:
            self.assertEqual(webdata.find_esphome(""), {"found": False})
            ask.assert_not_called()

    def test_esphome_answer_with_its_mac(self):
        service = discover.ESPHOME
        instance = name("my-plug." + service)
        txt = b"".join(bytes([len(t)]) + t for t in (b"mac=a1b2c3d4e5f6", b"version=2026.1.0", b"flag"))
        data = struct.pack(">6H", 0, 0x8400, 0, 2, 0, 0) + record(name(service), discover.PTR, instance) \
            + record(instance, discover.TXT, txt)
        self.assertTrue(discover.is_answer(data, service))
        self.assertFalse(discover.is_answer(data))
        self.assertEqual(discover.details(data, service), {"name": "my-plug", "mac": "a1b2c3d4e5f6", "version": "2026.1.0"})
        for length in range(len(data)):                                   # cut anywhere: no crash
            discover.details(data[:length], service)

    def test_categories(self):
        for profile_name, group in (("PlugMG3", "Plugs"), ("PowerStrip", "Plugs"), ("Mini1PMG3", "Mini"),
                                    ("RGBCCTBulbG3", "Light"), ("DimmerG3", "Light"), ("HTG3", "Sensors"),
                                    ("EMG3", "Meters"), ("Pro3EM", "Meters"), ("S1PMG4", "Relays")):
            self.assertEqual(webdata.category(profile_name), group, profile_name)

    def test_yaml_secrets(self):
        with tempfile.TemporaryDirectory() as folder:
            yaml = Path(folder) / "a.yaml"
            yaml.write_text("wifi:\n  ssid: HomeNet\n  password: !secret wifi_password\n", encoding="utf-8")
            (Path(folder) / "secrets.yaml").write_text("wifi_password: topsecret1\n", encoding="utf-8")
            found = webdata.yaml_secrets(yaml)
        self.assertIn(("Wi-Fi name", "HomeNet"), found)
        self.assertIn(("secret", "topsecret1"), found)


class ReportTests(unittest.TestCase):
    def test_the_report_keeps_earlier_jobs_and_hides_what_was_noted(self):
        jobs = mock.Mock()
        jobs.current = mock.Mock(number=2)
        jobs.current.lines.return_value = ["used hunter22 at 10.0.0.9"]
        server = webui.Server(0, jobs=jobs)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        server.remember("check", {"password": "hunter22"})
        server.history = ["device shellyplugmg3-a1b2c3d4e5f6"]
        request = urllib.request.Request(f"http://127.0.0.1:{server.port}/api/report", data=b"{}",
                                         headers={"X-Token": server.token, "Content-Type": "application/json"})
        with urllib.request.urlopen(request, timeout=10) as r:
            reply = json.loads(r.read())
        self.assertEqual(reply["lines"], ["device shellyplugmg3-<device ID>", "used <password> at <IP address>"])
        self.assertEqual(reply["raw"][1], "used hunter22 at 10.0.0.9")


class DownloadProgressTests(unittest.TestCase):
    """Without the device's log, a job still tells the page how far the ZIP is."""

    def lines(self, mark):
        with tempfile.TemporaryDirectory() as tmp:
            package = made_up_package(Path(tmp))
            with zipfile.ZipFile(package, "a") as z:
                z.writestr("padding.bin", bytes(16_000_000))   # bigger than the socket buffers: the server has to wait
            shelly = FakeShelly(rate=4_000_000, ver="2.2.0")
            self.addCleanup(shelly.addCleanup)
            log = []
            with mock.patch.dict("os.environ", {webjob.MARK_ENV: mark}), made_up_official(Path(tmp)):
                sender.send(profile.load_profile("DuoBulbG3"), package, shelly.addr, port=0, assume_yes=True,
                            out=log.append, level=sender.Level.normal, timeout=60, sleep=lambda seconds: None)
        return log

    def test_a_job_reports_the_download(self):
        log = self.lines("mark")
        downloaded = next(i for i, line in enumerate(log) if "downloaded the ZIP" in line)
        self.assertEqual(log[downloaded - 1], "Download 100 %")
        self.assertEqual(webview.flash_phase(log[:downloaded - 1])["at"], 1)
        self.assertEqual(webview.flash_phase(log[:downloaded + 1])["at"], 2)

    def test_the_terminal_gets_no_extra_lines(self):
        self.assertFalse([line for line in self.lines("") if line.startswith("Download ")])


class PackageForTheDeviceTests(unittest.TestCase):
    """An older firmware may have the earlier flash layout: the page then needs and downloads that layout's package."""

    def state(self, version, cached_sizes=()):
        def found(wanted, version=None, prerelease=False):
            return Path("x.zip") if wanted.app_slot_size in cached_sizes else None

        with mock.patch.object(webdata.firmware, "zip_for_layout", found), \
                mock.patch.object(webdata.firmware, "cached_zip", lambda *a, **k: Path("x.zip")):
            return webdata.package_state(profile.load_profile("RGBCCTBulbG3"), version)

    def test_old_firmware_needs_the_old_layout(self):
        old, new = (v.app_slot_size for v in profile.load_profile("RGBCCTBulbG3").variants())
        self.assertEqual(self.state("1.8.99-rgbcctbulbg3prod3", [new]), (False, "1.8.99"))
        self.assertEqual(self.state("1.8.99", [old]), (True, "1.8.99"))

    def test_new_firmware_takes_the_newest_package(self):
        old, new = (v.app_slot_size for v in profile.load_profile("RGBCCTBulbG3").variants())
        self.assertEqual(self.state("2.2.1", [old]), (False, None))
        self.assertEqual(self.state("2.2.1", [new]), (True, None))

    def test_without_a_version_any_package_counts(self):
        self.assertEqual(self.state(""), (True, None))
        self.assertEqual(self.state("?"), (True, None))

    def test_only_the_chosen_model_is_looked_at(self):
        rows = {r["name"]: r for r in webdata.profiles("RGBCCTBulbG3", "1.8.99")}
        self.assertEqual(rows["RGBCCTBulbG3"]["from_version"], "1.8.99")
        self.assertIsNone(rows["DuoBulbG3"]["from_version"])


class RealMessagesTests(unittest.TestCase):
    """The page reads the check from what `send` says: run the real sender, so a reworded message cannot go unnoticed."""

    def check(self, official=True, **fake):
        with tempfile.TemporaryDirectory() as tmp:
            package = made_up_package(Path(tmp))
            shelly = FakeShelly(**{"ver": profile.load_profile("DuoBulbG3").variants()[-1].layout_since, **fake})      # a firmware with the profile's layout
            self.addCleanup(shelly.addCleanup)
            log, failed = [], ""
            try:
                with made_up_official(Path(tmp)) if official else mock.patch.object(sender, "official_zip_for", return_value=None):
                    sender.send(profile.load_profile("DuoBulbG3"), package, shelly.addr, port=0, dry_run=True, out=log.append,
                                level=sender.Level.normal, timeout=10, sleep=lambda seconds: None)
                passed = True
            except Exception as e:                      # the same text the job prints as "Error: ..."
                log.append(f"Error: {e}")
                passed, failed = False, getattr(e, "cause", "")      # what the job reports beside that text
        return webview.check_rows(log, True, passed, failed), log

    def test_a_passing_check_marks_the_rows_it_reached(self):
        rows, log = self.check(reach="ok")
        self.assertEqual([r["state"] for r in rows][:3], ["ok", "ok", "ok"], log)
        self.assertEqual(rows[4]["state"], "ok", log)

    def test_a_device_that_cannot_reach_this_pc_fails_the_reach_row(self):
        rows, log = self.check(reach="blocked")
        self.assertEqual(rows[4]["state"], "bad", log)

    def test_no_official_package_to_compare_with_fails_the_package_row(self):
        rows, log = self.check(official=False, reach="ok")
        self.assertEqual([r["state"] for r in rows], ["ok", "ok", "bad", "", ""], log)

    def test_an_old_firmware_fails_the_layout_row(self):
        rows, log = self.check(ver="2.0.1")
        self.assertEqual([r["state"] for r in rows][:2], ["ok", "bad"], log)

    def test_the_wrong_device_fails_the_first_row(self):
        rows, log = self.check(app="S1G3")
        self.assertEqual(rows[0]["state"], "bad", log)

    def test_a_device_with_a_password_fails_the_first_row(self):
        rows, log = self.check(auth_en=True)
        self.assertEqual(rows[0]["state"], "bad", log)


class NamesTests(unittest.TestCase):
    def test_windows_device_names_are_no_file_names(self):
        self.assertEqual(webdata.safe_name("nul.bin", "app"), "upload.bin")
        self.assertEqual(webdata.safe_name("COM1.zip", "zip"), "upload.zip")
        self.assertEqual(webdata.safe_name("my-build.bin", "app"), "my-build.bin")
        with self.assertRaises(ValueError):
            webdata.start_skeleton("PlugSG3", str(Path(tempfile.gettempdir())), "con")


if __name__ == "__main__":
    unittest.main()
