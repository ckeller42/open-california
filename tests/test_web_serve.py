import asyncio

from calictl import control, observer, overrides, protocol, serve


def _funcs():
    f = protocol.load()
    overrides.apply(f)
    return f


def test_observer_logs_transitions_and_bursts_on_engine_start(capsys):
    """CampingObserver: first poll is a silent baseline; a later change logs one 'camping-watch'
    line; and an engine-start edge (ignition OR dcdc_charging rising) starts the fast-poll burst.
    It NEVER actuates — a unit test of the extracted observer, no Server scaffolding needed.

    .. test:: The observer logs transitions and bursts on an engine-start edge
       :id: T_CAMPING_OBSERVER
       :links: R_CAMPING_OBSERVER
    """
    obs = observer.CampingObserver(_funcs())
    base = {
        "vehicle": {"ignition_on": False},
        "energy": {"dcdc_charging": False, "soc2_pct": 80, "dcdc_current": 0, "batt2_current": 0.0},
        "campingmode": {"master_on": True, "usb_charger": True, "lights_on": False, "enable": False},
    }
    obs.observe(base)  # baseline poll -> nothing logged, no burst
    assert obs.poll_interval(30) == 30  # no burst
    assert capsys.readouterr().out == ""
    # engine start: ignition + dcdc rise, camping sheds -> one log line + a burst armed
    started = {
        "vehicle": {"ignition_on": True},
        "energy": {"dcdc_charging": True, "soc2_pct": 80, "dcdc_current": 30, "batt2_current": 12.0},
        "campingmode": {"master_on": False, "usb_charger": False, "lights_on": False, "enable": True},
    }
    obs.observe(started)
    out = capsys.readouterr().out
    assert "camping-watch:" in out and "master_on 1->0" in out and "ignition 0->1" in out
    assert obs.poll_interval(30) == 3  # fast-poll burst armed by the engine-start edge (3 s default)


def test_push_observer_logs_camping_change(capsys, monkeypatch):
    """CampingObserver.on_push: a pushed 1202 frame that changes camping master logs one
    'camping-push' line; the first push is a silent baseline; a non-watched char is ignored.
    Change-detection is what we test here (decode/interpret are covered elsewhere)."""
    funcs = _funcs()
    obs = observer.CampingObserver(funcs)
    ch = str(funcs["campingmode"].state_char).lower()
    seq = [
        {"master_on": True, "usb_charger": True, "lights_on": False, "enable": False},
        {"master_on": False, "usb_charger": True, "lights_on": False, "enable": False},
    ]
    i = {"n": 0}

    def fake_interp(fn, decoded):
        r = seq[min(i["n"], len(seq) - 1)]
        i["n"] += 1
        return r

    monkeypatch.setattr(observer.semantics, "interpret", fake_interp)
    monkeypatch.setattr(observer.protocol, "decode", lambda f, d: d)
    obs.on_push(ch, b"\x00")  # baseline push -> silent
    assert capsys.readouterr().out == ""
    obs.on_push(ch, b"\x00")  # master 1->0 -> one line
    assert "camping-push[campingmode]: master_on 1->0" in capsys.readouterr().out
    obs.on_push("0000dead-0000-1000-8000-00805f9b34fb", b"\x00")  # unwatched char -> ignored
    assert capsys.readouterr().out == ""


def test_push_observer_logs_cooler_quiet_time_change(capsys, monkeypatch):
    """A pushed 1102 cooler frame that changes the quiet-time schedule logs one line — the live
    probe for whether the unit BROADCASTS night-timer changes (issue #99). First push = baseline."""
    funcs = _funcs()
    obs = observer.CampingObserver(funcs)
    ch = str(funcs["cooler"].state_char).lower()
    seq = [
        {
            "on": True,
            "level": 3,
            "quiet_scheduled": False,
            "quiet_from": 0,
            "quiet_to": 0,
            "timer_active": False,
        },
        {
            "on": True,
            "level": 3,
            "quiet_scheduled": True,
            "quiet_from": 22,
            "quiet_to": 6,
            "timer_active": False,
        },
    ]
    i = {"n": 0}

    def fake_interp(fn, decoded):
        r = seq[min(i["n"], len(seq) - 1)]
        i["n"] += 1
        return r

    monkeypatch.setattr(observer.semantics, "interpret", fake_interp)
    monkeypatch.setattr(observer.protocol, "decode", lambda f, d: d)
    obs.on_push(ch, b"\x00")  # baseline push -> silent
    assert capsys.readouterr().out == ""
    obs.on_push(ch, b"\x00")  # quiet time enabled 22->6 -> one line
    out = capsys.readouterr().out
    assert "camping-push[cooler]:" in out
    assert "quiet_scheduled 0->1" in out and "quiet_from 0->22" in out and "quiet_to 0->6" in out


def test_store_generalpurpose_env_flag(monkeypatch):
    """The F000/F001 diagnostic-register RE probe is opt-in via CALICTL_STORE_GENERALPURPOSE."""
    monkeypatch.setenv("CALICTL_STORE_GENERALPURPOSE", "1")
    assert serve.Server(influx_enabled=False)._store_gp is True
    monkeypatch.setenv("CALICTL_STORE_GENERALPURPOSE", "no")
    assert serve.Server(influx_enabled=False)._store_gp is False
    monkeypatch.delenv("CALICTL_STORE_GENERALPURPOSE", raising=False)
    assert serve.Server(influx_enabled=False)._store_gp is False


def test_persistent_flag_is_single_source_of_truth(monkeypatch):
    """Server._persistent and the SessionSupervisor's flag must never diverge: Server._persistent
    is a property over the supervisor's, so a post-construction toggle propagates. Guards against
    the split-brain where run()/state() (server flag) and live_session()/nudge() (supervisor flag)
    would disagree. Uses CALICTL_PERSISTENT_SESSION=0 so a diverged copy would be observable rather
    than masked by the env-unset default of True."""
    monkeypatch.setenv("CALICTL_PERSISTENT_SESSION", "0")
    s = serve.Server(influx_enabled=False)
    assert s._persistent is False and s._sessions._persistent is False  # both read the env
    s._persistent = True  # runtime/test toggle
    assert s._sessions._persistent is True  # propagated, not shadowed
    assert s._persistent is s._sessions._persistent  # one source of truth


def test_meta_session_state_reflects_supervisor(monkeypatch):
    """_meta.session mirrors the supervisor's state machine; online == (session up)."""
    from calictl import serve

    s = serve.Server(influx_enabled=False)
    s._persistent = True
    s._sessions.session_state = "up"
    st = serve.ServeBackend(s, loop=None).state()
    assert st["_meta"]["session"] == "up" and st["_meta"]["online"] is True
    s._sessions.session_state = "asleep"
    st = serve.ServeBackend(s, loop=None).state()
    assert st["_meta"]["session"] == "asleep" and st["_meta"]["online"] is False


def test_supervise_session_backoff_to_asleep(monkeypatch):
    """Repeated connect failures (parked van) escalate the state to 'asleep' without spinning."""
    import asyncio
    import sys
    import types

    from calictl import serve
    from tools.mock_unit import MockBleakClient, MockCamperUnit

    unit = MockCamperUnit()
    unit.drop()  # asleep from the start
    fake = types.ModuleType("bleak")
    fake.BleakClient = MockBleakClient.bind(unit)
    sys.modules["bleak"] = fake

    # device._session retries the connect 3x with a real asyncio.sleep(4) between attempts;
    # collapse those to keep this a fast unit test. We assert on state, never on sleep timing.
    real = asyncio.sleep

    async def fast_sleep(x, *a, **k):
        await real(0)

    monkeypatch.setattr(serve.asyncio, "sleep", fast_sleep)

    s = serve.Server("MO:CK", influx_enabled=False)
    s._persistent = True

    async def _run():
        s._ble = asyncio.Lock()
        # run a bounded number of supervisor iterations
        for _ in range(5):
            await s._sessions._connect_once()
        return s._sessions.session_state

    state = asyncio.run(_run())
    assert state == "asleep"
    assert s._sessions._backoff_fails >= s._sessions.ASLEEP_AFTER


def test_supervise_session_loop_backs_off_without_spinning(monkeypatch):
    """_supervise_session's own loop: connect fails (asleep), it escalates to 'asleep' and
    backs off (up to the 60s cap) rather than spinning."""
    import asyncio
    import sys
    import types

    from calictl import serve
    from tools.mock_unit import MockBleakClient, MockCamperUnit

    unit = MockCamperUnit()
    unit.drop()  # asleep from the start
    fake = types.ModuleType("bleak")
    fake.BleakClient = MockBleakClient.bind(unit)
    sys.modules["bleak"] = fake

    class _Stop(Exception):
        pass

    sleeps = []
    real = asyncio.sleep
    s = serve.Server("MO:CK", influx_enabled=False)
    s._persistent = True

    # Patching serve.asyncio.sleep patches the global asyncio module, so device._session's own
    # retry sleeps (value 4) land in this list too, alongside the supervisor's backoff sleeps
    # (5/10/30/60). Stop the otherwise-infinite loop once the machine has ESCALATED to 'asleep'
    # AND actually backed off at the 60 s cap -- that is the behaviour under test. The len cap is
    # a pure safety backstop so a regression can't hang the suite.
    async def fake_sleep(x, *a, **k):
        sleeps.append(x)
        await real(0)

    monkeypatch.setattr(serve.asyncio, "sleep", fake_sleep)

    # Stop the otherwise-infinite supervisor loop from the connect call -- it is awaited DIRECTLY in
    # the loop, so a raise propagates out (the backoff now runs in a child task via asyncio.wait, so
    # a raise there would be trapped). 8 iterations is enough to escalate to 'asleep' and reach the
    # 60 s backoff cap.
    real_connect = s._sessions._connect_once
    _n = {"i": 0}

    async def counting_connect():
        _n["i"] += 1
        ok = await real_connect()
        if _n["i"] >= 8:
            raise _Stop
        return ok

    monkeypatch.setattr(s._sessions, "_connect_once", counting_connect)

    async def _run():
        s._ble = asyncio.Lock()
        s._sessions.attach(s._ble)  # keep-warm nudge target (never set in this test)
        s._note_ui_activity()  # UI active -> supervisor attempts connects (vs idle-release)
        try:
            await s._sessions.supervise()
        except _Stop:
            pass
        return s._sessions.session_state, sleeps

    state, sleeps = asyncio.run(_run())
    assert state == "asleep"  # escalated after ASLEEP_AFTER fails
    assert 60 in sleeps and all(x > 0 for x in sleeps)  # capped backoff, never a 0-sleep spin


def test_serve_state_meta_offline_online_and_persistence(tmp_path, monkeypatch):
    """The daemon must keep serving the last-known values behind an offline flag when the van's
    unreachable, and the cache must survive a restart (the unit deep-sleeps for days when parked).

    .. test:: The last-known state is served offline and survives a restart
       :id: T_SERVE_STATE_CACHE
       :links: R_SERVE_STATE_CACHE
    """
    import time

    monkeypatch.setenv("CALICTL_STATE_CACHE", str(tmp_path / "last.json"))
    s = serve.Server(influx_enabled=False)
    s._last = {"cooler": {"Installed": 1, "State": 1, "Level": 3, "Mode": 4}}
    be = serve.ServeBackend(s, loop=None)
    # no successful poll yet -> offline, but last-known values still shown
    st = be.state()
    assert st["_meta"]["online"] is False and st["_meta"]["last_seen"] is None
    assert st["cooler"]["on"] is True
    # a fresh poll -> online + persisted
    s._last_ok_ts = time.time()
    s._save_last()
    assert be.state()["_meta"]["online"] is True
    # a brand-new Server (restart) loads the persisted cache
    s2 = serve.Server(influx_enabled=False)
    assert s2._last.get("cooler", {}).get("State") == 1 and s2._last_ok_ts is not None


