# How to keep a log and back up the settings

This page is for the {term}`satellite`. The Raspberry Pi keeps its history in InfluxDB instead
([Grafana setup](https://github.com/ckeller42/open-california/blob/main/calictl/deploy/GRAFANA.md)).

## The log

The satellite records every value that the camper unit and your sensors send. You do not switch this on.

| Where | How long it reaches back |
|---|---|
| a **microSD card** (FAT32) | decades on a 32 GB card |
| without a card: the satellite's **own flash** | about the last three days |

When the space runs out, the oldest entries are deleted first. The **Storage** row under **⋮ → Device
status** shows which one is in use and how much is free. A card that you put in later is found within 5
minutes.

If you also run a Raspberry Pi, it can [fill the gaps in its history](raspberry-pi-setup.md#esp-ingest-gap-fill)
from this log.

## Back up the settings

One file holds the satellite's settings: WiFi, sensors, thermostat, screen and remote hub.

```{warning}
The file holds your WiFi password, the hub passwords and the sensor keys in plain text. Keep it private, and
delete it when you no longer need it.
```

1. Open the satellite's page on your home WiFi, then **⋮ → Device status → Satellite settings**.
2. In the card **Settings backup**, tap **Download settings backup** and confirm.
3. Your browser saves a file named `oc-backup-….json`.

## Move the settings to a new satellite

A backup goes only onto a satellite that is not set up yet.

1. [Flash the new board](howto-esp-first-flash.md) and join its setup hotspot, as in
   [First-time setup](howto-esp-wifi-setup.md#first-time-setup).
2. In the wizard's **WiFi** step, choose **Restore from backup file** and select the file.
3. The satellite restarts and joins your home WiFi.
4. [Pair it with the camper unit](howto-esp-wifi-setup.md#pair-the-satellite-with-your-camper-unit). The
   pairing cannot be copied to another board.
5. If you use LoRa, [set it up again](howto-lora-remote-setup.md): its keys are not in the file.

Backup and restore are tested in simulation, not yet on a real board. Keep the old satellite until the new
one runs.

The technical details are in [SD log](firmware.md#sd-log-r_fw_sd_log) and
[Settings backup](firmware.md#settings-backup-r_fw_settings_backup).
