"""device.py tests with a stubbed `bleak` — locks in the actuate arming protocol
(handshake reads -> subscribe-all -> 1003 heartbeat -> control write -> readback) and
the _session retry -> ConnectionUnavailable path, with no real BLE."""

import asyncio
import sys
import types

import pytest

from calictl import device, overrides, protocol


class _Char:
    def __init__(self, uuid, props):
        self.uuid, self.properties = uuid, props


class _Svc:
    def __init__(self, chars):
        self.characteristics = chars


class _FakeClient:
    """Records every GATT call in order; connect() can be told to fail N times first."""

    instances = []

    def __init__(self, addr, timeout=None, adapter=None):
        self.addr = addr
        self.is_connected = False
        self.calls = []  # (op, uuid, data)
        self.notified = []
        _FakeClient.instances.append(self)

    async def connect(self):
        if _FakeClient.fail_connect > 0:
            _FakeClient.fail_connect -= 1
            raise RuntimeError("le-connection-abort-by-local")
        self.is_connected = True

    async def disconnect(self):
        self.is_connected = False

    @property
    def services(self):
        # two notifiable status chars + one write-only control char
        return [
            _Svc(
                [
                    _Char(device._aux_uuid("1102"), ["read", "notify"]),
                    _Char(device._aux_uuid("1101"), ["write"]),
                    _Char(device._aux_uuid("1202"), ["read", "notify"]),
                ]
            )
        ]

    async def read_gatt_char(self, uuid):
        self.calls.append(("read", str(uuid), None))
        return bytes(6)  # any decodable payload

    async def write_gatt_char(self, uuid, data, response=None):
        self.calls.append(("write", str(uuid), bytes(data)))

    async def start_notify(self, uuid, cb):
        self.notified.append(str(uuid))


@pytest.fixture
def fake_bleak(monkeypatch):
    _FakeClient.instances = []
    _FakeClient.fail_connect = 0
    mod = types.ModuleType("bleak")
    mod.BleakClient = _FakeClient
    monkeypatch.setitem(sys.modules, "bleak", mod)
    real_sleep = asyncio.sleep

    async def _fast(*_a, **_k):  # keep sleeps instant but still yield to the loop
        await real_sleep(0)

    monkeypatch.setattr(device.asyncio, "sleep", _fast)
    return _FakeClient


def _cooler():
    f = protocol.load()
    overrides.apply(f)
    return f["cooler"]


def test_actuate_arms_then_writes(fake_bleak):
    """Actuation runs the shared arm prologue (handshake + heartbeat) before the control write.

    .. test:: Actuation runs the shared arm prologue (handshake + heartbeat) before writing
       :id: T_ACTUATE_ARM
       :links: R_ACTUATE_ARM
    """
    f = _cooler()
    frame = bytes.fromhex("3d4300000000")
    post = asyncio.run(device.CamperDevice("11:22:33:44:55:66").actuate(f, frame, verify=True))
    c = fake_bleak.instances[-1]
    reads = [u for op, u, _ in c.calls if op == "read"]
    writes = [(u, d) for op, u, d in c.calls if op == "write"]
    # handshake: version + auth chars were read
    assert device.VERSION_CHAR in reads and device.AUTH_CHAR in reads
    # subscribed to the two notifiable chars only
    assert c.notified == [device._aux_uuid("1102"), device._aux_uuid("1202")]
    # heartbeat: >=1 write to 1003, first value is the BE start counter
    hb = [d for u, d in writes if u == device.HEARTBEAT_CHAR]
    assert hb and hb[0] == device.HEARTBEAT_START.to_bytes(4, "big")
    # the control frame was written to the cooler control char
    assert (f.control_char, frame) in writes
    # verify -> read the state char back and returned a decoded dict
    assert f.state_char in reads and isinstance(post, dict)


def test_actuate_no_verify_returns_none(fake_bleak):
    f = _cooler()
    post = asyncio.run(device.CamperDevice("11:22:33:44:55:66").actuate(f, bytes(6), verify=False))
    assert post is None


def test_session_retries_then_raises(fake_bleak):
    fake_bleak.fail_connect = 99  # every connect attempt fails
    with pytest.raises(device.ConnectionUnavailable):
        asyncio.run(device.CamperDevice("11:22:33:44:55:66").read(_cooler()))


