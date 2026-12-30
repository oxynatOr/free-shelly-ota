import subprocess
import tempfile
import unittest
from pathlib import Path

from shelly_ota import compile_tasmota as ct
from shelly_ota.compile import CompileError


class Done:
    def __init__(self, code=0):
        self.returncode = code


class CommandTests(unittest.TestCase):
    def test_build_mounts_project_read_only_and_names_environment(self):
        cmd = ct.build_command("tasmota32c6", Path("proj"), uid_gid=(1000, 1000))
        self.assertEqual(cmd[:3], ["docker", "run", "--rm"])
        self.assertTrue(any(a.endswith(":/project:ro") for a in cmd))
        self.assertIn(f"{ct.CACHE_VOLUME}:/tasmota", cmd)
        self.assertEqual(cmd[-4:], ["pio", "run", "-e", "tasmota32c6"])
        self.assertIn("HOST_UID=1000", cmd)

    def test_the_object_cache_stays_inside_the_build_container(self):
        cmd = ct.build_command("tasmota32c6", Path("proj"))
        self.assertIn("PLATFORMIO_BUILD_CACHE_DIR=/tmp/pio-build-cache", cmd)

    def test_cleanup_removes_what_can_hold_the_passwords_and_keeps_source_and_toolchain(self):
        script = ct.cleanup_command()[-1]
        for gone in ("user_config_override.h", ".pio/build", "build_output", "tasmota_defines_for_berry.h", "/.cache"):
            self.assertIn(gone, script)
        self.assertNotIn(".pio-core", script)
        self.assertNotIn("rm -rf /tasmota ", script + " ")

    def test_prepare_pins_the_tag(self):
        cmd = ct.prepare_command(Path("proj"), tag="v15.0.1")
        self.assertIn("--branch v15.0.1", cmd[-1])

    def test_copy_back_writes_into_the_project(self):
        cmd = ct.copy_back_command(Path("proj"), "tasmota32c6")
        self.assertFalse(any(a.endswith(":ro") for a in cmd))
        self.assertIn(".tasmota/tasmota32c6", cmd[-1])


class CompileTests(unittest.TestCase):
    def test_no_docker(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(CompileError):
                ct.compile_tasmota(Path(d), "tasmota32c6", which=lambda _: None)

    def test_docker_not_running(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(CompileError) as e:
                ct.compile_tasmota(Path(d), "tasmota32c6", which=lambda _: "docker", run=lambda *a, **k: Done(1))
            self.assertIn("not running", str(e.exception))

    def test_runs_three_steps_and_finds_the_binary(self):
        with tempfile.TemporaryDirectory() as d:
            calls = []

            def run(cmd, **kw):
                calls.append(cmd)
                if cmd[:2] == ["docker", "info"]:
                    return Done(0)
                if len(calls) == 5:   # after copy back
                    out = Path(d) / ".tasmota" / "tasmota32c6"
                    out.mkdir(parents=True)
                    (out / "firmware.bin").write_bytes(b"\xe9")
                return Done(0)

            result = ct.compile_tasmota(Path(d), "tasmota32c6", which=lambda _: "docker", run=run)
            self.assertEqual(len(calls), 6)   # info, image inspect, prepare, build, copy back, cleanup
            self.assertIn("rm -rf", calls[-1][-1])
            self.assertEqual(result.app.name, "firmware.bin")
            self.assertIsNone(result.bootloader)

    def test_missing_image_is_built_once(self):
        with tempfile.TemporaryDirectory() as d:
            calls = []

            def run(cmd, **kw):
                calls.append(cmd)
                return Done(1 if cmd[:3] == ["docker", "image", "inspect"] else 0)
            ct.ensure_image(ct.DEFAULT_IMAGE, run)
            self.assertEqual(calls[-1][:3], ["docker", "build", "-t"])
            with self.assertRaises(CompileError):
                ct.ensure_image("someone/else:1", run)

    def test_a_failed_build_is_cleaned_up_too(self):
        with tempfile.TemporaryDirectory() as d:
            calls = []

            def run(cmd, **kw):
                calls.append(cmd)
                return Done(1 if "pio" in cmd else 0)

            with self.assertRaises(CompileError):
                ct.compile_tasmota(Path(d), "tasmota32c6", which=lambda _: "docker", run=run)
            self.assertIn("rm -rf", calls[-1][-1])

    def test_failed_build(self):
        with tempfile.TemporaryDirectory() as d:
            def run(cmd, **kw):
                return Done(0 if cmd[1] == "info" else 2)
            with self.assertRaises(CompileError):
                ct.compile_tasmota(Path(d), "tasmota32c6", which=lambda _: "docker", run=run)


if __name__ == "__main__":
    unittest.main()
