"""Self-update for ESPHome on a Shelly Gen1 (ESP8266, rBoot layout), replacing the eboot OTA that does not exist there.

Adds the receiver (gen1_ota.cpp), the boot confirmation for rBoot, the linker script for the slot the layout names and
the wrapper that keeps the SDK RF calibration away from the stock firmware's RF init data.

The flash layout (rBoot config sector, the two slots, the staging area) is not hard-coded: it comes from a partition CSV in the
format of the stock partition tables of the Gen2+ profiles: `partitions: SHSW-1-stock.csv` (one of the files shipped in
partitions/, one per Gen1 model) or a file of your own next to the configuration, see layout.py.
"""
import importlib.util
import sys
from pathlib import Path

import esphome.codegen as cg
import esphome.config_validation as cv
from esphome.const import CONF_ID, CONF_OTA, CONF_PASSWORD, CONF_PLATFORM, CONF_PORT, PLATFORM_ESP8266
from esphome.core import CORE
import esphome.final_validate as fv
from esphome.config_helpers import filter_source_files_from_defines
from esphome.helpers import copy_file_if_changed, write_file_if_changed

_spec = importlib.util.spec_from_file_location("gen1_ota_layout", Path(__file__).parent / "layout.py")
gen1_layout = importlib.util.module_from_spec(_spec)  # pure Python, shared with tools/gen1_ota.py
sys.modules["gen1_ota_layout"] = gen1_layout  # the dataclass needs its module registered
_spec.loader.exec_module(gen1_layout)

DEPENDENCIES = ["wifi"]

LD_INSTALL_SCRIPT = """\
Import("env")
import os
import shutil

framework = env.PioPlatform().get_package_dir("framework-arduinoespressif8266")
shutil.copy(
    os.path.join(env["PROJECT_DIR"], "gen1_slot.ld"),
    os.path.join(framework, "tools", "sdk", "ld", "gen1_slot.ld"),
)
"""

CONF_CONFIRM_AFTER = "confirm_after"
CONF_PARTITIONS = "partitions"
CONF_ESPHOME_OTA = "esphome_ota"
CONF_OWN_PROTOCOL = "own_protocol"
CONF_EXCLUSIVE_AP = "exclusive_ap"
PARTITIONS_DIR = Path(__file__).parent / "partitions"


def _partitions_path(value):
    """A partition CSV next to the configuration, or one of the shipped ones (partitions/<name>)."""
    value = cv.string_strict(value)
    candidates = [Path(value) if Path(value).is_absolute() else Path(CORE.relative_config_path(value)), PARTITIONS_DIR / value]
    for path in candidates:
        if path.is_file():
            return str(path)
    shipped = ", ".join(sorted(p.name for p in PARTITIONS_DIR.glob("*.csv")))
    raise cv.Invalid(f"partition file {value!r} not found (next to the configuration, or one of: {shipped})")


def _load_partitions(value):
    path = _partitions_path(value)
    try:
        gen1_layout.parse_csv(Path(path).read_text(encoding="utf-8"))
    except gen1_layout.LayoutError as e:
        raise cv.Invalid(f"{value}: {e}") from None
    return path


def _check_options(config):
    if config[CONF_OWN_PROTOCOL] and CONF_PASSWORD not in config:
        raise cv.Invalid(f"{CONF_PASSWORD} is required for the own protocol (or set {CONF_OWN_PROTOCOL}: false)")
    if not config[CONF_OWN_PROTOCOL] and not config[CONF_ESPHOME_OTA]:
        raise cv.Invalid(f"{CONF_OWN_PROTOCOL}: false leaves no way to update: set {CONF_ESPHOME_OTA}: true")
    return config


def _exclusive_ap(value):
    value = cv.boolean(value)
    if value:
        cv.require_esphome_version(2026, 11, 0)(value)  # older versions would ignore the define without a word
    return value


def _final_validate(config):
    ota = [c for c in fv.full_config.get().get(CONF_OTA, []) if c.get(CONF_PLATFORM) == "esphome"]
    if ota and not config[CONF_ESPHOME_OTA]:
        # ESPHome's OTA writes an eboot layout: on a rBoot device that would destroy both slots
        raise cv.Invalid(f"'ota: platform: esphome' needs '{CONF_ESPHOME_OTA}: true' here (its eboot backend would overwrite the rBoot slots)")
    if config[CONF_ESPHOME_OTA] and not ota:
        raise cv.Invalid(f"{CONF_ESPHOME_OTA}: true needs an 'ota:' entry with 'platform: esphome'")


FINAL_VALIDATE_SCHEMA = _final_validate

# gen1_ota_backend.cpp is only built for esphome_ota
FILTER_SOURCE_FILES = filter_source_files_from_defines({"gen1_ota_backend.cpp": "GEN1_OTA_ESPHOME_BACKEND"})

gen1_ota_ns = cg.esphome_ns.namespace("gen1_ota")
Gen1OTAComponent = gen1_ota_ns.class_("Gen1OTAComponent", cg.Component)

