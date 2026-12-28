# Architecture

`open-california` turns the VW California camper's Bluetooth-LE control unit into clean signals and
real control, from a Raspberry Pi. This page shows how the pieces fit: goals and constraints,
context, building blocks, runtime, deployment and the decisions behind them. For the deep
provenance behind any claim, follow the links into
[`docs/business-logic/`](https://ckeller42.github.io/open-california/business-logic/index.html).

## 1. Introduction and goals

`open-california` reads all telemetry of the VW California T7 {term}`camper unit` over Bluetooth LE and
sends control writes to it, from a Raspberry Pi (`buspi`). It feeds Grafana (InfluxDB) and
serves its own web UI. It is an independent reverse-engineering project for the owner's own vehicle,
not affiliated with Volkswagen.

**Quality goals**, in priority order:

1. **Safe actuation** — A control write goes to a real vehicle (heaters, roof, loads). Frames are validated before they are written, and a readback is never taken as proof that something happened.
2. **Truthful values** — A signal is shown only with a unit and scale that were verified. Unverified values stay labelled as levels.
3. **Tolerates an absent unit** — The unit is not always reachable: the van is out of BLE range, the unit ends links in power-save while camping mode is off, or Bluetooth fails on the central's side. Access is intermittent, so the last state is kept with an "as of" time.
4. **One BLE owner on the Pi** — The Pi's adapter (`hci0`) is shared with other readers, so exactly one daemon talks to the unit from it, over one link. The unit itself serves several centrals at once (phone app, Pi, ESP satellite).
5. **Drift is caught** — Every protocol field has a recorded decision, and CI fails when one is dropped.

**Stakeholders:** the vehicle owner (operator and sole user), contributors who extend the protocol
map, and the downstream consumer Grafana.

## 2. Constraints

- **`hci0` on the Pi is shared with other readers** — `serve` is the single BLE owner on the Pi, holds one link to the unit, and an `asyncio.Lock` serialises all access. The unit itself accepts several centrals at once
- **The unit expects every central to answer its ATT Exchange MTU Request** — it sends one on connect and drops the link (HCI `0x13`) when it is unanswered for 30 s
- **With camping mode off, the unit does not hold a link** — it ends every central's link about 30 s after encryption, and cuts a link that starts less than 6 s after the previous one ended. With camping mode on, links hold
- **Runtime `calictl/*` imports only the standard library at import time** — The suite runs with no BLE or InfluxDB client installed. `bleak`, `influxdb_client` and `yaml` import lazily
- **The BLE codec is MSB-first and control frames are full-packet** — That is how the unit and the vendor app behave. Every field is resent, and unchanged fields carry the {term}`leave-unchanged sentinel <Sentinel>`
- **No vendor material in the repository** — The APK, decompiled sources and manuals are never committed. VW material appears as citations only
- **The unit is not always reachable** — A parked unit keeps advertising, but with camping mode off and no shore power it ends every link after about 30 s, and a Bluetooth fault on the central's side (a stale bond, a kernel regression on {term}`Buspi`) can keep a central out for days
- **The web UI is un-built JavaScript** — `tsc --checkJs` is its hard gate, since no build step would catch an undeclared identifier
- **Runs on a Raspberry Pi with Python 3.11 to 3.13** — The deployment target is buspi

## 3. Context and scope

The system boundary is the `calictl` daemon plus its optional ESP32 satellite. Everything else is
an external neighbour. The camper unit serves several BLE centrals at once: the daemon on buspi,
the ESP satellite and the vendor app on the owner's phone were connected to it at the same time.

````{spec} System context
:id: S_ARCH_CONTEXT_FLOW
:links: R_SERVE_NO_BLE, R_UI_REMOTE_APP, R_FW_LORA

```mermaid
flowchart TB
  owner(["Owner<br/>operates the camper"])
  subgraph boundary["open-california"]
    sys["calictl<br/>reads state, sends control writes,<br/>publishes signals"]
    esp["ESP32 satellite<br/>reads, controls, same web UI"]
  end
  unit[("VW California camper unit<br/>BLE GATT, several centrals at once")]
  app["Vendor app on the phone<br/>(CaliforniaOnTour)"]
  graf["Grafana<br/>dashboards"]
  idb[("InfluxDB<br/>time series")]
  tts[("The Things Stack<br/>LoRaWAN network and storage")]
  hub[("Remote hub<br/>owner's MQTT broker, optional")]
  owner -->|web UI or CLI| sys
  owner -->|web UI over WiFi| esp
  owner -->|uses| app
  owner -->|views| graf
  sys ---|BLE read, notify, write| unit
  esp ---|BLE read, notify, write| unit
  app ---|BLE, concurrent central| unit
  sys -->|numeric fields| idb
  idb --> graf
  esp ---|LoRaWAN uplinks and sealed downlinks, experimental| tts
  esp ---|sealed state and commands| hub
  owner -->|remote app| tts
  owner -->|remote app| hub
  classDef person fill:#08427b,color:#fff,stroke:#052e56
  classDef system fill:#1168bd,color:#fff,stroke:#0b4884
  classDef ext fill:#999999,color:#fff,stroke:#6b6b6b
  class owner person
  class sys,esp system
  class unit,app,graf,idb,tts,hub ext
```
````

- **Camper unit**
  - *Interface:* BLE GATT characteristics, `1003` {term}`liveness heartbeat <Heartbeat>` for writes
  - *Direction:* read and write
- **InfluxDB and Grafana**
  - *Interface:* `influx.numeric_fields` written to a bucket, queried by dashboards
  - *Direction:* write only from here
- **Vendor app**
  - *Interface:* a live concurrent BLE {term}`central` on the owner's phone (CaliforniaOnTour 5.4.0). No interface to calictl: it is the reference the protocol was reverse-engineered from, the emulator lab replays its frames against calictl, and its {term}`HCI snoop` log from the real phone is captured over wireless adb (skill `phone-app-lab`)
  - *Direction:* evidence only
- **ESP32 satellite**
  - *Interface:* its own BLE bond to the unit, its own web UI and API over WiFi
  - *Direction:* read and write, independent of buspi
- **The Things Stack** (experimental, `R_FW_LORA`)
  - *Interface:* {term}`LoRaWAN` uplinks from the satellite's RAK3172 module (ports 2, 3, 4: raw frames,
    charger readings, energy counters) through The Things Network's gateways; the owner's phone reads
    them from its {term}`Storage Integration` while no router runs in the van
  - *Direction:* uplinks from here; two downlinks are acted on: the setup's key transfer (FPort 12) and
    sealed heater and camping-mode commands (FPort 20)
