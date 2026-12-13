"""What the page of `ota.py web` reads: the profiles with their state, a Shelly, an uploaded file, a package."""

from __future__ import annotations

import hashlib
import io
import json
import re
import zipfile
from pathlib import Path

from . import MODULE_DIR, builder, firmware, profile, rpc, sender

DEVICE_PAGES = MODULE_DIR / "docs" / "devices"
STATES = ("\u2705", "\U0001f7e1", "\U0001f52c", "\u26aa")          # best first; see docs/devices/README.md
READ_TIMEOUT = 4.0


def states() -> dict[str, str]:
    """Profile name -> state symbol, from the overview table of the device pages."""
    found: dict[str, str] = {}
    try:
        text = (DEVICE_PAGES / "README.md").read_text(encoding="utf-8")
    except OSError:
        return found
    for line in text.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if not line.startswith("| [") or len(cells) < 3:
            continue
        name = re.fullmatch(r"`([^`]+)`", cells[1])
        state = next((c for c in cells[2:] if c in STATES), None)
        if name and state:
            found[name.group(1)] = state
    return found


def profiles() -> list[dict]:
    known = states()
    out = []
    for name in profile.list_devices():
        p = profile.load_profile(name)
        page = name if (DEVICE_PAGES / f"{name}.md").is_file() else p.package_name
        out.append({
            "name": name,
            "title": p.display_name,
            "state": known.get(name, "\u26aa"),          # a profile without its own row (e.g. -beta): nothing is claimed
            "cached": firmware.cached_zip(p.package_name, prerelease=p.channel == "beta") is not None,
            "page": page if (DEVICE_PAGES / f"{page}.md").is_file() else None,
        })
    return out


def device_page(name: str) -> bytes | None:
    """The device page of a profile as text; only names that are pages, so no path gets in."""
    pages = {p.stem: p for p in DEVICE_PAGES.glob("*.md")}
    return pages[name].read_bytes() if name in pages else None


def read_device(address: str) -> dict:
    """Shelly.GetDeviceInfo (read only) and the profiles that fit the app it reports."""
    try:
        info = sender.device_info(address, timeout=READ_TIMEOUT)
        if not isinstance(info, dict):
            raise rpc.DeviceUnreachable(f"No usable answer from the Shelly at {address}.")
    except (rpc.DeviceUnreachable, OSError, ValueError) as e:
        return {"found": False, "error": str(e)}
    app = str(info.get("app", "?"))
    matches = []
    for name in profile.list_devices():
        p = profile.load_profile(name)
        if app.lower() in (p.name.lower(), p.update_id.lower()):
            matches.append(name)
    return {"found": True, "app": app, "ver": str(info.get("ver", "?")), "id": str(info.get("id", "?")),
            "model": str(info.get("model", "")), "auth": bool(info.get("auth_en")), "matches": matches}


def kind_of(data: bytes) -> str:
    """'zip', 'app' or 'factory', from the content (the file name says nothing reliable)."""
    if zipfile.is_zipfile(io.BytesIO(data)):
        return "zip"
    if data[:1] == b"\xe9" and data[32:36] == builder.APP_DESC_MAGIC:
        return "app"
    # merged image: the bootloader at 0 (ESP32-C3, C6) or at 0x1000 behind empty flash (classic ESP32)
    at_start = data[:1] == b"\xe9"
    at_4k = data[:0x1000] == b"\xff" * 0x1000 and data[0x1000:0x1001] == b"\xe9"
    if len(data) > 0x10000 and (at_start or at_4k):
        return "factory"
    raise ValueError("This is not a factory image (.factory.bin), app image (.ota.bin) or Shelly package (.zip).")


def safe_name(name: str, kind: str) -> str:
    suffix = ".zip" if kind == "zip" else ".bin"
    stem = re.sub(r"[^A-Za-z0-9._-]", "_", Path(name.replace("\\", "/")).name)
    if not stem.lower().endswith(suffix):
        raise ValueError(f"The content is a {suffix} file, the name {name!r} is not.")
    return stem[:-len(suffix)].lstrip(".-")[:80] + suffix if stem[:-len(suffix)].lstrip(".-") else "upload" + suffix


def package_summary(path: Path, name: str) -> dict:
    """What a package will do on the device, for the summary before flashing."""
    p = profile.load_profile(name)
    with zipfile.ZipFile(builder.require_zip(path)) as z:
        manifest = builder.read_official_manifest(z, p.package_name)
    replaces_boot = None                                # None: nothing cached to compare with
    official = sender.official_zip_for(p, manifest.get("version"))
    if official:
        with zipfile.ZipFile(official) as z:
            parts = json.loads(z.read("manifest.json"))["parts"]
        replaces_boot = manifest["parts"].get("boot", {}).get("cs_sha256") != parts.get("boot", {}).get("cs_sha256")
    return {"version": str(manifest["version"]), "parts": list(manifest["parts"]),
            "wipes": "nvs" in manifest["parts"], "replaces_boot": replaces_boot,
            "sha256": hashlib.sha256(Path(path).read_bytes()).hexdigest()}
