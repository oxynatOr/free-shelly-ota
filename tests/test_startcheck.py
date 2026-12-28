"""Run from ShellyOTA/: python -m unittest discover tests

The start check of ota.py (old Python, missing PyYAML) and `ota.py doctor`.
"""

import ast
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from shelly_ota import doctor, startcheck  # noqa: E402

FOUND = object()


class StartCheckTests(unittest.TestCase):
    def test_nothing_to_say_here(self):
        self.assertIsNone(startcheck.problem())

    def test_an_old_python_gets_a_sentence(self):
        text = startcheck.problem((3, 9, 7))
        self.assertIn("Python 3.10 or newer is needed, this is 3.9.7", text)
        self.assertIn("python.org/downloads", text)

    def test_missing_pyyaml_names_the_command(self):
        text = startcheck.problem(find_spec=lambda name: None)
        self.assertIn("PyYAML is missing", text)
        self.assertIn("-m pip install -r", text)
        self.assertIn("requirements.txt", text)

    def test_without_pyyaml_ota_py_ends_with_the_sentence_not_a_traceback(self):
        with tempfile.TemporaryDirectory() as tmp:
            hide = Path(tmp) / "hide.py"           # runs ota.py as if PyYAML were not installed
            hide.write_text("import importlib.util, runpy, sys\n"
                            "real = importlib.util.find_spec\n"
                            "importlib.util.find_spec = lambda name, *a: None if name == 'yaml' else real(name, *a)\n"
                            f"sys.path.insert(0, {str(ROOT)!r})\n"
                            f"runpy.run_path({str(ROOT / 'ota.py')!r}, run_name='__main__')\n", encoding="utf-8")
            done = subprocess.run([sys.executable, str(hide), "list"], capture_output=True, text=True, timeout=60)
        self.assertEqual(done.returncode, 1)
        self.assertIn("PyYAML is missing", done.stderr)
        self.assertNotIn("Traceback", done.stderr)

    def test_an_old_python_can_read_the_files_up_to_the_check(self):
        for path in (ROOT / "ota.py", ROOT / "shelly_ota" / "__init__.py", ROOT / "shelly_ota" / "startcheck.py"):
            ast.parse(path.read_text(encoding="utf-8"), feature_version=(3, 8))


class DoctorTests(unittest.TestCase):
    def test_compiler(self):
        row = doctor.compiler_row(which=lambda name: "x" if name == "esphome" else None)
        self.assertEqual(row.state, doctor.OK)
        row = doctor.compiler_row(which=lambda name: None)
        self.assertEqual(row.state, doctor.NOTE)
        self.assertIn("neither esphome nor Docker", row.text)
        docker = {"which": lambda name: "x" if name == "docker" else None}
        self.assertIn("not running", doctor.compiler_row(docker_running=lambda: False, **docker).text)
        self.assertEqual(doctor.compiler_row(docker_running=lambda: True, **docker).state, doctor.OK)

    def test_empty_pc_and_a_cached_package(self):
        with tempfile.TemporaryDirectory() as tmp:
            empty = doctor.check(find_spec=lambda name: None, which=lambda name: None, fw_dir=Path(tmp))
            self.assertEqual({r.name: r.state for r in empty},
                             {"Python": "OK", "PyYAML": "OK", "Compiler": "NOTE", "bleak": "NOTE", "Shelly packages": "NOTE"})
            (Path(tmp) / "PlugMG3" / "1.0.0").mkdir(parents=True)
            (Path(tmp) / "PlugMG3" / "1.0.0" / "PlugMG3.zip").write_bytes(b"x")
            rows = doctor.check(which=lambda name: "x", fw_dir=Path(tmp))
        self.assertIn("1 cached", rows[-1].text)
        self.assertEqual(len(doctor.report(rows)), len(rows))


if __name__ == "__main__":
    unittest.main()
