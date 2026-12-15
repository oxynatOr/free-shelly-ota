# Shelly Uni (Gen1, SHUNI-1)

[← README](../../README.md) · [All devices](README.md) · [Research: Shelly Gen1](../research/gen1.md)

![State: devkit tested](https://img.shields.io/badge/state-devkit%20tested-blueviolet.svg?style=flat-square)
![Generation: 1](https://img.shields.io/badge/gen-1-lightgrey.svg?style=flat-square)
![Chip: ESP8266](https://img.shields.io/badge/chip-ESP8266-blue.svg?style=flat-square)
![Route: not in ota.py](https://img.shields.io/badge/route-not%20in%20ota.py-yellow.svg?style=flat-square)

[🧰 Facts](#facts) · [📍 Pins](#pins) · [🧪 Try it](#try-it) · [👀 Results](#results) · [⏳ Open](#still-open)

A small module with two potential-free outputs, two inputs and a voltage input.

> [!NOTE]
> **🔬 Dev board only.** No real unit has been flashed. On a dev board with this model's stock image, install, update and the way back were run.

> [!IMPORTANT]
> **Experimental: `ota.py gen1`.** There is no profile, so the Gen2 to Gen4 commands do not handle this device; see [the Gen1 guide](../../experimental/gen1/INSTALL.md) and [Research: Shelly Gen1](../research/gen1.md). The component and tools are in
> [`experimental/gen1`](https://github.com/oxynatOr/free-shelly-ota/tree/main/experimental/gen1) and are experimental.

## Facts

| Fact | Value |
| --- | --- |
| Model | SHUNI-1 |
| Chip | ESP8266 |
| Flash | 2 MB (not confirmed on a real unit) |
| rBoot config sector | `0x1000` |
| Layout preset | `SHUNI-1-stock.csv` |

## Pins

**Not confirmed here.** From the [ESPHome device page for the Shelly Uni](https://devices.esphome.io/devices/shelly-uni/); facts only.

| Pin | Function |
| --- | --- |
| GPIO15 | output 1 |
| GPIO4 | output 2 |
| GPIO12 / GPIO13 | inputs 1 / 2 |
| GPIO0 | red LED (inverted) |
| A0 | voltage input (ADC) |
| GPIO14 | ADC range selector |
| GPIO5 | temperature probe (DS18B20) |

## Known from other projects

Collected from the [ESPHome device page](https://devices.esphome.io/devices/shelly-uni/) and the [Tasmota template](https://templates.blakadder.com/shelly_UNI.html); not checked here.

- Voltage input 0 to 15 V or 0 to 30 V: GPIO14 high selects 30 V. The raw ADC times about 14.64 (15 V) or 30.64 (30 V) gives volts, a rough linear fit.
- Takes a DS18B20 or DHT22 sensor. There is a partly exposed programming header.

## Try it

Test image [`example-shellyuni-test.yaml`](https://github.com/oxynatOr/free-shelly-ota/blob/main/experimental/gen1/example-shellyuni-test.yaml): own Wi-Fi access point and a web page. It builds with ESPHome 2026.10.0 (389,456 B of 425,984 B) and ran on the dev board, **not on a real device**. Steps and checklist: [TESTING.md](https://github.com/oxynatOr/free-shelly-ota/blob/main/experimental/gen1/TESTING.md), with `<model>` = `SHUNI-1` and `<name>` = `shellyuni-test`. The ADC is shown raw; the range selector and the probe are not used.

## Results

| Date | Where | What | Result |
| --- | --- | --- | --- |
| 2026-10-29/30 | ESP8266 dev board with this model's stock image | ESPHome with the OTA prototype through the stock updater (three packages, before the slot 1 fix) | ran from slot 0 |
| 2026-12-07 | ESP8266 dev board with this model's stock image (1.14.0) | this test image: one package through the stock updater, an output switched from the web page, `send`, `revert`, install again | all worked, from slot 1; nothing wired to the pins. |

## Still open

- Everything on a real device: first start, power cycles, `send`, `revert`.
- The outputs, inputs and LED.
- A voltage reading in volts and a temperature probe.

---

> [!WARNING]
> - **The only sure way back is UART** with a full flash dump taken before. Never connect it while the device is on mains.
> - **Flashed it? Tell us,** also when it worked: [open a device report](https://github.com/oxynatOr/free-shelly-ota/issues/new?template=device-report.yml).

[Bootloader and slots](../bootloader-and-slots.md) · [Troubleshooting](../troubleshooting.md) · [Recovery over UART](../recovery-uart.md)
