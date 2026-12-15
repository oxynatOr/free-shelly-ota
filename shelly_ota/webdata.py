"""What the page of `ota.py web` reads: the profiles with their state, a Shelly, an uploaded file, a package."""

from __future__ import annotations

import functools
import hashlib
import io
import json
import os
import re
import shutil
import string
import urllib.error
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import MODULE_DIR, builder, compile as compile_, discover, firmware, lint, pinout, profile, rpc, secrets_check, sender, skeleton, tasmota

DEVICE_PAGES = MODULE_DIR / "docs" / "devices"
PARTITIONS = MODULE_DIR / "partitions"
CA_FILE = MODULE_DIR / "fw" / "shelly-ca.pem"
BROWSE_SUFFIXES = {"yaml": (".yaml", ".yml"), "pem": (".pem", ".crt"), "folder": ()}
MAX_ENTRIES = 500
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


@functools.lru_cache(maxsize=None)
def all_profiles() -> tuple:
    """Every profile, read once: they do not change while the server runs."""
    return tuple(profile.load_profile(name) for name in profile.list_devices())


def category(name: str) -> str:
    """The group of a profile in the list of the page, from its name."""
    if "Plug" in name or name.startswith("PowerStrip"):
        return "Plugs"
    if "Mini" in name:
        return "Mini"
    if name.startswith(("Dimmer", "DuoBulb", "RGB")) or "RGB" in name:
        return "Light"
    if name.startswith(("HT", "Presence")):
        return "Sensors"
    if re.search(r"EM(G\d)?$|3EM", name):
        return "Meters"
    return "Relays"


def unlock(address: str, password: str) -> dict:
    """Whether the password opens the device: one read-only call with it."""
    try:
        rpc.call(address, "Sys.GetStatus", user="admin", password=password)
    except rpc.DeviceUnreachable as e:
        return {"ok": False, "error": str(e)}
    except (builder.OtaError, OSError, ValueError):
        return {"ok": False, "error": "That password was not accepted."}
    return {"ok": True}


def find_esphome(device_id: str) -> dict:
    """The ESPHome device with the MAC that ends the Shelly's ID (read only, one mDNS question)."""
    mac = str(device_id or "").rsplit("-", 1)[-1].lower()
    if not re.fullmatch(r"[0-9a-f]{12}", mac):
        return {"found": False}
    for ip, info in discover.ask(discover.ESPHOME).items():
        if str(info.get("mac", "")).lower().replace(":", "") == mac:
            name = re.sub(r"[^A-Za-z0-9._-]", "", str(info.get("name", "")))[:63]
            return {"found": True, "ip": ip, "name": name or "esphome"}
    return {"found": False}


def yaml_secrets(path: Path) -> list[tuple[str, str]]:
    """What a report must not show of a YAML and the secrets.yaml next to it."""
    try:
        candidates, _ = secrets_check.collect(path)
    except Exception:          # a broken YAML: the patterns are still there
        return []
    out = []
    for name, variants in candidates.items():
        kind = "Wi-Fi name" if "ssid" in name.lower() else "secret"
        out.append((kind, variants[0].decode("utf-8", "replace")))
    return out


def package_state(p, version: str = "") -> tuple[bool, str | None]:
    """Whether Shelly's package needed for this profile is cached, and the version to ask the update API with.

    A device on older firmware may have an earlier flash layout: it needs the package of that layout, which the update
    API serves to a device that reports its version. Without a readable version any cached package counts."""
    prerelease = p.channel == "beta"
    variants = p.variants()
    core = re.match(r"\d+(\.\d+){1,3}(-beta\d+)?", version)
    if len(variants) == 1 or not core:
        return firmware.cached_zip(p.package_name, prerelease=prerelease) is not None, None
    installed = core.group()
    mine = [v for i, v in enumerate(variants) if i == 0 or sender._has_layout(installed, v.layout_from or v.layout_since)][-1]
    cached = firmware.zip_for_layout(mine, prerelease=prerelease) is not None
    return cached, installed if mine != variants[-1] else None


def tasmota_fits(p) -> bool:
    """Whether `build --tasmota` accepts this profile (ESP32-C3 and C6 with a big enough app slot, not an unsuitable device)."""
    try:
        tasmota.check_device(p)
    except builder.OtaError:
        return False
    return True


