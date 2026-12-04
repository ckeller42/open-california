"""The web server of the real esp32s3 image in QEMU: ``cali_web`` on ``cali_net`` over QEMU's Ethernet.

The QEMU image has no WiFi radio. With ``CONFIG_CALI_QEMU_ETH`` (probe build only) ``net_esp.c`` gives the WiFi
runner a station on QEMU's OpenCores Ethernet (open_eth, DHCP from QEMU's user network): ``sta_start`` takes any
credentials and its DHCP lease is the join (``STA_GOT_IP``), ``ap_start`` brings up nothing and reports the
setup hotspot up. So the real WiFi state machine decides the mode, as on the board: a fresh flash is in setup
mode, ``wifi set <ssid> <psk>`` (the console) joins and the station gates (``wifi_mode() == STATION``) open, a
reboot joins again from NVS, ``wifi forget`` goes back to setup mode. The sockets are the real lwIP ones of
the release image. The host reaches port 80 through QEMU's ``hostfwd`` (``run_qemu.sh``, ``CALI_QEMU_HTTP_PORT``).

Skipped unless ``CALI_QEMU=1`` (CI job ``firmware-qemu``).
"""

import base64
import gzip
import json
import time

from .api_shape import DEVICE_KEYS, STATE_KEYS

CONFIRM = {"confirm": True}


def _this_boot(s, prefix, timeout):
    """Wait for a line of this boot. On a loaded host (CI runs four QEMUs at once) the Ethernet lines can
    come before the boot's STATE, so a line that an earlier expect passed over counts too."""
    boot = max(i for i, line in enumerate(s.log) if line.startswith("ESP-ROM:"))
    if not any(line.startswith(prefix) for line in s.log[boot:]):
        s.expect(prefix, timeout=timeout)


def _up(s):
    """Boot to idle and wait for the Ethernet lease."""
    s.expect("STATE", lambda v: v["state"] == "idle", timeout=90)
    _this_boot(s, "LOG eth: up 10.0.2.", timeout=90)


def _station(s, first=True):
    """Station mode: ``first`` joins with console credentials; else the boot rejoins from NVS."""
    if first:
        s.send("wifi set qemu-eth example-psk-1")
        s.expect("LOG wifi: online 10.0.2.", timeout=60)
    else:
        _this_boot(s, "LOG wifi: online 10.0.2.", timeout=60)


def _get_json(s, path, timeout=60.0):
    """GET path until the server answers (the forward accepts before the image listens), as JSON."""
    end = time.monotonic() + timeout
    while True:
        try:
            st, h, body = s.http("GET", path)
            assert st == 200, (st, body)
            return json.loads(body)
        except (ConnectionError, OSError, AssertionError):
            if time.monotonic() > end:
                raise
            time.sleep(1)


def _post(s, path, body):
    st, _, raw = s.http("POST", path, body)
    return st, json.loads(raw)


def test_api_state_and_the_web_ui_bundle(qemu):
    """``GET /api/state`` answers the device object in station mode; ``GET /`` serves the gzip bundle.

    .. test:: The real image serves /api/state and the web UI over its lwIP sockets (QEMU tier)
       :id: T_FW_QEMU_WEB_STATE
       :links: R_FW_HTTP_STATUS, R_FW_SHARED_UI
    """
    s = qemu.boot(http=True)
    _up(s)
    _station(s)
    v = _get_json(s, "/api/state")
    assert STATE_KEYS <= set(v), v.keys()
    dev = v["device"]
    assert DEVICE_KEYS <= set(dev), DEVICE_KEYS - set(dev)
    assert dev["wifi"]["mode"] == "station" and dev["wifi"]["ip"].startswith("10.0.2."), dev["wifi"]
    assert dev["pairing"]["state"] == "idle", dev["pairing"]
    assert dev["uptime_ms"] > 0
    st, h, body = s.http("GET", "/")
    assert st == 200
    assert h["content-encoding"] == "gzip" and h["content-type"].startswith("text/html"), h
    page = gzip.decompress(body).decode()
    assert page.lstrip().lower().startswith("<!doctype html") and "</html>" in page


def test_a_setting_survives_a_reboot(qemu):
    """``POST /api/experimental`` (station only) stores ``exp_sensors`` in NVS; the next boot rejoins from NVS
    and ``/api/state`` shows the switch on.

    .. test:: A web setting is stored in real NVS and shows again after a reboot (QEMU tier)
       :id: T_FW_QEMU_WEB_SETTING_REBOOT
       :links: R_FW_EXPERIMENTAL
    """
    s = qemu.boot(http=True)
    _up(s)
    _station(s)
    assert _get_json(s, "/api/state")["device"]["experimental"]["sensors"] is False
    assert _post(s, "/api/experimental", {"sensors": True}) == (200, {"ok": True, "sensors": True})
    s.stop()
    s2 = qemu.boot(http=True)  # same flash.bin
    assert s2.expect("LOG exp: sensors", timeout=90) == "on"
    _up(s2)
    _station(s2, first=False)
    assert _get_json(s2, "/api/state")["device"]["experimental"]["sensors"] is True


def test_settings_backup_restores_after_a_reboot(qemu):
    """Backup in station mode, change the setting, forget the WiFi (a fresh board: setup mode), restore; the
    image restarts by itself, rejoins with the restored WiFi and shows the backed-up setting.

    .. test:: The settings backup round-trips through restore and a restart in the real image (QEMU tier)
       :id: T_FW_QEMU_BACKUP_RESTORE
       :links: R_FW_SETTINGS_BACKUP
    """
    s = qemu.boot(http=True)
    _up(s)
    _station(s)
    _get_json(s, "/api/state")
    assert _post(s, "/api/experimental", {"sensors": True})[0] == 200
    st, backup = _post(s, "/api/backup", CONFIRM)
    assert st == 200, backup
    assert backup["format"] == "oc-backup/1"
    assert base64.b64decode(backup["kv"]["exp_sensors"]) == b"\x01"
    assert base64.b64decode(backup["kv"]["wifi_ssid"]) == b"qemu-eth"
    assert _post(s, "/api/experimental", {"sensors": False})[0] == 200  # the change
    s.send("wifi forget")
    s.expect("LOG wifi: credentials cleared", timeout=30)
    assert _get_json(s, "/api/state")["device"]["wifi"]["mode"] == "setup"
    st, r = _post(s, "/api/restore", backup)
    assert st == 200 and r["ok"] is True, r
    assert "exp_sensors" in r["restored"] and "wifi_ssid" in r["restored"], r
    s.expect("ESP-ROM:", timeout=60)  # the image restarts after the answer
    assert s.expect("LOG exp: sensors", timeout=90) == "on"
    _up(s)
    _station(s, first=False)
    dev = _get_json(s, "/api/state")["device"]
    assert dev["wifi"]["mode"] == "station" and dev["experimental"]["sensors"] is True, dev
