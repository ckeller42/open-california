"""cali_sdlog: the SD log's portable core — record format, 1 MB segments, seq recovery, the bounded queue.

``firmware/components/cali_core/sdlog.c`` driven through ``test/sdlog_cli.c`` against a temp
directory (the ESP's card is FATFS behind the same stdio/dirent calls); the session and the
owner->SD queue are faked there. Mount, card power and the SD task (``components/cali_sdcard``) are
ESP-only.

.. test:: SD log records, segments, seq recovery after a cut line, drop counting, device.sd
   :id: T_FW_SD_LOG
   :links: R_FW_SD_LOG
"""

import json
import re
import shutil
import subprocess
import zlib
from datetime import UTC, datetime
from pathlib import Path

import pytest

from calictl import trace

ROOT = Path(__file__).resolve().parents[2]
CORE = ROOT / "firmware" / "components" / "cali_core"
PLATFORM = ROOT / "firmware" / "components" / "platform"
SEGMENT = 1024 * 1024
NOTIFY, READ, UP, DOWN = 0, 1, 2, 3  # cali_session.h CALI_SESSION_IO_*
ENERGY = "00d0400a0b0c0d0e"


@pytest.fixture(scope="module")
def cli(tmp_path_factory):
    cc = shutil.which("cc") or pytest.skip("no C compiler")
    out = tmp_path_factory.mktemp("sdlog") / "sdlog_cli"
    subprocess.run(
        [
            cc,
            "-std=c99",
            "-Wall",
            "-Wextra",
            "-Werror",
            "-I",
            str(CORE / "include"),
            "-I",
            str(PLATFORM / "include"),
            "-I",
            str(ROOT / "csrc"),
            str(CORE / "sdlog.c"),
            str(CORE / "time.c"),
            str(CORE / "json.c"),
            str(ROOT / "csrc" / "codec.c"),
            str(PLATFORM / "host" / "platform_host.c"),
            str(CORE / "test" / "sdlog_cli.c"),
            "-o",
            str(out),
        ],
        check=True,
    )
    return out


@pytest.fixture
def dirs(tmp_path):
    (tmp_path / "kv").mkdir()
    return tmp_path / "kv", tmp_path / "log"


def run(cli, kv, *lines):
    out = subprocess.run(
        [str(cli), str(kv)], input="\n".join(lines) + "\n", capture_output=True, text=True, check=True
    )
    assert not [ln for ln in out.stdout.splitlines() if ln.startswith("ERR")], out.stdout
    return out.stdout.splitlines()


def records(log):
    """Every record of every segment, oldest segment first, through calictl's own trace reader."""
    out = []
    for seg in sorted(log.glob("*.jsonl"), key=lambda p: int(p.stem)):
        out += list(trace.read_events(seg))
    return out


def sd(out):
    return [json.loads(ln[5:])["sd"] for ln in out if ln.startswith("JSON ")][-1]


def logging_session(log, *lines):
    return ("boot", "init", "card ok 30400 28800", "open %s" % log, *lines, "drain", "close")


def test_records_have_the_trace_shape_plus_the_stamps(cli, dirs):
    kv, log = dirs
    run(
        cli,
        kv,
        *logging_session(
            log,
            "io %d 0 " % UP,
            "io %d 1602 %s" % (NOTIFY, ENERGY),
            "io %d 1302 0102" % READ,
            "io %d beef 01" % NOTIFY,
            "io %d 0 " % DOWN,
        ),
    )
    recs = records(log)
    assert [r["ev"] for r in recs] == ["connect", "notify", "read", "notify", "disconnect"]
    assert [r["seq"] for r in recs] == [1, 2, 3, 4, 5]
    assert {r["boot"] for r in recs} == {1}
    assert all(r["ts"] is None and r["tsrc"] is None and isinstance(r["up"], int) for r in recs)
    assert recs[0] == {k: recs[0][k] for k in ("seq", "boot", "up", "ts", "tsrc")} | {
        "ev": "connect",
        "addr": None,
    }
    assert recs[1] | {"up": 0} == {
        "seq": 2,
        "boot": 1,
        "up": 0,
        "ts": None,
        "tsrc": None,
        "ev": "notify",
        "char": "1602",
        "fn": "energy",
        "hex": ENERGY,
    }
    assert recs[2]["fn"] == "water" and recs[2]["hex"] == "0102"
    assert recs[3]["fn"] is None  # a char outside CODEC_CHARS: logged, unnamed
    reopened = sd(run(cli, kv, "card ok 1 1", "open %s" % log, "json"))
    assert (log / "1.jsonl").exists() and reopened["last_seq"] == 5


