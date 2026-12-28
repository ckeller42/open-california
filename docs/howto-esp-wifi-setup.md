# How to put the ESP32 satellite on your WiFi

**Path A, ESP32 satellite: step 2 of 3** · Before: [Flash the board](howto-esp-first-flash.md) · Next: [Everyday use](howto-esp-standalone.md)

This walks you through connecting the ESP32 "satellite" — the small M5Stack {term}`CoreS3 <Satellite>` board that
pairs with your {term}`camper unit` on its own, without the Raspberry Pi (see [ESP32 firmware](firmware.md))
— to your WiFi, so you can open the camper UI from a phone or laptop.

> **Status.** The satellite is paired with a real camper unit (while the Pi stays connected to
> the same unit) and switches the fridge, camping mode, lights, air heater and energy mode there;
> it keeps its link while the van is parked with camping mode on. It is also tested on a Linux build with a simulated
> WiFi radio, on an emulated chip, and on a real CoreS3 against a simulated camper unit (setup
> hotspot, every screen state, every recorded app action byte for byte, the pairing wizard on a
> home network and over the setup hotspot). What is still to confirm
> is listed in [ESP32 firmware → Network watch items](firmware.md#network-watch-items-board-only).

The satellite reads the camper unit and, on your home WiFi, controls the fridge, camping mode,
lights (the wake-up light included), air heater and energy mode with the same frames the Pi sends
— never the pop-up roof (that stays with {term}`buspi` or the app). Its web UI shows what the unit reports
and the device's own state (Bluetooth pairing, link, WiFi).

## What you need

- The satellite, powered (USB-C), with the firmware on it — a new board gets it once over USB:
  [How to set up a new satellite](howto-esp-first-flash.md).
- A phone, tablet or laptop with WiFi.
- The name and password of the WiFi network you want the satellite on — a **2.4 GHz network with
  a password** (WPA2-Personal). The ESP32-S3 radio has no 5 GHz, and **open networks (no
  password) are not supported**: the password must have 8–63 characters.
- For the fallback only: a USB-C cable to a computer and a serial terminal (see
  [No phone? Use the USB console](#no-phone-use-the-usb-console)).

## First-time setup

A satellite with no saved WiFi opens its own setup hotspot as soon as it boots. Its screen shows
everything you need: a WiFi QR code, the hotspot name `calictl-esp-XXXX` (the last four hex digits
of the board's address) and, in a full-width line under the code, the hotspot password
(`xxxx-xxxx-xxxx`). Every satellite makes its own random password once and keeps it across
updates; a new one appears only after the board's settings are erased. The password is on the screen
only: it is in no document, in no log and not in `/api/state`.

1. **Scan the QR code with the phone camera.** The phone offers to join `calictl-esp-XXXX`; accept.
   (Without a camera scan, join the network by hand with the name and password from the screen.)
2. **The setup wizard opens by itself.** Right after you join, your phone checks whether the network
   needs a sign-in and finds the satellite's camper UI instead — a "Sign in to network" notice or a
   small browser window pops up. Tap it. The camper UI opens its **setup wizard**; the steps are
   in the URL (`#setup/<step>`), so a reload stays on the step.

   **The phone jumps back to your home WiFi?** If your home network is in range too, the phone may
   leave the hotspot because it has no internet, and the notice disappears. Join the hotspot again
   and tap the notice at once, or open **<http://192.168.4.1>** while you are on the hotspot. Mobile
   data can stay on.

   **Nothing pops up?** Open a browser and go to **<http://192.168.4.1>** (plain `http`, no
   `s`). That is always the satellite's address on its own hotspot.
3. **Welcome, then WiFi.** The WiFi step lists the networks the satellite can see. Pick yours, type
   the password (*Show password* shows what you typed), tap **Connect**. If your network isn't
   listed, tap **Search again**, or pick **Other network…** and type its name. This step cannot be
   skipped: every later step needs the home WiFi. The step also gives a tip for using a **phone hotspot**;
   on an iPhone that is **Maximize Compatibility**, because the
   satellite has only a 2.4 GHz radio.

   ![The camper UI's WiFi setup screen on the satellite's hotspot: network list, password, Connect](https://raw.githubusercontent.com/ckeller42/open-california/screenshots/docs/screenshots/esp-setup-page.png)
4. **Switch to the satellite's new address from the display.** While the satellite joins, its
   hotspot moves to your network's channel, so your phone may drop off the setup WiFi for a moment.
   Once the satellite is on your network, its **screen shows a second QR code** with
   `http://<ip>/#setup`, the line *Join `<your network>`, then scan* and the station addresses
   (the IP address and `http://calictl-esp.local`).
   Put your phone on your own WiFi (most phones do that on their own) and scan that code: the wizard
   resumes where it was.

   If joining failed, the wizard says why: *Wrong password — try again.*, *Network not found —
   check that it is in range, then try again.*, or *Could not join the network — try again.* The
   satellite forgets the failed password and keeps its setup hotspot open, so you can simply try
   again.
5. **Pair, Victron, sensors, remote access, home screen.** The remaining steps are in
   [The setup wizard's steps](#the-setup-wizards-steps). About 30 seconds after the satellite joins
   your network it closes the setup hotspot.

From now on the satellite joins your network by itself every time it starts. The setup wizard
ends when you go **Home** (or open *Satellite settings* from the final checklist). A satellite that
already has saved WiFi never shows the wizard, and a WiFi change made later from your
network never starts it. A satellite that falls back to its hotspot (for example, no known
network for 5 minutes) keeps its status rows on the screen; tap the screen to show the join
QR code for 2 minutes.

**The camper UI doesn't load at all?** The satellite also serves a tiny fallback page,
**<http://192.168.4.1/device>** on its hotspot (or `http://calictl-esp.local/device` on your network):
*Satellite WiFi*, with the current WiFi state, the same network list and password form, and a link
back to the camper UI. It is only a way back onto WiFi; everything else is in the camper UI.

![The satellite's WiFi recovery page: state, network list, password, Connect](https://raw.githubusercontent.com/ckeller42/open-california/screenshots/docs/screenshots/esp-recovery-page.png)

### First-time setup in one picture

The same steps as above, with the hotspot hand-over to your router.

````{spec} First-time WiFi and remote setup
:id: S_HOWTO_ESP_WIFI_SETUP_SEQ
:links: R_FW_WIFI_PROVISION, R_FW_PAIRING_WIZARD, R_FW_LORA_SETUP, R_UI_REMOTE_APP

```mermaid
sequenceDiagram
actor O as Owner
participant P as Phone
participant E as Satellite
participant R as Van / home router
O->>P: scan the WiFi QR on the screen
P->>E: join hotspot calictl-esp-XXXX
E-->>P: captive portal, wizard #setup/welcome (192.168.4.1)
O->>P: WiFi step: pick network, password, Connect
P->>E: network + password
E->>R: join (2.4 GHz)
alt joined
    R-->>E: DHCP address
    E-->>O: screen: second QR http://‹ip›/#setup
    P->>R: back on own WiFi
    O->>P: scan the second QR
    P->>E: wizard resumes (http://calictl-esp.local)
    Note over E: hotspot closes about 30 s later
else wrong password / not found
    E-->>P: reason, hotspot stays open, try again
end
O->>P: Pair (camper unit), Victron, sensors
opt Remote access, over the internet (optional)
    O->>P: Hub form (broker values)
    P->>E: POST /api/hub
    E-->>P: hub Connected - the remote app's link and install steps
    O->>E: hold the screen 3 s - the app QR, install OC Remote
    O->>E: hold 3 s again - the van's code, scan it in OC Remote
end
opt Remote access, over LoRa (optional)
    O->>P: LoRa switch on
    O->>P: OC Remote, Set up LoRa - check the TTN key
    O->>E: hold 3 s until the LoRa code, scan it in OC Remote
end
O->>P: Home - add this page, icon OC Van
O->>P: Done

```
````

### The setup wizard's steps

| Step | What it asks |
|---|---|
| **Welcome** | What the wizard does, and that the step *Remote access* after the sensors can set up control from anywhere. |
| **WiFi** | Your home network and its password (above). |
| **Pair** | Close the California On Tour app on your phone. On the camper unit open **Einstellungen → Bluetooth → Gerät verbinden**, then tap **Pair now** and type the passcode within about 30 seconds (a countdown shows). Can be skipped. |
| **Victron** | Whether the van has Victron devices (yes or no). If yes, the key help says: in VictronConnect open the device, then ⋮ → *Product info* → *Instant readout details* → *Show* and copy the key. |
| **Sensors** | Every Govee sensor the satellite hears, each with a name. |
| **Remote access** | Optional, for control from anywhere, in two independent parts. **Over the internet** ([How to set up the remote hub](howto-remote-hub.md#the-broker-emqx-cloud-serverless); it needs your own MQTT broker): the *Remote hub* form (broker address, van name, van and app login, the same as the card in *Satellite settings*) with its status. When the hub is not connected, the status says why and what to check. When it says *Connected*, the step shows the link to the remote app, how to install it (iPhone: Safari → *Share* → *Add to Home Screen*; Android: Chrome → ⋮ → *Install app*; the icon is called **OC Remote**), what to do in the app (⋮ → *Scan the van's code*, and on the satellite hold the screen 3 s for the app's code and 3 s again for *The van's code*), and to come back to Safari and tap *Next*. **Over LoRa** ([LoRa how-to](howto-lora-remote-setup.md)): the switch *This satellite has the LoRa module*; when it is on, the step says to choose *Set up LoRa* in the remote app, which needs a TTN account and a full-rights key. Each part can be skipped. |
| **Home** | *Add to Home Screen* (see below), and a check whether `calictl-esp.local` opens on your phone. If not, the step suggests a fixed address (a DHCP reservation in your router). It names the icons: this page's icon is called **OC Van** (the satellite's settings, works in the van's WiFi); with the hub set up, **OC Remote** from the step before is for control from anywhere. |
| **Done** | A checklist, with a *Remote hub* row. A row you skipped says *skipped*; a part that is not configured says *not set up*. Such a row links to *Satellite settings* (the *Remote hub* row: back to *Remote access*). |

`````{spec} The setup wizard's steps in the web UI
:id: S_UI_SETUP_WIZARD_STATES
:links: R_FW_WIFI_PROVISION, R_FW_PAIRING_WIZARD, R_FW_SENSORS, R_FW_REMOTE_HUB

```mermaid
stateDiagram-v2
  [*] --> welcome
  welcome --> wifi : Next
  wifi --> pair : the join ends in station mode, the phone opens the station address
  pair --> victron : Next once paired, or Skip
  victron --> sensors : No (skipped), or Next after adding
  sensors --> remote : Next or Skip
  remote --> home : Next or Skip
  home --> done : Next
  done --> [*] : Done, POST /api/setup done, then Open the app
  note right of welcome
    over the hotspot only welcome and wifi exist
    in station mode a step before pair (or victron once paired) is moved on to it
  end note
```
`````

Source: `calictl/webui/app.js: SETUP_STEPS`, `setupStep()`, `buildSetup()`, `setupFinish()`,
`setupLeft()`. The step is in the URL (`#setup/<step>`); ‹ goes one step back.

| Step | Action | Next | Side effects |
|---|---|---|---|
| any (hotspot) | any address | `welcome` or `wifi` | nothing after WiFi works without the home WiFi |
| `wifi` | Connect | (the WiFi join above) | `POST /api/wifi`; the station address `#setup` link, or the second QR on the screen |
| `pair` | Pair now | `pair` | the pairing card's flow (`POST /api/pairing`) |
| `pair` | Skip | `victron` | `skipped` in the checklist |
| `victron` | Yes | `victron` | the sensor switch on (`POST /api/experimental`), the Victron box |
| `remote` | Save in the Hub form | `remote` | `POST /api/hub` |
| `done` | Done | `done` | `POST /api/setup {"done":true}` once, then Open the app |
| any after `wifi` | Home, or Satellite settings › | left | `POST /api/setup {"done":true}` (station mode); the menu offers Continue setup |

Invariants: the server's `setup.pending` ends only by `POST /api/setup`; the wizard never shows a
step before the first unfinished one in station mode.

## Pair the satellite with your camper unit

The satellite pairs from its own page with the same wizard the Pi uses (step by step, with the
camper screen's side: [How to pair your camper unit](howto-pair-your-camper.md)):

1. On the camper unit open **Einstellungen → Bluetooth → Gerät verbinden**, and close the
   California On Tour app on your phone for the few minutes pairing takes: the passcode is valid
   for only about 30 seconds, and the app's reconnect attempts (right after a Bluetooth reset on
   the unit) can collide with it. A Pi running calictl can stay up — the unit serves several
   Bluetooth clients at once, so the satellite pairs alongside it.
2. Open the calictl UI — **<http://calictl-esp.local>** on your WiFi, or, still on the setup
   hotspot, **<http://192.168.4.1>**: over the hotspot the setup wizard has only the welcome and WiFi
   steps. Tap **‹** to go to Home, where the *No camper unit is paired yet* banner has **Pair…**
   (or open **<http://192.168.4.1/#pair>**). In the first-time setup the wizard's *Pair* step does this for you.
3. The link opens the wizard; otherwise tap **Pair…** on the *No camper unit is
   paired yet* banner (or ⋮ → **Device status** → **Pair…**). The wizard opens at the top of the page. Tick *I'm on that screen*, tap **Pair now**.
4. Type the 6-digit passcode the unit now shows and tap **Send**. *✓ Paired — …* — the satellite
   keeps the pairing across restarts and reads the unit from then on.

**No WiFi at the van?** Pairing works over the setup hotspot too, so a phone alone is enough;
only the controls need your WiFi. **Unit's Bluetooth was reset?** Just pair again (or ⋮ →
**Device status** → **Unpair…** first); the satellite drops the old pairing itself.

## Finding the satellite on your network

Open **<http://calictl-esp.local>** from any device on the same network: after setup it shows the
calictl UI — the same tiles as on the Pi, with working controls for the fridge, camping mode,
lights (the wake-up light too), air heater and energy mode; the pop-up roof stays with buspi or the
app (greyed, with the hint *Only via buspi or the app*). Controls work only on your home WiFi,
never over the setup hotspot (see [Control from the satellite](#control-from-the-satellite)).
Device and WiFi details are in the ⋮ menu, **Device status**, one card per device: *Camper unit*
(connection, last update, pairing with **Pair…** / **Unpair…**, the unit's firmware) and *Satellite*
(firmware, WiFi network · IP · signal, uptime, clock, storage, battery, **Diagnostics ›**). Its **Satellite
settings ›** button opens the satellite's own settings (**<http://calictl-esp.local/#satsettings>**): WiFi
(**Change network…**), restore camping after you park, screen, the firmware update, usage data and
sensors.

**The name doesn't resolve?** Some devices (older Android phones in particular) can't open
`.local` names. Find the satellite's address instead:

- in your **router's list of connected devices** — it registers as `calictl-esp`; or
- on the **USB console**, type `wifi status` — the answer contains `ip=192.168.x.y`.

Then open `http://192.168.x.y` directly.

## Add it to your home screen

The {term}`satellite <Satellite>` serves the same app icon and web-app manifest as {term}`buspi`, so the UI can sit on your
home screen like an app:

- **iPhone / iPad (Safari):** open <http://calictl-esp.local>, tap *Share* → *Add to Home Screen*.
  The icon is called **OC Van** (the remote app's icon is **OC Remote**).
  It opens full-screen, without the browser bar — over plain HTTP too.
- **Android (Chrome):** *⋮* → *Add to Home screen* gives a shortcut with the icon, but over
  `http://` it opens in a browser tab: Chrome offers the real *Install app* only over HTTPS (a
  browser rule, not the satellite). The Pi's UI over Tailscale HTTPS
  (`https://buspi.<tailnet>.ts.net`) installs as a full app.

**Best: install it from the HTTPS address** `https://busnet.<tailnet>.ts.net:8443/` (your phone on
the tailnet). There it installs as a real app on Android too, opens instantly from its saved copy
and, when the satellite is out of reach, still shows the last values behind the *Offline* banner.
After a firmware update it offers *New version — tap to reload*. Over plain `http://` none of this
applies (a browser rule): the UI just loads from the satellite each time.

The shortcut opens `/app`, the camper UI in every WiFi mode. It is tied to the address you added it
from: one added from `http://calictl-esp.local` does not work over the setup hotspot
(`192.168.4.1`), and vice versa.

## Control from the satellite

On your home WiFi the tiles work like on the Pi: switch the fridge and set its level and quiet
mode, camping mode (master, lights, USB), every light zone, {term}`favourites <Favourite>`, the sliding-door light and
the wake-up light, the air heater (with its confirmation) and the energy mode. The satellite sends exactly the frames
the Pi — and the vendor app — send for these; what it cannot do:

- **The pop-up roof** is greyed with *Only via buspi or the app*. It is deliberately left to buspi
  and the app.
- **Nothing works over the setup hotspot.** While you are on `calictl-esp-XXXX` every control is
  greyed (a *Satellite — display only* banner says so); a command sent anyway is answered
  *Controls work only on your home WiFi — not over the setup hotspot*.

Things to expect:

- **The first command after the satellite connects to the camper unit waits a few seconds.** The
  satellite arms the link first (about 3 s after the first full reading); until then a command
  answers *Not connected to the camper unit yet — try again in a few seconds*. The same message
  means the camper unit is out of reach or asleep — the satellite cannot wake it (nothing can,
  short of using the van).
- **One command at a time.** Tap twice quickly and the second answers *The satellite is still
  sending the previous command — try again in a moment*.
- **"✓ Applied"** shows when the unit's own reading shows the new value within about 5 s. If it
  does not, the toast is **"Sent — the unit didn't confirm it"**: the unit accepted the bytes, but
  the satellite saw no reading with the new value (the satellite does no read-back of its own,
  unlike the Pi). The tile updates on the next reading. *Command failed: write_failed* means the unit refused
  the write (or the link dropped before it went out; one that dropped after is confirmed from the
  unit's state once the satellite reconnects); *write_timeout* that it never answered.
- **The wake-up light takes the time from your phone or laptop**, like the app: the page sends its
  own clock with every wake-up edit, and the light comes on at the time you typed, in your device's
  time zone. A device with a wrong clock or time zone sets a wrong wake-up time — the satellite
  uses only your device's clock for this and does not check it. Until the unit has reported its wake-up settings, only
  the time can be changed (the rest of the card is greyed with *Wake-up settings not known yet*):
  change the time and the satellite first asks the unit for its settings, as the app does (about
  2 s), then sets the new time with them. If the unit does not answer with them, the edit is
  refused with that reason and nothing else is changed.
- The page and its controls have **no login**, like the Pi's (the project owner's stance: every
  device on the local network is trusted).
- For bench use, the USB console takes the same commands: `set <function> <what> <value>`, for
  example `set cooler power on`, `set lighting kitchen 5`, `set campingmode master off` — it answers
  `LOG control: cooler/power sending` then `… sent`, or the reason it refused.

## What the screen tells you

The CoreS3's own screen shows the same status as the page, without a browser: one coloured dot
per row, the firmware version top right, and the page address at the bottom. In setup the screen
shows the join QR code instead, with the hotspot name and its password; after the WiFi step it
shows the second QR code (see [First-time setup](#first-time-setup)). The texts are German by default; an English build exists.

![The screen in normal use: on the WiFi with address (greyed out here) and signal, camper connected with data 1 s old](screenshots/esp-screen-connected.png)

| Row | Green | Amber | Red | Grey |
|---|---|---|---|---|
| **Gerät** (device) | *läuft · seit 2 h 13 min* — running, and for how long | — | — (a crash shows as a restart: the time starts again) | — |
| **WLAN** (WiFi) | *\<network\> · 192.168.x.y · −58 dBm* — on your network, its address and signal | *Hotspot calictl-esp-XXXX · 192.168.4.1* (setup hotspot open); *verbinde mit \<network\>* (joining); *\<network\> nicht erreichbar, versuche neu* (out of reach, retrying) | *nicht verbunden* plus the reason: *Netz nicht gefunden*, *falsches Passwort* or *Verbindungsfehler* | — |
| **Camper** | *verbunden · Daten vor 1 s* — linked, and how old the last reading is | *verbinde …* (connecting); *Kopplung läuft …* (pairing); *Code der Einheit eingeben* (type the code the unit shows); *verbunden · Heizung: Max. Betriebsdauer erreicht* (the unit stopped or refused the air heater with its heating-time lock; it starts again after the van has driven); *verbunden · Heizungsfehler 3* (another heater error code). The heater texts stay until the heater runs again, because the unit clears its error code after a few seconds | *Verbindung verloren, verbinde neu* (link lost, reconnecting); *keine Daten seit 95 s* (linked, but no reading for more than 90 s); *Kopplung fehlgeschlagen* (pairing failed) | *nicht gekoppelt* — not paired yet |

The screen lights up when you **tap it** (that tap only wakes it, it presses nothing), when you
**reach toward it**, when the satellite is **moved**, or when a row turns amber or red; it dims after **60 seconds** and goes dark
after **5 minutes**. How bright it is follows the room light — dim in a dark van, bright in
daylight. The *Screen* box in **Satellite settings** shows it and has a
switch for each: *Brightness from room light*, *Wake when a hand is near* and *Wake on motion*; − / + makes it a little darker or brighter. Each row has room for two lines; only an unusually long network name is cut
with "…" — the camper UI shows it in full.

## If your network is out of reach

When the saved network disappears (you drove off, the router restarted), the satellite keeps
trying to rejoin — after 1 s, then 2 s, 4 s and so on, up to once a minute — and never forgets the
saved network on its own. If it still hasn't rejoined after **5 minutes**, it **also** opens the
setup hotspot `calictl-esp-XXXX` again, while it keeps retrying the saved network in the
background. So at a new campsite you can join the hotspot and give it the new network (next
section) — or do nothing, and it rejoins your network when you're back in range (the hotspot then
closes 30 seconds later).

## Changing networks, or forgetting the WiFi

- **A different network, while the satellite is online:** open **Satellite settings**
  (the camper UI's ⋮ → Device status → *Satellite settings ›*, or `http://calictl-esp.local/#satsettings`). The
  WiFi box shows *Connected to <network> · <address> · <signal>*. Tap **Change network…**, pick the
  network or choose **Other network…** and type its name (the list fills a moment after the form
  opens; **Search again** looks once more — at most every 30 s), type the password and tap
  **Connect**. The screen asks first and says what can go wrong: the satellite leaves its network
  now, and if the new password is wrong it **returns to the old network by itself**. Tap **Switch
  network** to go ahead, or **Cancel**.

  The screen then shows *Switching networks* — what to do once your phone loses the satellite:
  - the same network with a new password: reload the page in about 30 s, or open
    <http://calictl-esp.local>;
  - a different network: join that network with your phone, then open <http://calictl-esp.local>;
  - a wrong password: the satellite is back on the old network within a minute; otherwise (it
    came back on neither) join the setup hotspot (its name and password are on the screen) and open <http://192.168.4.1> to try again.

  If the satellite comes back on the same network, the screen shows *Connected as …* by itself — or,
  when the new network did not work, *The new network didn't work (wrong password); back on
  <network>.* If it does not answer at the same address for two minutes (it joined the other
  network, or it opened the setup hotspot), the screen stops waiting and shows *No answer from the
  satellite.*; the steps of *Switching networks* stay on the screen.
- **A different network, over the setup hotspot:** join the setup hotspot when it is open (above)
  and pick the new network on the *WiFi setup* screen — or, on the USB console, `wifi set <network> <password>` at
  any time. The new details replace the old ones and the satellite joins with them right away. If
  they are wrong while the satellite was on a working network (online, or still retrying it), it
  goes back to that network as above; over the setup hotspot it behaves like a first-time setup:
  it forgets the wrong details and keeps the hotspot open.
- **Forget the WiFi completely:** on the USB console type `wifi forget`. The satellite drops the
  saved network and opens the setup hotspot, just like a fresh one.

## No phone? Use the USB console

Everything above can also be done over the USB-C cable. The CoreS3's USB-C port shows up on your
computer as a serial port — `/dev/cu.usbmodem…` on a Mac, `/dev/ttyACM0` (or similar) on Linux.
Open it with a serial terminal, for example `idf.py -p /dev/cu.usbmodemXXXX monitor` (from ESP-IDF)
or `screen /dev/cu.usbmodemXXXX` (quit `screen` with Ctrl-A then K). Type a command and press
Enter:

| Command | What it does |
|---|---|
| `wifi set <network> <password>` | Save the network and join it. The network name must be a single word here — a name with spaces can only be chosen on the WiFi setup screen. |
| `wifi status` | One line: `LOG wifi: <setup\|station\|off> ssid=… ip=… rssi=… scan=<n>` (`-` where there is nothing to report). |
| `wifi forget` | Forget the saved network and reopen the setup hotspot. |
| `wifi scan` | Look for networks again (the WiFi setup screen's list). |
| `status` | The Bluetooth pairing state, plus a `"wifi"` part with mode, network and IP. |
| `set <function> <what> <value>` | A control command, e.g. `set cooler power on` (see [Control from the satellite](#control-from-the-satellite)); works in every WiFi mode, since the cable is physical access. |

The satellite **echoes nothing you type** — you type blind — and **never prints the password
back**. The replies you'll see:

- `LOG wifi: joining <network>` then `LOG wifi: online 192.168.x.y` — it worked.
- `LOG wifi: failed auth` (wrong password), `LOG wifi: failed not_found` (network not in range),
  `LOG wifi: failed other`.
- `LOG wifi: bad psk` — the password is not 8–63 characters; `LOG wifi: bad ssid` — the name is
  longer than 32 characters; `LOG wifi: usage: wifi set <ssid> <psk>` — one of the two is missing,
  or the name **or the password** has a space. `wifi set` cannot take either with a space (WiFi
  passwords may contain spaces): use the WiFi setup screen for those.
- `LOG wifi: credentials replaced, reconnecting` — you replaced a saved network.
- `LOG wifi: setup hotspot up (calictl-esp-XXXX)` / `LOG wifi: setup hotspot closed`.

## What is stored, and where

- **On the satellite:** your network's name and password, in the board's flash memory (the
  settings area, NVS), **in plain text** — not encrypted. They stay there across restarts until
  you replace them or type `wifi forget` (or a newly typed password turns out wrong). Nothing
  about your WiFi is sent anywhere else.
- **The setup hotspot's password is random per satellite.** It is made once, kept in the same
  settings area (key `ap_psk`, plain text) and shown only on the satellite's screen. It stays across
  updates and changes only after the settings are erased. It appears in no document, no log and not in
  `/api/state`. While the hotspot is open (first setup, after `wifi forget`, or after 5 minutes
  without the saved network), anyone who can read the screen can join it and read or change the WiFi
  settings. The page and the USB console have no login. This follows the project owner's stance
  that every device on the local network (and near the van) is trusted.

## Troubleshooting

| What you see | What to do |
|---|---|
| No `calictl-esp-XXXX` network appears | The satellite already has a saved network and is on it (or still inside its first 5 minutes of retrying). Open <http://calictl-esp.local>, or type `wifi status` on the USB console; `wifi forget` reopens the hotspot. |
| The hotspot asks for a password | Read it from the satellite's screen (the line under the QR code), or scan the code. |
| Joined the hotspot, no page pops up | Open **<http://192.168.4.1>** in a browser. Some phones only show the sign-in notice once; others open it in a small window you have to tap. |
| Your network is missing from the list | Tap **Search again**. 5 GHz-only networks, and networks that hide their name, never appear — use a 2.4 GHz network; for a hidden one, try `wifi set` on the USB console (untested). |
| "The password needs 8–63 characters." | The password is too short or too long. An open network (no password) cannot be used. |
| A network in the list is greyed out, labelled "open network, not supported" | It has no password (open). The page lists it so you know it's there, but it can't be selected — the device needs a WPA2-Personal password. |
| "Wrong password — try again." | The network turned the password down. The satellite is back on its setup hotspot; type the password again (it is case-sensitive). |
| "Network not found — check that it is in range, then try again." | The satellite could not see the network when it tried to join: it is out of range, switched off, or 5 GHz-only. Move the satellite closer or pick another network. |
| "Could not join the network — try again." | Anything else (the router did not answer, or gave no address). The satellite is back on its setup hotspot; try again, and check the router if it keeps happening. |
| "Device not reachable" banner on the page | The page lost contact with the satellite: your phone left its network (e.g. the setup hotspot closed after the satellite joined your WiFi). Rejoin the right network and reload. |
| <http://calictl-esp.local> doesn't open | Use the IP address from your router's device list or `wifi status` (see [Finding the satellite](#finding-the-satellite-on-your-network)). |
| The page is slow with several tabs open | The satellite answers one request at a time. Keep one tab open. |
| *Link to the camper unit: not connected* | That is the Bluetooth side, not WiFi: the satellite is not paired yet, or the camper unit is asleep or out of range. Pair it from the page ([Pair the satellite with your camper unit](#pair-the-satellite-with-your-camper-unit)); the USB console's `pair` / `passkey <code>` does the same. |
| *Not connected to the camper unit yet — try again in a few seconds* after tapping a control | The Bluetooth link is not armed yet (give it a few seconds after the unit connects) or the unit is out of reach / asleep. |
| *Controls work only on your home WiFi — not over the setup hotspot* | You are on the setup hotspot. Put the satellite on your WiFi (above) and use <http://calictl-esp.local>. |
| *The satellite is still sending the previous command — try again in a moment* | One command at a time; wait for the toast of the previous one. |
| *Only via buspi or the app* on the roof | By design — the roof is not controlled from the satellite. Use the Pi's page or the vendor app. |
| *the wake-up light needs the time from the web page — set it there* | The request came without the page's clock — an old page still open from before the update, or a script. Reload <http://calictl-esp.local> and set the wake-up light on the page. |
| *wake-up config not known yet (the unit has not reported it): give on\|off with the edit*, or the wake-up card shows *Wake-up settings not known yet — the unit has not reported them* | The unit has not told the satellite its wake-up settings. Change the wake-up time: the satellite then asks the unit for its settings (about 2 s) and sets the new time with them. If the unit does not answer with them, the edit is refused with this reason and nothing is changed; set the wake-up light once in the vendor app or on the Pi's page, then try again. |

## Next step

The satellite is on your WiFi and paired with the camper unit. Go on with
[How to run the satellite on its own](howto-esp-standalone.md): power, updates and what the status rows
mean.
