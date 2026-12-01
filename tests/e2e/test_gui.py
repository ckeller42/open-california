"""Browser end-to-end tests of the OpenCalifornia web UI, driven against the mock unit.

OPT-IN: needs Playwright + Chromium. Skipped automatically when Playwright isn't installed
(so the stdlib pytest matrix stays green); the dedicated CI `e2e` job installs the browser
and runs these:

    pip install playwright && python -m playwright install chromium
    python -m pytest tests/e2e -q

The suite launches the REAL daemon + web UI over the in-process mock (`tools.run_against_mock
serve --web`), with the actuation delays shrunk via CALICTL_ARM_DELAY_S / CALICTL_SETTLE_S so a
command takes ~0.6 s — fast, but still long enough to observe the in-flight feedback (the
"Sending…" status + the result toast). It verifies the exact UX the mechanical first version
lacked: real data readouts, installed-gating, and action feedback — plus the state-gating the unit
imposes (camping lights/USB need master, quiet mode needs the box on, roof move-block) and the
roof press-and-hold → STOP traffic. Every test also doubles as a JS runtime-error gate: the `page`
fixture fails on any uncaught `pageerror`/console error, and one test opens every tile.
"""

import json
import os
import re
import socket
import subprocess
import sys
import time
import urllib.request

import pytest

from tools.mock_unit import FakePairingTransport

sync_api = pytest.importorskip("playwright.sync_api")
sync_playwright = sync_api.sync_playwright
expect = sync_api.expect

# Skip (don't ERROR) when Playwright is installed but its browser binary isn't — a dev who ran
# `pip install playwright` without `playwright install chromium` should get a clean skip, and the
# stdlib matrix stays green; the CI `gui-e2e` job installs the browser and runs these for real.
try:
    with sync_playwright() as _p:
        _p.chromium.launch().close()
except Exception as _e:  # noqa: BLE001 — any launch failure (missing executable, deps) -> skip the module
    pytest.skip("Playwright chromium browser not installed: %s" % _e, allow_module_level=True)

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# These tests share one module-scoped daemon + a real browser, so they must not be spread across
# xdist workers: keep the whole module on a single worker (`--dist loadfile`, set by tools/ci.sh
# test (also the pre-push hook) and CI; the mark documents the intent, tests/test_xdist_groups.py
# pins that the dist mode honours it). Without it each worker started its OWN daemon, the module fixture below
# deleted the shared cache files out from under a peer mid-run, and the latency assertion competed
# with N browsers — two GUI tests flaked under `-n auto` while passing serially.
pytestmark = pytest.mark.xdist_group("e2e")


# Cache files the e2e daemon writes, namespaced per xdist worker (`PYTEST_XDIST_WORKER` is unset when
# running serially). Belt-and-braces alongside the single worker: it also keeps two CONCURRENT
# pytest runs (e.g. the pre-push hook while a manual run is open) from clobbering each other.
def _cache(name):
    worker = os.environ.get("PYTEST_XDIST_WORKER", "")
    return "/tmp/calictl_e2e%s_%s" % ("-" + worker if worker else "", name)


def _free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def _start_daemon(port, extra_env, expect_installed=True):
    """Launch `tools.run_against_mock serve --web <port>` and block until `/api/state` is ready --
    the subprocess-launch + readiness-poll dance shared by `base_url` (one server for the whole
    module), `pairing_url` (a fresh one per test, so the guided-pairing wizard's server-side state
    machine can't leak between tests), and `unconfigured_pairing_page` (a daemon with NO bond).

    :param expect_installed: when True (the default), wait until `/api/state` reports the mock's
        installed functions -- only true once a session can actually poll the (mock) unit. An
        UNPAIRED daemon (no bond -> `device.UNPAIRED_ADDR`) never gets there: `CamperDevice._session`
        now refuses before any BLE traffic, so no function is ever populated. Pass False for that
        case and this returns as soon as `/api/state` answers with a JSON object containing
        `_meta` -- proof the web server itself is up.
    """
    env = dict(
        os.environ,
        CALICTL_ADDR="MO:CK:CA:MP:ER:00",
        PYTHONUNBUFFERED="1",
        CALICTL_ARM_DELAY_S="0.3",
        CALICTL_SETTLE_S="0.3",
        CALICTL_HEARTBEAT_PERIOD_S="0.1",
        CALICTL_FAST_CONFIRM_S="0.2",  # lighting fast-path Mode-4 confirm window (real default 1.2 s)
        CALICTL_SESSION_WAIT_S="0.3",  # don't idle waiting for a session in the mock e2e
        CALICTL_HEARTBEAT_WARMUP_S="0",
        CALICTL_ENABLE_WRITES="1",  # e2e exercises control writes -> not read-only
        CALICTL_PERSISTENT_SESSION="1",
        CALICTL_WATER_SETTLE_S="0",  # the mock doesn't ramp: show its water on the first poll
    )  # default, explicit for the session-pill test's intent
    env.update(extra_env)
    proc = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "tools.run_against_mock",
            "serve",
            "--web",
            str(port),
            "--interval",
            "1",
            "--no-influx",
        ],
        cwd=ROOT,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    url = "http://127.0.0.1:%d" % port
    deadline = time.time() + 30
    while time.time() < deadline:
        if proc.poll() is not None:
            raise RuntimeError("server exited early:\n" + proc.stdout.read().decode())
        try:
            with urllib.request.urlopen(url + "/api/state", timeout=1) as r:
                body = json.load(r)
                if not expect_installed:
                    if isinstance(body, dict) and "_meta" in body:
                        return proc, url
                elif len([k for k, v in body.items() if isinstance(v, dict) and v.get("installed")]) >= 5:
                    return proc, url
        except Exception:
            pass
        time.sleep(0.5)
    raise RuntimeError("server did not become ready in time")


@pytest.fixture(scope="module")
def base_url():
    port = _free_port()
    for stale in (_cache("state.json"), _cache("pairing.json")):
        try:  # a previous run's samples must not make this one pass
            os.unlink(stale)
        except OSError:
            pass
    # BOTH caches must be redirected: the daemon appends an energy sample per poll, so without
    # this the suite writes mock data into the developer's real ~/.cache. Same for the pairing
    # cache -- it's only read as a `pairing_snapshot()` fallback before any wizard run, but a
    # real cached address there would falsely suppress the "prominent setup card" case.
    proc, url = _start_daemon(
        port,
        {
            "CALICTL_STATE_CACHE": _cache("state.json"),
            "CALICTL_PAIRING_CACHE": _cache("pairing.json"),
        },
    )
    try:
        yield url
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except Exception:
            proc.kill()


@pytest.fixture
def page(base_url, error_gated_page):
    """A page whose uncaught JS errors FAIL the test that produced them.

    The web UI is un-built, client-side JS: a ReferenceError in a renderer only shows up when that
    screen is actually rendered in a browser. One shipped to buspi (#174: `roofControls()` used an
    undeclared name; the Roof screen went blank) because no test rendered that screen and nothing
    else could see it. Now EVERY e2e test doubles as a runtime-error detector: `pageerror`
    (uncaught exceptions) and console `error`s are collected and asserted empty at teardown.
    """
    with error_gated_page(base_url) as pg:
        yield pg


@pytest.fixture
def pairing_url(tmp_path):
    """A dedicated daemon per pairing test (own port + caches): the guided-pairing wizard is a
    server-side state machine (`calictl.pairing`), so sharing the module-scoped `base_url` server
    across pairing tests would let one test's end state (e.g. bonded) leak into the next."""
    port = _free_port()
    proc, url = _start_daemon(
        port,
        {
            "CALICTL_STATE_CACHE": str(tmp_path / "state.json"),
            "CALICTL_PAIRING_CACHE": str(tmp_path / "pairing.json"),
        },
    )
    try:
        yield url
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except Exception:
            proc.kill()


@pytest.fixture
def pairing_page(pairing_url):
    with sync_playwright() as p:
        browser = p.chromium.launch()
        pg = browser.new_page()
        pg.goto(pairing_url)
        yield pg
        browser.close()


@pytest.fixture
def unconfigured_pairing_page(tmp_path):
    """A daemon with NO configured bond: `CALICTL_ADDR` blanked and no pairing cache, so the
    idle `pairing_snapshot()` reports `address: null`. This is the true first-run/unbonded
    scenario — the one where the menu's Unpair entry must stay hidden until a wizard bond lands
    (unlike the default e2e daemon, which always carries a mock `CALICTL_ADDR`)."""
    port = _free_port()
    proc, url = _start_daemon(
        port,
        {
            "CALICTL_ADDR": "",
            "CALICTL_STATE_CACHE": str(tmp_path / "state.json"),
            "CALICTL_PAIRING_CACHE": str(tmp_path / "pairing.json"),
        },
        expect_installed=False,
    )
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            pg = browser.new_page()
            pg.goto(url)
            yield pg
            browser.close()
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except Exception:
            proc.kill()


def test_dashboard_shows_installed_tiles_and_hides_uninstalled(page):
    # installed features render as tiles (the mock seeds every function the real van has fitted).
    for name in ("Cooler", "Camping mode", "Water", "Energy"):
        expect(page.get_by_text(name, exact=True).first).to_be_visible()
    # the mock now seeds a fitted pop-top (like the real van), so Roof is a tile too
    expect(page.get_by_text("Roof", exact=True).first).to_be_visible()


def test_pairing_chrome_hidden_when_paired_and_online(page):
    """UX counterpart to `test_pairing_hidden_until_opened_from_menu`: a PAIRED + ONLINE daemon
    (the `page`/`base_url` fixture's `CALICTL_ADDR=MO:CK:CA:MP:ER:00`) must show NO pairing chrome
    in the main flow -- neither the guided-pairing card (opens only from the ⋮ menu, or the
    unpaired banner, never automatically) nor that banner itself (`_meta.paired` is True here).
    Asserts on what the user sees, not the JS predicate's internals (`_meta.online`/`_meta.paired`)."""
    # let the dashboard finish rendering its tiles before checking for absent chrome
    expect(page.get_by_text("Cooler", exact=True).first).to_be_visible()
    expect(page.get_by_text("Pair the camper unit")).to_have_count(0)
    expect(page.get_by_role("button", name="Pair now")).to_have_count(0)
    expect(page.locator("#unpaired-banner")).to_have_count(0)
    page.get_by_role("button", name="Menu").click()
    # no pairing in the ⋮ menu (owner 2026-10-15): the banner and Device status hold it
    expect(page.get_by_role("menuitem")).to_have_text(["Device status", "Help", "Deutsch"])


def _open_pairing(page):
    """Open the wizard on a paired daemon with the ``#pair`` deep link (app.js
    openFromHash), followed on the open page -- no reload, no menu (owner 2026-10-15)."""
    page.evaluate("location.hash = '#pair'")


def test_pair_link_shows_the_wizard_at_the_top_on_a_phone(base_url, error_gated_page):
    """Paired + online van, iPhone size, scrolled down: the #pair link renders the wizard above the
    summary and the tiles and scrolls it into view (UX review H2). Opening sends no POST."""
    with error_gated_page(base_url, viewport={"width": 390, "height": 844}) as pg:
        expect(pg.locator(".tilegrid .tile").first).to_be_visible()
        pg.evaluate("window.scrollTo(0, document.body.scrollHeight)")
        _open_pairing(pg)
        card = pg.locator("#pairing-card")
        expect(card.get_by_role("button", name="Pair now")).to_be_in_viewport()
        expect(card.get_by_text("Pair the camper unit")).to_be_in_viewport()
        assert card.evaluate(
            "c => c.getBoundingClientRect().bottom"
            " <= document.querySelector('.tilegrid').getBoundingClientRect().top"
        ), "the wizard card renders below the tiles"


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_tile_icons_are_decorative_svgs_beside_the_label(base_url, error_gated_page, scheme):
    """Every dashboard tile draws one inline SVG icon (Lucide, ``calictl/webui/ICONS.md``) at phone
    width in both colour schemes: hidden from assistive tech, so the tile's accessible name is its
    text label, and drawn in the tile's text colour (``currentColor``), so it follows dark mode."""
    with error_gated_page(base_url, viewport={"width": 390, "height": 844}, color_scheme=scheme) as pg:
        tiles = pg.locator(".tilegrid .tile")
        expect(tiles.first).to_be_visible()
        assert tiles.count() >= 5
        for i in range(tiles.count()):
            tile = tiles.nth(i)
            title = tile.locator(".tt").inner_text()
            svg = tile.locator(".ti svg")
            expect(svg).to_have_count(1)
            expect(svg).to_have_attribute("aria-hidden", "true")
            box = svg.bounding_box()
            assert box and box["width"] >= 24 and box["height"] >= 24, (title, box)
            assert svg.evaluate("s => getComputedStyle(s).stroke") == tile.evaluate(
                "t => getComputedStyle(t).color"
            ), title
            expect(tile).to_have_accessible_name(re.compile("^" + re.escape(title)))


def test_water_screen_shows_level_percent(page):
    page.get_by_text("Water", exact=True).first.click()
    expect(page.get_by_text("Fresh water")).to_be_visible()
    assert "%" in page.locator("#app").inner_text()  # a real level readout, not a spec dump


def test_cooler_toggle_gives_feedback_then_applies(page):
    page.get_by_text("Cooler", exact=True).first.click()
    sw = page.locator(".switch").first
    expect(sw).to_have_attribute("aria-checked", "false")  # off at start
    sw.click()
    expect(page.locator("#status")).to_have_text("Sending…")  # immediate in-flight feedback
    expect(page.get_by_text("Applied")).to_be_visible(timeout=15000)  # completion toast
    expect(page.locator('.switch[aria-checked="true"]').first).to_be_visible()  # flipped on


