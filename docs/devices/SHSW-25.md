# Shelly 2.5 (Gen1, SHSW-25)

[← README](../../README.md) · [All devices](README.md) · [Research: Shelly Gen1](../research/gen1.md)

![State: devkit tested](https://img.shields.io/badge/state-devkit%20tested-blueviolet.svg?style=flat-square)
![Generation: 1](https://img.shields.io/badge/gen-1-lightgrey.svg?style=flat-square)
![Chip: ESP8266](https://img.shields.io/badge/chip-ESP8266-blue.svg?style=flat-square)
![Route: not in ota.py](https://img.shields.io/badge/route-not%20in%20ota.py-yellow.svg?style=flat-square)

[🧰 Facts](#facts) · [📍 Pins](#pins) · [📦 Install](#install) · [👀 Results](#results) · [⏳ Open](#still-open) · [↩️ Way back](#way-back)

A two-channel relay (or one roller shutter) with power metering.

> [!NOTE]
> **🔬 ESPHome has not run on a real 2.5.** It went through Shelly's updater on an ESP8266 dev board carrying this model's stock image.
> On a real 2.5 an owner ran their own Arduino firmware, with the same flash route and the same slot 1 fix, see [Results](#results).
> Relays, inputs and the meter have not been tried by anyone here.

> [!IMPORTANT]
> **`ota.py` does not handle this device.** There is no profile: Gen1 has no ESP-IDF partition table and no RPC update, see
> [Research: Shelly Gen1](../research/gen1.md). The component and tools are in [`experimental/gen1`](https://github.com/oxynatOr/free-shelly-ota/tree/main/experimental/gen1) and are experimental.

## Facts

| Fact | Value |
| --- | --- |
| Model | SHSW-25 |
| Chip | ESP8266 |
| Flash | 2 MB (an owner read `0x200000` bytes from a real unit) |
| Stock firmware | 1.14.1 on the reported unit |
| Bootloader | rBoot, config sector at `0x1000` |
| Layout | see the table below, from the package's `manifest.json` |

| Part | Address | Size |
| --- | --- | --- |
| rBoot | `0x0` | `0x1000` |
| rBoot config | `0x1000` | `0x1000` |
| **Slot 0** | `0x8000` | `0xB3000` |
| file system 0 | `0xBB000` | `0x40000` |
| ESPHome preferences, EEPROM, RF calibration (not in the manifest, set by `gen1_ota`) | `0xFB000` | `0x3000` |
| **Slot 1** | `0x108000` | `0xB3000` |
| file system 1 | `0x1BB000` | `0x40000` |
| RF calibration of the stock | `0x1FB000` | `0x1000` |
| system parameters | `0x1FC000` | `0x1000` |

An ESPHome image has to fit in 425,984 B (`0x68000`, so that an update can be staged next to it).

## Pins

**Not confirmed here.** The pins are the ones on the [ESPHome device page for the Shelly 2.5](https://devices.esphome.io/devices/shelly-25/)
(Anaro, [Datux](https://github.com/dtx3k), [gieljnssns](https://github.com/gieljnssns)); facts only, that page's configuration is not copied.

| Pin | Function |
| --- | --- |
| GPIO4 | relay 1 |
| GPIO15 | relay 2 |
| GPIO13 | switch input 1 |
| GPIO5 | switch input 2 |
| GPIO2 | button |
| GPIO0 | LED |
| GPIO12 / GPIO14 | I²C SDA / SCL to the ADE7953 power meter |
| GPIO16 | ADE7953 interrupt |
| A0 | internal temperature (NTC) |

## Known from other projects

Collected from the [ESPHome device page](https://devices.esphome.io/devices/shelly-25/) and the [Tasmota template](https://templates.blakadder.com/shelly_25.html); not checked here.

> [!WARNING]
> - **Always set the meter's interrupt pin (`irq_pin: GPIO16`)** in a configuration with the ADE7953: the sources warn that the device can overheat otherwise.
> - Cut both relays on over-temperature and over-power in your own configuration.
> - **With a roller shutter, interlock the two relays.** Both on at once can damage the motor.

- Meter channels are swapped against the relays (channel 1 is B, channel 2 is A); the power of channel B reads negative.
- NTC: B 3350, 10 kΩ at 25 °C, with a 32 kΩ resistor, downstream.

## Install

Test image [`example-shelly25-test.yaml`](https://github.com/oxynatOr/free-shelly-ota/blob/main/experimental/gen1/example-shelly25-test.yaml): own Wi-Fi access point and a web page. It builds with ESPHome 2026.10.0 (399,008 B of 425,984 B). It ran on the dev board, **not on a real device**. Steps and checklist: [TESTING.md](https://github.com/oxynatOr/free-shelly-ota/blob/main/experimental/gen1/TESTING.md), with `<model>` = `SHSW-25` and `<name>` = `shelly25-test`. It sets the meter's interrupt pin and interlocks the relays; the meter values are uncalibrated.

The route is Shelly's own updater (`/ota?url=`) with a package that holds your ESPHome image. Your own configuration needs this block:

```yaml
gen1_ota:
  password: !secret gen1_ota_password
  partitions: SHSW-25-stock.csv
```

- One update through the stock updater is enough: the image runs from whichever slot it lands in (the `Cache_Read_Enable` wrap).
- **Put your Wi-Fi into the config before you install.** ESPHome does not take over the stock's Wi-Fi.
- The flash header must say 2 MB, otherwise `gen1_ota` refuses updates (`ERR flashsize`) and only UART helps.

## Results

| Date | Where | What | Result |
| --- | --- | --- | --- |
| 2026-10-29/30 | ESP8266 dev board with the 2.5 stock image | ESPHome through the stock updater (three packages, before the slot 1 fix) | ran from slot 0 |
| 2026-12-07 | real Shelly 2.5, owner's own Arduino firmware (**not ESPHome**), [report](https://github.com/oxynatOr/free-shelly-ota/issues/47#issuecomment-7477107925) | one package through the stock updater, stock in slot 0 | runs from slot 1: starts, confirms, writes flash |
| 2026-12-07 | same | stock in slot 1, same image | runs from slot 0 |
| 2026-12-07 | same | way back over the network (does what `revert` does, byte 9 cleared) and install again | worked from both slots, more than five times; the stock kept its settings and Wi-Fi |
| 2026-12-07 | same | full flash read after several stock runs | `0xFB000-0x103FFF` empty: the stock had not written where ESPHome keeps preferences, EEPROM and RF calibration |
| 2026-12-08 | ESP8266 dev board with the 2.5 stock image | the test image: one package through the stock updater, a relay switched from the web page, `send`, `revert`, install again | all worked, from slot 1 |

Reported by [andrewagner86](https://github.com/andrewagner86), who also found the cause of the slot 1 crash and wrote the fix.

## Still open

- ESPHome itself on a real 2.5, and with it saved preferences and `send` from slot 1.
- Relays, inputs, button, LED, meter and temperature (the reported unit was powered over a UART adapter).
- A factory reset of the stock, and whether it writes into the area ESPHome uses.

## Way back

Shelly's firmware stays in the other slot. If a new image does not confirm its boot, rBoot starts the other slot again, and
`gen1_ota.py revert` switches back on purpose. A UART adapter is the last resort; the command for a 2.5 is in the
[`experimental/gen1` README](https://github.com/oxynatOr/free-shelly-ota/tree/main/experimental/gen1#use).

---

> [!WARNING]
> - **Never connect a UART adapter while the device is on mains.**
> - **Take a full flash dump first** (it holds your Wi-Fi data, keep it private).
> - **Flashed it? Tell us,** also when it worked: [open a device report](https://github.com/oxynatOr/free-shelly-ota/issues/new?template=device-report.yml).

[Bootloader and slots](../bootloader-and-slots.md) · [Troubleshooting](../troubleshooting.md) · [Recovery over UART](../recovery-uart.md)
