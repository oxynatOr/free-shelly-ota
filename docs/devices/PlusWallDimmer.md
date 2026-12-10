# Shelly Plus Wall Dimmer (US, Gen2)

[← README](../../README.md) · [All devices](README.md) · [Commands](../commands.md)

![State: confirmed](https://img.shields.io/badge/state-confirmed-brightgreen.svg?style=flat-square)
![Generation: 2](https://img.shields.io/badge/gen-2-lightgrey.svg?style=flat-square)
![Chip: ESP32](https://img.shields.io/badge/chip-ESP32-blue.svg?style=flat-square)
![Package: 2.2.0](https://img.shields.io/badge/package-2.2.0-lightgrey.svg?style=flat-square)
![UART: not needed](https://img.shields.io/badge/UART-not%20needed-brightgreen.svg?style=flat-square)

[🧰 Before you start](#before-you-start) · [⚙️ Config](#esphome-config) · [📍 Pins](#pins) · [⚡ Flash it](#flash-it) · [👀 What to expect](#what-to-expect) · [↩️ Way back](#way-back)

The in-wall dimmer `SNDM-0013US`. The ESP32 does not dim the load itself: a separate co-processor (APT32S003) does, and the
ESP32 talks to it over UART. ESPHome has no built-in component for that co-processor, so the config needs the external
component [`shelly_wall_dimmer`](https://github.com/InternetofAwesome/ShellyWallDimmerSwitch-esphome) (GPL-3.0, not part of
this repository), with one change described under [ESPHome config](#esphome-config).

## At a glance

| Fact | Value |
| --- | --- |
| **State** | ✅ confirmed ([what ran](#what-ran-on-real-hardware)) |
| **Profile** | `PlusWallDimmer` |
| **Model** | `SNDM-0013US`, 4 MB flash |
| **Package** | 2.2.0 |
| **Partition table** | **`0x8000`** (ESP-IDF default), app slot `0x190000` |
| **Bootloader address** | `0x1000` |
| **Bootloader `min_version`** | `1.0.9` (set in the profile) |
| **Dimming** | APT32S003 co-processor on UART, external component `shelly_wall_dimmer` |

## What ran on real hardware

| What | Result |
| --- | --- |
| From stock 2.2.0 in slot 1 with `--esphome-factory`, without UART | ✅ ESPHome runs, on 20 units ([NickBusey](https://github.com/NickBusey)) |
| A later ESPHome OTA | ✅ took effect |
| Dimming (on, a set level, off) | ✅ checked on one unit |
| Co-processor UART (temperature reading) | ✅ on every unit, which shows the UART pins |

Not checked yet: the front button and the two LEDs.

## Before you start

Check first:

- [ ] the device runs Shelly's own firmware **2.2.0**, not ESPHome yet (only the 2.2.0 package was read; older layouts are not known)
- [ ] the device **runs from slot 1**: `send --dry-run` must say `Update target slot: 0` (see [Getting to slot 1](#getting-to-slot-1))
- [ ] you know its IP address (`--ip`), or this PC is on the device's own access point (default `192.168.33.1`)
- [ ] the device can reach this PC: same network, port 8000 (`--port`) not blocked
- [ ] your ESPHome config uses the partition table below and is compiled
- [ ] a UART adapter is at hand as your way back ([Recovery over UART](../recovery-uart.md)); it was not needed on any unit here

### Quick path

Only after the checks above and the safety box at the end. The long version is under [Flash it](#flash-it).

```
python ota.py fetch PlusWallDimmer --insecure
python ota.py build PlusWallDimmer app.ota.bin --esphome-factory app.factory.bin --esphome-yaml wall-dimmer.yaml
python ota.py send PlusWallDimmer out/PlusWallDimmer-app-<date>.zip --ip <device IP>
```

## ESPHome config

> [!IMPORTANT]
> `build` refuses a config without Shelly's partition table. Copy `partitions/PlusWallDimmer-stock.csv` from this repository
> next to your YAML and keep `CONFIG_PARTITION_TABLE_OFFSET: "0x8000"`.

```yaml
esp32:
  variant: ESP32
  board: esp32dev
  flash_size: 4MB
  partitions: PlusWallDimmer-stock.csv   # copy from partitions/ in this repository
  framework:
    type: esp-idf
    sdkconfig_options:
      CONFIG_PARTITION_TABLE_OFFSET: "0x8000"
      CONFIG_ESPTOOLPY_FLASHFREQ_80M: "y"   # the stock bootloader header says 80 MHz
    advanced:
      enable_ota_rollback: false

external_components:
  - source:
      type: local
      path: components          # a local copy of shelly_wall_dimmer v1.0.0, changed as described below
    components: [shelly_wall_dimmer, status_led_pwm]

uart:
  id: dimmer_uart
  tx_pin: GPIO21
  rx_pin: GPIO22
  baud_rate: 115200

shelly_wall_dimmer:
  id: dimmer_coprocessor
  uart_id: dimmer_uart
  update_interval: 1s
  button_pin:
    number: GPIO4
    mode:
      input: true
    inverted: true

light:
  - platform: shelly_wall_dimmer
    shelly_wall_dimmer_id: dimmer_coprocessor
    id: dimmer_light
    name: "Light"
    gamma_correct: 0
    default_transition_length: 0s   # the component does its own ramps

ota:
  - platform: esphome
    allow_partition_access: true
```

Add `wifi:`, `api:` and the rest as usual. The component's README has the full config (LEDs, the kick, ramp and range
settings, temperature, the co-processor version).

### The change to `shelly_wall_dimmer`

Release `v1.0.0` of the component is written for its own install route, where the device keeps **Shelly's bootloader**. It
ships its own partition table and hooks ESP-IDF's OTA calls to keep Shelly's boot records up to date. After this tool the
device runs **ESP-IDF's bootloader** with Shelly's partition table and a normal `otadata`, so those parts have to be off. In a
local copy of the component, these changes were made:

1. Delete the component's `partitions.csv` and remove the line in `__init__.py` that adds it to the build
   (`add_extra_build_file("partitions.csv", ...)`); your config sets `partitions:` instead.
2. Delete `dfu_wrap.cpp` and remove the three linker flags in `__init__.py` that wrap `esp_ota_set_boot_partition`,
   `esp_ota_mark_app_valid_cancel_rollback` and `esp_ota_begin` (`-Wl,--wrap=...`).
3. In `setup()` in `shelly_wall_dimmer.cpp`, replace `this->boot_state_layout_ok_ = bs.layout_ok();` (the layout guard) with
   `this->boot_state_layout_ok_ = false;`. Every write of Shelly's boot state (commit, revert, auto-commit) then stays
   disabled, as the component already does on a layout it does not recognise.

With these three changes the dimming, the button handling, the LEDs and the sensors are unchanged. What happens with the
component unchanged after this tool was **not tried**.

## Pins

| Function | GPIO | Source | State |
| --- | --- | --- | --- |
| UART TX to the co-processor | 21 | component README | confirmed (dimming and temperature work) |
| UART RX from the co-processor | 22 | component README | confirmed (dimming and temperature work) |
| Front button (active low) | 4 | component README | not confirmed |
| Power LED (active low, PWM) | 25 | component example config | not confirmed |
| Wi-Fi LED (active low, PWM) | 33 | component example config | not confirmed |

## Flash it

1. **Install the requirements** (once):

   ```
   pip install -r requirements.txt
   ```

2. **Fetch** the official package:

   ```
   python ota.py fetch PlusWallDimmer --insecure
   ```

3. **Build:** put your app into it; the ZIP goes to `out/`:

   ```
   python ota.py build PlusWallDimmer app.ota.bin --esphome-factory app.factory.bin --esphome-yaml wall-dimmer.yaml
   ```

4. **Check the device** first. Nothing is sent:

   ```
   python ota.py send PlusWallDimmer out/PlusWallDimmer-app-<date>.zip --ip <device IP> --dry-run
   ```

5. **Flash it** (the log goes to a file with `--log-file`):

   ```
   python ota.py send PlusWallDimmer out/PlusWallDimmer-app-<date>.zip --ip <device IP> --log-file
   ```

## What to expect

`send` shows these lines, in this order (from a unit on 2.2.0 in slot 1):

| # | Log line | Meaning |
| --- | --- | --- |
| 1 | `Update target slot: 0 (the slot ESPHome's bootloader starts).` | The slot check passed. Anything else: see [Getting to slot 1](#getting-to-slot-1) |
| 2 | `Will write to slot 0` (device log) | The installer writes the app where ESPHome's bootloader looks for it |
| 3 | `Boot: cur 010002ff, new 00000000, min 010009ff, update? 1` (device log) | The installer will write ESPHome's bootloader (`update? 0` means it will not: build again with a higher `--boot-min-version`) |
| 4 | `Installing BL 25600@app_0(0x10000) -> boot(0x1000)...` (device log) | ESPHome's bootloader is being written |
| 5 | The progress up to 100 %, then the device restarts into ESPHome | |

## Notes for this device

### Getting to slot 1

ESPHome's bootloader starts `app_0`, so Shelly's installer must write to slot 0, which it only does while the device runs from
slot 1. Of the units here, about half ran from slot 0 on 2.2.0, and some ran 2.0.0 or 2.0.3. Each was brought to 2.2.0 in
slot 1 before `send`:

- **`restore`** (`python ota.py restore PlusWallDimmer`) installs the official package and so moves the device to the other
  slot. It also wipes NVS: Wi-Fi and settings are gone, and the device opens its own access point.
- **What was done here instead, to keep Wi-Fi:** the official 2.2.0 ZIP with the `nvs` part taken out of it and out of
  `manifest.json`, served from the PC and installed with the device's own `Shelly.Update` call
  (`http://<device IP>/rpc/Shelly.Update?url=http://<PC>:8000/<zip>`). The installer took it also when the device already ran
  2.2.0 (`ignore_same=0`), moved it to the other slot and kept its Wi-Fi. On one unit on 2.0.0 the first call did nothing (no
  restart); the same call again worked. This is not a feature of the tool; it is noted because it saved re-joining 20 devices
  to Wi-Fi.

### Other observations

- **Slow first answer.** On one unit `send` stopped twice with `No answer from the Shelly ... timed out` before anything was
  written; the device stayed on Shelly firmware, and the third `send` worked.
- **ESPHome OTA afterwards** works with `allow_partition_access: true`; ESPHome writes to the other slot (`app_1`) as usual. A
  build with `esp32_ble_tracker` and `bluetooth_proxy` (1.33 MB, 81 % of the slot) installed over ESPHome OTA and ran.

## Way back

From ESPHome, [UART](../recovery-uart.md) (not tried on this device) and your flash backup are the way back.

> [!NOTE]
> `restore` is a reset, not a way back: while Shelly's firmware still runs, `python ota.py restore PlusWallDimmer` sends the official
> firmware again. Once ESPHome's bootloader runs, it gets no answer.

---

> [!WARNING]
> - **Wipes Wi-Fi and settings.** ESPHome opens its own access point or joins the Wi-Fi from your config; if nothing comes up, power-cycle the device ([help](../troubleshooting.md#esphome-does-not-start-after-the-update)).
> - **No sure way back over the network** once ESPHome's bootloader runs: `restore` gets no answer, only UART always brings Shelly OS back ([Recovery over UART](../recovery-uart.md)). Take a flash backup first.
> - **The config is yours.** The tool checks the package, not your ESPHome config: pins, relay and limits are your responsibility, and a wrong `ota:`, `api:` or Wi-Fi setting can leave the device unreachable (then only UART helps). Test the config on a dev board first.
> - **The dimming component is not part of this project.** Its own install route, supported stock versions and safety features (rollback, layout guard) are written for devices that keep Shelly's bootloader; with this tool they do not apply in the same way. This device switches mains: do not open it while it is connected.
> - **Flashed it? Tell us,** also when it worked: [open a device report](https://github.com/oxynatOr/free-shelly-ota/issues/new?template=device-report.yml).

[Bootloader and slots](../bootloader-and-slots.md) · [Troubleshooting](../troubleshooting.md) · [Recovery over UART](../recovery-uart.md)