def test_camping_lights_and_usb_greyed_until_master_on(page):
    # The app only lets you toggle interior/outside lights + rear USB while camping master is ON
    # (a UI gate, semantics.campingmode / tf/a.java). With master OFF, both dependent toggles must
    # render disabled + their whole row greyed (.ctl-off), while the master toggle stays enabled.
    page.get_by_text("Camping mode", exact=True).first.click()
    master = page.get_by_role("switch", name="Camping mode")
    # order-independent: the module-scoped mock is shared, so a prior test may have left master ON.
    # Drive it OFF first so this test asserts the master-off gate regardless of run order.
    if master.get_attribute("aria-checked") == "true":
        master.click()
        expect(page.get_by_text("Applied")).to_be_visible(timeout=15000)
        expect(master).to_have_attribute("aria-checked", "false")
    expect(page.get_by_role("switch", name="Lights off when front doors open")).to_be_disabled()
    expect(page.get_by_role("switch", name="Rear USB ports")).to_be_disabled()
    expect(page.locator(".row.ctl-off")).to_have_count(2)  # exactly lights + usb greyed
    expect(master).to_be_enabled()  # master itself is usable


def test_front_door_lights_switch_follows_the_unit_screen(page, base_url):
    """The camping row uses the unit's own wording, "Lights off when front doors open", and its
    direction: on = both light bits 1. The command stays ``lights on|off`` (on = the front lights come
    on when a door opens, both bits 0), so the switch shows the opposite of ``lights_on``. Asserted on
    the unit path (``/api/state`` from the mock's frames), not on the optimistic overlay.

    .. test:: The camping front-door lights switch follows the unit's screen
       :id: T_CAMPING_DOOR_LIGHTS_ROW
       :links: R_CAMPING_DOOR_LIGHTS_ROW, AD_CAMPING_DOOR_LIGHTS_UNIT_WORDING
    """
    page.get_by_text("Camping mode", exact=True).first.click()
    master = page.get_by_role("switch", name="Camping mode")
    if master.get_attribute("aria-checked") != "true":
        master.click()
        _poll(page, base_url, lambda st: st["campingmode"]["master_on"] is True, "camping master on")
    sw = page.get_by_role("switch", name="Lights off when front doors open")
    expect(sw).to_be_enabled(timeout=15000)
    if page.request.get(base_url + "/api/state").json()["campingmode"]["lights_on"] is not True:
        assert page.request.post(
            base_url + "/api/command", data={"function": "campingmode", "what": "lights", "value": "on"}
        ).ok
        _poll(page, base_url, lambda st: st["campingmode"]["lights_on"] is True, "front lights on (bits 0)")
    expect(sw).to_have_attribute("aria-checked", "false")  # bits 0/0: lights come on -> "lights off" is off
    bodies = []
    page.on("request", lambda rq: bodies.append(rq.post_data) if rq.url.endswith("/api/command") else None)
    sw.click()
    _poll(page, base_url, lambda st: st["campingmode"]["lights_on"] is False, "unit-reported bits 1/1")
    expect(sw).to_have_attribute("aria-checked", "true")
    sent = [{k: json.loads(b)[k] for k in ("function", "what", "value")} for b in bodies]
    assert sent == [{"function": "campingmode", "what": "lights", "value": "off"}]


def test_cooler_quiet_and_timer_controls_follow_power(page):
    # The app's own gates: quiet mode is only settable while the refrigerator box is ON; the
    # cooling timer only while it is OFF. Both rows grey (.ctl-off); the reason is a visible line
    # under the row and the control's accessible description, never only a title (no tooltip on a tap).
    page.get_by_text("Cooler", exact=True).first.click()
    power = page.get_by_role("switch", name="Refrigerator box")
    quiet = page.locator("select").first  # the Quiet mode <select>
    start_timer = page.get_by_role("button", name="Start timer")
    was_on = power.get_attribute("aria-checked") == "true"

    def set_power(on):
        if (power.get_attribute("aria-checked") == "true") != on:
            power.click()
            expect(page.get_by_text("Applied")).to_be_visible(timeout=15000)
            expect(power).to_have_attribute("aria-checked", "true" if on else "false")

    set_power(False)
    expect(quiet).to_be_disabled()
    expect(start_timer).to_be_enabled()
    set_power(True)
    expect(quiet).to_be_enabled()
    expect(start_timer).to_be_disabled()
    # the server refuses only timer_set and timer_start while the box is on: cancelling stays possible
    expect(page.get_by_role("button", name="Cancel timer")).to_be_enabled()
    off_first = "Switch the refrigerator box off first"
    expect(page.locator(".ctl-why", has_text=off_first)).to_have_count(2)  # "Cooling starts at" + "Timer"
    expect(page.locator(".ctl-why", has_text=off_first).first).to_be_visible()
    expect(start_timer).to_have_accessible_description(off_first)
    expect(power).to_be_enabled()  # the power switch itself is never gated
    set_power(was_on)  # leave the shared mock as we found it


def test_a_faulting_tile_names_its_fault(page, base_url):
    """A tile's fault is in its accessible name, not only in a title (a title never shows on a tap
    and VoiceOver does not speak it). The unit's report is patched in: the mock has no water fault."""

    def patch(route):
        r = route.fetch()
        body = r.json()
        body.setdefault("water", {})["fresh_alert"] = "pump_protection"
        route.fulfill(response=r, json=body)

    page.route("**/api/state", patch)
    page.goto(base_url)
    tile = page.locator(".tile", has_text="Water").first
    expect(tile.locator(".tbadge")).to_have_count(1)
    expect(tile).to_have_accessible_name(
        re.compile(r"^Water\. .*⚠ Pump protection is active\. Please fill up fresh water\.$")
    )


def test_time_control_keeps_the_sent_value_while_in_flight(page, base_url):
    """A time control reads through the optimistic overlay: while the command is in flight, a poll's
    re-render keeps the time the owner set (it used to snap back to the old value until the next poll
    after the command). Then the unit's own report carries it."""
    page.on("dialog", lambda d: d.accept())
    if _state(base_url, page)["airheater"].get("timer_armed"):  # shared mock: leave the timer unarmed
        assert page.request.post(
            base_url + "/api/command", data={"function": "airheater", "what": "timer_cancel", "value": None}
        ).ok
        _poll(page, base_url, lambda st: not st["airheater"]["timer_armed"], "heater timer unarmed")
    st = _state(base_url, page)["airheater"]
    new = "07:30" if (st.get("timer_hour"), st.get("timer_min")) != (7, 30) else "08:45"
    old = (st.get("timer_hour") or 0, st.get("timer_min") or 0)
    held = []
    page.route("**/api/command", lambda route: held.append(route))  # hold the command in flight
    try:
        page.get_by_text("Air heater", exact=True).first.click()
        start_at = page.locator('input[type="time"]')
        expect(start_at).to_be_enabled(timeout=15000)
        start_at.fill(new)
        expect(page.locator("#status")).to_have_text("Sending…")
        with page.expect_response("**/api/state"):  # one poll (and its re-render) while the command is held
            pass
        page.wait_for_timeout(100)
        assert start_at.input_value() == new  # not the stale unit value
        assert len(held) == 1
        held[0].continue_()
        held.clear()
        page.unroute("**/api/command")
        hh, mm = (int(x) for x in new.split(":"))
        _poll(
            page,
            base_url,
            lambda st: (st["airheater"]["timer_hour"], st["airheater"]["timer_min"]) == (hh, mm),
            "unit-reported heater start time " + new,
        )
        expect(start_at).to_have_value(new)
    finally:  # leave the shared mock as we found it, also after a failed assertion
        for r in held:
            r.continue_()
        page.unroute("**/api/command")
        expect(page.locator("#status")).not_to_have_text("Sending…", timeout=15000)  # released command done
        assert page.request.post(
            base_url + "/api/command",
            data={"function": "airheater", "what": "timer", "value": "%02d:%02d" % old, "confirm": True},
        ).ok
        _poll(
            page,
            base_url,
            lambda st: (st["airheater"]["timer_hour"], st["airheater"]["timer_min"]) == old,
            "restored",
        )


def test_heater_continuous_switch_off_only(page):
    # Continuous heating ("Dauerbetrieb") can only be STARTED from inside the vehicle — the only
    # remote write is OFF. With it off (mock: PermanentOperation=0) the switch must render greyed
    # with the reason, while Immediate heating stays usable.
    page.get_by_text("Air heater", exact=True).first.click()
    cont = page.get_by_role("switch", name="Continuous heating")
    expect(cont).to_be_visible()
    expect(cont).to_have_attribute("aria-checked", "false")
    expect(cont).to_be_disabled()
    expect(page.get_by_role("switch", name="Immediate heating")).to_be_enabled()
    assert page.locator(".row.ctl-off", has=cont).count() == 1


def test_heater_timer_buttons_arm_and_stop(page):
    # The heater page's departure timer is armed by OperationModeAirHeater=3 (the app's "Start
    # timer", 3f3b017f1f3f) and cleared by Mode=0 ("Stop") — app-observed 2026-09-16. Both buttons
    # render; arming goes through the fuel-burner confirm and lands as "Applied" against the mock.
    page.get_by_text("Air heater", exact=True).first.click()
    page.on("dialog", lambda d: d.accept())
    start, stop = (
        page.get_by_role("button", name="Start timer"),
        page.get_by_role("button", name="Stop timer"),
    )
    expect(start).to_be_visible()
    expect(stop).to_be_visible()
    start.click()
    expect(page.get_by_text("Applied")).to_be_visible(timeout=15000)
    # readout "Timer" shows the armed start time (mock seed 00:00) only while Mode is 3 …
    expect(page.get_by_text("00:00", exact=True)).to_be_visible(timeout=15000)
    # app 5.4.0: "Start heating at" is greyed while the timer is armed
    start_at = page.locator('input[type="time"]')
    expect(start_at).to_be_disabled()
    stop.click()
    expect(page.get_by_text("Applied")).to_be_visible(timeout=15000)
    # … and falls back to "off" once the readback shows Mode 0 again.
    expect(page.get_by_text("00:00", exact=True)).to_have_count(0, timeout=15000)
    expect(start_at).to_be_enabled()
    # the run-time slider moves in the app's 10-min steps
    expect(page.locator('input[type="range"][max="120"]')).to_have_attribute("step", "10")


def test_camping_master_toggle_applies(page):
    page.get_by_text("Camping mode", exact=True).first.click()
    sw = page.locator(".switch").first  # first control = master
    sw.click()
    expect(page.get_by_text("Applied")).to_be_visible(timeout=15000)
    expect(page.locator('.switch[aria-checked="true"]').first).to_be_visible()


def test_roof_screen_renders_move_buttons(page):
    # Regression guard for #174: roofControls() referenced an undeclared `btns` and threw a
    # ReferenceError on every Roof render — shipped to buspi because the mock had no pop-top, so
    # CI never executed the function. With a fitted roof seeded (Position closed, no InfoPopUp
    # alert) the screen must render all three controls. #513: the shared mock is parked with the
    # ignition OFF, so Open/Close are greyed with the app's ignition text; Stop always works.
    page.get_by_text("Roof", exact=True).first.click()
    for name in ("open", "close", "stop"):
        expect(page.get_by_role("button", name=name)).to_be_visible()
    expect(page.get_by_role("button", name="stop")).to_be_enabled()
    page.get_by_role("checkbox").check()  # even armed, no ignition = no move
    for name in ("open", "close"):
        expect(page.get_by_role("button", name=name)).to_be_disabled()
    expect(page.get_by_text("Please switch on the ignition to operate the pop-up roof.")).to_be_visible()
    expect(page.get_by_text("Alert")).to_be_visible()  # readouts rendered too


def test_every_tile_renders_without_js_errors(page):
    # The structural guard for the class of bug that shipped in #174: open EVERY dashboard tile so
    # every feature renderer actually executes in a browser. Any uncaught exception fails the test
    # via the `page` fixture's pageerror collector — no screen can silently blank out again.
    for name in ("Cooler", "Camping mode", "Lighting", "Air heater", "Water", "Energy", "Roof", "Vehicle"):
        page.get_by_text(name, exact=True).first.click()
        expect(page.locator("#title")).to_have_text(name)
        assert page.locator("#app").inner_text().strip(), "%s screen rendered empty" % name
        # JS click on the header's #back: deterministic (no pointer actionability / overlay
        # races) — this test is about renderers throwing, not about hitting the back arrow.
        page.evaluate("document.getElementById('back').click()")
    expect(page.get_by_text("Cooler", exact=True).first).to_be_visible()  # back on the dashboard


HELP_VIEWS = (
    "home",
    "devicestatus",
    "cooler",
    "campingmode",
    "lighting",
    "airheater",
    "water",
    "energy",
    "roof",
    "vehicle",
)


def _help_sheets(pg, help_label, close_label):
    """Open ⋮ → Help on every screen; returns {view: sheet text}. Each sheet must link to the docs."""
    texts = {}
    for v in HELP_VIEWS:
        pg.evaluate("v => goto(v)", v)
        pg.click("#menu")
        pg.locator(".menupop").get_by_role("menuitem", name=help_label, exact=True).click()
        sheet = pg.locator("dialog.help")
        expect(sheet).to_be_visible()
        href = sheet.locator("a").get_attribute("href")
        assert href.startswith("https://ckeller42.github.io/open-california/"), href
        texts[v] = sheet.locator("p").all_inner_texts()
        assert texts[v], "%s help sheet is empty" % v
        sheet.get_by_role("button", name=close_label).click()
        expect(sheet).to_have_count(0)
    return texts


