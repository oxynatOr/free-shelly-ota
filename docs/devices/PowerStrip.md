# Shelly Power Strip 4 Gen4

[← README](../../README.md) · [All devices](README.md) · [Commands](../commands.md)

![State: confirmed](https://img.shields.io/badge/state-confirmed-brightgreen.svg?style=flat-square)
![Generation: 4](https://img.shields.io/badge/gen-4-lightgrey.svg?style=flat-square)
![Chip: ESP32-C6](https://img.shields.io/badge/chip-ESP32--C6-blue.svg?style=flat-square)

[🧰 Before you start](#before-you-start) · [⚙️ Config](#esphome-config) · [📍 Pins](#pins) · [⚡ Flash it](#flash-it) · [👀 What to expect](#what-to-expect) · [↩️ Way back](#way-back)

## At a glance

| Fact | Value |
| --- | --- |
| **State** | ✅ confirmed ([what ran](#what-ran-on-real-hardware)) |
| **Profile** | `PowerStrip` |
| **Package** | 2.1.0 (stable) |
| **Partition table** | `0x10000`, app slot `0x300000` |
| **Bootloader `min_version`** | `1.0.9` (set in the profile) |
| **ESPHome device page** | [Shelly Power Strip 4 Gen4](https://devices.esphome.io/devices/shelly-power-strip-4-gen4/) |

## What ran on real hardware

| What | Result |
| --- | --- |
| From stock 2.2.0 with a plain package, then a later ESPHome OTA | ✅ runs ([Laboe3000](https://github.com/Laboe3000), [#180](https://github.com/oxynatOr/free-shelly-ota/issues/180), reported 2026-12-06) |
| Outlets, buttons, LED ring and both meter chips | ✅ work ([Laboe3000](https://github.com/Laboe3000), [#180](https://github.com/oxynatOr/free-shelly-ota/issues/180)); the outlets need one full power loss after the first flash ([pad hold](#notes-for-this-device)) |
| Thread (OpenThread), with a later OTA over Thread | ✅ works ([Laboe3000](https://github.com/Laboe3000), [#180](https://github.com/oxynatOr/free-shelly-ota/issues/180)) |
| Metering on two strips under load | ✅ tested by miguelangel-nubla ([devices.esphome.io PR #1811](https://github.com/esphome/devices.esphome.io/pull/1811)) |
| Metering against a multimeter, one strip, about 3.65 A | ✅ 3 to 4 % high with `multiply: 4.0` ([Laboe3000](https://github.com/Laboe3000), [#180](https://github.com/oxynatOr/free-shelly-ota/issues/180#issuecomment-7801718258); [details](#notes-for-this-device)) |

> [!NOTE]
> **Package 2.1.0**
>
> - **Stable since 2026-10-14.**
> - **Same as 2.0.1** in bootloader, partition table and filesystem.
> - **Earlier hardware runs** were made with 2.0.1.

<details>
<summary>Report behind the rows of #180</summary>

**Confirmed (reported 2026-12-06, thanks to [Laboe3000](https://github.com/Laboe3000),
[#180](https://github.com/oxynatOr/free-shelly-ota/issues/180)):** `PowerStrip` from stock 2.2.0 (updated once in Shelly's web
interface) with a plain package (no `--esphome-factory`). The installer replaced the bootloader (current `1.0.3`, minimum `1.0.9`,
21760 bytes), the progress ran to 100 % and `send` ended with `Done: update installed, the device confirmed it`; the eFuse note appeared
(FW signatures: want 07, got 00) and the update succeeded anyway. The device joined Wi-Fi and Home Assistant (API with encryption).

</details>

## Before you start

Check first:

- [ ] the device runs Shelly's own firmware, not ESPHome yet
- [ ] you know its IP address (`--ip`), or this PC is on the device's own access point (default `192.168.33.1`)
- [ ] the device can reach this PC: same network, port 8000 (`--port`) not blocked
- [ ] your ESPHome config uses the partition table below and is compiled
- [ ] a UART adapter is at hand as your way back ([Recovery over UART](../recovery-uart.md))

Also:

- [ ] The strip runs Shelly firmware 2.0.1: from stock 1.7.99 a direct `send` did not work, so update once with Shelly first or run `python ota.py restore PowerStrip` (see Notes).

### Quick path

Only after the checks above and the safety box at the end. The long version is under [Flash it](#flash-it).

```
python ota.py fetch PowerStrip --insecure
python ota.py build PowerStrip app.ota.bin --esphome-factory app.factory.bin --esphome-yaml shelly-power-strip-gen4.yaml
python ota.py send PowerStrip out/PowerStrip-app-<date>.zip --ip <device IP>
```

## ESPHome config

> [!IMPORTANT]
> `build` refuses a config without Shelly's partition table. Copy `partitions/PowerStrip-stock.csv` from this repository next to your
> YAML and keep `CONFIG_PARTITION_TABLE_OFFSET: "0x10000"`.

```yaml
esphome:
  platformio_options:                # the C6 needs the 80 MHz flash header, otherwise `build` refuses
    board_build.flash_mode: dio
    board_build.f_flash: 80000000L
    board_build.flash_size: 8MB

esp32:
  variant: ESP32C6
  board: esp32-c6-devkitc-1
  flash_size: 8MB
  partitions: PowerStrip-stock.csv        # copy from partitions/ in this repository
  framework:
    type: esp-idf
    sdkconfig_options:
      CONFIG_PARTITION_TABLE_OFFSET: "0x10000"
    advanced:
      enable_ota_rollback: false

ota:
  - platform: esphome
    allow_partition_access: true
```

> [!TIP]
> The [ESPHome device page](https://devices.esphome.io/devices/shelly-power-strip-4-gen4/) has the pins and an example config. Replace its `esp32:` block with the one above, or `build` refuses it.

## Pins

| Function | Pin | Source |
| --- | --- | --- |
| SPI MISO / MOSI / SCLK | GPIO12 / GPIO11 / GPIO13 | stock boot log (`SPI2 init ok`) |
| ADE7953 chip select (chip 0 = outlets 4+3 / chip 1 = outlets 2+1) | GPIO15 / GPIO10 | stock boot log (`CS0/1/2: 15/10/-1`); the outlet mapping from the stock firmware and PR #1811 |
| ADE7953 IRQ (chip 0 / chip 1) | GPIO5 / GPIO6 | measured by resetting each chip and watching the line (PR #1811); an earlier version of this page said GPIO6 / GPIO7 |
| Relays 1 to 4 | GPIO4 / GPIO2 / GPIO3 / GPIO1 | confirmed on a real strip ([#180](https://github.com/oxynatOr/free-shelly-ota/issues/180)) |
| Buttons 1 to 4 (pull-up, inverted) | GPIO20 / GPIO22 / GPIO23 / GPIO21 | confirmed on a real strip (#180) |
| LED ring (WS2812, 12 LEDs, 3 per outlet) | GPIO18 | confirmed on a real strip (#180) |

The ADE7953 chip select and IRQ pins above were confirmed on the same strip: both chips answer, voltage and frequency read correctly (#180).

## Flash it

1. **Install the requirements** (once):

   ```
   pip install -r requirements.txt
   ```

2. **Fetch** the official package:

   ```
   python ota.py fetch PowerStrip --insecure
   ```

3. **Build:** put your app into it; the ZIP goes to `out/`:

   ```
   python ota.py build PowerStrip app.ota.bin --esphome-factory app.factory.bin --esphome-yaml shelly-power-strip-gen4.yaml
   ```

4. **Check the device** first. Nothing is sent:

   ```
   python ota.py send PowerStrip out/PowerStrip-app-<date>.zip --ip <device IP> --dry-run
   ```

5. **Flash it** (the log goes to a file with `--log-file`):

   ```
   python ota.py send PowerStrip out/PowerStrip-app-<date>.zip --ip <device IP> --log-file
   ```

`app.ota.bin` and `app.factory.bin` are the two files ESPHome compiles. `--dry-run` only checks the device and, for this
package, reads the update target slot. Command reference: [Commands](../commands.md).

## What to expect

`send` shows these lines at the default log level, in this order:

| # | Log line | Meaning |
| --- | --- | --- |
| 1 | `Update target slot: 0 ...` | The slot check of `send`. Anything else: run `python ota.py restore PowerStrip` first |
| 2 | `Device: The bootloader will be replaced ...` (raw log: `Boot: cur ... min ... update? 1`) | The installer will write ESPHome's bootloader. `WARNING: ESPHome's bootloader was NOT written` (`update? 0`) means it will not: build again with a higher `--boot-min-version` ([why](../bootloader-and-slots.md#is-the-new-bootloader-really-written-min_version)) |
| 3 | The progress (`Update: ... %`, one line that updates in place) up to 100 %, then `Done: update installed, the device confirmed it` | The device restarts into ESPHome |

## Notes for this device

- **Stock 1.7.99: update first.** A direct `send` did not work.

  <details>
  <summary>Details</summary>

  **Stock 1.7.99:** a direct `send` did not work: the installer wrote to slot 1 and the old app in `app_0` started again,
  although the update reported success. `send` now reads the target slot first and refuses; after one official update to
  2.0.1 (or `ota.py restore PowerStrip`) a new `send` targeted slot 0 and ESPHome started
  ([slot rule](../bootloader-and-slots.md#the-app-must-land-in-slot-0)). The 1.7.99 installer also left the old partition
  table (no `scratch`); after 2.0.1 it was the new one.

  </details>

- **`min_version`.** With `1.0.9` the installer wrote ESPHome's bootloader.

  <details>
  <summary>Details</summary>

  **`min_version`:** with `1.0.9` the installer wrote ESPHome's bootloader (hardware-confirmed).

  </details>

- **UART log after a good install.** The expected lines are listed below.

  <details>
  <summary>Details</summary>

  **After a good install** the UART log shows `ESP-IDF ... 2nd stage bootloader`, `ota data partition invalid and no factory,
  will try all partitions` (expected) and `Loaded app from partition at offset 0x20000`.

  </details>

- **OTA encryption.** The owner's build requires it, the example config has none.

  <details>
  <summary>Details</summary>

  **OTA encryption:** the owner's build requires it (`Encryption: required`); the example config has no `encryption:` entry.

  </details>

- **Metering needs a factor.** ESPHome reads current and power too low, two outlets with reversed sign.

  <details>
  <summary>Details</summary>

  **Metering** (from [PR #1811](https://github.com/esphome/devices.esphome.io/pull/1811), tested on two strips; the stock side read from the 1.7.99 firmware, not tested here):
  - Outlets 4 and 3 are measured by chip 0 (channel A and B), outlets 2 and 1 by chip 1. Channel B of both chips is wired with reversed polarity, so the active power of outlets 3 and 1 needs a factor of -1 (the stock firmware uses a negative scale there too).
  - ESPHome reads the current and power about four times too low with its fixed constants. The stock firmware sets the PGA to 8x on both current channels; ESPHome's constants fit 4x. The ESPHome device page uses a `multiply: 4.0` filter instead of the PGA setting, because chip 1 comes back in its power-on state after every ESP32 reboot and loses what ESPHome wrote in setup.

  </details>

- **Pad hold: after the first flash, unplug the strip once.** Until then the outlets stay dead.

  <details>
  <summary>Details</summary>

  **Pad hold: the outlets stay dead until a full power loss.** After the flash the buttons were seen at once, but the relays did not
  switch and all LED rings stayed red; a lamp stayed dark on all four outlets. After unplugging the strip for more than 30 s the relays
  worked. This matches the pad hold of the Gen4 ([1 Gen4 page](S1G4.md)): Shelly's firmware leaves the hold on the relay and LED pins, and a soft
  reset keeps it. The reporter also released the hold for GPIO1 to GPIO4 and GPIO18 with `gpio_hold_dis()` at `on_boot` priority 900;
  they did not test whether that alone is enough without the power cycle. **After the first flash, unplug the strip once.**

  </details>

- **Meter calibration: `multiply: 4.0` read 3 to 4 % high on one strip.**

  <details>
  <summary>Details</summary>

  **Metering** (measured by [Laboe3000](https://github.com/Laboe3000), [#180](https://github.com/oxynatOr/free-shelly-ota/issues/180#issuecomment-7801718258),
  reported 2026-12-17): a multimeter (AC current) against ESPHome, a toaster of about 850 W on one outlet after the other. Reference
  power is 231.2 V (same multimeter) times the measured current. The last two columns are the `multiply` values that would match,
  instead of 4.0 (outlets 3 and 1 are channel B, so their value is negative).

  | Outlet | Multimeter | ESPHome with 4.0 | Matching `multiply`, current | Matching `multiply`, power |
  | --- | --- | --- | --- | --- |
  | 1 | 3.66 A | 3.77 A / 873.4 W | 3.883 | 3.875 |
  | 2 | 3.64 A | 3.81 A / 878.6 W | 3.822 | 3.831 |
  | 3 | 3.64 A | 3.75 A / 866.9 W | 3.883 | 3.883 |
  | 4 | 3.64 A | 3.78 A / 875.6 W | 3.852 | 3.845 |

  Voltage: ESPHome showed 233.6 V against 231.2 V (factor 0.99).

  This is **one unit at one load** (about 3.65 A). Small loads are not calibrated: a 3.2 W LED lamp showed 2.8 to 5 W. An earlier
  reading of 65 to 67 W on a 57 W halogen lamp was, by the reporter's account, mostly what the lamp really draws; the "about 15 %
  too high" this page stated before was not a metering error. Calibrate your own strip if the numbers matter.

  </details>

- **Thread.** Switching from Wi-Fi to OpenThread worked.

  <details>
  <summary>Details</summary>

  **Thread:** the reporter switched the strip from Wi-Fi to OpenThread (FTD) with a normal ESPHome OTA. ESPHome refuses OpenThread
  together with Wi-Fi unless `border_router` is configured, so the `wifi:` block had to go. The strip joined their Thread network and a
  later OTA over Thread worked. Home Assistant's ESPHome integration kept the old IP; they entered `shelly-powerstrip.local` as the host
  by hand (the hostname of their config).

  </details>

- **Not reported** in #180: some `send` lines, the config, UART access.

  <details>
  <summary>Details</summary>

  Not reported: the `Update target slot` and `Will write to slot` lines of `send`, their ESPHome config (the field of the report was empty),
  and whether he has UART access.

  </details>

## Way back

From ESPHome, [UART](../recovery-uart.md) and your flash backup are the way back.

> [!NOTE]
> `restore` is a reset, not a way back: while Shelly's firmware still runs, `python ota.py restore PowerStrip` sends the official
> firmware again. Once ESPHome's bootloader runs, it gets no answer.

---

> [!WARNING]
> - **Wipes Wi-Fi and settings.** ESPHome opens its own access point or joins the Wi-Fi from your config; if nothing comes up, power-cycle the device ([help](../troubleshooting.md#esphome-does-not-start-after-the-update)).
> - **No sure way back over the network** once ESPHome's bootloader runs: `restore` gets no answer, only UART always brings Shelly OS back ([Recovery over UART](../recovery-uart.md)). Take a flash backup first if you can.
> - **The config is yours.** The tool checks the package, not your ESPHome config: pins, relay and limits are your responsibility, and a wrong `ota:`, `api:` or Wi-Fi setting can leave the device unreachable (then only UART helps). Test the config on a dev board first.
> - **Flashed it? Tell us,** also when it worked: [open a device report](https://github.com/oxynatOr/free-shelly-ota/issues/new?template=device-report.yml).

[Bootloader and slots](../bootloader-and-slots.md) · [Troubleshooting](../troubleshooting.md) · [Recovery over UART](../recovery-uart.md)
