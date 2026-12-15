# Shelly 1 (Gen1, SHSW-1)

[← README](../../README.md) · [All devices](README.md) · [Research: Shelly Gen1](../research/gen1.md)

![State: flashed](https://img.shields.io/badge/state-flashed-yellow.svg?style=flat-square)
![Generation: 1](https://img.shields.io/badge/gen-1-lightgrey.svg?style=flat-square)
![Chip: ESP8266](https://img.shields.io/badge/chip-ESP8266-blue.svg?style=flat-square)
![Route: not in ota.py](https://img.shields.io/badge/route-not%20in%20ota.py-yellow.svg?style=flat-square)

[🧰 Facts](#facts) · [📍 Pins](#pins) · [🧪 Try it](#try-it) · [👀 Results](#results) · [⏳ Open](#still-open)

A single dry-contact relay with one switch input.

> [!NOTE]
> **🟡 ESPHome has run on a real Shelly 1, powered over UART** ([andrewagner86](https://github.com/andrewagner86), December 2026): install through the
> stock updater, `send`, `revert` and install again. The relay was not switched under mains.

> [!IMPORTANT]
> **Experimental: `ota.py gen1`.** There is no profile, so the Gen2 to Gen4 commands do not handle this device; see [the Gen1 guide](../../experimental/gen1/INSTALL.md) and [Research: Shelly Gen1](../research/gen1.md). The component and tools are in
> [`experimental/gen1`](https://github.com/oxynatOr/free-shelly-ota/tree/main/experimental/gen1) and are experimental.

## Facts

| Fact | Value |
| --- | --- |
| Model | SHSW-1 |
| Chip | ESP8266 |
| Flash | 2 MB (not confirmed on a real unit) |
| rBoot config sector | `0x1000` |
| Layout preset | `SHSW-1-stock.csv` |

## Pins

**Not confirmed on a real unit.** Read from the stock firmware, and the same on the [ESPHome device page for the Shelly 1](https://devices.esphome.io/devices/shelly-1/).

| Pin | Function |
| --- | --- |
| GPIO4 | relay |
| GPIO5 | switch input |

## Known from other projects

Collected from the [Tasmota template](https://templates.blakadder.com/shelly_1.html); not checked here.

> [!WARNING]
> - **The device's ground can be on the mains phase.** Never connect a serial adapter while mains is connected; it can destroy the adapter and the PC.
> - **Check the supply jumper before applying mains:** with the jumper in the 12 V position, mains destroys the device.
> - Do not connect sensors to the serial pins.

- 2 MB flash, one relay. There are several hardware versions (V1, V2, V3); the V2 manual shows the mains connection wrong.
- For serial flashing: 3.3 V with at least 350 mA, GPIO0 to ground.

## Try it

Test image [`example-shelly1-test.yaml`](https://github.com/oxynatOr/free-shelly-ota/blob/main/experimental/gen1/example-shelly1-test.yaml): own Wi-Fi access point, a web page, the relay starts off. It builds with ESPHome 2026.10.0 (385,104 B of 425,984 B); it ran on the dev board (see Results), **not on a real device**. Steps and checklist: [TESTING.md](https://github.com/oxynatOr/free-shelly-ota/blob/main/experimental/gen1/TESTING.md), with `<model>` = `SHSW-1` and `<name>` = `shelly1-test`.

## Results

| Date | Where | What | Result |
| --- | --- | --- | --- |
| 2026-10-29/30 | ESP8266 dev board with this model's stock image | ESPHome with the OTA prototype through the stock updater (three packages, before the slot 1 fix) | ran from slot 0 |
| 2026-12-06 | same board | one package through the stock updater, `send`, `revert`, install again (`gen1_ota` with the slot 1 fix, another test config) | all worked |
| 2026-12-07 | ESP8266 dev board with this model's stock image (1.14.0) | this test image: one package through the stock updater, relay from the web page, `send`, `revert`, install again | all worked, from slot 1; nothing wired to the pins. |
| 2026-12-13 | real unit, powered over UART, stock 1.14.0, ESPHome 2026.11.3, [report](https://github.com/oxynatOr/free-shelly-ota/issues/195#issuecomment-7682541928) | package through the stock updater, `send`, `revert`, install again | all worked, from slot 1; a saved relay state and boot counter were kept |

## Still open

- Relay and input under mains.

---

> [!WARNING]
> - **The only sure way back is UART** with a full flash dump taken before. Never connect it while the device is on mains.
> - **Flashed it? Tell us,** also when it worked: [open a device report](https://github.com/oxynatOr/free-shelly-ota/issues/new?template=device-report.yml).

[Bootloader and slots](../bootloader-and-slots.md) · [Troubleshooting](../troubleshooting.md) · [Recovery over UART](../recovery-uart.md)
