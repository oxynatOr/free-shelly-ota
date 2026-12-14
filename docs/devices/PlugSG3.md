# Shelly Plug S Gen3

[← README](../../README.md) · [All devices](README.md) · [Commands](../commands.md)

![State: confirmed](https://img.shields.io/badge/state-confirmed-brightgreen.svg?style=flat-square)
![State of the 2.2.0 layout: confirmed](https://img.shields.io/badge/state-confirmed-brightgreen.svg?style=flat-square)
![Generation: 3](https://img.shields.io/badge/gen-3-lightgrey.svg?style=flat-square)
![Chip: ESP32-C3](https://img.shields.io/badge/chip-ESP32--C3-blue.svg?style=flat-square)

[🧰 Before you start](#before-you-start) · [⚙️ Config](#esphome-config) · [📍 Pins](#pins) · [⚡ Flash it](#flash-it) · [👀 What to expect](#what-to-expect) · [↩️ Way back](#way-back)

## At a glance

| Fact | Value |
| --- | --- |
| **State** | ✅ confirmed ([what ran](#what-ran-on-real-hardware)) |
| **Profile** | `PlugSG3` (both flash layouts, see [2.2.0 layout](#220-layout)) |
| **Package** | 2.2.0 (stable, seen 2026-11-11) |
| **Partition table** | `0x10000`, app slot `0x300000` from 2.2.0 (and in 2.2.0-beta2), `0x2a0000` before |
| **ESPHome device page** | [Shelly Plug S Gen3](https://devices.esphome.io/devices/shelly-plug-s-gen3/) |

> [!NOTE]
## What ran on real hardware

| What | Result |
| --- | --- |
| Minimal ESPHome config via `send --esphome-factory` | ✅ runs ([oxynatOr](https://github.com/oxynatOr)) |
| Full config of the ESPHome device page (relay, metering, LED) | ✅ runs on real plugs ([oxynatOr](https://github.com/oxynatOr)) |
| Layout before 2.2.0, `send --esphome-factory` from stock 1.7.3 (ESPHome 2026.6.5) | ✅ runs ([hegjon](https://github.com/hegjon), [devices.esphome.io#2084](https://github.com/esphome/devices.esphome.io/issues/2084)); the bootloader had to be exported again ([why](../troubleshooting.md#build-refuses-to-replace-the-bootloader)). Voltage about 11 % low with the default `voltage_reference` |
| 2.2.0 layout, `send --esphome-factory` from stock 2.2.0 | ✅ runs on two plugs ([pdvalck](https://github.com/pdvalck), 2026-12-13, [#197](https://github.com/oxynatOr/free-shelly-ota/issues/197)) |
| 2.2.0 layout, later ESPHome OTA | ✅ several, unencrypted, on both plugs (same report) |
| 2.2.0 layout, relay, metering, LED, Wi-Fi | ✅ work; relay only after a power cycle, voltage reads about 20 V low (same report) |
| 2.2.0 layout, plain package | 🟡 installed, slot 0 confirmed ([andrewagner86](https://github.com/andrewagner86), 2026-11-11) |

Not checked yet: a later ESPHome OTA on the layout before 2.2.0; on the 2.2.0 layout `inspect --device` and the table in flash (no
dump).

> [!NOTE]
> **Packages for the first layout**
>
> - **2.1.0 equals 2.0.1** in bootloader, partition table and filesystem (2.1.0 is stable from 2026-10-14). The hardware runs were made
>   with 2.0.1.
> - **2.1.1 is the step** the update API offered from 1.7.3 (`fetch PlugSG3 --from-version 1.7.3`, seen 2026-11-11).

<details>
<summary>Report behind the plain package row (2026-11-11, one plug, thanks to <a href="https://github.com/andrewagner86">andrewagner86</a>)</summary>

The plug is an `S3PL-00112EU` with the Matter firmware, without UART. The reports name `PlugSG3-v2`: that was the separate profile for the
2.2.0 layout before it became part of `PlugSG3`.

- The plug came with Shelly 1.7.3.
  - Shelly's own update (`Shelly.Update`, stable channel) took it to 2.1.1 in one run.
  - Right after that update it listed 2.2.0 as the next stable step.
- Later the same day it ran 2.1.1 again, restored from the official 2.1.1 ZIP after a test of the same custom app with the `PlugSG3` profile.
  - On that run it listed no update at all (`Shelly.CheckForUpdate` answered `{}`, twice).
  - 2.2.0 went on with `python ota.py restore PlugSG3-v2` from 2.1.1: one run, the installer wrote to slot 1 (`Installing new PT1 (a00c9381)`, `Boot: cur 010003ff, new 010003ff, ... update? 0`), and the plug reported 2.2.0 with Matter still on.
- `send PlugSG3-v2` with a plain package (no `--esphome-factory`, so `--force`), whose app was a custom ESP-IDF app and not ESPHome: the installer wrote to slot 0 and the device confirmed the update.
  - That app then took the plug back to Shelly 2.2.0 from the official ZIP, which ran again from slot 0.
- **Not checked in this run:**
  - ESPHome with this profile
  - a package built with `--esphome-factory` (the bootloader swap)
  - `inspect --device`
  - a later ESPHome OTA
  - the table in flash (no dump)

</details>

<details>
<summary>Report behind the other 2.2.0 rows (2026-12-13, two plugs, thanks to <a href="https://github.com/pdvalck">pdvalck</a>)</summary>

- Model `S3PL-00112EU`, shipped with Shelly 1.7.5, updated in the web interface to 2.1.1 and then to 2.2.0.
- `send` of a package built with `--esphome-factory` from stock 2.2.0 (`ota.py` 0.8.0, profile revision 5), with
  `partitions/PlugSG3-stock-2.2.0.csv`.
- The log: `Will write to slot 0`, `Boot: cur 010002ff, new 00000000, min 010009ff, update? 1`, then the eFuse lines
  ([eFuse](../background.md#efuse)) and a confirmed update.
- Both plugs still run after several later ESPHome OTAs.

</details>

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
python ota.py fetch PlugSG3 --insecure
python ota.py build PlugSG3 app.ota.bin --esphome-factory app.factory.bin --esphome-yaml app.yaml
python ota.py send PlugSG3 out/PlugSG3-app-<date>.zip --ip <device IP>
```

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
| BL0942 CF1 pin | GPIO10. Read from stock 2.2.0: input with pull-up, falling edge, used for zero-cross | ![not confirmed](../assets/badges/pin-not-confirmed.svg) |
| Internal temperature (NTC) | GPIO3 | ![confirmed](../assets/badges/pin-confirmed.svg) |
| LED: addressable (WS2812, 4 pixels) | GPIO5 | ![confirmed](../assets/badges/pin-confirmed.svg) |

<!-- pinout:end -->

> [!NOTE]
> The device database labels GPIO6 "BL0942 TX" and GPIO7 "BL0942 RX". That is the BL0942's point of view: in ESPHome, `rx_pin` is
> GPIO6 and `tx_pin` is GPIO7.

> **Source:** the owner's config on the ESPHome device page, which the owner runs on real plugs. The firmware agrees: it sets up UART1 with
> RX 6 / TX 7, a button on GPIO18 and an RMT LED on GPIO5 with 4 pixels.

> **CF1 (GPIO10):** read from the stock 2.2.0 app, not tried on a plug ([pdvalck](https://github.com/pdvalck) suspected the pin from
> the PCB). The stock writes `OT_FUNX = 2`, which the [BL0942 datasheet](https://evelta.com/content/datasheets/359-BL0942-SSOP10L.pdf)
> gives as the voltage zero-crossing on CF1. By the datasheet, `OT_FUNX = 1` would make it an overcurrent alarm instead; the pin does
> one of the two, and the ESPHome `bl0942` component sets neither.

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

- **Bootloader `min_version`.** The profile sets `boot_min_version: 1.0.9`, so that a plug that already runs loader 1.0.3 still takes later
  ESPHome OTAs.
- **Loader seen.** 1.0.2, also on a plug shipped with 1.7.5 and updated to 2.2.0 by Shelly ([#197](https://github.com/oxynatOr/free-shelly-ota/issues/197)). The 1.0.9 package replaced it.
- **Relay.** After the first flash it may only switch after a power cycle (about 5 seconds were enough).
- **Voltage and power read low** with ESPHome's default references (about 11 %, some 20 V at 230 V). Use the factory calibration of your
  plug (below) and compare with a meter.

  <details>
  <summary>Factory calibration from the plug (<a href="https://github.com/oxynatOr/free-shelly-ota/issues/197">#197</a>, thanks to <a href="https://github.com/pdvalck">pdvalck</a>)</summary>

  Shelly stores the calibration of each plug as JSON at `0x7f1000`, in the `shelly` partition. A package built with Shelly's partition
  table leaves it in place, so ESPHome can read it. Add this to your config, press the button and read the log:

  ```yaml
  esphome:
    includes:
      - <esp_flash.h>

  button:
    - platform: template
      name: Dump calibration
      on_press:
        - lambda: |-
            char buf[257] = {0};
            if (esp_flash_read(nullptr, buf, 0x7f1000, 256) != ESP_OK)
              return;
            for (auto &c : buf)
              if (c == '\xff')
                c = 0;
            ESP_LOGI("calib", "%s", buf);
  ```

  Divide 10^11 by each scale of `scales0`:

  | ESPHome (`bl0942`) | From | Example (one plug) |
  | --- | --- | --- |
  | `voltage_reference` | 10^11 / `voltage_scale` | 14164.54 |
  | `current_reference` | 10^11 / `current_scale` | 249673.03 |
  | `power_reference` | 10^11 / `apower_scale` | 553.10 |

  - Leave `energy_reference` unset: ESPHome derives it from `power_reference`, and the result matches `aenergy_scale`.
  - The factor 10^11 is not documented by Shelly. It fits the measurements of [pdvalck](https://github.com/pdvalck) (multimeter and a
    hair dryer) and the values measured on a [Plug M Gen3](PlugMG3.md#notes-for-this-device).
  - The values differ from plug to plug: read your own.
  - With a flash backup, [`ota.py calib`](../commands.md#calib) does the conversion for you.
  - Post only this JSON, not a dump of the whole partition.

  </details>
- **Check it.** Look for `Boot: cur ... update? 1` in the `--watch` log.

<details>
<summary>Why 1.0.9</summary>

The official 2.0.1 package carries the same bootloader as the Plug M Gen3 package (the files are byte-identical), which reports Shelly OS
loader 1.0.3 once installed. A plug that already runs it (restored from the package, or shipped with it) would skip the default 1.0.3, and
later ESPHome OTAs would not take effect.

</details>

## 2.2.0 layout

> [!CAUTION]
> **Match the package to the firmware.** `send` refuses a package of the 2.2.0 layout on firmware before 2.2.0-beta2 (`layouts:`,
> `--force` overrides). A package of the first layout on 2.2.0 only gets a warning (on a dev board with `PlugSG3` it ran).

Shelly's stable 2.2.0 for this plug has a different flash layout, the same one as the 2.2.0 betas of the other Gen3 devices
([Beta firmware with another flash layout](../bootloader-and-slots.md#beta-firmware-with-another-flash-layout)) and the stable 2.2.0 of the
[2PM Gen3](S2PMG3.md#220-layout). The `PlugSG3` profile lists it under `layouts:`; `build` uses it when your partition table matches it.
Each cell reads **start / size**.

| Shelly firmware | `app_0` | `app_1` | `fs_0` / `fs_1` |
| --- | --- | --- | --- |
| 2.0.1 to 2.1.x | `0x20000` / `0x2a0000` | `0x3a0000` / `0x2a0000` | `0x2c0000` / `0x640000`, `0xe0000` each |
| 2.2.0 and later | `0x20000` / `0x300000` | `0x400000` / `0x300000` | `0x320000` / `0x700000`, `0xe0000` each |

- **Moves:**
  - the app slots grow from `0x2a0000` to `0x300000`
  - slot 1 and the file systems move with them
- **Stays:**
  - the partition table at `0x10000`
  - `otadata` and `nvs`
  - `scratch` (`0x7e0000`)
  - `shelly` (`0x7f0000`)

To use the 2.2.0 layout:

1. **Fetch** the package: `python ota.py fetch PlugSG3 --insecure`
   - or with `--cafile`, see [ca](../commands.md#ca)
   - both layouts use the package called `PlugSG3`; for the 2.1.1 step: `--from-version 1.7.3`
2. **Build against its table:** copy `partitions/PlugSG3-stock-2.2.0.csv`, use it as `esp32: partitions:` in the ESPHome config and keep
   `CONFIG_PARTITION_TABLE_OFFSET: "0x10000"`
3. **Then** `python ota.py build PlugSG3 app.ota.bin --esphome-factory app.factory.bin --esphome-yaml app.yaml`, and `send PlugSG3`.

## Way back

From ESPHome back to Shelly's firmware, two routes:

| Route | You need | Seen on |
| --- | --- | --- |
| **Over the network** | Shelly's app image, the normal ESPHome OTA, 90 seconds of patience | 🔬 C3 dev board (`PlugSG3`, 2026-11-26), not on a real plug yet |
| **[UART](../recovery-uart.md)** | a UART adapter and a flash backup | ⚪ not on record |

### Over the network

1. **Push** Shelly's own app image (the `app` part of the official package) to the running ESPHome with its normal OTA.
2. **Wait** 90 seconds and leave the board alone; Shelly's firmware commits its boot state then.
3. **Restore** while the board is on its own access point:

   ```
   python ota.py restore PlugSG3 --ip 192.168.33.1
   ```

Steps and traps: [the way back over the network](../slot-swap.md#the-way-back-over-the-network-seen-on-two-boards).

> [!NOTE]
> `restore` alone is not a way back from ESPHome: once ESPHome's bootloader runs, it gets no answer. While Shelly's firmware still runs it
> is only a reset: it sends the official package again, for example to put the app into slot 0 before `send`, or to take a plug on 2.1.1
> to 2.2.0 (see [2.2.0 layout](#220-layout)).

---

> [!WARNING]
> - **Wipes Wi-Fi and settings.** ESPHome opens its own access point or joins the Wi-Fi from your config; if nothing comes up, power-cycle the device ([help](../troubleshooting.md#esphome-does-not-start-after-the-update)).
> - **No sure way back over the network** once ESPHome's bootloader runs: `restore` gets no answer, only UART always brings Shelly OS back ([Recovery over UART](../recovery-uart.md)). Take a flash backup first if you can.
> - **The config is yours.** The tool checks the package, not your ESPHome config: pins, relay and limits are your responsibility, and a wrong `ota:`, `api:` or Wi-Fi setting can leave the device unreachable (then only UART helps). Test the config on a dev board first.
> - **Flashed it? Tell us,** also when it worked: [open a device report](https://github.com/oxynatOr/free-shelly-ota/issues/new?template=device-report.yml).

[Bootloader and slots](../bootloader-and-slots.md) · [Troubleshooting](../troubleshooting.md) · [Recovery over UART](../recovery-uart.md)
