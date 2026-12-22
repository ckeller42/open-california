<p align="center">
  <img src="docs/assets/logo.png" width="140" alt="Open California logo">
</p>
<h1 align="center">Open California</h1>

<p align="center">
  <b>Run your VW California T7 camper from Linux — every sensor read, every load actuated, over Bluetooth LE.</b>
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
  📖 <b><a href="https://ckeller42.github.io/open-california/">Detailed documentation</a></b> —
  API reference, requirement traceability, and the <a href="https://ckeller42.github.io/open-california/protocol-sequences.html">protocol sequence diagrams</a>.
</p>

The camper control unit only talks to the vendor's iOS/Android app — so from Linux or a script there's simply no way to see the water level or turn on the fridge.
**Open California** reverse-engineers its Bluetooth-LE protocol into a clean, **stdlib-only**
toolkit: full telemetry, *real* control writes, and a built-in **web UI** — plus
**[Grafana](calictl/deploy/GRAFANA.md)** dashboards (via InfluxDB), all self-hosted on a Raspberry Pi.

<p align="center">
  <img src="https://raw.githubusercontent.com/ckeller42/open-california/screenshots/docs/screenshots/light_00_dashboard.png" width="230" alt="Dashboard — status overview + feature tiles">
  <img src="https://raw.githubusercontent.com/ckeller42/open-california/screenshots/docs/screenshots/light_06_Energy.png" width="230" alt="Energy — batteries, voltages, currents, sources">
  <img src="https://raw.githubusercontent.com/ckeller42/open-california/screenshots/docs/screenshots/light_05_Water.png" width="230" alt="Water — fresh and grey tanks">
</p>

> 🛑 **Use at your own risk.** It sends control writes to a real vehicle (heaters, roof,
> electrical loads) and can damage it or void your warranty — provided **AS IS, no warranty, no
> liability**. Independent project, **not affiliated with Volkswagen**; no VW binaries, sources,
> manuals, or artwork are distributed. See **[DISCLAIMER.md](DISCLAIMER.md)**.

## What it does

