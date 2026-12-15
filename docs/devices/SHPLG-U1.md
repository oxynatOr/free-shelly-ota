# Shelly Plug US (Gen1, SHPLG-U1)

[← README](../../README.md) · [All devices](README.md) · [Research: Shelly Gen1](../research/gen1.md)

![State: devkit tested](https://img.shields.io/badge/state-devkit%20tested-blueviolet.svg?style=flat-square)
![Generation: 1](https://img.shields.io/badge/gen-1-lightgrey.svg?style=flat-square)
![Chip: ESP8266](https://img.shields.io/badge/chip-ESP8266-blue.svg?style=flat-square)
![Route: not in ota.py](https://img.shields.io/badge/route-not%20in%20ota.py-yellow.svg?style=flat-square)

[🧰 Facts](#facts) · [📍 Pins](#pins) · [🧪 Try it](#try-it) · [👀 Results](#results) · [⏳ Open](#still-open)

A US plug with a relay, a button, two LEDs and power metering.

> [!NOTE]
> **🔬 Dev board only.** No real unit has been flashed. On a dev board with this model's stock image, install, update and the way back were run.

> [!IMPORTANT]
> **Experimental: `ota.py gen1`.** There is no profile, so the Gen2 to Gen4 commands do not handle this device; see [the Gen1 guide](../../experimental/gen1/INSTALL.md) and [Research: Shelly Gen1](../research/gen1.md). The component and tools are in
> [`experimental/gen1`](https://github.com/oxynatOr/free-shelly-ota/tree/main/experimental/gen1) and are experimental.

## Facts

| Fact | Value |
| --- | --- |
| Model | SHPLG-U1 |
| Chip | ESP8266 |
| Flash | 2 MB (not confirmed on a real unit) |
| rBoot config sector | `0x7000` |
| Layout preset | `SHPLG-U1-stock.csv` |

## Pins

**Not confirmed here.** From the [ESPHome device page for the Shelly Plug US](https://devices.esphome.io/devices/shelly-plug-us/); facts only.

| Pin | Function |
| --- | --- |
| GPIO4 | relay |
| GPIO13 | button (inverted) |
| GPIO0 / GPIO2 | red / blue LED (inverted) |
| GPIO5 | power meter pulses (CF) |
| GPIO12 | meter SEL |
| GPIO14 | meter CF1 (the source page says it returns junk) |
| A0 | possibly a temperature sensor, no values known |

## Known from other projects

Collected from the [ESPHome device page](https://devices.esphome.io/devices/shelly-plug-us/) and the [Tasmota template](https://templates.blakadder.com/shelly_plug_US.html); not checked here.

> [!WARNING]
> - Cut the relay on over-power in your own configuration.

- The ESPHome page found CF1 (GPIO14) not connected or returning junk, and errors in the Tasmota template.
- Meter values used there: current resistor 0.00290, voltage divider 940.

## Try it

Test image [`example-shellyplugus-test.yaml`](https://github.com/oxynatOr/free-shelly-ota/blob/main/experimental/gen1/example-shellyplugus-test.yaml): own Wi-Fi access point and a web page. It builds with ESPHome 2026.10.0 (389,936 B of 425,984 B) and ran on the dev board, **not on a real device**. Steps and checklist: [TESTING.md](https://github.com/oxynatOr/free-shelly-ota/blob/main/experimental/gen1/TESTING.md), with `<model>` = `SHPLG-U1` and `<name>` = `shellyplugus-test`. The meter is shown as raw pulses, not watts.

## Results

| Date | Where | What | Result |
| --- | --- | --- | --- |
| 2026-10-29/30 | ESP8266 dev board with this model's stock image | ESPHome with the OTA prototype through the stock updater (three packages, before the slot 1 fix) | ran from slot 0 |
| 2026-12-07 | ESP8266 dev board with this model's stock image (1.14.0) | this test image: one package through the stock updater, the relay switched from the web page, `send`, `revert`, install again | all worked, from slot 1; nothing wired to the pins. |

## Still open

- Everything on a real device: first start, power cycles, `send`, `revert`.
- Relay, button, LEDs and meter pulses.
- A calibrated power reading.

---

> [!WARNING]
> - **The only sure way back is UART** with a full flash dump taken before. Never connect it while the device is on mains.
> - **Flashed it? Tell us,** also when it worked: [open a device report](https://github.com/oxynatOr/free-shelly-ota/issues/new?template=device-report.yml).

[Bootloader and slots](../bootloader-and-slots.md) · [Troubleshooting](../troubleshooting.md) · [Recovery over UART](../recovery-uart.md)
