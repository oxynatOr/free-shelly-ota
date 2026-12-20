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
| `app` | Tasmota's `firmware.bin` (about 2.2 MB; the accepted devices have slots of 2.5 MB or more) |
| `fs` | erased. Tasmota does not use this one when it lands in `fs_0`: its file system is always `fs_1` ([below](#settings-from-an-earlier-tasmota)) |

Tasmota then alternates between `app_0` and `app_1` for its own updates. There is no `safeboot` partition in this layout.

## Which devices

- **ESP32-C3 and ESP32-C6 only.** The classic ESP32 is refused.
- **Too small:** `Plus1Mini`, `Plus1PMMini` and `PlusPMMini` have 1.6 MB app slots, Tasmota needs about 2.2 MB. Refused.
- **Not expected to work, refused unless you add `--allow-unsuitable`:** `HTG3` (battery; this build is not set up for deep sleep),
  `RGBCCTBulbG3` (Tasmota 16.0.0 has no driver for its KP18068 LED chip, the lamp would stay dark) and `PresenceG4` (no support for its
  sensor known). None of the three was tried with Tasmota on the device.
- Everything else builds, which says nothing about the device working: see [Limits](#limits-and-risks).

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

4. **Send it with `--slot-swap`** (experimental):

   ```
   python ota.py send Mini1G4 out/Mini1G4-tasmota-<date>.zip --slot-swap --watch 120
   ```

   `send` reads the slot the installer will write to. For **slot 1** it swaps the two app subtypes in the package's table, so Tasmota's bootloader starts that
   slot; this works because the table already sits at a new address (`0x8000`), no `--pt-addr` needed. Idea and code by
   [WulffTech](https://github.com/WulffTech) ([#111](https://github.com/oxynatOr/free-shelly-ota/issues/111)); see [Slot swap](slot-swap.md).

   For **slot 0** `send` stops and sends nothing: from there is no [way back](#going-back-to-shelly-experimental). Run `python ota.py restore Mini1G4`, wait about
   two minutes, and send again. If you do not need a way back, add `--accept-no-way-back`.

With a `wifi:` block Tasmota joins your network right after the restart; without one it opens its own access point.

### In the web assistant (`ota.py web`)

For an ESP32-C3 or C6 model the "What should go on it?" step has a **Tasmota (experimental)** choice: the release image (nothing to compile, no Wi-Fi
in the package) or your project file (compiled in Docker, so Docker must be running; the package then holds your Wi-Fi password). The check and the flash
send a Tasmota package with `--slot-swap` by themselves. The page has no `--accept-no-way-back`: for slot 0 it says what `send` says and offers
Shelly's firmware (restore) first, then check again. After the flash it does not look for the device (Tasmota has no ESPHome name); it lists what to do
next. The page cannot reach a device that runs Tasmota. For the way back the check step shows a note with the steps (Shelly's app through Tasmota's own update page, wait, join Shelly's network) and a
"Send Shelly's firmware (restore)" button for when Shelly answers again (see [below](#going-back-to-shelly-experimental)).
Run on the ESP32-C3 board (2026-12-15, `S1G3` from a fresh Shelly 2.2.0, release image): model found by itself, build, check, flash, then
Tasmota 16.0.0 answered on its own network. Run on the ESP32-C6 board (2026-12-15, `Mini1G4` from a fresh Shelly 2.2.0) with a project file (no `wifi:`, one `backlog:` line):
the page compiled it in Docker, check and flash passed, and Tasmota 16.0.0 started with the host name from the `backlog:` line and its own network. Way back on the same C6 board (2026-12-15): first upload after the install, Shelly's app through Tasmota's web update, 2 minutes, then `restore` (run from the command line). The page's own restore button for this case was then run on the same board (install with the release image, Shelly's app through Tasmota's update, then the button: Shelly's loader 1.0.3 booted `app 1`). The page also showed the slot 0 refusal on that board (Shelly in `app_1` after the first run) and its restore button put Shelly in the other slot, after which the check passed; Shelly's loader 1.0.3 booted `app 1`. Not run on a real device.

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
> **Check the password you enter.** The release images keep Tasmota's default: once a network is set, they only retry and may not open the
> access point again. After the first successful connection run `WifiConfig 2` in the console if you want that fallback.
>
> **No Wi-Fi is set.** After the install Tasmota opens its access point `tasmota-XXXXXX-NNNN` (web page at `http://192.168.4.1`) for 3 minutes. Join it and enter your
> Wi-Fi there; if you miss the window, restart the device. A device in a wall must be within reach of your PC or phone for this.

Run on the ESP32-C3 (`S1G3`) and ESP32-C6 (`Mini1G4`) dev boards on 2026-11-29 with 16.0.0: install, start, access point and web page. On both also: two web
updates (the app slot changed each time, settings kept, also after a reset) and, in a separate install, the way back with `restore`.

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
`USER_BACKLOG`). They are **defaults**: they apply when Tasmota finds no settings of its own, which is the case after Shelly's firmware ([but not after an earlier Tasmota](#settings-from-an-earlier-tasmota));
settings saved later win.

**If the Wi-Fi cannot be joined**, the package makes Tasmota open its access point for 3 minutes, then restart and try again
(`WifiConfig 2`). Tasmota on its own only retries and never opens the access point once a network is set, so a typo would leave the
device unreachable. The price: while your router is off for a while, anyone nearby can join that access point and reconfigure the
device. `ap_on_failure: false` under `wifi:` keeps Tasmota's behaviour. Seen on 2026-11-29: with the commands on the C3 board
(`WifiConfig 4`: no access point in 100 s), and with a package built this way, written over UART to the C6 board: access point after
40 s, restart after 3 more minutes, then the next try.

> [!WARNING]
> **The Wi-Fi password is in the package in plain text.** `build` and `send` warn about it. Do not share, upload or commit the package.
> After every build, also a failed one, the tool removes from the Docker volume what was made from your settings (header, binaries, objects, Tasmota's copies);
> the Tasmota source and the toolchain stay cached, so the next build compiles Tasmota again (a few minutes) but downloads nothing.

## Settings from an earlier Tasmota

> [!WARNING]
> **A second install does not start fresh.** Tasmota keeps its settings in the NVS partition, and neither `restore` nor the next package removes them. The new
> project file's defaults (Wi-Fi, MQTT, template in `backlog:`) are then ignored, and your old Wi-Fi password stays in the flash, also under Shelly's firmware.
> Think of that before you sell or give away the device.

Seen on the C6 dev board on 2026-11-29: `send` of package A, back with `restore`, `send` of package B. Tasmota logged `CFG: Loaded from NVS` and still used A's
network, and A's password was found in the NVS partition. No way to prevent this with Tasmota's commands was tried; erasing the NVS partition over UART removes it.
Whether the old settings let you back in depends on them: with a package built with `wifi:` the access point comes up when that network is gone.

**Shelly's own data stays in the flash.** Tasmota's file manager does not show it, but it can be read out with a serial adapter. Seen on the C6 and C3 boards
with made-up values (device name, MQTT server and user, a script, a stored value; no passwords were set): with Shelly running from slot 0,
all of them were still readable in `fs_0` after Tasmota's install; from slot 1, Tasmota formatted `fs_1`, yet device name, MQTT server and
user were still readable there. Expect the same of your Wi-Fi and MQTT passwords, which was not tested. To really remove them, erase the
whole flash over UART before you give a device away.

**File system.** Shelly's partitions are named `fs_0` and `fs_1`. Tasmota looks for one named `spiffs` and, finding none, takes **`fs_1`**, whichever slot it runs
from, and keeps a copy of its settings there (`/.settings`). In the run above both partitions held only Shelly's files after `restore`. With parts written over
UART: Shelly's factory file system in `fs_1` was formatted by Tasmota (not tried with that of a used device; old blocks can stay in the flash), and a leftover
`/.settings` there also won over a new package.

## Updating Tasmota afterwards

Tasmota's own web update works and writes the other slot (checked: `app_1` equals the uploaded file, `otadata` selects it). In a browser it is the normal
**Firmware Upgrade** page. With `curl` three things are needed, otherwise Tasmota answers "Upload Successful" and changes nothing:

```
curl -H "Referer: http://<device>/up" http://<device>/up
curl -H "Expect:" -H "Referer: http://<device>/up" -F "u2=@firmware.bin" http://<device>/u2
```

The first call opens the upgrade page, which tells Tasmota what kind of file comes; without it the upload is ignored. The `Referer` header is required by
Tasmota; `Expect:` switches off `100-continue`, which its web server does not handle.

**Over the OTA URL** (`Upgrade 1`) it worked on the C6 and C3 boards on 2026-11-29, starting from a package compiled with `wifi:`: from a file on a PC
and from Tasmota's `ota.tasmota.com` release URL. Settings and Wi-Fi were kept. The new image is Tasmota's own, so features of your own
build are gone after it. This is a Tasmota update too: afterwards there is no way back over the network.

## After the install: make it safe

Shelly's firmware and its protections are gone. Before you connect a load:

1. **Set the template.** Without one no relay, button or meter works. None is shipped here. `backlog:` runs commands at the first start,
   so a `Template ...` command could go there; not tried.
2. **Check the over-temperature cut-off.** Read from the Tasmota 16.0.0 source, not tried: relays are switched off at 90 °C
   (`SetOption42`) only with a meter driver that enables it and a configured temperature sensor. It is on with the ADE7953 (2PM, EM),
   **off with the BL0942** (the meter of most plugs and PM relays) and there is none without a meter chip. Add your own rule and test it.
3. **Calibrate the meter.** Tasmota starts with its own default values, not with Shelly's factory calibration (`VoltageSet`,
   `CurrentSet`, `PowerSet`). The package has no part for the `shelly` partition, so the installer does not write it.
4. **Set a web password** (`WebPassword`). Tasmota's web page has none by default.

## Going back to Shelly (experimental)

> [!CAUTION]
> **Decide before you install.** The way back over the network needs two things in the flash, and no Tasmota setting or build flag provides them.
> Dev boards only; if a step fails, only UART helps.

| Needed | Why | What to do |
| --- | --- | --- |
| **Installed into slot 1** (`send` stops otherwise) | Shelly's app needs the old file system of the slot it lands in. After an install into slot 0, Tasmota has taken exactly that one (`fs_1`): Shelly finds no files of its own, sets "device identifiers", restarts before it commits, and Tasmota is back (seen on C6 and C3) | If `send` stops because of slot 0: `restore` first, wait two minutes, then `send --slot-swap` (run on the C3 board, way back ok) |
| **Shelly's boot state record** | Shelly's installer leaves it in `otadata`. One Tasmota app write keeps it, a second destroys it: `no valid boot state!`, restarting forever | Do not update Tasmota, or save the record right after the install and put it back ([below](#after-tasmota-updates-keep-shellys-record)) |

**Check before you try:** Tasmota's **Information** page marks the running partition with `*`. Right after the install it is `app_1`. If it is `app_0` after an
odd number of updates, Shelly would need the file system Tasmota uses: run one more update first (expected from the cause above, not tried).

> [!WARNING]
> **Keep the connection good during `restore`.** On the C3 board a `restore` whose download broke off had already installed Shelly's loader; the board then
> restarted forever and needed UART.

### After Tasmota updates: keep Shelly's record

Run on the ESP32-C3 board only (2026-11-29, `S1G3`): install, save, two web updates, put back, way back, `restore`, all fine. It writes raw flash with Tasmota's
Berry; the commands were sent as `Br ...` in the console (serial), not tried in the web console. The addresses are those of the tables used here.

1. **Right after the install, before any update**, save the record to a file (it survives updates). The answer must be `"4096"`:

   ```
   Br import flash var f=open('/shbs.bin','w') f.write(flash.read(0x12000,4096)) f.close() var g=open('/shbs.bin','r') var n=size(g.readbytes()) g.close() return n
   ```

2. **Immediately before the upload of Shelly's app**, put it back. The answer must be `"true"`; if it is not, do not upload:

   ```
   Br import flash var f=open('/shbs.bin','r') var b=f.readbytes() f.close() assert(size(b)==4096) flash.erase(0x11000,4096) flash.erase(0x12000,4096) flash.write(0x12000,b) return flash.read(0x12000,4096)==b
   ```

Without a saved file there is no tried way: the record belongs to this device and this install.

### The upload

Without a put-back record, the steps below work **only if Tasmota has never been updated since the install**.

Seen three times on the ESP32-C6 dev board (`Mini1G4`, 2026-11-07 with base 2.0.1, twice on 2026-11-28 with base 2.2.0) and twice on an ESP32-C3 board
(`RGBCCTBulbG3` 2.2.1 and `S1G3` 2.2.0 with its table at `0xf000`), each time as the **first** upload after a `send --slot-swap` that wrote slot 1, without UART:

1. Take **Shelly's own app image** (`Mini1G4.bin` inside the official package; 2.0.1 and 2.2.0 were used) and upload it through Tasmota's web update
   (the `curl` calls above, with this file). Tasmota writes it to the other slot and restarts into it.
2. **Wait at least 2 minutes and do not reset or unplug.** Shelly's firmware starts under Tasmota's bootloader (log: `pt @ 0x10000`), writes a boot state and commits
   after 90 s. A reset before step 3 is finished starts Tasmota again, also after the commit. **Do not upload anything again in that case:** it would be the second write.
3. Join the board's Shelly access point and run `python ota.py restore DEVICE`. The installer logs `Boot: cur 00000001, ... update? 1` and installs Shelly's
   bootloader and the newest cached firmware; after a reset the board logs `Shelly OS loader 1.0.3` and `Booting app 1`.

A bulb opens no access point after step 2: switch it on over Bluetooth first (`python ota.py ble call WiFi.SetConfig ...`, [ble](commands.md#ble)), without resetting
the device.

After an install that wrote slot 0 it did not work (table above); a second upload would then be the second write. Tested on dev boards only, not on a device in a wall or a socket. If a step fails, UART is the way out.

## Limits and risks

- **Do not count on a way back.** Shelly's bootloader is gone and `restore` does not work directly. The network route works only as long as Tasmota was never
  updated; after an update the board loops ([below](#going-back-to-shelly-experimental)). Otherwise only UART with a flash backup brings Shelly firmware back ([Recovery over UART](recovery-uart.md)).
- **Two boards.** One ESP32-C6 and one ESP32-C3 dev board, with three profiles. The classic ESP32 is refused. The device's relay, meter and buttons were not involved: Tasmota needs a template
  (GPIOs) for the device afterwards, and none is shipped here.
- **Shelly's file system image is dropped.** The package has an `nvs` part, but an earlier Tasmota's settings survived it
  ([Settings from an earlier Tasmota](#settings-from-an-earlier-tasmota)).
- **The slot matters.** Use `send --slot-swap`; a Tasmota install into slot 0 needs `--accept-no-way-back`.
- **eFuses.** The installer logs eFuse lines for an unsigned package (`FW signatures: want 07, got 00`), as with ESPHome packages
  ([Background](background.md#efuse)). On the dev board flash encryption, secure boot and the download mode were still off afterwards; `BLOCK3` was not read.
- **Licences.** Tasmota is GPL-3.0. The tool builds it on your machine and does not ship binaries; a package you share contains Tasmota under the GPL
  (and, with credentials, your secrets: do not share it).

---

[Commands](commands.md#build) · [Bootloader and slots](bootloader-and-slots.md) · [Credential check](credential-check.md) · [Research notes](research/tasmota.md)
