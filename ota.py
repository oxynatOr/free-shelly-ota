#!/usr/bin/env python3
"""Pack an ESPHome app image into an official-style Shelly OTA ZIP (Gen2 ESP32, Gen3 ESP32-C3, Gen4 ESP32-C6).

The app part is replaced; the rest comes from the official Shelly ZIP. With --esphome-factory the bootloader and otadata
are replaced as well.
"""

from __future__ import annotations

import argparse
import contextlib
import getpass
import json
import os
import shutil
import sys
import tempfile
import zipfile
import textwrap
from pathlib import Path

from shelly_ota import startcheck

startcheck.require()                # before the imports below: an old Python or a missing PyYAML would end in a traceback

from shelly_ota import (MODULE_DIR, apicheck, ble, buildinfo, builder, cacert, calib, compile as compile_, compile_tasmota, devicegen, devkit, doctor, firmware, gen1, lint, logview, logwatch,
                        pinout, profile, rpc, secrets_check, sender, tasmota, tasmota_release, ui,
                        webjob)
from shelly_ota.logview import Level

LOG_FILE_AUTO = "<auto>"    # --log-file without a path

DESCRIPTION = ("Pack your ESPHome app image into an official-style Shelly OTA ZIP (Gen2 ESP32, Gen3 ESP32-C3, Gen4 ESP32-C6) "
               "and send it to the device.")

# One list for the command groups: it feeds `ota.py -h` and the sub-commands, and a test checks that no command is missing.
COMMANDS = [
    ("Prepare", [
        ("fetch", "get the official firmware ZIP (downloads if missing)"),
        ("add-device", "create a device profile from an official ZIP"),
        ("partition-csv", "write the stock partition table as ESPHome partitions CSV"),
        ("config", "write an ESPHome config skeleton from the known pins"),
    ]),
    ("Build", [
        ("build", "build an OTA ZIP from your app image"),
    ]),
    ("Gen1 (experimental)", [
        ("gen1", "Shelly Gen1 (ESP8266): install ESPHome, update it, go back to stock"),
    ]),
    ("Deploy", [
        ("send", "send a ZIP to a Shelly (it downloads from this PC)"),
        ("restore", "send the cached official firmware back to a Shelly"),
        ("ble", "Bluetooth: give a device without Wi-Fi (e.g. Zigbee firmware) its Wi-Fi"),
        ("log", "show the live debug log of a Shelly"),
        ("web", "flash assistant in the browser"),
    ]),
    ("Tools", [
        ("doctor", "check what this PC has: Python, packages, compiler, cached firmware"),
        ("inspect", "show and verify an OTA ZIP"),
        ("calib", "read the meter's factory calibration from a flash dump"),
        ("devkit", "write a flash image of a package for a dev board"),
        ("ca", "take Shelly's root CA out of a package, for --cafile"),
        ("list", "show devices and cached firmware"),
        ("profiles", "list the device profiles with their revision, check devices/profiles.lock"),
        ("clean", "delete old ZIPs in out/ (shows what, needs --yes)"),
        ("colors", "show every message color once, and whether colors are on"),
    ]),
]
COMMAND_HELP = {name: text for _, items in COMMANDS for name, text in items}

TOP_OPTIONS = [
    ("-h, --help", "show this help"),
    ("--version", "show the version (in a git checkout also branch, commit and date)"),
    ("--color WHEN", "colored messages: auto (default: only in a terminal, not with NO_COLOR), always or never; "
                     "goes before the command"),
]
TYPICAL_RUN = [
    "python ota.py fetch PlugMG3",
    "python ota.py build PlugMG3 app.ota.bin --esphome-factory app.factory.bin --esphome-yaml app.yaml",
    "python ota.py send PlugMG3 out/PlugMG3-app-<date>.zip --ip <device IP> --watch 120",
]
BEFORE_YOU_FLASH = [
    "A built ZIP can hold your Wi-Fi/API secrets: never share it (build warns; --fail-on-secrets stops).",
    "Applying it wipes NVS (Wi-Fi, settings) unless you --drop nvs.",
    "--esphome-factory replaces Shelly's bootloader. If that does not suit a device, only UART recovers it: keep UART ready.",
    "The installer must write the app to slot 0: send reads the target slot first and tells you to run restore "
    "if it would write to slot 1.",
    "restore works only while Shelly firmware still runs.",
]
RESTORE_HELP = ("note: restore works only while Shelly firmware still runs; a device that already runs\n"
                "ESPHome does not answer (UART is the way back). The official package may reset NVS and\n"
                "otadata: Wi-Fi and settings can be lost.")
PC_GROUP = "this PC"
CAFILE_HELP = "check TLS against the CA certificates in PEM only (default: Shelly's root CA, taken from a package)"
SLOT_SWAP_HELP = ("EXPERIMENTAL, seen working on two dev boards only: if the installer will write to slot 1, send the package with "
                  "app_0/app_1 subtypes swapped in its partition table (labels and addresses stay Shelly's), so ESPHome's "
                  "bootloader starts slot 1; no restore first. Needs a package built with build --tasmota, or with --esphome-factory and --pt-addr "
                  "0x8000 (the table has to be moved: at Shelly's address it would not work) and a readable target slot. The installer writes the table to flash: if it goes wrong, a serial connection and a flash "
                  "dump are needed to bring the device back. Going back to Shelly's firmware afterwards worked on two dev boards (ESPHome OTA of Shelly's app image, then restore; see the docs)")


PT_ADDR_HELP = ("EXPERIMENTAL, seen working on dev boards, and on a real device with a plain send: move the partition table to ADDR (only 0x8000) instead of "
                "writing it where Shelly's is. Needs --esphome-factory from an ESPHome build that leaves "
                "CONFIG_PARTITION_TABLE_OFFSET unset. Shelly's own table stays untouched. For send --slot-swap. The installer "
                "writes the table to flash: if it goes wrong, a serial connection and a flash dump are needed. "
                "Going back to Shelly's firmware afterwards worked on two dev boards (ESPHome OTA of Shelly's app image, then restore; see the docs)")


def cmd_list(args) -> None:
    names = profile.list_devices()
    profiles = {name: profile.load_profile(name) for name in names}
    name_w = max((len(n) for n in names), default=0)
    if args.details:
        title_w = max((len(p.display_name) for p in profiles.values()), default=0)
        for name in names:
            p = profiles[name]
            ui.say(f"{name:{name_w}s}  {p.display_name:{title_w}s}  app size="
                   f"{'/'.join(f'0x{v.app_slot_size:x}' for v in p.variants())}  profile rev {p.revision}")
            for ver in firmware.list_versions(name):
                meta_path = firmware.FW_DIR / name / ver / "meta.json"
                build_id = json.loads(meta_path.read_text(encoding="utf-8")).get("build_id") if meta_path.is_file() else None
                ui.say(f"    fw {ver}  {build_id or ''}")
        return
    # one line per device; the device title is shortened so the line fits the terminal
    width = shutil.get_terminal_size((100, 24)).columns
    rows = [(name, profiles[name].display_name, "/".join(f"0x{v.app_slot_size:x}" for v in profiles[name].variants()),
             ", ".join(firmware.list_versions(name)) or "-") for name in names]
    slot_w = max((len(r[2]) for r in rows), default=0)
    fw_w = max((len(r[3]) for r in rows), default=0)
    title_w = max(10, min(max((len(r[1]) for r in rows), default=0), width - name_w - slot_w - fw_w - 6))
    for name, title, slot, fws in rows:
        if len(title) > title_w:
            title = title[:title_w - 2] + ".."
        ui.say(f"{name:{name_w}s}  {title:{title_w}s}  {slot:{slot_w}s}  {fws}")
    ui.say("(app slot size and cached firmware versions; --details shows revision and build ids)")


def cmd_colors(args) -> None:
    reason = ui.why_off(args.color, sys.stdout.isatty(), os.environ)
    ui.say(f"Colors are {'OFF: ' + reason if reason else 'ON'} (--color {args.color}). Every line below is one level:")
    ui.say("OK: success")
    ui.say("NOTE: information")
    ui.say("WARNING: a warning")
    ui.say("WARNING: critical warning (for example: this package replaces Shelly's bootloader)")
    ui.say("Error: something failed")
    ui.say("  log| a line of the device's debug log")
    ui.say("plain text, no level")
    ui.say("If raw codes such as [32m show up in front of the words, this console does not understand ANSI "
           "colors: use Windows Terminal, or --color never.")


def cmd_profiles(args) -> None:
    if args.check_api:
        names = [profile.load_profile(args.device).name] if args.device else profile.list_devices()
        cafile = args.cafile
        if not cafile and not args.insecure:
            first = profile.load_profile(names[0])
            cafile, _ = firmware.shelly_root(profile.load_profile(first.parent).update_id if first.parent else first.update_id)
        attention = apicheck.check_api(names, download=args.download, insecure=args.insecure, cafile=cafile, out=ui.say)
        if attention:
            raise builder.OtaError(f"{len(attention)} profile(s) need attention: {', '.join(attention)}.")
        return
    if args.device or args.download or args.insecure or args.cafile:
        raise builder.OtaError("DEVICE, --download, --insecure and --cafile belong to --check-api.")
    if args.update_lock:
        lock = profile.write_lock()
        ui.say(f"Wrote devices/{profile.LOCK_FILE} ({len(lock)} profiles)")
    names = profile.list_devices()
    name_w = max((len(n) for n in names), default=0)
    for name in names:
        ui.say(f"{name:{name_w}s}  revision {profile.load_profile(name).revision:<3d} content {profile.content_hash(name)}")
    problems = profile.check_lock()
    for problem in problems:
        ui.say(f"WARNING: {problem}")
    if problems:
        raise builder.OtaError(f"{len(problems)} profile problem(s); see above.")


