#!/usr/bin/env bash
# Local mirror of most of CI (.github/workflows/ci.yml). Run before pushing — GitHub Actions
# may be gated (billing/spending limit), so this is the authoritative LOCAL gate.
#
# `tools/ci.sh` (= `ci`) runs: `pre-commit run --all-files` (ci.yml `pre-commit`: ruff + ruff
# format, markdownlint, gitleaks, actionlint + zizmor, whitespace/YAML checks, the vendor/MAC/VIN guard over every
# tracked file, import-clean, doc-offset, needs-trace, screens.json freshness, codec vector/C-header freshness
# and the web-UI tsc/node check), then the whole pytest suite on ONE local python (ci.yml `test`
# runs it on 3.11/3.12/3.13) and the signal audit. The pytest suite also covers `codec-parity` (C
# header + vector freshness always; the C parity tests only if a C compiler is present), the Bumble
# pairing harness (tests/test_pairing_link.py, if bumble is installed — requirements-dev pins it)
# and `gui-e2e` (tests/e2e, if Playwright + Chromium are installed; otherwise they SKIP), and the
# pure-C firmware tests (tests/firmware minus the `linux_only` NimBLE host tier; `tools/ci.sh
# firmware` runs all of tests/firmware = ci.yml `firmware-host-e2e`: BLE host e2e, bond store,
# WiFi/web e2e incl. the Playwright status-page test). pre-commit only sees git-TRACKED files:
# `git add` a new file before running this, or it gets a false green.
# Only GitHub runs: `install-script` (sh -n + shellcheck install.sh), `firmware-build` + `firmware-qemu` (ESP-IDF container),
# `pairing-real-stack` (real BlueZ in a VM, tests/realstack/vm.sh; not a required check), and the
# push-to-main workflows: docs.yml (the same build + Pages deploy) and screenshots.yml
# (re-renders docs/screenshots and commits them to the `screenshots` branch), and images.yml (builds +
# smoke-tests the oc-linux / oc-docs images on PRs that touch them; publishes them to GHCR from main).
#
# `tools/ci.sh docs` runs ci.yml's `docs` job locally in Docker (doxygen + sphinx -W site build;
# the Mac has no sphinx); not part of the default gate. `linux` and `docs` pull the GHCR image when
# its Dockerfile + requirements equal those of the commit it was built from, else build it locally.
#
#   tools/ci.sh              # run the local gate (see above for what it does NOT cover)
#   tools/ci.sh test|cov|firmware|lint|webcheck|typecheck|audit|web-fresh|codec-fresh|doc-offset|needs-trace|linux|docs|screenshots|import-clean|vendor-check
#   tools/ci.sh dev          # install dev tooling + the pre-commit/pre-push hooks (pre-commit framework)
#
# The single-check subcommands are also the entries of the repo-local hooks in
# .pre-commit-config.yaml, so the hook, this script and CI run the same command.
# Runtime is stdlib-only; dev tools are in requirements-dev.txt.
set -euo pipefail
cd "$(dirname "$0")/.."

# Prefer a python that meets the project floor (3.11+); the bare `python3` may be an EOL system 3.9
# (as on stock macOS). Override with PY=... Prefers 3.13 to match buspi. Ordered newest-first.
if [ -z "${PY:-}" ]; then
  for _p in python3.13 python3.12 python3.11 python3; do
    if command -v "$_p" >/dev/null 2>&1 \
       && "$_p" -c 'import sys; raise SystemExit(0 if sys.version_info>=(3,11) else 1)' 2>/dev/null; then
      PY="$_p"; break
    fi
  done
  : "${PY:?need Python >= 3.11 (project floor); only found $(python3 --version 2>&1)}"
fi