def test_read_all_skips_and_returns_bytes(fake_bleak):
    funcs = protocol.load()
    overrides.apply(funcs)
    out = asyncio.run(device.CamperDevice("11:22:33:44:55:66").read_all(funcs))
    # every function with a state_char is present as bytes
    assert out and all(isinstance(v, bytes) for v in out.values())
    assert "cooler" in out


def test_serve_poll_caches_and_interprets(fake_bleak):
    from calictl import serve

    s = serve.Server("11:22:33:44:55:66", influx_enabled=False)

    async def _run():
        s._ble = asyncio.Lock()  # normally created inside run()'s loop
        return await s.poll()

    states = asyncio.run(_run())
    assert "cooler" in states and states["cooler"]  # interpreted
    assert "cooler" in s._last  # DECODED state cached for on_command


def test_on_command_reads_state_when_cache_cold(fake_bleak):
    # H1: a cold cache must NOT build a frame from defaults (would force cooler ON);
    # on_command reads the live state first.
    from calictl import serve

    s = serve.Server("11:22:33:44:55:66", influx_enabled=False)
    s._read_only = False  # writes enabled for this actuation test

    async def _run():
        s._ble = asyncio.Lock()
        await s.on_command("cooler", "power", "off")

    assert "cooler" not in s._last
    asyncio.run(_run())
    assert "cooler" in s._last  # it did a fresh state read before actuating


def test_actuate_on_arm_false_skips_handshake_and_arm_delay(monkeypatch):
    """The persistent fast path: given a live heartbeat, a write must NOT replay the
    handshake or wait ARM_DELAY_S -- that is the entire latency win."""
    from calictl import control
    from tools.mock_unit import MockBleakClient, MockCamperUnit

    funcs = protocol.load()
    overrides.apply(funcs)
    unit = MockCamperUnit()
    unit.armed = True  # heartbeat already ticking
    client = MockBleakClient.bind(unit)("MO:CK", timeout=1)

    slept = []
    real_sleep = asyncio.sleep

    async def fake_sleep(s, *a, **k):
        slept.append(s)
        await real_sleep(0)

    monkeypatch.setattr(device.asyncio, "sleep", fake_sleep)

    async def _run():
        await client.connect()
        dev = device.CamperDevice("MO:CK")
        frame = control.build(funcs, "cooler", "power", "on", {"State": 0, "Level": 3, "Mode": 4})
        return await dev._actuate_on(client, funcs["cooler"], frame, verify=True, arm=False)

    post = asyncio.run(_run())
    assert device.ARM_DELAY_S not in slept  # no 3s arm wait
    assert post is not None and post.get("State") == 1  # write applied
    assert unit.decoded("cooler")["State"] == 1


def test_actuate_roof_stops_when_event_set(fake_bleak):
    import asyncio as _a

    from calictl import control, overrides, protocol

    funcs = protocol.load()
    overrides.apply(funcs)
    f = funcs["roof"]
    move = control.roof_frame(funcs, "open")
    stop = control.roof_frame(funcs, "stop")
    ev = _a.Event()
    ev.set()  # already-set -> loop must not stream, just STOP

    async def _run():
        dev = device.CamperDevice("11:22:33:44:55:66")
        await dev.actuate_roof(f, move, stop, verify=False, validate_s=None, stop_event=ev)
        return fake_bleak.instances[-1]

    cli = asyncio.run(_run())
    # byte 0 is the direction (bytes 1-4 are the live counter); with the event pre-set the move
    # loop never streams an open frame (dir 0x01) — only the STOP frame (dir 0x00) is written.
    dirs = [d[0] for op, u, d in cli.calls if op == "write" and u == f.control_char]
    assert 0x01 not in dirs and 0x00 in dirs


