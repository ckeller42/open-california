# Simulation and testing

The {term}`camper unit` is usually out of reach. It sits in a parked van, often out of
Bluetooth range, and drives real loads. So nearly all of `calictl` is tested against
**fakes of the unit**, in layers. Each layer is closer to real hardware than the one below it and
runs less often. This page lists the layers, what each one proves, what it does *not* prove, and
which CI job runs it. For a usage-first walkthrough — how to actually run the mock and point
`calictl`, the vendor app or the ESP satellite at it — see {doc}`mock-unit-guide`.

The one rule that applies to every layer: **a fake encodes only behaviour that has already been
reverse-engineered.** It is a regression harness and executable documentation, not an oracle. New
protocol facts come from the real unit (a trace, a capture, the owner watching the camper's screen)
or from the vendor app (the {term}`app lab`, below). See the
[evidence ledger](https://ckeller42.github.io/open-california/business-logic/evidence-ledger.html)
for how strongly each fact is proven.

## The layers at a glance

| Layer | What it runs against | Proves | CI job |
|---|---|---|---|
| Unit tests (`tests/test_*.py`) | pure functions, stubs, golden vectors | decode/encode, semantics, control frames, state machines, web/API contracts | `test` (Python 3.11 / 3.12 / 3.13) |
| Mock unit (`tools/mock_unit.py`) | an in-process model of the unit behind a fake `bleak` | the real `device`/`cli`/`serve` paths end to end, no radio | `test` |
| GUI end-to-end (`tests/e2e/`) | the real daemon + web UI over the mock, in Chromium | what a user sees and clicks, with no uncaught JS errors | `gui-e2e` |
| Trace replay (`tools/trace_compare.py`) | a recorded trace of the **real** unit | where the mock differs from the hardware | manual (needs a trace from the van) |
| Pairing over a virtual radio (`tests/test_pairing_link.py`) | the fake unit as a Bumble peripheral, Bumble `LocalLink` | the real pairing runner + state machine with real SMP passkey pairing | `test` |
| Pairing over real BlueZ (`tests/realstack/`) | the same fake unit, real BlueZ + kernel in a VM | calictl's real `BluezTransport` (D-Bus agent, scan, connect, Pair, bond probe) | `pairing-real-stack` (not required yet) |
| App lab (`tools/applab/`) | the **vendor Android app** in an emulator against the fake unit | that the fake behaves like the unit *as the app sees it*, and app-vs-calictl frame diffs | manual (local only) |
| Real phone vs real unit (`.claude/skills/phone-app-lab`) | the **vendor app on the owner's phone** driving the **real unit**, Android HCI snoop pulled over adb from buspi | the app's real frames, the unit's replies, pushes and link behaviour (captured on the wire, app 5.4.0) | manual (owner at the van; snoops stay on buspi, not committed) |
| App recordings (`tests/vectors/app/`) | the real app's recorded GATT steps and writes, per scenario and APK version (12 committed) | that calictl's frames equal the app's — whole frame for every function but the roof | `test` |
| C codec parity (`csrc/`) | the C port of the codec and two decision ports | Python and C produce identical results | `codec-parity` |
| ESP control twin (`firmware/components/cali_core/control.c`) | `tests/vectors/control.json`, generated from `calictl.control` | the satellite plans the same gates, frames and commits as calictl, byte for byte; the write allow-list is exactly the five control chars | `codec-parity`, `test` |
| ESP firmware, pure C (`tests/firmware/test_*_fake.py`, `test_http_core.py`, `test_web_handlers.py`, …) | scripted fake transports and sockets | the pairing/WiFi state machines, the session + control sequencer, the HTTP core and endpoints on any host | `test` |
| ESP firmware, host tier (`tests/firmware/test_*_e2e.py`) | `cali-host` on upstream NimBLE (Linux) + the Bumble fake unit + a scripted fake WiFi | pairing, reads, the heartbeat, the setup flow, the live UI in Chromium, and the control path end to end (every app-recorded action byte-exact at the fake unit) | `firmware-host-e2e` |
| iOS app, Swift package (`ios/CaliKit/Tests/`) | the shared C codec and control twin linked as they are, golden vectors, a fake transport | the Swift bridge decodes and builds what calictl does; the session, the heartbeat and the power-save rules; also under ASan and UBSan (`tools/ios_sanitize.sh`) | `ios` (not required yet) |
| iOS app, simulator (`ios/AppTests/`, `ios/AppUITests/`) | the app with a fake camper unit (`-UITestFixture`), the iPhone 17 simulator with iOS 27.0 | the store, command mapping and Siri actions; snapshots of every screen in light, dark, German, the largest text size and the small phone; UI flows and the accessibility audit | `ios` (not required yet) |
| iOS app, real iPhone | a real iPhone against the fake unit peripheral or the van; Siri in both languages | the real radio stack, pairing and the voice phrases | manual ({doc}`ios-app-radio-checklist`, {doc}`ios-app-siri-checklist`) |
| ESP firmware, QEMU + board | the real esp32s3 image in QEMU (its station is QEMU's Ethernet, the host reaches its web server through `hostfwd`); a CoreS3 on the bench against the fake unit on a dongle | boot, console, NVS, OTA, the flash log, the web server in the real image (`/api/state`, the UI bundle, a setting across a reboot, backup and restore); the real radio stack and the screen (read side, and the control path vs the mock) | `firmware-qemu`; bench (manual) |

`tools/ci.sh` runs most of this locally. It skips `gui-e2e` without Playwright and the C tests
without a compiler, and it never runs the real-BlueZ VM job. `tools/ci.sh linux` runs the C tests
in CI's own toolchain (Linux amd64, gcc with the `-m32` multilib) in Docker, so a gcc-only warning
that Apple clang lets through fails on the Mac too. The `images` workflow
(`.github/workflows/images.yml`) builds that image (`tools/docker/linux.Dockerfile`) and the docs
image (`docs/Dockerfile`) and smoke-tests them on every PR that changes a Dockerfile or its
requirements file. On main, weekly and on a manual run it also publishes them as
`ghcr.io/ckeller42/open-california/oc-linux` and `.../oc-docs` (tags `latest` and the short commit
sha). `tools/ci.sh linux` and `tools/ci.sh docs` pull the published image when the local Dockerfile
and requirements file equal those of the commit that the image was built from, and build the image locally otherwise. The git hooks (`tools/ci.sh dev`
installs them from `.pre-commit-config.yaml`) run the fast guards and linters on every commit and
the full suite plus the signal audit on every push. The notes on the `tools/ci.sh` line
in the repo's [`AGENTS.md`](https://github.com/ckeller42/open-california/blob/main/AGENTS.md) list exactly what only GitHub runs.

**Dev container.** `.devcontainer/` gives a ready machine for VS Code (*Reopen in Container*),
GitHub Codespaces or `devcontainer up`: the C toolchain of `oc-linux` (gcc with the `-m32` multilib,
Python 3.12 with `requirements-dev.txt`, so `pytest` and `pre-commit` run as in CI) plus doxygen and
the docs Python (3.13, `docs/requirements.txt` in `/opt/docs`, set as `PYTHON`), so
`sh docs/build_site.sh` builds the full site with `-W` inside it. It installs the git hooks when it is
created. It cannot flash the ESP over USB (Docker on macOS passes no USB device through: flash on the
host, {doc}`howto-esp-first-flash`), run the real-BlueZ VM job or build the iOS app. The `images`
workflow builds and smoke-tests it as `oc-dev` on every PR that changes its Dockerfile or a
requirements file; it is not published.

## Unit tests

`python3 -m pytest tests/ -q` runs everywhere with no BLE or InfluxDB installed, because the
runtime is stdlib-only at import. Some guards in this suite protect repo-wide invariants:

- `tests/test_signal_coverage.py`: every {term}`dictionary` field has a {term}`catalog` decision.
- `tests/test_command_coverage.py`: the write-side twin: every `(function, what)` that
  `control.BUILDERS` accepts has a row with an {term}`evidence tier` in `control-and-actuation.md` §5, and a
  retired command (lighting `color`) is refused, not listed.
- `tests/test_needs_docstrings.py`: every `.. req::`/`.. test::` in a docstring has a prefixed,
  unique `:id:`, its `:links:` resolve, and `docs/api.md` autodocs it (else it drops out of the trace).
- `tests/test_evidence_recordings.py`: the evidence ledger cites every `tests/vectors/app/*.jsonl`
  recording, and only existing ones.
- `tests/test_e2e_patterns.py`: no `wait_for_function` with an `async` predicate in `tests/e2e`
  (the Promise is truthy, so it never waits).
- `tests/test_mermaid_syntax.py`: diagrams in the docs do not contain characters that break
  mermaid in the browser.
- `tests/test_gen_c_dict.py`, `tests/test_codec_vectors.py`: the generated C header and the golden
  vectors are fresh.
- `tests/vectors/pairing.json` (replayed by `tests/test_pairing_sm.py`): the pairing state
  machine's sequence vectors, which the firmware's C port replays too
  (`tests/firmware/test_pairing_sm_parity.py`).
- `tests/test_mock_fidelity.py`: pins the mock to behaviour observed in the vendor app's own
  traffic.

Tests that need an optional dependency skip cleanly when it is missing: Bumble for the pairing
harnesses, Playwright for `tests/e2e`, a C compiler for the parity tests.

**Coverage is a floor, not the safety net.** `tools/ci.sh cov` (the CI `test` job on 3.13) runs this
suite under `pytest-cov` and fails when `calictl/` drops below `fail_under` in `pyproject.toml`, a
ratchet: raise it when a change lifts the number, never lower it. `tools/` is reported but not gated.
A line that runs is not a line that is right: the content guards above (signal and command
coverage, codec vectors, mock fidelity) are what catch a wrong decode or a wrong frame.

## The mock unit (`tools/mock_unit.py`)

`MockCamperUnit` is the "firmware". It holds per-function decoded state and models the behaviour
reverse-engineered so far. `MockBleakClient` is a drop-in for `bleak.BleakClient` that exposes only
the surface `calictl/device.py` uses. It is seeded with **every function this van has fitted**, so
every tile and screen renders.

What it models:

- **The 1003 arm gate.** A control write is honoured only while the {term}`liveness heartbeat <Heartbeat>` is ticking.
  Without it the write is ACKed and ignored. A link with no beat for 15 s is dropped. Lighting is
  exempt, as on the van: an awake unit actuates a bare SET_BRIGHTNESS plus commit with no
  heartbeat (photon-verified).
- **The parse layer.** An out-of-range field value drops the link (`MockDisconnect`), armed or not.
  The 2-bit `3` and the wider fields' defaults are treated as "leave unchanged", as the app sends
  them.
- **Device-confirmed silent refusals.** A write is ACKed but not applied for: camping master while
  driving and a cooling-timer change while the fridge is on. The pop-top reading light (L9) stays
  off while the roof is closed; the rest of that lighting frame applies.
- **Push cadence (as captured on the real unit).** Nothing is pushed on subscribe. A {term}`state char <GATT characteristic>` is pushed
  whenever its frame changes, from a write or from the clock. The app's neutral follow-up frames
  (cooler `ff771e3e1f1f`, camping `ff`) change nothing, so they push nothing. The 1004 clock
  ticking alone is never pushed; the ignition edge is. Water pushes only on a measured change.
- **Water.** It is measured only while the van's water system is powered. With
  `set_water_power(False)`, fresh reads the 1 L sleep {term}`latch <Water latch>` (`WATER_LATCH_L`) and grey stays frozen.
  It is pushed on a measured change and never refreshed by the heartbeat. This is the latch that
  `freshness.implausible_water_drop` detects.
- **Lighting (as captured on the real unit).** SET_PROFILE and SET_BRIGHTNESS apply at once. The `0e00…`
  commit is ACKed as a no-op. A brightness frame must carry a non-zero ProfileNumber. A zone rising
  from 0 is notified as `1` and then at its level. DEFAULT (11) reports the lamp's own level
  (`LIGHT_DEFAULT_LEVEL`). A 1502 read returns the last frame the unit sent, config echoes
  included. `light_applies = False` models "ACKed and echoed, but the lamps stay dark": the write
  lands in the readback and nothing is notified.
- **Lighting configuration.** Seven {term}`favourite` slots: a save (SET_BRIGHTNESS PN 1-7, with an
  optional SET_COLOR before it) is staged until the commit and makes no live change. An activate
  (SET_PROFILE PN N) applies the stored levels, and an empty slot is ACKed and ignored. The wake-up
  config (Mode 20) and the door-contact flag (Mode 16 / PN 8) are stored and echoed on 1502.
  {term}`REQUEST_CONFIG` gets the real unit's six frames: Mode 12 (favourite bits), Mode 6 (colour), Mode
  8 (SET_DOUBLE), the door frame, the wake-up frame and Mode 24 (SYSTEM_TIME, the unit clock).
- **All lights (mock-modelled).** The app's master switch is SET_PROFILE PN 12 (`LIGHTS_ON`) / PN 0
  (`LIGHTS_OFF`) plus the commit. ON lights every equipped zone that is off at
  `control.LIGHT_ON_BRIGHTNESS` (10); a zone that is already lit keeps its level. OFF sets every
  equipped zone to 0. NOT_EQUIPPED zones (13) do not change, and the pop-top reading light (L9)
  stays off while the roof is down. The frames carry PN 12/0; the real app sends `0c10…` to the real unit. What the real unit's
  lamps do on it (a fixed level, or each lamp's last level) is not verified. The "ON lights every
  off zone at 10, a lit zone keeps its level" behaviour is the mock's model.
- **The roof SafetyCounter.** The counter is valid only while it is monotonic and still advancing.
  A restart invalidates it. A freshly validated counter withholds the motor for about 3 s
  (`ROOF_WITHHOLD_S`, semi-verified); a counter the roof page already streams has paid it before
  the press. Motion and its 1402 pushes follow the real unit as captured under the real app: an open press
  first raises the pre-open checklist (`0302`, no motion, cleared after 4 s; a fresh press within
  30 s moves), then `030c` → `230c` → `2308` → `1300` / `0300` over ~28 s open / ~23 s close of
  held travel; a release mid-travel gives `2303` → `2300`.
- **Clock-driven dynamics.** Heater and cooler countdowns and timers. Ignition sheds camping mode.
  Ignition off zeroes roll/pitch and sets `CarLevelPopUp` 1. The link drops for about a minute at
  engine crank. An unreachable unit (`drop()`/`wake()`). Several clients connect at once, as on the real
  unit; `one_slot` is an opt-in single-slot model.
- **Pairing.** `FakePairingTransport` scripts the guided-pairing wizard's happy path and
  wrong-passkey path for the web e2e. It stands in for BlueZ, so it does no radio work.

Known fidelity gaps. The mock is **wrong** or **coarser** than the van here, so don't trust a green
mock run on these points:

- **Roof motion is a model, not a measurement.** calictl has never driven the real motor. The
  withhold time, step timing and limit behaviour are parameters.
- **"Driving" is an explicit flag**, not derived: the real "vehicle is stationary" predicate is
  still unknown.
- **No link-layer behaviour**: no encryption, bonding, MTU or advertising. That lives in the fake
  peripheral below.
- Alert codes (`InfoPopUp`, `ErrorCode` and the like) change only when a test or the app-lab console
  sets them. Their real causes are not modelled.

### Running calictl against the mock

`tools/run_against_mock.py` installs the fake `bleak`, then runs the normal CLI:

```sh
python -m tools.run_against_mock set cooler power on
python -m tools.run_against_mock get cooler
CALICTL_ENABLE_WRITES=1 python -m tools.run_against_mock serve --web 8080 --interval 1 --no-influx
```

The last command runs the real daemon and web UI at `http://localhost:8080` over the mock, with
the pairing wizard on `FakePairingTransport`. This is what the GUI e2e suite launches.

## GUI end-to-end (`tests/e2e/`)

Playwright drives Chromium against that mock daemon. It checks real data readouts,
installed-gating, command feedback, the unit's state gates, roof press-and-hold → STOP, and the
pairing wizard. **Every test fails on an uncaught JS error**, and one test opens every tile.

```sh
pip install -r requirements-e2e.txt && python -m playwright install chromium
python -m pytest tests/e2e -q
```

The same mock also feeds the screenshots: `tools/ci.sh screenshots` runs `tools.ux_gallery` to
render them. On `main` the `screenshots.yml` workflow re-renders them and commits the result to the
`screenshots` branch; the docs and README reference them from there by raw URL.

## Real-unit traces (`CALICTL_BLE_TRACE` + `tools/trace_compare.py`)

This layer checks the hardware side. Run the daemon at the van with a trace file:

```sh
CALICTL_BLE_TRACE=~/ble.jsonl python3 -m calictl serve …    # + CALICTL_BLE_TRACE_HEARTBEAT=1 for 1003 beats
python3 -m tools.trace_compare ~/ble.jsonl                   # or --json
```

`calictl/trace.py` writes one JSON line per notify, read, write and link event. `trace_compare`
replays the trace through the mock and reports four things:

- state frames that do not round-trip through the dictionary (bits the unit uses that are not
  modelled);
- notification cadence per char, compared with the mock's push model;
- countdown and age rates, roof `Position` transitions, and the ignition → camping coupling;
- calictl's own frames.

A difference means the mock has a bug or you have found a new protocol fact. Don't edit the trace
to make it go away. Results are recorded in
[protocol-crosscheck-applab.md](https://ckeller42.github.io/open-california/business-logic/protocol-crosscheck-applab.html).

## Pairing harnesses

Pairing can't use the mock: it happens below GATT, in SMP and in BlueZ. So
`tools/fake_unit_peripheral.py` wraps the same `MockCamperUnit` in a **Bumble BLE peripheral**
(requirement `R_FAKE_UNIT_FIDELITY`). The peripheral:

- advertises `VWCAMPER` from a rotating private address over a fixed identity;
- pairs with LE Secure Connections passkey entry, and **displays a fresh passkey per attempt**;
- refuses new bonds while its "Gerät verbinden" screen is closed;
- serves several centrals at once and notifies every subscriber, as the real unit does with the
  phone app, {term}`buspi` and the ESP32 connected together; `one_slot` brings back the one-link model.

The same fake is used in three places.

### 1. A virtual radio, on every PR (`tests/test_pairing_link.py`)

calictl's real `PairingRunner` and state machine pair with the fake over a Bumble `LocalLink`,
through a Bumble {term}`central` (`BumbleTransport` in `tests/_bumble_link.py`). This runs in the normal
`test` job (Bumble is pinned in `requirements-dev.txt`). It takes no BlueZ and no radio.
`tests/test_fake_unit_peripheral.py` pins the fake's own contract. **What it does not cover:**
`BluezTransport` itself, because `BumbleTransport` stands in for it here.

### 2. Real BlueZ in a VM (`tests/realstack/`, CI job `pairing-real-stack`)

GitHub's runner kernel has no Bluetooth, so `tests/realstack/vm.sh` boots a guest kernel that does
(virtme-ng under KVM). Inside the VM, `in_vm.sh` loads `hci_vhci`, starts `dbus`, `bluetoothd` and
`btmon`, and runs `rig.py` (test `T_PAIRING_REALSTACK`).

A Bumble virtual controller appears to BlueZ as a new adapter. It is linked to a second Bumble
controller that hosts the fake unit. calictl's **real** `PairingRunner` and `BluezTransport` then
pair with it. The rig checks these paths:

- agent registration, scan, connect, Pair, verify and persist;
- link release at flow end;
- the stale-bond probe and removal;
- an asleep unit keeping its bond;
- `radio_busy`.

On failure it dumps the `bluetoothd` and `btmon` tails. The job is **not a required check** until it
has been reliably green.

To run it locally you need a Linux host with KVM and `sudo`. `vm.sh` is written for a
**throwaway** Ubuntu machine or VM like the GitHub runner. It rewrites a udev rule, `apt-get`
installs `bluez`, `qemu` and a generic kernel, and pip-installs the rig's dependencies for the
system `python3`. Don't run it on a workstation you care about, and don't run `in_vm.sh` directly
on a host: it starts its own system D-Bus and `bluetoothd` and mounts over `/var/lib/bluetooth`.

```sh
bash tests/realstack/vm.sh      # passes when the rig prints "ALL PASS"
```

What CI still can't show is the real unit's radio behaviour: RSSI jitter, its advertising policy,
WiFi coexistence on buspi, and other clients starving LE connects. Those need a
session at the van. See {doc}`protocol-sequences` (`S_SEQ_PAIRING`) and
{doc}`howto-pair-your-camper`.

### 3. The app lab: the real app against the fake unit

`tools/applab/` runs the vendor's **Android app** in an emulator. Its virtual Bluetooth controller
is bridged to the fake peripheral (`tools/applab/fake_unit_ble.py`, which adds the netsim
transport, a heartbeat link watchdog and address rotation). The app then shows every screen in any
state you inject through the scenario console. Its real control frames land in the fake's log, so
they can be diffed against `control.build()`.

The lab is how the mock learned the app's leave-unchanged defaults and the roof {term}`SafetyCounter`
stream. It is also how the fake's pairing behaviour is checked against the app.
It is local-only tooling: nothing from the APK or the emulator is committed. Setup: {doc}`howto-app-lab`; every detail is in
[`tools/applab/README.md`](https://github.com/ckeller42/open-california/blob/main/tools/applab/README.md).

App **captures** from the real van are a separate path. `tools/capture_diff.py` diffs an HCI
capture against a scenario in `tools/scenarios/<fn>/<case>.yaml` (see the `capture-and-diff`
skill).

## App recordings (`tests/vectors/app/`)

The app lab can **record** what the real app does. `tools/applab/walk.py <scenario>` starts the
{term}`fake unit <Mock unit>` with `FAKE_UNIT_RECORD`, walks the app through the steps in `tools/applab/scenarios.py`,
and writes `tests/vectors/app/<scenario>.jsonl`: a header line naming the app version, then every
connect, read, subscribe, write (the `1003` heartbeat included), notification and disconnect the
unit saw, in calictl's trace schema, merged with the runner's `step` events. `1002` is stored as
`<vin-hash>`; passkeys are never stored.

```sh
python3 tools/applab/walk.py cooler                         # on the lab host, lab up
python3 -m tools.capture_diff tests/vectors/app/cooler.jsonl --recording
python3 -m tools.app_parity tests/vectors/app/session.jsonl  # app / calictl / ESP lifecycle report
```

**Replay** runs in CI without an emulator: `tests/test_app_recordings.py` attributes every
non-neutral write to the step that caused it and requires `control.build` to produce the same
values on the fields the app targets. Known gaps live in `capture_diff.GAPS` and fail once calictl
closes them. **Parity report:** `tools/app_parity.py` prints the app's connection lifecycle (MTU,
subscribe order, heartbeat start and period, reads, disconnects) next to calictl's and the ESP
satellite's. It is a report, not a test: nothing asserts.

**Recorded, not generated.** There is no `--check`: a new APK version means re-recording by hand
on the lab host ({doc}`howto-app-lab`) and committing the new files, with the evidence-ledger rows that name them. The header's
`recorded_by` is the only version signal.

`tests/vectors/app/` holds 12 recordings (app 5.0.8), each named by the evidence-ledger rows
that cite it: air heater (with the permanent-heating switch), camping mode, cooler, door contact,
energy mode, the lighting favourite, profile, wake-up and zone writes, the roof hold, and the
connection session.

## C codec parity (`csrc/`)

The {term}`ESP32 satellite <Satellite>` reuses the protocol through a C port generated from the same
dictionary. The C side has the codec plus the water freshness ports (stale-latch guard and ramp debounce). Golden vectors are generated by an independent
bit slicer and proven against Python. Then `tests/test_codec_parity.py` (vectors plus a seeded
differential fuzz pass) and `tests/test_ports_parity.py` replay them through the host-compiled
`csrc/codec_cli`. The `codec-parity` job also runs `python -m tools.gen_c_dict --check` and
`python -m tools.gen_codec_vectors --check`.

See {doc}`cross-language-codec` and
[`csrc/README.md`](https://github.com/ckeller42/open-california/blob/main/csrc/README.md) for the
line protocol, the regenerate commands, and what is still parked (the postcheck port).

## ESP32 firmware: the control path's tiers

The satellite's writes are proven in a ladder, each rung closer to hardware
({doc}`firmware` has the full tier table and the requirements trace):

1. **Vectors** — `tools/gen_control_vectors.py` asks `calictl.control` (`command_precondition`,
   `build`, `preface_for`, `commit_for`) over a value grid × state variants and over every
   app-recorded action, in `device.actuate`'s write order; `tests/test_control_vectors.py` keeps
   `tests/vectors/control.json` and `csrc/control_consts.h` fresh, every recorded action of the
   five functions a vector, the frames the app's byte for byte, the roof absent; none refused but
   the time-only wake-up edit made while no config was known (`WAKEUP_UNKNOWN`), whose
   explicit `07:00 off` sibling builds the app's frame. The wake-up cases carry the page's clock
   `local_now` and the unit's latched config.
2. **Pure-C parity** — `tests/firmware/test_control_parity.py` replays every vector through the C
   twin (`control.c`) and scans the write allow-list exhaustively (exactly `1101`/`1201`/`1501`/
   `1601`/`1701` at their frame length). Runs on macOS; CI `test` + `codec-parity`.
3. **Sequencer on a scripted transport** — `tests/firmware/test_session_fake.py` (`test_control_*`):
   arming (link up + first read-all + `CODEC_ARM_DELAY_MS`), one command at a time, the follow
   delay after the ACK, an ATT error (no commit after), a link drop mid-command, a late ACK of a
   timed-out write, interleaved heartbeat/notifications, the roof refusal with no write,
   the wake-up's config latch and REQUEST_CONFIG pull, the console's clock refusal.
4. **Endpoint on a fake sequencer** — `tests/firmware/test_web_handlers.py` (every status code,
   the station-mode gate, body validation incl. `local_now`) and `test_http_core.py` (the deferred answer).
5. **Host tier, real path** — `tests/firmware/test_control_e2e.py` (Linux, CI `firmware-host-e2e`):
   `POST /api/command` → sequencer → upstream NimBLE → the Bumble fake unit; every app-recorded
   action byte-exact at the unit with the commit spacing, console `set`, the transport choke point
   probed directly, `403`/`409`/`502`, the heartbeat through commands. `test_web_e2e.py` adds the
   UI: a fridge toggle and a wake-up edit in Chromium land at the fake unit; the roof greyed. `tests/e2e/
   test_satellite.py` pins the same UI over a stub firmware on every platform (CI `gui-e2e`).
6. **CoreS3 bench** — `tools/esplab_control_walk.py` against the fake unit on a dongle, the same
   walker as rung 5: every app-recorded case byte-exact at the mock, the app's wake-up edits
   included, no `1401`, `403` over the real hotspot, the UI toggle and a wake-up card edit from
   Chromium with and without a latched config (the second as the REQUEST_CONFIG pull, then the
   frame) ([evidence ledger](https://ckeller42.github.io/open-california/business-logic/evidence-ledger.html)).
7. **The real unit** — the satellite is bonded to the real unit (from its console) and its
   cooler power, air heater, lighting, wake-up and door-contact commands land there (live-verified,
   [evidence ledger](https://ckeller42.github.io/open-california/business-logic/evidence-ledger.html)). The bytes are calictl's, and the real app's identical frames, cooler
   `State=3` included, are accepted by the real unit.

## Fake BLE sensors for the satellite (`tools/fake_sensors_ble.py`)

The satellite's sensor window (`sensors.c`) reads Govee thermometers and Victron Instant Readout
adverts. `tools/fake_sensors_ble.py` plays them from a Linux laptop's Bluetooth adapter, so a
board can be tested without the real devices:

```sh
sudo python3 tools/fake_sensors_ble.py --govee 3 --mppt --battery-monitor          # Ctrl-C stops
sudo python3 tools/fake_sensors_ble.py --govee 3 --mppt --battery-monitor --list   # addresses, ids, keys
sudo python3 tools/fake_sensors_ble.py --stop      # remove the sets a killed (-9) run left behind
```

- The Govees alternate the H5075 and H5074 layouts; each one is 1 °C warmer than the one before
  (`--temp`, `--humidity`, `--battery` set the base). The MPPT is a SmartSolar (model `0xA075`),
  the battery monitor a BMV-712 (`0xA389`) with a temperature aux input. The values drift on a
  10-minute sine and change every `--interval` seconds (10 s); each update is printed, so a value
  on the board can be matched with the one sent.
- `--list` prints the satellite's `seen` id of each address and, for a Victron, the line
  `VictronConnect would show: <key>`. Enter that key as the sensor's key in Satellite settings
  (or `POST /api/sensors {"add":<id>,"alias":"…","key":"<key>"}`). The keys are fixed test keys.
- Every fake has its own fixed static random address (`CA:FE:00:00:01:0n` the Govees, `…:02:01`
  the MPPT, `…:03:01` the battery monitor), so a sensor configured once is found again on the
  next run.
- The frame builders reproduce the decoder's test vectors byte for byte, and the drifted frames
  decode in `sensors_cli` to the printed values (`tests/firmware/test_fake_sensors_ble.py`).

Limits:

- It needs root and a Bluetooth 5 controller with LE extended advertising: one legacy,
  non-connectable advertising set per fake, at most 8, on handles `0xEF` downwards. It sends the
  HCI commands itself over a raw socket next to `bluetoothd`. A BlueZ advertisement (D-Bus or
  `btmgmt`) has no address option. By the kernel source, a non-connectable one gets a new private
  address whenever the kernel sets the instance up again (each data change), which would orphan a
  configured sensor. An
  adapter reset clears the sets; the next update sets them up again.
- A legacy advert holds 31 bytes. The MPPT's name is `SS_01` (the satellite shows the model `SS`),
  and the battery monitor has no name.
- The Victron adverts carry only the fields that the satellite decodes plus plausible
  battery-monitor extras; they are not a capture of a real device.

## The satellite bench in one command (`tools/esplab/bench.sh`)

The bench is the test board on the laptop's USB, the fake camper unit on a Pi
(`tools/applab/fake_unit_ble.py`, a transient `oc-fakeunit` unit started by `~/fakeunit.sh` there)
and the fake BLE sensors on the laptop's adapter (above).

```bash
tools/esplab/bench.sh up        # the fake unit fresh (new pairing state), the fake sensors on
tools/esplab/bench.sh status    # each part; the board's bond and WiFi from its console
tools/esplab/bench.sh down      # both off; hci0 goes back to bluetoothd on the Pi
tools/esplab/bench.sh release ~/calictl-esp/ci-<sha>-<run>   # before the board leaves the bench
```

`status` reads the fake unit's addresses live and says when the board is still bonded to it. A
board bonded to the bench cannot pair with a real unit and keeps only the bench's WiFi, so
`release` erases the **whole** flash (bond, WiFi, hub, LoRa keys: a new LoRa device needs the
remote app's "Set up LoRa" again) and flashes a build directory (`flasher_args.json`, as
`flash_ci.sh` downloads it). It asks for the board's MAC to be typed back first and checks the
clean state after the boot. If `flash.sh` fails after the erase, the board stays blank: flash it again. The board is `HIL_PORT` (or `ESP_PORT`), a `/dev/serial/by-id/usb-Espressif_...` path as for `hil.sh`; the script refuses anything else and `/dev/ttyUSB0`. Not covered: the camera feed and the Android emulator.
`tests/test_esplab_bench.py` runs the script against stubs.

## Which CI job runs what

| Workflow / job | When | Runs |
|---|---|---|
| `ci.yml` `test` | every PR and push to `main` | full pytest suite on 3.11/3.12/3.13 (unit, mock, Bumble pairing link, vector freshness, and the C parity tests since `gcc` is present; `tests/e2e` skips without Playwright), signal audit, `screens.json` freshness, import-clean |
| `ci.yml` `pre-commit` | every PR and push to `main` | `pre-commit run --all-files`: `ruff` + `ruff format`, markdownlint, gitleaks (plus a working-tree scan), whitespace/YAML checks, the vendor/MAC/VIN guard, import-clean, doc-offset, `screens.json` + codec freshness, web-UI `tsc --checkJs` + `node --check` (the calictl web UI and the ESP32 page script) |
| `ci.yml` `docs` | every PR | the `sphinx -W` site build (both builds) that `docs.yml` deploys from `main` (see {doc}`building-the-docs`) |
| `ci.yml` `changes` | every PR and push to `main` | `tools/ci_changes.py` over the PR's changed paths: one output per area (`firmware`, `host_e2e`, `gui`, `realstack`, `ios`). The jobs below marked *(filtered)* skip on a PR that touches none of their paths; a skipped required check counts as passed. A change to `ci.yml` or `tools/ci_changes.py` runs everything, a push to `main` runs every job but `docs`, `ios` only when its paths changed, and a failed `changes` job runs every filtered job |
| `ci.yml` `gui-e2e` *(filtered: `gui`)* | a PR that changes `calictl/`, `tools/`, `ui/`, `protocol/`, `firmware/web/`, `tests/e2e/`, `tests/conftest.py`, the requirements or `pyproject.toml`; every push to `main` | `tests/e2e` in Chromium over the mock daemon (4 xdist workers, each test file whole on one worker: `test_gui.py` shares one daemon) |
| `ci.yml` `codec-parity` | every PR and push to `main` | C header and vector `--check` (codec, control twin), the codec/ports parity test modules and `tests/firmware/test_control_parity.py` with `gcc` |
| `ci.yml` `firmware-host-e2e` *(filtered: `host_e2e`)* | a PR that changes `firmware/`, `csrc/`, `protocol/`, `calictl/`, `tools/`, `tests/firmware/`, `tests/vectors/`, the requirements or `pyproject.toml`; every push to `main` | `tests/firmware` in 3 groups of about equal run time (`firmware-host-e2e-split`, pytest-split over the committed `tests/firmware/.test_durations`; a test missing from it counts with the average time, so refresh it with `--store-durations` after big changes), each on its own runner with 4 xdist workers, each test file of a group whole on one worker; `firmware-host-e2e` itself only collects the three results. `firmware/host/_deps` (NimBLE, Mbed TLS) comes from the Actions cache. Locally `tools/ci.sh firmware` runs it in one go: the NimBLE-Linux host build against the Bumble fake unit — pairing, session, WiFi/web, the control path (`test_control_e2e.py`) and the live UI in Chromium (`test_web_e2e.py`) |
| `ci.yml` `firmware-build` / `firmware-qemu` *(filtered: `firmware`)* | a PR that changes `firmware/`, `csrc/`, `protocol/`, `tools/check_fw_build.py` or the QEMU test; every push to `main` | the release esp32s3 image compile-only (artifact with `flasher_args.json`) / the QEMU variant booted in Espressif's QEMU (boot, NVS, OTA, the flash log). Both compile through ccache (`CCACHE_COMPILERCHECK=content`); a PR starts from the newest cache, while the release build of a push to `main` compiles from scratch and only saves its cache |
| `ci.yml` `firmware-sim` *(filtered: `firmware`)* | as `firmware-build` | coresim's own tests (`sim/tests`), then `test_lora_esp_sim.py` and `test_lora_scenarios.py`: `lora_esp.c` and the display's AXP2101 read against the fake RAK3172, AW9523 and AXP2101; fails on a skip |
| `ci.yml` `ios` | a PR that changes `ios/`, `Package.swift`, the C sources the Swift package links, `tests/vectors/`, `calictl/webui/semantics*.js`, `tools/swift_needs.py` or `ci.yml` (`changes` decides), and a push to `main` with such a change | on the `xcode-27` image with Xcode 27.2: `gen_c_dict --check`, `swift test` (plain, ASan, UBSan), the app's unit, snapshot and UI tests on the iPhone 17 simulator (iOS 27.0), then SwiftLint and swift-format (also after a failed test); not a required check |
| `ci.yml` `coverage-badge` | push to `main` only | the coverage badge JSON, committed to the `badges` branch |
| `ci.yml` `firmware-release` | push to `main` only | uploads the built firmware (`cali_fw.bin`, `manifest.json`, the first-flash `cali_fw_full.bin`) to the `esp-latest` prerelease |
| `ci.yml` `pairing-real-stack` *(filtered: `realstack`)* | a PR that changes `calictl/` (not `calictl/webui/`), `tools/`, `protocol/` or `tests/realstack/`; every push to `main` | `tests/realstack/vm.sh` (real BlueZ in a VM); not a required check, and `continue-on-error`: the runner image has no Bluetooth kernel module for the VM, so it fails without making the run red |
| `ci.yml` `ci-ok` | every PR and push to `main` | the gate: fails when a job it needs failed or was cancelled; a job skipped by its filter or by a main-only condition counts as passed. It needs every job above except `pairing-real-stack` and `ios` |
| `ci.yml` `no-vendor-material` | every PR and push to `main` | no APK/decompile/manual/vendor binaries, no real vehicle MAC, no VIN in any tracked file |
| `ci.yml` `install-script` | every PR and push to `main` | `sh -n` + `shellcheck install.sh` |
| `docs.yml` | push to `main` (docs/code paths) only | `sphinx -W` site build + GitHub Pages deploy (see {doc}`building-the-docs`) |
| `docs-touched.yml` | every PR (also when its description is edited) | a PR that changes `calictl/`, `firmware/components/` or `csrc/` also changes the docs, or says why not (`tools/docs_touched.py`) |
| `esp-stable.yml` | manual (`tools/esplab/promote_stable.sh`) | republishes a soaked `esp-latest` build as the `esp-stable` release |
| `screenshots.yml` | push to `main` (web UI / mock paths) only | re-render the web-UI shots over the mock and commit them to the `screenshots` branch (docs + README link them from there) |

### A pull request from commit to merge

```{req} A pull request merges only through the ci-ok gate
:id: R_CI_GATE
:tags: ci

The fast git hooks run on every commit, the slow ones (`pytest`, the full gitleaks scan,
`audit-signals`) on every push. On a pull request, `ci.yml` runs its jobs, the heavy ones only when
`tools/ci_changes.py` says their area changed, and the job `ci-ok` fails when a job it needs failed
or was cancelled; a job its filter skipped counts as passed, and `pairing-real-stack` and `ios` are
not needed. `docs-touched.yml` checks that a runtime change ships with docs. A push to `main` runs every
job but `docs` (a pull-request job; `docs.yml` builds and deploys the site on a push that changes docs paths), and `ios` only when `ios/`
or another of its paths changed; only there run `firmware-release` and `coverage-badge`.

Proposed with the diagram work; needs owner review.
```

`````{spec} A pull request from commit to merge
:id: S_DEV_PR_SEQ
:links: R_CI_GATE, R_DOCS_TOUCHED, R_DIAGRAMS_LINKED

```mermaid
sequenceDiagram
actor D as Developer
participant H as git hooks (pre-commit)
participant GH as GitHub
participant CI as ci.yml
participant DT as docs-touched.yml
participant R as Review bots
D->>H: git commit
H->>H: commit stage: whitespace, gitleaks (staged), ruff, markdownlint, needs-trace, web-fresh, codec-fresh, mypy ...
D->>H: git push
H->>H: pre-push stage: gitleaks (all), pytest, audit-signals
H->>GH: push the branch, open the PR
GH->>CI: pull_request
CI->>CI: changes: tools/ci_changes.py, one output per area
par always
  CI->>CI: test, pre-commit, no-vendor-material, install-script, docs (pull requests only), codec-parity
and when the area changed
  CI->>CI: gui-e2e, firmware-host-e2e-split, firmware-host-e2e, firmware-build, firmware-qemu, firmware-sim
and not required by ci-ok
  CI->>CI: pairing-real-stack (continue-on-error), ios (when ios/ changed)
end
CI->>CI: ci-ok: fails on a needed job failed or cancelled, skipped counts as passed
GH->>DT: pull_request (also on an edited description)
DT->>DT: tools/docs_touched.py: runtime change without docs and without "Docs: n/a"
GH->>R: Claude review (claude-code-review.yml), CodeRabbit (.coderabbit.yaml)
R-->>GH: review comments
Note over GH: the branch ruleset requires ci-ok, docs-touched and CodeRabbit
D->>GH: merge
GH->>CI: push to main: every job but docs, ios only when ios/ changed, plus firmware-release and coverage-badge
```
`````

Source: `.pre-commit-config.yaml` (`default_stages: [pre-commit]`, the `pre-push` hooks),
`.github/workflows/ci.yml` (`changes`, each job's `if:`, `ci-ok`'s `needs` and its `case`),
`.github/workflows/docs-touched.yml`, `.github/workflows/claude-code-review.yml`, `.coderabbit.yaml`.
