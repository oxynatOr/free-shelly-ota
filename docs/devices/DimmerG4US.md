# Shelly Dimmer Gen4 US

[← README](../../README.md) · [All devices](README.md) · [Commands](../commands.md)

![State: DevKit-tested](https://img.shields.io/badge/state-devkit%20tested-blueviolet.svg?style=flat-square)
![Generation: 4](https://img.shields.io/badge/gen-4-lightgrey.svg?style=flat-square)
![Chip: ESP32-C6](https://img.shields.io/badge/chip-ESP32--C6-blue.svg?style=flat-square)

[🧰 Before you start](#before-you-start) · [⚙️ Config](#esphome-config) · [⚡ Flash it](#flash-it) · [👀 What to expect](#what-to-expect) · [↩️ Way back](#way-back)

Gen4 / ESP32-C6, the US dimmer with Matter (`S4DM-0A102US`). Thanks to [davidcoulson](https://github.com/davidcoulson) for the request and the offer to test on a real unit ([#166](https://github.com/oxynatOr/free-shelly-ota/issues/166)). The Zigbee build (`DimmerG4USZB`) has no profile yet.

| Fact | Value |
| --- | --- |
| Profile | `DimmerG4US` |
| Flash | 8 MB |
| Official package | 2.0.3 |
| Partition table | `0x10000` |
| App slot size | `0x300000` |

## Before you start

Check first:

- [ ] the device runs Shelly's own firmware, not ESPHome yet
- [ ] you know its IP address (`--ip`), or this PC is on the device's own access point (default `192.168.33.1`)
- [ ] the device can reach this PC: same network, port 8000 (`--port`) not blocked
- [ ] your ESPHome config uses the partition table below and is compiled
- [ ] a UART adapter is at hand as your way back ([Recovery over UART](../recovery-uart.md))

## ESPHome config

> [!IMPORTANT]
> `build` refuses a config without Shelly's partition table. Copy `partitions/DimmerG4US-stock.csv` from this repository next to your
> YAML and keep `CONFIG_PARTITION_TABLE_OFFSET: "0x10000"`.

```yaml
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

The C6 needs the 80 MHz flash header, otherwise `build` refuses to replace the bootloader. If it complains, add under `esphome:`:

```yaml
esphome:
  platformio_options:
    board_build.flash_mode: dio
    board_build.f_flash: 80000000L
    board_build.flash_size: 8MB
```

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

Made from the official 2.0.3 package (the update API lists it as stable, 2026-12-02). Its partition table is identical to the one of [Dimmer Gen4](DimmerG4.md) (checked against its 2.2.0 package), so this page uses the same stock CSV layout. Played through on a dev board with the DevKit image on 2026-12-02 (see [Dev board runs](../devkit-runs.md)): `restore`, then `send` of an ESPHome SoftAP package; ESPHome started from `app_0` with this table and opened its access point. **Dimming runs on an STM32, not on the ESP.** Read from the 2.0.3 package and the log of a board without the hardware, not confirmed on a unit: the ESP app talks to a separate STM32 (Cortex-M0+, probably a G0) over a UART (protocol `STES`): it sends brightness levels and gets status, errors, power readings and the calibration back. The STM32 firmware (`lpsu.bin`, 62 KB, inside the package's file system) is written by the ESP app through the STM32 bootloader (boot and reset pins) when it differs. The ESP code has no zero-cross input of its own; `no_sync`, `no_load` and undervoltage arrive as flags from the STM32. The STM32 firmware is byte-identical on the [Gen3 dimmer](DimmerG3.md) and the [Dimmer Gen4](DimmerG4.md) (all cached versions); the US build is a different binary, but with the same constants, the same comparator and UART setup and the same structure (compiler differences, one error-loop check removed). The 110/120 V, 60 Hz front end on the board cannot be seen from the firmware. The package holds no pin table: the pins come from the device's own configuration, and the app logs them at start (`STM pin configuration: Uart, rx, tx, boot, reset`). Until that line is read from a real unit, put no pins into an ESPHome config, and do not drive the STM32's boot and reset pins. ESPHome has no STES component, so a flashed ESPHome image cannot dim; the STM32 keeps its last firmware. Not run on the real device yet: please post the partition table at `0x10000` of your unit, and the `--watch` log lines `Update target slot`, `Boot: cur ... update?` and `Will write to slot`.

The profile sets `boot_min_version: "1.0.9"`: devices of this family run Shelly's loader 1.0.3, which would otherwise skip ESPHome's bootloader (`update? 0`).

## Way back

`python ota.py restore DimmerG4US` sends the official firmware back while Shelly firmware still runs.

---

> [!WARNING]
> - **Wipes Wi-Fi and settings.** ESPHome opens its own access point or joins the Wi-Fi from your config; if nothing comes up, power-cycle the device ([help](../troubleshooting.md#esphome-does-not-start-after-the-update)).
> - **No way back over the network** once ESPHome's bootloader runs: `restore` gets no answer, only UART brings Shelly OS back ([Recovery over UART](../recovery-uart.md)). Take a flash backup first if you can.
> - **The config is yours.** The tool checks the package, not your ESPHome config: pins, relay and limits are your responsibility, and a wrong `ota:`, `api:` or Wi-Fi setting can leave the device unreachable (then only UART helps). Test the config on a dev board first.
> - **Flashed it? Tell us,** also when it worked: [open a device report](https://github.com/oxynatOr/free-shelly-ota/issues/new?template=device-report.yml).

[Bootloader and slots](../bootloader-and-slots.md) · [Troubleshooting](../troubleshooting.md) · [Recovery over UART](../recovery-uart.md)