def test_actuate_roof_release_interrupts_the_inter_frame_wait(fake_bleak, monkeypatch):
    """A release mid-period sends STOP at once, not after the rest of the frame period: the wait
    between frames is ``wait_for(stop_event.wait(), period_s)``, never a plain sleep (a mutation to
    ``asyncio.sleep(period_s)`` makes this take the whole 5 s period).

    .. test:: A roof release interrupts the inter-frame wait
       :id: T_ROOF_INTERRUPTIBLE_WAIT
       :links: R_ROOF_ACTUATE
    """
    import asyncio.tasks
    import time

    from calictl import control, overrides, protocol

    monkeypatch.setattr(device.asyncio, "sleep", asyncio.tasks.sleep)  # real time: the point here
    funcs = protocol.load()
    overrides.apply(funcs)
    f = funcs["roof"]
    ev = asyncio.Event()

    async def _run():
        dev = device.CamperDevice("11:22:33:44:55:66")
        asyncio.get_running_loop().call_later(0.2, ev.set)  # the release, mid-period
        t0 = time.monotonic()
        await dev.actuate_roof(
            f,
            control.roof_frame(funcs, "open"),
            control.roof_frame(funcs, "stop"),
            period_s=5.0,
            verify=False,
            validate_s=None,
            stop_event=ev,
        )
        return time.monotonic() - t0, fake_bleak.instances[-1]

    elapsed, cli = asyncio.run(_run())
    dirs = [d[0] for op, u, d in cli.calls if op == "write" and u == f.control_char]
    assert dirs[0] == 0x01 and dirs[-1] == 0x00
    assert elapsed < 1.5, "STOP waited out the frame period (%.1fs)" % elapsed


def test_actuate_roof_stops_at_limit_position(fake_bleak, monkeypatch):
    """A move ceases (-> STOP) as soon as the roof Position reaches the direction's limit, rather
    than running to the travel cap.

    .. test:: Roof travel auto-stops at the limit position
       :id: T_ROOF_LIMIT_STOP
       :links: R_ROOF_ACTUATE
    """
    from calictl import control, overrides, protocol

    funcs = protocol.load()
    overrides.apply(funcs)
    f = funcs["roof"]
    move = control.roof_frame(funcs, "open")
    stop = control.roof_frame(funcs, "stop")
    # Position is the 4-bit field at offset 0 (MSB-first) -> high nibble. 0x10 -> Position 1 = "open",
    # the terminal for an "open" move. State-char reads report already-at-limit; other reads = zeros.
    open_payload = bytes([0x10]) + bytes(15)

    async def _read(self, uuid):
        self.calls.append(("read", str(uuid), None))
        return open_payload if str(uuid) == f.state_char else bytes(6)

    monkeypatch.setattr(fake_bleak, "read_gatt_char", _read)
    monkeypatch.setattr(device, "ROOF_LIMIT_POLL_S", 0.0)  # poll after every frame

    async def _run():
        dev = device.CamperDevice("11:22:33:44:55:66")
        await dev.actuate_roof(
            f, move, stop, verify=False, validate_s=None, limit_positions=control.roof_limit_positions("open")
        )
        return fake_bleak.instances[-1]

    cli = asyncio.run(_run())
    dirs = [d[0] for op, u, d in cli.calls if op == "write" and u == f.control_char]
    # reached the open limit right after the first frame -> exactly one move (0x01), then STOP (0x00)
    assert dirs.count(0x01) == 1 and dirs[-1] == 0x00


def test_pairing_cache_path_is_xdg_state_not_cache(monkeypatch, tmp_path):
    """The bond is durable STATE -> $XDG_STATE_HOME/calictl/pairing.json, never ~/.cache
    (XDG permits cache deletion). CALICTL_PAIRING_CACHE overrides the whole path."""
    monkeypatch.delenv("CALICTL_PAIRING_CACHE", raising=False)
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    p = device.pairing_cache_path()
    assert p == tmp_path / "state" / "calictl" / "pairing.json"
    assert ".cache" not in str(p)
    # no XDG_STATE_HOME -> ~/.local/state default
    monkeypatch.delenv("XDG_STATE_HOME", raising=False)
    assert str(device.pairing_cache_path()).endswith("/.local/state/calictl/pairing.json")
    # explicit override wins over everything
    monkeypatch.setenv("CALICTL_PAIRING_CACHE", str(tmp_path / "override.json"))
    assert device.pairing_cache_path() == tmp_path / "override.json"


def test_resolve_addr_prefers_env(monkeypatch):
    """CALICTL_ADDR env var takes precedence over the pairing cache."""
    monkeypatch.setenv("CALICTL_ADDR", "11:22:33:44:55:66")
    monkeypatch.delenv("CALICTL_PAIRING_CACHE", raising=False)
    assert device.resolve_addr() == "11:22:33:44:55:66"


