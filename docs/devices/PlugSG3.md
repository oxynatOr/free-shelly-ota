# Shelly Plug S Gen3

[← README](../../README.md) · [All devices](README.md) · [Commands](../commands.md)

![State: partly checked](https://img.shields.io/badge/state-partly%20checked-yellow.svg?style=flat-square)
![State of the 2.2.0 layout: partly checked](https://img.shields.io/badge/state-partly%20checked-yellow.svg?style=flat-square)
![Generation: 3](https://img.shields.io/badge/gen-3-lightgrey.svg?style=flat-square)
![Chip: ESP32-C3](https://img.shields.io/badge/chip-ESP32--C3-blue.svg?style=flat-square)

[🧰 Before you start](#before-you-start) · [⚙️ Config](#esphome-config) · [📍 Pins](#pins) · [⚡ Flash it](#flash-it) · [👀 What to expect](#what-to-expect) · [↩️ Way back](#way-back)

> **Shelly's stable 2.2.0 has another layout** (app slots of `0x300000` instead of `0x2a0000`). The `PlugSG3` profile knows both layouts; see [2.2.0 layout](#220-layout). `build` picks the layout that matches your partition table.

| Fact | Value |
| --- | --- |
| Profile | `PlugSG3` (both flash layouts, see [2.2.0 layout](#220-layout)) |
| Flash | 8 MB |
| Official package | 2.2.0 (stable, seen 2026-11-11), with the 2.2.0 layout. The first layout needs a package before 2.2.0: 2.1.1 is the step the update API offered from 1.7.3 on 2026-11-11 (`fetch PlugSG3 --from-version 1.7.3`); 2.1.0 (stable from 2026-10-14) has the same bootloader, partition table and filesystem as 2.0.1, and the hardware runs were made with 2.0.1 |
| Partition table | `0x10000` |
| App slot size | `0x2a0000` before Shelly 2.2.0, `0x300000` from 2.2.0 (and in 2.2.0-beta2) |
| ESPHome device page | [Shelly Plug S Gen3](https://devices.esphome.io/devices/shelly-plug-s-gen3/) |

> [!NOTE]
> **Partly checked:** `send` with `--esphome-factory` ran on a real device and ESPHome runs; the package route was confirmed with a
> minimal config (Wi-Fi, API and OTA only). A later ESPHome OTA is not on record yet, so the chain is not complete. The owner also runs the full ESPHome device-database config (relay,
> metering, LED) on these plugs.

## Before you start

Check first:

- [ ] the device runs Shelly's own firmware, not ESPHome yet
- [ ] you know its IP address (`--ip`), or this PC is on the device's own access point (default `192.168.33.1`)
- [ ] the device can reach this PC: same network, port 8000 (`--port`) not blocked
- [ ] your ESPHome config uses the partition table below and is compiled
- [ ] a UART adapter is at hand as your way back ([Recovery over UART](../recovery-uart.md))

## ESPHome config

> [!IMPORTANT]
> `build` refuses a config without Shelly's partition table. Copy `partitions/PlugSG3-stock.csv` from this repository next to your
> YAML and keep `CONFIG_PARTITION_TABLE_OFFSET: "0x10000"`.
>
> **On Shelly 2.2.0 or later, or on 2.2.0-beta2,** copy `partitions/PlugSG3-stock-2.2.0.csv` instead and use that name under `partitions:` ([2.2.0 layout](#220-layout)).

```yaml
esp32:
  variant: ESP32C3
  board: esp32-c3-devkitm-1
  flash_size: 8MB
  partitions: PlugSG3-stock.csv        # copy from partitions/ in this repository; Shelly 2.2.0+: PlugSG3-stock-2.2.0.csv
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

> [!TIP]
> Start from the config on the [ESPHome device page](https://devices.esphome.io/devices/shelly-plug-s-gen3/) (relay, BL0942 metering,
> temperature, LED, button) and replace its `esp32:` block with the one above.

## Pins

<!-- pinout:start, generated from pinouts/PlugSG3.yaml, edit there -->

| Function | Pin | Status |
| --- | --- | --- |
| Relay | GPIO4 | ![confirmed](../assets/badges/pin-confirmed.svg) |
| Button (pull-up, inverted) | GPIO18 | ![confirmed](../assets/badges/pin-confirmed.svg) |
| BL0942 power meter (UART, 9600 baud) | ESP **RX GPIO6**, ESP **TX GPIO7**. UART1 | ![confirmed](../assets/badges/pin-confirmed.svg) |
| Internal temperature (NTC) | GPIO3 | ![confirmed](../assets/badges/pin-confirmed.svg) |
| LED: addressable (WS2812, 4 pixels) | GPIO5 | ![confirmed](../assets/badges/pin-confirmed.svg) |

<!-- pinout:end -->

Source: the owner's config on the ESPHome device page, which the owner runs on real plugs. The firmware agrees: it sets up UART1 with
RX 6 / TX 7, a button on GPIO18 and an RMT LED on GPIO5 with 4 pixels.

> [!NOTE]
> The device database labels GPIO6 "BL0942 TX" and GPIO7 "BL0942 RX". That is the BL0942's point of view: in ESPHome, `rx_pin` is
> GPIO6 and `tx_pin` is GPIO7.

## Flash it

1. **Install the requirements** (once):

   ```
   pip install -r requirements.txt
   ```

2. **Fetch** the official package:

   ```
   python ota.py fetch PlugSG3 --insecure
   ```

3. **Build:** put your app into it; the ZIP goes to `out/`:

   ```
   python ota.py build PlugSG3 app.ota.bin --esphome-factory app.factory.bin --esphome-yaml app.yaml
   ```

4. **Check the device** first. Nothing is sent:

   ```
   python ota.py send PlugSG3 out/PlugSG3-app-<date>.zip --ip <device IP> --dry-run
   ```

5. **Flash it** (the log goes to a file with `--log-file`):

   ```
   python ota.py send PlugSG3 out/PlugSG3-app-<date>.zip --ip <device IP> --log-file
   ```

`app.ota.bin` and `app.factory.bin` are the two files ESPHome compiles. `--dry-run` only checks the device and, for this package, reads
the update target slot. Command reference: [Commands](../commands.md).

## What to expect

`send` shows these lines at the default log level, in this order:

| # | Log line | Meaning |
| --- | --- | --- |
| 1 | `Update target slot: 0 ...` | The slot check of `send`. Anything else: run `python ota.py restore PlugSG3` first |
| 2 | `Device: The bootloader will be replaced ...` (raw log: `Boot: cur ... min ... update? 1`) | The installer will write ESPHome's bootloader. `WARNING: ESPHome's bootloader was NOT written` (`update? 0`) means it will not: build again with a higher `--boot-min-version` ([why](../bootloader-and-slots.md#is-the-new-bootloader-really-written-min_version)) |
| 3 | The progress (`Update: ... %`, one line that updates in place) up to 100 %, then `Done: update installed, the device confirmed it` | The device restarts into ESPHome |

## Notes for this device

- The profile sets `boot_min_version: 1.0.9`. The official 2.0.1 package carries the same bootloader as the Plug M Gen3 package (the files are
  byte-identical), which reports Shelly OS loader 1.0.3 once installed. A plug that already runs it (restored from the package, or shipped with it)
  would skip the default 1.0.3, and later ESPHome OTAs would not take effect. The run on a real Plug S Gen3 used the default and the plug had loader 1.0.2;
  the change is not run on a Plug S Gen3 yet. Check the `--watch` log for `Boot: cur ... update? 1`.

## 2.2.0 layout

The reports below name `PlugSG3-v2`: that was the separate profile for this layout before it became part of `PlugSG3`.

Shelly's stable `2.2.0` for this plug has a **different flash layout**, the same one as the 2.2.0 betas of the other Gen3 devices ([Beta firmware with another flash layout](../bootloader-and-slots.md#beta-firmware-with-another-flash-layout)) and the stable 2.2.0 of the [2PM Gen3](S2PMG3.md#220-layout): the app slots are `0x300000` instead of `0x2a0000`, and the filesystems and the second slot move up with them. The `PlugSG3` profile lists it under `layouts:`; `build` uses it when your partition table matches it.

| Firmware | `app_0` | `app_1` | `fs_0` / `fs_1` |
| --- | --- | --- | --- |
| 2.0.1 to 2.1.x (`PlugSG3`) | `0x20000` / `0x2a0000` | `0x3a0000` / `0x2a0000` | `0x2c0000` / `0x640000`, `0xe0000` each |
| 2.2.0 (`PlugSG3`) | `0x20000` / `0x300000` | `0x400000` / `0x300000` | `0x320000` / `0x700000`, `0xe0000` each |

`otadata`, `nvs`, `scratch` (`0x7e0000`) and `shelly` (`0x7f0000`) stay where they are.

> [!NOTE]
> **Partly checked (2026-11-11, one plug, `S3PL-00112EU` with the Matter firmware, no UART, thanks to [andrewagner86](https://github.com/andrewagner86)):**
>
> - The plug came with Shelly 1.7.3. Shelly's own update (`Shelly.Update`, stable channel) took it to 2.1.1 (table of the `PlugSG3` profile) in one run. Right after that update, the plug listed 2.2.0 as the next stable step.
> - Later the same day the plug ran 2.1.1 again, this time restored from the official 2.1.1 ZIP after a test of the same custom app with the `PlugSG3` profile. On that run it listed no update at all (`Shelly.CheckForUpdate` answered `{}`, twice). So 2.2.0 went on with `python ota.py restore PlugSG3-v2` from 2.1.1: one run, the installer wrote to slot 1 (`Installing new PT1 (a00c9381)`, `Boot: cur 010003ff, new 010003ff, ... update? 0`), and the plug reported 2.2.0 with Matter still on.
> - `send PlugSG3-v2` with a plain package (no `--esphome-factory`, so `--force`), whose app was a custom ESP-IDF app and not ESPHome: the installer wrote to slot 0 and the device confirmed the update. That app then took the plug back to Shelly 2.2.0 from the official ZIP, which ran again from slot 0.
>
> **Not checked:** ESPHome with this profile, a package built with `--esphome-factory` (the bootloader swap), `inspect --device`, a later ESPHome OTA, and the table in flash (no dump).

> [!CAUTION]
> **Match the package to the firmware.** `send` refuses a package of the 2.2.0 layout on firmware before 2.2.0-beta2 (`layouts:`,
> `--force` overrides). A package of the first layout on 2.2.0 only gets a warning (on a dev board with `PlugSG3` it ran).

- Fetch the package: `python ota.py fetch PlugSG3 --insecure` (or `--cafile`, see [ca](../commands.md#ca)); 2.2.0 is the stable release and both layouts use the package called `PlugSG3`. The 2.1.1 step: `--from-version 1.7.3`.
- Build against its table: copy `partitions/PlugSG3-stock-2.2.0.csv`, use it as `esp32: partitions:` in the ESPHome config and keep `CONFIG_PARTITION_TABLE_OFFSET: "0x10000"`.
- Then `python ota.py build PlugSG3 app.ota.bin --esphome-factory app.factory.bin --esphome-yaml app.yaml`, and `send PlugSG3`.

## Way back

`python ota.py restore PlugSG3` sends the official firmware back while Shelly firmware still runs. For a plug on the 2.2.0 layout the same command applies; it also takes a plug on 2.1.1 to 2.2.0 (see [2.2.0 layout](#220-layout)).

---

> [!WARNING]
> - **Wipes Wi-Fi and settings.** ESPHome opens its own access point or joins the Wi-Fi from your config; if nothing comes up, power-cycle the device ([help](../troubleshooting.md#esphome-does-not-start-after-the-update)).
> - **No way back over the network** once ESPHome's bootloader runs: `restore` gets no answer, only UART brings Shelly OS back ([Recovery over UART](../recovery-uart.md)). Take a flash backup first if you can.
> - **The config is yours.** The tool checks the package, not your ESPHome config: pins, relay and limits are your responsibility, and a wrong `ota:`, `api:` or Wi-Fi setting can leave the device unreachable (then only UART helps). Test the config on a dev board first.
> - **Flashed it? Tell us,** also when it worked: [open a device report](https://github.com/oxynatOr/free-shelly-ota/issues/new?template=device-report.yml).

[Bootloader and slots](../bootloader-and-slots.md) · [Troubleshooting](../troubleshooting.md) · [Recovery over UART](../recovery-uart.md)
