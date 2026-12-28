<p align="center">
  <img src="docs/assets/logo.png" width="140" alt="Open California logo">
</p>
<h1 align="center">Open California</h1>

<p align="center">
  <b>Monitor and control your VW California T7 camper over Bluetooth LE — from a Raspberry Pi, or from a small ESP32 board on its own.</b>
</p>

<p align="center">
  <a href="https://github.com/ckeller42/open-california/actions/workflows/ci.yml"><img src="https://img.shields.io/endpoint?url=https%3A%2F%2Fraw.githubusercontent.com%2Fckeller42%2Fopen-california%2Fbadges%2F.github%2Fbadges%2Fcoverage.json" alt="Coverage"></a>
  <a href="https://github.com/ckeller42/open-california/actions/workflows/ci.yml"><img src="https://github.com/ckeller42/open-california/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="https://ckeller42.github.io/open-california/"><img src="https://github.com/ckeller42/open-california/actions/workflows/docs.yml/badge.svg" alt="Docs"></a>
  <a href="https://github.com/ckeller42/open-california/blob/main/pyproject.toml"><img src="https://img.shields.io/badge/python-3.11%20%7C%203.12%20%7C%203.13-blue" alt="Python 3.11 | 3.12 | 3.13"></a>
  <a href="https://ckeller42.github.io/open-california/architecture.html"><img src="https://img.shields.io/badge/runtime%20deps-stdlib%20only-brightgreen" alt="Runtime deps"></a>
  <a href="https://github.com/ckeller42/open-california/blob/main/LICENSE"><img src="https://img.shields.io/badge/license-MIT-green" alt="License"></a>
  <br>
  <a href="docs/raspberry-pi-setup.md"><img src="https://img.shields.io/badge/runs%20on-Raspberry%20Pi-c51a4a" alt="Runs on Raspberry Pi"></a>
  <a href="docs/firmware.md"><img src="https://img.shields.io/badge/runs%20on-ESP32--S3-e7352c" alt="Runs on ESP32-S3"></a>
  <a href="calictl/deploy/GRAFANA.md"><img src="https://img.shields.io/badge/Grafana-InfluxDB-f46800" alt="Grafana (InfluxDB)"></a>
  <a href="docs/howto-lora-remote-setup.md"><img src="https://img.shields.io/badge/remote-LoRaWAN%20%28TTN%29-0d83d0" alt="Remote over LoRaWAN (TTN)"></a>
  <br>
  <a href="calictl/"><img src="https://img.shields.io/badge/Python-calictl%20on%20the%20Pi-3776ab?logo=python&logoColor=white" alt="Python: calictl on the Pi"></a>
  <a href="firmware/"><img src="https://img.shields.io/badge/C-ESP--IDF%20v6.1%20firmware-555555?logo=c&logoColor=white" alt="C: ESP-IDF v6.1 firmware"></a>
  <a href="ios/"><img src="https://img.shields.io/badge/Swift-iOS%20app%20%28experimental%29-f05138?logo=swift&logoColor=white" alt="Swift: iOS app (experimental)"></a>
  <a href="calictl/webui/"><img src="https://img.shields.io/badge/JavaScript-web%20UI-f7df1e?logo=javascript&logoColor=black" alt="JavaScript: web UI"></a>
</p>

<p align="center">
  📖 <b><a href="https://ckeller42.github.io/open-california/">Documentation</a></b> ·
  <a href="https://ckeller42.github.io/open-california/features.html">What works today</a> ·
  <a href="https://ckeller42.github.io/open-california/screenshots.html">Screenshots</a> ·
  <a href="https://ckeller42.github.io/open-california/architecture.html">Architecture</a>
</p>

The camper control unit in the van talks only to the vendor's phone app. **Open California**
speaks the same Bluetooth protocol, reverse-engineered, and gives you a web page for your van: water,
batteries, fridge, lights, camping mode and heater, in English or German. It runs on your own hardware and
needs no cloud account.

<p align="center">
  <img src="https://raw.githubusercontent.com/ckeller42/open-california/screenshots/docs/screenshots/light_00_dashboard.png" width="230" alt="Dashboard: status overview and feature tiles">
  <img src="https://raw.githubusercontent.com/ckeller42/open-california/screenshots/docs/screenshots/light_06_Energy.png" width="230" alt="Energy: batteries, voltages, currents, sources">
  <img src="https://raw.githubusercontent.com/ckeller42/open-california/screenshots/docs/screenshots/light_05_Water.png" width="230" alt="Water: fresh and grey tanks">
</p>

> 🛑 **Use at your own risk.** It sends control writes to a real vehicle (heaters, roof,
> electrical loads) and can damage it or void your warranty — provided **AS IS, no warranty, no
> liability**. Independent project, **not affiliated with Volkswagen**; no VW binaries, sources,
> manuals, or artwork are distributed. See **[DISCLAIMER.md](DISCLAIMER.md)**.

## Pick your setup

