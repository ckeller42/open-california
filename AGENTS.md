# open-california — project guide for agents and contributors

Reverse-engineered control + monitoring for the **VW California T7 Camper Unit** over
BLE (own-vehicle interoperability). Reads all vehicle telemetry; control *writes* work
(armed by the `1003` liveness heartbeat — see Known state). Runs on a Raspberry Pi (`buspi`),
feeding **Grafana** (InfluxDB) and its own web UI.

**New here? Read [`docs/architecture.md`](docs/architecture.md)** for the data-flow overview (BLE → decode →
semantics → sinks). This file is the agent-facing rules + operational state; it is not the tutorial.

## Layout

| Path | What |
|---|---|
| `calictl/` | the runtime package — `protocol` (decode/encode), `semantics` (interpret), `device` (BLE), `serve` (the daemon), `web`/`influx` (sinks), `control`/`overrides` (frames), `session`/`observer`/`automation`/`firmware`/`anchors`, `freshness` (stale-read guards), `history` (JSONL helpers for the per-poll outcome log), `postcheck` (post-write applied-check), `pairing`/`pairing_bluez` (guided-pairing SM + BlueZ transport), `log`, `trace` (BLE trace recorder), `esp_ingest` (the ESP's log → InfluxDB), `thermostat` (the decision logic the satellite's C code twins), `cli` |
| `protocol/dictionary.yaml` | extracted field map (14 functions, state+control); source of truth for bit layout |
| `protocol/signals.yaml` | the **signal catalog** — surface/omit decision + provenance per field |
| `tools/` | `ci.sh` (the LOCAL CI gate), `extract_protocol` (regenerates the dictionary), `audit_signals` + `app_scales` + `app_setters` + `app_ranges` + `catalog` (the auditor), `build_web`, `mock_unit` (the e2e fake — seeds every fitted function), `run_against_mock` (real CLI/`serve` over the mock), `trace_compare` (real-unit trace vs the mock), `fake_unit_peripheral` (the mock as a **Bumble BLE peripheral** with real SMP passkey pairing — shared by `applab`, `tests/test_pairing_link.py` and the `tests/realstack/` VM rig), `applab/` (the **real app** in an emulator against that peripheral — screens in any state + app-vs-calictl frame diffs; see its README; `applab/phone/` = HCI-snoop decoders for the owner's REAL phone, skill `phone-app-lab`), `esplab/` (CoreS3 bench helpers: `flash.sh` from `flasher_args.json`, `esp_cmd.py` no-reset console, `--tail SECONDS` timestamps its log; `thinky-bench` skill), `gen_c_dict` + `gen_codec_vectors` (C codec header + golden vectors, `--check` in CI), `van_model/` (the Blender source of the van image in `docs/hardware.md`), `check_vendor_material` + `check_import_clean` (guards shared by the pre-commit hooks + CI), `hooks/` (Claude Code hook scripts) |
| `tests/` | pytest; **must stay green**. `tests/e2e/` = Playwright over the mock daemon; every test fails on an uncaught JS error. `tests/realstack/` = the real-BlueZ pairing rig (CI VM only, not collected by pytest) |
| `docs/business-logic/` | RE notes (control recipes, feature gating, the write gate, signal catalog + scales) — the full provenance behind the terse "Known state" below |
| `docs/superpowers/` | specs + plans — **local-only** (gitignored, not in the repo); docs that cite a spec there point at an untracked file |
| `ui/` | GUI specs (`screens/*.yaml`) — **authoritative for app UI semantics** — + `prototype.html` (an RE preview, not the served UI). VW icons are **never committed** (`ui/assets/` untracked; placeholders without them). |
| `calictl/deploy/` | systemd unit, Grafana dashboard, `push_dashboard.py` |
| `ios/` | the iPhone app (`docs/ios-app.md`): `CaliKit/` (the Swift package of `Package.swift`: the C codec + control twin linked as they are, the BLE session), `App/` (SwiftUI + Siri), `AppTests/` (incl. the snapshot references), `AppUITests/`, `project.yml` (XcodeGen; the `.xcodeproj` is generated). Setup + lint: `docs/ios-development-setup.md` |
| `firmware/` | ESP32-S3 satellite (#154): `cali_core` (platform-free C: pairing, session, `control` twin of `calictl.control`, WiFi, HTTP, web endpoints), `cali_ble_nimble`, `platform`, `web/` (edit `index.html` = the `/device` recovery page, `strings.json` = the display's texts; `gen_c_dict` renders the rest), `host`/`qemu`/`main` builds. No roof. Features + requirements: `docs/firmware.md` |
| `csrc/` | the C codec + water-freshness ports, built from the generated headers (`docs/cross-language-codec.md`) |
| `sim/` | coresim: CoreS3 device fakes + FreeRTOS shims on a virtual clock (CI `firmware-sim`) |
| `bridge/` | the remote hub's Cloudflare Worker (`tools/ci.sh bridge`; `docs/howto-remote-hub.md`) |

## Hard rules (don't break these)

- **Runtime `calictl/*` is stdlib-only at import.** `bleak`, `influxdb_client`,
  `yaml` are imported **lazily inside functions**, never at module top. Tooling in `tools/`
  may use PyYAML. Tests rely on this (they run without BLE/InfluxDB installed).
- **`serve` is the single BLE owner.** `hci0` on buspi is shared with other readers
  (Anker/Victron/Govee). Never open a second BLE connection from the daemon path; the
  `asyncio.Lock` in `serve.py` (created **inside** the running loop) serializes all access.
- **BLE codec is MSB-first**; control frames are **full-packet** (resend every field;
  unchanged fields = the leave-unchanged sentinel, usually `3` for 2-bit).
- **The web UI is un-built JS; `tsc --checkJs` is its hard gate** (`calictl/webui/jsconfig.json`,
  baseline **0 errors** — keep it there; webcheck also checks the ESP32 recovery page's inline script). `node --check` only parses; an undeclared identifier in a
  renderer once shipped to buspi because no test rendered that screen. Run `tools/ci.sh webcheck`
  (also CI `pre-commit` + the `webcheck` pre-commit hook when webui JS or `firmware/web/index.html` is staged). Any label/enum shown to the user must
  use the unit's own vocabulary (Sofortheizen / Dauerbetrieb / Flüstermodus …), EN + DE
  (`strings.de.js`; `tests/test_i18n_de.py` guards literal `t()` keys).
- **Every dictionary field has a catalog decision** (`surface` w/ name, or `omit` w/ reason).
  A dropped or unaccounted field **fails CI** (`tests/test_signal_coverage.py`).
- **Every buildable command is documented with an evidence tier** (`control-and-actuation.md` §5);
  a new `what` in `control.BUILDERS` without a row fails CI (`tests/test_command_coverage.py`).
- **Every app recording is cited in `evidence-ledger.md`** and every cited one exists
  (`tests/test_evidence_recordings.py`).
- **No `async` predicate in `wait_for_function`** (tests/e2e) — it never waits; use a sync predicate
  or poll `/api/state` from Python (`tests/test_e2e_patterns.py`).
- **Semantics correctness isn't auto-checked.** The guardrail validates *presence + scale*,
  not interpretation logic. When a field's app setter/getter is **inverted** or **combined**
  (`python3 -m tools.audit_signals --report` → `SEMANTIC-REVIEW-NEEDED`), verify the polarity
  against `ui/screens/*.yaml` / the decompiled getter, not a naive `bool(field)`. (This is
  how the camping-lights inversion was missed — see `docs/business-logic/signals.md`.)
  **The unit's own on-screen display is the ground truth** — an owner photo of the camper screen
  catches mislabels that a readback echo hides (`usb_powered`, `quiet_scheduled`=Mode 4-not-NightTimerSet,
  the lamp-map — all caught by the screen, cross-checked against a decompile call-stack).
- **Grafana dashboards don't auto-update.** After changing surfaced signals, edit
  `calictl/deploy/camper-dashboard.json` and push to Pi **and** Cloud via `push_dashboard.py`.
  A PostToolUse hook (`tools/hooks/dashboard-sync-reminder.py`) reminds you.
- **Don't label unverified values with a unit.** SoC is a coarse 0–15 **level**, not % — the
  derived `soc*_pct` (level×10, `None` above 10) only mirrors the app's display math; temps are
  coarse raw levels, not °C. Currents ARE verified amps since 2026-09-07 (`batt2/shore/solar`
  ×0.1, `dcdc` raw, per the app view-model). See `docs/business-logic/signals.md` §4/§5.
- **Decompile cites are app-version-stamped.** `class.java:line` cites in `protocol/signals.yaml`,
  `docs/business-logic/` and `mapping.enigma` comments are **app 5.0.8.3028** names unless marked
  `5.4.0`; R8 renames every class AND member per build. Current decompile = **5.4.0.3036** on buspi
  (`~/src/californiaontour-5.4.0/raw/sources`, mapping `mapping.enigma` in the private RE repo);
  the 5.0.8 tree stays at `~/src/californiaontour-decompile/sources` (`mapping-5.0.8.3028.enigma`).
  Old→new class names: the rename table in the RE repo's `notes/2026-10-10-diff-5.0.8-to-5.4.0.md`.
  Tools that grep the decompile (`audit_signals`/`app_setters`/`extract_protocol`) must key on code
  SHAPE, not R8 member names — a name-keyed regex goes silently empty on the next version.
- **Never commit** the APK, decompiled sources (`decompile/`), VW manuals (`manuals/`), or
  secrets/tokens (`*.env`) — all gitignored. VW material: citations only. **App screenshots (real phone or
  emulator) go ONLY to the owner's private repo `ckeller42/californiaontour-re` (`screens/`)** — never here
  (owner 2026-10-10); open-california gets text + links. Never open/capture the app's VIN pages
  (Account → Vehicle, and in app 5.4.0 Vehicle → Help → Vehicle Settings).
- **One web UI for buspi and the ESP.** `calictl/webui/` is served by buspi and bundled into the
  firmware (`firmware/web/app_bundle_gen.h`; the ESP decodes raw frames in the browser with the
  `semantics.js` twin). The iOS app runs byte copies of `semantics.js` + `semantics_tables.js`
  (`ios/CaliKit/Sources/CaliCore/Resources/`, written by `gen_c_dict`, checked by CI `ios`). Any
  webui/semantics change: `python3 -m tools.gen_c_dict` (+ `tools.gen_semantics_vectors`) in the same PR,
  then deploy buspi AND flash the ESP, and let the `ios` job run. Show only what the
  van has: no "not installed" rows/tiles (owner 2026-10-10).
- **Mermaid diagrams render in the browser, not at build** — `sphinx -W` won't catch a broken
  one. Keep `;`, `&`, bare `<`/`>`, and label-`:` out of ```mermaid fences (root `*.md` +
  `docs/**/*.md`; every Sphinx page but `docs/firmware-api.rst` is MyST Markdown); the guard `tests/test_mermaid_syntax.py` lints them.

## Commands

```
tools/ci.sh dev                                      # once per clone: dev deps + pre-commit/pre-push hooks
python3 -m pytest tests/ -q                          # the suite (keep green)
tools/ci.sh [ci|webcheck|test|lint|audit|…]          # the local CI gate — NOT all of GitHub CI (below)
tools/ci.sh cov                                      # suite under coverage; floor gates calictl/ only (pyproject fail_under, a ratchet — raise it, never lower)
DECOMPILE_SRC=~/src/californiaontour-5.4.0/raw/sources python3 -m tools.audit_signals --report   # coverage + semantic-review (buspi; RAW tree of the CURRENT decompile, never named/)
python3 -m calictl status                            # live read of all functions (needs BLE; on buspi stop `serve` first — it owns hci0)
python3 -m calictl serve [--dry-run]                 # the unified daemon (read-only unless --enable-writes)
curl -s localhost:8088/api/state                     # buspi: live decoded state via the RUNNING daemon
CALICTL_LOG_LEVEL=DEBUG python3 -m calictl serve …         # daemon logs via `logging` (calictl/log.py): level, name, timestamp (dropped under journald)
CALICTL_BLE_TRACE=~/ble.jsonl python3 -m calictl serve …   # record every notify/read/write of the REAL unit (JSONL)
python3 -m tools.trace_compare ~/ble.jsonl           # replay that trace through the mock: round-trip, cadence, dynamics
python -m pytest tests/firmware/test_pairing_sm_parity.py tests/firmware/test_runner_fake.py tests/firmware/test_session_fake.py tests/firmware/test_control_parity.py -v   # firmware pure-C tiers, no BLE, macOS OK
python3 -m tools.gen_control_vectors --check && python3 -m tools.gen_c_dict --check   # ESP control vectors + control_consts.h fresh (regenerate after any calictl.control change)
tools/ci.sh linux                                    # the C tests in CI's gcc (Linux amd64 + -m32, Docker): catches what Apple clang lets through
tools/ci.sh docs                                     # doxygen + `sphinx -W` site build in Docker (the Mac has no sphinx); skill `document-c-api`
swift test                                           # the iOS Swift package (CaliKit) on the Mac; tools/ios_sanitize.sh = ASan + UBSan
set -o pipefail; xcodegen generate --spec ios/project.yml && gtimeout 1500 xcodebuild test -project ios/Camper.xcodeproj -scheme Camper -destination 'platform=iOS Simulator,name=iPhone 17,OS=27.0' | xcbeautify   # the iOS app tests (snapshots need exactly this simulator)
make -C firmware/host cali-host && python -m pytest tests/firmware -v   # firmware host+NimBLE tier (Linux only; tools/ci.sh firmware)
docker run --rm -v "$PWD":/project -w /project/firmware espressif/idf:v6.1 bash -c '. $IDF_PATH/export.sh >/dev/null && idf.py -B build-qemu -D SDKCONFIG=build-qemu/sdkconfig -D SDKCONFIG_DEFAULTS="sdkconfig.defaults;qemu/sdkconfig.qemu" build'   # firmware QEMU tier build
python -m tools.ux_gallery --esp --out docs/screenshots   # ESP page shots for the docs (stub + fixtures, no firmware)
ssh pi@buspi 'cd ~/open-california && git pull && sudo systemctl restart calictl'   # deploy main to buspi
tools/esplab/ota_deploy.sh main http://<esp>          # update the ESP over the air (R_FW_OTA): sets channel `latest`, waits for the merge's firmware-release, installs, waits for the verdict
ssh pi@buspi '~/open-california/tools/esplab/flash_ci.sh <ci-run-id> /dev/ttyACM0'   # USB recovery / new partition layout: flash THAT merge's ci.yml run
```

**Update the ESP over the air** (`POST /api/ota`, or Satellite settings → *Install*): CI's `firmware-release`
puts each `main` merge on the `esp-latest` prerelease (channel `latest`; the default channel `stable`
installs `esp-stable`; `docs/firmware.md` "Firmware update from GitHub"). Over USB, **flash by explicit CI
run id**, never `flash_ci.sh main`: it picks the latest *successful* run, so while the merge's run is
still pending or has failed, `main` silently flashes the previous build. Verify with
`curl http://<esp>/api/state` → `device.fw`.

`tools/ci.sh` covers ci.yml's `pre-commit` (via `pre-commit run --all-files`, incl. the whole-tree
vendor/MAC/VIN guard) + `test` (one python, not the 3.11–3.13 matrix); its pytest run also covers
`codec-parity` (C tests only with a C compiler) and `gui-e2e` (only with Playwright + Chromium, else
they skip). **Only GitHub runs:** `install-script` (shellcheck), `pairing-real-stack` (calictl's real `BluezTransport` vs
the Bumble fake unit over real BlueZ in a VM, `tests/realstack/vm.sh`; not a required check yet), `ios`
(macOS: the Swift package + the app tests on the simulator, when a PR touches the app or what it links;
not required yet), the firmware jobs, and — on push to `main` only — `docs.yml` (the same build + Pages deploy) and
`screenshots.yml` (renders the web-UI shots over the mock and commits them to the `screenshots`
branch; the docs and README reference them from there by raw URL, so none is committed to `main`; `ios-screenshots.yml` does the same for the iOS app).
The `docs` job (doxygen + the `sphinx -W` site build on every PR) runs locally as `tools/ci.sh docs`.
`.github/workflows/images.yml` (not required, path-filtered) builds + smoke-tests the `oc-linux` and `oc-docs`
images and publishes them from `main` to `ghcr.io/ckeller42/open-california/`; `tools/ci.sh linux|docs`
pull them when the Dockerfile + requirements equal those of the image's source commit
(its `org.opencontainers.image.revision` label).
Test layers + harnesses: `docs/simulation-and-testing.md`.

**Required checks — the branch ruleset is the source of truth, verify from the API not from memory**
(`gh api repos/ckeller42/open-california/rulesets/25779748`, "main: PR, resolved conversations, green
CI"). The required status checks are `ci-ok`, `CodeRabbit` and `docs-touched`; `ci-ok` carries every
other ci.yml job (below). An exhausted `CodeRabbit` allotment reports `skipping`, and a skipped required check does **not** block a merge —
an unresolved review thread does. The same ruleset holds `required_review_thread_resolution: true`,
`required_approving_review_count: 0`, `require_extra_approval_for_unattributed_changes: true`, squash
as the only merge method, and no branch deletion / no force-push. Of the ci.yml jobs, only
`pairing-real-stack` and `ios` do not block a merge.
**Path filters:** the `changes` job (`tools/ci_changes.py`, the only place for the regexes; tested by
`tests/test_ci_changes.py`) skips `firmware-build`, `firmware-qemu`, `firmware-sim`, `firmware-host-e2e`,
`gui-e2e`, `pairing-real-stack` and `ios` on a PR that touches none of their paths (`ci-ok` counts a skipped job
as passed). A new import or build input of one of these jobs needs its path in that file.
A push to `main` runs every job but `docs` (PR only; `docs.yml` builds there); `ios` keeps its path filter there too. `pairing-real-stack` has `continue-on-error` (the
runner has no Bluetooth kernel module for its VM). `firmware-host-e2e` collects the three groups of `firmware-host-e2e-split` (pytest-split over `tests/firmware/.test_durations`). The `ci-ok` job is the gate: it needs every job
except `pairing-real-stack` and `ios` and fails when one of them failed or was cancelled. Never rename a job key in `ci.yml` (or give the matrix job a `name:`); branch
protection matches these strings. Workflows: every `uses:` is SHA-pinned with a `# vX.Y.Z` comment,
`persist-credentials: false` on checkout (except the jobs that push: `screenshots.yml`, `ios-screenshots.yml`, ci.yml's `coverage-badge`), a
`timeout-minutes` on every job, and write scopes only on the job that needs them.

**Git hooks = the pre-commit framework** (`.pre-commit-config.yaml`; the old `.githooks/` is retired —
`git config --unset core.hooksPath` on an old clone). On **commit**: ruff + ruff format (Python only),
markdownlint-cli2 (`.markdownlint-cli2.jsonc`), gitleaks, actionlint + zizmor (workflow lint, `--offline`), whitespace/YAML checks and the repo guards
(vendor/MAC/VIN, import-clean, doc-offset, the needs trace, and — when their inputs are staged — web-fresh, codec
vectors + C headers, the webui `tsc` check, mypy, SwiftLint + swift-format, the coresim tests). On **push**: the full pytest suite + `audit_signals` + the
gitleaks working-tree scan (skip once with `SKIP=pytest,audit-signals git push`). For agents, two Claude Code
hooks in `tools/hooks/` close the gap before the commit: `ruff-on-edit.py` formats and fixes each edited `.py`
file, `block-no-verify.py` refuses `--no-verify` / `git commit -n` (wiring: `tools/hooks/README.md`). Tool versions live only in that config (keep
`ruff==` in `requirements-dev.txt` in step).

When the daemon is up it OWNS buspi's BLE adapter — read live state via its web API `/api/state`
(**buspi runs `--web 8088`** via a systemd drop-in override — the committed unit template has no
`--web`; the CLI default is 8080) or the cache `~/.cache/calictl/last_state.json`;
never open a 2nd BLE connection from buspi (the unit itself serves several centrals; the rule is
buspi's own adapter). Warm the fast session first with `POST /api/session {"action":"connect"}`
(auto-releases after ~25 s idle).

## Known state (operational takeaways — provenance in `docs/business-logic/` + `evidence-ledger.md`)

- **Control writes are armed by the `1003` heartbeat** (+1 4-byte BE, ~0.6 s; issue #2). One-shot: the
  load latches, so it only spans the write window (`device.actuate`, under the `serve` lock). Device-verified:
  cooler, campingmode, lighting, air heater. calictl's frames are byte-identical to the real app's
  (CAPTURE 2026-10-10). See `control-and-actuation.md`.
- **Lighting** actuates on an awake unit with a bare `SET_BRIGHTNESS` + `0e00…` commit (no preamble, no
  heartbeat). Brightness is the 0–11 enum (0 OFF, 1–10, 11 DEFAULT; 13 NOT_EQUIPPED, 14 leave-unchanged).
  **The state-char readback is a write-through echo, never proof**; the `1502` Mode-4 notification is the
  truthful feedback. Wake-up/door/favourite config is latched only from the unit's own frames. `set lighting
  color` is retired (raises): the app recolours a saved favourite — `save_profile N <colour>`. Extend via
  `control.BUILDERS`.
- **Roof** (ignition ON, press-and-hold): **calictl has NEVER driven the real motor** (#157/#230). The
  SafetyCounter is app-generated (+1 per 500 ms); a fresh counter gets a ~3 s motor withhold. The 1003
  heartbeat ticks through the move, no `ARM_DELAY_S`. The web roof page streams STOP frames while open so a
  press reuses the counter. Release → lock-free `_roof_stop`; 1000 ms re-press debounce; auto-stop at end of
  travel/limit. See `protocol-alignment.md` + `protocol-sequences`.
- **Reads go stale; access is intermittent.** A parked unit keeps advertising (the old "deep-sleeps for
  days" reading was a Bluetooth setup fault on buspi), but with camping off and no shore power it ends links after ~30 s, and
  range or our own BLE stack can fail. `serve` persists last-state + "as of"; the UI shows an offline banner. Water is measurement-gated: a parked read
  may return the stale latch FreshWaterLevel = 1, which `freshness.implausible_water_drop` (+ C twins) holds
  back (#274) — a deliberate deviation from the app. See `value-freshness.md`.
- **`vehicle` (char 1004)** is **hand-added to `dictionary.yaml`, NOT emitted by `extract_protocol` —
  preserve it on regen.** Ignition = bit 7. Leveling is `None` with ignition off; the unit clock is not
  ignition-gated but sometimes all-zero while parked.
- **Not installed on this van:** stairs, living-room heater, roof-A/C, satellite, solar. The pop-top roof
  IS installed.
- **The unit accepts several centrals at once** (phone + buspi + ESP). It sends every central an ATT MTU
  request and drops it after 30 s unanswered — the ESP needs NimBLE's GATT server (#279). "`serve` is the
  single BLE owner" is about buspi's `hci0`.
- **buspi:** `serve` runs under `~/solix-env`; the installed unit adds `--web 8088` via a drop-in; secrets in
  `/etc/buspi/*.env` (root 0600); optional tailnet HTTPS via `tailscale serve`, never `funnel` (skill
  `buspi-deploy`).
- **ESP standalone:** OTA from its channel's release (`esp-stable` by default, `esp-latest` on channel `latest`), SNTP, SD log; LAN `http://192.168.8.183`; buspi's
  `esp-ingest` fills gaps. See `docs/firmware.md` + `docs/howto-esp-standalone.md`.
- **App:** the owner runs CaliforniaOnTour 5.4.0.3036 (decompile in the private `californiaontour-re`,
  the owner's user-level skill `decompile-app`). This van is CommunicationVersion 2 — never write 5.4.0's V3 chars (`1603`, `F002`).
  Real-phone captures: skill `phone-app-lab` (never actuate without the owner's request); turning one into a
  fact: skill `real-unit-evidence`.
- **Pairing needs a quiet radio** (a BlueZ client holding discovery kills a new link with 0x3e). The wizard
  (`POST /api/pairing`) keeps a working bond and drops one only on proof it is stale; not yet verified at
  the van. See `guided-pairing.md` + `docs/howto-pair-your-camper.md`.

## Documentation (sphinx + sphinx-needs)

- **Write Sphinx-renderable docstrings** (RST field lists: `:param:`, `:returns:`) on
  new/changed public functions. Keep them next to the code.
- **Author requirements as `sphinx-needs` objects IN the docstrings** — `.. req::` with
  `:id: R_<NAME>` in the implementing code, `.. test::` with `:id: T_<NAME>` +
  `:links: R_<NAME>` in the verifying test's docstring (the link is the trace). Example:
  `calictl.semantics.vehicle` (`R_VEHICLE_1004`) ← `tests/…test_vehicle_decode_char_1004`
  (`T_VEHICLE_DECODE`). Add each autodoc'd target to `docs/api.md` (its `eval-rst` blocks).
- Build/verify the trace: `docs/building-the-docs.md` (`sphinx -b html -W` and `-b needs`; a
  resolved trace shows up as the req's `links_back` in `needs.json`). `needs_id_required=True`.
- `tests/test_needs_docstrings.py` fails on a need with no/unprefixed/duplicate `:id:` (e.g. options
  pushed out by a directive on the docstring's first line), a dangling `:links:`, one `docs/api.md`
  never autodocs, a requirement without a test, or a test without a requirement (known gaps: its `UNTRACED`). tests/e2e needs are autodoc'd per function (pytest is mocked, Playwright never imported).
- New jargon → an entry in `docs/glossary.md` (Sphinx `glossary`); link its first use per page with
  `{term}` (MyST) / `:term:` (rst). `tests/test_glossary.py` keeps it the only glossary, terms unique.

## Working style

Read `docs/business-logic/` before changing decode/semantics. Follow the existing
dictionary-driven pattern; put manual offsets only in `overrides.py`. Surfacing a new signal:
skill `add-signal`. Prefer small, test-backed changes.

- **Claude automation is committed as a skill or a `tools/` script, never in `.claude/` config.**
  `.claude/*` is gitignored **except `.claude/skills/`** — `.claude/settings.json` and
  `.claude/agents/` are per-user (untracked). Hook *scripts* live in `tools/hooks/` (shared); their
  wiring lives in the gitignored `settings.local.json` (per-user, like the existing hooks).

## Dependabot

`.github/workflows/dependabot-auto-merge.yml` squash-merges a Dependabot PR once CI has passed
on its exact head commit, but only when no bumped dependency is a semver major (it reads the
`update-type` trailers; a grouped PR waits if any member is major). It does not rely on the
repo's "Allow auto-merge" setting. Major bumps and anything CI rejects stay open for review.
It also skips PRs without an `update-type` trailer, PRs with a commit not authored by Dependabot,
and branches matching `EXCLUDE_REF_PREFIXES` (empty here). A merge made with the workflow's token
does not start `push` workflows, so CI and the docs deploy do not re-run on `main` afterwards;
run them by hand if a bump needs it.
