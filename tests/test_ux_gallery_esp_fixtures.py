"""The ESP page fixtures behind the docs screenshots keep the firmware handlers' JSON shape.

``tools.ux_gallery --esp`` renders ``docs/screenshots/esp-setup-page.png``
from a stdlib stub serving canned ``/api/state`` + ``/api/wifi`` JSON. These tests pin the canned key
sets to the ones ``tests/firmware/test_web_handlers.py`` asserts of the real C handlers (``web.c``)
— one shared copy, ``tests/firmware/api_shape.py`` — and check the stub serves the exact generated page bytes the firmware embeds — so the figures in
``docs/howto-esp-wifi-setup.md`` cannot drift from what the device serves. Stdlib only (no browser).

.. test:: The ESP docs-screenshot fixtures match the firmware API shape
   :id: T_FW_ESP_SCREENSHOT_FIXTURES
   :links: R_FW_HTTP_STATUS
"""

import json
import urllib.request

import pytest

from tests.firmware.api_shape import (
    AP_KEYS,
    BATTERY_KEYS,
    BLE_DIAG_KEYS,
    BLE_KEYS,
    CONTROL_KEYS,
    DEVICE_DIAG_KEYS,
    DEVICE_KEYS,
    DISPLAY_DIAG_KEYS,
    DISPLAY_KEYS,
    ENERGY_KEYS,
    EXPERIMENTAL_KEYS,
    EXT_ENTRY_KEYS,
    FLOG_KEYS,
    LINK_KEYS,
    OTA_KEYS,
    PAIRING_API_KEYS,
    PAIRING_KEYS,
    RES_KEYS,
    SD_DIAG_KEYS,
    SD_KEYS,
    SENSOR_CFG_KEYS,
    SENSORS_KEYS,
    STATE_DIAG_KEYS,
    STATE_KEYS,
    STATE_WIFI_KEYS,
    TIME_DIAG_KEYS,
    TIME_KEYS,
    WIFI_GET_KEYS,
    WIFI_KEYS,
)
from tools import ux_gallery


@pytest.fixture(scope="module")
def fixtures():
    return ux_gallery.esp_fixtures()


@pytest.mark.parametrize("mode", ["setup", "station", "satellite"])
def test_state_fixture_shape(fixtures, mode):
    """The fixtures are the ``?diag=1`` reply (R_FW_STATE_DIAG): the plain members + the diagnostics."""
    state = fixtures[mode]["/api/state"]
    d = state["device"]
    assert set(state) == STATE_KEYS | STATE_DIAG_KEYS | (
        {"ext"} if d["experimental"]["sensors"] else set()
    )  # ext only while on
    assert set(d) == DEVICE_KEYS | DEVICE_DIAG_KEYS
    assert set(d["ble"]) == BLE_KEYS | BLE_DIAG_KEYS
    assert set(d["pairing"]) == PAIRING_KEYS
    assert set(d["link"]) == LINK_KEYS
    assert set(d["ota"]) == OTA_KEYS
    assert set(d["time"]) == TIME_KEYS | TIME_DIAG_KEYS
    assert set(d["experimental"]) == EXPERIMENTAL_KEYS and set(d["energy"]) == ENERGY_KEYS
    assert d["energy"]["boot"] == d["time"]["boot"]  # both are cali_time_boot()
    assert (
        set(d["sd"]) == SD_KEYS | SD_DIAG_KEYS
        and set(d["flog"]) == FLOG_KEYS
        and set(d["res"]) == RES_KEYS
        and set(d["battery"]) == BATTERY_KEYS
        and set(d["display"]) == DISPLAY_KEYS | DISPLAY_DIAG_KEYS
    )
    assert set(d["control"]) == CONTROL_KEYS and d["control"]["writes"] is (mode != "setup")
    assert set(d["wifi"]) == STATE_WIFI_KEYS and d["wifi"]["mode"] == (
        "station" if mode == "satellite" else mode
    )
    assert d["uptime_ms"] == state["t"]
    pairing = fixtures[mode]["/api/pairing"]  # GET /api/pairing: calictl's snapshot, as web.c
    assert set(pairing) == PAIRING_API_KEYS and pairing["radio_busy"] is False
    assert {k: pairing[k] for k in PAIRING_KEYS} == d["pairing"]


