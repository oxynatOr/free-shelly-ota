# Testing a Gen1 model (experimental)

For owners of a Shelly Gen1 who want to try ESPHome on it. The model's [device page](https://github.com/oxynatOr/free-shelly-ota/tree/main/docs/devices) says what is known and which
test image to use; below `<model>` stands for its ID (`SHSW-1`) and `<name>` for the name in the test config (`shelly1-test`).

> **Read this first.**
> - Experimental. Take only a device you can afford to lose and can open: **the only sure way back is a UART adapter** and a full flash dump.
> - **Never connect a UART adapter while the device is on mains.**
> - Whether your unit's boot header says 2 MB cannot be seen from the stock's web page. If it does not, the test image still starts, but
>   `send` answers `ERR flashsize` and `revert` answers `ERR stock`; then only UART helps. With UART you can check it beforehand:
>   `esptool image-info` on the first sector of your dump.

## What you need

- The device on its stock firmware 1.14.x, in your Wi-Fi, and a PC in the same network.
- Docker, Python 3 and this folder.
- Shelly's own firmware zip for your model, downloaded by you from `http://firmware.shelly.cloud/gen1/<model>.zip` and unpacked to a folder
  (`<stock-dir>`). It is not part of this project.

## Build

1. Copy `secrets.yaml.example` to `secrets.yaml` and set `ap_password` and `gen1_ota_password` (at least 8 characters each).
2. In this folder (PowerShell):
   ```
   docker run --rm -v "${PWD}:/config" -v esphome-gen1:/cache -e ESPHOME_DATA_DIR=/cache/data -e HOME=/cache/home ghcr.io/esphome/esphome:2026.10.0 compile /config/example-<name>.yaml
   mkdir out
   docker run --rm -v "${PWD}/out:/out" -v esphome-gen1:/cache --entrypoint sh ghcr.io/esphome/esphome:2026.10.0 -c "cp /cache/data/build/<name>/.pioenvs/<name>/firmware.bin /out/firmware.bin"
   ```
3. Convert it and pack it for Shelly's updater:
   ```
   python tools/gen1_ota.py convert --partitions <model>-stock.csv out/firmware.bin out/slot.bin
   python tools/make_stock_pkg.py <stock-dir> --image out/slot.bin --out out/esphome.zip
   ```

## Install

1. `cd out`, then `python -m http.server 8000`. Allow port 8000 in your firewall.
2. Open `http://<device-ip>/ota?url=http://<pc-ip>:8000/esphome.zip`.
3. After about a minute a Wi-Fi network `<name>` appears (password: your `ap_password`). If the stock comes back instead, say so in your report.

## Check and report

Join the network `<name>`; the page is at `http://192.168.4.1` (user `admin`, password `ap_password`).

- [ ] The network appeared after the update.
- [ ] The relay switches from the web page (or the button) and clicks.
- [ ] The input or button is seen.
- [ ] Anything else the device page lists (LED, meter, temperature).
- [ ] After unplugging the device a few times the test image comes back.
- [ ] A second update: `python tools/gen1_ota.py send out/slot.bin --host 192.168.4.1 --partitions <model>-stock.csv` (password in the
      environment variable `G1OT_PASSWORD`) answers `OK`.
- [ ] Back to the stock: `python tools/gen1_ota.py revert --host 192.168.4.1` answers `OK` and the stock returns with its settings.
- [ ] Install again with step 2 of *Install*.

Then [open a device report](https://github.com/oxynatOr/free-shelly-ota/issues/new?template=device-report.yml) or write in
[issue #47](https://github.com/oxynatOr/free-shelly-ota/issues/47): what you ticked, your stock version, and anything that looked odd. A failure
is as useful as a success. Do not post a flash dump (it holds your Wi-Fi password).