Both setups serve the same web UI, and each pairs with the camper on its own. The camper accepts
several Bluetooth clients at once, so you can run both, and keep the vendor app.

| | [ESP32 satellite](#esp32-satellite) | [Raspberry Pi](#raspberry-pi) |
|---|---|---|
| **Hardware** | M5Stack CoreS3 (with screen and battery) | Raspberry Pi or another Linux computer with Bluetooth |
| **Best for** | a small box that runs by itself | history, dashboards and scripts |
| **Web UI** | yes | yes |
| **Controls** | fridge, camping mode, lights, air heater, energy mode | the same and [a few more](https://ckeller42.github.io/open-california/features.html) |
| **History** | log on a microSD card or in its own flash | InfluxDB and [Grafana](calictl/deploy/GRAFANA.md) dashboards |
| **Extras** | sensors, cabin thermostat, remote access | command line, HTTP API |
| **Start here** | [Set up a new satellite](https://ckeller42.github.io/open-california/howto-esp-first-flash.html) | [Raspberry Pi setup](https://ckeller42.github.io/open-california/raspberry-pi-setup.html) |

[What works today](https://ckeller42.github.io/open-california/features.html) lists every value and command, and how
far each one is proven on the real van.

**The web UI has no login**, on the Pi and on the satellite. Run it only in a network where you trust every
device, and never open it to the internet.

## ESP32 satellite

The [satellite](https://ckeller42.github.io/open-california/glossary.html#term-Satellite) is an M5Stack CoreS3 with this project's firmware. It
needs only USB-C power and works **without a Raspberry Pi**.

<p align="center">
  <img src="docs/screenshots/esp-screen-connected.png" width="300" alt="The satellite's own screen: device, WiFi and camper status">
</p>

**Built in**

- **The full web UI** on your home WiFi, with live controls. The roof is left out on purpose.
- **Setup from your phone** — the satellite opens its own hotspot for the WiFi setup, and a wizard guides
  you through the pairing with the camper.
- **Status at a glance** — the screen shows WiFi, camper link and battery, and wakes when you touch it or
  come near. The battery bridges about five hours without USB power.
- **[Auto camper mode](https://ckeller42.github.io/open-california/firmware.html#auto-camper-mode-r-fw-auto-camper)** — the van
  drops camping mode when you start the engine; if it was on, the satellite turns it back on after you
  park.
- **[Updates over WiFi](https://ckeller42.github.io/open-california/firmware.html#firmware-update-from-github-r-fw-ota)** — only when you ask. A new
  version that fails its self-check is not confirmed, and the next restart brings the old one back.
- **[Settings backup](https://ckeller42.github.io/open-california/firmware.html#settings-backup-r-fw-settings-backup)** — move the settings to a
  new board with one file. There you only pair with the camper and set up LoRa again.

**Optional extras**

<p align="center">
  <img src="https://raw.githubusercontent.com/ckeller42/open-california/screenshots/docs/screenshots/optional-thermostat-card.png" width="230" alt="Cabin thermostat: target temperature and state">
  <img src="https://raw.githubusercontent.com/ckeller42/open-california/screenshots/docs/screenshots/optional-victron-energy.png" width="230" alt="Energy screen with Victron solar and battery values">
  <img src="https://raw.githubusercontent.com/ckeller42/open-california/screenshots/docs/screenshots/optional-thermometers-vehicle.png" width="230" alt="Vehicle screen with Govee thermometers">
</p>

| Extra | What it does | You need |
|---|---|---|
| **[Cabin thermostat](https://ckeller42.github.io/open-california/thermostat-controller.html)** (experimental) | holds the cabin at a target temperature by regulating the air heater; off until you switch it on and confirm | an installed air heater and a Govee thermometer |
| **[Sensors](https://ckeller42.github.io/open-california/firmware.html#external-sensors-r-fw-sensors)** | solar power and yield, battery voltage and temperature; room temperature and humidity | Victron SmartSolar or Battery Sense; Govee thermometer |
| **[SD log](https://ckeller42.github.io/open-california/firmware.html#sd-log-r-fw-sd-log)** | records every reading; a Pi can fill the gaps in its history from it | nothing; a microSD card gives a much longer log |
| **[LoRa](https://ckeller42.github.io/open-california/howto-lora-remote-setup.html)** | shows batteries, water, solar and fridge on your phone from anywhere, with no internet in the van | the LoRa module and a Things Network gateway in reach |
| **[Remote hub](https://ckeller42.github.io/open-california/howto-remote-hub.html)** | shows the van on your phone from anywhere and switches the heater and camping mode | WiFi in the van or LoRa, and accounts at EMQX and Cloudflare |
| **[Pi wake](https://ckeller42.github.io/open-california/firmware.html#pi-wake-r-fw-pi-wake) and [shutdown](https://ckeller42.github.io/open-california/firmware.html#pi-halt-r-fw-pi-halt)** | starts the Pi with the ignition and shuts it down after parking or on a low battery | three wires to the Pi |

**Set it up:** [flash it once over USB](https://ckeller42.github.io/open-california/howto-esp-first-flash.html) →
[put it on your WiFi](https://ckeller42.github.io/open-california/howto-esp-wifi-setup.html) →
[pair it with the camper](https://ckeller42.github.io/open-california/howto-pair-your-camper.html) →
[run it on its own](https://ckeller42.github.io/open-california/howto-esp-standalone.html). How the firmware works:
[ESP32 firmware](https://ckeller42.github.io/open-california/firmware.html).

## Raspberry Pi

One command takes a fresh Pi to a running monitor: dependencies, Bluetooth pairing, configuration and the
service.

```sh
curl -fsSL https://raw.githubusercontent.com/ckeller42/open-california/main/install.sh | sh
```

You type the passkey that the camper shows. `sh install.sh --dry-run` previews every step and changes
nothing. Full guide: **[Raspberry Pi setup](https://ckeller42.github.io/open-california/raspberry-pi-setup.html)**. To pair again later:
**[How to pair your camper](https://ckeller42.github.io/open-california/howto-pair-your-camper.html)**.

- **Read-only by default** — the daemon writes nothing to the van until you start it with
  `--enable-writes`. Until then the web UI shows its controls disabled.
- **Web UI** — [add `--web 8080` to the service](https://ckeller42.github.io/open-california/raspberry-pi-setup.html#web-ui) and restart it.
- **History** — [install and connect InfluxDB and Grafana](calictl/deploy/GRAFANA.md); the installer
  option `--with-sinks` adds only the client library for it.

> ⚠️ **Do not use kernel 6.18.50 on a Raspberry Pi 4.** Pairing works, but every later reconnect
> fails. Kernel 6.18.34 works.
> [Diagnosis and how to pin the kernel](https://ckeller42.github.io/open-california/raspberry-pi-setup.html#known-issue-kernel-6-18-50-breaks-ble-reconnects).

## Try it without a van

A model of the camper unit is included. This needs only Python 3.11 or newer:

```sh
git clone https://github.com/ckeller42/open-california.git && cd open-california
CALICTL_ENABLE_WRITES=1 python3 -m tools.run_against_mock serve --web 8080 --interval 1 --no-influx
```

Open <http://localhost:8080> and switch things on and off.

With a paired van in range, on a Linux computer with [`bleak`](https://pypi.org/project/bleak/) installed:

```sh
python3 -m calictl status                             # read every function
python3 -m calictl set cooler power on                # switch the fridge on, then read it back
python3 -m calictl serve --web 8080                   # the daemon with the web UI, read-only
python3 -m calictl serve --web 8080 --enable-writes   # the same, with controls
```

## Tested on

One **VW California T7**, with a Raspberry Pi 4 (Debian 13) and an M5Stack CoreS3.

| Function | State |
|---|---|
| Fridge, camping mode, lighting, air heater | reading and control confirmed on the real van |
| Water, vehicle state | reading confirmed on the real van |
| Energy | reading confirmed on the real van; the energy mode control is checked against the app only |
| Pop-top roof | reading confirmed; **this project has never driven the motor** |
| Stairs, living-room heater, roof air conditioning, satellite dish, factory solar | not fitted on this van; checked against the app's code only |

Functions that your van does not have stay hidden. Details: [hardware reference](https://ckeller42.github.io/open-california/hardware.html).

## How it works

- **Fresh values and working controls** depend on the same thing: a
  [heartbeat](https://ckeller42.github.io/open-california/glossary.html#term-Heartbeat) that the camper expects from its client. See the
  [protocol sequences](https://ckeller42.github.io/open-california/protocol-sequences.html).
- **One dictionary, two languages** — [`protocol/dictionary.yaml`](protocol/dictionary.yaml) describes every
  field. The Python code and the C firmware both come from it, and CI keeps them byte-identical.
- **Nothing is dropped silently** — every field has a decision in
  [`protocol/signals.yaml`](protocol/signals.yaml), or CI fails.
- **Checked against the real app** — for the fridge, lighting and camping mode, the recorded frames of the
  vendor app equal the frames that calictl sends.
- **Tested without a van** — a model of the unit, a simulated Bluetooth link with real pairing, and the
  vendor app in an emulator. See [simulation and testing](https://ckeller42.github.io/open-california/simulation-and-testing.html).

An **[iPhone app](https://ckeller42.github.io/open-california/ios-app.html)** with Siri voice control is in development in [`ios/`](ios/). It is
experimental and not released.

## Contributing

Start with the [architecture map](https://ckeller42.github.io/open-california/architecture.html), then read [AGENTS.md](AGENTS.md) for the project
rules. The reverse-engineering notes are in [docs/business-logic/](docs/business-logic/).

```sh
tools/ci.sh dev                # once: development dependencies and git hooks
python3 -m pytest tests/ -q    # the test suite
```

## License

**[MIT](LICENSE)** — covers the original work here ([`calictl`](calictl/) code, tooling, docs); no
VW material is included. No warranty, no liability — see **[DISCLAIMER.md](DISCLAIMER.md)**.