test_suite() {   # parallel when pytest-xdist is present (tools/ci.sh dev), else serial
  if "$PY" -c 'import xdist' 2>/dev/null; then
    # --dist loadfile: a test file stays on one worker (test_gui.py shares one daemon + browser). Not
    # loadgroup: with pytest 9 + pytest-xdist 3.8 it ignores xdist_group (tests/test_xdist_groups.py).
    # Tests marked linux_only (the NimBLE host e2e + bond store) need a 32-bit toolchain + a NimBLE
    # build — their own job (firmware-host-e2e / `tools/ci.sh firmware`); the rest of tests/firmware
    # (pure-C SM parity, runner and session fakes) runs here too, on any host with a C compiler.
    "$PY" -m pytest tests/ -q -n auto --dist loadfile -m "not linux_only"
  else
    "$PY" -m pytest tests/ -q -m "not linux_only"
  fi
}
cov() {   # = test_suite under pytest-cov (CI `test`, 3.13 leg). The floor ([tool.coverage.report]
          # fail_under in pyproject.toml, a ratchet) gates calictl/ ONLY; tools/ is measured in the same
          # run and printed as an informational number. Writes coverage.xml + htmlcov/ (calictl/).
          # --cov-fail-under=0: pytest-cov would otherwise apply fail_under to calictl+tools combined.
  rm -f .coverage .coverage.*
  "$PY" -m pytest tests/ -q -n auto --dist loadfile -m "not linux_only" \
    --cov=calictl --cov=tools --cov-report= --cov-fail-under=0
  echo "tools/ coverage (informational, not gated): $("$PY" -m coverage report --include='tools/*' --format=total --fail-under=0)%"
  "$PY" -m coverage xml -q --include='calictl/*' --fail-under=0 -o coverage.xml
  "$PY" -m coverage html -q --include='calictl/*' --fail-under=0 -d htmlcov
  "$PY" -m coverage report --include='calictl/*'   # exits 2 below the floor
}
firmware() {   # CI's firmware-host-e2e job: all of tests/firmware, incl. the linux_only host tier --
               # NimBLE Linux host over TCP HCI to the Bumble fake unit (test_host_e2e.py,
               # test_ble_store_kv.py) and the WiFi/web e2e (test_web_e2e.py, whose status-page test
               # needs Playwright + Chromium: pip install -r requirements-e2e.txt && python -m
               # playwright install chromium). Linux + gcc-multilib/g++-multilib (or
               # CROSS_COMPILE=i686-linux-gnu-). The linux_only tier SKIPS -- not errors -- off that
               # environment (tests/firmware/conftest.py _skip_reason()), so a bare pytest run exits 0
               # even though the host tier never ran. Fail loud instead: this is a targeted check, not
               # the general suite (which filters `-m "not linux_only"` and keeps the quiet skip in
               # test_suite() above). CALI_REQUIRE_CHROMIUM=1 (as in CI) makes a missing browser a
               # failure of the page test rather than a skip.
  local f
  for f in tests/firmware/test_host_e2e.py tests/firmware/test_ble_store_kv.py tests/firmware/test_web_e2e.py tests/firmware/test_control_e2e.py tests/firmware/test_control_parity.py; do
    [ -f "$f" ] || { echo "firmware: expected test file missing: $f" >&2; exit 1; }
  done
  local out status=0
  # 4 xdist workers, each test file whole on one worker (build_host() locks the shared firmware/host build).
  out=$(CALI_REQUIRE_CHROMIUM=1 "$PY" -m pytest tests/firmware -v -rs -n 4 --dist loadfile 2>&1) || status=$?
  printf '%s\n' "$out"
  [ $status -eq 0 ] || exit $status
  # test_qemu_boot.py is a separate tier (gated on CALI_QEMU=1, its own CI job firmware-qemu) and
  # stays a quiet skip here; only the linux_only host-tier files count as "not validated".
  local skip_lines reason
  skip_lines=$(printf '%s\n' "$out" \
    | grep -E '^SKIPPED \[[0-9]+\] tests/firmware/(test_host_e2e|test_ble_store_kv|test_web_e2e|test_control_e2e|test_control_parity)\.py' || true)
  # (|| true: no match is the green case -- under set -euo pipefail a bare grep miss would exit 1)
  if [ -n "$skip_lines" ]; then
    reason=$(printf '%s\n' "$skip_lines" | sed -E 's/^SKIPPED \[[0-9]+\] [^:]+(:[0-9]+)?: //' | sort -u | paste -sd '; ' -)
    echo "firmware: host tier NOT validated: $reason" >&2
    exit 1
  fi
}
audit()        { "$PY" -m tools.audit_signals --report; }
import_clean() { "$PY" -m tools.check_import_clean; }
web_fresh() {
  "$PY" -m tools.build_web --out /tmp/oc_screens.json
  diff -q /tmp/oc_screens.json calictl/webui/screens.json \
    || { echo "screens.json stale — run: $PY -m tools.build_web"; exit 1; }
}
vendor_check() {   # whole tracked tree: vendor paths, the real vehicle MAC, VINs (= CI no-vendor-material)
  "$PY" tools/check_vendor_material.py --all
  echo "no vendor material, vehicle MAC, or VIN committed"
}
oc_image() {   # oc_image NAME PLATFORM DOCKERFILE INPUTS...: tag NAME from the GHCR image images.yml publishes
               # (amd64 only) when the Dockerfile + inputs here equal those of the commit the image was built
               # from (its org.opencontainers.image.revision label), else build it locally as before.
               # Empty PLATFORM = native build; the amd64 pull is then tried only on an x86_64 host.
  local name=$1 platform=$2 file=$3; shift 3
  local ghcr=ghcr.io/ckeller42/open-california/$name:latest
  local rev=
  if { [ -n "$platform" ] || [ "$(uname -m)" = x86_64 ]; } && docker pull -q --platform linux/amd64 "$ghcr" >/dev/null 2>&1; then
    rev=$(docker inspect -f '{{index .Config.Labels "org.opencontainers.image.revision"}}' "$ghcr" 2>/dev/null)
  fi
  if [ -n "$rev" ] && git diff --quiet "$rev" -- "$file" "$@" 2>/dev/null; then
    docker tag "$ghcr" "$name"
  else
    tar -c "$file" "$@" | docker build -q ${platform:+--platform "$platform"} -t "$name" -f "$file" - >/dev/null
  fi
}
linux() {   # CI's C toolchain (tools/docker/linux.Dockerfile: Linux amd64, gcc + -m32 multilib) via Docker:
            # the gcc -Werror builds Apple clang lets through. Default: every test that compiles C
            # (tests/firmware without the host tier, the csrc parity); args replace the pytest args,
            # e.g. `tools/ci.sh linux tests/firmware/test_diag.py`. The image builds once (~2 min), then
            # a run takes ~30 s under emulation on Apple Silicon.
  command -v docker >/dev/null || { echo "linux: needs Docker" >&2; exit 1; }
  oc_image oc-linux linux/amd64 tools/docker/linux.Dockerfile requirements-dev.txt
  local run=(docker run --rm --platform linux/amd64 --user "$(id -u):$(id -g)" -v "$PWD":/w -w /w oc-linux
    python3 -m pytest -q -p no:cacheprovider)
  if [ $# -gt 0 ]; then "${run[@]}" "$@"; return; fi
  "${run[@]}" -n auto --dist loadfile -m "not linux_only" tests/firmware tests/test_codec_parity.py tests/test_ports_parity.py
  "${run[@]}" -m linux_only tests/firmware/test_control_parity.py tests/firmware/test_thermostat_parity.py   # their -m32 legs (no NimBLE needed)
}
docs() {   # ci.yml's `docs` job in Docker (image oc-docs = docs/Dockerfile: doxygen + sphinx + breathe):
           # doxygen firmware/Doxyfile, then the -W site build. Ends with `site -> docs/_build/site`.
  command -v docker >/dev/null || { echo "docs: needs Docker" >&2; exit 1; }
  oc_image oc-docs '' docs/Dockerfile docs/requirements.txt
  docker run --rm --user "$(id -u):$(id -g)" -e HOME=/tmp -e OC_COMMIT="$(git rev-parse HEAD 2>/dev/null || true)" \
    -v "$PWD":/w -w /w oc-docs \
    sh -c 'doxygen --version && sh docs/build_site.sh docs/_build/site'
}
doc_offset() { "$PY" -m pytest tests/test_doc_offset_consistency.py -q -p no:cacheprovider; }
needs_trace() { "$PY" -m pytest tests/test_needs_docstrings.py -q -p no:cacheprovider; }   # every need is autodoc'd
codec_fresh() {   # golden vectors + generated C headers match protocol/dictionary.yaml + overrides
                  # (+ the ESP32 WiFi SM vectors / net_consts.h from tools/wifi_sm_ref.py + wifi_consts.py)
  "$PY" -m tools.gen_codec_vectors --check \
    || { echo "golden codec vectors stale — run: $PY -m tools.gen_codec_vectors"; exit 1; }
  "$PY" -m tools.gen_c_dict --check \
    || { echo "generated C headers stale — run: $PY -m tools.gen_c_dict"; exit 1; }
  "$PY" -m tools.gen_wifi_vectors --check \
    || { echo "WiFi SM golden vectors stale — run: $PY -m tools.gen_wifi_vectors"; exit 1; }
  "$PY" -m tools.gen_semantics_vectors --check \
    || { echo "semantics golden vectors stale — run: $PY -m tools.gen_semantics_vectors"; exit 1; }
  "$PY" -m tools.gen_control_vectors --check \
    || { echo "ESP control vectors stale — run: $PY -m tools.gen_control_vectors"; exit 1; }
  "$PY" -m tools.gen_lora_dict --check \
    || { echo "LoRa TTN formatter stale — run: $PY -m tools.gen_lora_dict"; exit 1; }
}
screenshots() {   # regenerate docs/screenshots from the live UI over the mock (needs Playwright +
                  # Chromium). Local stand-in for the screenshots.yml workflow while Actions is unused.
  "$PY" -m tools.ux_gallery --out docs/screenshots
}
lint() {   # every pre-commit-stage hook over all tracked files (= ci.yml `pre-commit`)
  if command -v pre-commit >/dev/null 2>&1; then pre-commit run --all-files --show-diff-on-failure
  elif "$PY" -m pre_commit --version >/dev/null 2>&1; then "$PY" -m pre_commit run --all-files --show-diff-on-failure
  else echo "lint: pre-commit not installed — run: tools/ci.sh dev"; exit 1; fi
}
typecheck() { "$PY" -m mypy calictl; }   # blocking: all mypy errors resolved 2025-07-28
webcheck() {   # hard gate: the web UIs are un-built JS, so this is their only static check. Each
               # jsconfig.json has checkJs on; `tsc` catches undeclared identifiers ("Cannot find
               # name") that `node --check` (parse only) cannot — one of those once shipped to buspi.
               # Covers the calictl web UI and the ESP32 /device recovery page's inline script. Needs node.
  command -v node >/dev/null || { echo "webcheck: node not found (install Node 22+)"; exit 1; }
  # typescript is pinned (bump deliberately; the 0-error baseline is per compiler version).
  npx --yes -p typescript@7.0.2 tsc --noEmit -p calictl/webui/jsconfig.json
  node --check calictl/webui/app.js && node --check calictl/webui/strings.de.js && node --check calictl/webui/strings.remote.de.js && node --check calictl/webui/semantics_tables.js && node --check calictl/webui/semantics.js && node --check calictl/webui/lora_setup.js && node --check calictl/webui/ttn.js && node --check calictl/webui/lora_decode.js && node --check calictl/webui/remote.js
  _d="$(mktemp -d)"   # the recovery page's script as served (constants substituted, comment lines stripped)
  "$PY" -c 'import re, sys; from tools import gen_c_dict; sys.stdout.write(re.search(r"<script>(.*?)</script>", gen_c_dict.render_web_page(), re.S).group(1))' > "$_d/recovery.js"
  node --check "$_d/recovery.js"
  npx --yes -p typescript@7.0.2 tsc --noEmit --allowJs --checkJs --lib dom,es2021 --target es2021 "$_d/recovery.js"
  rm -rf "$_d"
  echo "web UI typecheck: OK"
}
bridge() { node --test "bridge/test/*.test.mjs"; }   # the Cloudflare Worker (TTN -> hub); node 24 wants a glob, not a dir
dev() {
  "$PY" -m pip install -r requirements-dev.txt
  # The retired .githooks/ hook set core.hooksPath; pre-commit refuses to install while it is set.
  # Relative (".githooks") or absolute ("/…/.githooks", with or without a trailing slash) alike.
  case "$(git config --get core.hooksPath || true)" in
    .githooks | .githooks/ | */.githooks | */.githooks/) git config --unset core.hooksPath;;
  esac
  "$PY" -m pre_commit install   # pre-commit + pre-push (default_install_hook_types)
  echo "dev tooling installed; pre-commit + pre-push hooks active (.pre-commit-config.yaml)"
}

case "${1:-ci}" in
  ci)            lint; test_suite; audit; bridge; echo "local CI: OK";;
  test)          test_suite;;
  cov)           cov;;
  firmware)      firmware;;
  lint)          lint;;
  webcheck)      webcheck;;
  typecheck)     typecheck;;
  audit)         audit;;
  web-fresh)     web_fresh;;
  codec-fresh)   codec_fresh;;
  doc-offset)    doc_offset;;
  needs-trace)   needs_trace;;
  linux)         shift; linux "$@";;
  docs)          docs;;
  screenshots)   screenshots;;
  import-clean)  import_clean;;
  vendor-check)  vendor_check;;
  bridge)        bridge;;
  dev)           dev;;
  *) echo "usage: tools/ci.sh [ci|test|cov|firmware|lint|webcheck|typecheck|audit|web-fresh|codec-fresh|doc-offset|needs-trace|linux|docs|screenshots|import-clean|vendor-check|bridge|dev]"; exit 2;;
esac