def _fetch_official(p, *, refresh=False, version=None, insecure=False, cafile=None, channel="stable",
                    from_version=None):
    """Fetch for a profile; variants (profile.parent) are looked up in their parent's update reply."""
    channel = "beta" if p.channel == "beta" else channel  # a -beta profile is for the beta channel
    if p.parent:
        parent = profile.load_profile(p.parent)
        return firmware.fetch(p.package_name, parent.update_id, refresh=refresh, version=version,
                              insecure=insecure, cafile=cafile, alt=p.update_id, channel=channel,
                              from_version=from_version)
    return firmware.fetch(p.package_name, p.update_id, refresh=refresh, version=version, insecure=insecure,
                          cafile=cafile, channel=channel, from_version=from_version)


def cmd_fetch(args) -> None:
    p = profile.load_profile(args.device)
    path = _fetch_official(p, refresh=args.refresh, version=args.version, insecure=args.insecure, cafile=args.cafile,
                           channel=args.channel, from_version=args.from_version)
    ui.say(f"Official firmware: {path}")
    with zipfile.ZipFile(path) as zf:
        manifest = builder.read_official_manifest(zf)
        p = builder.variant_for_zip(p, zf, manifest) or p
        for problem in builder.package_layout_problems(p, zf, manifest):
            ui.say(f"WARNING: this package has another flash layout than the {p.name} profile: {problem}. "
                   f"`build` refuses it.")


def cmd_add_device(args) -> None:
    path, info = devicegen.create_profile(args.zip, name=args.name, force=args.force, parent=args.parent)
    firmware.store_zip(info["package"], args.zip.read_bytes(), source=f"local file: {args.zip.name}")
    ui.say(f"Wrote {path.name}: {info['ptn']} @0x{info['slot_offset']:x}, slot 0x{info['slot_size']:x}")
    ui.say(f"Stored the ZIP in {firmware.FW_DIR / info['package']}")


def _ask(question: str) -> str:
    """A question on stderr, so that `partition-csv ... > file.csv` keeps only the table in the file."""
    sys.stderr.write(question)
    sys.stderr.flush()
    return sys.stdin.readline().strip()


def _ask_download(args, missing: str) -> bool:
    """Whether to download: --download, or a yes in the terminal."""
    if args.download:
        return True
    if not (sys.stdin.isatty() and sys.stderr.isatty()):
        return False
    return _ask(f"{missing}\nDownload it now? [y/N] ").lower() in ("y", "yes")


def _cached_official(p, wanted, version: str | None, channel: str) -> Path | None:
    """The cached official package: `version`, else the newest stable one, or with --channel beta (and for a -beta
    profile) the newest beta. `wanted`: a layout the package must have. OtaError if only the other channel has it."""
    beta = channel == "beta" or p.channel == "beta"
    if wanted:
        found = firmware.zip_for_layout(wanted, version, prerelease=beta)
        if found is None and not version and not beta and firmware.zip_for_layout(wanted, prerelease=True):
            raise builder.OtaError(f"Only a beta in the cache has this flash layout ({wanted.csv_name}). "
                                   "Add --channel beta to use it.")
        return found
    return firmware.cached_zip(p.package_name, version, prerelease=beta)


def _partition_csv_package(p, args) -> Path:
    """The official package to read the table from: --official, the cache, or (asked or --download) the update API."""
    wanted = None
    if args.layout:
        wanted = _layout_for_build(p, args)
    found = args.official or _cached_official(p, wanted, args.version, args.channel)
    if found:
        if wanted and builder.zip_layout_problems(wanted, found):
            raise builder.OtaError(f"{found.name} has another flash layout than --layout {args.layout}.")
        return found
    what = f"No official {p.name} package"
    if args.layout:
        what += f" with the layout '{args.layout}'"
    if args.version:
        what += f" in version {args.version}"
    what += f" is cached in {firmware.FW_DIR / p.package_name}."
    shipped = MODULE_DIR / "partitions" / (wanted or p).csv_name
    if args.layout and shipped.is_file():
        what += f" The table of that layout also ships with the tool: {shipped}"
    if not _ask_download(args, what):
        raise builder.OtaError(f"{what}\n  Fix: add --download, run 'ota.py fetch {p.name}', "
                               f"or pass --official <zip>.")
    with contextlib.redirect_stdout(sys.stderr):
        found = _fetch_official(p, refresh=True, version=args.version, insecure=args.insecure, cafile=args.cafile,
                                channel=args.channel)
    if wanted and builder.zip_layout_problems(wanted, found):
        raise builder.OtaError(f"The update API serves {found.parent.name}, which has another flash layout than --layout "
                               f"{args.layout}. Older packages: 'ota.py fetch {p.name} --from-version <installed version>'.")
    return found


def cmd_partition_csv(args) -> None:
    p = profile.load_profile(args.device)
    text = devicegen.partition_csv(_partition_csv_package(p, args))
    if args.output:
        if args.output.exists() and not args.force:
            raise builder.OtaError(f"{args.output} already exists (use --force to overwrite).")
        args.output.write_text(text, encoding="utf-8")
        ui.say(f"Wrote {args.output}")
    else:
        print(text, end="")


def cmd_calib(args) -> None:
    found = calib.find_calibration(args.dump.read_bytes())
    if not found:
        raise builder.OtaError(f"No factory calibration in {args.dump}: not every device has one, and a dump without the "
                               "'shelly' partition lacks it.")
    if len(found) > 1:
        print(f"NOTE: {len(found)} different calibrations in this file; showing the first.", file=sys.stderr)
    print(calib.report(found[0]), end="")


def cmd_config(args) -> None:
    text = pinout.skeleton_for(profile.load_profile(args.device))
    if not args.output:
        print(text, end="")
        return
    if args.output.exists() and not args.force:
        raise builder.OtaError(f"{args.output} already exists (use --force to overwrite).")
    args.output.write_text(text, encoding="utf-8")
    ui.say(f"Wrote {args.output}. It is a skeleton without any protection: read its header before you use it.")


def cmd_devkit(args) -> None:
    p = profile.load_profile(args.device)
    source = args.zip or firmware.cached_zip(p.package_name, args.version, prerelease=p.channel == "beta")
    if source is None:
        raise builder.OtaError(f"No official {p.name} ZIP cached. Run 'ota.py fetch {p.name}' first, or pass --zip <package>.")
    image = devkit.build_image(source, builder.resolve_layout(p, source), flash_size=args.flash_size)
    output = args.output or MODULE_DIR / "out" / f"{p.name}-devkit-{image.version}.bin"
    if output.exists() and not args.force:
        raise builder.OtaError(f"{output} already exists (use --force to overwrite).")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(image.data)
    ui.say(devkit.summary(image, output, source, args.port))
    note = secrets_check.report_note(source) if args.zip else None
    if note:
        ui.say(f"{note[0]}: {note[1]}")


def _newest_cached_package() -> Path | None:
    """The cached package of any device that was written last (the root is the same in all of them)."""
    found = [z for d in sorted(firmware.FW_DIR.iterdir()) if d.is_dir() and (z := firmware.cached_zip(d.name, fw_dir=firmware.FW_DIR))]         if firmware.FW_DIR.is_dir() else []
    return max(found, key=lambda z: z.stat().st_mtime, default=None)


def cmd_ca(args) -> None:
    if args.zip:
        source = args.zip
    elif args.device:
        p = profile.load_profile(args.device)
        source = firmware.cached_zip(p.package_name, args.version, prerelease=p.channel == "beta")
        if source is None:
            raise builder.OtaError(f"No official {p.name} ZIP cached. Run 'ota.py fetch {p.name}' first, or pass --zip <package>.")
    else:
        source = _newest_cached_package()
        if source is None:
            raise builder.OtaError(f"No official ZIP cached in {firmware.FW_DIR}. Pass --zip <package> or run 'ota.py fetch <device>'.")
    der = cacert.extract_from_zip(source)
    output = args.output or firmware.root_file(firmware.FW_DIR)
    if output.is_file() and output.read_bytes().replace(b"\r\n", b"\n") == cacert.to_pem(der):
        ui.say(f"OK: {output} is already there and holds this certificate. `fetch` uses it by itself.")
        return
    if output.exists() and not args.force:
        raise builder.OtaError(f"{output} already exists (use --force to overwrite).")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(cacert.to_pem(der))
    ui.say(f"OK: {output}")
    ui.say(f"  root CA from {source}")
    ui.say(f"  SHA-256 {cacert.colon_hex(cacert.fingerprint(der))}")
    ui.say(f"  valid until {cacert.SHELLY_ROOT_NOT_AFTER}")
    ui.say("  `fetch` takes the root out of a package by itself; this file is for other tools" if args.output else
           "  `fetch` uses this file by itself")
    ui.say("NOTE: the check above is against the fingerprint fixed in this tool. A package you got with --insecure was not "
           "checked by TLS, so compare the fingerprint with the one in the documentation as well.")
    if cacert.expired():
        ui.say(f"WARNING: this root expired on {cacert.SHELLY_ROOT_NOT_AFTER}. Shelly has probably changed it: look for a newer tool version.")

