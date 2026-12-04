"""The Sensors box of the shared UI's Satellite-settings screen (R_FW_SENSORS; ported from the old
/device page's box, deleted in U2) against the ESP stub's stateful ``/api/sensors``:
add (default name, own name, a second of a type, a key type), the client-side name check, the
in-page Remove confirmation, rename, and the 10 s poll leaving an open step alone. EN + DE where
text is asserted; every test fails on an uncaught page error (``error_gated_page``).

.. test:: Satellite settings' Sensors box: add / remove / rename against the stub (EN + DE)
   :id: T_UI_SAT_SENSORS
   :links: R_FW_SENSORS
"""

import contextlib
import json
import re
from pathlib import Path

import pytest

from tools import ux_gallery

sync_api = pytest.importorskip("playwright.sync_api")
expect = sync_api.expect
try:
    with sync_api.sync_playwright() as _p:
        _p.chromium.launch().close()
except Exception as _e:  # noqa: BLE001 — any launch failure (missing executable, deps) -> skip
    pytest.skip("Playwright chromium browser not installed: %s" % _e, allow_module_level=True)

_DE_SRC = (Path(__file__).resolve().parents[2] / "calictl/webui/strings.de.js").read_text(encoding="utf-8")
DE = {
    json.loads('"%s"' % k): json.loads('"%s"' % v)
    for k, v in re.findall(r'^\s*"((?:[^"\\]|\\.)*)":\s*"((?:[^"\\]|\\.)*)",?\s*(?://.*)?$', _DE_SRC, re.M)
}
LOCALES = [("en-US", "en"), ("de-DE", "de")]
GOVEE_A = {
    "id": 0x2001,
    "type": "govee",
    "model": "GVH5074_0001",
    "rssi": -61,
    "value": {"temp_c": 4.1, "humidity": 80.5, "battery": 90},  # the last advert, decoded (sensors.c)
}
GOVEE_B = {"id": 0x2003, "type": "govee", "model": "GVH5074_0002", "rssi": -66}  # an older firmware: no value
MPPT = {"id": 0x2005, "type": "victron_mppt", "model": "SmartSolar", "rssi": -72, "value": None}
POLL = "() => sensFetch()"  # the 10 s poll's fetch + render, now


@pytest.fixture
def stub():
    """Satellite mode, nothing configured yet, two Govees and a solar charger in range."""
    with ux_gallery.EspStub("satellite") as s:
        sens = s.fixtures["satellite"]["/api/sensors"]
        sens["configured"], sens["seen"] = [], [dict(GOVEE_A), dict(GOVEE_B), dict(MPPT)]
        yield s


def _open(error_gated_page, stub, lang):
    return error_gated_page(stub.base + "/#satsettings", locale="de-DE" if lang == "de" else "en-US")


@contextlib.contextmanager
def _open_400(stub, lang):
    """Like ``error_gated_page``, but the firmware's own 400 answers are expected: Chromium logs each
    as a console.error ("Failed to load resource"), so only those are let through."""
    with sync_api.sync_playwright() as p:
        browser = p.chromium.launch()
        pg = browser.new_page(locale="de-DE" if lang == "de" else "en-US")
        errors = []
        pg.on("pageerror", lambda e: errors.append("pageerror: %s" % e))
        pg.on(
            "console",
            lambda m: errors.append(m.text) if m.type == "error" and "status of 400" not in m.text else None,
        )
        pg.goto(stub.base + "/#satsettings")
        expect(pg.locator("#sens")).to_be_visible()
        try:
            yield pg
        finally:
            browser.close()
        assert not errors, errors


def tr(en, lang, **kw):
    """The UI's text for ``en`` in ``lang`` (strings.de.js), ``{name}`` filled from ``kw``."""
    s = DE[en] if lang == "de" else en
    for k, v in kw.items():
        s = s.replace("{%s}" % k, v)
    return s


def _seen_row(pg, model):
    return pg.locator("#sens-seen .row", has_text=model)


def _cfg_row(pg, alias):
    return pg.locator("#sens-cfg .row", has_text=" · %s · " % alias)


