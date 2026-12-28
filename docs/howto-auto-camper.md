# How to restore camping mode after a drive

The camper unit switches camping mode off when you start the engine, and does not allow it while the
ignition is on. **Auto camper** remembers what was on and switches it back on after you park: camping mode,
the rear USB ports and the front-door light setting.

## Switch it on or off

| Device | Where | Default |
|---|---|---|
| **ESP32 satellite** | **⋮ → Device status → Satellite settings**, the card **Restore camping after you park** | on |
| **Raspberry Pi** | the **Camping mode** screen, **Restore camping after you park** | off; it also needs `--enable-writes` ([web UI](raspberry-pi-setup.md#web-ui)) |

You need it on one device only. If both have it on, that does no harm.

```{image} https://raw.githubusercontent.com/ckeller42/open-california/screenshots/docs/screenshots/satellite-auto-camper.png
:width: 300
:alt: Restore camping after you park — the Auto camper switch
```

## What it does

1. You start the engine while camping mode is on. The page shows *⟳ will restore on park*.
2. You park and switch the ignition off.
3. Within about two minutes, camping mode comes back on, with the settings from before the drive.

It does **not** switch camping mode on when:

- camping mode was off before the drive, or you switched it off yourself;
- the second battery is below 20 %, or the camper unit warns about the battery;
- three tries failed, or the two minutes are over. Then switch camping mode on by hand.

The satellite's version is tested on simulated drives; a real drive is not confirmed yet. The technical
details are in [Auto camper mode](firmware.md#auto-camper-mode-r_fw_auto_camper).
