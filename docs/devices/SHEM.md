# Shelly EM (Gen1, SHEM)

[← README](../../README.md) · [All devices](README.md) · [Research: Shelly Gen1](../research/gen1.md)

![State: never flashed](https://img.shields.io/badge/state-never%20flashed-lightgrey.svg?style=flat-square)
![Generation: 1](https://img.shields.io/badge/gen-1-lightgrey.svg?style=flat-square)
![Chip: ESP8266](https://img.shields.io/badge/chip-ESP8266-blue.svg?style=flat-square)
![Route: not in ota.py](https://img.shields.io/badge/route-not%20in%20ota.py-yellow.svg?style=flat-square)

[🧰 Facts](#facts) · [📍 Pins](#pins) · [🧪 Try it](#try-it) · [👀 Results](#results) · [⏳ Open](#still-open)

An energy meter for two current clamps with a contactor output.

> [!NOTE]
> **⚪ Not run through Shelly's updater.** This model's stock restarts in a loop on a bare dev board (a hard reset right after it moves its log to the second serial port; cause not found), so install and way back could not be rehearsed. The test image itself ran on that board when written straight into the slot. No real unit has been flashed.

> [!IMPORTANT]
> **Experimental: `ota.py gen1`.** There is no profile, so the Gen2 to Gen4 commands do not handle this device; see [the Gen1 guide](../../experimental/gen1/INSTALL.md) and [Research: Shelly Gen1](../research/gen1.md). The component and tools are in
> [`experimental/gen1`](https://github.com/oxynatOr/free-shelly-ota/tree/main/experimental/gen1) and are experimental.

## Facts

| Fact | Value |
| --- | --- |
| Model | SHEM |
| Chip | ESP8266 |
| Flash | 2 MB (not confirmed on a real unit) |
| rBoot config sector | `0x1000` |
| Layout preset | `SHEM-stock.csv` |

## Pins

**Not confirmed here.** From the [ESPHome device page](https://devices.esphome.io/devices/shelly-em/) and the [Tasmota template](https://templates.blakadder.com/shelly_EM.html).

| Pin | Function |
| --- | --- |
| GPIO15 | contactor output |
| GPIO0 | LED |
| GPIO12 / GPIO14 | I²C SDA / SCL to the ADE7953 meter |
| GPIO13 | ADE7953 interrupt (must be set) |

## Known from other projects

Collected from the [ESPHome device page](https://devices.esphome.io/devices/shelly-em/) and the [Tasmota template](https://templates.blakadder.com/shelly_EM.html); not checked here.

> [!WARNING]
> - **Always set the meter's interrupt pin (`irq_pin: GPIO13`):** the sources warn that the device overheats otherwise.
> - **Save the calibration data first:** open `http://<device-ip>/calib.dat` while the stock still runs (and keep a full flash dump).

- Needs two current clamps (50 A or 120 A); their scale goes into the configuration.
- Tasmota measures only while the output is on unless told otherwise.

## Try it

Test image [`example-shellyem-test.yaml`](https://github.com/oxynatOr/free-shelly-ota/blob/main/experimental/gen1/example-shellyem-test.yaml): own Wi-Fi access point and a web page. It builds with ESPHome 2026.10.0 (394,400 B of 425,984 B). It was only tried by writing it straight into the slot of a dev board (see Results), **never through Shelly's updater and not on a real device**. Steps and checklist: [TESTING.md](https://github.com/oxynatOr/free-shelly-ota/blob/main/experimental/gen1/TESTING.md), with `<model>` = `SHEM` and `<name>` = `shellyem-test`.

## Results

| Date | Where | What | Result |
| --- | --- | --- | --- |
| 2026-10-29 / 12-07 | ESP8266 dev board with this model's stock image | boot the stock | restart loop, hard reset (`rst cause:1`) right after `Switching debug to UART-1` |
| 2026-12-08 | ESP8266 dev board, test image written straight into slot 0 (not through the stock updater) | start, the contactor output switched from the web page, `send`, start again | all worked; nothing wired to the pins; `revert` not tried (the stock loops on this board) |

## Still open

- Everything on a real device: install, power cycles, `send`, `revert`.
- Whether the way back works at all: it could not be rehearsed for this model.
- Calibrated readings.

---

> [!WARNING]
> - **The only sure way back is UART** with a full flash dump taken before. Never connect it while the device is on mains.
> - **Flashed it? Tell us,** also when it worked: [open a device report](https://github.com/oxynatOr/free-shelly-ota/issues/new?template=device-report.yml).

[Bootloader and slots](../bootloader-and-slots.md) · [Troubleshooting](../troubleshooting.md) · [Recovery over UART](../recovery-uart.md)