def test_state_renders_water_without_influx():
    """state() renders the fresh-water tank straight from the BLE cache — no Influx, no forecast."""
    s = serve.Server(influx_enabled=False)
    s._last = {
        "water": {
            "FreshWaterUnit": 1,
            "FreshWaterLevel": 11,
            "FreshWaterVolume": 29,
            "WasteWaterUnit": 1,
            "WasteWaterLevel": 0,
            "WasteWaterVolume": 22,
        }
    }
    fresh = serve.ServeBackend(s, loop=None).state()["water"]["fresh"]
    assert fresh["liters"] == 11 and "days_left" not in fresh and "drain_lpd" not in fresh


def test_state_flags_stale_water():
    """When stale, state() serves the last PLAUSIBLE reading (_water_good) flagged stale, NOT the
    latched low in _last."""
    s = serve.Server(influx_enabled=False)
    s._last = {"water": {"FreshWaterUnit": 1, "FreshWaterLevel": 1, "FreshWaterVolume": 29}}  # latched low
    s._water_good = {
        "installed": True,
        "fresh": {"liters": 17, "capacity_l": 29, "percent": 59},
        "waste": {"liters": 1, "capacity_l": 22, "percent": 5},
    }
    s._water_stale_since = 1_700_000_000.0
    held = serve.ServeBackend(s, loop=None).state()["water"]
    fresh = held["fresh"]
    assert fresh["stale"] is True
    assert fresh["liters"] == 17  # the last plausible level, not the latched 1 L
    assert "days_left" not in fresh
    # the substitution holds the WHOLE dict, so waste is a held value too — it must carry the
    # same stale flag (regression: waste was served frozen-but-unflagged for a month, 2026-08-16)
    assert held["waste"]["stale"] is True
    assert "measured_at" not in held  # an old cache without the adopt time: the UI keeps the plain marker


def test_water_baseline_persists_across_restart(monkeypatch, tmp_path):
    """_water_good + _water_stale_since must survive a restart (load must not be clobbered by the
    __init__ defaults — the ordering bug that silently disabled persistence)."""
    monkeypatch.setenv("CALICTL_STATE_CACHE", str(tmp_path / "state.json"))
    s = serve.Server(influx_enabled=False)
    s._last = {"water": {"FreshWaterUnit": 1, "FreshWaterLevel": 1, "FreshWaterVolume": 29}}
    s._water_good = {
        "installed": True,
        "fresh": {"liters": 18, "capacity_l": 29, "percent": 62},
        "waste": {"liters": 1, "capacity_l": 22, "percent": 5},
    }
    s._water_stale_since = 1_700_000_000.0
    s._water_measured_at = 1_699_990_000.0
    s._save_last()
    s2 = serve.Server(influx_enabled=False)  # "restart" — same cache path
    assert s2._water_good == s._water_good and s2._water_stale_since == 1_700_000_000.0
    assert s2._water_measured_at == 1_699_990_000.0
    assert serve.ServeBackend(s2, loop=None).state()["water"]["measured_at"] == 1_699_990_000.0


def test_water_good_baseline_needs_no_influx(monkeypatch):
    """The stale guard's baseline is the in-memory/persisted _water_good — no Influx. A live
    plausible read establishes it; a later impossible drop is flagged without any Influx call."""
    # influx must never be consulted by the stale path
    from calictl import freshness, influx

    def _boom(*a, **k):
        raise AssertionError("stale detection must not call influx.field_series")

    monkeypatch.setattr(influx, "field_series", _boom)
    good = {
        "installed": True,
        "fresh": {"liters": 17, "capacity_l": 29, "percent": 59},
        "waste": {"liters": 1, "capacity_l": 22, "percent": 5},
    }
    latch = {
        "installed": True,
        "fresh": {"liters": 1, "capacity_l": 29, "percent": 3},
        "waste": {"liters": 1, "capacity_l": 22, "percent": 5},
    }
    assert freshness.implausible_water_drop(latch, good) is True  # flagged purely from the baseline


def test_poll_holds_mid_ramp_water_until_it_settles(monkeypatch):
    """serve end to end: cold start shows NO water (not the 1 L latch), a mid-ramp poll keeps the
    baseline (stale) and the next poll >= WATER_SETTLE_S later with the same level adopts it."""
    s = serve.Server(influx_enabled=False)
    clock = {"t": 1000.0}
    monkeypatch.setattr(serve.time, "monotonic", lambda: clock["t"])
    monkeypatch.setattr(serve.time, "time", lambda: 1_700_000_000 + clock["t"])
    frames = iter(["03011d010016", "03101d010016", "03141d010016", "03141d010016", "03011d010016"])

    async def fake_read_all(fns):
        return {"water": bytes.fromhex(next(frames))}

    monkeypatch.setattr(s.dev, "read_all", fake_read_all)
    be = serve.ServeBackend(s, loop=None)

    async def poll_at(t):
        clock["t"] = t
        await s.poll()
        return be.state().get("water")

    async def _run():
        s._ble = asyncio.Lock()
        assert await poll_at(0) is None  # cold start on the 1 L latch: nothing shown
        assert await poll_at(30) is None  # 16 L mid-ramp: not adopted
        assert await poll_at(31) is None  # 20 L first seen
        w = await poll_at(61)  # 20 L again 30 s later: adopted
        assert w["fresh"]["liters"] == 20 and "stale" not in w["fresh"]
        assert "measured_at" not in w  # live: no age shown
        w = await poll_at(91)  # back to the 1 L latch: 20 held, stale
        assert w["fresh"]["liters"] == 20 and w["fresh"]["stale"] is True
        assert w["measured_at"] == 1_700_000_061  # when the held 20 L was adopted (UI: "measured … ago")

    asyncio.run(_run())


def test_serve_backend_state_interprets_cache():
    s = serve.Server(influx_enabled=False)
    funcs = protocol.load()
    overrides.apply(funcs)
    s._last = {"cooler": {"Installed": 1, "State": 1, "Level": 3, "Mode": 4}}
    be = serve.ServeBackend(s, loop=None)
    st = be.state()
    assert st["cooler"]["installed"] is True and st["cooler"]["on"] is True


def test_state_read_is_safe_while_poll_rebinds_last(monkeypatch):
    """Cross-thread safety: ServeBackend.state() reads Server._last UNLOCKED on the web thread
    while the loop thread publishes new poll results. poll() must rebind _last atomically (copy-
    on-publish), never mutate the live dict in place -- otherwise a concurrent dict() copy raises
    'dictionary changed size during iteration' and a real applied write can surface as a 500."""
    import threading

    from tools.mock_unit import MockCamperUnit

    u = MockCamperUnit()
    safe = ["cooler", "campingmode", "lighting", "water", "vehicle", "energy"]
    pool = {fn: u.decoded(fn) for fn in safe}  # realistic decoded states (interpret cleanly)
    s = serve.Server(influx_enabled=False)
    be = serve.ServeBackend(s, loop=None)
    stop = threading.Event()
    errors = []

    def reader():  # the web thread hammering /api/state
        while not stop.is_set():
            try:
                be.state()
            except Exception as e:  # a race would surface here (RuntimeError)
                errors.append(e)
                return

    t = threading.Thread(target=reader)
    t.start()
    try:
        # the loop thread republishing a cache of VARYING SIZE many times, the way poll() does.
        # Size changes are what trigger 'dictionary changed size during iteration' if state()
        # ever iterates a dict being mutated in place -- copy-on-publish must prevent it.
        for i in range(4000):
            k = 1 + (i % len(safe))
            s._last = {fn: pool[fn] for fn in safe[:k]}  # atomic rebind, never in-place mutation
    finally:
        stop.set()
        t.join()
    assert not errors, "state() raced with poll rebind: %r" % (errors[:1])


def test_serve_backend_command_bridges_to_on_command(monkeypatch):
    s = serve.Server(influx_enabled=False)
    calls = []

    async def fake_on_command(fn, what, value):
        calls.append((fn, what, value))
        s._last.setdefault(fn, {})

    monkeypatch.setattr(s, "on_command", fake_on_command)

    async def _run():
        loop = asyncio.get_running_loop()
        s._ble = asyncio.Lock()
        be = serve.ServeBackend(s, loop)
        # command() is sync (called from the web thread); run it off-loop
        return await asyncio.to_thread(be.command, "cooler", "power", "on", False)

    result = asyncio.run(_run())
    assert calls == [("cooler", "power", "on")]
    assert result["ok"] is True


def test_on_command_roof_open_routes_to_actuate_roof(monkeypatch):
    """SAFETY-SENSITIVE: roof open/close must use the bounded 1 Hz move-heartbeat
    (device.actuate_roof), never the one-shot device.actuate -- a single frame
    won't complete travel and has no guaranteed STOP."""
    s = serve.Server(influx_enabled=False)
    s._read_only = False  # writes enabled for this actuation test
    calls = {"actuate_roof": None, "actuate": None}

    async def fake_actuate_roof(
        f, move_frame, stop_frame, verify=True, stop_event=None, limit_positions=None
    ):
        calls["actuate_roof"] = (f.name, move_frame, stop_frame, limit_positions)
        return None

    async def fake_actuate(f, frame, verify=True):
        calls["actuate"] = (f.name, frame)
        return None

    monkeypatch.setattr(s.dev, "actuate_roof", fake_actuate_roof)
    monkeypatch.setattr(s.dev, "actuate", fake_actuate)

    async def _run():
        s._ble = asyncio.Lock()
        return await s.on_command("roof", "open", None)

    result = asyncio.run(_run())
    assert result is None  # roof has no _set_check row
    assert calls["actuate_roof"] is not None
    assert calls["actuate"] is None
    _, move_frame, stop_frame, limit_positions = calls["actuate_roof"]
    funcs = protocol.load()
    overrides.apply(funcs)
    assert move_frame == control.roof_frame(funcs, "open")
    assert stop_frame == control.roof_frame(funcs, "stop")
    # the open-move carries its terminal limit so travel auto-stops at the open position
    assert limit_positions == control.roof_limit_positions("open")


def test_on_command_roof_stop_routes_to_actuate(monkeypatch):
    """roof stop (no move in flight, no session) is ONE STOP frame through the roof path --
    ``actuate_roof`` with a zero-length move (handshake, heartbeat with no arm delay, a live
    counter), never the armed one-shot ``device.actuate`` with its ``ARM_DELAY_S`` (review I1, #238)."""
    s = serve.Server(influx_enabled=False)
    s._read_only = False  # writes enabled for this actuation test
    calls = {"actuate_roof": None, "actuate": None}

    async def fake_actuate_roof(f, move_frame, stop_frame, verify=True, **kw):
        calls["actuate_roof"] = (f.name, move_frame[0], stop_frame[0], kw.get("max_duration_s"))
        return None

    async def fake_actuate(f, frame, verify=True):
        calls["actuate"] = (f.name, frame)
        return None

    monkeypatch.setattr(s.dev, "actuate_roof", fake_actuate_roof)
    monkeypatch.setattr(s.dev, "actuate", fake_actuate)

    async def _run():
        s._ble = asyncio.Lock()
        return await s.on_command("roof", "stop", None)

    result = asyncio.run(_run())
    assert result is None
    assert calls["actuate"] is None
    assert calls["actuate_roof"] == ("roof", 0x00, 0x00, 0.0)


