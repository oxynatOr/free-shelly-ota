"""Shelly Gen1 (ESP8266, rBoot): get the official package, build and send a package for Shelly's own updater, and
update or revert a device that already runs ESPHome with gen1_ota.

Experimental. Gen1 has no ESP-IDF partition table and no RPC, so it has no profile: a model is its ID (SHPLG-S, the
`type` of `http://<device>/shelly`) and the partition CSV of the gen1_ota component. Image conversion and the package
itself come from the tools in experimental/gen1, which also run on their own.
"""

from __future__ import annotations

import base64
import datetime as dt
import hashlib
import importlib.util
import json
import re
import socket
import sys
import time
import urllib.request
import zipfile
from pathlib import Path
from typing import Callable

from . import MODULE_DIR
from . import sender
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
    "SHHT-1": ("Shelly H&T", "0251f91a096164f032efaa8b4c5763a289192e52e34b467925e7d6e77220e4bc"),
}
# "name" in the manifest of each official package: it says which model a package is for
MANIFEST_NAMES = {
    "switch1": "SHSW-1", "switch1pm": "SHSW-PM", "switch25": "SHSW-25", "shelly-plug-s": "SHPLG-S", "switch": "SHSW-21",
    "switch1l": "SHSW-L", "shelly-plug-u1": "SHPLG-U1", "shelly-plug2": "SHPLG2-1", "ix3": "SHIX3-1", "uni": "SHUNI-1",
    "shellyem": "SHEM", "shellyem3": "SHEM-3", "rgbw2": "SHRGBW2", "bulb": "SHBLB-1", "color-bulb": "SHCB-1",
    "bulbduo": "SHBDUO-1", "bulb6w": "SHVIN-1", "dimmer": "SHDM-1", "dimmer-l51": "SHDM-2",
    "ht-sensor": "SHHT-1",
}
AP_IP = "192.168.4.1"   # ESPHome on its own `wifi: ap:` network
ESPHOME_PORT = 8267     # where gen1_ota listens: the sign that ESPHome runs
STOCK_AFTER = 90        # s after the download; a stock firmware that still (or again) answers then was not replaced
SETTLE = 15             # s ESPHome has to stay up: gen1_ota confirms the boot after 10 s, before that rBoot may fall back
# ESPHome with gen1_ota has run on a real device of these models from a package of this kind (docs/devices)
ON_HARDWARE = ("SHSW-1", "SHSW-PM", "SHSW-25", "SHPLG-S")
SLEEPS = ("SHHT-1",)    # battery devices: off most of the time, a press of their button wakes them
WAKE_WAIT = 300         # s to press that button
SETTLE_SLEEPS = 3       # s instead of SETTLE: such a device is awake for seconds only, and has to confirm within HT_CONFIRM
HT_COMPONENT = "shelly_ht_gen1"
HT_CONFIRM = 2          # s, the largest gen1_ota.confirm_after that ran on a real H&T
HT_STM_PINS = (4, 5)    # BOOT0 and NRST of its second microcontroller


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


def _seconds(value) -> float | None:
    """A time as ESPHome prints it in a resolved config ("2s", "1500ms", "1min30s"); None if it is not one."""
    units = {"us": 1e-6, "ms": 1e-3, "s": 1, "min": 60, "h": 3600, "d": 86400}
    found = re.findall(r"(\d+(?:\.\d+)?)(us|ms|min|s|h|d)", str(value))
    if not found or "".join(n + u for n, u in found) != str(value).replace(" ", ""):
        return None
    return sum(float(n) * units[u] for n, u in found)


def _pins(node, where: str = ""):
    """(path, GPIO number) of every pin in a resolved config."""
    if isinstance(node, dict):
        if isinstance(node.get("number"), int) and "mode" in node:
            yield where, node["number"]
        for key, value in node.items():
            if key not in ("name", "id"):
                yield from _pins(value, f"{where}.{key}" if where else str(key))
    elif isinstance(node, list):
        for value in node:
            yield from _pins(value, where)
    elif isinstance(node, str) and (m := re.fullmatch(r"GPIO(\d+)", node)):
        yield where, int(m.group(1))