def _add(pg, lang, model, name=None, key=None):
    row = _seen_row(pg, model)
    row.get_by_role("button", name=tr("Add", lang)).click()
    if name is not None:
        row.get_by_role("textbox", name=tr("Name (a–z, 0–9, -, _)", lang)).fill(name)
    if key is not None:
        row.get_by_role("textbox", name=tr("Encryption key (32 hex digits)", lang)).fill(key)
    row.get_by_role("button", name=tr("Add", lang)).click()
    return row


def _key():
    return bytes(range(0x00, 0x100, 0x11)).hex()  # 32 hex digits, built at runtime (gitleaks)


@pytest.mark.parametrize("locale,lang", LOCALES)
def test_add_without_a_name_takes_the_types_default(stub, error_gated_page, locale, lang):
    with _open(error_gated_page, stub, lang) as pg:
        row = _seen_row(pg, "GVH5074_0001")
        row.get_by_role("button", name=tr("Add", lang)).click()
        name = row.get_by_role("textbox", name=tr("Name (a–z, 0–9, -, _)", lang))
        expect(name).to_have_attribute("placeholder", "govee")  # optional: the default shows
        row.get_by_role("button", name=tr("Add", lang)).click()
        expect(_cfg_row(pg, "govee")).to_contain_text(tr("Thermo-hygrometer (Govee)", lang))
        assert stub.sensor_posts == [{"add": GOVEE_A["id"]}]


@pytest.mark.parametrize("locale,lang", LOCALES)
def test_add_with_a_name(stub, error_gated_page, locale, lang):
    with _open(error_gated_page, stub, lang) as pg:
        _add(pg, lang, "GVH5074_0001", name="Innen")  # lowercased, as the firmware wants it
        expect(_cfg_row(pg, "innen")).to_be_visible()
        assert stub.sensor_posts == [{"add": GOVEE_A["id"], "alias": "innen"}]


DISPLAY = "Display name (optional, max. 24 bytes)"


@pytest.mark.parametrize("locale,lang", LOCALES)
def test_add_with_a_display_name(stub, error_gated_page, locale, lang):
    """The display name (any text: umlauts, spaces) goes with the alias; the row shows it first.

    .. test:: Satellite settings' Sensors box: a display name on add and rename, checked on the page
       :id: T_UI_SAT_SENSORS_NAME
       :links: R_FW_SENSORS
    """
    with _open(error_gated_page, stub, lang) as pg:
        row = _seen_row(pg, "GVH5074_0001")
        row.get_by_role("button", name=tr("Add", lang)).click()
        row.get_by_role("textbox", name=tr("Name (a–z, 0–9, -, _)", lang)).fill("kuehlschrank")
        row.get_by_role("textbox", name=tr(DISPLAY, lang)).fill("  Kühlschrank ")
        row.get_by_role("button", name=tr("Add", lang)).click()
        expect(pg.locator("#sens-cfg .row", has_text=" · Kühlschrank (kuehlschrank) · ")).to_be_visible()
        assert stub.sensor_posts == [{"add": GOVEE_A["id"], "alias": "kuehlschrank", "name": "Kühlschrank"}]


@pytest.mark.parametrize("locale,lang", LOCALES)
def test_rename_sets_and_clears_the_display_name(stub, error_gated_page, locale, lang):
    _configured(stub, (GOVEE_A, "innen", GOVEE_VALUE))
    with _open(error_gated_page, stub, lang) as pg:
        _cfg_row(pg, "innen").get_by_role("button", name=tr("Rename", lang)).click()
        row = pg.locator("#sens-cfg .row").first
        row.get_by_role("textbox", name=tr(DISPLAY, lang)).fill("Innen links")
        row.get_by_role("button", name=tr("Save", lang)).click()
        row = pg.locator("#sens-cfg .row", has_text=" · Innen links (innen) · ")
        expect(row).to_be_visible()
        row.get_by_role("button", name=tr("Rename", lang)).click()
        d = row.get_by_role("textbox", name=tr(DISPLAY, lang))
        expect(d).to_have_value("Innen links")
        d.fill("")
        row.get_by_role("button", name=tr("Save", lang)).click()
        expect(_cfg_row(pg, "innen")).to_be_visible()
        assert stub.sensor_posts == [
            {"id": GOVEE_A["id"], "alias": "innen", "name": "Innen links"},
            {"id": GOVEE_A["id"], "alias": "innen", "name": ""},
        ]


