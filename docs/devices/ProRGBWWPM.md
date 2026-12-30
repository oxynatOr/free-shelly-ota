# Pro RGBWW PM (Gen2)

[← README](../../README.md) · [All devices](README.md) · [Commands](../commands.md)

![State: never flashed](https://img.shields.io/badge/state-never%20flashed-lightgrey.svg?style=flat-square)
![State of the 2.2.0 layout: never flashed](https://img.shields.io/badge/state-never%20flashed-lightgrey.svg?style=flat-square)
![Generation: 2](https://img.shields.io/badge/gen-2-lightgrey.svg?style=flat-square)
![Chip: ESP32](https://img.shields.io/badge/chip-ESP32-blue.svg?style=flat-square)

[🧰 Before you start](#before-you-start) · [⚙️ Config](#esphome-config) · [📍 Pins](#pins) · [⚡ Flash it](#flash-it) · [👀 What to expect](#what-to-expect) · [↩️ Way back](#way-back)

DIN rail LED controller with five PWM outputs and power metering. 80 MHz flash frequency, like the [Plus Plug S](PlusPlugS.md).

## At a glance

| Fact | Value |
| --- | --- |
| **State** | ⚪ never flashed |
| **Profile** | `ProRGBWWPM` (both flash layouts, see [2.2.0 layout](#220-layout)) |
| **Package** | 2.0.3; for the [second layout](#220-layout): 2.2.0 |
| **Partition table** | **`0x8000`** (ESP-IDF default), app slot `0x200000` before Shelly 2.2.0, `0x300000` from 2.2.0 |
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
python ota.py fetch ProRGBWWPM
python ota.py build ProRGBWWPM app.ota.bin --esphome-factory app.factory.bin --esphome-yaml app.yaml
python ota.py send ProRGBWWPM out/ProRGBWWPM-app-<date>.zip --ip <device IP>
```

## ESPHome config

> [!IMPORTANT]
> `build` refuses a config without Shelly's partition table. Copy `partitions/ProRGBWWPM-stock.csv` from this repository next to your
> YAML and keep `CONFIG_PARTITION_TABLE_OFFSET: "0x8000"`.
>
> **On Shelly 2.2.0 or later** copy `partitions/ProRGBWWPM-stock-2.2.0.csv` instead and use that name under `partitions:` ([2.2.0 layout](#220-layout)).

```yaml
esp32:
  variant: ESP32
  board: esp32dev
  flash_size: 8MB
  partitions: ProRGBWWPM-stock.csv    # copy from partitions/ in this repository; Shelly 2.2.0+: ProRGBWWPM-stock-2.2.0.csv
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

Not checked here. Measured by [valachbastl](https://github.com/valachbastl) on one unit running ESPHome
([devices.esphome.io#2129](https://github.com/esphome/devices.esphome.io/issues/2129)), written up in [devices.esphome.io#2169](https://github.com/esphome/devices.esphome.io/pull/2169). The PWM5, LED and Ethernet pins were read from the
stock firmware first and then confirmed on that unit.

| Function | Pin |
| --- | --- |
| PWM 1 to 5 | GPIO13, GPIO12, GPIO14, GPIO16, GPIO15 |
| Multiplexer select S0 / S1 | GPIO0 / GPIO2 |
| Multiplexed inputs (table below) | GPIO36, GPIO37, GPIO38, GPIO39 |
| Reset button | GPIO35 |
| Front panel LEDs (74HC595 shift register): data / clock / latch | GPIO33 / GPIO32 / GPIO4 |
| Ethernet (LAN8720, PHY address 0): MDC / MDIO / clock output / PHY reset | GPIO23 / GPIO18 / GPIO17 / GPIO5 |
| Pro Modbus Add-on (UART0 to RS485): TX / RX / transmit while low | GPIO1 / GPIO3 / GPIO0 |

> [!WARNING]
> **PWM5 is GPIO15.** The ESPHome device page said GPIO17 when this was written (2026-12-29); that is the Ethernet clock output.

SW1 to SW5, the channel currents, the two NTCs and the supply voltage share four pins through two 4052 multiplexers:

| Pin | S0=0, S1=0 | S0=0, S1=1 | S0=1, S1=0 | S0=1, S1=1 |
| --- | --- | --- | --- | --- |
| GPIO36 | channel 3 current | SW1 | SW4 | channel 4 current |
| GPIO37 | channel 2 current | SW2 | unknown | NTC 1 |
| GPIO38 | channel 1 current | SW3 | unknown | NTC 2 |
| GPIO39 | channel 5 current | SW5 | reads 0 | supply voltage |

- **LEDs:** bit 0 is the Out LED (active high); bits 2, 3 and 4 are the Wi-Fi LED in blue, green and red (active low).
- **Modbus Add-on:** set `baud_rate: 0` for the logger. GPIO0 is also S0, so with the add-on only the S0=1 columns can be read, while the bus is idle.
- **PWM frequency:** that unit was audible at 1 kHz and silent at 16 kHz.

## Flash it

1. **Install the requirements** (once):

   ```
   pip install -r requirements.txt
   ```

2. **Fetch** the official package:

   ```
   python ota.py fetch ProRGBWWPM
   ```

3. **Build:** put your app into it; the ZIP goes to `out/`:

   ```
   python ota.py build ProRGBWWPM app.ota.bin --esphome-factory app.factory.bin --esphome-yaml app.yaml
   ```

4. **Check the device** first. Nothing is sent:

   ```
   python ota.py send ProRGBWWPM out/ProRGBWWPM-app-<date>.zip --ip <device IP> --dry-run
   ```

5. **Flash it** (the log goes to a file with `--log-file`):

   ```
   python ota.py send ProRGBWWPM out/ProRGBWWPM-app-<date>.zip --ip <device IP> --log-file
   ```

`app.ota.bin` and `app.factory.bin` are the two files ESPHome compiles. `--dry-run` only checks the device and, for this
package, reads the update target slot. Command reference: [Commands](../commands.md).

## What to expect

`send` shows these lines at the default log level, in this order:

| # | Log line | Meaning |
| --- | --- | --- |
| 1 | `Update target slot: 0 ...` | The slot check of `send`. Anything else: run `python ota.py restore ProRGBWWPM` first |
| 2 | `Device: The bootloader will be replaced ...` (raw log: `Boot: cur ... min ... update? 1`) | The installer will write ESPHome's bootloader. `WARNING: ESPHome's bootloader was NOT written` (`update? 0`) means it will not: build again with a higher `--boot-min-version` ([why](../bootloader-and-slots.md#is-the-new-bootloader-really-written-min_version)) |
| 3 | The progress (`Update: ... %`, one line that updates in place) up to 100 %, then `Done: update installed, the device confirmed it` | The device restarts into ESPHome |

## Notes for this device

**Not tried on a device.** The profile is made from Shelly's package for the app name `ProRGBWWPM`; nobody has flashed it yet. The stock partition tables are in `partitions/ProRGBWWPM-stock.csv` (before 2.2.0) and `partitions/ProRGBWWPM-stock-2.2.0.csv`. The DevKit image `python ota.py devkit ProRGBWWPM` takes the layout of the newest cached package, but it has not been run on a dev board either (so the state stays ⚪, see [DevKit](../devkit.md)).

**Pins.** From one unit of another project's reporter, see [Pins](#pins). No stock dump of this device has been analysed here.

**Bootloader `min_version`.** The official package carries Shelly OS loader 1.0.2. The profile sets `boot_min_version: 1.0.9`, the
default of the newer profiles, because a unit that Shelly has already updated can report 1.0.3 and would then skip a package with
1.0.3. The loader of a real Pro RGBWW PM has not been seen yet.

**The slot.** The Plus Plug S, a device of the same generation, first received the app in slot 1 and needed `restore` once; `send` checks
the target slot for you ([why](../bootloader-and-slots.md#the-app-must-land-in-slot-0)).

Please report the file written by `--log-file`, especially the lines `Update target slot`, `Boot: cur ... update?` and `Will write to slot`.

## 2.2.0 layout

> [!CAUTION]
> **Match the package to the firmware.** `send` refuses a package of the 2.2.0 layout on firmware before 2.2.0 (`layouts:`,
> `--force` overrides; on a dev board such a forced package installed nothing). A package of the first layout on 2.2.0 only gets a
> warning (on a dev board with `PlugSG3` it ran).

> [!NOTE]
> **Untested:** read from the official 2.2.0 package; nobody has flashed a package for this layout yet.

Shelly's stable `2.2.0` for this device has a **different flash layout**. The `ProRGBWWPM` profile lists it under `layouts:`; `build` uses
it when your partition table matches it. Each cell reads **start / size**.

| Shelly firmware | `app_0` | `app_1` | `fs_0` / `fs_1` |
| --- | --- | --- | --- |
| before 2.2.0 | `0x10000` / `0x200000` | `0x290000` / `0x200000` | `0x210000` / `0x490000`, `0x80000` each |
| 2.2.0 and later | `0x10000` / `0x300000` | `0x3f0000` / `0x300000` | `0x310000` / `0x6f0000`, `0xe0000` each |

- **Moves:**
  - the app slots grow from `0x200000` to `0x300000`, the file systems from `0x80000` to `0xe0000`
  - slot 1 and the file systems move with them
  - `aux` is gone, `scratch` (`0x7d0000`) is new
- **Stays:**
  - the partition table at `0x8000`
  - `otadata` and `nvs`
  - `shelly` (`0x7fc000`)

To use the 2.2.0 layout:

1. **Fetch** the package: `python ota.py fetch ProRGBWWPM`
   - a device on older firmware: `python ota.py restore ProRGBWWPM` first, then `send ProRGBWWPM`
2. **Build against its table:** copy `partitions/ProRGBWWPM-stock-2.2.0.csv`, use it as `esp32: partitions:` in the ESPHome config and keep
   `CONFIG_PARTITION_TABLE_OFFSET: "0x8000"`
3. **Then** `python ota.py build ProRGBWWPM app.ota.bin --esphome-factory app.factory.bin --esphome-yaml app.yaml`, and `send ProRGBWWPM`.

## Way back

From ESPHome, [UART](../recovery-uart.md) and your flash backup are the way back.

> [!NOTE]
> `restore` is a reset, not a way back: while Shelly's firmware still runs, `python ota.py restore ProRGBWWPM` sends the official
> firmware again. Once ESPHome's bootloader runs, it gets no answer.

---

> [!WARNING]
> - **Wipes Wi-Fi and settings.** ESPHome opens its own access point or joins the Wi-Fi from your config; if nothing comes up, power-cycle the device ([help](../troubleshooting.md#esphome-does-not-start-after-the-update)).
> - **No sure way back over the network** once ESPHome's bootloader runs: `restore` gets no answer, only UART always brings Shelly OS back ([Recovery over UART](../recovery-uart.md)). Take a flash backup first.
> - **The config is yours.** The tool checks the package, not your ESPHome config: pins, relay and limits are your responsibility, and a wrong `ota:`, `api:` or Wi-Fi setting can leave the device unreachable (then only UART helps). Test the config on a dev board first.
> - **Flashed it? Tell us,** also when it worked: [open a device report](https://github.com/oxynatOr/free-shelly-ota/issues/new?template=device-report.yml).

[Bootloader and slots](../bootloader-and-slots.md) · [Troubleshooting](../troubleshooting.md) · [Recovery over UART](../recovery-uart.md)
