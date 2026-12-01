# iOS app

```{caution}
**Experimental — under active development.** The iOS app is not released. Its screens, wording and
requirements can still change. Phase 1 is built (below), but treat the app as a work in progress.
```

A native iPhone app talks **directly to the {term}`camper unit` over Bluetooth**, looks like a
real iOS app, and takes voice commands through Siri and Shortcuts ({term}`App Intents`). Voice
control is what it adds over the vendor app. A user installs it and pairs it with the camper, with no
extra hardware. A user who later wants remote access (internet, later LoRa) and data while nobody
is at the van adds the {term}`satellite`. The app then finds the satellite and sets it up.

This page collects the owner's requirements and the architecture decisions for the app. Phase 1
is built: its requirements are `implemented`, each with its code and tests (the trace at the end of
the page). The phase-2 requirements are `open`, and so is `R_IOS_LOOK`: the unit reports no outside
temperature, so the cockpit shows fresh water and solar only.

## Screens

These screens come from the app in the iOS Simulator against the **mock unit** (the test fixtures —
no real vehicle, no real identifiers). Regenerate them with `tools/ios_gallery.sh`, which renders
them from `ios/AppTests/DocsGallery.swift`.

```{figure} https://raw.githubusercontent.com/ckeller42/open-california/screenshots/docs/screenshots/ios/cockpit.png
:alt: The cockpit screen with the second battery, fresh water and function tiles
:width: 260px

The cockpit: the second battery, fresh water, and a tile for each function the van has.
```

```{figure} https://raw.githubusercontent.com/ckeller42/open-california/screenshots/docs/screenshots/ios/energy.png
:alt: The energy screen
:width: 260px

Energy: the batteries and chargers the unit reports, in the web UI's order.
```

```{figure} https://raw.githubusercontent.com/ckeller42/open-california/screenshots/docs/screenshots/ios/water.png
:alt: The water screen
:width: 260px

Water: the fresh and waste tanks, with a held reading shown as measured, never as live.
```

```{figure} https://raw.githubusercontent.com/ckeller42/open-california/screenshots/docs/screenshots/ios/lighting.png
:alt: The lighting screen
:width: 260px

Lighting: all lights, the favourites, and a brightness slider per lamp.
```

```{figure} https://raw.githubusercontent.com/ckeller42/open-california/screenshots/docs/screenshots/ios/air-heater.png
:alt: The air-heater screen
:width: 260px

Air heater: the status, immediate heating, the run time and level the unit will use, and the
departure timer (a start time, armed and stopped from here).
```

```{figure} https://raw.githubusercontent.com/ckeller42/open-california/screenshots/docs/screenshots/ios/setup.png
:alt: The setup screen, including the unit-alerts toggle
:width: 260px

Setup: the camper-unit status, pairing, the Bluetooth trace, and the **unit-alerts** switch that
turns on local notifications (`R_IOS_ALERTS`).
```

```{figure} https://raw.githubusercontent.com/ckeller42/open-california/screenshots/docs/screenshots/ios/cockpit-faults.png
:alt: The cockpit with the unit's fault cards
:width: 260px

When the unit reports a problem, the app shows it — and, with unit alerts on, posts a local
notification for the same fault.
```

## Phases

1. **Bluetooth app.** Direct link to the unit. Status and controls for everything this van has,
   except the pop-top roof, plus Siri and Shortcuts.
2. **Satellite upgrade.** Set up a freshly flashed satellite by QR code. From then on the app
   picks the best path by itself: Bluetooth near the van, the satellite over the van WiFi or
   {term}`Tailscale` (later LoRa) far away.
3. **Later.** The pop-top roof (after its live test at the van), widgets, and distribution beyond
   the owner's iPhone.

## Requirements

### Connection and pairing

```{req} Direct Bluetooth link to the unit
:id: R_IOS_BLE_DIRECT
:status: implemented
:tags: ios

The app connects to the camper unit directly over Bluetooth Low Energy ({term}`CoreBluetooth`). It needs
no satellite, no Pi and no network for any phase-1 function. On each link it reads `1004` first, then
subscribes to and reads only the functions of the unit's vehicle variant (`CarVariant`), in one fixed
order (`general` first, then by name), as the vendor app and the satellite do; without a `1004` frame
it takes every function. The gate is the satellite's own C function (`cali_variant_has`).
```