def test_every_screen_has_a_help_sheet_en_and_de(base_url, error_gated_page):
    """#314: every screen's ⋮ → Help opens its sheet without a JS error, in English and German, and
    the German sheet is really translated (a missing strings.de.js key falls back to English)."""
    with error_gated_page(base_url, locale="en-US") as pg:
        en = _help_sheets(pg, "Help", "Close")
    with error_gated_page(base_url, locale="de-DE") as pg:
        de = _help_sheets(pg, "Hilfe", "Schließen")
    for v in HELP_VIEWS:
        assert len(de[v]) == len(en[v]), v
        assert de[v] != en[v], "%s help has no German translation" % v


@pytest.fixture
def ignition_page(tmp_path, error_gated_page):
    """A page on a dedicated daemon whose mock unit has the ignition ON (the roof moves only then;
    the shared daemon stays parked, which the camping tests need)."""
    port = _free_port()
    proc, url = _start_daemon(
        port,
        {
            "CALICTL_STATE_CACHE": str(tmp_path / "state.json"),
            "CALICTL_PAIRING_CACHE": str(tmp_path / "pairing.json"),
            "CALICTL_MOCK_SEED": json.dumps({"vehicle": {"TerminalOneFive": 1}}),
        },
    )
    try:
        with error_gated_page(url) as pg:
            yield pg
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except Exception:
            proc.kill()


def _roof_cmds(page):
    """Record the roof /api/command bodies the page sends, in order."""
    sent = []

    def on_request(req):
        if "/api/command" in req.url and req.method == "POST" and '"roof"' in (req.post_data or ""):
            sent.append(json.loads(req.post_data)["what"])

    page.on("request", on_request)
    return sent


def _roof_stop_cleanup(page):
    # Never leave the mock daemon mid-move: a failed assertion would otherwise hold the serve lock.
    page.mouse.up()
    origin = page.url.split("/", 3)[0] + "//" + page.url.split("/", 3)[2]
    page.request.post(
        origin + "/api/command", data={"function": "roof", "what": "stop", "value": None, "confirm": True}
    )


def test_roof_hold_moves_until_release_then_stops(ignition_page):
    """#513: a press-and-hold is a SUSTAINED move. The safety acknowledgement is the arming box,
    given once before the gesture — a confirm() inside pointerdown made the user lift the finger,
    and that pointercancel sent STOP at once. Holding (no pointerup) must send one "open" and no
    "stop", and the daemon must keep streaming that move (its POST stays open) until the release."""
    page = ignition_page
    dialogs = []
    page.on("dialog", lambda d: (dialogs.append(d.message), d.dismiss()))
    page.get_by_text("Roof", exact=True).first.click()
    open_btn = page.get_by_role("button", name="open")
    expect(open_btn).to_be_disabled()  # not armed yet
    page.get_by_role("checkbox").check()
    expect(open_btn).to_be_enabled()
    sent = _roof_cmds(page)
    answered = []
    page.on(
        "response",
        lambda r: "/api/command" in r.url and answered.append(json.loads(r.request.post_data)["what"]),
    )
    open_btn.hover()
    try:
        with page.expect_request(
            lambda r: "/api/command" in r.url and '"open"' in (r.post_data or ""), timeout=10000
        ):
            page.mouse.down()
        time.sleep(3)  # hold
        assert sent == ["open"], sent  # sustained: no STOP while held
        assert not dialogs, dialogs  # no blocking dialog inside the gesture
        assert answered == [], answered  # the daemon still streams the move
        with page.expect_response(
            lambda r: "/api/command" in r.url and '"open"' in (r.request.post_data or ""), timeout=10000
        ):
            page.mouse.up()  # the release sends STOP, which ends the streamed move
        assert sent[:2] == ["open", "stop"], sent
    finally:
        _roof_stop_cleanup(page)


def test_roof_stop_button_interrupts_a_held_move(ignition_page):
    """#513: the visible Stop goes out of band. Routed through the single-flight command queue it
    would wait behind the in-flight "open" (which streams the whole move) and never go out."""
    page = ignition_page
    page.get_by_text("Roof", exact=True).first.click()
    page.get_by_role("checkbox").check()
    open_btn = page.get_by_role("button", name="open")
    expect(open_btn).to_be_enabled()
    open_btn.hover()
    try:
        with page.expect_request(
            lambda r: "/api/command" in r.url and '"open"' in (r.post_data or ""), timeout=5000
        ):
            page.mouse.down()
        # a second pointer on Stop (multi-touch): a JS click, the mouse is still holding Open
        with page.expect_request(
            lambda r: "/api/command" in r.url and '"stop"' in (r.post_data or ""), timeout=1500
        ):
            page.evaluate(
                "[...document.querySelectorAll('#app button')].find(b => b.textContent === 'Stop').click()"
            )
    finally:
        _roof_stop_cleanup(page)


def test_roof_keyboard_hold(ignition_page):
    """#513 (WCAG 2.1.1): a focused Open moves while Space is held and stops on its release."""
    page = ignition_page
    page.get_by_text("Roof", exact=True).first.click()
    page.get_by_role("checkbox").check()
    open_btn = page.get_by_role("button", name="open")
    expect(open_btn).to_be_enabled()
    open_btn.focus()
    try:
        with page.expect_request(
            lambda r: "/api/command" in r.url and '"open"' in (r.post_data or ""), timeout=5000
        ):
            page.keyboard.down(" ")
        with page.expect_request(
            lambda r: "/api/command" in r.url and '"stop"' in (r.post_data or ""), timeout=5000
        ):
            page.keyboard.up(" ")
    finally:
        page.keyboard.up(" ")
        _roof_stop_cleanup(page)


def _roof_press_behind_a_held_command(page):
    """Arm the roof page, then park one non-roof command in flight (its POST held by the test), so a
    roof press goes into the client's single-flight queue behind it. Returns (held routes, roof sends)."""
    page.get_by_text("Roof", exact=True).first.click()
    page.get_by_role("checkbox").check()
    expect(page.get_by_role("button", name="open")).to_be_enabled()
    held = []

    def hold_others(route):
        body = route.request.post_data or ""
        if route.request.method == "POST" and '"roof"' not in body:
            held.append(route)
        else:
            route.continue_()

    page.route("**/api/command", hold_others)
    sent = _roof_cmds(page)
    page.evaluate("command('cooler', 'power', 'on')")
    _wait_for(page, lambda: held, "the held cooler POST")
    page.get_by_role("button", name="open").hover()
    return held, sent


def _wait_for(page, cond, what, s=5.0):
    """Poll ``cond`` while Playwright dispatches its events (a time.sleep would block them)."""
    end = time.time() + s
    while time.time() < end:
        if cond():
            return
        page.wait_for_timeout(50)
    raise AssertionError("timed out: " + what)


def test_roof_press_released_while_queued_never_leaves(ignition_page):
    """#592 SAFETY: a press that waits in the command queue behind another command and is released
    there must never be sent. Its STOP goes out of band at once; a press sent after it would drive
    the roof with no finger on the button.

    .. test:: A roof press released while it still waits in the web UI's queue is never sent
       :id: T_ROOF_QUEUED_PRESS_DROPPED
       :links: R_ROOF_ACTUATE
    """
    page = ignition_page
    try:
        held, sent = _roof_press_behind_a_held_command(page)
        page.mouse.down()
        page.mouse.up()  # released while the press still waits behind the cooler POST
        _wait_for(page, lambda: "stop" in sent, "the release STOP")
        held[0].fulfill(status=200, content_type="application/json", body='{"ok": true, "applied": true}')
        page.wait_for_timeout(1500)  # the queue drains
        assert sent == ["stop"], sent
        assert page.evaluate("queue.length === 0 && inflight === null")
    finally:
        _roof_stop_cleanup(page)


def test_roof_press_still_held_when_its_turn_comes_is_sent(ignition_page):
    """#592: a queued press that is still held when the command before it ends goes out as usual.

    .. test:: A roof press still held when its turn in the queue comes is sent
       :id: T_ROOF_QUEUED_PRESS_HELD
       :links: R_ROOF_ACTUATE
    """
    page = ignition_page
    try:
        held, sent = _roof_press_behind_a_held_command(page)
        page.mouse.down()
        held[0].fulfill(status=200, content_type="application/json", body='{"ok": true, "applied": true}')
        _wait_for(page, lambda: "open" in sent, "the held press")
        page.mouse.up()
        _wait_for(page, lambda: "stop" in sent, "the release STOP")
        assert sent[:2] == ["open", "stop"], sent
    finally:
        _roof_stop_cleanup(page)


def test_roof_hidden_tab_ends_the_hold(ignition_page):
    """#605: hiding the tab mid-hold ends the hold in the page too: STOP goes out and the screen
    renders again (a held roof suppresses every render).

    .. test:: Hiding the tab during a roof hold sends STOP and clears the hold
       :id: T_ROOF_HIDDEN_TAB_RELEASES
       :links: R_ROOF_ACTUATE
    """
    page = ignition_page
    page.get_by_text("Roof", exact=True).first.click()
    page.get_by_role("checkbox").check()
    open_btn = page.get_by_role("button", name="open")
    expect(open_btn).to_be_enabled()
    open_btn.hover()
    sent = _roof_cmds(page)
    try:
        page.mouse.down()
        _wait_for(page, lambda: "open" in sent, "the press")
        page.evaluate(
            """() => {
              Object.defineProperty(document, 'visibilityState', {configurable: true, get: () => 'hidden'});
              Object.defineProperty(document, 'hidden', {configurable: true, get: () => true});
              document.dispatchEvent(new Event('visibilitychange'));
            }"""
        )
        _wait_for(page, lambda: "stop" in sent, "the STOP of the hidden tab")
        assert page.evaluate("roofHold") is None
    finally:
        _roof_stop_cleanup(page)


def test_roof_page_opens_and_leaves_the_roof_view(page):
    # The app's roof screen streams its SafetyCounter while open (CAPTURE 2026-10-10); the web UI
    # tells the daemon the same: opening the Roof page posts {"action":"view"}, leaving it "leave".
    def is_roof(req, action):
        return "/api/roof" in req.url and req.method == "POST" and ('"%s"' % action) in (req.post_data or "")

    with page.expect_request(lambda r: is_roof(r, "view"), timeout=10000):
        page.get_by_text("Roof", exact=True).first.click()
    with page.expect_request(lambda r: is_roof(r, "leave"), timeout=10000):
        page.evaluate("document.getElementById('back').click()")


def test_lighting_screen_lamps_are_directly_controllable(page):
    # like the app: lamps are always controllable (no "activate a profile first" gate). Dragging
    # a lamp from the lights-off state applies directly — the SET_BRIGHTNESS self-carries profile 9.
    page.get_by_text("Lighting", exact=True).first.click()
    expect(page.get_by_text("Reading lights", exact=True)).to_be_visible()
    expect(page.get_by_text("Left", exact=True)).to_be_visible()  # a reading lamp
    # no manual Activate step, and controls are live from the start
    assert page.get_by_role("button", name="Activate").count() == 0
    slider = page.locator("input[type=range]:not([aria-label='Wake-up brightness'])").first
    expect(slider).to_be_enabled()
    assert page.locator(".switch").first.is_enabled()  # all-lights master too
    slider.fill("8")  # drag a lamp
    slider.dispatch_event("change")
    # applied-ness comes from the unit's 1502 notification carrying the real level, never from the
    # echo readback; the mock notifies at once, like the real unit (CAPTURE 2026-10-10, ~230 ms)
    expect(page.get_by_text("✓ Applied").first).to_be_visible(timeout=15000)


def test_dashboard_summary_card(page):
    # the "California Status" overview: fresh/waste water + second battery, above the tiles.
    card = page.locator(".card.summary")
    expect(card).to_be_visible()
    for label in ("Fresh water", "Waste water", "Second battery"):
        expect(card.get_by_text(label, exact=True)).to_be_visible()
    # a real "<liters> / <capacity> l" readout, not a spec/ghost row

    assert re.search(r"\d+ / \d+ l", card.inner_text())


def test_no_sensors_card_on_buspi(page):
    # the Sensors card shows the ESP's ext readings only (#371); buspi's /api/state has no ext
    expect(page.locator(".card.summary")).to_be_visible()
    expect(page.locator(".card.sensors")).to_have_count(0)


def test_no_red_flag_text(page, base_url):
    # Auto-catches the UX-bug classes we hit by hand: raw compose-key ids, undefined/null/NaN,
    # nonsense dates, [object Object]. Scans every installed screen + the dashboard.
    RED = (
        "_text",
        "_toggle",
        "_widget",
        "_section",
        "_drawer",
        "undefined",
        "null",
        "NaN",
        "1900-",
        "[object Object]",
    )
    for name in ("Cooler", "Camping mode", "Lighting", "Air heater", "Water", "Energy", "Vehicle"):
        page.goto(base_url)
        page.locator(".tile", has_text=name).first.click()
        page.wait_for_timeout(500)
        text = page.locator("#app").inner_text()
        for flag in RED:
            assert flag not in text, "%r rendered on the %s screen" % (flag, name)
    page.goto(base_url)  # dashboard
    dtext = page.locator("#app").inner_text()
    for flag in RED:
        assert flag not in dtext, "%r rendered on the dashboard" % flag


def test_session_pill_shows_live(page, base_url):
    """With the persistent session up, the header shows a 'Live' session pill."""
    page.goto(base_url)
    page.wait_for_selector(".session-pill", timeout=20000)
    txt = page.locator(".session-pill").inner_text()
    assert "Live" in txt