def test_on_command_refuses_precondition_without_actuating(monkeypatch):
    """Characterization: on_command's OWN precondition gate (the auto-camper path — the web
    backend gates earlier and separately). Roof-reading with the roof closed must return
    None and never build/actuate."""
    s = serve.Server(influx_enabled=False)
    s._read_only = False
    s._last = {"lighting": {"BrightnessLNine": 0}, "roof": {"Position": 0, "Installed": 1}}
    called = {"actuate": False}

    async def fake_actuate(*a, **k):
        called["actuate"] = True
        return None

    monkeypatch.setattr(s.dev, "actuate", fake_actuate)

    async def _run():
        s._ble = asyncio.Lock()
        return await s.on_command("lighting", "roof-reading", 5)

    assert asyncio.run(_run()) is None
    assert called["actuate"] is False


def test_reconnect_closes_the_old_session_no_leak(monkeypatch):
    """FIX (final review): _session_connect_once must aclose() the outgoing session before
    replacing it. Without this, every drop->reconnect cycle leaks the old session's heartbeat
    task (runs forever, `_stop` never set) and its BleakClient (never disconnected)."""
    import asyncio
    import sys
    import types

    from calictl import device, serve
    from tools.mock_unit import MockBleakClient, MockCamperUnit

    unit = MockCamperUnit()
    fake = types.ModuleType("bleak")
    fake.BleakClient = MockBleakClient.bind(unit)
    sys.modules["bleak"] = fake
    monkeypatch.setattr(device, "HEARTBEAT_WARMUP_S", 0.0, raising=False)
    real_sleep = asyncio.sleep

    async def fast_sleep(x, *a, **k):
        await real_sleep(0)

    monkeypatch.setattr(serve.asyncio, "sleep", fast_sleep)
    monkeypatch.setattr(device.asyncio, "sleep", fast_sleep)

    s = serve.Server("MO:CK", influx_enabled=False)
    s._persistent = True

    async def _run():
        s._ble = asyncio.Lock()
        assert await s._sessions._connect_once() is True  # first connect -> up
        old = s._sessions._session
        assert old.is_up is True
        assert old._stop.is_set() is False
        unit.drop()
        unit.wake()  # link cycles; van reachable again
        ok = await s._sessions._connect_once()  # reconnect
        assert ok is True
        assert s._sessions._session is not old  # a NEW session object
        assert s._sessions._session.is_up is True
        assert old._stop.is_set() is True  # old session was closed, not leaked
        return True

    assert asyncio.run(_run())


def test_on_command_uses_persistent_session_when_up(monkeypatch):
    """When a session is up, on_command writes through it (arm-free), not dev.actuate."""
    import asyncio

    from calictl import overrides, protocol, serve

    funcs = protocol.load()
    overrides.apply(funcs)
    s = serve.Server(influx_enabled=False)
    s._persistent = True
    s._read_only = False
    s._last = {"cooler": {"Installed": 1, "State": 0, "Level": 3, "Mode": 4}}

    calls = {"session": 0, "dev": 0}

    class FakeSession:
        is_up = True

        async def actuate(self, func, frame, *, follow=None, verify=True, pre=None):
            calls["session"] += 1
            return {"State": 1, "Level": 3, "Mode": 4, "Installed": 1}

    async def dev_actuate(*a, **k):
        calls["dev"] += 1
        return None

    monkeypatch.setattr(s.dev, "actuate", dev_actuate)
    s._sessions._session = FakeSession()

    async def _run():
        s._ble = asyncio.Lock()
        return await s.on_command("cooler", "power", "on")

    result = asyncio.run(_run())
    assert calls["session"] == 1 and calls["dev"] == 0
    assert result is True  # readback State==1 matches "on"


def test_session_toggle_disconnect_and_connect():
    """The connection toggle: Disconnect forces the session inactive (frees the slot for the app)
    even while the browser keeps polling; Connect clears the release and marks the UI active."""
    import asyncio

    from calictl import serve

    s = serve.Server(influx_enabled=False)
    s._persistent = True

    async def _disc():
        s._ble = asyncio.Lock()
        s._sessions.attach(s._ble)
        s._note_ui_activity()  # UI is being polled (active)
        assert s._sessions._ui_active() is True
        r = await s.set_session_mode("disconnect")
        return r

    r = asyncio.run(_disc())
    assert r["mode"] == "release"
    assert s._sessions._session_mode == "release"
    assert s._sessions._ui_active() is False  # release overrides activity -> slot freed

    async def _conn():
        s._sessions.attach(s._ble)
        return await s.set_session_mode("connect")

    r = asyncio.run(_conn())
    assert r["mode"] == "auto" and s._sessions._session_mode is None
    assert s._sessions._ui_active() is True  # connect re-marked activity


def test_meta_exposes_session_mode():
    from calictl import serve

    s = serve.Server(influx_enabled=False)
    s._persistent = True
    s._sessions._session_mode = "release"
    assert serve.ServeBackend(s, loop=None).state()["_meta"]["session_mode"] == "release"
    s._sessions._session_mode = None
    assert serve.ServeBackend(s, loop=None).state()["_meta"]["session_mode"] == "auto"


def test_ui_active_window():
    """The session-scoping window: fresh activity -> active; stale or never-used -> idle."""
    import time

    from calictl import serve

    s = serve.Server(influx_enabled=False)
    assert s._sessions._ui_active() is False  # never used
    s._note_ui_activity()
    assert s._sessions._ui_active() is True  # just now
    s._sessions._last_ui_activity = time.time() - (serve._UI_IDLE_S + 5)
    assert s._sessions._ui_active() is False  # gone idle -> release the session


def test_poll_nap_shortens_only_while_watched_on_a_held_session(monkeypatch):
    """Idle -> ``--interval``; watched but no live session -> still ``--interval`` (no cold connects
    at the UI cadence); watched on a held session -> ``CALICTL_UI_POLL_S``.

    .. test:: The poll loop takes the UI cadence only while watched on a held session
       :id: T_UI_POLL_CADENCE
       :links: R_UI_POLL_CADENCE
    """
    from calictl import serve

    s = serve.Server(influx_enabled=False)  # default --interval 30 s
    live = {"session": None}
    monkeypatch.setattr(s, "_live_session", lambda: live["session"])
    assert s._poll_nap() == 30.0  # nobody watching
    s._note_ui_activity()
    assert s._poll_nap() == 30.0  # watched, but no session up: stay idle-paced
    live["session"] = object()
    assert s._poll_nap() == serve._UI_POLL_S  # watched on a held session
    s._sessions._last_ui_activity = 0.0
    assert s._poll_nap() == 30.0  # the watcher left


def test_nap_switches_to_the_ui_cadence_mid_nap(monkeypatch):
    """A browser opening the UI 3 s into a 30 s idle nap ends the nap at the UI cadence."""
    import asyncio
    import types

    from calictl import serve

    s = serve.Server(influx_enabled=False)
    clock = {"t": 0.0}
    live = {"session": None}
    monkeypatch.setattr(s, "_live_session", lambda: live["session"])

    async def fake_sleep(d):
        clock["t"] += d
        if clock["t"] >= 3 and live["session"] is None:  # UI opens, session comes up
            live["session"] = object()
            s._note_ui_activity()

    monkeypatch.setattr(serve, "time", types.SimpleNamespace(monotonic=lambda: clock["t"]))
    monkeypatch.setattr(serve, "asyncio", types.SimpleNamespace(sleep=fake_sleep))
    asyncio.run(s._nap())
    assert clock["t"] == serve._UI_POLL_S  # not the 30 s idle nap


def test_supervise_releases_session_when_ui_idle(monkeypatch):
    """When the web UI is idle, the supervisor RELEASES the held session (brief cold polls
    instead of a link nobody is watching).

    .. test:: SessionSupervisor releases the BLE session when the web UI goes idle
       :id: T_SESSION_SUPERVISOR
       :links: R_SESSION_SUPERVISOR

       Exercises :meth:`calictl.session.SessionSupervisor.supervise` — an idle UI drives one
       ``aclose()`` of the held session and drops the state to ``off``.
    """
    import asyncio

    from calictl import serve

    s = serve.Server("MO:CK", influx_enabled=False)
    s._persistent = True
    s._sessions._last_ui_activity = None  # idle (never used)
    closed = {"n": 0}

    class FakeSess:
        is_up = True

        async def aclose(self):
            closed["n"] += 1

    s._sessions._session = FakeSess()

    class _Stop(Exception):
        pass

    async def fake_wait(aws, timeout=None):  # stop after the first idle-release
        raise _Stop

    monkeypatch.setattr(serve.asyncio, "wait", fake_wait)

    async def _run():
        s._ble = asyncio.Lock()
        s._sessions.attach(s._ble)
        try:
            await s._sessions.supervise()
        except _Stop:
            pass
        return closed["n"], s._sessions._session, s._sessions.session_state

    n, sess, state = asyncio.run(_run())
    assert n == 1 and sess is None and state == "off"  # released, slot freed


def test_on_command_nudges_session_when_down(monkeypatch):
    """Keep-warm: a command with no live session resets the grown backoff and wakes the
    supervisor to reconnect now, so the fast-path session comes up promptly."""
    import asyncio

    from calictl import overrides, protocol, serve

    funcs = protocol.load()
    overrides.apply(funcs)
    s = serve.Server(influx_enabled=False)
    s._persistent = True
    s._read_only = False
    s._sessions._session = None  # no live session (van was asleep)
    s._sessions._backoff_fails = 3  # backoff grew during the sleep
    s._last = {"lighting": {"ProfileNumber": 9}}
    monkeypatch.setattr(serve, "_SESSION_WAIT_S", 0.1)  # don't idle the full wait-for-session window

    async def dev_actuate(*a, **k):
        return None

    monkeypatch.setattr(s.dev, "actuate", dev_actuate)

    async def _run():
        s._ble = asyncio.Lock()
        s._sessions.attach(s._ble)
        await s.on_command("lighting", "kitchen", 8)
        return s._sessions._wake.is_set(), s._sessions._backoff_fails

    was_set, fails = asyncio.run(_run())
    assert was_set is True and fails == 0  # supervisor prodded, backoff reset


def _roof_server(monkeypatch, order):
    """A writes-enabled Server whose roof/one-shot actuators and set_mode are spies into ``order``."""
    s = serve.Server(influx_enabled=False)
    s._persistent = True
    s._read_only = False
    s._last = {"roof": {"Installed": 1, "InfoPopUp": 0, "Position": 0}, "lighting": {"ProfileNumber": 9}}

    async def fake_actuate_roof(
        f, move_frame, stop_frame, verify=True, stop_event=None, limit_positions=None
    ):
        order.append(("actuate_roof", s._live_session() is None))
        return None

    async def fake_actuate(f, frame, verify=True, **_k):
        order.append(("actuate", f.name))
        return None

    real_set_mode = s._sessions.set_mode

    async def spy_set_mode(action):
        order.append(("set_mode", action))
        return await real_set_mode(action)

    monkeypatch.setattr(s.dev, "actuate_roof", fake_actuate_roof)
    monkeypatch.setattr(s.dev, "actuate", fake_actuate)
    monkeypatch.setattr(s._sessions, "set_mode", spy_set_mode)
    return s