def _check_ht(cfg: dict, ota: dict) -> tuple[list[str], list[str]]:
    """What only the H&T needs: its STM co-processor reads the sensor and decides when the ESP8266 has power."""
    problems, warnings = [], []
    for where, pin in _pins(cfg):
        if pin in HT_STM_PINS:
            problems.append(f"{where} uses GPIO{pin}: on the H&T that is a boot or reset line of its second microcontroller, "
                            "never configure it")
    ht = cfg.get(HT_COMPONENT)
    if not isinstance(ht, dict):
        problems.append(f"no '{HT_COMPONENT}:' block: without this component there are no readings and the device cannot sleep, "
                        "see https://github.com/oxynatOr/esphome-shelly_ht_gen1")
        ht = {}
    elif ht.get("device", "ht") != "ht":
        problems.append(f"{HT_COMPONENT}.device is {ht['device']}, this is an H&T: set device: ht")
    confirm = _seconds(ota.get("confirm_after", "10s"))
    if ota and (confirm is None or confirm > HT_CONFIRM):
        problems.append(f"gen1_ota.confirm_after is {ota.get('confirm_after', '10s')}: set confirm_after: {HT_CONFIRM}s. The new image has "
                        "one boot to confirm itself, before the power is cut")
    if ht and ht.get("send_done", True):
        done = _seconds(ht.get("done_delay", "15s"))
        if confirm is not None and done is not None and done <= confirm:
            problems.append(f"{HT_COMPONENT}.done_delay ({ht.get('done_delay')}) has to be longer than gen1_ota.confirm_after")
        if ht.get("shutdown_mode") != "stock" or not int(ht.get("shutdown_flags", 0)) & 4:
            warnings.append("the H&T will not wake by itself, only by its button: set shutdown_mode: stock and shutdown_flags: 4")
        if not _seconds(ht.get("button_keep_awake", "0s")) and not _seconds(ht.get("keep_awake", "0s")):
            warnings.append("no button_keep_awake: the device is awake for seconds only, too short for an update. Set "
                            "button_keep_awake: 900s")
    return problems, warnings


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
    if name == "SHHT-1":
        more = _check_ht(cfg, ota)
        problems += more[0]
        warnings += more[1]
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


def read_package(name: str, path: Path) -> dict:
    """The manifest of a package made by `gen1 build`, after checking that it is whole and meant for this model."""
    try:
        with zipfile.ZipFile(path) as zf:
            manifest = json.loads(zf.read("manifest.json"))
            fw = manifest["parts"]["fw"]
            image = zf.read(fw["src"])
            stored = all(i.compress_type == zipfile.ZIP_STORED for i in zf.infolist())
    except (OSError, KeyError, ValueError, zipfile.BadZipFile) as e:
        raise OtaError(f"{path} is not a Gen1 package of `gen1 build`: {e}") from e
    if manifest.get("platform") != "esp8266" or not str(manifest.get("build_id", "")).startswith("gen1-ota/"):
        raise OtaError(f"{path} is not a Gen1 package of `gen1 build` (platform or build id).")
    made_for = MANIFEST_NAMES.get(manifest.get("name"))
    if made_for != name:
        raise OtaError(f"{path.name} is a package for {made_for or repr(manifest.get('name'))}, not for {name}.")
    if not stored:
        raise OtaError(f"{path.name} is compressed: Shelly's updater rejects that. Build it again.")
    if hashlib.sha1(image).hexdigest() != fw.get("cs_sha1") or len(image) != fw.get("size"):
        raise OtaError(f"{path.name} is damaged: the app does not match its checksum in the manifest.")
    return manifest


def stock_get(ip: str, path: str, user: str | None = None, password: str | None = None, timeout: float = 10) -> dict:
    """A JSON answer of the Gen1 stock firmware. OSError or ValueError if there is none."""
    request = urllib.request.Request(f"http://{ip}{path}")
    if password:
        login = base64.b64encode(f"{user or 'admin'}:{password}".encode()).decode()
        request.add_header("Authorization", "Basic " + login)
    with urllib.request.urlopen(request, timeout=timeout) as reply:
        return json.loads(reply.read())