def _compile_for_build(args, p):
    """--compile YAML: build the binaries first and hand them to the build below as APP and --esphome-factory.

    For a profile with several flash layouts the layout can only be known here (esp32: from packages:, or the compiled
    factory.bin). Returns the layout found that way, else None."""
    if args.app:
        raise builder.OtaError("Give either APP.bin or --compile YAML, not both.")
    image = args.image or compile_.DEFAULT_IMAGE
    compile_.pick_runner(args.runner)      # no runner: say so first
    args.resolved_cfg = None
    cfg = lint.load_file(args.compile)
    if not lint.has_esp32_block(cfg):
        # The esp32: block may come from packages or !include: let ESPHome put the config together (kept in memory only)
        ui.say("No esp32: block in the file: asking ESPHome for the full config (github:// packages need the network) ...")
        cfg = args.resolved_cfg = lint.load_config(compile_.resolve_config(args.compile, args.runner, image))
    choose = bool(p.variants()[1:]) and not args.layout
    found = None
    if choose:
        size = _table_app_size(p, args.compile, None, cfg)
        if size is not None:
            p = found = _variant_for_size(p, size)
    problems = lint.lint_esphome(args.compile, p, cfg=cfg, relocated=args.pt_addr is not None)
    if problems:      # before the compile, which takes minutes
        raise builder.OtaError("ESPHome config check failed:\n  - " + "\n  - ".join(problems))
    ui.say(f"ESPHome config check OK ({args.compile.name})")
    ui.say(f"Compiling {args.compile.name} ...")
    done = compile_.compile_yaml(args.compile, args.runner, image)
    ui.say(f"Compiled: {done.ota}")
    args.app = done.ota
    args.esphome_factory = args.esphome_factory or done.factory
    args.esphome_yaml = args.esphome_yaml or args.compile
    if choose:      # the table that was really built decides
        size = _table_app_size(p, None, done.factory)
        if size is not None:
            found = _variant_for_size(p, size)
    return found


def _table_app_size(p, yaml_path, factory, cfg=None) -> int | None:
    """Size of the app partition in the user's own partition table: from the CSV of the ESPHome config, else from factory.bin."""
    if yaml_path:
        try:
            config = cfg if cfg is not None else lint.load_file(yaml_path)
            name = (config.get("esp32") or {}).get("partitions")
            if isinstance(name, str) and (yaml_path.parent / name).is_file():
                for line in (yaml_path.parent / name).read_text(encoding="utf-8").splitlines():
                    cols = [c.strip() for c in line.split(",")]
                    if not line.lstrip().startswith("#") and len(cols) > 4 and cols[0] == p.app_ptn:
                        return lint._parse_size(cols[4])
        except (OSError, ValueError, AttributeError, lint.yaml.YAMLError):
            pass
    if factory and factory.is_file():
        data = factory.read_bytes()
        for offset in (p.pt_offset, builder.RELOCATED_PT_ADDR):
            entry = next((e for e in devicegen.parse_partitions(data[offset:offset + 4096]) if e["name"] == p.app_ptn), None)
            if entry:
                return entry["size"]
    return None


def _layout_for_build(p, args):
    """For a profile with several flash layouts: the one to build for, or None to let the official package decide.

    --layout wins; otherwise the user's partition table says it."""
    variants = p.variants()
    if not variants[1:]:
        if args.layout:
            raise builder.OtaError(f"--layout: the {p.name} profile has only one flash layout.")
        return None
    names = ["base"] + [v.layout_since for v in variants[1:]]
    if args.layout:
        if args.layout not in names:
            raise builder.OtaError(f"--layout {args.layout}: the {p.name} profile knows {', '.join(names)}.")
        return variants[names.index(args.layout)]
    size = _table_app_size(p, args.esphome_yaml or args.compile, args.esphome_factory)
    return None if size is None else _variant_for_size(p, size)


def _variant_for_size(p, size: int):
    """The layout of the profile with this app slot size; OtaError if it knows none."""
    variants = p.variants()
    match = next((v for v in variants if v.app_slot_size == size), None)
    if match is None:
        known = ", ".join(f"0x{v.app_slot_size:x} ({v.csv_name})" for v in variants)
        raise builder.OtaError(f"Your partition table has {p.app_ptn} = 0x{size:x}; the {p.name} profile knows {known}.")
    return match


def _official_for_build(p, args, wanted) -> Path:
    """The official ZIP to build from: --official, else the cache, else (with --download) a fresh download."""
    if args.official:
        official = args.official
        if wanted and builder.zip_layout_problems(wanted, builder.require_zip(official, "official ZIP")):
            raise builder.OtaError(f"--official {official.name} has another flash layout than your partition table "
                                   f"({wanted.csv_name}). Give the matching package, or build with the matching CSV.")
    else:
        official = _cached_official(p, wanted, args.version, args.channel)
    if official is None:
        if not args.download:
            if args.channel == "beta" and not args.version:
                raise builder.OtaError(f"No beta of {p.name} with the layout needed is cached in "
                                       f"{firmware.FW_DIR / p.package_name}. Fix: 'ota.py fetch {p.name} --channel beta', "
                                       "or add --download.")
            if wanted:
                raise builder.OtaError(
                    f"No official {p.name} package with this flash layout ({p.csv_name}, app slot 0x{p.app_slot_size:x}) in "
                    f"{firmware.FW_DIR / p.package_name}.\n  Fix: 'ota.py fetch {p.name}' gets the newest package, which may "
                    f"have another layout; an older one: add --from-version <installed version> to that fetch. Or pass "
                    f"--official <zip>.")
            raise builder.OtaError(
                f"No official {p.name} ZIP in {firmware.FW_DIR / p.package_name}. Put one there, pass --official <zip>, "
                f"run 'ota.py fetch {p.name}', or add --download to build.")
        official = _fetch_official(p, version=args.version, insecure=args.insecure, cafile=args.cafile,
                                  channel=args.channel, from_version=args.from_version)
        if wanted and builder.zip_layout_problems(wanted, official):
            raise builder.OtaError(f"The package from the update API has another flash layout than your partition table "
                                   f"({wanted.csv_name}), and no matching one is cached in {firmware.FW_DIR / p.package_name}.")
    return official


def _print_build_result(result, secrets, args, output: Path) -> None:
    ui.say(f"  base firmware {result.official_version} ({result.official_build_id}), "
          f"app {result.app_size} bytes, parts {result.parts}")
    if result.secrets_found == []:
        ui.say(f"  Credential check OK: none of {len(secrets)} known values found in the image")
    for w in result.warnings:
        ui.say(f"  {'WARNING' if w.startswith(('CREDENTIALS', 'BOOTLOADER', 'TASMOTA', 'Credentials were not')) else 'NOTE'}: {w}")
    if not args.dry_run and result.secrets_found != [] and secrets_check.git_would_track(output):
        ui.say(f"  WARNING: {output} is inside a git work tree and not ignored there; git add would pick up this package.")


def _build_tasmota(args, p, wanted) -> None:
    """build --tasmota PROJECT.yaml: compile Tasmota with the project's defaults and pack it into the official package."""
    for value, name in ((args.app, "APP.bin"), (args.compile, "--compile"), (args.esphome_factory, "--esphome-factory"),
                        (args.esphome_yaml, "--esphome-yaml"), (args.drop or args.drop_fs, "--drop"), (args.pt_addr is not None, "--pt-addr")):
        if value:
            raise builder.OtaError(f"--tasmota cannot be combined with {name}.")
    if args.runner != "auto" or args.image:
        raise builder.OtaError("--runner and --image only go with --compile (Tasmota is always built with Docker).")
    for warning in tasmota.check_device(p, args.allow_unsuitable):
        ui.say(f"WARNING: {warning}")
    default_env = tasmota.default_environment(p)
    project = tasmota.load_project(args.tasmota, args.secrets)
    environment = project.environment or default_env
    output = args.output or MODULE_DIR / "out" / builder.default_output_name(p, Path("tasmota"), tag=builder.check_tag(args.tag))
    would_replace = output.exists() and args.output is None and not args.force
    if would_replace and not args.dry_run:
        raise builder.OtaError(f"{output} already exists. Use --tag LABEL or -o ZIP for another name, or --force to replace it.")
    official = _official_for_build(p, args, wanted)
    secrets, problem = secrets_check.collect(args.tasmota, args.secrets)
    if problem:
        secrets = None
    header = tasmota.override_header(project)
    ui.say(f"Tasmota project OK ({args.tasmota.name}): {environment}, "
           f"Wi-Fi {'set' if project.wifi.get('ssid') else 'not set'}, static IP {'set' if project.static_ip else 'not set'}, "
           f"MQTT {'set' if project.mqtt else 'not set'}")
    if args.dry_run:
        ui.say("DRY RUN: nothing compiled and nothing written. A real build compiles Tasmota in Docker (minutes when cold) "
               f"and writes {output}")
        return
    with tempfile.TemporaryDirectory(prefix="free-shelly-tasmota-") as work:
        (Path(work) / "user_config_override.h").write_text(header, encoding="utf-8")
        ui.say(f"Compiling Tasmota {project.tag or compile_tasmota.DEFAULT_TAG} ({environment}) ...")
        done = compile_tasmota.compile_tasmota(Path(work), environment, tag=project.tag or compile_tasmota.DEFAULT_TAG)
        ui.say(f"Compiled: firmware.bin {done.app.stat().st_size} bytes")
        if done.bootloader is None:
            raise builder.OtaError("The Tasmota build produced no bootloader.bin.")
        result = tasmota.build(p, done.app, done.bootloader, official, output, boot_min_version=args.boot_min_version,
                               tag=args.tag, secrets=secrets, fail_on_secrets=args.fail_on_secrets)
    builder.write_report(result)
    ui.say(f"OK: {result.output}")
    webjob.emit("result", {"zip": str(Path(result.output).resolve())})
    _print_build_result(result, secrets, args, output)


