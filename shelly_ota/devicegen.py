"""Create a device profile from an official Shelly OTA ZIP."""

from __future__ import annotations

import re
import struct
import zipfile
from pathlib import Path

from .errors import OtaError
from .package import read_official_manifest, require_zip
from .profile import DEVICES_DIR

ENTRY = struct.Struct("<HBBII16sI")  # magic, type, subtype, offset, size, name, flags
MAGIC = 0x50AA
APP_TYPE = 0x00


def parse_partitions(table: bytes) -> list[dict]:
    """Entries of an ESP-IDF partition table binary (MD5 and end markers are skipped)."""
    entries = []
    for pos in range(0, len(table) - ENTRY.size + 1, ENTRY.size):
        magic, ptype, subtype, offset, size, name, flags = ENTRY.unpack_from(table, pos)
        if magic != MAGIC:
            break  # 0xEBEB (MD5), 0xFFFF (end) or garbage
        entries.append({"name": name.rstrip(b"\0").decode(errors="replace"), "type": ptype,
                        "subtype": subtype, "offset": offset, "size": size})
    return entries


_SUBTYPES = {(0, 0x00): "factory", (0, 0x10): "ota_0", (0, 0x11): "ota_1",
             (1, 0x00): "ota", (1, 0x02): "nvs", (1, 0x82): "spiffs"}  # (type, subtype) -> ESP-IDF CSV name


def partition_csv(zip_path: Path) -> str:
    """ESPHome partitions CSV for the partition table inside an official Shelly OTA ZIP.

    Needed so ESPHome builds against the layout the device really has (the table in flash stays Shelly's).
    """
    with zipfile.ZipFile(require_zip(zip_path, "official ZIP")) as zf:
        manifest = read_official_manifest(zf)
        pt_part = manifest["parts"].get("pt")
        if not pt_part or "src" not in pt_part:
            raise OtaError("The ZIP has no partition table part ('pt').")
        table = parse_partitions(zf.read(pt_part["src"]))
    pt_addr = pt_part.get("addr", 0x10000)
    lines = [f"# {manifest['name']} stock partition table (read from the official {manifest['version']} package, "
             f"partition-table.bin at 0x{pt_addr:x}).",
             "# Only used so ESPHome builds against the same layout the device really has; the table in flash stays Shelly's.",
             ("# The table is at ESP-IDF's default 0x8000: CONFIG_PARTITION_TABLE_OFFSET can stay unset (\"0x8000\" is the same)." if pt_addr == 0x8000 else
              f"# Set CONFIG_PARTITION_TABLE_OFFSET: \"0x{pt_addr:x}\" in the ESPHome config (ESP-IDF's default is 0x8000)."),
             "# Name,    Type, SubType, Offset,   Size,     Flags"]
    for e in table:
        kind = {0: "app", 1: "data"}.get(e["type"], f"0x{e['type']:x}")
        sub = _SUBTYPES.get((e["type"], e["subtype"]), f"0x{e['subtype']:x}")
        lines.append(f"{e['name']}, {kind}, {sub}, 0x{e['offset']:x}, 0x{e['size']:x},")
    return "\n".join(lines) + "\n"


def create_profile(zip_path: Path, *, name: str | None = None, devices_dir: Path = DEVICES_DIR,
                   force: bool = False, parent: str | None = None) -> tuple[Path, dict]:
    """Write devices/<name>.yaml from the manifest and partition table inside the ZIP."""
    with zipfile.ZipFile(require_zip(zip_path, "official ZIP")) as zf:
        manifest = read_official_manifest(zf)
        name = name or manifest["name"]
        if not re.fullmatch(r"[A-Za-z0-9_-]+", name):
            raise OtaError(f"Invalid device name {name!r}.")
        if not re.fullmatch(r"[A-Za-z0-9_-]+", str(manifest["name"])):   # becomes a folder in fw/ and a line of the profile
            raise OtaError(f"The package has an unusable name in its manifest: {str(manifest['name'])[:80]!r}.")
        pt_part = manifest["parts"].get("pt")
        if not pt_part or "src" not in pt_part:
            raise OtaError("The ZIP has no partition table part ('pt'); cannot read the app slot size.")
        table = parse_partitions(zf.read(pt_part["src"]))
    pt_addr = pt_part.get("addr", 0x10000)
    ptn = manifest["parts"]["app"].get("ptn")
    slot = next((e for e in table if e["name"] == ptn and e["type"] == APP_TYPE), None)
    if slot is None:
        raise OtaError(f"Partition {ptn!r} not found in the partition table "
                       f"(found: {', '.join(e['name'] for e in table)}).")
    path = devices_dir / f"{name}.yaml"
    if path.exists() and not force:
        raise OtaError(f"{path.name} already exists (use --force to overwrite).")
    info = {"name": name, "package": manifest["name"], "platform": manifest.get("platform", "esp32c3"), "ptn": ptn,
            "slot_size": slot["size"], "slot_offset": slot["offset"]}
    devices_dir.mkdir(parents=True, exist_ok=True)
    path.write_text(
        f"# OTA profile for {name}, generated from the official {manifest['version']} package.\n"
        f"display_name: \"{name}\"\n"
        f"platform: {info['platform']}\n"
        f"update_id: {manifest['name']}        # name used by https://updates.shelly.cloud/update/<update_id>\n"
        + (f"package: {manifest['name']}        # the official package and its folder in fw/ are called {manifest['name']}\n"
           if name != manifest["name"] else "")
        + (f"parent: {parent}        # variant: listed under \"alt\" in the update API reply of {parent}\n" if parent else "")
        + f"app_ptn: {ptn}\n"
        f"app_slot_size: 0x{slot['size']:x}   # {ptn} @0x{slot['offset']:x}\n"
        + (f"pt_offset: 0x{pt_addr:x}   # partition table address (default 0x10000)\n" if pt_addr != 0x10000 else "")
        + "revision: 1   # counts changes of this profile: raise it when anything else in this file changes "
          "(see devices/profiles.lock)\n",
        encoding="utf-8")
    return path, info