def test_a_1004_frame_is_stamped_by_its_own_unit_clock(cli, dirs):
    kv, log = dirs
    frame = "80" + bytes([126, 9, 11, 14, 30, 5, 0, 0, 0, 0]).hex()  # 2026-10-11 14:30:05 CEST
    run(
        cli,
        kv,
        *logging_session(
            log, "io %d 1302 01" % NOTIFY, "io %d 1004 %s" % (NOTIFY, frame), "io %d 1302 01" % NOTIFY
        ),
    )
    recs = records(log)
    assert [r["tsrc"] for r in recs] == [None, "unit", "unit"]
    want = datetime(2026, 10, 11, 12, 30, 5, tzinfo=UTC).timestamp() * 1000
    assert 0 <= recs[1]["ts"] - want < 200 and recs[1]["fn"] == "vehicle"


def test_segments_roll_at_1_mb_and_seq_runs_on(cli, dirs):
    kv, log = dirs
    out = run(cli, kv, "boot", "open %s" % log, "fill 9000", "close")
    assert out[-1] == "ROLLED 1"
    segs = sorted(log.glob("*.jsonl"), key=lambda p: int(p.stem))
    assert len(segs) == 2 and segs[0].name == "1.jsonl"
    assert SEGMENT - 200 < segs[0].stat().st_size <= SEGMENT
    assert segs[1].name == "%d.jsonl" % (len(segs[0].read_text().splitlines()) + 1)
    assert [r["seq"] for r in records(log)] == list(range(1, 9001))


def test_seq_resumes_after_a_power_cut_mid_record(cli, dirs):
    """A record cut by a power loss is truncated away; the next boot continues the seq without a gap."""
    kv, log = dirs
    run(cli, kv, "boot", "open %s" % log, "fill 10", "close")
    seg = log / "1.jsonl"
    whole = seg.read_bytes()
    seg.write_bytes(whole + b'{"seq":11,"boot":1,"up":10')  # the cut line
    out = run(cli, kv, "boot", "open %s" % log, "fill 2", "close")
    assert "OPEN 0 NEXT 11" in out and any("ends in a cut record" in ln for ln in out)
    recs = records(log)  # every line parses again
    assert [r["seq"] for r in recs] == list(range(1, 13))
    assert [r["boot"] for r in recs[-2:]] == [2, 2] and seg.read_bytes().startswith(whole)


def test_an_empty_newest_segment_names_the_next_seq(cli, dirs):
    """Power lost right after a roll: the new segment exists but is empty — its name is the next seq."""
    kv, log = dirs
    run(cli, kv, "open %s" % log, "fill 3", "close")
    (log / "4.jsonl").write_bytes(b"")
    out = run(cli, kv, "open %s" % log, "fill 1", "close")
    assert "OPEN 0 NEXT 4" in out and [r["seq"] for r in records(log)] == [1, 2, 3, 4]


def test_a_fresh_card_starts_at_seq_1_and_unrelated_files_are_ignored(cli, dirs):
    kv, log = dirs
    log.mkdir()
    (log / "notes.txt").write_text("x")
    (log / "0.jsonl").write_text("x")
    assert "OPEN 0 NEXT 1" in run(cli, kv, "open %s" % log)


def test_delete_oldest_never_touches_the_open_segment(cli, dirs):
    kv, log = dirs
    log.mkdir()
    for first in (1, 100, 200):
        (log / ("%d.jsonl" % first)).write_text('{"seq":%d,"boot":1}\n' % first)
    out = run(cli, kv, "open %s" % log, "deloldest", "deloldest", "deloldest", "close")
    assert [ln for ln in out if ln.startswith("DEL")] == ["DEL 0", "DEL 0", "DEL -1"]
    assert sorted(p.name for p in log.iterdir()) == ["200.jsonl"]


