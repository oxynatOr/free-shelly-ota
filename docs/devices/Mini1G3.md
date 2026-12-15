# Shelly Mini 1 Gen3

[← README](../../README.md) · [All devices](README.md) · [Commands](../commands.md)

![State: confirmed](https://img.shields.io/badge/state-confirmed-brightgreen.svg?style=flat-square)
![State of the 2.2.0 layout: confirmed](https://img.shields.io/badge/state-confirmed-brightgreen.svg?style=flat-square)
![Generation: 3](https://img.shields.io/badge/gen-3-lightgrey.svg?style=flat-square)
![Chip: ESP32-C3](https://img.shields.io/badge/chip-ESP32--C3-blue.svg?style=flat-square)

[🧰 Before you start](#before-you-start) · [⚙️ Config](#esphome-config) · [⚡ Flash it](#flash-it) · [👀 What to expect](#what-to-expect) · [↩️ Way back](#way-back)

It is the [Mini 1PM Gen3](Mini1PMG3.md) without the power meter (relay, switch input, button, LED and an NTC).
Like the H&T Gen3 and the Mini 1PM Gen3, the official package keeps its partition table at `0xf000`, so a default ESPHome build does not match.

## At a glance

| Fact | Value |
| --- | --- |
| **State** | ✅ confirmed ([what ran](#what-ran-on-real-hardware)) |
| **Profile** | `Mini1G3` (both flash layouts, see [2.2.0 layout](#220-layout)) |
| **Package** | 2.0.1; for the [second layout](#220-layout): 2.2.0 |
| **Partition table** | `0xf000`, app slot `0x2a0000` before Shelly 2.2.0, `0x300000` from 2.2.0 (and in 2.2.0-beta2) |
| **ESPHome device page** | [Shelly 1 Mini Gen3](https://devices.esphome.io/devices/shelly-1-mini-gen3/) |

## What ran on real hardware

| What | Result |
| --- | --- |
| From Shelly firmware 1.4.4 with the 2.0.1 package and `--esphome-factory` | ✅ ESPHome on Wi-Fi without a power cycle, a later ESPHome OTA took effect ([#69](https://github.com/oxynatOr/free-shelly-ota/issues/69)) |
| A second device in the wall, stock 2.0.1, after one `restore` (same reporter) | ✅ ESPHome's bootloader written (`update? 1`); switch, relay and the API-loss fallback work |
| Relay, button, switch input, LED with a lamp as load | ✅ pins checked on the hardware |
| NTC | 🟡 not calibrated ([Notes](#notes-for-this-device)) |
| The 2.2.0 layout, from stock 2.2.0 with `--esphome-factory`, then a later ESPHome OTA | ✅ runs on two real units: one built with the reporter's own `Mini1G3-v2` ([henne49](https://github.com/henne49), [#156](https://github.com/oxynatOr/free-shelly-ota/issues/156)), one with the `layouts:` entry of `Mini1G3` itself, with three encrypted ESPHome OTAs afterwards ([jooonaaassssss](https://github.com/jooonaaassssss), [#190](https://github.com/oxynatOr/free-shelly-ota/issues/190), 2026-12-09); the relay was checked only after a power cycle ([2.2.0 layout](#220-layout)) |
| Bluetooth: `esp32_ble` with a lock bridge (Nuki Smart Lock 2.0), encrypted API | ✅ pairing, lock and unlock work; about 6 days without a crash or an unexplained reboot, every command completed, free heap 97 to 120 kB (largest block about 90 kB, no downward trend) against about 217 kB without Bluetooth ([#190](https://github.com/oxynatOr/free-shelly-ota/issues/190#issuecomment-7739851853)) |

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
python ota.py fetch Mini1G3 --insecure
python ota.py build Mini1G3 app.ota.bin --esphome-factory app.factory.bin --esphome-yaml app.yaml
python ota.py send Mini1G3 out/Mini1G3-app-<date>.zip --ip <device IP>
```

## ESPHome config

> [!IMPORTANT]
> `build` refuses a config without Shelly's partition table. Copy `partitions/Mini1G3-stock.csv` from this repository next to your
> YAML and keep `CONFIG_PARTITION_TABLE_OFFSET: "0xf000"`.
>
> **On Shelly 2.2.0 or later, or on 2.2.0-beta2,** copy `partitions/Mini1G3-stock-2.2.0.csv` instead and use that name under `partitions:` ([2.2.0 layout](#220-layout)).

```yaml
esp32:
  variant: ESP32C3
  board: esp32-c3-devkitm-1
  flash_size: 8MB
  partitions: Mini1G3-stock.csv        # copy from partitions/ in this repository; Shelly 2.2.0+: Mini1G3-stock-2.2.0.csv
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
> The [ESPHome device page](https://devices.esphome.io/devices/shelly-1-mini-gen3/) has the pins. Use the `esp32:` block above, or `build` refuses your config.

## Flash it

1. **Install the requirements** (once):

   ```
   pip install -r requirements.txt
   ```

2. **Fetch** the official package:

   ```
   python ota.py fetch Mini1G3 --insecure
   ```

3. **Build:** put your app into it; the ZIP goes to `out/`:

   ```
   python ota.py build Mini1G3 app.ota.bin --esphome-factory app.factory.bin --esphome-yaml app.yaml
   ```

4. **Check the device** first. Nothing is sent:

   ```
   python ota.py send Mini1G3 out/Mini1G3-app-<date>.zip --ip <device IP> --dry-run
   ```

5. **Flash it** and watch the log:

   ```
   python ota.py send Mini1G3 out/Mini1G3-app-<date>.zip --ip <device IP> --watch 120
   ```

`app.ota.bin` and `app.factory.bin` are the two files ESPHome compiles. `--dry-run` only checks the device and, for this
package, reads the update target slot. Command reference: [Commands](../commands.md).

## What to expect

In the `--watch` log look for these lines, in this order:

| # | Log line | Meaning |
| --- | --- | --- |
| 1 | `Update target slot: 0 ...` | The slot check of `send`. Anything else: run `python ota.py restore Mini1G3` first |
| 2 | `Boot: cur ... min ... update? 1` | The installer will write ESPHome's bootloader. `update? 0` means it will not: build again with a higher `--boot-min-version` ([why](../bootloader-and-slots.md#is-the-new-bootloader-really-written-min_version)) |
| 3 | `ota_progress` up to 95 %, then `ota_success` | The device restarts into ESPHome |

## Notes for this device

- **Slot 1?** `send` refuses; run `restore Mini1G3` first. On one device it kept Wi-Fi and settings.
- **Weak Wi-Fi?** A download that takes longer than 300 s needs `--timeout 1200`.
- **Stock schedules?** Shelly's firmware may run a schedule job that calls `Shelly.Update` (check with `Schedule.List`, one unit had two that ran every night). Disable them before the flash, or the firmware can change under you ([#190](https://github.com/oxynatOr/free-shelly-ota/issues/190)).
- **`--host`:** the dry run stops with "The device cannot reach this PC" when `--host` names a network interface that is gone; give the address of the interface the device really reaches.
- **NTC:** use `b_constant: 3950`, not the 3350 of the ESPHome device page. The reading stays uncalibrated.

<details>
<summary>Both reports, pins and NTC in detail</summary>

- **Result:** first report ([#69](https://github.com/oxynatOr/free-shelly-ota/issues/69)): from Shelly firmware 1.4.4 with the package built from this profile (revision 1, package 2.0.1, `--esphome-factory`). `send --dry-run` reported `Update target slot: 0`, the device reached the PC, the flash ran to 99 % and ESPHome came up on Wi-Fi without a power cycle. A later ESPHome OTA from the dashboard took effect, so ESPHome's bootloader is in place. The `Boot: cur ... update?` line of that run was not captured.
- **Second report** (same reporter, a device installed in the wall, stock 2.0.1): the dry run said `Update target slot: 1`, so `send` refused, as intended. `restore Mini1G3` (2.0.1 to 2.0.1) wrote to slot 1 (`Will write to slot 1`, `Committing update (slot 1)`) and **kept Wi-Fi and settings**; the loader line of the restore was `Boot: cur 010002ff, new 010003ff, min 010002ff, update? 0` (loader 1.0.2 on stock 2.0.1). After that the dry run showed slot 0 and the ESPHome package went in with `Boot: cur 010002ff, new 00000000, min 010009ff, update? 1`, so ESPHome's bootloader was written. Switch, relay and the API-loss fallback work.
- **Weak Wi-Fi:** the first `restore` stopped with `The device did not download the ZIP within 300s`: at -68 dBm the download ran at about 1 % per 5 s and was at 28 % when the tool stopped serving. The device kept the old firmware and nothing broke; `--timeout 1200` worked ([Troubleshooting](../troubleshooting.md#the-device-does-not-download-the-zip)).
- The profile sets `boot_min_version: 1.0.9` like the other Gen3 devices that needed it: the official package carries loader 1.0.2 and a device that came back from ESPHome runs 1.0.3, and the installer only writes a bootloader that is newer than the installed one.
- **Pins checked on the hardware** (lamp as load): relay GPIO7, button GPIO1 (inverted, pull-up), switch input GPIO10, LED GPIO0 (inverted). Without a load the relay is almost silent, so a quiet click is not a sign that it does not switch.
- **NTC (GPIO3), read from the official 2.0.1 app:** the stock firmware (`shelly_temp_sensor_ntc.cpp`) reads GPIO3 with 12 dB attenuation and converts it with a **B constant of 3950**, 10 kOhm at 25 °C, a 10 kOhm reference resistor and 3.3 V; the NTC is the lower leg of the divider, which is `DOWNSTREAM` in ESPHome's `resistance` sensor. The sensor range is -55 to 125 °C. So the topology of the ESPHome device page (`DOWNSTREAM`, 10 kOhm) is right, but its **B 3350 is not the stock value**: use `b_constant: 3950`. With the first report's reading of about 57 °C (an idle desk unit; two Mini 1 Gen3 on stock firmware showed 36 to 46 °C) that is about 52 °C, so 3950 explains part of the difference, not all of it. The absolute value stays uncalibrated until it is compared with a reference thermometer.
- **NTC, stock against ESPHome on the same device** (second report, in the wall): stock 2.0.1 showed 36.7 to 37.9 °C minutes before the flash, ESPHome with B = 3350 51.6 to 52.7 °C at the same place. B = 3950 brings the ESPHome reading to about 48 °C, so the constant explains about 4.5 of the roughly 15 °C. The reporter's guess for the rest is the Wi-Fi power save: the stock firmware had `eco_mode: true`, the ESPHome config `power_save_mode: none`, which may warm the chip itself. Not tested yet; a comparison with a room thermometer and `power_save_mode: light` is planned.

</details>

## 2.2.0 layout

> [!CAUTION]
> **Match the package to the firmware.** `send` refuses a package of this layout on firmware before 2.2.0-beta2 (`layouts:`, `--force` overrides; on a dev board such a forced package installed
> nothing). A package of the first layout on 2.2.0 only gets a warning (on a dev board with `PlugSG3` it ran).

> [!IMPORTANT]
> **The relay switched only after a power cycle** on the first unit with this layout; the second unit was tested only after a power cycle, so it is
> not known whether it was needed there. Disconnect the device from mains for at least 30 seconds after the first boot.

Shelly's stable `2.2.0` for this device has a **different flash layout**. The `Mini1G3` profile lists it under `layouts:`; `build` uses it when your partition table matches it. Each cell reads **start / size**.

| Shelly firmware | `app_0` | `app_1` | `fs_0` / `fs_1` |
| --- | --- | --- | --- |
| before 2.2.0 | `0x20000` / `0x2a0000` | `0x3a0000` / `0x2a0000` | `0x2c0000` / `0x640000`, `0xe0000` each |
| 2.2.0 and later | `0x20000` / `0x300000` | `0x400000` / `0x300000` | `0x320000` / `0x700000`, `0xe0000` each |

- **Moves:**
  - the app slots grow from `0x2a0000` to `0x300000`
  - slot 1 and the file systems move with them
- **Stays:**
  - the partition table at `0xf000`
  - `otadata` and `nvs`
  - `scratch` (`0x7e0000`)
  - `shelly` (`0x7f0000`)

To use the 2.2.0 layout:

1. **Fetch** the package: `python ota.py fetch Mini1G3 --insecure`
   - a device on older firmware: `python ota.py restore Mini1G3` first, then `send Mini1G3`
2. **Build against its table:** copy `partitions/Mini1G3-stock-2.2.0.csv`, use it as `esp32: partitions:` in the ESPHome config and keep `CONFIG_PARTITION_TABLE_OFFSET: "0xf000"`.
3. **Then** `python ota.py build Mini1G3 app.ota.bin --esphome-factory app.factory.bin --esphome-yaml app.yaml`, and `send Mini1G3`.

<details>
<summary>Confirmed on two units (2026-11-27 and 2026-12-09, <code>S3SW-001X8EU</code>, thanks to <a href="https://github.com/henne49">henne49</a>, <a href="https://github.com/oxynatOr/free-shelly-ota/issues/156">#156</a> and <a href="https://github.com/jooonaaassssss">jooonaaassssss</a>, <a href="https://github.com/oxynatOr/free-shelly-ota/issues/190">#190</a>)</summary>

**Second unit (2026-12-09, `S3SW-001X8EU`, thanks to [jooonaaassssss](https://github.com/jooonaaassssss), [#190](https://github.com/oxynatOr/free-shelly-ota/issues/190)):** from stock `2.2.0` (`20261109-150253`) over OTA with `--esphome-factory`, built with the `layouts:` entry of `Mini1G3` itself (revision 4, `Mini1G3-stock-2.2.0.csv`). `send --dry-run` read the update target slot (0), the device reached the PC, and the flash ran with `The bootloader will be replaced (current 010002ff, minimum 010009ff)`; the refused eFuse writes were logged as noted [here](../background.md#efuse). ESPHome 2026.11.2 joined Wi-Fi right after the update (running from `app_0`), before any power cycle. After mains had been cut for 30 s, relay (GPIO7), switch input (GPIO10, short and long press) and status LED (GPIO0, inverted) worked; the relay was not tried before the power cycle. Three encrypted ESPHome OTAs followed, the last one switched from a password to `encryption: {}`. With `esp32_ble` and a Nuki bridge ([ESPHome_nuki_lock](https://github.com/uriyacovy/ESPHome_nuki_lock)) pairing, lock and unlock work. **Long run** (about 6 days, [comment](https://github.com/oxynatOr/free-shelly-ota/issues/190#issuecomment-7739851853), 2026-12-15): every lock and unlock command completed, manual operations on the lock showed up in Home Assistant within seconds, and after a reconnect the lock was reachable again within about a minute. Free heap stayed at 97 to 120 kB with the Nuki component (about 217 kB before it was added), the largest free block at about 90 kB, with no downward trend; the internal temperature was 24 to 41 °C. No crashes or unexplained reboots; a few short outages came from the reporter's Wi-Fi, and the device reconnected by itself each time.

**First unit (2026-11-27, `S3SW-001X8EU`, thanks to [henne49](https://github.com/henne49),
[#156](https://github.com/oxynatOr/free-shelly-ota/issues/156)):** from stock `2.2.0` over OTA with `--esphome-factory`
(ESPHome 2026.11.1), without UART. The device confirmed the update, ESPHome started without a power cycle, joined Wi-Fi and was
adopted by Home Assistant. A later encrypted ESPHome OTA took effect, so ESPHome's bootloader is in place. Switch input and
status LED work. **The relay switched only after a power cycle** (see below). The button was not checked.

- After the update the relay (GPIO7) did not switch the load; after the device had been disconnected from power it did.
  Disconnect it from mains for at least 30 seconds after the first boot ([help](../troubleshooting.md#esphome-does-not-start-after-the-update)).
- The package was built with the reporter's own profile `Mini1G3-v2` ([#154](https://github.com/oxynatOr/free-shelly-ota/issues/154)),
  same official 2.2.0 package and table; the `layouts:` entry of `Mini1G3` itself ran on the second unit.
- `send` could not read the update target slot (no UDP datagram arrived at first) and warned; the `Boot: ... update?` line
  was not captured either. Allow incoming UDP on port 9514 so that the slot is checked before the flash.
- Two eFuse write errors (code 5636) were logged during the update, as on the [Mini 1PM Gen3](Mini1PMG3.md#221-layout).
- Wi-Fi at -79 dBm: the flash worked all the same.

**DevKit-tested (2026-11-25/26):** `restore` and `send` of an ESPHome SoftAP package with this layout ran on an ESP32-C3 dev
board and ESPHome started with this table ([Dev board runs](../devkit-runs.md)).

</details>

## Way back

From ESPHome, [UART](../recovery-uart.md) and your flash backup are the way back.

> [!NOTE]
> `restore` is a reset, not a way back: while Shelly's firmware still runs, `python ota.py restore Mini1G3` sends the official
> firmware again. Once ESPHome's bootloader runs, it gets no answer.

---

> [!WARNING]
> - **Wipes Wi-Fi and settings.** ESPHome opens its own access point or joins the Wi-Fi from your config; if nothing comes up, power-cycle the device ([help](../troubleshooting.md#esphome-does-not-start-after-the-update)).
> - **No sure way back over the network** once ESPHome's bootloader runs: `restore` gets no answer, only UART always brings Shelly OS back ([Recovery over UART](../recovery-uart.md)). Take a flash backup first if you can.
> - **The config is yours.** The tool checks the package, not your ESPHome config: pins, relay and limits are your responsibility, and a wrong `ota:`, `api:` or Wi-Fi setting can leave the device unreachable (then only UART helps). Test the config on a dev board first.
> - **Flashed it? Tell us,** also when it worked: [open a device report](https://github.com/oxynatOr/free-shelly-ota/issues/new?template=device-report.yml).

[Bootloader and slots](../bootloader-and-slots.md) · [Troubleshooting](../troubleshooting.md) · [Recovery over UART](../recovery-uart.md)