def esphome_answers(host: str, port: int, timeout: float = 2) -> bool:
    """True if gen1_ota greets with its 16 random bytes: that needs a running main loop, an open port alone does not.

    The receiver then waits 5 s for a request that does not come, and does nothing else meanwhile: ask only as often
    as needed.
    """
    try:
        with socket.create_connection((host, port), timeout=timeout) as s:
            s.settimeout(8)        # it may still be waiting on the question before
            got = b""
            while len(got) < 16:
                chunk = s.recv(16 - len(got))
                if not chunk:
                    return False
                got += chunk
            return True
    except OSError:
        return False


def esphome_hosts(path: Path, ip: str, given: str | None) -> list[str]:
    """Where ESPHome may show up: the address given, else the device's old one, ESPHome's own network and the name in the file name."""
    if given:
        return [given]
    named = re.match(r".+-gen1-(.+)-\d{8}\.zip$", path.name)
    return [ip, AP_IP] + ([f"{named.group(1)}.local"] if named else [])


def _press(say: Callable[[str], None]) -> None:
    say(f"This device sleeps. Press its button briefly now (a long press may reset it). Waiting up to {WAKE_WAIT} s ...")


def wait_awake(there: Callable[[], bool], *, clock: Callable[[], float] = time.monotonic,
               sleep: Callable[[float], None] = time.sleep) -> bool:
    """Ask there() until it says yes; False after WAKE_WAIT."""
    start = clock()
    while not there():
        if clock() - start >= WAKE_WAIT:
            return False
        sleep(1)
    return True


def port_open(host: str, port: int, timeout: float = 2) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def wait_for_result(ip: str, hosts: list[str], wait: float, *, port: int = ESPHOME_PORT, settle: float = SETTLE,
                    get=stock_get, is_open=esphome_answers,
                    clock: Callable[[], float] = time.monotonic, sleep: Callable[[float], None] = time.sleep) -> tuple[str, str]:
    """After the download: ("esphome", host), ("stock", address) or ("unknown", "").

    The stock is looked for at ip and on its own network: after a fallback from ESPHome it may be on either."""
    stock_hosts = list(dict.fromkeys([ip, sender.DEFAULT_IP]))
    start = clock()
    went_away = False
    while clock() - start < wait:
        for host in hosts:
            if is_open(host, port):
                sleep(settle)
                if is_open(host, port):
                    return "esphome", host
        where = None
        for host in stock_hosts:
            try:
                get(host, "/shelly", timeout=3)
            except (OSError, ValueError):
                continue
            where = host
            break
        if where is None:
            went_away = True
        # Right after the download the stock still answers while it writes: only a comeback, or a long while, counts
        elif went_away or clock() - start >= STOCK_AFTER:
            return "stock", where
        sleep(3)
    return "unknown", ""


ASLEEP = ("Not confirmed: nothing answered this PC. This is normal if the device already sleeps again or joined another network. "
          "Press its button and look for it in Home Assistant or your router.")


