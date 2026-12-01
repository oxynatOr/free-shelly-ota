"""Tasmota's own release images instead of an own build (experimental, ESP32-C3 and ESP32-C6, dev boards only so far).

From the GitHub release of arendst/Tasmota: `<environment>.bin` is the app, `<environment>.factory.bin` starts with the bootloader
that fits it. Both are checked against the SHA-256 the release lists and cached in fw/tasmota/<tag>/ (git-ignored). Nothing of
Tasmota is part of this repository; the files are fetched on the user's machine.

A release image carries no Wi-Fi settings: after the install Tasmota opens its own access point.
"""

from __future__ import annotations

import hashlib
import json
import re
import struct
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from . import bootswap, firmware
from .builder import OtaError

CACHE_DIR = firmware.FW_DIR.parent / "tasmota"
RELEASE_API = "https://api.github.com/repos/arendst/Tasmota/releases/tags/{tag}"
_DOWNLOAD_PREFIX = "https://github.com/arendst/Tasmota/releases/download/"
_TAG = re.compile(r"v\d+\.\d+\.\d+(\.\d+)?")


@dataclass
class ReleaseImages:
    app: Path
    bootloader: Path
    tag: str
    environment: str


def check_tag(tag: str) -> str:
    if not _TAG.fullmatch(tag):
        raise OtaError(f"{tag!r} is not a Tasmota release tag (for example v16.0.0).")
    return tag


def bootloader_of(factory: bytes) -> bytes:
    """The first ESP image of a factory.bin: header, segments, checksum padding and the appended SHA-256."""
    try:
        if factory[0] != 0xE9:
            raise ValueError("no image magic")
        pos = 24
        for _ in range(factory[1]):
            pos += 8 + struct.unpack_from("<I", factory, pos + 4)[0]
        pos = (pos + 1 + 15) // 16 * 16
        if factory[23] == 1:
            pos += 32
        if pos > len(factory):
            raise ValueError("image longer than the file")
    except (IndexError, ValueError, struct.error) as e:
        raise OtaError(f"The factory.bin does not start with an ESP bootloader image: {e}.") from None
    return bootswap.verify_image(factory[:pos], "Tasmota bootloader")


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _cached(path: Path) -> bytes | None:
    """The cached file, if it still is what was downloaded (checked against the .sha256 next to it)."""
    note = path.with_name(path.name + ".sha256")
    if not path.is_file() or not note.is_file():
        return None
    data = path.read_bytes()
    return data if _sha256(data) == note.read_text(encoding="ascii").strip() else None


def _assets(tag: str, get: Callable[..., bytes]) -> dict[str, tuple[str, str]]:
    """name -> (download URL, SHA-256) of the release's files; files without a listed SHA-256 are left out."""
    try:
        listed = json.loads(get(RELEASE_API.format(tag=tag), headers={"Accept": "application/vnd.github+json"}))["assets"]
        found = {}
        for asset in listed:
            digest, url = str(asset.get("digest") or ""), str(asset.get("browser_download_url") or "")
            if digest.startswith("sha256:") and url.startswith(_DOWNLOAD_PREFIX):
                found[asset["name"]] = (url, digest[len("sha256:"):])
        return found
    except (ValueError, KeyError, TypeError) as e:
        raise OtaError(f"The GitHub release {tag} could not be read: {e}") from None


def fetch(environment: str, tag: str, download: bool = False, cache_dir: Path | None = None,
          get: Callable[..., bytes] | None = None, say: Callable[[str], None] = lambda text: None) -> ReleaseImages:
    """The app and bootloader of `environment` in release `tag`, from the cache or (with download) from GitHub."""
    check_tag(tag)
    folder = Path(cache_dir or CACHE_DIR) / tag
    names = (f"{environment}.bin", f"{environment}.factory.bin")
    files = {name: _cached(folder / name) for name in names}
    missing = [name for name in names if files[name] is None]
    if missing:
        if not download:
            raise OtaError(f"Tasmota {tag} ({', '.join(missing)}) is not cached in {folder}. Add --download to get it from "
                           "github.com/arendst/Tasmota.")
        get = get or firmware._http_get
        assets = _assets(tag, get)
        folder.mkdir(parents=True, exist_ok=True)
        for name in missing:
            if name not in assets:
                raise OtaError(f"The Tasmota release {tag} lists no file {name} with a SHA-256.")
            url, want = assets[name]
            say(f"Downloading {name} of Tasmota {tag} ...")
            data = get(url, timeout=300)
            if _sha256(data) != want:
                raise OtaError(f"{name}: the SHA-256 of the download does not match the one the release lists. Nothing was kept.")
            (folder / name).write_bytes(data)
            (folder / (name + ".sha256")).write_text(want + "\n", encoding="ascii")
            files[name] = data
    boot = folder / f"{environment}.bootloader.bin"
    boot.write_bytes(bootloader_of(files[names[1]]))
    return ReleaseImages(folder / names[0], boot, tag, environment)
