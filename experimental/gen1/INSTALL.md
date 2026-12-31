# ESPHome on a Shelly Gen1: install, update, go back

The whole way with `ota.py`: build a package from your ESPHome config, let Shelly's own updater install it, update it
later, and start the stock firmware again.

> [!WARNING]
> **Experimental.** ESPHome has run on real devices of the Shelly 1, 1PM, 2.5 and Plug S. The commands `gen1 send`,
> `push` and `restore` have run on a dev board and on three real Plug S
> ([first](https://github.com/oxynatOr/free-shelly-ota/issues/211#issuecomment-8167352244), [second](https://github.com/oxynatOr/free-shelly-ota/issues/47#issuecomment-8188341499),
> [third](https://github.com/oxynatOr/free-shelly-ota/issues/47#issuecomment-8236780828), there without `push`). Take a device you can afford to lose and can open: if
> something goes wrong, **the only sure way back is a UART adapter** and a flash backup.
>
> These devices switch mains power. **Never connect a UART adapter to a device that is on mains**: the ground of its
> electronics can be at mains potential.

`<MODEL>` is the `type` that `http://<device IP>/shelly` shows (`SHSW-1`, `SHPLG-S`, ...). The model's
[device page](https://github.com/oxynatOr/free-shelly-ota/tree/main/docs/devices) says what is known about it and which
test config to use. The H&T (`SHHT-1`) needs its own component and a press of its button at each step, and has not gone this way on a real unit yet:
see [its page](https://github.com/oxynatOr/free-shelly-ota/blob/main/docs/devices/SHHT-1.md) first.

## What you need

- The device on its stock firmware 1.14.x, in your Wi-Fi, and a PC in the same network.
- This repository, Python 3.10 or newer (`pip install -r requirements.txt`) and Docker or ESPHome 2026.10.0 or newer (2026.11.0 for `example-plugs-meter.yaml` and `plugs-cali.yaml`).
- A firewall that lets the device reach your PC on port 8000.

All commands run in the repository root.

## 1. Backup

Recommended before anything else, with the device unplugged from mains and a UART adapter:

```
esptool read-flash 0 0x200000 backup.bin
```

A Shelly Plug (`SHPLG2-1`) has 4 MB: use `0x400000`. Keep the file private, it holds your Wi-Fi password.

## 2. Secrets

Copy `experimental/gen1/secrets.yaml.example` to `experimental/gen1/secrets.yaml` and set `ap_password` and
`gen1_ota_password` (at least 8 characters each). The test configs need nothing else.

## 3. Build

Start with the test config of your model. It opens its own network and needs no Wi-Fi of yours:

```
python ota.py gen1 build <MODEL> --compile experimental/gen1/example-<name>.yaml
```

The command downloads Shelly's official package (kept only if its SHA-256 matches), checks the config, compiles it and
writes `out/<MODEL>-gen1-<name>-<date>.zip`. The first run takes several minutes. The package holds your passwords: do
not share it.

One config does not fit with the ESPHome version `ota.py` uses by default: the Dimmer 2 dimming image
(`example-shellydimmer2-dim.yaml`) is 6,752 bytes too large with 2026.11.3. Add
`--image ghcr.io/esphome/esphome:2026.10.0` to `build` or `push` for it.

For a config of your own, four things have to be in it, else `build` stops:

```yaml
esp8266:
  board: esp_wroom_02
external_components:
  - source: {type: local, path: components}   # experimental/gen1/components
wifi:
  ssid: !secret wifi_ssid
  password: !secret wifi_password
  ap: {ssid: "my-shelly", password: !secret ap_password}   # the way in if the Wi-Fi fails
gen1_ota:
  password: !secret gen1_ota_password
  partitions: <MODEL>-stock.csv
```

## 4. Install

```
python ota.py gen1 send <MODEL> out/<MODEL>-gen1-<name>-<date>.zip --ip <device IP>
```

`send` checks that device and package are the same model, serves the ZIP, calls Shelly's updater and watches what
starts. Do not cut the power.

With a test config, ESPHome then opens its own network `<name>` and is not in yours: **join that network** (password:
your `ap_password`) while `send` still waits, then it can report `ESPHome is running at 192.168.4.1`. If you join later,
it says `Not confirmed`, which is fine as long as the network is there.

| `send` says | What to do |
| --- | --- |
| `ESPHome is running` | Go on with step 5 |
| `Not confirmed` | Look for the network `<name>`, or with your own config for the device in your router |
| `The stock firmware answers again` | ESPHome did not start. See [If something goes wrong](#if-something-goes-wrong) |

## 5. Check

In the network `<name>` the page is at `http://192.168.4.1` (user `admin`, password `ap_password`). What to try and how
to report it: [TESTING.md](TESTING.md).

## 6. Update

For a device that already runs ESPHome, with your PC in the same network:

```
python ota.py gen1 push <MODEL> --compile my-shelly.yaml --ip <device IP or name.local>
```

The default address is `192.168.4.1`. This is also how you go from the test config to your own. The password that counts
is the one of the image **running now**; if you changed it, give the old one with `--password-file`.

A PC with one Wi-Fi adapter has no internet while it is in the device's network. Build the config once beforehand (step 3),
then push the binary it left behind:

```
python ota.py gen1 push <MODEL> experimental/gen1/.esphome/build/<name>/.pioenvs/<name>/firmware.bin --esphome-yaml experimental/gen1/my-shelly.yaml
```

`push` can only say that ESPHome is running again, not that your change is in. ESPHome's own wireless install needs
`gen1_ota: esphome_ota: true` (experimental, see [the README](README.md#updating-with-esphomes-own-tools-esphome_ota-experimental)).

## 7. Back to the stock firmware

```
python ota.py gen1 restore --esphome-yaml my-shelly.yaml --ip <device IP or name.local>
```

The stock firmware starts with the settings it had before. If it cannot reach your Wi-Fi, it opens its own network and
is at `192.168.33.1`. ESPHome stays in the other slot; step 4 installs it again.

## If something goes wrong

- **The stock comes back after every install** and the device ran other firmware before (Tasmota, tasmota-to-mgos): its
  bootloader may not be Shelly's. Build with `--write-boot`. It rewrites sector 0: **a power loss at that moment needs
  UART** ([report](https://github.com/oxynatOr/free-shelly-ota/issues/195#issuecomment-7691973741)).
- **The stock does not install after a `revert` from an image built before 2026-11-12:** one byte of the boot config is
  set, see [PLUGS-TEST.md](PLUGS-TEST.md#the-stock-does-not-install-after-revert).
- **`ERR auth`:** the password is not the one of the running image.
- **The device does not come back at all:** UART, write your backup back (`esptool write-flash 0 backup.bin`). Without
  a backup: [restoring the stock over UART](README.md#first-installation).

A failure is worth a report as much as a success:
[Gen1 report](https://github.com/oxynatOr/free-shelly-ota/issues/new?template=gen1-report.yml) or
[issue #195](https://github.com/oxynatOr/free-shelly-ota/issues/195).

How the single steps work underneath, and the tools without `ota.py`: [README.md](README.md).
