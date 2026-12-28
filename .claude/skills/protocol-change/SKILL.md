---
name: protocol-change
description: Use when editing protocol/dictionary.yaml, protocol/signals.yaml, or calictl/overrides.py — any protocol-fact change (new/moved field, scale, valid set, frame length, catalog decision). These files fan out into generated artifacts and guardrails that fail CI when stale.
---

# Protocol change — the regen + guardrail fan-out

One edit to the protocol facts touches several DERIVED artifacts. CI (`codec-parity`,
`test`) and the `codec-fresh` pre-commit hook enforce freshness mechanically — this skill is the
order of operations so you fix things forward instead of chasing red CI.

## The fan-out map

| You edited | Must regenerate / update | Enforced by |
|---|---|---|
| `protocol/dictionary.yaml` | golden vectors + C header + semantics/control vectors (below) + a catalog decision per new field | `codec-parity` CI, `codec-fresh` pre-commit hook, `test_signal_coverage` |
| `calictl/overrides.py` (offsets/ranges/frame bytes) | golden vectors + C header + semantics/control vectors | `codec-parity` CI, `codec-fresh` pre-commit hook |
| `protocol/signals.yaml` (catalog) | semantics emit + dashboard if surfacing changed; `gen_signal_matrix`, `gen_features` | `test_signal_coverage`, auditor |

## Steps (in order)

1. **Make the protocol edit.** Remember: `vehicle` (char 1004) is HAND-ADDED to
   `dictionary.yaml` — `tools/extract_protocol.py` does NOT emit it, preserve it on
   any regen of the dictionary itself.
2. **Regenerate the codec artifacts** (REQUIRED after any dictionary/overrides edit):

   ```
   python3 -m tools.gen_codec_vectors     # tests/vectors/camper_codec.json
   python3 -m tools.gen_c_dict            # csrc/codec_dict.h — NEVER hand-edit
   python3 -m tools.gen_semantics_vectors # tests/vectors/semantics.json (webui twin)
   python3 -m tools.gen_control_vectors   # tests/vectors/control.json (ESP control)
   python3 -m tools.gen_lora_dict
   python3 -m tools.gen_frame_layouts --out docs/protocol/frame-layouts.md
   python3 -m tools.gen_wireshark_dissector --out docs/protocol/vwcamper.lua
   python3 -m tools.gen_signal_matrix --out docs/protocol/signal-matrix.md
   python3 -m tools.gen_features
   ```

   Stage every output with your change. Verify: `tools/ci.sh codec-fresh` exits 0 (runs all six `--check`s; the pages under `docs/` are checked by the test suite).
   Generation fails loudly (that's correct, fix the cause) if a pinned-length control
   function has an unplaced field or a valid value ≥ 32.
3. **Catalog every new/changed field** — edit `protocol/signals.yaml` (`python3 -m tools.audit_signals --seed`
   stubs new fields with a `TODO` reason to replace) (`surface` needs a `name`, `omit` needs a `reason`).
   A dropped/unaccounted field fails `tests/test_signal_coverage.py`.
4. **If a SURFACED signal changed**: emit it in `calictl/semantics.py`, then follow
   the `add-signal` skill (dashboard + auditor). Grafana dashboards do NOT
   auto-update.
5. **Run the guardrails**:

   ```
   python3 -m pytest tests/test_codec_vectors.py tests/test_gen_c_dict.py \
       tests/test_codec_parity.py tests/test_signal_coverage.py -q
   DECOMPILE_SRC=~/src/californiaontour-5.4.0/raw/sources python3 -m tools.audit_signals --report   # on buspi, RAW tree of the current decompile
   python3 -m pytest tests/ -q                                        # full suite
   ```

6. **Docs**: prose citing `Field@offset` is pinned by `test_doc_offset_consistency` —
   update `docs/business-logic/` notes + `evidence-ledger.md` if the meaning changed
   (the finding-artifact-sync hook lists the mirror targets).

## Gotchas

- The vectors/header are **byte-pinned**: even a comment-only reflow of
  `dictionary.yaml` that changes parsed fields regenerates differently — always run
  step 2 rather than reasoning about whether it's needed.
- Semantics correctness is NOT auto-checked (only presence + scale). An inverted or
  combined app getter needs manual polarity verification against `ui/screens/*.yaml`
  / the decompiled getter — see AGENTS.md "Semantics correctness".
- The C side ships raw fields; `semantics.py` is deliberately NOT ported. Scale or
  enum changes belong in Python semantics + the signals catalog, never in `csrc/`.