def test_session_pill_shows_busy_then_a_persistent_error(page, base_url):
    """#511: a tap on the session pill says what runs ("Disconnecting…", disabled — a state poll does
    not re-enable it), and a failed POST leaves an error toast that outlives the 4 s confirmations
    and goes only when dismissed (here: the keyboard, on its ✕ button).

    .. test:: A write in flight disables its control; its failure stays until dismissed
       :id: T_UI_VISIBLE_FAILURES
       :links: R_UI_VISIBLE_FAILURES
    """
    held = []
    page.route("**/api/session", lambda r: held.append(r))  # hold the POST on the wire
    page.goto(base_url)
    pill = page.locator(".session-pill")
    expect(pill).to_contain_text("Live", timeout=20000)
    pill.click()
    expect(pill).to_have_text("Disconnecting…")
    expect(pill).to_be_disabled()
    page.wait_for_timeout(2500)  # a state poll re-renders the pill
    expect(pill).to_have_text("Disconnecting…")
    expect(pill).to_be_disabled()
    assert len(held) == 1
    # 200 + an error body: no "Failed to load resource" console line for the error gate
    held[0].fulfill(status=200, content_type="application/json", body='{"error": "session_failed"}')
    toast = page.locator("#toasts .toast.error")
    expect(toast).to_have_text("Couldn't change the Bluetooth connection")
    page.wait_for_timeout(4500)  # past the 4 s a confirmation toast lives
    expect(toast).to_be_visible()
    page.evaluate("toast(\"Couldn't change the Bluetooth connection\", 'error')")  # the same failure again
    expect(toast).to_have_count(1)  # replaces the earlier one: retries never pile up
    toast.get_by_role("button", name="Dismiss").focus()
    page.keyboard.press("Enter")
    expect(toast).to_have_count(0)


def test_command_latency_is_subsecond(page, base_url):
    """The persistent session's payoff: a control write applies in well under a second
    (the e2e daemon runs with real ARM_DELAY defaults; only a live session makes this pass)."""
    import time

    page.goto(base_url)
    page.get_by_text("Cooler", exact=True).first.click()
    sw = page.locator(".switch").first
    sw.wait_for(state="visible", timeout=20000)
    t0 = time.time()
    sw.click()
    page.get_by_text("Applied").wait_for(timeout=10000)
    assert time.time() - t0 < 3.0, "command took too long -- persistent fast path not engaged"


def test_open_control_survives_a_state_poll(page):
    """Regression: a live state poll must NOT re-render and destroy a control the user is
    interacting with. The 2s poll rebuilds #app (app.innerHTML=""), which used to slam an open
    <select> (Lead time / Save current as) shut mid-selection. refreshState() skips the
    repaint while a <select>/time/range control is focused. We mark the focused <select>, wait
    through 2+ poll cycles (the mock's telemetry changes each poll, so a repaint WOULD otherwise
    fire), and assert the SAME element is still there — a repaint would have replaced it, losing
    the marker (and, in a browser, closing the dropdown)."""
    page.get_by_text("Lighting", exact=True).first.click()
    _lighting_settings(page)
    sel = page.get_by_label("Save current as")
    expect(sel).to_be_visible()
    sel.evaluate("el => { el.dataset.probe = 'keep'; el.focus(); }")
    assert page.evaluate("document.activeElement && document.activeElement.tagName") == "SELECT"
    page.wait_for_timeout(5000)  # span 2+ poll cycles
    # if refreshState re-rendered, the marked <select> was replaced -> marker gone / focus lost
    assert sel.get_attribute("data-probe") == "keep", "the open <select> was destroyed by a state poll"
    assert page.evaluate("document.activeElement && document.activeElement.tagName") == "SELECT"


def _open_and_start_pairing(page):
    _open_pairing(page)
    page.get_by_role("checkbox", name="I'm on that screen").check()
    page.get_by_role("button", name="Pair now").click()


def _complete_bonding(page):
    """Drive the wizard through to `bonded` against `tools.mock_unit.FakePairingTransport`."""
    _open_and_start_pairing(page)
    passkey = page.locator("#pairing-passkey")
    expect(passkey).to_be_visible(timeout=10000)
    passkey.fill(str(FakePairingTransport.RIGHT_PASSKEY))
    page.get_by_role("button", name="Send").click()
    expect(
        page.locator("#pairing-card").get_by_text("✓ Paired — " + FakePairingTransport.FOUND_ADDR)
    ).to_be_visible(timeout=10000)


def test_pairing_wizard_reaches_bonded(pairing_page):
    """The full happy path: Setup card -> checkbox -> Start -> passkey -> bonded, showing the
    address; the env line to persist it sits behind "Advanced" (design spec step 2, UX review L4)."""
    page = pairing_page
    _complete_bonding(page)
    env = page.get_by_text("CALICTL_ADDR=" + FakePairingTransport.FOUND_ADDR)
    expect(env).to_be_hidden()
    page.locator("#pairing-card summary", has_text="Advanced").click()
    expect(env).to_be_visible()


def test_pairing_checklist_before_connect(pairing_page):
    page = pairing_page
    _open_pairing(page)
    expect(page.locator("#pairing-card")).to_be_visible()
    text = page.locator("#app").inner_text()
    assert "Gerät verbinden" in text  # the unit's own screen name
    assert "Passcode: ---" in text  # what the unit shows before we connect
    assert "California On Tour app" in text  # close the phone app while pairing
    assert "Home Assistant" in text  # other scanners on the Pi


def test_a_failed_pairing_request_stays_in_the_card_as_translated_text(tmp_path):
    """A POST /api/pairing that returns an error body (e.g. HTTP 500 {"error":"pairing_failed"}
    when the daemon bridge times out) shows translated text, never the raw enum, as a row in the
    pairing card that stays (#511: not a 4 s toast). While the POST runs "Pair now" is disabled:
    one request per tap."""
    port = _free_port()
    proc, url = _start_daemon(
        port,
        {
            "CALICTL_FAKE_PAIRING": "connect_failed",
            "CALICTL_PAIRING_CACHE": str(tmp_path / "pairing.json"),
            "CALICTL_STATE_CACHE": str(tmp_path / "state.json"),
        },
    )
    try:
        with sync_playwright() as p:
            page = p.chromium.launch().new_page()

            held = []

            def _hold_post(route):
                if route.request.method == "POST":
                    held.append(route)
                else:
                    route.continue_()

            page.route("**/api/pairing", _hold_post)
            page.goto(url)
            _open_and_start_pairing(page)
            expect(page.get_by_role("button", name="Pair now")).to_be_disabled()
            assert len(held) == 1
            held[0].fulfill(status=500, content_type="application/json", body='{"error": "pairing_failed"}')
            err = page.locator("#pairing-req-error")
            expect(err).to_contain_text("did not answer the pairing request", timeout=10000)
            assert "pairing_failed" not in err.inner_text()
            expect(page.locator("#toasts .toast")).to_have_count(0)
            page.wait_for_timeout(4500)
            expect(err).to_be_visible()
            expect(page.get_by_role("button", name="Pair now")).to_be_enabled()
    finally:
        proc.terminate()


def test_connect_failed_shows_its_own_guidance(tmp_path):
    port = _free_port()
    proc, url = _start_daemon(
        port,
        {
            "CALICTL_FAKE_PAIRING": "connect_failed",
            "CALICTL_PAIRING_CACHE": str(tmp_path / "pairing.json"),
            "CALICTL_STATE_CACHE": str(tmp_path / "state.json"),
        },
    )
    try:
        with sync_playwright() as p:
            page = p.chromium.launch().new_page()
            page.goto(url)
            _open_and_start_pairing(page)
            expect(page.get_by_role("button", name="Try again")).to_be_visible(timeout=20000)
            text = page.locator("#app").inner_text()
            assert "connect_failed" not in text
            assert "may still hold its single connection" in text  # the phone-slot hint
            assert "may be asleep" in text  # the asleep-unit hint (bond kept)
    finally:
        proc.terminate()


def test_radio_busy_banner(tmp_path):
    port = _free_port()
    proc, url = _start_daemon(
        port,
        {
            "CALICTL_FAKE_PAIRING": "radio_busy",
            "CALICTL_PAIRING_CACHE": str(tmp_path / "pairing.json"),
            "CALICTL_STATE_CACHE": str(tmp_path / "state.json"),
        },
    )
    try:
        with sync_playwright() as p:
            page = p.chromium.launch().new_page()
            page.goto(url)
            _open_and_start_pairing(page)
            expect(page.locator("#pairing-radio-busy")).to_be_visible(timeout=10000)
    finally:
        proc.terminate()


def test_unpaired_daemon_offers_setup(unconfigured_pairing_page):
    page = unconfigured_pairing_page
    expect(page.locator("#unpaired-banner")).to_be_visible(timeout=10000)
    page.locator("#unpaired-banner").get_by_role("button").click()
    expect(page.get_by_text("Gerät verbinden")).to_be_visible()
    expect(page.locator("#pairing-card")).to_be_in_viewport()  # at the top of Home


def test_pairing_wizard_restarts_cleanly_after_daemon_restart(tmp_path):
    env = {
        "CALICTL_PAIRING_CACHE": str(tmp_path / "pairing.json"),
        "CALICTL_STATE_CACHE": str(tmp_path / "state.json"),
    }
    port = _free_port()
    proc, url = _start_daemon(port, env)
    with sync_playwright() as p:
        page = p.chromium.launch().new_page()
        page.goto(url)
        _open_and_start_pairing(page)
        expect(page.locator("#pairing-passkey")).to_be_visible(timeout=10000)
        proc.terminate()
        proc.wait(timeout=5)
        proc, url = _start_daemon(port, env)  # same port: the tab reconnects
        try:
            page.reload()
            page.wait_for_function("() => !!STATE._meta")
            _open_pairing(page)
            expect(page.get_by_role("button", name="Pair now")).to_be_visible()
            page.locator("#pairing-ready").check()
            page.get_by_role("button", name="Pair now").click()
            expect(page.locator("#pairing-passkey")).to_be_visible(timeout=10000)
        finally:
            proc.terminate()


def test_pairing_wizard_never_flashes_a_stale_step_after_daemon_restart(tmp_path):
    """The no-reload counterpart to `test_pairing_wizard_restarts_cleanly_after_daemon_restart`:
    close the wizard mid-flow (still `waiting_passkey` in THIS process), restart the daemon on the
    same port (a fresh process starts `idle`), then reopen the wizard from the ⋮ menu WITHOUT
    reloading the tab. The client's cached `PAIRING` object is still the stale `waiting_passkey`
    snapshot from before the restart -- `openPairingWizard`'s synchronous render (added so the
    wizard opens instantly from the idle case) must not flash that stale passkey step; it must
    show a neutral loading step until the fresh `pairingFetch()` proves the real (idle) state."""
    env = {
        "CALICTL_PAIRING_CACHE": str(tmp_path / "pairing.json"),
        "CALICTL_STATE_CACHE": str(tmp_path / "state.json"),
    }
    port = _free_port()
    proc, url = _start_daemon(port, env)
    with sync_playwright() as p:
        page = p.chromium.launch().new_page()
        page.goto(url)
        _open_and_start_pairing(page)
        expect(page.locator("#pairing-passkey")).to_be_visible(timeout=10000)
        page.get_by_role(
            "button", name="Close", exact=True
        ).click()  # close mid-flow -- server stays waiting_passkey
        proc.terminate()
        proc.wait(timeout=5)
        proc, url = _start_daemon(port, env)  # same port, a FRESH process -> idle
        try:
            _open_pairing(page)
            # immediately after the click -- before the fresh fetch can possibly have landed --
            # the stale waiting_passkey step must never appear.
            expect(page.locator("#pairing-passkey")).to_have_count(0)
            # once the real state lands, the idle checklist renders (never the stale passkey step).
            expect(page.get_by_role("checkbox", name="I'm on that screen")).to_be_visible(timeout=10000)
            expect(page.locator("#pairing-passkey")).to_have_count(0)
        finally:
            proc.terminate()


def test_pairing_wizard_wrong_passkey_ends_in_error_with_retry(pairing_page):
    """A wrong passkey each attempt: the real SM (`calictl.pairing`) retries up to MAX_ATTEMPTS
    times (cycling back through scanning/connecting/waiting_passkey) before giving up -> `error`
    with a Try-again button (design spec step 2's error case)."""
    page = pairing_page
    _open_and_start_pairing(page)
    passkey = page.locator("#pairing-passkey")
    for _ in range(3):  # calictl.pairing.MAX_ATTEMPTS
        expect(passkey).to_be_visible(timeout=10000)
        passkey.fill("000000")
        page.get_by_role("button", name="Send").click()
        # Wait for THIS attempt to actually register server-side (the passkey input disappears --
        # to scanning/connecting on a retry, or straight to error) before sending the next one.
        # Without this, a fast double-click can hit the same stale "waiting_passkey" input/button
        # twice before the first POST's response re-renders, and the SM silently no-ops a
        # "passkey" event that doesn't arrive in `waiting_passkey` -- undercounting attempts.
        expect(passkey).to_be_hidden(timeout=10000)
    expect(page.get_by_role("button", name="Try again")).to_be_visible(timeout=10000)
    assert "pairing_failed" not in page.locator("#app").inner_text()  # friendly text, not the raw enum
    assert "Pairing was refused" in page.locator("#app").inner_text()