```{req} Guided first pairing
:id: R_IOS_PAIRING
:status: implemented
:tags: ios

The app guides the first pairing: it tells the user to start pairing on the camper panel and to
type the 6-digit passkey from the camper screen into the iOS pairing dialog. On a stale bond it
guides the user to *Settings → Bluetooth → Forget This Device* and back. An iPhone that is already
paired with the camper (for example through the vendor app) needs no new pairing; both apps share
the bond. The real camper always asks for a passkey when it pairs; a pairing prompt without a code
is not the camper and is cancelled. *Cancel* during the search stops the scan at once, so a new search can start right away.
(iOS runs the pairing and owns the bond; an app cannot delete a bond itself.)
*Forget this camper unit…* on the Setup tab clears only the app's own data (the unit, its last values and the link) and shows the same Settings steps, because iOS removes the bond only in *Settings → Bluetooth*; pairing again with the same unit then ends as already paired.
```

```{req} Protocol version 2 only
:id: R_IOS_V2_ONLY
:status: implemented
:tags: ios

The app reads the unit's CommunicationVersion. It supports version 2. On any other version it
shows "This camper unit is not supported yet" and sends no control write. It never writes the
version-3 characteristics `1603` or `F002`.
```

```{req} Respect the power-save hang-up
:id: R_IOS_POWER_SAVE
:status: implemented
:tags: ios

When the unit ends the link itself while camping mode is off and no shore power feeds it (the
{term}`power-save hang-up <Power-save hang-up>`), the app does not redial in a loop. It behaves
like the satellite's {term}`power-save rest <Power-save rest>`: a user action or a Siri command
starts a new connect.
```

```{req} Link held in the background while camping
:id: R_IOS_BACKGROUND_LINK
:status: implemented
:tags: ios

While camping mode is on, the app keeps the Bluetooth link open in the background (iOS
`bluetooth-central` background mode with state restoration). A command over the open link
reaches the unit in well under one second. When the iPhone leaves range, iOS reconnects by
itself when it comes back.
```

```{req} Local notifications for unit alerts
:id: R_IOS_ALERTS
:status: implemented
:tags: ios

When the user turns on unit alerts in Setup, the app posts a local notification the first time the
camper unit reports a problem — an energy or battery fault, a fresh- or waste-water alert, a cooler
fault, or an air-heater error — with the text the function's own screen shows. Each alert posts once
when it appears and not again while it stays; when it clears, the app removes its notification
(delivered or pending); an alert that clears and returns posts again. The app
asks for notification permission when the switch goes on and returns the switch to off if permission
is refused. In the background the notification rides the Bluetooth link the app holds while camping
mode is on (see R_IOS_BACKGROUND_LINK). The app invents no alert of its own, so there is no
battery-level threshold: it notifies only what the unit itself flags.
```

### Functions

```{req} Phase-1 functions
:id: R_IOS_FUNCTIONS
:status: implemented
:tags: ios

The app shows the unit's status (batteries, energy, water, temperatures, vehicle) and controls
camping mode (master, lights, rear USB), lighting (on/off, zones, favourites, the wake-up light and
the sliding-door light), the cooler, the air heater and the energy mode, plus a device-status
screen. It shows the same verified fields, with the same labels and units, as the web UI.

The cooler and air-heater timers match the web UI's controls. The cooler, while the box is on,
takes the automatic quiet-mode schedule (a start and an end hour); while the box is off, it takes a
cooling start time and a start/cancel pair. The air heater takes a departure start time (locked
while the timer is armed) and a start/stop pair; arming asks the fuel-burner question first. The
cooler's timer controls each carry the "not verified on the van" prompt. The gates only mirror the
server's `command_precondition`, which is the control that actually refuses.

The wake-up light card sends the whole config with each change, as the VW app does. The time goes
out only when the user taps OK in the time sheet, so turning the wheel sends nothing. While the
unit has not reported its wake-up config, only the time is live: it goes out alone, and the app
pulls the unit's config before it plans the frame. A wake-up change counts as applied only when
the unit's Mode-20 report shows the sent values.
```

```{req} No pop-top roof in phase 1
:id: R_IOS_NO_ROOF
:status: implemented
:tags: ios

Phase 1 has no roof control. Roof control comes after the roof is live-verified at the van.
```

