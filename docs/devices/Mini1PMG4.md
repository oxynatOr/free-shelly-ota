# Shelly Mini 1PM Gen4

[← README](../../README.md) · [All devices](README.md) · [Commands](../commands.md)

![State: confirmed](https://img.shields.io/badge/state-confirmed-brightgreen.svg?style=flat-square)
![State of the Zigbee variant: DevKit-tested](https://img.shields.io/badge/state-devkit%20tested-blueviolet.svg?style=flat-square)
![Generation: 4](https://img.shields.io/badge/gen-4-lightgrey.svg?style=flat-square)
![Chip: ESP32-C6](https://img.shields.io/badge/chip-ESP32--C6-blue.svg?style=flat-square)
![Package: 2.1.0](https://img.shields.io/badge/package-2.1.0-lightgrey.svg?style=flat-square)
![Variant: Zigbee](https://img.shields.io/badge/variant-Zigbee-orange.svg?style=flat-square)

[🧰 Before you start](#before-you-start) · [⚙️ Config](#esphome-config) · [📍 Pins](#pins) · [⚡ Flash it](#flash-it) · [👀 What to expect](#what-to-expect) · [↩️ Way back](#way-back)

## At a glance

| Fact | Value |
| --- | --- |
| **State** | ✅ confirmed ([what ran](#what-ran-on-real-hardware)) |
| **Profile** | `Mini1PMG4`, `Mini1PMG4ZB` |
| **Package** | 2.1.0 (stable) |
| **Partition table** | `0x10000`, app slot `0x300000` |
| **Bootloader `min_version`** | `1.0.9` (set in the profile) |

## What ran on real hardware

| What | Result |
| --- | --- |
| `Mini1PMG4` from stock `1.5.99-g4prod1` over OTA with `--esphome-factory` and the config below, then a later ESPHome OTA | ✅ runs ([jonnevw](https://github.com/jonnevw), [#159](https://github.com/oxynatOr/free-shelly-ota/issues/159), reported 2026-11-29) |
| Relay, button, temperature, the meter's voltage reading ([Pins](#pins)) and Thread | ✅ work ([jonnevw](https://github.com/jonnevw), [#159](https://github.com/oxynatOr/free-shelly-ota/issues/159)) |
| `Mini1PMG4ZB` (Zigbee variant) | 🔬 dev board only ([Zigbee variant](#zigbee-variant)) |

Not checked yet: switch input, status LED, power and current under load, the official package version used, and a `send` log.

> [!NOTE]
> **Package 2.1.0**
>
> - **Stable since 2026-10-14,** also for the Zigbee variant.
> - **Same as 2.0.1** in bootloader, partition table and filesystem.

## Before you start

Check first:

- [ ] the device runs Shelly's own firmware, not ESPHome yet
- [ ] you know its IP address (`--ip`), or this PC is on the device's own access point (default `192.168.33.1`)
- [ ] the device can reach this PC: same network, port 8000 (`--port`) not blocked
- [ ] your ESPHome config uses the partition table below and is compiled
- [ ] a UART adapter is at hand as your way back ([Recovery over UART](../recovery-uart.md))

### Quick path

Only after the checks above and the safety box at the end. The long version is under [Flash it](#flash-it).

```
python ota.py fetch Mini1PMG4 --insecure
python ota.py build Mini1PMG4 app.ota.bin --esphome-factory app.factory.bin --esphome-yaml app.yaml
python ota.py send Mini1PMG4 out/Mini1PMG4-app-<date>.zip --ip <device IP>
```

## ESPHome config

> [!IMPORTANT]
> `build` refuses a config without Shelly's partition table. Copy `partitions/Mini1PMG4-stock.csv` from this repository next to your
> YAML and keep `CONFIG_PARTITION_TABLE_OFFSET: "0x10000"`.

```yaml
esphome:
  platformio_options:                # the C6 needs the 80 MHz flash header; without it `build` may refuse to replace the bootloader
    board_build.flash_mode: dio
    board_build.f_flash: 80000000L
    board_build.flash_size: 8MB

esp32:
  variant: ESP32C6
  board: esp32-c6-devkitc-1
  flash_size: 8MB
  partitions: Mini1PMG4-stock.csv        # copy from partitions/ in this repository
  framework:
    type: esp-idf
    sdkconfig_options:
      CONFIG_PARTITION_TABLE_OFFSET: "0x10000"
    advanced:
      enable_ota_rollback: false

ota:
  - platform: esphome
    allow_partition_access: true
```

## Pins

| Function | Pin | Status |
| --- | --- | --- |
| Relay | GPIO10 | works under ESPHome |
| Button (onboard) | GPIO22, reads low when pressed | works under ESPHome |
| BL0942 power meter (UART 1, 9600 baud, 8N1) | RX GPIO19, TX GPIO20 | voltage reading works; power and current under load not reported |
| NTC (temperature) | GPIO4 | works under ESPHome |
| Switch input (SW) | GPIO12 | listed, not reported as tried |
| Status LED | GPIO5 | listed, not reported as tried; polarity not known |
| BL0942 interrupt input | GPIO18 | **not confirmed**: read from the stock firmware only |

Source: a device report on one unit ([#159](https://github.com/oxynatOr/free-shelly-ota/issues/159), thanks to
[jonnevw](https://github.com/jonnevw)), who took the list from
[automatous-io's GPIO table](https://github.com/automatous-io/shelly-1-gen4-matter-thread/blob/main/docs/GPIO.md#shelly-1pm-mini-gen4)
(hardware revision v0.1.1). Button, UART pins and baud rate agree with what had been read from Shelly's firmware (2.0.1) before.
The baud rate comes from that firmware.

The ESPHome device page for this model does not exist yet (sitemap checked 2026-10-16), so there is nothing to compare with. The Zigbee variant and the normal
variant share the same values for button, UART and interrupt input in Shelly's firmware; none of the pins was tried on a Zigbee unit.

## Flash it

1. **Install the requirements** (once):

   ```
   pip install -r requirements.txt
   ```

2. **Fetch** the official package:

   ```
   python ota.py fetch Mini1PMG4 --insecure
   ```

3. **Build:** put your app into it; the ZIP goes to `out/`:

   ```
   python ota.py build Mini1PMG4 app.ota.bin --esphome-factory app.factory.bin --esphome-yaml app.yaml
   ```

4. **Check the device** first. Nothing is sent:

   ```
   python ota.py send Mini1PMG4 out/Mini1PMG4-app-<date>.zip --ip <device IP> --dry-run
   ```

5. **Flash it** (the log goes to a file with `--log-file`):

   ```
   python ota.py send Mini1PMG4 out/Mini1PMG4-app-<date>.zip --ip <device IP> --log-file
   ```

`app.ota.bin` and `app.factory.bin` are the two files ESPHome compiles. `--dry-run` only checks the device and, for this
package, reads the update target slot. Command reference: [Commands](../commands.md).

## What to expect

`send` shows these lines at the default log level, in this order:

| # | Log line | Meaning |
| --- | --- | --- |
| 1 | `Update target slot: 0 ...` | The slot check of `send`. Anything else: run `python ota.py restore Mini1PMG4` first |
| 2 | `Device: The bootloader will be replaced ...` (raw log: `Boot: cur ... min ... update? 1`) | The installer will write ESPHome's bootloader. `WARNING: ESPHome's bootloader was NOT written` (`update? 0`) means it will not: build again with a higher `--boot-min-version` ([why](../bootloader-and-slots.md#is-the-new-bootloader-really-written-min_version)) |
| 3 | The progress (`Update: ... %`, one line that updates in place) up to 100 %, then `Done: update installed, the device confirmed it` | The device restarts into ESPHome |

## Notes for this device

- **Slot not readable at first.** `send` could not read the update target slot. The reporter flashed the stock firmware first
  (`python ota.py restore Mini1PMG4`) to settle the slot, then flashed.
- **eFuse warning.** The known warning appeared; everything works all the same.
- **Relay dead after the update?** Disconnect the device from mains once ([help](../troubleshooting.md#esphome-does-not-start-after-the-update)).
- **Report what is missing.** If you flash one, please report the items under [What ran](#what-ran-on-real-hardware), especially the log
  lines `Update target slot`, `Boot: cur ... update?` and `Will write to slot`.
- **Dev board.** Played through with the DevKit image before, on 2026-10-23 (see [Dev board runs](../devkit-runs.md)).

## Zigbee variant

`Mini1PMG4ZB` is the Zigbee firmware variant of the same hardware (listed under `alt` in the update reply of `Mini1PMG4`; its profile has `parent: Mini1PMG4`). Use the same config and flash it with `python ota.py send Mini1PMG4ZB ...` after building with `build Mini1PMG4ZB`. Played through on a dev board as well (2026-10-23, see [Dev board runs](../devkit-runs.md)); not on the real device. On the dev board the Zigbee firmware had no Wi-Fi and opened no access point: `python ota.py ble wifi SSID -` ([ble](../commands.md#ble)) gave it one before `send`.

## Way back

From ESPHome, [UART](../recovery-uart.md) and your flash backup are the way back.

> [!NOTE]
> `restore` is a reset, not a way back: while Shelly's firmware still runs, `python ota.py restore Mini1PMG4` sends the official
> firmware again. Once ESPHome's bootloader runs, it gets no answer.

---

> [!WARNING]
> - **Wipes Wi-Fi and settings.** ESPHome opens its own access point or joins the Wi-Fi from your config; if nothing comes up, power-cycle the device ([help](../troubleshooting.md#esphome-does-not-start-after-the-update)).
> - **No sure way back over the network** once ESPHome's bootloader runs: `restore` gets no answer, only UART always brings Shelly OS back ([Recovery over UART](../recovery-uart.md)). Take a flash backup first if you can.
> - **The config is yours.** The tool checks the package, not your ESPHome config: pins, relay and limits are your responsibility, and a wrong `ota:`, `api:` or Wi-Fi setting can leave the device unreachable (then only UART helps). Test the config on a dev board first.
> - **Flashed it? Tell us,** also when it worked: [open a device report](https://github.com/oxynatOr/free-shelly-ota/issues/new?template=device-report.yml).

[Bootloader and slots](../bootloader-and-slots.md) · [Troubleshooting](../troubleshooting.md) · [Recovery over UART](../recovery-uart.md)