def _build_tasmota_release(args, p, wanted) -> None:
    """build --tasmota-release [TAG]: pack Tasmota's own release images into the official package, without compiling."""
    for value, name in ((args.app, "APP.bin"), (args.compile, "--compile"), (args.esphome_factory, "--esphome-factory"),
                        (args.esphome_yaml, "--esphome-yaml"), (args.drop or args.drop_fs, "--drop"), (args.pt_addr is not None, "--pt-addr"),
                        (args.tasmota, "--tasmota"), (args.secrets, "--secrets")):
        if value:
            raise builder.OtaError(f"--tasmota-release cannot be combined with {name}.")
    if args.runner != "auto" or args.image:
        raise builder.OtaError("--runner and --image only go with --compile.")
    for warning in tasmota.check_device(p, args.allow_unsuitable):
        ui.say(f"WARNING: {warning}")
    environment = tasmota.default_environment(p)
    release = tasmota_release.check_tag(args.tasmota_release)
    output = args.output or MODULE_DIR / "out" / builder.default_output_name(p, Path("tasmota-release"), tag=builder.check_tag(args.tag))
    would_replace = output.exists() and args.output is None and not args.force
    if would_replace and not args.dry_run:
        raise builder.OtaError(f"{output} already exists. Use --tag LABEL or -o ZIP for another name, or --force to replace it.")
    official = _official_for_build(p, args, wanted)
    if args.dry_run:
        ui.say(f"DRY RUN: nothing downloaded and nothing written. A real build takes {environment} of Tasmota {release} and writes {output}")
        return
    images = tasmota_release.fetch(environment, release, download=args.download, say=ui.say)
    result = tasmota.build(p, images.app, images.bootloader, official, output, boot_min_version=args.boot_min_version,
                           tag=args.tag, release=release)
    builder.write_report(result)
    ui.say(f"OK: {result.output}")
    webjob.emit("result", {"zip": str(Path(result.output).resolve())})
    _print_build_result(result, None, args, output)


def cmd_build(args) -> None:
    p = profile.load_profile(args.device)
    wanted = _layout_for_build(p, args)
    p = wanted or p
    if args.tasmota_release:
        return _build_tasmota_release(args, p, wanted)
    if args.tasmota:
        return _build_tasmota(args, p, wanted)
    if args.allow_unsuitable:
        raise builder.OtaError("--allow-unsuitable only goes with --tasmota or --tasmota-release.")
    if not args.compile and not args.app and not args.esphome_factory:
        raise builder.OtaError("Give APP.bin, --esphome-factory FACTORY.bin, or --compile YAML to build it from an ESPHome config.")
    if not args.compile and (args.runner != "auto" or args.image):
        raise builder.OtaError("--runner and --image only go with --compile.")
    # The automatic name only carries app file name, date and tag: two builds on one day get the same one, and ESPHome
    # always calls the app firmware.ota.bin. An existing package may already be on a device, so it is never replaced
    # silently (a name given with -o is deliberate and is overwritten, as before). Checked before a compile, which takes minutes.
    named_after = args.app or (Path(compile_.OTA_BIN) if args.compile else args.esphome_factory)
    output = args.output or MODULE_DIR / "out" / builder.default_output_name(p, named_after, tag=builder.check_tag(args.tag))
    would_replace = output.exists() and args.output is None and not args.force
    if would_replace and not args.dry_run:
        raise builder.OtaError(f"{output} already exists. Use --tag LABEL or -o ZIP for another name, or --force to replace it.")
    if args.compile:
        compiled = _compile_for_build(args, p)
        if compiled:
            p = wanted = compiled
    if wanted:
        ui.say(f"Flash layout: {'since Shelly ' + p.layout_since if p.base else 'the first one'} "
               f"(app slot 0x{p.app_slot_size:x}, {p.csv_name})")
    resolved = getattr(args, "resolved_cfg", None) if args.esphome_yaml == args.compile else None
    if args.esphome_yaml:
        problems = lint.lint_esphome(args.esphome_yaml, p, cfg=resolved, relocated=args.pt_addr is not None)
        if problems:
            raise builder.OtaError("ESPHome config check failed:\n  - " + "\n  - ".join(problems))
        if not args.compile:      # --compile has said it before the compile
            ui.say(f"ESPHome config check OK ({args.esphome_yaml.name})")
        for w in lint.lint_warnings(args.esphome_yaml, bootloader_shipped=bool(args.esphome_factory), cfg=resolved, profile=p):
            ui.say(f"  WARNING: {w}")
    secrets = None
    if args.esphome_yaml or args.secrets:
        secrets, problem = secrets_check.collect(args.esphome_yaml, args.secrets)
        if problem:
            secrets = None
    drop = tuple(x for x in args.drop.split(",") if x)
    if args.drop_fs:
        drop += ("fs",)
    official = _official_for_build(p, args, wanted)

    def run_build(target: Path) -> builder.BuildResult:
        return builder.build(p, args.app, official, target, drop=drop, tag=args.tag, factory=args.esphome_factory,
                             boot_min_version=args.boot_min_version, secrets=secrets,
                             fail_on_secrets=args.fail_on_secrets, pt_addr=args.pt_addr)

    if args.dry_run:
        # Build in a scratch directory, so that an existing package (or its .sha256 and .report.json) stays untouched.
        builder.check_output_is_no_input(output, official, args.app or args.esphome_factory)
        with tempfile.TemporaryDirectory(prefix="free-shelly-ota-dryrun-") as dryrun:
            result = run_build(Path(dryrun) / output.name)
        ui.say(f"DRY RUN, nothing written (a real build would write {output})")
        if would_replace:
            ui.say(f"  NOTE: {output.name} already exists, so a real build would stop here. "
                   f"Use --tag LABEL or -o ZIP for another name, or --force to replace it.")
    else:
        result = run_build(output)
        builder.write_report(result)
        ui.say(f"OK: {result.output}")
        webjob.emit("result", {"zip": str(Path(result.output).resolve())})
    _print_build_result(result, secrets, args, output)


def _level(args, default: Level) -> Level:
    """--log-level wins over -q, which wins over -v / -vv."""
    name = getattr(args, "log_level", None)
    if name:
        return Level[name]
    if getattr(args, "quiet", False):
        return Level.quiet
    verbose = getattr(args, "verbose", 0) or 0
    return default if verbose == 0 else Level.verbose if verbose == 1 else Level.debug


def _open_logfile(args, level: Level, default_name: str) -> logview.LogFile | None:
    """--log-file: the whole run in a file, whatever the console level. Without a path: logs/<default_name>."""
    value = getattr(args, "log_file", None)
    if value is None:
        return None
    path = MODULE_DIR / "logs" / default_name if value == LOG_FILE_AUTO else Path(value)
    logfile = logview.LogFile(path)
    logfile.write("tool", f"free-shelly-ota {buildinfo.current().short()}")
    if level >= Level.normal:
        ui.say(f"Writing the full log to {path}")
    return logfile


def _send(args, zip_path: Path, log_name: str | None = None, restoring: bool = False) -> None:
    p = profile.load_profile(args.device)
    level = _level(args, Level.normal)
    logfile = _open_logfile(args, level, log_name or f"{zip_path.stem}.send.log")
    try:
        with contextlib.ExitStack() as stack:
            # --slot-swap (experimental): the copy with the swapped partition table lives only for this send
            slot_swap = (Path(stack.enter_context(tempfile.TemporaryDirectory(prefix="free-shelly-ota-slotswap-",
                                                                              ignore_cleanup_errors=True)))
                         if getattr(args, "slot_swap", False) else None)
            web = {}
            password = args.password
            if webjob.active():      # a job of `ota.py web`: the page answers, and hears when the device has the package
                web = {"ask": webjob.ask, "on_downloaded": lambda: webjob.emit("downloaded", True)}
                password = webjob.take_password() or password
            sender.send(p, zip_path, args.ip, host=args.host, port=args.port, timeout=args.timeout, max_wait=getattr(args, "max_wait", sender.MAX_WAIT),
                        assume_yes=args.yes, dry_run=args.dry_run, force=args.force, user=args.user,
                        password=password, watch=args.watch, log_port=args.log_port, ignore_slot=args.ignore_slot,
                        wait=getattr(args, "wait", sender.DEFAULT_WAIT), restoring=restoring, level=level, logfile=logfile,
                        slot_swap=slot_swap, accept_no_way_back=getattr(args, "accept_no_way_back", False), **web)
    finally:
        if logfile:
            logfile.close()


def cmd_gen1_fetch(args) -> None:
    path = gen1.fetch(gen1.model(args.model), say=ui.say)
    ui.say(f"Official firmware: {path}")


def _gen1_config(args, name: str, yaml: Path) -> tuple[str, dict]:
    """The config as ESPHome resolves it (text and parsed), after the Gen1 checks."""
    ui.say(f"{gen1.MODELS[name][0]} ({name}). Gen1 support is experimental: have a UART adapter and a flash backup.")
    if name not in gen1.ON_HARDWARE:
        ui.say(f"WARNING: no real {name} has run ESPHome on this route yet.")
    ui.say("Reading the config with ESPHome ...")
    text = compile_.resolve_config(yaml, args.runner, args.image or compile_.DEFAULT_IMAGE)
    cfg = lint.load_config(text)
    problems, warnings = gen1.check_config(cfg, name, yaml.resolve().parent)
    if problems:
        raise builder.OtaError("ESPHome config check failed:\n  - " + "\n  - ".join(problems))
    ui.say(f"ESPHome config check OK ({yaml.name})")
    for w in warnings:
        ui.say(f"  WARNING: {w}")
    return text, cfg


def _gen1_image(args, name: str, yaml: Path, config_name: str) -> bytes:
    app = args.app
    if args.compile:
        ui.say(f"Compiling {yaml.name} ...")
        app = compile_.compile_yaml(yaml, args.runner, args.image or compile_.DEFAULT_IMAGE, esp8266_name=config_name).ota
    return gen1.rboot_image(name, Path(app).read_bytes())