```{req} Show only fitted equipment
:id: R_IOS_INSTALLED
:status: implemented
:tags: ios

The app shows a function only when the unit reports it as installed. It shows no "not installed"
rows or tiles.
```

```{req} Honest feedback
:id: R_IOS_HONEST
:status: implemented
:tags: ios

The app reports a change as applied only from the unit's truthful feedback. A write-through echo
of the state characteristic is never proof. When the unit cannot be reached, the app says so.
```

```{req} No VIN
:id: R_IOS_NO_VIN
:status: implemented
:tags: ios

The app never reads, shows, stores or sends the vehicle identification number.
```

### Siri and Shortcuts

```{req} Voice and Shortcuts actions
:id: R_IOS_SIRI
:status: implemented
:tags: ios

Siri and the Shortcuts app offer: camping mode on/off, lights on/off, light favourite A–D, and the
cooler on/off. The phrases exist in German and English.
```

```{req} No air heater by voice
:id: R_IOS_SIRI_NO_HEATER
:status: implemented
:tags: ios

Siri and Shortcuts offer no air-heater action. The fuel burner is switched only by a tap in the
app, under the app's heater gates, so a voice flow cannot cause short cycles.
```

```{req} Siri answers what really happened
:id: R_IOS_SIRI_HONEST
:status: implemented
:tags: ios

Siri confirms a command only when the unit confirmed it. Without an open link a command connects
first and takes a few seconds. When the van is out of reach, or the unit has just ended a link in
power-save, Siri says so ("try again in a few seconds") instead of failing silently.
```

### Look

```{req} Van-cockpit look
:id: R_IOS_LOOK
:status: open
:tags: ios

The start screen is a "cockpit": the second-battery level as a large ring, three small values
(fresh water, outside temperature, solar) and large buttons for camping mode, lights, cooler and
air heater, with tabs Cockpit / Energy / Water / Setup. Icons are {term}`SF Symbols`, never emoji.
Amber marks light, green marks "on". The app follows the iPhone's light and dark mode. The app icon
is the web app's icon (`calictl/webui/icon-master.png`), built for iOS by `tools/make_pwa_icons.py`.
```

```{req} German and English
:id: R_IOS_I18N
:status: implemented
:tags: ios

Every text exists in English and German and uses the unit's own vocabulary (for example
{term}`Flüstermodus`, {term}`Sofortheizen`).
```

### Satellite upgrade (phase 2)

```{req} Satellite over its web API
:id: R_IOS_SATELLITE
:status: open
:tags: ios

The app finds a satellite on the local network by {term}`mDNS` and talks to it over the same HTTP API as
the web UI (`/api/state`, `/api/command`, …). It picks the path in this order: Bluetooth when the
unit is in range, the satellite on the van WiFi, the satellite over Tailscale. Siri uses the same
order.
```

```{req} Set up a satellite by QR code
:id: R_IOS_QR_SETUP
:status: open
:tags: ios

A freshly flashed satellite shows a QR code on its screen. The user scans it with the app. The app
joins the satellite's first-time-setup WiFi hotspot and guides the WiFi setup, the camper pairing
and the sensors over it. With the free Apple account ({need}`AD_IOS_FREE_ACCOUNT`) the iPhone
camera joins the hotspot from the QR code and the app takes over once the iPhone is on it. The QR
code carries no long-lived secret: only the device id, the setup hotspot (the standard `WIFI:` form
with a one-time password) and the device's pairing endpoint. The satellite makes a new hotspot
password each time it opens the setup hotspot and drops it when it leaves setup mode.
```

```{req} Secrets only after a pairing code
:id: R_IOS_DEVICE_SECRETS
:status: open
:tags: ios

A device hands over its secrets (for example the keys for a LoRa network server) only after the
user enters the 6-digit code that the device shows on its screen for a short time. The device sends
them once; wrong codes and the timeout close the window. The app keeps the secrets in the iOS
{term}`Keychain`. A setup link or QR code never overwrites stored secrets; only a new pairing does.
```

### Testing

```{req} Tested in tiers
:id: R_IOS_TESTED
:status: implemented
:tags: ios

The app is tested in tiers: the shared C core's existing tests; Swift unit tests for the bridge,
state decoding against the golden vectors, control frames against the control vectors, the
power-save rules against a fake transport and the Siri action resolution; UI and snapshot tests in
the simulator over a fake transport in light and dark; a real iPhone against the fake unit
peripheral; the van with an owner checklist; and a manual Siri checklist in both languages.
```

