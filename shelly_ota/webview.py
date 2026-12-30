"""What the page of `ota.py web` shows of a `send` run: the rows of the check and the phase of the flash.

Made from the events `send` reports (webjob.Events), never from the words of its messages, so nothing is claimed that the
run did not report: a row the run never reached stays open, and without the device's log there is no confirmation (the percentage is then how far the ZIP has been sent).
"""

from __future__ import annotations

ACTIONS = ("check", "flash", "restore")
ROWS = ("device", "layout", "package", "slot", "reach")          # the order in which send looks at them

# OtaError.cause -> the row that failed
_FAILED_ROW = {"slot": "slot", "layout": "layout", "reach": "reach", "port": "reach", "device": "device", "package": "package",
               "tasmota_slot0": "slot", "slot_unread": "slot"}


def check_rows(events: dict, done: bool, passed: bool, failed: str = "") -> list[dict]:
    """[{key, state, note}] with state "ok", "warn", "bad", "skip" (not needed) or "" (not looked at)."""
    said = events["rows"]
    state = {row: said.get(row, {}).get("state", "") for row in ROWS}
    if done and passed:
        for row in ROWS:
            state[row] = state[row] or ("skip" if row == "slot" else "ok")
    elif done:
        bad = _FAILED_ROW.get(failed)
        if bad:
            before = True
            for row in ROWS:
                if row == bad:
                    state[row], before = "bad", False
                elif before:
                    state[row] = state[row] or ("skip" if row == "slot" else "ok")
                else:
                    state[row] = ""
    return [{"key": row, "state": state[row], "note": said.get(row, {}).get("note", "")} for row in ROWS]


def flash_phase(events: dict) -> dict:
    """at: 0 waiting for the device, 1 it downloads and writes, 2 it has the package and installs.
    percent: from the device's log, else of the ZIP sent, else None. confirmed: the device said that the update succeeded."""
    percent, downloaded, confirmed = events["percent"], events["downloaded"], events["confirmed"]
    at = 2 if confirmed or (downloaded and (percent is None or percent >= 100)) else 1 if downloaded or percent is not None else 0
    return {"at": at, "percent": percent, "confirmed": confirmed}


def view(action: str, events: dict, done: bool, passed: bool, failed: str = "") -> dict:
    if action == "check":
        return {"rows": check_rows(events, done, passed, failed)}
    return flash_phase(events)
