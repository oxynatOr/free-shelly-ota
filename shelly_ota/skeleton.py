"""An ESPHome config to start from, made from a profile and its pinout. Pins that are not confirmed are only comments."""

from pathlib import Path

from shelly_ota import profile
from shelly_ota.lint import _parse_size

BOARDS = {"esp32": ("ESP32", "esp32dev"), "esp32c3": ("ESP32C3", "esp32-c3-devkitm-1"),
          "esp32c6": ("ESP32C6", "esp32-c6-devkitc-1")}
STRAPPING = {"esp32": (0, 2, 5, 12, 15), "esp32c3": (2, 8, 9), "esp32c6": (4, 5, 8, 9, 15)}


def _flash_mb(csv: Path) -> int:
    """The smallest common flash size that holds every partition of the CSV."""
    end = 0
    for line in csv.read_text(encoding="utf-8").splitlines():
        cells = [c.strip() for c in line.split("#")[0].split(",")]
        if len(cells) >= 5 and cells[3] and cells[4]:
            end = max(end, _parse_size(cells[3]) + _parse_size(cells[4]))
    return next(mb for mb in (4, 8, 16) if end <= mb * 0x100000)


def _pin(gpio: int, platform: str, indent: int, *, inverted: bool = False, pullup: bool = False) -> list:
    """The lines of a `pin:` entry, short when only the number is needed."""
    extra = []
    if pullup:
        extra += ["mode:", "  input: true", "  pullup: true"]
    if inverted:
        extra.append("inverted: true")
    if gpio in STRAPPING[platform]:
        extra.append("ignore_strapping_warning: true")
    pad = " " * indent
    if not extra:
        return [f"{pad}pin: GPIO{gpio}"]
    return [f"{pad}pin:", f"{pad}  number: GPIO{gpio}"] + [f"{pad}  {line}" for line in extra]


def _component(part: dict, platform: str, has_relay: bool) -> list:
    """[(top level key, lines)] for one part; an empty key means: comment lines only."""
    kind, inverted, pullup = part["type"], part.get("inverted", False), part.get("pullup", False)
    if kind == "relay":
        return [("switch", ["  - platform: gpio", "    id: relay", '    name: "Relay"', *_pin(part["gpio"], platform, 4),
                            "    restore_mode: ALWAYS_OFF"])]
    if kind in ("button", "switch_input"):
        key, name = ("button_input", "Button") if kind == "button" else ("switch_input", "Switch input")
        lines = ["  - platform: gpio", f"    id: {key}", f'    name: "{name}"',
                 *_pin(part["gpio"], platform, 4, inverted=inverted, pullup=pullup)]
        if kind == "button" and has_relay:
            lines += ["    on_press:", "      - switch.toggle: relay"]
        return [("binary_sensor", lines)]
    if kind == "status_led":
        return [("status_led", _pin(part["gpio"], platform, 2, inverted=inverted))]
    if kind == "led_strip":
        return [("light", ["  - platform: esp32_rmt_led_strip", '    name: "LED"', *_pin(part["gpio"], platform, 4),
                           f"    num_leds: {part.get('count', 1)}", f"    chipset: {part.get('chipset', 'WS2812')}",
                           "    channel_colors: GRB  # not in the pinout data: check the colours"])]
    if kind == "led_rgb":
        outputs = []
        for colour in ("red", "green", "blue"):
            outputs += ["  - platform: ledc", f"    id: led_{colour}", *_pin(part[colour], platform, 4)]
            if inverted:
                outputs.append("    inverted: true")
        return [("output", outputs), ("light", ["  - platform: rgb", '    name: "LED"', "    red: led_red",
                                                 "    green: led_green", "    blue: led_blue"])]
    if kind == "ntc":
        return [("sensor", ["  # Raw voltage only: the divider is not in the pinout data. For degrees add `resistance` and `ntc` sensors.",
                            "  - platform: adc", '    name: "NTC voltage"', *_pin(part["gpio"], platform, 4),
                            "    attenuation: 12db"])]
    if kind == "bl0942":
        return [("uart", ["  id: bl0942_uart", f"  tx_pin: GPIO{part['tx']}", "  rx_pin:", f"    number: GPIO{part['rx']}",
                          "    mode:", "      input: true", "      pullup: true",
                          f"  baud_rate: {part.get('baud', 9600)}", "  stop_bits: 1"]),
                ("sensor", ["  # ESPHome's default calibration: compare with a reference meter.", "  - platform: bl0942",
                            "    uart_id: bl0942_uart", "    voltage:", '      name: "Voltage"', "    current:",
                            '      name: "Current"', "    power:", '      name: "Power"'])]
    note = part.get("note", "No component generated")
    return [("", [f"# {part.get('name', kind)}: GPIO{part['gpio']}. {note}."])]


