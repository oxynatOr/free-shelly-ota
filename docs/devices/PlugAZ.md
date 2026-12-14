# Shelly AZ Plug

[← README](../../README.md) · [All devices](README.md) · [Commands](../commands.md)

![State: confirmed](https://img.shields.io/badge/state-confirmed-brightgreen.svg?style=flat-square)
![State of the 2.2.0 layout: DevKit-tested](https://img.shields.io/badge/state-devkit%20tested-blueviolet.svg?style=flat-square)
![Generation: 3](https://img.shields.io/badge/gen-3-lightgrey.svg?style=flat-square)
![Chip: ESP32-C3](https://img.shields.io/badge/chip-ESP32--C3-blue.svg?style=flat-square)

[🧰 Before you start](#before-you-start) · [⚙️ Config](#esphome-config) · [📍 Pins](#pins) · [⚡ Flash it](#flash-it) · [👀 What to expect](#what-to-expect) · [↩️ Way back](#way-back)

## At a glance

| Fact | Value |
| --- | --- |
| **State** | ✅ confirmed ([what ran](#what-ran-on-real-hardware)) |
| **Profile** | `PlugAZ` (both flash layouts, see [2.2.0 layout](#220-layout)) |
| **Model** | `S3PL-10112EU` |
| **Package** | 2.0.3, build `20261026-122214/2.0.3-g4601943`; for the [second layout](#220-layout): 2.2.0 |
| **Partition table** | `0xf000`, app slot `0x280000` before Shelly 2.2.0, `0x300000` from 2.2.0 |
| **ESPHome device page** | [Plug S Gen3 reference, not AZ confirmation](https://devices.esphome.io/devices/shelly-plug-s-gen3/) |

## What ran on real hardware

| What | Result |
| --- | --- |
| OTA from stock 2.0.3 to a minimal ESPHome 2026.6.5, no UART, 2026-11-08 | ✅ converted ([Tilen (tilenkranjc)](https://github.com/tilenkranjc), [#141](https://github.com/oxynatOr/free-shelly-ota/issues/141)) |
| Later ESPHome OTAs over the native API, up to ESPHome 2026.10.2 with the full GPIO config and a Bluetooth proxy | ✅ took effect |
| Relay (GPIO4, active high), 2026-11-09 | ✅ works after a complete power cycle |
| Voltage, frequency and internal temperature; a toaster as load after adjusting the ESPHome power limit | ✅ readings received, the load worked |
| The 2.2.0 layout | 🔬 dev board only ([2.2.0 layout](#220-layout)) |

Not checked yet: metering accuracy against a reference, NTC calibration, button and LED.

## Before you start

Check first:

- [ ] the device runs Shelly's own firmware, not ESPHome yet
- [ ] you know its IP address (`--ip`), or this PC is on the device's own access point
- [ ] the device can reach this PC: same network, port 8000 not blocked
- [ ] your ESPHome config uses the partition table below and is compiled
- [ ] a UART adapter is available for recovery ([Recovery over UART](../recovery-uart.md))

### Quick path

Only after the checks above and the safety box at the end. The long version is under [Flash it](#flash-it).

```
python ota.py fetch PlugAZ --cafile /path/to/shelly-ca.pem
python ota.py build PlugAZ firmware.ota.bin --esphome-factory firmware.factory.bin --esphome-yaml plugaz.yaml
python ota.py send PlugAZ out/<package>.zip --ip <device-IP>
```

## ESPHome config

Copy `partitions/PlugAZ-stock.csv` next to your YAML (**on Shelly 2.2.0 or later** `partitions/PlugAZ-stock-2.2.0.csv`, [2.2.0 layout](#220-layout)). Keep your own Wi-Fi,
API and OTA credentials; no credentials or ready-made firmware are shipped here.

```yaml
esp32:
  variant: ESP32C3
  board: esp32-c3-devkitm-1
  flash_size: 8MB
  flash_mode: dio
  flash_frequency: 80MHz
  partitions: PlugAZ-stock.csv       # Shelly 2.2.0+: PlugAZ-stock-2.2.0.csv
  framework:
    type: esp-idf
    sdkconfig_options:
      CONFIG_PARTITION_TABLE_OFFSET: "0xf000"
    advanced:
      enable_ota_rollback: false

ota:
  - platform: esphome
    allow_partition_access: true
```

These flash settings match the official AZ image header. The reported
ESPHome 2026.6.5 toolchain needed an image re-export because its exporter
omitted chip revision arguments. A current ESPHome does not need that: in
2026.10.0 and 2026.11.3 the native ESP-IDF toolchain is the default and sets the
revision ([Troubleshooting](../troubleshooting.md#build-refuses-to-replace-the-bootloader)).
If you have to stay on the older toolchain, there is an
[export recipe with its checks](../research/plugaz.md#image-export-for-the-reported-toolchain).
Do not bypass the bootloader header check of `build`.

## Pins

| Function | Pin | Evidence on AZ |
| --- | --- | --- |
| Relay | GPIO4, active high | Stock firmware analysis; Tilen confirmed switching after a power cycle |
| Button, pull-up, inverted | GPIO18 | Plug S Gen3 reference; not individually checked |
| BL0942 UART, 9600 baud | ESP RX GPIO6, ESP TX GPIO7 | Voltage/frequency readings received; load calibration not checked |
| NTC | GPIO3 | Temperature reading received; calibration not checked |
| WS2812 ring, four pixels, GRB | GPIO5 | Plug S Gen3 reference; not individually checked |

The reference is the ESPHome device page linked above. The
[stock firmware analysis](../research/plugaz.md#stock-relay-mapping) also
identifies GPIO4 as the active-high relay output.
The reference NTC configuration uses 10 kΩ at
25 °C, B=3350 and a 10 kΩ downstream divider. Do not claim temperature
protection or metering accuracy on AZ until measured. Full device configs
belong in the separate `esphome-configs` project (see the [developer guide](../guide-developers.md#13-related-repositories-and-tools)).

## Flash it

```sh
python ota.py fetch PlugAZ --cafile /path/to/shelly-ca.pem
python ota.py build PlugAZ firmware.ota.bin --esphome-factory firmware.factory.bin --esphome-yaml plugaz.yaml
python ota.py send PlugAZ out/<package>.zip --ip <device-IP> --dry-run
python ota.py send PlugAZ out/<package>.zip --ip <device-IP> --log-file
```

`--cafile PEM` verifies TLS using your Shelly CA certificate. If you do not
have it, `python ota.py fetch PlugAZ --insecure` skips certificate
verification; the URL hash checks transfer integrity, not authenticity.
See [fetch](../commands.md#fetch).

Use the two binaries from the same build (or the pair from the linked
export recipe).
**Keep all the official parts, including `fs`:** a package with `fs` removed
was rejected by this AZ updater with `Missing a part`. Rebuilding with the
original filesystem part was followed by the successful report. It does not
mean ESPHome uses Shelly's filesystem. Do not pass `--drop-fs` or `--drop fs`.

## What to expect

The dry run must report `Update target slot: 0`. If it reports slot 1,
run `python ota.py restore PlugAZ --ip <device-IP>` first, wait for the
stock update to finish, then check again. An official reinstallation on the
reported unit moved its active slot from 0 to 1; the next target was 0.
`Shelly.GetDeviceInfo.slot` describes the active slot, not the target.

If UDP logging was left active through the reboot, re-enabling the same
address does not emit the startup target line. The log reader now toggles
that already-active destination before listening and restores it afterwards.
This fixed the slot check on the reported AZ Plug. If the target remains
unknown, stop and diagnose it rather than using `--ignore-slot`.

The stock restoration log reported installed loader 1.0.2; its normal
`min_version: 1.0.2` did not replace it (`update? 0`). The ESPHome package
requested 1.0.9. A final loader-write log is not available, but subsequent
ESPHome OTA updates and the resulting versions were confirmed.

**Relay does not click although the switch stays ON:** after the initial
conversion Tilen saw exactly this behavior. Temperature was around
31 °C, power 0 W and the software protection was inactive. Disconnecting the
plug completely from mains and reconnecting it resolved the problem;
Tilen confirmed relay operation on 2026-11-09. Do this only after the update
has finished. A retained GPIO state across the software reset is a working
explanation, not a measured cause. Releasing only GPIO4's pad hold in an
ESPHome boot hook has not been independently validated as a replacement
for that power cycle. Do not change the relay GPIO or disable protections
merely to work around this symptom.

**Toaster switches off after a few seconds:** the reported ESPHome config
initially limited power to 1500 W. Raising that configured limit to 2500 W
allowed the toaster to operate normally. Shelly rates the AZ Plug for
[2500 W with resistive loads, maximum 12 A](https://www.shelly.com/products/shelly-az-plug-white).
The 1500 W limit belonged to this ESPHome config; it is not a claim about
Shelly firmware defaults. This load test does not establish metering
accuracy or protection calibration.

## Notes for this device

- **Its own device.** It identifies as `PlugAZ`, not `AZPlug` or `PlugSG3`: do not use the Plug S Gen3 profile or firmware.

<details>
<summary>Identity, partition sizes and where the evidence comes from</summary>

- AZ identifies as **`PlugAZ`**, not `AZPlug` or `PlugSG3`. The official AZ
  package matches the device identity; renaming another model's manifest
  does not establish compatibility.
- The Plug S Gen3 app slot is `0x2a0000`; the AZ one is `0x280000`.
  Their partition table offsets and bootloaders also differ. Do not use
  the Plug S Gen3 profile or firmware for AZ.
- On the reported unit, a first package without `fs` was rejected during
  backend validation; stock firmware continued to answer in active slot 1.
- No device addresses, credentials, compiled images or raw device logs are
  included in this repository. The evidence is the local report from Tilen.
- The source package was obtained from Shelly's update service with TLS
  verification disabled because the local CA chain failed; its internal
  hashes were checked. Those checks establish consistency, not authenticity.

</details>

## 2.2.0 layout

> [!CAUTION]
> **Match the package to the firmware.** `send` refuses a package of this layout on firmware before 2.2.0 (`layouts:`, `--force` overrides; on a dev board such a forced package installed
> nothing). A package of the first layout on 2.2.0 only gets a warning (on a dev board with `PlugSG3` it ran).

> [!NOTE]
> **DevKit-tested (2026-11-27), not on the real device:** `restore` and `send` of an ESPHome SoftAP package with this layout ran on an
> ESP32-C3 dev board ([dev board runs](../devkit-runs.md)). No inputs, relays or meters were checked.

Shelly's stable `2.2.0` for this device has a **different flash layout**. The `PlugAZ` profile lists it under `layouts:`; `build` uses it when your partition table matches it. Each cell reads **start / size**.

| Shelly firmware | `app_0` | `app_1` | `fs_0` / `fs_1` |
| --- | --- | --- | --- |
| before 2.2.0 | `0x20000` / `0x280000` | `0x3a0000` / `0x280000` | `0x2a0000` / `0x620000`, `0x100000` each |
| 2.2.0 and later | `0x20000` / `0x300000` | `0x400000` / `0x300000` | `0x320000` / `0x700000`, `0xe0000` each |

- **Moves:**
  - the app slots grow from `0x280000` to `0x300000`, the file systems shrink from `0x100000` to `0xe0000`
  - slot 1 and the file systems move with them
- **Stays:**
  - the partition table at `0xf000`
  - `otadata` and `nvs`
  - `scratch` (`0x7e0000`)
  - `shelly` (`0x7f0000`)

To use the 2.2.0 layout:

1. **Fetch** the package: `python ota.py fetch PlugAZ --insecure`
   - a device on older firmware: `python ota.py restore PlugAZ` first, then `send PlugAZ`
2. **Build against its table:** copy `partitions/PlugAZ-stock-2.2.0.csv`, use it as `esp32: partitions:` in the ESPHome config and keep `CONFIG_PARTITION_TABLE_OFFSET: "0xf000"`.
3. **Then** `python ota.py build PlugAZ app.ota.bin --esphome-factory app.factory.bin --esphome-yaml app.yaml`, and `send PlugAZ`.

## Way back

From ESPHome, [UART](../recovery-uart.md) and your flash backup are the way back. For app updates use normal ESPHome OTA and keep
the AZ partition CSV and table offset.

> [!NOTE]
> `restore` is a reset, not a way back: while Shelly's firmware still runs, `python ota.py restore PlugAZ` sends the official
> firmware again. Once ESPHome's bootloader runs, it gets no answer.

---

> [!WARNING]
> - **Wipes Wi-Fi and settings.** ESPHome opens its own access point or joins the Wi-Fi from your config; if nothing comes up, power-cycle the device ([help](../troubleshooting.md#esphome-does-not-start-after-the-update)).
> - **No sure way back over the network** once ESPHome's bootloader runs: `restore` gets no answer, only UART always brings Shelly OS back ([Recovery over UART](../recovery-uart.md)). Take a flash backup first if you can.
> - **The config is yours.** The tool checks the package, not your ESPHome config: pins, relay and limits are your responsibility, and a wrong `ota:`, `api:` or Wi-Fi setting can leave the device unreachable (then only UART helps). Test the config on a dev board first.
> - **Flashed it? Tell us,** also when it worked: [open a device report](https://github.com/oxynatOr/free-shelly-ota/issues/new?template=device-report.yml).

[Bootloader and slots](../bootloader-and-slots.md) · [Troubleshooting](../troubleshooting.md) · [Recovery over UART](../recovery-uart.md)
