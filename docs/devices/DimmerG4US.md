# Shelly Dimmer Gen4 US

[← README](../../README.md) · [All devices](README.md) · [Commands](../commands.md)

![State: DevKit-tested](https://img.shields.io/badge/state-devkit%20tested-blueviolet.svg?style=flat-square)
![Generation: 4](https://img.shields.io/badge/gen-4-lightgrey.svg?style=flat-square)
![Chip: ESP32-C6](https://img.shields.io/badge/chip-ESP32--C6-blue.svg?style=flat-square)

[🧰 Before you start](#before-you-start) · [⚙️ Config](#esphome-config) · [📍 Pins](#pins) · [⚡ Flash it](#flash-it) · [👀 What to expect](#what-to-expect) · [↩️ Way back](#way-back)

Gen4 / ESP32-C6, the US dimmer with Matter (`S4DM-0A102US`). Thanks to [davidcoulson](https://github.com/davidcoulson) for the request and the offer to test on a real unit ([#166](https://github.com/oxynatOr/free-shelly-ota/issues/166)). The Zigbee build (`DimmerG4USZB`) has no profile yet.

## At a glance

| Fact | Value |
| --- | --- |
| **State** | 🔬 DevKit-tested |
| **Profile** | `DimmerG4US` |
| **Package** | 2.0.3 |
| **Partition table** | `0x10000`, app slot `0x300000` |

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
python ota.py fetch DimmerG4US --insecure
python ota.py build DimmerG4US app.ota.bin --esphome-factory app.factory.bin --esphome-yaml app.yaml
python ota.py send DimmerG4US out/DimmerG4US-app-<date>.zip --ip <device IP>
```

## ESPHome config

> [!IMPORTANT]
> `build` refuses a config without Shelly's partition table. Copy `partitions/DimmerG4US-stock.csv` from this repository next to your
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
  partitions: DimmerG4US-stock.csv        # copy from partitions/ in this repository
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
| STM32 link, UART 1 (57600 8N1) | RX GPIO1, TX GPIO10 | measured on a real unit, works under ESPHome |
| STM32 reset (NRST) | GPIO4, low = reset | measured on a real unit |
| STM32 boot (BOOT0) | GPIO5, high = ROM bootloader (8E1), low = app | measured on a real unit; keep it low |
| Zero-cross, triac or LED driver | none | not on the ESP; the STM32 does it |
| Button, status LED, NTC | not known | not read |

Source: a device report on one unit ([#166](https://github.com/oxynatOr/free-shelly-ota/issues/166), thanks to [davidcoulson](https://github.com/davidcoulson)): the pins from the stock log line `STM pin configuration`, each confirmed by probing. Only this one unit, one LED bulb and one meter.

The link as reported (not checked against the firmware by us): frame `AA 55 LEN CMD DATA... CKSUM`, with `CKSUM = -(LEN + sum of the payload bytes) & 0xFF`; the reply is `AA 55 LEN (CMD|0x80) STATUS DATA... CKSUM`, STATUS 0 = ok. `0x30` returns the STM32 firmware version, `0x62 [hi lo]` sets the output level 0..1000 (big-endian, with a built-in ramp), `0x66` returns the metering including the mains voltage. On a 121 V mains with an LED bulb: level 1000 gave 120 V RMS, 500 gave 90 V, 250 gave 78 V, 100 gave 67 V, 0 is off (5.5 V leakage). The lowest usable level depends on the bulb. Leading or trailing edge is not known.

> [!WARNING]
> **Do not use ESPHome's `shelly_dimmer` light on this device.** It is written for the Gen1 Shelly Dimmer 2 and its own STM32 firmware: it talks at 115200 baud with NRST on GPIO5 and BOOT0 on GPIO4 by default (here it is 57600 baud, NRST GPIO4, BOOT0 GPIO5, so the two pins are swapped), and with `firmware: update: true` it writes a different firmware into the STM32. ESPHome's page says there is no way back to the stock STM32 firmware at the time of writing. On this dimmer that would destroy the mains-side controller. Only the Dimmer 2 is named on that page; this device is not.

ESPHome works with a plain ESP-IDF UART and a template float output (level = brightness x 1000, `min_power` per bulb). Keep BOOT0 low, reset the STM32 first (NRST low for about 30 ms, then high) and wait about 500 ms before the first command.

## Flash it

1. **Install the requirements** (once):

   ```
   pip install -r requirements.txt
   ```

2. **Fetch** the official package:

   ```
   python ota.py fetch DimmerG4US --insecure
   ```

3. **Build:** put your app into it; the ZIP goes to `out/`:

   ```
   python ota.py build DimmerG4US app.ota.bin --esphome-factory app.factory.bin --esphome-yaml app.yaml
   ```

4. **Check the device** first. Nothing is sent:

   ```
   python ota.py send DimmerG4US out/DimmerG4US-app-<date>.zip --ip <device IP> --dry-run
   ```

5. **Flash it** and watch the log:

   ```
   python ota.py send DimmerG4US out/DimmerG4US-app-<date>.zip --ip <device IP> --watch 120
   ```

`app.ota.bin` and `app.factory.bin` are the two files ESPHome compiles. `--dry-run` only checks the device and, for this
package, reads the update target slot. Command reference: [Commands](../commands.md).

## What to expect

In the `--watch` log look for these lines, in this order:

| # | Log line | Meaning |
| --- | --- | --- |
| 1 | `Update target slot: 0 ...` | The slot check of `send`. Anything else: run `python ota.py restore DimmerG4US` first |
| 2 | `Boot: cur ... min ... update? 1` | The installer will write ESPHome's bootloader. `update? 0` means it will not: build again with a higher `--boot-min-version` ([why](../bootloader-and-slots.md#is-the-new-bootloader-really-written-min_version)) |
| 3 | `ota_progress` up to 95 %, then `ota_success` | The device restarts into ESPHome |

## Notes for this device

- **Made from the official 2.0.3 package.** Same partition table as the Dimmer Gen4.

  <details>
  <summary>Details</summary>

  Made from the official 2.0.3 package (the update API lists it as stable, 2026-12-02). Its partition table is identical to the one of [Dimmer Gen4](DimmerG4.md) (checked against its 2.2.0 package), so this page uses the same stock CSV layout. A real unit (stock 1.8.99, slot 0) reports the same table, listed from memory in the report, not diffed byte for byte yet. Played through on a dev board with the DevKit image on 2026-12-02 (see [Dev board runs](../devkit-runs.md)): `restore`, then `send` of an ESPHome SoftAP package; ESPHome started from `app_0` with this table and opened its access point.

  </details>

- **Not run through the installer on a real unit yet.** Please report the log lines.

  <details>
  <summary>Details</summary>

  The reporter flashed his own ESPHome build over UART (after a full-flash backup), so `send`, the bootloader swap and the slot check are untested there. Please post the Shelly OS loader version line from the stock boot log and the `--watch` lines `Update target slot`, `Boot: cur ... update?` and `Will write to slot`.

  </details>

- **Dimming runs on an STM32, not on the ESP.**

  <details>
  <summary>Details</summary>

  The ESP talks to a separate STM32 over a UART (protocol `STES`, see [Pins](#pins)). It sends the output level and gets status, errors, metering and the calibration back. The ESP code has no zero-cross input of its own; `no_sync`, `no_load` and undervoltage arrive as flags from the STM32. The STM32 firmware (`lpsu.bin`, 62 KB, inside the package's file system) is written by the stock ESP app through the STM32's ROM bootloader when it differs; ESPHome does not touch it, so the unit keeps its stock STM32 firmware (version 60.17 on the reporter's unit). In the package the STM32 firmware is byte-identical on the [Gen3 dimmer](DimmerG3.md) and the [Dimmer Gen4](DimmerG4.md) (all cached versions); the US build is a different binary with the same constants, the same comparator and UART setup and the same structure (read from the firmware, not measured). The 110/120 V, 60 Hz front end of the board cannot be seen from the firmware. ESPHome has no component for `STES`; the reporter's own config uses a plain UART and a template output (see [#166](https://github.com/oxynatOr/free-shelly-ota/issues/166)).

  </details>

- **Do not send unknown `STES` commands** to a mains-connected unit: the firmware has calibration and configuration flows, and some commands may write to the STM32.

- **Why `1.0.9`.** The profile sets `boot_min_version: "1.0.9"`: devices of this family run Shelly's loader 1.0.3, which would otherwise skip ESPHome's bootloader (`update? 0`).

## Way back

From ESPHome, [UART](../recovery-uart.md) and your flash backup are the way back.

> [!NOTE]
> `restore` is a reset, not a way back: while Shelly's firmware still runs, `python ota.py restore DimmerG4US` sends the official
> firmware again. Once ESPHome's bootloader runs, it gets no answer.

---

> [!WARNING]
> - **Wipes Wi-Fi and settings.** ESPHome opens its own access point or joins the Wi-Fi from your config; if nothing comes up, power-cycle the device ([help](../troubleshooting.md#esphome-does-not-start-after-the-update)).
> - **No sure way back over the network** once ESPHome's bootloader runs: `restore` gets no answer, only UART always brings Shelly OS back ([Recovery over UART](../recovery-uart.md)). Take a flash backup first if you can.
> - **The config is yours.** The tool checks the package, not your ESPHome config: pins, relay and limits are your responsibility, and a wrong `ota:`, `api:` or Wi-Fi setting can leave the device unreachable (then only UART helps). Test the config on a dev board first.
> - **Flashed it? Tell us,** also when it worked: [open a device report](https://github.com/oxynatOr/free-shelly-ota/issues/new?template=device-report.yml).

[Bootloader and slots](../bootloader-and-slots.md) · [Troubleshooting](../troubleshooting.md) · [Recovery over UART](../recovery-uart.md)