@pytest.mark.parametrize("bad", ["Ä" * 13, "Kühlschrank hinten links"])  # 26 and 25 bytes
@pytest.mark.parametrize("locale,lang", LOCALES)
def test_a_too_long_display_name_is_refused_before_posting(stub, error_gated_page, locale, lang, bad):
    with _open(error_gated_page, stub, lang) as pg:
        row = _seen_row(pg, "GVH5074_0001")
        row.get_by_role("button", name=tr("Add", lang)).click()
        row.get_by_role("textbox", name=tr(DISPLAY, lang)).fill(bad)
        row.get_by_role("button", name=tr("Add", lang)).click()
        expect(pg.locator("#sens-msg")).to_have_text(
            tr("Display name too long (max. 24 bytes; ä, ö, ü count as 2)", lang)
        )
        assert stub.sensor_posts == []


def test_a_second_sensor_of_a_type_needs_a_name(stub, error_gated_page):
    with _open(error_gated_page, stub, "en") as pg:
        _add(pg, "en", "GVH5074_0001")
        expect(_cfg_row(pg, "govee")).to_be_visible()
        _add(pg, "en", "GVH5074_0002")  # no name: refused on the page, nothing posted
        expect(pg.locator("#sens-msg")).to_have_text("Use a–z, 0–9, - or _ (max. 16)")  # a name is needed
        assert len(stub.sensor_posts) == 1
        _add(pg, "en", "GVH5074_0002", name="aussen")
        expect(_cfg_row(pg, "aussen")).to_be_visible()
        expect(pg.locator("#sens-msg")).to_have_text("")


@pytest.mark.parametrize("bad", ["mein sensor", "a" * 17, "küche"])
@pytest.mark.parametrize("locale,lang", LOCALES)
def test_an_invalid_name_is_refused_before_posting(stub, error_gated_page, locale, lang, bad):
    with _open(error_gated_page, stub, lang) as pg:
        row = _add(pg, lang, "GVH5074_0001", name=bad)
        expect(pg.locator("#sens-msg")).to_have_text(tr("Use a–z, 0–9, - or _ (max. 16)", lang))
        expect(
            row.get_by_role("textbox", name=tr("Name (a–z, 0–9, -, _)", lang))
        ).to_be_visible()  # the form stays open to fix it
        assert stub.sensor_posts == []


@pytest.mark.parametrize("locale,lang", LOCALES)
def test_a_taken_name_shows_the_firmwares_error(stub, locale, lang):
    with _open_400(stub, lang) as pg:
        _add(pg, lang, "GVH5074_0001", name="innen")
        expect(_cfg_row(pg, "innen")).to_be_visible()
        row = _add(pg, lang, "GVH5074_0002", name="innen")
        expect(pg.locator("#sens-msg")).to_have_text(tr("Name already used", lang))
        expect(row.get_by_role("textbox", name=tr("Name (a–z, 0–9, -, _)", lang))).to_have_value("innen")
        assert len(stub.sensor_posts) == 2


@pytest.mark.parametrize("locale,lang", LOCALES)
def test_a_victron_needs_its_key(stub, locale, lang):
    with _open_400(stub, lang) as pg:
        _add(pg, lang, "SmartSolar", key="12ab")
        expect(pg.locator("#sens-msg")).to_have_text(tr("Key must be 32 hex digits", lang))
        assert stub.sensor_posts == [{"add": MPPT["id"], "key": "12ab"}]
        _add(pg, lang, "SmartSolar", name="solar", key=_key())
        expect(_cfg_row(pg, "solar")).to_contain_text(tr("Solar charger (Victron)", lang))
        expect(pg.locator("#sens-msg")).to_have_text("")


def test_cancel_closes_the_add_form(stub, error_gated_page):
    with _open(error_gated_page, stub, "en") as pg:
        row = _seen_row(pg, "GVH5074_0001")
        row.get_by_role("button", name="Add").click()
        row.get_by_role("button", name="Cancel").click()
        expect(row.get_by_role("textbox")).to_have_count(0)
        expect(row.get_by_role("button", name="Add")).to_be_visible()
        assert stub.sensor_posts == []


