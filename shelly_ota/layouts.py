"""Which official package and which flash layout a command works with. Questions come in as callbacks from ota.py, which also owns the output."""

from __future__ import annotations

from pathlib import Path
from typing import Callable

from . import MODULE_DIR, builder, devicegen, firmware, lint, partcsv, profile


def fetch_official(p, *, refresh=False, version=None, insecure=False, cafile=None, channel="stable",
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


def cached_official(p, wanted, version: str | None, channel: str) -> Path | None:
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


def newest_cached_package() -> Path | None:
    """The cached package of any device that was written last (the root is the same in all of them)."""
    if not firmware.FW_DIR.is_dir():
        return None
    found = [z for d in sorted(firmware.FW_DIR.iterdir())
             if d.is_dir() and (z := firmware.cached_zip(d.name, fw_dir=firmware.FW_DIR))]
    return max(found, key=lambda z: z.stat().st_mtime, default=None)


def table_app_size(p, yaml_path, factory, cfg=None) -> int | None:
    """Size of the app partition in the user's own partition table: from the CSV of the ESPHome config, else from factory.bin."""
    if yaml_path:
        try:
            config = cfg if cfg is not None else lint.load_file(yaml_path)
            name = (config.get("esp32") or {}).get("partitions")
            if isinstance(name, str) and (yaml_path.parent / name).is_file():
                written = partcsv.size_text((yaml_path.parent / name).read_text(encoding="utf-8"), p.app_ptn)
                if written is not None:
                    return partcsv.parse_size(written)
        except (OSError, ValueError, AttributeError, lint.yaml.YAMLError):
            pass
    if factory and factory.is_file():
        data = factory.read_bytes()
        for offset in (p.pt_offset, builder.RELOCATED_PT_ADDR):
            entry = next((e for e in devicegen.parse_partitions(data[offset:offset + 4096]) if e["name"] == p.app_ptn), None)
            if entry:
                return entry["size"]
    return None


def layout_for_build(p, *, layout: str | None, yaml_path, factory):
    """For a profile with several flash layouts: the one to build for, or None to let the official package decide.

    `layout` (--layout) wins; otherwise the user's partition table says it."""
    variants = p.variants()
    if not variants[1:]:
        if layout:
            raise builder.OtaError(f"--layout: the {p.name} profile has only one flash layout.")
        return None
    names = ["base"] + [v.layout_since for v in variants[1:]]
    if layout:
        if layout not in names:
            raise builder.OtaError(f"--layout {layout}: the {p.name} profile knows {', '.join(names)}.")
        return variants[names.index(layout)]
    return layout_of_table(p, yaml_path, factory)


def layout_of_table(p, yaml_path, factory, cfg=None):
    """The layout the user's own partition table is made for, or None if no table can be read."""
    size = table_app_size(p, yaml_path, factory, cfg)
    return None if size is None else variant_for_size(p, size)


def variant_for_size(p, size: int):
    """The layout of the profile with this app slot size; OtaError if it knows none."""
    variants = p.variants()
    match = next((v for v in variants if v.app_slot_size == size), None)
    if match is None:
        known = ", ".join(f"0x{v.app_slot_size:x} ({v.csv_name})" for v in variants)
        raise builder.OtaError(f"Your partition table has {p.app_ptn} = 0x{size:x}; the {p.name} profile knows {known}.")
    return match


def official_for_build(p, wanted, *, official: Path | None, version: str | None, channel: str, from_version: str | None,
                       download: bool, insecure: bool, cafile) -> Path:
    """The official package a build starts from: `official` (--official), the cache, or with `download` the update API.
    `p`: the profile of the layout to build for. `wanted`: that layout if the user's table names one, else None."""
    if official:
        if wanted and builder.zip_layout_problems(wanted, builder.require_zip(official, "official ZIP")):
            raise builder.OtaError(f"--official {official.name} has another flash layout than your partition table "
                                   f"({wanted.csv_name}). Give the matching package, or build with the matching CSV.")
        return official
    found = cached_official(p, wanted, version, channel)
    if found is not None:
        return found
    if not download:
        if channel == "beta" and not version:
            raise builder.OtaError(f"No beta of {p.name} with the layout needed is cached in "
                                   f"{firmware.FW_DIR / p.package_name}. Fix: 'ota.py fetch {p.name} --channel beta', "
                                   "or add --download.")
        if wanted:
            raise builder.OtaError(
                f"No official {p.name} package with this flash layout ({p.csv_name}, app slot 0x{p.app_slot_size:x}) in "
                f"{firmware.FW_DIR / p.package_name}.\n  Fix: 'ota.py fetch {p.name}' gets the newest package, which may "
                f"have another layout; an older one: add --from-version <installed version> to that fetch. Or pass "
                f"--official <zip>.", cause="build_layout")
        raise builder.OtaError(
            f"No official {p.name} ZIP in {firmware.FW_DIR / p.package_name}. Put one there, pass --official <zip>, "
            f"run 'ota.py fetch {p.name}', or add --download to build.")
    found = fetch_official(p, version=version, insecure=insecure, cafile=cafile, channel=channel, from_version=from_version)
    if wanted and builder.zip_layout_problems(wanted, found):
        raise builder.OtaError(f"The package from the update API has another flash layout than your partition table "
                               f"({wanted.csv_name}), and no matching one is cached in {firmware.FW_DIR / p.package_name}.")
    return found


def official_for_csv(p, *, layout: str | None, official: Path | None, version: str | None, channel: str, insecure: bool,
                     cafile, ask_download: Callable[[str], bool]) -> Path:
    """The official package `partition-csv` reads the table from: `official`, the cache, or the update API if
    `ask_download`, given what is missing, says so."""
    wanted = None
    if layout:
        # --layout decides alone: partition-csv has no YAML and no factory.bin to read a table from
        wanted = layout_for_build(p, layout=layout, yaml_path=None, factory=None)
    found = official or cached_official(p, wanted, version, channel)
    if found:
        if wanted and builder.zip_layout_problems(wanted, found):
            raise builder.OtaError(f"{found.name} has another flash layout than --layout {layout}.")
        return found
    what = f"No official {p.name} package"
    if layout:
        what += f" with the layout '{layout}'"
    if version:
        what += f" in version {version}"
    what += f" is cached in {firmware.FW_DIR / p.package_name}."
    shipped = MODULE_DIR / "partitions" / (wanted or p).csv_name
    if layout and shipped.is_file():
        what += f" The table of that layout also ships with the tool: {shipped}"
    if not ask_download(what):
        raise builder.OtaError(f"{what}\n  Fix: add --download, run 'ota.py fetch {p.name}', "
                               f"or pass --official <zip>.")
    found = fetch_official(p, refresh=True, version=version, insecure=insecure, cafile=cafile, channel=channel)
    if wanted and builder.zip_layout_problems(wanted, found):
        raise builder.OtaError(f"The update API serves {found.parent.name}, which has another flash layout than --layout "
                               f"{layout}. Older packages: 'ota.py fetch {p.name} --from-version <installed version>'.")
    return found
