# Shelly Plug S (Gen1, SHPLG-S)

[← README](../../README.md) · [All devices](README.md) · [Research: Shelly Gen1](../research/gen1.md)

![State: flashed](https://img.shields.io/badge/state-flashed-yellow.svg?style=flat-square)
![Generation: 1](https://img.shields.io/badge/gen-1-lightgrey.svg?style=flat-square)
![Chip: ESP8266](https://img.shields.io/badge/chip-ESP8266-blue.svg?style=flat-square)
![Route: not in ota.py](https://img.shields.io/badge/route-not%20in%20ota.py-yellow.svg?style=flat-square)

[🧰 Facts](#facts) · [📍 Pins](#pins) · [🧪 Try it](#try-it) · [👀 Results](#results) · [⏳ Open](#still-open)

A plug with a relay, a button, two LEDs and power metering.

> [!NOTE]
> **🟡 One real plug, four rounds by [sipe](https://github.com/sipe)** (November 2026): installed through the stock updater, updated, back to the stock and installed again; relay, button, LEDs and meter work. One unit only.

> [!IMPORTANT]
> **`ota.py` does not handle this device.** There is no profile, see [Research: Shelly Gen1](../research/gen1.md). The component and tools are in
> [`experimental/gen1`](https://github.com/oxynatOr/free-shelly-ota/tree/main/experimental/gen1) and are experimental.

## Facts

| Fact | Value |
| --- | --- |
| Model | SHPLG-S |
| Chip | ESP8266EX |
| Flash | 2 MB (read on the real plug) |
| rBoot config sector | `0x7000` |
| Layout preset | `SHPLG-S-stock.csv` |
| Stock firmware | 1.14.0 on the reported plug |

## Pins

Confirmed means: it works on the real plug. Relay GPIO15 was read from the stock firmware first; the other pins are the ones of the [ESPHome device page for the Plug S](https://devices.esphome.io/devices/shelly-plug-s/).

| Pin | Function | State |
| --- | --- | --- |
| GPIO15 | relay | confirmed |
| GPIO13 | button | confirmed |
| GPIO0 / GPIO2 | red / blue LED | confirmed |
| GPIO12 / GPIO5 / GPIO14 | meter SEL / CF / CF1 | confirmed |
| A0 | temperature (NTC) | not tried |

## Known from other projects

Collected from the [ESPHome device page](https://devices.esphome.io/devices/shelly-plug-s/) and the [Tasmota template](https://templates.blakadder.com/shelly_plug_S.html); not checked here.

> [!WARNING]
> - **Newer production runs cannot easily be opened,** so the UART way back may not be available on your plug.
> - Cut the relay on over-power and over-temperature in your own configuration.

- There is a programming header inside ([photos](https://faulty.cloud/blog/shelly-plug-s-pinout)).

## Try it

Start with [PLUGS-TEST.md](https://github.com/oxynatOr/free-shelly-ota/blob/main/experimental/gen1/PLUGS-TEST.md) (test image `example-plugs-test.yaml`, 325,904 B, built 2026-12-07; then meter, calibration and the complete configuration).

## Results

| Date | Where | What | Result |
| --- | --- | --- | --- |
| 2026-11-11 | real plug | [first install](https://github.com/oxynatOr/free-shelly-ota/issues/47#issuecomment-6807795983) through the stock updater | access point up, button switches the relay |
| 2026-11-11 | same | [`send` and `revert`](https://github.com/oxynatOr/free-shelly-ota/issues/47#issuecomment-6810022283) | both worked; installing again failed (byte 9, fixed in `revert`) |
| 2026-11-13 | same | [`revert` and install again](https://github.com/oxynatOr/free-shelly-ota/issues/47#issuecomment-6863218352), LEDs and meter pins | worked without UART |
| 2026-11-23 | same | [meter calibration](https://github.com/oxynatOr/free-shelly-ota/issues/47#issuecomment-7116160289) with four loads | about 0.3 % residual on voltage and power, factors from one plug |
| 2026-12-06 | ESP8266 dev board with the Plug S stock image | the slot 1 fix: image in slot 1, `send`, `revert` | all worked; not seen on a real plug |

## Still open

- A second plug.
- The temperature (NTC).
- An image with the slot 1 fix on a real plug (the reported plug ran from slot 0).

---

> [!WARNING]
> - **The only sure way back is UART** with a full flash dump taken before. Never connect it while the device is on mains.
> - **Flashed it? Tell us,** also when it worked: [open a device report](https://github.com/oxynatOr/free-shelly-ota/issues/new?template=device-report.yml).

[Bootloader and slots](../bootloader-and-slots.md) · [Troubleshooting](../troubleshooting.md) · [Recovery over UART](../recovery-uart.md)
