"""Pinouts as data: pinouts/<Profile>.yaml is the one source for the pin table of a device page.

Kept apart from devices/<Profile>.yaml on purpose: a corrected pin changes nothing in the OTA package, so it must not raise the
profile revision.

    python -m shelly_ota.pinout            # check: files valid, device pages up to date
    python -m shelly_ota.pinout --write    # rewrite the tables between the markers

The ESPHome skeleton made from the same files is `python ota.py config <Profile>`.
"""

import sys
from pathlib import Path

import yaml

from shelly_ota import profile
from shelly_ota.skeleton import skeleton

PINOUT_DIR = profile.MODULE_DIR / "pinouts"
PAGE_DIR = profile.MODULE_DIR / "docs" / "devices"
START = "<!-- pinout:start, generated from pinouts/{name}.yaml, edit there -->"
END = "<!-- pinout:end -->"
STATUSES = ("confirmed", "not_confirmed")   # confirmed = tried on the real device
GPIOS = {"esp32": range(0, 40), "esp32c3": range(0, 22), "esp32c6": range(0, 31)}

# type: (label, pin keys, optional keys)
PARTS = {
    "relay": ("Relay", ("gpio",), ()),
    "switch_input": ("Switch input (SW)", ("gpio",), ()),
    "button": ("Button", ("gpio",), ("inverted", "pullup")),
    "status_led": ("Status LED", ("gpio",), ("inverted", "color")),
    "led_strip": ("LED: addressable", ("gpio",), ("chipset", "count")),
    "led_rgb": ("RGB LED", ("red", "green", "blue"), ("inverted",)),
    "ntc": ("Internal temperature (NTC)", ("gpio",), ("beta", "ohm")),
    "bl0942": ("BL0942 power meter", ("rx", "tx"), ("baud",)),     # rx / tx as seen by the ESP
    "bl0942_cf": ("BL0942 CF/ZX pin", ("gpio",), ()),
}
COMMON = ("type", "status", "note", "name")


class PinoutError(ValueError):
    pass


def load(path: Path, platform: str) -> dict:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    where = path.name
    if not isinstance(data, dict) or set(data) - {"source", "parts", "pad_hold"}:
        raise PinoutError(f"{where}: expected the keys 'source', 'parts' and optionally 'pad_hold'")
    hold = data.get("pad_hold", [])
    if not isinstance(hold, list) or any(type(g) is not int or g not in GPIOS[platform] for g in hold):
        raise PinoutError(f"{where}: 'pad_hold' must be a list of GPIOs of the {platform}")
    if not str(data.get("source") or "").strip():
        raise PinoutError(f"{where}: 'source' is empty, say how the pins are known")
    if not data.get("parts"):
        raise PinoutError(f"{where}: no parts")
    used = {}
    for part in data["parts"]:
        kind = part.get("type")
        if kind not in PARTS:
            raise PinoutError(f"{where}: unknown type {kind!r}")
        _, pin_keys, optional = PARTS[kind]
        unknown = set(part) - set(COMMON) - set(pin_keys) - set(optional)
        if unknown:
            raise PinoutError(f"{where}: {kind}: unknown keys {sorted(unknown)}")
        if part.get("status") not in STATUSES:
            raise PinoutError(f"{where}: {kind}: 'status' must be one of {', '.join(STATUSES)}")
        for key in pin_keys:
            gpio = part.get(key)
            if type(gpio) is not int or gpio not in GPIOS[platform]:
                raise PinoutError(f"{where}: {kind}: '{key}' is not a GPIO of the {platform}: {gpio!r}")
            if gpio in used:
                raise PinoutError(f"{where}: GPIO{gpio} used by {used[gpio]} and {kind}")
            used[gpio] = kind
    return data


def _row(part: dict) -> tuple:
    kind = part["type"]
    label = part.get("name") or PARTS[kind][0]
    traits = []
    if part.get("pullup"):
        traits.append("pull-up")
    if part.get("inverted") and kind != "led_rgb":
        traits.append("inverted")
    if kind == "status_led" and part.get("color"):
        traits.insert(0, part["color"])
    if kind == "led_strip":
        traits += [str(part[k]) for k in ("chipset",) if k in part]
        if "count" in part:
            traits.append(f"{part['count']} pixels")
    if kind == "bl0942" and "baud" in part:
        traits.append(f"UART, {part['baud']} baud")
    if kind == "led_rgb" and part.get("inverted"):
        traits.append("active low: `inverted: true` on every output")
    if kind == "ntc":
        if "beta" in part:
            traits.append(f"beta {part['beta']}")
        if "ohm" in part:
            traits.append(f"{part['ohm']} ohm at 25 C")
    if traits:
        label += f" ({', '.join(traits)})"

    if kind == "bl0942":
        pins = f"ESP **RX GPIO{part['rx']}**, ESP **TX GPIO{part['tx']}**"
    elif kind == "led_rgb":
        pins = ", ".join(f"{c} GPIO{part[c]}" for c in ("red", "green", "blue"))
    else:
        pins = f"GPIO{part['gpio']}"
    if part["status"] != "confirmed":
        pins += " (not confirmed)"
    if part.get("note"):
        pins += f". {part['note']}"
    return label, pins


def table(data: dict) -> str:
    rows = [_row(part) for part in data["parts"]]
    return "\n".join(["| Function | Pin |", "| --- | --- |"] + [f"| {label} | {pins} |" for label, pins in rows])


def render_page(text: str, name: str, data: dict) -> str:
    """The page with the table between the two markers replaced. `text` uses \\n line ends."""
    start, end = START.format(name=name), END
    if text.count(start) != 1 or text.count(end) != 1 or text.index(start) > text.index(end):
        raise PinoutError(f"{name}.md: needs exactly one '{start}' before one '{end}'")
    head, rest = text.split(start)
    return f"{head}{start}\n\n{table(data)}\n\n{end}{rest.split(end)[1]}"


def run(write: bool = False) -> list:
    """Returns the problems found (stale pages are fixed instead when `write` is set)."""
    problems = []
    for path in sorted(PINOUT_DIR.glob("*.yaml")):
        name = path.stem
        try:
            data = load(path, profile.load_profile(name).platform)
            page = PAGE_DIR / f"{name}.md"
            raw = page.read_bytes().decode("utf-8")
            old = raw.replace("\r\n", "\n")
            new = render_page(old, name, data)
        except (PinoutError, profile.ProfileError, OSError, yaml.YAMLError) as err:
            problems.append(str(err))
            continue
        if new == old:
            continue
        if write:
            page.write_bytes((new.replace("\n", "\r\n") if "\r\n" in raw else new).encode("utf-8"))
        else:
            problems.append(f"{page.name}: pin table is stale, run python -m shelly_ota.pinout --write")
    return problems


def skeleton_for(device: "profile.Profile") -> str:
    path = PINOUT_DIR / f"{device.name}.yaml"
    if not path.is_file():
        have = ", ".join(sorted(p.stem for p in PINOUT_DIR.glob("*.yaml")))
        raise profile.ProfileError(f"No pinout for {device.name} yet (there is one for: {have}).")
    try:
        return skeleton(device, load(path, device.platform))
    except (PinoutError, yaml.YAMLError) as err:
        raise profile.ProfileError(str(err)) from None


if __name__ == "__main__":
    found = run(write="--write" in sys.argv[1:])
    print("\n".join(found) or "pinouts ok")
    sys.exit(1 if found else 0)
