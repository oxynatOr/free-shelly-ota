# Shelly Plug PM Gen3

[← README](../../README.md) · [All devices](README.md) · [Commands](../commands.md)

![State: confirmed](https://img.shields.io/badge/state-confirmed-brightgreen.svg?style=flat-square)
![State of the 2.2.0 layout: confirmed](https://img.shields.io/badge/state-confirmed-brightgreen.svg?style=flat-square)
![Generation: 3](https://img.shields.io/badge/gen-3-lightgrey.svg?style=flat-square)
![Chip: ESP32-C3](https://img.shields.io/badge/chip-ESP32--C3-blue.svg?style=flat-square)
![Relay: none](https://img.shields.io/badge/relay-none-lightgrey.svg?style=flat-square)

[🧰 Before you start](#before-you-start) · [⚙️ Config](#esphome-config) · [📍 Pins](#pins) · [⚡ Flash it](#flash-it) · [👀 What to expect](#what-to-expect) · [↩️ Way back](#way-back)

This plug **only measures**: Shelly lists the Plug PM Gen3 as a monitoring device, and there is no relay in it. Do not confuse it with the [Plug M Gen3](PlugMG3.md), which switches.

## At a glance

| Fact | Value |
| --- | --- |
| **State** | ✅ confirmed ([what ran](#what-ran-on-real-hardware)) |
| **Profile** | `PlugPMG3` (both flash layouts, see [2.2.0 layout](#220-layout)) |
| **Model** | S3PL-30116EU |
| **Package** | 2.1.0 (stable); for the [second layout](#220-layout): 2.2.0 |
| **Partition table** | `0x10000`, app slot `0x280000` before Shelly 2.2.0, `0x300000` from 2.2.0 (and in 2.2.0-beta2) |

## What ran on real hardware

| What | Result |
| --- | --- |
| `send` with `--esphome-factory`, 2026-10-12 (first layout) | ✅ flashed over OTA with this tool (owner report) |
| The 2.2.0 layout, from stock 2.2.2, 2026-12-27 | ✅ two plugs ([maleadt](https://github.com/maleadt), [#234](https://github.com/oxynatOr/free-shelly-ota/issues/234)) |
| Later ESPHome OTA | ✅ two on one plug |
| Power metering | ✅ compared with stock from 600 to 1500 W ([factory calibration](#factory-calibration)) |
| Button, LED | ✅ |

**Run of #234:**

- Both plugs shipped with `1.7.99-plugpmg3prod1` and were updated by Shelly to 2.1.1, then 2.2.2. `enhanced_security` stayed `false`.
- The target slot was 0, so no `restore` was needed. Loader `010004ff`, `update? 1`; ESPHome 2026.12.2 (ESP-IDF 6.1.1) came up without a power cycle.
- The second plug logged `FW signatures: want 07 got 00` and refused eFuse writes; the update succeeded ([eFuse note](../background.md#efuse)).

> [!NOTE]
> **Package 2.1.0**
>
> - **Stable since 2026-10-14.**
> - **Same as 2.0.1** in bootloader, partition table and filesystem.
> - **The hardware run** was made with 2.0.1.

## Before you start

Check first:

- [ ] the device runs Shelly's own firmware, not ESPHome yet
- [ ] you know its IP address (`--ip`), or this PC is on the device's own access point (default `192.168.33.1`)
- [ ] the device can reach this PC: same network, port 8000 (`--port`) not blocked
- [ ] your ESPHome config uses the partition table below and is compiled
- [ ] a UART adapter is at hand as your way back ([Recovery over UART](../recovery-uart.md))

Also:

- [ ] The device is a Plug PM Gen3 (`PlugPMG3`, S3PL-30116EU), not a Plug M.
- [ ] Sending over the plug's own access point (`--ip 192.168.33.1`): after Shelly's update to 2.2.2 it was off on the plug of #234. `Wifi.SetConfig` turns it on again and needs a password or `is_open: true`.

### Quick path

Only after the checks above and the safety box at the end. The long version is under [Flash it](#flash-it).

```
python ota.py fetch PlugPMG3
python ota.py build PlugPMG3 app.ota.bin --esphome-factory app.factory.bin --esphome-yaml app.yaml
python ota.py send PlugPMG3 out/PlugPMG3-app-<date>.zip --ip <device IP>
```

## ESPHome config

> [!IMPORTANT]
> `build` refuses a config without Shelly's partition table. Copy `partitions/PlugPMG3-stock.csv` from this repository next to your
> YAML and keep `CONFIG_PARTITION_TABLE_OFFSET: "0x10000"`.
>
> **On Shelly 2.2.0 or later, or on 2.2.0-beta2,** copy `partitions/PlugPMG3-stock-2.2.0.csv` instead and use that name under `partitions:` ([2.2.0 layout](#220-layout)).

```yaml
esp32:
  variant: ESP32C3
  board: esp32-c3-devkitm-1
  flash_size: 8MB
  partitions: PlugPMG3-stock.csv        # copy from partitions/ in this repository; Shelly 2.2.0+: PlugPMG3-stock-2.2.0.csv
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

Use this device's own `PlugPMG3-stock.csv`. The Plug M and Plug S tables have bigger app slots and different file system offsets, and `build --esphome-yaml` refuses a config whose
slot size does not match the profile.

## Pins

Meter, button and LED were tried on a real plug under ESPHome ([#234](https://github.com/oxynatOr/free-shelly-ota/issues/234)). There is no relay, and no temperature sensor (NTC) was found.
[`ota.py config PlugPMG3`](../commands.md#config) writes an ESPHome skeleton from this table.

<!-- pinout:start, generated from pinouts/PlugPMG3.yaml, edit there -->

| Function | Pin | Status |
| --- | --- | --- |
| BL0942 power meter (UART, 9600 baud) | ESP **RX GPIO6**, ESP **TX GPIO7**. UART1, 8N1 | ![confirmed](../assets/badges/pin-confirmed.svg) |
| Button (pull-up, inverted) | GPIO18 | ![confirmed](../assets/badges/pin-confirmed.svg) |
| LED: addressable (WS2812, 4 pixels) | GPIO5. RMT; GRB order. Seen from the front the pixels run clockwise, starting at the bottom right | ![confirmed](../assets/badges/pin-confirmed.svg) |
| BL0942 CF/ZX pin | GPIO10. Multiplexed CF/ZX; ESPHome's bl0942 does not use it | ![not confirmed](../assets/badges/pin-not-confirmed.svg) |

<!-- pinout:end -->

- The boot log names the meter (BL0942) and its calibration. The stock firmware sets it up with register `0x19` (MODE) = `0x8F` and `0x14` = `0x33`; ESPHome's `bl0942` does not
  expose these, so the no-load behaviour can differ from stock.
- **GPIO10** is the multiplexed CF/ZX pin of the BL0942. Stock firmware uses it as a falling-edge interrupt input. After a reset the pin carries the energy pulse (CF); it follows the
  zero crossings only if register `OT_FUNX` (`0x18`) is set to 2. The Plug PM image has no zero-cross code and no caller that selects mode 2, so the pin most likely stays on CF.
  This was not measured. ESPHome's `bl0942` does not use the pin.
- No ADC pin was found in the firmware, so there is probably no NTC. Apart from the UART transmit pin and the LED data line, the app configures no output pin.
- A plain `bl0942` config does not use the calibration values in the device's `shelly` partition: see below.

## Factory calibration

Shelly stores the calibration of each plug in the `shelly` partition. The reference for ESPHome is 10^11 / scale
([#197](https://github.com/oxynatOr/free-shelly-ota/issues/197)). With a flash backup, [`ota.py calib`](../commands.md#calib) prints the values.
Without one, the config can read them at every boot, so there is nothing to copy per plug
(from [maleadt](https://github.com/maleadt), [#234](https://github.com/oxynatOr/free-shelly-ota/issues/234)). Give your `bl0942` sensor `id: meter` and add:

```yaml
json:

esphome:
  includes:
    - <esp_partition.h>
  on_boot:
    # after the UART (1000), before bl0942 derives its power and energy scales (600)
    priority: 700
    then:
      - lambda: |-
          const auto *part = esp_partition_find_first(ESP_PARTITION_TYPE_ANY, ESP_PARTITION_SUBTYPE_ANY, "shelly");
          uint8_t buf[512];
          if (part == nullptr || esp_partition_read(part, 0x1000, buf, sizeof(buf)) != ESP_OK)
            return;
          size_t len = 0;
          while (len < sizeof(buf) && buf[len] != 0xFF && buf[len] != 0)
            len++;
          json::parse_json(buf, len, [](JsonObject root) -> bool {
            JsonObject s = root["factory"]["calib"]["scales0"];
            float v = s["voltage_scale"] | 0.0f, i = s["current_scale"] | 0.0f, p = s["apower_scale"] | 0.0f;
            if (v <= 0 || i <= 0 || p <= 0)
              return false;
            id(meter).set_voltage_reference(1e11f / v);
            id(meter).set_current_reference(1e11f / i);
            id(meter).set_power_reference(1e11f / p);
            return true;
          });
```

Same plug, same heater, before and after the conversion (ESPHome scaled to the same voltage):

| Heater | Stock 2.2.2 | ESPHome |
| --- | --- | --- |
| Low | 614.0 W | 612.9 W |
| Medium | 903.7 W | 901.4 W |
| High | 1481.9 W | 1477.8 W |

Below 600 W nothing was compared. At the heater's standby stock showed 0 W and ESPHome 0.94 W.

## Flash it

1. **Install the requirements** (once):

   ```
   pip install -r requirements.txt
   ```

2. **Fetch** the official package:

   ```
   python ota.py fetch PlugPMG3
   ```

3. **Build:** put your app into it; the ZIP goes to `out/`:

   ```
   python ota.py build PlugPMG3 app.ota.bin --esphome-factory app.factory.bin --esphome-yaml app.yaml
   ```

4. **Check the device** first. Nothing is sent:

   ```
   python ota.py send PlugPMG3 out/PlugPMG3-app-<date>.zip --ip <device IP> --dry-run
   ```

5. **Flash it** (the log goes to a file with `--log-file`):

   ```
   python ota.py send PlugPMG3 out/PlugPMG3-app-<date>.zip --ip <device IP> --log-file
   ```

`app.ota.bin` and `app.factory.bin` are the two files ESPHome compiles. `--dry-run` only checks the device and, for this
package, reads the update target slot. Command reference: [Commands](../commands.md).

`fetch` needs Shelly's update API to answer with a download URL for `PlugPMG3`. The profile's `update_id` is the app name found in the image; it is assumed, not confirmed, that the update API
uses the same name. If `fetch` fails with "No https 'url' in update API reply", get the official 2.0.1 package another way and give it to `build` with `--official <ZIP>`.

## What to expect

`send` shows these lines at the default log level, in this order:

| # | Log line | Meaning |
| --- | --- | --- |
| 1 | `Update target slot: 0 ...` | The slot check of `send`. Anything else: run `python ota.py restore PlugPMG3` first |
| 2 | `Device: The bootloader will be replaced ...` (raw log: `Boot: cur ... min ... update? 1`) | The installer will write ESPHome's bootloader. `WARNING: ESPHome's bootloader was NOT written` (`update? 0`) means it will not: build again with a higher `--boot-min-version` ([why](../bootloader-and-slots.md#is-the-new-bootloader-really-written-min_version)) |
| 3 | The progress (`Update: ... %`, one line that updates in place) up to 100 %, then `Done: update installed, the device confirmed it` | The device restarts into ESPHome |

Please report what you see, also when it works: [open a device report](https://github.com/oxynatOr/free-shelly-ota/issues/new?template=device-report.yml). The lines `Update target slot`,
`Boot: cur ... update?` and `Will write to slot` are the ones that matter, and whether the plug measures voltage, current and power afterwards.

## Notes for this device

- The profile sets `boot_min_version: 1.0.9`. The plug runs Shelly OS loader 1.0.3 (boot log), so the default (one patch above the official loader, 1.0.3) would be skipped by the
  installer, and later ESPHome OTAs would not take effect. Same cause as on the [H&T Gen3](HTG3.md) and the [Plug M Gen3](PlugMG3.md).
- No relay means nothing in the config switches a load. The button can only be a binary sensor.
- Check the app name (`PlugPMG3`) and the model (S3PL-30116EU) before you use this page: the Plug M Gen3 (`PlugMG3`, S3PL-30110EU) looks similar but has a relay and other partition sizes.

## 2.2.0 layout

> [!CAUTION]
> **Match the package to the firmware.** `send` refuses a package of this layout on firmware before 2.2.0-beta2 (`layouts:`, `--force` overrides; on a dev board such a forced package installed
> nothing). A package of the first layout on 2.2.0 only gets a warning (on a dev board with `PlugSG3` it ran).

> [!NOTE]
> **Confirmed on two real plugs** from stock 2.2.2 ([maleadt](https://github.com/maleadt), [#234](https://github.com/oxynatOr/free-shelly-ota/issues/234), 2026-12-27).
> Before, it had run on an ESP32-C3 dev board ([Dev board runs](../devkit-runs.md)).

Shelly's stable `2.2.0` for this device has a **different flash layout**. The `PlugPMG3` profile lists it under `layouts:`; `build` uses it when your partition table matches it. Each cell reads **start / size**.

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

1. **Fetch** the package: `python ota.py fetch PlugPMG3`
   - a device on older firmware: `python ota.py restore PlugPMG3` first, then `send PlugPMG3`
2. **Build against its table:** copy `partitions/PlugPMG3-stock-2.2.0.csv`, use it as `esp32: partitions:` in the ESPHome config and keep `CONFIG_PARTITION_TABLE_OFFSET: "0x10000"`.
3. **Then** `python ota.py build PlugPMG3 app.ota.bin --esphome-factory app.factory.bin --esphome-yaml app.yaml`, and `send PlugPMG3`.

## Way back

From ESPHome, [UART](../recovery-uart.md) and your flash backup are the way back.

> [!NOTE]
> `restore` is a reset, not a way back: while Shelly's firmware still runs, `python ota.py restore PlugPMG3` sends the official
> firmware again. Once ESPHome's bootloader runs, it gets no answer.

The steps of [Recovery over UART](../recovery-uart.md) were run on a Plus Plug S and a Plug M Gen3. For this plug the parts and addresses come from the official package's manifest and
`partitions/PlugPMG3-stock.csv`; the command below is derived from them and **has not been run on a Plug PM Gen3**. Addresses and the CSV are those of the first layout (before Shelly 2.2.0); for a 2.2.0 package take them from `partitions/PlugPMG3-stock-2.2.0.csv`. The only difference to the Plug M command is the file system, which sits at
`0x2a0000` here (`0x2c0000` on the Plug M):

```
esptool --chip esp32c3 --port COM4 --baud 460800 erase-region 0x14000 0xc000
esptool --chip esp32c3 --port COM4 --baud 460800 write-flash --flash-mode keep --flash-size keep --flash-freq keep 0x0 bootloader.bin 0x10000 partition-table.bin 0x11000 boot_state.bin 0x20000 PlugPMG3.bin 0x2a0000 fs.img
```

Do not write the `shelly` partition (`0x7f0000`): it holds the model name and the calibration of this plug, and no package contains it. A plug restored this way reports loader 1.0.3
afterwards, which is why the profile sets `boot_min_version: 1.0.9`.

---

> [!WARNING]
> - **Wipes Wi-Fi and settings.** ESPHome opens its own access point or joins the Wi-Fi from your config; if nothing comes up, power-cycle the device ([help](../troubleshooting.md#esphome-does-not-start-after-the-update)).
> - **No sure way back over the network** once ESPHome's bootloader runs: `restore` gets no answer, only UART always brings Shelly OS back ([Recovery over UART](../recovery-uart.md)). Take a flash backup first if you can.
> - **The config is yours.** The tool checks the package, not your ESPHome config: pins, relay and limits are your responsibility, and a wrong `ota:`, `api:` or Wi-Fi setting can leave the device unreachable (then only UART helps). Test the config on a dev board first.
> - **Flashed it? Tell us,** also when it worked: [open a device report](https://github.com/oxynatOr/free-shelly-ota/issues/new?template=device-report.yml).

[Bootloader and slots](../bootloader-and-slots.md) · [Troubleshooting](../troubleshooting.md) · [Recovery over UART](../recovery-uart.md)
