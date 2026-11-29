"""Pack a Tasmota image into an official Shelly OTA ZIP (experimental; ESP32-C3 and ESP32-C6, dev boards only so far).

What the package holds (run on an ESP32-C6 dev board 2026-11-05, see docs/research/tasmota.md):
  boot     Tasmota's bootloader; its flash size nibble is set to the device's, the appended SHA-256 recomputed
  pt       Shelly's partition table bytes, but addressed at 0x8000: Tasmota's bootloader and app read it there
  otadata  erased
  app      Tasmota's firmware.bin
  fs       erased (Shelly's file system is of no use to Tasmota). Tasmota itself always uses the partition fs_1, see docs/tasmota.md
The installer writes the parts where the manifest says, so Shelly's table moves from 0x10000 to 0x8000 and its loader is gone.
"""

from __future__ import annotations

import hashlib
import json
import re
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from . import bootswap, builder, secrets_check
from .builder import OtaError
from .devicegen import parse_partitions
from .profile import Profile

TASMOTA_PT_OFFSET = builder.RELOCATED_PT_ADDR   # 0x8000: CONFIG_PARTITION_TABLE_OFFSET of Tasmota's Arduino libs; the same address `build --pt-addr` uses
SUPPORTED = ("esp32c3", "esp32c6")   # both run on dev boards only
ENVIRONMENTS = {"esp32c3": "tasmota32c3", "esp32c6": "tasmota32c6"}
DEFAULT_BOOT_MIN_VERSION = "1.0.9"  # above every loader seen (1.0.3), so the installer writes the bootloader
MIN_APP_SLOT = 0x230000             # Tasmota 16.0.0 is about 2.2 MB; the Gen2 C3 "Mini" devices have 1.6 MB slots
# Devices the package would build for, but where plain Tasmota is not expected to work (none of them was tried).
UNSUITABLE = {
    "HTG3": "it runs on batteries and this build is not set up for deep sleep, so expect empty batteries",
    "PresenceG4": "no Tasmota support for its presence sensor is known",
    "RGBCCTBulbG3": "Tasmota 16.0.0 has no driver for its LED chip (KP18068), so the lamp would stay dark",
}


@dataclass
class Project:
    """What a Tasmota project file says. The file looks like an ESPHome one (wifi:, mqtt:, !secret) so that the
    credential check of `build` understands it."""
    environment: str | None = None
    tag: str | None = None                      # Tasmota release tag to build (default: compile_tasmota.DEFAULT_TAG)
    wifi: dict = field(default_factory=dict)    # ssid, password
    static_ip: dict = field(default_factory=dict)  # address, gateway, subnet, dns, dns2
    mqtt: dict = field(default_factory=dict)    # host, port, user, password
    backlog: str | None = None                  # commands run at the first start (USER_BACKLOG)


class _Loader(secrets_check._Loader):
    pass