def test_full_queue_drops_and_counts_and_no_card_queues_nothing(cli, dirs):
    kv, log = dirs
    notify = "io %d 1602 %s" % (NOTIFY, ENERGY)
    out = run(
        cli, kv, "init 2", "json", notify, "card ok 30400 28800", notify, notify, notify, "queued", "json"
    )
    assert "QUEUED 2" in out
    assert sd(out) == {"state": "ok", "total_mb": 30400, "free_mb": 28800, "last_seq": None, "dropped": 1}
    out = run(cli, kv, "init", "card absent 0 0", notify, "queued", "json")
    assert "QUEUED 0" in out
    assert sd(out) == {"state": "absent", "total_mb": None, "free_mb": None, "last_seq": None, "dropped": 0}
    assert sd(run(cli, kv, "init none", "card error 0 0", notify, "json"))["state"] == "error"


def test_snapshot_every_5_min_only_while_linked(cli, dirs):
    kv, log = dirs
    run(
        cli,
        kv,
        *logging_session(
            log,
            "frame 3 %s" % ENERGY,  # CODEC_CHARS[3] = energy
            "frame 13 0102",  # water
            "tick 1000",  # link down: no snapshot, next due at 301000
            "link 1",
            "tick 300999",
            "tick 301000",
            "tick 400000",
            "tick 601000",
        ),
    )
    recs = records(log)
    assert [(r["ev"], r["fn"]) for r in recs] == [("snap", "energy"), ("snap", "water")] * 2
    assert recs[0]["hex"] == ENERGY


def test_last_seq_is_published_once_fsynced(cli, dirs):
    """device.sd.last_seq is what is on the card: buffered records count only after the fsync."""
    kv, log = dirs
    out = run(cli, kv, "card ok 1 1", "open %s" % log, "fill 3", "json", "sync", "json", "close")
    assert [o["last_seq"] for o in (json.loads(ln[5:])["sd"] for ln in out if ln.startswith("JSON "))] == [
        None,
        3,
    ]


def page(cli, kv, log, since, max_=0, cap=1 << 20, boot=7):
    """One cali_sdlog_page: (records, trailer) through calictl's JSON reader."""
    out = run(cli, kv, "open %s" % log, "page %d %d %d %d" % (since, max_, cap, boot), "close")
    body = out[out.index(next(ln for ln in out if ln.startswith("PAGE"))) + 1 : out.index("END")]
    lines = [json.loads(ln) for ln in body]
    return lines[:-1], lines[-1]


def test_log_page_spans_segments_and_resumes_inside_one(cli, dirs):
    """Pages run across 1 MB segments in seq order; since inside a segment starts right after it;
    max and the buffer bound a page and say more; since past the end is an empty, final page.

    .. test:: /api/log paging over segments, a cut last line and a deleted oldest segment
       :id: T_FW_LOG_API_PAGE
       :links: R_FW_LOG_API
    """
    kv, log = dirs
    run(cli, kv, "boot", "open %s" % log, "fill 9000", "close")
    second = min(int(p.stem) for p in log.glob("*.jsonl") if p.stem != "1")
    recs, tr = page(cli, kv, log, since=second - 3, max_=5)
    assert [r["seq"] for r in recs] == list(range(second - 2, second + 3))  # across the roll
    assert tr == {"next": second + 2, "more": True, "boot": 7, "lost": 0}
    assert all(r["ev"] == "notify" and r["fn"] == "energy" for r in recs)
    recs, tr = page(cli, kv, log, since=100)  # default max 2000
    assert [r["seq"] for r in recs] == list(range(101, 2101)) and tr["more"] is True
    recs, tr = page(cli, kv, log, since=8990)
    assert [r["seq"] for r in recs] == list(range(8991, 9001)) and tr == {
        "next": 9000,
        "more": False,
        "boot": 7,
        "lost": 0,
    }
    recs, tr = page(cli, kv, log, since=9000)
    assert recs == [] and tr == {"next": 9000, "more": False, "boot": 7, "lost": 0}
    recs, tr = page(cli, kv, log, since=0, cap=2000)  # the buffer bounds the page too
    assert 5 <= len(recs) < 20 and tr["more"] is True and tr["next"] == recs[-1]["seq"]


