# Shelly Dimmer (Gen1, SHDM-1)

[← README](../../README.md) · [All devices](README.md) · [Research: Shelly Gen1](../research/gen1.md)

![State: devkit tested](https://img.shields.io/badge/state-devkit%20tested-blueviolet.svg?style=flat-square)
![Generation: 1](https://img.shields.io/badge/gen-1-lightgrey.svg?style=flat-square)
![Chip: ESP8266](https://img.shields.io/badge/chip-ESP8266-blue.svg?style=flat-square)
![Route: not in ota.py](https://img.shields.io/badge/route-not%20in%20ota.py-yellow.svg?style=flat-square)

[🧰 Facts](#facts) · [📍 Pins](#pins) · [🧪 Try it](#try-it) · [👀 Results](#results) · [⏳ Open](#still-open)

A dimmer for mains lamps.

> [!NOTE]
> **🔬 Dev board only, without the STM.** No real unit has been flashed.

> [!IMPORTANT]
> **Experimental: `ota.py gen1`.** There is no profile, so the Gen2 to Gen4 commands do not handle this device; see [the Gen1 guide](../../experimental/gen1/INSTALL.md) and [Research: Shelly Gen1](../research/gen1.md). The component and tools are in
> [`experimental/gen1`](https://github.com/oxynatOr/free-shelly-ota/tree/main/experimental/gen1) and are experimental.

## Facts

| Fact | Value |
| --- | --- |
| Model | SHDM-1 |
| Chip | ESP8266 |
| Flash | 2 MB (not confirmed on a real unit) |
| rBoot config sector | `0x7000` |
| Layout preset | `SHDM-1-stock.csv` |

## Pins

**Not confirmed here.** From the [ESPHome `shelly_dimmer` documentation](https://esphome.io/components/light/shelly_dimmer/), its source and the [blakadder template](https://templates.blakadder.com/shelly_Dimmer.html).

| Pin | Function |
| --- | --- |
| GPIO1 / GPIO3 | serial TX / RX to the STM |
| GPIO4 | STM BOOT0 |
| GPIO5 | STM reset |
| GPIO12, GPIO14 | wall switch inputs (the order differs per model) |
| GPIO15 | LED |
| A0 | temperature |

> [!CAUTION]
> **Mains device with a second processor.** An STM32 does the dimming; the ESP talks to it over its serial port. The first test image does not talk to it: **no dimming, and the wall switch does nothing.** What the light output does in that time is **not known**. Use a unit you can reach, with the breaker at hand, switch the light off before installing, and do not leave it installed unattended.

## Known from other projects

Collected from the [Tasmota template](https://templates.blakadder.com/shelly_Dimmer.html); not checked here.

> [!WARNING]
> - The community STM firmware is required for dimming with other firmware; the passive test image does not install it.

- Switch 1 is GPIO12, switch 2 is GPIO14.

## Try it

Test image [`example-shellydimmer-test.yaml`](https://github.com/oxynatOr/free-shelly-ota/blob/main/experimental/gen1/example-shellydimmer-test.yaml): own Wi-Fi access point and a web page. It builds with ESPHome 2026.10.0 (378,048 B of 425,984 B) and ran on the dev board, **not on a real device**. Steps and checklist: [TESTING.md](https://github.com/oxynatOr/free-shelly-ota/blob/main/experimental/gen1/TESTING.md), with `<model>` = `SHDM-1` and `<name>` = `shellydimmer-test`. Join its network, check that it comes up, then run `revert` and check that the stock dims, the wall switch works and the calibration is still there.

## Results

| Date | Where | What | Result |
| --- | --- | --- | --- |
| 2026-10-29/30 | ESP8266 dev board with this model's stock image | ESPHome with the OTA prototype through the stock updater (three packages, before the slot 1 fix) | ran from slot 0 |
| 2026-12-07 | ESP8266 dev board with this model's stock image (1.14.0), **no STM** | the first (passive) test image: one package through the stock updater, `send`, `revert`, install again | all worked, from slot 1. Without an STM the stock's `/shelly` only says "Updating, please wait...", `/ota` answers normally |

## Still open

- The round trip on a real unit: install, `revert`, and the stock's dimming, switch and calibration afterwards.
- What the light does at install, when ESPHome starts and after a power cycle, and whether anything gets warm.
- Whether the stock writes its own STM firmware back after ESPHome changed it (it carries `stm.bin` in its file system and compares versions; not tried).

---

> [!WARNING]
> - **The only sure way back is UART** with a full flash dump taken before. Never connect it while the device is on mains.
> - **Flashed it? Tell us,** also when it worked: [open a device report](https://github.com/oxynatOr/free-shelly-ota/issues/new?template=device-report.yml).

[Bootloader and slots](../bootloader-and-slots.md) · [Troubleshooting](../troubleshooting.md) · [Recovery over UART](../recovery-uart.md)