def test_resolve_addr_uses_cache_when_no_env(monkeypatch, tmp_path):
    """Falls back to the pairing cache when CALICTL_ADDR is not set."""
    monkeypatch.delenv("CALICTL_ADDR", raising=False)
    cache_file = tmp_path / "pairing.json"
    cache_file.write_text('{"address": "aa:bb:cc:dd:ee:ff"}')
    monkeypatch.setenv("CALICTL_PAIRING_CACHE", str(cache_file))
    assert device.resolve_addr() == "aa:bb:cc:dd:ee:ff"


def test_resolve_addr_placeholder_when_file_missing(monkeypatch):
    """Falls back to the placeholder when the cache file does not exist."""
    monkeypatch.delenv("CALICTL_ADDR", raising=False)
    monkeypatch.setenv("CALICTL_PAIRING_CACHE", "/nonexistent/path/pairing.json")
    assert device.resolve_addr() == "AA:BB:CC:DD:EE:FF"


def test_resolve_addr_placeholder_on_malformed_json(monkeypatch, tmp_path):
    """Falls back to the placeholder when the cache JSON is malformed."""
    monkeypatch.delenv("CALICTL_ADDR", raising=False)
    cache_file = tmp_path / "pairing.json"
    cache_file.write_text("not valid json {")
    monkeypatch.setenv("CALICTL_PAIRING_CACHE", str(cache_file))
    assert device.resolve_addr() == "AA:BB:CC:DD:EE:FF"


def test_resolve_addr_placeholder_on_missing_address_field(monkeypatch, tmp_path):
    """Falls back to the placeholder when the cache JSON has no 'address' field."""
    monkeypatch.delenv("CALICTL_ADDR", raising=False)
    cache_file = tmp_path / "pairing.json"
    cache_file.write_text('{"wrong_field": "11:22:33:44:55:66"}')
    monkeypatch.setenv("CALICTL_PAIRING_CACHE", str(cache_file))
    assert device.resolve_addr() == "AA:BB:CC:DD:EE:FF"


def test_resolve_addr_placeholder_on_empty_address(monkeypatch, tmp_path):
    """Falls back to the placeholder when the cached address string is empty."""
    monkeypatch.delenv("CALICTL_ADDR", raising=False)
    cache_file = tmp_path / "pairing.json"
    cache_file.write_text('{"address": ""}')
    monkeypatch.setenv("CALICTL_PAIRING_CACHE", str(cache_file))
    assert device.resolve_addr() == "AA:BB:CC:DD:EE:FF"


def test_resolve_addr_placeholder_on_oserror(monkeypatch, tmp_path):
    """Falls back to the placeholder when the cache path is unreadable (OSError/IsADirectoryError).

    Simulates a permission-denied or directory-read scenario by pointing to a directory
    instead of a file, which raises IsADirectoryError on read_text().
    """
    monkeypatch.delenv("CALICTL_ADDR", raising=False)
    # Point the cache path to a directory, not a file -> IsADirectoryError on read_text()
    monkeypatch.setenv("CALICTL_PAIRING_CACHE", str(tmp_path))
    assert device.resolve_addr() == "AA:BB:CC:DD:EE:FF"


def test_unpaired_device_refuses_without_touching_ble(monkeypatch):
    """No bond configured (resolve_addr fell back to the placeholder): `_session` must refuse at
    once with "not paired" — NOT build a BleakClient for the bogus MAC. That client makes BlueZ run
    a full discovery for a device that can never answer, on every poll and session retry; on
    buspi's single radio it starved the pairing wizard's own connect (HCI 0x3e, 2026-09-25)."""
    fake_bleak = types.ModuleType("bleak")

    class _Forbidden:
        def __init__(self, *a, **k):
            raise AssertionError("an unpaired device must not construct a BleakClient")

    fake_bleak.BleakClient = _Forbidden
    monkeypatch.setitem(sys.modules, "bleak", fake_bleak)
    dev = device.CamperDevice(device.UNPAIRED_ADDR)
    assert dev.paired is False
    with pytest.raises(device.ConnectionUnavailable, match="^not paired"):
        asyncio.run(asyncio.wait_for(dev._session(), 1.0))  # no 3x4 s retry sleep either