def test_log_page_skips_a_cut_last_line_and_reports_a_deleted_oldest_segment(cli, dirs):
    """Segments 1..99 deleted (90 % full): the page resumes at the oldest one and reports the lost
    seqs; a half-written last line (no '\\n') is never sent. Read without cali_sdlog_open, which
    would truncate the cut line first."""
    kv, log = dirs
    log.mkdir()
    for first in (100, 200):
        (log / ("%d.jsonl" % first)).write_text(
            "".join('{"seq":%d,"boot":1,"ev":"connect","addr":null}\n' % s for s in range(first, first + 3))
        )
    with open(log / "200.jsonl", "a") as f:
        f.write('{"seq":203,"boot":1,"up":1')

    def raw_page(since):
        out = run(cli, kv, "page %d 0 65536 2 %s" % (since, log))
        lines = [json.loads(ln) for ln in out[1 : out.index("END")]]  # out[0] = "PAGE <bytes>"
        return lines[:-1], lines[-1]

    recs, tr = raw_page(50)
    assert [r["seq"] for r in recs] == [100, 101, 102, 200, 201, 202]
    assert tr == {"next": 202, "more": False, "boot": 2, "lost": 49}
    recs, tr = raw_page(101)
    assert [r["seq"] for r in recs] == [102, 200, 201, 202] and tr["lost"] == 0
    recs, tr = raw_page(0)  # seq 1 is the first ever: 1..99 lost
    assert tr["lost"] == 99 and recs[0]["seq"] == 100


def test_esp_ingest_reads_the_c_pager_over_http(cli, dirs, tmp_path, monkeypatch):
    """The contract end to end: segments on "the card", the C pager (cali_sdlog_page) behind a real HTTP
    socket, calictl's http_fetch + ingest paging through them in small pages until more=false.

    .. test:: esp-ingest pages the firmware's real /api/log output
       :id: T_ESP_INGEST_E2E
       :links: R_ESP_INGEST_GAPFILL, R_FW_LOG_API
    """
    import http.server
    import sys
    import threading
    import types
    import urllib.parse

    from calictl import esp_ingest

    kv, log = dirs
    log.mkdir()
    cooler = "0843000000000000"
    lines = [
        '{"seq":%d,"boot":4,"up":%d,"ts":%d,"tsrc":"ntp","ev":"notify","char":"1102","fn":"cooler","hex":"%s"}\n'
        % (s, s * 1000, 1789639000000 + s * 200000, cooler)
        for s in range(1, 8)
    ]
    (log / "1.jsonl").write_text("".join(lines[:4]))
    (log / "5.jsonl").write_text("".join(lines[4:]))

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            out = run(cli, kv, "page %s %s 65536 4 %s" % (q["since"][0], q["max"][0], log))
            body = ("\n".join(out[1 : out.index("END")]) + "\n").encode()
            self.send_response(200)
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):
            pass

    srv = http.server.HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    mod = types.ModuleType("influxdb_client")

    class P:  # a stand-in influxdb_client.Point: the tag/field/time chain
        def __init__(self, m):
            self.tags, self.fields, self.t = {}, {}, None

        def tag(self, k, v):
            self.tags[k] = v
            return self

        def field(self, k, v):
            self.fields[k] = v
            return self

        def time(self, t, prec):
            self.t = t
            return self

    mod.Point, mod.WritePrecision = P, types.SimpleNamespace(MS="ms")
    monkeypatch.setitem(sys.modules, "influxdb_client", mod)
    written = []

    class DB:
        def times(self, lo, hi, source=None):
            return {}

        def write(self, pts):
            written.extend(pts)

    try:
        s = esp_ingest.ingest(
            esp_ingest.http_fetch("http://127.0.0.1:%d" % srv.server_port),
            DB(),
            str(tmp_path / "cur.json"),
            page=3,
        )
    finally:
        srv.shutdown()
    # 200 s apart: each its own 30 s slot, written once the next arrives; the newest waits (thinning)
    assert s["pulled"] == 7 and s["written"] == 6 and s["thinned"] == 0
    assert [p.t for p in written] == [1789639000000 + n * 200000 for n in range(1, 7)]
    assert json.loads((tmp_path / "cur.json").read_text())["seq"] == 7


