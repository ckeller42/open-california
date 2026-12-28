# How to pair your camper unit

This walks you — another T7 owner running open-california — through bonding your Raspberry Pi
("{term}`buspi`" in the rest of the docs; call yours whatever you like) to your camper unit over
Bluetooth LE, using the web UI's guided pairing wizard. It assumes you already installed
open-california (see [Raspberry Pi setup](raspberry-pi-setup.md)) and are standing at the van.

> **Note.** This page covers the **web UI wizard** — the way to pair (or re-pair) once the
> daemon is installed and running. The installer's own one-time pairing step (`install.sh`,
> driven from a terminal) is documented in
> [Raspberry Pi setup](raspberry-pi-setup.md#the-pairing-step); both end up writing the same
> bond to the same pairing cache, so you only need one of them.

**ESP32 satellite?** It runs this same wizard from its own page — at
<http://calictl-esp.local>, or over its setup hotspot at <http://192.168.4.1/app> — with its own
hints instead of the Pi's (no scanner or `CALICTL_ADDR` steps). A Pi running calictl can stay
connected while the satellite pairs — the unit serves several Bluetooth clients at once. See
[Pair the satellite with your camper unit](howto-esp-wifi-setup.md#pair-the-satellite-with-your-camper-unit).

## What you need

- open-california installed and running as a service (`systemctl status calictl` shows
  `active`).
- The web UI open in a browser on a device on the same network as the Pi (`http://<pi>:8080` by
  default, or whatever port you configured — see
  [Raspberry Pi setup → Web UI](raspberry-pi-setup.md#web-ui)).
- You, standing inside the van, with the camper unit switched on.

## Before you start

The camper unit serves several Bluetooth clients at once — the phone app, the Pi and an
{term}`ESP32 satellite <Satellite>` can all stay connected. Pairing is the one exception that needs a **quiet radio**:
the unit's passcode is valid for only about 30 seconds, and other Bluetooth traffic around the Pi
can make that window run out. Before you open the wizard:

- **Close the California On Tour app on your phone for the few minutes pairing takes.** Right
  after a Bluetooth reset on the unit, the app keeps trying to reconnect, and that burst of traffic
  can collide with the passcode window. You can reopen it once the wizard shows *✓ Paired*; you do
  not need to close it for normal use, and you do not need to stop calictl.
- **Pause any other Bluetooth software on the Pi for the few minutes pairing takes** — for
  example the Home Assistant Bluetooth integration, or any other BLE reader you have running
  (Anker, Victron, Govee, …). A client that keeps discovery running on the Pi's adapter after
  the wizard's own scan has stopped makes the next connection attempt likely to fail; see
  [Environment the wizard needs](business-logic/guided-pairing.md#environment-the-wizard-needs)
  for why.

## Pair, step by step

1. **On the camper unit**, open **Einstellungen → Bluetooth → Gerät verbinden** (the
   unit's menus were only seen in German for this project — the English-UI wording is unknown;
   look for the equivalent "Bluetooth" / "connect device" screen if your unit is set to English).
   It shows **"Passcode: ---"** until buspi connects to it.
2. **In the web UI**, tap **Pair…** on the *No camper unit is paired yet* banner, or
   open **⋮ → Device status** and tap **Pair…** in the *Camper unit* card (already paired: **Unpair…**
   there first). The wizard opens at the top of the start page. Tick **"I'm on that screen"**, then press **Pair now**.
3. The unit's `---` changes to a **6-digit passcode**. Type that number into the web UI's
   passcode field and press **Send**. (A fresh passcode is shown for every attempt — always
   read the number currently on the unit's screen, not one you remember from a previous try.)
4. The wizard shows **"✓ Paired — "** followed by the unit's Bluetooth address. You're done —
   the pairing is saved to the daemon and survives a reboot; no further action is needed. (The
   `CALICTL_ADDR=` line under **Advanced** only matters if you reflash the Pi.)

## Pairing in one picture

The steps above, with what the satellite and the unit say to each other.

````{spec} Pairing the satellite with the unit
:id: S_HOWTO_PAIR_SEQ
:links: R_FW_PAIRING_WIZARD, R_FW_PAIRING_SM, R_PAIRING_SM

```mermaid
sequenceDiagram
actor O as Owner
participant U as Camper unit
participant P as Phone (web UI)
participant E as Satellite
O->>U: close the California On Tour app on the phone
O->>U: Einstellungen, Bluetooth, Gerät verbinden
U-->>O: Passcode: ---
O->>P: wizard Pair step, Pair now
P->>E: start pairing
E->>U: BLE connect, pairing request
U-->>O: 6-digit passcode
O->>P: type the passcode, Send (within about 30 s)
P->>E: passcode
E->>U: passkey entry
U-->>E: bonded
E-->>P: ✓ Paired, unit address
Note over E,U: bond is stored, survives a reboot

```
````

## If something goes wrong

If pairing fails, the wizard shows one of a small set of messages, plus a hint for what to do
next:

| Wizard message | What it means | What to do |
|---|---|---|
| **"No vehicle found."** | The Pi never saw the unit advertising within the scan window. | Check that "Gerät verbinden" is open on the unit and that buspi is in range. |
| **"Could not connect to the camper unit."** | The unit was found, but the Bluetooth connection itself failed. | The unit may be asleep, another app on this Pi may keep Bluetooth scanning, or the phone app may be reconnecting after a Bluetooth reset. Wake the unit at its panel, close the phone app and pause other Bluetooth apps for the pairing, then try again. An existing pairing is kept. |
| **"Pairing was refused."** | The unit rejected the passcode or the pairing request. | Wrong passcode, or the unit left pairing mode. Reopen "Gerät verbinden" on the unit and try again. |
| **"The code was not entered in time."** | The unit was found, but no code was typed before its window closed. | Press **Try again** and type the new code at once. |
| **"Could not verify the pairing."** | Bluetooth-level pairing succeeded, but the unit didn't answer calictl's own follow-up reads. | The pairing was made but the unit did not answer. Try again; if it repeats, unpair and pair again. |
| **"Something went wrong. Try again."** | A fallback for an error code this build doesn't have specific wording for. | Try again; if it repeats, unpair and pair again. |
| **Banner: "Another app on this Pi keeps Bluetooth scanning — pairing will likely fail until it stops (for example the Home Assistant Bluetooth integration)."** | Something else on the Pi is holding the radio in discovery. | Stop that other Bluetooth software (see *Before you start*), then press **Try again**. |

Each error step has a **Try again** button that restarts the flow from scanning, and (once a
pairing exists to lose) an **Unpair…** button — the same action as **⋮ → Device status → Unpair…**, with the same
confirm, *"Unpair the camper unit? Data stops until you pair again."* It clears calictl's half of
a broken pairing and drops you back at the checklist to pair again. **Unpair…** shows only while no
flow runs (the idle, error and paired steps): the unit's pairing state machine ignores an unpair
in the middle of a flow. While a flow runs, press **Cancel** first.

While a flow runs, the wizard asks for its state every second. **New code** cancels the flow and
starts a new one at once; an answer to a question asked before that is ignored, so the wizard always
follows the new flow to its code step.

## After the unit's Bluetooth was reset

If you (or a workshop) run **"Bluetooth zurücksetzen"** on the camper unit itself, the
unit forgets every phone and Pi it ever bonded with — including buspi. The next time calictl
tries to connect it will fail (the unit no longer recognizes the old bond), but nothing is
broken: open the pairing wizard and pair again as above. calictl detects that its own stored
bond is now stale and clears it automatically before re-pairing, so you don't need to do
anything manually first.

## Why the address changes

The {term}`camper unit` doesn't advertise from a fixed Bluetooth address — like most modern BLE
devices, it rotates to a private, changing address every so often for privacy. Only once
you've bonded does the unit expose its stable **identity** address, which is what calictl
learns and stores during pairing (in the pairing cache, shown in the wizard's "✓ Paired — "
line). Seeing the address change between pairing attempts, or between scans before you've
paired, is expected and needs no action — the identity address behind it is what stays fixed.