def esp32_block(device: "profile.Profile") -> list:
    """The `esp32:` part of a config for this profile (the layout of its partition CSV)."""
    variant, board = BOARDS[device.platform]
    flash = _flash_mb(profile.MODULE_DIR / "partitions" / device.csv_name)
    return ["esp32:", f"  variant: {variant}", f"  board: {board}", f"  flash_size: {flash}MB",
            f"  partitions: {device.csv_name}", "  framework:", "    type: esp-idf", "    sdkconfig_options:",
            f'      CONFIG_PARTITION_TABLE_OFFSET: "0x{device.pt_offset:x}"', "    advanced:",
            "      enable_ota_rollback: false"]


def skeleton(device: "profile.Profile", data: dict) -> str:
    platform = device.platform
    node = "".join(c if c.isalnum() else "-" for c in device.name.lower())
    later = ", ".join(f"{v.csv_name} from Shelly {v.layout_since}" for v in device.variants()[1:])

    out = [f"# ESPHome skeleton for the {device.display_name}, generated from pinouts/{device.name}.yaml.",
           f"# Pins: {data['source']}",
           "#",
           "# NOT a finished config: there is no overload and no overtemperature protection. Ready-made blocks:",
           "# https://github.com/oxynatOr/esphome-configs",
           "# Check Wi-Fi, api and ota before the first OTA, or you can lock yourself out.",
           f"# Copy partitions/{device.csv_name} next to this file." + (f" Other layouts: {later}." if later else ""),
           "",
           "esphome:", f"  name: {node}", f'  friendly_name: "{device.display_name}"']
    if data.get("pad_hold"):
        out += ["  # Shelly OS leaves the pad hold on, and the update only soft-resets the chip.", "  on_boot:",
                "    priority: 1000", "    then:", "      - lambda: |-"]
        out += [f"          gpio_hold_dis(GPIO_NUM_{gpio});" for gpio in data["pad_hold"]]
    out += ["", *esp32_block(device), "", "logger:"]
    if platform != "esp32":
        out.append("  hardware_uart: UART0  # the default USB port uses GPIOs that some Shellys need")
    out += ["", "api:", "  encryption:", "    key: !secret api_key", "",
            "ota:", "  - platform: esphome", "    allow_partition_access: true", "",
            "wifi:", "  ssid: !secret wifi_ssid", "  password: !secret wifi_password", "  ap:",
            "    password: !secret ap_password", "", "captive_portal:"]

    has_relay = any(p["type"] == "relay" and p["status"] == "confirmed" for p in data["parts"])
    sections, notes = {}, []
    for part in data["parts"]:
        for key, lines in _component(part, platform, has_relay):
            if part["status"] != "confirmed":
                notes.append(f"# NOT CONFIRMED, check before you enable it ({part['type']}):")
                notes += [f"# {line}" for line in ([f"{key}:"] if key else []) + lines]
            elif key:
                sections.setdefault(key, []).extend(lines)
            else:
                notes += lines
    for key, lines in sections.items():
        out += ["", f"{key}:", *lines]
    if notes:
        out += ["", *notes]
    return "\n".join(out) + "\n"
