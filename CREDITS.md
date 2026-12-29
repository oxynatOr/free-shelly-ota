# Credits

[← README](README.md#credits) · [Documentation](docs/README.md) · [Device pages](docs/devices/README.md) · [Roadmap](ROADMAP.md)

[🙌 People](#people) · [🧩 Projects](#projects) · [🧱 Third parties](#third-parties) · [❓ Missing from this list?](#missing-from-this-list)

This tool builds on the research of other projects, and much of what it knows about single devices comes from the people who tested them. The rest was worked out here and on real devices: the loader's boot state, the slot rule, `min_version`, the pin tables, the DevKit. This page says who contributed what. The short version is in the [README](README.md#credits).

## People

> [!TIP]
> **🏅 Special thanks to [andrewagner86](https://github.com/andrewagner86).** Found and fixed why ESPHome crashed from slot 1 on Gen1, added the profiles for
> the new flash layouts of four Gen3 devices, and keeps testing on real hardware, Gen3 and Gen1, with reports that show what worked and what was not tried.
>
> **🏅 Special thanks to [sipe](https://github.com/sipe).** Ran the first test image on a real Plug S Gen1 and went the full circle back to the stock firmware
> without UART, measured the calibration factors and wrote the script the guided calibration is modelled on, compared three plugs, and found the crash on the first Docker run.

People are listed once, in the highest of these groups they reached. Newest first inside a group. The device page links the details of each report.

<table width="100%">
<thead><tr><th align="left" width="150">Group</th><th align="left">Who is in it</th></tr></thead>
<tbody>
<tr><td><b>🛠 Contributors</b></td><td>Something from them went into the tool or the docs: a check, a fix, an idea, a finding</td></tr>
<tr><td><b>🔬 Testers</b></td><td>They checked more than that it worked: pins, calibration, later OTAs, several devices, a diagnosis on the hardware</td></tr>
<tr><td><b>📋 Reporters</b></td><td>The first report for a device or a profile</td></tr>
<tr><td><b>✅ Confirmations</b></td><td>A later report for a device that is already confirmed</td></tr>
</tbody></table>

### Contributors

<table width="100%">
<thead><tr>
<th align="left" width="150">Who</th>
<th align="left" width="330">Device</th>
<th align="left">What</th>
</tr></thead>
<tbody>
<tr><td valign="top"><a href="https://github.com/sipe"><b>sipe</b></a></td><td valign="top"><a href="docs/devices/SHPLG-S.md"><img src="https://img.shields.io/badge/-Plug_S_Gen1-0969da?style=flat-square" alt="Plug S Gen1"></a> <a href="https://github.com/oxynatOr/free-shelly-ota/issues/47"><img src="https://img.shields.io/badge/-%2347-6e7781?style=flat-square" alt="#47"></a> <a href="https://github.com/oxynatOr/free-shelly-ota/issues/211"><img src="https://img.shields.io/badge/-%23211-6e7781?style=flat-square" alt="#211"></a></td><td valign="top">First run on a real Plug S Gen1 · Button and relay work, lamp lights · rBoot config · Power-cycle check · Flash readout (2 MB) · Second update and revert on a real plug · Diagnosis of the failed reinstall (byte 9) · UART fix confirmed · Full circle without UART · LEDs and meter pins confirmed, first meter readings · Calibration series with four loads and a reference meter · Measuring script · Three plugs compared with the same factors · First run of `ota.py gen1` on a real device · Found the crash on the first Docker run</td></tr>
<tr><td valign="top"><a href="https://github.com/maleadt"><b>Tim Besard (maleadt)</b></a></td><td valign="top"><a href="docs/devices/PlugPMG3.md"><img src="https://img.shields.io/badge/-Plug_PM_Gen3-0969da?style=flat-square" alt="Plug PM Gen3"></a> <a href="https://github.com/oxynatOr/free-shelly-ota/issues/234"><img src="https://img.shields.io/badge/-%23234-6e7781?style=flat-square" alt="#234"></a></td><td valign="top">2.2.0 layout on two plugs · Later OTAs · Calibration read at boot, checked against stock · Pins on hardware · Dry-run finding</td></tr>
<tr><td valign="top"><a href="https://github.com/codeart-pro"><b>codeart-pro</b></a></td><td valign="top"><a href="https://github.com/oxynatOr/free-shelly-ota/pull/231"><img src="https://img.shields.io/badge/-%23231-6e7781?style=flat-square" alt="#231"></a></td><td valign="top">Hardware test of the <code>--drop boot</code> check on a DALI Dimmer Gen3</td></tr>
<tr><td valign="top"><a href="https://github.com/pdvalck"><b>pdvalck</b></a></td><td valign="top"><a href="docs/devices/PlugSG3.md#220-layout"><img src="https://img.shields.io/badge/-Plug_S_Gen3_2.2.0-0969da?style=flat-square" alt="Plug S Gen3 2.2.0"></a> <a href="https://github.com/oxynatOr/free-shelly-ota/issues/197"><img src="https://img.shields.io/badge/-%23197-6e7781?style=flat-square" alt="#197"></a></td><td valign="top">Two plugs on the 2.2.0 layout · First ESPHome run with bootloader swap there · Later ESPHome OTAs · Power-cycle and voltage findings · Reading the factory calibration and converting it for ESPHome</td></tr>
<tr><td valign="top"><a href="https://github.com/andrewagner86"><b>andrewagner86</b></a></td><td valign="top"><a href="docs/devices/S2PMG3.md#220-layout"><img src="https://img.shields.io/badge/-2PM_Gen3-0969da?style=flat-square" alt="2PM Gen3"></a> <a href="docs/devices/PlugSG3.md#220-layout"><img src="https://img.shields.io/badge/-Plug_S_Gen3-0969da?style=flat-square" alt="Plug S Gen3"></a> <a href="docs/devices/Mini1PMG3.md#221-layout"><img src="https://img.shields.io/badge/-Mini_1PM_Gen3-0969da?style=flat-square" alt="Mini 1PM Gen3"></a> <a href="docs/devices/RGBCCTBulbG3.md#221-layout"><img src="https://img.shields.io/badge/-Multicolor_Bulb_Gen3-0969da?style=flat-square" alt="Multicolor Bulb Gen3"></a> <a href="docs/devices/SHSW-25.md"><img src="https://img.shields.io/badge/-2.5_Gen1-0969da?style=flat-square" alt="2.5 Gen1"></a> <a href="docs/devices/README.md#gen1-esp8266-in-testing"><img src="https://img.shields.io/badge/-1_Gen1-0969da?style=flat-square" alt="1 Gen1"></a> <a href="docs/devices/README.md#gen1-esp8266-in-testing"><img src="https://img.shields.io/badge/-1PM_Gen1-0969da?style=flat-square" alt="1PM Gen1"></a> <a href="docs/devices/README.md#gen1-esp8266-in-testing"><img src="https://img.shields.io/badge/-Plug_S_Gen1-0969da?style=flat-square" alt="Plug S Gen1"></a></td><td valign="top">2.2.0 layout (S2PMG3-v2, PlugSG3-v2) · 2.2.1 layout (Mini1PMG3-v2, RGBCCTBulbG3-v2) · Update paths from 1.4.99 and 1.7.3 · Flash dump of 2.2.0 · Plain packages into slot 0 · Plain package through the web interface · Way back without UART · Gen1: cause and fix for running from slot 1 (cache mapping), layout findings from a Shelly 2.5 bench · Gen1: the slot 1 fix on a real Shelly 2.5, what the stock leaves unwritten · Gen1: ESPHome and the fallback network on a real Shelly 2.5 · Gen1: a real Shelly 1 and 1PM, push through the fallback network · Gen1: 1PM from the 2019 stock, a Plug S without UART, bootloader finding</td></tr>
<tr><td valign="top"><a href="https://github.com/hegjon"><b>hegjon</b></a></td><td valign="top"><a href="docs/devices/PlugSG3.md"><img src="https://img.shields.io/badge/-Plug_S_Gen3-0969da?style=flat-square" alt="Plug S Gen3"></a> <a href="https://github.com/esphome/devices.esphome.io/issues/2084"><img src="https://img.shields.io/badge/-devices.esphome.io%232084-6e7781?style=flat-square" alt="devices.esphome.io#2084"></a></td><td valign="top">OTA from stock 1.7.3 · Cause of the missing bootloader revision with the PlatformIO toolchain · Voltage calibration value</td></tr>
<tr><td valign="top"><a href="https://github.com/swoboda1337"><b>swoboda1337</b></a></td><td valign="top"><a href="https://github.com/esphome/devices.esphome.io/issues/2084"><img src="https://img.shields.io/badge/-devices.esphome.io%232084-6e7781?style=flat-square" alt="devices.esphome.io#2084"></a></td><td valign="top">Pointer to ESPHome's native toolchain, which builds the bootloader with the right minimum chip revision</td></tr>
<tr><td valign="top"><a href="https://github.com/henne49"><b>henne49</b></a></td><td valign="top"><a href="docs/devices/Mini1G3.md#220-layout"><img src="https://img.shields.io/badge/-Mini_1_Gen3-0969da?style=flat-square" alt="Mini 1 Gen3"></a> <a href="https://github.com/oxynatOr/free-shelly-ota/issues/154"><img src="https://img.shields.io/badge/-%23154-6e7781?style=flat-square" alt="#154"></a> <a href="https://github.com/oxynatOr/free-shelly-ota/issues/156"><img src="https://img.shields.io/badge/-%23156-6e7781?style=flat-square" alt="#156"></a></td><td valign="top"><code>add-device</code> bug with another profile name · First ESPHome run on the 2.2.0 layout · Later ESPHome OTA · Relay needs a power cycle</td></tr>
<tr><td valign="top"><a href="https://github.com/csch0"><b>csch0</b></a></td><td valign="top"><a href="https://github.com/oxynatOr/free-shelly-ota/pull/153"><img src="https://img.shields.io/badge/-%23153-6e7781?style=flat-square" alt="#153"></a></td><td valign="top">Review of the layout profiles · Versions assumed between two read packages · Misleading <code>since:</code> wording</td></tr>
<tr><td valign="top"><a href="https://github.com/tilenkranjc"><b>Tilen (tilenkranjc)</b></a></td><td valign="top"><a href="docs/devices/PlugAZ.md"><img src="https://img.shields.io/badge/-AZ_Plug-0969da?style=flat-square" alt="AZ Plug"></a> <a href="https://github.com/oxynatOr/free-shelly-ota/issues/141"><img src="https://img.shields.io/badge/-%23141-6e7781?style=flat-square" alt="#141"></a></td><td valign="top">First and later OTA reports · Relay after power cycle · Required filesystem-part finding · Stale UDP destination diagnosis and fix verification</td></tr>
<tr><td valign="top"><a href="https://github.com/onkelfarmor"><b>onkelfarmor</b></a></td><td valign="top"><a href="docs/devices/PlugMG3.md#beta-layout"><img src="https://img.shields.io/badge/-Plug_M_Gen3_beta-0969da?style=flat-square" alt="Plug M Gen3 beta"></a> <a href="https://github.com/oxynatOr/free-shelly-ota/issues/102"><img src="https://img.shields.io/badge/-%23102-6e7781?style=flat-square" alt="#102"></a> <a href="https://github.com/oxynatOr/free-shelly-ota/issues/122"><img src="https://img.shields.io/badge/-%23122-6e7781?style=flat-square" alt="#122"></a></td><td valign="top">Layout finding · Two-run path · Second OTA · BL0942 measurement</td></tr>
<tr><td valign="top"><a href="https://github.com/aanban"><b>aanban</b></a></td><td valign="top"><a href="docs/devices/MiniPMG3.md"><img src="https://img.shields.io/badge/-PM_Mini_Gen3-0969da?style=flat-square" alt="PM Mini Gen3"></a> <a href="https://github.com/oxynatOr/free-shelly-ota/issues/113"><img src="https://img.shields.io/badge/-%23113-6e7781?style=flat-square" alt="#113"></a></td><td valign="top">Silent-device diagnosis · Old-updater finding · layout_since check</td></tr>
<tr><td valign="top"><a href="https://github.com/imsandli"><b>imsandli</b></a></td><td valign="top"><a href="docs/devices/MiniPMG3.md"><img src="https://img.shields.io/badge/-PM_Mini_Gen3-0969da?style=flat-square" alt="PM Mini Gen3"></a></td><td valign="top">First external report · RX pull-up · Voltage calibration · Reach-check idea</td></tr>
</tbody></table>

### Testers

<table width="100%">
<thead><tr>
<th align="left" width="150">Who</th>
<th align="left" width="330">Device</th>
<th align="left">What</th>
</tr></thead>
<tbody>
<tr><td valign="top"><a href="https://github.com/julijane"><b>julijane</b></a></td><td valign="top"><a href="docs/devices/I4G3.md"><img src="https://img.shields.io/badge/-i4_Gen3-0969da?style=flat-square" alt="i4 Gen3"></a> <a href="https://github.com/oxynatOr/free-shelly-ota/issues/222"><img src="https://img.shields.io/badge/-%23222-6e7781?style=flat-square" alt="#222"></a></td><td valign="top">First real-device report · Later ESPHome OTA · Inputs, button, LED and NTC on hardware · LED needs a power cycle · Update path from 1.2.2</td></tr>
<tr><td valign="top"><a href="https://github.com/NickBusey"><b>NickBusey</b></a></td><td valign="top"><a href="docs/devices/PlusWallDimmer.md"><img src="https://img.shields.io/badge/-Plus_Wall_Dimmer_US-0969da?style=flat-square" alt="Plus Wall Dimmer US"></a></td><td valign="top">Profile and device page · 20 units over OTA without UART · Later ESPHome OTA · Dimming, co-processor UART, button and LEDs checked · Changes to the external dimmer component</td></tr>
<tr><td valign="top"><a href="https://github.com/jooonaaassssss"><b>jooonaaassssss</b></a></td><td valign="top"><a href="docs/devices/Mini1G3.md#220-layout"><img src="https://img.shields.io/badge/-Mini_1_Gen3_2.2.0-0969da?style=flat-square" alt="Mini 1 Gen3 2.2.0"></a> <a href="https://github.com/oxynatOr/free-shelly-ota/issues/190"><img src="https://img.shields.io/badge/-%23190-6e7781?style=flat-square" alt="#190"></a></td><td valign="top">2.2.0 layout with the merged profile on a real unit · Three later OTAs · Bluetooth with a Nuki bridge, six-day run with heap figures · Schedule jobs tip</td></tr>
<tr><td valign="top"><a href="https://github.com/Laboe3000"><b>Laboe3000</b></a></td><td valign="top"><a href="docs/devices/PowerStrip.md"><img src="https://img.shields.io/badge/-Power_Strip_4_Gen4-0969da?style=flat-square" alt="Power Strip 4 Gen4"></a> <a href="https://github.com/oxynatOr/free-shelly-ota/issues/180"><img src="https://img.shields.io/badge/-%23180-6e7781?style=flat-square" alt="#180"></a></td><td valign="top">First OTA from 2.2.0 · Later OTA · Pins and both meter chips on hardware · Pad-hold diagnosis · Meter calibration with four outlets · Thread and OTA over Thread</td></tr>
<tr><td valign="top"><a href="https://github.com/davidcoulson"><b>davidcoulson</b></a></td><td valign="top"><a href="docs/devices/DimmerG4US.md"><img src="https://img.shields.io/badge/-Dimmer_Gen4_US-0969da?style=flat-square" alt="Dimmer Gen4 US"></a> <a href="https://github.com/oxynatOr/free-shelly-ota/issues/166"><img src="https://img.shields.io/badge/-%23166-6e7781?style=flat-square" alt="#166"></a></td><td valign="top">Pins and STM32 link measured on a real unit · STES frame format and output levels · ESPHome over UART</td></tr>
<tr><td valign="top"><a href="https://github.com/jonnevw"><b>jonnevw</b></a></td><td valign="top"><a href="docs/devices/Mini1PMG4.md"><img src="https://img.shields.io/badge/-Mini_1PM_Gen4-0969da?style=flat-square" alt="Mini 1PM Gen4"></a> <a href="https://github.com/oxynatOr/free-shelly-ota/issues/159"><img src="https://img.shields.io/badge/-%23159-6e7781?style=flat-square" alt="#159"></a></td><td valign="top">First real-device report · Later OTA · Pins on hardware · Slot not readable, restore first · Thread works</td></tr>
<tr><td valign="top"><a href="https://github.com/broglea"><b>broglea</b></a></td><td valign="top"><a href="docs/devices/Mini1PMG3.md#221-layout"><img src="https://img.shields.io/badge/-Mini_1PM_Gen3-0969da?style=flat-square" alt="Mini 1PM Gen3"></a></td><td valign="top">ESPHome on the 2.2.1 layout · Later ESPHome OTA · Relay and meter under load · GPIO5 relay diagnosis</td></tr>
<tr><td valign="top"><a href="https://github.com/CzarofAK"><b>CzarofAK</b></a></td><td valign="top"><a href="docs/devices/S1G4.md"><img src="https://img.shields.io/badge/-1_Gen4-0969da?style=flat-square" alt="1 Gen4"></a> <a href="https://github.com/oxynatOr/free-shelly-ota/issues/130"><img src="https://img.shields.io/badge/-%23130-6e7781?style=flat-square" alt="#130"></a> <a href="docs/devices/PlusRGBWPM.md"><img src="https://img.shields.io/badge/-Plus_RGBW_PM-0969da?style=flat-square" alt="Plus RGBW PM"></a> <a href="https://github.com/oxynatOr/free-shelly-ota/issues/133"><img src="https://img.shields.io/badge/-%23133-6e7781?style=flat-square" alt="#133"></a></td><td valign="top">Four units · Pins · Pad-hold finding · Config · LED pin · Second device, no slot log · 3 PWM outputs checked</td></tr>
<tr><td valign="top"><a href="https://github.com/niki11euro"><b>niki11euro</b></a></td><td valign="top"><a href="docs/devices/PlusI4.md"><img src="https://img.shields.io/badge/-Plus_i4_DC-0969da?style=flat-square" alt="Plus i4 DC"></a> <a href="https://github.com/oxynatOr/free-shelly-ota/issues/106"><img src="https://img.shields.io/badge/-%23106-6e7781?style=flat-square" alt="#106"></a></td><td valign="top">Device request · First OTA run · Loader and PCB notes</td></tr>
<tr><td valign="top"><a href="https://github.com/chusovich"><b>chusovich</b></a></td><td valign="top"><a href="docs/devices/S1G3.md"><img src="https://img.shields.io/badge/-1_Gen3-0969da?style=flat-square" alt="1 Gen3"></a> <a href="https://github.com/oxynatOr/free-shelly-ota/issues/98"><img src="https://img.shields.io/badge/-%2398-6e7781?style=flat-square" alt="#98"></a></td><td valign="top">Two devices · Full log · Later ESPHome OTA · Config</td></tr>
<tr><td valign="top"><a href="https://github.com/Deckard99"><b>Deckard99</b></a></td><td valign="top"><a href="docs/devices/S1G3.md"><img src="https://img.shields.io/badge/-1_Gen3-0969da?style=flat-square" alt="1 Gen3"></a> <a href="https://github.com/oxynatOr/free-shelly-ota/issues/232"><img src="https://img.shields.io/badge/-%23232-6e7781?style=flat-square" alt="#232"></a></td><td valign="top">OTA from 2.2.2 · Later ESPHome OTA · Relay and switch input pins · Power-cycle finding · Full log</td></tr>
<tr><td valign="top"><a href="https://github.com/WulffTech"><b>WulffTech</b></a></td><td valign="top"><a href="docs/devices/S1PMG3.md"><img src="https://img.shields.io/badge/-1PM_Gen3-0969da?style=flat-square" alt="1PM Gen3"></a> <a href="docs/devices/S2PMG3.md"><img src="https://img.shields.io/badge/-2PM_Gen3-0969da?style=flat-square" alt="2PM Gen3"></a></td><td valign="top">Three devices, own tooling · Later OTA · pt part finding · Shelly CA finding · CA file idea (--cafile) · Slot swap (table at a new address) · Real-device test of `--pt-addr` and the way back (2PM Gen3)</td></tr>
<tr><td valign="top"><a href="https://github.com/pienovi"><b>pienovi</b></a></td><td valign="top"><a href="docs/devices/Mini1PMG3.md"><img src="https://img.shields.io/badge/-Mini_1PM_Gen3-0969da?style=flat-square" alt="Mini 1PM Gen3"></a> <a href="https://github.com/oxynatOr/free-shelly-ota/issues/82"><img src="https://img.shields.io/badge/-%2382-6e7781?style=flat-square" alt="#82"></a> <a href="docs/devices/Mini1G3.md"><img src="https://img.shields.io/badge/-Mini_1_Gen3-0969da?style=flat-square" alt="Mini 1 Gen3"></a> <a href="docs/devices/PlusPlugIT.md"><img src="https://img.shields.io/badge/-Plus_Plug_IT-0969da?style=flat-square" alt="Plus Plug IT"></a> <a href="https://github.com/oxynatOr/free-shelly-ota/issues/83"><img src="https://img.shields.io/badge/-%2383-6e7781?style=flat-square" alt="#83"></a></td><td valign="top">Four devices · Pins on hardware · Power calibration · Tasmota to ESPHome</td></tr>
<tr><td valign="top"><a href="https://github.com/jjanssen95"><b>jjanssen95</b></a></td><td valign="top"><a href="docs/devices/Mini1G3.md"><img src="https://img.shields.io/badge/-Mini_1_Gen3-0969da?style=flat-square" alt="Mini 1 Gen3"></a> <a href="https://github.com/oxynatOr/free-shelly-ota/issues/69"><img src="https://img.shields.io/badge/-%2369-6e7781?style=flat-square" alt="#69"></a></td><td valign="top">Pins on hardware · NTC finding · Weak-Wi-Fi timeout · Later OTA</td></tr>
<tr><td valign="top"><a href="https://github.com/815rx1"><b>815rx1</b></a></td><td valign="top"><a href="docs/devices/PlugMG3.md"><img src="https://img.shields.io/badge/-Plug_M_Gen3-0969da?style=flat-square" alt="Plug M Gen3"></a></td><td valign="top">First run on 1.8.99 · Bootloader swap · Two later OTAs · Power-cycle finding</td></tr>
<tr><td valign="top"><a href="https://github.com/yasdfgr"><b>yasdfgr</b></a></td><td valign="top"><a href="docs/devices/PlusUni.md"><img src="https://img.shields.io/badge/-Plus_Uni-0969da?style=flat-square" alt="Plus Uni"></a> <a href="https://github.com/oxynatOr/free-shelly-ota/issues/46"><img src="https://img.shields.io/badge/-%2346-6e7781?style=flat-square" alt="#46"></a></td><td valign="top">Full log · Loader 1.0.3 seen · UART fix · Pin table</td></tr>
</tbody></table>

### Reporters

<table width="100%">
<thead><tr>
<th align="left" width="150">Who</th>
<th align="left" width="330">Device</th>
<th align="left">What</th>
</tr></thead>
<tbody>
<tr><td valign="top"><a href="https://github.com/ceburos"><b>ceburos</b></a></td><td valign="top"><a href="docs/research/gen1.md"><img src="https://img.shields.io/badge/-Shelly_1_Gen1-0969da?style=flat-square" alt="Shelly 1 Gen1"></a> <a href="https://github.com/oxynatOr/free-shelly-ota/issues/47"><img src="https://img.shields.io/badge/-%2347-6e7781?style=flat-square" alt="#47"></a></td><td valign="top">Gen1 request (Shelly 1) · /shelly output · Offer to test</td></tr>
<tr><td valign="top"><a href="https://github.com/majoto85"><b>majoto85</b></a></td><td valign="top"><a href="docs/devices/S2PMG3.md"><img src="https://img.shields.io/badge/-2PM_Gen3-0969da?style=flat-square" alt="2PM Gen3"></a> <a href="https://github.com/oxynatOr/free-shelly-ota/issues/92"><img src="https://img.shields.io/badge/-%2392-6e7781?style=flat-square" alt="#92"></a></td><td valign="top">OTA from 1.4.99 · Later OTA · eFuse lines</td></tr>
</tbody></table>

### Confirmations

<table width="100%">
<thead><tr>
<th align="left" width="150">Who</th>
<th align="left" width="330">Device</th>
<th align="left">What</th>
</tr></thead>
<tbody>
<tr><td valign="top"><a href="https://github.com/mikehale"><b>mikehale</b></a></td><td valign="top"><a href="docs/devices/MiniPMG3.md#220-layout"><img src="https://img.shields.io/badge/-PM_Mini_Gen3_2.2.0-0969da?style=flat-square" alt="PM Mini Gen3 2.2.0"></a> <a href="https://github.com/oxynatOr/free-shelly-ota/issues/228"><img src="https://img.shields.io/badge/-%23228-6e7781?style=flat-square" alt="#228"></a></td><td valign="top">2.2.0 layout on a real device, from stock 2.2.2 · Later ESPHome OTA · Full log</td></tr>
<tr><td valign="top"><a href="https://github.com/kbabioch"><b>kbabioch</b></a></td><td valign="top"><a href="docs/devices/PlugMG3.md#220-layout"><img src="https://img.shields.io/badge/-Plug_M_Gen3_2.2.0-0969da?style=flat-square" alt="Plug M Gen3 2.2.0"></a> <a href="https://github.com/oxynatOr/free-shelly-ota/issues/164"><img src="https://img.shields.io/badge/-%23164-6e7781?style=flat-square" alt="#164"></a></td><td valign="top">2.2.0 layout on a real plug · Later ESPHome OTA · Relay after power cycle</td></tr>
<tr><td valign="top"><a href="https://github.com/ABotond"><b>ABotond</b></a></td><td valign="top"><a href="docs/devices/PlugMG3.md#beta-layout"><img src="https://img.shields.io/badge/-Plug_M_Gen3_beta-0969da?style=flat-square" alt="Plug M Gen3 beta"></a> <a href="https://github.com/oxynatOr/free-shelly-ota/issues/102"><img src="https://img.shields.io/badge/-%23102-6e7781?style=flat-square" alt="#102"></a></td><td valign="top">Two runs from 2.0.1 · Days of uptime</td></tr>
<tr><td valign="top"><a href="https://github.com/jumoog"><b>jumoog</b></a></td><td valign="top"><a href="docs/devices/PlugMG3.md#beta-layout"><img src="https://img.shields.io/badge/-Plug_M_Gen3_beta-0969da?style=flat-square" alt="Plug M Gen3 beta"></a> <a href="https://github.com/oxynatOr/free-shelly-ota/issues/102"><img src="https://img.shields.io/badge/-%23102-6e7781?style=flat-square" alt="#102"></a></td><td valign="top">OTA without UART · Relay after power cycle</td></tr>
<tr><td valign="top"><a href="https://github.com/qw3rtn"><b>qw3rtn</b></a></td><td valign="top"><a href="docs/devices/Mini1PMG3.md#221-layout"><img src="https://img.shields.io/badge/-Mini_1PM_Gen3-0969da?style=flat-square" alt="Mini 1PM Gen3"></a> <a href="https://github.com/oxynatOr/free-shelly-ota/issues/220"><img src="https://img.shields.io/badge/-%23220-6e7781?style=flat-square" alt="#220"></a></td><td valign="top">2.2.1 layout from factory 1.1.99 · Later ESPHome OTA · Relay after power cycle · LED</td></tr>
</tbody></table>

## Projects

Software this tool learned from.

> [!TIP]
> Please visit and support these projects.

<table width="100%">
<thead><tr>
<th align="left" width="300">Project</th>
<th align="left" width="90">License</th>
<th align="left">What we learned from it</th>
</tr></thead>
<tbody>
<tr><td valign="top"><a href="https://github.com/tasmota/mgos32-to-tasmota32">tasmota/mgos32-to-tasmota32</a></td><td valign="top">GPL-3.0</td><td valign="top">Converting a Shelly OTA ZIP so the stock updater accepts third-party firmware</td></tr>
<tr><td valign="top"><a href="https://github.com/inventor7777/ESPHome-Shelly-Plus-Plug-US">inventor7777/ESPHome-Shelly-Plus-Plug-US</a></td><td valign="top">MIT</td><td valign="top">Replacing only the app image in Shelly's ZIP; the partition table at <code>0x10000</code>; the follow-up bootloader step (see <a href="docs/bootloader-and-slots.md">Bootloader and slots</a>)</td></tr>
<tr><td valign="top"><a href="https://github.com/automatous-io/shelly-gen4-esphome">automatous-io/shelly-gen4-esphome</a></td><td valign="top">Apache-2.0</td><td valign="top">Gen4 (ESP32-C6) partition layout, the A/B slot rule, install documentation</td></tr>
<tr><td valign="top"><a href="https://github.com/InternetofAwesome/ShellyWallDimmerSwitch-esphome">InternetofAwesome/ShellyWallDimmerSwitch-esphome</a></td><td valign="top">GPL-3.0</td><td valign="top">The ESPHome component for the Plus Wall Dimmer's dimming co-processor and its pins (not included; see the <a href="docs/devices/PlusWallDimmer.md#the-change-to-shelly_wall_dimmer">device page</a>)</td></tr>
</tbody></table>

## Third parties

Sources and tools from outside this project. Their work is not redistributed here. Where a device page uses another person's page, such as an ESPHome device page, it names the source there.

<table width="100%">
<thead><tr>
<th align="left" width="300">Who</th>
<th align="left">What</th>
</tr></thead>
<tbody>
<tr><td valign="top">Shelly / Allterco Robotics</td><td valign="top">The official OTA packages and the update API (not redistributed here)</td></tr>
<tr><td valign="top"><a href="https://devices.esphome.io/devices/shelly-plug-s/">ESPHome device page for the Shelly Plug S</a>: <a href="https://github.com/gieljnssns">gieljnssns</a> (tested the configuration), Tasmota (blakadder's template for the BlitzWolf SHP6) and <a href="https://community.home-assistant.io/u/tijmen/summary">Tijmen</a></td><td valign="top">The pins and the first meter values of the Plug S Gen1 in <code>experimental/gen1</code> (facts only; the page is GPL-3.0, its configuration text is not copied)</td></tr>
<tr><td valign="top"><a href="https://devices.esphome.io/devices/shelly-25/">ESPHome device page for the Shelly 2.5</a>: Anaro, <a href="https://github.com/dtx3k">Datux</a> and <a href="https://github.com/gieljnssns">gieljnssns</a></td><td valign="top">The pins on the <a href="docs/devices/SHSW-25.md">Shelly 2.5 Gen1 page</a> (facts only; the page is GPL-3.0, its configuration text is not copied)</td></tr>
<tr><td valign="top">ESPHome device pages for the <a href="https://devices.esphome.io/devices/shelly-1/">Shelly 1</a> and <a href="https://devices.esphome.io/devices/shelly-1pm/">Shelly 1PM</a> (no author named there)</td><td valign="top">The pins on the <a href="docs/devices/SHSW-1.md">Shelly 1</a> and <a href="docs/devices/SHSW-PM.md">1PM</a> Gen1 pages (facts only)</td></tr>
<tr><td valign="top">ESPHome device pages for the <a href="https://devices.esphome.io/devices/shelly-i3/">Shelly i3</a>, <a href="https://devices.esphome.io/devices/shelly-uni/">Uni</a>, <a href="https://devices.esphome.io/devices/shelly-plug-us/">Plug US</a>, <a href="https://devices.esphome.io/devices/shelly-rgbw2/">RGBW2</a> and <a href="https://devices.esphome.io/devices/shelly-duo-e27/">Duo E27</a> (Uni: ADC range tested by Protoncek)</td><td valign="top">Pins on the <a href="docs/devices/SHIX3-1.md">i3</a>, <a href="docs/devices/SHUNI-1.md">Uni</a>, <a href="docs/devices/SHPLG-U1.md">Plug US</a>, <a href="docs/devices/SHRGBW2.md">RGBW2</a> and <a href="docs/devices/SHBDUO-1.md">Duo</a> Gen1 pages (facts only)</td></tr>
<tr><td valign="top"><a href="https://templates.blakadder.com">blakadder templates</a></td><td valign="top">Pins for the <a href="docs/devices/SHBDUO-1.md">Duo</a>, <a href="docs/devices/SHVIN-1.md">Vintage</a>, <a href="docs/devices/SHDM-1.md">Dimmer</a> and <a href="docs/devices/SHDM-2.md">Dimmer 2</a> Gen1 pages (facts only)</td></tr>
<tr><td valign="top"><a href="https://github.com/jamesturton/shelly-dimmer-stm32">shelly-dimmer-stm32</a> by James Turton (GPL-3.0)</td><td valign="top">The STM firmware ESPHome downloads for the Dimmer 2 dimming config (not redistributed here)</td></tr>
<tr><td valign="top">ESPHome device pages for the <a href="https://devices.esphome.io/devices/shelly-1l/">Shelly 1L</a>, <a href="https://devices.esphome.io/devices/shelly-em/">EM</a>, <a href="https://devices.esphome.io/devices/shelly-3em/">3EM</a>, <a href="https://devices.esphome.io/devices/shelly-plug2/">Plug</a> and <a href="https://devices.esphome.io/devices/shelly-bulb-duo-rgbw/">Duo RGBW</a></td><td valign="top">Pins and warnings on the <a href="docs/devices/SHSW-L.md">1L</a>, <a href="docs/devices/SHEM.md">EM</a>, <a href="docs/devices/SHEM-3.md">3EM</a>, <a href="docs/devices/SHPLG2-1.md">Plug</a> and <a href="docs/devices/SHCB-1.md">Duo RGBW</a> Gen1 pages (facts only)</td></tr>
<tr><td valign="top">blakadder templates and their authors (the Duo RGBW base template is by jwiesel): <a href="https://templates.blakadder.com/shelly_DUO_RGBW.html">Duo RGBW</a>, <a href="https://templates.blakadder.com/shelly_2.html">Shelly 2</a></td><td valign="top">Warnings and extra facts under "Known from other projects" on the Gen1 device pages, and the pins of the Shelly 2 (facts only)</td></tr>
<tr><td valign="top"><a href="https://esphome.io">ESPHome</a>, Espressif (esptool, ESP-IDF)</td><td valign="top">The firmware framework and tooling everything builds on</td></tr>
</tbody></table>

## Missing from this list?

> [!TIP]
> If this project uses something you found out and you are not named, or you would rather not be, please
> [open an issue](https://github.com/oxynatOr/free-shelly-ota/issues/new). If you flashed a device with the tool, a
> [device report](https://github.com/oxynatOr/free-shelly-ota/issues/new?template=device-report.yml) puts you on this list, also when it worked.