def _gen1_yaml(args) -> Path:
    yaml = args.compile or args.esphome_yaml
    if bool(args.app) == bool(args.compile):
        raise builder.OtaError("Give either APP.bin (with --esphome-yaml) or --compile YAML.")
    if not yaml:
        raise builder.OtaError("Give --esphome-yaml with APP.bin: without the config nobody can tell whether the device "
                               "stays reachable after the install.")
    if not args.compile and (args.runner != "auto" or args.image):
        raise builder.OtaError("--runner and --image only go with --compile.")
    return yaml


def _gen1_password(args, yaml: Path | None, config_text: str | None = None) -> bytes:
    """--password-file, G1OT_PASSWORD, the config's gen1_ota.password, else asked."""
    if args.password_file:
        return args.password_file.read_bytes().strip()
    if os.environ.get("G1OT_PASSWORD"):
        return os.environ["G1OT_PASSWORD"].encode()
    if config_text and yaml:
        found = secrets_check.config_value(config_text, yaml, "gen1_ota", "password")
        if found:
            return found.encode()
    return getpass.getpass("gen1_ota password of the running device: ").encode()


def cmd_gen1_push(args) -> None:
    name = gen1.model(args.model)
    yaml = _gen1_yaml(args)
    text, cfg = _gen1_config(args, name, yaml)
    config_name = gen1.esphome_name(cfg)
    image = _gen1_image(args, name, yaml, config_name)
    hosts = [args.ip, gen1.AP_IP, f"{config_name}.local"]
    gen1.push(image, args.ip, _gen1_password(args, yaml, text), hosts=list(dict.fromkeys(hosts)), wait=args.wait,
              assume_yes=args.yes, say=ui.say)


def cmd_gen1_restore(args) -> None:
    text = None
    if args.esphome_yaml:
        text = compile_.resolve_config(args.esphome_yaml, args.runner, args.image or compile_.DEFAULT_IMAGE)
    gen1.restore(args.ip, _gen1_password(args, args.esphome_yaml, text), wait=args.wait, assume_yes=args.yes, say=ui.say)


def cmd_gen1_build(args) -> None:
    name = gen1.model(args.model)
    yaml = _gen1_yaml(args)
    _, cfg = _gen1_config(args, name, yaml)
    config_name = gen1.esphome_name(cfg)
    output = args.output or MODULE_DIR / "out" / gen1.default_output_name(name, config_name)
    if output.exists() and args.output is None and not args.force:
        raise builder.OtaError(f"{output} already exists. Use -o ZIP for another name, or --force to replace it.")
    official = args.official or gen1.fetch(name, say=ui.say)
    image = _gen1_image(args, name, yaml, config_name)
    secrets, problem = secrets_check.collect(yaml, args.secrets)
    found = [] if problem else secrets_check.scan(image, secrets)
    build_id = gen1.build_package(name, image, official, output, write_boot=args.write_boot)
    ui.say(f"Done: {output} (build id {build_id}, image {len(image)} of {gen1.layout(name).max_image} bytes)")
    if found:
        ui.say(f"WARNING: credentials in the image ({', '.join(found)}). Do not share this file.")
    if args.write_boot:
        ui.say("WARNING: this package rewrites the bootloader at 0x0. Keep the power on during the update; a loss then "
               "needs UART.")
    ui.say(f"Send it:\n  python ota.py gen1 send {name} {output} --ip <device IP>")


def cmd_gen1_send(args) -> None:
    gen1.send(gen1.model(args.model), args.zip, args.ip, host=args.host, port=args.port, user=args.user,
              password=args.password, esphome_host=args.esphome_host, timeout=args.timeout, wait=args.wait,
              assume_yes=args.yes, dry_run=args.dry_run, say=ui.say)


def cmd_send(args) -> None:
    _send(args, args.zip)


RESTORE_NOTE = """NOTE: restore sends the cached official package. It only works while the Shelly firmware is still running. A device
      that already runs ESPHome does not answer; the way back is then UART, with a flash backup."""
RESTORE_SLOT_NOTE = """NOTE: If ESPHome's bootloader is installed, the installer writes Shelly's bootloader back and moves the stock firmware to
      the other slot. That is also what `send` needs when it reports that the installer would write to slot 1."""


def cmd_restore(args) -> None:
    p = profile.load_profile(args.device)
    zip_path = firmware.cached_zip(p.package_name, args.version, prerelease=p.channel == "beta")
    if zip_path is None:
        raise builder.OtaError(f"No official {args.device} ZIP cached. Run 'ota.py fetch {args.device}' first.")
    ui.say(f"Restoring the official firmware from {zip_path}")
    ui.say(RESTORE_NOTE)
    if _level(args, Level.normal) >= Level.verbose:
        ui.say(RESTORE_SLOT_NOTE)
    try:
        _send(args, zip_path, f"{args.device}.restore.log", restoring=True)
    except rpc.DeviceUnreachable as e:
        raise builder.OtaError(f"{e}\n  Is the Shelly firmware still running? A device with ESPHome on it "
                               f"cannot be restored this way; use UART (see the note above).") from e


def cmd_ble(args) -> None:
    rest = args.args
    if args.action == "scan":
        found = ble.scan()
        if not found:
            raise builder.OtaError("No Shelly found over Bluetooth. Is it powered and close by, and is BLE RPC on?")
        for f in found:
            ui.say(f"{f.address}  {f.name}  {f.rssi} dBm")
        return
    expected = {"info": (0, 0), "call": (1, 2), "wifi": (1, 2)}[args.action]
    if not expected[0] <= len(rest) <= expected[1]:
        raise builder.OtaError({"info": "info takes no argument.", "call": "call needs METHOD and optionally a JSON object.",
                                "wifi": "wifi needs SSID and optionally PASSWORD ('-' asks for it without showing it)."}[args.action])
    address = args.address
    if not address:
        found = ble.find_device()
        address = found.address
        ui.say(f"Using {found.name or 'the Shelly'} ({address}, {found.rssi} dBm)")
    if args.action == "wifi":
        ssid, password = rest[0], rest[1] if len(rest) > 1 else ""
        if password == "-":
            import getpass
            password = getpass.getpass("Wi-Fi password: ")
        ip = ble.provision_wifi(address, ssid, password, wait=0 if args.no_wait else args.wait)
        if ip:
            ui.say(f"The device joined {ssid} and has the address {ip}.")
            ui.say(f"Next: python ota.py send DEVICE ZIP --ip {ip}   (restore first if send reports slot 1)")
        else:
            ui.say(f"Wi-Fi {ssid} is set. Ask for the address with: python ota.py ble call Wifi.GetStatus -a {address}")
        return
    method = "Shelly.GetDeviceInfo" if args.action == "info" else rest[0]
    try:
        params = json.loads(rest[1]) if args.action == "call" and len(rest) > 1 else None
    except ValueError as e:
        raise builder.OtaError(f"The parameters are not JSON: {e}") from e
    print(json.dumps(ble.rpc(address, method, params, timeout=args.timeout), indent=2))


def cmd_log(args) -> None:
    session = logview.Session(level=_level(args, Level.debug), out=ui.say)
    if args.replay:     # a saved log (from --log-file, or the output of --log-level raw), no device needed
        logview.replay(args.replay, session)
        session.summary()
        return
    host = args.host or sender.local_ip_for(args.ip)
    logwatch.watch(args.ip, host, args.log_port, args.seconds, sink=session.device, user=args.user,
                   password=args.password)
    session.summary()


def cmd_clean(args) -> None:
    out_dir = MODULE_DIR / "out"
    zips = sorted(out_dir.glob("*.zip"), key=lambda p: p.stat().st_mtime, reverse=True)
    old = zips[args.keep:]
    if not old:
        ui.say(f"Nothing to remove ({len(zips)} ZIP(s) in out/, keeping {args.keep}).")
        return
    for z in old:
        for f in [z, *out_dir.glob(z.name + ".*")]:
            ui.say(f"{'removing' if args.yes else 'would remove'}: {f.name}")
            if args.yes:
                f.unlink()
    if not args.yes:
        ui.say("Nothing deleted. Add --yes to delete.")


def cmd_web(args) -> None:
    from shelly_ota import webui      # only here: the other commands do not load the web page's code
    webui.run(port=args.port, open_browser=not args.no_browser)


def cmd_doctor(args) -> None:
    for line in doctor.report(doctor.check()):
        ui.say(line)


def cmd_inspect(args) -> None:
    p = profile.load_profile(args.device) if args.device else None
    ui.say(builder.inspect_zip(args.zip, p))
    note = secrets_check.report_note(args.zip)
    if note:
        ui.say(f"  {note[0]}: {note[1]}")


def device_options() -> argparse.ArgumentParser:
    """Options shared by every command that talks to a Shelly."""
    o = argparse.ArgumentParser(add_help=False)
    g = o.add_argument_group("the Shelly")
    g.add_argument("--ip", default=sender.DEFAULT_IP, metavar="IP", help="Shelly address (default: %(default)s)")
    g.add_argument("--user", default="admin", help="login, if the device has a password (default: %(default)s)")
    g.add_argument("--password", metavar="PW", help="device password")
    g = o.add_argument_group(PC_GROUP)
    g.add_argument("--host", metavar="IP", help="this PC's address as seen by the Shelly (default: auto)")
    g.add_argument("--log-port", type=int, default=9514, metavar="PORT", help="UDP port for the device log (default: %(default)s)")
    return o


