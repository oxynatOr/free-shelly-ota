"""Reading an OTA package (a ZIP with manifest.json): what `build`, `send` and the other commands share."""

from __future__ import annotations

import hashlib
import json
import zipfile
from pathlib import Path

from .errors import OtaError

APP_DESC_MAGIC = bytes.fromhex("3254cdab")  # esp_app_desc_t.magic_word 0xABCD5432, little endian


def read_official_manifest(zf: zipfile.ZipFile, expected_name: str | None = None) -> dict:
    """Load manifest.json from an official ZIP and verify every part against its cs_sha256/size."""
    names = zf.namelist()
    if "manifest.json" not in names:
        raise OtaError("ZIP has no manifest.json.")
    manifest = json.loads(zf.read("manifest.json"))
    if expected_name is not None and manifest.get("name") != expected_name:
        raise OtaError(f"Package is for {manifest.get('name')!r}, expected {expected_name!r}.")
    for key in ("name", "version", "parts"):
        if key not in manifest:
            raise OtaError(f"Manifest lacks '{key}'.")
    for key, part in manifest["parts"].items():
        src = part.get("src")
        if src is None:
            continue  # e.g. nvs: fill only
        if src not in names:
            raise OtaError(f"Part '{key}' references missing file {src!r}.")
        data = zf.read(src)
        if len(data) != part.get("size"):
            raise OtaError(f"Part '{key}': size {len(data)} != manifest {part.get('size')}.")
        if hashlib.sha256(data).hexdigest() != part.get("cs_sha256"):
            raise OtaError(f"Part '{key}': SHA-256 does not match manifest (corrupt ZIP?).")
    if "app" not in manifest["parts"]:
        raise OtaError(f"Manifest has no 'app' part (parts: {sorted(manifest['parts'])}).")
    return manifest


def replaces_boot(parts: dict, official_parts: dict) -> bool:
    """Whether a package with these manifest parts puts another bootloader on the device than the official one.

    A package without a `boot` part (build --drop boot) writes no bootloader: Shelly's stays. `send` and the web page
    both ask here."""
    return "boot" in parts and parts["boot"].get("cs_sha256") != official_parts.get("boot", {}).get("cs_sha256")


def require_zip(path, what: str = "OTA package") -> Path:
    """The path as a Path, if it is a ZIP; otherwise an OtaError that says what the file probably is.

    A DevKit image (`ota.py devkit`, a flash image for esptool) is the usual mix-up: it is a .bin, not a package.
    """
    path = Path(path)
    if not path.is_file():
        raise OtaError(f"The {what} {path} does not exist.")
    if zipfile.is_zipfile(path):
        return path
    device = path.name.split("-devkit", 1)[0] if "-devkit" in path.name else "<profile>"
    if "-devkit" in path.name or path.suffix.lower() == ".bin":
        raise OtaError(
            f"{path.name} is not a ZIP, so it is not an {what}."
            + (" It is the flash image for a dev board" if "-devkit" in path.name else " It looks like a flash image")
            + " (for esptool, not for the Shelly's updater). Put it on the board with the esptool commands that this prints:\n\n"
            f"  python ota.py devkit {device}\n\n"
            "  Then send an OTA ZIP to the board. The ZIP is the file that `build` writes to out/.")
    raise OtaError(f"{path.name} is not a ZIP file, so it is not an {what}.")


def write_package(original: zipfile.ZipFile, output: Path, manifest: dict, replaced: dict[str, bytes],
                  skip: frozenset[str] | set[str] = frozenset()) -> None:
    """Write `output`: the files of `original` in their order, stored uncompressed, with `manifest` as manifest.json, the
    content of `replaced` ({file name: bytes}) instead of the old one, and without the files in `skip`."""
    output.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_STORED) as result:
        for entry in original.namelist():
            if entry in skip:
                continue
            if entry == "manifest.json":
                data = json.dumps(manifest, separators=(",", ":")).encode()
            elif entry in replaced:
                data = replaced[entry]
            else:
                data = original.read(entry)
            result.writestr(entry, data)