- **Remote hub** (optional)
  - *Interface:* the owner's MQTT broker; the satellite publishes its sealed state and takes sealed
    commands ({doc}`howto-remote-hub`)
  - *Direction:* read and write
- **Remote app** (`R_UI_REMOTE_APP`)
  - *Interface:* the same web UI built as a static site (`tools/build_remote.py`, published at
    `https://open-california.github.io/`) with `window.OC_REMOTE` set. It is a static client of The Things
    Stack and, when set up, of the owner's remote hub, and never directly of the router, the Pi or the
    satellite: its page policy allows calls only to `*.thethings.network`, `*.thethings.industries` and
    the hub's broker, and its code refuses every direct `/api/` call. Over LoRa it sets a
    van up with a full-rights key that it deletes afterwards and reads the uplinks with a read key
    ({doc}`howto-lora-remote-setup`)
  - *Direction:* read, plus sealed commands over the hub or LoRa and the one-time key-transfer downlinks
    (FPort 12) of the setup
- **Owner**
  - *Interface:* web UI (`--web`, port 8088 on buspi), CLI, guided pairing wizard
  - *Direction:* both

**Out of scope:** vehicle functions the unit does not expose, and any VW-owned code or assets.
Stairs, living-room heater, roof air conditioner, satellite dish and solar are decoded but not
installed on the reference van, so they are verified statically only.

## 4. Solution strategy

- **Truthful values** — A dictionary-driven codec: `protocol/dictionary.yaml` is the source of truth for bit layout, and manual offsets live only in `overrides.py`. A separate `semantics` layer gives fields meaning, so decode never guesses.
- **Drift is caught** — A {term}`signal catalog <Catalog>` (`protocol/signals.yaml`) records a `surface` or `omit` decision for every field, enforced by `tests/test_signal_coverage.py` and `tools.audit_signals`.
- **Safe actuation** — Control frames are built by `control.BUILDERS`, validated by `protocol.encode` against bit widths and curated ranges, and written under the single BLE lock while the `1003` heartbeat ticks. Readback is a write-through echo, so it is never reported as proof.
- **One BLE owner** — One daemon (`serve`) owns the connection. The web UI and InfluxDB are sinks inside that process.
- **Absent unit** — `serve` persists the last state with an "as of" timestamp, and the UI shows an amber "van asleep" banner (a red "not reachable" one only when calictl or the satellite itself stops answering for 15 s, `R_UI_LINK_STATE`). `freshness` holds the last plausible value for measurement-gated fields such as water.
- **Evidence over assertion** — Every protocol claim carries a verification tier in the evidence ledger, from watched on the real unit, through captured on the wire, down to read from the app's code only or not yet verified.

## 5. Building block view

### Containers

````{spec} Containers
:id: S_ARCH_CONTAINERS_FLOW
:links: R_FW_CONTROL_API, R_FAKE_UNIT_FIDELITY

```mermaid
flowchart TB
  owner(["Owner"])
  unit[("Camper unit<br/>BLE")]
  subgraph pi["buspi (Raspberry Pi)"]
    daemon["calictl daemon<br/>serve: polls, decodes,<br/>interprets, actuates"]
    webui["Web UI<br/>un-built JS, served by the daemon"]
    cli["calictl CLI<br/>status, set, serve"]
    idb[("InfluxDB")]
    graf["Grafana"]
  end
  esp["ESP32 satellite<br/>CoreS3 firmware"]
  tools["Tooling and mocks<br/>mock unit, applab, trace_compare"]
  owner -->|browser| webui
  owner -->|terminal| cli
  webui -->|HTTP /api| daemon
  cli -->|direct or via daemon| daemon
  daemon ---|BLE| unit
  daemon --> idb
  idb --> graf
  esp ---|BLE, own NimBLE stack| unit
  owner -->|WiFi, station mode| esp
  tools -.->|fake peripheral replaces the unit in tests| daemon
  classDef person fill:#08427b,color:#fff,stroke:#052e56
  classDef container fill:#438dd5,color:#fff,stroke:#2e6295
  classDef ext fill:#999999,color:#fff,stroke:#6b6b6b
  class owner person
  class daemon,webui,cli,esp,tools container
  class unit,idb,graf ext
```
````

