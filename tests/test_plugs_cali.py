"""experimental/gen1/plugs-cali.yaml: the calibration must survive a power cut (#47). Run from ShellyOTA/:
python -m unittest tests.test_plugs_cali"""
import re
import unittest
from pathlib import Path

import yaml

PACKAGE = Path(__file__).resolve().parent.parent / "experimental" / "gen1" / "plugs-cali.yaml"
SETTINGS = {"Cal Scale Voltage", "Cal Scale Current", "Cal Scale Power", "Cal Idle Power", "Cal Idle Current", "Cal Max Deviation"}


class _Loader(yaml.SafeLoader):
    pass


_Loader.add_multi_constructor("!", lambda loader, suffix, node: loader.construct_scalar(node))


class CalibrationStorage(unittest.TestCase):
    def setUp(self):
        self.text = PACKAGE.read_text(encoding="utf-8")
        self.cfg = yaml.load(self.text, Loader=_Loader)  # noqa: S506 (a SafeLoader)
        self.numbers = {n["name"]: n for n in self.cfg["number"]}
        self.in_flash = {g["id"] for g in self.cfg["globals"] if g.get("restore_value") and g.get("storage") == "flash"}

    def test_no_number_relies_on_restore_value(self):
        # on the ESP8266 it is RTC memory unless restore_from_flash is on
        self.assertEqual([], [n for n, c in self.numbers.items() if c.get("restore_value")])

    def test_every_setting_shows_and_sets_a_value_in_flash(self):
        used = set()
        for name in SETTINGS:
            number = self.numbers[name]
            with self.subTest(name):
                saved = re.fullmatch(r"return id\((\w+)\);", number["lambda"])[1]
                self.assertIn(saved, self.in_flash)
                action = number["set_action"][0]["lambda"]
                self.assertIn(f"id({saved}) = x;", action)
                self.assertIn(f"id({number['id']}).publish_state(x);", action)
                used.add(saved)
        self.assertEqual(used, self.in_flash)  # one each, and nothing else is written to flash

    def test_the_calibrate_buttons_save_the_new_scale(self):
        run = next(s for s in self.cfg["script"] if s["id"] == "cal_run")["then"][0]["lambda"]
        self.assertIn("n->make_call().set_value(new_scale).perform();", run)
        self.assertNotIn("n->publish_state", run)  # it shows the value but does not run set_action

    def test_flash_is_not_switched_on_for_every_saved_value(self):
        self.assertNotIn("esp8266", self.cfg)
        self.assertEqual("2026.11.0", self.cfg["esphome"]["min_version"])  # first version with `storage:`


if __name__ == "__main__":
    unittest.main()