def test_roof_move_skips_the_session_warmup(monkeypatch):
    """A roof move must NOT warm the persistent session first: no ``set_mode("connect")`` and no
    wait for the session (a wait would be the full ``CALICTL_SESSION_WAIT_S`` here) — the press
    must reach the unit at once. With no session up, the move opens its own connection (1003
    heartbeat on, as the app's ticks during roof moves, #235); a live session is reused instead
    (:func:`test_roof_move_reuses_a_live_session`).
    Intent is still recorded (manual release cleared, UI active) and the supervisor is nudged
    AFTER the move so the fast path comes back.

    .. test:: A roof move skips the persistent-session warm-up and nudges the supervisor afterwards
       :id: T_ROOF_NO_SESSION_WARMUP
       :links: R_SESSION_SUPERVISOR, R_ROOF_ACTUATE

       Exercises :meth:`calictl.serve.Server.on_command` for ``roof``/``open`` with no live
       session: ``actuate_roof`` runs with no ``set_mode`` call and without idling the wait window.
    """
    import time as _time

    order = []
    s = _roof_server(monkeypatch, order)
    s._sessions._session = None  # no live session
    s._sessions._session_mode = "release"  # the user had pressed Disconnect
    s._sessions._backoff_fails = 3
    monkeypatch.setattr(serve, "_SESSION_WAIT_S", 30.0)  # a wait would blow the time bound below

    async def _run():
        s._ble = asyncio.Lock()
        s._sessions.attach(s._ble)
        t0 = _time.monotonic()
        await s.on_command("roof", "open", None)
        return _time.monotonic() - t0, s._sessions._wake.is_set()

    elapsed, woke = asyncio.run(_run())
    assert order == [("actuate_roof", True)]  # no set_mode("connect"), straight to the move
    assert elapsed < 2.0  # no wait-for-session window
    assert s._sessions._session_mode is None  # a command still clears a manual release
    assert s._sessions._ui_active() is True  # ...and marks the UI active
    assert woke is True and s._sessions._backoff_fails == 0  # supervisor nudged after the move


class _LiveRoofSess:
    """A live persistent session spy: records roof moves/one-shot writes and any close."""

    is_up = True

    def __init__(self, order):
        self._order = order

    async def actuate_roof(self, f, move_frame, stop_frame, verify=True, limit_positions=None, **kw):
        self._order.append(
            ("sess.actuate_roof", f.name, move_frame[0], limit_positions, kw.get("max_duration_s"))
        )

    async def actuate(self, f, frame, verify=True, **_k):
        self._order.append(("sess.actuate", f.name, frame[0]))

    async def aclose(self):
        self._order.append(("aclose",))


def test_roof_move_reuses_a_live_session(monkeypatch):
    """A roof move with a live persistent session runs INSIDE that session — no handover drop, no
    second connection. The app keeps its 1003 heartbeat ticking during roof moves (decompile, #235),
    so the session's heartbeat is app-faithful; the old #198 handover (close the session because
    "the roof contract forbids a heartbeat") is gone.

    .. test:: A roof move reuses the live persistent session (heartbeat ticking, no handover)
       :id: T_ROOF_REUSES_SESSION
       :links: R_ROOF_ACTUATE, R_PERSISTENT_SESSION
    """
    order = []
    s = _roof_server(monkeypatch, order)
    s._sessions._session = _LiveRoofSess(order)
    s._sessions.session_state = "up"

    async def _run():
        s._ble = asyncio.Lock()
        s._sessions.attach(s._ble)
        await s.on_command("roof", "close", None)

    asyncio.run(_run())
    # in the live session, never closed first, with this direction's limit set (auto-stop)
    assert order == [("sess.actuate_roof", "roof", 0x04, frozenset({0, 14}), None)]
    assert s._sessions.session_state == "up"


def test_roof_stop_with_no_move_in_flight_uses_the_live_session(monkeypatch):
    """A STOP with no move in flight goes out over the live session (heartbeat already ticking),
    not a handover + fresh connection (the old #198 path) — as a zero-length roof move, so it
    carries a live SafetyCounter and never goes through the arm delay."""
    order = []
    s = _roof_server(monkeypatch, order)
    s._sessions._session = _LiveRoofSess(order)

    async def _run():
        s._ble = asyncio.Lock()
        s._sessions.attach(s._ble)
        await s.on_command("roof", "stop", None)

    asyncio.run(_run())
    assert order == [("sess.actuate_roof", "roof", 0x00, None, 0.0)]


def test_roof_press_arriving_after_its_own_release_never_moves(monkeypatch):
    """SAFETY (#239): the web server handles the press and release POSTs on separate threads, so a
    release can reach the daemon BEFORE its own press. It finds nothing in flight and sends a
    standalone STOP; the late press must then be refused, or it drives the roof to the limit or the
    30 s cap. A press after the guard window (``ROOF_RELEASE_GUARD_S``) moves as normal.

    .. test:: A press that arrives just after a standalone STOP (its own release) never moves
       :id: T_ROOF_LATE_PRESS_REFUSED
       :links: R_ROOF_ACTUATE
    """
    order = []
    s = _roof_server(monkeypatch, order)
    s._sessions._session = _LiveRoofSess(order)

    async def _run():
        s._ble = asyncio.Lock()
        s._sessions.attach(s._ble)
        await s.on_command("roof", "stop", None)  # the release, handled first
        await s.on_command("roof", "open", None)  # its own press, a few ms late
        assert order == [("sess.actuate_roof", "roof", 0x00, None, 0.0)], "the late press must not move"
        monkeypatch.setattr(serve, "ROOF_RELEASE_GUARD_S", 0.0)  # the guard window has passed
        await s.on_command("roof", "open", None)

    asyncio.run(_run())
    assert order[-1] == ("sess.actuate_roof", "roof", 0x01, frozenset({1}), None)


def test_roof_late_press_is_refused_also_when_its_release_ended_an_earlier_move(monkeypatch):
    """SAFETY (#592): the release can reach the daemon while an EARLIER move is still in flight (it
    ended at a limit and is in its settle + 1402 read, its stop token still unset). That release
    sets the old token; its own press, a few ms late, must still be refused like after a standalone STOP.

    .. test:: A press just after a release that ended an earlier move never moves
       :id: T_ROOF_LATE_PRESS_AFTER_MOVING_STOP
       :links: R_ROOF_ACTUATE
    """
    order = []
    s = _roof_server(monkeypatch, order)
    s._sessions._session = _LiveRoofSess(order)

    async def _run():
        s._ble = asyncio.Lock()
        s._sessions.attach(s._ble)
        s._roof_stop = asyncio.Event()  # an earlier move still in flight (its settle)
        await s.on_command("roof", "stop", None)  # the release: ends that move, lock-free
        await s.on_command("roof", "open", None)  # its own press, a few ms late

    asyncio.run(_run())
    assert order == [], "the late press must not move"


def test_roof_new_press_supersedes_a_pending_press(monkeypatch):
    """A new press stops an earlier press still waiting for the ``_ble`` lock: the earlier one never
    starts, only the new direction moves (kills a mutation that drops the supersede ``set()``).

    .. test:: A new roof press supersedes an earlier pending press
       :id: T_ROOF_SUPERSEDE_PENDING
       :links: R_ROOF_ACTUATE
    """
    order = []
    s = _roof_server(monkeypatch, order)
    s._sessions._session = _LiveRoofSess(order)

    async def _run():
        s._ble = asyncio.Lock()
        s._sessions.attach(s._ble)
        await s._ble.acquire()  # a poll holds the lock
        first = asyncio.ensure_future(s.on_command("roof", "open", None))
        await asyncio.sleep(0)
        second = asyncio.ensure_future(s.on_command("roof", "close", None))
        await asyncio.sleep(0)
        s._ble.release()
        await asyncio.gather(first, second)

    asyncio.run(_run())
    assert [o[2] for o in order] == [0x04], order


def test_roof_new_press_stops_a_running_move(monkeypatch):
    """A new press sets the stop token of a move already running (holding the lock), so that move
    ends and the new one runs after it.

    .. test:: A new roof press stops an earlier running move
       :id: T_ROOF_SUPERSEDE_RUNNING
       :links: R_ROOF_ACTUATE
    """
    order = []
    s = _roof_server(monkeypatch, order)

    class _Sess(_LiveRoofSess):
        async def actuate_roof(self, f, move_frame, stop_frame, stop_event=None, **kw):
            self._order.append(("start", move_frame[0]))
            if stop_event is not None:  # a running move: until its token is set (or a 2 s cap)
                try:
                    await asyncio.wait_for(stop_event.wait(), 2.0)
                except TimeoutError:
                    self._order.append(("ran to the cap", move_frame[0]))
                    return
            self._order.append(("stopped", move_frame[0]))

    s._sessions._session = _Sess(order)

    async def _run():
        s._ble = asyncio.Lock()
        s._sessions.attach(s._ble)
        first = asyncio.ensure_future(s.on_command("roof", "open", None))
        await asyncio.sleep(0.05)  # the open move is running
        second = asyncio.ensure_future(s.on_command("roof", "close", None))
        await asyncio.sleep(0.05)
        s._roof_stop.set()  # end the close move so the test terminates
        await asyncio.gather(first, second)

    asyncio.run(_run())
    assert order[:3] == [("start", 0x01), ("stopped", 0x01), ("start", 0x04)], order


def test_non_roof_command_keeps_the_session_warmup(monkeypatch):
    """Every other command keeps its behaviour: ``set_mode("connect")`` then the wait for the
    session, then the one-shot actuate."""
    order = []
    s = _roof_server(monkeypatch, order)
    s._sessions._session = None
    monkeypatch.setattr(serve, "_SESSION_WAIT_S", 0.3)
    slept = []
    real_sleep = asyncio.sleep

    async def spy_sleep(t, *a, **k):
        slept.append(t)
        return await real_sleep(0)

    monkeypatch.setattr(serve.asyncio, "sleep", spy_sleep)

    async def _run():
        s._ble = asyncio.Lock()
        s._sessions.attach(s._ble)
        await s.on_command("cooler", "power", "on")

    s._last["cooler"] = {"State": 0}
    asyncio.run(_run())
    assert order[0] == ("set_mode", "connect")
    assert slept, "the non-roof command no longer waits for the session"
    assert ("actuate", "cooler") in order


def test_on_command_lighting_is_fast_path_confirmed_by_notification(monkeypatch):
    """Lighting takes the fast path: NO preamble, NO blocking readback (verify=False); the write
    returns immediately and applied-ness comes from the unit's real 1502 Mode-4 notification."""
    import asyncio

    from calictl import overrides, protocol, serve

    funcs = protocol.load()
    overrides.apply(funcs)
    s = serve.Server(influx_enabled=False)
    s._persistent = True
    s._read_only = False
    s._last = {"lighting": {"ProfileNumber": 9}}  # non-empty -> skip the cold-cache read
    key = str(funcs["lighting"].state_char).lower()
    # a genuine Mode-4 state notification captured on-device: BrightnessLSeven (Kitchen/L7) = 8
    fresh = bytes.fromhex("090400000000000000000508d00ddddd")

    seen = {}

    class FakeSession:
        is_up = True
        _notif = {}

        async def actuate(self, func, frame, *, follow=None, verify=True, pre=None):
            seen["verify"], seen["pre"], seen["follow"] = verify, pre, follow

            async def push():  # the unit's Mode-4 arrives shortly after
                await asyncio.sleep(0.02)
                self._notif[key] = fresh

            asyncio.ensure_future(push())
            return None

    s._sessions._session = FakeSession()

    async def _run():
        s._ble = asyncio.Lock()
        return await s.on_command("lighting", "kitchen", 8)

    result = asyncio.run(_run())
    assert seen["pre"] is None  # no REQUEST_CONFIG preamble on the fast path
    assert seen["verify"] is False  # no blocking echo-readback
    assert result is True  # confirmed by the real Mode-4 notification (L7 == 8)
    assert s._last["lighting"]["BrightnessLSeven"] == 8  # served state updated from the push