def test_text_records_carry_their_own_ev_after_the_stamp(cli, dirs):
    """R_FW_DIAG_LOG: a diagnostics body becomes one stamped line in the same stream (seq runs on
    across frame and text records); an overlong body, or one while no card is "ok", is not logged
    (the former counted as dropped).

    .. test:: Diagnostics records share the SD log's stamp, seq and drop counting
       :id: T_FW_DIAG_SDLOG
       :links: R_FW_DIAG_LOG
    """
    kv, log = dirs
    room = (
        int(
            re.search(r"#define CALI_SDLOG_DATA_MAX (\d+)", (CORE / "include" / "cali_sdlog.h").read_text())[
                1
            ]
        )
        - 1
    )
    longest = '"ev":"log","msg":"%s"' % ("x" * (room - len('"ev":"log","msg":""')))
    out = run(
        cli,
        kv,
        *logging_session(
            log,
            "io %d 1602 %s" % (NOTIFY, ENERGY),
            'text "ev":"evt","kind":"boot","reset_reason":"panic"',
            "text " + longest,
            "text " + longest + "x",
            "json",
        ),
    )
    assert out.count("TEXT 0") == 2 and "TEXT -1" in out and sd(out)["dropped"] == 1
    recs = records(log)
    assert [r["seq"] for r in recs] == [1, 2, 3] and recs[1]["boot"] == 1
    assert recs[1] == {k: recs[1][k] for k in ("seq", "boot", "up", "ts", "tsrc")} | {
        "ev": "evt",
        "kind": "boot",
        "reset_reason": "panic",
    }
    assert len(recs[2]["msg"]) == room - len('"ev":"log","msg":""')
    assert "TEXT -1" in run(cli, kv, "init", "card absent 0 0", 'text "ev":"diag"')


# ---- the flash store next to the card (R_FW_FLASH_LOG) ----------------------------------------------


def flog(out):
    return [json.loads(ln[5:])["flog"] for ln in out if ln.startswith("JSON ")][-1]


def test_seq_never_goes_back_when_the_store_changes(cli, dirs):
    """The card goes, the flash store takes over, the card comes back — all in one boot (one process):
    each store opens with seq above every seq written before, so /api/log's since= never goes back.

    .. test:: seq stays monotonic across a change of the active store; device.flog; the gates
       :id: T_FW_FLASH_LOG
       :links: R_FW_FLASH_LOG
    """
    kv, a = dirs
    b = a.parent / "flog"
    out = run(cli, kv, "open %s" % a, "fill 10", "open %s" % b, "fill 1", "open %s" % a, "fill 1", "close")
    assert [ln for ln in out if ln.startswith("OPEN")] == [
        "OPEN 0 NEXT 1",
        "OPEN 0 NEXT 11",
        "OPEN 0 NEXT 12",
    ]
    assert [r["seq"] for r in records(a)] == list(range(1, 11)) + [12]
    assert sorted(p.name for p in b.iterdir()) == ["11.jsonl"]  # named for its first record
    assert [r["seq"] for r in records(b)] == [11]


def page_fetch(cli, kv, log):
    """``esp_ingest``'s ``fetch(since, max)`` over the C pager (cali_sdlog_page) on ``log``."""

    def fetch(since, max_):
        out = run(cli, kv, "page %d %d 65536 9 %s" % (since, max_, log))
        lines = [json.loads(ln) for ln in out[1 : out.index("END")]]
        return lines[:-1], lines[-1]

    return fetch


def pull(fetch, since):
    """Page like esp-ingest does: every record after ``since`` until ``more`` is false."""
    got = []
    while True:
        recs, tr = fetch(since, 7)
        got += [r["seq"] for r in recs]
        since = tr["next"]
        if not tr["more"]:
            return got, since


def test_seq_never_goes_back_across_a_reboot_with_a_store_change(cli, dirs):
    """The card logs, the satellite reboots onto the flash log, logs past the card's seq before buspi
    is back, reboots again and the card returns. Each ``run`` is one boot (the kv dir = NVS survives).
    A single ``since=`` cursor, paged like esp-ingest does, still reaches every record of every store.

    .. test:: seq stays monotonic across reboots with a store change (NVS seq mark)
       :id: T_FW_LOG_SEQ_REBOOT
       :links: R_FW_FLASH_LOG, R_FW_SD_LOG, R_FW_LOG_API
    """
    kv, card = dirs
    flog = card.parent / "flog"
    run(cli, kv, "boot", "open %s" % card, "fill 50", "close")
    got, cursor = pull(page_fetch(cli, kv, card), 0)
    assert got == list(range(1, 51)) and cursor == 50
    # reboot without the card: the flash log must start above the card's seq
    run(cli, kv, "boot", "open %s" % flog, "fill 80", "close")  # passes 50 before the next ingest
    flog_seqs = [r["seq"] for r in records(flog)]
    assert flog_seqs[0] > 50
    got, cursor = pull(page_fetch(cli, kv, flog), cursor)
    assert got == flog_seqs and cursor == flog_seqs[-1]
    # two more reboots, the second with the card back: still above everything written before
    run(cli, kv, "boot", "open %s" % flog, "fill 3", "close")
    run(cli, kv, "boot", "open %s" % card, "fill 4", "close")
    card_new = [r["seq"] for r in records(card)][50:]
    assert len(card_new) == 4 and card_new[0] > [r["seq"] for r in records(flog)][-1]
    got, _ = pull(page_fetch(cli, kv, card), [r["seq"] for r in records(flog)][-1])
    assert got == card_new


