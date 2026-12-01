"""Robust BLE transport to the Camper Unit.

Hard-won connection lessons baked in:
- Use a single `async with BleakClient(...)` per operation batch. A manual
  connect-retry loop re-triggers `le-connection-abort-by-local` (the kernel
  aborts a new connect while a prior one is still tearing down).
- On the abort/EOFError cascade, recover by power-cycling the adapter and
  re-scanning (BlueZ must re-acquire the device's rotating address).
- An unreachable unit (deep sleep, Bluetooth disabled) is surfaced as
  ConnectionUnavailable, not retried forever. The unit itself serves several
  centrals at once (phone app + buspi + ESP); the single-owner rule is about
  buspi's shared ``hci0`` — ``serve`` opens at most one link to the unit.

`bleak` is imported lazily so protocol/semantics stay importable without it.
"""

from __future__ import annotations

import asyncio
import json
import os
import subprocess
from pathlib import Path

from . import log as _log
from . import trace

log = _log.get(__name__)


def pairing_cache_path() -> Path:
    """Path to the persisted-bond file — the single source of truth for its location.

    The bonded address is durable **state**: it must survive between runs (that's the whole
    point of persisting it), so per the XDG Base Directory spec it belongs under
    ``$XDG_STATE_HOME`` (default ``~/.local/state``), NOT ``~/.cache`` — the spec permits cache
    to be deleted at any time, and a cache-clean silently unpairing the unit would be a bug.
    ``CALICTL_PAIRING_CACHE`` overrides the whole path (tests point it at a tmp file).
    """
    override = os.environ.get("CALICTL_PAIRING_CACHE")
    if override:
        return Path(override)
    state_home = os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state")
    return Path(state_home) / "calictl" / "pairing.json"


UNPAIRED_ADDR = "AA:BB:CC:DD:EE:FF"  # resolve_addr()'s fallback = "no bonded unit configured"


def resolve_addr() -> str:
    """Resolve the unit's BLE address from env override or bonded pairing cache.

    The vehicle's BLE identity address is owner-specific PII — never hardcode a real one.
    Resolution order:

    1. ``CALICTL_ADDR`` environment variable, if set and non-empty.
    2. Pairing cache file (:func:`pairing_cache_path`, default
       ``~/.local/state/calictl/pairing.json``): extract the ``address`` field if the file
       exists and is valid JSON.
    3. :data:`UNPAIRED_ADDR` placeholder if all else fails.

    Any read errors (missing file, malformed JSON, missing field, empty string) are
    silently skipped and fall through to the next option.

    :returns: The resolved BLE address as a string.
    """
    env_addr = os.environ.get("CALICTL_ADDR", "").strip()
    if env_addr:
        return env_addr

    try:
        cache_text = pairing_cache_path().read_text()
        cache_data = json.loads(cache_text)
        cached_addr = cache_data.get("address", "").strip()
        if cached_addr:
            return cached_addr
    except Exception:
        # Import-time safety: ANY cache read error (missing file, permission denied,
        # malformed JSON, encoding error, etc.) must fall through silently to the
        # placeholder, never break the import of calictl.
        pass

    return UNPAIRED_ADDR


# The vehicle's BLE identity address is owner-specific PII — never hardcode a real one.
# Normal source is the pairing cache (written by the wizard / install.sh, cleared by unpair);
# CALICTL_ADDR / --addr are manual overrides only (env wins, so a baked-in env address would
# silently undo a wizard unpair). The repo default is a non-functional placeholder.
DEFAULT_ADDR = resolve_addr()


# --- non-function GATT chars (deliberately absent from dictionary.yaml) --------
# 1003 is the write-only "Counter" liveness char (decompiled `ag/b.java`). Ticking
# a monotonic +1 counter on it ARMS actuation: while it beats, the unit honours
# control writes to the normal control chars — the missing precondition behind the
# "writes ACK but do nothing" gate (issue #2, confirmed on-device 2026-07-07). The
# load latches once actuated (one-shot arm), so the heartbeat only needs to run
# across the write window, not indefinitely. 1001/1004 are the version +
# authenticated reads the app performs on connect (bonding / liveness gate).
def _aux_uuid(short: str) -> str:
    return "0000%s-6c77-4b7d-bbf6-a5e587701f3d" % short


# The unit's BLE advertised name (the app's and calictl's own scan filter). Single source of
# truth for calictl.pairing_bluez's BluezTransport default `device_name` AND the generated
# CODEC_DEVICE_NAME (tools/gen_c_dict.py, ESP32 firmware #154) — never hand-type it elsewhere.
DEVICE_NAME = "VWCAMPER"

HEARTBEAT_CHAR = _aux_uuid("1003")
VERSION_CHAR = _aux_uuid("1001")
AUTH_CHAR = _aux_uuid("1004")
HEARTBEAT_START = 0x00100000  # arbitrary high start (no read-seed / challenge)
# Timing (env-overridable). Defaults are the proven on-device values; the mock/e2e harness
# shrinks them so a run is fast while still exercising the multi-step arm→write→settle window
# (and thus the UI's in-flight feedback). Do NOT lower the defaults for real hardware.
HEARTBEAT_PERIOD_S = float(
    os.environ.get("CALICTL_HEARTBEAT_PERIOD_S", "0.6")
)  # ~10 beats span the arm window
ARM_DELAY_S = float(
    os.environ.get("CALICTL_ARM_DELAY_S", "3.0")
)  # let the unit register the heartbeat before writing
SETTLE_S = float(os.environ.get("CALICTL_SETTLE_S", "2.5"))  # let the actuation take effect before readback
FOLLOW_DELAY_S = float(os.environ.get("CALICTL_FOLLOW_DELAY_S", "0.3"))  # gap before a commit/follow frame
# The 1003 liveness heartbeat keeps the link up (an un-heartbeated link is dropped after ~15 s) and
# refreshes the chars the app re-reads (1102/1602/1902/1004) — the app ticks it continuously (~0.7 s)
# the whole time it's connected, not only for actuation. So the read path runs the same heartbeat,
# with this warm-up before the read pass (link held 64 s on-device 2026-07-09). It does NOT refresh
# water: the 2026-07-09 "1 L -> 11 L" was correlation (the van was active); water is measurement-
# gated (unit's water system powered) and its stale latch is handled by freshness.py. See
# value-freshness.md.
HEARTBEAT_WARMUP_S = float(os.environ.get("CALICTL_HEARTBEAT_WARMUP_S", "2.0"))
# Water (00001302) has no control char (qg/b never writes, traced 2026-08-18). It is NOT push-only:
# the app subscribes then READS 1302 and the last frame wins (decompile 2026-10-07), as read_all
# now does. HYPOTHESIS (from 2026-07-14 notes): the 1003 liveness heartbeat
# drives the unit to re-measure + push a fresh 1302 notification, so keeping it ticking and waiting
# for the push would refresh water. UNVALIDATED — a 2026-08-18 on-van test was inconclusive because
# both tanks were empty (0), so there was no changing level to fetch (fresh reads the ~1 L
# empty-floor which the unit displays as 0). DISABLED by default until validated with a non-empty,
# changing tank; set CALICTL_WATER_PUSH_WAIT_S>0 to try it. See value-freshness.md.
WATER_PUSH_WAIT_S = float(os.environ.get("CALICTL_WATER_PUSH_WAIT_S", "0"))


