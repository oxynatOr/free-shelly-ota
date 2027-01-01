# Shelly 1PM Gen3

[← README](../../README.md) · [All devices](README.md) · [Commands](../commands.md)

![State: confirmed](https://img.shields.io/badge/state-confirmed-brightgreen.svg?style=flat-square)
![State of the 2.2.0 layout: DevKit-tested](https://img.shields.io/badge/state-devkit%20tested-blueviolet.svg?style=flat-square)
![Generation: 3](https://img.shields.io/badge/gen-3-lightgrey.svg?style=flat-square)
![Chip: ESP32-C3](https://img.shields.io/badge/chip-ESP32--C3-blue.svg?style=flat-square)

[🧰 Before you start](#before-you-start) · [⚙️ Config](#esphome-config) · [⚡ Flash it](#flash-it) · [👀 What to expect](#what-to-expect) · [↩️ Way back](#way-back)

## At a glance

| Fact | Value |
| --- | --- |
| **State** | ✅ confirmed ([what ran](#what-ran-on-real-hardware)) |
| **Profile** | `S1PMG3` (both flash layouts, see [2.2.0 layout](#220-layout)) |
| **Package** | 2.1.0; for the [second layout](#220-layout): 2.2.0 |
| **Partition table** | `0xf000`, app slot `0x2c0000` before Shelly 2.2.0, `0x300000` from 2.2.0 (and in 2.2.0-beta2) |
| **ESPHome device page** | [Shelly 1PM Gen3](https://devices.esphome.io/devices/shelly-1pm-gen3/) |

## What ran on real hardware

| What | Result |
| --- | --- |
| One unit (`S3SW-001P16EU`) from Shelly 2.0.1 to ESPHome 2026.9.0, no UART, with the reporter's own tooling, not `ota.py` | ✅ stable across reboots, relay stayed off, a later ESPHome OTA worked ([WulffTech](https://github.com/WulffTech)) |
| One unit (`S3SW-001P16EU`) from stock 2.1.1 with `ota.py` 0.8.0 and `--esphome-factory` to ESPHome 2026.12.3 | ✅ restarted into ESPHome without a power cycle ([Deckard99](https://github.com/Deckard99), [#255](https://github.com/oxynatOr/free-shelly-ota/issues/255)) |
| A later ESPHome OTA | ✅ took effect ([#255](https://github.com/oxynatOr/free-shelly-ota/issues/255)) |
| Relay under load, power metering (BL0942) | ✅ work; the meter was calibrated against two other meters ([notes](#notes-for-this-device)) |
| Temperature sensor (NTC, GPIO3) | ✅ works; not compared with a thermometer ([notes](#notes-for-this-device)) |
| The 2.2.0 layout | 🔬 dev board only ([2.2.0 layout](#220-layout)) |

Not checked yet: the switch input, the button, the LED, a shutdown on overload or overtemperature, and the way back over UART.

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
python ota.py fetch S1PMG3
python ota.py build S1PMG3 app.ota.bin --esphome-factory app.factory.bin --esphome-yaml app.yaml
python ota.py send S1PMG3 out/S1PMG3-app-<date>.zip --ip <device IP>
```

## ESPHome config

> [!IMPORTANT]
> `build` refuses a config without Shelly's partition table. Copy `partitions/S1PMG3-stock.csv` from this repository next to your
> YAML and keep `CONFIG_PARTITION_TABLE_OFFSET: "0xf000"`.
>
> **On Shelly 2.2.0 or later, or on 2.2.0-beta2,** copy `partitions/S1PMG3-stock-2.2.0.csv` instead and use that name under `partitions:` ([2.2.0 layout](#220-layout)).

```yaml
esp32:
  variant: ESP32C3
  board: esp32-c3-devkitm-1
  flash_size: 8MB
  partitions: S1PMG3-stock.csv        # copy from partitions/ in this repository; Shelly 2.2.0+: S1PMG3-stock-2.2.0.csv
  framework:
    type: esp-idf
    sdkconfig_options:
      CONFIG_PARTITION_TABLE_OFFSET: "0xf000"
    advanced:
      enable_ota_rollback: false

ota:
  - platform: esphome
    allow_partition_access: true
```

> [!TIP]
> The [ESPHome device page](https://devices.esphome.io/devices/shelly-1pm-gen3/) has a config to start from. Replace its `esp32:` block with the one above, or `build` refuses it.

## Flash it

1. **Install the requirements** (once):

   ```
   pip install -r requirements.txt
   ```

2. **Fetch** the official package:

   ```
   python ota.py fetch S1PMG3
   ```

3. **Build:** put your app into it; the ZIP goes to `out/`:

   ```
   python ota.py build S1PMG3 app.ota.bin --esphome-factory app.factory.bin --esphome-yaml app.yaml
   ```

4. **Check the device** first. Nothing is sent:

   ```
   python ota.py send S1PMG3 out/S1PMG3-app-<date>.zip --ip <device IP> --dry-run
   ```

5. **Flash it** and watch the log:

   ```
   python ota.py send S1PMG3 out/S1PMG3-app-<date>.zip --ip <device IP> --watch 120
   ```

`app.ota.bin` and `app.factory.bin` are the two files ESPHome compiles. `--dry-run` only checks the device and, for this
package, reads the update target slot. Command reference: [Commands](../commands.md).

## What to expect

In the `--watch` log look for these lines, in this order:

| # | Log line | Meaning |
| --- | --- | --- |
| 1 | `Update target slot: 0 ...` | The slot check of `send`. Anything else: run `python ota.py restore S1PMG3` first |
| 2 | `Boot: cur ... min ... update? 1` | The installer will write ESPHome's bootloader. `update? 0` means it will not: build again with a higher `--boot-min-version` ([why](../bootloader-and-slots.md#is-the-new-bootloader-really-written-min_version)) |
| 3 | `ota_progress` up to 95 %, then `ota_success` | The device restarts into ESPHome |

## Notes for this device

- **Calibrate the meter.** The values of the unit in [#255](https://github.com/oxynatOr/free-shelly-ota/issues/255), checked against a multimeter (TESMEN TM-510) and a FRITZ!DECT 200: `voltage_reference: 14288.8`, `power_reference: 575.45`, `energy_reference: 4939.3`; `current_reference` stayed at ESPHome's default. They belong to that one unit: use them as a starting point at most.
- **Temperature sensor:** GPIO3, 10 kOhm resistor, `DOWNSTREAM`, B 3950 ([#255](https://github.com/oxynatOr/free-shelly-ota/issues/255)). The [ESPHome device page](https://devices.esphome.io/devices/shelly-1pm-gen3/) has B 3350. Under load Shelly's firmware had shown up to 48.0 °C and ESPHome showed up to 40.0 °C, but not under the same conditions, so this says nothing about the calibration yet.
- **Protection is up to your config.** Shelly's shutdown on overload and overtemperature is gone with its firmware, and no report has tested a replacement in ESPHome.

The profile sets `boot_min_version: "1.0.9"`: devices of this family run Shelly's loader 1.0.3, which would otherwise skip ESPHome's bootloader (`update? 0`).

<details>
<summary>The first report in detail</summary>

First report (thanks to [WulffTech](https://github.com/WulffTech)): one unit (`S3SW-001P16EU`) went from Shelly 2.0.1 to ESPHome 2026.9.0 over OTA without UART, using their own tooling with the same package mechanism, not `ota.py`. It ran stable across reboots, the relay stayed off after them, and a later ESPHome OTA worked. Their image checks match `ota.py`'s (header checksum and appended SHA-256) and the install went through without warnings. The meter and the relay under load were not reported.

</details>

<details>
<summary>The second report in detail</summary>

- **Result** ([#255](https://github.com/oxynatOr/free-shelly-ota/issues/255), thanks to [Deckard99](https://github.com/Deckard99)): one unit (`S3SW-001P16EU`) from stock **2.1.1** over OTA with `ota.py` 0.8.0 and `--esphome-factory`, first layout (app slot `0x2c0000`, the only one 0.8.0 knows for this device). Shelly's firmware ran from slot 1, the installer wrote to slot 0, replaced the bootloader (21136 bytes) and confirmed the update. ESPHome 2026.12.3 started without a power cycle.
- **Works:** Wi-Fi, web server, relay, power metering, temperature sensor and a later ESPHome OTA.
- **Not recorded:** the raw device log (the command ran without `--log-file`), so the version of Shelly's loader on stock 2.1.1 is not known.
- **Not checked:** switch input, shutdown on overload or overtemperature, recovery over UART. Button and LED were not reported.

</details>

## 2.2.0 layout

> [!CAUTION]
> **Match the package to the firmware.** `send` refuses a package of this layout on firmware before 2.2.0-beta2 (`layouts:`, `--force` overrides; on a dev board such a forced package installed
> nothing). A package of the first layout on 2.2.0 only gets a warning (on a dev board with `PlugSG3` it ran).

> [!NOTE]
> **DevKit-tested (2026-11-25/26), not on the real device:** `restore` and `send` of an ESPHome SoftAP package with this layout
> ran on an ESP32-C3 dev board and ESPHome started with this table ([Dev board runs](../devkit-runs.md)).

Shelly's stable `2.2.0` for this device has a **different flash layout**. The `S1PMG3` profile lists it under `layouts:`; `build` uses it when your partition table matches it. Each cell reads **start / size**.

| Shelly firmware | `app_0` | `app_1` | `fs_0` / `fs_1` |
| --- | --- | --- | --- |
| before 2.2.0 | `0x20000` / `0x2c0000` | `0x3a0000` / `0x2c0000` | `0x2e0000` / `0x660000`, `0xc0000` each |
| 2.2.0 and later | `0x20000` / `0x300000` | `0x400000` / `0x300000` | `0x320000` / `0x700000`, `0xe0000` each |

- **Moves:**
  - the app slots grow from `0x2c0000` to `0x300000`, the file systems grow from `0xc0000` to `0xe0000`
  - slot 1 and the file systems move with them
- **Stays:**
  - the partition table at `0xf000`
  - `otadata` and `nvs`
  - `scratch` (`0x7e0000`)
  - `shelly` (`0x7f0000`)

To use the 2.2.0 layout:

1. **Fetch** the package: `python ota.py fetch S1PMG3`
   - a device on older firmware: `python ota.py restore S1PMG3` first, then `send S1PMG3`
2. **Build against its table:** copy `partitions/S1PMG3-stock-2.2.0.csv`, use it as `esp32: partitions:` in the ESPHome config and keep `CONFIG_PARTITION_TABLE_OFFSET: "0xf000"`.
3. **Then** `python ota.py build S1PMG3 app.ota.bin --esphome-factory app.factory.bin --esphome-yaml app.yaml`, and `send S1PMG3`.

## Way back

From ESPHome, [UART](../recovery-uart.md) and your flash backup are the way back.

> [!TIP]
> A way back over the network was seen on an ESP32-C3 dev board (`S1PMG3`), not on a real device.
> [The steps](../slot-swap.md#the-way-back-over-the-network-seen-on-two-boards).

> [!NOTE]
> `restore` is a reset, not a way back: while Shelly's firmware still runs, `python ota.py restore S1PMG3` sends the official
> firmware again. Once ESPHome's bootloader runs, it gets no answer.

---

> [!WARNING]
> - **Wipes Wi-Fi and settings.** ESPHome opens its own access point or joins the Wi-Fi from your config; if nothing comes up, power-cycle the device ([help](../troubleshooting.md#esphome-does-not-start-after-the-update)).
> - **No sure way back over the network** once ESPHome's bootloader runs: `restore` gets no answer, only UART always brings Shelly OS back ([Recovery over UART](../recovery-uart.md)). Take a flash backup first if you can.
> - **The config is yours.** The tool checks the package, not your ESPHome config: pins, relay and limits are your responsibility, and a wrong `ota:`, `api:` or Wi-Fi setting can leave the device unreachable (then only UART helps). Test the config on a dev board first.
> - **Flashed it? Tell us,** also when it worked: [open a device report](https://github.com/oxynatOr/free-shelly-ota/issues/new?template=device-report.yml).

[Bootloader and slots](../bootloader-and-slots.md) · [Troubleshooting](../troubleshooting.md) · [Recovery over UART](../recovery-uart.md)