def load_project(path: Path, secrets_file: Path | None = None) -> Project:
    """Read a Tasmota project file; `!secret name` is looked up in secrets.yaml next to it."""
    path = Path(path)
    if not path.is_file():
        raise OtaError(f"Tasmota project file not found: {path}")
    secrets = secrets_check._read_secrets(secrets_file or path.parent / "secrets.yaml")
    raw = yaml.load(path.read_text(encoding="utf-8"), Loader=_Loader) or {}
    if not isinstance(raw, dict):
        raise OtaError(f"{path.name}: the file must be a YAML mapping (environment:, wifi:, static_ip:, mqtt:, backlog:).")
    known = {"environment", "tag", "wifi", "static_ip", "mqtt", "backlog"}
    unknown = sorted(set(raw) - known)
    if unknown:
        raise OtaError(f"{path.name}: unknown key(s) {', '.join(unknown)}. Allowed: {', '.join(sorted(known))}.")

    def value(v):
        if isinstance(v, secrets_check._SecretRef):
            if v.name not in secrets:
                raise OtaError(f"{path.name}: !secret {v.name} is not in secrets.yaml.")
            return secrets[v.name]
        return v

    def block(name: str, keys: tuple[str, ...]) -> dict:
        data = raw.get(name) or {}
        if not isinstance(data, dict):
            raise OtaError(f"{path.name}: '{name}:' must be a mapping.")
        bad = sorted(set(data) - set(keys))
        if bad:
            raise OtaError(f"{path.name}: unknown key(s) under {name}: {', '.join(bad)}. Allowed: {', '.join(keys)}.")
        return {k: value(v) for k, v in data.items() if v is not None}

    project = Project(
        environment=value(raw.get("environment")), tag=value(raw.get("tag")),
        wifi=block("wifi", ("ssid", "password", "ap_on_failure")),
        static_ip=block("static_ip", ("address", "gateway", "subnet", "dns", "dns2")),
        mqtt=block("mqtt", ("host", "port", "user", "password")),
        backlog=value(raw.get("backlog")),
    )
    if not isinstance(project.wifi.get("ap_on_failure", True), bool):
        raise OtaError(f"{path.name}: wifi: ap_on_failure must be true or false.")
    missing = [k for k in ("address", "gateway", "subnet") if project.static_ip and k not in project.static_ip]
    if missing:
        raise OtaError(f"{path.name}: static_ip: needs {', '.join(missing)} (Tasmota's defaults 192.168.1.x would be used otherwise).")
    if project.static_ip and not project.wifi.get("ssid"):
        raise OtaError(f"{path.name}: static_ip: only makes sense together with wifi: ssid.")
    return project


def _c_string(text, what: str) -> str:
    text = str(text)
    if any(ord(c) < 32 for c in text):
        raise OtaError(f"{what} contains a control character (a line break?).")
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


def override_header(project: Project) -> str:
    """The user_config_override.h that gives Tasmota these defaults (they apply when Tasmota has no settings yet; settings saved
    later win)."""
    defines: list[tuple[str, str]] = []
    if project.wifi.get("ssid"):
        defines.append(("STA_SSID1", _c_string(project.wifi["ssid"], "wifi: ssid")))
        if project.wifi.get("password"):
            defines.append(("STA_PASS1", _c_string(project.wifi["password"], "wifi: password")))
        if project.wifi.get("ap_on_failure", True):
            # Tasmota's default (WIFI_RETRY) never opens the access point once an SSID is set: a typo would lock you out
            defines.append(("WIFI_CONFIG_TOOL", "WIFI_MANAGER"))
    ip = project.static_ip
    for key, name in (("address", "WIFI_IP_ADDRESS"), ("gateway", "WIFI_GATEWAY"), ("subnet", "WIFI_SUBNETMASK"),
                      ("dns", "WIFI_DNS"), ("dns2", "WIFI_DNS2")):
        if ip.get(key):
            defines.append((name, _c_string(ip[key], f"static_ip: {key}")))
    if ip.get("gateway") and not ip.get("dns"):
        defines.append(("WIFI_DNS", _c_string(ip["gateway"], "static_ip: gateway")))   # Tasmota's default DNS is 192.168.1.1
    mqtt = project.mqtt
    if mqtt.get("host"):
        defines.append(("MQTT_HOST", _c_string(mqtt["host"], "mqtt: host")))
    if mqtt.get("port") is not None:
        port = mqtt["port"]
        if not isinstance(port, int) or isinstance(port, bool) or not 1 <= port <= 65535:
            raise OtaError("mqtt: port must be a number from 1 to 65535.")
        defines.append(("MQTT_PORT", str(port)))
    if mqtt.get("user"):
        defines.append(("MQTT_USER", _c_string(mqtt["user"], "mqtt: user")))
    if mqtt.get("password"):
        defines.append(("MQTT_PASS", _c_string(mqtt["password"], "mqtt: password")))
    if project.backlog:
        defines.append(("USER_BACKLOG", _c_string(project.backlog, "backlog")))
    seen: dict[str, str] = {}
    for name, val in defines:      # a later entry for the same name wins
        seen[name] = val
    lines = ["// Generated by free-shelly-ota (build --tasmota). Holds credentials: do not commit, do not share.",
             "#ifndef _USER_CONFIG_OVERRIDE_H_", "#define _USER_CONFIG_OVERRIDE_H_", ""]
    for name, val in seen.items():
        lines += [f"#ifdef {name}", f"#undef {name}", "#endif", f"#define {name} {val}", ""]
    lines.append("#endif")
    return "\n".join(lines) + "\n"


