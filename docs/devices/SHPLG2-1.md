# Shelly Plug (SHPLG2-1) (Gen1, SHPLG2-1)

[← README](../../README.md) · [All devices](README.md) · [Research: Shelly Gen1](../research/gen1.md)

![State: devkit tested](https://img.shields.io/badge/state-devkit%20tested-blueviolet.svg?style=flat-square)
![Generation: 1](https://img.shields.io/badge/gen-1-lightgrey.svg?style=flat-square)
![Chip: ESP8266](https://img.shields.io/badge/chip-ESP8266-blue.svg?style=flat-square)
![Route: not in ota.py](https://img.shields.io/badge/route-not%20in%20ota.py-yellow.svg?style=flat-square)

[🧰 Facts](#facts) · [📍 Pins](#pins) · [🧪 Try it](#try-it) · [👀 Results](#results) · [⏳ Open](#still-open)

A plug with a relay, a button, three-colour LED and power metering.

> [!NOTE]
> **🔬 Dev board only.** No real unit has been flashed. On a dev board with this model's stock image, install, update and the way back were run.

> [!IMPORTANT]
> **Experimental: `ota.py gen1`.** There is no profile, so the Gen2 to Gen4 commands do not handle this device; see [the Gen1 guide](../../experimental/gen1/INSTALL.md) and [Research: Shelly Gen1](../research/gen1.md). The component and tools are in
> [`experimental/gen1`](https://github.com/oxynatOr/free-shelly-ota/tree/main/experimental/gen1) and are experimental.

## Facts

| Fact | Value |
| --- | --- |
| Model | SHPLG2-1 |
| Chip | ESP8266 |
| Flash | 4 MB (from the package layout, not confirmed on a real unit) |
| rBoot config sector | `0x7000` |
| Layout preset | `SHPLG2-1-stock.csv` |
| App slots | `0x100000` and `0x200000` |

## Pins

**Not confirmed here.** From the [ESPHome device page](https://devices.esphome.io/devices/shelly-plug2/) and the [Tasmota template](https://templates.blakadder.com/shelly_plug.html).

| Pin | Function |
| --- | --- |
| GPIO12 | relay (and its LED) |
| GPIO4 | button |
| GPIO13 / GPIO14 / GPIO16 | green / red / blue LED |
| GPIO5 | power meter pulses (CF); SEL and CF1 are not connected |

## Known from other projects

Collected from the [Tasmota template](https://templates.blakadder.com/shelly_plug.html); not checked here.

- The three-colour LED: GPIO13 green, GPIO14 red, GPIO16 blue.

## Try it

Test image [`example-shellyplug2-test.yaml`](https://github.com/oxynatOr/free-shelly-ota/blob/main/experimental/gen1/example-shellyplug2-test.yaml): own Wi-Fi access point and a web page. It builds with ESPHome 2026.10.0 (389,696 B of 425,984 B). It ran on the dev board, **not on a real device**. Steps and checklist: [TESTING.md](https://github.com/oxynatOr/free-shelly-ota/blob/main/experimental/gen1/TESTING.md), with `<model>` = `SHPLG2-1` and `<name>` = `shellyplug2-test`. The meter is shown as raw pulses.

## Results

| Date | Where | What | Result |
| --- | --- | --- | --- |
| 2026-12-08 | ESP8266 dev board with this model's stock image (1.14.0) | this test image: one package through the stock updater, an output switched from the web page, `send`, `revert`, install again | all worked, from slot 1; nothing wired to the pins |
| 2026-12-14 | same board, ESPHome 2026.11.3 | the same test image with ESPHome in slot 1 (`0x200000`) and in slot 0 (`0x100000`): install through the stock updater, `send`, reset, `revert`, install again | all worked in both slots, no crash |

## Still open

- Everything on a real device: install, power cycles, `send`, `revert`.
- Relay, button, LEDs and meter.

---

> [!WARNING]
> - **The only sure way back is UART** with a full flash dump taken before. Never connect it while the device is on mains.
> - **Flashed it? Tell us,** also when it worked: [open a device report](https://github.com/oxynatOr/free-shelly-ota/issues/new?template=device-report.yml).

[Bootloader and slots](../bootloader-and-slots.md) · [Troubleshooting](../troubleshooting.md) · [Recovery over UART](../recovery-uart.md)