def _configured(stub, *rows):
    sens = stub.fixtures["satellite"]["/api/sensors"]
    sens["configured"] = [
        {
            "id": r["id"],
            "type": r["type"],
            "alias": a,
            "name": "",
            "last_seen_s": 6,
            "value": v,
            "has_key": False,
        }
        for r, a, v in rows
    ]
    sens["seen"] = [s for s in sens["seen"] if s["id"] not in {r["id"] for r, _, _ in rows}]
    stub._sens_model.update((r["id"], r["model"]) for r, _, _ in rows)  # as if added through the page


GOVEE_VALUE = {"temp_c": 16.5, "humidity": 58.6, "battery": 49}


@pytest.mark.parametrize("locale,lang", LOCALES)
def test_remove_asks_in_the_page_and_cancel_keeps_it(stub, error_gated_page, locale, lang):
    _configured(stub, (GOVEE_A, "innen", GOVEE_VALUE))
    with _open(error_gated_page, stub, lang) as pg:
        row = _cfg_row(pg, "innen")
        pg.on("dialog", lambda d: pytest.fail("a native dialog: %s" % d.message))
        row.get_by_role("button", name=tr("Remove", lang)).click()
        expect(row).to_contain_text(tr("Remove {alias}?", lang, alias="innen"))
        row.get_by_role("button", name=tr("Cancel", lang)).click()
        expect(row.get_by_role("button", name=tr("Rename", lang))).to_be_visible()
        expect(row).not_to_contain_text(tr("Remove {alias}?", lang, alias="innen"))
        assert stub.sensor_posts == []


@pytest.mark.parametrize("locale,lang", LOCALES)
def test_remove_confirmed_removes_it_and_the_next_poll_finds_it(stub, error_gated_page, locale, lang):
    _configured(stub, (GOVEE_A, "innen", GOVEE_VALUE))
    with _open(error_gated_page, stub, lang) as pg:
        row = _cfg_row(pg, "innen")
        row.get_by_role("button", name=tr("Remove", lang)).click()
        row.get_by_role("button", name=tr("Remove", lang)).click()  # the confirm button
        expect(pg.locator("#sens-cfg .row")).to_have_count(0)
        assert stub.sensor_posts == [{"remove": GOVEE_A["id"]}]
        pg.evaluate(POLL)
        expect(_seen_row(pg, "GVH5074_0001")).to_be_visible()


@pytest.mark.parametrize("locale,lang", LOCALES)
def test_rename(stub, error_gated_page, locale, lang):
    _configured(stub, (GOVEE_A, "govee", GOVEE_VALUE))
    with _open(error_gated_page, stub, lang) as pg:
        row = _cfg_row(pg, "govee")
        row.get_by_role("button", name=tr("Rename", lang)).click()
        name = row.get_by_role("textbox", name=tr("Name (a–z, 0–9, -, _)", lang))
        expect(name).to_have_value("govee")
        name.fill("kueche")
        row.get_by_role("button", name=tr("Save", lang)).click()
        expect(_cfg_row(pg, "kueche")).to_be_visible()
        assert stub.sensor_posts == [{"id": GOVEE_A["id"], "alias": "kueche"}]


def test_configured_rows_read_as_type_name_values_age(stub, error_gated_page):
    _configured(stub, (GOVEE_A, "innen", GOVEE_VALUE))
    with _open(error_gated_page, stub, "en") as pg:
        row = _cfg_row(pg, "innen")
        expect(row).to_contain_text(
            # the sensor's own battery carries 🔋, so it never reads like the humidity
            "Thermo-hygrometer (Govee) · innen · 16.5\u00a0°C · 58.6\u00a0% · 🔋\u00a049\u00a0% · 6 s"
        )


def test_a_zero_battery_still_shows_in_the_configured_row(stub, error_gated_page):
    """0 is a reading, not a missing one: the flattest battery must not drop out of the row."""
    _configured(stub, (GOVEE_A, "innen", {**GOVEE_VALUE, "battery": 0}))
    with _open(error_gated_page, stub, "en") as pg:
        expect(_cfg_row(pg, "innen")).to_contain_text("🔋\u00a00\u00a0%")


