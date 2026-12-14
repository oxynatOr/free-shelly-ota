"""Host-side tests for tools/make_stock_pkg.py with a made-up stock folder."""
import hashlib
import json
import os
import subprocess
import sys
import zipfile

TOOL = os.path.join(os.path.dirname(__file__), "..", "tools", "make_stock_pkg.py")


def stock_dir(tmp_path, boot_sha=None):
    d = tmp_path / "stock"
    d.mkdir()
    rboot, app = b"R" * 64, b"A" * 64
    (d / "rboot.bin").write_bytes(rboot)
    (d / "switch1.bin").write_bytes(app)
    parts = {"boot": {"src": "rboot.bin", "cs_sha1": boot_sha or hashlib.sha1(rboot).hexdigest(), "update": False},
             "fw": {"src": "switch1.bin"}}
    (d / "manifest.json").write_text(json.dumps({"build_id": "stock/1", "parts": parts}))
    (tmp_path / "image.bin").write_bytes(b"E" * 32)
    return d


def run(tmp_path, *args):
    return subprocess.run([sys.executable, TOOL, str(tmp_path / "stock"), "--out", str(tmp_path / "out.zip"), *args],
                          capture_output=True, text=True)


def boot_of(tmp_path):
    with zipfile.ZipFile(tmp_path / "out.zip") as z:
        return json.loads(z.read("manifest.json"))["parts"]["boot"], z.read("rboot.bin")


def test_boot_part_stays_off_by_default(tmp_path):
    stock_dir(tmp_path)
    assert run(tmp_path, "--image", str(tmp_path / "image.bin")).returncode == 0
    assert boot_of(tmp_path)[0]["update"] is False


def test_write_boot(tmp_path):
    stock_dir(tmp_path)
    r = run(tmp_path, "--image", str(tmp_path / "image.bin"), "--write-boot")
    assert r.returncode == 0 and "rewrites the bootloader" in r.stdout
    boot, data = boot_of(tmp_path)
    assert boot["update"] is True and data == b"R" * 64


def test_write_boot_refused(tmp_path):
    stock_dir(tmp_path, boot_sha="0" * 40)
    assert run(tmp_path, "--image", str(tmp_path / "image.bin"), "--write-boot").returncode != 0  # damaged rboot.bin
    assert run(tmp_path, "--flip", "--write-boot").returncode != 0
    assert not (tmp_path / "out.zip").exists()