def send(name: str, path: Path, ip: str, *, host: str | None = None, port: int = 8000, user: str | None = None,
         password: str | None = None, esphome_host: str | None = None, timeout: float = 300, wait: float = 180,
         assume_yes: bool = False, dry_run: bool = False, say: Callable[[str], None] = print,
         ask: Callable[[str], str] = input, get=stock_get, is_open=esphome_answers, awake=wait_awake) -> None:
    """Hand the package to Shelly's updater and say what runs afterwards. OtaError unless ESPHome does."""
    manifest = read_package(name, path)
    sleeps = name in SLEEPS

    def warn() -> None:
        if manifest["parts"].get("boot", {}).get("update"):
            say("WARNING: this package rewrites the bootloader at 0x0. Keep the power on; a loss then needs UART.")
        say("WARNING: ESPHome does not take over the Shelly's Wi-Fi settings: it uses the ones of your config.")

    if sleeps:
        warn()
        # Everything that takes time comes before the button: the device is awake for a few minutes only
        if not dry_run and not assume_yes:
            if ask("Type 'yes' to flash this device once it is awake: ").strip().lower() != "yes":
                raise OtaError("Cancelled.")
            assume_yes = True

        def there() -> bool:
            try:
                get(ip, "/shelly", timeout=3)
                return True
            except (OSError, ValueError):
                return is_open(ip, ESPHOME_PORT)

        _press(say)
        if not awake(there):
            raise OtaError(f"Nothing answered at {ip} within {WAKE_WAIT} s. Nothing was sent. Is the address right and this PC "
                           f"on the same network? On its own network the address is {sender.DEFAULT_IP}.")
    try:
        info = get(ip, "/shelly")
    except (OSError, ValueError) as e:
        if is_open(ip, ESPHOME_PORT):
            raise OtaError(f"{ip} already runs ESPHome with gen1_ota: update it with experimental/gen1/tools/gen1_ota.py "
                           "push, this command is for Shelly's updater.") from e
        raise OtaError(f"No answer from a Shelly at {ip}: {e}. On its own network the address is {sender.DEFAULT_IP}.") from e
    if info.get("type") != name:
        raise OtaError(f"The device at {ip} is a {info.get('type') or 'Gen2 or newer Shelly'}, not a {name}. Nothing was sent.")
    say(f"Device {ip}: {name}, fw {info.get('fw')}")
    if info.get("auth") and not password:
        raise OtaError("The device has a password set: use --user and --password.")
    host = host or sender.local_ip_for(ip)
    say(f"ZIP: {path.name} (build id {manifest['build_id']})")
    if not sleeps:
        warn()
    if dry_run:
        say("Dry run: nothing was sent.")
        return
    server = sender.FileServer(path, port)
    try:
        if not assume_yes and ask("Type 'yes' to flash this device: ").strip().lower() != "yes":
            raise OtaError("Cancelled.")
    except BaseException:
        server.httpd.server_close()
        raise
    server.start()
    try:
        try:
            reply = get(ip, f"/ota?url={server.url(host)}", user, password, timeout=30)
        except (OSError, ValueError) as e:
            raise OtaError(f"The device did not take the update request: {e}") from e
        say(f"Device accepted the request: {reply.get('status', reply)}")
        if not server.served.wait(timeout):
            raise OtaError(f"The device did not download the ZIP within {timeout:.0f} s. Check that it can reach "
                           f"{host}:{server.port} (firewall, network).")
        say(f"The device downloaded the ZIP. Waiting up to {wait:.0f} s to see what starts; do not cut the power.")
        state, where = wait_for_result(ip, esphome_hosts(path, ip, esphome_host), wait, get=get, is_open=is_open,
                                       settle=SETTLE_SLEEPS if sleeps else SETTLE)
    finally:
        server.stop()
    if state == "esphome":
        say(f"Done: ESPHome is running at {where}.")
    elif state == "stock":
        raise OtaError("The stock firmware answers again: ESPHome did not start and the device fell back, or the update was "
                       "not written. If it comes back again and again, see --write-boot in docs/commands.md#gen1.")
    elif sleeps:
        raise OtaError(ASLEEP)
    else:
        raise OtaError("Not confirmed: neither ESPHome nor the stock firmware answered this PC. This is normal if ESPHome "
                       "joined a network this PC is not on. Look for it in your router; if its Wi-Fi fails it opens the "
                       "network of `wifi: ap:`.")


def _wait_for_receiver(ip: str, say: Callable[[str], None], awake, reachable) -> None:
    _press(say)
    if not awake(lambda: reachable(ip, ESPHOME_PORT)):
        raise OtaError(f"Nothing answered at {ip}:{ESPHOME_PORT} within {WAKE_WAIT} s. Nothing was sent. Is the address right, and "
                       "does the image it runs have gen1_ota with its own protocol?")


