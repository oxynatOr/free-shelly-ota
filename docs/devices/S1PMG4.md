# Shelly 1PM Gen4

[← README](../../README.md) · [All devices](README.md) · [Commands](../commands.md)

![State: DevKit-tested](https://img.shields.io/badge/state-devkit%20tested-blueviolet.svg?style=flat-square)
![Generation: 4](https://img.shields.io/badge/gen-4-lightgrey.svg?style=flat-square)
![Chip: ESP32-C6](https://img.shields.io/badge/chip-ESP32--C6-blue.svg?style=flat-square)

[🧰 Before you start](#before-you-start) · [⚙️ Config](#esphome-config) · [⚡ Flash it](#flash-it) · [👀 What to expect](#what-to-expect) · [↩️ Way back](#way-back)

## At a glance

| Fact | Value |
| --- | --- |
| **State** | 🔬 DevKit-tested |
| **Profile** | `S1PMG4` |
| **Package** | 2.1.0 |
| **Partition table** | `0x10000`, app slot `0x300000` |
| **ESPHome device page** | [Shelly 1PM Gen 4](https://devices.esphome.io/devices/shelly-1pm-gen-4/) |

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
python ota.py fetch S1PMG4 --insecure
python ota.py build S1PMG4 app.ota.bin --esphome-factory app.factory.bin --esphome-yaml app.yaml
python ota.py send S1PMG4 out/S1PMG4-app-<date>.zip --ip <device IP>
```

## ESPHome config

> [!IMPORTANT]
> `build` refuses a config without Shelly's partition table. Copy `partitions/S1PMG4-stock.csv` from this repository next to your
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
  partitions: S1PMG4-stock.csv        # copy from partitions/ in this repository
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
> The [ESPHome device page](https://devices.esphome.io/devices/shelly-1pm-gen-4/) has a config to start from. Replace its `esp32:` block with the one above, or `build` refuses it.

## Flash it

1. **Install the requirements** (once):

   ```
   pip install -r requirements.txt
   ```

2. **Fetch** the official package:

   ```
   python ota.py fetch S1PMG4 --insecure
   ```

3. **Build:** put your app into it; the ZIP goes to `out/`:

   ```
   python ota.py build S1PMG4 app.ota.bin --esphome-factory app.factory.bin --esphome-yaml app.yaml
   ```

4. **Check the device** first. Nothing is sent:

   ```
   python ota.py send S1PMG4 out/S1PMG4-app-<date>.zip --ip <device IP> --dry-run
   ```

5. **Flash it** and watch the log:

   ```
   python ota.py send S1PMG4 out/S1PMG4-app-<date>.zip --ip <device IP> --watch 120
   ```

`app.ota.bin` and `app.factory.bin` are the two files ESPHome compiles. `--dry-run` only checks the device and, for this
package, reads the update target slot. Command reference: [Commands](../commands.md).

## What to expect

In the `--watch` log look for these lines, in this order:

| # | Log line | Meaning |
| --- | --- | --- |
| 1 | `Update target slot: 0 ...` | The slot check of `send`. Anything else: run `python ota.py restore S1PMG4` first |
| 2 | `Boot: cur ... min ... update? 1` | The installer will write ESPHome's bootloader. `update? 0` means it will not: build again with a higher `--boot-min-version` ([why](../bootloader-and-slots.md#is-the-new-bootloader-really-written-min_version)) |
| 3 | `ota_progress` up to 95 %, then `ota_success` | The device restarts into ESPHome |

## Notes for this device

No device-specific findings yet. Please report the `--watch` log, especially the lines `Update target slot`, `Boot: cur ... update?` and `Will write to slot`.

The profile sets `boot_min_version: "1.0.9"`: devices of this family run Shelly's loader 1.0.3, which would otherwise skip ESPHome's bootloader (`update? 0`).

A Tasmota template exists on [templates.blakadder.com](https://templates.blakadder.com/shelly_1PM_Gen4.html) (GPIO4 relay, GPIO1 button, GPIO10 switch input, GPIO7 BL0492 RX, GPIO6 TX, GPIO3 ADC temperature). Not checked against Shelly's firmware.

## Way back

From ESPHome, [UART](../recovery-uart.md) and your flash backup are the way back.

> [!TIP]
> A way back over the network was seen on an ESP32-C6 dev board (`S1PMG4`), not on a real device:
> [the steps](../slot-swap.md#the-way-back-over-the-network-seen-on-two-boards).

> [!NOTE]
> `restore` is a reset, not a way back: while Shelly's firmware still runs, `python ota.py restore S1PMG4` sends the official
> firmware again. Once ESPHome's bootloader runs, it gets no answer.

---

> [!WARNING]
> - **Wipes Wi-Fi and settings.** ESPHome opens its own access point or joins the Wi-Fi from your config; if nothing comes up, power-cycle the device ([help](../troubleshooting.md#esphome-does-not-start-after-the-update)).
> - **No sure way back over the network** once ESPHome's bootloader runs: `restore` gets no answer, only UART always brings Shelly OS back ([Recovery over UART](../recovery-uart.md)). Take a flash backup first if you can.
> - **The config is yours.** The tool checks the package, not your ESPHome config: pins, relay and limits are your responsibility, and a wrong `ota:`, `api:` or Wi-Fi setting can leave the device unreachable (then only UART helps). Test the config on a dev board first.
> - **Flashed it? Tell us,** also when it worked: [open a device report](https://github.com/oxynatOr/free-shelly-ota/issues/new?template=device-report.yml).

[Bootloader and slots](../bootloader-and-slots.md) · [Troubleshooting](../troubleshooting.md) · [Recovery over UART](../recovery-uart.md)