def test_pairing_passkey_is_labelled_focused_and_steps_are_announced(pairing_page):
    """#517: the passkey field is named by its instruction and focused on entry; each wizard step
    is written to the stable `#sr-status` live region, which lives outside the re-rendered #app."""
    page = pairing_page
    live = page.locator("#sr-status")
    expect(live).to_have_attribute("aria-live", "polite")
    assert page.locator("#app #sr-status").count() == 0
    _open_and_start_pairing(page)
    passkey = page.locator("#pairing-passkey")
    expect(passkey).to_be_focused(timeout=10000)
    instr = page.locator("#pairing-passkey-instr").inner_text()
    expect(page.get_by_role("textbox", name=instr)).to_have_id("pairing-passkey")
    expect(live).to_have_text(instr)
    passkey.fill(str(FakePairingTransport.RIGHT_PASSKEY))
    page.get_by_role("button", name="Send").click()
    expect(live).to_contain_text("Paired", timeout=10000)


def test_help_sheet_is_named_and_returns_focus_to_menu(page):
    """#517: the Help dialog is named by its heading; closing it puts focus back on ⋮, not the page top."""
    page.click("#menu")
    page.locator(".menupop").get_by_role("menuitem", name="Help", exact=True).click()
    sheet = page.get_by_role("dialog", name=re.compile(r"^Help · "))
    expect(sheet).to_be_visible()
    sheet.get_by_role("button", name="Close").click()
    expect(sheet).to_have_count(0)
    expect(page.locator("#menu")).to_be_focused()
    # the language switch rebuilds the screen: focus stays on ⋮ too
    page.click("#menu")
    page.locator(".menupop").get_by_role("menuitem", name="Deutsch", exact=True).click()
    expect(page.locator("#menu")).to_be_focused()


def test_main_landmark_and_german_accessible_names(base_url, error_gated_page):
    """#517: #app is the <main> landmark; control names follow the language like the visible labels."""
    with error_gated_page(base_url, locale="de-DE") as pg:
        expect(pg.get_by_role("main")).to_have_id("app")
        pg.evaluate("v => goto(v)", "lighting")
        expect(pg.get_by_role("switch", name="Alle Lichter", exact=True)).to_be_visible()
        _lighting_settings(pg)
        expect(pg.get_by_role("switch", name="Wecklicht", exact=True)).to_be_visible()
        expect(pg.get_by_label("Weckhelligkeit", exact=True)).to_be_visible()
        expect(pg.get_by_label("Leselichter", exact=False).first).to_be_visible()


def test_pairing_hidden_until_opened_from_menu(unconfigured_pairing_page):
    """UX: a genuinely unpaired daemon (no `CALICTL_ADDR`, no pairing cache ->
    `device.UNPAIRED_ADDR`) is the true first-run case -- since Task 5's `_session` guard now
    refuses before any BLE traffic, `_meta.online` genuinely stays False here (before Task 5 the
    mock's address-agnostic `BleakClient` masked this: it happily "connected" even to the
    unpaired placeholder address, so this same daemon used to read as online).

    Task 11 replaced app.js's old `main()` rule that auto-OPENED the guided-pairing card itself on
    this exact case (`_meta.online === false && PAIRING.address == null`) with a persistent
    `#unpaired-banner` on the dashboard (`_meta.paired === false && !pairingOpen`,
    see `test_unpaired_daemon_offers_setup`): a working install never had pairing chrome forced
    open, and now neither does a fresh one -- the banner is an entry point alongside the ⋮ menu,
    not a full-card takeover. This test now asserts the banner (not the old auto-opened card) plus
    the menu entry point, and that Unpair stays hidden until a bond exists."""
    page = unconfigured_pairing_page
    expect(page.get_by_role("button", name="Menu")).to_be_visible()
    expect(page.locator("#unpaired-banner")).to_be_visible()
    page.get_by_role("button", name="Menu").click()
    # no pairing in the menu, unpaired either (owner 2026-10-15)
    expect(page.get_by_role("menuitem")).to_have_text(["Device status", "Help", "Deutsch"])
    # Device status: no bond -> "Not paired", Pair… only, the connection says why there is no data
    page.get_by_role("menuitem", name="Device status").click()
    unit = _ds_card(page, "Camper unit")
    expect(unit.locator(".row", has_text="Pairing")).to_contain_text("Not paired")
    expect(unit.locator(".row", has_text="Connection")).to_contain_text("not paired")
    expect(unit.get_by_role("button", name="Unpair…")).to_have_count(0)
    expect(unit.locator("details")).to_have_count(0)  # no MAC to disclose
    unit.get_by_role("button", name="Pair…", exact=True).click()
    expect(page.locator("#pairing-card")).to_be_in_viewport()  # the wizard, at the top of Home


def test_menu_a11y_escape_closes_and_lang_syncs(page):
    """a11y: the ⋮ menu tracks aria-expanded and closes on Escape; switching language keeps
    <html lang> in sync for screen readers."""
    menu = page.get_by_role("button", name="Menu")
    expect(menu).to_have_attribute("aria-expanded", "false")
    menu.click()
    expect(menu).to_have_attribute("aria-expanded", "true")
    page.keyboard.press("Escape")
    expect(page.locator(".menupop")).to_have_count(0)
    expect(menu).to_have_attribute("aria-expanded", "false")
    assert page.evaluate("document.activeElement.id") == "menu"  # focus returns to ⋮
    # a click outside closes it
    menu.click()
    expect(page.locator(".menupop")).to_be_visible()
    page.evaluate(
        "new Promise((r) => setTimeout(r))"
    )  # the outside-click listener arms one task after opening
    page.mouse.click(5, 400)
    expect(page.locator(".menupop")).to_have_count(0)
    expect(menu).to_have_attribute("aria-expanded", "false")
    # the ⋮ button toggles it shut again
    menu.click()
    expect(page.locator(".menupop")).to_be_visible()
    menu.click()
    expect(page.locator(".menupop")).to_have_count(0)
    # language toggle keeps <html lang> honest
    assert page.evaluate("document.documentElement.lang") == "en"
    menu.click()
    page.get_by_role("menuitem", name="Deutsch").click()
    assert page.evaluate("document.documentElement.lang") == "de"


def test_menu_below_topbar_with_safe_area_inset(page):
    """iPhone PWA (black-translucent status bar): the topbar grows by env(safe-area-inset-top);
    the menu must open BELOW the topbar, not inside the status-bar strip over the ⋮ button.
    Chromium cannot set env(safe-area-inset-top), so the inset is simulated by giving the topbar
    the exact padding its rule computes with a 47 px inset (iPhone notch)."""
    page.add_style_tag(content="#topbar { padding-top: calc(.9rem + 47px) !important; }")
    page.click("#menu")
    for _ in range(2):  # as opened, then after scrolling with the menu open (sticky topbar)
        bar = page.locator("#topbar").bounding_box()
        pop = page.locator(".menupop").bounding_box()
        assert bar and pop
        assert pop["y"] >= bar["y"] + bar["height"] - 1, (pop, bar)
        page.mouse.wheel(0, 400)
        page.wait_for_timeout(150)


def test_menu_touch_targets_44px(page):
    """Apple HIG: every menu row and the ⋮ button are at least 44 px tall (the ⋮ also wide)."""
    btn = page.locator("#menu").bounding_box()
    assert btn and btn["width"] >= 44 and btn["height"] >= 44, btn
    page.click("#menu")
    items = page.get_by_role("menuitem")
    assert items.count() >= 3
    for i in range(items.count()):
        box = items.nth(i).bounding_box()
        assert box and box["height"] >= 44, (i, box)


def test_status_pill_hit_area_44px_and_gap_to_menu(page):
    """The tappable status pill: a 44 px tall hit area (::after, the topbar keeps its height) and
    >= 8 px between its hit area and the ⋮ button's, so a thumb cannot hit the wrong one."""
    pill = page.locator("#status").bounding_box()
    menu = page.locator("#menu").bounding_box()
    assert pill and menu
    cx, cy = pill["x"] + pill["width"] / 2, pill["y"] + pill["height"] / 2
    for dy in (-21, 21):  # 44 px tall hit area centred on the pill
        hit = page.evaluate("([x, y]) => document.elementFromPoint(x, y).id", [cx, cy + dy])
        assert hit == "status", (dy, hit, pill)
    # ::after has no horizontal extension -> the pill's box IS its hit area's width
    hit = page.evaluate("([x, y]) => document.elementFromPoint(x, y).id", [pill["x"] + pill["width"] + 1, cy])
    assert hit != "status"
    assert menu["x"] - (pill["x"] + pill["width"]) >= 8, (pill, menu)


def test_menu_roles_and_arrow_keys(page):
    """WAI-ARIA menu pattern: role=menu/menuitem, ArrowDown/ArrowUp/Home/End move focus with
    wrap, Tab closes the menu."""
    page.get_by_role("button", name="Menu").click()
    menu = page.get_by_role("menu")
    expect(menu).to_have_count(1)
    items = menu.get_by_role("menuitem")
    n = items.count()
    assert n >= 3
    labels = [items.nth(i).inner_text() for i in range(n)]

    def focused():
        return page.evaluate("document.activeElement.textContent")

    assert focused() == labels[0]
    page.keyboard.press("ArrowDown")
    assert focused() == labels[1]
    page.keyboard.press("ArrowUp")
    page.keyboard.press("ArrowUp")  # wraps to the last
    assert focused() == labels[-1]
    page.keyboard.press("ArrowDown")  # wraps to the first
    assert focused() == labels[0]
    page.keyboard.press("End")
    assert focused() == labels[-1]
    page.keyboard.press("Home")
    assert focused() == labels[0]
    # nothing focused inside the menu: ArrowUp -> last, ArrowDown -> first
    page.evaluate("document.activeElement.blur()")
    page.keyboard.press("ArrowUp")
    assert focused() == labels[-1]
    page.evaluate("document.activeElement.blur()")
    page.keyboard.press("ArrowDown")
    assert focused() == labels[0]
    page.keyboard.press("Tab")
    expect(page.locator(".menupop")).to_have_count(0)
    expect(page.get_by_role("button", name="Menu")).to_have_attribute("aria-expanded", "false")
    # focus moved on past ⋮, not trapped on it or lost to <body>
    assert page.evaluate("document.activeElement.id") != "menu"
    assert page.evaluate("document.activeElement !== document.body")


def test_status_pill_opens_device_status(page):
    """The status pill next to ⋮ is a button (keyboard-reachable) that opens Device status."""
    pill = page.get_by_role("button", name="Device status")
    expect(pill).to_have_count(1)
    assert page.evaluate("document.getElementById('status').tagName") == "BUTTON"
    # the accessible name keeps the visible state for screen readers
    expect(pill).to_have_attribute("aria-label", re.compile(r"^Device status: .+"))
    pill.focus()
    page.keyboard.press("Enter")
    expect(page.locator("#title")).to_have_text("Device status")
    expect(page.get_by_text("Camper unit", exact=True)).to_be_visible()


def test_device_status_unpair_workflow_after_bonding(pairing_page):
    """The explicit unpair workflow: after bonding, Device status offers 'Unpair…' (no longer the
    ⋮ menu, UX review 3.2), which confirm()s, removes the bond (reset), and leaves the wizard open
    at the top of Home guiding a re-pair."""
    page = pairing_page
    page.on("dialog", lambda d: d.accept())
    _complete_bonding(page)
    page.get_by_role("button", name="Menu").click()
    expect(page.get_by_role("menuitem", name="Unpair…")).to_have_count(0)
    page.get_by_role("menuitem", name="Device status").click()
    unit = _ds_card(page, "Camper unit")
    expect(unit.get_by_role("button", name="Pair…", exact=True)).to_have_count(
        0
    )  # paired: only Unpair applies
    unpair = unit.get_by_role("button", name="Unpair…")
    expect(unpair).to_have_class(re.compile(r"\bdanger\b"))
    unpair.click()
    # reset drives the SM resetting -> idle; the wizard stays open showing the guided first step
    expect(page.get_by_role("checkbox", name="I'm on that screen")).to_be_visible(timeout=10000)
    expect(page.locator("#title")).not_to_have_text("Device status")


def test_pairing_wizard_reset_demands_confirm_then_idle(pairing_page):
    """The reset/re-pair button gates on a native confirm() (design spec step 3); accepting it
    removes the bond and returns the wizard to `idle`."""
    page = pairing_page
    page.on("dialog", lambda d: d.accept())  # Playwright auto-dismisses confirm() with no listener
    _complete_bonding(page)
    page.get_by_role("button", name="Unpair…").click()
    expect(page.get_by_role("checkbox", name="I'm on that screen")).to_be_visible(timeout=10000)


def test_auto_camper_toggle_present_and_flips(page):
    """The Auto-camper toggle renders on the Camping card and flips (a persisted daemon setting,
    not a BLE write — so it works over the mock without actuation)."""
    page.get_by_text("Camping mode", exact=True).first.click()
    expect(page.get_by_text("Restore camping after you park")).to_be_visible()
    # the last .switch on the camping screen is the auto-camper toggle (after master/lights/usb)
    sw = page.locator('button[aria-label="Auto camper mode"]')
    expect(sw).to_have_attribute("aria-checked", "false")
    sw.click()
    expect(sw).to_have_attribute("aria-checked", "true", timeout=8000)


def test_language_toggle_to_german(page):
    """The ⋮ menu language toggle switches the served UI to German and persists the choice across
    a reload (localStorage); toggling back restores English."""
    expect(page.get_by_text("Cooler", exact=True).first).to_be_visible()
    page.get_by_role("button", name="Menu").click()
    page.get_by_role("menuitem", name="Deutsch").click()
    expect(page.get_by_text("Kühlbox", exact=True).first).to_be_visible()
    assert page.get_by_text("Cooler", exact=True).count() == 0
    # persists across a reload
    page.reload()
    expect(page.get_by_text("Kühlbox", exact=True).first).to_be_visible()
    # toggle back to English
    page.get_by_role("button", name="Menu").click()
    page.get_by_role("menuitem", name="English").click()
    expect(page.get_by_text("Cooler", exact=True).first).to_be_visible()
    assert page.get_by_text("Kühlbox", exact=True).count() == 0