- **calictl daemon**
  - *Technology:* Python 3.11+, `asyncio`, `bleak`
  - *Responsibility:* The single BLE owner on the Pi. Polls, decodes, interprets, caches, actuates, fans out to the sinks.
- **Web UI**
  - *Technology:* Vanilla JS, no build step, `tsc --checkJs` gate
  - *Responsibility:* Dashboard and controls in English and German, served by the daemon. Also served by the ESP satellite.
- **CLI**
  - *Technology:* Python
  - *Responsibility:* One-shot reads and writes, `serve`, pairing helpers. Never opens a second connection when the daemon is up.
- **ESP32 satellite**
  - *Technology:* C, NimBLE, ESP-IDF
  - *Responsibility:* Independent implementation of pairing, read and a restricted write path, tied to calictl by generated headers and golden vectors. Bonded to the real unit next to buspi; it never talks to buspi.
- **Tooling and mocks**
  - *Technology:* Python, Bumble
  - *Responsibility:* The {term}`mock unit` (a BLE peripheral with real SMP pairing), the real app in an emulator, and a trace comparer. They make the unit reproducible.

The sinks (InfluxDB, Grafana) are deployed next to the daemon but are
off-the-shelf components. They are drawn grey because this repository configures them and does not
implement them.

### Components of the daemon

````{spec} Components of the daemon
:id: S_ARCH_COMPONENTS_FLOW
:links: R_SESSION_SUPERVISOR, R_POST_WRITE_CHECK, R_PAIRING_SM, R_PAIRING_RUNNER, R_WATER_STALE_GUARD

```mermaid
flowchart LR
  subgraph calictl["calictl package"]
    device["device<br/>BLE connection, heartbeat, actuate"]
    session["session<br/>holds the link while the UI is active"]
    protocol["protocol<br/>decode and encode, MSB-first"]
    overrides["overrides<br/>manual offsets"]
    semantics["semantics<br/>names, scales, derived signals"]
    control["control<br/>BUILDERS, preconditions"]
    freshness["freshness<br/>stale-read guards"]
    serve["serve<br/>daemon, asyncio.Lock, cache"]
    web["web"]
    influx["influx"]
    pairing["pairing and pairing_bluez<br/>guided pairing"]
    postcheck["postcheck<br/>applied-check after a write"]
  end
  dict[["protocol/dictionary.yaml"]]
  cat[["protocol/signals.yaml"]]
  dict --> protocol
  overrides --> protocol
  device --> protocol
  protocol --> semantics
  semantics --> freshness
  freshness --> serve
  cat -.-> semantics
  session --> device
  serve --> session
  serve --> web
  serve --> influx
  web --> control
  control --> protocol
  serve --> control
  serve --> postcheck
  pairing --> device
```
````

Rules that shape these dependencies:

- `protocol` and `semantics` are pure. They import no I/O libraries, which is what lets the whole
  suite run without BLE or InfluxDB installed.
- Only `device` and `pairing_bluez` touch BLE, and only `serve` creates the `asyncio.Lock` (inside
  the running loop) that serialises every access.
- `semantics` is the one place that gives a field its name and scale. The sinks consume its output
  instead of re-deriving meaning.
- Control reaches the unit only through `control` then `protocol.encode` then `device.actuate`,
  entered via `serve.on_command`. The web layer checks `control.command_precondition` first.

### Data flow: how a byte becomes a signal

````{spec} Data flow from byte to signal
:id: S_ARCH_DATAFLOW_FLOW
:links: R_DICT_SINGLE_SOURCE, R_CODEC_XLANG_PARITY, R_PLAUSIBILITY_ANCHORS

```mermaid
flowchart LR
  U[("Camper unit<br/>BLE GATT")] -->|raw frames| DECODE
  DICT[protocol/dictionary.yaml] --> LOAD["protocol.load()<br/>+ overrides.apply()"]
  OVR["overrides.py<br/>manual offsets/ranges"] --> LOAD
  LOAD --> DECODE["protocol.decode<br/>(MSB-first bits)"]
  DECODE --> SEM["semantics.interpret<br/>(per-function meaning)"]
  SEM --> CAT{"signals.yaml catalog<br/>(surface | omit)"}
  CAT -->|numeric| INFLUX[influx.numeric_fields] --> IDB[(InfluxDB)] --> GRAF[Grafana]
  CAT -->|state| WEB["web.py /api/state"] --> UI["Web UI"]
  DICT -. every field needs a decision .-> GUARD[["tests/test_signal_coverage<br/>+ tools.audit_signals"]]
  CAT -. CI fails on drift .-> GUARD
```
````