def test_a_reboot_on_the_same_store_keeps_seq_without_a_gap(cli, dirs):
    """The NVS mark lifts seq only for a store that is behind it: a plain reboot resumes exactly."""
    kv, log = dirs
    run(cli, kv, "boot", "open %s" % log, "fill 10", "close")
    assert "OPEN 0 NEXT 11" in run(cli, kv, "boot", "open %s" % log, "fill 9000", "close")
    assert "OPEN 0 NEXT 9011" in run(cli, kv, "boot", "open %s" % log)
    assert [r["seq"] for r in records(log)] == list(range(1, 9011))


SEQ_MAX = 0x7FFFFFFF  # cali_sdlog.h CALI_SDLOG_SEQ_MAX
RESERVE = 2 * SEGMENT // 32  # CALI_SDLOG_SEQ_RESERVE


def put_mark(kv, seq):
    """The NVS seq mark as the host kv store keeps it: le32 length, value, le32 zlib CRC32."""
    raw = (4).to_bytes(4, "little") + seq.to_bytes(4, "little")
    (kv / "sdlog_seq.kv").write_bytes(raw + zlib.crc32(raw).to_bytes(4, "little"))


def test_an_implausible_seq_mark_or_record_never_wraps_seq(cli, dirs):
    """A corrupt (or planted) mark, record or segment name near 2^32 is ignored; at the limit the log
    skips records instead of wrapping seq to 0."""
    kv, log = dirs
    put_mark(kv, 0xFFFFFFF0)
    out = run(cli, kv, "open %s" % log, "close")
    assert "OPEN 0 NEXT 1" in out and any("seq mark 4294967280 implausible" in ln for ln in out)
    # a record and a segment above the limit are not ours: recover ignores them (the record is cut)
    log.mkdir(exist_ok=True)
    (log / "1.jsonl").write_text('{"seq":1,"boot":1}\n{"seq":4294967294,"boot":1}\n')
    (log / "4294967290.jsonl").write_text('{"seq":4294967290,"boot":1}\n')
    put_mark(kv, 1)
    out = run(cli, kv, "open %s" % log, "close")
    assert "OPEN 0 NEXT 2" in out and (log / "1.jsonl").read_text() == '{"seq":1,"boot":1}\n'
    # the largest valid mark: seq is exhausted — the store does not open (no segment above the
    # limit, device.sd shows the error), seq never wraps and the mark is never raised past it
    other = log.parent / "other"
    put_mark(kv, SEQ_MAX)
    out = run(cli, kv, "open %s" % other, "close")
    assert "OPEN -1 NEXT %d" % (SEQ_MAX + 1) in out and any("seq exhausted" in ln for ln in out)
    assert not list(other.glob("*.jsonl")) and mark(kv) == SEQ_MAX


def mark(kv):
    """The NVS seq mark (host kv file), or None."""
    f = kv / "sdlog_seq.kv"
    return int.from_bytes(f.read_bytes()[4:8], "little") if f.exists() else None