def push(image: bytes, ip: str, password: bytes, *, hosts: list[str], wait: float = 120, assume_yes: bool = False,
         sleeps: bool = False, say: Callable[[str], None] = print, ask: Callable[[str], str] = input, get=stock_get,
         is_open=esphome_answers, sleep: Callable[[float], None] = time.sleep, awake=wait_awake, reachable=port_open) -> None:
    """A new app for a device that runs ESPHome with gen1_ota. OtaError unless ESPHome answers afterwards.
    sleeps: a battery device, so wait for its button first."""
    say(f"Image: {len(image)} bytes, to {ip}")
    if not assume_yes and ask("Type 'yes' to update this device: ").strip().lower() != "yes":
        raise OtaError("Cancelled.")
    if sleeps:
        _wait_for_receiver(ip, say, awake, reachable)
    try:
        reply = _tool("gen1_ota").send(image, ip, ESPHOME_PORT, password)
    except OSError as e:
        raise OtaError(f"No update at {ip}:{ESPHOME_PORT}: {e}. Is the device up, on this network and running gen1_ota?") from e
    if reply != "OK":
        hint = " The device still has the password of the image it runs: give it with --password-file." if "auth" in reply else ""
        raise OtaError(f"The device refused the image: {reply or 'no reply'}.{hint}")
    say(f"Image accepted. Waiting up to {wait:.0f} s for the device to restart; do not cut the power.")
    sleep(5)                                    # it installs and restarts now
    state, where = wait_for_result(ip, hosts, wait, get=get, is_open=is_open, settle=SETTLE_SLEEPS if sleeps else SETTLE)
    if state == "esphome":
        say(f"Done: ESPHome is running at {where}. It does not say which version: check your change.")
    elif state == "stock":
        raise OtaError("The stock firmware answers: the new image did not start and the device fell back.")
    elif sleeps:
        raise OtaError(ASLEEP)
    else:
        raise OtaError("Not confirmed: the image was accepted, but nothing answered this PC afterwards. Look for the device in "
                       "your router; if its Wi-Fi fails it opens the network of `wifi: ap:`.")


def wait_for_stock(hosts: list[str], wait: float, *, get=stock_get, clock: Callable[[], float] = time.monotonic,
                   sleep: Callable[[float], None] = time.sleep) -> tuple[str, dict] | None:
    """(address, /shelly answer) of the first stock firmware that answers, else None."""
    start = clock()
    while clock() - start < wait:
        for host in hosts:
            try:
                return host, get(host, "/shelly", timeout=3)
            except (OSError, ValueError):
                pass
        sleep(3)
    return None


def restore(ip: str, password: bytes, *, wait: float = 120, assume_yes: bool = False, sleeps: bool = False,
            say: Callable[[str], None] = print, ask: Callable[[str], str] = input, get=stock_get,
            sleep: Callable[[float], None] = time.sleep, awake=wait_awake, reachable=port_open) -> None:
    """Tell ESPHome (gen1_ota) to start the stock firmware in the other slot. OtaError unless the stock answers."""
    say(f"Back to the stock firmware: {ip}. ESPHome stays in its slot; `gen1 send` brings it back.")
    if not assume_yes and ask("Type 'yes' to leave ESPHome: ").strip().lower() != "yes":
        raise OtaError("Cancelled.")
    if sleeps:
        _wait_for_receiver(ip, say, awake, reachable)
    try:
        reply = _tool("gen1_ota").revert(ip, ESPHOME_PORT, password)
    except OSError as e:
        raise OtaError(f"No answer from {ip}:{ESPHOME_PORT}: {e}. Is the device up, on this network and running gen1_ota?") from e
    if reply != "OK":
        hint = " Give the password of the image it runs with --password-file." if "auth" in reply else ""
        raise OtaError(f"The device refused: {reply or 'no reply'}.{hint}")
    say(f"Accepted. Waiting up to {wait:.0f} s for the stock firmware ...")
    sleep(5)
    found = wait_for_stock([ip, sender.DEFAULT_IP] if ip != sender.DEFAULT_IP else [ip], wait, get=get, sleep=sleep)
    if found is None:
        raise OtaError("Not confirmed: the device switched over, but no stock firmware answered this PC. It uses its own old "
                       f"Wi-Fi settings; without them it opens its own network with the address {sender.DEFAULT_IP}."
                       + (" It may also sleep already: press its button." if sleeps else ""))
    where, info = found
    say(f"Done: the stock firmware answers at {where}: {info.get('type')}, fw {info.get('fw')}.")
