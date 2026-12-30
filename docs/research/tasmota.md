# Research: Tasmota instead of ESPHome

[← README](../../README.md) · [Documentation](../README.md) · [ROADMAP](../../ROADMAP.md)

Notes for a `build --tasmota` mode that packs a Tasmota image into the official Shelly package, with a compile step like `build --compile` for ESPHome.
Status: planning, nothing built or run on a device. Everything below is read from the sources named, **not confirmed on a device**.

## What mgos32-to-tasmota32 does

[tasmota/mgos32-to-tasmota32](https://github.com/tasmota/mgos32-to-tasmota32) (GPL-3.0, archived 2025-08-06) is a reference only; this project uses no code,
binary or ZIP from it. Read from its README and `build-zip.sh` (2026-11-05):

- **Three stages for the user.** Tasmota ZIP through the Shelly web UI, then Tasmota's "Auto-configuration" replaces the "locked bootloader", then the
  Partition Wizard moves to the Safeboot layout. Internet is needed. No way back to Shelly. Shelly firmware 1.5+ is not supported, Matter devices are impossible.
- **The ZIP is a normal Shelly OTA package.** `manifest.json` plus bootloader, partition table, `otadata.bin`, app and filesystem image, stored (`zip -0`).
  It carries **its own** boot part (`min_version` 0.0.0), partition table (`pt`, with `addr`), a clean `otadata`, an `nvs` part filled with 0xFF, the app
  (`ptn: app_0`) and an `fs` part. So Shelly's installer accepted a package that replaces the partition table on the devices it lists (Gen2/Gen3 ESP32 and
  ESP32-C3, Tasmota 12.5.0). Whether the same holds on current firmware and on the ESP32-C6 is not known.
- **Chips and layouts it ships:** ESP32-C3 with the 8 MB table (pt at `0xf000`) and the 4 MB table (pt at `0x8000`), classic ESP32 with 4/8/16 MB tables (boot
  at `0x1000`). Apps: `tasmota32c3.bin`, `tasmota32solo1.bin`, `tasmota32.bin`, `tasmota32-lvgl.bin`. No ESP32-C6 and no Gen4 device is listed.
- **Stage 2 is needed** because the shipped bootloader is not the final Tasmota one (the README says skipping it bricks the device on the next boot).

## What this means for the plan

- The one-step idea (Tasmota bootloader + clean `otadata` in the package, as `--esphome-factory` does) is the same shape as the mgos32 ZIP; the open points
  are what Tasmota needs in its bootloader and partition table so no second stage is needed, and whether the C6 installer takes a changed `pt`.
- Two layouts to try on the dev board: **(1)** Shelly's stock table kept (Tasmota in `app_0`, its own OTA alternating `app_0`/`app_1`, no safeboot), **(2)**
  the package replaces `pt` with a Tasmota table. (1) keeps all checks in `bootswap.prepare` valid; (2) follows what mgos32 ships.

## Compiling Tasmota

- Environments: `tasmota32c6` and `tasmota32c6-safeboot` (also `tasmota32c3`, `tasmota32`, `tasmota32solo1`, ...), defined in `platformio_tasmota_env32.ini`.
  Safeboot images end in `-safeboot.bin`. A factory image is not named in that file.