@pytest.mark.parametrize("step", ["remove", "rename", "add"])
def test_the_poll_leaves_an_open_step_alone(stub, error_gated_page, step):
    _configured(stub, (GOVEE_A, "innen", GOVEE_VALUE))
    with _open(error_gated_page, stub, "en") as pg:
        if step == "add":
            row = _seen_row(pg, "GVH5074_0002")
            row.get_by_role("button", name="Add").click()
            row.get_by_role("textbox", name="Name (a–z, 0–9, -, _)").fill("aussen")
        else:
            row = _cfg_row(pg, "innen")
            row.get_by_role(
                "button", name={"add": "Add", "remove": "Remove", "rename": "Rename"}[step]
            ).click()
        before = row.inner_text()
        pg.evaluate(POLL)
        pg.evaluate(POLL)
        assert row.inner_text() == before
        if step == "add":
            expect(row.get_by_role("textbox", name="Name (a–z, 0–9, -, _)")).to_have_value("aussen")


def test_the_key_field_shows_what_is_typed(stub, error_gated_page):
    """A 32-hex key copied by hand: visible (no password field), no autofill or spell-check."""
    with _open(error_gated_page, stub, "en") as pg:
        row = _seen_row(pg, "SmartSolar")
        row.get_by_role("button", name="Add").click()
        key = row.get_by_role("textbox", name="Encryption key (32 hex digits)")
        expect(key).to_have_js_property("type", "text")
        expect(key).to_have_attribute("autocomplete", "off")
        expect(key).to_have_attribute("spellcheck", "false")


@pytest.mark.parametrize("step", ["add", "remove"])
def test_a_double_tap_on_ok_posts_once_and_shows_no_error(stub, error_gated_page, step):
    _configured(stub, (GOVEE_A, "innen", GOVEE_VALUE))
    with _open(error_gated_page, stub, "en") as pg:
        if step == "add":
            row = _seen_row(pg, "GVH5074_0002")
            row.get_by_role("button", name="Add").click()
            row.get_by_role("textbox", name="Name (a–z, 0–9, -, _)").fill("aussen")
            row.get_by_role("button", name="Add").dblclick()
            expect(_cfg_row(pg, "aussen")).to_be_visible()
        else:
            row = _cfg_row(pg, "innen")
            row.get_by_role("button", name="Remove").click()
            row.locator("button.danger").dblclick()
            expect(pg.locator("#sens-cfg .row")).to_have_count(0)
        pg.wait_for_timeout(300)  # a second answer would land by now
        assert len(stub.sensor_posts) == 1, stub.sensor_posts
        expect(pg.locator("#sens-msg")).to_have_text("")


@pytest.mark.parametrize("step", ["add", "rename", "remove"])
def test_an_opened_step_takes_the_focus(stub, error_gated_page, step):
    """The tapped button is gone: focus moves to the name field (Cancel for the remove question)."""
    _configured(stub, (GOVEE_A, "innen", GOVEE_VALUE))
    with _open(error_gated_page, stub, "en") as pg:
        row = _seen_row(pg, "GVH5074_0002") if step == "add" else _cfg_row(pg, "innen")
        row.get_by_role("button", name={"add": "Add", "remove": "Remove", "rename": "Rename"}[step]).click()
        target = (
            row.get_by_role("button", name="Cancel")
            if step == "remove"
            else row.get_by_role("textbox", name="Name (a–z, 0–9, -, _)")
        )
        expect(target).to_be_focused()


def test_an_error_is_announced_and_scrolled_into_view(stub, error_gated_page):
    with error_gated_page(stub.base + "/#satsettings", viewport={"width": 390, "height": 400}) as pg:
        msg = pg.locator("#sens-msg")
        expect(msg).to_have_attribute("aria-live", "polite")
        _add(pg, "en", "GVH5074_0001", name="mein sensor")  # the click scrolled its row into view
        expect(msg).to_have_text("Use a–z, 0–9, - or _ (max. 16)")
        expect(msg).to_be_in_viewport()


