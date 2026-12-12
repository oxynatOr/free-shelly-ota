# Shelly Duo Bulb Gen3

[← README](../../README.md) · [All devices](README.md) · [Commands](../commands.md)

![State: partly checked](https://img.shields.io/badge/state-partly%20checked-yellow.svg?style=flat-square)
![State of the 2.2.0 layout: DevKit-tested](https://img.shields.io/badge/state-devkit%20tested-blueviolet.svg?style=flat-square)
![Generation: 3](https://img.shields.io/badge/gen-3-lightgrey.svg?style=flat-square)
![Chip: ESP32-C3](https://img.shields.io/badge/chip-ESP32--C3-blue.svg?style=flat-square)
![Pins: not confirmed](https://img.shields.io/badge/pins-not%20confirmed-yellow.svg?style=flat-square)

[🧰 Before you start](#before-you-start) · [⚙️ Config](#esphome-config) · [📍 Pins](#pins) · [⚡ Flash it](#flash-it) · [👀 What to expect](#what-to-expect) · [↩️ Way back](#way-back)

The owner reports the same main board as the Multicolor Bulb with a different lamp module. The Duo's stock firmware has no I2C code: it drives the LEDs with PWM (LEDC), so the LED driver config of the [Multicolor Bulb](RGBCCTBulbG3.md) does not apply. The pins (below) come from the analysis of a flash dump of the stock firmware, not from a test on the lit lamp.

## At a glance

| Fact | Value |
| --- | --- |
| **State** | 🟡 partly checked ([what ran](#what-ran-on-real-hardware)) |
| **Profile** | `DuoBulbG3` (both flash layouts, see [2.2.0 layout](#220-layout)) |
| **Package** | 2.0.1; for the [second layout](#220-layout): 2.2.0 |
| **Partition table** | `0x10000`, app slot `0x280000` before Shelly 2.2.0, `0x300000` from 2.2.0 (and in 2.2.0-beta2) |

## What ran on real hardware

| What | Result |
| --- | --- |
| OTA with the package from this tool | ✅ the bulb runs ESPHome (owner report) |
| An ESPHome config flashed over UART before that (`cwww` light) | ✅ runs, with the pins under [Pins](#pins) |
| The 2.2.0 layout | 🔬 dev board only ([2.2.0 layout](#220-layout)) |

Not checked yet: the GPIOs with the LEDs, so they stay **not confirmed on the hardware**. The log of the OTA run is not recorded here.

## Before you start

Check first:

- [ ] the device runs Shelly's own firmware, not ESPHome yet
- [ ] you know its IP address (`--ip`), or this PC is on the device's own access point (default `192.168.33.1`)
- [ ] the device can reach this PC: same network, port 8000 (`--port`) not blocked
- [ ] your ESPHome config uses the partition table below and is compiled

Also:

- [ ] A UART adapter is at hand as your way back; the bulb has a non-isolated mains supply, see the warning below ([Recovery over UART](../recovery-uart.md)).

### Quick path

Only after the checks above and the safety box at the end. The long version is under [Flash it](#flash-it).

```
python ota.py fetch DuoBulbG3 --insecure
python ota.py build DuoBulbG3 app.ota.bin --esphome-factory app.factory.bin --esphome-yaml app.yaml
python ota.py send DuoBulbG3 out/DuoBulbG3-app-<date>.zip --ip <device IP>
```

## ESPHome config

> [!IMPORTANT]
> `build` refuses a config without Shelly's partition table. Copy `partitions/DuoBulbG3-stock.csv` from this repository next to your
> YAML and keep `CONFIG_PARTITION_TABLE_OFFSET: "0x10000"`.
>
> **On Shelly 2.2.0 or later, or on 2.2.0-beta2,** copy `partitions/DuoBulbG3-stock-2.2.0.csv` instead and use that name under `partitions:` ([2.2.0 layout](#220-layout)).

```yaml
esp32:
  variant: ESP32C3
  board: esp32-c3-devkitm-1
  flash_size: 8MB
  partitions: DuoBulbG3-stock.csv        # copy from partitions/ in this repository; Shelly 2.2.0+: DuoBulbG3-stock-2.2.0.csv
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

| Function | Pin |
| --- | --- |
| Warm white (LEDC PWM) | GPIO4 (module pad `MTMS`) |
| Cold white (LEDC PWM) | GPIO5 (module pad `MTDI`) |
| BOOT (download mode, low-active) | GPIO9 |

Source: the stock firmware dump. Like the Gen1 bulbs, the Duo drives its two white channels directly with PWM (two LEDC channels, warm on GPIO4, cold on GPIO5). The
owner's ESPHome config (flashed over UART, `cwww` light, `constant_brightness: true`) uses the same pins and runs, but the pins were not confirmed on the
hardware. No energy meter chip is known.

> [!WARNING]
> The bulb has a **non-isolated mains supply**. Never connect a serial adapter while it is in the socket; take it out and power it from the adapter's 3.3 V.

## Flash it

1. **Install the requirements** (once):

   ```
   pip install -r requirements.txt
   ```

2. **Fetch** the official package:

   ```
   python ota.py fetch DuoBulbG3 --insecure
   ```

3. **Build:** put your app into it; the ZIP goes to `out/`:

   ```
   python ota.py build DuoBulbG3 app.ota.bin --esphome-factory app.factory.bin --esphome-yaml app.yaml
   ```

4. **Check the device** first. Nothing is sent:

   ```
   python ota.py send DuoBulbG3 out/DuoBulbG3-app-<date>.zip --ip <device IP> --dry-run
   ```

5. **Flash it** (the log goes to a file with `--log-file`):

   ```
   python ota.py send DuoBulbG3 out/DuoBulbG3-app-<date>.zip --ip <device IP> --log-file
   ```

`app.ota.bin` and `app.factory.bin` are the two files ESPHome compiles. `--dry-run` only checks the device and, for this
package, reads the update target slot. Command reference: [Commands](../commands.md).

## What to expect

`send` shows these lines at the default log level, in this order:

| # | Log line | Meaning |
| --- | --- | --- |
| 1 | `Update target slot: 0 ...` | The slot check of `send`. Anything else: run `python ota.py restore DuoBulbG3` first |
| 2 | `Device: The bootloader will be replaced ...` (raw log: `Boot: cur ... min ... update? 1`) | The installer will write ESPHome's bootloader. `WARNING: ESPHome's bootloader was NOT written` (`update? 0`) means it will not: build again with a higher `--boot-min-version` ([why](../bootloader-and-slots.md#is-the-new-bootloader-really-written-min_version)) |
| 3 | The progress (`Update: ... %`, one line that updates in place) up to 100 %, then `Done: update installed, the device confirmed it` | The device restarts into ESPHome |

## Notes for this device

The OTA chain is the same as on the Multicolor Bulb, and the owner has run it with this tool. The profile sets `boot_min_version: 1.0.9` because the Multicolor Bulb
(same main board) runs loader 1.0.3 after a return to stock, which the default 1.0.3 would skip. Please report the file written by `--log-file`, especially the line `Boot: cur ... min ... update?`.

## 2.2.0 layout

> [!CAUTION]
> **Match the package to the firmware.** `send` refuses a package of this layout on firmware before 2.2.0-beta2 (`layouts:`, `--force` overrides; on a dev board such a forced package installed
> nothing). A package of the first layout on 2.2.0 only gets a warning (on a dev board with `PlugSG3` it ran).

> [!NOTE]
> **DevKit-tested (2026-11-25/26), not on the real device:** `restore` and `send` of an ESPHome SoftAP package with this layout
> ran on an ESP32-C3 dev board and ESPHome started with this table ([Dev board runs](../devkit-runs.md)).

Shelly's stable `2.2.0` for this device has a **different flash layout**. The `DuoBulbG3` profile lists it under `layouts:`; `build` uses it when your partition table matches it. Each cell reads **start / size**.

| Shelly firmware | `app_0` | `app_1` | `fs_0` / `fs_1` |
| --- | --- | --- | --- |
| before 2.2.0 | `0x20000` / `0x280000` | `0x3a0000` / `0x280000` | `0x2a0000` / `0x620000`, `0x100000` each |
| 2.2.0 and later | `0x20000` / `0x300000` | `0x400000` / `0x300000` | `0x320000` / `0x700000`, `0xe0000` each |

- **Moves:**
  - the app slots grow from `0x280000` to `0x300000`, the file systems shrink from `0x100000` to `0xe0000`
  - slot 1 and the file systems move with them
- **Stays:**
  - the partition table at `0x10000`
  - `otadata` and `nvs`
  - `scratch` (`0x7e0000`)
  - `shelly` (`0x7f0000`)

To use the 2.2.0 layout:

1. **Fetch** the package: `python ota.py fetch DuoBulbG3 --insecure`
   - a device on older firmware: `python ota.py restore DuoBulbG3` first, then `send DuoBulbG3`
2. **Build against its table:** copy `partitions/DuoBulbG3-stock-2.2.0.csv`, use it as `esp32: partitions:` in the ESPHome config and keep `CONFIG_PARTITION_TABLE_OFFSET: "0x10000"`.
3. **Then** `python ota.py build DuoBulbG3 app.ota.bin --esphome-factory app.factory.bin --esphome-yaml app.yaml`, and `send DuoBulbG3`.

## Way back

From ESPHome, [UART](../recovery-uart.md) and your flash backup are the way back.

> [!NOTE]
> `restore` is a reset, not a way back: while Shelly's firmware still runs, `python ota.py restore DuoBulbG3` sends the official
> firmware again. Once ESPHome's bootloader runs, it gets no answer.

---

> [!WARNING]
> - **Wipes Wi-Fi and settings.** ESPHome opens its own access point or joins the Wi-Fi from your config; if nothing comes up, power-cycle the device ([help](../troubleshooting.md#esphome-does-not-start-after-the-update)).
> - **No sure way back over the network** once ESPHome's bootloader runs: `restore` gets no answer, only UART always brings Shelly OS back ([Recovery over UART](../recovery-uart.md)). Take a flash backup first if you can.
> - **The config is yours.** The tool checks the package, not your ESPHome config: pins, relay and limits are your responsibility, and a wrong `ota:`, `api:` or Wi-Fi setting can leave the device unreachable (then only UART helps). Test the config on a dev board first.
> - **Flashed it? Tell us,** also when it worked: [open a device report](https://github.com/oxynatOr/free-shelly-ota/issues/new?template=device-report.yml).

[Bootloader and slots](../bootloader-and-slots.md) · [Troubleshooting](../troubleshooting.md) · [Recovery over UART](../recovery-uart.md)
