# Template for a Gen1 device page

Copy the block below to `docs/devices/<model>.md`, fill the `<...>` fields and leave out nothing you do not know: write "not known" or
"not confirmed". The badge `route-not%20in%20ota.py` keeps the page out of the checks for profile pages. Also: link the page in the Gen1
table of `docs/devices/README.md`, add a CHANGELOG line and credit sources and testers in `CREDITS.md`.

State: 🔬 / `state-devkit%20tested-blueviolet` = dev board only; 🟡 / `state-flashed-yellow` = ran on a real unit, partly checked.

```markdown
# Shelly <name> (Gen1, <model>)

[← README](../../README.md) · [All devices](README.md) · [Research: Shelly Gen1](../research/gen1.md)

![State: devkit tested](https://img.shields.io/badge/state-devkit%20tested-blueviolet.svg?style=flat-square)
![Generation: 1](https://img.shields.io/badge/gen-1-lightgrey.svg?style=flat-square)
![Chip: ESP8266](https://img.shields.io/badge/chip-ESP8266-blue.svg?style=flat-square)
![Route: not in ota.py](https://img.shields.io/badge/route-not%20in%20ota.py-yellow.svg?style=flat-square)

[🧰 Facts](#facts) · [📍 Pins](#pins) · [🧪 Try it](#try-it) · [👀 Results](#results) · [⏳ Open](#still-open)

<one sentence: what the device is>

> [!NOTE]
> **<state symbol> <what has run, and where>**

> [!IMPORTANT]
> **`ota.py` does not handle this device.** The component and tools are in [`experimental/gen1`](https://github.com/oxynatOr/free-shelly-ota/tree/main/experimental/gen1) and are experimental.

## Facts
| Fact | Value |
| --- | --- |
| Model | <model> |
| Chip | ESP8266 |
| Flash | <size, and how it is known> |
| rBoot config sector | <0x1000 or 0x7000> |
| Layout preset | `<model>-stock.csv` |

## Pins
<where they come from; confirmed on a real unit or not>

## Try it
Test image `example-<name>.yaml`, steps in [TESTING.md](https://github.com/oxynatOr/free-shelly-ota/tree/main/experimental/gen1/TESTING.md).

## Results
| Date | Where | What | Result |
| --- | --- | --- | --- |

## Still open
- <list>

---

> [!WARNING]
> - **The only sure way back is UART** with a full flash dump taken before. Never connect it while the device is on mains.
> - **Flashed it? Tell us:** [open a device report](https://github.com/oxynatOr/free-shelly-ota/issues/new?template=device-report.yml).
```
