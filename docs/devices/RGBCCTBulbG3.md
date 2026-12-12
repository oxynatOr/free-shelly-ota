# Shelly Multicolor Bulb E27 Gen3

[← README](../../README.md) · [All devices](README.md) · [Commands](../commands.md)

![State: confirmed](https://img.shields.io/badge/state-confirmed-brightgreen.svg?style=flat-square)
![State of the 2.2.1 layout: partly checked](https://img.shields.io/badge/state-partly%20checked-yellow.svg?style=flat-square)
![Generation: 3](https://img.shields.io/badge/gen-3-lightgrey.svg?style=flat-square)
![Chip: ESP32-C3](https://img.shields.io/badge/chip-ESP32--C3-blue.svg?style=flat-square)

[🧰 Before you start](#before-you-start) · [⚙️ Config](#esphome-config) · [⚡ Flash it](#flash-it) · [👀 What to expect](#what-to-expect) · [↩️ Way back](#way-back)

The LEDs sit behind a **KP18068** 5-channel driver on SDA GPIO4 / SCL GPIO5. ESPHome has no official driver for it, so the example config uses the external component [oxynatOr/esphome-kp18058](https://github.com/oxynatOr/esphome-kp18058).

## At a glance

| Fact | Value |
| --- | --- |
| **State** | ✅ confirmed ([what ran](#what-ran-on-real-hardware)) |
| **Profile** | `RGBCCTBulbG3` (both flash layouts, see [2.2.1 layout](#221-layout)) |
| **Package** | 2.2.1 (stable); the [first layout](#221-layout) needs a package before 2.2.1 |
| **Partition table** | `0x10000`, app slot `0x280000` before Shelly 2.2.0-beta2, `0x300000` in 2.2.0-beta2 and from 2.2.1 (the 2.2.0 package was not read) |

## What ran on real hardware

| What | Result |
| --- | --- |
| `send` with `--esphome-factory`, light tested on the bulb, 2026-10-11 | ✅ ESPHome runs; channel order and the single warm white LED confirmed (owner) |
| The colour temperature light of the example config (`rgbw_ct_table`, stock table), 2026-10-16 | ✅ flashed afterwards and runs (owner) |
| The 2.2.1 layout, one bulb | 🟡 partly checked, not with ESPHome ([andrewagner86](https://github.com/andrewagner86), [2.2.1 layout](#221-layout)) |

Not measured: colour accuracy, the lowest dimming steps and the driver currents. The colours of the colour temperature light were not
compared with the stock firmware.

> [!NOTE]
> **Packages**
>
> - **2.2.1** seen stable on 2026-11-23, with the 2.2.1 layout.
> - **The hardware runs** of the first layout were made with 2.0.1.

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
python ota.py fetch RGBCCTBulbG3 --insecure
python ota.py build RGBCCTBulbG3 app.ota.bin --esphome-factory app.factory.bin --esphome-yaml shelly-rgbcct-bulb-g3.yaml
python ota.py send RGBCCTBulbG3 out/RGBCCTBulbG3-app-<date>.zip --ip <device IP>
```

## ESPHome config

> [!IMPORTANT]
> `build` refuses a config without Shelly's partition table. Copy `partitions/RGBCCTBulbG3-stock.csv` from this repository next to your
> YAML and keep `CONFIG_PARTITION_TABLE_OFFSET: "0x10000"`.
>
> **On Shelly 2.2.1 or later, or on 2.2.0-beta2,** copy `partitions/RGBCCTBulbG3-stock-2.2.1.csv` instead and use that name under `partitions:` ([2.2.1 layout](#221-layout)).
> On 2.2.0 update to 2.2.1 first: that package was not read.

```yaml
esp32:
  variant: ESP32C3
  board: esp32-c3-devkitm-1
  flash_size: 8MB
  partitions: RGBCCTBulbG3-stock.csv        # copy from partitions/ in this repository; Shelly 2.2.1+: RGBCCTBulbG3-stock-2.2.1.csv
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

The full example config (RGB + colour temperature light with the stock firmware's table and white balance, current codes as the Shelly firmware sends them)
and the optional light packages (daylight, scenes, wake-up alarm, night light, over-temperature protection, dim range) are kept in
[`oxynatOr/esphome-configs`](https://github.com/oxynatOr/esphome-configs), not in this repository. The config pulls the driver component
[`esphome-kp18058`](https://github.com/oxynatOr/esphome-kp18058) through `external_components`.

Channel order, read from the stock firmware and tested on the bulb (owner, 2026-10-11): OUT1 = blue, OUT2 = red, OUT3 = green,
OUT4 = the one warm white LED; OUT5 shows nothing on its own. OUT4 and OUT5 get the same value (one white
level). The stock firmware makes colour temperatures from 2700 to 6500 K by mixing red, green and blue into that white (a 9-point table); the
example config does the same with the light platform `rgbw_ct_table` (see its README).

## Flash it

1. **Install the requirements** (once):

   ```
   pip install -r requirements.txt
   ```

2. **Fetch** the official package:

   ```
   python ota.py fetch RGBCCTBulbG3 --insecure
   ```

3. **Build:** put your app into it; the ZIP goes to `out/`:

   ```
   python ota.py build RGBCCTBulbG3 app.ota.bin --esphome-factory app.factory.bin --esphome-yaml shelly-rgbcct-bulb-g3.yaml
   ```

4. **Check the device** first. Nothing is sent:

   ```
   python ota.py send RGBCCTBulbG3 out/RGBCCTBulbG3-app-<date>.zip --ip <device IP> --dry-run
   ```

5. **Flash it** (the log goes to a file with `--log-file`):

   ```
   python ota.py send RGBCCTBulbG3 out/RGBCCTBulbG3-app-<date>.zip --ip <device IP> --log-file
   ```

`app.ota.bin` and `app.factory.bin` are the two files ESPHome compiles. `--dry-run` only checks the device and, for this
package, reads the update target slot. Command reference: [Commands](../commands.md).

## What to expect

`send` shows these lines at the default log level, in this order:

| # | Log line | Meaning |
| --- | --- | --- |
| 1 | `Update target slot: 0 ...` | The slot check of `send`. Anything else: run `python ota.py restore RGBCCTBulbG3` first |
| 2 | `Device: The bootloader will be replaced ...` (raw log: `Boot: cur ... min ... update? 1`) | The installer will write ESPHome's bootloader. `WARNING: ESPHome's bootloader was NOT written` (`update? 0`) means it will not: build again with a higher `--boot-min-version` ([why](../bootloader-and-slots.md#is-the-new-bootloader-really-written-min_version)) |
| 3 | The progress (`Update: ... %`, one line that updates in place) up to 100 %, then `Done: update installed, the device confirmed it` | The device restarts into ESPHome |

## Notes for this device

- **Installed loader:** on the first install the bulb ran `Shelly OS loader 1.0.2` (visible on UART), and the default `min_version` 1.0.3 was enough.
  After a return to stock the bulb runs loader 1.0.3, so the profile sets `boot_min_version: 1.0.9`; with it the ESPHome bootloader was written
  (hardware-confirmed 2026-10-11).
- **Dark bulb?** The driver component bit-bangs the two pins and expects an ACK for every byte. Try `ignore_ack: true` first;
  the other suspects are the address byte `0xE1` (Shelly's I2C hardware sends `0xE0`) and the internal pull-ups at a faster clock
  than Shelly's 100 kHz. Details: [Notes & troubleshooting](https://github.com/oxynatOr/esphome-kp18058#notes--troubleshooting) of the driver component.

## 2.2.1 layout

> [!CAUTION]
> **Match the package to the firmware.** `send` refuses a package of the 2.2.1 layout on firmware before 2.2.0-beta2 (`layouts:`,
> `--force` overrides). A package of the first layout on 2.2.1 only gets a warning (on a dev board with `PlugSG3` it ran).

The reports below name `RGBCCTBulbG3-v2`: that was the separate profile for this layout before it became part of `RGBCCTBulbG3`.

Shelly's stable `2.2.1` for this bulb has a **different flash layout**, the one of the 2.2.0 betas of the other Gen3 devices ([Beta firmware with another flash layout](../bootloader-and-slots.md#beta-firmware-with-another-flash-layout)) and of the stable 2.2.0 of the [2PM Gen3](S2PMG3.md#220-layout): the app slots are `0x300000` instead of `0x280000`, the filesystems shrink from `0x100000` to `0xe0000`, and they and the second slot move up. The `RGBCCTBulbG3` profile lists it under `layouts:`; `build` uses it when your partition table matches it. Each cell reads **start / size**.

| Shelly firmware | `app_0` | `app_1` | `fs_0` / `fs_1` |
| --- | --- | --- | --- |
| 2.0.1 (`RGBCCTBulbG3`) | `0x20000` / `0x280000` | `0x3a0000` / `0x280000` | `0x2a0000` / `0x620000`, `0x100000` each |
| 2.2.1 (`RGBCCTBulbG3`) | `0x20000` / `0x300000` | `0x400000` / `0x300000` | `0x320000` / `0x700000`, `0xe0000` each |

- **Moves:**
  - the app slots grow from `0x280000` to `0x300000`, the file systems shrink from `0x100000` to `0xe0000`
  - slot 1 and the file systems move with them
- **Stays:**
  - the partition table at `0x10000`
  - `otadata` and `nvs`
  - `scratch` (`0x7e0000`)
  - `shelly` (`0x7f0000`)

To use the 2.2.1 layout:

1. **Fetch** the package: `python ota.py fetch RGBCCTBulbG3 --insecure`
   - or `--cafile`, see [ca](../commands.md#ca)
   - 2.2.1 is the stable release and both layouts use the package called `RGBCCTBulbG3`.
2. **Build against its table:** copy `partitions/RGBCCTBulbG3-stock-2.2.1.csv`, use it as `esp32: partitions:` in the ESPHome config and keep `CONFIG_PARTITION_TABLE_OFFSET: "0x10000"`.
3. **Then** `python ota.py build RGBCCTBulbG3 app.ota.bin --esphome-factory app.factory.bin --esphome-yaml app.yaml`, and `send RGBCCTBulbG3`.

<details>
<summary>Partly checked (2026-11-24, one bulb, <code>S3BL-C010007AEU</code>, no UART, thanks to <a href="https://github.com/andrewagner86">andrewagner86</a>)</summary>

**Partly checked (2026-11-24, one bulb, `S3BL-C010007AEU`, no UART, thanks to [andrewagner86](https://github.com/andrewagner86)):**

- The table is read from the official 2.2.1 package (`partition-table.bin` at `0x10000`).
- The bulb was updated from Shelly 2.0.3 to 2.2.1 (2026-11-23); how many runs that took was not recorded. It ran `20261113-111623/2.2.1-gffa2ea1`, the same build as the package.
- A plain package built with `RGBCCTBulbG3-v2` (no `--esphome-factory`), whose app was a custom ESP-IDF app that replaces the bootloader itself and not ESPHome, was first uploaded through Shelly's web interface (Settings → Firmware). The upload reported success, but Shelly 2.2.1 started again. There is no device log of that run; the cause is unknown (compare the two-run installer notes in [Beta firmware with another flash layout](../bootloader-and-slots.md#beta-firmware-with-another-flash-layout)).
- The same package with `send RGBCCTBulbG3-v2 --force` then worked: `Storing core dumps to app_1 (0x400000)`, `Will write to slot 1`, `Boot: cur 010002ff, new 010003ff, min 010002ff, update? 0`, refused eFuse writes in the log (see [background](../background.md#efuse)), the installer reported success, and the app ran about 9 s later.
- The same log shows the loader the bulb had before the install: `cur 010002ff` in the `Boot:` line and `"bl":16777983` (`0x010002ff`) in Shelly's own `Checking for updates` line, i.e. Shelly OS loader 1.0.2.
- That app then took the bulb back to Shelly 2.2.1 from the official ZIP (all parts: `boot`, `pt`, `otadata`, `nvs`, `app`, `fs`). Shelly 2.2.1 started again and connected to the Wi-Fi and the cloud.

**Not checked:** ESPHome with this profile, a package built with `--esphome-factory` (the bootloader swap), `restore RGBCCTBulbG3-v2` with `ota.py`, `inspect --device`, a later ESPHome OTA, the table in flash (no dump), and whether Shelly's 2.2.0 for this bulb already had the layout (the profile's `since:` is `2.2.1`, the first stable version seen with it). `boot_min_version` is `1.0.9`, as for `RGBCCTBulbG3`.

</details>

## Way back

From ESPHome, [UART](../recovery-uart.md) and your flash backup are the way back.

> [!NOTE]
> `restore` is a reset, not a way back: while Shelly's firmware still runs, `python ota.py restore RGBCCTBulbG3` sends the official
> firmware again. Once ESPHome's bootloader runs, it gets no answer.
> For a bulb on the 2.2.1 layout the same command applies (not tested with `ota.py`; the official 2.2.1 ZIP written back by another app ran, see [2.2.1 layout](#221-layout)).

---

> [!WARNING]
> - **Wipes Wi-Fi and settings.** ESPHome opens its own access point or joins the Wi-Fi from your config; if nothing comes up, power-cycle the device ([help](../troubleshooting.md#esphome-does-not-start-after-the-update)).
> - **No sure way back over the network** once ESPHome's bootloader runs: `restore` gets no answer, only UART always brings Shelly OS back ([Recovery over UART](../recovery-uart.md)). Take a flash backup first if you can.
> - **The config is yours.** The tool checks the package, not your ESPHome config: pins, relay and limits are your responsibility, and a wrong `ota:`, `api:` or Wi-Fi setting can leave the device unreachable (then only UART helps). Test the config on a dev board first.
> - **Flashed it? Tell us,** also when it worked: [open a device report](https://github.com/oxynatOr/free-shelly-ota/issues/new?template=device-report.yml).

[Bootloader and slots](../bootloader-and-slots.md) · [Troubleshooting](../troubleshooting.md) · [Recovery over UART](../recovery-uart.md)