# --- web UI start is optional: a bind failure must not crash the daemon ---


def test_maybe_start_web_none_when_no_port():
    s = serve.Server(influx_enabled=False)
    assert s._maybe_start_web(loop=None) is None  # _web_port unset


def test_maybe_start_web_survives_bind_failure(monkeypatch, capsys):
    from calictl import web

    def _boom(*_a, **_k):
        raise OSError(98, "Address already in use")

    monkeypatch.setattr(web, "serve_http", _boom)
    s = serve.Server(influx_enabled=False)
    s._web_port = 8088
    assert s._maybe_start_web(loop=None) is None  # swallowed, did not raise
    assert "web UI failed to start" in capsys.readouterr().out


def test_maybe_start_web_returns_server_on_success(monkeypatch, capsys):
    from calictl import web

    sentinel = object()
    monkeypatch.setattr(web, "serve_http", lambda *_a, **_k: sentinel)
    s = serve.Server(influx_enabled=False)
    s._web_port = 8088
    assert s._maybe_start_web(loop=None) is sentinel
    assert "web UI on http://0.0.0.0:8088" in capsys.readouterr().out


def test_auto_camper_toggle_persists_and_surfaces():
    """The auto-camper toggle flips + persists to the state cache and shows in _meta.auto_camper.
    (conftest points CALICTL_STATE_CACHE at a per-test temp, shared by both Server instances.)"""
    from calictl import serve

    s = serve.Server()
    be = serve.ServeBackend(s, loop=None)
    assert be.state()["_meta"]["auto_camper"]["enabled"] is False  # off by default
    assert be.set_auto_camper(True)["auto_camper"] is True
    assert be.state()["_meta"]["auto_camper"]["enabled"] is True
    s2 = serve.Server()  # fresh load from the same cache
    assert s2._autocamper.enabled is True
    be2 = serve.ServeBackend(s2, loop=None)
    assert be2.set_auto_camper(False)["auto_camper"] is False  # and back off


def test_load_last_survives_corrupt_auto_camper_state():
    """A present-but-null / garbage auto_camper_state must not crash Server.__init__ (the loader's
    documented 'missing/corrupt -> defaults' contract). Regression for the int(None) TypeError."""
    import json
    import os

    from calictl import serve

    cache = os.environ["CALICTL_STATE_CACHE"]  # conftest points this at a per-test temp
    with open(cache, "w") as f:
        json.dump({"auto_camper": True, "auto_camper_state": {"fails": None, "owe_restore": None}}, f)
    s = serve.Server()  # must not raise
    ac = s._autocamper
    assert ac.fails == 0 and ac.owe_restore is False  # safe defaults applied


def test_auto_camper_restore_debt_survives_restart():
    """The restore-after-park DEBT (owe_restore + pre_drive + wall-clock deadline + edge state) is
    persisted (via AutoCamper.to_state_dict/load), so a daemon restart / buspi reboot mid-drive
    doesn't silently drop a pending restore. Also verifies _load_last runs AFTER the AutoCamper is
    constructed (else the default would clobber the loaded debt)."""
    from calictl import serve

    s = serve.Server()
    ac = s._autocamper
    ac.owe_restore = True
    ac.pre_drive = {"master": True, "usb": True, "lights": False}
    ac.restore_until = 9_999_999_999.0  # wall-clock (far future) — survives the reload
    ac.fails = 2
    ac.prev_ignition = True  # mid-drive when saved -> park edge detectable on reload
    s._save_last()
    s2 = serve.Server()  # "restart" — same cache path (conftest-isolated)
    ac2 = s2._autocamper
    assert ac2.owe_restore is True
    assert ac2.pre_drive == {"master": True, "usb": True, "lights": False}
    assert ac2.restore_until == 9_999_999_999.0
    assert ac2.fails == 2
    assert ac2.prev_ignition is True


def test_meta_firmware_block_and_untested_flag():
    """_meta.firmware surfaces the version identity + the untested flag from general()."""
    from calictl import serve

    s = serve.Server(influx_enabled=False)
    s._last = {"general": {"AmbSwVersion": None, "CommunicationVersion": 3}}  # comm 3 -> untested
    meta = serve.ServeBackend(s, loop=None).state()["_meta"]
    assert meta["firmware"]["comm_version"] == 3
    assert meta["firmware"]["untested"] is True
    assert "0409/0410" in meta["firmware"]["tested"]
    assert isinstance(meta["anchors"], list)


def test_poll_captures_raw_frames_on_firmware_change(tmp_path, monkeypatch):
    """A version change between polls dumps a raw-frame snapshot; an unchanged version does not."""
    import asyncio

    from calictl import overrides, protocol, serve

    funcs = protocol.load()
    overrides.apply(funcs)
    s = serve.Server(influx_enabled=False)
    s._read_only = True
    s._fw_snapshot_dir = str(tmp_path)
    # first poll establishes the baseline (amb 0410), no capture; second poll sees 0411 -> capture
    raws = [
        {"general": bytes([0x30, 0x34, 0x31, 0x30, 0x30, 0x32, 0x30, 0x37, 0x02])},  # "0410"/"0207"/2
        {"general": bytes([0x30, 0x34, 0x31, 0x31, 0x30, 0x32, 0x30, 0x37, 0x02])},  # "0411"
    ]
    seq = iter(raws)

    async def fake_read_all(fns):
        return next(seq)

    monkeypatch.setattr(s.dev, "read_all", fake_read_all)

    async def _run():
        s._ble = asyncio.Lock()
        await s.poll()  # first-ever -> BASELINE snapshot (0410)
        n_after_1 = len(list(tmp_path.glob("fw-baseline-*.json")))
        await s.poll()  # 0411 -> DRIFT snapshot
        return n_after_1, len(list(tmp_path.glob("fw-drift-*.json")))

    n_base, n_drift = asyncio.run(_run())
    assert n_base == 1 and n_drift == 1  # baseline captured, then the drift
    snap = list(tmp_path.glob("fw-drift-0411-*.json"))[0].read_text()
    assert "30343131" in snap  # the raw "0411" bytes captured
    assert s._fw_seen == ("0411", 2)


def test_poll_skips_ble_read_while_pairing_active(monkeypatch):
    """Single BLE owner rule: a pairing flow mid-flight (scanning/connecting/.../resetting) OWNS
    the radio, so the periodic poll must skip its BLE read entirely -- not just part of it -- or
    it becomes a second BLE actor against hci0 fighting the wizard for the connection."""
    import asyncio

    from calictl import serve

    s = serve.Server(influx_enabled=False)
    called = {"n": 0}

    async def fake_read_all(fns):
        called["n"] += 1
        return {}

    monkeypatch.setattr(s.dev, "read_all", fake_read_all)

    class FakeRunner:
        def __init__(self, state):
            self._state = state

        def snapshot(self):
            return {"state": self._state, "attempts": 0, "error": None, "address": None}

    for state in ("scanning", "connecting", "waiting_passkey", "pairing", "verifying", "resetting"):
        s._pairing = FakeRunner(state)
        result = asyncio.run(s.poll())
        assert result == {}
    assert called["n"] == 0  # NO device read happened for any active pairing state


def test_poll_proceeds_when_pairing_idle_bonded_or_error(monkeypatch):
    """idle/bonded/error mean no flow is actively using the radio -> polling resumes as before."""
    import asyncio

    from calictl import serve

    s = serve.Server(influx_enabled=False)
    called = {"n": 0}

    async def fake_read_all(fns):
        called["n"] += 1
        return {}

    monkeypatch.setattr(s.dev, "read_all", fake_read_all)

    class FakeRunner:
        def __init__(self, state):
            self._state = state

        def snapshot(self):
            return {"state": self._state, "attempts": 0, "error": None, "address": None}

    async def _run():
        s._ble = asyncio.Lock()
        for pairing in (None, FakeRunner("idle"), FakeRunner("bonded"), FakeRunner("error")):
            s._pairing = pairing
            await s.poll()

    asyncio.run(_run())
    assert called["n"] == 4  # every non-active state (including no runner) reached the BLE read


def test_web_server_binds_without_reverse_dns(tmp_path, monkeypatch):
    """serve_http MUST NOT block on socket.getfqdn. On a host with slow/absent reverse-DNS (macOS,
    some CI runners, a parked van with no uplink) that lookup hangs for tens of seconds or forever,
    stalling the daemon before the web UI binds (root-caused 2026-08-28 via a faulthandler dump).
    We sabotage getfqdn to prove server_bind never calls it, and that the server binds + serves at once.

    .. test:: The web server binds without a reverse-DNS lookup
       :id: T_WEB_NO_REVERSE_DNS
       :links: R_WEB_NO_REVERSE_DNS
    """
    import json
    import socket
    import urllib.request

    from calictl import web

    def _boom(*a, **k):
        raise AssertionError("server_bind called socket.getfqdn — it would hang on a slow resolver")

    monkeypatch.setattr(socket, "getfqdn", _boom)

    class _Backend:
        read_only = True

        def state(self):
            return {"_meta": {"read_only": True}}

    httpd = web.serve_http(_Backend(), str(tmp_path), host="127.0.0.1", port=0)  # port 0 = ephemeral
    try:
        port = httpd.server_address[1]
        with urllib.request.urlopen("http://127.0.0.1:%d/api/state" % port, timeout=3) as r:
            assert r.status == 200
            assert "_meta" in json.load(r)
    finally:
        httpd.shutdown()


def test_command_surfaces_precondition_refusal_without_actuating():
    """A physical-precondition refusal (roof-reading while roof closed) must reach the web client
    as a distinct `refused` reason, NOT be scheduled as a BLE write. Regression: the reason used to
    collapse into on_command's None and the UI showed a misleading 'Sent — check the lamp'.
    loop=None proves nothing was scheduled (run_coroutine_threadsafe would raise)."""
    from calictl import serve

    s = serve.Server(influx_enabled=False)
    s._read_only = False
    s._last = {"roof": {"Position": 0}}  # roof closed
    res = serve.ServeBackend(s, loop=None, read_only=False).command("lighting", "roof-reading", 8)
    assert res["ok"] is True and res["applied"] is False
    assert "refused" in res and "roof" in res["refused"].lower()
    # a NON-gated command with loop=None would raise (proves the gate short-circuited before scheduling)


def test_roof_stop_sets_event_lockfree_to_interrupt_inflight_move():
    """A hold-to-move release ('stop') must interrupt an in-flight open/close that HOLDS the _ble
    lock — so 'stop' flips the shared event WITHOUT acquiring the lock. Simulate a move in flight
    (lock held, event clear) and assert the stop command sets the event and returns without blocking
    on the lock."""
    import asyncio

    from calictl import serve

    s = serve.Server(influx_enabled=False)
    s._read_only = False

    async def _run():
        s._ble = asyncio.Lock()
        s._roof_stop = asyncio.Event()  # a move is 'in flight': event clear
        await s._ble.acquire()  # the move loop holds the lock
        try:
            # stop must NOT block on the held lock; it just flips the event
            await asyncio.wait_for(s.on_command("roof", "stop", None), timeout=1.0)
        finally:
            s._ble.release()
        return s._roof_stop.is_set()

    assert asyncio.run(_run()) is True  # event set -> in-flight loop will break + STOP