def profiles(device: str = "", version: str = "") -> list[dict]:
    """`device`, `version`: the chosen profile and the firmware its Shelly reports, if the page knows it."""
    known = states()
    out = []
    for p in all_profiles():
        name = p.name
        page = name if (DEVICE_PAGES / f"{name}.md").is_file() else p.package_name
        cached, from_version = package_state(p, version if name == device else "")
        out.append({
            "name": name,
            "title": p.display_name,
            "state": known.get(name, "\u26aa"),          # a profile without its own row (e.g. -beta): nothing is claimed
            "cached": cached,
            "from_version": from_version,
            "page": page if (DEVICE_PAGES / f"{page}.md").is_file() else None,
            "skeleton": (pinout.PINOUT_DIR / f"{name}.yaml").is_file(),
            "beta": p.channel == "beta",
            "category": category(name),
            "zigbee": "zigbee" in p.display_name.lower(),
            "tasmota": tasmota_fits(p),
        })
    return out


def device_page(name: str) -> bytes | None:
    """The device page of a profile as text; only names that are pages, so no path gets in."""
    pages = {p.stem: p for p in DEVICE_PAGES.glob("*.md")}
    return pages[name].read_bytes() if name in pages else None


def gen1_type(address: str) -> str | None:
    """A first-generation Shelly has no /rpc, but says its type under /shelly."""
    try:
        with urllib.request.urlopen(f"http://{address}/shelly", timeout=READ_TIMEOUT) as r:
            info = json.loads(r.read(4096))
    except (OSError, ValueError):
        return None
    if isinstance(info, dict) and "type" in info and "gen" not in info:
        return str(info["type"])[:32]
    return None


def read_device(address: str) -> dict:
    """Shelly.GetDeviceInfo (read only) and the profiles that fit the app it reports."""
    try:
        info = sender.device_info(address, timeout=READ_TIMEOUT)
        if not isinstance(info, dict):
            raise rpc.DeviceUnreachable(f"No usable answer from the Shelly at {address}.")
    except (rpc.DeviceUnreachable, OSError, ValueError) as e:
        # only when something answered "no such page": a silent address would just cost a second wait
        gen1 = gen1_type(address) if isinstance(e.__cause__, urllib.error.HTTPError) else None
        return {"found": False, "error": str(e), "gen1": gen1}
    app = str(info.get("app", "?"))
    matches, usual = [], []
    for p in all_profiles():
        name = p.name
        if app.lower() in (p.name.lower(), p.update_id.lower()):
            matches.append(name)
            if p.channel != "beta":          # a -beta profile is a choice to make, never the preselection
                usual.append(name)
    return {"found": True, "app": app, "ver": str(info.get("ver", "?")), "id": str(info.get("id", "?")),
            "model": str(info.get("model", "")), "auth": bool(info.get("auth_en")), "matches": matches,
            "pick": usual[0] if len(usual) == 1 else None}


def find_devices() -> list[dict]:
    """What answers the mDNS search, each read like a typed address (read only)."""
    addresses = discover.search()
    if not addresses:
        return []
    with ThreadPoolExecutor(max_workers=16) as pool:
        return [{"ip": ip, **device} for ip, device in zip(addresses, pool.map(read_device, addresses))]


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


# Windows opens these as devices, whatever the extension: a file of that name cannot be written
RESERVED = {"con", "prn", "aux", "nul", *(f"com{i}" for i in range(1, 10)), *(f"lpt{i}" for i in range(1, 10))}


def reserved(stem: str) -> bool:
    return stem.split(".")[0].strip().lower() in RESERVED


def safe_name(name: str, kind: str) -> str:
    suffix = ".zip" if kind == "zip" else ".bin"
    stem = re.sub(r"[^A-Za-z0-9._-]", "_", Path(name.replace("\\", "/")).name)
    if not stem.lower().endswith(suffix):
        raise ValueError(f"The content is a {suffix} file, the name {name!r} is not.")
    base = stem[:-len(suffix)].lstrip(".-")[:80]
    return base + suffix if base and not reserved(base) else "upload" + suffix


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
        replaces_boot = "boot" in manifest["parts"] and manifest["parts"]["boot"].get("cs_sha256") != parts.get("boot", {}).get("cs_sha256")
    return {"version": str(manifest["version"]), "parts": list(manifest["parts"]), "tasmota": tasmota.is_tasmota_package(Path(path)),
            "wipes": "nvs" in manifest["parts"], "replaces_boot": replaces_boot,
            "sha256": hashlib.sha256(Path(path).read_bytes()).hexdigest()}