{doc}`ios-development-setup` has the commands for the automated tiers; CI runs them in the `ios`
job. The two manual tiers have their own checklists: {doc}`ios-app-radio-checklist` (a real
iPhone against the fake unit peripheral and the van) and {doc}`ios-app-siri-checklist` (Siri in
English and German).

The simulator has no Bluetooth, so the UI tests in CI run over the fake transport. The fake answers
a few exact control frames of the cooler with the state frame that `tools/mock_unit.py` sends for
them. One UI test turns the cooler on, sets level 5 and picks the quiet mode "Manual", and waits
each time until the control shows the unit's answer. A wrong frame gets no answer, so the test
also checks the bytes the app sends.

```{decision} A reply table, not a second unit model
:id: AD_IOS_FAKE_REPLIES
:status: accepted
:tags: ios
:links: R_IOS_TESTED

The fake transport answers a short table of exact frames instead of modelling the unit in Swift.
A Swift unit model would be a third copy of the behaviour in `tools/mock_unit.py` and the C core,
and it could drift from them. The web UI's end-to-end tests run against `tools/mock_unit.py`
itself.
```

The app can record its Bluetooth traffic in the format of `calictl`'s BLE trace, so
`python3 -m tools.trace_compare` replays an iPhone session like a trace from buspi.

## State machines

`````{spec} The pairing guide's steps
:id: S_IOS_PAIRING_GUIDE_STATES
:links: R_IOS_PAIRING

```mermaid
stateDiagram-v2
  [*] --> openPanel
  openPanel --> collapsed : bond paired
  openPanel --> forgetDevice : bond stale
  collapsed --> openPanel : Pair again
  openPanel --> searching : I'm on that screen, Search
  searching --> openPanel : Cancel, the transport ends the scan at once
  searching --> pick : units found
  searching --> noUnit : Bluetooth off or denied, no unit, a scan already runs
  pick --> connecting : the user picks a unit
  connecting --> typeCode : link pairing, iOS shows its dialog
  connecting --> done : paired, or paired already
  typeCode --> done : paired
  connecting --> failed : no answer, wrong code, dialog cancelled
  typeCode --> failed : no answer, wrong code, dialog cancelled
  typeCode --> forgetDevice : asks for pairing a second time
  connecting --> noUnit : Bluetooth not available
  connecting --> openPanel : Cancel (or collapsed when paired), pairing cancelled
  typeCode --> openPanel : Cancel (or collapsed when paired), pairing cancelled
  done --> collapsed : Close
  failed --> openPanel : Try again
  noUnit --> openPanel : Close
  collapsed --> forgotten : Forget this camper unit
  forgotten --> openPanel : Close
```
`````

Source: `ios/App/Screens/PairingGuideView.swift: PairingGuide` (`bond()`, `search()`, `found()`,
`picked()`, `link()`, `finished()`, `cancel()`, `forget()`) and the view's `search()`, `pick()`,
`cancel()`. A `gen` counter drops the answer of a step that was left. Invariants: the app never picks
a unit by itself; the second "asks for pairing" answer shows the Settings help.

`````{spec} The session's link state
:id: S_IOS_LINK_STATES
:links: R_IOS_BLE_DIRECT, R_IOS_POWER_SAVE, R_IOS_BACKGROUND_LINK

```mermaid
stateDiagram-v2
  [*] --> off
  off --> connecting : a command, Connect, a read, Siri
  unreachable --> connecting : a redial after the backoff, or a user action
  rest --> connecting : a user action or Siri after the cooldown
  connecting --> pairing : iOS shows its pairing dialog
  connecting --> up : encrypted
  pairing --> up : encrypted
  connecting --> unreachable : no answer, Bluetooth off, asks for pairing, not paired
  pairing --> unreachable : no answer, asks for pairing
  up --> rest : the unit hangs up, camping off, no shore power, ignition off, no command
  up --> unreachable : link lost while camping holds it, the unit hangs up, or a command runs (Reconnecting)
  up --> off : the app ended the link
  up --> unreachable : link lost otherwise, with the drop reason
  up --> connecting : a first pairing ends this link for its own
```
`````

