# Shelly Nolu Mosaic

[← README](../../README.md) · [All devices](README.md) · [Commands](../commands.md)

![State: confirmed](https://img.shields.io/badge/state-confirmed-brightgreen.svg?style=flat-square)
![Generation: 4](https://img.shields.io/badge/gen-4-lightgrey.svg?style=flat-square)
![Chip: ESP32-C6](https://img.shields.io/badge/chip-ESP32--C6-blue.svg?style=flat-square)

[🧰 Before you start](#before-you-start) · [⚙️ Config](#esphome-config) · [📍 Pins](#pins) · [⚡ Flash it](#flash-it) · [👀 What to expect](#what-to-expect) · [↩️ Way back](#way-back)

Gen4 / ESP32-C6, an LED light made of 10 modules with one LED each (`S4NL-0A11EUM`), with an infrared receiver, a microphone for sound effects, Matter and Zigbee. Shelly's other Nolu lights (Hexo, Floor, Bars, Trigon) have no profile yet.

## At a glance

| Fact | Value |
| --- | --- |
| **State** | ✅ confirmed ([what ran](#what-ran-on-real-hardware)) |
| **Profile** | `NoluMosaic` |
| **Package** | 2.2.2-nolu |
| **Partition table** | `0x10000`, app slot `0x300000` |

## What ran on real hardware

| What | Result |
| --- | --- |
| One unit (`S4NL-0A11EUM`) from 2.1.99-noluprod2, 2026-12-31: `restore` to 2.2.2 (slot 1), then `send` | ✅ slot 0, bootloader replaced (`Boot: cur 010004ff, min 010009ff, update? 1`), `ota_success` |
| ESPHome 2026.12.3 on it | ✅ joined the Wi-Fi; after a power cut the LEDs work, the colours are right (`RGB`) and the button switches the light |
| A later ESPHome OTA | ✅ ran from `app_1` (`0x400000`) afterwards, `Boot seems successful` |
| The infrared remote | ✅ all 19 keys received, with the [codes below](#codes-of-the-remote) |
| The way back over UART | ✅ the full 8 MB backup written with `write-flash 0x0`; Shelly OS 2.1.99-noluprod2 booted from it (loader 1.0.3) and opened its access point; then an 8 MB backup of the ESPHome state written back the same way, and ESPHome booted from `app_1` again |
| eFuses, read before the updates and after them | one bit more in `BLOCK3` (byte 7: `00` → `01`), permanent; Shelly OS from the backup and ESPHome both boot with it ([eFuse](../background.md#efuse)) |
| The microphone, read with an `adc` sensor on GPIO4 | ✅ about 65 to 200 mV of swing in a quiet room, 1700 to 2000 mV when clapping; it also works with the LED supply (GPIO2) off |

Not checked yet: `color_correct` above 50%.

## Before you start

Check first:

- [ ] the device runs Shelly's own firmware, not ESPHome yet
- [ ] you know its IP address (`--ip`), or this PC is on the device's own access point (default `192.168.33.1`)
- [ ] the device can reach this PC: same network, port 8000 (`--port`) not blocked
- [ ] your ESPHome config uses the partition table below and is compiled
- [ ] a UART adapter is at hand as your way back ([Recovery over UART](../recovery-uart.md))

### Quick path

Only after the checks above and the safety box at the end. The long version is under [Flash it](#flash-it).

```
python ota.py fetch NoluMosaic
python ota.py build NoluMosaic app.ota.bin --esphome-factory app.factory.bin --esphome-yaml app.yaml
python ota.py send NoluMosaic out/NoluMosaic-app-<date>.zip --ip <device IP>
```

## ESPHome config

> [!IMPORTANT]
> `build` refuses a config without Shelly's partition table. Copy `partitions/NoluMosaic-stock.csv` from this repository next to your
> YAML and keep `CONFIG_PARTITION_TABLE_OFFSET: "0x10000"`.

```yaml
esphome:
  name: nolu-mosaic
  friendly_name: "Nolu Mosaic"
  platformio_options:                # the C6 needs the 80 MHz flash header; without it `build` may refuse to replace the bootloader
    board_build.flash_mode: dio
    board_build.f_flash: 80000000L
    board_build.flash_size: 8MB

esp32:
  variant: ESP32C6
  board: esp32-c6-devkitc-1
  flash_size: 8MB
  partitions: NoluMosaic-stock.csv        # copy from partitions/ in this repository
  framework:
    type: esp-idf
    sdkconfig_options:
      CONFIG_PARTITION_TABLE_OFFSET: "0x10000"
    advanced:
      enable_ota_rollback: false

logger:
  hardware_uart: UART0                    # keep it: the default USB port uses GPIO12, the IR receiver

api:
  encryption:
    key: !secret api_key

ota:
  - platform: esphome
    allow_partition_access: true

wifi:
  ssid: !secret wifi_ssid
  password: !secret wifi_password
  ap:
    password: !secret ap_password

captive_portal:

# Supply of the LEDs: high = on. Without it the LEDs stay dark.
power_supply:
  - id: led_power
    pin: GPIO2
    enable_time: 50ms
    keep_on_time: 5s

light:
  - platform: esp32_rmt_led_strip
    id: mosaic
    name: "Mosaic"
    pin: GPIO23
    num_leds: 10                          # one per module; set your number if the chain is longer or shorter
    chipset: WS2812
    channel_colors: RGB                   # confirmed on a real unit
    power_supply: led_power
    color_correct: [50%, 50%, 50%]        # careful start, not a known limit: the stock web interface goes up to 100%
    restore_mode: RESTORE_DEFAULT_OFF
    effects:
      - addressable_rainbow:
      - addressable_color_wipe:
      - addressable_scan:

binary_sensor:
  - platform: gpio
    id: button_input
    name: "Button"
    pin:
      number: GPIO21
      mode:
        input: true
        pullup: true
      inverted: true
    filters:
      - delayed_on_off: 20ms
    on_press:
      - light.toggle: mosaic

# Writes the NEC codes of the remote to the log. "dump: all" also prints a lot of noise.
remote_receiver:
  pin:
    number: GPIO12
    inverted: true
  dump:
    - nec

sensor:
  - platform: internal_temperature
    name: "Chip temperature"
```

The config has the light, the button and the infrared receiver. It has **no overtemperature protection**.

## Pins

| Function | Pin | Status |
| --- | --- | --- |
| LED data (10 LEDs, WS2812B timing, 24 bit, no white channel) | GPIO23 | confirmed on a real unit under ESPHome |
| LED supply | GPIO2, high = on | confirmed on a real unit under ESPHome |
| Button | GPIO21, low = pressed | confirmed on a real unit under ESPHome |
| Infrared receiver | GPIO12, inverted | confirmed on a real unit under ESPHome |
| Microphone (analog, stock samples it at 10240 Hz) | GPIO4 | confirmed on a real unit under ESPHome (`adc`, 12 dB) |
| Colour order of the LEDs | RGB | confirmed on a real unit under ESPHome |

Source: the stock boot log and a flash dump of one real unit on 2.1.99-noluprod2. The factory data of that unit has an empty `pins` entry, so the pins are the ones built into the app. "Not confirmed" means: nobody has reported the pin working under ESPHome.

- **GPIO12 is also a USB pin** (D-) of the ESP32-C6. ESPHome warns about it; keep the logger on `UART0`.
- **GPIO4 is a strapping pin.** ESPHome has no ready-made component for the stock sound effects; the config leaves the microphone out.
- **Console:** UART0 on GPIO16 (TX) and GPIO17 (RX), 115200 baud.
- **The green LED on the controller** is most likely wired to the supply, not to a pin: on a real unit it looked the same while the flash was read in download mode (no firmware running) and during the update. The config has no entry for it.

### Codes of the remote

NEC, address `0x7F80` for every key. Read from the stock firmware and seen in the ESPHome log for all 19 keys of the real remote.

| Key | Command | Key | Command |
| --- | --- | --- | --- |
| On | `0xED12` | Red | `0xFF00` |
| Off | `0xE11E` | Green | `0xF00F` |
| Brighter | `0xF50A` | Blue | `0xE619` |
| Darker | `0xF30C` | White | `0xF20D` |
| Next effect | `0xFD02` | Effect 1 | `0xFE01` |
| Previous effect | `0xF708` | Effect 2 | `0xFC03` |
| Faster | `0xF906` | Effect 3 | `0xF807` |
| Slower | `0xFB04` | Effect 4 | `0xF609` |
| Next color | `0xE01F` | Auto | `0xFA05` |
| Previous color | `0xF10E` | | |

One key as an example; add it to `binary_sensor:` and repeat it for the others:

```yaml
  - platform: remote_receiver
    id: remote_on
    internal: true
    nec:
      address: 0x7F80
      command: 0xED12
    on_press:
      - light.turn_on: mosaic
```

## Flash it

1. **Install the requirements** (once):

   ```
   pip install -r requirements.txt
   ```

2. **Fetch** the official package:

   ```
   python ota.py fetch NoluMosaic
   ```

3. **Build:** put your app into it; the ZIP goes to `out/`:

   ```
   python ota.py build NoluMosaic app.ota.bin --esphome-factory app.factory.bin --esphome-yaml app.yaml
   ```

4. **Check the device** first. Nothing is sent:

   ```
   python ota.py send NoluMosaic out/NoluMosaic-app-<date>.zip --ip <device IP> --dry-run
   ```

5. **Flash it** and watch the log:

   ```
   python ota.py send NoluMosaic out/NoluMosaic-app-<date>.zip --ip <device IP> --watch 120
   ```

`app.ota.bin` and `app.factory.bin` are the two files ESPHome compiles. `--dry-run` only checks the device and, for this
package, reads the update target slot. Command reference: [Commands](../commands.md).

## What to expect

In the `--watch` log look for these lines, in this order:

| # | Log line | Meaning |
| --- | --- | --- |
| 1 | `Update target slot: 0 ...` | The slot check of `send`. Anything else: run `python ota.py restore NoluMosaic` first |
| 2 | `Boot: cur ... min ... update? 1` | The installer will write ESPHome's bootloader. `update? 0` means it will not: build again with a higher `--boot-min-version` ([why](../bootloader-and-slots.md#is-the-new-bootloader-really-written-min_version)) |
| 3 | `ota_progress` up to 95 %, then `ota_success` | The device restarts into ESPHome |

## Notes for this device

- **Where the profile comes from.** The official package, a dev board and one real unit.

  <details>
  <summary>Details</summary>

  Made from the official 2.2.2-nolu package (the update API lists it as stable, 2026-12-18). Played through on a dev board with the DevKit image on 2026-12-18 (see [Dev board runs](../devkit-runs.md)): `restore`, then `send` of an ESPHome SoftAP package; Shelly's loader 1.0.4 was replaced, and ESPHome started from `app_0` with this table and opened its access point. The dev board has no LEDs, no button and no infrared receiver.

  The real unit came from the factory with 2.1.99-noluprod2 and loader 1.0.3; the `restore` package 2.2.2 (same partition table) brought loader 1.0.4. After the first `restore` the loader went back to the old firmware, probably because the light lost power before Shelly's 90 s commit; the second one stayed. Its partition table is the one of this profile. Flash encryption and secure boot are off.

  </details>

- **The Zigbee firmware is lost.** The factory unit had the Zigbee app (`NoluMosaicZB`) in the second slot. An update overwrites it, and `restore` puts the Matter app there, not the Zigbee one. A full flash backup keeps it.

- **Number of modules.** The modules are a chain, and the stock web interface has a setting for their number (10 from the factory). With another number of modules change `num_leds`.

- **The stock effects do not come along.** Shelly's firmware has 15: Rainbow, Aurora, Color Wipe, Meteors, Solid Color, Blink, Fade, Twinkle, Lightning, Snow, Glitter Waves, a DDP receiver, and three that follow the microphone (FreqWave, Pixel Dance, BlurZ). The config has ESPHome's own rainbow, color wipe and scan; ESPHome has [more](https://esphome.io/components/light/#light-effects), but none for the microphone.

- **LEDs dark after the update? Take the light off power for at least 30 s.** Seen on the real unit: ESPHome was running and online, but the LEDs stayed dark until the power was cut once. The update ends with a software restart only, so the likely reason is a pin that the stock firmware left locked.

- **Holding the button while the light starts** puts the stock firmware into its safe mode (read from the firmware, not tried).

- **Why `1.0.9`.** The profile sets `boot_min_version: "1.0.9"`: the real unit runs Shelly's loader 1.0.3 and the package brings 1.0.4. The installer only writes ESPHome's bootloader if its version is higher than the installed one.

## Way back

From ESPHome, [UART](../recovery-uart.md) and your flash backup are the way back.

> [!NOTE]
> `restore` is a reset, not a way back: while Shelly's firmware still runs, `python ota.py restore NoluMosaic` sends the official
> firmware again. Once ESPHome's bootloader runs, it gets no answer.

---

> [!WARNING]
> - **Wipes Wi-Fi and settings.** ESPHome opens its own access point or joins the Wi-Fi from your config; if nothing comes up, power-cycle the device ([help](../troubleshooting.md#esphome-does-not-start-after-the-update)).
> - **No sure way back over the network** once ESPHome's bootloader runs: `restore` gets no answer, only UART always brings Shelly OS back ([Recovery over UART](../recovery-uart.md)). Take a flash backup first if you can.
> - **The config is yours.** The tool checks the package, not your ESPHome config: pins, relay and limits are your responsibility, and a wrong `ota:`, `api:` or Wi-Fi setting can leave the device unreachable (then only UART helps). Test the config on a dev board first.
> - **Flashed it? Tell us,** also when it worked: [open a device report](https://github.com/oxynatOr/free-shelly-ota/issues/new?template=device-report.yml).

[Bootloader and slots](../bootloader-and-slots.md) · [Troubleshooting](../troubleshooting.md) · [Recovery over UART](../recovery-uart.md)
