# Glossary

The terms the documentation uses, with the camper unit's own vocabulary. This page is the only
glossary in the docs; every term is also listed in the {ref}`genindex`. Elsewhere in the docs a
term links back here (`{term}` in Markdown, `:term:` in reStructuredText). Pages under
`business-logic/` are the separately published RE lab notes.

```{glossary}
:sorted:

Unit
Camper unit
  The VW California T7 camper control unit that speaks BLE.

buspi
  The Raspberry Pi that runs calictl and the other readers in the van.

LoRaWAN
  A long-range, low-power radio network protocol. The satellite's experimental LoRa module sends the
  van's energy picture through The Things Network's gateways to The Things Stack (`R_FW_LORA`); a
  few dozen bytes every 11 minutes (SF7) to every 4.8 hours (SF12), within a daily airtime budget. See {doc}`firmware`
  ("LoRaWAN telemetry").

Flash log
  The satellite's log in its own flash, while no SD card is usable: the same records as the SD log, in
  the LittleFS partition `log` (`R_FW_FLASH_LOG`). Only a USB flash adds the partition; a satellite
  updated only over WiFi shows the state `none`. See {doc}`firmware` ("Flash log").

Storage Integration
  The Things Stack's built-in store of a device's uplink messages, with the decoded payload; an app
  reads them back over its HTTP API. The phone reads the satellite's LoRa telemetry from it. See {doc}`firmware`
  ("LoRaWAN telemetry").

GPIO
  A general-purpose input/output pin. On the Raspberry Pi header, GPIO3 (pin 5) wakes a halted Pi
  and GPIO17 (pin 11) is the satellite's shutdown line.

EEPROM
  The Raspberry Pi 4 bootloader's settings store (`rpi-eeprom-config`); `WAKE_ON_GPIO=1` with
  `POWER_OFF_ON_HALT=0` keeps a halted Pi wakeable through GPIO3.

DMA bounce buffer
  A temporary copy in internal RAM that a hardware block such as the ESP32-S3's AES unit reads
  from or writes to, because its DMA cannot use the data where it lies (in PSRAM). The driver
  allocates it per operation, so it fails when the internal heap has no free block of that size.

gpio-shutdown
  The Raspberry Pi device-tree overlay that turns a GPIO pulled low into a power-key press, so
  logind shuts the Pi down cleanly.

logind
  systemd's login manager; it acts on the power key (`HandlePowerKey`, default `poweroff`).

pinctrl
  The Raspberry Pi tool that reads or sets a GPIO's state (`pinctrl get 17`).

Active scan
  A WiFi scan that sends probe requests on each channel and waits a short, fixed time for answers.

Passive scan
  A WiFi scan that only listens for access-point beacons on each channel, so it stays longer per channel.

Per-channel dwell
  How long a WiFi scan stays on one channel before moving on.

Dictionary
  `protocol/dictionary.yaml`, the extracted map of frame fields.

Catalog
Signal catalog
  `protocol/signals.yaml`, the surface or omit decision per field.

Function
  One of the unit's 14 feature areas such as cooler, camping mode, lighting, air heater, water,
  energy or roof. Each has a state characteristic; most also have a control characteristic.

GATT characteristic
GATT char
State char
Control char
  A BLE attribute, named by its short id (`1102`, `1003` …). Each function has a state char
  (telemetry, read or notify) and a control char (write). See {doc}`protocol`.

1003 heartbeat
Heartbeat
Arm
Armed
  The +1 liveness counter (4-byte big-endian) on char `1003`, about every 0.6 s. A control write
  is accepted only while it ticks. See {doc}`protocol-sequences`.

BLE mode
Hold mode
BLE quiet mode
Off mode
  The satellite's BLE link mode: `hold` keeps the link and the 1003 heartbeat; `quiet` keeps the
  link, with the heartbeat only during a read-all or a command; `off` keeps no link and does not
  reconnect. Not the cooler's {term}`Quiet mode`. See {doc}`firmware` ("BLE modes").

Probe
BLE probe
  One fresh read-all on request (connecting first when `off`), then back to the {term}`BLE mode`;
  the power experiment takes one at the end of each phase. See {doc}`firmware` ("BLE modes").

Sleep indicator
Unit advert sighting
  Whether the satellite's sensor scan windows still see the bonded unit's own advert (matched by
  address, never logged): gone for 3 windows with the link down = the unit is likely asleep; back in
  `quiet`/`off` then = it woke (door, ignition). Needs `sensors on`. See {doc}`firmware` (`R_FW_BLE_EXP`).

Latch
Latched
  The load holds after the heartbeat stops. Arming is one-shot, not a dead-man switch.

Full-packet
  A control frame that resends every field, with unchanged fields set to the leave-unchanged
  sentinel.

Leave-unchanged sentinel
Sentinel
  The value a full-packet frame writes for a field it does not change, usually `3` for a 2-bit
  field. Per field in {doc}`protocol/frame-layouts`.

Neutral re-write
Neutral frame
  The frame the app sends 500 ms after a command, with every field at its sentinel (cooler
  `ff771e3e1f1f`). The unit accepts it; calictl sends none, except the lighting flush.
  See {doc}`protocol-sequences` ("Cooler command — the app's frame").

Readback echo
  The state characteristic returning the value just written. It is not evidence that the load
  acted.

Mode-4 notification
  The `1502` frame that carries the real ramping lighting brightness, the truthful feedback
  channel.

REQUEST_CONFIG
  Lighting Mode 12 frame (`0d0c…`) that asks the unit to report its lighting config (wake-up,
  door contact, favourites) on `1502`. See {doc}`protocol-sequences`.

Door contact
  The lighting option "light on when the sliding door opens" (Mode 16, profile number 8,
  LightValue 1/0). `door_contact on|off`; see {doc}`protocol-sequences`.

Favourite
Profile
  A stored lighting scene (tiles A–D = profiles 1/5/6/7). `save_profile N` stores the current
  levels, `profile N` activates it. See {doc}`protocol-sequences`.

SafetyCounter
SafetyCounterValid
  The roof's app-generated monotonic counter (big-endian uint32, +1 per frame). The unit holds
  the motor about 3 s until it validates it (`1402` bit 7, `SafetyCounterValid`).

Roof view
STOP stream
  While the web UI's roof page is open, calictl streams STOP frames with a running SafetyCounter,
  like the app; a press reuses that counter, so the motor starts without the 3 s hold
  (`R_ROOF_VIEW_STREAM`, {doc}`protocol-sequences`).

InfoPopUp
  The roof's prompt and alert code (`1402` byte 1, low nibble). 2 = the app's pre-open safety
  checklist; 3, 8 and 12 are travel progress codes, not alerts. See {doc}`protocol-sequences`.

Terminal-15
Ignition
  Ignition on, read from `1004` bit 7. The roof moves only with it on.

Water latch
Not measuring
FreshWaterLevel 1
  The unit measures water only while its water system is powered; otherwise it reports
  FreshWaterLevel `1`, a stale latched value. See
  [value-freshness](https://ckeller42.github.io/open-california/business-logic/value-freshness.html).

Measurement ramp
Settle window
  When a measurement starts the level ramps `1→2→…→real` in about 4 s. calictl adopts a new
  level only after the same reading held for the settle window (`WATER_SETTLE_S`, 5 s).

Unconfirmed
  The ESP's command answer `200 {"applied": null, "unconfirmed": true}`: the link dropped after
  the frame went out, so the unit may have applied it. See {doc}`firmware`.

CommunicationVersion
  The unit's BLE protocol version in `1001`. This van reports 2 (V2); app 5.4.0 accepts up to 3
  (V3) and branches some decodes on it. See {doc}`protocol-sequences`.

Installed bit
  The per-function flag that says the equipment is fitted. Only installed functions publish.

MERGED_AMBIGUOUS
ambiguous offset
  The extractor's offset marker for a dictionary field it could not place; every such field
  calictl uses is placed in `overrides.py`. The generated protocol views show the marker.

EXLAP
  VW's XML publish/subscribe protocol, an alternative WiFi/TCP transport.

Central
Peripheral
  The BLE roles: the central (buspi, the satellite, the phone) connects; the peripheral (the
  unit) advertises and accepts. The unit serves several centrals at once.

GATT server
  The side that answers ATT requests. The unit is also a GATT client, so every central needs a
  GATT server; the satellite's NimBLE is built with one for that reason. See {doc}`firmware`.

ATT Exchange MTU Request
MTU exchange
  The unit sends it to every central right after connect (Client RX MTU 247). Left unanswered,
  the unit's ATT transaction timeout (30 s) ends the link with `0x13`. See {doc}`protocol-sequences`.

HCI reason code
0x13
0x16
0x3e
0x08
  Why a BLE link ended or failed: `0x13` remote user terminated, `0x16` terminated by the local
  host, `0x3e` connection failed to be established (often a busy scanner), `0x08` supervision
  timeout (out of range, or the peer went silent).

App Intents
  Apple's framework through which an iOS app offers actions to Siri, the Shortcuts app and
  Spotlight, with fixed spoken phrases per language. See {doc}`ios-app`.

SF Symbols
  Apple's icon set for iOS apps, drawn to match the system font. See {doc}`ios-app`.

CoreBluetooth
  Apple's Bluetooth Low Energy framework. On iOS it owns pairing and the bonds; an app only sees
  the result. See {doc}`ios-app`.

SwiftUI
  Apple's declarative UI framework for iOS apps. See {doc}`ios-app`.

Observation
  The Swift framework (`@Observable`) through which SwiftUI redraws a view when the data it reads
  changes. See {doc}`ios-app`.

Keychain
  The encrypted per-app store of iOS for passwords and keys. See {doc}`ios-app`.

Hotspot Configuration
  The iOS framework through which an app joins a WiFi network itself; it needs a paid Apple
  developer account. See {doc}`ios-app`.

mDNS
  Multicast DNS: devices on a local network announce and find each other by name (`*.local`)
  without a DNS server.

Tailscale
  A private network (VPN) between the owner's devices, reachable from anywhere. The van's Pi is on
  it; see {doc}`architecture`.

XcodeGen
  A command-line tool that generates an Xcode project from a YAML spec. The iPhone app's project
  is generated from `ios/project.yml` and is not in git. See {doc}`ios-development-setup`.

Personal Team
  The free development team that Xcode makes from a plain Apple ID (free provisioning). It signs
  apps for the owner's own devices; an installed app runs for 7 days. See
  {doc}`ios-development-setup`.

Developer Mode
  The iPhone setting (Settings → Privacy & Security) that allows development builds from Xcode to
  run. See {doc}`ios-development-setup`.

Power-save hang-up
  The unit ends a central's link about 30.7 s after encryption (HCI 0x13) while camping mode is
  off and no shore power feeds it. A link that starts less than 6 s later is cut about 1.2 s in.
  See {doc}`protocol` ("Connection lifetime").

Power-save rest
  The satellite's link state after the unit ends the link itself (HCI 0x13) while camping mode is
  off and no shore power feeds it: no auto-reconnect (as the app does), one short reading every
  `rest_poll_min` minutes (default 30); a control tap or *Reconnect* ends it. See {doc}`firmware`.

Persistent session
Held link
  A BLE connection kept open between commands instead of connect-read-release; buspi's daemon
  holds one while a viewer is active ({doc}`protocol-sequences`).

Satellite
ESP32 satellite
CoreS3
  The optional ESP32 firmware (on an M5Stack CoreS3) that talks to the unit without buspi, with
  its own WiFi and web UI. See {doc}`firmware`.

Mock unit
Fake unit
  The simulated camper unit: `tools/mock_unit.py` (the state model, used by tests), served over
  real BLE by the Bumble fake peripheral for the app lab. See {doc}`mock-unit-guide`.

App lab
  The real vendor app in an Android emulator against the fake unit (`tools/applab/`): screens
  in any state, and the app's frames diffed against calictl's. See {doc}`howto-app-lab`.

Phone app lab
  The real app on the owner's phone against the real unit, driven over wireless adb; its HCI
  snoop log is decoded with `tools/applab/phone/` (evidence tier CAPTURE).

HCI snoop
btsnoop
  Android's Bluetooth HCI log (`btsnoop_hci.log`): every packet the phone sent or received,
  the source of the real-app captures.

Evidence tier
CAPTURE
DEVICE
APP-RECORDED
APP-OBSERVED
APP-DISPLAY
DECOMPILE
DV
  How a protocol claim was verified, from the wire (CAPTURE) and the van (DEVICE) down to the
  app's code (DECOMPILE, DV = decompile-verified frame). Definitions in
  [evidence-ledger](https://ckeller42.github.io/open-california/business-logic/evidence-ledger.html).

Requirement ID
Need ID
  A sphinx-needs object id in a docstring: `R_*` requirement, `S_*` specification, `T_*` test
  that `:links:` its requirement. See {doc}`building-the-docs`.

Sofortheizen
Immediate heating
  The air heater's immediate-heating mode, the unit's own label. The UI uses it as shown.

Dauerbetrieb
Continuous heating
  The air heater's continuous operation, the unit's own label. The UI uses it as shown.

Flüstermodus
Quiet mode
  The cooler's whisper mode, the unit's own label. The UI uses it as shown.

Zweitbatterie
Second battery
  The camper's house battery, as the unit labels it (vs the vehicle battery).

NTP
  Network Time Protocol: how buspi learns the real time. Without a battery-backed clock, a woken
  Pi shows its shutdown time until NTP answers, about a minute after the network is up.

time-sync.target
  The systemd target that services order themselves after to start on a correct clock.
  `systemd-time-wait-sync` makes it mean "the clock is synchronised", bounded to two minutes so a
  van without internet still starts them.

Instant Readout
  Victron's Bluetooth advert with live values (voltage, current, power). The values are encrypted
  with AES-128 in CTR mode; the owner reads the 32-digit key in the VictronConnect app. The satellite
  decodes it for the SmartSolar MPPT and the Battery Sense (`R_FW_SENSORS`). See {doc}`firmware`
  ("External sensors").

Sensor alias
  The name the owner gives an external sensor (1 to 16 characters of a-z, 0-9, `-` and `_`). It is
  the key of the sensor in `/api/state` `ext` and the `dev` of its log record. The default is the
  sensor type's id, for the first sensor of a type only.

Reference thermometer
  The Govee thermometer the cabin thermostat regulates on, chosen on the thermostat card. A backup
  thermometer takes over when it is lost.

AUTO (thermostat)
  The cabin thermostat's running state. It starts on the owner's tap, keeps the cabin at the target
  by changing the air heater's level, and ends on a fault, a foreign change or the end of the run.

PI controller
  A controller whose demand is a proportional part (the error times a gain) plus an integral part (the
  accumulated error). The thermostat is one. See {doc}`thermostat-controller`.

Lead
  The thermostat judges the cabin by its temperature a few minutes ahead (the rate times five minutes),
  so it steps down before the cabin reaches the target. See {doc}`thermostat-controller`.

Anti-windup
  A rule that freezes the integral part while the demand is already outside the level range, so
  it does not grow without limit. See {doc}`thermostat-controller`.

Bumpless
  A change of an input or a mode that does not make the demand jump: the integral part absorbs the
  difference. See {doc}`thermostat-controller`.

Outside compensation
Feed-forward
  The thermostat adds a share of the gap between the target and the outside temperature to its
  demand, so it reacts before the cabin cools down.

Hysteresis
  The distance the demand must have from the current level before the thermostat changes the level.

Dwell
Dwell time
  The least time between two level changes of the thermostat.

Kick
  A short time at level 10 that the thermostat sends when the cabin cools below the target. It holds
  for `kick_ms` from the moment the heater shows level 10; then the level goes back to the demand,
  but not below the level before the kick.
```