def _later_pushes(out: dict, funcs: dict, notif: dict, seen: dict) -> None:
    """The app's order: subscribe, then read; one decoder, the LAST frame wins (decompile
    2026-10-07: ``jb/b`` subscribes then reads every char, ``qg/b.e`` decodes both alike).

    ``seen`` maps each char read this pass to the notification object cached just before its read.
    A notification that landed after that (a different object) replaces the read in ``out``. Chars
    not read this pass are left alone, so a sticky subscribe-time push never pins a value.
    Lighting is excluded: its 1502 pushes include config/ack frames (Mode 12/16/20), which
    ``serve`` latches itself, not as the state frame.

    .. req:: read_all follows the app's subscribe-then-read order, last frame wins
       :id: R_READ_LAST_FRAME_WINS

       Every state char (water 1302 included) is read after subscribing; the read replaces the
       subscribe-time push, and a notification arriving after the read replaces the read. No char
       is served from a push cache in place of a read.
    """
    for name, f in funcs.items():
        key = str(f.state_char).lower() if f.state_char else None
        if name == "lighting" or key not in seen:
            continue
        cur = notif.get(key)
        if cur is not None and cur is not seen[key]:
            out[name] = cur


# roof move (SAFETY-SENSITIVE, NOT-LIVE-VERIFIED). A single roof frame won't complete travel:
# the app streams the OPEN/CLOSE move frame continuously until STOP. Decompile of the app engine
# (`w8/a`, 2026-07-13) settled the model: motion is driven IMMEDIATELY — there is NO STOP-hold /
# confirmation-frame phase. The real app on the real unit (CAPTURE 2026-10-10) streams STOP frames
# with its counter for as long as the roof SCREEN is open, and a press switches that same stream to
# the move byte — calictl's roof view (:class:`RoofStream`) does the same.
ROOF_MOVE_PERIOD_S = float(os.environ.get("CALICTL_ROOF_PERIOD_S", "0.5"))  # the app's 500 ms frame tick
ROOF_MAX_TRAVEL_S = float(os.environ.get("CALICTL_ROOF_MAX_TRAVEL_S", "30.0"))  # hard cap on travel
# SafetyCounter (frame bytes 1-4, 32-bit BE) is APP-GENERATED and purely time-derived — it does
# NOT echo the unit's counter. The app engine seeds a random int in [1, 1_000_000] and sets
# value = seed + floor(elapsed_ms / 500), i.e. a monotonic +1 per ~500 ms of wall-clock. The unit
# only checks liveness/monotonicity and reports a SafetyCounterValid bit (char 1402, bit 7); it
# gates motor actuation until the counter validates. The app arms a 3 s dead-man: if the counter
# is still invalid after 3 s it errors ("SafetyCounter is invalid after 3 seconds").
ROOF_SAFETY_TICK_MS = 500  # counter increments +1 per this many ms of wall-clock
ROOF_SAFETY_VALIDATE_S = 3.0  # dead-man: counter must validate within ~3 s, else error
ROOF_SAFETY_SEED_MAX = 1_000_000  # app seeds a random SafetyCounter in [1, this]
# Auto-stop at limit: while a move streams, poll the roof Position at this cadence and cease the
# stream when it reaches the direction's terminal Position (app-faithful; the unit's own limit
# switches remain the real safety). Throttled so the poll-reads don't crowd out the counter frames.
ROOF_LIMIT_POLL_S = float(os.environ.get("CALICTL_ROOF_LIMIT_POLL_S", "1.0"))
# 1402 InfoPopUp 8 = end of travel: the unit reports it ~1 s BEFORE the final Position (`2308` ->
# `1300` / `0300`), and the app stops streaming the move byte on it (CAPTURE 2026-10-10).
ROOF_END_OF_TRAVEL = 8