# --- guided pairing: serve.py wiring (task 5) ------------------------------------------------


def test_pairing_snapshot_idle_with_no_runner_falls_back_to_cache_address(monkeypatch, tmp_path):
    """No wizard has run yet this process -> idle default, address read from the persisted
    pairing cache (preferred over CALICTL_ADDR when both are set)."""
    from calictl import serve

    cache = tmp_path / "pairing.json"
    cache.write_text('{"address": "AA:BB:CC:DD:EE:FF"}')
    monkeypatch.setenv("CALICTL_PAIRING_CACHE", str(cache))
    monkeypatch.setenv("CALICTL_ADDR", "11:22:33:44:55:66")
    s = serve.Server(influx_enabled=False)
    assert s._pairing is None
    assert s.pairing_snapshot() == {
        "state": "idle",
        "attempts": 0,
        "error": None,
        "address": "AA:BB:CC:DD:EE:FF",
        "radio_busy": False,
    }


def test_pairing_snapshot_idle_falls_back_to_env_addr(monkeypatch, tmp_path):
    """No wizard, no pairing cache, but CALICTL_ADDR is configured (the buspi case) ->
    the env address surfaces so the web UI offers Unpair for that bond."""
    from calictl import serve

    monkeypatch.setenv("CALICTL_PAIRING_CACHE", str(tmp_path / "missing.json"))
    monkeypatch.setenv("CALICTL_ADDR", "11:22:33:44:55:66")
    s = serve.Server(influx_enabled=False)
    assert s.pairing_snapshot() == {
        "state": "idle",
        "attempts": 0,
        "error": None,
        "address": "11:22:33:44:55:66",
        "radio_busy": False,
    }


def test_pairing_snapshot_idle_with_no_cache_file(monkeypatch, tmp_path):
    from calictl import serve

    monkeypatch.delenv("CALICTL_ADDR", raising=False)
    monkeypatch.setenv("CALICTL_PAIRING_CACHE", str(tmp_path / "missing.json"))
    s = serve.Server(influx_enabled=False)
    assert s.pairing_snapshot() == {
        "state": "idle",
        "attempts": 0,
        "error": None,
        "address": None,
        "radio_busy": False,
    }


def test_pairing_snapshot_uses_runner_when_present():
    from calictl import serve

    s = serve.Server(influx_enabled=False)

    class FakeRunner:
        def snapshot(self):
            return {"state": "waiting_passkey", "attempts": 0, "error": None, "address": None}

    s._pairing = FakeRunner()
    assert s.pairing_snapshot()["state"] == "waiting_passkey"


def test_pairing_command_start_parks_supervisor_before_starting(monkeypatch):
    """A pairing flow must own the radio: `set_mode("disconnect")` parks the persistent-session
    supervisor BEFORE the runner starts (single-BLE-owner rule)."""
    import asyncio

    from calictl import serve

    s = serve.Server(influx_enabled=False)
    calls = []

    class FakeRunner:
        async def start(self):
            calls.append("start")

        def snapshot(self):  # pairing_command's return value (matches GET /api/pairing's shape)
            return {"state": "scanning", "attempts": 0, "error": None, "address": None}

    s._pairing = FakeRunner()

    async def fake_set_mode(action):
        calls.append(("set_mode", action))
        return {"mode": "release"}

    monkeypatch.setattr(s._sessions, "set_mode", fake_set_mode)

    asyncio.run(s.pairing_command("start", None))
    assert calls == [("set_mode", "disconnect"), "start"]


def test_pairing_command_passkey_forwards_int():
    import asyncio

    from calictl import serve

    s = serve.Server(influx_enabled=False)
    seen = {}

    class FakeRunner:
        async def enter_passkey(self, pk):
            seen["pk"] = pk

        def snapshot(self):
            return {"state": "pairing", "attempts": 0, "error": None, "address": None}

    s._pairing = FakeRunner()

    asyncio.run(s.pairing_command("passkey", "123456"))
    assert seen["pk"] == 123456


def test_pairing_command_reset_with_confirm_calls_runner_reset():
    import asyncio

    from calictl import serve

    s = serve.Server(influx_enabled=False)
    calls = []

    class FakeRunner:
        async def reset(self):
            calls.append("reset")

        def snapshot(self):
            return {"state": "idle", "attempts": 0, "error": None, "address": None}

    s._pairing = FakeRunner()

    asyncio.run(s.pairing_command("reset", None))
    assert calls == ["reset"]


def test_pairing_command_passkey_and_cancel_are_noop_without_a_runner():
    """No runner yet (wizard never started) -> passkey/cancel are safe no-ops, never crash."""
    import asyncio

    from calictl import serve

    s = serve.Server(influx_enabled=False)
    asyncio.run(s.pairing_command("passkey", "123456"))
    asyncio.run(s.pairing_command("cancel", None))
    assert s._pairing is None


def test_pairing_command_reset_creates_a_runner_when_none_exists():
    """reset with no runner still creates one (BluezTransport construction is stdlib-only —
    bleak/dbus_fast are lazy inside its methods) so remove_bond can actually run."""
    import asyncio

    from calictl import serve

    s = serve.Server(influx_enabled=False)
    assert s._pairing is None
    asyncio.run(s.pairing_command("reset", None))
    assert s._pairing is not None
    assert s.pairing_snapshot()["state"] == "idle"  # RESET -> RESET_DONE settles back to idle


# --- fix-wave: adopt the bonded address into the RUNNING daemon (blocker) --------------------


def test_ensure_pairing_runner_wires_on_bonded_to_adopt_the_address():
    """`_ensure_pairing_runner` must hook `runner.on_bonded` to `Server._on_pairing_bonded` --
    else a real bond never reaches `self.dev.addr` and polling keeps targeting the old address
    until a restart."""
    from calictl import serve

    s = serve.Server(addr="11:11:11:11:11:11", influx_enabled=False)
    runner = s._ensure_pairing_runner()
    assert runner.on_bonded == s._on_pairing_bonded
    runner.on_bonded("AA:BB:CC:DD:EE:FF")
    assert s.dev.addr == "AA:BB:CC:DD:EE:FF"


def test_pairing_command_start_adopts_bonded_address_from_a_fake_runner():
    """End-to-end through `pairing_command`: a runner that reports BONDED+address (here a fake
    standing in for a real flow reaching persist_bond) must update the live `Server.dev.addr` --
    no daemon restart required. `self.dev` is shared by reference with `_sessions`/poll/actuate,
    so this one mutation is enough for all of them."""
    import asyncio

    from calictl import serve

    s = serve.Server(addr="11:11:11:11:11:11", influx_enabled=False)

    class FakeRunner:
        on_bonded = None

        async def start(self):
            self.on_bonded("22:22:22:22:22:22")  # simulate reaching BONDED with a fresh address

        def snapshot(self):
            return {"state": "bonded", "attempts": 0, "error": None, "address": "22:22:22:22:22:22"}

    fake = FakeRunner()
    fake.on_bonded = s._on_pairing_bonded  # mirrors the wiring _ensure_pairing_runner does
    s._pairing = fake

    asyncio.run(s.pairing_command("start", None))
    assert s.dev.addr == "22:22:22:22:22:22"


# --- guided pairing: web.py /api/pairing routing (task 5) ------------------------------------


def test_pairing_web_api_routes(tmp_path):
    """web.py's /api/pairing contract: GET returns the backend snapshot; allowed in read-only
    (contrast: /api/command 405); reset needs confirm; passkey format is checked before the
    backend is ever called; unknown action rejected."""
    import json
    import urllib.error
    import urllib.request

    from calictl import web

    calls = []

    class _Backend:
        read_only = True  # a read-only Server must still accept pairing POSTs

        def pairing_snapshot(self):
            return {"state": "idle", "attempts": 0, "error": None, "address": None}

        def pairing_command(self, action, value):
            calls.append((action, value))
            return {"state": "idle", "attempts": 0, "error": None, "address": None}

    httpd = web.serve_http(_Backend(), str(tmp_path), host="127.0.0.1", port=0)
    base = "http://127.0.0.1:%d" % httpd.server_address[1]

    def post(path, body):
        req = urllib.request.Request(
            base + path,
            data=json.dumps(body).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=3) as r:
                return r.status, json.load(r)
        except urllib.error.HTTPError as e:
            return e.code, json.load(e)

    try:
        with urllib.request.urlopen(base + "/api/pairing", timeout=3) as r:
            assert json.load(r) == {"state": "idle", "attempts": 0, "error": None, "address": None}

        status, _ = post("/api/pairing", {"action": "start"})
        assert status == 200 and calls == [("start", None)]

        status, _ = post("/api/pairing", {"action": "passkey", "value": "123456"})
        assert status == 200 and calls[-1] == ("passkey", "123456")

        for bad in ("12ab56", "12345", 123456):
            status, body = post("/api/pairing", {"action": "passkey", "value": bad})
            assert status == 400 and body["error"] == "bad_passkey"
        assert calls[-1] == ("passkey", "123456")  # none of the bad values reached the backend

        status, body = post("/api/pairing", {"action": "reset"})
        assert status == 400 and body["error"] == "confirm_required"

        status, _ = post("/api/pairing", {"action": "reset", "confirm": True})
        assert status == 200 and calls[-1] == ("reset", None)

        status, body = post("/api/pairing", {"action": "bogus"})
        assert status == 400 and body["error"] == "bad_action"

        # contrast: the SAME read-only backend still refuses /api/command
        status, body = post("/api/command", {"function": "cooler", "what": "power", "value": "on"})
        assert status == 405 and body["error"] == "read_only"
    finally:
        httpd.shutdown()


def test_state_meta_reports_paired():
    from calictl import device, serve

    s = serve.Server(device.UNPAIRED_ADDR, influx_enabled=False)
    be = serve.ServeBackend(s, loop=None)
    assert be.state()["_meta"]["paired"] is False
    s.dev.addr = "11:22:33:44:55:66"  # what _on_pairing_bonded does after a bond
    assert be.state()["_meta"]["paired"] is True


def test_pairing_start_waits_for_an_in_flight_ble_operation(monkeypatch):
    """poll() only skips when a pairing flow is ALREADY active; a poll that took the BLE lock a
    moment before "start" keeps connecting while the wizard begins to scan, and on one radio the
    two collide (BlueZ InProgress on the scan, a dbus EOFError on the connect — 2026-09-25). So the
    runner's start() still runs UNDER the lock — but the HTTP request must not wait for it: a poll
    can hold the lock ~100 s against an unreachable unit, past the web bridge's 30 s (-> HTTP 500
    "pairing_failed"). "start" answers at once with a "scanning" snapshot, poll() skips while the
    start is pending (also when it already queued for the lock), and start() runs once the lock
    is free, holding it.

    .. test:: pairing start never blocks on, nor races, an in-flight BLE operation
       :id: T_PAIRING_START_PENDING
       :links: R_PAIRING_BLUEZ_TRANSPORT
    """
    import asyncio

    from calictl import serve

    monkeypatch.setattr(serve, "PAIRING_START_WAIT_S", 0.05)
    s = serve.Server(influx_enabled=False)
    calls = []

    class FakeRunner:
        async def start(self):
            calls.append(("start", s._ble.locked()))

        def snapshot(self):
            return {
                "state": "error",
                "attempts": 3,
                "error": "connect_failed",
                "address": None,
                "radio_busy": False,
            }

    s._pairing = FakeRunner()

    async def fake_set_mode(action):
        return {"mode": "release"}

    monkeypatch.setattr(s._sessions, "set_mode", fake_set_mode)

    def _no_read(*a, **k):
        raise AssertionError("poll() read BLE while a pairing start was pending")

    monkeypatch.setattr(s.dev, "read_all", _no_read)

    async def _run():
        s._ble = asyncio.Lock()
        await s._ble.acquire()  # a poll is mid-read (unit unreachable)
        snap = await asyncio.wait_for(s.pairing_command("start", None), 1.0)  # does NOT block
        assert snap["state"] == "scanning" and snap["error"] is None
        assert calls == [] and s._pairing_pending
        assert await s.poll() == {}  # a new poll skips while start is pending
        queued = asyncio.ensure_future(s.poll())  # ...and one that queued for the lock earlier
        await asyncio.sleep(0.01)
        s._ble.release()
        await asyncio.sleep(0.05)
        assert await queued == {}
        assert not s._pairing_pending and s._pairing_start_task is None

    asyncio.run(_run())
    assert calls == [("start", True)]


