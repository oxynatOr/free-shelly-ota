# Device pages

[← README](../../README.md) · [Documentation](../README.md) · [Commands](../commands.md) · [Device profiles](../../devices/README.md)

One page per device: the ESPHome config with the partition table that device needs, the pins where they are known, the exact
commands, the log lines to look for and the way back to Shelly OS. Pick your device below, then read
[Commands](../commands.md) for what the options do. The README of the project lists only the devices confirmed on real hardware
(✅ and 🟡); this page lists every profile.

✅ = the whole chain ran on a real device, 🟡 = flashed on a real device, but part of the chain or of the function is not
checked yet, 🔬 = the OTA ran through on a dev board with the [DevKit image](../devkit.md), but not on the real device (the runs: [Dev board runs](../devkit-runs.md)), ⚪ = the package builds and verifies, but nobody has flashed it yet.

## Devices

Jump to: [Gen2](#gen2-esp32) · [Gen3](#gen3-esp32-c3) · [Gen4](#gen4-esp32-c6) · [Gen1](#gen1-esp8266-in-testing). Within a group the confirmed devices come first.

### Gen2 (ESP32)

19 profiles: ✅ 4 · 🟡 2 · 🔬 4 · ⚪ 9

| Device&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp; | Profile&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp; | Partition&nbsp;table&nbsp;&nbsp; | App&nbsp;slot&nbsp;size&nbsp;&nbsp; | State | Note |
| --- | --- | --- | --- | --- | --- |
| [Plus Plug S (V2 hardware, Gen2)](PlusPlugS.md) | `PlusPlugS` | **`0x8000`** | `0x190000` | ✅ | Flashed without UART |
| [Plus Plug IT (Gen2)](PlusPlugIT.md) | `PlusPlugIT` | **`0x8000`** | `0x190000` | ✅ | Flashed without UART |
| [Plus i4 / i4 DC (Gen2)](PlusI4.md) | `PlusI4` | **`0x8000`** | `0x190000` | 🟡 | Flashed over OTA; the inputs and the LED not checked |
| [Plus Uni (Gen2)](PlusUni.md) | `PlusUni` | **`0x8000`** | `0x190000` | 🟡 | Flashed over OTA, ESPHome's bootloader step not checked |
| [Plus 1 (Gen2)](Plus1.md) | `Plus1` | **`0x8000`** | `0x190000` | 🔬 |  |
| [Plus 1PM (Gen2)](Plus1PM.md) | `Plus1PM` | **`0x8000`** | `0x190000` | 🔬 |  |
| [Plus Plug US (Gen2)](PlugUS.md) | `PlugUS` | **`0x8000`** | `0x190000` | 🔬 |  |
| [Plus Plug UK (Gen2)](PlusPlugUK.md) | `PlusPlugUK` | **`0x8000`** | `0x190000` | 🔬 |  |
| [Plus RGBW PM (Gen2)](PlusRGBWPM.md) | `PlusRGBWPM` | **`0x8000`** | `0x190000` | ✅ | Three PWM outputs, voltage and NTC checked; inputs, button, LED not |
| [Plus Wall Dimmer (US, Gen2)](PlusWallDimmer.md) | `PlusWallDimmer` | **`0x8000`** | `0x190000` | ✅ | Needs the external `shelly_wall_dimmer` component, changed |
| [Pro 3EM (Gen2)](Pro3EM.md) | `Pro3EM` | **`0x8000`** | `0x200000` | ⚪ |  |
| [Plus 2PM (Gen2)](Plus2PM.md) | `Plus2PM` | **`0x8000`** | `0x190000` | ⚪ | Not run on the dev board: the stock app restarts in a loop without factory data |
| [Pro 1 (Gen2)](Pro1.md) | `Pro1` | **`0x8000`** | `0x200000` | ⚪ | 2.2.0 layout (`0x300000`): never flashed |
| [Pro 1PM (Gen2)](Pro1PM.md) | `Pro1PM` | **`0x8000`** | `0x200000` | ⚪ | 2.2.0 layout (`0x300000`): never flashed |
| [Pro 2 (Gen2)](Pro2.md) | `Pro2` | **`0x8000`** | `0x200000` | ⚪ | 2.2.0 layout (`0x300000`): never flashed |
| [Pro 2PM (Gen2)](Pro2PM.md) | `Pro2PM` | **`0x8000`** | `0x200000` | ⚪ | 2.2.0 layout (`0x300000`): never flashed |
| [Pro 3 (Gen2)](Pro3.md) | `Pro3` | **`0x8000`** | `0x200000` | ⚪ | 2.2.0 layout (`0x300000`): never flashed |
| [Pro 4PM (Gen2)](Pro4PM.md) | `Pro4PM` | **`0x8000`** | `0x200000` | ⚪ | 2.2.0 layout (`0x300000`): never flashed |
| [Pro RGBWW PM (Gen2)](ProRGBWWPM.md) | `ProRGBWWPM` | **`0x8000`** | `0x200000` | ⚪ | 2.2.0 layout (`0x300000`): never flashed |

### Gen3 (ESP32-C3)

26 profiles: ✅ 10 · 🟡 4 · 🔬 7 · ⚪ 5

| Device&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp; | Profile&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp; | Partition&nbsp;table&nbsp;&nbsp; | App&nbsp;slot&nbsp;size&nbsp;&nbsp; | State | Note |
| --- | --- | --- | --- | --- | --- |
| [Plug M Gen3](PlugMG3.md) | `PlugMG3` | `0x10000` | `0x2a0000` | ✅ | 2.2.0 layout (`0x300000`): confirmed on a real plug |
| [AZ Plug](PlugAZ.md) | `PlugAZ` | **`0xf000`** | `0x280000` | ✅ | Later OTA and relay confirmed; power cycle needed; calibration not checked; 2.2.0 layout (`0x300000`): DevKit-tested |
| [Plug S Gen3](PlugSG3.md) | `PlugSG3` | `0x10000` | `0x2a0000` | ✅ | 2.2.0 layout (`0x300000`): confirmed on two real units |
| [H&T Gen3](HTG3.md) | `HTG3` | **`0xf000`** | `0x280000` | ✅ |  |
| [PM Mini Gen3 (no relay)](MiniPMG3.md) | `MiniPMG3` | **`0xf000`** | `0x280000` | ✅ | Measures only, no relay; 2.2.0 layout (`0x300000`): DevKit-tested |
| [Multicolor Bulb E27 Gen3](RGBCCTBulbG3.md) | `RGBCCTBulbG3` | `0x10000` | `0x280000` | ✅ | 2.2.1 layout (`0x300000`): partly checked |
| [Mini 1 Gen3](Mini1G3.md) | `Mini1G3` | **`0xf000`** | `0x2a0000` | ✅ | 2.2.0 layout (`0x300000`): confirmed on two real units |
| [1 Gen3](S1G3.md) | `S1G3` | **`0xf000`** | `0x2b0000` | ✅ | 2.2.0 layout (`0x300000`): DevKit-tested |
| [2PM Gen3](S2PMG3.md) | `S2PMG3` | `0x10000` | `0x2c0000` | ✅ | Relays and meter not reported; 2.2.0 layout (`0x300000`): partly checked |
| [Plug M Gen3, beta layout](PlugMG3.md#beta-layout) | `PlugMG3-beta` | `0x10000` | `0x300000` | ✅ | Shelly 2.2.0-beta2 only |
| [Plug PM Gen3 (no relay)](PlugPMG3.md) | `PlugPMG3` | `0x10000` | `0x280000` | 🟡 | Flashed over OTA, readings not checked. Measures only, no relay; 2.2.0 layout (`0x300000`): DevKit-tested |
| [Duo Bulb Gen3](DuoBulbG3.md) | `DuoBulbG3` | `0x10000` | `0x280000` | 🟡 | Flashed over OTA and runs; the GPIOs (PWM, from the stock dump) are not confirmed on the hardware; 2.2.0 layout (`0x300000`): DevKit-tested |
| [Mini 1PM Gen3](Mini1PMG3.md) | `Mini1PMG3` | **`0xf000`** | `0x2a0000` | 🟡 | Flashed over OTA (two units); a second OTA, the relay under load and the meter not checked; 2.2.1 layout (`0x300000`): partly checked |
| [1PM Gen3](S1PMG3.md) | `S1PMG3` | **`0xf000`** | `0x2c0000` | 🟡 | Flashed over OTA with the reporter's own tooling, not `ota.py`; meter not checked; 2.2.0 layout (`0x300000`): DevKit-tested |
| [The Pill](Pill.md) | `Pill` | `0x10000` | `0x280000` | 🔬 | 2.2.0 layout (`0x300000`): DevKit-tested |
| [1L Gen3](S1LG3.md) | `S1LG3` | `0x10000` | `0x2b0000` | 🔬 | 2.2.0 layout (`0x300000`): DevKit-tested |
| [2L Gen3](S2LG3.md) | `S2LG3` | `0x10000` | `0x2b0000` | 🔬 | 2.2.0 layout (`0x300000`): DevKit-tested |
| [i4 Gen3](I4G3.md) | `I4G3` | **`0xf000`** | `0x280000` | 🔬 | 2.2.0 layout (`0x300000`): DevKit-tested |
| [Dimmer Gen3](DimmerG3.md) | `DimmerG3` | `0x10000` | `0x300000` | 🔬 |  |
| [Dimmer 0/1-10V PM Gen3](Dimmer0110VPMG3.md) | `Dimmer0110VPMG3` | **`0xf000`** | `0x280000` | 🔬 | 2.2.0 layout (`0x300000`): DevKit-tested |
| [EM Gen3](EMG3.md) | `EMG3` | `0x10000` | `0x280000` | ⚪ |  |
| [3EM-63 Gen3](S3EMG3.md) | `S3EMG3` | `0x10000` | `0x280000` | ⚪ |  |
| [Outdoor Plug S Gen3](OutdoorPlugSG3.md) | `OutdoorPlugSG3` | `0x10000` | `0x2a0000` | 🔬 | 2.2.0 layout (`0x300000`): DevKit-tested |
| [Plus 1 Mini](Plus1Mini.md) | `Plus1Mini` | **`0x8000`** | `0x190000` | ⚪ | ESP32-C3 hardware, sold as Plus Mini |
| [Plus 1PM Mini](Plus1PMMini.md) | `Plus1PMMini` | **`0x8000`** | `0x190000` | ⚪ | ESP32-C3 hardware, sold as Plus Mini |
| [Plus PM Mini (no relay)](PlusPMMini.md) | `PlusPMMini` | **`0x8000`** | `0x190000` | ⚪ | ESP32-C3 hardware, sold as Plus Mini |

### Gen4 (ESP32-C6)

18 profiles: ✅ 3 · 🟡 0 · 🔬 14 · ⚪ 1

| Device&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp; | Profile&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp; | Partition&nbsp;table&nbsp;&nbsp; | App&nbsp;slot&nbsp;size&nbsp;&nbsp; | State | Note |
| --- | --- | --- | --- | --- | --- |
| [Mini 1PM Gen4](Mini1PMG4.md) | `Mini1PMG4` | `0x10000` | `0x300000` | ✅ | Switch input, LED and power under load not reported |
| [Power Strip 4 Gen4](PowerStrip.md) | `PowerStrip` | `0x10000` | `0x300000` | ✅ | Outlets need one full power loss after the first flash; the meter reads about 15 % high with `multiply: 4.0` (not verified) |
| [Mini 1PM Gen4 (Zigbee)](Mini1PMG4.md#zigbee-variant) | `Mini1PMG4ZB` | `0x10000` | `0x300000` | 🔬 |  |
| [i4 Gen4](I4G4.md) | `I4G4` | `0x10000` | `0x300000` | 🔬 | Only the beta 2.2.0-beta1 is in the update API |
| [Dimmer Gen4](DimmerG4.md) | `DimmerG4` | `0x10000` | `0x300000` | 🔬 |  |
| [Dimmer Gen4 US](DimmerG4US.md) | `DimmerG4US` | `0x10000` | `0x300000` | 🔬 | Dimming runs on an STM32 behind a UART; pins and protocol measured on one unit, ESPHome over UART works; `send` not run on a real unit |
| [Dimmer 0/1-10V PM Gen4](Dimmer0110VPMG4.md) | `Dimmer0110VPMG4` | `0x10000` | `0x300000` | 🔬 |  |
| [1 Mini Gen4](Mini1G4.md) | `Mini1G4` | `0x10000` | `0x300000` | 🔬 |  |
| [EM Mini Gen4](MiniEMG4.md) | `MiniEMG4` | `0x10000` | `0x2f0000` | 🔬 |  |
| [Power Strip 4 Gen4 (Zigbee)](PowerStripZB.md) | `PowerStripZB` | `0x10000` | `0x300000` | 🔬 |  |
| [1 Gen4](S1G4.md) | `S1G4` | `0x10000` | `0x300000` | ✅ |  |
| [1PM Gen4](S1PMG4.md) | `S1PMG4` | `0x10000` | `0x300000` | 🔬 |  |
| [2PM Gen4](S2PMG4.md) | `S2PMG4` | `0x10000` | `0x300000` | 🔬 |  |
| [1L Gen4](S1LG4.md) | `S1LG4` | `0x10000` | `0x300000` | 🔬 |  |
| [2L Gen4](S2LG4.md) | `S2LG4` | `0x10000` | `0x300000` | 🔬 |  |
| [EM Gen4](EMG4.md) | `EMG4` | `0x10000` | `0x300000` | ⚪ | 16 MB flash layout: its DevKit image needs a 16 MB board |
| [Plug US Gen4](PlugUSG4.md) | `PlugUSG4` | `0x10000` | `0x300000` | 🔬 |  |
| [Presence Gen4](PresenceG4.md) | `PresenceG4` | `0x10000` | `0x300000` | 🔬 |  |

The partition table offset goes into your ESPHome config as `CONFIG_PARTITION_TABLE_OFFSET`; `build` refuses a config that
does not match the profile. Details per device are on its page.

### Gen1 (ESP8266), in testing

Gen1 has no profile, so `ota.py` cannot update these devices. Shelly's Gen1 update works differently (ESP8266, rBoot, no ESP-IDF partition table), and the way back to Shelly's firmware is different too. What is known and what is still open is in [Research: Shelly Gen1](../research/gen1.md).

🔬 here means: an ESP8266 dev board (a D1 mini) with the model's stock image took ESPHome through Shelly's own updater (`/ota?url=`), in the sequence described in the research page. One real Plug S has been flashed with the test image (🟡 in its row); one real H&T has run ESPHome with its own component (🟡, [page](SHHT-1.md)); one real Shelly 1, 1PM and 2.5 have run ESPHome, powered over UART (🟡 in their rows); no other Gen1 model has. 🟡 means the test image ran on a real unit and part of it was checked. ⚪ means the model was not run or does not run on the bare board.

| Device | SoC | Flash | State | Tracking |
| --- | --- | --- | --- | --- |
| Shelly 1 | ESP8266 | 2 MB ![unconfirmed](https://img.shields.io/badge/-unconfirmed-yellow.svg?style=flat-square) | 🟡 | [#47](https://github.com/oxynatOr/free-shelly-ota/issues/47): ESPHome with the OTA prototype went through the stock updater on an ESP8266 dev board with this model's stock image (2026-10-29/30), not on a real Shelly (that run); boot confirmation read back; on a real unit, powered over UART, ESPHome ran from slot 1, updated with `send`, went back with `revert` and kept a saved relay state ([andrewagner86](https://github.com/andrewagner86), [report](https://github.com/oxynatOr/free-shelly-ota/issues/195#issuecomment-7682541928), 2026-12-13); relay under mains not tested |
| Shelly 1PM | ESP8266 | 2 MB ![unconfirmed](https://img.shields.io/badge/-unconfirmed-yellow.svg?style=flat-square) | 🟡 | [#47](https://github.com/oxynatOr/free-shelly-ota/issues/47): ESPHome with the OTA prototype went through the stock updater on an ESP8266 dev board with this model's stock image (2026-10-29/30), not on a real Shelly (that run); on a real unit, powered over UART, ESPHome ran from slot 1, updated with `send`, went back with `revert` and kept a saved relay state ([andrewagner86](https://github.com/andrewagner86), [report](https://github.com/oxynatOr/free-shelly-ota/issues/195#issuecomment-7682541928), 2026-12-13); relay under mains and the meter under load not tested; a `push` through the fallback network worked; also from the old stock of December 2019 with its older rBoot ([report](https://github.com/oxynatOr/free-shelly-ota/issues/195#issuecomment-7691973741)) |
| [Shelly 2.5](SHSW-25.md) | ESP8266 | 2 MB | 🟡 | [#47](https://github.com/oxynatOr/free-shelly-ota/issues/47): ESPHome with the OTA prototype went through the stock updater on an ESP8266 dev board with this model's stock image (2026-10-29/30), not on a real Shelly. On a real 2.5, [andrewagner86](https://github.com/andrewagner86) ran their own Arduino firmware (not ESPHome) with the same slot 1 fix through the stock updater, from both slots and back to the stock ([report](https://github.com/oxynatOr/free-shelly-ota/issues/47#issuecomment-7477107925), 2026-12-07); relays, inputs and meter not tested; ESPHome on the same 2.5 ran from slot 1, updated with `send`, went back with `revert` and kept a saved relay state ([report](https://github.com/oxynatOr/free-shelly-ota/issues/195#issuecomment-7680703473), 2026-12-13); relays under mains and the meter not tested |
| Shelly i3 | ESP8266 | 2 MB ![unconfirmed](https://img.shields.io/badge/-unconfirmed-yellow.svg?style=flat-square) | 🔬 | [#47](https://github.com/oxynatOr/free-shelly-ota/issues/47): ESPHome with the OTA prototype went through the stock updater on an ESP8266 dev board with this model's stock image (2026-10-29/30), not on a real Shelly |
| Shelly Uni | ESP8266 | 2 MB ![unconfirmed](https://img.shields.io/badge/-unconfirmed-yellow.svg?style=flat-square) | 🔬 | [#47](https://github.com/oxynatOr/free-shelly-ota/issues/47): ESPHome with the OTA prototype went through the stock updater on an ESP8266 dev board with this model's stock image (2026-10-29/30), not on a real Shelly |
| Shelly Plug S | ESP8266 | 2 MB (read on a real Plug S) | 🟡 | [#47](https://github.com/oxynatOr/free-shelly-ota/issues/47): a Plug S owner ran the test image through the stock updater on a real plug on v1.14.0 (one update, stock already in slot 1, [report](https://github.com/oxynatOr/free-shelly-ota/issues/47#issuecomment-6807795983), 2026-11-11): the access point `plugs-test` came up after about 30 s and the button switched the relay, so button `GPIO13` and relay `GPIO15` work with ESPHome. Reported in follow-ups: the rBoot config reads as confirmed (current slot 0, previous slot 1, flag 0, attempts 0), the plug comes back reliably after being unplugged several times, and the relay is off after plugging in and switched on by the button. Second round: a newer image sent over the plug's network (`send`) started, and `revert` brought the stock back with its settings ([report](https://github.com/oxynatOr/free-shelly-ota/issues/47#issuecomment-6810022283)); installing ESPHome again through Shelly's updater did not work on that plug; cause found on the dev board (byte 9 of the rBoot config stays 1 after `revert`, fixed in `revert`); after the owner cleared that byte once over UART the update URL installed ESPHome again on the real plug ([report](https://github.com/oxynatOr/free-shelly-ota/issues/47#issuecomment-6856467981)), the config afterwards read as confirmed, and a lamp on the plug lights when the relay is on. Third round: `revert` with the fixed image and installing again without UART worked ([report](https://github.com/oxynatOr/free-shelly-ota/issues/47#issuecomment-6863218352)); both LEDs and the meter pins work (a 41 W lamp read 250 V, 0.24 A, 48.5 W before calibration). Fourth round ([report](https://github.com/oxynatOr/free-shelly-ota/issues/47#issuecomment-7116160289)): the meter was calibrated against a Shelly Plus Plug S V2 with four loads (voltage 0.9186, current 0.8499, power 0.8649, about 0.3 % residual on voltage and power); the factors come from one plug. Since December 2026 an image with the `Cache_Read_Enable` wrap also runs from slot 1, so one package through the stock updater is enough; that is a dev board result (Shelly 1, 2.5 and Plug S layouts), not seen on a real plug yet. A second plug (2026-12-14, [andrewagner86](https://github.com/andrewagner86), [report](https://github.com/oxynatOr/free-shelly-ota/issues/195#issuecomment-7691973741), closed, on mains, no UART) came from tasmota-to-mgos: ESPHome started only after a package that also wrote Shelly's bootloader (`make_stock_pkg.py --write-boot`); then relay, `send`, `revert` and installing again worked from slot 0, and the NTC read 33.5 °C. Before that the sequence ran on an ESP8266 dev board with this model's stock image (2026-10-29/30). Test image and [guide draft](https://github.com/oxynatOr/free-shelly-ota/tree/main/experimental/gen1/PLUGS-TEST.md), for testers only |
| Shelly Plug US | ESP8266 | 2 MB ![unconfirmed](https://img.shields.io/badge/-unconfirmed-yellow.svg?style=flat-square) | 🔬 | [#47](https://github.com/oxynatOr/free-shelly-ota/issues/47): ESPHome with the OTA prototype went through the stock updater on an ESP8266 dev board with this model's stock image (2026-10-29/30), not on a real Shelly; boot confirmation read back |
| Shelly RGBW2 | ESP8266 | 2 MB ![unconfirmed](https://img.shields.io/badge/-unconfirmed-yellow.svg?style=flat-square) | 🔬 | [#47](https://github.com/oxynatOr/free-shelly-ota/issues/47): ESPHome with the OTA prototype went through the stock updater on an ESP8266 dev board with this model's stock image (2026-10-29/30), not on a real Shelly; boot confirmation read back |
| Shelly Bulb | ESP8266 | 2 MB ![unconfirmed](https://img.shields.io/badge/-unconfirmed-yellow.svg?style=flat-square) | 🔬 | [#47](https://github.com/oxynatOr/free-shelly-ota/issues/47): ESPHome with the OTA prototype went through the stock updater on an ESP8266 dev board with this model's stock image (2026-10-29/30), not on a real Shelly; boot confirmation read back |
| Shelly Duo | ESP8266 | 2 MB ![unconfirmed](https://img.shields.io/badge/-unconfirmed-yellow.svg?style=flat-square) | 🔬 | [#47](https://github.com/oxynatOr/free-shelly-ota/issues/47): ESPHome with the OTA prototype went through the stock updater on an ESP8266 dev board with this model's stock image (2026-10-29/30), not on a real Shelly; boot confirmation read back |
| Shelly Vintage | ESP8266 | 2 MB ![unconfirmed](https://img.shields.io/badge/-unconfirmed-yellow.svg?style=flat-square) | 🔬 | [#47](https://github.com/oxynatOr/free-shelly-ota/issues/47): ESPHome with the OTA prototype went through the stock updater on an ESP8266 dev board with this model's stock image (2026-10-29/30), not on a real Shelly; boot confirmation read back |
| Shelly Dimmer | ESP8266 | 2 MB ![unconfirmed](https://img.shields.io/badge/-unconfirmed-yellow.svg?style=flat-square) | 🔬 | [#47](https://github.com/oxynatOr/free-shelly-ota/issues/47): ESPHome with the OTA prototype went through the stock updater on an ESP8266 dev board with this model's stock image (2026-10-29/30), not on a real Shelly; boot confirmation read back |
| Shelly Dimmer 2 | ESP8266 | 2 MB ![unconfirmed](https://img.shields.io/badge/-unconfirmed-yellow.svg?style=flat-square) | 🔬 | [#47](https://github.com/oxynatOr/free-shelly-ota/issues/47): ESPHome with the OTA prototype went through the stock updater on an ESP8266 dev board with this model's stock image (2026-10-29/30), not on a real Shelly; boot confirmation read back |
| Shelly 1L | ESP8266 | 2 MB ![unconfirmed](https://img.shields.io/badge/-unconfirmed-yellow.svg?style=flat-square) | ⚪ | [#47](https://github.com/oxynatOr/free-shelly-ota/issues/47): the stock image does not boot on the bare dev board (boot loop), so the chain could not be run |
| Shelly 2 | ESP8266 | 2 MB ![unconfirmed](https://img.shields.io/badge/-unconfirmed-yellow.svg?style=flat-square) | ⚪ | [#47](https://github.com/oxynatOr/free-shelly-ota/issues/47): as the 1L: the stock image does not boot on the bare dev board |
| Shelly EM | ESP8266 | 2 MB ![unconfirmed](https://img.shields.io/badge/-unconfirmed-yellow.svg?style=flat-square) | ⚪ | [#47](https://github.com/oxynatOr/free-shelly-ota/issues/47): as the 1L: the stock image does not boot on the bare dev board |
| Shelly 3EM | ESP8266 | 2 MB ![unconfirmed](https://img.shields.io/badge/-unconfirmed-yellow.svg?style=flat-square) | ⚪ | [#47](https://github.com/oxynatOr/free-shelly-ota/issues/47): as the 1L: the stock image does not boot on the bare dev board |
| [Shelly H&T](SHHT-1.md) | ESP8266 | 2 MB | 🟡 | One real unit: installed over the network from the factory dump, hourly wake on a battery for a week, Home Assistant, updates from the ESPHome Builder, pins measured; own component repository [esphome-shelly_ht_gen1](https://github.com/oxynatOr/esphome-shelly_ht_gen1). The stock image stays silent on the bare dev board (it sleeps without its STM co-processor) |
| Shelly Plug (SHPLG2-1) | ESP8266 | 4 MB ![unconfirmed](https://img.shields.io/badge/-unconfirmed-yellow.svg?style=flat-square) | ⚪ | [#47](https://github.com/oxynatOr/free-shelly-ota/issues/47): other layout (slot 0 at `0x100000`): ESPHome crashes right after rBoot starts it, the cache mapping of the second megabyte is not solved |

## Where devices differ

- **Partition table at `0xf000`:** [H&T Gen3](HTG3.md), [PM Mini Gen3](MiniPMG3.md), [Mini 1 Gen3](Mini1G3.md) and [Mini 1PM Gen3](Mini1PMG3.md). A default
  ESPHome build uses ESP-IDF's default `0x8000` and does not match.
- **Classic ESP32 (Gen2):** the [Plus i4](PlusI4.md), [Plus Plug S](PlusPlugS.md), [Plus Plug IT](PlusPlugIT.md), [Plus Uni](PlusUni.md) and [Pro 3EM](Pro3EM.md). Partition table at
  `0x8000`, bootloader at `0x1000`, and the ESPHome build needs the 80 MHz flash frequency. Flash is 4 MB, except on the Pro 3EM
  (16 MB, so `flash_size: 16MB`, and an extra `emdata` partition).
- **Bootloader `min_version` 1.0.9:** every profile sets it, because a device that runs Shelly's loader 1.0.3 would otherwise skip
  ESPHome's bootloader (the default is one patch above the official loader, 1.0.3; a test checks that no profile lacks it). Background:
  [Bootloader and slots](../bootloader-and-slots.md).
- **Variants:** `PowerStripZB` and `Mini1PMG4ZB` are the Zigbee firmware of the same hardware as `PowerStrip` and `Mini1PMG4`.
  The Power Strip variant has its own page, the Mini variant a section on the Mini 1PM Gen4 page.

## What a page contains

The pages follow the same layout, so you can jump to the part you need:

1. **Header:** badges for the state and the chip, quick links, and a table with profile, flash size, official package version, partition table, app slot size and,
   where one exists, the ESPHome device page; below it a NOTE on what was confirmed or checked (not on ⚪ devices).
2. **Before you start:** one line with the checks (stock firmware, IP address, reachability, config, UART adapter); what only applies to the model is listed under "Also".
3. **ESPHome config:** the `esp32:` and `ota:` block to copy, with the partition CSV from `partitions/`.
4. **Pins:** what was read from the stock firmware or taken from a working config (not on every page).
5. **Flash it:** the `fetch`, `build`, `send` commands for this profile as numbered steps, including `--dry-run`.
6. **What to expect:** the lines `send` shows at the default log level, in order, as a table.
7. **Notes for this device:** things that only apply to this model.
8. **Way back:** how to get Shelly OS back, with `restore` or over UART.

Every page ends with the same box: the package wipes Wi-Fi and settings, there is no way back over the network once ESPHome's bootloader runs, and the request for a device report. The sentences are the same on every page on purpose, and a test keeps them so.

The pages have no photos and no complete configs. Product photos, pin photos and example configs belong on the ESPHome device page that a page links
where one exists, and ready-made configs in [`oxynatOr/esphome-configs`](https://github.com/oxynatOr/esphome-configs).

## Related pages

| Page | What is in it |
| --- | --- |
| [Commands](../commands.md) | `fetch`, `build`, `send`, `restore`, `log` and the rest, with all options |
| [Bootloader and slots](../bootloader-and-slots.md) | Why ESPHome's bootloader is shipped, `min_version`, why the app must land in slot 0 |
| [Troubleshooting](../troubleshooting.md) | Header errors, empty log, battery devices, eFuse, power cycle |
| [Recovery over UART](../recovery-uart.md) | Back to Shelly OS with `esptool` |
| [Credential check](../credential-check.md) | Secrets inside images and packages |

## Your device is not listed

[Request it](https://github.com/oxynatOr/free-shelly-ota/issues/new?template=new-device.yml), or run
`python ota.py add-device <official.zip>` to create a profile from an official package (`--parent <base device>` for a
variant). If you flashed one of the devices above, a report helps, also when it worked:
[open a device report](https://github.com/oxynatOr/free-shelly-ota/issues/new?template=device-report.yml).
