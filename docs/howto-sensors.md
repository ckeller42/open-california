# How to add sensors

The {term}`satellite` can read Bluetooth sensors that are not part of the camper: thermometers and Victron
devices. It only listens to them and never connects. Their values join the screens of the web UI, its log
and, for Victron, the LoRa message.

Before you start: the satellite is [on your WiFi](howto-esp-wifi-setup.md). If you add the sensors in the
setup wizard, you do not need this page.

## What works

| Device | You see | Where |
|---|---|---|
| **Govee thermometer** (H5074, H5075, H5101, H5102, H5171, H5174, H5177, H5179) | temperature, humidity, a warning when its battery is low | Vehicle screen |
| **Victron SmartSolar** charger | solar power, charge phase, yield today | Energy screen |
| **Victron Battery Sense** | battery voltage and temperature | Energy screen |

Some H5179 thermometers send a form that the satellite does not read; such a thermometer does not appear in
the list. For a thermometer outside the van, and a good place for it, see
[Outside thermometer](hardware.md#outside-thermometer).

## Add a sensor

1. Open the satellite's page, then **⋮ → Device status → Satellite settings**.
2. In the **Sensors** card, switch the sensors on. They are off by default.
3. Wait until the sensor appears in the list. The satellite listens for 5 seconds, about once a minute.
4. Tap **Add** and give the sensor a name: `a`–`z`, `0`–`9`, `-` and `_`, for example `cabin`.
5. **Victron only:** enter the device's key. In VictronConnect open the device, then **⋮ → Product info →
   Instant readout details → Show**, and copy the key.
6. Tap **OK**. The values appear within about a minute.

With **Rename** you can later change the name, and add a display name with spaces and umlauts.

```{image} https://raw.githubusercontent.com/ckeller42/open-california/screenshots/docs/screenshots/optional-thermometers-vehicle.png
:width: 300
:alt: Vehicle screen with a cabin and an outside thermometer
```

```{image} https://raw.githubusercontent.com/ckeller42/open-california/screenshots/docs/screenshots/optional-victron-energy.png
:width: 300
:alt: Energy screen with the Victron rows
```

## If something looks wrong

| You see | What to do |
|---|---|
| The sensor is not in the list | Bring it closer to the satellite and wait a minute. While you pair the camper, the satellite does not listen for sensors. |
| The key is refused | Copy it again from VictronConnect: it has 32 characters, `0`–`9` and `a`–`f`. |
| Victron values make no sense | The key is wrong although the satellite accepted it. Compare the values with VictronConnect, remove the sensor and add it with the right key. |
| 🕒 and a time next to a value | The satellite has not heard the sensor for more than 10 minutes. Check the sensor's battery and its distance. |

The technical details are in [External sensors](firmware.md#external-sensors-r_fw_sensors).

## Next step

With a thermometer in the cabin, you can use the [cabin thermostat](howto-thermostat.md).