def test_cancel_abandons_a_pending_pairing_start(monkeypatch):
    import asyncio

    from calictl import serve

    monkeypatch.setattr(serve, "PAIRING_START_WAIT_S", 0.01)
    s = serve.Server(influx_enabled=False)
    calls = []

    class FakeRunner:
        async def start(self):
            calls.append("start")

        async def cancel(self):
            calls.append("cancel")

        def snapshot(self):
            return {"state": "idle", "attempts": 0, "error": None, "address": None, "radio_busy": False}

    s._pairing = FakeRunner()

    async def fake_set_mode(action):
        return {"mode": "release"}

    monkeypatch.setattr(s._sessions, "set_mode", fake_set_mode)

    async def _run():
        s._ble = asyncio.Lock()
        await s._ble.acquire()
        await s.pairing_command("start", None)
        snap = await s.pairing_command("cancel", None)
        s._ble.release()
        await asyncio.sleep(0.02)
        return snap

    snap = asyncio.run(_run())
    assert calls == ["cancel"] and snap["state"] == "idle" and not s._pairing_pending


def test_second_start_while_scanning_is_a_noop():
    """Two browser tabs press "Connect now": the second must not start a second scan."""
    import asyncio

    from calictl import pairing, serve
    from calictl.pairing_bluez import PairingRunner

    s = serve.Server(influx_enabled=False)
    scans = []

    class T:
        radio_busy = False

        async def start_scan(self):
            scans.append(1)

        async def stop_scan(self):
            pass

    s._pairing = PairingRunner(T())

    async def fake_set_mode(action):
        return {"mode": "release"}

    s._sessions.set_mode = fake_set_mode

    async def _run():
        s._ble = asyncio.Lock()
        await s.pairing_command("start", None)
        await s.pairing_command("start", None)
        return s._pairing.state

    state = asyncio.run(_run())
    assert scans == [1]
    assert state == pairing.PairingState(pairing.SCANNING, 0, pairing.ERR_NONE)


def test_pairing_command_passkey_keeps_leading_zero_value():
    import asyncio

    from calictl import serve

    s = serve.Server(influx_enabled=False)
    seen = {}

    class FakeRunner:
        async def enter_passkey(self, pk):
            seen["pk"] = pk

        def snapshot(self):
            return {"state": "pairing", "attempts": 0, "error": None, "address": None, "radio_busy": False}

    s._pairing = FakeRunner()
    asyncio.run(s.pairing_command("passkey", "012345"))
    assert seen["pk"] == 12345


def _light_server(monkeypatch, pushes):
    s = serve.Server(influx_enabled=False)
    s._persistent = True
    s._read_only = False
    s._last = {"lighting": {"ProfileNumber": 9, "Mode": 4}}
    key = str(s.funcs["lighting"].state_char).lower()
    writes, calls = [], []

    class FakeSession:
        is_up = True
        _notif = {}

        async def actuate(self, func, frame, *, follow=None, verify=True, preface=None):
            calls.append(1)
            if preface is not None:
                writes.append(preface.hex())
            writes.append(frame.hex())
            if pushes:
                nxt = bytes.fromhex(pushes.pop(0))

                async def push():
                    await asyncio.sleep(0.02)
                    self._notif[key] = nxt

                asyncio.ensure_future(push())
            return None

    s._sessions._session = FakeSession()
    s.calls = calls
    return s, writes


def test_wakeup_write_is_not_latched_only_the_units_own_frames_are(monkeypatch):
    """
    .. test:: The daemon never latches the wake-up config from its OWN write (ACK-but-not-applied stays unknown)
       :id: T_SERVE_LIGHT_LATCH
       :links: R_LIGHT_CONFIG_LATCH
    """
    import datetime

    monkeypatch.setattr(control, "local_now", lambda: datetime.datetime(2026, 10, 5, 17, 25, 6))
    s, writes = _light_server(monkeypatch, ["091000000000000000000005d00ddddd"])  # a later non-config push

    async def _run():
        s._ble = asyncio.Lock()
        return await s.on_command("lighting", "wakeup", "07:00 on")

    asyncio.run(_run())
    assert writes[0] == "0e146ac49c701101eeeeeeeeeeeeeeee"
    st = serve.ServeBackend(s, None).state()["lighting"]
    # Controller ruling R4: the latch is fed only by the unit's 1502 frames, never by the frame we
    # wrote (a write-through echo is not proof of actuation); the unit pushed no Mode-20 frame here.
    assert st["wakeup"] is None
    # and a CLI time-only edit with no config must not make the card look unit-reported
    assert "WakeupTimestamp" not in s._last["lighting"]


def test_save_profile_with_colour_writes_the_set_color_preface_first(monkeypatch):
    s, writes = _light_server(monkeypatch, [])
    s._last = {
        "lighting": protocol.decode(s.funcs["lighting"], bytes.fromhex("091000000000000000000005d00ddddd"))
    }

    async def _run():
        s._ble = asyncio.Lock()
        return await s.on_command("lighting", "save_profile", "1 red")

    asyncio.run(_run())
    assert writes == ["010600000000000900000005e00eeeee", "010400000000000000000005e00eeeee"]
    assert len(s.calls) == 1  # preface + save in ONE actuate (one arm window)


def test_save_profile_cold_path_is_one_actuate_with_the_preface(monkeypatch):
    s, _ = _light_server(monkeypatch, [])
    s._sessions._session = None  # no persistent session: the daemon's own connection
    s._last = {
        "lighting": protocol.decode(s.funcs["lighting"], bytes.fromhex("091000000000000000000005d00ddddd"))
    }
    got = []

    async def dev_actuate(func, frame, *, verify=True, follow=None, preface=None):
        got.append((preface.hex() if preface else None, frame.hex()))
        return None

    monkeypatch.setattr(s.dev, "actuate", dev_actuate)

    async def _run():
        s._ble = asyncio.Lock()
        return await s.on_command("lighting", "save_profile", "1 red")

    asyncio.run(_run())
    assert got == [("010600000000000900000005e00eeeee", "010400000000000000000005e00eeeee")]


def test_wakeup_time_edit_keeps_the_unit_reported_enabled_state(monkeypatch):
    """Controller ruling (Task 6 fix round 1): a time edit carries the enabled state the unit last
    reported (the decompile passes the whole current config to dg/h.m0)."""
    import datetime

    monkeypatch.setattr(control, "local_now", lambda: datetime.datetime(2026, 10, 5, 17, 25, 6))
    s, writes = _light_server(monkeypatch, [])
    s._last = {"lighting": {"Mode": 4, "WakeupTimestamp": 6 * 3600, "WakeupLightValue": 0x1301}}  # ON

    async def _run():
        s._ble = asyncio.Lock()
        return await s.on_command("lighting", "wakeup", "07:00")

    asyncio.run(_run())
    d = control.decode_control(s.funcs["lighting"], bytes.fromhex(writes[0]))
    assert d["LightValue"] & 1 == 1  # unit-reported ON carried
    assert d["LightValue"] >> 8 & 0xF == 0b0011  # areas carried


def test_poll_keeps_the_lighting_config_across_a_later_frame(monkeypatch):
    """A polled non-config 1502 frame must not wipe the latched wake-up config."""
    s = serve.Server(influx_enabled=False)
    s._last = {"lighting": {"WakeupTimestamp": 25200, "WakeupLightValue": 0x1311}}

    async def fake_read_all(fns):
        return {"lighting": bytes.fromhex("091000000000000000000005d00ddddd")}

    monkeypatch.setattr(s.dev, "read_all", fake_read_all)

    async def _run():
        s._ble = asyncio.Lock()
        await s.poll()

    asyncio.run(_run())
    assert s._last["lighting"]["WakeupTimestamp"] == 25200
    assert serve.ServeBackend(s, None).state()["lighting"]["wakeup"]["time"] == "07:00"


def _wake_state_hex(time_s, lv):
    from tools import mock_unit

    f = protocol.load()["lighting"]
    return mock_unit._pack_state(f, {"Mode": 20, "ProfileNumber": 14, "Timestamp": time_s, "LightValue": lv})


def test_a_pushed_unit_frame_latches_the_lighting_config():
    """The daemon latches wake-up / door / favourite config from the unit's own 1502 pushes, not only
    from polls (ruling R4); a lighting state without a cached decode is left alone.

    .. test:: Push latch feeds the lighting config
       :id: T_SERVE_PUSH_LATCH
       :links: R_LIGHT_CONFIG_LATCH
    """
    s = serve.Server(influx_enabled=False)
    ch = str(s.funcs["lighting"].state_char).lower()
    s._on_push(ch, _wake_state_hex(7 * 3600, 0x1101))
    assert "lighting" not in s._last  # nothing cached yet: never invent a half state
    s._last = {"lighting": {"ProfileNumber": 9, "Mode": 4}}
    s._on_push(ch, _wake_state_hex(7 * 3600, 0x1101))
    assert serve.ServeBackend(s, None).state()["lighting"]["wakeup"]["time"] == "07:00"


def test_wakeup_edit_pulls_the_config_with_request_config_then_proceeds(monkeypatch):
    """Ruling R5: a wake-up edit with no unit-reported config first sends REQUEST_CONFIG (Mode 12 +
    commit) on the live session and latches the reply, then re-checks the gate.

    .. test:: Daemon pulls the lighting config before refusing a wake-up edit
       :id: T_SERVE_WAKEUP_PULL
       :links: R_LIGHT_WAKEUP, R_LIGHT_CONFIG_PULL
    """
    import datetime

    monkeypatch.setattr(control, "local_now", lambda: datetime.datetime(2026, 10, 5, 17, 25, 6))
    s, writes = _light_server(monkeypatch, [])
    ch = str(s.funcs["lighting"].state_char).lower()
    sess = s._sessions._session
    orig = sess.actuate

    async def actuate(func, frame, **kw):
        await orig(func, frame, **kw)
        if frame.hex() == control.LIGHT_REQUEST_CONFIG.hex():  # the unit answers with its wake-up config
            s._on_push(ch, _wake_state_hex(6 * 3600, 0x1301))
        return None

    sess.actuate = actuate

    async def _run():
        s._ble = asyncio.Lock()
        return await s.on_command("lighting", "wakeup", "07:00")

    asyncio.run(_run())
    assert writes[0] == control.LIGHT_REQUEST_CONFIG.hex()  # (the commit rides as `follow`)
    d = control.decode_control(s.funcs["lighting"], bytes.fromhex(writes[1]))
    assert d["LightValue"] & 1 == 1 and d["LightValue"] >> 8 & 0xF == 0b0011  # unit-reported ON + areas


