# Shelly 1PM (Gen1, SHSW-PM)

[← README](../../README.md) · [All devices](README.md) · [Research: Shelly Gen1](../research/gen1.md)

![State: flashed](https://img.shields.io/badge/state-flashed-yellow.svg?style=flat-square)
![Generation: 1](https://img.shields.io/badge/gen-1-lightgrey.svg?style=flat-square)
![Chip: ESP8266](https://img.shields.io/badge/chip-ESP8266-blue.svg?style=flat-square)
![Route: not in ota.py](https://img.shields.io/badge/route-not%20in%20ota.py-yellow.svg?style=flat-square)

[🧰 Facts](#facts) · [📍 Pins](#pins) · [🧪 Try it](#try-it) · [👀 Results](#results) · [⏳ Open](#still-open)

A relay with power metering and one switch input.

> [!NOTE]
> **🟡 ESPHome has run on a real 1PM, powered over UART** ([andrewagner86](https://github.com/andrewagner86), December 2026): install through the
> stock updater, `send`, `revert` and install again. The relay was not switched under mains.

> [!IMPORTANT]
> **Experimental: `ota.py gen1`.** There is no profile, so the Gen2 to Gen4 commands do not handle this device; see [the Gen1 guide](../../experimental/gen1/INSTALL.md) and [Research: Shelly Gen1](../research/gen1.md). The component and tools are in
> [`experimental/gen1`](https://github.com/oxynatOr/free-shelly-ota/tree/main/experimental/gen1) and are experimental.

## Facts

| Fact | Value |
| --- | --- |
| Model | SHSW-PM |
| Chip | ESP8266 |
| Flash | 2 MB (not confirmed on a real unit) |
| rBoot config sector | `0x1000` |
| Layout preset | `SHSW-PM-stock.csv` |

## Pins

**Not confirmed here.** From the [ESPHome device page for the Shelly 1PM](https://devices.esphome.io/devices/shelly-1pm/); facts only.

| Pin | Function |
| --- | --- |
| GPIO15 | relay |
| GPIO4 | switch input |
| GPIO0 | LED (inverted) |
| GPIO5 | power meter pulses (CF) |
| A0 | internal temperature (NTC) |

## Known from other projects

Collected from the [ESPHome device page](https://devices.esphome.io/devices/shelly-1pm/) and the [Tasmota template](https://templates.blakadder.com/shelly_1PM.html); not checked here.

> [!WARNING]
> - **The device's ground can be on the mains phase.** Never connect a serial adapter while mains is connected.
> - **Check the supply jumper before applying mains** (12 V position and mains destroys the device).
> - Do not connect sensors to the serial pins.
> - Cut the relay on over-temperature in your own configuration (the ESPHome page does at 70 °C); the test image does not.

- NTC for the temperature: B 3350, 10 kΩ at 25 °C, with a 32 kΩ resistor, downstream.
- The ESPHome page calibrates the power with a table of raw-to-watt points.

## Try it

Test image [`example-shelly1pm-test.yaml`](https://github.com/oxynatOr/free-shelly-ota/blob/main/experimental/gen1/example-shelly1pm-test.yaml): own Wi-Fi access point, a web page, the relay starts off. It builds with ESPHome 2026.10.0 (395,216 B of 425,984 B); it ran on the dev board (see Results), **not on a real device**. Steps and checklist: [TESTING.md](https://github.com/oxynatOr/free-shelly-ota/blob/main/experimental/gen1/TESTING.md), with `<model>` = `SHSW-PM` and `<name>` = `shelly1pm-test`. The meter is shown as raw pulses, not watts.

## Results

| Date | Where | What | Result |
| --- | --- | --- | --- |
| 2026-10-29/30 | ESP8266 dev board with this model's stock image | ESPHome with the OTA prototype through the stock updater (three packages, before the slot 1 fix) | ran from slot 0 |
| 2026-12-07 | ESP8266 dev board with this model's stock image (1.14.0) | this test image: one package through the stock updater, relay from the web page, `send`, `revert`, install again | all worked, from slot 1; nothing wired to the pins. The meter and temperature entries read nothing useful on the bare board (0 pulses, a nonsense temperature). |
| 2026-12-13 | real unit, powered over UART, stock 1.14.0, ESPHome 2026.11.3, [report](https://github.com/oxynatOr/free-shelly-ota/issues/195#issuecomment-7682541928) | package through the stock updater, `send`, `revert`, install again | all worked, from slot 1; a saved relay state and boot counter were kept |
| 2026-12-13 | same | `push` through the fallback network (`exclusive_ap: true`, `reboot_timeout: 0s`) | installed |
| 2026-12-14 | real 1PM on the stock of December 2019 with its older rBoot, [report](https://github.com/oxynatOr/free-shelly-ota/issues/195#issuecomment-7691973741) | the same package through that updater, `revert`, install again | all worked |

## Still open

- Relay and input under mains.
- A calibrated power reading and an over-temperature cut-off (the test image has neither).

---

> [!WARNING]
> - **The only sure way back is UART** with a full flash dump taken before. Never connect it while the device is on mains.
> - **Flashed it? Tell us,** also when it worked: [open a device report](https://github.com/oxynatOr/free-shelly-ota/issues/new?template=device-report.yml).

[Bootloader and slots](../bootloader-and-slots.md) · [Troubleshooting](../troubleshooting.md) · [Recovery over UART](../recovery-uart.md)
