"""Which official package and which flash layout a command works with. No questions and no output: that is ota.py."""

from __future__ import annotations

from pathlib import Path

from . import builder, devicegen, firmware, lint, partcsv, profile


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
    found = [z for d in sorted(firmware.FW_DIR.iterdir()) if d.is_dir() and (z := firmware.cached_zip(d.name, fw_dir=firmware.FW_DIR))]         if firmware.FW_DIR.is_dir() else []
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
    size = table_app_size(p, yaml_path, factory)
    return None if size is None else variant_for_size(p, size)


def variant_for_size(p, size: int):
    """The layout of the profile with this app slot size; OtaError if it knows none."""
    variants = p.variants()
    match = next((v for v in variants if v.app_slot_size == size), None)
    if match is None:
        known = ", ".join(f"0x{v.app_slot_size:x} ({v.csv_name})" for v in variants)
        raise builder.OtaError(f"Your partition table has {p.app_ptn} = 0x{size:x}; the {p.name} profile knows {known}.")
    return match
