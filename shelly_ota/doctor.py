"""`ota.py doctor`: what this PC has for the tool, and what to do about what is missing. It only looks, it installs nothing."""

from __future__ import annotations

import importlib.metadata
import importlib.util
import platform
import shutil
from typing import Callable, NamedTuple

from . import compile as compile_
from . import firmware

OK, MISSING, NOTE = "OK", "MISSING", "NOTE"


class Row(NamedTuple):
    state: str
    name: str
    text: str


def _version(distribution: str) -> str:
    try:
        return importlib.metadata.version(distribution)
    except importlib.metadata.PackageNotFoundError:
        return "installed"


def compiler_row(which: Callable[[str], str | None] = shutil.which, docker_running: Callable[[], bool] = compile_.docker_running) -> Row:
    """ESPHome or Docker: only `build --compile` and *Compile my YAML* need one."""
    name = "Compiler"
    if which("esphome"):
        return Row(OK, name, "the esphome command is there")
    if not which("docker"):
        return Row(NOTE, name, "neither esphome nor Docker was found. Only needed to compile here; builds made elsewhere work "
                               "without it. " + compile_._install_hint() + ".")
    if not docker_running():
        return Row(NOTE, name, "Docker is installed but not running. Start it before you compile.")
    return Row(OK, name, "Docker is installed and running")


def check(find_spec: Callable = importlib.util.find_spec, which: Callable[[str], str | None] = shutil.which,
          docker_running: Callable[[], bool] = compile_.docker_running, fw_dir=firmware.FW_DIR, *, web: bool = False) -> list[Row]:
    """web: for the start page of `ota.py web`, which offers the download itself and shows no folder of this PC."""
    rows = [Row(OK, "Python", platform.python_version()),                  # an older one never gets here (startcheck)
            Row(OK, "PyYAML", _version("PyYAML")),
            compiler_row(which, docker_running)]
    if find_spec("bleak") is None:
        rows.append(Row(NOTE, "bleak", "not installed. Only needed for the ble command (Wi-Fi over Bluetooth): "
                                       "pip install -r requirements-ble.txt"))
    else:
        rows.append(Row(OK, "bleak", _version("bleak")))
    packages = len(list(fw_dir.glob("*/*/*.zip")))
    if packages:
        rows.append(Row(OK, "Shelly packages", f"{packages} cached" + ("" if web else f" in {fw_dir}")))
    else:
        how = "Step 2 offers the download" if web else "Get one with `python ota.py fetch <Device>`"
        rows.append(Row(NOTE, "Shelly packages", f"none cached yet. {how} while you have internet."))
    return rows


def report(rows: list[Row]) -> list[str]:
    width = max(len(row.name) for row in rows)
    return [f"{row.state:<8} {row.name:<{width}}  {row.text}" for row in rows]
