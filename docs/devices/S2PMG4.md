# Shelly 2PM Gen4

[← README](../../README.md) · [All devices](README.md) · [Commands](../commands.md)

![State: partly checked](https://img.shields.io/badge/state-partly%20checked-yellow.svg?style=flat-square)
![Generation: 4](https://img.shields.io/badge/gen-4-lightgrey.svg?style=flat-square)
![Chip: ESP32-C6](https://img.shields.io/badge/chip-ESP32--C6-blue.svg?style=flat-square)

[🧰 Before you start](#before-you-start) · [⚙️ Config](#esphome-config) · [📍 Pins](#pins) · [⚡ Flash it](#flash-it) · [👀 What to expect](#what-to-expect) · [↩️ Way back](#way-back)

## At a glance

| Fact | Value |
| --- | --- |
| **State** | 🟡 partly checked ([what ran](#what-ran-on-real-hardware)) |
| **Profile** | `S2PMG4` |
| **Package** | 2.1.0 |
| **Partition table** | `0x10000`, app slot `0x300000` |
| **ESPHome device page** | [Shelly Plus 2PM Gen 4](https://devices.esphome.io/devices/shelly-plus-2pm-gen-4/) |

## What ran on real hardware

| What | Result |
| --- | --- |
| `send` with `--esphome-factory` from stock 2.2.2, December 2026 (package 2.1.0) | ✅ wrote to slot 0, replaced the bootloader (`010004ff` to `010009ff`), ESPHome started ([Laboe3000](https://github.com/Laboe3000), [#230](https://github.com/oxynatOr/free-shelly-ota/issues/230)) |
| Later ESPHome OTA | ✅ took effect |
| Relays and switch inputs, roller shutter motor | ✅ work |

Not checked yet: power metering, NTC, button, status LED and Thread.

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
python ota.py fetch S2PMG4
python ota.py build S2PMG4 app.ota.bin --esphome-factory app.factory.bin --esphome-yaml app.yaml
python ota.py send S2PMG4 out/S2PMG4-app-<date>.zip --ip <device IP>
```

## ESPHome config

> [!IMPORTANT]
> `build` refuses a config without Shelly's partition table. Copy `partitions/S2PMG4-stock.csv` from this repository next to your
> YAML and keep `CONFIG_PARTITION_TABLE_OFFSET: "0x10000"`.

```yaml
esphome:
  platformio_options:                # the C6 needs the 80 MHz flash header; without it `build` may refuse to replace the bootloader
    board_build.flash_mode: dio
    board_build.f_flash: 80000000L
    board_build.flash_size: 8MB

esp32:
  variant: ESP32C6
  board: esp32-c6-devkitc-1
  flash_size: 8MB
  partitions: S2PMG4-stock.csv        # copy from partitions/ in this repository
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
> The [ESPHome device page](https://devices.esphome.io/devices/shelly-plus-2pm-gen-4/) has a config to start from. Replace its `esp32:` block with the one above, or `build` refuses it.

## Pins

| Function | Pin | Status |
| --- | --- | --- |
| Relay 1 (O1) | GPIO5 | ![confirmed](../assets/badges/pin-confirmed.svg) |
| Relay 2 (O2) | GPIO3 | ![confirmed](../assets/badges/pin-confirmed.svg) |
| Switch input 1 (SW1) | GPIO11 | ![confirmed](../assets/badges/pin-confirmed.svg) |
| Switch input 2 (SW2) | GPIO10 | ![confirmed](../assets/badges/pin-confirmed.svg) |
| Button (inverted) | GPIO12 | ![not confirmed](../assets/badges/pin-not-confirmed.svg) |
| Status LED (inverted) | GPIO18 | ![not confirmed](../assets/badges/pin-not-confirmed.svg) |
| Power meter ADE7953 (I2C): SDA / SCL / IRQ | GPIO6 / GPIO7 / GPIO1 | ![not confirmed](../assets/badges/pin-not-confirmed.svg) |
| NTC | GPIO4 | ![not confirmed](../assets/badges/pin-not-confirmed.svg) |

> **Source:** relays and switch inputs from a device report ([#230](https://github.com/oxynatOr/free-shelly-ota/issues/230)) on one unit with a roller shutter motor. The other pins are from
> [automatous-io/shelly-gen4-esphome](https://github.com/automatous-io/shelly-gen4-esphome/blob/main/docs/GPIO.md), whose author reports them as checked on a real unit; nobody has confirmed them here.

## Flash it

1. **Install the requirements** (once):

   ```
   pip install -r requirements.txt
   ```

2. **Fetch** the official package:

   ```
   python ota.py fetch S2PMG4
   ```

3. **Build:** put your app into it; the ZIP goes to `out/`:

   ```
   python ota.py build S2PMG4 app.ota.bin --esphome-factory app.factory.bin --esphome-yaml app.yaml
   ```

4. **Check the device** first. Nothing is sent:

   ```
   python ota.py send S2PMG4 out/S2PMG4-app-<date>.zip --ip <device IP> --dry-run
   ```

5. **Flash it** and watch the log:

   ```
   python ota.py send S2PMG4 out/S2PMG4-app-<date>.zip --ip <device IP> --watch 120
   ```

`app.ota.bin` and `app.factory.bin` are the two files ESPHome compiles. `--dry-run` only checks the device and, for this
package, reads the update target slot. Command reference: [Commands](../commands.md).

## What to expect

In the `--watch` log look for these lines, in this order:

| # | Log line | Meaning |
| --- | --- | --- |
| 1 | `Update target slot: 0 ...` | The slot check of `send`. Anything else: run `python ota.py restore S2PMG4` first |
| 2 | `Boot: cur ... min ... update? 1` | The installer will write ESPHome's bootloader. `update? 0` means it will not: build again with a higher `--boot-min-version` ([why](../bootloader-and-slots.md#is-the-new-bootloader-really-written-min_version)) |
| 3 | `ota_progress` up to 95 %, then `ota_success` | The device restarts into ESPHome |

## Notes for this device

The profile sets `boot_min_version: "1.0.9"`, so that the installer replaces Shelly's loader instead of skipping ESPHome's bootloader (`update? 0`). The unit of [#230](https://github.com/oxynatOr/free-shelly-ota/issues/230) had loader 1.0.4 (stock 2.2.2), not the 1.0.3 assumed for this family when the profile was made; it was replaced.

The installer reported refused eFuse writes (`FW signatures: want 07, got 00`); the update still succeeded.

**Pad hold.** The config of [#230](https://github.com/oxynatOr/free-shelly-ota/issues/230) releases the hold of the relay and LED pins at boot. Whether the relays stay dead without it on this device is not reported. On the [1 Gen4](S1G4.md#pins) they did until a power cycle.

```yaml
esphome:
  on_boot:
    - priority: 900
      then:
        - lambda: |-
            gpio_hold_dis(GPIO_NUM_5);
            gpio_hold_dis(GPIO_NUM_3);
            gpio_hold_dis(GPIO_NUM_18);
```

**Roller shutter.** Both relays with an interlock (`interlock_wait_time: 300ms`) and a `time_based` cover. With the default settings the shutter stood a bit lower after several down/up/stop cycles while the cover still believed it was open: the open command ended after about 0.15 s, because the position was already 100 %. For a motor with built-in end stops this fixed it:

```yaml
cover:
  - platform: time_based
    # ... your actions and durations
    has_built_in_endstop: true
    assumed_state: true
```

**Switch inputs.** Used as plain `binary_sensor` (mode `INPUT`, not inverted) with a double push button they gave one ON/OFF pair per press, without flicker. The reporter added `delayed_off: 100ms` as a precaution.

A Tasmota template exists on [templates.blakadder.com](https://templates.blakadder.com/shelly_2PM_gen4.html). Its note: the temperature sensor needs `AdcParam1 2,10000,10000,3350` for accurate values.

## Way back

From ESPHome, [UART](../recovery-uart.md) and your flash backup are the way back.

> [!NOTE]
> `restore` is a reset, not a way back: while Shelly's firmware still runs, `python ota.py restore S2PMG4` sends the official
> firmware again. Once ESPHome's bootloader runs, it gets no answer.

---

> [!WARNING]
> - **Wipes Wi-Fi and settings.** ESPHome opens its own access point or joins the Wi-Fi from your config; if nothing comes up, power-cycle the device ([help](../troubleshooting.md#esphome-does-not-start-after-the-update)).
> - **No sure way back over the network** once ESPHome's bootloader runs: `restore` gets no answer, only UART always brings Shelly OS back ([Recovery over UART](../recovery-uart.md)). Take a flash backup first if you can.
> - **The config is yours.** The tool checks the package, not your ESPHome config: pins, relay and limits are your responsibility, and a wrong `ota:`, `api:` or Wi-Fi setting can leave the device unreachable (then only UART helps). Test the config on a dev board first.
> - **Flashed it? Tell us,** also when it worked: [open a device report](https://github.com/oxynatOr/free-shelly-ota/issues/new?template=device-report.yml).

[Bootloader and slots](../bootloader-and-slots.md) · [Troubleshooting](../troubleshooting.md) · [Recovery over UART](../recovery-uart.md)
