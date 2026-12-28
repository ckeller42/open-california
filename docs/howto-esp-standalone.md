# How to run the satellite on its own

**Path A, ESP32 satellite: step 3 of 3** · Before: [WiFi and pairing](howto-esp-wifi-setup.md)

The ESP32 "satellite" — the M5Stack {term}`CoreS3 <Satellite>` board that pairs with your
{term}`camper unit` (see [ESP32 firmware](firmware.md)) — does not need the Raspberry Pi
({term}`buspi`). It updates itself from GitHub, keeps its own clock, writes every reading to its
SD card, and buspi collects that log later to fill gaps in its own history. This page is for the
everyday side: power, where to open it, updates, and what its status rows mean.

> **Status.** The satellite runs on its own: an update from GitHub and the automatic rollback
> are both tested on the board, its clock syncs over the internet, and the SD log works on a
> 32 GB card. buspi collects the log (set-up in
> [the Pi setup](raspberry-pi-setup.md#esp-ingest-gap-fill)). The background is in
> [ESP32 firmware → Running without buspi](firmware.md#running-without-buspi).

Before this page: the satellite has its firmware ([How to set up a new satellite](howto-esp-first-flash.md)),
is on your WiFi ([How to put the ESP32 satellite on your WiFi](howto-esp-wifi-setup.md)) and is
paired with the camper unit.

## Power it

Give the satellite its own **5 V USB-C supply** in the van (a USB-C phone charger or a 12 V → USB-C
socket adapter). It needs no cable to the Pi.

The satellite **cannot tell you how much power it uses** — its power chip has no current meter. If
you want to know, put a small USB-C power meter between the supply and the board.

Put a **microSD card** in the CoreS3's card slot if you want the log (a FAT32-formatted card, as sold up
to 32 GB; a 32 GB card holds decades of it). Without a card the satellite keeps a much smaller log in its
own flash (only if it was flashed over USB with the full image); everything else works the same.

## Where to open it

| Where you are | Open |
|---|---|
| In the van, on the van's WiFi | **<http://calictl-esp.local>**, or `http://<ip>` with the address from the satellite's screen if your device cannot open `.local` names |
| Anywhere, with Tailscale on the van's router and on your phone or laptop | `https://<router>.<tailnet>.ts.net:8443/` |

The **HTTPS address** is optional: it needs a router in the van that runs Tailscale and forwards this
address to the satellite. It works only on your own tailnet — nobody else on the internet can reach it. It also lets your phone install the page as an
app. If it doesn't load (the router is offline, or Tailscale is off on your phone), use the plain
address on the van's WiFi; that one always works there.

## Updating

Updates come over WiFi from the project's GitHub page — **only when you ask**; the satellite never
updates on its own.

1. Open the satellite's page, then **⋮ → Device status → Satellite settings**.
2. In the **Firmware update** card tap **Check for update**. **Channel** decides which versions it
   offers: *stable (tested)* is the default, *latest (every merge)* offers every change.
3. If a newer version is there, the button turns into **Install `<version>`**. Tap it.
4. The row counts up (*downloading … %*, *verifying …*, *installed, restarting …*). The satellite
   restarts; reload the page after a short while and it shows the new version.

**Just merged a change and it still says *up to date*?** On the default channel a merged change does
not appear until it is released as stable; choose *latest (every merge)* to get it now. On that channel
GitHub sometimes hands out the previous version for a minute or two after a change. Wait a moment and
tap **Check for update** again.

Updates keep the pairing with the camper unit and the saved WiFi. They need the satellite on a
normal WiFi network with internet (not its own setup hotspot).

## What the status rows mean

You see these under **⋮ → Device status**, and on the **Satellite settings** page:

- **Storage** — the SD card. *SD 28.1 of 29.7 GB free* means the card works. *No SD card* means none
  is in (or it isn't detected — push it in again; the satellite checks every 5 minutes); *Internal
  log … of … MB free* next to it is the smaller log in the satellite's own flash. *SD card error* means a card is there but can't be used — reformat it as FAT32 on a
  computer, or try another card. *N records dropped* means the satellite couldn't write fast enough for a moment
  and some entries were lost; occasional small numbers are harmless.
- **Diagnostics ›** — raw values (memory, CPU, restarts, log number) for a problem report.
- **Clock** (in the *Satellite* card) — where the satellite gets the time for its log. *synced* is
  internet time, the best. *from the camper unit* uses the camper unit's own clock, which is a few
  seconds behind — fine for the log. *not synced yet* or *no source* happen briefly after a restart,
  or when there is no internet and the camper unit's clock is blank (it sometimes is for hours while
  the van is parked); entries from then get their time filled in later when possible.

## If it doesn't come back after an update

**It repairs itself.** The satellite keeps a new version once it has run for at least a minute and has
connected to the camper unit (with no unit in reach: after 15 minutes). Do not cut the power before
that: any restart goes back to the previous version. If the new version crashes, the satellite goes
back by itself. Give it two minutes, then reload the page: it shows the old version again. If the new
version runs but cannot connect to a unit in reach, going back takes up to about 40 minutes. Tell the
project which version failed, and don't install that one again.

**Only if it is still dead after that** (the screen stays dark or it keeps restarting): it needs a
computer and a USB-C cable. Someone with the project checked out runs
`tools/esplab/flash_ci.sh <run-id> <port>` (described in `firmware/README.md`, "On-board
verification"). This writes the firmware over the cable and **keeps** the pairing and the WiFi.
Don't use the first-flash file `cali_fw_full.bin` for this — it erases both.

## Next step

The satellite is set up. What you can add:

- [The web UI](screenshots.md) shows every screen.
- [Auto camper](howto-auto-camper.md) switches camping mode back on after you park.
- [Sensors](howto-sensors.md) add thermometers and Victron devices, and with a thermometer the
  [cabin thermostat](howto-thermostat.md).
- [Log and backup](howto-log-and-backup.md) keeps the history and the settings.
- [How to read your van from anywhere with LoRa](howto-lora-remote-setup.md) needs the LoRa module, but no
  internet in the van.
- [How to set up the remote hub](howto-remote-hub.md) adds live values and a few commands from anywhere.