def tools() -> dict:
    """What this PC has for compiling and downloading."""
    try:
        runner = compile_.pick_runner()
    except compile_.CompileError:
        runner = None
    docker = shutil.which("docker") is not None       # Tasmota is only built in Docker, whatever pick_runner chose
    return {"runner": runner, "docker_running": compile_.docker_running() if docker else None, "docker": docker,
            "ca_file": str(CA_FILE) if CA_FILE.is_file() else None,
            "any_cached": any(firmware.FW_DIR.glob("*/*/*.zip"))}


def esp32(name: str) -> list[dict]:
    """For a build made elsewhere: the `esp32:` block and the stock partition CSV of every flash layout."""
    out = []
    for variant in profile.load_profile(name).variants():
        out.append({"label": f"Shelly {variant.layout_since} and later" if variant.base else "first layout",
                    "csv_name": variant.csv_name,
                    "csv": (PARTITIONS / variant.csv_name).read_text(encoding="utf-8"),
                    "block": "\n".join(skeleton.esp32_block(variant)) + "\n"})
    return out


def _folder(value) -> Path:
    path = Path(str(value or "")).expanduser()
    if not value or not path.is_absolute() or not path.is_dir():
        raise ValueError(f"Not a folder: {value}")
    return path.resolve()


def copy_csv(name: str, folder) -> list[str]:
    """Put the stock CSVs of the profile into a folder; a file that is there is left alone."""
    target = _folder(folder)
    written = []
    for variant in profile.load_profile(name).variants():
        out = target / variant.csv_name
        if not out.exists():
            shutil.copyfile(PARTITIONS / variant.csv_name, out)
            written.append(variant.csv_name)
    return written


def start_skeleton(name: str, folder, file_name) -> dict:
    """Write the skeleton config and the CSVs into a folder. An existing YAML is never replaced."""
    target = _folder(folder)
    stem = re.sub(r"\.ya?ml$", "", str(file_name or ""), flags=re.I)
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._ -]{0,60}", stem) or stem.lower() == "secrets" or reserved(stem):
        raise ValueError("Give a simple file name, for example my-plug.")
    text = pinout.skeleton_for(profile.load_profile(name))
    yaml = target / f"{stem}.yaml"
    try:
        with yaml.open("x", encoding="utf-8") as f:
            f.write(text)
    except FileExistsError:
        raise ValueError(f"{yaml} exists already. Choose another name.") from None
    copy_csv(name, str(target))
    wanted = sorted(set(re.findall(r"!secret\s+(\w+)", text)))
    secrets_file = target / "secrets.yaml"
    try:
        have = lint.load_file(secrets_file) if secrets_file.is_file() else {}
    except Exception:          # a broken secrets.yaml: ESPHome will say what is wrong with it
        have = {}
    return {"yaml": str(yaml), "missing_secrets": [w for w in wanted if w not in (have or {})],
            "secrets_file": str(secrets_file)}


def browse(folder, kind: str) -> dict:
    """Folders and the files of one kind, to pick a path. An empty folder means the home folder."""
    if kind not in BROWSE_SUFFIXES:
        raise ValueError("Unknown kind of file.")
    path = _folder(folder) if folder else Path.home().resolve()
    folders, files = [], []
    try:
        entries = sorted(os.scandir(path), key=lambda e: e.name.lower())
    except PermissionError:
        raise ValueError(f"No access to {path}.") from None
    for entry in entries:
        if entry.name.startswith((".", "$")):
            continue
        try:
            if entry.is_dir():
                folders.append(entry.name)
            elif entry.name.lower().endswith(BROWSE_SUFFIXES[kind]) and entry.name.lower() != "secrets.yaml":
                files.append(entry.name)
        except OSError:
            continue
    parent = str(path.parent) if path.parent != path else None
    drives = [f"{d}:\\" for d in string.ascii_uppercase if os.path.exists(f"{d}:\\")] if os.name == "nt" else []
    return {"dir": str(path), "parent": parent, "drives": drives,
            "folders": [{"name": n, "path": str(path / n)} for n in folders[:MAX_ENTRIES]],
            "files": [{"name": n, "path": str(path / n)} for n in files[:MAX_ENTRIES]]}