def test_calictl_is_never_satellite(page):
    # The same app.js runs on the ESP32 satellite; on calictl the satellite gates must stay off and
    # semantics.js must still load (index.html serves it; unused here).
    assert page.evaluate("() => typeof adaptSatellite") == "function"
    assert page.evaluate("() => !!(STATE._meta && STATE._meta.satellite)") is False
    page.click("#menu")
    expect(page.locator(".menupop").get_by_text("Device status")).to_be_visible()


def _ds_card(page, title):
    """A Device-status card by its heading ("Camper unit", "Satellite", "buspi")."""
    return page.locator("#app .card", has=page.get_by_role("heading", name=title, exact=True))


def test_menu_device_status_screen_on_calictl(page):
    """The Device-status screen on the calictl flavor (UX review 3.2 / M4): a "Camper unit" card
    (connection, last update, pairing with the MAC behind Details, Unpair…) and a "buspi" card naming
    the backend and whether control writes are on; no Satellite card, no settings link (Satellite
    settings exist only on the ESP firmware)."""
    page.click("#menu")
    page.locator(".menupop").get_by_text("Device status").click()
    expect(page.locator("#title")).to_have_text("Device status")
    unit = _ds_card(page, "Camper unit")
    expect(unit.locator(".row", has_text="Connection")).to_contain_text("online")
    expect(unit.get_by_text("Last update", exact=True)).to_be_visible()
    expect(unit.locator(".row", has_text="Pairing")).to_contain_text("Paired ✓")
    mac = page.evaluate("PAIRING.address")
    assert mac
    expect(unit.get_by_text(mac)).to_be_hidden()  # never shown by default
    unit.locator("summary", has_text="Details").click()
    expect(unit.get_by_text(mac)).to_be_visible()
    expect(unit.get_by_role("button", name="Unpair…")).to_be_visible()
    expect(unit.get_by_role("button", name="Pair…", exact=True)).to_have_count(0)
    pi = _ds_card(page, "buspi")
    expect(pi.locator(".row", has_text="Backend")).to_contain_text("calictl (")
    ro = page.evaluate("STATE._meta.read_only")
    expect(pi.locator(".row", has_text="Control writes")).to_contain_text("off" if ro else "on")
    expect(_ds_card(page, "Satellite")).to_have_count(0)
    assert page.get_by_text("Satellite settings").count() == 0
    assert page.get_by_text("Satellite firmware").count() == 0
    page.click("#menu")  # the ⋮ menu: Device status, Help, language; no pairing (owner 2026-10-15)
    items = page.locator(".menupop [role=menuitem]").all_inner_texts()
    assert items == ["Device status", "Help", "Deutsch"], items


def test_unknown_runtime_is_restrictive(base_url):
    # The ESP32 satellite runs this same app.js. Until a `_meta` answers we cannot tell it from calictl, so
    # the page must stay restrictive: controls read-only, no pairing menu, and no request beyond
    # "/" + static assets + /api/state (never /api/pairing|command|session|...).
    seen = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        pg = browser.new_page()
        errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.on("request", lambda r: seen.append(r.url.replace(base_url, "")))
        pg.route(
            "**/api/state",
            lambda route: route.fulfill(status=200, content_type="text/plain", body="not json"),
        )
        pg.goto(base_url)
        pg.wait_for_function("() => typeof STATE !== 'undefined' && document.querySelector('#app *')")
        assert pg.evaluate("() => !STATE._meta && readOnly()") is True
        pg.click("#menu")
        menu = pg.locator(".menupop")
        expect(menu).to_be_visible()
        assert menu.get_by_text("Pair…", exact=True).count() == 0
        assert menu.get_by_text("Unpair…").count() == 0
        pg.wait_for_timeout(2500)  # past one refresh tick: still nothing fetched but /api/state
        browser.close()
    assert not errs, errs
    api = [u for u in seen if u.startswith("/api/")]
    assert set(api) == {"/api/state"}, api


def test_a_failed_first_poll_still_loads_pairing_once(base_url):
    # Deploy restart on buspi: the page's first /api/state fails (503 {error}, no `_meta`). The
    # one-off /api/pairing fetch must still happen once a calictl `_meta` answers on a later poll,
    # or Device status's "Unpair…" (and the setup card's prominence) is lost for the page's whole life.
    seen = []
    fails = [1]
    with sync_playwright() as p:
        browser = p.chromium.launch()
        pg = browser.new_page()
        errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.on("request", lambda r: seen.append(r.url.replace(base_url, "")))

        def _first_fails(route):
            if fails[0]:
                fails[0] -= 1
                route.fulfill(status=503, content_type="application/json", body='{"error": "state_failed"}')
            else:
                route.continue_()

        pg.route("**/api/state", _first_fails)
        pg.goto(base_url)
        pg.wait_for_function("() => typeof STATE !== 'undefined' && !!STATE._meta", timeout=10000)
        pg.click("#menu")
        pg.locator(".menupop").get_by_text("Device status").click()
        expect(pg.get_by_role("button", name="Unpair…")).to_be_visible()
        pg.wait_for_timeout(2500)  # more polls: still fetched exactly once
        browser.close()
    assert not errs, errs
    assert seen.count("/api/pairing") == 1, seen


def _state(base_url, page):
    return page.request.get(base_url + "/api/state").json()


def _poll(page, base_url, pred, what, timeout=15.0):
    """Poll the daemon's /api/state until ``pred(state)`` holds — the UNIT path (the daemon's latch
    of the mock's 1502 frames), never the UI's optimistic overlay. (page.wait_for_function with an
    ``async`` predicate returns a truthy Promise and never waits.)"""
    import time

    end = time.monotonic() + timeout
    while time.monotonic() < end:
        try:
            if pred(_state(base_url, page)):
                return
        except (KeyError, TypeError):
            pass
        time.sleep(0.1)
    raise AssertionError("state never reached: " + what)


def _lighting_settings(page):
    """Expand the Lighting page's "Functions & settings" (wake-up, sliding door, save favourite),
    collapsed by default so the quick controls come first."""
    if page.locator("details.lfuncs").get_attribute("open") is None:
        page.locator("details.lfuncs > summary").click()
    expect(page.locator("details.lfuncs")).to_have_attribute("open", "")


def test_wakeup_light_time_and_switch_reach_the_unit(page, base_url):
    """
    .. test:: The web UI edits the wake-up time and switch; an edit keeps the unit-reported switch
       :id: T_E2E_LIGHT_WAKEUP
       :links: R_LIGHT_WAKEUP
    """
    # seed the unit-reported config (the card is disabled until the unit has reported one)
    r = page.request.post(
        base_url + "/api/command", data={"function": "lighting", "what": "wakeup", "value": "06:00 1 0 0 on"}
    )
    assert r.ok
    _poll(page, base_url, lambda st: st["lighting"]["wakeup"]["time"] == "06:00", "seeded wake-up 06:00")
    page.get_by_text("Lighting", exact=True).first.click()
    _lighting_settings(page)
    tm = page.get_by_label("Wake-up time")
    sw = page.get_by_role("switch", name="Wake-up light")
    expect(tm).to_have_value("06:00", timeout=15000)
    expect(sw).to_have_attribute("aria-checked", "true")
    bodies = []
    page.on("request", lambda rq: bodies.append(rq.post_data) if rq.url.endswith("/api/command") else None)
    tm.fill("07:00")  # one change, like a user; the field must keep it through re-renders
    expect(tm).to_have_value("07:00")
    _poll(
        page,
        base_url,
        lambda st: (
            st["lighting"]["wakeup"]["time"] == "07:00" and st["lighting"]["wakeup"]["enabled"] is True
        ),
        "unit-reported wake-up 07:00, still enabled (the edit carried the reported switch)",
    )
    expect(tm).to_have_value("07:00")
    sw.click()
    _poll(
        page, base_url, lambda st: st["lighting"]["wakeup"]["enabled"] is False, "unit-reported wake-up off"
    )
    expect(sw).to_have_attribute("aria-checked", "false")
    page.wait_for_timeout(300)  # let the request events drain
    sent = [json.loads(b)["value"] for b in bodies]
    clocks = [json.loads(b)["local_now"] for b in bodies]
    assert all(isinstance(c, int) and c > 1767225600 for c in clocks)  # the page's clock, ignored by calictl
    # a time edit carries NO on/off (the daemon fills the unit-reported one); the switch's does
    assert sent[0].startswith("07:00") and sent[0].split()[-1] not in ("on", "off")
    assert sent[1].endswith(" off")


@pytest.fixture
def fresh_url(tmp_path):
    """A dedicated daemon over a fresh mock: the unit has never reported a wake-up config (the shared
    ``base_url`` daemon's mock is seeded by other tests)."""
    proc, url = _start_daemon(
        _free_port(),
        {
            "CALICTL_STATE_CACHE": str(tmp_path / "state.json"),
            "CALICTL_PAIRING_CACHE": str(tmp_path / "pairing.json"),
            "CALICTL_CONFIG_PULL_S": "0.5",
        },
    )
    try:
        yield url
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except Exception:
            proc.kill()


def test_wakeup_time_edit_with_no_config_pulls_then_shows_the_refusal(fresh_url, error_gated_page):
    """Review m2: with no config reported, the card does not dead-end — only the time is live, an edit
    sends the time alone; the daemon pulls REQUEST_CONFIG (R5), the mock answers with no wake-up frame,
    and the refusal reason reaches the user. Nothing is invented: the card stays unknown."""
    with error_gated_page(fresh_url) as pg:
        pg.get_by_text("Lighting", exact=True).first.click()
        _lighting_settings(pg)
        tm = pg.get_by_label("Wake-up time")
        expect(tm).to_be_enabled(timeout=15000)
        expect(tm).to_have_value("")
        expect(pg.get_by_role("switch", name="Wake-up light")).to_be_disabled()
        expect(pg.get_by_label("Wake-up brightness")).to_be_disabled()
        bodies = []
        pg.on("request", lambda rq: bodies.append(rq.post_data) if rq.url.endswith("/api/command") else None)
        tm.fill("07:00")
        expect(pg.locator(".toast").last).to_have_text(
            "wake-up config not known yet (the unit has not reported it): give on|off with the edit",
            timeout=15000,
        )
        assert _state(fresh_url, pg)["lighting"]["wakeup"] is None
    body = json.loads(bodies[0])
    assert (body["function"], body["what"], body["value"]) == ("lighting", "wakeup", "07:00")
    assert isinstance(body["local_now"], int)


def test_door_contact_switch_round_trips(page, base_url):
    """
    .. test:: The web UI toggles the sliding-door light; the state shows the mock's flag
       :id: T_E2E_LIGHT_DOOR
       :links: R_LIGHT_DOOR_CONTACT
    """
    page.get_by_text("Lighting", exact=True).first.click()
    _lighting_settings(page)
    sw = page.get_by_role("switch", name="Sliding door lighting")
    was = sw.get_attribute("aria-checked") == "true"
    sw.click()
    # the unit-reported flag (the mock's 1502 echo, latched by the daemon), not the optimistic switch
    _poll(
        page,
        base_url,
        lambda st: st["lighting"]["door_contact"] is (not was),
        "unit-reported door flag flipped",
    )
    expect(sw).to_have_attribute("aria-checked", "false" if was else "true")
    sw.click()  # restore
    _poll(page, base_url, lambda st: st["lighting"]["door_contact"] is was, "door flag restored")


def test_all_lights_master_stays_on(page, base_url):
    """The owner saw the All-lights switch flip back off: the mock stored PN 12 but lit no lamp,
    so the next poll read every zone dark. The switch must stay on from the UNIT's state.

    .. test:: The All-lights master lights the lamps over the mock daemon and stays on
       :id: T_E2E_LIGHT_ALL_LIGHTS
    """
    page.request.post(
        base_url + "/api/command", data={"function": "lighting", "what": "power", "value": "off"}
    )
    _poll(page, base_url, lambda st: st["lighting"]["any_on"] is False, "all lights off first")
    page.get_by_text("Lighting", exact=True).first.click()
    sw = page.get_by_role("switch", name="All lights")
    expect(sw).to_have_attribute("aria-checked", "false")
    sw.click()
    _poll(
        page, base_url, lambda st: st["lighting"]["any_on"] is True and st["lighting"]["profile"] == 12, "lit"
    )
    expect(page.locator("#toasts").get_by_text("✓ Applied")).to_be_visible(timeout=15000)
    page.wait_for_timeout(2500)  # a couple of polls later: still on (the bug flipped it back)
    expect(sw).to_have_attribute("aria-checked", "true")
    assert _state(base_url, page)["lighting"]["any_on"] is True
    sw.click()
    _poll(page, base_url, lambda st: st["lighting"]["any_on"] is False, "all lights off again")


def test_favourite_save_then_activate(page, base_url):
    """
    .. test:: Save favourite A then activate it from the web UI against the mock
       :id: T_E2E_LIGHT_FAVOURITE
       :links: R_LIGHT_FAVOURITE
    """
    page.get_by_text("Lighting", exact=True).first.click()
    before = _state(base_url, page)["lighting"]["profile"]
    assert before != 1  # else activating favourite 1 could not prove anything
    toasts = page.locator("#toasts")
    _lighting_settings(page)
    page.once("dialog", lambda d: d.accept())
    page.get_by_label("Save current as").select_option("1")  # Profile A (= favourite 1)
    expect(
        toasts.get_by_text("Sent — check the lamp").or_(toasts.get_by_text("✓ Applied")).first
    ).to_be_visible(timeout=15000)
    # activating proves the save LANDED on the unit: the mock ignores (ACK-only) an empty favourite
    tile = page.get_by_role("button", name="Favourite A")
    expect(tile).to_be_enabled(timeout=15000)  # filled once the unit reports the slot stored
    tile.click()
    _poll(page, base_url, lambda st: st["lighting"]["profile"] == 1, "favourite 1 active after activate")
    expect(page.get_by_text("this favourite is empty on the unit — save it first")).to_have_count(0)
    r = page.request.post(
        base_url + "/api/command", data={"function": "lighting", "what": "color", "value": "red"}
    )
    assert r.status == 400 and "retired" in r.json()["error"]


