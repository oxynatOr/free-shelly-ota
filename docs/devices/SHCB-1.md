# Shelly Duo RGBW (Gen1, SHCB-1)

[← README](../../README.md) · [All devices](README.md) · [Research: Shelly Gen1](../research/gen1.md)

![State: devkit tested](https://img.shields.io/badge/state-devkit%20tested-blueviolet.svg?style=flat-square)
![Generation: 1](https://img.shields.io/badge/gen-1-lightgrey.svg?style=flat-square)
![Chip: ESP8266](https://img.shields.io/badge/chip-ESP8266-blue.svg?style=flat-square)
![Route: not in ota.py](https://img.shields.io/badge/route-not%20in%20ota.py-yellow.svg?style=flat-square)

[🧰 Facts](#facts) · [📍 Pins](#pins) · [🧪 Try it](#try-it) · [👀 Results](#results) · [⏳ Open](#still-open)

A colour lamp (E27) with separate red, green, blue and white channels.

> [!NOTE]
> **🔬 Dev board only.** No real unit has been flashed. On a dev board with this model's stock image, install, update and the way back were run. **A lamp has no practical way to a UART adapter:** if `revert` ever fails, assume the lamp stays as it is.

> [!IMPORTANT]
> **Experimental: `ota.py gen1`.** There is no profile, so the Gen2 to Gen4 commands do not handle this device; see [the Gen1 guide](../../experimental/gen1/INSTALL.md) and [Research: Shelly Gen1](../research/gen1.md). The component and tools are in
> [`experimental/gen1`](https://github.com/oxynatOr/free-shelly-ota/tree/main/experimental/gen1) and are experimental.

## Facts

| Fact | Value |
| --- | --- |
| Model | SHCB-1 |
| Chip | ESP8266 |
| Flash | 2 MB (not confirmed on a real unit) |
| rBoot config sector | `0x1000` |
| Layout preset | `SHCB-1-stock.csv` |

## Pins

**Not confirmed here.** The [ESPHome device page](https://devices.esphome.io/devices/shelly-bulb-duo-rgbw/) and the [Tasmota template](https://templates.blakadder.com/shelly_DUO_RGBW.html) agree.

| Pin | Function |
| --- | --- |
| GPIO13 | red |
| GPIO12 | green |
| GPIO14 | blue |
| GPIO5 | white |
| A0 | temperature |

The GU10 version has the same four pins in [its template](https://templates.blakadder.com/shelly_DUO_RGBW_GU10.html), without the temperature; whether it takes the same firmware package was not checked.

## Known from other projects

Collected from the [Tasmota template](https://templates.blakadder.com/shelly_DUO_RGBW.html); not checked here.

> [!WARNING]
> - Watch the temperature: the Tasmota template lowers its safety cut-off to 85 °C.

- The temperature sensor reads roughly (about ±5 °C).
- The template keeps colour and white from being on together.
- A printed pogo clip for serial flashing is linked from the template page.

## Try it

Test image [`example-shellyduorgbw-test.yaml`](https://github.com/oxynatOr/free-shelly-ota/blob/main/experimental/gen1/example-shellyduorgbw-test.yaml): own Wi-Fi access point and a web page. It builds with ESPHome 2026.10.0 (408,512 B of 425,984 B). It ran on the dev board, **not on a real device**. Steps and checklist: [TESTING.md](https://github.com/oxynatOr/free-shelly-ota/blob/main/experimental/gen1/TESTING.md), with `<model>` = `SHCB-1` and `<name>` = `shellyduorgbw-test`. Each channel is capped at 50 %.

## Results

| Date | Where | What | Result |
| --- | --- | --- | --- |
| 2026-12-08 | ESP8266 dev board with this model's stock image (1.14.0) | this test image: one package through the stock updater, an output switched from the web page, `send`, `revert`, install again | all worked, from slot 1; nothing wired to the pins |

## Still open

- Everything on a real device: install, power cycles, `send`, `revert`.
- The four channels, and which colour comes on.
- The GU10 version.

---

> [!WARNING]
> - **The only sure way back is UART** with a full flash dump taken before. Never connect it while the device is on mains.
> - **Flashed it? Tell us,** also when it worked: [open a device report](https://github.com/oxynatOr/free-shelly-ota/issues/new?template=device-report.yml).

[Bootloader and slots](../bootloader-and-slots.md) · [Troubleshooting](../troubleshooting.md) · [Recovery over UART](../recovery-uart.md)
