# Testing a Gen1 model (experimental)

For owners of a Shelly Gen1 who want to try ESPHome on it. The model's [device page](https://github.com/oxynatOr/free-shelly-ota/tree/main/docs/devices) says what is known and which
test image to use; below `<model>` stands for its ID (`SHSW-1`) and `<name>` for the name in the test config (`shelly1-test`).

> **Read this first.**
> - Experimental. Take only a device you can afford to lose and can open: **the only sure way back is a UART adapter** and a full flash dump.
> - **Never connect a UART adapter while the device is on mains.**

## Install

Follow [INSTALL.md](INSTALL.md) with your model and its test config `example-<name>.yaml`.

**Dimmers:** the first image neither dims nor reacts to the wall switch, and "the relay switches" does not apply; read the device page first.

## Check and report

Join the network `<name>`; the page is at `http://192.168.4.1` (user `admin`, password `ap_password`).

- [ ] The network appeared after the update.
- [ ] The relay switches from the web page (or the button) and clicks.
- [ ] The input or button is seen.
- [ ] Anything else the device page lists (LED, meter, temperature).
- [ ] After unplugging the device a few times the test image comes back.
- [ ] A second update: `python ota.py gen1 push <model> --compile experimental/gen1/example-<name>.yaml` says ESPHome is running.
- [ ] Back to the stock: `python ota.py gen1 restore --esphome-yaml experimental/gen1/example-<name>.yaml` finds the stock with its settings.
- [ ] Install again with step 4 of [INSTALL.md](INSTALL.md#4-install).

Then [open a device report](https://github.com/oxynatOr/free-shelly-ota/issues/new?template=device-report.yml) or write in
[issue #195](https://github.com/oxynatOr/free-shelly-ota/issues/195): what you ticked, your stock version, and anything that looked odd. A failure
is as useful as a success. Do not post a flash dump (it holds your Wi-Fi password).