@pytest.mark.parametrize("locale,lang", LOCALES)
def test_an_empty_scan_under_configured_sensors_says_no_other_ones(stub, error_gated_page, locale, lang):
    """Live check 2026-10-15: "No sensors found yet" under a configured sensor read as a contradiction.
    With one configured the empty scan says no OTHER sensors are nearby; with none, the original text."""
    _configured(stub, (GOVEE_A, "innen", GOVEE_VALUE))
    stub.fixtures["satellite"]["/api/sensors"]["seen"] = []
    with _open(error_gated_page, stub, lang) as pg:
        expect(_cfg_row(pg, "innen")).to_be_visible()
        expect(pg.locator("#sens-seen")).to_have_text(
            tr("No other sensors nearby (the scan runs every minute).", lang)
        )
        stub.fixtures["satellite"]["/api/sensors"]["configured"] = []
        pg.evaluate(POLL)
        expect(pg.locator("#sens-seen")).to_have_text(
            tr("No sensors found yet (the scan runs every minute).", lang)
        )


def test_the_name_placeholder_is_the_type_id(stub, error_gated_page):
    """The firmware names an unnamed sensor after its type id: the Add form's placeholder says so
    (no per-type alias table in the UI)."""
    with _open(error_gated_page, stub, "en") as pg:
        row = _seen_row(pg, "SmartSolar")
        row.get_by_role("button", name="Add").click()
        expect(row.get_by_role("textbox", name=tr("Name (a–z, 0–9, -, _)", "en"))).to_have_attribute(
            "placeholder", "victron_mppt"
        )


def test_a_sensor_key_never_reaches_a_beacon(stub, error_gated_page):
    """The Victron key goes to /api/sensors only: with the usage switch on, a flushed beacon carries the
    screen views but never the key (ported from the old /device page's test, U2).

    .. test:: A sensor key never appears in a usage beacon
       :id: T_UX_NO_SECRETS_SENSOR
       :links: R_UX_TELEMETRY
    """
    with _open(error_gated_page, stub, "en") as pg:
        pg.wait_for_function("() => !!(STATE._meta && STATE._meta.ux)")
        _add(pg, "en", "SmartSolar", name="solar", key=_key())
        expect(_cfg_row(pg, "solar")).to_be_visible()
        pg.evaluate("dispatchEvent(new PageTransitionEvent('pagehide'))")
        for _ in range(50):
            if stub.ux_beacons:
                break
            pg.wait_for_timeout(100)
    assert stub.ux_beacons, "no beacon reached the stub"
    assert stub.sensor_posts[-1]["key"] == _key()
    assert _key() not in json.dumps(stub.ux_beacons)


@pytest.mark.parametrize("locale,lang", LOCALES)
def test_seen_rows_show_the_reading_and_the_distance(stub, error_gated_page, locale, lang):
    """G1: a seen sensor shows its live reading and near/far, so the owner tells "the one at 4 °C" apart; a key
    type says it needs its key. G2: the name and key fields never autocorrect ("Solar" became "Dollar")."""
    with _open(error_gated_page, stub, lang) as pg:
        a = _seen_row(pg, "GVH5074_0001")
        expect(a).to_contain_text("4.1 °C · 80.5 % · 🔋 90 % · " + tr("near", lang) + " (-61 dBm)")
        expect(_seen_row(pg, "GVH5074_0002")).to_contain_text(
            "GVH5074_0002 · %s (-66 dBm)" % tr("near", lang)
        )
        m = _seen_row(pg, "SmartSolar")
        expect(m).to_contain_text("%s · %s (-72 dBm)" % (tr("needs its key", lang), tr("far", lang)))
        m.get_by_role("button", name=tr("Add", lang)).click()
        for name in ("Name (a–z, 0–9, -, _)", "Encryption key (32 hex digits)"):
            box = m.get_by_role("textbox", name=tr(name, lang))
            for attr, v in (
                ("autocomplete", "off"),
                ("autocorrect", "off"),
                ("autocapitalize", "none"),
                ("spellcheck", "false"),
            ):
                expect(box).to_have_attribute(attr, v)