(How `dictionary.yaml` came to exist — extraction from the vendor app with `tools/extract_protocol` —
is a one-time reverse-engineering *process*, not part of this runtime picture; it is documented in
[`docs/business-logic/`](https://ckeller42.github.io/open-california/business-logic/index.html).)

One daemon (`serve.py`) owns buspi's BLE link to the unit and drives that pipeline:

1. **`device.py` — the BLE owner.** Holds buspi's one link to the unit (an `asyncio.Lock`), reads
   each characteristic's raw frame, and ticks the `1003` liveness heartbeat, which arms control
   writes. Water is measurement-gated, not heartbeat-driven:
   the unit reports 1 L whenever it is {term}`not measuring <Water latch>`, and `freshness.py` holds the last good
   reading until a new level has settled. Nothing else on buspi opens a second BLE connection.
2. **`protocol.py` — the codec.** Decodes a raw frame into a field dict using the bit layout in
   `protocol/dictionary.yaml` (MSB-first), and encodes control frames the same way. `overrides.py`
   carries the few manual bit offsets the extractor cannot derive.
3. **`semantics.py` — interpretation.** Turns decoded fields into meaningful signals: names, scales,
   and derived signals (e.g. `usb_powered = master AND usb_charger`). This is where a raw bit becomes
   "camping USB is on."
4. **`serve.py` — the daemon.** Polls `device` then `protocol.decode` then `semantics`, caches the
   result with an "as of" timestamp, and fans out.
5. **Sinks.** `web.py` (the web UI + `/api/state`) and `influx.py` (InfluxDB, read by
   Grafana). Same process, one link to the unit.

Supporting the daemon: `session.py` (a supervisor that holds the BLE link while the UI is active and
releases it when idle; a roof move or STOP runs inside a live session with its `1003` heartbeat
ticking, as the app's does, and never warms the session first — with none up it opens its own
connection; the roof path is not yet device-verified), `observer.py` / `automation.py` (passive camping observer + auto-camper),
`firmware.py` / `anchors.py` (firmware-drift capture + plausibility checks), `freshness.py`
(stale-read handling).

### The ESP32 satellite

`firmware/` is a second, independent implementation of the pairing half of this picture: an
ESP32-S3 (M5Stack {term}`CoreS3 <Satellite>`) satellite that pairs with the camper unit over its own NimBLE stack and
reads its state without going through buspi at all. It reuses the *design*, not the Python code —
`calictl/pairing.py`'s state machine is ported to platform-free C (`firmware/components/cali_core`)
against the same golden vectors, and the frame codec is the same generated C already used for
codec parity (`csrc/`) — so the {term}`dictionary` stays the single source of truth for both
consumers. It writes the same control frames as calictl for five functions — cooler, camping mode,
lighting, air heater, energy — generated from `calictl/control.py` (`csrc/control_consts.h`) and
held byte-identical by golden vectors (`tests/vectors/control.json`, a C twin in
`cali_core/control.c`), through one write allow-list that never admits the roof's `1401`; its only
other write is the `1003` heartbeat. The roof is refused ("Only via buspi or the app"); the wake-up
light is set with the web page's clock (`local_now`) and the unit's own latched config. The read
side and the control path are proven on a Linux host build against a fake unit, in QEMU, and on a
real CoreS3 against the Bumble mock unit, and the satellite is bonded to the real camper unit
alongside buspi. Like the app, it subscribes and reads only the functions of the unit's vehicle
variant. It sends calictl's frames for the cooler, camping mode, lighting, air heater and energy
mode (live-verified on the real unit so far: cooler, lighting, air heater, wake-up light and
{term}`door contact`), runs the same water guard as calictl, and answers a write whose link
dropped after the frame went out as *unconfirmed*. It holds its link while the van is parked
with camping mode on, because its NimBLE keeps a {term}`GATT server` that answers the unit's ATT
MTU request; a dropped link reconnects with a 1 s→60 s backoff, never sooner than 7 s. It also joins WiFi on its own: a setup hotspot + captive portal takes the home network's credentials,
then it serves the calictl UI at `/` in every WiFi mode (with Device status, Satellite settings and, over the hotspot, the first-time setup wizard), a minimal WiFi recovery page (`/device`) and `/api/state` (the decoded `SNAP` plus pairing/link/WiFi)
from `http://calictl-esp.local` — the same platform-free C (`wifi_sm`/`wifi_run`/`http_core`/`web`)
on the host tier, where a scripted fake WiFi stands in for the radio, and on the chip. In station mode
the satellite serves the same calictl web UI at `/` with its controls live (`POST /api/command` in
calictl's shape, station mode only — never over the setup hotspot; the roof greyed);
`calictl/webui/semantics.js` twins `semantics.py` in the browser, and golden vectors
(`tools/gen_semantics_vectors.py`) keep the two equal. Nothing talks to buspi; see the
[WiFi how-to](https://ckeller42.github.io/open-california/howto-esp-wifi-setup.html). See
[the firmware docs](https://ckeller42.github.io/open-california/firmware.html) for the test tiers
and what each does and doesn't prove.

## 6. Runtime view

The wire-level, daemon and satellite flows are maintained as sequence diagrams that link to the requirement each one
depicts, so they are not repeated here. Read them in [Protocol sequences](https://ckeller42.github.io/open-california/protocol-sequences.html):

- **Connect handshake** (`S_SEQ_CONNECT`): connect with retry, the `1001`/`1004` handshake reads, subscribe to all characteristics
- **Guided pairing** (`S_SEQ_PAIRING`): the web wizard: scan, bond probe, passkey entry, verify, stale-bond recovery
- **Notifications** (`S_SEQ_NOTIFY`): subscribe-time and event pushes, last frame wins, the lighting config latch
- **Persistent session** (`S_SEQ_SESSION`): hold the armed session while the web UI is active, release it when idle, backoff
- **Fresh read** (`S_SEQ_READ`): a cold read under the heartbeat: subscribe, read every characteristic, a later push wins
- **Poll cycle** (`S_SEQ_POLL`): lock, read, decode, interpret, guards, cache with its "as of" time, fan out, the offline path
- **Unreachable unit** (`S_SEQ_SLEEP`): connects fail, `serve` keeps the last known state
- **Heartbeat-armed write** (`S_SEQ_ACTUATE`): the `1003` heartbeat spanning one control write, cold and persistent paths
- **Cooler command** (`S_SEQ_COOLER`): the app-faithful frame (untargeted fields at leave-unchanged), the applied-check
- **Lighting** (`S_SEQ_LIGHT_COMMIT`): the bare brightness write and its commit frame on an awake unit
- **Wake-up light** (`S_SEQ_WAKEUP`): a config edit, the {term}`REQUEST_CONFIG` pull when the config is unknown, config latched from the unit's frames
- **Roof** (`S_SEQ_ROOF`): press-and-hold streaming with a live heartbeat, the {term}`SafetyCounter` gate, the release stop
- **Range rejection** (`S_SEQ_REJECT`): a value refused by `protocol.encode` before anything is written
- **Satellite pairing** (`S_SEQ_ESP_PAIRING`): the ESP32 pairs from its USB console, then holds the bonded session
- **Satellite WiFi** (`S_SEQ_ESP_WIFI`): setup hotspot, captive portal, station join and retry
- **Satellite command** (`S_SEQ_ESP_COMMAND`): station-mode `POST /api/command` through the write allow-list

Two runtime behaviours matter for every scenario:

- **Poll cycle.** `serve` takes the lock, reads every function, decodes, interprets, caches the
  result with its "as of" time, and fans out to the sinks. A control write takes the same lock, so
  a write never races a poll.
- **Session.** While the web UI is active a persistent session holds buspi's BLE link and releases
  it after about 25 seconds idle. A roof move runs inside a live session so buspi never opens a
  second connection.

### The control write path

````{spec} The control write path
:id: S_ARCH_WRITE_PATH_FLOW
:links: R_CONTROL_INT_RANGE, R_ACTUATE_ARM, R_POST_WRITE_CHECK

```mermaid
flowchart LR
  CLI["calictl set cooler power on"] --> BUILD["control.BUILDERS[fn]<br/>(full-packet frame,<br/>unchanged fields = sentinel)"]
  WEB["web UI POST /api/command"] --> BUILD
  BUILD --> ENC["protocol.encode<br/>(validates width + CONTROL_RANGES)<br/>R_CONTROL_INT_RANGE"]
  ENC --> ACT["device.actuate<br/>(under serve's asyncio.Lock)<br/>R_ACTUATE_ARM"]
  ACT --> UNIT[("Camper unit<br/>char 1101/1201/1501/…")]
  ACT --> RB["read state char back<br/>→ report OK / NOT APPLIED<br/>R_POST_WRITE_CHECK"]
```
````

`control.py` builds a **full-packet** frame — every field is resent, and every field the command does
not target carries the app's own leave-unchanged value (2-bit fields `3`, lighting zones `14`, and so
on), so the frame equals the one the vendor app sends. The unit's current state is not copied into
it, with one exception: the cooler's night-schedule hours, which the unit takes literally. (A frame
of the model's plain defaults is a garbage command; the leave-unchanged value is what the unit
ignores.) `protocol.encode` validates each value against its bit-width and a curated semantic range
before anything is written. `device.actuate` then writes the frame while the `1003` heartbeat ticks —
the firmware's arm gate. Actuation is **one-shot arm**: the load {term}`latches <Latch>`, so the heartbeat
only needs to span the write window:

````{spec} One-shot arm of a control write
:id: S_ARCH_ONE_SHOT_ARM_STATES
:links: R_ACTUATE_ARM, R_POST_WRITE_CHECK, R_PERSISTENT_SESSION

```mermaid
stateDiagram-v2
  [*] --> Connecting : actuate (CLI, one session)
  [*] --> Writing : persistent session (arm=False), heartbeat already ticking
  Connecting --> Failed : 3 tries without a link, ConnectionUnavailable
  Connecting --> Failed : not paired
  Connecting --> Handshake : connected
  Handshake --> Armed : version and auth reads, subscribe-all, heartbeat starts
  Armed --> Writing : ARM_DELAY_S passed (R_ACTUATE_ARM)
  Writing --> Writing : preface, frame, follow after FOLLOW_DELAY_S
  Writing --> Cleanup : a write raises
  Writing --> Cleanup : no state char or verify off
  Writing --> Readback : all frames written
  Readback --> Cleanup : SETTLE_S, state char read and decoded (R_POST_WRITE_CHECK)
  Readback --> Cleanup : the read raises
  Cleanup --> [*] : heartbeat stopped, disconnect (CLI path only)
  Failed --> [*]
  note right of Cleanup
    one-shot arm, not a dead-man: the unit's load stays on after the heartbeat stops
  end note
```
````

Source: `calictl/device.py: Device.actuate()`, `_session()`, `_arm()`, `_handshake()`,
`_actuate_on()`. A weak handshake (fewer than 2 auth reads or no subscription) only logs a warning
and writes anyway. The web UI's writes go through the persistent session (`arm=False`): no handshake,
no new heartbeat and no disconnect.

| State | Event | Next state | Side effects |
|---|---|---|---|
| `Connecting` | not paired | `Failed` | `ConnectionUnavailable` at once, nothing scanned |
| `Connecting` | 3 connect tries fail (4 s apart, an optional adapter reset after the first) | `Failed` | `ConnectionUnavailable` |
| `Handshake` | the reads and the subscribe ran (errors only counted) | `Armed` | the heartbeat task starts; a weak handshake logs a warning |
| `Armed` | `ARM_DELAY_S` | `Writing` | none |
| `Writing` | each frame written with response | `Writing` or `Readback` | a write error raises |
| `Readback` | `SETTLE_S`, then the state char read | `Cleanup` | the decoded state is returned |
| `Cleanup` | always (`finally`) | end | heartbeat stopped; the CLI path disconnects |

Invariants: a control frame is never written before the heartbeat ran `ARM_DELAY_S` on a cold
session; the heartbeat always stops, also after an error.

The state-char **readback is a write-through echo, never proof of actuation** — trust a human at the
device, or the unit's genuine `1502` notifications. Full per-step sequence diagrams (the table in section 6: connect,
pairing, poll cycle, heartbeat-armed write, cooler, lighting, wake-up, roof, range rejection and the
ESP32 satellite) are in the
[rendered protocol sequences](https://ckeller42.github.io/open-california/protocol-sequences.html);
recipes and per-feature history in
[`control-and-actuation.md`](https://ckeller42.github.io/open-california/business-logic/control-and-actuation.html).

## 7. Deployment view

````{spec} Deployment
:id: S_ARCH_DEPLOYMENT_FLOW
:links: R_BUSPI_DEPLOY, R_SERVE_STATE_CACHE

```mermaid
flowchart TB
  subgraph van["Camper"]
    unit[("Camper unit<br/>several BLE centrals at once")]
    esp["ESP32 satellite<br/>CoreS3, optional"]
    phone["Owner's phone<br/>CaliforniaOnTour app"]
    subgraph buspi["buspi - Raspberry Pi 4"]
      subgraph systemd["systemd"]
        unitsvc["calictl.service<br/>python -m calictl serve"]
      end
      idb[("InfluxDB")]
      graf["Grafana"]
      cache[("last_state.json<br/>as-of cache")]
    end
  end
  tail(["Tailnet<br/>tailscale serve, never funnel"])
  cloud["Cloud Grafana and InfluxDB<br/>dashboard push and replication"]
  unitsvc ---|BLE central| unit
  esp ---|BLE central| unit
  phone ---|BLE central| unit
  unitsvc --> cache
  unitsvc --> idb
  idb --> graf
  idb -.->|replication, see buspi-config| cloud
  tail -->|HTTPS| unitsvc
```
````

- **buspi**
  - *What runs there:* the `calictl serve` unit, InfluxDB, Grafana
  - *Notes:* `serve` runs under a virtualenv, and the installed unit adds `--web 8088` through a `systemctl edit` drop-in rather than the committed template. Secrets live in root-only files under `/etc/buspi/`.
- **Camper unit**
  - *What runs there:* the vehicle's own firmware
  - *Notes:* Keeps advertising when parked, in every probe observed so far (its behaviour with no central at all for days is not yet observed). With camping mode off and no shore power it ends every link about 30 s after encryption (the {term}`power-save hang-up <Power-save hang-up>`).
- **ESP32 satellite**
  - *What runs there:* independent firmware on a CoreS3
  - *Notes:* Its own BLE bond to the unit, connected alongside buspi and the phone. Joins WiFi through a setup hotspot and serves the same web UI. It writes only in station mode, through a single allow-list, and never the roof.
- **Owner's phone**
  - *What runs there:* the vendor app (CaliforniaOnTour)
  - *Notes:* A third concurrent central. Nothing needs to be closed for buspi or the satellite to work. For evidence, buspi pulls the phone's Android HCI snoop log over wireless adb (skill `phone-app-lab`).
- **Tailnet**
  - *What runs there:* `tailscale serve` in front of the web UI
  - *Notes:* Tailnet only. `funnel` (public) is never used.
- **Cloud**
  - *What runs there:* Grafana Cloud and InfluxDB Cloud
  - *Notes:* The dashboard JSON is pushed to both the Pi and the cloud with `push_dashboard.py`. Dashboards do not update on their own.

The shared Pi's own deployment (readers, replication, watchdogs, logging) is documented in the
sibling [buspi-config](https://github.com/ckeller42/buspi-config) repository. This repository owns
only the camper-unit part.

## 8. Crosscutting concepts

- **Single source of protocol truth**
  - *How it works:* `protocol/dictionary.yaml` feeds the Python codec, the generated C codec header and the golden vectors. Both consumers (calictl and the ESP satellite) decode the same bits.
  - *Where:* `protocol/`, `csrc/`, `tests/vectors/`
- **Signal catalog**
  - *How it works:* Every dictionary field has a `surface` (with a name) or `omit` (with a reason) decision. A dropped field fails CI.
  - *Where:* `protocol/signals.yaml`, `tests/test_signal_coverage.py`
- **Semantic polarity**
  - *How it works:* Interpretation is not auto-checked. A field whose app getter is inverted or combined is verified against the app's getter and the unit's own screen, never a naive `bool(field)`.
  - *Where:* [signals notes](https://ckeller42.github.io/open-california/business-logic/signals.html)
- **Evidence tiers**
  - *How it works:* Each claim is tagged with how it was verified: watched on the device, captured on the wire, read from the app's code, or not yet verified. A buildable command without a tier row fails CI, and so does an uncited app recording.
  - *Where:* [evidence ledger](https://ckeller42.github.io/open-california/business-logic/evidence-ledger.html)
- **Control safety**
  - *How it works:* {term}`Full-packet` frames, width and range validation in `protocol.encode`, preconditions per command, a single lock, and an applied-check that treats readback as an echo.
  - *Where:* `control`, `protocol`, `postcheck`
- **Freshness**
  - *How it works:* Reads go stale while the unit is unreachable. The last state is persisted with an "as of" time, and implausible drops (water) are held and flagged stale.
  - *Where:* `freshness`, [value freshness](https://ckeller42.github.io/open-california/business-logic/value-freshness.html)
- **Honest units**
  - *How it works:* A value gets a unit only when it is verified. SoC is a coarse level, temperatures are raw levels, and currents are amps since they were checked against the app.
  - *Where:* [signals notes](https://ckeller42.github.io/open-california/business-logic/signals.html)
- **Internationalisation**
  - *How it works:* The UI uses the unit's own vocabulary in English and German. A test guards literal translation keys.
  - *Where:* `calictl/webui/strings.de.js`, `tests/test_i18n_de.py`
- **Logging and tracing**
  - *How it works:* Standard `logging` with an env-controlled level, and a JSONL recorder of every notify, read and write for replay against the mock.
  - *Where:* `log`, `trace`, `tools.trace_compare`
- **Requirements traceability**
  - *How it works:* `req` objects in code docstrings link to `test` objects in test docstrings through sphinx-needs. A dangling link fails the docs build.
  - *Where:* [requirement traceability](https://ckeller42.github.io/open-california/#requirement-traceability)
- **Test layers**
  - *How it works:* Unit tests, a mock unit, GUI end-to-end over the mock, real-unit trace replay, a BlueZ pairing rig and C codec parity.
  - *Where:* [simulation and testing](https://ckeller42.github.io/open-california/simulation-and-testing.html)
- **Evidence from the real app**
  - *How it works:* The vendor app on the owner's phone runs against the real unit while buspi pulls its Android HCI snoop log over wireless adb, and decoders turn it into ATT frames to diff against `control.build`. Screenshots and the decompile mapping (app 5.0.8 and 5.4.0) live in a private analysis repository.
  - *Where:* skill `phone-app-lab`, `tools/applab/phone/`, CAPTURE rows in the [evidence ledger](https://ckeller42.github.io/open-california/business-logic/evidence-ledger.html)

### The signal catalog: why nothing silently drifts

Every field in `dictionary.yaml` must have a decision in `protocol/signals.yaml`: `surface` (with a
name) or `omit` (with a reason). A field that is dropped or unaccounted **fails CI**
(`tests/test_signal_coverage.py`) — that is the `GUARD` box in the pipeline diagram. The auditor
(`tools/audit_signals`) also flags where an app setter/getter is inverted or combined — because
**semantics correctness is not auto-checked**. A naive `bool(field)` can mislabel a signal (that is
how the camping-lights inversion slipped through). Verify polarity against the app's own getter or
the unit's on-screen display, not a guess. See [`signals.md`](https://ckeller42.github.io/open-california/business-logic/signals.html).

### Add a signal

The steps (catalog → `semantics` → dashboard → audit) live in the `add-signal` skill
(`.claude/skills/add-signal/SKILL.md`). What each test layer proves and which CI job runs it:
[simulation and testing](https://ckeller42.github.io/open-california/simulation-and-testing.html).

### Invariants (do not break these)

- **Runtime `calictl/*` is stdlib-only at import.** `bleak` / `influxdb_client` / `yaml`
  import lazily inside functions, so the whole test suite runs with no BLE or InfluxDB installed (CI
  asserts this).
- **`serve` is the single BLE owner.** `hci0` is shared with other readers on the Pi — never open a
  second connection from the daemon path; the loop-created `asyncio.Lock` serializes `poll` and
  `on_command`, so a control write never races a poll.
- **The BLE codec is MSB-first**, and control frames are full-packet (resend every field).
- **Evidence over assertion.** Tag every protocol claim by how it was verified — watched on
  hardware, captured on the wire, read from the app's code, or not yet verified — and never put a
  unit on an unverified scale. The [`evidence-ledger.md`](https://ckeller42.github.io/open-california/business-logic/evidence-ledger.html) is the
  running record.

## 9. Architecture decisions

The dated record of resolved questions and ruled-out dead ends is the
[decision log](https://ckeller42.github.io/open-california/business-logic/DECISIONS.html). The decisions that shape the architecture most are
summarised below. Each cites the requirements it is traced to.

- **One daemon owns buspi's BLE link**
  - *Context:* The Pi's adapter is shared with other readers. The unit serves several centrals at once, so the rule is about the Pi, not the unit.
  - *Consequence:* A lock created inside the running loop serialises poll and command, and no other code path on the Pi may open a connection.
  - *Requirement:* `R_PERSISTENT_SESSION`, `R_SESSION_SUPERVISOR`
- **Control writes are armed by a one-shot `1003` heartbeat**
  - *Context:* The unit ignores control writes unless a liveness counter ticks. The load latches once armed.
  - *Consequence:* The heartbeat only spans the write window. A roof move ticks it through the whole move. See [control and actuation](https://ckeller42.github.io/open-california/business-logic/control-and-actuation.html).
  - *Requirement:* `R_ACTUATE_ARM`, `R_ROOF_ACTUATE`
- **Control frames follow the vendor app byte for byte**
  - *Context:* Copying the unit's current values into untargeted fields would differ from what the app sends.
  - *Consequence:* Untargeted fields carry the leave-unchanged value, and the recording replay compares whole frames.
  - *Requirement:* `R_COOLER_APP_FRAMES`
- **The ESP satellite is a second implementation, not a port of the runtime**
  - *Context:* A satellite should work without buspi, next to it on the same unit, but must not drift from calictl.
  - *Consequence:* It shares the dictionary, generated constants and golden vectors, writes through one allow-list, never drives the roof, and writes only in station mode. See [firmware](https://ckeller42.github.io/open-california/firmware.html).
  - *Requirement:* `R_FW_CONTROL_TWIN`, `R_FW_WRITE_ALLOWLIST`, `R_FW_CONTROL_API`
- **Runtime modules import only the standard library**
  - *Context:* Tests must run on a machine with no BLE or InfluxDB stack.
  - *Consequence:* Heavy dependencies import lazily inside functions, and a guard checks it.
  - *Requirement:* guard `tools/check_import_clean.py`

New decisions go into the decision log first. Add an entry here when a decision changes a building
block or a quality goal.

## 10. Quality requirements

### Quality scenarios

- **Safe actuation**
  - *Scenario:* A client sends a value outside a control's range. The frame is refused before any byte is written.
  - *How it is checked:* `protocol.encode` range tests, the range-rejection sequence
- **Safe actuation**
  - *Scenario:* A write is sent while the readback echoes the new value. The UI must not claim the unit acted.
  - *How it is checked:* `postcheck` and the "applied" semantics, [control and actuation](https://ckeller42.github.io/open-california/business-logic/control-and-actuation.html)
- **Truthful values**
  - *Scenario:* A new dictionary field appears with no catalog decision. CI fails.
  - *How it is checked:* `tests/test_signal_coverage.py`, `tools.audit_signals`
- **Truthful values**
  - *Scenario:* A new buildable command has no evidence tier. CI fails.
  - *How it is checked:* `tests/test_command_coverage.py`
- **One BLE owner**
  - *Scenario:* A poll and a command arrive together. They run one after the other.
  - *How it is checked:* the lock in `serve`, the e2e tests over the mock
- **Absent unit**
  - *Scenario:* The unit is unreachable for days. The UI shows the last state and an offline banner, not an error.
  - *How it is checked:* persisted last state, web e2e tests
- **Drift is caught**
  - *Scenario:* The C codec and the Python codec disagree. CI fails.
  - *How it is checked:* `codec-parity`, `gen_codec_vectors --check`
- **Maintainability**
  - *Scenario:* An undeclared identifier reaches a rarely used screen. The type check rejects it.
  - *How it is checked:* `tsc --checkJs` baseline of zero errors

### Quality gates in CI

The required checks are `ci-ok`, `CodeRabbit` and `docs-touched`. `ci-ok` fails when any job of `ci.yml`
except `pairing-real-stack` and `ios` failed or was cancelled, so it covers the tests on every Python
version, `pre-commit`, `docs`, `codec-parity`, `gui-e2e` and the firmware jobs. Coverage on `calictl/` is a ratchet that is only ever raised. The full list and
what each job proves is in [simulation and testing](https://ckeller42.github.io/open-california/simulation-and-testing.html).

## 11. Risks and technical debt

- **The roof motor has never been driven by calictl**
  - *Impact:* A protocol-correct path that has not moved real hardware. The unit withholds the motor for about 3 seconds until its safety counter validates.
  - *Status:* Open. The first drive needs the owner watching at the van.
- **The guided pairing wizard is not confirmed on the real unit from buspi**
  - *Impact:* The wizard is CI-verified, and the satellite bonded to the real unit, but buspi's wizard has not paired the real unit yet. How the unit answers a stale key is unknown. The control frames themselves are confirmed: the real app's cooler (incl. `State=3`), lighting and camping frames are byte-identical to calictl's.
  - *Status:* Open. Needs an owner-watched session at the van.
- **Some values are checked against the app's code only**
  - *Impact:* Every scale is resolved. Temperatures and the state-of-charge are deliberately
    unit-less: they are coarse levels — the app never converts them either. Three values come from
    hardware this van lacks (living-room heater air/water temperature, roof A/C target
    temperature), so they are confirmed from the decompiled app only, and the sign of the leveling
    angles is not yet compared with the app's display.
  - *Status:* Per signal in the [signal catalog](https://ckeller42.github.io/open-california/protocol/signal-matrix.html).
- **The unit is not always reachable and the vendor firmware can change**
  - *Impact:* Access is intermittent, and a firmware update could move a field.
  - *Status:* Mitigated by firmware-drift capture and plausibility anchors, but not removable.
- **Semantic correctness is not auto-checked**
  - *Impact:* A getter that is inverted or combined can be shipped as a wrong label.
  - *Status:* Mitigated by the polarity procedure and the on-screen ground truth.
- **Water readings can be a stale latch**
  - *Impact:* The unit reports 1 L whenever it is not measuring, and ramps from 1 L to the real value in about 4 seconds once it measures.
  - *Status:* Mitigated, on buspi and the satellite. The guard holds the last good reading against the 1 L latch, and adopts a new level only after it has held for 5 seconds, so a read during the ramp is not published.
- **Grafana dashboards do not update on their own**
  - *Impact:* A new signal can be missing from the dashboards.
  - *Status:* A reminder hook and the push script. Still a manual step.

## 12. Glossary

The terms used across these docs, including the camper unit's own vocabulary, are defined in the
[glossary](glossary.md).

## Where to read next

The [documentation site](https://ckeller42.github.io/open-california/) indexes everything. Start with
[control and actuation](https://ckeller42.github.io/open-california/business-logic/control-and-actuation.html)
and [simulation and testing](https://ckeller42.github.io/open-california/simulation-and-testing.html);
contributor rules are in the repo's [`AGENTS.md`](https://github.com/ckeller42/open-california/blob/main/AGENTS.md).
