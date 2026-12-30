# Plus Plug UK (Gen2)

[← README](../../README.md) · [All devices](README.md) · [Commands](../commands.md)

![State: DevKit-tested](https://img.shields.io/badge/state-devkit%20tested-blueviolet.svg?style=flat-square)
![Generation: 2](https://img.shields.io/badge/gen-2-lightgrey.svg?style=flat-square)
![Chip: ESP32](https://img.shields.io/badge/chip-ESP32-blue.svg?style=flat-square)

[🧰 Before you start](#before-you-start) · [⚙️ Config](#esphome-config) · [📍 Pins](#pins) · [⚡ Flash it](#flash-it) · [👀 What to expect](#what-to-expect) · [↩️ Way back](#way-back)

The UK plug with the relay and power metering. 80 MHz flash frequency, like the [Plus Plug S](PlusPlugS.md).

## At a glance

| Fact | Value |
| --- | --- |
| **State** | 🔬 DevKit-tested |
| **Profile** | `PlusPlugUK` |
| **Package** | 2.0.3 |
| **Partition table** | **`0x8000`** (ESP-IDF default), app slot `0x190000` |
| **Bootloader address** | `0x1000` |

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
python ota.py fetch PlusPlugUK
python ota.py build PlusPlugUK app.ota.bin --esphome-factory app.factory.bin --esphome-yaml app.yaml
python ota.py send PlusPlugUK out/PlusPlugUK-app-<date>.zip --ip <device IP>
```

## ESPHome config

> [!IMPORTANT]
> `build` refuses a config without Shelly's partition table. Copy `partitions/PlusPlugUK-stock.csv` from this repository next to your
> YAML and keep `CONFIG_PARTITION_TABLE_OFFSET: "0x8000"`.

```yaml
esp32:
  variant: ESP32
  board: esp32dev
  flash_size: 4MB
  partitions: PlusPlugUK-stock.csv    # copy from partitions/ in this repository
  framework:
    type: esp-idf
    sdkconfig_options:
      CONFIG_PARTITION_TABLE_OFFSET: "0x8000"
      CONFIG_ESPTOOLPY_FLASHFREQ_80M: "y"   # without it `build` refuses: the bootloader header says 80 MHz
    advanced:
      enable_ota_rollback: false

ota:
  - platform: esphome
    allow_partition_access: true
```

## Pins

Not checked here. From [devices.esphome.io#2070](https://github.com/esphome/devices.esphome.io/pull/2070) by [emilcarr](https://github.com/emilcarr), which names
[pdw's teardown](https://community.home-assistant.io/t/shelly-plus-plug-uk-teardown-and-pin-outs/648541) as its source. The Tasmota template has the same relay, button,
meter and LED pins, without the LED colours and the NTC.

| Function | Pin | Status |
| --- | --- | --- |
| Relay | GPIO32 | ![not confirmed](../assets/badges/pin-not-confirmed.svg) |
| Button (pull-up, inverted) | GPIO4 | ![not confirmed](../assets/badges/pin-not-confirmed.svg) |
| BL0937: CF / CF1 / SEL (SEL inverted) | GPIO33 / GPIO25 / GPIO27 | ![not confirmed](../assets/badges/pin-not-confirmed.svg) |
| LED ring: red / green / blue | GPIO12 / GPIO26 / GPIO14 | ![not confirmed](../assets/badges/pin-not-confirmed.svg) |
| Internal temperature (NTC, 10 kOhm) | GPIO34 | ![not confirmed](../assets/badges/pin-not-confirmed.svg) |

> [!WARNING]
> Not the pins of the [Plus Plug S](PlusPlugS.md): GPIO4 is the button here and the relay there. A Plus Plug S config does not fit this plug.

## Flash it

1. **Install the requirements** (once):

   ```
   pip install -r requirements.txt
   ```

2. **Fetch** the official package:

   ```
   python ota.py fetch PlusPlugUK
   ```

3. **Build:** put your app into it; the ZIP goes to `out/`:

   ```
   python ota.py build PlusPlugUK app.ota.bin --esphome-factory app.factory.bin --esphome-yaml app.yaml
   ```

4. **Check the device** first. Nothing is sent:

   ```
   python ota.py send PlusPlugUK out/PlusPlugUK-app-<date>.zip --ip <device IP> --dry-run
   ```

5. **Flash it** (the log goes to a file with `--log-file`):

   ```
   python ota.py send PlusPlugUK out/PlusPlugUK-app-<date>.zip --ip <device IP> --log-file
   ```

`app.ota.bin` and `app.factory.bin` are the two files ESPHome compiles. `--dry-run` only checks the device and, for this
package, reads the update target slot. Command reference: [Commands](../commands.md).

## What to expect

`send` shows these lines at the default log level, in this order:

| # | Log line | Meaning |
| --- | --- | --- |
| 1 | `Update target slot: 0 ...` | The slot check of `send`. Anything else: run `python ota.py restore PlusPlugUK` first |
| 2 | `Device: The bootloader will be replaced ...` (raw log: `Boot: cur ... min ... update? 1`) | The installer will write ESPHome's bootloader. `WARNING: ESPHome's bootloader was NOT written` (`update? 0`) means it will not: build again with a higher `--boot-min-version` ([why](../bootloader-and-slots.md#is-the-new-bootloader-really-written-min_version)) |
| 3 | The progress (`Update: ... %`, one line that updates in place) up to 100 %, then `Done: update installed, the device confirmed it` | The device restarts into ESPHome |

## Notes for this device

**Dev board only.** The OTA ran through on an ESP32 dev board with the DevKit image (2026-10-30, row in [Dev board runs](../devkit-runs.md)); no real device has been flashed. The board has no relay, meter or button, so nothing of the device's function is checked.

**Pins.** From other projects, see [Pins](#pins). No stock dump of this device has been analysed here.

**Bootloader `min_version`.** The official package carries Shelly OS loader 1.0.2. The profile sets `boot_min_version: 1.0.9`, the
default of the newer profiles, because a unit that Shelly has already updated can report 1.0.3 and would then skip a package with
1.0.3. The loader of a real Plus Plug UK has not been seen yet.

**The slot.** The Plus Plug S, a device of the same generation, first received the app in slot 1 and needed `restore` once; `send` checks
the target slot for you ([why](../bootloader-and-slots.md#the-app-must-land-in-slot-0)).

Please report the file written by `--log-file`, especially the lines `Update target slot`, `Boot: cur ... update?` and `Will write to slot`.

## Way back

From ESPHome, [UART](../recovery-uart.md) and your flash backup are the way back.

> [!NOTE]
> `restore` is a reset, not a way back: while Shelly's firmware still runs, `python ota.py restore PlusPlugUK` sends the official
> firmware again. Once ESPHome's bootloader runs, it gets no answer.

---

> [!WARNING]
> - **Wipes Wi-Fi and settings.** ESPHome opens its own access point or joins the Wi-Fi from your config; if nothing comes up, power-cycle the device ([help](../troubleshooting.md#esphome-does-not-start-after-the-update)).
> - **No sure way back over the network** once ESPHome's bootloader runs: `restore` gets no answer, only UART always brings Shelly OS back ([Recovery over UART](../recovery-uart.md)). Take a flash backup first.
> - **The config is yours.** The tool checks the package, not your ESPHome config: pins, relay and limits are your responsibility, and a wrong `ota:`, `api:` or Wi-Fi setting can leave the device unreachable (then only UART helps). Test the config on a dev board first.
> - **Flashed it? Tell us,** also when it worked: [open a device report](https://github.com/oxynatOr/free-shelly-ota/issues/new?template=device-report.yml).

[Bootloader and slots](../bootloader-and-slots.md) · [Troubleshooting](../troubleshooting.md) · [Recovery over UART](../recovery-uart.md)
