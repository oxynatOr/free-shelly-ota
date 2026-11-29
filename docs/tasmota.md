# Tasmota instead of ESPHome (experimental)

[← README](../README.md) · [Documentation](README.md) · [Commands](commands.md#build) · [Recovery over UART](recovery-uart.md) · [Research notes](research/tasmota.md)

[🎯 What it is](#what-it-is) · [🪜 Steps](#steps) · [📝 The project file](#the-project-file) · [🔁 Tasmota updates](#updating-tasmota-afterwards) · [⚠️ Limits](#limits-and-risks)

`ota.py build DEVICE --tasmota PROJECT.yaml` compiles [Tasmota](https://github.com/arendst/Tasmota) in Docker and packs it into the official Shelly OTA package,
the same way `build --compile` does it for ESPHome. `send` then installs it over the network, without UART.

> [!IMPORTANT]
> **Experimental.** It has run on **two dev boards** (ESP32-C6 as `Mini1G4`, base 2.0.1 and 2.2.0; ESP32-C3 as `RGBCCTBulbG3` 2.2.1 and as `S1G3` 2.2.0; 2026-11-05 to 2026-11-29), and on no real device. Only
> ESP32-C3 and ESP32-C6 profiles are accepted; the classic ESP32 is refused. A table at `0xf000` (many Gen3 devices) was moved to `0x8000` like the others on the C3 board. Details and measurements: [research notes](research/tasmota.md).

## What it is

The package keeps Shelly's partition table bytes, but the installer writes them to `0x8000`, where Tasmota's bootloader and app look for them (Shelly keeps
them at `0x10000` on the ESP32-C6). Tasmota's own bootloader replaces Shelly's, so no second stage is needed.

| Part | What the package holds |
| --- | --- |
| `boot` | Tasmota's `bootloader.bin`, flash size set to the device's, SHA-256 recomputed, `min_version` raised so the installer writes it |
| `pt` | Shelly's table, unchanged, with the address `0x8000` in the manifest |
| `otadata` | erased |
| `app` | Tasmota's `firmware.bin` (about 2.2 MB, the slots have 3 MB) |
| `fs` | erased (Tasmota formats it on its first start) |

Tasmota then alternates between `app_0` and `app_1` for its own updates. There is no `safeboot` partition in this layout.

## Steps

You need Docker (running), a cached official package (`python ota.py fetch DEVICE`) and a project file.

1. **Write the project file and a `secrets.yaml`** next to it (see below). Keep both out of the repository.
2. **Check it:**

   ```
   python ota.py build Mini1G4 --tasmota tasmota.yaml --dry-run
   ```

3. **Build it.** The first build downloads the PlatformIO platform and compiles Tasmota (about 4 minutes cold, about 2 with the downloads cached):

   ```
   python ota.py build Mini1G4 --tasmota tasmota.yaml
   ```

4. **Send it** like any package. If `send` says the installer would write to slot 1, you have two ways
   ([why](bootloader-and-slots.md#the-app-must-land-in-slot-0)):

   ```
   python ota.py send Mini1G4 out/Mini1G4-tasmota-<date>.zip --watch 120
   ```

   - **`restore` first:** `python ota.py restore Mini1G4`, wait about two minutes, send again.
   - **`--slot-swap` (experimental), no `restore`:** `python ota.py send Mini1G4 out/Mini1G4-tasmota-<date>.zip --slot-swap --watch 120`. `send` reads the target slot and
     swaps the two app subtypes in the package's table, so the slot the installer writes to is the one Tasmota's bootloader starts. This works with the Tasmota
     package because its table already sits at a new address (`0x8000`); no `--pt-addr` is needed. Idea and code by [WulffTech](https://github.com/WulffTech)
     ([#111](https://github.com/oxynatOr/free-shelly-ota/issues/111)); see [Slot swap](slot-swap.md).

With a `wifi:` block Tasmota joins your network right after the restart; without one it opens its own access point.

## Without compiling: Tasmota's release images

```
python ota.py fetch Mini1G4 --insecure
python ota.py build Mini1G4 --tasmota-release --download
python ota.py send Mini1G4 out/Mini1G4-tasmota-release-<date>.zip --slot-swap --watch 120
```

`--tasmota-release [TAG]` (default `v16.0.0`) packs Tasmota's own files instead of compiling: `tasmota32c3.bin` or `tasmota32c6.bin` as the app, and the bootloader
from the matching `factory.bin`. `--download` fetches them from the [Tasmota release](https://github.com/arendst/Tasmota/releases) and checks each against the SHA-256
listed there; they are kept in `fw/tasmota/<tag>/`, so later builds need no `--download`. No Docker is needed.

> [!IMPORTANT]
> **No Wi-Fi is set.** After the install Tasmota opens its access point `tasmota-XXXXXX-NNNN` (web page at `http://192.168.4.1`) for 3 minutes. Join it and enter your
> Wi-Fi there; if you miss the window, restart the device. A device in a wall must be within reach of your PC or phone for this.

Run on the ESP32-C3 (`S1G3`) and ESP32-C6 (`Mini1G4`) dev boards on 2026-11-29 with 16.0.0: install, start, access point and web page. Not run with these images:
Tasmota's web update and the way back.

## The project file

It looks like an ESPHome file, so the [credential check](credential-check.md) reads it unchanged. `!secret name` is taken from `secrets.yaml` next to the file (or
`--secrets FILE`).

```yaml
environment: tasmota32c6        # default for the profile's chip
tag: v16.0.0                    # Tasmota release to build (default: the tool's)

wifi:                           # 2.4 GHz only, the ESP32-C6 has no 5 GHz
  ssid: !secret wifi_ssid
  password: !secret wifi_password

static_ip:                      # optional; address, gateway and subnet are all required
  address: <free address>
  gateway: <router address>
  subnet: 255.255.255.0
  dns: <router address>         # default: the gateway

mqtt:                           # optional
  host: <broker>
  port: 1883
  user: tasmota
  password: !secret mqtt_password

backlog: "Hostname my-plug"     # optional first-start commands (USER_BACKLOG)
```

The tool turns this into a `user_config_override.h` (`STA_SSID1`, `STA_PASS1`, `WIFI_IP_ADDRESS`, `WIFI_GATEWAY`, `WIFI_SUBNETMASK`, `WIFI_DNS`, `MQTT_*`,
`USER_BACKLOG`). They are **defaults**: they apply on a fresh file system (the package ships an erased one), settings saved later win. Tasmota still opens its
own access point if the Wi-Fi cannot be joined.

> [!WARNING]
> **The Wi-Fi password is in the package in plain text.** `build` and `send` warn about it. Do not share, upload or commit the package.
> After every build, also a failed one, the tool removes from the Docker volume what was made from your settings (header, binaries, objects, Tasmota's copies);
> the Tasmota source and the toolchain stay cached, so the next build compiles Tasmota again (a few minutes) but downloads nothing.

## Updating Tasmota afterwards

Tasmota's own web update works and writes the other slot (checked: `app_1` equals the uploaded file, `otadata` selects it). In a browser it is the normal
**Firmware Upgrade** page. With `curl` three things are needed, otherwise Tasmota answers "Upload Successful" and changes nothing:

```
curl -H "Referer: http://<device>/up" http://<device>/up
curl -H "Expect:" -H "Referer: http://<device>/up" -F "u2=@firmware.bin" http://<device>/u2
```

The first call opens the upgrade page, which tells Tasmota what kind of file comes; without it the upload is ignored. The `Referer` header is required by
Tasmota; `Expect:` switches off `100-continue`, which its web server does not handle.

## Going back to Shelly (experimental)

> [!CAUTION]
> **Only if Tasmota has never been updated since the install.** One Tasmota update (or two, or more) and the route is gone: Shelly's app then finds no valid boot state
> (`no valid boot state!`) and restarts forever. Tasmota is lost, nothing answers on the network, only UART helps. Seen on the dev board with the 2.0.1 and the 2.2.0
> app, whichever slot the app landed in. **If you are not sure that no update ever ran, do not do this.**

Why: Shelly's installer leaves its own boot state in the `otadata` area. Tasmota's first write of an app (an update, or this upload) uses the other half and leaves it
there; Shelly's app finds it and carries on. A second write overwrites it, and Shelly's app does not make a new one.

Seen three times on the ESP32-C6 dev board (`Mini1G4`, 2026-11-07 with base 2.0.1, twice on 2026-11-28 with base 2.2.0) and twice on an ESP32-C3 board
(`RGBCCTBulbG3` 2.2.1 and `S1G3` 2.2.0 with its table at `0xf000`), each time as the **first** upload after a `send --slot-swap` that wrote slot 1, without UART:

1. Take **Shelly's own app image** (`Mini1G4.bin` inside the official package; 2.0.1 and 2.2.0 were used) and upload it through Tasmota's web update
   (the `curl` calls above, with this file). Tasmota writes it to the other slot and restarts into it.
2. **Wait at least 2 minutes and do not reset or unplug.** Shelly's firmware starts under Tasmota's bootloader (log: `pt @ 0x10000`), writes a boot state and commits
   after 90 s. A reset before step 3 is finished starts Tasmota again, also after the commit. **Do not upload anything again in that case:** it would be the second write.
3. Join the board's Shelly access point and run `python ota.py restore DEVICE`. The installer logs `Boot: cur 00000001, ... update? 1` and installs Shelly's
   bootloader and the newest cached firmware; after a reset the board logs `Shelly OS loader 1.0.3` and `Booting app 1`.

A bulb opens no access point after step 2: switch it on over Bluetooth first (`python ota.py ble call WiFi.SetConfig ...`, [ble](commands.md#ble)), without resetting
the device. Not tried: the same after an install that wrote slot 0. Tested on dev boards only, not on a device in a wall or a socket. If a step fails, UART is the way out.

## Limits and risks

- **Do not count on a way back.** Shelly's bootloader is gone and `restore` does not work directly. The network route works only as long as Tasmota was never
  updated; after an update the board loops ([below](#going-back-to-shelly-experimental)). Otherwise only UART with a flash backup brings Shelly firmware back ([Recovery over UART](recovery-uart.md)).
- **Two boards.** One ESP32-C6 and one ESP32-C3 dev board, with three profiles. The classic ESP32 is refused. The device's relay, meter and buttons were not involved: Tasmota needs a template
  (GPIOs) for the device afterwards, and none is shipped here.
- **Shelly's file system image is dropped** and the NVS part is wiped, like with ESPHome.
- **The installer must write to slot 0**, as for ESPHome; `send` checks it.
- **eFuses.** The installer logs eFuse lines for an unsigned package (`FW signatures: want 07, got 00`), as with ESPHome packages
  ([Background](background.md#efuse)). On the dev board flash encryption, secure boot and the download mode were still off afterwards; `BLOCK3` was not read.
- **Licences.** Tasmota is GPL-3.0. The tool builds it on your machine and does not ship binaries; a package you share contains Tasmota under the GPL
  (and, with credentials, your secrets: do not share it).

---

[Commands](commands.md#build) · [Bootloader and slots](bootloader-and-slots.md) · [Credential check](credential-check.md) · [Research notes](research/tasmota.md)
