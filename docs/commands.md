# Commands

[← README](../README.md) · [Documentation](README.md) · [Device pages](devices/README.md) · [Troubleshooting](troubleshooting.md)

[📥 fetch](#fetch) · [🔨 build](#build) · [🧓 gen1](#gen1) · [📤 send](#send) · [↩️ restore](#restore) · [📶 ble](#ble) · [➕ add-device](#add-device) · [📋 partition-csv](#partition-csv) · [📝 config](#config) · [🩺 doctor](#doctor) · [🔍 inspect](#inspect) · [🧪 devkit](#devkit) · [🔐 ca](#ca) · [📃 list](#list) · [🧹 clean](#clean) · [📜 log](#log) · [🖥️ web](#web) · [🎨 Colors](#colors)

The usual workflow is three steps:

```
python ota.py fetch PlugMG3                             # 1. get the official package
python ota.py build PlugMG3 app.bin                     # 2. put your app into it
python ota.py send  PlugMG3 out/<file>.zip              # 3. send it to the device
```

| Group | Command | What it does |
| --- | --- | --- |
| Prepare | [`fetch`](#fetch) | Download the official package and keep it in `fw/` |
| Prepare | [`add-device`](#add-device) | Create a device profile from an official ZIP (`--parent` for a variant) |
| Prepare | [`partition-csv`](#partition-csv) | Write the stock partition table as ESPHome `partitions:` CSV (`-o FILE`) |
| Prepare | [`config`](#config) | Write an ESPHome config skeleton from the known pins (`-o FILE`) |
| Build | [`build`](#build) | Replace the app part, check the image, write the ZIP to `out/` |
| Gen1 (experimental) | [`gen1`](#gen1) | Shelly Gen1 (ESP8266): install ESPHome, update it, go back to the stock firmware |
| Deploy | [`send`](#send) | Check the device, serve the ZIP, trigger the update |
| Deploy | [`restore`](#restore) | Send the cached official firmware back |
| Deploy | [`ble`](#ble) | Bluetooth: scan, call an RPC method, give a device without Wi-Fi its Wi-Fi |
| Deploy | [`log`](#log) | Show the device's live debug log |
| Deploy | [`web`](#web) | Flash assistant in the browser |
| Tools | [`doctor`](#doctor) | Check what this PC has: Python, packages, compiler, cached firmware |
| Tools | [`inspect`](#inspect) | Show and verify a ZIP |
| Tools | [`devkit`](#devkit) | Write a flash image of a package for a dev board and print the `esptool` commands |
| Tools | [`ca`](#ca) | Take Shelly's root CA out of a package and write it as a PEM file (`fetch` does that by itself) |
| Tools | `list` | Show devices and cached firmware |
| Tools | `profiles` | List the profiles with their revision, check `devices/profiles.lock` (`--update-lock` writes it) |
| Tools | [`clean`](#clean) | Delete old ZIPs in `out/` (needs `--yes`) |
| Tools | [`colors`](#colors) | Show every message color once and say whether colors are on |

> [!TIP]
> `python ota.py -h` lists the commands in the groups of this table, a typical run and what to know before you flash;
> `python ota.py <command> -h` shows the options of one command, grouped by topic; `python ota.py --version` the tool version
> ([Versions](versions.md)).

## Colors

In a terminal the messages are colored: yellow for warnings, orange for critical ones (bootloader replaced, data wiped,
wrong update target), red for errors, green for success. The words `WARNING:`, `NOTE:`, `Error:` and `OK:` stay in the text,
so logs and pipes read the same. No colors when the output is not a terminal or `NO_COLOR` is set.
`python ota.py --color never <command>` (or `always`) overrides that; the option goes before the command.
`python ota.py colors` tells you whether colors are on and, if not, why.

## fetch

Downloads the official package to `fw/shelly/<Device>/<version>/` (with a `meta.json`) and verifies the hash in the download
URL.

> [!NOTE]
> Shelly's servers use a private CA that no PC knows, and this tool does not ship it. `fetch` takes it out of an official package and
> accepts it only if it has the fingerprint fixed in the tool ([`ca`](#ca)). If no package is cached yet, the first one is downloaded
> unchecked for that; then the update API is asked again with TLS checked, and the package is only stored if that reply confirms its
> hash. The CA is kept in `fw/shelly-ca.pem` on your PC, so every later download is checked from the start.

| Option | Required | Default | Description |
| --- | --- | --- | --- |
| `DEVICE` | yes | | Profile name, e.g. `PlugMG3` |
| `--refresh` | no | off | Check for a newer version even if one is cached |
| `--version VER` | no | newest stable cached | Use this cached version (a pre-release such as `2.2.0-beta1` only with this option) |
| `--channel stable\|beta` | no | `stable` | Release channel of the update API |
| `--from-version VER` | no | none | Ask the update API as a device running VER would. The server answers per installed version, which the device sends in the `Shelly-Info` header; a request without it, or from a device that already runs the newest package, may list no stable release (the H&T Gen3 looked removed that way). `fetch HTG3 --from-version 1.4.4` gets the stable 2.0.1 |
| `--insecure` | no | off | Skip the TLS check: nothing then proves that the package comes from Shelly (the URL hash only guards against transfer errors). Only for the case that Shelly changes its CA before this tool knows it |
| `--cafile PEM` | no | Shelly's root CA, see above | Check TLS against the CA certificates in this file only, not the system store; the file may hold several. Meant for Shelly's CA: Python 3.13 and newer refuse it in their strict check (`VERIFY_X509_STRICT`), because it has no `CA:TRUE`, so that one check is off for this download. Host name, chain and dates are still checked. The tool ships no CA file. Not together with `--insecure` |

## build

Replaces the app part and writes `out/<Device>-<app>-<date>.zip` plus `.sha256` and `.report.json`. The app is checked for
magic byte, chip id, segment count, fit into the app slot and its own checksum (a cut off or altered file is refused). It never downloads on its own and never overwrites an input
file.

| Option | Required | Default | Description |
| --- | --- | --- | --- |
| `DEVICE` | yes | | Profile name |
| `APP.bin` | yes, unless `--esphome-factory` or `--compile` | | ESPHome app binary (the `.ota.bin`, not the merged image) |
| `--compile YAML` | no | none | Compile this ESPHome config first and use its `firmware.ota.bin` as `APP.bin` and its `firmware.factory.bin` as `--esphome-factory`; the YAML is also checked (`--esphome-yaml`). Give it instead of `APP.bin`. See [Compile](#compile) |
| `--tasmota-release [TAG]` | no | `v16.0.0` | Experimental: pack Tasmota's own release images instead of compiling (no Wi-Fi is set; with `--download` they are fetched from GitHub and checked against the listed SHA-256). ESP32-C3 and ESP32-C6 only; instead of `APP.bin`. See [Tasmota](tasmota.md#without-compiling-tasmotas-release-images) |
| `--allow-unsuitable` | no | off | With `--tasmota` or `--tasmota-release`: build also for a device Tasmota is not expected to work on ([which](tasmota.md#which-devices)). For tests |
| `--tasmota YAML` | no | none | Experimental: compile Tasmota in Docker with the Wi-Fi, IP and MQTT defaults of this project file and pack it into the official package; instead of `APP.bin`. ESP32-C3 and ESP32-C6 profiles only. Do not count on a way back over the network: it works only as long as Tasmota was never updated and otherwise ends in a boot loop. See [Tasmota](tasmota.md) |
| `--runner auto\|esphome\|docker` | no | `auto` | Only with `--compile`: how ESPHome is run. `auto` takes the `esphome` command from the PATH, else Docker |
| `--image NAME:TAG` | no | a fixed ESPHome version | Only with `--compile` and Docker: the ESPHome image |
| `--esphome-yaml YAML` | no | none | Also check the partition offset and `partitions:` CSV of this config, and run the [credential check](credential-check.md) |
| `--esphome-factory FACTORY.bin` | no | none | Also ship ESPHome's bootloader and a clean `otadata` taken from this factory image (same build as `APP.bin`). Without `APP.bin` the app is taken from it too. See [One file](#one-file-the-factory-image) and [Bootloader and slots](bootloader-and-slots.md) |
| `--layout SINCE` | no | your table | Only for a profile with [several flash layouts](../devices/README.md#several-flash-layouts): build for `base` or the layout whose `since:` in the profile is `SINCE`. Without it the CSV of the ESPHome config or `factory.bin` decides; with neither, the newest cached official package does. Gen3 and Pro devices whose layout Shelly 2.2.x changed have two |
| `--pt-addr ADDR` | no | none | **Experimental, seen working on dev boards, and on a real device with a plain send.** Only with `--esphome-factory`, from an ESPHome build that leaves `CONFIG_PARTITION_TABLE_OFFSET` unset: ship Shelly's partition table at `ADDR` (only `0x8000`) instead of where Shelly's is, which stays untouched. Needed for `send --slot-swap`; at Shelly's own address the installer keeps the table in a journal ESPHome's bootloader does not read. Going back to Shelly's firmware afterwards worked on two dev boards (ESPHome OTA of Shelly's app image, then `restore`, [how](slot-swap.md#the-way-back-over-the-network-seen-on-two-boards)) ([details](slot-swap.md)) |
| `--boot-min-version VER` | no | profile value, else one patch above Shelly's | Only with `--esphome-factory`: the bootloader `min_version` in the manifest. The installer writes only a newer bootloader. `keep` leaves it, which probably makes the installer skip the bootloader |
| `--secrets FILE` | no | `secrets.yaml` next to `--esphome-yaml` | Values to look for in the image |
| `--fail-on-secrets` | no | off | Stop (no output) if the image contains credentials. Use it for packages meant to be shared |
| `--tag LABEL` | no | none | Own label for file name and report; the manifest stays untouched |
| `--drop LIST` | no | nothing | Leave out parts: `boot,pt,otadata,nvs,fs` (dropping `nvs`/`otadata` is untested on devices) |
| `-o`, `--output ZIP` | no | `out/<auto name>` | Output file. A name given here is replaced if it exists |
| `--force` | no | off | Replace the automatically named output if it already exists. Without it, `build` stops: the name carries only the app file name, the date and the tag, so two builds on one day (ESPHome always calls the app `firmware.ota.bin`) get the same one, and the first package may already be on a device. Use `--tag` or `-o` for a second package |
| `--dry-run` | no | off | Check everything, write nothing. It builds in a scratch directory, so an existing package and its `.sha256` and `.report.json` stay as they are. If the real build would stop because the output exists, it says so |

<details>
<summary>More options</summary>

| Option | Description |
| --- | --- |
| `--drop-fs` | Same as `--drop fs` |
| `--official ZIP` | Use this official ZIP instead of the cache |
| `--version VER` | Use this cached version (default: the newest stable one; a pre-release only with this option) |
| `--download` | Download the official ZIP if none is cached (off by default) |
| `--insecure` | With `--download`: skip the TLS check |
| `--cafile PEM` | With `--download`: check TLS against the CA certificates in this file only (see [`fetch`](#fetch)) |
| `--channel stable\|beta` | `beta`: build from the newest cached beta (never the default); with `--download` the release channel of the update API |
| `--from-version VER` | With `--download`: ask the update API as a device running VER would (see [`fetch`](#fetch)) |

</details>

`--esphome-yaml` also warns if `allow_partition_access` is missing in the `ota:` block, with and without `--esphome-factory`:
ESPHome needs it to update the bootloader later (without `--esphome-factory` also to avoid falling back to the previous image).

### One file: the factory image

If you build elsewhere (for example in the ESPHome add-on), the `factory.bin` is enough:

```
python ota.py build PlugMG3 --esphome-factory firmware.factory.bin
```

The app sits in the factory image where the device has its app slot, and `build` takes it from there. Your build therefore
needs Shelly's partition table, as it does with both files. The `ota.bin` alone is not enough for this: it has no bootloader.

### Compile

`--compile YAML` runs ESPHome for you, so there is one command from config to package:

```
python ota.py build PlugMG3 --compile my-plug.yaml
```

The config is checked first (before the compile, which takes minutes), then compiled, and the build goes on with the two binaries and the credential check as usual. The binaries are read from `.esphome/build/<name>/build/` next to the YAML.

- **`packages:` and `!include`.** If the YAML itself has no `esp32:` block (it comes from `packages:` or an `!include`, local or `github://`), `build` asks ESPHome for the full config (`esphome config`, a few seconds; `github://` packages need the network the first time, and `git` when you use the `esphome` command; the Docker image has it) and runs the config check on that: the partition table, the offset and `allow_partition_access` are found wherever they come from. The resolved text stays in memory, it can hold secrets. A config that does not have Shelly's layout is refused here, before the compile. With `--esphome-yaml` alone (no `--compile`) the file is read as it is and `packages:` are not followed.
- **What Docker sees.** The folder of the YAML, or, if the YAML is inside a git repository, the whole repository (so `!include ../shared/x.yaml` in the same repository is found). The binaries still land next to the YAML. A YAML outside a repository sees only its own folder.
- **Runner.** `auto` uses the `esphome` command if there is one, else Docker. `--runner` forces one of them. If neither is there, `build` says what to install: Docker Desktop or `pip install esphome` on Windows, `pipx install esphome` on Linux.
- **Docker has to be running.** `build` asks the Docker daemon first and stops with "Docker is installed but not running" (start Docker Desktop on Windows, `sudo systemctl start docker` on Linux). It never starts Docker itself.
- **The cache volume.** The toolchain (ESP-IDF, compilers, ccache; 3 GB and more) and the build files live in the Docker volume `free-shelly-esphome-cache`, shared by every YAML. **The first compile downloads the toolchain and builds everything (about a minute and a half on a fast connection, longer on a slow one), later ones reuse it and take seconds.** Keep the volume: without it every compile starts from nothing. A new ESPHome version (`--image`) adds its own toolchain to the volume once. The volume is not next to the YAML on purpose: a Windows folder mounted into the container is very slow for this many small files.
- **What lands next to the YAML.** Only `firmware.ota.bin` and `firmware.factory.bin`, copied to `.esphome/build/<name>/build/`. They hold the Wi-Fi credentials of the config, so that folder is as private as the YAML and `secrets.yaml`.
- **Linux.** The container runs as your own user, so the copied files are yours. A new volume belongs to root; `build` hands it to you once before the first compile, with a short root container.
- **Housekeeping.** `docker volume inspect free-shelly-esphome-cache` shows it, `docker system df -v` its size, `docker volume rm free-shelly-esphome-cache` removes it (the next compile downloads everything again).
- **The `esphome` command** keeps its own cache (`~/.cache/esphome`) and writes the build files next to the YAML. Under WSL keep the YAML in the Linux home (`~/...`), not on `/mnt/c` or `/mnt/i`, which is slow.
- **Image.** The Docker image has a fixed ESPHome version, not `latest`, so the same YAML gives the same build next month. `--image NAME:TAG` takes another one. The `esphome` command is whatever version you installed; for two comparable packages use the same version for both.
- **Not with `APP.bin`.** Either give the binary or `--compile`; `--runner` and `--image` need `--compile`.

### Tasmota

`--tasmota YAML` is the Tasmota counterpart of `--compile`: the project file (`environment:`, `wifi:`, `static_ip:`, `mqtt:`, `backlog:`) becomes a `user_config_override.h`, Tasmota is built in Docker (own image, volume `free-shelly-tasmota-cache`) and packed with its own bootloader and Shelly's partition table moved to `0x8000`. `--runner`, `--image`, `--esphome-factory`, `--esphome-yaml`, `--drop` and `APP.bin` do not go with it. `--secrets`, `--boot-min-version`, `--fail-on-secrets`, `--tag`, `-o`, `--force` and `--dry-run` do (a dry run checks the project and compiles nothing). Experimental, one dev board so far: [Tasmota](tasmota.md).

## gen1

For a Shelly Gen1 (ESP8266). **Experimental:** have a UART adapter and a flash backup, and read
[experimental/gen1/INSTALL.md](../experimental/gen1/INSTALL.md), the whole way step by step, first. Gen1 has no profile: a model is its ID, the `type` of
`http://<device>/shelly` (`SHPLG-S`, `SHSW-1`, ...).

```
python ota.py gen1 build SHPLG-S --compile experimental/gen1/example-plugs.yaml
```

| Command | What it does |
| --- | --- |
| `gen1 fetch MODEL` | Download the official 1.14.0 package to `fw/gen1/`. Shelly serves it over plain HTTP, so it is only kept if its SHA-256 is the one the tool knows for this model |
| `gen1 build MODEL --compile YAML` | Check the config, compile it, convert the app for rBoot, put it into the official package and write `out/<MODEL>-gen1-<name>-<date>.zip` |
| `gen1 send MODEL ZIP` | Send it to a Shelly that runs the stock firmware and say what starts |
| `gen1 push MODEL --compile YAML` | Update a device that already runs ESPHome with `gen1_ota` |
| `gen1 restore` | Leave ESPHome and start the stock firmware again |

`build` stops if the config has no `gen1_ota:`, no `wifi:` with `ap:`, or the partition table of another model: such a
device could not be updated or reached again. A compiled `firmware.bin` goes in with
`gen1 build MODEL firmware.bin --esphome-yaml YAML`.

| Option | Meaning |
| --- | --- |
| `--runner`, `--image` | How to run ESPHome, as for [`build`](#compile) |
| `--official ZIP` | Use this file instead of the cached one; its SHA-256 has to match |
| `--write-boot` | Also write Shelly's rBoot to 0x0, for a device that ran other firmware. A power loss at that moment needs UART |
| `-o ZIP`, `--force` | Output name; replace an existing one |
| `--secrets FILE` | `secrets.yaml` to compare the image with |

Real devices have run this route for `SHSW-1`, `SHSW-PM`, `SHSW-25` and `SHPLG-S`; for every other model `build` warns.

The Shelly H&T (`SHHT-1`) needs the component [esphome-shelly_ht_gen1](https://github.com/oxynatOr/esphome-shelly_ht_gen1), and its config gets
a few more checks ([its page](devices/SHHT-1.md#with-otapy-gen1-not-tried-on-a-real-unit)). It sleeps most of the time: `send`, `push` and `restore` ask first, then
wait up to 300 s for a press of its button. For `restore` that needs `--esphome-yaml` or `--sleeps`, because it is not told the model.

### Send

```
python ota.py gen1 send SHPLG-S out/SHPLG-S-gen1-<name>-<date>.zip --ip <device IP>
```

The default address is `192.168.33.1`, the Shelly's own network. `send` asks `/shelly` first and stops if the device is
another model or the package was built for another one. It then serves the ZIP, calls Shelly's updater and watches what
starts (`--wait`, 180 s):

| Result | Meaning |
| --- | --- |
| `Done: ESPHome is running at ...` | `gen1_ota` answered on port 8267 and still did 15 s later (H&T: 3 s) |
| `The stock firmware answers again` | ESPHome did not start and rBoot fell back, or the update was not written |
| `Not confirmed` | Neither answered this PC |

ESPHome does not take over the Shelly's Wi-Fi settings, so it can show up somewhere else. `send` looks at the device's
address, at `192.168.4.1` (ESPHome's own network) and at `<name>.local`; `--esphome-host` names another one. If you sent
from the Shelly's own network, that network is gone afterwards: your PC has to get back to your network, or join the one
of `wifi: ap:`, within the wait.

| Option | Meaning |
| --- | --- |
| `--user`, `--password` | For a device with a login |
| `--dry-run` | Check device and package, send nothing |
| `--yes` | Do not ask before flashing |
| `--host`, `--port` | This PC's address and web server port |

The package holds your Wi-Fi password and the update password: do not share it.

### Update and way back

For a device that runs ESPHome with `gen1_ota`:

```
python ota.py gen1 push SHPLG-S --compile plug.yaml --ip <device IP or name>.local
python ota.py gen1 restore --esphome-yaml plug.yaml --ip <device IP or name>.local
```

`push` makes the same config check as `build`, compiles, sends the app to port 8267 and waits for the device to come
back. The device does not report a version, so `Done: ESPHome is running` does not prove that your change is in; check
that yourself. A device cannot tell its model either: give the right `MODEL`.

`restore` makes `gen1_ota` start the stock firmware in the other slot and waits for it, at the same address or on the
Shelly's own network (`192.168.33.1`). ESPHome stays in its slot; `gen1 send` installs again.

The password is taken from `--password-file`, else `G1OT_PASSWORD`, else the config, else asked. It is the one of the
image that runs now, not of a new config. Both commands default to `192.168.4.1` (ESPHome's own network), take `--yes`
and `--wait SEC`, and need the device to have run ESPHome for a few seconds.

## send

Checks the device (`Shelly.GetDeviceInfo`, the model must match), asks before flashing, serves the ZIP on a temporary web
server and calls `Shelly.Update?url=…`. The Shelly downloads the file itself, so this PC must be reachable from it, for
example connected to the Shelly's own access point.

For a package that replaces the bootloader, `send` first reads the update target slot and refuses if it is not slot 0
([why](bootloader-and-slots.md#the-app-must-land-in-slot-0)). The experimental `--slot-swap` sends to slot 1 instead, with the
app subtypes swapped in the package's partition table, which `build --pt-addr 0x8000` has moved to a new address
([how, and what is not tested](slot-swap.md)).

Whether the bootloader is replaced is told by comparing the package with the official one in the cache. If none is cached, `send`
(also with `--dry-run`) stops and names the `fetch` command; `--force` sends anyway, without the bootloader and slot checks.

For a profile with [several flash layouts](../devices/README.md#several-flash-layouts) `send` reads the layout from the package; there is no option for it.
It refuses a package of a later layout on firmware older than the first one with that layout (`from:` in the profile, else `since:`;
`--force` overrides), and only warns when the package has an older layout than the firmware on the device.

It also asks the device to fetch `http://<this PC>:<port>/` itself (RPC `HTTP.GET`), so a Shelly that cannot reach this PC
(firewall, VLAN) is reported at once instead of after the `--timeout`. With `--dry-run` that is an error; a real `send` only
warns and goes on, because the download is what counts. A device without `HTTP.GET` gets a note.

> [!WARNING]
> While `send` runs, its web server listens on all interfaces of this PC and hands the ZIP to anyone on the network who asks
> for its exact file name. The ZIP may contain your Wi-Fi password, so do not run it on an untrusted network.

| Option | Required | Default | Description |
| --- | --- | --- | --- |
| `DEVICE`, `ZIP` | yes | | Profile name and the ZIP to send |
| `--ip IP` | no | `192.168.33.1` | Address of the Shelly |
| `--log-level LEVEL`, `-q`, `-v` | no | `normal` | How much is shown, see [Log levels](#log-levels) |
| `--log-file [PATH]` | no | off | Write the whole run to a file, whatever the level (without a path: `logs/<zip name>.send.log`) |
| `--watch SEC` | no | 30 s if an update is seen | After the download wait up to SEC seconds for the device to confirm the update |
| `--user USER` / `--password PW` | no | `admin` / none | Login, if the device has a password (digest auth) |
| `--yes` | no | off | Do not ask before flashing |
| `--dry-run` | no | off | Check the device (also whether it can reach this PC), send nothing |
| `--ignore-slot` | no | off | Send even if the installer would write to a slot that ESPHome's bootloader does not start |
| `--accept-no-way-back` | no | off | Tasmota packages: send also when the installer writes to slot 0. Without it `send` stops there, because there is no [way back](tasmota.md#going-back-to-shelly-experimental) from slot 0 |

<details>
<summary>More options</summary>

| Option | Default | Description |
| --- | --- | --- |
| `--force` | off | Send even if the device model does not match, or if the package keeps Shelly's bootloader (not built with `--esphome-factory`). Without `--force`, `send` stops in that case: the old image would come back after three starts, and only the first ESPHome OTA could change that ([why](bootloader-and-slots.md#without-esphomes-bootloader-plain-package)). `--force` also overrides the refusal of a package whose flash layout is newer than the device's firmware, and the one when no official package is cached to compare with |
| `--host IP` | auto | This PC's address as seen by the Shelly |
| `--port PORT` | `8000` | Local web server port |
| `--log-port PORT` | `9514` | UDP port for the debug log |
| `--timeout SEC` | `300` | How long to wait for the device to download the ZIP. A device on a weak Wi-Fi signal can need much longer (about 1 % per 5 s at -68 dBm); `send` then asks, see [Wi-Fi signal](#wi-fi-signal) |
| `--max-wait SEC` | `3600` | If the device takes the ZIP slowly but steadily, `send` estimates the end from the speed of the last minute, says so with the time left and extends the wait on its own, up to SEC in total. The speed comes from what the PC has handed out, so it works without the device's log. A download that stands still is not extended |
| `--wait SEC` | `120` | If the device refuses the update because it has only just started (`Not committed`): wait SEC seconds, then ask again before the next try |
| `--slot-swap` | off | **Experimental, seen working on two dev boards only.** If the installer will write to slot 1, the device gets the package with `app_0`/`app_1` subtypes swapped in its partition table (labels and addresses stay Shelly's), so ESPHome's bootloader starts slot 1 without a `restore` first. Needs a package built with `--esphome-factory --pt-addr 0x8000` and a target slot the device names; stops otherwise. The installer writes that table to flash: if it goes wrong, a serial connection and a flash dump are needed to bring the device back. Going back to Shelly's firmware afterwards worked on two dev boards (ESPHome OTA of Shelly's app image, then `restore`, [how](slot-swap.md#the-way-back-over-the-network-seen-on-two-boards)) ([details](slot-swap.md)) |

</details>

A device that has been running for less than two minutes refuses `Shelly.Update` with `Not committed`. `send` reads the uptime
(`Sys.GetStatus`) first, says so and offers to wait. If the device refuses anyway, `send` explains it, offers to wait `--wait`
seconds and asks for a new confirmation before the next pass (at most three passes). With `--yes` it never waits or retries on its own.
See [Troubleshooting](troubleshooting.md#send-stops-with-not-committed).

### A slow download

While the device downloads, `send` works out the time left from what it has handed out (it does not need the device's log) and shows `Download 31 %, about 14 min left` as long as the device's own progress line is not there.
If the end lies beyond the wait (`--timeout`), `send` extends the wait on its own and says so, up to `--max-wait` (default 3600 s). A download that stands still is not extended; after `--timeout` the
question "Wait longer?" stays as it was.

### Wi-Fi signal

`send` reads the device's Wi-Fi signal (`Wifi.GetStatus`, a hint only: a device that does not answer is not an error) and shows it at `-v`. At **-67 dBm or weaker** it says that
the download can be very slow (a Mini 1 Gen3 at -68 dBm needed about 20 minutes) and asks how long to wait:

```
Wait for the download for [1200 s]  Enter = that, a number = other seconds, s = skip, c = cancel:
```

Enter takes the suggested wait (at least 1200 s), a number sets another one, `s` (or `skip`) skips the question and keeps `--timeout`, `c` (or `cancel`) cancels before anything is sent.
The same question comes if the wait runs out while the device is still taking the ZIP ("the device has taken about 28 % ... still downloading"): Enter waits as long again,
a number waits that long, `c` stops. `send` never waits longer on its own: with `--yes` or `--dry-run` it only says so, and a stalled download still ends with an error.
The threshold is a guess from one report.

### Log levels

While the update runs, `send` reads the device's debug log (UDP, switched on over RPC and put back afterwards). That gives the
progress and the device's own confirmation, without `--watch`. `--log-level` (or `-q`, `-v`, `-vv`) chooses how much of the output
is shown:

| Level | Shown |
| --- | --- |
| `quiet` (`-q`) | Errors, questions and the final result. After a failure the last lines of the device log are printed anyway. |
| `normal` (default) | + warnings, the key lines (target slot, bootloader decision, update started ...) and the progress: one line that updates in place (`Update [####---] 45 %, about 14 s left`; the time left appears once 20 points are done), or one line per 10 % when the output is not a terminal. `--log-level debug` shows the device's log lines instead of the bar |
| `verbose` (`-v`) | + notes and explanations, every step of the update, and how many entries were hidden |
| `debug` (`-vv`) | every entry of the device log on its own line, the RPC requests of other clients included (`RPC Shelly.GetStatus <- 192.168.1.10:47470`) |
| `raw` | like `debug`, and the device log exactly as it arrives (several entries glued together in one line) |

`--log-file` writes everything to a file, whatever the level on the screen: each message and each device log entry on its own line.
It is the file for a bug report. Without a path it is `logs/<zip name>.send.log` (`logs/<device>.restore.log` for `restore`) and
the next run overwrites it; give a path to keep it. Put the option after DEVICE and ZIP, or write `--log-file=PATH`, otherwise it
takes the next word as its path. Without a log that reaches this PC (a firewall) the progress and the confirmation are missing and
`send` ends with "Done: the device downloaded the ZIP" ([Troubleshooting](troubleshooting.md#no-progress-no-device-log)).

## restore

Takes the same options as `send`, but sends the cached official firmware instead of a ZIP you choose. `--version VER` picks a cached version (default: the newest stable one).

**Going back to a version with an older flash layout** (for example 2.2.0 to 2.1.1) needs two runs: the first only switches the slot
and still reports success. `restore` warns about it; check the version in between.

> [!WARNING]
> It works only while Shelly firmware is still running: a device that already runs ESPHome with ESPHome's bootloader does not
> answer, and the way back is UART ([Recovery over UART](recovery-uart.md)).

The official package may also reset NVS and `otadata`, so Wi-Fi credentials and settings can be lost (a PM Mini Gen3 that went
from 2.0.1 to 2.0.1 this way kept both; do not count on it).

## ble

`python ota.py ble ACTION [ARG ...]` talks to a Shelly over Bluetooth LE. A device that has no Wi-Fi yet cannot be reached by `send`, which needs an
address: the Zigbee firmware on a dev board (Mini 1PM Gen4) came up with `WiFi mode: off`, no access point and `provision: pending`, and only its
Bluetooth RPC was on. `ble wifi` gives it a Wi-Fi, then `send` works as usual.

| Action | What it does |
| --- | --- |
| `scan` | List the Shellies in range, the strongest first |
| `info` | `Shelly.GetDeviceInfo` (app, version, `provision`) |
| `call METHOD [JSON]` | Any RPC method, for example `call Zigbee.GetStatus` or `call Wifi.GetStatus` |
| `wifi SSID [PASSWORD]` | `Wifi.SetConfig` (station), then waits for the address and prints it. `-` as the password asks for it without showing it |

Options: `-a ADDR` / `--address ADDR` (Bluetooth address; default: the strongest Shelly in range), `--timeout SEC` (answer, default 15), `--wait SEC` (address after `wifi`, default
40), `--no-wait`. It needs `pip install bleak` (also `requirements-ble.txt`) and a Bluetooth LE adapter in this PC; all other commands work without both.

```
python ota.py ble scan
python ota.py ble wifi MyNetwork -
python ota.py send Mini1PMG4ZB out/<package>.zip --ip <the address printed> --dry-run
```

> [!NOTE]
> The Bluetooth address is not the Wi-Fi MAC (on the device seen it was the MAC + 2). A password typed on the command line stays in the shell history: use `-`.
> `restore` and the ESPHome package wipe NVS, so the Wi-Fi is gone again afterwards; `ble wifi` sets it once more.

## add-device

Creates a profile from an official ZIP: `python ota.py add-device NewDevice.zip`. `--name NAME` sets the device name (default: the name in the ZIP; if it differs, the profile gets a `package:` line with the ZIP's name),
`--parent DEVICE` marks a variant of another device (for example the Zigbee version), `--force` overwrites an existing profile. The new profile starts at
`revision: 1`; run `python ota.py profiles --update-lock` afterwards ([Versions](versions.md)).

## partition-csv

Writes Shelly's stock partition table as a CSV for ESPHome's `partitions:` option, read from the cached official package
from `fetch`: `python ota.py partition-csv HTG3 -o HTG3-stock.csv`. Without `-o` it prints the CSV. The same files are
in `partitions/`; use this command for a profile you added yourself. `<Profile>-stock.csv` is always the **first** layout; for an image
for Shelly 2.2.x (also over UART) take `<Profile>-stock-<version>.csv`. For a device with several flash layouts the output is the table
of the package it reads: the newest cached one, the one of `--version`, or with `--layout` the one of that layout. If that package
is not cached, the command says so and, in a terminal, asks whether to download it and how to check TLS (a CA file or none).
Set `CONFIG_PARTITION_TABLE_OFFSET` in your config to the
profile's `pt_offset`.

| Option | Required | Default | Description |
| --- | --- | --- | --- |
| `DEVICE` | yes | | Profile name |
| `-o`, `--output CSV` | no | print | Write to this file; refuses to overwrite an existing file |
| `--layout SINCE` | no | newest | For a device with several flash layouts: `base` or the layout's `since:` in the profile |
| `--version VER` | no | newest stable | Use this cached version (a pre-release only with this option or `--channel beta`) |
| `--official ZIP` | no | the cache | Use this official ZIP instead of the cached one |
| `--channel stable\|beta` | no | `stable` | `beta`: read the newest cached beta |
| `--download` | no | off | Download a missing package without asking |
| `--insecure` / `--cafile PEM` | no | none | How the download checks TLS (see [`fetch`](#fetch)) |
| `--force` | no | off | Overwrite an existing output file |

## config

Writes an ESPHome config to start from: `python ota.py config PlugSG3 -o my-plug.yaml`. It has the `esp32:` block of the profile (first
flash layout; the header names the other CSVs), `api`, `ota` and Wi-Fi with `!secret`, and the parts listed in
`pinouts/<Profile>.yaml`. A pin that is not confirmed appears only as a comment. Only some devices have such a file yet; the command
names them.

> [!WARNING]
> The result is a skeleton, not a finished config. It has **no overload and no overtemperature protection**, its meter values are not
> calibrated, and it was never flashed. Read it, add what you need and test it before you send it to a device.

| Option | Required | Default | Description |
| --- | --- | --- | --- |
| `DEVICE` | yes | | Profile name |
| `-o`, `--output YAML` | no | print | Write to this file; refuses to overwrite an existing file |
| `--force` | no | off | Overwrite an existing output file |

## doctor

```
python ota.py doctor
```

Lists what this PC has for the tool: Python, PyYAML, ESPHome or Docker (only needed to compile here), `bleak` (only for
[`ble`](#ble)) and the cached Shelly packages. Each line starts with `OK` or `NOTE`; a `NOTE` says what to do if you need that part.
It only looks: nothing is installed or changed. The start page of [`web`](#web) shows the same list under *Your PC*.

Every other command checks the two things nothing works without before it starts: Python 3.10 or newer and PyYAML. If one is
missing, it says so, with the command to install it.

## inspect

Shows and verifies a ZIP (manifest, part hashes, credential warnings): `python ota.py inspect out/<file>.zip`. `--device DEVICE` also shows how full
the app slot is.

## calib

Reads the factory calibration of the energy meter and prints it as ESPHome `bl0942` references: `python ota.py calib flash-backup.bin`.
The file can be a full flash dump (the backup of [Recovery over UART](recovery-uart.md)), a dump of the `shelly` partition alone, or a
saved log with the calibration JSON ([Plug S Gen3](devices/PlugSG3.md#notes-for-this-device) shows how to print it). Only the
calibration is read and printed.

> [!WARNING]
> A flash dump holds your Wi-Fi password and the device's keys: do not share it.

| Option | Required | Default | Description |
| --- | --- | --- | --- |
| `DUMP` | yes | | The file to read |

The conversion (10^11 / scale) was found by [pdvalck](https://github.com/pdvalck)
([#197](https://github.com/oxynatOr/free-shelly-ota/issues/197)) and is checked on the Plug S Gen3, Plug M Gen3 and Plug PM Gen3 only. For another
meter chip the printed values are not valid.

The Gen4 flash dumps checked so far (1PM Mini Gen4 and Power Strip 4 Gen4) hold no factory calibration, so the command finds nothing
there. Whether that is true of every Gen4 device is not known.

## devkit

Writes a flash image of a package, to play the whole update through on a dev board ([Test the update on a dev board](devkit.md)):
`python ota.py devkit PlusUni`. The image goes to `out/<Device>-devkit-<version>.bin`; the tool prints the `esptool` commands and does not run them.

| Option | Default | What it does |
| --- | --- | --- |
| `--zip ZIP` | the cached official package | Use this package instead (one from `build` gives the state after an install) |
| `--version VER` | the newest stable one | Use this cached official version |
| `-o`, `--output BIN` | `out/<Device>-devkit-<version>.bin` | Write to this file |
| `--force` | off | Overwrite an existing output file |
| `--flash-size SIZE` | none | Stop if the layout needs more flash than the board has: `4MB`, `8MB` or `16MB` |
| `--port PORT` | `COMx` | Serial port in the printed commands |

> [!WARNING]
> The image overwrites the whole flash of a board and holds Shelly's firmware. Use a spare board, not a device, and do not share the file.

## ca

Takes Shelly's root CA out of an official package and writes it as a PEM file: `python ota.py ca`. `fetch` and `build --download` do
that by themselves; you need the command only to look at the certificate or to use it with other tools. Shelly's servers send only the leaf certificate; the root is in the `fs.img` of every package.
The tool finds it by its fingerprint, not by parsing the file system, and writes nothing if the fingerprint does not match.

```
python ota.py ca                                   # any cached package; writes fw/shelly-ca.pem
python ota.py ca -o shelly-ca.pem                  # to another file
```

| Option | Default | What it does |
| --- | --- | --- |
| `DEVICE` | any cached package | Take the cached package of this device |
| `--zip ZIP` | none | Use this package instead |
| `--version VER` | the newest stable one | With `DEVICE`: use this cached official version |
| `-o`, `--output PEM` | `fw/shelly-ca.pem` | Write to this file |
| `--force` | off | Overwrite an existing output file |

- **Fingerprint.** The root is `O=Allterco`, self-signed, valid from 2020-08-04 to 2030-08-02. Its SHA-256 is
  `5A:7E:E2:FA:F8:2B:D4:3B:EE:F6:58:1F:48:BB:D4:A1:34:45:64:88:A7:90:4E:EC:52:A1:5C:57:2F:53:09:3E`; the command prints it, compare it by hand if you like (`openssl x509 -in fw/shelly-ca.pem -noout -fingerprint -sha256`).
- **How we know.** Measured on 2026-11-03 in 108 cached packages: 107 hold this certificate as DER in `fs.img`, the old `MiniPMG3` 1.3.3 as PEM text.
  With it `openssl s_client` verified `updates.shelly.cloud`. Not confirmed: packages that were not in that cache.
- **The first package.** The download the certificate is taken from is not protected by TLS yet. The fingerprint above is what the trust rests on, not the package the certificate came from.
- **Expiry.** The root expires on 2030-08-02. The tool then prints a warning; a newer version of the tool carries the new fingerprint.
- **Not in the repository.** The PEM is written on your PC from your package; `fw/` is not committed.

## profiles

`python ota.py profiles` lists the profile revisions and checks `devices/profiles.lock`; `--update-lock` records them.

`python ota.py profiles --check-api` asks Shelly's update API what it offers for each profile (or only for `DEVICE`) and says
whether that version is cached, older than the cache, or new. An offered beta gets a line of its own, so a new flash layout shows up early. Only the app name goes to the server. Nothing is downloaded without
`--download`; with it a new package is fetched and its flash layout and loader are compared with the profile. The command ends with an
error if a profile needs attention.

| Option | Required | Default | Description |
| --- | --- | --- | --- |
| `DEVICE` | no | all | With `--check-api`: only this profile |
| `--check-api` | no | off | Ask the update API |
| `--download` | no | off | With `--check-api`: fetch new packages and compare them |
| `--insecure` / `--cafile PEM` | no | none | With `--check-api`: how TLS is checked (see [`fetch`](#fetch)) |
| `--update-lock` | no | off | Write `devices/profiles.lock` |

## list

`python ota.py list` shows one line per device: profile, name, app slot size (all sizes, such as `0x2a0000/0x300000`, for a device with several flash layouts) and the cached official firmware versions. The device name is shortened to fit the terminal. `--details` (or `--all`) shows two lines per device with the profile revision and the build id of each cached firmware.

## clean

Deletes old ZIPs in `out/`. `--keep N` keeps the newest N (default 5); nothing is deleted without `--yes`.

## log

Shows the live debug log of a Shelly without sending anything:
`python ota.py log --ip 192.168.1.50 --seconds 30`. Options: `--ip`, `--user`, `--password`, `--host`, `--log-port`,
`--seconds` (default: until Ctrl+C) and `--log-level` / `-q` / `-v` (default `debug`, see [Log levels](#log-levels)).

`--replay FILE` shows a saved log without a device: a `--log-file` file, or the output of `--log-level raw`, at the level you
choose: `python ota.py log --replay logs/x.send.log --log-level normal`.

## web

Step by step with screenshots: [Flash in the browser](web-assistant.md).

> [!NOTE]
> New. Tested on the bench only: against a simulated device and on the bare board of a Multicolor Bulb Gen3 (from Shelly 1.8.99, with and without a password). Not yet used on a complete, unmodified device. The warnings of [`send`](#send) apply.

```
python ota.py web
```

On Windows a double-click on `web.cmd` does the same. Starts a flash assistant on `127.0.0.1`, for this PC only, and opens it in the browser. Five steps: the device, the
firmware (your `.factory.bin`, a ZIP or your YAML to compile), connect, check, flash. It can also download Shelly's
package (with a CA file, or without the TLS check if you tick that), start a YAML from a skeleton and show the `esp32:` block and
partition CSV for a build made elsewhere. The address ends in a token that is new at every
start; keep the window open, Ctrl+C stops the server. The page runs the same commands as the terminal (`build`, `send`,
`restore`), one at a time, and the questions of `send` stay questions. The `yes` you type on the last page answers the flash
question; if `send` then warns about something the check did not say, it is shown first and asked again.
For an ESP32-C3 or C6 model it also builds [Tasmota](tasmota.md#in-the-web-assistant-otapy-web) packages (experimental) and sends them with `--slot-swap`.

What the page does on its own, all of it read only:

- While no model is chosen it asks `192.168.33.1` every 5 seconds and now and then searches the network. It never picks a model for you.
- On the connect step it asks the address every 5 seconds until the Shelly answers. A password field appears only if the device has one;
  the password is kept in memory and not saved.
- After the flash it waits until the Shelly's address stops answering, then looks for ESPHome with mDNS (`_esphomelib._tcp.local`) for
  about three minutes. It takes only the device whose MAC ends the Shelly's ID, so your config needs `api:` and the PC has to be back in
  your own network. "Not seen yet" does not mean that the flash failed. This search is tested with made-up answers only; it has
  not been tried on a real network yet.

The log below the steps can be copied for a report. That copy, and the view with **Hide my data**, replace IP and MAC addresses, the
device ID, folders, your own file names, Wi-Fi names, host names and the passwords the page knows with placeholders. It cannot catch
everything: read it before you post it. **Save full log** keeps the log as it is.

| Option | Required | Default | Description |
| --- | --- | --- | --- |
| `--port PORT` | no | any free one | Port of the page (the Shelly still downloads from port 8000) |
| `--no-browser` | no | off | Only print the address |

**Search for devices** (steps 1 and 3) sends one mDNS question for `_shelly._tcp.local` on every network connection of the PC
and reads who answers. It finds Gen2 and later while they run Shelly's firmware, in the same network only, and a firewall can
swallow the answers. The address field always works without it.

What the page tells apart:

| Case | What it does |
| --- | --- |
| First-generation Shelly | Says that it is not supported |
| No answer | Reminds you that a battery device sleeps until its button is pressed |
| Zigbee profile | Shows the [`ble wifi`](#ble) command: that firmware has no Wi-Fi |
| Shelly's firmware too old for the package, or it would write to the other slot | Offers to send Shelly's own firmware (`restore`), then check again |
| Port 8000 in use | Offers another port |

`--force`, `--ignore-slot`, `--yes` and `--slot-swap` are not available there on purpose.

---

[Device pages](devices/README.md) · [Bootloader and slots](bootloader-and-slots.md) · [Credential check](credential-check.md) · [Versions](versions.md)
