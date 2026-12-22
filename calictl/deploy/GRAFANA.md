# Getting Camper Unit data into Grafana

calictl writes to **InfluxDB 2** (`:8086`, org `home`, bucket `buspi`), and **Grafana** (`:3000`) shows
the data. A Pi that already runs both, like buspi, starts at step 1.

## 0. Install InfluxDB and Grafana on a fresh Pi

You need a 64-bit operating system. Both web pages use plain HTTP, so open them through an SSH tunnel: it
encrypts the passwords and tokens that you enter. Keep this command running on your computer during the
setup:

```bash
ssh -N -o ExitOnForwardFailure=yes -L 8086:localhost:8086 -L 3000:localhost:3000 <user>@<pi>
```

If the command stops with `Address already in use`, your computer uses that port itself. Change the first
number of the pair, for example `-L 13000:localhost:3000`, and open `http://localhost:13000` instead.

1. Install [InfluxDB OSS v2](https://docs.influxdata.com/influxdb/v2/install/) and start its service.
2. Open `http://localhost:8086` and do the first setup. Enter `home` as the organization and `buspi` as the
   bucket: the dashboard queries this bucket name.
3. [Create two API tokens](https://docs.influxdata.com/influxdb/v2/admin/tokens/create-token/) for the
   bucket: one with read and write access for calictl, one with read access for Grafana.
4. Install [Grafana](https://grafana.com/docs/grafana/latest/setup-grafana/installation/debian/), start
   its service, and log in at `http://localhost:3000`.
5. In Grafana, [add an InfluxDB data source](https://grafana.com/docs/grafana/latest/datasources/influxdb/configure/)
   with the query language **Flux**, the URL `http://localhost:8086`, the organization `home`, the default
   bucket `buspi` and the read token.

The same applies to daily use: over the local network, `http://<pi>:3000` sends your Grafana login and
session unencrypted. Use the tunnel, or put the Pi on a
[Tailscale](https://ckeller42.github.io/open-california/raspberry-pi-setup.html#remote-access-over-tailscale-https)
network and open Grafana at the Pi's Tailscale address; Tailscale encrypts the connection.

## 1. The daemon writes to InfluxDB

There is no separate reader service: the one BLE-owning daemon, `calictl serve`
(`calictl.service`), writes to InfluxDB on every poll **when `INFLUXDB_TOKEN` is set** in its
environment file — alongside the web UI, same process, one connection.

```bash
# in the daemon's env file (/etc/opencalifornia/calictl.env for an install.sh host,
# /etc/buspi/secrets.env on the legacy buspi host) — root, 0600:
INFLUXDB_TOKEN=<read and write token>
INFLUX_URL=http://localhost:8086      # default
INFLUX_ORG=home                       # default
INFLUX_BUCKET=buspi                   # default

sudo systemctl restart calictl.service
journalctl -u calictl -f              # each poll should show the BLE read + Influx write
```

The client lib must be importable by the daemon's Python (`install.sh --with-sinks`, or
`pip install influxdb-client` into its venv).

It writes to bucket **`buspi`** as measurement **`camper`**, tagged `function`
(water/energy/cooler/…) and `vehicle=vwcamper`. Every numeric/boolean field of
the interpreted status becomes a float field (bools → 1/0).

Key fields: `water fresh_percent/waste_percent`, `energy batt2_v/soc2_level/
dcdc_charging/dcdc_power`, `cooler on/level`, `campingmode usb_charger`,
`airheater running/level/error_code`, `roof position`, plus each function's `installed`.

String enums are dropped by Influx, so two curated ones are ALSO written as numeric `<key>_code`
fields (`calictl/influx.py _ENUM_CODES`; 0 = none/ok). **Append-only — never renumber**, the
dashboard's value mappings key on them:

| field | 1 | 2 | 3 | 4 | 5 | 6 | 7 |
|---|---|---|---|---|---|---|---|
| `cooler fault_code` | error | emergency | door_open | | | | |
| `roof alert_code` | child_lock | error | sensor_error | emergency_locked | not_possible | low_battery | driving |

## 2. Grafana

Import `camper-dashboard.json` (Dashboards → Import) and select the InfluxDB data source, or add
panels with Flux like:

```flux
// Fresh water level %
from(bucket: "buspi")
  |> range(start: v.timeRangeStart, stop: v.timeRangeStop)
  |> filter(fn: (r) => r._measurement == "camper" and r.function == "water"
                       and r._field == "fresh_percent")
  |> aggregateWindow(every: v.windowPeriod, fn: last)

// Leisure battery voltage
from(bucket: "buspi")
  |> range(start: v.timeRangeStart, stop: v.timeRangeStop)
  |> filter(fn: (r) => r._measurement == "camper" and r.function == "energy"
                       and r._field == "batt2_v")
```

## Notes

- `energy batt1_*` are only valid while the engine runs; the reader already
  suppresses the engine-off sentinel (writes no `batt1_v` then), so a gap in that
  series is expected, not a fault.
- When the camper is out of range or ends the link, a poll logs "poll skipped" — a gap in the
  series, not a crash.
- Adjust cadence with `--interval <seconds>` on the unit's `ExecStart` (`calictl serve
  --interval 30` is the default); there is no `POLL_INTERVAL` env knob.