CONFIG_SCHEMA = cv.All(
    cv.Schema(
        {
            cv.GenerateID(): cv.declare_id(Gen1OTAComponent),
            cv.Optional(CONF_PASSWORD): cv.All(cv.string_strict, cv.Length(min=8)),
            cv.Optional(CONF_ESPHOME_OTA, default=False): cv.boolean,
            cv.Optional(CONF_OWN_PROTOCOL, default=True): cv.boolean,
            cv.Optional(CONF_EXCLUSIVE_AP, default=False): _exclusive_ap,
            cv.Optional(CONF_PORT, default=8267): cv.port,
            cv.Optional(CONF_CONFIRM_AFTER, default="10s"): cv.positive_time_period_milliseconds,
            cv.Optional(CONF_PARTITIONS, default="SHSW-1-stock.csv"): _load_partitions,
        }
    ).extend(cv.COMPONENT_SCHEMA),
    cv.only_on([PLATFORM_ESP8266]),
    _check_options,
)


async def to_code(config):
    var = cg.new_Pvariable(config[CONF_ID])
    await cg.register_component(var, config)
    cg.add(var.set_password(config.get(CONF_PASSWORD, "")))
    cg.add(var.set_legacy(config[CONF_OWN_PROTOCOL]))
    cg.add(var.set_port(config[CONF_PORT]))
    cg.add(var.set_confirm_after(config[CONF_CONFIRM_AFTER]))
    lay = gen1_layout.parse_csv(Path(config[CONF_PARTITIONS]).read_text(encoding="utf-8"))
    for name, value in gen1_layout.defines(lay).items():
        cg.add_define(name, cg.RawExpression(value))
    # RF calibration to the layout's sector instead of flash size - 0x4000 (see gen1_ota.cpp)
    cg.add_build_flag("-Wl,--wrap=user_rf_cal_sector_set")
    # cache mapping of the second MB (slot 1), see gen1_ota.cpp
    cg.add_build_flag("-Wl,--wrap=Cache_Read_Enable")
    # Sketch linked for the rBoot slot 0 of the layout; ESPHome preferences / EEPROM from the partition CSV. Both builders only take a
    # bare script name that is found on the linker search path: the native build searches <build>/.pioenvs/<name>/ld, the
    # PlatformIO build the framework's ld folder (copied there by a pre-build script).
    ld = Path(CORE.relative_build_path("gen1_slot.generated.ld"))
    write_file_if_changed(ld, gen1_layout.render_ld(lay))
    native_ld_dir = Path(CORE.relative_pioenvs_path(CORE.name, "ld"))
    native_ld_dir.mkdir(parents=True, exist_ok=True)
    copy_file_if_changed(ld, native_ld_dir / "gen1_slot.ld")
    copy_file_if_changed(ld, Path(CORE.relative_build_path("gen1_slot.ld")))
    write_file_if_changed(CORE.relative_build_path("gen1_ld_install.py"), LD_INSTALL_SCRIPT)
    cg.add_platformio_option("extra_scripts", ["pre:gen1_ld_install.py"])
    cg.add_platformio_option("board_build.ldscript", "gen1_slot.ld")
    if config[CONF_ESPHOME_OTA]:
        _use_esphome_ota_backend()
    if config[CONF_EXCLUSIVE_AP]:
        # While the fallback AP is up, ESPHome stops trying the configured networks (its mode for radios that cannot do
        # both). On the ESP8266 the retries otherwise take the AP down every few seconds. The AP pauses after 5 minutes
        # (15 with a client) so the networks are tried again.
        cg.add_define("USE_WIFI_AP_EXCLUSIVE")


def _use_esphome_ota_backend():
    """ESPHome's `ota: platform: esphome` with our backend (gen1_ota_backend.cpp) instead of the eboot one.

    The core `ota` component picks its backend per platform and has no hook for another one, so the core files of the ESP8266
    backend (.cpp and .h) are left out of the build (a wrapper around the core's FILTER_SOURCE_FILES) and this component brings
    its own ota_backend_esp8266.h / gen1_ota_backend.cpp, found by the include path. The receiver of the ESPHome OTA then inflates the deflate stream itself (USE_OTA_DEFLATE, which the core
    only turns on for other platforms): the backend gets the plain image and converts it.
    """
    import esphome.components.ota as core_ota

    backend = Path(core_ota.__file__).parent / "ota_backend_esp8266.cpp"
    if not backend.is_file() or not hasattr(core_ota, "FILTER_SOURCE_FILES"):
        raise cv.Invalid("this ESPHome version has no ota_backend_esp8266.cpp: the gen1_ota backend needs porting")
    if not getattr(core_ota.FILTER_SOURCE_FILES, "_gen1_wrapped", False):
        core_filter = core_ota.FILTER_SOURCE_FILES

        def filter_source_files():
            return list(core_filter()) + ["ota_backend_esp8266.cpp", "ota_backend_esp8266.h"]

        filter_source_files._gen1_wrapped = True
        core_ota.FILTER_SOURCE_FILES = filter_source_files
    # The core includes "esphome/components/ota/ota_backend_esp8266.h" (ota_esphome.cpp) and "ota_backend_esp8266.h" (the factory):
    # a shim with that name, found through two include paths, hands both to this component's header.
    inc = Path(CORE.relative_build_path("gen1_ota_inc"))
    write_file_if_changed(
        inc / "esphome" / "components" / "ota" / "ota_backend_esp8266.h",
        '#pragma once\n#include "esphome/components/gen1_ota/gen1_ota_backend.h"\n',
    )
    cg.add_build_flag(f"-I{inc}")
    cg.add_build_flag(f"-I{inc / 'esphome' / 'components' / 'ota'}")
    cg.add_define("GEN1_OTA_ESPHOME_BACKEND")
    cg.add_define("USE_OTA_DEFLATE")  # compile ESPHome's inflater (ota_esphome_inflate*.c/cpp)
