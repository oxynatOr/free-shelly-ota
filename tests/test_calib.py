import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

import ota
from shelly_ota import calib

# the values pdvalck reported in issue #197
SCALES = {"voltage_scale": 7059883.1105146, "current_scale": 400523.837390093, "apower_scale": 180799500.888092,
          "aenergy_scale": 21064668604.8036, "current_gain": 0}


def blob(scales=SCALES) -> bytes:
    return json.dumps({"factory": {"calib": {"done": True, "scales0": scales}}}).encode()


class CalibTests(unittest.TestCase):
    def test_found_in_a_dump_between_erased_flash_and_secrets(self):
        data = b'{"wifi": "secret"}' + b"\xff" * 5000 + blob() + b"\xff" * 100
        self.assertEqual(calib.find_calibration(data), [{"scales0": SCALES}])

    def test_found_in_a_log_line(self):
        data = b"[12:00:00][I][calib:042]: " + blob() + b"\x1b[0m\n"
        self.assertEqual(calib.find_calibration(data), [{"scales0": SCALES}])

    def test_references(self):
        refs = calib.references(SCALES)
        self.assertAlmostEqual(refs["voltage_reference"], 14164.54, places=2)
        self.assertAlmostEqual(refs["current_reference"], 249673.03, places=2)
        self.assertAlmostEqual(refs["power_reference"], 553.10, places=2)

    def test_broken_or_missing_json_is_skipped(self):
        self.assertEqual(calib.find_calibration(blob()[:60]), [])
        self.assertEqual(calib.find_calibration(b"\xff" * 100), [])
        self.assertEqual(calib.references({"voltage_scale": 0}), {})

    def test_command_prints_only_the_references(self):
        with tempfile.TemporaryDirectory() as tmp:
            dump = Path(tmp) / "dump.bin"
            dump.write_bytes(b"wifi-password-123" + blob())
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                args = ota.build_parser().parse_args(["calib", str(dump)])
                args.func(args)
        self.assertIn("voltage_reference: 14164.54", out.getvalue())
        self.assertNotIn("wifi-password-123", out.getvalue())


if __name__ == "__main__":
    unittest.main()
