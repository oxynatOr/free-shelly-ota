"""Factory calibration of the energy meter, read from a flash dump.

Shelly stores it as JSON in the `shelly` partition: {"factory": {"calib": {"done": ..., "scales0": {...}}}}. The same JSON in a saved
log works too (the lambda on the Plug S Gen3 device page prints it). Only the `calib` object is taken: the rest of a dump holds Wi-Fi
credentials and keys and is never printed.

The conversion, reference = 10^11 / scale, was found by pdvalck (issue #197). It is checked for ESPHome's `bl0942` only.
"""
from __future__ import annotations

import json
import re

_START = re.compile(rb'\{\s*"factory"\s*:\s*\{\s*"calib"\s*:')
_MAX_LEN = 4096
FACTOR = 1e11
REFERENCES = (("voltage_reference", "voltage_scale"), ("current_reference", "current_scale"), ("power_reference", "apower_scale"))


def find_calibration(data: bytes) -> list[dict[str, dict[str, float]]]:
    """Every distinct calibration in `data`, in file order, each as {"scales0": {...}, ...}."""
    found: list[dict[str, dict[str, float]]] = []
    for match in _START.finditer(data):
        text = data[match.start():match.start() + _MAX_LEN].decode("utf-8", "replace")
        try:
            calib = json.JSONDecoder().raw_decode(text)[0]["factory"]["calib"]
            channels = {key: value for key, value in calib.items() if re.fullmatch(r"scales\d+", key) and isinstance(value, dict)}
        except (ValueError, KeyError, TypeError, AttributeError):
            continue
        if channels and channels not in found:
            found.append(channels)
    return found


def references(scales: dict) -> dict[str, float]:
    """ESPHome's bl0942 references for one channel. A missing or zero scale is left out."""
    out = {}
    for reference, scale in REFERENCES:
        value = scales.get(scale)
        if isinstance(value, (int, float)) and value > 0:
            out[reference] = FACTOR / value
    return out


def report(channels: dict[str, dict]) -> str:
    """YAML text with the references of every channel."""
    lines = ["# Factory calibration as ESPHome bl0942 references (10^11 / scale). Checked on the Plug S Gen3, Plug M Gen3 and Plug PM Gen3 only.",
             "# Leave energy_reference unset: ESPHome derives it from power_reference. The values belong to this one unit.",
             "sensor:"]
    for name in sorted(channels, key=lambda key: int(key[6:])):
        refs = references(channels[name])
        if not refs:
            lines.append(f"# {name}: no voltage, current or power scale")
            continue
        lines += [f"  # {name}", "  - platform: bl0942"]
        lines += [f"    {reference}: {value:.2f}" for reference, value in refs.items()]
    return "\n".join(lines) + "\n"