def level_options() -> argparse.ArgumentParser:
    """How much is shown: the tool's own messages and the device log."""
    o = argparse.ArgumentParser(add_help=False)
    o.add_argument("--log-level", choices=logview.LEVEL_NAMES, metavar="LEVEL",
                   help="quiet (errors and the result), normal (+ warnings, key lines, progress), verbose (+ notes, every step "
                        "of the update), debug (every device log entry), raw (the device log as it arrives); default: "
                        "normal, for 'log' debug")
    o.add_argument("-q", "--quiet", action="store_true", help="same as --log-level quiet")
    o.add_argument("-v", "--verbose", action="count", default=0, help="-v is --log-level verbose, -vv is debug")
    return o


def send_options() -> argparse.ArgumentParser:
    o = argparse.ArgumentParser(add_help=False)
    g = o.add_argument_group(PC_GROUP)
    g.add_argument("--port", type=int, default=8000, help="web server port the Shelly downloads from (default: %(default)s)")
    g = o.add_argument_group("what to do")
    g.add_argument("--dry-run", action="store_true", help="check the device, send nothing")
    g.add_argument("--yes", action="store_true", help="do not ask before flashing")
    g.add_argument("--force", action="store_true",
                   help="send even if the device model does not match, the package keeps Shelly's bootloader (no --esphome-factory), "
                        "no official package is cached to compare it with, "
                        "or its flash layout is newer than the device's firmware")
    g.add_argument("--ignore-slot", action="store_true",
                   help="send even if the installer would write to a slot that ESPHome's bootloader does not start")
    g.add_argument("--accept-no-way-back", action="store_true",
                   help="Tasmota packages: send also when the installer writes to slot 0, from where there is no way back to "
                        "Shelly over the network")
    g.add_argument("--watch", type=float, default=0, metavar="SEC",
                   help="after the download keep listening up to SEC seconds for the device to confirm the update "
                        "(default: 30 s if the device log shows an update)")
    g.add_argument("--log-file", nargs="?", const=LOG_FILE_AUTO, metavar="PATH",
                   help="write the whole run (every message, every device log entry) to a file, whatever the log level; "
                        "without a path to logs/<name>.send.log. Put it after DEVICE and ZIP, or use --log-file=PATH")
    g.add_argument("--timeout", type=float, default=300, metavar="SEC", help="wait for the download (default: %(default)s); a weak Wi-Fi signal can need much more, send asks")
    g.add_argument("--max-wait", type=float, default=sender.MAX_WAIT, metavar="SEC",
                   help="if the device downloads slowly but steadily, the wait is extended on its own, up to SEC in total (default: %(default)s)")
    g.add_argument("--wait", type=float, default=sender.DEFAULT_WAIT, metavar="SEC",
                   help="if the device refuses the update because it has only just started ('Not committed'): wait SEC "
                        "seconds, then ask again before the next try (default: %(default)s)")
    return o


class _VersionAction(argparse.Action):
    def __init__(self, option_strings, dest, **kwargs):
        super().__init__(option_strings, dest, nargs=0, default=argparse.SUPPRESS, **kwargs)

    def __call__(self, parser, namespace, values, option_string=None):
        print(f"{parser.prog} {buildinfo.current().short()}")
        parser.exit()


def _width() -> int:
    return ui.width()


def _rows(rows, indent: int, width: int, first_col: int) -> list[str]:
    """Two-column rows (name, text) with the text wrapped under itself."""
    out = []
    for name, text in rows:
        wrapped = textwrap.wrap(text, width - indent - first_col) or [""]
        out.append(f"{' ' * indent}{name:<{first_col}}{wrapped[0]}")
        out += [" " * (indent + first_col) + w for w in wrapped[1:]]
    return out


def top_help(usage: str, width: int | None = None) -> str:
    """The help of `ota.py -h`: commands in groups, a typical run and what to know before flashing."""
    width = width or _width()
    name_w = max(len(n) for _, items in COMMANDS for n, _ in items) + 3
    lines = [usage.rstrip(), ""] + textwrap.wrap(DESCRIPTION, width) + ["", "commands:"]
    for group, items in COMMANDS:
        lines.append(f"  {group}")
        lines += _rows(items, 4, width, name_w)
    lines += ["", "options:"] + _rows(TOP_OPTIONS, 2, width, 16)
    lines += ["", "typical run:"] + [f"  {c}" for c in TYPICAL_RUN]
    lines += ["", "before you flash:"]
    for item in BEFORE_YOU_FLASH:
        lines += textwrap.wrap(item, width, initial_indent="  - ", subsequent_indent="    ")
    lines += [""] + textwrap.wrap(", ".join(profile.list_devices()), width, initial_indent="devices: ",
                                  subsequent_indent="         ")
    lines += ["         (python ota.py list shows them with the cached firmware)"]
    lines += ["details: python ota.py <command> -h  (options of one command), docs/commands.md"]
    return "\n".join(lines) + "\n"


class _TopParser(argparse.ArgumentParser):
    """Parser of `ota.py` itself: only the help text is its own, parsing and errors are argparse's."""

    def format_help(self) -> str:
        return top_help(self.format_usage())


def _epilog(example: str, anchor: str, note: str = "") -> str:
    text = f"example: python ota.py {example}"
    if note:
        text += "\n\n" + note
    return text + f"\n\ndetails: docs/commands.md#{anchor}"


def _command(sub, name: str, *, usage: str | None = None, epilog: str | None = None, parents=()):
    return sub.add_parser(name, help=COMMAND_HELP[name], description=COMMAND_HELP[name], usage=usage, epilog=epilog,
                          parents=list(parents), formatter_class=argparse.RawDescriptionHelpFormatter)