- Docker: the `blakadder/docker-tasmota` image from [tasmota/docker-tasmota](https://github.com/tasmota/docker-tasmota); the Tasmota source is mounted at
  `/tasmota`, `-e <env>` selects the build, results land in `build_output/firmware`. Own settings go in `tasmota/user_config_override.h` (features only in
  the base environments, not in variants) and `platformio_override.ini`.
- Not known yet: build time cold and warm, size of the toolchain cache, whether a pinned release tag builds the C6 environment with that image.

## Measured 2026-11-05: Tasmota v16.0.0 `tasmota32c6` built in Docker

Built by hand with PlatformIO 6.2.0 in a Docker volume (cold 3 min 46 s). Read from the build output and the C6 Arduino libs, not yet run on a board.

- **Tool image.** `blakadder/docker-tasmota:latest` ships PlatformIO 6.2.0.post1; Tasmota's platform refuses it (`IncompatiblePlatform`) and the image's entrypoint
  still exits 0. So `docker/tasmota/Dockerfile` builds our own image with `platformio==6.2.0`. A build is only good if its files exist.
- **The build downloads** the platform (GBs, cached in the volume) and `tasmota32c6-safeboot.bin` from `ota.tasmota.com` (needs the network).
- **Files:** `bootloader.bin` 12864 bytes (for `0x0`), `partitions.bin` 3072 bytes (for `0x8000`), `firmware.bin` 2294368 bytes (about 2.2 MB, fits the 0x300000
  slots), `firmware.factory.bin` 3211872 bytes. Default table: `nvs 0x9000`, `otadata 0xe000`, `safeboot 0x10000` (0xD0000), `app0 0xE0000` (0x2D0000), `spiffs 0x3B0000`.
- **Partition table offset.** The C6 Arduino libs are built with `CONFIG_PARTITION_TABLE_OFFSET=0x8000`; Tasmota's bootloader and app both expect the table
  there. Shelly's C6 devices keep it at `0x10000` (profile `pt_offset`). A stock Tasmota build therefore cannot simply use Shelly's table in place. Not
  confirmed: whether the Tasmota app breaks (NVS, filesystem, OTA lookups) if only the bootloader is replaced by one that reads `0x10000`.
- **Bootloader header:** Tasmota `e9 03 02 20 ...` (DIO, flash size 4 MB as in its `boards/esp32c6.json`, 80 MHz, chip ESP32-C6), Shelly's Mini1G4 2.0.1 loader `e9 03 02 30 ...` (DIO, **8 MB**).
  `bootswap.prepare` refuses a header difference; a Tasmota bootloader would need the size byte patched to the device's flash size and the appended SHA-256
  recomputed (the image has `hash_appended`).
- **Why mgos needed stage 2 (reading of `build-zip.sh`).** It ships the boot part with `min_version` `0.0.0`. Per `docs/bootloader-and-slots.md` the installer
  writes the bootloader only if the package's `min_version` is higher than the installed one, so with `0.0.0` it is skipped and Tasmota replaces it itself later.
  A package with a high `boot_min_version` should make the installer write it (as for ESPHome). Not confirmed for Tasmota.

Consequence for the design: route 1 (Shelly's table kept in place) needs a bootloader and app that use `0x10000`, which stock Tasmota binaries do not. What is
left: a Tasmota table at `0x8000` shipped as the package's `pt` part (the manifest has an `addr` field; mgos used `0x8000` and `0xf000`) with offsets that
leave the installer's slot logic working, or a rebuilt Arduino core with another offset (heavy). The first one is tried next.

## Run on a board 2026-11-05: Tasmota v16.0.0 started

ESP32-C6 dev board, 8 MB, DevKit image of the official Mini1G4 2.0.1 (loader 1.0.3, partition table at `0x10000`). A package was built by hand
(a throw-away script, not in the tool yet) from that official package:

- `boot`: Tasmota's `bootloader.bin` (12864 bytes) with the flash size byte `0x20` set to `0x30` (8 MB) and the appended SHA-256 recomputed; manifest `min_version` `1.0.9`.
- `pt`: the official partition table bytes unchanged, manifest `addr` changed from `0x10000` to `0x8000`.
- `otadata`: erased (`0xFF`). `app`: Tasmota `firmware.bin` (2294368 bytes) for `app_0`. `fs`: erased.

What happened:

- `send` first refused (the installer would write to slot 1). After `restore` (official package) the dry run named slot 0, then `send` went through:
  `The installer writes to slot 0`, `The bootloader will be replaced (current 010003ff, minimum 010009ff)`, `Installing the bootloader (12864 bytes)`, progress to 100 %,
  `Done: update installed, the device confirmed it`, the known eFuse lines (`FW signatures: want 07 got 00`).
- **The installer wrote the partition table to the manifest's `addr`.** Read back from flash: the table is at `0x8000` with Shelly's entries (`otadata 0x11000`, `nvs 0x14000`,
  `app_0 0x20000`, `fs_0 0x320000`, `app_1 0x400000`, `fs_1 0x700000`, `scratch`, `zb_storage`, `shelly` unchanged), and the bootloader header at `0x0` reads `e9 03 02 30`.
- **Tasmota 16.0.0 booted from `app_0`** (UART: `Tasmota Version 16.0.0(tasmota32)`, `UFS: FlashFS mounted with 888 kB free`, `WifiManager active`, `Web server active`).
  After a reset it booted again and loaded its settings from the file (`CFG: Loaded from File, Count 4`). So no second stage was needed on this board.
- The old table copy at `0x10000` stays in flash (not erased).

Not done yet: a Tasmota OTA into `app_1` (second install), what Tasmota's own partition lookups do with this table (it has no `safeboot` partition), the eFuse state after the
update (`espefuse summary`), and `restore` back to Shelly after Tasmota (Shelly's loader is gone, so UART is the way back). One board, one profile.

## Run on a board 2026-11-07: Wi-Fi, IP and MQTT defaults from `build --tasmota`

Same ESP32-C6 dev board and base (Mini1G4 2.0.1). The package came from `ota.py build Mini1G4 --tasmota <project>.yaml` with dummy values (a made-up SSID and
passwords, static IP `10.20.30.40`, gateway `10.20.30.1`, an MQTT host that does not exist). The tool compiled Tasmota v16.0.0 with the generated
`user_config_override.h` (102 s with a warm cache) and packed it. `restore`, then `send` (target slot 0), as on 2026-11-05.

- `send` warned before the download: the package holds credentials in plain text (`mqtt.password`, `wifi.password`, `wifi.ssid`).
- Tasmota started with defaults (`CFG: Use defaults`) and at once tried the made-up network (`WIF: Connecting to AP1 <ssid>`, then `Connect failed with AP timeout`).
- Asked over UART, Tasmota answered with the compiled-in values: `IPAddress1` the static address, `IPAddress2` the gateway, `IPAddress3` the netmask,
  `IPAddress4` the DNS (the gateway, as the tool sets it when no DNS is given), `Ssid1`, `MqttHost`, `MqttPort` 1883, `MqttUser`.
- A real network was not tried (the values were made up on purpose); the Tasmota AP as fallback was not looked at in this run.

## Run on a board 2026-11-07: Tasmota's own web OTA into `app_1` works

Same board. The package came from `build --tasmota` with a real 2.4 GHz Wi-Fi in the project file (values from a private `secrets.yaml`); after `restore` and
`send` Tasmota joined the home network at once (DHCP). A second, different Tasmota build (`firmware.bin` of the first build, 2294368 bytes) was then
uploaded through Tasmota's web interface over the LAN.

- **Three things the upload needs when it is done with curl instead of a browser** (all three were found the hard way):
  1. Open the page `/up` first. It sets the upload file type; a POST to `/u2` without it is ignored, and Tasmota still answers "Upload Successful" and restarts
     (`HandleUploadLoop` returns at `UPL_NONE == Web.upload_file_type`). The first three tries on the WifiManager access point failed for this reason, **not**
     because of the access point mode as first guessed.
  2. Send a `Referer: http://<address>/...` header, else the log shows `HTP: Referer '' denied`.
  3. Send no `Expect: 100-continue` (`curl -H "Expect:"`).
- **Result:** `UPL: File type 1`, progress up to 2200 KB, `UPL: Successful 2294368 bytes`, restart; the log then shows the other build date. Read back from flash: `app_1`
  (`0x400000`) equals the uploaded file byte for byte, `app_0` still holds the first build, and `otadata` has a new entry (sequence 2, which selects the second
  app slot) next to the old Shelly-format entry. So Tasmota's OTA alternates between `app_0` and `app_1` in Shelly's table at `0x8000` and its bootloader follows.
- The file system (`UFS: FlashFS mounted`) and the settings (`CFG: Loaded from File`) survive the restart.

## Run on a board 2026-11-07: slot swap, without `restore`

Branch `feature/tasmota-slot-swap`. Idea of wulfftech ([PR #129](https://github.com/oxynatOr/free-shelly-ota/pull/129), `shelly_ota/slotswap.py`): swap the app subtypes in the
package's table, so that the slot the installer writes to is `ota_0`, the one a standard bootloader starts when `otadata` is unreadable. It only works with a
table at a new address, which the Tasmota package has anyway (`0x8000`).

Fresh DevKit image (Mini1G4 2.0.1, running slot 0), **no `restore`**:

- Unswapped package: `send` refuses, the installer would write to slot 1.
- `slotswap.swap_package(package, out, 1)` (only the two subtype bytes change): `app_1` is `ota_0`, `app_0` is `ota_1`. `send --ignore-slot` then went through:
  `Will write to slot 1`, `Boot: cur 010003ff, ... min 010009ff, update? 1`, `Installing new PT1`, `PT is being moved from 0x10000 to 0x8000`, `Installing PT ... -> pt(0x8000)`,
  `Installing BL ... -> boot(0)`.
- Read back from flash: the table at `0x8000` has the swapped subtypes, `app_1` holds the Tasmota app, `app_0` still Shelly's original app.
  Tasmota started (it joined the configured Wi-Fi), so its bootloader followed the swapped table.
- Tasmota's own web update afterwards (same recipe as above) wrote the **other** slot, `app_0`: `app_0` equals the uploaded file, `otadata` has a new entry (sequence 2,
  selects the second OTA slot) and the log shows the uploaded build's date. The alternation works with the swapped table too.

- The same with the tool itself (`send Mini1G4 <package> --slot-swap`, branch with WulffTech's commits cherry-picked): the dry run named the swapped table, the real send
  logged `The installer writes to slot 1`, `The installer moved the partition table`, Tasmota started and joined the Wi-Fi; read back: table at `0x8000` with
  `app_1` as `ota_0`, `app_1` equal to the package's Tasmota app.

What this saves: the `restore` step and the wait for the stock firmware to be up long enough ("Not committed", about 120 s) for a second time. The swap is part of
`send --slot-swap` now (WulffTech's commits are cherry-picked on this branch).

## Run on a board 2026-11-07: the way back, Tasmota to Shelly over the network

Same board, after a `send --slot-swap` Tasmota install (Tasmota running from `app_1`, on the home Wi-Fi). Steps and what the UART showed:

1. Shelly's official app image (`Mini1G4` 2.0.1, 2884672 bytes, from the cached package) posted to Tasmota's web update (`/up` first, `Referer`, no `Expect`): `UPL: Successful 2884672 bytes`,
   `APP: Restarting`. The image fits because the slot is 3 MB.
2. The Shelly app started under Tasmota's bootloader: `Mini1G4 2.0.1`, `ESP-IDF 5.5.2-s6; pt @ 0x10000; boot part: app_0`, a fresh boot state (`Write BS0`, `Write BS1`),
   its access point `Shelly1MiniG4-...`. Nothing was touched for more than 90 s.
3. `ota.py restore Mini1G4`: `Will write to slot 1`, `Boot: cur 00000001, new 010003ff, min 010002ff, update? 1`, `Installing BL 21344@app_1(0x400000) -> boot(0)`, `Installing new PT1`.
4. Boot after it: `Shelly OS loader 1.0.3`, `Partition Table @ 0x10000`, `Uncommitted boot of app 1 (attempts 3)`, `Loaded app from partition at offset 0x400000`; after 90 s
   `Committing update (slot 1)`; after a reset `Booting app 1`. So the device is Shelly again, with Shelly's own loader.

Not tried: other models, a Tasmota install without the slot swap (after `restore`), a second Tasmota install on top, a device with real hardware.

## Run on a board 2026-11-08: three Tasmota OTAs in a row after `send --slot-swap`

Same board (Mini1G4 base 2.0.1), fresh DevKit image, no `restore`. `send --slot-swap` installed the Tasmota package (build A, `2026-11-07`): the installer wrote slot 1 and moved the
table; read back, the table at `0x8000` had `app_1` as `ota_0` and `app_0` as `ota_1`, `app_1` held build A, `otadata` still Shelly's format. Then three web updates, each
checked by the build date over Tasmota's HTTP status (`Status 2`) and by reading the target slot and `otadata` back from flash:

| OTA | Image | Slot written | Slot equals the upload | Build date after | `otadata` sequences (two entries) |
| --- | --- | --- | --- | --- | --- |
| 1 | build B (`2026-11-05`) | `app_0` | yes | B | 2 and Shelly's old entry |
| 2 | build A (`2026-11-07`) | `app_1` | yes | A | 2 and 3 |
| 3 | build B again | `app_0` | yes | B | 4 and 3 |

So the slots alternate (`app_1` to `app_0` to `app_1` to `app_0`) with the swapped table, and `otadata` counts up by one per update, the two entries taking turns. Together with the
way back above, this covers: install with the slot swap, repeated Tasmota updates, and the way back to Shelly. Still not tried: a device with real hardware, other models, other chips.

## Open questions (answered by the dev board)

1. Does the C6 installer write a package `pt`? (Shelly's table is kept today.)
2. Which bootloader does a Tasmota C6 build produce, and do its flash mode, size and frequency match Shelly's (`bootswap` header check)?
3. Does Tasmota start from `app_0` with Shelly's stock table, and does a Tasmota OTA to `app_1` boot?
4. Does the file system (`fs_0`) matter, or can the package leave it out?

## Run on a board 2026-11-28: after the port onto 0.8.0, base 2.2.0

Same ESP32-C6 board (8 MB), fresh DevKit image of the official `Mini1G4` 2.2.0 package, package built with `build --tasmota` on the ported branch.

- `send --slot-swap --dry-run`, then `send --slot-swap`: the installer wrote to slot 1, logged `The bootloader will be replaced (current 010003ff, minimum 010009ff)`,
  moved the partition table (`PT is being moved`) and confirmed the update.
- Tasmota 16.0.0 started and joined the Wi-Fi of the project file; boot count and uptime showed no restart during the first 2 minutes.
- Tasmota's web update with the same firmware wrote `app_0` (equal to the file afterwards) and started from it (`otadata` sequence 2).
- The second `otadata` sector (`0x12000`) held data that is not a valid ESP-IDF entry (CRC does not match), although the package ships that area erased. What wrote
  it was not examined; the bootloader started the right slot before and after the web update. Not compared with the 2.0.1 runs.
- eFuse values were the same before and after (flash encryption and secure boot off; one `BLOCK3` bit was already set before this run).
- Not run: `restore`, a send without `--slot-swap`.
- `send --slot-swap` needs the official package in the cache, and its warnings speak of ESPHome's bootloader also for a Tasmota package.

### The way back with the 2.2.0 app failed (same day)

Shelly's 2.2.0 `Mini1G4` app (the `app` part of the official package) uploaded through Tasmota's web update (answer 200). Tasmota restarted; its bootloader started the
Shelly app (`pt @ 0x10000; boot part: app_1`). The app logged `no valid boot state!`, `failed to read boot state: -6`, `Failed to apply update`, `core init failed`,
`ShOS init failed: -32`, `Restarting`, and did so 184 times within about 150 s. No `Commit` line. Both `otadata` sectors then held valid ESP-IDF entries (sequence 2
and 3), written by Tasmota's two web updates. Nothing on the network answers in this state.

Open: why the 2.0.1 app wrote a fresh boot state in the 2026-11-07 run and 2.2.0 does not; whether the number of Tasmota web updates before (one here) matters;
whether the 2.0.1 app would start from this state. The ESPHome way back with a 2.2.0 layout worked on ESP32-C3 boards, so this may be particular to Tasmota, to the
ESP32-C6 or to the `otadata` content: not known.

### Two more runs the same day: the slot decides, not the app version

Each from a fresh DevKit image (base 2.2.0) and a `send --slot-swap` install.

| Before the upload of Shelly's app | App | Landed in | Result |
| --- | --- | --- | --- |
| one Tasmota web update | 2.2.0 | `app_1` | boot loop, `no valid boot state!`, 184 restarts |
| one Tasmota web update | 2.0.1 | `app_1` | boot loop, same lines, 186 restarts |
| nothing | 2.0.1 | `app_0` | `Write BS0`/`Write BS1`, `Committing update (slot 1)` |

- In the working case a **reset after the commit started Tasmota again** (Shelly's boot state is not an entry Tasmota's bootloader accepts, so it takes the first slot).
  The reset came from a script opening the serial port. Tasmota ran unharmed.
- Repeated in one UART session without a reset: upload of the 2.0.1 app, join the Shelly access point, `restore` (installer: `Will write to slot 1`,
  `Boot: cur 00000001, new 010003ff, min 010002ff, update? 1`, `Installing new PT1`, `Installing BL 21232`). After a reset: `Shelly OS loader 1.0.3`, `Booting app 1`,
  `Mini1G4 2.2.0`.
- Reading: Shelly's app writes a new boot state when it starts from `app_0`, not from `app_1`. This is an inference from three runs, not from the code.
- Not tried: an even number of web updates; an install without the slot swap.
- Fourth run, same day: fresh image, `send --slot-swap`, no web update, the **2.2.0** app: `boot part: app_0`, `Committing update (slot 1)`, then `restore` in the same
  UART session. After a reset `Shelly OS loader 1.0.3`, `Booting app 1`, `Mini1G4 2.2.0`; no `no valid boot state` line in the whole log. The app version does not decide.

### Correction (same day): not the slot, the boot state in `otadata`

Fifth run: fresh image, `send --slot-swap` (slot 1), then **two** Tasmota web updates, then the 2.2.0 app. Tasmota's Information page marks the running partition
(`Partition app_1*`): `app_1` after the install, `app_0` after one update, `app_1` after two. The Shelly app then landed in `app_0` (`boot part: app_0`) and **still looped**
(`no valid boot state!`, 320 restarts, no commit). Afterwards both `otadata` sectors held ESP-IDF entries (sequence 3 at `0x12000`, 4 at `0x11000`).

So the reading above ("a new boot state only from `app_0`") is **wrong**. What fits all five runs: after the install one `otadata` sector (`0x12000`) holds Shelly's own boot
state, left by the installer (the "data that is not an ESP-IDF entry" noted for the first run). Tasmota's first app write puts its entry in `0x11000`; a second write goes to
`0x12000` and destroys Shelly's state. The upload of Shelly's app is itself such a write. So it works only if it is the first one after the install. This is read from the
sector contents and the outcomes, not from Shelly's or Tasmota's code. Not tried: an install into slot 0; putting a Shelly boot state back over UART.

## Run on a board 2026-11-28: ESP32-C3

An ESP32-C3 (8 MB, flash encryption and secure boot off) taken from a bulb, used as a dev board: DevKit image of `RGBCCTBulbG3` 2.2.1, then
`build --tasmota` (`tasmota32c3`, Tasmota 16.0.0, firmware 2217360 bytes).

- First build refused: Tasmota's bootloader allows chip revision 0, Shelly's asks for v0.3. The build now sets Tasmota's loader to Shelly's minimum (and still refuses a
  higher one).
- A bare board with a bulb firmware opens no access point; it was switched on over BLE (`WiFi.SetConfig` with `is_open: false` and a password; the firmware refused to
  enable it without one).
- `send --slot-swap`: slot 1, loader replaced (`current 010003ff, minimum 010009ff`), table moved. Tasmota started and joined the Wi-Fi.
- Way back as the first upload: `boot part: app_0`, `Write BS0/BS1`, `Committing update (slot 1)`, no `no valid boot state`; then BLE to enable the access point, `restore`,
  `Installing BL 20272`; after a reset `Shelly OS loader 1.0.3`, `Booting app 1`, 2.2.1.
- Second install from a fresh image: no restart in 90 s; Tasmota's web update twice, running partition `app_1` -> `app_0` -> `app_1` (Information page, marked `*`).
- Not tried: the way back after an update (expected to loop as on the C6), LEDs, buttons.

## Run on a board 2026-11-29: table at `0xf000` (`S1G3`)

Same ESP32-C3 board, fresh DevKit image of `S1G3` 2.2.0 (partition table at `0xf000`), package from `build --tasmota`.

- `send --slot-swap`: `Will write to slot 1`, `Installing new PT1`, `PT is being moved from 0xf000 to 0x8000`, `Installing PT 4096@fs_1(0x700000) -> pt(0x8000)`.
  Tasmota 16.0.0 started and joined the Wi-Fi.
- Way back as the first upload: `pt @ 0xf000; boot part: app_0` (Shelly's table was still there), boot state written, committed, no `no valid boot state`. `restore` over the
  board's access point; after a reset `Shelly OS loader 1.0.3`, `Booting app 1`, `pt @ 0xf000; boot part: app_1`.
- Second install from a fresh image: no restart in 90 s, two web updates, running partition `app_1` -> `app_0` -> `app_1`.

## Run on a board 2026-11-29: Tasmota's release images instead of an own build

Files from the GitHub release `arendst/Tasmota` v16.0.0, SHA-256 equal to the listed digests: `tasmota32c3.bin`, `tasmota32c3.factory.bin`, `tasmota32c6.bin`,
`tasmota32c6.factory.bin`. Package made with `shelly_ota.tasmota.build` from a script (the tool has no option for it): app = the `.bin`, bootloader = the first image of the
`factory.bin` (11408 bytes on the C3, 12864 on the C6, the same sizes as from an own build). The usual patches applied (flash size, on the C3 also the minimum chip revision).

- ESP32-C3 (`S1G3` 2.2.0, table at `0xf000`) and ESP32-C6 (`Mini1G4` 2.2.0): `send --slot-swap` wrote slot 1, replaced the loader and moved the table.
- Both started (`Tasmota Version 16.0.0(release-tasmota32)`), reported `WifiManager active for 3 minutes`, opened their own access point, and served the web page and
  `Status` commands at `192.168.4.1`.
- Not run: Tasmota's web update, the way back, a restart cycle beyond a few resets.
- The release app is built for Tasmota's safeboot layout, but ran from Shelly's two-slot table like the own build.

## Run on a board 2026-11-29: Wi-Fi fallback and which file system Tasmota uses

ESP32-C6 dev board, the parts of a `Mini1G4` package written with esptool at the installer's addresses (slot 0), not installed with `send`.
Made-up Wi-Fi values.

- Only `otadata`, `nvs`, `app_0` and `fs_0` written over an older Tasmota: `BootCount 15`, no SSID, the new defaults did not apply.
  `fs_0` stayed empty; `fs_1` (`0x700000`) held LittleFS with `/.settings`. Source: `UfsInitOnce` tries the label `spiffs`, then `fs_1`.
- `nvs` and `fs_1` erased: `BootCount 2` after the run below, SSID from the package, `WifiConfig 2`; access point at 40 s, restart at 222 s,
  next try.
- Shelly's `fs.img` (official 2.2.0) in `fs_1`, `nvs` erased: `BootCount 1`, defaults applied; `index.html`, `ca.pem` and
  `shelly_cloud.pem` no longer in the partition's directory, `.settings` there, `UfsFree 884` of 896: formatted. 219 of 224 blocks
  were byte-identical to the image, so old data blocks remain in the flash.
- C3 board, release image, by console commands: `WifiConfig 4` with an unknown SSID, no access point in 100 s; `WifiConfig 2`, access point.

## Run on a board 2026-11-29: install, way back, install again with `send`

ESP32-C6 dev board, `Mini1G4` 2.2.0, started from an erased flash plus the `devkit` image. Everything over the board's own access points, two
packages with different made-up Wi-Fi names (A, B).

1. `send` A with `--slot-swap` (slot 1): `CFG: Use defaults`, network A tried, access point after 40 s.
2. Shelly's app over Tasmota's web update (running `app_1`), 150 s, then `restore`: `Shelly OS loader 1.0.3`, `Booting app 1`, also after a
   reset. `fs_0` and `fs_1` held Shelly's files only, no `.settings`, no trace of A.
3. `send` B (the installer wrote slot 0, nothing to swap): installed and started, but `CFG: Loaded from NVS, Count 5` and network **A**. The NVS
   partition held A's name and password, nothing of B.
4. Way back from slot 0: upload accepted, Shelly's app started in `app_1`, logged `Device identifiers set, REBOOT IS REQUIRED`, restarted before
   any commit; Tasmota ran again (`Loaded from File`). Not repeated. The board was erased and flashed with the release image.

## Run on a board 2026-11-29: release images, and what is left of Shelly's data

ESP32-C6 dev board, each run from an erased flash plus the `devkit` image, installed with `send`, over the board's access points.

- Release package, then Shelly's app over Tasmota's web update as first write: committed, `restore` ok, `Booting app 1` after a reset.
- Release package, then `tasmota32c6.bin` twice over the web update: `app_1` -> `app_0` -> `app_1`, `CFG: Loaded from File` each time,
  still `app_1` after a reset.
- Shelly configured with markers (device name, MQTT server and user, script name and code, one KVS value; no passwords), then the
  release package. Marker hits in the raw partitions; `nvs` had none before and after, Tasmota's file manager listed only
  `.drvset000` and `.settings`:
  - Shelly in slot 0 (data in `fs_0`, installer wrote slot 1): `fs_0` held every marker after the install.
  - Shelly in slot 1 (after a `restore`; data in `fs_1`, installer wrote slot 0): `fs_1` still held device name, MQTT server and user;
    the script and the stored value were gone.

## Run on a board 2026-11-29: update over the OTA URL

ESP32-C6 dev board, `Mini1G4` package compiled with the home Wi-Fi, installed with `send --slot-swap`, then `Upgrade 1` over the serial
console: with `OtaUrl` at a file on the PC (the board fetched it), then at `http://ota.tasmota.com/tasmota32/release/tasmota32c6.bin`, then
once more. Each logged `Successful. Restarting` and came back with `CFG: Loaded from File` and its Wi-Fi; no boot loop, also after a
reset. `app_0` was read as running after the third update; the partition was not read after the others. Afterwards the flash was erased.

## Web assistant on the C3 board 2026-12-15

`python ota.py web`, ESP32-C3 board from `erase-flash` plus the `devkit` image (`S1G3` 2.2.0), PC on the board's own network. The page read the model by itself, built the package with
"Tasmota (experimental)", release image (nothing downloaded, cached), check all rows fine with `--slot-swap` added by the server ("the installer will write to slot 1"), flash: download to 100 %,
"update installed, the device confirmed it", then Tasmota 16.0.0 on UART with `WifiManager active for 3 minutes` and the web server on 192.168.4.1. Not tried: way back, slot 0.

## Web assistant on the C6 board with a project file 2026-12-15

`python ota.py web`, ESP32-C6 board from `erase-flash` plus the `devkit` image (`Mini1G4` 2.2.0), PC on the board's own network. Project file with `environment: tasmota32c6` and one
`backlog: "Hostname ..."` line, no `wifi:` (so no password in the package). Page: model found by itself, "Tasmota (experimental)", release image unticked, path typed into the project field,
"Compile Tasmota and build package" (Docker, about 4 minutes with the cache volume; the log line showed up in the page), check all rows fine, flash to 100 %, "update installed, the device confirmed it".
UART afterwards: Tasmota 16.0.0 built the same day from this project, `WifiManager active for 3 minutes`, web server on `<hostname from backlog>` at 192.168.4.1. Not tried: way back, slot 0.

## Runs on the C3 board 2026-11-29, and why the way back fails

ESP32-C3 board, `S1G3` 2.2.0, each run from an erased flash plus the `devkit` image, over the board's access points.

- Release package: way back plus `restore` ok; in a separate install two web updates (`app_1` -> `app_0` -> `app_1`).
- Package with the home Wi-Fi: `Upgrade 1` from a file on the PC and from the release URL, slot changed each time.
- Shelly with markers: same result as on the C6 (slot 0: all readable in `fs_0`; slot 1: device name and MQTT in `fs_1`).
- Install into slot 0, then way back: Shelly in `app_1` logged `Old FS @ 0x700000`, `used: 12288` (Tasmota's file system),
  `Device identifiers set, REBOOT IS REQUIRED`. In the working runs `Old FS @ 0x320000` held about 500 kB.
- Tried: renaming `fs_0` to `spiffs` in the package's table so that Tasmota would take it. Shelly's installer logged
  `Slot switch is required`, `Skipping app` (and the download broke off). Dropped.
- `restore` (Shelly then in slot 0), `send --slot-swap`, way back: ok.
- After two web updates without a put-back record: `no valid boot state!` loop.
- Record of `0x12000` saved to a file with Berry after the install, two web updates, put back (`0x11000` erased), upload:
  `Committing update`, `restore` ok, Shelly's loader boots `app 1`. Also in a run before it up to the commit.
- One `restore` whose download broke off (`DATA_LOSS`) after `Installing BL`: the board looped on `Booting app 1`.
- Several `send`s to this board's access point broke off at about 20 % (weak link); repeating them worked.

## Way back on the C6 board after the web assistant install 2026-12-15

Board `Mini1G4` (2.2.0), installed with the web assistant (project file, slot 1), no Tasmota update in between. Tasmota's access point is named after the host name (`c6-web-test` here, not
`tasmota-XXXXXX-NNNN`) because the project's `backlog:` changed it. Steps as in `docs/tasmota.md`: reset (the access point is open for 3 minutes), Shelly's `Mini1G4.bin` 2.2.0 through
`/up` and `/u2` with `curl` (first write), no reset. UART: Shelly started under Tasmota's table (`pt @ 0x10000`, `boot part: app_0`), `Commit after 90 seconds`, `Committing update (slot 1)`.
Then `python ota.py restore Mini1G4`: installer wrote slot 1, replaced the bootloader (current `00000001`), 100 %, committed; after a reset `Shelly OS loader 1.0.3`, `Booting app 1`, Shelly's access point up.
The web page found the board and its check passed against a Tasmota package (new warning text shown), but its restore button only comes with a slot-0, slot or layout message, so the restore itself was run from the command line. Afterwards the check step got a note for this case with its own restore button (same job, same arguments); then run on the board: release image installed through the page (the page first refused slot 0 and its fix-box button put Shelly in the other slot, check passed), Tasmota's settings from the project install (host name) survived, so its access point was named `c6-web-test`; Shelly's app through `/up` and `/u2`, 140 s wait (`Committing update (slot 1)`), then the new button and the question dialog (`yes`): update installed, after a reset `Shelly OS loader 1.0.3`, `Booting app 1`.
