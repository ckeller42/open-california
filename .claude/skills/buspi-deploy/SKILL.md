---
name: buspi-deploy
description: Sync calictl changes to the buspi Raspberry Pi (the BLE owner), restart the daemon, and live-verify over BLE. Use when testing a semantics/control/device change on the real vehicle, or reading live status with a direct calictl run (stop the daemon first: it owns buspi's link).
---

# Deploy + live-verify on buspi

buspi (`ssh buspi`, also Tailscale (LAN address redacted)) is the **single BLE owner**. It runs
`calictl serve` as a systemd unit under `~/solix-env`; it owns buspi's `hci0` link to the unit
(one link from buspi). The unit serves several centrals at once (buspi, the ESP, the phone app).

## Deploy (git pull + restart)

buspi's `~/open-california` **is a git checkout** (verified HEAD tracks `main`), so deploying
merged code is a pull + a scoped, passwordless restart — no scp, no interactive sudo:

```sh
ssh buspi 'cd ~/open-california && git checkout main && git pull --ff-only && \
           sudo -n systemctl restart calictl.service && sleep 2 && systemctl is-active calictl.service'
```

Never `git checkout <sha>` on buspi (detached HEAD trips other sessions); verify with `git log -1` and `curl -s localhost:8088/api/state`.

The restart/stop/start of `calictl.service` are the ONLY passwordless sudo verbs (scoped rule in
`calictl/deploy/calictl-restart.sudoers`); every other `sudo` (editing `/etc/buspi/*.env`, installing
files) still prompts for the box password.

## Live read / actuate loop (direct calictl run on buspi)

```sh
# 1) serve owns buspi's link to the unit — stop the daemon first
ssh buspi 'sudo -n systemctl stop calictl.service && sleep 1'

# 2) read or actuate (the phone app may stay connected; close it only while pairing)
ssh buspi 'cd ~/open-california && ~/solix-env/bin/python -m calictl get energy'
ssh buspi 'cd ~/open-california && ~/solix-env/bin/python -m calictl set cooler power on'

# 3) ALWAYS restart the daemon afterwards
ssh buspi 'sudo -n systemctl start calictl.service && sleep 2 && systemctl is-active calictl.service'
```

## BLE address resolution + persistence

The real BLE address is NOT in the code (placeholder `AA:BB:CC:DD:EE:FF`). `device.resolve_addr()`
resolves it, in order: **1.** `CALICTL_ADDR` env → **2.** the pairing cache
`~/.local/state/calictl/pairing.json` (XDG_STATE_HOME — durable state, NOT `~/.cache`; written by
the guided-pairing wizard's `persist_bond()`, cleared by unpair — reboot-durable) → **3.**
placeholder. The systemd unit currently loads `CALICTL_ADDR`
from `/etc/buspi/calictl.env`; a manual `calictl` run has no env, so source it (without printing
it) first, or rely on the cache once migrated:

```sh
export CALICTL_ADDR=$(sudo grep -oP "(?<=CALICTL_ADDR=).*" /etc/buspi/calictl.env)
~/solix-env/bin/python -m calictl get cooler      # or pass --addr "$CALICTL_ADDR"
```

### One-time migration: env → cache (APPLIED on buspi 2026-08-31; procedure kept for re-provisioning)

So that the wizard's unpair actually survives a reboot (env-first would otherwise re-target the
removed bond), make the pairing cache the source and stop setting the env var. Already done on the
current buspi (cache seeded, `CALICTL_ADDR` removed, daemon polling from cache; env backed up at
`/etc/buspi/calictl.env.bak-pre-cache-migration`). Re-run only on a fresh box:

```sh
# 1) seed the cache from the current env addr (cache is home-owned; the read needs the box
#    sudo password, so this is interactive) — additive, no risk
ssh -t buspi 'A=$(sudo grep -oP "(?<=CALICTL_ADDR=).*" /etc/buspi/calictl.env) && \
           mkdir -p ~/.local/state/calictl && printf "{\"address\": \"%s\"}" "$A" > ~/.local/state/calictl/pairing.json'
# 2) verify resolution still finds it with NO env set
ssh buspi 'cd ~/open-california && env -u CALICTL_ADDR ~/solix-env/bin/python -c \
           "from calictl.device import resolve_addr; print(resolve_addr()[:8]+\"…\")"'
# 3) drop the CALICTL_ADDR line from the unit env (needs the box sudo password — interactive)
ssh -t buspi 'sudo sed -i "/^CALICTL_ADDR=/d" /etc/buspi/calictl.env && sudo -n systemctl restart calictl.service'
```

`CALICTL_ADDR` then reverts to a pure manual override (dev boxes, forcing a target).

## After a buspi reboot, or when pairing/reconnect fails

- Run `~/prepair.sh` first (a reboot restarts the other BLE readers; `hci0` is left stuck discovering and connects fail), then pair. The unit's passkey window is **30 s**; a late code gives `Authentication Canceled`.
- buspi is pinned to kernel 6.18.34 (6.18.50 never reconnects: no `LE Create Connection` in btmon). After any kernel upgrade run `sudo tools/kernel_ble_check.sh` with the unit awake (exit 0 = OK, 1 = regression). Details: `docs/raspberry-pi-setup.md` "Known issue".
- A stale one-sided bond self-heals since #200; after `reset` also `bluetoothctl remove <addr>` if bluetoothd was not restarted.
- Stuck scan: restart `bluetooth`. A dead target address after reboot = empty `~/.local/state/calictl/pairing.json` (above).

## Notes

- Long BLE ops (`get`, `set`, actuate) take ~10-60 s; run detached with a log + poll, or use
  `timeout 70`. `set` competes with the daemon for buspi's link — stop the daemon for clean reads.
- buspi can drop off the network (travel router); if `ssh buspi` times out, try the Tailscale
  IP, and if still down, report and wait rather than retrying forever.
- The APK lives at `buspi:~/apks/de.volkswagen.CaliforniaOnTour.apk` (gitignored source).
- `sudo` on buspi needs the box password EXCEPT restart/stop/start of `calictl.service` (passwordless, scoped `calictl/deploy/calictl-restart.sudoers`); secrets in `/etc/buspi/*.env` (root, 0600).
- Grafana dashboards don't auto-update; push from buspi with `calictl/deploy/push_dashboard.py`.
- The web UI **can** be served over **HTTPS on the tailnet** via `tailscale serve` (proxying
  `127.0.0.1:8088`) at `https://<pi-name>.<tailnet>.ts.net/` — tailnet-only, valid LE cert,
  persistent across reboots (survives a `tailscaled` restart, verified). It's a toggle the owner
  flips; **check current state with `sudo tailscale serve status`** rather than assuming. Enable:
  `sudo tailscale serve --bg 8088`; disable: `sudo tailscale serve --https=443 off` (all need
  sudo/the box password). **Never `tailscale funnel`** it (that publishes the unauthenticated,
  write-capable UI to the public internet; confirm `AllowFunnel` is None). User-facing setup
  guide: `docs/raspberry-pi-setup.md` → "Remote access over Tailscale".

## Flash the ESP32 satellite from buspi

Recovery only (normal updates are OTA, `ship-a-change`): buspi can flash the CoreS3 when it is plugged into one of its USB ports (it shows up as
`/dev/ttyACM0`; `pi` is in `dialout`, ModemManager is off). Ready since 2026-10-08:
`~/esp-venv` with esptool 5.4.0 (the same as thinky), `gh` logged in.

```sh
ssh buspi '~/open-california/tools/esplab/flash_ci.sh <ci-run-id> /dev/ttyACM0'              # run id, never `main`
ssh buspi '~/open-california/tools/esplab/esp_cmd.py /dev/ttyACM0 2 status'                   # console, no reset
ssh buspi '~/open-california/tools/esplab/esp_cmd.py /dev/ttyACM0 --tail 120'               # timestamped log, no reset
```

After a merge, pick the run id and verify as in the `ship-a-change` skill (`flash_ci.sh main` can
silently flash the previous build).

The flash keeps the ESP's NVS (WiFi credentials, bond). Never flash while a control command or a
pairing runs on the satellite.