def test_favourite_save_is_not_an_activation(page, base_url):
    """#284: the unit's 1502 read returns its last frame (here the save ack, Mode 4 / PN 5); a poll
    must not take it for the active profile (CAPTURE 2026-10-10: buspi read back config echoes).

    .. test:: Saving a favourite does not change the served active profile
       :id: T_E2E_LIGHT_SAVE_NOT_ACTIVE
       :links: R_LIGHT_ACTIVE_PROFILE
    """
    page.get_by_text("Lighting", exact=True).first.click()
    before = _state(base_url, page)["lighting"]["profile"]
    _lighting_settings(page)
    page.once("dialog", lambda d: d.accept())
    page.get_by_label("Save current as").select_option("5")  # Profile B (= favourite 5)
    toasts = page.locator("#toasts")
    expect(
        toasts.get_by_text("Sent — check the lamp").or_(toasts.get_by_text("✓ Applied")).first
    ).to_be_visible(timeout=15000)
    time.sleep(3)  # a poll after the save
    assert _state(base_url, page)["lighting"]["profile"] == before


def test_favourite_tiles_are_a_b_c_d_mapped_to_1_5_6_7(page):
    """
    .. test:: The quick tiles and the save selector are the app's four tiles A-D = favourites 1/5/6/7
       :id: T_E2E_LIGHT_TILES
       :links: R_LIGHT_FAVOURITE
    """
    page.get_by_text("Lighting", exact=True).first.click()
    tiles = page.locator(".favs .fav")
    expect(tiles).to_have_count(4)
    assert [tiles.nth(i).get_attribute("aria-label") for i in range(4)] == [
        "Favourite A",
        "Favourite B",
        "Favourite C",
        "Favourite D",
    ]
    _lighting_settings(page)
    sel = page.get_by_label("Save current as")
    opts = {
        o.get_attribute("value"): o.inner_text()
        for o in sel.locator("option").all()
        if o.get_attribute("value")
    }
    assert opts == {"1": "Profile A", "5": "Profile B", "6": "Profile C", "7": "Profile D"}


def _with_lighting(page, base_url, **fields):
    """Serve the mock daemon's state with these lighting fields overridden (the unit's report)."""

    def patch(route):
        r = route.fetch()
        body = r.json()
        body.setdefault("lighting", {}).update(fields)
        route.fulfill(response=r, json=body)

    page.route("**/api/state", patch)
    page.goto(base_url)
    page.get_by_text("Lighting", exact=True).first.click()


def test_favourite_tile_tap_activates_and_empty_tiles_are_disabled(page, base_url):
    """Owner 2026-10-10: lights must be quick to change — one tap on a stored favourite activates it;
    an empty slot shows "+" and can't be tapped (activating it would be refused anyway).

    .. test:: A stored favourite tile posts profile n in one tap; an empty tile is disabled
       :id: T_E2E_LIGHT_TILE_TAP
       :links: R_LIGHT_FAVOURITE
    """
    _with_lighting(page, base_url, favourites_stored=[1, 6])
    want = {"A": ("A", True), "B": ("+", False), "C": ("C", True), "D": ("+", False)}
    for letter, (text, live) in want.items():
        tile = page.get_by_role("button", name="Favourite " + letter)
        expect(tile).to_have_text(text)
        expect(tile).to_be_enabled() if live else expect(tile).to_be_disabled()
    with page.expect_request(lambda r: r.url.endswith("/api/command")) as rq:
        page.get_by_role("button", name="Favourite C").click()
    body = json.loads(rq.value.post_data)
    assert (body["function"], body["what"], body["value"]) == ("lighting", "profile", 6)


def test_lighting_functions_and_settings_are_collapsed_with_a_summary(page, base_url):
    """Owner 2026-10-10: the wake-up light is rarely needed — it sits in a collapsed "Functions &
    settings" section below the lamps, whose summary line still tells its state; expanding shows the
    controls, and the section stays open across the 2 s poll re-render and a reload.

    .. test:: Wake-up / door / save sit collapsed under "Functions & settings" with a state summary
       :id: T_E2E_LIGHT_FUNCTIONS_SECTION
       :links: R_LIGHT_WAKEUP
    """
    wake = {"time": "07:40", "enabled": True, "ramp": 0, "brightness": 5, "areas": [1], "colour": 0}
    _with_lighting(page, base_url, wakeup=wake, door_contact=False)
    det = page.locator("details.lfuncs")
    assert det.get_attribute("open") is None  # collapsed by default
    expect(page.get_by_label("Wake-up time")).to_be_hidden()
    expect(page.get_by_role("switch", name="Sliding door lighting")).to_be_hidden()
    expect(det.locator(".lfsum")).to_have_text("Wake-up light 07:40 · Sliding door light off")
    # the lamps come before the section (quick access without scrolling past settings)
    lamp = page.locator("input[type=range]").first.bounding_box()
    assert lamp and lamp["y"] < det.bounding_box()["y"]
    _lighting_settings(page)
    expect(page.get_by_label("Wake-up time")).to_have_value("07:40")
    page.evaluate("render()")  # what the 2 s poll does on a state change
    expect(det).to_have_attribute("open", "")
    page.reload()
    page.get_by_text("Lighting", exact=True).first.click()
    expect(page.locator("details.lfuncs")).to_have_attribute("open", "")  # remembered per viewer
    with page.expect_request(lambda r: r.url.endswith("/api/command")) as rq:
        page.get_by_role("switch", name="Wake-up light").click()
    body = json.loads(rq.value.post_data)
    assert (body["what"], body["value"]) == ("wakeup", "07:40 1 5 0 off")
    assert isinstance(body["local_now"], int)


def test_wakeup_areas_use_the_t7_labels_and_ranges(page):
    """
    .. test:: Wake-up areas carry the app's T7 labels; brightness 0..10; lead time 0/10/20/30
       :id: T_E2E_LIGHT_WAKEUP_LABELS
       :links: R_LIGHT_WAKEUP
    """
    page.get_by_text("Lighting", exact=True).first.click()
    _lighting_settings(page)
    for label in (
        "Living area reading lights",
        "Kitchen background lighting",
        "Pop-up roof reading lights",
        "Pop-up roof background lighting",
    ):
        expect(page.get_by_text(label, exact=False).first).to_be_visible()
    bright = page.get_by_label("Wake-up brightness")
    assert (bright.get_attribute("min"), bright.get_attribute("max")) == ("0", "10")
    ramps = [o.get_attribute("value") for o in page.get_by_label("Lead time").locator("option").all()]
    assert ramps == ["0", "10", "20", "30"]


@pytest.mark.parametrize("locale,tile", [("en-US", "Lighting"), ("de-DE", "Beleuchtung")])
def test_wakeup_areas_are_a_vertical_checkbox_list(base_url, error_gated_page, locale, tile):
    """Owner screenshot (DE, phone): each area checkbox sat ABOVE a two-line label, four floating
    columns. Now: one area per line, the checkbox left of its label on the same row, no wrap, no
    horizontal page scroll at phone width.

    .. test:: Wake-up areas render as a one-per-line checkbox list (EN + DE, phone width)
       :id: T_E2E_LIGHT_WAKEUP_AREA_LAYOUT
    """
    with error_gated_page(base_url, locale=locale, viewport={"width": 360, "height": 800}) as pg:
        pg.get_by_text(tile, exact=True).first.click()
        _lighting_settings(pg)
        items = pg.locator(".arealist label")
        expect(items).to_have_count(4)
        tops = []
        for i in range(4):
            lab = items.nth(i).bounding_box()
            cb = items.nth(i).locator("input[type=checkbox]").bounding_box()
            assert lab and cb
            assert abs((cb["y"] + cb["height"] / 2) - (lab["y"] + lab["height"] / 2)) < 3  # same row
            assert cb["x"] <= lab["x"] + 1  # checkbox first (left)
            assert lab["height"] < 2 * cb["height"] + 6, lab  # one line of text, not wrapped
            tops.append(lab["y"])
        assert tops == sorted(tops) and len(set(tops)) == 4  # stacked vertically
        assert pg.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth")


def test_door_contact_row_hidden_on_grand_california(page, base_url):
    """
    .. test:: The sliding-door row is shown on every variant except Grand California (raw CarVariant 1)
       :id: T_E2E_LIGHT_DOOR_GATE
       :links: R_LIGHT_DOOR_CONTACT
    """

    def patch(route):
        r = route.fetch()
        body = r.json()
        # raw 1 = Grand California (qg/e.java:357-363) — 2 is California Next, not GC
        body.setdefault("vehicle", {})["car_variant"] = 1
        route.fulfill(response=r, json=body)

    page.route("**/api/state", patch)
    page.goto(base_url)
    page.get_by_text("Lighting", exact=True).first.click()
    _lighting_settings(page)
    expect(page.get_by_label("Wake-up time")).to_be_visible()
    assert page.get_by_role("switch", name="Sliding door lighting").count() == 0


def _level_state(page, roof_position):
    """Serve the mock's state with a level reading (ignition on) and the given roof position."""

    def patch(route):
        r = route.fetch()
        body = r.json()
        body.setdefault("vehicle", {}).update(
            ignition_on=True, level_roll=-1.09, level_pitch=1.46, level_popup=0
        )
        body.setdefault("roof", {})["position_name"] = roof_position
        route.fulfill(response=r, json=body)

    page.route("**/api/state", patch)


def test_level_indicator_shows_the_apps_two_gauges(page, base_url):
    """With a reading, the Vehicle view shows the app's level indicator: a roll (rear) and a pitch
    (side, the Open California logo's van) gauge with ABSOLUTE one-decimal angles, the row reading
    "roll / pitch". The van is drawn with the pop-top CLOSED unless the unit reports it open."""
    _level_state(page, "closed")
    page.goto(base_url)
    page.locator(".tile:has(.tt:text-is('Vehicle'))").click()
    app = page.locator("#app")
    expect(app.get_by_text("1.1° / 1.5°", exact=True)).to_be_visible()
    expect(app.get_by_text("California T7", exact=True)).to_be_visible()  # Model row: mock CarVariant 0
    gauges = app.locator(".lg-gauge")
    expect(gauges).to_have_count(2)
    expect(gauges.nth(0).locator(".lg-label")).to_have_text("Roll")
    expect(gauges.nth(1).locator(".lg-label")).to_have_text("Pitch")
    expect(gauges.nth(1).locator("svg")).to_have_attribute("aria-label", "Pitch 1.5°")
    # #517: the accessible name keeps the sign (the visible number is absolute)
    expect(gauges.nth(0).locator("svg")).to_have_attribute("aria-label", "Roll -1.1°")
    expect(gauges.nth(1).locator("svg")).not_to_have_class("lg-svg ok")  # 1.5° is not level
    side = gauges.nth(1).locator(".lg-logo").get_attribute("d")
    assert "M98 74.5" in side  # the closed pop-top shell, not the raised tent


def test_level_indicator_draws_the_raised_pop_top_when_the_roof_is_open(page, base_url):
    _level_state(page, "open")
    page.goto(base_url)
    page.locator(".tile:has(.tt:text-is('Vehicle'))").click()
    side = page.locator("#app .lg-gauge").nth(1).locator(".lg-logo").get_attribute("d")
    assert "M98 74.5" not in side  # the logo's raised tent instead of the closed shell


def test_level_indicator_without_a_reading_shows_the_apps_hint(page, base_url):
    """Ignition off (the mock's state): the app's "-.-°" and its "Signal unavailable" hint, no
    gauges."""
    page.goto(base_url)
    page.locator(".tile:has(.tt:text-is('Vehicle'))").click()
    app = page.locator("#app")
    expect(app.get_by_text("-.-° / -.-°", exact=True)).to_be_visible()
    expect(app.get_by_text("Signal unavailable. Ignition is off.", exact=True)).to_be_visible()
    expect(app.locator(".lg-gauge")).to_have_count(0)


def test_energy_card_hides_power_sources_the_van_does_not_have(page, base_url):
    """A source the unit reports as not installed (the mock's solar, like this van) gets no row
    at all — owner 2026-10-10: "Why do you show stuff that is not available and installed in the
    car" (was "Solar power — not installed"). Installed sources keep their row."""
    page.goto(base_url)
    page.locator(".tile", has_text="Energy").first.click()
    card = page.locator("#app")
    expect(card.get_by_text("Shore power", exact=True)).to_be_visible()
    expect(card.get_by_text("Vehicle power", exact=True)).to_be_visible()
    expect(card.get_by_text("Solar power", exact=True)).to_have_count(0)
    assert "not installed" not in card.inner_text()