APP_MARKER = b"arendst/Tasmota"   # in every Tasmota app image, in no ESPHome one


def is_tasmota_package(zip_path: Path) -> bool:
    """Whether the app part of the package is Tasmota, so that `send` words its messages for it. False if it cannot be read."""
    try:
        with zipfile.ZipFile(zip_path) as zf:
            parts = json.loads(zf.read("manifest.json"))["parts"]
            return APP_MARKER in zf.read(parts["app"]["src"])
    except (OSError, KeyError, ValueError, zipfile.BadZipFile):
        return False


def default_environment(profile: Profile) -> str:
    if profile.platform not in SUPPORTED:
        raise OtaError(f"Tasmota has only been tried on ESP32-C3 and ESP32-C6 boards so far; {profile.name} is {profile.platform}. "
                       f"See docs/research/tasmota.md.")
    return ENVIRONMENTS[profile.platform]


def check_device(profile: Profile, allow_unsuitable: bool = False) -> list[str]:
    """Refuse, before anything is compiled or downloaded, a device Tasmota does not fit (OtaError) or is not expected to work
    on (OtaError unless allow_unsuitable, then a warning)."""
    default_environment(profile)   # refuses other chips
    if profile.app_slot_size < MIN_APP_SLOT:
        raise OtaError(f"Tasmota does not fit {profile.name}: its app slot holds {profile.app_slot_size / 1024:.0f} KB, "
                       "Tasmota's image is about 2.2 MB.")
    reason = UNSUITABLE.get(profile.name)
    if reason is None:
        return []
    if not allow_unsuitable:
        raise OtaError(f"Tasmota is not expected to work on {profile.name}: {reason}.\n"
                       "  Only for tests, for example on a dev board: add --allow-unsuitable.")
    return [f"--allow-unsuitable: Tasmota is not expected to work on {profile.name}: {reason}."]


def patch_bootloader(tasmota_boot: bytes, shelly_boot: bytes, platform: str) -> tuple[bytes, list[str]]:
    """Tasmota's bootloader for the device: flash size and minimum chip revision taken from Shelly's loader, SHA-256 recomputed.

    Chip, flash mode and frequency must already be equal (else OtaError). Tasmota's board file sets the size to 4 MB, and
    Tasmota may allow older chip revisions than Shelly does; both are set to the device's values. A bootloader that asks for
    a newer chip than Shelly's does is refused.
    """
    mine = bytearray(bootswap.verify_image(tasmota_boot, "Tasmota bootloader"))
    theirs = bootswap.verify_image(shelly_boot, "Shelly bootloader")
    for label, sl in (("flash mode", slice(2, 3)), ("chip id", slice(12, 14))):
        if mine[sl] != theirs[sl]:
            raise OtaError(bootswap._header_mismatch_message(label, bytes(mine[sl]), theirs[sl], platform, "Tasmota"))
    if mine[3] & 0x0F != theirs[3] & 0x0F:
        raise OtaError(bootswap._header_mismatch_message("flash size/frequency", bytes(mine[3:4]), theirs[3:4], platform, "Tasmota"))
    # esp_image_header_t: byte 14 the old revision field, bytes 15-16 the minimum revision (major * 100 + minor)
    if mine[14] > theirs[14] or int.from_bytes(mine[15:17], "little") > int.from_bytes(theirs[15:17], "little"):
        raise OtaError(bootswap._header_mismatch_message("minimum chip revision", bytes(mine[14:15]), theirs[14:15], platform, "Tasmota"))
    notes = []
    if mine[3] != theirs[3]:
        notes.append(f"Tasmota's bootloader says {bootswap._describe('flash size/frequency', bytes(mine[3:4]), platform)}; "
                     f"patched to the device's {bootswap._describe('flash size/frequency', theirs[3:4], platform)} "
                     f"and the SHA-256 recomputed.")
    if mine[14:17] != theirs[14:17]:
        notes.append("Tasmota's bootloader allows older chip revisions than the device's loader; the minimum revision is set to "
                     "Shelly's value and the SHA-256 recomputed.")
    if notes:
        mine[3] = theirs[3]
        mine[14:17] = theirs[14:17]
        if mine[23] == 1:
            mine[-32:] = hashlib.sha256(bytes(mine[:-32])).digest()
    bootswap.verify_image(bytes(mine), "patched Tasmota bootloader")
    return bytes(mine), notes