def _roof_safety_counter(seed: int, elapsed_ms: float, tick_ms: int = ROOF_SAFETY_TICK_MS) -> int:
    """The app's time-derived roof SafetyCounter: ``seed + floor(elapsed_ms / tick_ms)`` as a
    32-bit big-endian-able unsigned int (monotonic +1 per ``tick_ms`` of wall-clock)."""
    return (seed + int(elapsed_ms // tick_ms)) & 0xFFFFFFFF


def _beat_bytes(ctr: int) -> bytes:
    """The 4-byte big-endian liveness value written to HEARTBEAT_CHAR each tick."""
    return (ctr & 0xFFFFFFFF).to_bytes(4, "big")


class RoofStream:
    """The roof SCREEN's SafetyCounter stream over one connected client, as the real app runs it.

    A ticker writes one 1401 frame — the current direction byte + the SafetyCounter, +1 per tick —
    every ``period_s`` (the app's 500 ms, so the counter is the decompiled ``seed + elapsed/500 ms``,
    :func:`_roof_safety_counter`). :meth:`set` switches the direction and writes AT ONCE, between
    ticks, REPEATING the current counter: the real app's first move frame carries the last STOP
    frame's counter and its first STOP frame the last move frame's (26 of 26 direction changes,
    CAPTURE 2026-10-10). A move started on a stream that has been running finds the counter
    validated, so the unit does not withhold the motor another ~3 s.

    Writes run on the client lock-free, like the 1003 heartbeat beside them; the serve ``_ble`` lock
    still owns the connection. :attr:`alive` turns False once closed or once a write finds the
    link gone (the move loop then ends in a STOP attempt).

    :param client: a connected BleakClient.
    :param func: the roof Function (``control_char``).
    :param frame: the initial frame (its byte 0 is the direction; usually the STOP frame).
    :param seed: SafetyCounter seed (else a random app-style seed in ``[1, ROOF_SAFETY_SEED_MAX]``).
    :param period_s: frame tick (``ROOF_MOVE_PERIOD_S``, the app's 500 ms).

    .. req:: Stream the roof SafetyCounter while the roof screen is open
       :id: R_ROOF_VIEW_STREAM
       :status: implemented
       :tags: ble, control, roof, safety

       While a client has the roof screen open (``POST /api/roof`` ``view``, refreshed), ``calictl``
       shall write STOP frames with a SafetyCounter +1 per ~500 ms tick on the persistent session,
       with the 1003 heartbeat running, as the real app does (CAPTURE 2026-10-10). A press shall
       switch the SAME stream to the move byte at once, its first frame repeating the current
       counter (the last STOP's), and a release shall switch it back to STOP the same way. The
       stream shall stop when the view is left or lapses (no refresh for
       ``CALICTL_ROOF_VIEW_LAPSE_S``), never outliving the screen; a move in flight is ended with a
       STOP first.
    """

    def __init__(
        self, client, func, frame: bytes, *, seed: int | None = None, period_s: float = ROOF_MOVE_PERIOD_S
    ):
        import random

        self._client, self._func, self.period_s = client, func, period_s
        self._dir = bytes(frame[:1])
        self._ctr = (seed if seed is not None else random.randint(1, ROOF_SAFETY_SEED_MAX)) & 0xFFFFFFFF
        self._sent = False
        self._lock = asyncio.Lock()
        self._closed = asyncio.Event()
        self._task: asyncio.Future | None = None
        self.alive = True

    async def _write(self) -> None:
        frame = self._dir + self._ctr.to_bytes(4, "big")
        self._sent = True
        try:
            await self._client.write_gatt_char(self._func.control_char, frame, response=True)
            trace.get().write(self._func.control_char, frame)
        except Exception:
            if not self._client.is_connected:
                self.alive = False  # link gone; a transient error on a live link keeps streaming

    async def set(self, frame: bytes) -> None:
        """Switch the stream to ``frame``'s direction byte and write it NOW with the current counter
        (a no-op when that direction already went out). Starts the ticker on first use. Always
        attempts the write, even on a dead stream — a STOP must never be skipped."""
        async with self._lock:
            if self._sent and bytes(frame[:1]) == self._dir:
                return
            self._dir = bytes(frame[:1])
            await self._write()
        if self._task is None and self.alive:
            self._task = asyncio.ensure_future(self._run())

    async def _run(self) -> None:
        import time

        nxt = time.monotonic()
        while self.alive:
            nxt += self.period_s  # a fixed tick: a set() between ticks does not shift it
            try:
                await asyncio.wait_for(self._closed.wait(), max(0.0, nxt - time.monotonic()))
                return
            except TimeoutError:
                pass
            async with self._lock:
                if self.alive:
                    self._ctr = (self._ctr + 1) & 0xFFFFFFFF
                    await self._write()

    async def close(self) -> None:
        """Stop the ticker (no more frames). The last frame written stays the last one."""
        self.alive = False
        self._closed.set()
        if self._task is not None:
            try:
                await self._task
            except Exception:
                pass


class ConnectionUnavailable(RuntimeError):
    """Could not establish a BLE session (device unreachable)."""


def _adapter_reset(adapter: str = "hci0") -> None:
    """Power-cycle the local BT adapter and re-scan — clears the abort cascade."""
    for cmd in ("power off", "power on"):
        subprocess.run(["bluetoothctl", cmd.split()[0], cmd.split()[1]], capture_output=True, timeout=10)
        _sleep_blocking(2)
    subprocess.run(["bluetoothctl", "--timeout", "5", "scan", "on"], capture_output=True, timeout=9)


def _sleep_blocking(sec: float) -> None:
    import time

    time.sleep(sec)


async def _read_char_with_retry(client, name, char):
    """Read one state characteristic with the standard 3x / 0.8 s-backoff retry and a mid-loop
    disconnect abort. The single home for the read retry/abort/log policy, shared by
    :meth:`CamperDevice._read_all_on` and :meth:`PersistentSession.read_all` (which previously kept
    two byte-identical copies of this loop).

    :returns: ``(data, link_up)`` — ``data`` is the raw bytes on success, or ``None`` when the 3
        attempts were exhausted (caller skips that func). ``link_up`` reports the client's ACTUAL
        connection state at return (on every path, incl. a successful read), so the caller's
        ``if not up: break`` faithfully reproduces the originals' unconditional post-read
        ``if not is_connected: break`` — a read can succeed while the disconnect callback has already
        flipped ``is_connected`` (asyncio race), and the cycle must still abort before the next func.

    .. req:: One shared state-read retry policy
       :id: R_READ_RETRY_SHARED
       :status: implemented
       :tags: ble, reads

       The per-op and persistent read paths shall share one retry/abort/log implementation, so the
       "3 tries, 0.8 s backoff, abort the cycle on disconnect" behaviour cannot drift between them.
    """
    for attempt in range(3):
        try:
            data = bytes(await client.read_gatt_char(char))
            trace.get().read(char, data)
            return data, getattr(client, "is_connected", False)  # report the post-read link state
        except Exception as e:
            if not getattr(client, "is_connected", False):
                # link dropped mid-session: don't burn ~30 s of futile retries under the serve lock
                log.warning("read_all: link dropped at %s; aborting cycle" % name)
                return None, False
            if attempt == 2:
                log.warning("read_all: %s failed after retries: %r" % (name, e))
            await asyncio.sleep(0.8)
    return None, getattr(client, "is_connected", False)


class CamperDevice:
    def __init__(
        self, addr: str = DEFAULT_ADDR, *, adapter: str = "hci0", connect_timeout: float | None = None
    ):
        self.addr = addr
        self.adapter = adapter
        # Per-attempt connect timeout. Tunable because the right value depends on the unit's
        # state, not on us: a unit that is awake answers in well under a second, while one that
        # advertises but ignores connection requests (observed 2026-09-18: connectable ADV_IND at
        # -61 dBm, every request unanswered) burns the WHOLE timeout three times over before the
        # poll gives up — so a long timeout means we sample the unit rarely and keep missing its
        # brief connectable windows. Lower it to sample more often on a flaky link; raise it only
        # if connects are being cut short while the unit is genuinely responding.
        self.connect_timeout = (
            connect_timeout
            if connect_timeout is not None
            else float(os.environ.get("CALICTL_CONNECT_TIMEOUT_S", "30"))
        )

    @property
    def paired(self) -> bool:
        """True once a real unit address is configured (env, pairing cache, or a fresh bond)."""
        return self.addr != UNPAIRED_ADDR

    async def _session(self, reset_on_fail: bool | None = None):
        """Yield a connected BleakClient, retrying on the abort cascade.

        Adapter power-cycle recovery is OPT-IN (env CALICTL_ADAPTER_RESET=1),
        default OFF: on buspi hci0 is shared with the Anker/Victron/Govee readers,
        so resetting it would disrupt them. Plain retries (plus bleak-retry-connector
        in solix-env) handle the cascade without touching the adapter.

        Refuses immediately, without constructing a ``BleakClient``, when no real unit is
        paired (:attr:`paired` is False — the address is still the :data:`UNPAIRED_ADDR`
        placeholder). Building a client for that bogus MAC makes BlueZ run a full discovery
        for a device that can never answer, on every poll and session retry — on buspi's
        single radio this starved the pairing wizard's own connect (HCI 0x3e, 2026-09-25).
        """
        if not self.paired:
            raise ConnectionUnavailable(
                "not paired: no camper unit is bonded yet — open the web UI menu → "
                "Bluetooth pairing… (nothing is scanned until then)"
            )
        import os

        from bleak import BleakClient  # lazy

        if reset_on_fail is None:
            reset_on_fail = os.environ.get("CALICTL_ADAPTER_RESET") == "1"
        last = None
        for attempt in range(3):
            if not self.paired:  # an unpair (serve, no lock) landed during the retries: stop
                raise ConnectionUnavailable("not paired: the unit was unpaired")
            try:
                client = BleakClient(self.addr, timeout=self.connect_timeout, adapter=self.adapter)
                await client.connect()
                trace.get().link("connect", self.addr, attempt=attempt)
                return client
            except Exception as e:  # BleakError / EOFError / dbus abort
                last = e
                if reset_on_fail and attempt == 0:
                    await asyncio.to_thread(_adapter_reset, self.adapter)
                await asyncio.sleep(4)
        raise ConnectionUnavailable(
            "no BLE session to %s after retries (%s). Causes: the unit deep-slept (parked/idle — "
            "wakes on door/ignition), or the unit's Bluetooth is DISABLED in its settings (persistent DeviceNotFound that won't self-resolve "
            "until re-enabled)." % (self.addr, type(last).__name__)
        )

    async def read_all(self, funcs: dict) -> dict[str, bytes]:
        """One session: read every function's state characteristic, under a live 1003 heartbeat
        that mirrors the app's session-long liveness.

        :param funcs: the loaded function table (name -> Function with ``state_char``).
        :returns: ``{function_name: raw_bytes}``; functions with no state char (or whose read
            failed) are omitted.

        calictl runs the 1003 liveness heartbeat for the duration of the read (with a short
        warm-up), all within the one session held under the ``serve`` BLE lock; the app beats
        ``1003`` while it is connected and in the foreground, starting after its first reads. A read right at
        connect returns the same values as one after the heartbeat ran (evidence ledger,
        2026-10-22), so the heartbeat does not refresh read values; whether the unit drops a link
        without it is not settled. It does NOT refresh water: that latch is measurement-gated (water system powered) and
        guarded in ``freshness.py`` (``R_WATER_STALE_GUARD``); see ``value-freshness.md``.

        .. req:: read_all runs the 1003 liveness heartbeat while reading
            :id: R_READ_HEARTBEAT_REFRESH

            The poll must run the 1003 liveness heartbeat while reading, so the link stays
            armed (the app also beats while connected, starting after its first reads). It does not make the read values
            fresher (a read at connect equals one after the heartbeat). (Water freshness
            is out of the heartbeat's reach; the stale-guard lives in ``freshness.py``.)
        """
        client = await self._session()
        return await self._read_all_on(client, funcs)

    async def _read_all_on(self, client, funcs: dict) -> dict[str, bytes]:
        out: dict[str, bytes] = {}
        notif: dict[str, bytes] = {}  # pushed values, keyed by lowercased char UUID
        seen: dict[str, bytes | None] = {}
        await self._subscribe_all(client, notif)  # app order: subscribe, then read every char
        stop = asyncio.Event()
        beat = asyncio.ensure_future(self._heartbeat(client, stop))
        try:
            await asyncio.sleep(HEARTBEAT_WARMUP_S)  # let the liveness register + sensors refresh
            for name, f in funcs.items():
                if not f.state_char:
                    continue
                seen[str(f.state_char).lower()] = notif.get(str(f.state_char).lower())
                data, up = await _read_char_with_retry(client, name, f.state_char)
                if data is not None:
                    out[name] = data
                if not up:
                    break
            _later_pushes(out, funcs, notif, seen)  # a notify after the read wins (last frame)
            # Opt-in (CALICTL_WATER_PUSH_WAIT_S>0, off by default): keep the heartbeat running and wait
            # for a NEW 1302 notification — still last-frame-wins, just a longer window.
            await self._await_water_push(client, funcs, out, notif)
        finally:
            stop.set()
            try:
                await beat
            except Exception:
                pass
            await self._safe_disconnect(client)
        return out

    async def _await_water_push(self, client, funcs, out, notif):
        """Wait (heartbeat still ticking) for a FRESH water 1302 push, replacing the stale read.

        Exits as soon as a new notification arrives (the freshly-measured level) or after
        ``WATER_PUSH_WAIT_S``. A no-op when water isn't in the table or the wait is disabled. Never
        raises — on any trouble the earlier (stale) read stands."""
        import time as _t

        wait_s = float(os.environ.get("CALICTL_WATER_PUSH_WAIT_S", WATER_PUSH_WAIT_S))  # read live (testable)
        wf = funcs.get("water")
        if wf is None or not wf.state_char or wait_s <= 0 or not client.is_connected:
            return
        key = str(wf.state_char).lower()
        seen0 = notif.get(key)  # the latch push (if any) from the initial subscribe
        deadline = _t.monotonic() + wait_s
        try:
            while _t.monotonic() < deadline and client.is_connected:
                await asyncio.sleep(0.5)
                p = notif.get(key)
                if p is not None and p != seen0:  # a NEW push = the fresh re-measurement
                    out["water"] = p
                    return
        except Exception as e:
            log.warning("water push-wait aborted: %r" % e)

    async def read(self, func) -> bytes:
        """Read one function's state char under a live 1003 heartbeat, after subscribing (the
        app's order — the read lands after the subscribe-time push, so the read is returned)."""
        client = await self._session()
        notif: dict[str, bytes] = {}
        await self._subscribe_all(client, notif)
        stop = asyncio.Event()
        beat = asyncio.ensure_future(self._heartbeat(client, stop))
        try:
            await asyncio.sleep(HEARTBEAT_WARMUP_S)
            return bytes(await client.read_gatt_char(func.state_char))
        finally:
            stop.set()
            try:
                await beat
            except Exception:
                pass
            await self._safe_disconnect(client)

    async def actuate(
        self, func, frame: bytes, *, verify=True, follow: bytes | None = None, preface: bytes | None = None
    ) -> dict | None:
        """Connect, arm with a 1003 heartbeat, write a control frame, disconnect (one BLE
        session — the CLI/per-op path). See :meth:`_actuate_on` for the shared write core.

        .. req:: Arm the unit with a 1003 heartbeat before a control write
           :id: R_ACTUATE_ARM
           :status: implemented
           :tags: ble, control

           ``calictl`` shall, in one BLE session, replay the connect handshake and tick the
           1003 liveness counter before writing a control frame (and any ``follow`` commit
           frame), so the unit's arm gate honours the write. Diagram: :need:`S_SEQ_ACTUATE`.
        """
        if not func.control_char:
            raise ValueError("%s has no control characteristic" % func.name)
        client = await self._session()
        try:
            return await self._actuate_on(
                client, func, frame, follow=follow, verify=verify, arm=True, preface=preface
            )
        finally:
            await self._safe_disconnect(client)

    async def _handshake(self, client, label, noun):
        """Replay the connect handshake (version + auth reads, subscribe-all) so a write is honoured
        and notifications flow. NO heartbeat, NO arm-delay — that's the caller's choice. ``label``/
        ``noun`` tag the weak-handshake warning."""
        auth_ok = 0
        for uuid in (VERSION_CHAR, AUTH_CHAR):
            try:
                await client.read_gatt_char(uuid)
                auth_ok += 1
            except Exception:
                pass
        n = await self._subscribe_all(client)
        if auth_ok < 2 or n == 0:
            log.warning(
                "%s: weak handshake (auth-reads=%d/2, subscribed=%d) — %s may be ignored"
                % (label, auth_ok, n, noun)
            )

    async def _arm(self, client, stop, label, noun):
        """Handshake, then start the 1003 liveness heartbeat and wait ``ARM_DELAY_S`` so the unit
        registers it before the first write. Returns the heartbeat task. This is the
        ``R_ACTUATE_ARM`` prologue (issue #2's 1003 gate) for the CONTROL actuation path.

        NB the ROOF path does NOT use this: the app streams its SafetyCounter immediately with no
        pre-write sleep (a 3 s pre-arm gap would make the unit see a fresh counter and withhold the
        motor another ~3 s — decompiled roof driver 2026-08-30). Roof uses ``_handshake`` + the
        heartbeat WITHOUT the delay (the app's heartbeat is session-global and ticks during roof
        moves, #235).
        """
        await self._handshake(client, label, noun)
        beat = asyncio.create_task(self._heartbeat(client, stop))
        await asyncio.sleep(ARM_DELAY_S)  # let the unit register the heartbeat
        return beat

    async def _actuate_on(
        self,
        client,
        func,
        frame: bytes,
        *,
        follow: bytes | None = None,
        verify: bool = True,
        arm: bool = True,
        preface: bytes | None = None,
    ) -> dict | None:
        """Write a control frame over an ALREADY-CONNECTED client. Never connects/disconnects.

        ``arm=True`` (cold session, e.g. the CLI): replay the handshake (VERSION/AUTH reads +
        subscribe-all), start a +1 heartbeat on 1003, wait ``ARM_DELAY_S`` so the unit registers
        liveness, then write. ``arm=False`` (persistent session): the caller's heartbeat is already
        ticking, so skip the handshake/heartbeat/arm-delay and write immediately -- the < 1 s path.

        :param follow: optional second frame written to the same control char right after ``frame``
            (the lighting commit; see ``control.commit_for``).
        :param preface: optional frame written BEFORE ``frame`` on the same client inside the same
            arm (``control.preface_for``: save_profile's SET_COLOR), followed by ``follow`` too. A
            failed preface write raises, so ``frame`` is never sent without it.
        :returns: the post-write ``protocol.decode`` when ``verify`` and the func has a state char.
        """
        from . import protocol  # lazy

        if not func.control_char:
            raise ValueError("%s has no control characteristic" % func.name)
        stop = asyncio.Event()
        beat = None
        try:
            if arm:
                beat = await self._arm(client, stop, "actuate", "write")
            for f in (preface, frame) if preface is not None else (frame,):
                await client.write_gatt_char(func.control_char, f, response=True)
                trace.get().write(func.control_char, f)
                if follow is not None:
                    await asyncio.sleep(FOLLOW_DELAY_S)
                    await client.write_gatt_char(func.control_char, follow, response=True)
                    trace.get().write(func.control_char, follow)
            if not verify or not func.state_char:
                return None
            await asyncio.sleep(SETTLE_S)
            raw = bytes(await client.read_gatt_char(func.state_char))
            trace.get().read(func.state_char, raw)
            return protocol.decode(func, raw)
        finally:
            stop.set()
            if beat is not None:
                try:
                    await beat
                except Exception:
                    pass

    async def actuate_roof(
        self,
        func,
        move_frame: bytes,
        stop_frame: bytes,
        *,
        max_duration_s: float = ROOF_MAX_TRAVEL_S,
        period_s: float = ROOF_MOVE_PERIOD_S,
        validate_s: float | None = ROOF_SAFETY_VALIDATE_S,
        counter_seed: int | None = None,
        stop_event=None,
        limit_positions=None,
        verify: bool = True,
    ) -> dict | None:
        """Drive a roof OPEN/CLOSE move by streaming move frames, then force STOP.

        **SAFETY-SENSITIVE.** The wire protocol is **live-verified** against the app's real
        roof drive (HCI capture 2026-07-14, char 1401): direction bytes 0x01 open / 0x04 close /
        0x00 stop, a **free-running** monotonic +1/500 ms SafetyCounter (the app runs it
        continuously from connect, never echoing the unit), press-and-hold with no STOP-hold
        phase, and Position decoding closed(0)→middle(2)→closed against a real ~30 cm move with
        SafetyCounterValid staying set. **calictl driving the roof itself is still unproven** —
        the frames match the app, but we have not yet had calictl actuate the motor end-to-end.
        Physical roof motion can pinch/collide — a caller must have confirmed the roof is clear.
        Nothing here runs automatically.

        Model (settled by the app-engine decompile, ``w8/a``, 2026-07-13): a single roof
        frame will not complete travel, so the app **streams the move frame immediately**
        — there is NO STOP-hold / confirmation phase (the STOP frames seen in a capture
        were the press-and-hold dead-man, not protocol). Each frame is ``[direction byte]
        [4-byte BE SafetyCounter]``. The SafetyCounter is **app-generated and purely
        time-derived**: a random seed in ``[1, ROOF_SAFETY_SEED_MAX]`` plus ``+1`` per
        ``ROOF_SAFETY_TICK_MS`` of wall-clock (:func:`_roof_safety_counter`) — it does
        NOT echo the unit's counter. The unit withholds motor actuation until that
        counter validates (reported as ``SafetyCounterValid``, char 1402 bit 7), which
        takes up to a ~3 s dead-man; if still invalid after ``validate_s`` the app treats
        it as an error, and so do we (log + STOP early).

        Runs in ONE BLE session (single-owner model, held under the ``serve`` lock):
        connect, replay the connect handshake (version + auth reads, subscribe-all via
        ``_handshake``) and start the 1003 liveness heartbeat — as the app does: its heartbeat is
        session-global and keeps ticking during roof moves (decompile ``zf/d:183 -> d2/s:795-802
        -> mj/d:247 -> c/i:349-367``, #235). There is NO ``ARM_DELAY_S`` pre-arm: the move stream
        starts immediately. Then re-send ``move_frame`` (with the live time-derived counter) every
        ``period_s`` for at most ``max_duration_s`` — a bounded travel cap — and then send
        ``stop_frame``. The unit self-gates the first ~3 s via counter validation, so early frames
        may not move the roof. The daemon runs the same stream inside its live
        :class:`PersistentSession` instead (:meth:`PersistentSession.actuate_roof`), whose
        heartbeat is already ticking — and, while the web UI has the roof page open, on the roof
        view's already-running :class:`RoofStream` (the counter is validated before the press, so
        no withhold: the real app's behaviour, CAPTURE 2026-10-10).

        The final STOP is **best-effort**: on a clean end it is written and confirmed,
        but on a mid-move link drop the STOP write itself fails and is swallowed. The real
        stop guarantee in that case is the hardware's own dead-man behaviour — the unit is
        expected to halt when the move frames cease — which is plausible but **UNVERIFIED
        on this unit**. Do not rely on the software STOP reaching the unit after a link
        drop. Returns the post-STOP state decode when ``verify``, else None.

        :param func: the roof Function (needs ``control_char`` + ``state_char``).
        :param move_frame: the OPEN or CLOSE frame (``control.roof_frame``); byte 0 is the
            direction, bytes 1-4 are overwritten with the live time-derived SafetyCounter.
        :param stop_frame: the STOP frame (byte 0 == 0), sent to end travel unconditionally.
        :param max_duration_s: hard cap on the move duration (safety bound).
        :param period_s: frame tick (500 ms, ``ROOF_MOVE_PERIOD_S``), the counter +1 per tick.
        :param validate_s: dead-man window — if ``SafetyCounterValid`` is still false after this
            many seconds the move is aborted (STOP) as the app does. ``None`` disables the check.
        :param counter_seed: optional explicit SafetyCounter seed (else a random app-style seed);
            handy for deterministic tests.
        :param stop_event: an ``asyncio.Event`` a hold-to-move UI (or a ``stop`` command) sets to
            interrupt travel — checked each frame; set lock-free by another coroutine. ``None`` = no
            interrupt.
        :param limit_positions: terminal roof ``Position`` values for this direction
            (``control.roof_limit_positions``). While moving, the roof state is polled every
            ``ROOF_LIMIT_POLL_S`` and the move ceases (-> STOP) once ``Position`` lands in this set
            or the unit reports end of travel (``InfoPopUp`` 8, ``ROOF_END_OF_TRAVEL``) — an
            app-faithful auto-stop at the open/closed limit. ``None`` disables the poll; a flaky
            read never stops the move on its own (the bounded cap + STOP stay the real safety net).
        :param verify: read the state char back after STOP.
        :returns: post-STOP state decode, or None when ``verify`` is false.

        .. req:: Drive roof travel with a bounded, time-derived-counter move stream
           :id: R_ROOF_ACTUATE
           :status: implemented
           :tags: ble, control, roof, safety

           ``calictl`` shall, in one BLE session with the 1003 liveness heartbeat ticking (as the
           app does, #235) and no pre-arm delay, immediately stream the roof move frame with a
           monotonic app-generated SafetyCounter for a bounded maximum duration and then
           unconditionally send a STOP frame — so roof travel is completed but never left
           running unbounded — and shall abort (STOP) if the unit does not validate the
           SafetyCounter within the ~3 s dead-man window.
        """
        if not func.control_char:
            raise ValueError("%s has no control characteristic" % func.name)
        client = await self._session()
        try:
            return await self._actuate_roof_on(
                client,
                func,
                move_frame,
                stop_frame,
                max_duration_s=max_duration_s,
                period_s=period_s,
                validate_s=validate_s,
                counter_seed=counter_seed,
                stop_event=stop_event,
                limit_positions=limit_positions,
                verify=verify,
                arm=True,
            )
        finally:
            await self._safe_disconnect(client)

    async def _actuate_roof_on(
        self,
        client,
        func,
        move_frame: bytes,
        stop_frame: bytes,
        *,
        max_duration_s: float = ROOF_MAX_TRAVEL_S,
        period_s: float = ROOF_MOVE_PERIOD_S,
        validate_s: float | None = ROOF_SAFETY_VALIDATE_S,
        counter_seed: int | None = None,
        stop_event=None,
        limit_positions=None,
        verify: bool = True,
        arm: bool = True,
        stream: RoofStream | None = None,
    ) -> dict | None:
        """The roof move stream over an ALREADY-CONNECTED client (see :meth:`actuate_roof`).
        Never connects/disconnects.

        ``arm=True`` (own connection): replay the handshake and start the 1003 heartbeat, with NO
        ``ARM_DELAY_S`` — the stream starts at once. ``arm=False`` (persistent session): the
        session's heartbeat is already ticking, so stream immediately.

        ``stream``: the roof view's running :class:`RoofStream` — the move switches it to the move
        byte and back to STOP and leaves it running (the app's roof screen). ``None``: a stream of
        its own, started at the press (a fresh counter — the unit withholds the motor ~3 s) and
        closed after the final STOP."""
        import time

        from . import protocol  # lazy

        stop = asyncio.Event()
        beat = None
        stopped = False  # the final STOP went out (else the finally sends one, e.g. on cancel)
        own = stream is None
        if stream is None:
            stream = RoofStream(client, func, move_frame, seed=counter_seed, period_s=period_s)
        try:
            # App-faithful roof arm: the 1003 heartbeat ticks during the move (the app's is
            # session-global, #235), but there is NO ARM_DELAY_S pre-arm sleep — the app streams the
            # SafetyCounter immediately on button press, and a gap would make the unit see a fresh
            # counter and withhold the motor another ~3 s (#150).
            if arm:
                await self._handshake(client, "actuate_roof", "move")
                beat = asyncio.create_task(self._heartbeat(client, stop))

            # The stream writes the frames; this loop watches the move until the safety cap. The
            # unit self-gates motion until the counter validates; we abort (-> STOP) if it never
            # does, mirroring the app's 3 s dead-man error.
            start = time.monotonic()
            deadline = start + max_duration_s
            validate_checked = False
            last_limit_poll = start
            if not (stop_event is not None and stop_event.is_set()):  # released before it started
                await stream.set(move_frame)
            # stop_event lets a hold-to-move UI (or a 'stop' command) interrupt travel:
            # set lock-free by another coroutine, checked each period -> break -> STOP.
            while time.monotonic() < deadline and not (stop_event is not None and stop_event.is_set()):
                if not stream.alive:
                    log.warning("actuate_roof: link dropped or roof view closed mid-move — sending STOP")
                    break
                if (
                    validate_s is not None
                    and not validate_checked
                    and func.state_char
                    and (time.monotonic() - start) >= validate_s
                ):
                    validate_checked = True
                    if not await self._roof_counter_valid(client, func):
                        log.warning(
                            "actuate_roof: SafetyCounter invalid after %.0fs — aborting move "
                            "(STOP)" % validate_s
                        )
                        break
                # Auto-stop at the limit: once the unit reports end of travel (InfoPopUp 8) or this
                # direction's terminal Position, cease the move (-> STOP) as the app does, instead of
                # running to the travel cap. Best-effort — a None read (flaky) keeps driving.
                if (
                    limit_positions
                    and func.state_char
                    and (time.monotonic() - last_limit_poll) >= ROOF_LIMIT_POLL_S
                ):
                    last_limit_poll = time.monotonic()
                    st = await self._roof_state(client, func)
                    if st is not None and (
                        st.get("Position") in limit_positions or st.get("InfoPopUp") == ROOF_END_OF_TRAVEL
                    ):
                        log.info(
                            "actuate_roof: roof at the limit (Position %s, InfoPopUp %s) — ceasing (STOP)"
                            % (st.get("Position"), st.get("InfoPopUp"))
                        )
                        break
                if stop_event is not None:
                    # interruptible: a release sends STOP at once, not after the rest of the period
                    try:
                        await asyncio.wait_for(stop_event.wait(), period_s)
                    except TimeoutError:
                        pass
                else:
                    await asyncio.sleep(period_s)
            # ALWAYS force a STOP (best-effort even if the link is flaky), with the live counter.
            stopped = True
            await stream.set(stop_frame)
            if not verify or not func.state_char:
                return None
            await asyncio.sleep(SETTLE_S)  # let the state settle after STOP
            raw = bytes(await client.read_gatt_char(func.state_char))
            return protocol.decode(func, raw)
        finally:
            if not stopped and client.is_connected:
                # cancelled (daemon shutdown) or raised mid-move: best-effort STOP rather than
                # relying on the unit's unverified dead-man
                try:
                    await stream.set(stop_frame)
                except Exception:
                    pass
            if own:
                await stream.close()
            stop.set()
            if beat is not None:
                try:
                    await beat
                except Exception:
                    pass

    @staticmethod
    async def _roof_counter_valid(client, func) -> bool:
        """Read the roof state char and return the ``SafetyCounterValid`` bit (char 1402 bit 7).
        Best-effort: a read/decode failure is treated as *valid* (True) so a flaky read never
        force-aborts a move on its own — the bounded cap + STOP remain the real safety net."""
        from . import protocol  # lazy

        try:
            raw = bytes(await client.read_gatt_char(func.state_char))
            dec = protocol.decode(func, raw)
            return bool(dec.get("SafetyCounterValid", 1))
        except Exception:
            return True

    @staticmethod
    async def _roof_state(client, func):
        """Read and decode the roof state char (``Position``, ``InfoPopUp`` ...), or ``None`` on any
        read/decode failure — so a flaky read never spuriously stops a move (the caller keeps
        driving to the bounded cap instead). Cheap: the unit is awake while the counter streams."""
        from . import protocol  # lazy

        try:
            return protocol.decode(func, bytes(await client.read_gatt_char(func.state_char)))
        except Exception:
            return None

    async def _heartbeat(self, client, stop) -> None:
        """Write a monotonic +1 4-byte big-endian counter to HEARTBEAT_CHAR every
        HEARTBEAT_PERIOD_S until `stop` is set — the actuation arm (issue #2)."""
        ctr = HEARTBEAT_START
        while not stop.is_set():
            try:
                await client.write_gatt_char(HEARTBEAT_CHAR, _beat_bytes(ctr), response=True)
                trace.get().write(HEARTBEAT_CHAR, _beat_bytes(ctr))  # skipped unless asked for
                ctr += 1
            except Exception:
                pass  # keep beating; a dropped tick is tolerable within the arm window
            try:
                await asyncio.wait_for(stop.wait(), HEARTBEAT_PERIOD_S)
            except TimeoutError:
                pass

    @staticmethod
    async def _subscribe_all(client, sink: dict | None = None, on_push=None) -> int:
        """start_notify on every notifiable/indicatable characteristic — the app
        subscribes all status chars before control writes are honoured. Returns the
        count; individual failures are swallowed (best-effort handshake).

        When ``sink`` is given, pushed notifications are captured into it keyed by the
        lowercased char UUID. Readers read every char after subscribing and let a notification
        replace a read only when it arrived after that read (:func:`_later_pushes`, the app's
        last-frame-wins order). There is no push-only char: the 2026-07-14 "water is push-only"
        claim is contradicted by the decompile (2026-10-07: the app reads 1302 after subscribing).

        When ``on_push(uuid_lower, data)`` is given, it is called for EVERY notification (in
        addition to the sink) — the daemon uses it to log camping/ignition changes the instant
        the unit pushes them (the app subscribes camping state on ``1202``, decompile-confirmed),
        rather than waiting for the next poll. It must be sync + fast; its exceptions are swallowed.
        """

        def _handler(sender, data):
            u = str(getattr(sender, "uuid", sender)).lower()
            b = bytes(data)
            trace.get().notify(u, b)
            if sink is not None:
                sink[u] = b
            if on_push is not None:
                try:
                    on_push(u, b)
                except Exception:
                    pass

        n = 0
        for svc in client.services:
            for ch in svc.characteristics:
                if "notify" in ch.properties or "indicate" in ch.properties:
                    try:
                        await client.start_notify(ch.uuid, _handler)
                        n += 1
                    except Exception:
                        pass
        return n

    @staticmethod
    async def _safe_disconnect(client) -> None:
        trace.get().link("disconnect", getattr(client, "address", None))
        try:
            await client.disconnect()
        except Exception:
            pass  # disconnect frequently throws EOFError after a good read


class PersistentSession:
    """One long-lived connected client with the 1003 heartbeat ticking continuously — the
    daemon's fast path. Poll reads and command writes run over the live link (no per-op connect,
    subscribe, or 3 s arm). CLI code keeps using CamperDevice.actuate/read_all.

    .. req:: Hold a persistent armed BLE session for fast actuation
       :id: R_PERSISTENT_SESSION
       :status: implemented
       :tags: ble, control, latency

       While the van is reachable, the daemon shall keep one connected client with the 1003
       heartbeat ticking, so control writes apply in well under a second (no connect/subscribe/
       arm-delay per action), and reads stay fresh continuously.
    """

    def __init__(self, dev: CamperDevice, on_push=None):
        self._dev = dev
        self._client = None
        self._notif: dict[str, bytes] = {}
        self._on_push = on_push  # optional sync callback(uuid_lower, data) fired on each push
        self._stop: asyncio.Event | None = None
        self._beat: asyncio.Task[None] | None = None
        self._roof: RoofStream | None = None  # the roof view's STOP stream (serve's roof view)

    @property
    def is_up(self) -> bool:
        return bool(
            self._client is not None
            and getattr(self._client, "is_connected", False)
            and self._beat is not None
            and not self._beat.done()
        )

    async def start(self) -> None:
        client = await self._dev._session()
        for uuid in (VERSION_CHAR, AUTH_CHAR):
            try:
                await client.read_gatt_char(uuid)
            except Exception:
                pass
        self._notif = {}
        await self._dev._subscribe_all(client, self._notif, on_push=self._on_push)
        self._stop = asyncio.Event()
        self._beat = asyncio.create_task(self._dev._heartbeat(client, self._stop))
        await asyncio.sleep(HEARTBEAT_WARMUP_S)  # let the arm + first measurement register
        self._client = client

    async def read_all(self, funcs: dict) -> dict[str, bytes]:
        """Live-read every function's state char over the already-connected client.

        Mirrors :meth:`CamperDevice._read_all_on`'s retry/logging behaviour: a char is retried
        up to 3x (0.8 s backoff) before being skipped, with a failure logged, and the cycle aborts
        early if the client itself disconnects mid-loop.

        Every char — water (1302) included — is live-read each poll, as the app re-reads after
        subscribing: the notification cache (``self._notif``) lives as long as the session, so
        serving from it would pin the subscribe-time value forever (the 2026-08 stale "1 L" may
        have been exactly that). A notification that lands after a char's read in this poll
        replaces the read (:func:`_later_pushes`, last frame wins).
        """
        out: dict[str, bytes] = {}
        seen: dict[str, bytes | None] = {}
        client = self._client
        for name, f in funcs.items():
            if not f.state_char:
                continue
            seen[str(f.state_char).lower()] = self._notif.get(str(f.state_char).lower())
            data, up = await _read_char_with_retry(client, name, f.state_char)
            if data is not None:
                out[name] = data
            if not up:
                break
        _later_pushes(out, funcs, self._notif, seen)
        return out

    async def read_one(self, func) -> bytes:
        assert self._client is not None
        return bytes(await self._client.read_gatt_char(func.state_char))

    async def actuate(
        self,
        func,
        frame: bytes,
        *,
        follow: bytes | None = None,
        verify: bool = True,
        preface: bytes | None = None,
    ) -> dict | None:
        return await self._dev._actuate_on(
            self._client, func, frame, follow=follow, verify=verify, arm=False, preface=preface
        )

    @property
    def roof_streaming(self) -> bool:
        """True while this session runs the roof view's stream."""
        return self._roof is not None and self._roof.alive

    async def roof_view(self, func, stop_frame: bytes) -> None:
        """Start the roof view's STOP stream on this link (no-op while it runs) — the app's roof
        screen, :class:`RoofStream`, ``R_ROOF_VIEW_STREAM``."""
        if not self.roof_streaming:
            self._roof = RoofStream(self._client, func, stop_frame)
            await self._roof.set(stop_frame)

    async def roof_leave(self) -> None:
        """End the roof view's stream (a move riding it sees the stream gone and sends STOP)."""
        if self._roof is not None:
            await self._roof.close()
            self._roof = None

    async def actuate_roof(self, func, move_frame: bytes, stop_frame: bytes, **kw) -> dict | None:
        """Stream a roof move over the live link, inside this session's ticking 1003 heartbeat — no
        handover, no second connection (the app's heartbeat ticks during roof moves too, #235).
        With the roof view's stream running the move rides it (counter already validated, no
        ~3 s withhold); else it starts a stream of its own. Keyword arguments as
        :meth:`CamperDevice.actuate_roof`."""
        if not func.control_char:
            raise ValueError("%s has no control characteristic" % func.name)
        stream = self._roof if self.roof_streaming else None
        return await self._dev._actuate_roof_on(
            self._client, func, move_frame, stop_frame, arm=False, stream=stream, **kw
        )

    async def aclose(self) -> None:
        await self.roof_leave()
        if self._stop is not None:
            self._stop.set()
        if self._beat is not None:
            try:
                await self._beat
            except Exception:
                pass
        if self._client is not None:
            await self._dev._safe_disconnect(self._client)
        self._client = None
        self._beat = None
