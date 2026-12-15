# Shelly Dimmer 2 (Gen1, SHDM-2)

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
| Model | SHDM-2 |
| Chip | ESP8266 |
| Flash | 2 MB (not confirmed on a real unit) |
| rBoot config sector | `0x7000` |
| Layout preset | `SHDM-2-stock.csv` |

## Pins

**Not confirmed here.** From the [ESPHome `shelly_dimmer` documentation](https://esphome.io/components/light/shelly_dimmer/), its source and the [blakadder template](https://templates.blakadder.com/shelly_Dimmer_2.html).

| Pin | Function |
| --- | --- |
| GPIO1 / GPIO3 | serial TX / RX to the STM |
| GPIO4 | STM BOOT0 |
| GPIO5 | STM reset |
| GPIO12, GPIO14 | wall switch inputs (the order differs per model) |
| GPIO16 | LED |
| A0 | temperature |

> [!CAUTION]
> **Mains device with a second processor.** An STM32 does the dimming; the ESP talks to it over its serial port. The first test image does not talk to it: **no dimming, and the wall switch does nothing.** What the light output does in that time is **not known**. Use a unit you can reach, with the breaker at hand, switch the light off before installing, and do not leave it installed unattended.

## Known from other projects

Collected from the [Tasmota template](https://templates.blakadder.com/shelly_Dimmer_2.html); not checked here.

> [!WARNING]
> - **Set leading or trailing edge to match your load** before dimming; the wrong one can damage lamp or dimmer.
> - Settings for low brightness (warm-up) are for LED lamps only, at your own risk.

- Switch 1 is GPIO14, switch 2 is GPIO12.
- With Tasmota the STM firmware sometimes has to be loaded twice.

## Try it

Test image [`example-shellydimmer2-test.yaml`](https://github.com/oxynatOr/free-shelly-ota/blob/main/experimental/gen1/example-shellydimmer2-test.yaml): own Wi-Fi access point and a web page. It builds with ESPHome 2026.10.0 (378,048 B of 425,984 B) and ran on the dev board, **not on a real device**. Steps and checklist: [TESTING.md](https://github.com/oxynatOr/free-shelly-ota/blob/main/experimental/gen1/TESTING.md), with `<model>` = `SHDM-2` and `<name>` = `shellydimmer2-test`. Join its network, check that it comes up, then run `revert` and check that the stock dims, the wall switch works and the calibration is still there.

**Second step, only after a clean round trip:** [`example-shellydimmer2-dim.yaml`](https://github.com/oxynatOr/free-shelly-ota/blob/main/experimental/gen1/example-shellydimmer2-dim.yaml) uses ESPHome's `shelly_dimmer` and writes the community firmware [shelly-dimmer-stm32](https://github.com/jamesturton/shelly-dimmer-stm32) (James Turton, GPL-3.0) onto the STM. It builds (420,544 B, so without the embedded web page) and **has not been run at all**, not even on the dev board. The stock's own temperature and power protection is gone with ESPHome; whether the STM protects itself is not known. Light on: `curl -u admin:<password> -X POST -d "" "http://192.168.4.1/light/Light/turn_on?brightness=60"`, off: the same with `turn_off`. Build it with `--image ghcr.io/esphome/esphome:2026.10.0`: with 2026.11.3 it is too large.

## Results

| Date | Where | What | Result |
| --- | --- | --- | --- |
| 2026-10-29/30 | ESP8266 dev board with this model's stock image | ESPHome with the OTA prototype through the stock updater (three packages, before the slot 1 fix) | ran from slot 0 |
| 2026-12-07 | ESP8266 dev board with this model's stock image (1.14.0), **no STM** | the first (passive) test image: one package through the stock updater, `send`, `revert`, install again | all worked, from slot 1. Without an STM the stock's `/shelly` only says "Updating, please wait...", `/ota` answers normally |

## Still open

- The round trip on a real unit: install, `revert`, and the stock's dimming, switch and calibration afterwards.
- What the light does at install, when ESPHome starts and after a power cycle, and whether anything gets warm.
- Whether the stock writes its own STM firmware back after ESPHome changed it (it carries `stm.bin` in its file system and compares versions; not tried).
- Dimming with ESPHome.

---

> [!WARNING]
> - **The only sure way back is UART** with a full flash dump taken before. Never connect it while the device is on mains.
> - **Flashed it? Tell us,** also when it worked: [open a device report](https://github.com/oxynatOr/free-shelly-ota/issues/new?template=device-report.yml).

[Bootloader and slots](../bootloader-and-slots.md) · [Troubleshooting](../troubleshooting.md) · [Recovery over UART](../recovery-uart.md)