def test_unpair_during_the_retries_stops_them(monkeypatch):
    """An unpair sets ``addr`` to the placeholder while a poll is inside ``_session()`` (no lock):
    the next attempt must refuse, not build a BleakClient for the placeholder."""
    fake_bleak = types.ModuleType("bleak")
    made = []

    class _Client:
        def __init__(self, addr, timeout=None, adapter=None):
            made.append(addr)

        async def connect(self):
            dev.addr = device.UNPAIRED_ADDR  # the unpair lands while this attempt runs
            raise RuntimeError("no answer")

    fake_bleak.BleakClient = _Client
    monkeypatch.setitem(sys.modules, "bleak", fake_bleak)

    async def _no_sleep(_s):
        pass

    monkeypatch.setattr(device.asyncio, "sleep", _no_sleep)
    dev = device.CamperDevice("11:22:33:44:55:66")
    with pytest.raises(device.ConnectionUnavailable, match="^not paired"):
        asyncio.run(dev._session())
    assert made == ["11:22:33:44:55:66"]


def test_paired_flag_and_placeholder_constant(monkeypatch, tmp_path):
    monkeypatch.delenv("CALICTL_ADDR", raising=False)
    monkeypatch.setenv("CALICTL_PAIRING_CACHE", str(tmp_path / "missing.json"))
    assert device.resolve_addr() == device.UNPAIRED_ADDR
    assert device.CamperDevice("11:22:33:44:55:66").paired is True


def test_session_passes_the_adapter_to_bleak(monkeypatch):
    seen = {}
    fake_bleak = types.ModuleType("bleak")

    class _Client:
        def __init__(self, addr, timeout=None, adapter=None):
            seen["adapter"] = adapter

        async def connect(self):
            return True

    fake_bleak.BleakClient = _Client
    monkeypatch.setitem(sys.modules, "bleak", fake_bleak)
    asyncio.run(device.CamperDevice("11:22:33:44:55:66", adapter="hci1")._session())
    assert seen["adapter"] == "hci1"


def test_actuate_writes_the_preface_first_on_one_armed_link(fake_bleak):
    """A preface (save_profile's SET_COLOR) goes out on the SAME client inside the SAME arm as
    the main frame: one connect, heartbeat first, then preface + commit, then frame + commit."""
    f = _cooler()
    pre, frame, commit = b"\x01\x06", b"\x01\x04", b"\x0e\x00"
    asyncio.run(
        device.CamperDevice("11:22:33:44:55:66").actuate(f, frame, verify=False, follow=commit, preface=pre)
    )
    assert len(fake_bleak.instances) == 1  # one connection
    calls = [(u, d) for op, u, d in fake_bleak.instances[0].calls if op == "write"]
    ctrl = [d for u, d in calls if u == f.control_char]
    assert ctrl == [pre, commit, frame, commit]
    first_hb = next(i for i, (u, _) in enumerate(calls) if u == device.HEARTBEAT_CHAR)
    assert first_hb < calls.index((f.control_char, pre))  # armed before the preface


def test_actuate_preface_failure_stops_the_main_frame(fake_bleak, monkeypatch):
    f = _cooler()
    pre, frame = b"\x01\x06", b"\x01\x04"
    real = _FakeClient.write_gatt_char

    async def flaky(self, uuid, data, response=None):
        if str(uuid) == f.control_char and bytes(data) == pre:
            raise RuntimeError("write failed")
        await real(self, uuid, data, response)

    monkeypatch.setattr(_FakeClient, "write_gatt_char", flaky)
    with pytest.raises(RuntimeError):
        asyncio.run(device.CamperDevice("11:22:33:44:55:66").actuate(f, frame, verify=False, preface=pre))
    assert not [d for op, u, d in fake_bleak.instances[0].calls if op == "write" and u == f.control_char]


def test_persistent_session_actuate_forwards_the_preface():
    """The daemon's main path: PersistentSession.actuate must hand the preface to _actuate_on."""
    seen = {}

    class FakeDev:
        async def _actuate_on(self, client, func, frame, **kw):
            seen.update(kw)
            return None

    sess = device.PersistentSession(FakeDev())
    sess._client = object()
    asyncio.run(sess.actuate(object(), b"\x01", preface=b"\x02", follow=b"\x03"))
    assert seen["preface"] == b"\x02" and seen["follow"] == b"\x03"
