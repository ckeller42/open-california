# How to use the cabin thermostat

The {term}`satellite` can hold the cabin at a target temperature: it measures with a Govee thermometer and
changes the level of the air heater.

```{warning}
**Experimental, and off until you switch it on.** The thermostat starts and controls a fuel-burning heater.
Its settings are not tuned for every van. The heater's own safety functions stay in charge; the satellite
never bypasses them. Follow the safety rules in your vehicle's manual.
```

## What you need

- An air heater in the van, and the satellite [paired with the camper unit](howto-esp-wifi-setup.md).
- A Govee thermometer in the cabin, [added to the satellite](howto-sensors.md). Without one, the thermostat
  card does not show.
- The ignition off, and camping mode on or shore power connected.

## Heat to a temperature

1. Open the satellite's page and the **Air heater** screen. The **Thermostat** card is on it.
2. Choose the thermometer under **Regulate on**. A second one can be the **Backup**, for when the first
   sends no values.
3. Set the target with − and +, from 5 to 30 °C.
4. Choose the run time: 10 to 120 minutes, or **Night**.
5. Switch **AUTO** on. The page asks for a confirmation every time; read it and confirm.

The card then shows the heater level and when the run ends. While it heats, it also estimates when the
target is reached.

```{image} https://raw.githubusercontent.com/ckeller42/open-california/screenshots/docs/screenshots/optional-thermostat-card.png
:width: 300
:alt: The thermostat card — AUTO on, cabin and target temperature, time to target
```

## Heat through the night

With **Night**, the heater runs without an end time, and only you can allow that at the van's own panel:

1. Choose **Night**, switch **AUTO** on and confirm.
2. On the camper unit's panel, switch on {term}`Dauerbetrieb` and answer its question with *Ja*.
3. The thermostat takes over and holds the target until you switch **AUTO** off.

## Stop

Switch **AUTO** off. This stops the heater and needs no confirmation. If the satellite has no connection to
the camper unit at that moment, the card says *Stopping the heater — waits for the link*. In that case,
switch the heater off at the van's panel.

AUTO also ends by itself:

- **Someone changes the heater by hand**, at the panel, in an app or with the level slider: AUTO ends, but
  **the heater keeps running** as it was set. Switch it off yourself if you want it off.
- **The battery is low:** the satellite stops the heater.
- **The run time is over:** the heater stops, and AUTO ends.

If the thermometer sends no values and there is no backup, AUTO stays on and the heater goes to its lowest
allowed level until the values return.

## AUTO cannot be switched on

The card names the reason under the switch:

| Reason | What to do |
|---|---|
| *Camping mode is off* | Switch camping mode on, or connect shore power. The thermostat never switches camping mode on itself. |
| *Choose a thermometer first* | Choose one under **Regulate on**. |
| *Ignition is on or not known yet* | Switch the ignition off, or wait for the next reading. |
| *Stop the timer first* | Cancel the heater's start timer. |
| *Heater fault — AUTO not started* | Look at the van's panel: the heater reports a fault. |

How the thermostat decides, with all formulas: {doc}`thermostat-controller`.
