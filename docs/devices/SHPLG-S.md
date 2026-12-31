# Shelly Plug S (Gen1, SHPLG-S)

[← README](../../README.md) · [All devices](README.md) · [Research: Shelly Gen1](../research/gen1.md)

![State: flashed](https://img.shields.io/badge/state-flashed-yellow.svg?style=flat-square)
![Generation: 1](https://img.shields.io/badge/gen-1-lightgrey.svg?style=flat-square)
![Chip: ESP8266](https://img.shields.io/badge/chip-ESP8266-blue.svg?style=flat-square)
![Route: not in ota.py](https://img.shields.io/badge/route-not%20in%20ota.py-yellow.svg?style=flat-square)

[🧰 Facts](#facts) · [📍 Pins](#pins) · [🧪 Try it](#try-it) · [👀 Results](#results) · [⏳ Open](#still-open)

A plug with a relay, a button, two LEDs and power metering.

> [!NOTE]
> **🟡 Four real plugs.** [sipe](https://github.com/sipe), three plugs (November and December 2026): installed through the stock updater, updated, back to the stock and
> installed again, on all three with the `ota.py gen1` commands, on one from slot 1; relay, button, LEDs and meter work. [andrewagner86](https://github.com/andrewagner86) (December 2026): a plug that had run other firmware.

> [!IMPORTANT]
> **Experimental: `ota.py gen1`.** There is no profile, so the Gen2 to Gen4 commands do not handle this device; see [the Gen1 guide](../../experimental/gen1/INSTALL.md) and [Research: Shelly Gen1](../research/gen1.md). The component and tools are in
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
| A0 | temperature (NTC) | a plausible reading (33.5 °C), not checked against a thermometer |

## Known from other projects

Collected from the [ESPHome device page](https://devices.esphome.io/devices/shelly-plug-s/) and the [Tasmota template](https://templates.blakadder.com/shelly_plug_S.html); not checked here.

> [!WARNING]
> - **Newer production runs cannot easily be opened,** so the UART way back may not be available on your plug.
> - Cut the relay on over-power and over-temperature in your own configuration.

- There is a programming header inside ([photos](https://faulty.cloud/blog/shelly-plug-s-pinout)).

## Try it

Follow [INSTALL.md](https://github.com/oxynatOr/free-shelly-ota/blob/main/experimental/gen1/INSTALL.md) with the test config `example-plugs-test.yaml`. Meter, calibration and the complete configuration are in [PLUGS-TEST.md](https://github.com/oxynatOr/free-shelly-ota/blob/main/experimental/gen1/PLUGS-TEST.md).

> [!IMPORTANT]
> **Did the plug run other firmware before** (for example Tasmota)? Its bootloader may not be Shelly's, see
> [Installing](https://github.com/oxynatOr/free-shelly-ota/tree/main/experimental/gen1#first-installation). `--write-boot` rewrites sector 0: a power loss at that moment needs UART.

## Results

| Date | Where | What | Result |
| --- | --- | --- | --- |
| 2026-11-11 | real plug | [first install](https://github.com/oxynatOr/free-shelly-ota/issues/47#issuecomment-6807795983) through the stock updater | access point up, button switches the relay |
| 2026-11-11 | same | [`send` and `revert`](https://github.com/oxynatOr/free-shelly-ota/issues/47#issuecomment-6810022283) | both worked; installing again failed (byte 9, fixed in `revert`) |
| 2026-11-13 | same | [`revert` and install again](https://github.com/oxynatOr/free-shelly-ota/issues/47#issuecomment-6863218352), LEDs and meter pins | worked without UART |
| 2026-11-23 | same | [meter calibration](https://github.com/oxynatOr/free-shelly-ota/issues/47#issuecomment-7116160289) with four loads | about 0.3 % residual on voltage and power, factors from one plug |
| 2026-12-06 | ESP8266 dev board with the Plug S stock image | the slot 1 fix: image in slot 1, `send`, `revert` | all worked; on a real plug since 2026-12-29 |
| 2026-12-14 | second real plug, came from tasmota-to-mgos, on mains, no UART, [report](https://github.com/oxynatOr/free-shelly-ota/issues/195#issuecomment-7691973741) | a normal package: the stock came back after about 5 s; with `make_stock_pkg.py --write-boot` ESPHome started; relay, `send`, `revert`, install again | worked, from slot 0 |
| 2026-12-14 | ESP8266 dev board with the Plug S stock image | `--write-boot` against a normal package | only `--write-boot` rewrites sector 0 |
| 2026-12-28 | two more real plugs on stock 1.14.0, [report](https://github.com/oxynatOr/free-shelly-ota/issues/47#issuecomment-8166763660) | one ESPHome package each through the stock updater, no `flip.zip` | both started ESPHome at the first try, from slot 0: the stock was in slot 1 (the report said slot 1, [corrected](https://github.com/oxynatOr/free-shelly-ota/issues/47#issuecomment-8188341499) after reading the rBoot config) |
| 2026-12-28 | all three plugs of the same owner, [report](https://github.com/oxynatOr/free-shelly-ota/issues/47#issuecomment-8166763660) | [the same calibration factors on each](../../experimental/gen1/PLUGS-TEST.md#second-series-three-plugs-compared) | the other two read up to 1.7 % and 5.7 % higher than the first: calibrate each plug |
| 2026-12-28 | first plug, [report](https://github.com/oxynatOr/free-shelly-ota/issues/211#issuecomment-8167352244) | `ota.py gen1`: `restore`, `build`, `send`, `push`, `restore`, `send` | all worked; the stock kept its settings, ESPHome its calibration scales |
| 2026-12-29 | third plug, [report](https://github.com/oxynatOr/free-shelly-ota/issues/47#issuecomment-8188341499) | slot 1: a stock update to 1.14.1-rc1 moved the stock to slot 0, then `ota.py gen1`: `send`, `push`, `restore`, `send` | all worked; the rBoot config reads current slot 1, previous slot 0, unconfirmed flag 0 after each step that ends in ESPHome, also 65 s later; the calibration scales survived `send` and `push` |
| 2026-12-30 | second plug, [report](https://github.com/oxynatOr/free-shelly-ota/issues/47#issuecomment-8236780828) | calibration scales in flash (`plugs-cali.yaml`): 2 h 38 min without power, then `ota.py gen1` `restore` and `send` | the scales were still there after both; before the change they were [lost](https://github.com/oxynatOr/free-shelly-ota/issues/47#issuecomment-8197137674) in a longer power cut |

## Still open

- The temperature against a thermometer.
- The package from `--write-boot` itself on a real plug.

---

> [!WARNING]
> - **The only sure way back is UART** with a full flash dump taken before. Never connect it while the device is on mains.
> - **Flashed it? Tell us,** also when it worked: [open a device report](https://github.com/oxynatOr/free-shelly-ota/issues/new?template=device-report.yml).

[Bootloader and slots](../bootloader-and-slots.md) · [Troubleshooting](../troubleshooting.md) · [Recovery over UART](../recovery-uart.md)