def build_parser() -> argparse.ArgumentParser:
    ap = _TopParser(prog="ota.py", description=DESCRIPTION)
    ap.add_argument("--version", action=_VersionAction, help="show the version and, in a git checkout, branch, commit and date")
    ap.add_argument("--color", choices=["auto", "always", "never"], default="auto", metavar="WHEN",
                    help="colored messages (default: auto = only in a terminal, and not with NO_COLOR set). "
                         "Put it before the command.")
    sub = ap.add_subparsers(dest="cmd", required=True, title="commands", metavar="<command>", parser_class=argparse.ArgumentParser)
    dev_help = "profile name (python ota.py list shows them)"
    dev, snd, lvl = device_options(), send_options(), level_options()

    f = _command(sub, "fetch", usage="ota.py fetch DEVICE [options]", epilog=_epilog("fetch DuoBulbG3", "fetch"))
    f.add_argument("device", metavar="DEVICE", help=dev_help)
    g = f.add_argument_group("cache")
    g.add_argument("--version", metavar="VER", help="use this cached version")
    g.add_argument("--refresh", action="store_true", help="check for a newer version even if cached")
    g = f.add_argument_group("update API")
    g.add_argument("--channel", choices=["stable", "beta"], default="stable",
                   help="release channel of the update API (default: %(default)s)")
    g.add_argument("--from-version", metavar="VER",
                   help="ask the update API as a device running VER would (e.g. 1.4.4 gets the 2.0.1 stable step)")
    tls = g.add_mutually_exclusive_group()
    tls.add_argument("--insecure", action="store_true", help="skip the TLS check: nothing then proves that the download comes from Shelly")
    tls.add_argument("--cafile", type=Path, metavar="PEM", help=CAFILE_HELP)
    f.set_defaults(func=cmd_fetch)

    a = _command(sub, "add-device", epilog=_epilog("add-device NewDevice.zip", "add-device"))
    a.add_argument("zip", type=Path, metavar="ZIP", help="official Shelly OTA ZIP")
    a.add_argument("--name", help="device name (default: name in the ZIP)")
    a.add_argument("--parent", metavar="DEVICE", help="base device, if this is a variant (e.g. PlugUSG4 for PlugUSG4ZB)")
    a.add_argument("--force", action="store_true", help="overwrite an existing profile")
    a.set_defaults(func=cmd_add_device)

    pc = _command(sub, "partition-csv", usage="ota.py partition-csv DEVICE [options]",
                  epilog=_epilog("partition-csv HTG3 -o HTG3-stock.csv", "partition-csv"))
    pc.add_argument("device", metavar="DEVICE", help=dev_help)
    g = pc.add_argument_group("output")
    g.add_argument("-o", "--output", type=Path, metavar="CSV", help="write to this file (default: print)")
    g.add_argument("--force", action="store_true", help="overwrite an existing output file")
    g = pc.add_argument_group("base firmware")
    g.add_argument("--official", type=Path, metavar="ZIP", help="use this official ZIP instead of the cache")
    g.add_argument("--version", metavar="VER", help="use this cached version (default: the newest stable one)")
    g.add_argument("--layout", metavar="SINCE",
                   help="for a profile with several flash layouts: base, or the Shelly version the layout starts with")
    g.add_argument("--channel", choices=["stable", "beta"], default="stable",
                   help="beta: read the newest cached beta (default: %(default)s)")
    g = pc.add_argument_group("if the package is not cached")
    g.add_argument("--download", action="store_true", help="download it without asking")
    g.add_argument("--insecure", action="store_true", help="download without the TLS check")
    g.add_argument("--cafile", type=Path, metavar="PEM", help="check TLS against this CA file")
    pc.set_defaults(func=cmd_partition_csv)

    y = _command(sub, "config", usage="ota.py config DEVICE [options]",
                 epilog=_epilog("config PlugSG3 -o my-plug.yaml", "config", "Only for devices with a file in pinouts/."))
    y.add_argument("device", metavar="DEVICE", help=dev_help)
    y.add_argument("-o", "--output", type=Path, metavar="YAML", help="write to this file (default: print)")
    y.add_argument("--force", action="store_true", help="overwrite an existing output file")
    y.set_defaults(func=cmd_config)

    cl = _command(sub, "calib", usage="ota.py calib DUMP",
                  epilog=_epilog("calib flash-backup.bin", "calib", "Reads the file only. Prints nothing but the calibration."))
    cl.add_argument("dump", metavar="DUMP", type=Path,
                    help="full flash dump, dump of the 'shelly' partition, or a saved log with the calibration JSON")
    cl.set_defaults(func=cmd_calib)

    dk = _command(sub, "devkit", usage="ota.py devkit DEVICE [options]",
                  epilog=_epilog("devkit PlusUni", "devkit",
                                 "Writes out/<Device>-devkit-<version>.bin and prints the esptool commands. It flashes nothing itself."))
    dk.add_argument("device", metavar="DEVICE", help=dev_help)
    g = dk.add_argument_group("package")
    g.add_argument("--zip", type=Path, metavar="ZIP",
                   help="use this package instead of the cached official one (your own build gives the state after an install)")
    g.add_argument("--version", metavar="VER", help="use this cached official version (default: the newest stable one)")
    g = dk.add_argument_group("image")
    g.add_argument("-o", "--output", type=Path, metavar="BIN", help="write to this file (default: out/<Device>-devkit-<version>.bin)")
    g.add_argument("--force", action="store_true", help="overwrite an existing output file")
    g.add_argument("--flash-size", choices=list(devkit.FLASH_SIZES), metavar="SIZE",
                   help="stop if the layout needs more flash than the board has: 4MB, 8MB or 16MB")
    g.add_argument("--port", default="COMx", metavar="PORT", help="serial port in the printed esptool commands (default: %(default)s)")
    dk.set_defaults(func=cmd_devkit)

    ca = _command(sub, "ca", usage="ota.py ca [DEVICE] [options]",
                  epilog=_epilog("ca", "ca",
                                 "Writes fw/shelly-ca.pem. Check what is written against the fingerprint in docs/commands.md#ca."))
    ca.add_argument("device", nargs="?", metavar="DEVICE", help="take the package of this device (default: any cached package)")
    g = ca.add_argument_group("package")
    g.add_argument("--zip", type=Path, metavar="ZIP", help="use this package instead of a cached one")
    g.add_argument("--version", metavar="VER", help="with DEVICE: use this cached official version (default: the newest stable one)")
    g = ca.add_argument_group("output")
    g.add_argument("-o", "--output", type=Path, metavar="PEM", help="write to this file (default: fw/shelly-ca.pem)")
    g.add_argument("--force", action="store_true", help="overwrite an existing output file")
    ca.set_defaults(func=cmd_ca)

    b = _command(sub, "build", usage="ota.py build DEVICE (APP.bin | --esphome-factory FACTORY.bin | --compile YAML |\n                       --tasmota YAML | --tasmota-release) [options]",
                 epilog=_epilog("build PlugMG3 app.ota.bin --esphome-factory app.factory.bin", "build"))
    b.add_argument("device", metavar="DEVICE", help=dev_help)
    b.add_argument("app", type=Path, nargs="?", metavar="APP.bin",
                   help="ESPHome app binary (the .ota.bin, not the merged image); not needed with --esphome-factory "
                        "or --compile")
    g = b.add_argument_group("compile")
    g.add_argument("--compile", type=Path, metavar="YAML",
                   help="compile this ESPHome config first and use its binaries (APP.bin and --esphome-factory)")
    g.add_argument("--runner", choices=compile_.RUNNERS, default="auto",
                   help="with --compile: how to run ESPHome; auto = the esphome command, else Docker (default: %(default)s)")
    g.add_argument("--image", metavar="NAME:TAG",
                   help=f"with --compile and Docker: the ESPHome image (default: {compile_.DEFAULT_IMAGE})")
    g.add_argument("--tasmota", type=Path, metavar="YAML",
                   help="experimental: compile Tasmota in Docker with the Wi-Fi/IP/MQTT defaults of this project file and pack it "
                        "into the official package (ESP32-C3 and C6, dev boards only so far; the way back is experimental)")
    g.add_argument("--tasmota-release", nargs="?", const=compile_tasmota.DEFAULT_TAG, metavar="TAG",
                   help="experimental: pack Tasmota's own release images (default tag: %(const)s) instead of compiling; no Wi-Fi is "
                        "set, and --download fetches them from GitHub")
    g.add_argument("--allow-unsuitable", action="store_true",
                   help="with --tasmota or --tasmota-release: build also for a device Tasmota is not expected to work on "
                        "(battery, radar, unsupported LED chip); for tests")
    g = b.add_argument_group("app and bootloader")
    g.add_argument("--esphome-factory", type=Path, metavar="FACTORY.bin",
                   help="also swap in ESPHome's bootloader and a clean otadata from this factory image (same build as "
                        "APP.bin; without APP.bin the app is taken from it). Replaces Shelly's bootloader: only UART recovers a device it does not suit")
    g.add_argument("--boot-min-version", metavar="VER",
                   help="with --esphome-factory: bootloader min_version in the manifest (default: the profile's value, "
                        "else one patch above the official one). 'update? 0' in the log: use a higher value; "
                        "'keep' leaves it unchanged")
    g.add_argument("--esphome-yaml", type=Path, metavar="YAML", help="also check this ESPHome config")
    g = b.add_argument_group("experimental")
    g.add_argument("--layout", metavar="SINCE",
                    help="for a profile with several flash layouts: the one to build for (base, or the Shelly version "
                         "it starts with); default: the one of your partition table")
    g.add_argument("--pt-addr", type=lambda s: int(s, 0), metavar="ADDR", help=PT_ADDR_HELP)
    g = b.add_argument_group("secrets")
    g.add_argument("--secrets", type=Path, metavar="FILE",
                   help="secrets.yaml to compare the image with (default: next to --esphome-yaml)")
    g.add_argument("--fail-on-secrets", action="store_true",
                   help="stop if the image contains credentials (default: only warn); use it for packages meant to be shared")
    g = b.add_argument_group("output")
    g.add_argument("-o", "--output", type=Path, metavar="ZIP", help="output file (default: out/<auto name>)")
    g.add_argument("--tag", metavar="LABEL", help="own label for file name and report (manifest unchanged)")
    g.add_argument("--dry-run", action="store_true", help="check only, write nothing (an existing output is left alone)")
    g.add_argument("--force", action="store_true",
                   help="replace the automatically named output if it already exists (default: stop; a name given "
                        "with -o is always replaced)")
    g = b.add_argument_group("parts")
    g.add_argument("--drop", default="", metavar="LIST", help="leave out parts: boot,pt,otadata,nvs,fs")
    g.add_argument("--drop-fs", action="store_true", help="same as --drop fs")
    g = b.add_argument_group("base firmware")
    g.add_argument("--official", type=Path, metavar="ZIP", help="use this official ZIP")
    g.add_argument("--version", metavar="VER", help="use this cached version (default: the newest stable one)")
    g.add_argument("--download", action="store_true", help="download if nothing is cached")
    tls = g.add_mutually_exclusive_group()
    tls.add_argument("--insecure", action="store_true", help="with --download: skip TLS check")
    tls.add_argument("--cafile", type=Path, metavar="PEM", help=f"with --download: {CAFILE_HELP}")
    g.add_argument("--channel", choices=["stable", "beta"], default="stable",
                   help="beta: use the newest cached beta (with --download: ask for the beta); default: %(default)s")
    g.add_argument("--from-version", metavar="VER", help="with --download: ask the update API as a device running VER would")
    b.set_defaults(func=cmd_build)

    g1 = _command(sub, "gen1", usage="ota.py gen1 {fetch,build,send,push,restore} [options]",
                  epilog=_epilog("gen1 build SHPLG-S --compile experimental/gen1/example-plugs.yaml", "gen1",
                                 "MODEL is the 'type' of http://<device>/shelly. Experimental."))
    g1sub = g1.add_subparsers(dest="gen1_cmd", required=True, metavar="{fetch,build,send,push,restore}", parser_class=argparse.ArgumentParser)
    gf = g1sub.add_parser("fetch", help="get the official Gen1 ZIP (checked against a fixed SHA-256)",
                          usage="ota.py gen1 fetch MODEL")
    gf.add_argument("model", metavar="MODEL")
    gf.set_defaults(func=cmd_gen1_fetch)
    gb = g1sub.add_parser("build", help="build a package for Shelly's own updater",
                          usage="ota.py gen1 build MODEL (APP.bin --esphome-yaml YAML | --compile YAML) [options]")
    gb.add_argument("model", metavar="MODEL")
    gb.add_argument("app", type=Path, nargs="?", metavar="APP.bin", help="ESPHome's firmware.bin; or use --compile")
    g = gb.add_argument_group("config")
    g.add_argument("--compile", type=Path, metavar="YAML", help="compile this ESPHome config first")
    g.add_argument("--esphome-yaml", type=Path, metavar="YAML", help="with APP.bin: the config it was built from")
    g.add_argument("--runner", choices=compile_.RUNNERS, default="auto",
                   help="how to run ESPHome; auto = the esphome command, else Docker (default: %(default)s)")
    g.add_argument("--image", metavar="NAME:TAG", help=f"with Docker: the ESPHome image (default: {compile_.DEFAULT_IMAGE})")
    g.add_argument("--secrets", type=Path, metavar="FILE", help="secrets.yaml to compare the image with")
    g = gb.add_argument_group("package")
    g.add_argument("--official", type=Path, metavar="ZIP",
                   help="the official ZIP (default: cached, else downloaded); its SHA-256 has to match")
    g.add_argument("--write-boot", action="store_true",
                   help="also write Shelly's bootloader, for a device that ran other firmware (rewrites sector 0)")
    g.add_argument("-o", "--output", type=Path, metavar="ZIP", help="output file (default: out/<auto name>)")
    g.add_argument("--force", action="store_true", help="replace the automatically named output if it exists")
    gb.set_defaults(func=cmd_gen1_build)
    gs = g1sub.add_parser("send", help="send a package to a Shelly that runs the stock firmware",
                          usage="ota.py gen1 send MODEL ZIP [options]")
    gs.add_argument("model", metavar="MODEL")
    gs.add_argument("zip", type=Path, metavar="ZIP", help="the package made by gen1 build")
    g = gs.add_argument_group("the Shelly")
    g.add_argument("--ip", default=sender.DEFAULT_IP, metavar="IP", help="Shelly address (default: %(default)s)")
    g.add_argument("--user", default="admin", help="login, if the device has a password (default: %(default)s)")
    g.add_argument("--password", metavar="PW", help="device password")
    g.add_argument("--esphome-host", metavar="HOST",
                   help="where ESPHome will be (default: the same address, 192.168.4.1 and <name>.local)")
    g = gs.add_argument_group(PC_GROUP)
    g.add_argument("--host", metavar="IP", help="this PC's address as seen by the Shelly (default: auto)")
    g.add_argument("--port", type=int, default=8000, help="web server port the Shelly downloads from (default: %(default)s)")
    g = gs.add_argument_group("what to do")
    g.add_argument("--dry-run", action="store_true", help="check the device and the package, send nothing")
    g.add_argument("--yes", action="store_true", help="do not ask before flashing")
    g.add_argument("--timeout", type=float, default=300, metavar="SEC", help="wait for the download (default: %(default)s)")
    g.add_argument("--wait", type=float, default=180, metavar="SEC", help="wait for what starts afterwards (default: %(default)s)")
    gs.set_defaults(func=cmd_gen1_send)
    gp = g1sub.add_parser("push", help="update a device that runs ESPHome with gen1_ota",
                          usage="ota.py gen1 push MODEL (APP.bin --esphome-yaml YAML | --compile YAML) [options]")
    gp.add_argument("model", metavar="MODEL")
    gp.add_argument("app", type=Path, nargs="?", metavar="APP.bin", help="ESPHome's firmware.bin; or use --compile")
    gp.add_argument("--compile", type=Path, metavar="YAML", help="compile this ESPHome config first")
    gp.add_argument("--esphome-yaml", type=Path, metavar="YAML", help="with APP.bin: the config it was built from")
    gp.set_defaults(func=cmd_gen1_push)
    gr = g1sub.add_parser("restore", help="leave ESPHome: start the stock firmware again",
                          usage="ota.py gen1 restore [options]")
    gr.add_argument("--esphome-yaml", type=Path, metavar="YAML", help="take the password from this config")
    gr.set_defaults(func=cmd_gen1_restore)
    for q in (gp, gr):
        g = q.add_argument_group("the device")
        g.add_argument("--ip", default=gen1.AP_IP, metavar="HOST", help="its address or name (default: %(default)s)")
        g.add_argument("--password-file", type=Path, metavar="FILE",
                       help="gen1_ota password (else G1OT_PASSWORD, the config, or asked)")
        g = q.add_argument_group("what to do")
        g.add_argument("--yes", action="store_true", help="do not ask before")
        g.add_argument("--wait", type=float, default=120, metavar="SEC", help="wait for the device (default: %(default)s)")
        g = q.add_argument_group("ESPHome")
        g.add_argument("--runner", choices=compile_.RUNNERS, default="auto",
                       help="how to run ESPHome; auto = the esphome command, else Docker (default: %(default)s)")
        g.add_argument("--image", metavar="NAME:TAG", help=f"with Docker (default: {compile_.DEFAULT_IMAGE})")

    t = _command(sub, "send", usage="ota.py send DEVICE ZIP [options]", parents=[dev, snd, lvl],
                 epilog=_epilog("send DuoBulbG3 out/DuoBulbG3-app-<date>.zip --ip 192.168.1.50 --dry-run", "send"))
    t.add_argument("device", metavar="DEVICE", help=dev_help)
    t.add_argument("zip", type=Path, metavar="ZIP", help="the package made by build")
    g = t.add_argument_group("experimental")
    g.add_argument("--slot-swap", action="store_true", help=SLOT_SWAP_HELP)
    t.set_defaults(func=cmd_send)

    r = _command(sub, "restore", usage="ota.py restore DEVICE [options]", parents=[dev, snd, lvl],
                 epilog=_epilog("restore DuoBulbG3 --ip 192.168.1.50", "restore", RESTORE_HELP))
    r.add_argument("device", metavar="DEVICE", help=dev_help)
    g = r.add_argument_group("firmware")
    g.add_argument("--version", metavar="VER", help="cached version (default: the newest stable one)")
    r.set_defaults(func=cmd_restore)

    bl = _command(sub, "ble", usage="ota.py ble {scan,info,call,wifi} [ARG ...] [options]",
                  epilog=_epilog("ble wifi MyNetwork -", "ble",
                                 "scan: the Shellies in range.  info: Shelly.GetDeviceInfo.\n"
                                 "call METHOD [JSON]: any RPC method.\n"
                                 "wifi SSID [PASSWORD]: set the Wi-Fi and wait for the address ('-' asks for\n"
                                 "the password).\n"
                                 "Needs: pip install bleak, and a Bluetooth LE adapter."))
    bl.add_argument("action", choices=["scan", "info", "call", "wifi"])
    bl.add_argument("args", nargs="*", metavar="ARG", help="call: METHOD [JSON]; wifi: SSID [PASSWORD]")
    g = bl.add_argument_group("the Shelly")
    g.add_argument("-a", "--address", metavar="ADDR", help="Bluetooth address (default: the strongest Shelly in range)")
    g = bl.add_argument_group("what to do")
    g.add_argument("--timeout", type=float, default=15.0, metavar="SEC", help="wait for an answer (default: %(default)s)")
    g.add_argument("--wait", type=float, default=40.0, metavar="SEC", help="wifi: wait for the address up to SEC (default: %(default)s)")
    g.add_argument("--no-wait", action="store_true", help="wifi: do not wait for the address")
    bl.set_defaults(func=cmd_ble)

    lg = _command(sub, "log", usage="ota.py log [options]", parents=[dev, lvl],
                  epilog=_epilog("log --ip 192.168.1.50 --seconds 30", "log"))
    g = lg.add_argument_group("what to do")
    g.add_argument("--seconds", type=float, metavar="SEC", help="stop after SEC seconds (default: Ctrl+C)")
    g.add_argument("--replay", type=Path, metavar="FILE",
                   help="no device: show a saved log (a --log-file file, or the output of --log-level raw) at the chosen level")
    lg.set_defaults(func=cmd_log)

    i = _command(sub, "inspect", usage="ota.py inspect ZIP [--device DEVICE]")
    i.add_argument("zip", type=Path, metavar="ZIP")
    i.add_argument("--device", metavar="DEVICE", help="also show how full the app slot is")
    i.set_defaults(func=cmd_inspect)

    ls = _command(sub, "list", usage="ota.py list [--details]")
    ls.add_argument("--details", "--all", action="store_true", help="two lines per device: profile revision and firmware build ids")
    ls.set_defaults(func=cmd_list)

    pr = _command(sub, "profiles")
    pr.add_argument("--update-lock", action="store_true",
                    help="record the current revision and content of every profile (after raising a revision)")
    pr.add_argument("device", nargs="?", metavar="DEVICE", help="with --check-api: only this profile")
    pr.add_argument("--check-api", action="store_true", help="ask Shelly's update API what it offers for each profile")
    pr.add_argument("--download", action="store_true",
                    help="with --check-api: fetch a new package and compare its flash layout and loader with the profile")
    pr.add_argument("--insecure", action="store_true", help="with --check-api: no TLS check")
    pr.add_argument("--cafile", type=Path, metavar="PEM", help="with --check-api: check TLS against this CA file")
    pr.set_defaults(func=cmd_profiles)

    c = _command(sub, "clean", usage="ota.py clean [--keep N] [--yes]")
    c.add_argument("--keep", type=int, default=5, metavar="N", help="newest ZIPs to keep (default: %(default)s)")
    c.add_argument("--yes", action="store_true", help="really delete")
    c.set_defaults(func=cmd_clean)

    w = _command(sub, "web", usage="ota.py web [options]",
                 epilog=_epilog("web", "web", "The page is served to this PC only; Ctrl+C stops it."))
    w.add_argument("--port", type=int, default=0, metavar="PORT", help="port of the page (default: any free one)")
    w.add_argument("--no-browser", action="store_true", help="do not open the browser, only print the address")
    w.set_defaults(func=cmd_web)

    _command(sub, "doctor", epilog=_epilog("doctor", "doctor", "It only looks; it installs and changes nothing.")).set_defaults(func=cmd_doctor)
    _command(sub, "colors").set_defaults(func=cmd_colors)
    return ap


def main() -> None:
    webjob.handle_cancel()
    args = build_parser().parse_args()
    ui.configure(args.color)
    quiet = getattr(args, "quiet", False) or getattr(args, "log_level", None) == "quiet"
    if not quiet and not (args.func in (cmd_partition_csv, cmd_config, cmd_calib) and not getattr(args, "output", None)):   # these print data to stdout
        ui.say(f"free-shelly-ota {buildinfo.current().short()}")
    try:
        args.func(args)
    except KeyboardInterrupt:
        print("Interrupted.", file=sys.stderr)
        sys.exit(130)
    except EOFError:
        sys.exit(ui.error("No answer: the input was closed."))
    except (builder.OtaError, profile.ProfileError, zipfile.BadZipFile, json.JSONDecodeError, OSError) as e:
        sys.exit(ui.error(e))
    except KeyboardInterrupt:
        sys.exit(ui.error("Interrupted (Ctrl+C)."))


if __name__ == "__main__":
    main()