@pytest.mark.parametrize("locale", ["en-US", "de-DE"])
def test_copy_names_the_second_battery_and_hides_firmware_jargon(base_url, error_gated_page, locale):
    """The Energy tile names the leisure battery as its card does ("Second battery", not a bare
    "Battery" beside the starter battery); the Vehicle screen's Firmware row shows tested/untested
    and keeps the unit's amb · cm · comm sub-versions behind Details."""
    de = locale == "de-DE"
    with error_gated_page(base_url, locale=locale) as pg:
        tile = pg.locator(".tile", has_text="Energie" if de else "Energy")
        expect(tile.locator(".tv")).to_have_text(
            re.compile(("Zweitbatterie" if de else "Second battery") + r" \d+%")
        )
        pg.locator(".tile").last.click()  # Vehicle / Fahrzeug
        app = pg.locator("#app")
        expect(app.get_by_text("Firmware", exact=True)).to_be_visible()
        expect(app.get_by_text("getestet" if de else "tested", exact=False).first).to_be_visible()
        assert "amb · cm · comm" not in app.inner_text()
        expect(app.get_by_text("amb 0410 · cm 0207 · comm 2")).to_be_hidden()
        app.locator("summary", has_text="Details").click()
        expect(app.get_by_text("amb 0410 · cm 0207 · comm 2")).to_be_visible()
        pg.wait_for_timeout(2500)  # one poll re-renders the screen: the disclosure stays open
        expect(app.get_by_text("amb 0410 · cm 0207 · comm 2")).to_be_visible()


def test_calictl_page_has_no_house_load_row(page, base_url):
    page.goto(base_url)
    page.locator(".tile", has_text="Energy").first.click()
    expect(page.locator("#app").get_by_text("House load", exact=True)).to_have_count(0)


def test_battery_rows_read_w_a_v_like_the_solar_row(page, base_url):
    """One row per battery in the solar row's order, "<W> W · <A> A · <V> V" (owner 2026-10-15); W is
    V × A rounded. The starter's missing reading (the mock's sleeping starter) is one "—"."""
    page.goto(base_url)
    page.locator(".tile", has_text="Energy").first.click()
    rows = dict(
        page.locator(".row.ro").evaluate_all(
            "rs => rs.map(r => [r.querySelector('.lbl').textContent, r.querySelector('.val').textContent])"
        )
    )
    assert "Second battery voltage" not in rows and "Second battery current" not in rows

    m = re.fullmatch(r"(-?\d+) W · (-?[\d.]+) A · ([\d.]+) V", rows["Second battery power"])
    assert m, rows["Second battery power"]
    assert int(m[1]) == round(float(m[2]) * float(m[3]))
    assert rows["Starter power"] == "—" or re.fullmatch(
        r"-?\d+ W · -?[\d.]+ A · [\d.]+ V", rows["Starter power"]
    ), rows["Starter power"]


# --- navigation on a phone (UX review "navigation" 2026-10-15: C1, H1, H3, M1, M3) ---------------


def test_back_chevron_has_a_44px_hit_area(page):
    """C1: ‹ is the way out of every screen; it was 15×26 px."""
    page.get_by_text("Cooler", exact=True).first.click()
    box = page.locator("#back").bounding_box()
    assert box and box["width"] >= 44 and box["height"] >= 44, box


@pytest.mark.parametrize("locale,title", [("en-US", "Open California"), ("de-DE", "Open California")])
def test_home_is_titled_with_the_app_name_not_vehicle(base_url, error_gated_page, locale, title):
    """H3: Home's title is the app's name (manifest short_name), so Home and the Vehicle screen read
    differently at a glance."""
    with error_gated_page(base_url, locale=locale) as pg:
        expect(pg.locator(".tilegrid")).to_be_visible()
        expect(pg.locator("#title")).to_have_text(title)
        pg.locator(".tile").last.click()  # Vehicle / Fahrzeug
        expect(pg.locator("#title")).to_have_text("Vehicle" if locale == "en-US" else "Fahrzeug")


@pytest.mark.parametrize("touch", [True, False])
def test_the_focused_title_has_no_ring_on_a_touch_screen(base_url, error_gated_page, touch):
    """I1: navigation focuses the title (screen readers follow it). iOS Safari draws the focus ring for that
    script focus after a tap; on a touch screen the title has none. Without touch the rule is :focus-visible."""
    kw = {"has_touch": True, "is_mobile": True, "viewport": {"width": 390, "height": 844}} if touch else {}
    with error_gated_page(base_url, **kw) as pg:
        expect(pg.locator(".tilegrid")).to_be_visible()
        pg.locator(".tile").last.click()
        expect(pg.locator("#title")).to_be_focused()
        if touch:
            assert pg.evaluate("matchMedia('(hover: none) and (pointer: coarse)').matches")
            assert pg.locator("#title").evaluate("e => getComputedStyle(e).outlineStyle") == "none"
        else:
            pg.keyboard.press(
                "Tab"
            )  # a keyboard user: the next script focus is :focus-visible, the ring shows
            pg.evaluate("document.getElementById('title').focus()")
            assert pg.locator("#title").evaluate("e => getComputedStyle(e).outlineStyle") != "none"


def test_browser_back_walks_the_screens_and_restores_the_scroll(base_url, error_gated_page):
    """H1 + M3: every screen is a history entry (its URL ``#<screen>``): browser back (the iOS edge swipe)
    returns to the screen before, with its scroll position; ‹ does the same; a forward screen
    starts at the top."""
    with error_gated_page(base_url, viewport={"width": 390, "height": 500}) as pg:
        expect(pg.locator(".tilegrid")).to_be_visible()
        pg.evaluate("window.scrollTo(0, 300)")
        pg.wait_for_function("() => window.scrollY > 100")
        y = pg.evaluate("window.scrollY")
        pg.locator(".tile", has_text="Energy").click()
        expect(pg.locator("#title")).to_have_text("Energy")
        assert pg.evaluate("window.scrollY") == 0
        assert pg.evaluate("location.pathname + location.hash") == "/#energy"
        pg.go_back()
        expect(pg.locator("#title")).to_have_text("Open California")
        assert pg.evaluate("location.pathname + location.hash") == "/"
        pg.wait_for_function("y => Math.abs(window.scrollY - y) < 2", arg=y)
        pg.go_forward()
        expect(pg.locator("#title")).to_have_text("Energy")
        pg.click("#back")
        expect(pg.locator("#title")).to_have_text("Open California")
        pg.click("#status")  # the pill -> Device status, then back
        expect(pg.locator("#title")).to_have_text("Device status")
        pg.go_back()
        expect(pg.locator("#title")).to_have_text("Open California")


def test_a_reload_stays_on_the_screen(base_url, error_gated_page):
    """The screen is in the URL hash: a reload reopens it (not Home), and ‹ then goes to its parent."""
    with error_gated_page(base_url) as pg:
        expect(pg.locator(".tilegrid")).to_be_visible()
        pg.locator(".tile", has_text="Energy").click()
        expect(pg.locator("#title")).to_have_text("Energy")
        pg.reload()
        expect(pg.locator("#title")).to_have_text("Energy")
        assert pg.evaluate("location.hash") == "#energy"
        pg.click("#back")
        expect(pg.locator("#title")).to_have_text("Open California")
        assert pg.evaluate("location.hash") == ""
        pg.click("#status")
        expect(pg.locator("#title")).to_have_text("Device status")
        pg.reload()
        expect(pg.locator("#title")).to_have_text("Device status")


def test_menu_lists_device_status_before_the_first_answer(base_url):
    """M1: opened before the first /api/state answer, ⋮ already offers Device status."""
    with sync_playwright() as p:
        browser = p.chromium.launch()
        pg = browser.new_page()
        held = []
        pg.route("**/api/state", lambda r: held.append(r))
        pg.goto(base_url)
        pg.click("#menu")
        expect(pg.get_by_role("menuitem", name="Device status")).to_be_visible()
        for r in held:
            r.abort()
        browser.close()


@pytest.mark.parametrize("hash_", ["#setup", "#setup/pair"])
def test_calictl_ignores_the_satellite_setup_wizard(base_url, error_gated_page, hash_):
    """The first-time setup is the satellite's: on calictl ``#setup`` lands on Home and sends no ``/api/setup``."""
    with error_gated_page(base_url + "/" + hash_) as pg:
        seen = []
        pg.on("request", lambda r: seen.append(r.url))
        pg.reload()
        expect(pg.locator("#title")).to_have_text("Open California")
        pg.wait_for_timeout(1500)
        assert not [u for u in seen if "/api/setup" in u]


def test_heater_start_confirm_only_on_a_real_start(fresh_url, error_gated_page):
    """#514: the fuel-burner confirm fires only for a START (Immediate heating ON); level, run time,
    start time and OFF write with no dialog (ui/screens/air-heater.yaml). The level slider clamps the
    mock's off-scale HeatingLevel 0 to its min and reads "—", never "0"."""
    with error_gated_page(fresh_url) as pg:
        msgs = []

        def on_dialog(d):
            msgs.append(d.message)
            d.accept()

        pg.on("dialog", on_dialog)
        pg.get_by_text("Air heater", exact=True).first.click()
        assert _state(fresh_url, pg)["airheater"]["level"] == 0  # the mock's off-scale seed
        lvl = (
            pg.locator(".row")
            .filter(has=pg.locator('input[type="range"]'))
            .filter(has_text="Heating temperature")
        )
        expect(lvl.locator('input[type="range"]')).to_have_value("1")
        expect(lvl.locator(".sval")).to_have_text("—")
        expect(pg.get_by_text("Level 0")).to_have_count(0)

        lvl.locator('input[type="range"]').fill("3")
        _poll(pg, fresh_url, lambda st: st["airheater"]["level"] == 3, "level 3")
        rt = pg.locator(".row").filter(has=pg.locator('input[type="range"]')).filter(has_text="Run time")
        rt.locator('input[type="range"]').fill("30")
        _poll(pg, fresh_url, lambda st: st["airheater"]["running_time"] == 30, "run time 30")
        pg.locator('input[type="time"]').fill("07:30")
        _poll(pg, fresh_url, lambda st: st["airheater"]["timer_hour"] == 7, "start time 07:30")
        assert msgs == []  # no write so far starts the burner

        power = pg.get_by_role("switch", name="Immediate heating")
        power.click()
        _poll(pg, fresh_url, lambda st: st["airheater"]["normal"] is True, "heater on")
        assert (
            len(msgs) == 1
            and "burns fuel" in msgs[0]
            and "{w}" not in msgs[0]
            and "power" not in msgs[0]
            and "verified" not in msgs[0]  # G5: plain words, no "not live-verified" scare
        )
        expect(power).to_have_attribute("aria-checked", "true", timeout=15000)
        power.click()
        _poll(pg, fresh_url, lambda st: st["airheater"]["normal"] is False, "heater off")
        assert len(msgs) == 1  # OFF asks nothing


def test_tile_grid_reflows_to_one_column_for_large_text(base_url, error_gated_page):
    """Dynamic Type: at phone width the tiles sit in two columns; with large accessibility text
    (root font at 200 %) the grid drops to one column and nothing overflows the page width."""

    def columns(pg):
        return pg.evaluate(
            "getComputedStyle(document.querySelector('.tilegrid')).gridTemplateColumns.split(' ').length"
        )

    with error_gated_page(base_url, viewport={"width": 390, "height": 844}) as pg:
        expect(pg.locator(".tilegrid .tile").first).to_be_visible()
        assert columns(pg) == 2
        for size in ("200%", "310%"):  # 310 % ~ iOS's largest accessibility size
            pg.evaluate("s => { document.documentElement.style.fontSize = s; }", size)
            assert columns(pg) == 1, size
            wide = pg.evaluate(
                "() => { const w = document.documentElement.clientWidth;"
                " return [...document.querySelectorAll('body *')]"
                ".filter(e => e.getBoundingClientRect().right > w + 0.5).map(e => e.id || e.className); }"
            )
            assert not wide, (size, wide)


def test_controls_have_44px_targets_and_the_session_pill_does_not_stretch(page):
    """Apple HIG 44 pt floors on the Cooler screen (switch hit band, <select>, segment and action
    buttons); the session pill hugs its text in light-mode AA green instead of spanning #app."""
    pill = page.locator(".session-pill")
    expect(pill).to_have_class(re.compile(r"\bok\b"), timeout=20000)
    assert pill.evaluate(
        "p => p.getBoundingClientRect().width < document.getElementById('app').clientWidth / 2"
    )
    assert pill.evaluate("p => getComputedStyle(p).color") == "rgb(30, 122, 67)"  # --ok-text
    page.get_by_text("Cooler", exact=True).first.click()
    sw = page.get_by_role("switch", name="Refrigerator box")
    box = sw.bounding_box()
    assert box
    cx, cy = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    for dy in (-21, 21):  # the ::before band reaches 22 px above and below the centre
        assert page.evaluate(
            "([x, y]) => document.elementFromPoint(x, y).classList.contains('switch')", [cx, cy + dy]
        )
    for sel, screen in ((".row select", None), (".seg", None), (".btnrow .btn", "Roof")):
        if screen:
            page.goto(page.url.split("#")[0])
            page.get_by_text(screen, exact=True).first.click()
        loc = page.locator(sel)
        expect(loc.first).to_be_visible()
        for i in range(loc.count()):
            h = loc.nth(i).bounding_box()
            assert h and h["height"] >= 44, (sel, i, h)


def test_reduced_motion_calms_transitions(base_url, error_gated_page):
    """prefers-reduced-motion: switch transitions stop; the spinner keeps turning, only slower."""
    with error_gated_page(base_url, reduced_motion="reduce") as pg:
        pg.get_by_text("Cooler", exact=True).first.click()
        sw = pg.locator(".switch").first
        expect(sw).to_be_visible()
        assert sw.evaluate("s => getComputedStyle(s).transitionDuration") == "0s"
        assert pg.evaluate(
            "() => { const s = document.createElement('div'); s.className = 'spinner'; document.body.append(s);"
            " const c = getComputedStyle(s); return [c.animationName, c.animationDuration]; }"
        ) == ["spin", "2s"]