- **Reads everything** — decodes 14 BLE functions (cooler, air-heater, camping mode, lighting,
  energy, water, roof, vehicle state, …) into meaningful signals, cross-validated by a signal
  [catalog](https://ckeller42.github.io/open-california/glossary.html#term-Catalog) + coverage guardrail so nothing is silently dropped or mislabeled. Values stay **fresh**
  by holding the unit's `1003` [liveness heartbeat](https://ckeller42.github.io/open-california/glossary.html#term-Heartbeat) during reads ([why, and why water can read a stale
  1 L](https://ckeller42.github.io/open-california/protocol-sequences.html#fresh-state-read-under-heartbeat)):
  the unit reports 1 L whenever it is [not measuring](https://ckeller42.github.io/open-california/glossary.html#term-Water-latch), so calictl holds the last good water reading.
- **Actually controls** — `calictl set cooler power on` (camping mode, lighting, roof, …) actuate
  for real, armed by the same `1003` heartbeat that unlocks the firmware's [write gate](https://ckeller42.github.io/open-california/protocol-sequences.html#heartbeat-armed-control-write)
  (lighting, roof, and range-rejection have their own [sequence diagrams](https://ckeller42.github.io/open-california/protocol-sequences.html)).
- **Fits your stack** — one BLE-owning daemon writes to **InfluxDB/Grafana** and serves the
  web UI above — same process, one link from the Pi. The unit
  serves several Bluetooth clients at once, so the phone app and the [ESP32 satellite](https://ckeller42.github.io/open-california/glossary.html#term-Satellite) can stay
  connected alongside it.
- **Guides you through pairing** — a web wizard walks through first-run pairing and re-pair
  (type the passkey shown on the camper's own screen), built on a platform-free pairing state
  machine that the ESP32 satellite runs too (its own page has the same wizard).
- **English or German** — switch the web UI language from the ⋮ menu; it follows the browser
  language on first load and remembers your choice per browser.

## Quickstart

```sh
python3 -m pytest tests/ -q            # test suite — stdlib-only, no BLE/InfluxDB needed
python3 -m calictl status              # live read of every function (needs BLE; with the daemon up use its /api/state)
python3 -m calictl set cooler power on # actuate (heartbeat-armed); reads back + reports
python3 -m calictl serve --web 8080    # the daemon → InfluxDB + web UI at :8080 (read-only)
python3 -m calictl serve --web 8080 --enable-writes   # ...allow control writes to the vehicle
```

No van needed for development: the whole stack runs against a model of the unit (the mock, a Bumble
BLE fake with real passkey pairing, the vendor app in an emulator) — see
**[Simulation and testing](https://ckeller42.github.io/open-california/simulation-and-testing.html)**.
To record the real app against the real unit, set up your Android phone for wireless adb and the
Bluetooth [HCI snoop](https://ckeller42.github.io/open-california/glossary.html#term-HCI-snoop) log: **[How to set up your Android phone for the app lab](https://ckeller42.github.io/open-california/howto-android-phone-lab.html)**.

The **daemon is read-only by default** — it will not write to the vehicle until you pass
`--enable-writes` (or set `CALICTL_ENABLE_WRITES=1`), so a stray deploy never actuates anything by
accident. The web UI disables its controls and shows a banner when read-only, and greys out any
control the unit refuses in the current state (with the reason as a tooltip).

Only the standard library is imported at load; `bleak` / `influxdb_client` load
lazily, only when actually talking to BLE / InfluxDB.

## Raspberry Pi

Fresh Pi to a running monitor in one guided step — deps, virtualenv, **BLE pairing**, config, and
the systemd service:

```sh
curl -fsSL https://raw.githubusercontent.com/ckeller42/open-california/main/install.sh | sh
```

Pairing is interactive (type the passkey the camper shows). `sh install.sh --dry-run` previews
every step without changing anything. Full guide: **[Raspberry Pi setup](https://ckeller42.github.io/open-california/raspberry-pi-setup.html)**.
Need to (re-)pair later from the web UI, or after a "Bluetooth zurücksetzen" on the unit? See
**[How to pair your camper](https://ckeller42.github.io/open-california/howto-pair-your-camper.html)**.

> ⚠️ **Known-broken kernel: Raspberry Pi OS 6.18.50.** On the Pi 4's CYW43455 (no controller-side
> LL privacy), kernel 6.18.50 never issues the `LE Create Connection` for a bonded peer that
> rotates its address (RPA): pairing succeeds, but every reconnect fails (`Connect Failed`, and the
> daemon logs `no BLE session … after retries (TimeoutError)` forever). The [camper unit](https://ckeller42.github.io/open-california/glossary.html#term-Camper-unit) rotates its
> address, so calictl is dead on that kernel. Kernel **6.18.34 works** — pin it until a fixed
> kernel is verified. Diagnosis + pin recipe:
> **[Raspberry Pi setup → Known issue](https://ckeller42.github.io/open-california/raspberry-pi-setup.html#known-issue-kernel-6-18-50-breaks-ble-reconnects)**.

## Tested on

- **Vehicle:** VW California **T7** camper control unit, over its vendor BLE GATT service.
- **Equipment installed** on the reference van (varies by van; not-installed functions are
  gated off automatically): cooler, camping mode, water, energy, lighting, air heater, and the
  pop-top roof (live `roof.Installed=1`; its motor has never been driven by this project).
  **Not installed** here — stairs, living-room heater, roof-A/C, satellite dish and VW's factory
  solar option; those functions are decompile/static-verified only, not live-tested. (The van has an
  add-on Victron solar charger, which the ESP32 satellite can read: an optional extra, see below.)
- **Control writes live-actuation-verified** on that van: cooler, camping mode, lighting, air
  heater. The pop-top roof is installed but its motor has **never been driven** by this project.
  What each function shows and controls, and how far each is verified, is on
  [What calictl does today](https://ckeller42.github.io/open-california/features.html).
- **Host:** a Raspberry Pi ("[buspi](https://ckeller42.github.io/open-california/glossary.html#term-buspi)", Debian 13, aarch64), Python 3.13, BlueZ via `bleak`.

Full GATT service/characteristic map, software-version fields and the equipment profile:
**[Hardware reference](https://ckeller42.github.io/open-california/hardware.html)**.

## How it works

- **Stdlib-only at import** — the runtime pulls no third-party packages until it actually needs a
  BLE/InfluxDB connection, so tests run anywhere.
- **One BLE owner on the Pi** — a single daemon owns the Pi's shared `hci0` and holds one link to
  the unit, serialized by an `asyncio.Lock`; control writes never race a poll. (The unit itself
  serves several centrals at once — the phone app, the Pi and the ESP32 satellite were connected
  together.)
- **Dictionary-driven** — every field is extracted into [`protocol/dictionary.yaml`](protocol/dictionary.yaml)
  and has a catalog decision in [`protocol/signals.yaml`](protocol/signals.yaml); a dropped or
  unaccounted field **fails CI**. Manual bit offsets live only in [`overrides.py`](calictl/overrides.py).
- **One dictionary, two languages** — the same [dictionary](https://ckeller42.github.io/open-california/glossary.html#term-Dictionary) also generates the C codec tables in
  [`csrc/`](csrc/) for the ESP32 satellite (`python3 -m tools.gen_c_dict`; **never hand-edit
  `csrc/codec_dict.h`**). Golden vectors + a seeded differential fuzz harness keep the Python and C
  codecs byte-identical in CI (`codec-parity` job) — see [`csrc/README.md`](csrc/README.md).
- **ESP32 satellite** — a NimBLE firmware on an M5Stack CoreS3 that pairs with the camper unit
  independently of the Pi (bonded to the real unit since 2026-10-08, while the Pi stayed connected)
  and controls the fridge, camping mode, lights, air heater and energy mode (the wake-up light too,
  with the web page's clock; not the roof — "only via buspi or the app") with calictl's own frames,
  held byte-identical by golden vectors (on the real unit device-verified so far: fridge, wake-up
  light, [door contact](https://ckeller42.github.io/open-california/glossary.html#term-Door-contact)). It runs the same water guard, serves the same web UI
  (`calictl/webui` is bundled into the firmware), and answers *unconfirmed* when the link drops
  after a frame went out. Tested on a Linux host build + a Bumble [fake unit](https://ckeller42.github.io/open-california/glossary.html#term-Mock-unit), in Espressif's QEMU, on
  a CoreS3 against the mock unit, and live on the real unit. See **[ESP32 firmware](https://ckeller42.github.io/open-california/firmware.html)**.
  It joins your WiFi through its own setup hotspot and serves a status page and the calictl UI with
  live controls on your home network (never over the setup hotspot) — **[How to set up a new satellite](https://ckeller42.github.io/open-california/howto-esp-first-flash.html)** (first flash over USB), then **[How to put the ESP32 satellite on your WiFi](https://ckeller42.github.io/open-california/howto-esp-wifi-setup.html)**, then **[How to run the satellite on its own](https://ckeller42.github.io/open-california/howto-esp-standalone.html)** (power, updates over WiFi, SD log, HTTPS).

- **External sensors (Victron, Govee; optional)** — with add-on devices, the satellite reads Victron SmartSolar and Battery Sense
  over Bluetooth (it decrypts their Instant Readout adverts with a key you enter once) and shows
  solar power, yield, battery voltage and battery temperature on the Energy screen. It also reads
  Govee thermometers (temperature, humidity, battery) on the Vehicle screen. The readings go to the
  SD log, to the Pi and, for Victron, over LoRa. Off by default: the *Sensors* switch in the
  satellite settings. See **[External sensors](https://ckeller42.github.io/open-california/firmware.html#external-sensors-r-fw-sensors)**
  and the **[pictures of the optional extras](https://ckeller42.github.io/open-california/screenshots.html#optional-extras)**.
- **Cabin thermostat (optional, experimental)** — the satellite heats the cabin to a target temperature: it
  reads a Govee thermometer and sets the air heater level with a PI controller, with a lead on the
  temperature rise, an outside-temperature feed-forward, safety stops (overheat, a low second
  battery) and start checks (ignition off, camping mode or shore power). It ships disabled. See **[Cabin thermostat: controller algorithm](https://ckeller42.github.io/open-california/thermostat-controller.html)**.
- **Remote over LoRaWAN** — the satellite sends a few numbers (batteries, water, solar, the
  cooler) over LoRaWAN to The Things Network, and the Open California remote app shows them on
  your phone, with no router or Pi in the van. See **[How to read your van from anywhere with LoRa](https://ckeller42.github.io/open-california/howto-lora-remote-setup.html)**.
- **iOS app (experimental)** — a native iPhone app in [`ios/`](ios/) talks directly to the camper
  unit over Bluetooth and takes voice commands through Siri and Shortcuts. See **[iOS app](https://ckeller42.github.io/open-california/ios-app.html)**.

- **Evidence from the real app** — the vendor app (CaliforniaOnTour 5.4.0) is a live concurrent
  [central](https://ckeller42.github.io/open-california/glossary.html#term-Central) too: its HCI snoop log, pulled over wireless adb from the Pi (skill `phone-app-lab`,
  decoders in [`tools/applab/phone/`](tools/applab/phone/)), shows its frames on the real unit. Every
  non-motor control it sent (cooler, lighting, camping mode) is byte-identical to calictl's. Its
  screenshots and the decompile mapping live in a private analysis repository.

New here? Start with **[the architecture map](https://ckeller42.github.io/open-california/architecture.html)** — the five-minute map of the data flow and
where each concern lives. Contributor rules and hard invariants: **[AGENTS.md](AGENTS.md)**.
Reverse-engineering notes (control recipes, the write gate, value-freshness, signal scales):
**[docs/business-logic/](docs/business-logic/)**.

## License

**[MIT](LICENSE)** — covers the original work here ([`calictl`](calictl/) code, tooling, docs); no
VW material is included. No warranty, no liability — see **[DISCLAIMER.md](DISCLAIMER.md)**.