def test_sensors_fixture_shape(fixtures):
    """The satellite mode has the sensor track on: /api/sensors (Satellite settings › Sensors) names the same
    readings /api/state's ext carries."""
    sens, ext = fixtures["satellite"]["/api/sensors"], fixtures["satellite"]["/api/state"]["ext"]
    assert set(sens) == SENSORS_KEYS and all(set(c) == SENSOR_CFG_KEYS for c in sens["configured"])
    assert all(EXT_ENTRY_KEYS <= set(e) for e in ext.values())
    assert {
        c["alias"]: dict(c["value"], type=c["type"], age_s=c["last_seen_s"]) for c in sens["configured"]
    } == ext


@pytest.mark.parametrize("mode", ["setup", "station", "satellite"])
def test_wifi_fixture_shape(fixtures, mode):
    w = fixtures[mode]["/api/wifi"]
    assert set(w) == WIFI_GET_KEYS
    assert {k: w[k] for k in WIFI_KEYS} == {
        k: fixtures[mode]["/api/state"]["device"]["wifi"][k] for k in WIFI_KEYS
    }
    for ap in w["scan"]:
        assert set(ap) == AP_KEYS


def test_station_fn_is_codec_decoded(fixtures):
    from calictl import overrides, protocol

    funcs = protocol.load()
    overrides.apply(funcs)
    fn = fixtures["station"]["/api/state"]["fn"]
    assert list(fn) == sorted(fn) and fn  # CODEC_CHARS (sorted) order
    for name, fields in fn.items():
        placed = {f.name for f in funcs[name].state_fields if f.placed}
        assert set(fields) == placed  # a whole frame, decoded


def test_stub_serves_like_the_firmware(fixtures):
    from tools import gen_c_dict

    with open(ux_gallery.ESP_PAGE, "rb") as f:
        page = f.read()
    with open(ux_gallery.APP_BUNDLE_HEADER, encoding="utf-8") as f:
        bundle = gen_c_dict.header_array_bytes(f.read())
    with ux_gallery.EspStub("station") as stub:
        with urllib.request.urlopen(stub.base + "/", timeout=5) as r:  # urllib does not gunzip
            assert r.headers["Content-Encoding"] == "gzip" and r.read() == bundle
        with urllib.request.urlopen(stub.base + "/device", timeout=5) as r:
            assert r.read() == page
        for path in ("/api/state?diag=1", "/api/wifi"):
            with urllib.request.urlopen(stub.base + path, timeout=5) as r:
                assert json.load(r) == json.loads(json.dumps(fixtures["station"][path.split("?")[0]]))
        with urllib.request.urlopen(stub.base + "/api/state", timeout=5) as r:  # the plain poll: no diag
            assert json.load(r) == ux_gallery.state_without_diag(fixtures["station"]["/api/state"])
        stub.mode = "setup"  # web.c: the UI bundle at / in every mode, the recovery page at /device
        with urllib.request.urlopen(stub.base + "/", timeout=5) as r:
            assert r.headers["Content-Encoding"] == "gzip" and r.read() == bundle
        with urllib.request.urlopen(stub.base + "/device", timeout=5) as r:
            assert r.read() == page


def test_stub_diag_split_is_the_firmwares():
    """The stub strips from a plain /api/state exactly the members web.c sends only with ?diag=1."""
    assert ux_gallery.STATE_DIAG == {
        (): STATE_DIAG_KEYS,
        ("device",): DEVICE_DIAG_KEYS,
        ("device", "time"): TIME_DIAG_KEYS,
        ("device", "sd"): SD_DIAG_KEYS,
        ("device", "ble"): BLE_DIAG_KEYS,
        ("device", "display"): DISPLAY_DIAG_KEYS,
    }


def test_espstub_first_setup_flips_to_station_pending_and_done_clears_it():
    import json
    import urllib.request

    from tools import ux_gallery

    def post(stub, path, body):
        r = urllib.request.Request(
            stub.base + path, json.dumps(body).encode(), {"Content-Type": "application/json"}
        )
        return json.load(urllib.request.urlopen(r))

    def pending(stub):
        return json.load(urllib.request.urlopen(stub.base + "/api/state"))["device"]["setup"]["pending"]

    with ux_gallery.EspStub("setup") as s:
        s.joins = True
        assert pending(s) is False
        post(s, "/api/wifi", {"ssid": "van", "psk": "secret123"})
        assert s.mode == "station" and pending(s) is True
        assert post(s, "/api/setup", {"done": True}) == {"ok": True} and pending(s) is False