def test_boots_without_a_record_never_grow_seq_or_the_mark(cli, dirs):
    """A reboot loop (or a power loss before the first sync) writes no record: the mark stays, so
    every such boot opens at the same seq — no jump per boot, no march towards CALI_SDLOG_SEQ_MAX."""
    kv, card = dirs
    flog = card.parent / "flog"
    run(cli, kv, "boot", "open %s" % card, "fill 10", "close")
    assert mark(kv) == 1
    for _ in range(3):  # the same store: exact, no jump
        assert "OPEN 0 NEXT 11" in run(cli, kv, "boot", "open %s" % card, "close")
    assert mark(kv) == 1
    for _ in range(3):  # the other store: one jump, the same one every boot
        assert "OPEN 0 NEXT %d" % (1 + RESERVE) in run(cli, kv, "boot", "open %s" % flog, "close")
    assert mark(kv) == 1 and records(flog) == []
    # a record that reaches the store (sync or close) moves the mark to its segment
    run(cli, kv, "boot", "open %s" % flog, "fill 1", "sync")
    assert mark(kv) == 1 + RESERVE


def test_a_store_change_in_a_boot_then_a_reboot(cli, dirs):
    """Card, then the flash log in the same boot, then reboots onto each: seq only goes up."""
    kv, card = dirs
    flog = card.parent / "flog"
    run(cli, kv, "boot", "open %s" % card, "fill 10", "open %s" % flog, "fill 5", "close")
    assert [r["seq"] for r in records(flog)] == list(range(11, 16)) and mark(kv) == 11
    run(cli, kv, "boot", "open %s" % card, "fill 2", "close")
    run(cli, kv, "boot", "open %s" % flog, "fill 2", "close")
    seqs = [r["seq"] for r in records(card)][10:]
    seqs += [r["seq"] for r in records(flog)][5:]
    assert seqs[0] > 15 and seqs == sorted(seqs) and len(set(seqs)) == 4
    got, _ = pull(page_fetch(cli, kv, card), 15)
    assert got == seqs[:2]
    got, _ = pull(page_fetch(cli, kv, flog), seqs[1])
    assert got == seqs[2:]


def test_flash_store_ok_queues_records_without_a_card(cli, dirs):
    kv, log = dirs
    notify = "io %d 1602 %s" % (NOTIFY, ENERGY)
    out = run(
        cli,
        kv,
        "init",
        "card absent 0 0",
        "flash ok 9984 5000",
        "open %s" % log,
        notify,
        "queued",
        "drain",
        "json",
    )
    assert "QUEUED 1" in out and "WROTE 1 ROLLED 0" in out and sd(out)["dropped"] == 0
    assert [r["ev"] for r in records(log)] == ["notify"]
    out = run(cli, kv, "init", "card absent 0 0", "flash none 0 0", notify, "queued", 'text "ev":"diag"')
    assert "QUEUED 0" in out and "TEXT -1" in out
    for st in ("idle", "error"):  # idle: the card is the store; error: no store
        assert "QUEUED 0" in run(
            cli, kv, "init", "card absent 0 0", "flash %s 9984 5000" % st, notify, "queued"
        )


def test_device_flog_json(cli, dirs):
    kv, _ = dirs
    assert flog(run(cli, kv, "json")) == {"state": "none", "total_kb": None, "free_kb": None}  # the default
    assert flog(run(cli, kv, "flash error 9984 5000", "json")) == {
        "state": "error",
        "total_kb": None,
        "free_kb": None,
    }
    assert flog(run(cli, kv, "flash ok 9984 5000", "json")) == {
        "state": "ok",
        "total_kb": 9984,
        "free_kb": 5000,
    }
    assert flog(run(cli, kv, "flash idle 9984 9900", "json")) == {
        "state": "idle",
        "total_kb": 9984,
        "free_kb": 9900,
    }


def test_log_page_serves_while_only_the_flash_store_is_ok(cli, dirs):
    """The /api/log hand-off (cali_sdlog_page_request -> _serve -> _result) reads the flash store while
    no card is ok; with neither store ok the request is refused (web.c: 503 no_card)."""
    kv, log = dirs
    out = run(
        cli, kv, "boot", "card absent 0 0", "flash ok 9984 5000", "open %s" % log, "fill 3", "apilog 0 0"
    )
    i = out.index("APILOG 0 1")
    lines = [json.loads(ln) for ln in out[i + 1 : out.index("END")]]
    assert [r["seq"] for r in lines[:-1]] == [1, 2, 3] and lines[-1]["next"] == 3
    out = run(cli, kv, "card absent 0 0", "flash none 0 0", "open %s" % log, "apilog 0 0")
    assert "APILOG -1" in out
    out = run(cli, kv, "card absent 0 0", "flash idle 9984 5000", "open %s" % log, "apilog 0 0")
    assert "APILOG -1" in out
