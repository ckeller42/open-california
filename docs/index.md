# Open California

Open California shows your VW California T7 on a web page, in English or German. You see water,
batteries and vehicle state, and you control the fridge, the lights, camping mode and the air heater.
It talks to the {term}`camper unit` over Bluetooth, runs on your own hardware and needs no cloud account.

```{image} https://raw.githubusercontent.com/ckeller42/open-california/screenshots/docs/screenshots/light_00_dashboard.png
:width: 32%
:alt: Dashboard — status overview and feature tiles
```

```{image} https://raw.githubusercontent.com/ckeller42/open-california/screenshots/docs/screenshots/light_06_Energy.png
:width: 32%
:alt: Energy screen — batteries, voltages, currents and sources
```

```{image} https://raw.githubusercontent.com/ckeller42/open-california/screenshots/docs/screenshots/light_05_Water.png
:width: 32%
:alt: Water screen — fresh and grey tanks
```

```{danger}
**Use at your own risk — no warranty, no liability.** This software sends control
writes to a real vehicle (heaters, roof, electrical loads) and can damage your vehicle,
void your warranty, or create unsafe conditions. It is provided "AS IS" with **NO
WARRANTY and NO LIABILITY** — if it breaks your car, that is your responsibility. Use it
only on a vehicle you own. Independent reverse-engineering project, **not affiliated with
Volkswagen**; no VW intellectual property is distributed. MIT-licensed; see `LICENSE`
and `DISCLAIMER.md`.
```

## 1. Choose your hardware

Both choices serve the same web UI and pair with the camper on their own. You can start with one and
add the other later: the camper accepts several Bluetooth clients at once, the vendor app included.

| | A. ESP32 satellite | B. Raspberry Pi |
|---|---|---|
| **Choose it for** | a small box that runs by itself | history, dashboards and scripts |
| **You need** | an M5Stack {term}`CoreS3 <Satellite>`, a USB-C data cable | a Raspberry Pi or another Debian computer with Bluetooth |
| **Controls** | fridge, camping mode, lights, air heater, energy mode | the same and a few more: see {doc}`features` |
| **History** | a log on a microSD card or in its own flash | InfluxDB and Grafana |
| **Extras** | sensors, cabin thermostat, remote access | command line, HTTP API |
| **Start here** | {doc}`howto-esp-first-flash` | {doc}`raspberry-pi-setup` |

Not sure whether your van's functions are covered? {doc}`features` lists every value and command,
and how well each one is proven.

## 2. Follow the steps

The **Next** link at the bottom of a page leads to the next step of your path. After the last step,
go on with section 3.

**A. ESP32 satellite**

1. {doc}`howto-esp-first-flash` — put the firmware on the board, once, over USB.
2. {doc}`howto-esp-wifi-setup` — connect it to your WiFi and pair it with the camper unit.
3. {doc}`howto-esp-standalone` — power, updates and what its status rows mean.

**B. Raspberry Pi**

1. {doc}`raspberry-pi-setup` — one command installs calictl and pairs it with the camper unit. Then
   switch on the [web UI](raspberry-pi-setup.md#web-ui); it is read-only until you allow control.
2. {doc}`howto-pair-your-camper` — only to pair again later, from the web UI.

## 3. Use it and add to it

- {doc}`screenshots` — the screens.
- {doc}`howto-auto-camper` — camping mode comes back on after you park.
- {doc}`howto-sensors` — thermometers and Victron devices (satellite only).
- {doc}`howto-thermostat` — hold the cabin at a temperature (experimental, satellite only).
- {doc}`howto-log-and-backup` — the satellite's log, and its settings in one file (satellite only).
- {doc}`howto-lora-remote-setup` — read your van from anywhere, without internet in the van (satellite only).
- {doc}`howto-remote-hub` — live values and a few commands from anywhere (satellite only).

## Look something up

{doc}`hardware` describes the van and the devices the project is tested on. {doc}`glossary`
explains the terms.

Want to change the code, or know how the protocol works? Go to {doc}`contributing`.

```{toctree}
:hidden:
:caption: Start here

Overview <self>
What works today <features>
```

```{toctree}
:hidden:
:caption: A. ESP32 satellite

1. Flash the board <howto-esp-first-flash>
2. WiFi and pairing <howto-esp-wifi-setup>
3. Everyday use <howto-esp-standalone>
```

```{toctree}
:hidden:
:caption: B. Raspberry Pi

1. Install <raspberry-pi-setup>
2. Pair again <howto-pair-your-camper>
```

```{toctree}
:hidden:
:caption: Use and extend

The web UI <screenshots>
Auto camper <howto-auto-camper>
Sensors <howto-sensors>
Cabin thermostat <howto-thermostat>
Log and backup <howto-log-and-backup>
```

```{toctree}
:hidden:
:caption: From anywhere

1. LoRa <howto-lora-remote-setup>
2. Remote hub <howto-remote-hub>
```

```{toctree}
:hidden:
:caption: Look up

Tested hardware <hardware>
glossary
```

```{toctree}
:hidden:
:caption: Contribute

For contributors <contributing>
```
