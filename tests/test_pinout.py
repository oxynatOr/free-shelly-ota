"""Pinout files are valid and the device pages carry exactly the generated tables."""

import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import ota  # noqa: E402
from shelly_ota import builder, pinout, profile  # noqa: E402

RELAY = "- {type: relay, gpio: 4, status: confirmed}\n"


class PinoutTests(unittest.TestCase):
    def _load(self, parts: str, source: str = "test", platform: str = "esp32c3") -> dict:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "X.yaml"
            path.write_text(f"source: '{source}'\nparts:\n{parts}", encoding="utf-8")
            return pinout.load(path, platform)

    def test_the_shipped_files_are_valid_and_the_pages_are_up_to_date(self):
        self.assertTrue(list(pinout.PINOUT_DIR.glob("*.yaml")))
        self.assertEqual(pinout.run(), [])

    def test_a_pin_that_is_not_confirmed_says_so(self):
        table = pinout.table(self._load("- {type: relay, gpio: 4, status: not_confirmed}\n"))
        self.assertIn("| Relay | GPIO4 | ![not confirmed](../assets/badges/pin-not-confirmed.svg) |", table)

    def test_every_status_has_a_badge_file_that_is_up_to_date(self):
        self.assertEqual(set(pinout.BADGES), set(pinout.STATUSES))
        for status in pinout.STATUSES:
            with self.subTest(status):
                path = pinout.BADGE_DIR / pinout.badge_file(status)
                self.assertEqual(path.read_bytes().decode("utf-8").replace("\r\n", "\n"), pinout.badge_svg(status))
                self.assertIn(f"<title>{pinout.BADGES[status][0]}</title>", pinout.badge_svg(status))

    def test_a_missing_or_stale_badge_is_reported_and_fixed_by_write(self):
        def badge_problems():
            return [f for f in pinout.run() if "badge" in f]

        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(pinout, "BADGE_DIR", Path(tmp)):
            self.assertEqual(len(badge_problems()), len(pinout.BADGES))
            pinout.run(write=True)
            self.assertEqual(badge_problems(), [])
            (Path(tmp) / pinout.badge_file("confirmed")).write_text("old", encoding="utf-8")
            self.assertEqual(len(badge_problems()), 1)

    def test_uart_pins_are_named_from_the_esp_side(self):
        table = pinout.table(self._load("- {type: bl0942, rx: 6, tx: 7, status: confirmed}\n"))
        self.assertIn("ESP **RX GPIO6**, ESP **TX GPIO7**", table)

    def test_bad_files_are_refused(self):
        bad = {
            "unknown type": "- {type: realy, gpio: 4, status: confirmed}\n",
            "no status": "- {type: relay, gpio: 4}\n",
            "unknown key": "- {type: relay, gpio: 4, status: confirmed, invertd: true}\n",
            "gpio the chip does not have": "- {type: relay, gpio: 22, status: confirmed}\n",
            "gpio as text": "- {type: relay, gpio: GPIO4, status: confirmed}\n",
            "gpio used twice": RELAY + "- {type: button, gpio: 4, status: confirmed}\n",
        }
        for label, parts in bad.items():
            with self.subTest(label), self.assertRaises(pinout.PinoutError):
                self._load(parts)
        with self.assertRaises(pinout.PinoutError):
            self._load(RELAY, source="")

    def test_a_page_without_markers_is_refused(self):
        with self.assertRaises(pinout.PinoutError):
            pinout.render_page("## Pins\n", "X", self._load(RELAY))

    def _skeleton(self, name: str) -> str:
        device = profile.load_profile(name)
        return pinout.skeleton(device, pinout.load(pinout.PINOUT_DIR / f"{name}.yaml", device.platform))

    def test_the_skeleton_has_what_build_and_a_later_ota_need(self):
        for path in pinout.PINOUT_DIR.glob("*.yaml"):
            with self.subTest(path.stem):
                text = self._skeleton(path.stem)
                device = profile.load_profile(path.stem)
                self.assertIn(f"partitions: {device.csv_name}\n", text)
                self.assertIn(f'CONFIG_PARTITION_TABLE_OFFSET: "0x{device.pt_offset:x}"', text)
                self.assertIn("enable_ota_rollback: false", text)
                self.assertIn("ota:\n  - platform: esphome\n    allow_partition_access: true", text)
                parts = pinout.load(path, device.platform)["parts"]
                if any(p["type"] == "relay" and p["status"] == "confirmed" for p in parts):
                    self.assertIn("restore_mode: ALWAYS_OFF", text)

    def test_the_skeleton_releases_the_pad_hold(self):
        self.assertIn("gpio_hold_dis(GPIO_NUM_5);", self._skeleton("S1G4"))

    def test_an_unconfirmed_pin_is_only_a_comment(self):
        data = self._load("- {type: relay, gpio: 4, status: not_confirmed}\n")
        text = pinout.skeleton(profile.load_profile("PlugSG3"), data)
        self.assertIn("# NOT CONFIRMED", text)
        self.assertNotIn("\nswitch:", text)

    def _run(self, *argv) -> str:
        out = io.StringIO()
        args = ota.build_parser().parse_args(["config", *argv])
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            args.func(args)
        return out.getvalue()

    def test_the_command_prints_only_the_config(self):
        self.assertEqual(self._run("PlugSG3"), self._skeleton("PlugSG3"))

    def test_the_command_does_not_overwrite_a_config_without_force(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "mine.yaml"
            target.write_text("mine", encoding="utf-8")
            with self.assertRaises(builder.OtaError):
                self._run("PlugSG3", "-o", str(target))
            self.assertEqual(target.read_text(encoding="utf-8"), "mine")
            self._run("PlugSG3", "-o", str(target), "--force")
            self.assertEqual(target.read_text(encoding="utf-8"), self._skeleton("PlugSG3"))

    def test_a_device_without_a_pinout_says_which_have_one(self):
        with self.assertRaisesRegex(profile.ProfileError, "there is one for: .*PlugSG3"):
            self._run("HTG3")


if __name__ == "__main__":
    unittest.main()