def build(profile: Profile, firmware: Path, bootloader: Path, official_zip: Path, output: Path, *,
          boot_min_version: str | None = None, tag: str | None = None,
          secrets: dict[str, list[bytes]] | None = None, fail_on_secrets: bool = False,
          release: str | None = None) -> builder.BuildResult:
    """Write the Tasmota package. firmware is Tasmota's firmware.bin, bootloader its bootloader.bin (same build).

    release: the images are Tasmota's own release files of this tag (see tasmota_release): there are no settings of the user in
    them, so there is nothing to check for credentials."""
    tag = builder.check_tag(tag)
    default_environment(profile)  # refuses other chips
    if boot_min_version and not re.fullmatch(r"\d+\.\d+\.\d+", boot_min_version):
        raise OtaError("--boot-min-version must look like 1.0.9.")
    builder.check_output_is_no_input(output, official_zip, firmware, bootloader)
    profile = builder.resolve_layout(profile, official_zip)   # a profile with several flash layouts: the one of this package
    app = Path(firmware).read_bytes()
    if len(app) > profile.app_slot_size:
        raise OtaError(f"Tasmota's image is {len(app)} bytes, the app slot of {profile.name} only holds {profile.app_slot_size}.")
    warnings = builder.check_app_image(app, profile.platform, profile.app_slot_size, profile.app_ptn)

    secrets_found: list[str] | None = None
    if release:
        warnings.append(f"Tasmota's own release image {release}: no Wi-Fi is set. After the install Tasmota opens its access point "
                        "(tasmota-XXXXXX-NNNN, http://192.168.4.1) for 3 minutes; restart the device if you miss it.")
    elif secrets is not None:
        secrets_found = sorted(secrets_check.scan(app, secrets))
        if secrets_found:
            warnings.append("CREDENTIALS IN THE IMAGE: " + ", ".join(secrets_found) + " are stored in plain text in this "
                            "package. Do not share, upload or commit it.")
            if fail_on_secrets:
                raise OtaError("The image contains credentials (" + ", ".join(secrets_found) + "); --fail-on-secrets is set.")
    else:
        warnings.append("Credentials were not checked (no secrets.yaml next to the project file and no --secrets).")

    with zipfile.ZipFile(builder.require_zip(official_zip, "official ZIP")) as original:
        manifest = builder.read_official_manifest(original, profile.package_name)
        if manifest.get("platform") and manifest["platform"] != profile.platform:
            raise OtaError(f"Package platform {manifest['platform']!r} != profile {profile.platform!r}.")
        layout = builder.package_layout_problems(profile, original, manifest)
        if layout:
            raise OtaError(f"The official package {manifest['name']} {manifest['version']} has another flash layout than the "
                           f"{profile.name} profile: {'; '.join(layout)}. Nothing was built.")
        parts = manifest["parts"]
        for key in ("boot", "pt", "otadata", "fs"):
            if key not in parts or "src" not in parts[key]:
                raise OtaError(f"The official package has no '{key}' part; this package type needs it.")
        shelly_pt = original.read(parts["pt"]["src"])
        entries = parse_partitions(shelly_pt)
        low = min((e["offset"] for e in entries), default=0)
        if low < TASMOTA_PT_OFFSET + 0x1000:
            raise OtaError(f"A partition of the device starts at 0x{low:x}, in the way of a table at 0x{TASMOTA_PT_OFFSET:x}.")
        shelly_boot = original.read(parts["boot"]["src"])
        boot, boot_notes = patch_bootloader(Path(bootloader).read_bytes(), shelly_boot, profile.platform)
        if parts["boot"].get("addr", 0) + len(boot) > TASMOTA_PT_OFFSET:
            raise OtaError("Tasmota's bootloader does not fit in front of the partition table at 0x8000.")
        warnings += boot_notes

        old_min = parts["boot"].get("min_version")
        target = boot_min_version or profile.boot_min_version or DEFAULT_BOOT_MIN_VERSION
        parts["boot"]["min_version"] = target
        warnings.append(f"boot min_version set from {old_min} to {target}, so that the Shelly installer writes the bootloader.")

        replacements = {
            parts["boot"]["src"]: boot,
            parts["otadata"]["src"]: b"\xff" * parts["otadata"]["size"],
            parts["app"]["src"]: app,
            parts["fs"]["src"]: b"\xff" * parts["fs"]["size"],
        }
        for key in ("boot", "otadata", "app", "fs"):
            data = replacements[parts[key]["src"]]
            parts[key]["size"] = len(data)
            parts[key]["cs_sha256"] = hashlib.sha256(data).hexdigest()
        old_pt = parts["pt"].get("addr", 0x10000)
        parts["pt"]["addr"] = TASMOTA_PT_OFFSET
        warnings.append("TASMOTA, THE WAY BACK IS EXPERIMENTAL: the package replaces Shelly's bootloader and moves the partition "
                        f"table from 0x{old_pt:x} to 0x{TASMOTA_PT_OFFSET:x}. Shelly's updater is gone after the install. Going back over the "
                        "network worked on a dev board only as long as Tasmota had never been updated; after any Tasmota update it ended in a boot loop that only UART "
                        "ended (read docs/tasmota.md first, do not count on it). Otherwise only UART (with a flash backup) brings the device back. The installer must write the app to slot 0 "
                        "(send checks that; send --slot-swap helps). Experimental: run on dev boards only (ESP32-C3 and ESP32-C6).")
        warnings.append("Shelly's file system image is replaced by an erased one. Tasmota keeps its settings in the partition fs_1: "
                        "settings of an earlier Tasmota there win over this package's defaults.")
        if "nvs" in parts:
            warnings.append("NVS part is included: applying this package wipes NVS (settings of the stock firmware).")

        output.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_STORED) as result:
            for entry in original.namelist():
                if entry == "manifest.json":
                    data = json.dumps(manifest, separators=(",", ":")).encode()
                else:
                    data = replacements.get(entry) or original.read(entry)
                result.writestr(entry, data)

    with zipfile.ZipFile(output) as check:
        written = builder.read_official_manifest(check, profile.package_name)
    return builder.BuildResult(
        output=output, sha256=hashlib.sha256(output.read_bytes()).hexdigest(), app_size=len(app),
        app_sha256=hashlib.sha256(app).hexdigest(), parts=list(written["parts"]), dropped=[],
        official_version=manifest["version"], official_build_id=manifest.get("build_id"), tag=tag, warnings=warnings,
        replaced=["boot", "otadata", "pt", "fs"], secrets_found=secrets_found,
        profile_name=profile.name, profile_revision=profile.revision,
        options={"firmware": "tasmota", "pt_offset": TASMOTA_PT_OFFSET, "boot_min_version": target, "tag": tag,
                 **({"release": release} if release else {})},
    )
