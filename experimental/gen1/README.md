# gen1_ota: self-update for ESPHome on a Shelly Gen1

An ESPHome external component for **Shelly Gen1 devices (ESP8266, rBoot layout)**. ESPHome's own OTA cannot work there,
because the ESP8266 OTA relies on the `eboot` bootloader and a Shelly Gen1 has rBoot instead. This component receives a new
firmware over the network, installs it into the app slot and arms rBoot's fallback to the stock firmware.

Status: **tested on a Wemos D1 mini that carries the Shelly 1, Shelly 2.5 or Plug S flash layout, on four real Shelly Plug S (the first: install through the stock updater, `send`, `revert`, meter and LED pins, calibration, later the `ota.py gen1` commands; two more: the install, and on one of them `ota.py gen1` from slot 1) and on one real H&T Gen1 (ESPHome's own OTA).** On one real Shelly 2.5 ESPHome runs from slot 1, updates from slot 1 with `send`, and a saved setting survived `revert` and the way back (powered over UART, relays not switched under mains); the same on one real Shelly 1 and one real Shelly 1PM, also powered over UART. See "What is tested".
**To install, update or go back, follow [INSTALL.md](INSTALL.md).** To test a model, see the [testing guide](TESTING.md)
(Plug S: [PLUGS-TEST.md](PLUGS-TEST.md)); new device pages follow [the template](DEVICE-PAGE-TEMPLATE.md).

## What does not work yet

The plug's own network as a fallback is flaky on the ESP8266 with ESPHome's defaults. With a WiFi client and `ap:`, the fallback network
starts after about 90 seconds, but ESPHome keeps retrying your WiFi at the same time and restarts the radio about every 12 seconds, which
takes the network down again. **`gen1_ota: exclusive_ap: true` fixes this** (needs ESPHome 2026.11 or newer, off by default): while the
fallback network is up, the WiFi is not tried. On the dev board (D1 mini class, ESPHome 2026.11.3, a WiFi that does not exist) a PC got
9 % of its pings answered without the option (29 of 325, about 9 minutes) and 94 % with it while the network was open (266 of 283), and
one `push` through that network installed an image. On a real Shelly 2.5 ([report](https://github.com/oxynatOr/free-shelly-ota/issues/195#issuecomment-7680703473))
600 pings in 10 minutes had no loss, and the device rejoined a phone hotspot that was switched on again during a pause. On a real Shelly 1PM
([report](https://github.com/oxynatOr/free-shelly-ota/issues/195#issuecomment-7682541928)) a `push` through the fallback network installed an image
(251 of 253 pings answered, both misses during the pause). A WiFi that returns while the network is open is joined at the next pause. On the dev board (2026-12-14, ESPHome 2026.11.3,
`reboot_timeout: 0s`, the WiFi switched on at a set time after the network opened) the device was back:

| Client on the plug's network | WiFi back after the network opened | Device in the WiFi again after |
|---|---|---|
| none | 11 s / 151 s / 280 s | 297 s / 157 s / 27 s |
| connected | 61 s / 600 s | 847 s / 308 s |

So it takes up to about 5 minutes without a client and up to about 15 minutes with one, which is then disconnected. No run rebooted the device.
This was not timed on a real device.
The price: after 5 minutes without a client the network pauses for about 90 seconds to try your WiFi again, so a plug can
take some minutes longer to come back after a router outage. **With a client connected the pause comes after 15 minutes, and then the device
reboots:** ESPHome's `wifi: reboot_timeout` (15 min by default) is held back only while a client is on an open fallback network. The network
returns about 90 seconds after the reboot, and a relay with `ALWAYS_OFF` is off then. **Set `reboot_timeout: 0s` under `wifi:` to prevent
that** (on the real 1PM: no reboot at the pause after 15 minutes with a client). `captive_portal:` also stops most retries in ESPHome, but it makes the Plug S
image too large (444,240 bytes, the receiver takes 425,984). Check the WiFi name and password twice before you send an image anyway.

ESPHome's own wireless install needs `gen1_ota: esphome_ota: true` (see "Updating with ESPHome's own tools" below, experimental).
Without it, updates go through this folder's tool (`gen1_ota.py send` or `push`). In both cases a config must keep `gen1_ota:` and
`wifi:` (with `ap:`) or the next update cannot reach the plug.

## What it does

- Receives a firmware image on a TCP port (default 8267), authenticated with a password (HMAC-SHA256 challenge/response).
- Stages the image in free flash, verifies the transfer CRC and the rBoot image structure and checksum.
- Copies it over the slot it runs from (slot 0, or slot 1 since the `Cache_Read_Enable` wrap, see "Slot 0 and slot 1") with a
  RAM-only routine (the flash that holds the running code is overwritten), then lets the hardware watchdog reset the chip.
  Before the copy the boot config points at the other slot (the stock), so a power loss in the middle boots the stock firmware.
- After the copy the boot config is set to "the same slot, unconfirmed, fallback = the other slot". The new app confirms itself after
  `confirm_after` (default 10 s) of running; a new app that crashes before that falls back to the stock firmware.
- Keeps the SDK's RF calibration away from the sector where the stock firmware keeps its RF init data (0x1FC000), which
  would otherwise make the stock boot-loop after the first ESPHome start.

## Layout: from a partition CSV

The flash layout (rBoot config sector, slot 0 and slot 1, the staging area) is not hard-coded. It comes from a partition CSV in the
format of the stock partition tables of the Gen2+ profiles (`Name, Type, SubType, Offset, Size`):

```yaml
gen1_ota:
  password: !secret gen1_ota_password
  partitions: SHSW-1-stock.csv     # next to the configuration, or one of components/gen1_ota/partitions/
```

```
# Name,       Type, SubType, Offset,    Size,
rboot,        boot, rboot,   0x0,       0x1000,
rboot_cfg,    data, rboot,   0x1000,    0x1000,
app_0,        app,  ota_0,   0x8000,    0xB3000,     # ESPHome runs from here and is installed here
fs_0,         data, spiffs,  0xBB000,   0x40000,
app_1,        app,  ota_1,   0x108000,  0xB3000,     # the other slot (the stock firmware), never touched
fs_1,         data, spiffs,  0x1BB000,  0x40000,
```

Used rows: `rboot_cfg`, `app_0`, `app_1`, `fs_0` and `fs_1`. The staging area is the unused end of `fs_0` when it follows `app_0` (Shelly 1
style), else the free flash below `app_0`; a row `stage` sets it by hand. While ESPHome runs from slot 1 the staging area is the
same on the other side: the free end of `app_1` (from `app_1 + 0x68000`) and `fs_1` (`0x170000-0x1FB000` on a Shelly 1); a row `stage_1` sets
it by hand, and without `fs_1` or `stage_1` an update from slot 1 is refused (`ERR state`). Everything else is derived (`layout.py`): the largest
accepted image, the linker script (generated, with the slot's origin), where ESPHome keeps its preferences and EEPROM, and the
sector for the SDK RF calibration. The build passes the numbers to the receiver as defines, so one component serves every layout.

`components/gen1_ota/partitions/` holds one file per Gen1 model (`SHSW-1-stock.csv`, `SHPLG-S-stock.csv`, `SHPLG2-1-stock.csv`, ...), read
from the manifest of the official package. For another package: `python tools/gen1_ota.py partitions <official-package.zip|manifest.json> -o my.csv`.
`convert`, `check`, `send` and `push` take `--partitions CSV` so the size limit of the layout is used.

Seen in the packages: the rBoot config sector is at 0x1000 on the Shelly 1, 1PM, 1L, 2, 2.5, EM, 3EM, i3 and Uni, and at 0x7000 on the
Plug S, Plug US, RGBW2, Bulb, Duo, Vintage, Dimmer, Dimmer 2 and H&T. **A build with the wrong CSV would read the wrong sector** (the
component then answers `ERR layout` and never confirms its boot), so use the CSV of your model.

Limits: the preferences, EEPROM and RF calibration must stay in the first MB of the flash (an ESPHome limit), and a slot above
1 MB (the Plug 2) needs the SDK cache mapping. Since the wrap of `Cache_Read_Enable` (see "Slot 0 and slot 1") an image runs from slot 1
at `0x108000` on the dev board; a slot at `0x100000` (the Plug 2) ran on the dev board with it as well (2026-12-14). `convert --partitions` can still set the SDK cache byte
for the second MB; that is the older, experimental way and does not cover every call.

## Flash layout of the Shelly 1 (2 MB, rBoot "big flash"; the `shelly1` preset)

| Address | Content |
|---|---|
| 0x0000 | rBoot (the stock one, never replaced) |
| 0x1000 | rBoot config (current rom, previous rom, unconfirmed flag, rom addresses) |
| 0x8000 | slot 0: the ESPHome app, 0xB3000 bytes. Images up to 0x68000 (425,984 bytes) are accepted |
| 0x70000 | staging area for the incoming image (up to 0xFB000: the unused end of slot 0 and `fs_0`) |
| 0xFB000 | ESPHome preferences (the sector that starts at `_SPIFFS_end` in the linker script), directly behind `fs_0` |
| 0xFC000 | EEPROM (`_EEPROM_start`) |
| 0xFD000 | RF calibration (moved here by the component) |
| 0x1FD000-0x1FFFFF | SDK system parameters of a 2 MB header (the SDK takes them from the end of the flash size in the header at address 0; a 1 MB header would put them at 0xFD000 and is refused) |
| 0x108000 | slot 1: the stock firmware (never touched), its file system at 0x1BB000 |
| 0x1FB000 | `rf_cal_data` in the stock's manifest; the component leaves it alone (on one Shelly 2.5 it stayed empty over several stock runs) |
| 0x1FC000 | stock RF init data (ESPHome must not touch it) |

The component refuses to do anything if the boot config does not show exactly the layout it was built with (`ERR layout`).

## Use

```yaml
external_components:
  - source:
      type: local            # or git, once this lives in a repository
      path: components

esp8266:
  board: esp_wroom_02

# No `ota:` block here: ESPHome's own OTA needs `esphome_ota: true`, see below.
gen1_ota:
  password: !secret gen1_ota_password   # at least 8 characters
  # port: 8267
  # confirm_after: 10s
  # exclusive_ap: true    # reliable fallback network, needs ESPHome 2026.11 (see above)
```

Build as usual (`esphome compile`). The ESPHome build produces `firmware.bin` (eboot + sketch) and `firmware.ota.bin`
(sketch); the tool takes either.

### Updating a device that already runs this component

```
export G1OT_PASSWORD=...        # or --password-file
python tools/gen1_ota.py push .esphome/build/<name>/.pioenvs/<name>/firmware.bin --host <ip>
```

`push` = `convert` (ESPHome binary to rBoot image) + `check` + `send`. Exit status 0 only if the device answered `OK`. The device
resets itself a few seconds later; the AP/IP comes back when the new app is up.

### Updating with ESPHome's own tools (`esphome_ota`, experimental)

```yaml
ota:
  - platform: esphome          # port 8266
    password: !secret gen1_ota_password   # or `encryption:` (key from `api: encryption:`)

gen1_ota:
  esphome_ota: true            # backend for the rBoot layout instead of eboot's
  own_protocol: true           # default: keeps port 8267 and tools/gen1_ota.py (send, push, revert); needs `password:`
  password: !secret gen1_ota_password
  partitions: SHSW-1-stock.csv
```

`esphome upload`, `esphome run` and the ESPHome Builder (Install -> Wirelessly) then update the device, see `example-esphome-ota.yaml`.
Off by default: an existing configuration does not change.

- **How it works:** the component brings its own ESP8266 OTA backend. It converts the uploaded image to the rBoot format while it
  arrives, stages it, checks MD5 and structure, and installs it with the same routine as port 8267 when ESPHome reboots. The stock
  firmware in the other slot stays the fallback.
- **`ota: platform: esphome` without `esphome_ota: true` is a configuration error**, because ESPHome's own backend would overwrite
  the rBoot slots.
- **`own_protocol: false`** closes port 8267. Then `gen1_ota.py` cannot be used, **`revert` included**.
- **A device that runs an older `gen1_ota` image** needs one update over the old route (`gen1_ota.py push`) first.
- **Size:** about 15 kB more flash. The limit for an image stays the same, so larger configurations may not fit.
- **Fragile point:** ESPHome has no hook for another backend. The component leaves the core's backend files out of the build and puts
  its own in their place. A change in ESPHome's `ota` component breaks the build (not the device).
- A battery device accepts an update only while it is awake.

Tested: on the D1 mini (2026-11-13, ESPHome 2026.10.0: three uploads, wrong password, a file that is no image, a reset during the
copy) and on one real Shelly H&T Gen1 (SHHT-1) from the ESPHome Builder (2026-11-17 with 2026.10.2, 2026-11-20 with 2026.11.0, also
with `encryption:`). The H&T needs its own support for its second microcontroller, which is not part of this repository.
Those runs used the build before it was merged into this folder (without `revert`). The merged code ran on the D1 mini on 2026-11-29
(ESPHome 2026.11.0, Shelly 1 layout): `esphome upload` A to B, `push` back to A, a crashing image (stock boots), `revert` (stock
boots) and a reset during the copy (stock boots). It has not run on a real device yet. Not tested: a Plug S, a Shelly 1, an image close to the size limit (`plugs.yaml` with `esphome_ota`
builds to 410,320 bytes of 425,984).

### Way back to the stock firmware, without UART

```
export G1OT_PASSWORD=...
python tools/gen1_ota.py revert --host <ip>
```

`revert` asks the running ESPHome to boot the stock firmware from the other slot. The receiver first walks the image in slot 1
(structure and checksum, so an empty or damaged slot is never booted), then points the rBoot config at slot 1 and restarts. The
stock firmware starts from its own file system (the one it kept when ESPHome was installed) and answers with its access point and
`/shelly` again. ESPHome stays in its slot: a package for Shelly's updater (`make_stock_pkg.py ... --image`) installs it again, into the slot the stock does not run from.

The unconfirmed flag is left at 0 on purpose: the stock reads a set flag as "I was just updated" and reverts to ESPHome. So there
is no automatic fallback after a `revert`; the slot check is the protection. A device whose ESPHome image was built before
this command existed has no `revert`; it needs one update (`push`) first.

`revert` also clears byte 9 of the rBoot config sector. The stock sets that byte when it installs a package (it reads `01` after the first install),
and while it is `01` the stock downloads a new package after a `revert` but does not write it, so ESPHome cannot be installed again (found on a real
Plug S, reproduced on the dev board: with byte 9 set to 0 the stock wrote the package). A plug reverted by an image built before 2026-11-12 needs byte 9
set to 0 once over UART, see PLUGS-TEST.md.

### First installation

The short way, from the repository root: `python ota.py gen1 build <MODEL> --compile your.yaml` gets the official
package, compiles your config and writes the package for Shelly's updater, `ota.py gen1 send` hands it to the device, and later `gen1 push` and `gen1 restore`
update it and lead back to the stock firmware ([docs/commands.md#gen1](../../docs/commands.md#gen1)).
What follows is what it does, and the other ways.

The device has to end up with the **stock firmware in the other slot** (the fallback) and ESPHome in one of the two. Two ways:

1. **Over the stock updater, no serial adapter.** A factory device runs the stock from slot 0, so an ESPHome package lands in slot 1.
   An image built with the `Cache_Read_Enable` wrap (this version, see "Slot 0 and slot 1") runs from there, so **one package is enough**:
   `make_stock_pkg.py <stock-dir> --image <image> --out esphome.zip`, serve it over HTTP, call
   `http://<shelly>/ota?url=http://<pc>:8000/esphome.zip`. It lands in slot 1, starts and confirms itself (verified on the dev board with
   the Shelly 1 stock, 2026-12-06).
   An image **without** the wrap does not run from slot 1 (it crashes, rBoot falls back to the stock), and then the old three-step sequence
   is needed (verified on the bench):
   1. The package as above: it lands in slot 1, crashes, rBoot falls back to the stock in slot 0.
   2. `make_stock_pkg.py <stock-dir> --flip --out flip.zip` and update with it: the stock accepts a package with a changed
      build id and writes it to slot 1, the device now runs the stock from slot 1.
   3. Update with `esphome.zip` again: it lands in slot 0, boots, confirms itself.
   The stock updater needs a stored (uncompressed) zip with the full manifest; it does not check a signature.
   `<stock-dir>` is the extracted official Shelly firmware zip. Those files belong to Shelly and are not part of this project.
   **If the device ran another firmware before** (for example Tasmota and then tasmota-to-mgos), the bootloader at 0x0 may not be
   Shelly's. On one such Plug S the package installed, but the stock came back after about 5 seconds, again and again. A package built
   with `--write-boot` makes the stock updater write Shelly's `rboot.bin` as well; after that ESPHome started
   ([report](https://github.com/oxynatOr/free-shelly-ota/issues/195#issuecomment-7691973741)). Whether the old bootloader or its 80 MHz flash header was the
   cause is not known. Use it only in that case: it rewrites sector 0, and a power loss at that moment needs UART.
   On a dev board with the Plug S stock (2026-12-14) the package from this option left Shelly's `rboot.bin` in sector 0 with the header DOUT,
   2 MB, 40 MHz (80 MHz before), and a package without it left sector 0 untouched. On that board ESPHome also ran with the 80 MHz header and
   Shelly's bootloader, so the speed alone did not stop it there; the plug has another flash chip.
2. **Over serial (UART):** write the image to 0x8000, the stock app to 0x108000 and the stock file system to 0x1BB000, and set the
   boot config (current rom 0, flags 0). Needs the stock files too.

**WiFi is not taken over from the stock.** The stock keeps its WiFi settings in its own configuration file in its file system (copied between
its two file systems on each update); ESPHome does not read it and takes the network from its `wifi:` block. Put your WiFi in the configuration
before you install, or the device only opens its own `ap:` network after the first install. A firmware of its own can read the stock's file:
[andrewagner86](https://github.com/andrewagner86)'s Arduino firmware takes the network from `conf9.json` in the stock's file system on its first start and
connected right after the install on a Shelly 2.5.

**Restoring a device to the stock over UART.** The stock's `rboot.bin` has "unknown" as the flash size in its header, so esptool needs `-fs 2MB`
(otherwise the header it writes is wrong). On a 2.5 (addresses from its manifest; other models differ, see their CSV in
`components/gen1_ota/partitions/`), with `rboot.bin`, the stock app (`switch25.bin` there), `fs.bin` and `esp_init_data_default_v08.bin` from the
official package, and a UART adapter on an unpowered-from-mains device:

```
esptool write-flash --erase-all -fm dout -fs 2MB -ff 40m 0x0 rboot.bin 0x8000 switch25.bin 0xBB000 fs.bin 0x1FC000 esp_init_data_default_v08.bin
```

With `--erase-all` the RF calibration is gone too. andrewagner86 first reported that the stock writes it again, and later corrected this: on that
Shelly 2.5 `0x1FB000` was still empty after several stock runs. The stock then runs from slot 0 and the next update through its updater goes to slot 1.


## Protocol (port 8267)

1. Device sends 16 random bytes (nonce).
2. Client sends `"G1OT"`, u32 size, u32 crc32 (zlib), little endian, then `HMAC-SHA256(password, nonce || those 12 bytes)`.
3. Device answers `READY\n`, or `ERR auth`, `ERR size`, `ERR layout`, `ERR flashsize` and closes (a wrong password also costs one second).
4. Client sends the image. The device stages it, verifies CRC and image structure, answers `OK\n` (or `ERR crc`, `ERR verify`,
   `ERR flash`, `ERR image`, `ERR receive`) and installs.

Way back: the same handshake with `"G1RV"` and size and crc 0. The device answers `OK\n` and restarts into the stock firmware, or
`ERR stock` (no valid image in the other slot), `ERR layout`, `ERR flash`, or on `send` also `ERR state` (running from slot 1 and the layout has no staging area for it). No image follows.

A password protects against strangers on the network. It does not prove who built the image (there is no signature), and the
traffic is not encrypted.

## Slot 0 and slot 1

rBoot does not map the flash window for slot 1; the stock app does it itself (`Cache_Read_Disable`, read the boot config,
`Cache_Read_Enable(odd, mb, 1)`). The Arduino SDK that ESPHome uses did the default mapping instead, so an ESPHome build started from slot 1
ran the slot-0 bytes and crashed. The cause (found by [andrewagner86](https://github.com/andrewagner86) on a Shelly 2.5, issue #47): the
SDK (`Cache_Read_Enable_New`, at start and after every flash write) and the core (`mmu_wrap_irom_fn`) call the ROM function
`Cache_Read_Enable` with a map from a byte that only Espressif's bootloader sets. The component now adds
`-Wl,--wrap=Cache_Read_Enable`; the wrapper reads the current slot from the rBoot config once and passes the MB of that slot on (as
rBoot's `rboot-bigflash.c` does). A slot at `0x108000` has the same offset in the second MB as slot 0 has in the first, so the same image
(irom at 0x40208010, `gen1_slot0.ld`) runs from both slots.

Bench result (2026-12-05, D1 mini, Shelly 1 layout, ESPHome 2026.10.0): the image written to slot 1 with the config set to rom 1 starts
(`Booting rom 1 (0x108000)`), confirms its boot (a flash write from slot 1) and stays there over several resets; the same build also runs
from slot 0. The one start right after flashing that fell back to slot 0 is explained: rBoot gives an unconfirmed image exactly one start, and
the bench reset the board a second time before the 10 s confirmation (`First boot, attempt 1`, then `Booting rom 0`); reproduced on purpose.
Six runs without a second reset stayed in slot 1. Without the wrap the same build crashes from slot 1 at once (`Fatal exception (0)`, in a loop), so the wrap is
what fixes it.

`gen1_ota` updates from either slot. It reads the running slot from the rBoot config, stages the new image in the free end of that
slot and its file system (slot 1: `0x170000-0x1FB000`), copies it over its own slot and sets "same slot, unconfirmed, fallback = the
other slot"; `revert` boots the other slot. Bench (2026-12-06, same board): `send` of a second image to the image running in slot 1 -> `OK`,
slot 1 holds the new image byte for byte and it starts and confirms; `revert` from slot 1 -> `OK`, boots slot 0; a reset in the middle of the
copy boots slot 0 (the stock). The staging area of slot 1 overwrites `fs_1`, which holds nothing of the stock while ESPHome runs from slot 1.

**Preferences moved (2026-12-06).** ESPHome writes its preferences into the sector that starts at `_SPIFFS_end`. That was `0xFA000`, the last
sector of `fs_0`, which is the stock's file system (settings, WiFi) while ESPHome runs from slot 1, so a saved preference could have damaged
it. Preferences, EEPROM and RF calibration now lie behind `fs_0` (`0xFB000`, `0xFC000`, `0xFD000`), outside both slots and both file systems.
Bench: an image in slot 1 that counts its boots in a restored global kept the count over three boots (1, 2, 3); of the flash only `0xFB000`
(preferences), `0xFD000` (RF calibration) and the SDK parameters (`0x1FD000-0x1FFFFF`, 2 MB header) changed, `fs_0` and `0xFA000` stayed identical.
The first update to an image with the new layout loses the saved preferences once (restored switch states and so on); the stock side is not
affected. The sectors `0xFB000-0xFD000` were already used before (EEPROM, RF calibration) without a known problem for the stock firmware;
`0xFD000` is new, it is free in the manifests and the stock's SDK keeps its parameters at the end of a 2 MB flash.

**Not done yet / open:**
- The SDK takes the flash size from the header at address 0. With "unknown" there (as in the package's `rboot.bin`, if it is flashed without `-fs`)
  it assumes 512 kB and the update is refused (`ERR flashsize`). Since the preferences moved (below) the SDK parameters must also lie above
  ESPHome's own sectors, so a **2 MB header is required**; a 1 MB header is refused as well.
- The Plug 2 (slots at `0x100000` / `0x200000`) has run both on the dev board (2026-12-14), not on a real device.

**Bench 2026-12-06 (D1 mini, ESPHome 2026.10.0).** With the wrap: (1) Shelly 1 stock in slot 0, one ESPHome package through the stock updater ->
ESPHome in slot 1 runs and confirms (config: current 1, previous 0, flag 0, byte 9 = 1 set by the stock); `send` to the image in slot 1 -> `OK`; `revert`
(byte 9 cleared) -> the stock answers `/shelly` from slot 0; the same package through the stock updater again -> ESPHome in slot 1 again. (2) Control
build without the wrap: crash from slot 1. (3) `esphome upload` (the `esphome_ota` backend) to the image running in slot 1 -> `OK`, slot 1 holds the new
image byte for byte, it runs. (4) Plug S layout (config sector at `0x7000`, the real Plug S stock in slot 0): image in slot 1 runs, `send` to it -> new
image runs, `revert` -> the Plug S stock boots with its file system. The board was restored byte for byte after every series.

**A real Shelly 2.5 ([andrewagner86](https://github.com/andrewagner86), [report](https://github.com/oxynatOr/free-shelly-ota/issues/47#issuecomment-7477107925), stock 1.14.1, powered over UART).** Not ESPHome: the
reporter's own Arduino firmware (core 3.1.2, SDK 2.2.x) with the same wrap. One package through the stock updater installed it into slot 1, where it
started, confirmed, wrote flash and restarted; with the stock in slot 1 the same image ran from slot 0. A way back that does what `revert` does (byte 9
cleared) worked from both slots, and one update brought the image back, more than five times. A full flash read afterwards showed `0xFB000-0x103FFF`
empty: the stock had not written there, which covers the sectors for preferences, EEPROM and RF calibration. Not tried: relays, inputs, meter, ESPHome,
a stock factory reset.

**ESPHome on the same Shelly 2.5 ([andrewagner86](https://github.com/andrewagner86), [report](https://github.com/oxynatOr/free-shelly-ota/issues/195#issuecomment-7680703473), 2026-12-13, stock 1.14.1,
ESPHome 2026.11.3, `SHSW-25-stock.csv`, powered over UART).** With the stock moved to slot 0 by `flip.zip`, the ESPHome package landed in
slot 1 and confirmed its boot. `send` from slot 1 -> `OK`, the new image runs from slot 1; `revert` -> the stock boots from slot 0 with its own
file system and WiFi settings; the package through the stock updater again -> ESPHome in slot 1, and a relay state and a boot counter saved in
flash were still there. The log showed a few `gen1_ota took a long time for an operation (51 ms / 54 ms)` warnings. Not tried: relays under
mains, meter values.

**ESPHome on a real Shelly 1 and Shelly 1PM ([andrewagner86](https://github.com/andrewagner86), [report](https://github.com/oxynatOr/free-shelly-ota/issues/195#issuecomment-7682541928), 2026-12-13,
ESPHome 2026.11.3, `SHSW-1-stock.csv` / `SHSW-PM-stock.csv`, powered over UART).** Both were first restored over UART to stock 1.14.0 from the official
package (one had run a third-party firmware, the other an older stock with an older rBoot), so the stock ran from slot 0 and no `flip.zip` was
needed. On both: the ESPHome package through the stock updater -> slot 1, boot confirmed; `send` from slot 1 -> `OK`; `revert` -> the stock boots
from slot 0 with its WiFi settings; the package again -> slot 1, with the saved relay state and boot counter still there. On the 1PM also a `push`
through the fallback network with `exclusive_ap: true` and `reboot_timeout: 0s`. Not tried: relays under mains, meter values under load, the
updater path from the older stock (tried later, see below).

**A 1PM on the old stock, and a second Plug S ([andrewagner86](https://github.com/andrewagner86), [report](https://github.com/oxynatOr/free-shelly-ota/issues/195#issuecomment-7691973741), 2026-12-14).**
1PM with stock `20191219-114622` and its older rBoot, powered over UART: the same ESPHome package through that updater -> slot 1, boot confirmed;
`revert` -> the old stock is back; the package again -> slot 1. This old stock kept scanning for a Wi-Fi that no longer existed without opening
its own network; a factory reset (switch input toggled 5 times in the first minute) opened it, with all 12 hex digits of the MAC in the name.
Plug S closed, on mains, everything over Wi-Fi, ESPHome 2026.11.3: it came from tasmota-to-mgos and needed `--write-boot` (see "Installing").
Then ESPHome ran from slot 0, the relay switched over the API, `send` -> `OK`, `revert` -> stock 1.14.0 in the normal Wi-Fi, and the normal
package installed again. The NTC read a plausible 33.5 °C; the voltage (206 V) was not checked against a meter. With `web_server` added,
`plugs.yaml` is too large for the receiver (442,832 bytes).

**Three Plug S of one owner ([sipe](https://github.com/sipe), [report](https://github.com/oxynatOr/free-shelly-ota/issues/47#issuecomment-8166763660) and [report](https://github.com/oxynatOr/free-shelly-ota/issues/211#issuecomment-8167352244), 2026-12-28).** All on stock 1.14.0 before.
Two of them took one ESPHome package each through the stock updater, without `flip.zip`, and started at the first try. The report said from slot 1, but the
rBoot config read later showed slot 0 on both, with the stock in slot 1 ([correction](https://github.com/oxynatOr/free-shelly-ota/issues/47#issuecomment-8188341499), 2026-12-29). The first plug got a `send` from an older ESPHome build: its saved scales were back at 1.0 afterwards, which fits
the new place of the preferences (behind `fs_0`). On that plug the whole circle ran with `ota.py gen1` (ESPHome 2026.11.3): `restore`, `build`, `send`, `push`,
`restore`, `send`. The stock came back with its settings each time, and the saved scales survived every step (they were in RTC memory then, and were lost later in a longer power cut, [report](https://github.com/oxynatOr/free-shelly-ota/issues/47#issuecomment-8197137674)). The same factors on all three plugs do not fit, see
[PLUGS-TEST.md](PLUGS-TEST.md#second-series-three-plugs-compared).

**Slot 1 on a real Plug S (the third of these plugs, [report](https://github.com/oxynatOr/free-shelly-ota/issues/47#issuecomment-8188341499), 2026-12-29, ESPHome 2026.11.3).** An update of the stock from 1.14.0
to 1.14.1-rc1 through its own updater moved the stock to slot 0. After that `ota.py gen1 send` put ESPHome into slot 1; `push` from there, `restore` and a second
`send` worked too. A read-only text sensor (`ESP.flashRead` at `0x7000`) showed current slot 1, previous slot 0 and unconfirmed flag 0 after `send`, after `push` and
after the second `send`, each time also 65 s later. The saved scales survived `send` and `push`.

## What is tested

On the D1 mini with the Shelly 1 layout (2 MB header, 4 MB chip), ESPHome 2026.10.0 (Arduino core 3.1.2, SDK 2.2.1):

| Test | Result |
|---|---|
| Build on a clean toolchain cache | the linker script is found, irom at 0x40208010 |
| Boot, confirmation after 10 s | flag and attempt counter cleared |
| Stock sectors 0x1FB000-0x1FC000 after an ESPHome run | byte-identical to the stock baseline |
| Stock boots after ESPHome ran | yes |
| Wrong password | `ERR auth` |
| Corrupt checksum / too small / too large | `ERR image` / `ERR size` / `ERR size` |
| Update A to B over WiFi with the tool | `OK`, B boots and confirms |
| New app that crashes right after boot | rBoot falls back to the stock after one failed boot |
| Reset 2.5 s after the `OK` (during the copy) | stock boots, no boot loop |
| `revert` (Plug S layout, 2026-11-11) | `OK`, the stock boots from slot 1 with its own file system and answers `/shelly`; a package for the stock updater then puts ESPHome back into slot 0 |
| `revert` leaving byte 9 of the rBoot config at 1 (Plug S layout, 2026-11-12) | the stock downloads a new package (`GET` seen) and restarts, but slot 0 stays unchanged: the stock did not write it |
| `revert` clearing byte 9, then a package through the stock updater | slot 0 holds the new image, ESPHome runs and confirms (config afterwards: current 0, previous 1, flag 0) |
| `revert` with the unconfirmed flag set | the stock tries to take over the old file system and reverts to ESPHome (`Update failed, reverting to ROM 0`): this is why the flag stays 0 |

Host side: `python -m pytest tests` (conversion, image check, protocol against a simulated device).

**Can a device out of the box have the wrong size there?** Not one whose stock runs (dev board, 2026-12-07, Shelly 1 stock): with the
package's unfilled header ("unknown") and with a 1 MB header the stock restarts in a loop (about 11 times a second, `rf_cal[0] !=0x05`), with
a 2 MB header it boots. The package's `rboot.bin` holds a placeholder that is filled in when the device is flashed. So the refusal concerns boards
flashed by hand, not a Shelly that was installed over its own updater.

**Flash size in the boot header.** The SDK takes the flash size from the header at address 0. On a bench image whose header says
"unknown" it assumed 512 kB and read its parameters from 0x7C000, inside the staging area: the app crashed in the Wi-Fi start after
an update, and the stock firmware in the other slot restarted in a loop. With a 2 MB header both work. A factory dump of one Shelly
H&T says 2 MB. On a dev board, flash with `esptool write-flash -fm dout -fs 2MB -ff 40m`.

Since then the component refuses an update (both ways) when the SDK's parameter area would lie inside the staging area: port 8267
answers `ERR flashsize`, ESPHome's OTA says "ESP has been flashed with wrong flash size" (its advice to change the `board` option
does not help here), and the log says it at the start. `revert` does not work then either: it answers `ERR stock`, because the SDK
cannot read the other slot, and the app keeps running. Only a UART flash helps. Tried on the D1 mini with both headers (2026-11-29).

## What is not tested

- ESPHome on any Gen1 device other than the Plug S, the H&T, the 2.5, the 1 and the 1PM (on the last three relays and inputs were not exercised; on the Plug S the first start, the config afterwards, restarts after power cuts, the relay, a second update, `revert`, installing again afterwards, both LEDs and the meter wiring were reported; the meter was calibrated on one plug against a Shelly Plus Plug S V2 with four loads, and two more plugs were compared with that one; the three-update case and the NTC temperature were not tried). Flash size assumed 2 MB, GPIO pins of the relay and input not set up in the example:
  the stock app uses GPIO4 for the relay and GPIO5 for the switch input, read from the firmware).
- Writing the `boot` part (rBoot itself, `make_stock_pkg.py --write-boot`) on any model other than one Plug S, and a power loss while it is written.
- A power cut during the one-sector config write of `revert`. On one real Plug S `send` and `revert` worked (the stock came back with its settings and WiFi); installing
  ESPHome again afterwards failed because of byte 9 (see above); after the one-time UART fix it worked on that plug. `revert` with the fixed image and installing again without UART worked there too.
- Power loss at other moments of the copy, and several updates in a row on the same device.
- Images close to the 425,984 byte limit; a running image larger than the limit would overlap the staging area (the check only
  looks at incoming images).
- Other Gen1 models; their flash layout may differ (the component checks the boot config and refuses otherwise).

## Files

`plugs.yaml` is a complete ESPHome configuration for the Plug S Gen1 (WiFi with the plug's own network as fallback, API, relay, button, both LEDs,
meter with limits, energy, temperature, `gen1_ota` instead of `ota:`), written from the ESPHome documentation with the pins and values of the ESPHome
device page. It built, started and kept its fallback network on the dev board; the LEDs and the meter wiring were confirmed on a real plug with the test image (2026-11-13); the meter is calibrated on one plug (factors in `plugs.yaml`; another plug read up to 5.7 % off with them) and the NTC temperature part has not been tried.
`example-esphome-ota.yaml` shows the `esphome_ota` setup. `example-plugs-test.yaml` and `example-plugs-meter.yaml` are the small test images used for the first runs. `plugs-cali.yaml` is a package with runtime
calibration of the BL0937 meter (scales for voltage, current and power as numbers in the plug, adapted from the cali.yaml sketch for the Power Strip 4 Gen4);
`example-plugs-meter.yaml` includes it, and `tools/plug_cal.py` does its web calls (`read`, `calibrate`, `scales`, `set-scales`, `reset`, and `session` for a guided measurement series with a report). It was used on a real plug (2026-11-23). It needs ESPHome 2026.11.0 or newer and keeps its values in flash since 2026-12-29 (on a real plug the scales survived 2 h 38 min without power and the way to the stock and back, 2026-12-30, [report](https://github.com/oxynatOr/free-shelly-ota/issues/47#issuecomment-8236780828)).

| Path | Purpose |
|---|---|
| `components/gen1_ota/` | the ESPHome component (Python glue, C++ receiver, backend for ESPHome's OTA, `layout.py`, `partitions/*.csv` per model; the linker script is generated) |
| `tools/gen1_ota.py` | convert, check, send, push |
| `tools/make_stock_pkg.py` | packages for the stock updater (first installation) |
| `tests/test_tool.py`, `tests/test_layout.py` | host-side tests |
| `example.yaml`, `example-plug2.yaml`, `secrets.yaml.example` | minimal configurations (Shelly 1, Plug 2) |

## Notes for whoever picks this up

- ESPHome ignores `extra_scripts` in its native build, so `__init__.py` writes the linker script into `<build>/.pioenvs/<name>/ld`
  (searched by the native build) and, for the PlatformIO build, installs it with a pre-build script.
- The wrapper `-Wl,--wrap=user_rf_cal_sector_set` is specific to the SDK 2.2.x path of the Arduino core. A core that uses SDK 3
  registers a partition table instead and needs a different fix.
- `firmware.bin` from ESPHome starts with eboot; `gen1_ota.py convert` detects that by the address of the first segment.
- rBoot's checksum covers only the inner image, not the irom segment; the transfer CRC covers everything.
- Licence: Apache 2.0 like the rest of this repository (see `../../LICENSE` and `../../NOTICE`). Exception: `components/gen1_ota/gen1_ota_backend.cpp` and `.h` (the `esphome_ota` backend) are derived in part from ESPHome's GPL-3.0 OTA backend and are marked GPL-3.0-or-later; a firmware built with `esphome_ota: true` is therefore GPL-3.0-or-later like ESPHome's own C++. Shelly's files (stock firmware, packages,
  flash images) are not part of this folder and must not be added; `.gitignore` already excludes `*.bin`, `out/` and `secrets.yaml`.
