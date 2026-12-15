# Shelly RGBW2 (Gen1, SHRGBW2)

[← README](../../README.md) · [All devices](README.md) · [Research: Shelly Gen1](../research/gen1.md)

![State: devkit tested](https://img.shields.io/badge/state-devkit%20tested-blueviolet.svg?style=flat-square)
![Generation: 1](https://img.shields.io/badge/gen-1-lightgrey.svg?style=flat-square)
![Chip: ESP8266](https://img.shields.io/badge/chip-ESP8266-blue.svg?style=flat-square)
![Route: not in ota.py](https://img.shields.io/badge/route-not%20in%20ota.py-yellow.svg?style=flat-square)

[🧰 Facts](#facts) · [📍 Pins](#pins) · [🧪 Try it](#try-it) · [👀 Results](#results) · [⏳ Open](#still-open)

A controller for LED strips with four channels and one switch input.

> [!NOTE]
> **🔬 Dev board only.** No real unit has been flashed. On a dev board with this model's stock image, install, update and the way back were run.

> [!IMPORTANT]
> **Experimental: `ota.py gen1`.** There is no profile, so the Gen2 to Gen4 commands do not handle this device; see [the Gen1 guide](../../experimental/gen1/INSTALL.md) and [Research: Shelly Gen1](../research/gen1.md). The component and tools are in
> [`experimental/gen1`](https://github.com/oxynatOr/free-shelly-ota/tree/main/experimental/gen1) and are experimental.

## Facts

| Fact | Value |
| --- | --- |
| Model | SHRGBW2 |
| Chip | ESP8266 |
| Flash | 2 MB (not confirmed on a real unit) |
| rBoot config sector | `0x7000` |
| Layout preset | `SHRGBW2-stock.csv` |

## Pins

**Not confirmed here.** From the [ESPHome device page for the Shelly RGBW2](https://devices.esphome.io/devices/shelly-rgbw2/); facts only.

| Pin | Function |
| --- | --- |
| GPIO12 | red |
| GPIO15 | green |
| GPIO14 | blue |
| GPIO4 | white |
| GPIO5 | switch input |
| GPIO2 | link LED |
| A0 | current monitor |

## Known from other projects

Collected from the [ESPHome device page](https://devices.esphome.io/devices/shelly-rgbw2/) and the [Tasmota template](https://templates.blakadder.com/shelly_RGBW2.html); not checked here.

> [!WARNING]
> - With mains through the supplied adapter the switch input can flicker; a 2.2 µF capacitor on the adapter steadies it.

- The input is on GPIO5.
- As two warm/cold-white lamps: light 1 uses GPIO15 (cold) and GPIO4 (warm), light 2 GPIO12 (cold) and GPIO14 (warm).

## Try it

Test image [`example-shellyrgbw2-test.yaml`](https://github.com/oxynatOr/free-shelly-ota/blob/main/experimental/gen1/example-shellyrgbw2-test.yaml): own Wi-Fi access point and a web page. It builds with ESPHome 2026.10.0 (407,296 B of 425,984 B) and ran on the dev board, **not on a real device**. Steps and checklist: [TESTING.md](https://github.com/oxynatOr/free-shelly-ota/blob/main/experimental/gen1/TESTING.md), with `<model>` = `SHRGBW2` and `<name>` = `shellyrgbw2-test`. Each channel is capped at 50 %.

## Results

| Date | Where | What | Result |
| --- | --- | --- | --- |
| 2026-10-29/30 | ESP8266 dev board with this model's stock image | ESPHome with the OTA prototype through the stock updater (three packages, before the slot 1 fix) | ran from slot 0 |
| 2026-12-07 | ESP8266 dev board with this model's stock image (1.14.0) | this test image: one package through the stock updater, a channel switched from the web page, `send`, `revert`, install again | all worked, from slot 1; nothing wired to the pins. |

## Still open

- Everything on a real device: first start, power cycles, `send`, `revert`.
- The four channels (which colour comes on) and the input.
- The current monitor.

---

> [!WARNING]
> - **The only sure way back is UART** with a full flash dump taken before. Never connect it while the device is on mains.
> - **Flashed it? Tell us,** also when it worked: [open a device report](https://github.com/oxynatOr/free-shelly-ota/issues/new?template=device-report.yml).

[Bootloader and slots](../bootloader-and-slots.md) · [Troubleshooting](../troubleshooting.md) · [Recovery over UART](../recovery-uart.md)