Source: `ios/CaliKit/Sources/CaliBLE/CamperSession.swift: handle()`, `lost()`, `bringUp()`,
`pairUp()`, `scheduleReconnect()`, `redial()`, `dropLink()`, `forgetUnit()`; the states are
`CamperState.swift: LinkState`. The rest conditions are `restConditions` (session.c's).

`````{spec} The CoreBluetooth transport phase
:id: S_IOS_BLE_PHASE_STATES
:links: R_IOS_BLE_DIRECT, R_IOS_PAIRING

```mermaid
stateDiagram-v2
  [*] --> idle
  idle --> waitingForPower : connect, Bluetooth not on
  waitingForPower --> idle : Bluetooth on, connect again
  idle --> connecting : connect, the saved or picked unit retrieved
  %% NOTE: central.connect has no timeout of its own, the session deadline is meant to end it (not traced)
  connecting --> discovering : didConnect
  connecting --> idle : didFailToConnect, or stop
  discovering --> probing : services and chars found, 1004 present
  discovering --> idle : discovery fails or no 1004, disconnect
  probing --> probing : read 1004 needs pairing, iOS dialog, read again in 1 s
  probing --> up : 1004 read, the policy accepts the peer
  probing --> idle : rejected or a read error, disconnect
  up --> idle : didDisconnect
  discovering --> waitingForPower : Bluetooth resets
  probing --> waitingForPower : Bluetooth resets
  up --> waitingForPower : Bluetooth resets
```
`````

Source: `ios/CaliKit/Sources/CaliBLE/CoreBluetoothTransport.swift: startConnect()`, `open()`,
`linkOpened()`, `stop()`, `tearDown()`, `fail()`, `linkUp()`, the `CBCentralManagerDelegate` and
`CBPeripheralDelegate` methods, and `willRestoreState` (a restored link starts in `connecting`).
Invariants: nothing reaches the session before the authenticated `1004` read (`.encrypted` only in
`up`); a pick never waits for Bluetooth.

## Architecture decisions

```{decision} Bluetooth first, satellite as the upgrade
:id: AD_IOS_BLE_FIRST
:status: accepted
:tags: ios
:links: R_IOS_BLE_DIRECT, R_IOS_SATELLITE

The first version needs only the iPhone and the camper. The satellite is an optional upgrade
for remote access. The roof and a full replacement of the vendor app come last.
```

```{decision} Reuse the satellite's C core
:id: AD_IOS_REUSE_C
:status: accepted
:tags: ios
:links: R_IOS_BLE_DIRECT, R_IOS_TESTED

The app links the satellite's portable C code (`cali_core`) through a Swift package C target for
the codec, the control frames and the state decoding. So there is one protocol implementation for
the satellite and the app, tested by the same golden vectors. The session, power-save and pairing
flow are Swift code against CoreBluetooth, because iOS runs pairing and owns the bonds itself.
That code is tested against the same parity rules as the C session.
```

```{decision} The bond belongs to the iPhone, shared with the vendor app
:id: AD_IOS_SHARED_BOND
:status: accepted
:tags: ios
:links: R_IOS_PAIRING

iOS keeps one bond per accessory for the whole phone, so the app and the vendor app work in
parallel on the same iPhone. The app adopts a camper during the user-started setup in two cases:
it sees the pairing happen (the first read of a protected characteristic is refused, iOS asks for
the passkey, the read then succeeds), or the iPhone is already paired with the camper and the read
succeeds at once. The app never adopts a device in the background and never switches silently to
another one.

Known risk: iOS does not tell an app whether a link is encrypted. In the second case a nearby
look-alike device that serves the data without encryption could be adopted, if the user picks it
from the list during the first setup. The setup lists every candidate with its signal strength,
and the real camper is the one the user is standing next to.
```

```{decision} SwiftUI, iOS 17 or later
:id: AD_IOS_SWIFTUI
:status: accepted
:tags: ios
:links: R_IOS_LOOK

The app is written in {term}`SwiftUI` with Swift strict concurrency and targets iOS 17 or later (App
Intents with App Shortcuts, {term}`Observation`).
```

```{decision} The app lives in this repository
:id: AD_IOS_SAME_REPO
:status: accepted
:tags: ios
:links: R_IOS_TESTED

The Xcode project lives under `ios/` in this repository, so one change can update the protocol,
the satellite and the app together, and CI tests them together. Personal signing data (team ID,
bundle-ID prefix) stays in a gitignored local configuration file. Certificates and provisioning
profiles are never committed.
```

```{decision} The web UI's control types
:id: AD_IOS_CONTROL_KINDS
:status: accepted
:tags: ios
:links: R_IOS_FUNCTIONS, R_IOS_LOOK

Each control uses the type that the web UI gives it (`kind` in `FEATURES`, and its lamp and
wake-up rows), and so the type that the VW app uses. A value on a scale is a slider: lamp
brightness, wake-up brightness, cooling level, heating temperature and run time. An on/off is a
switch. A drag sends one command when the finger lifts, as the web UI's `change` event does. A
VoiceOver step sends at once. Until the command ends, the thumb stays where the user left it, and
then it shows the value that the unit reports.
```

```{decision} Same HTTP API for the satellite path
:id: AD_IOS_HTTP_API
:status: accepted
:tags: ios
:links: R_IOS_SATELLITE

The app uses the satellite's existing HTTP API, the one the web UI uses. No second protocol. The
satellite gets a dedicated mDNS service type so the app can tell it apart from other web devices.
The app's API types follow a checked API description, and a contract test runs the app's client
against the satellite's host build.
```

```{decision} The satellite is the only extra hardware
:id: AD_IOS_ESP_ONLY
:status: accepted
:tags: ios
:links: R_IOS_SATELLITE

The app's remote path targets the satellite only. The Raspberry Pi serves as a development and
test counterpart, not as a product path.
```

```{decision} Prototype on a free developer account
:id: AD_IOS_FREE_ACCOUNT
:status: accepted
:tags: ios
:links: R_IOS_QR_SETUP

The prototype runs as a development build on the owner's iPhone with a free Apple account: it is
re-installed every 7 days. App Intents and the Bluetooth background mode work without a paid
account. Widgets (App Groups) and joining a WiFi from the app ({term}`Hotspot Configuration`) need the paid
account and come with it. Until then the setup QR code uses the standard `WIFI:` format, so the
iPhone camera can join the satellite's hotspot.
```

```{decision} Requirement tags in Swift doc comments
:id: AD_IOS_TRACE
:status: accepted
:tags: ios
:links: R_IOS_TESTED

Swift code names the requirements it implements in its doc comment with a `- Requirement:` line,
and each test names itself and what it verifies with `- Test:` and `- Verifies:` lines. Xcode shows
them in Quick Help. A repository tool reads the Swift sources and writes a needs file that the docs
build imports, so every `R_IOS_*` requirement links to its code and tests, with a link to the
source line. A guard test fails on an unknown requirement id. (The general code-linking extension
for sphinx-needs does not parse Swift.)

    /// Sends the camping-mode command over the best path.
    /// - Requirement: R_IOS_SIRI, R_IOS_SIRI_HONEST
    struct SetCampingModeIntent: AppIntent { … }

    /// - Test: T_IOS_SIRI_CAMPING
    /// - Verifies: R_IOS_SIRI
    @Test func campingPhraseResolvesToMasterOn() { … }
```

```{decision} Siri works on a locked iPhone
:id: AD_IOS_SIRI_LOCKED
:status: accepted
:tags: ios
:links: R_IOS_SIRI

The four voice commands (camping mode, lighting, light favourite, cooler) run on a locked iPhone
without Face ID. Voice control at the van is the purpose of the app, and each of these actions is
harmless and easy to undo. The accepted risk: anyone who can speak to the locked iPhone can
trigger them. Siri's voice recognition is not a security barrier. The air heater has no voice
command ({need}`R_IOS_SIRI_NO_HEATER`).
```

## Code and tests

The tables list the Swift code and the Swift tests that trace to the requirements above. The
docs build generates them from the `- Requirement:` and `- Test:` tags (see
{need}`AD_IOS_TRACE`); each row links to its source line.

```{needimport} _build/ios-needs.json
:tags: ios
```

```{needtable}
:types: impl
:tags: ios
:columns: id, title, links
:style: table
```

```{needtable}
:types: test
:tags: ios
:columns: id, links, source
:style: table
```

## Verified early

These points decide the shape of phase 1 and are checked on the real radio before anything else:

- A control write from the iPhone while the satellite holds its own link and runs its own `1003`
  heartbeat.
- That iOS answers the unit's ATT MTU request (the unit drops a central after 30 s without an
  answer).
- That App Intents and the Bluetooth background mode work on the free account.
