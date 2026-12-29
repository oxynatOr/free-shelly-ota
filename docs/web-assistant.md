# Flash in the browser

[← README](../README.md) · [Documentation](README.md) · [Commands](commands.md#web) · [Step-by-step guide](guide.md) · [Recovery over UART](recovery-uart.md)

`ota.py web` puts ESPHome on a Shelly through a wizard in your browser. It runs on your own PC (`127.0.0.1`), not on a website,
and does the same `build`, `send` and `restore` as the terminal.

> [!IMPORTANT]
> **Experimental.** Tested on the bench only: against a simulated device and on the bare board of a Multicolor Bulb Gen3 (Shelly
> 1.8.99). Not yet used on a complete, unmodified device. Have a UART adapter ready
> ([Recovery over UART](recovery-uart.md)) and read the [device page](devices/README.md) of your model first.

The pictures below come from a **simulated** Plug M Gen3 with made-up values, not from a real device. Where the simulation behaves
differently from a Shelly, the text says so.

## Start it

You need **Python 3.10+** and the project ([latest release](https://github.com/oxynatOr/free-shelly-ota/releases) or `git clone`).

```
pip install -r requirements.txt
python ota.py web
```

On Windows, a double-click on `web.cmd` does the same. The browser opens by itself. Keep the terminal window open; Ctrl+C stops the
server. The address ends in a token that is new at every start.

![Start page with what you need: a Shelly on its own firmware, your ESPHome build or YAML, and a UART adapter](assets/web/1-welcome.png)

*Your PC* below that list tells you whether something is missing on this computer; open it to read what. It is the list of
[`ota.py doctor`](commands.md#doctor). The two notes in the picture come from the simulated setup.

## Step 1: pick the device

The page looks for your Shelly on its own, at `192.168.33.1` and in your network. Press **This one** on the card that fits, or pick
the model from the list. Nothing is chosen for you. The symbol on each tile says how far that model is tried.

A model that ran on a dev board only, or was never flashed, asks you to tick a box first.

![Step 1: the found Plug M Gen3 with its profiles, and the model list below](assets/web/2-device.png)

## Step 2: add your firmware

The new package is built on Shelly's own package for your model. If it is not on your PC yet, the page offers the download first.
**Do that before you join the Shelly's Wi-Fi**: it needs internet.

Then choose your part:

- **I have .bin files.** Drop the `.factory.bin` that ESPHome wrote. The `.ota.bin` is optional.
- **I have a ZIP.** A package that `build` made before.
- **Compile my YAML.** Needs ESPHome or Docker on this PC. Without a YAML yet, some models offer a skeleton. It has no overload and
  no overtemperature protection.

Your config must use Shelly's partition table and offset, see the [guide, step 5](guide.md#5-write-the-esphome-config). Press
**Build package**.

![Step 2: the factory image is added and the package is ready](assets/web/3-firmware.png)

> [!CAUTION]
> The package wipes the Shelly's Wi-Fi and settings. A package built from your config can contain your Wi-Fi password: never share
> the ZIP ([Credential check](credential-check.md)).

## Step 3: connect

Join the Shelly's own Wi-Fi (`Shelly…`), or enter its address in your network. The page stays open while you switch. A password
field appears only if the device has one. A Shelly with Zigbee firmware needs [`ble wifi`](commands.md#ble) first.

![Step 3: this PC is connected to the Shelly at 192.168.33.1](assets/web/4-connect.png)

## Step 4: check

**Run check** is a dry run: the Shelly is only asked questions, nothing is sent to it. Read every note before you go on.

- **Update target slot** shows a warning here because the simulated device does not report its slot.
- **Bootloader.** With a `.factory.bin`, the package replaces Shelly's bootloader. If it does not suit the device, only UART brings
  it back.
- **Firewall.** Windows may ask now. Allow Python, also for public networks: TCP `8000` and UDP `9514`. Then run the check again.

![Step 4: the check passed, with a note about the bootloader](assets/web/5-check.png)

## Step 5: flash

Look at the summary, type `yes` and press **Flash now**. Do not cut the power while it updates.

![Step 5: summary of device, package and what gets erased, with yes typed in](assets/web/6-confirm.png)

The page shows the phases of the update. After the restart, switch your PC back to your home Wi-Fi: the page looks for the new
ESPHome device (your config needs `api:`). "Not seen yet" does not mean that the flash failed; this search has not been tried on a
real network yet. **Installing** shows a warning here because the simulated device confirms nothing.

![The phases of the update, waiting for ESPHome, with the log opened](assets/web/7-flashing.png)

## If something goes wrong

- **The log** at the bottom opens with a click. **Copy for a report** replaces addresses, IDs, names and passwords with
  placeholders. It cannot catch everything: read it before you post it.
- **ESPHome does not show up.** Look for a Wi-Fi network named like the `name:` in your YAML (needs `ap:`), join it, open
  `192.168.4.1` and enter your Wi-Fi (needs `captive_portal:`). Otherwise look in your router's device list, or disconnect the
  Shelly from power for at least 30 s.
- **Nothing helps.** [Troubleshooting](troubleshooting.md) and [Recovery over UART](recovery-uart.md).

`--force`, `--ignore-slot` and `--yes` are not reachable from the page. If you need them, use [`send`](commands.md#send) in the
terminal.
