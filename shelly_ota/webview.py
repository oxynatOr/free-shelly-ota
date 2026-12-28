"""What the page of `ota.py web` shows of a `send` run: the rows of the check and the phase of the flash.

Read from the messages `send` prints, so nothing is claimed that the run did not say: a row the run never reached stays
open, and without the device's log there is no confirmation (the percentage is then how far the ZIP has been sent).
"""

from __future__ import annotations

import re

ACTIONS = ("check", "flash", "restore")
ROWS = ("device", "layout", "package", "slot", "reach")          # the order in which send looks at them

_PERCENT = re.compile(r"\s*(?:Update|Download)\D{0,12}?(\d{1,3}) ?%")
# a part of an error message -> the row that failed
_FAILURES = (
    ("would write to slot", "slot"),
    ("The installer writes to slot 0, so Tasmota", "slot"),
    ("--slot-swap needs the update target slot", "slot"),
    ("has the old flash layout", "layout"),
    ("cannot reach this PC", "reach"),
    ("Cannot start the web server", "reach"),
    ("Device reports app", "device"),
    ("has a password set", "device"),
    ("requires a password", "device"),
    ("No answer from the Shelly", "device"),
    ("KEEPS SHELLY'S BOOTLOADER", "package"),
    ("PACKAGE IN THE CACHE to compare", "package"),
)


def check_rows(lines: list[str], done: bool, passed: bool) -> list[dict]:
    """[{key, state}] with state "ok", "warn", "bad", "skip" (not needed) or "" (not looked at)."""
    text = "\n".join(lines)
    state = dict.fromkeys(ROWS, "")
    if "ZIP: " in text:
        state["device"] = state["layout"] = "ok"
    if "WARNING: The device runs Shelly" in text:
        state["layout"] = "warn"
    if "Update target slot: 0" in text:
        state["package"] = state["slot"] = "ok"
    elif "--slot-swap: the installer will write to slot" in text or "--slot-swap: nothing to swap" in text:
        state["package"] = state["slot"] = "ok"
    elif "update target slot could not be read" in text or "does not reveal the update target slot" in text:
        state["package"], state["slot"] = "ok", "warn"
    error = text[text.find("Error:"):] if "Error:" in text else ""
    if done and passed:
        for row in ROWS:
            state[row] = state[row] or ("skip" if row == "slot" else "ok")
        if "could not check whether the device can reach" in text:
            state["reach"] = "warn"
    elif done:
        bad = next((row for part, row in _FAILURES if part in error), None)
        if bad:
            before = True
            for row in ROWS:
                if row == bad:
                    state[row], before = "bad", False
                elif before:
                    state[row] = state[row] or ("skip" if row == "slot" else "ok")
                else:
                    state[row] = ""
    return [{"key": row, "state": state[row]} for row in ROWS]


def flash_phase(lines: list[str]) -> dict:
    """at: 0 waiting for the device, 1 it downloads and writes, 2 it has the package and installs.
    percent: from the device's log, else of the ZIP sent, else None. confirmed: the device said that the update succeeded."""
    percent, downloaded, confirmed = None, False, False
    for line in lines:
        m = _PERCENT.match(line)
        if m:
            percent = min(100, int(m[1]))
        downloaded = downloaded or "downloaded the ZIP" in line
        confirmed = confirmed or "the device confirmed it" in line
    at = 2 if confirmed or (downloaded and (percent is None or percent >= 100)) else 1 if downloaded or percent is not None else 0
    return {"at": at, "percent": percent, "confirmed": confirmed}


def view(action: str, lines: list[str], done: bool, passed: bool) -> dict:
    if action == "check":
        return {"rows": check_rows(lines, done, passed)}
    return flash_phase(lines)