def test_wakeup_edit_still_unknown_after_the_pull_is_refused_not_written(monkeypatch):
    s, writes = _light_server(monkeypatch, [])

    async def _run():
        s._ble = asyncio.Lock()
        return await s.on_command("lighting", "wakeup", "07:00")

    assert asyncio.run(_run()) is None
    assert writes == [control.LIGHT_REQUEST_CONFIG.hex()]  # only the pull


def _unit_a_server(monkeypatch):
    """A daemon bonded to unit A with A's wake-up config (ON, 06:00) latched and persisted."""
    s, writes = _light_server(monkeypatch, [])
    s.dev.addr = "11:11:11:11:11:11"
    s._last["lighting"].update(WakeupTimestamp=6 * 3600, WakeupLightValue=0x1301)
    s._save_last()

    class FakeRunner:
        on_bonded = None

        async def reset(self):
            pass

        def snapshot(self):
            return {"state": "idle", "attempts": 0, "error": None, "address": None}

    s._pairing = FakeRunner()
    return s, writes


def _wakeup_edit(s):
    async def read_one(func):  # unit B's own lighting state: lamps only, no config reported yet
        return bytes.fromhex(_light_hex(Mode=4, ProfileNumber=9))

    s._sessions._session.read_one = read_one

    async def _run():
        s._ble = asyncio.Lock()
        return await s.on_command("lighting", "wakeup", "07:00")

    return asyncio.run(_run())


def test_unpair_then_pair_another_unit_forgets_the_old_units_config(monkeypatch):
    """#254: unit A's latched config must not gate (or ride along on) writes to unit B. Unpair, pair
    B (which has not reported any config): a wake-up edit pulls REQUEST_CONFIG and is refused —
    never written with A's enabled bit — and the persisted state file no longer holds A's state.

    .. test:: Unpair / a new bond forgets the previous unit's cached state
       :id: T_SERVE_UNIT_CHANGE_FORGETS
       :links: R_SERVE_UNIT_CHANGE_FORGETS, R_LIGHT_CONFIG_LATCH, R_LIGHT_CONFIG_PULL
    """
    s, writes = _unit_a_server(monkeypatch)
    asyncio.run(s.pairing_command("reset", None))
    s._on_pairing_bonded("22:22:22:22:22:22")
    assert _wakeup_edit(s) is None
    assert writes == [control.LIGHT_REQUEST_CONFIG.hex()]  # the pull only, no edit with A's config
    import json

    with open(s._state_cache) as f:
        assert "lighting" not in json.load(f)["last"]


def test_unpair_takes_the_daemon_off_the_old_unit(monkeypatch):
    """#594: after Unpair the daemon must stop targeting the old unit: ``dev.addr`` falls back to
    the unpaired placeholder (no poll connects to the removed bond) and the live session is
    released.

    .. test:: Unpair takes the daemon off the old unit
       :id: T_SERVE_UNPAIR_CLEARS_TARGET
       :links: R_SERVE_UNIT_CHANGE_FORGETS
    """
    s, _ = _unit_a_server(monkeypatch)
    modes = []

    async def fake_set_mode(action):
        modes.append(action)

    monkeypatch.setattr(s._sessions, "set_mode", fake_set_mode)
    asyncio.run(s.pairing_command("reset", None))
    assert not s.dev.paired
    assert modes == ["disconnect"]


def test_unpair_mid_flow_keeps_the_unit(monkeypatch):
    """#602: Unpair while a flow runs is a no-op in the SM (EV_RESET outside bonded/error/idle);
    the daemon must keep the unit's cached state and its target then.

    .. test:: Unpair mid-flow changes nothing
       :id: T_SERVE_UNPAIR_MID_FLOW_NOOP
       :links: R_SERVE_UNIT_CHANGE_FORGETS
    """
    s, _ = _unit_a_server(monkeypatch)
    s._pairing.snapshot = lambda: {"state": "scanning", "attempts": 0, "error": None, "address": None}
    asyncio.run(s.pairing_command("reset", None))
    assert s.dev.addr == "11:11:11:11:11:11"
    assert s._last["lighting"]["WakeupTimestamp"] == 6 * 3600


def test_bonding_a_different_unit_without_unpair_forgets_the_old_state(monkeypatch):
    """A bond to a NEW identity clears the cache even without an explicit unpair; re-bonding the SAME
    unit keeps it (its config is still that unit's)."""
    s, writes = _unit_a_server(monkeypatch)
    s._on_pairing_bonded("11:11:11:11:11:11")
    assert s._last["lighting"]["WakeupTimestamp"] == 6 * 3600
    s._on_pairing_bonded("22:22:22:22:22:22")
    assert s._last == {}
    assert _wakeup_edit(s) is None and writes == [control.LIGHT_REQUEST_CONFIG.hex()]


def test_a_save_ack_does_not_make_the_favourite_the_active_profile(monkeypatch):
    """Only an activate sets the active profile; the save ack (Mode 4 / PN N) must not — nor the door
    (Mode 16 / PN 8) or wake-up (Mode 20 / PN 14) config echoes."""
    from tools import mock_unit

    f = protocol.load()["lighting"]
    ack = mock_unit._pack_state(f, {"Mode": 4, "ProfileNumber": 1}).hex()
    s, writes = _light_server(monkeypatch, [ack])

    async def _run():
        s._ble = asyncio.Lock()
        return await s.on_command("lighting", "save_profile", "1")

    asyncio.run(_run())
    assert s._last["lighting"]["ProfileNumber"] == 9  # unchanged


def test_a_door_echo_does_not_become_the_active_profile(monkeypatch):
    from tools import mock_unit

    f = protocol.load()["lighting"]
    echo = mock_unit._pack_state(f, {"Mode": 16, "ProfileNumber": 8, "LightValue": 1}).hex()
    s, writes = _light_server(monkeypatch, [echo])

    async def _run():
        s._ble = asyncio.Lock()
        return await s.on_command("lighting", "door_contact", "on")

    asyncio.run(_run())
    assert s._last["lighting"]["ProfileNumber"] == 9 and s._last["lighting"]["DoorContact"] == 1


# --- #284: a 1502 read returns the unit's LAST frame of any kind (CAPTURE 2026-10-10) ---

_ZONES_9 = "090400000000000000050000d07ddddd"  # the last ramp frame of a zone SET (PN 9, Mode 4), real


def _light_hex(**vals):
    from tools import mock_unit

    return mock_unit._pack_state(protocol.load()["lighting"], vals).hex()


def _poll_frames(monkeypatch, *frames):
    """Poll once per frame (each read returns that frame); the served lighting state after the last."""
    s = serve.Server(influx_enabled=False)
    reads = [bytes.fromhex(h) for h in frames]

    async def fake_read_all(fns):
        return {"lighting": reads.pop(0)}

    monkeypatch.setattr(s.dev, "read_all", fake_read_all)

    async def _run():
        s._ble = asyncio.Lock()
        for _ in frames:
            await s.poll()

    asyncio.run(_run())
    return serve.ServeBackend(s, None).state()["lighting"]


def test_poll_door_contact_echo_keeps_the_active_profile(monkeypatch):
    """
    .. test:: A door-contact echo read on 1502 is not an active profile
       :id: T_SERVE_LIGHT_ACTIVE_DOOR
       :links: R_LIGHT_ACTIVE_PROFILE
    """
    st = _poll_frames(
        monkeypatch, _ZONES_9, "081000000000000100000000d00ddddd"
    )  # real door echo (Mode 16 / PN 8)
    assert st["profile"] == 9 and st["mode"] == 4
    assert st["brightness_zone_3"] == 5 and st["brightness_zone_12"] == 7  # the lamps, not the echo's zeros
    assert st["door_contact"] is True  # the echo's config is still latched


def test_poll_request_config_reply_frames_keep_the_active_profile(monkeypatch):
    """The six reply frames (Mode 12, 6, 8, 16/PN 8, 20, 24), and a favourite save ack (Mode 4 / PN 5)."""
    reply = [
        _light_hex(ProfileNumber=0, Mode=12, LightValue=0b1010001),
        _light_hex(ProfileNumber=9, Mode=6, LightValue=1),
        _light_hex(ProfileNumber=0, Mode=8, LightValue=4),
        _light_hex(ProfileNumber=8, Mode=16, LightValue=0),
        _light_hex(ProfileNumber=0, Mode=20, Timestamp=25200, LightValue=0x1311),
        _light_hex(ProfileNumber=0, Mode=24, Timestamp=1791000000),
        _light_hex(ProfileNumber=5, Mode=4),
    ]
    for frame in reply:
        st = _poll_frames(monkeypatch, _ZONES_9, frame)
        assert (st["profile"], st["mode"], st["brightness_zone_12"]) == (9, 4, 7), frame
    st = _poll_frames(monkeypatch, _ZONES_9, *reply)
    assert st["profile"] == 9 and st["favourites_stored"] == [1, 5, 7] and st["wakeup"]["time"] == "07:00"


def test_poll_favourite_activation_changes_the_active_profile(monkeypatch):
    activated = _light_hex(ProfileNumber=1, Mode=16, BrightnessLTwo=3)  # SET_PROFILE favourite 1 applied
    st = _poll_frames(monkeypatch, _ZONES_9, activated)
    assert st["profile"] == 1 and st["brightness_zone_2"] == 3 and st["brightness_zone_12"] == 0
    assert _poll_frames(monkeypatch, activated, _ZONES_9)["profile"] == 9  # a zone SET is live state too


def test_confirm_waits_past_the_rising_zones_first_frame(monkeypatch):
    """The real unit pushes a rising zone as 1, then its level ~100 ms later (CAPTURE 2026-10-10).

    .. test:: Lighting confirm waits for the frame with the requested level
       :id: T_SERVE_LIGHT_TWO_FRAME_CONFIRM
       :links: R_LIGHT_ACTIVE_PROFILE
    """
    monkeypatch.setattr(serve, "_FAST_CONFIRM_S", 1.0)
    s, _ = _light_server(monkeypatch, [])
    key = str(s.funcs["lighting"].state_char).lower()
    sess = s._sessions._session
    first, level = (
        _light_hex(ProfileNumber=9, Mode=4, BrightnessLSeven=1),
        _light_hex(ProfileNumber=9, Mode=4, BrightnessLSeven=8),
    )

    async def actuate(func, frame, *, follow=None, verify=True, preface=None):
        async def push():
            await asyncio.sleep(0.02)
            sess._notif[key] = bytes.fromhex(first)
            await asyncio.sleep(0.1)
            sess._notif[key] = bytes.fromhex(level)

        asyncio.ensure_future(push())

    sess.actuate = actuate

    async def _run():
        s._ble = asyncio.Lock()
        return await s.on_command("lighting", "kitchen", 8)

    assert asyncio.run(_run()) is True
    assert s._last["lighting"]["BrightnessLSeven"] == 8


def test_default_brightness_confirms_on_the_lamps_own_level():
    from calictl.postcheck import set_check

    def check(level):
        _, got, want = set_check("lighting", "kitchen", 11, {"brightness_zone_7": level}, {})
        return got == want

    assert check(5) and check(10)  # DEFAULT reports the lamp's own level
    assert not check(1) and not check(0)  # the transient first frame, or still dark
