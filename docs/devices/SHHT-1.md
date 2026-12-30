# Shelly H&T (Gen1, SHHT-1)

[← README](../../README.md) · [All devices](README.md) · [Research: Shelly Gen1](../research/gen1.md)

![State: confirmed](https://img.shields.io/badge/state-confirmed-brightgreen.svg?style=flat-square)
![Generation: 1](https://img.shields.io/badge/gen-1-lightgrey.svg?style=flat-square)
![Chip: ESP8266](https://img.shields.io/badge/chip-ESP8266-blue.svg?style=flat-square)
![Route: not in ota.py](https://img.shields.io/badge/route-not%20in%20ota.py-yellow.svg?style=flat-square)

[🧰 Facts](#facts) · [📍 Pins](#pins) · [🧩 The STM](#the-stm-co-processor) · [🔁 Updates](#updates-after-the-first-install) · [👀 Results](#results-on-a-real-unit) · [⏳ Open](#still-open) · [↩️ Way back](#way-back)

A battery sensor without a display. The ESP8266 does not measure anything itself: a small STM32 co-processor reads the sensor and the
button, wakes the ESP, and cuts its power again when the ESP says it is done. ESPHome therefore needs a component that speaks the
STM's protocol, and the unit is only reachable while it is awake.

> [!NOTE]
> **✅ Confirmed on one real unit:** flashed over UART first, later installed over the network from the factory state (more than once), updated over WiFi from the ESPHome Builder, and one charge of a battery cell lasted about 25 days with hourly reports. It also measured and reported from inside a freezer. One unit, one cell, starting charge unknown.

> [!IMPORTANT]
> **`ota.py gen1` builds for this device, but no real H&T has gone that way yet.** Its STM co-processor needs its own ESPHome component,
> [esphome-shelly_ht_gen1](https://github.com/oxynatOr/esphome-shelly_ht_gen1), and the install with one package (ESPHome starting from slot 1)
> is untested here, see [With `ota.py gen1`](#with-otapy-gen1-not-tried-on-a-real-unit). What did run on the one unit below: the older way with three packages, and updates from the
> ESPHome Builder through [`gen1_ota`](https://github.com/oxynatOr/free-shelly-ota/tree/main/experimental/gen1).

## Facts

| Fact | Value |
| --- | --- |
| Model | SHHT-1 (board: H&T Black) |
| Chip | ESP8266EX, 26 MHz crystal |
| Flash | 2 MB (XTX XT25F16F, 16 Mbit) |
| Co-processor | STM32L031, 28-pin UFQFPN (marking reads as `L031G6U6`, not certain) |
| Sensor | Sensirion SHT30 on the STM side; the ESP never sees it |
| Stock firmware | 1.14.0 is the current package; the unit ran 1.11.0 |
| Bootloader | rBoot, config sector at `0x7000` |
| Layout | see the table below, from the package's `manifest.json` |

| Part | Address | Size |
| --- | --- | --- |
| rBoot | `0x0` | `0x1000` |
| rBoot config | `0x7000` | `0x1000` |
| **Slot 0** (ESPHome) | `0x8000` | `0xB3000` (716,800 B) |
| file system 0 | `0xBB000` | `0x40000` |
| **Slot 1** (Shelly's firmware, stays) | `0x108000` | `0xB3000` |
| file system 1 | `0x1BB000` | `0x40000` |
| RF calibration | `0x1FB000` | `0x1000` |
| system parameters | `0x1FC000` | `0x1000` |

An image for slot 0 has to fit in 425,984 B (`0x68000`, the staging area for updates); the ESPHome build of the unit is about 402 kB.

## Pins

Confirmed means: it works on the real unit, or it was measured on it.

| Pin | Function | State |
| --- | --- | --- |
| GPIO12 | SPI MISO to the STM | confirmed: the link answers |
| GPIO13 | SPI MOSI | confirmed |
| GPIO14 | SPI CLK | confirmed |
| GPIO15 | SPI CS, toggled per byte | confirmed |
| GPIO4 | STM BOOT0 | confirmed by a continuity test (ESP pin 16 to STM pin 27, unpowered) |
| GPIO5 | STM reset (NRST) | confirmed by measurement: ESP pin 24 goes to the STM pin the datasheet (DS10668 Rev 6, Table 15, UFQFPN28) names NRST; stock 1.14.0 also re-flashed the STM through its bootloader |

> [!WARNING]
> **Never configure or drive GPIO4 or GPIO5.** Driving GPIO4 high while the STM resets puts the STM into its bootloader. The
> component only uses GPIO12 to GPIO15.

## The STM co-processor

Bit-banged SPI, mode 3, MSB first, one byte per transaction. A frame is `0xAA 0x99 cmd len payload checksum`; the STM answers `0x79`
(ACK) or `0x1F` (NACK). The commands the component uses:

| cmd | What it does |
| --- | --- |
| 5 | version (this unit answers `0x34`; a different value is no problem for the link) |
| 3 | parameters: temperature threshold, humidity threshold, wake period (**minutes**, in the STM's units) |
| 1 | one read: status flags, wake reason, battery ADC, temperature, humidity |
| 6 | "done": the STM then cuts the ESP's power |
| 4 | keep the ESP awake for N seconds |
| 2 | state and flags; **bit 2 in the flags of the last cmd 2 arms the STM's wake timer** |

Without that flag bit the STM goes to sleep without a timer and wakes only for the button. The full frame and the decoding are in
[docs/stm-protocol.md](https://github.com/oxynatOr/esphome-shelly_ht_gen1/blob/main/docs/stm-protocol.md) of that repository (worked out from the stock app's behaviour and measured on the unit; cross-checked against the H&T driver of [espQToggle](https://github.com/qtoggle/espqtoggle)).

## Updates after the first install

A running ESPHome can update itself in two ways, both only while the unit is awake:

- **ESPHome's own update**, the same `ota: platform: esphome` as everywhere: *Install, Wirelessly* in the ESPHome Builder or
  `esphome upload`. A small component swaps ESPHome's eboot-based writer for one that writes Shelly's rBoot slot, so the standard
  client works unchanged. Tested with ESPHome 2026.10.0, 2026.10.2 and 2026.11.0.
- **An emergency route** with its own protocol on port 8267, kept as a second way in.

The unit is awake for about 30 s on a normal wake and for **about 12 minutes after a button press** (`button_keep_awake`). Press the
button once the Builder says the program is compiled.

> [!NOTE]
> After every update ESPHome logs `CRASH DETECTED ON PREVIOUS BOOT: Hardware WDT`. That is the planned restart at the end of the
> install, not a crash. The log of the Builder also replays the start-up messages when it connects, so it can look like a second reboot.

## With `ota.py gen1` (not tried on a real unit)

The commands of the [Gen1 guide](../../experimental/gen1/INSTALL.md) take `SHHT-1` as the model. Start with
[`example-first-run.yaml`](https://github.com/oxynatOr/esphome-shelly_ht_gen1/blob/main/examples/example-first-run.yaml) of the component: it keeps
the unit awake for minutes, the battery config only for seconds.

```
python ota.py gen1 build SHHT-1 --compile example-first-run.yaml
python ota.py gen1 send SHHT-1 out/SHHT-1-gen1-<name>-<date>.zip --ip <device IP>
```

What is different from the other Gen1 models:

- **The config check** also wants the `shelly_ht_gen1:` block and `gen1_ota: confirm_after: 2s`, and refuses a config that uses GPIO4 or GPIO5.
  It warns if the unit would not wake by itself or would be awake too briefly for an update.
- **The button.** `send`, `push` and `restore` ask their question first, then say when to press the button and wait up to 300 s for the unit.
  Press it briefly. `restore` knows the H&T from `--esphome-yaml`, else add `--sleeps`.
- **`Not confirmed` is no failure here:** the unit may sleep again before this PC has seen it.

Checked so far: the published battery config builds and fits (406,720 of 425,984 B with ESPHome 2026.11.3), and the package differs from
Shelly's only in the app and its entry in the manifest.

## Results on a real unit

All on one unit (H&T Black board, stock 1.11.0 at the time), November 2026.

| Date | What | Result |
| --- | --- | --- |
| 2026-11-11 | ESPHome from slot 0, Shelly's firmware in slot 1 | boots; the rBoot boot confirmation works (only the "unconfirmed" flag changes) |
| 2026-11-11 | STM link (cmd 5, 3, 4, 1) | works; 24 to 29 °C and 27 to 39 %RH plausible; battery 3.2 V on a 3.3 V supply |
| 2026-11-11 | Update over WiFi, own protocol | image staged, verified, installed, boots from slot 0 |
| 2026-11-11 | Button wake with a 300 s keep-awake and an update inside it | works |
| 2026-11-11 | Unattended wake ends with cmd 6 | the STM cuts the ESP's power about 20 s after start |
| 2026-11-12 | Periodic wake | works with flag bit 2; five wakes in a row |
| 2026-11-17 | ESPHome Builder, *Install, Wirelessly*, ESPHome 2026.10.2 | works, with a password and with `encryption:` (Noise); the image with encryption is 1.3 kB smaller |
| 2026-11-20 | ESPHome Builder, *Install, Wirelessly*, ESPHome 2026.11.0 | works with Noise encryption; the native `arduino` build ignores `extra_scripts` (a warning), the component does not need them |
| 2026-11-20 | Same update, device log | upload 406,256 B (deflate 302,639), `staged and verified: 402160 bytes`, free heap 35.4 kB at the start and 32.3 kB at the end, installed, boot confirmed, `Unsuccessful boot attempts: 0`; the SDK knows the full 2 MB here (`SDK 2097152, chip 2097152`), so the flash-size fix of the update code has nothing to correct on this unit |
| 2026-11-20 | First install over the network, from the factory dump (stock 1.11.0): official 1.14.0, then ESPHome through the stock updater (`/ota?url=`) | reported as working; the stock phase was not logged. **The STM answered `0x34` before and answers `0x3A` afterwards**: stock 1.14.0 re-flashed it (its package carries a 23,588 B STM image, the unit had 23,364 B) |
| 2026-11-20 | ESPHome on the new STM `0x3A` | link, readings (cmd 1) and the button session work; a hard power-up wake (battery inserted) reads `wake 0x20`, 30.4 °C, 41.5 %RH, 3.23 V |
| 2026-11-20 | Periodic wake with STM `0x3A`, interval 3600 s | wakes by itself with `wake 0x10` after about 3634 s (3631 to 3638 s on `0x34`); fresh values (25.5 °C, 37.5 %RH, 3.25 V) |
| 2026-11-20 | The real config (ESPHome 2026.11.0, Wi-Fi, Home Assistant, 3600 s) on STM `0x3A`: button wake, regular shutdown after 720 s, then the periodic wake | wakes by itself with `wake 0x10` 3632 s after the shutdown sequence; WiFi up after 4 s; 24.5 °C, 37.5 %RH, 3.28 V |
| 2026-11-20 | Short wake intervals on STM `0x3A` (the unit shuts down after 60 s awake) | value 6 (315 s requested): 317 s twice, so 52.5 s per unit still holds. Value 2 (105 s requested): 211 s, then 138 s, on average about 175 s like the 177 s seen on `0x34`, but the single pauses are not constant: use intervals of 5 minutes or more |
| 2026-11-20 | Update with `esphome upload` over the unit's own access point, A to B and back (bench images), STM `0x3A` | works, 6.4 s upload, boot confirmed each time |
| 2026-11-20 | New image that crashes (never confirms, null write 10 s after boot) | exception reset, rBoot starts Shelly's firmware 1.14.0 from slot 1 (`Reset cause: 2 (exception)`) |
| 2026-11-20 | Reset in the middle of the copy (the installing image stops after sector 40 of 88, the watchdog resets the chip about 10 s later) | rBoot starts Shelly's firmware 1.14.0 from slot 1. An artificial stop, not a real power cut in the middle of a flash write |
| 2026-11-20 | Button session ending while an update is running (session of 80 s, upload started at the end) | the session end waits: the transfer and the install finish, the STM cut the power right after, the new image started cleanly |
| 2026-11-27 to 2026-12-04 | One week on a battery cell (LiFePO4 CR123A), hourly wake, `done_when_sent` (shut down about 2 s after Home Assistant has the values) | 166 wakes, no missing report, no STM error, no reset; boot to boot median 3655 s; WiFi connect median 6.9 s (max 19.3 s, hidden SSID); cell 3.230 V to 3.182 V |
| 2026-12-06 to 2026-12-16 | Same cell, run until it was nearly empty | 238 of 238 hourly wakes, no STM error; WiFi connect median 6.6 s (max 23.6 s). Daily mean voltage 3.16 V (12-06), 3.10 V (12-12), 2.86 V (12-15), 2.71 V on 12-16; the percent value stayed at 100 until 12-15 and fell to 19 within a day. About 25 days since the cell was put in (2026-11-20) |
| 2026-12-16 to 2026-12-29 | Second cell (a non-rechargeable CR123A, put in on 2026-12-16), hourly wake | 247 of 247 hourly wakes since 12-19 (Home Assistant keeps only hourly means before that), no STM error; boot to boot median 3653 s; WiFi connect median 5.9 s (max 24.3 s). Daily mean voltage 3.14 V (12-16), 3.02 V (12-18), 2.99 V (12-20), then flat at 2.98 V since 12-22; percent value 100. Still running |
| 2026-12-29 | Cold test: about two hours in a freezer set to -18 °C, on the second cell, STM `0x3A` | reports -11.9 °C, then -16.4 °C (still cooling down), so the sign below 0 °C is right; no reference thermometer next to it. Both periodic wakes came, 3692 s and 3723 s after the one before (3652 s at room temperature, so 1 to 2 % later); WiFi connect 5.9 s and 6.9 s from inside the freezer; cell 2.96 V; no STM error |

How long the unit sleeps (measured on the STM `0x34`, re-checked on `0x3A` for 3600 s, 315 s and 105 s, see the table): one STM "minute" is **52.5 s** on this unit (the STM's timer runs on an inexact internal oscillator and
drifts with temperature), and the shortest interval it keeps is about 177 s. The component takes the wanted interval in real time
and converts it. The STM refreshes its measurement only if it was off longer than about 7.4 minutes, so use intervals above ~8
minutes for fresh values.

The keep-awake time is about 88 % of what was asked (300 s gave about 265 s), so plan an update inside the window.

## Still open

- Battery life: one LiFePO4 CR123A cell ran about 25 days (hourly wake, starting charge unknown, the first week with 30 s awake instead of about 12 s), so this is one data point, not a rating. A second run with a non-rechargeable CR123A started on 2026-12-16 and is still going. The warning time is short: the voltage falls noticeably only in the last few days, and the stock percent mapping stays at 100 % until about 2.9 V.
- A real power cut in the middle of a flash write of the copy (the tests above stop the copy by software or cut after it).
- The meaning of status flag `0x02`.
- The way back to Shelly's firmware: the automatic fallback to the stock in the other slot was seen on this unit (a crashing image, a reset in the middle of the copy, 2026-11-20), and the unit was put back to the original dump over UART. A way back over the network (`gen1_ota.py revert`, or the stock updater with Shelly's package) is not logged for this unit.
- `ota.py gen1 send`, `push` and `restore` on a real unit, and with it ESPHome from slot 1: the unit has only run it from slot 0.
- After a UART flash the unit starts only after a button press (the STM has to wake it).

## Way back

Shelly's firmware stays in slot 1. If the new image does not confirm its boot, rBoot starts slot 1 again. A UART adapter is the
last resort ([Recovery over UART](../recovery-uart.md)); the board has five UART pads at the top right.

---

> [!WARNING]
> - **Take a full flash dump first** (it holds your Wi-Fi data, keep it private). A plain ESPHome image written over Shelly's firmware breaks the rBoot layout; use the layout and checklist in the [component's README](https://github.com/oxynatOr/esphome-shelly_ht_gen1#-quick-start).
> - **Never configure GPIO4 or GPIO5.** They are the STM's BOOT0 and NRST lines.
> - **Wipes Wi-Fi and settings.** The unit joins the Wi-Fi from your config; if nothing comes up, power-cycle it and press the button (after a UART flash the unit only starts after a button press).
> - **Flashed it? Tell us,** also when it worked: [open a device report](https://github.com/oxynatOr/free-shelly-ota/issues/new?template=device-report.yml).

[Bootloader and slots](../bootloader-and-slots.md) · [Troubleshooting](../troubleshooting.md) · [Recovery over UART](../recovery-uart.md)
