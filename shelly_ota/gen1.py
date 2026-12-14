"""Shelly Gen1 (ESP8266, rBoot): get the official package and build an update package for Shelly's own updater.

Experimental. Gen1 has no ESP-IDF partition table and no RPC, so it has no profile: a model is its ID (SHPLG-S, the
`type` of `http://<device>/shelly`) and the partition CSV of the gen1_ota component. Image conversion and the package
itself come from the tools in experimental/gen1, which also run on their own.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import importlib.util
import json
import sys
import urllib.request
import zipfile
from pathlib import Path

from . import MODULE_DIR
from .builder import OtaError

GEN1_DIR = MODULE_DIR / "experimental" / "gen1"
PARTITIONS = GEN1_DIR / "components" / "gen1_ota" / "partitions"
FW_DIR = MODULE_DIR / "fw" / "gen1"
URL = "http://firmware.shelly.cloud/gen1/{model}.zip"   # Shelly serves these over plain HTTP, hence the fixed hashes

# model -> (name, SHA-256 of the official 1.14.0 package of 2023-09-13)
MODELS = {
    "SHSW-1": ("Shelly 1", "2490c3f6a9b9f243fe9e00112f22baa36f9e240cb8c9e6dca5be58d946ad146f"),
    "SHSW-PM": ("Shelly 1PM", "e01d866c29f8136480f5b705ab6877cdd849cb4637bd874489580c5a55762c8d"),
    "SHSW-25": ("Shelly 2.5", "e16a869a63a90db4b60274be95b88c359211bcc77670c8a844bcec32a5fc7b3a"),
    "SHPLG-S": ("Shelly Plug S", "c32e3eedfa0b93559e8010b0afa249274013ad01a6f0334d09336147f630f452"),
    "SHSW-21": ("Shelly 2", "f8438e59ee8911948fea4f3a4cf7f105187380f999f92e57cd9816ba5668a778"),
    "SHSW-L": ("Shelly 1L", "8b7480156d96c9bcb59534cf67fc4104eaa425bee27c0de6ba12e1d6871bdbbe"),
    "SHPLG-U1": ("Shelly Plug US", "2301f499d48e3bf6c21f11a627b3ed9f1c73c3d50115b51fe71ebaeda38068d2"),
    "SHPLG2-1": ("Shelly Plug", "e6123e4c3b2ace1ebb18d7dc7add628d5e925dff2ad01a38d0957078a74bd8e7"),
    "SHIX3-1": ("Shelly i3", "001ad13dc0525003b29fb0b4b4bc4af903947a79a045b806b537876de77a6a53"),
    "SHUNI-1": ("Shelly Uni", "65fc81fa7ff6be4e345f0712f128f1e9a28e722d94bfc2060dcc2fd4ec1ba121"),
    "SHEM": ("Shelly EM", "f3b3146a7d686c43605bb6fa13c5a15f53b2fb47ee2c98e5d326388925d3de02"),
    "SHEM-3": ("Shelly 3EM", "6b10d7b4770c9f291ac7587f5395b7084372fdd74c8c4e5bd955ae6df92526c5"),
    "SHRGBW2": ("Shelly RGBW2", "1fff2bd49ef118079e9c18d0fe7588524230ca4b0bc5b2006cf403a19c6bee65"),
    "SHBLB-1": ("Shelly Bulb", "bef4e855f51f9677ead12552374c4b17e8e966b9d15849c391a400be0f4c75fc"),
    "SHCB-1": ("Shelly Duo RGBW", "3914deb1ac70f1e678df4af21a2dfe3e22b6afcb3c2013ef4b8cf18ad96191bd"),
    "SHBDUO-1": ("Shelly Duo", "6768405bb778f880d7e164c9469db8b139592fc970c2217396fc3d2831f0886c"),
    "SHVIN-1": ("Shelly Vintage", "50c24863d37a0f7125390f0c444fbcac6d94f15c6d18906328c8f90ce3726f57"),
    "SHDM-1": ("Shelly Dimmer", "b9a5fc22c1bdf9bada0c720dac90075f909a0cc6db73c01bb3af871e15321a99"),
    "SHDM-2": ("Shelly Dimmer 2", "6d2974aa2a8fc41b9238fb7c4332e707b696c32f78d299c72de543b29077485e"),
}
# ESPHome with gen1_ota has run on a real device of these models (docs/devices)
ON_HARDWARE = ("SHSW-1", "SHSW-PM", "SHSW-25", "SHPLG-S")


def _tool(name: str):
    """A module of experimental/gen1/tools, loaded by path (those scripts also run without this package)."""
    key = f"gen1_tool_{name}"
    if key not in sys.modules:
        spec = importlib.util.spec_from_file_location(key, GEN1_DIR / "tools" / f"{name}.py")
        mod = importlib.util.module_from_spec(spec)
        sys.modules[key] = mod
        spec.loader.exec_module(mod)
    return sys.modules[key]


def model(name: str) -> str:
    """The model ID as MODELS has it, for any spelling of its case."""
    for known in MODELS:
        if known.lower() == name.lower():
            return known
    if name.upper() == "SHHT-1":
        raise OtaError("The H&T Gen1 needs its own component for its second microcontroller, see docs/devices/SHHT-1.md.")
    raise OtaError(f"Unknown Gen1 model '{name}'. Known: {', '.join(MODELS)}.")


def zip_path(name: str, fw_dir: Path = FW_DIR) -> Path:
    return fw_dir / name / f"{name}.zip"


def check_hash(name: str, data: bytes, where: str) -> None:
    got = hashlib.sha256(data).hexdigest()
    if got != MODELS[name][1]:
        raise OtaError(f"{where} is not the official {name} package this tool knows (SHA-256 {got[:16]}..., expected "
                       f"{MODELS[name][1][:16]}...). Nothing was used.")


def fetch(name: str, fw_dir: Path = FW_DIR, say=lambda text: None) -> Path:
    """The official package: from the cache, else downloaded. Its SHA-256 has to be the one in MODELS either way."""
    path = zip_path(name, fw_dir)
    if path.is_file():
        check_hash(name, path.read_bytes(), str(path))
        return path
    url = URL.format(model=name)
    say(f"Downloading {url}")
    try:
        with urllib.request.urlopen(url, timeout=120) as r:
            data = r.read(20_000_000)
    except OSError as e:
        raise OtaError(f"Download failed for {url}: {e}") from e
    check_hash(name, data, url)
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_suffix(".part")
    part.write_bytes(data)
    part.replace(path)
    return path


def layout(name: str):
    return _tool("gen1_ota").load_layout(str(PARTITIONS / f"{name}-stock.csv"))


def check_config(cfg: dict, name: str, yaml_dir: Path) -> tuple[list[str], list[str]]:
    """(problems, warnings) of a config as ESPHome resolved it. A problem means the device could not be updated or
    reached again after the install."""
    problems, warnings = [], []
    if not isinstance(cfg.get("esp8266"), dict):
        problems.append("no 'esp8266:' block: a Shelly Gen1 is an ESP8266")
    ota = cfg.get("gen1_ota")
    if not isinstance(ota, dict):
        problems.append("no 'gen1_ota:' block: without it the device cannot be updated or sent back to the stock firmware")
        ota = {}
    else:
        given = str(ota.get("partitions", ""))
        wanted = f"{name}-stock.csv"
        own = Path(given) if Path(given).is_absolute() else yaml_dir / given
        if not given:
            problems.append(f"gen1_ota has no 'partitions:'. Set partitions: {wanted}")
        elif own.is_file():
            gen1 = _tool("gen1_ota")
            try:
                same = gen1.load_layout(str(own)) == layout(name)
            except ValueError as e:
                same = False
                problems.append(f"gen1_ota.partitions {given}: {e}")
            if not same:
                problems.append(f"gen1_ota.partitions {given} is not the layout of {name}. Set partitions: {wanted}")
        elif Path(given).name != wanted:
            problems.append(f"gen1_ota.partitions is {given}, this is a {name}: set partitions: {wanted}")
    wifi = cfg.get("wifi")
    if not isinstance(wifi, dict):
        problems.append("no 'wifi:' block")
        wifi = {}
    elif not wifi.get("ap"):
        problems.append("'wifi:' has no 'ap:': with a wrong Wi-Fi password there would be no way back into the device")
    for entry in cfg.get("ota") or []:
        if isinstance(entry, dict) and entry.get("platform") == "esphome" and not ota.get("esphome_ota"):
            problems.append("'ota: platform: esphome' needs 'esphome_ota: true' under gen1_ota")
    if ota.get("exclusive_ap") and str(wifi.get("reboot_timeout", "")) not in ("0s", "0ms", "0"):
        warnings.append("exclusive_ap without 'wifi: reboot_timeout: 0s': the device reboots after 15 minutes when a client "
                        "stays on its own network")
    return problems, warnings


def esphome_name(cfg: dict) -> str:
    name = (cfg.get("esphome") or {}).get("name")
    if not name:
        raise OtaError("The config has no 'esphome: name:'.")
    return str(name)


def rboot_image(name: str, app: bytes) -> bytes:
    """ESPHome's firmware.bin as an image for the model's slot, checked against what the receiver accepts."""
    gen1 = _tool("gen1_ota")
    lay = layout(name)
    try:
        image = gen1.set_cache_bank(gen1.convert(app), lay.cache_bank)
    except (ValueError, IndexError, KeyError) as e:
        raise OtaError(f"This is not an ESP8266 firmware.bin of ESPHome: {e}") from e
    why = gen1.check(image, lay.max_image)
    if why:
        raise OtaError(f"The image does not fit this model: {why}")
    if b"gen1_ota" not in image:
        raise OtaError("The image holds no gen1_ota receiver: the device could not be updated or sent back again.")
    return image


def default_output_name(name: str, config_name: str) -> str:
    return f"{name}-gen1-{config_name}-{dt.date.today():%Y%m%d}.zip"


def build_package(name: str, image: bytes, official: Path, output: Path, write_boot: bool = False) -> str:
    """Write the package for Shelly's updater; returns its build id."""
    tool = _tool("make_stock_pkg")
    check_hash(name, official.read_bytes(), str(official))
    with zipfile.ZipFile(official) as zf:
        member = next((n for n in zf.namelist() if n.endswith("manifest.json")), None)
        if member is None:
            raise OtaError(f"{official} has no manifest.json.")
        base = member[: -len("manifest.json")]
        try:
            manifest, files = tool.package(json.loads(zf.read(member)), lambda src: zf.read(base + src), image,
                                           write_boot=write_boot)
        except (ValueError, KeyError) as e:
            raise OtaError(f"{official}: {e}") from e
    output.parent.mkdir(parents=True, exist_ok=True)
    tool.write_zip(output, manifest, files)
    return manifest["build_id"]
