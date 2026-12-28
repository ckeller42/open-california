"""Guard: the sphinx-needs objects authored in docstrings are well-formed and actually render.

``sphinx -W`` only sees needs in objects that ``docs/api.md`` autodocs (inside its eval-rst blocks); a ``.. test::`` in a
module nobody autodocs (or whose options cleandoc pushed out of the directive) silently drops out
of the trace. This walks every docstring under calictl/, tools/, tests/ with ``ast`` (no imports)
and checks, after ``inspect.cleandoc`` (what autodoc's ``prepare_docstring`` does):

- each ``.. req::``/``.. test::`` has an indented ``:id:`` option with the R_/T_ prefix,
- ids are unique, every ``:links:`` target is an existing R_ id,
- the docstring's owner is rendered by an ``auto*::`` directive in docs/api.md,
- every requirement (docstring, docs page, firmware header) has a linking Python or Swift test, and
  every test has a link; the known gaps are in ``UNTRACED``.
"""

import ast
import inspect
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DIRECTIVE = re.compile(r"^(\s*)\.\. (req|test)::")
OPTION = re.compile(r"^\s*:(\w+):\s*(.*)$")
PREFIX = {"req": "R_", "test": "T_"}
# Known trace gaps and why. An entry whose gap is closed (or whose id is gone) fails too: delete it then.
UNTRACED = {
    "R_FW_EXAMPLE": "the comment template in docs/building-the-docs.md, not a requirement",
    "R_BUSPI_DEPLOY": "only install.sh's dry run is tested, not the service, the file modes or the tailnet",
    "R_FW_FIRST_FLASH": "no test of the merged image; checked by hand on a new board",
    "R_FW_TEST_TIERS": "describes the test tiers themselves",
    **dict.fromkeys(
        (
            "T_FW_LORA_CMD T_FW_LORA_CMD_APP T_FW_LORA_CMD_CTR T_FW_LORA_CMD_FAILCLOSED T_FW_LORA_CMD_LEN "
            "T_FW_LORA_CMD_PHONES T_FW_LORA_CMD_REPLAY T_FW_LORA_CMD_TAG T_FW_LORA_CMD_TICK "
            "T_FW_LORA_CMD_WAIT T_FW_LORA_CMD_BOUND T_FW_LORA_CMD_OFF T_FW_COMMAND_DROPS_LORA"
        ).split(),
        "no requirement covers the LoRa commands (FPort 20)",
    ),
    **dict.fromkeys(
        (
            "T_MOCK_LIGHT_ECHO_LIES T_MOCK_LIGHT_NO_HEARTBEAT T_MOCK_LIGHT_ALL_LIGHTS T_MOCK_WATER_MEASUREMENT_GATE "
            "T_MOCK_REFUSES_CAMPING_WHILE_DRIVING T_MOCK_REFUSES_ROOF_LAMP_WHEN_DOWN "
            "T_MOCK_REFUSES_COOLER_TIMER_WHEN_ON T_MOCK_ARM_LAPSES T_MOCK_CRANK_DROP"
        ).split(),
        "R_FAKE_UNIT_FIDELITY does not name this unit behaviour",
    ),
    "T_E2E_LIGHT_ALL_LIGHTS": "no requirement covers the All-lights switch",
    "T_E2E_LIGHT_WAKEUP_AREA_LAYOUT": "no requirement covers the layout; R_LIGHT_WAKEUP is the frame",
}


def _docstrings(tree):
    """Yield ``(qualname, docstring)`` for the module (qualname ``""``) and every def/class."""

    def walk(node, prefix):
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                qual = prefix + child.name
                doc = ast.get_docstring(child, clean=False)
                if doc:
                    yield qual, doc
                yield from walk(child, qual + ".")

    doc = ast.get_docstring(tree, clean=False)
    if doc:
        yield "", doc
    yield from walk(tree, "")


def _needs(doc):
    """Parse the needs in one docstring -> list of (kind, options-dict)."""
    lines = inspect.cleandoc(doc).splitlines()
    out = []
    for i, line in enumerate(lines):
        m = DIRECTIVE.match(line)
        if not m:
            continue
        indent, opts = len(m.group(1)), {}
        for nxt in lines[i + 1 :]:
            if not nxt.strip() or len(nxt) - len(nxt.lstrip()) <= indent:
                break  # options must be indented under the directive, before the first blank line
            om = OPTION.match(nxt)
            if om:
                opts[om.group(1)] = om.group(2).strip()
        out.append((m.group(2), opts))
    return out


def _collect():
    needs = []  # (where, module, qualname, kind, opts)
    for top in ("calictl", "tools", "tests"):
        for path in sorted((ROOT / top).rglob("*.py")):
            rel = path.relative_to(ROOT)
            if {"site-packages", "venv", ".venv"} & set(rel.parts):
                continue  # a local virtualenv under tools/ is not our source (and may be py2)
            module = ".".join(rel.with_suffix("").parts)
            for qual, doc in _docstrings(ast.parse(path.read_text(encoding="utf-8"))):
                for kind, opts in _needs(doc):
                    needs.append(("%s:%s" % (rel, qual or "<module>"), module, qual, kind, opts))
    return needs


def _api_directives():
    """docs/api.md (eval-rst blocks) -> list of (directive, target, options-dict)."""
    out = []
    for line in (ROOT / "docs" / "api.md").read_text(encoding="utf-8").splitlines():
        m = re.match(r"^\.\. auto(\w+):: (\S+)", line)
        if m:
            out.append((m.group(1), m.group(2), {}))
        elif out and (om := OPTION.match(line)) and line.startswith(" "):
            out[-1][2][om.group(1)] = om.group(2).strip()
    return out


def _rendered(module, qual, api):
    """Is the docstring at ``module``/``qual`` emitted by some autodoc directive in api.md?"""
    target = module + ("." + qual if qual else "")
    public = not any(p.startswith("_") for p in qual.split(".") if p)
    for kind, tgt, opts in api:
        if tgt == target:
            return True
        if kind == "module" and tgt == module and (not qual or ("no-members" not in opts and public)):
            return True
        if kind == "class" and qual and target.startswith(tgt + ".") and "members" in opts:
            listed = [m.strip() for m in opts["members"].split(",") if m.strip()]
            if (not listed and public) or qual.split(".")[-1] in listed:
                return True
    return False


NEEDS = _collect()


def test_needs_exist():
    assert len(NEEDS) > 50, "parser found suspiciously few needs: %d" % len(NEEDS)


def test_every_need_has_a_prefixed_id():
    bad = [
        "%s: .. %s:: has %s"
        % (
            w,
            k,
            "no :id: (options not indented under the directive?)"
            if "id" not in o
            else "id %r without the %s prefix" % (o["id"], PREFIX[k]),
        )
        for w, _m, _q, k, o in NEEDS
        if not o.get("id", "").startswith(PREFIX[k])
    ]
    assert not bad, "malformed sphinx-needs in docstrings:\n" + "\n".join(bad)


def test_need_ids_are_unique():
    seen, dupes = {}, []
    for w, _m, _q, _k, o in NEEDS:
        if "id" in o:
            if o["id"] in seen:
                dupes.append("%s: %s (also %s)" % (w, o["id"], seen[o["id"]]))
            seen[o["id"]] = w
    assert not dupes, "duplicate need ids:\n" + "\n".join(dupes)


def _doc_reqs():
    """{id: status} of the R_ (and AD_ decision) needs authored directly in the rendered docs pages (firmware.md,
    cross-language-codec.md) and in the firmware headers' ``embed:rst`` blocks (rendered by Breathe on
    docs/firmware-api.rst). The status is "" without a ``:status:`` line after the ``:id:``."""
    paths = [
        p
        for p in (ROOT / "docs").rglob("*.md")
        if not {"_build", "business-logic", "superpowers"} & set(p.relative_to(ROOT).parts)
    ]
    paths += (ROOT / "firmware" / "components" / "cali_core" / "include").glob("*.h")
    found = {}
    for p in paths:
        need = r"^[ *]*:id:\s*((?:R|AD)_\w+)((?:\n[ *]*:\w+:.*)*)"
        for rid, opts in re.findall(need, p.read_text(encoding="utf-8"), re.M):
            status = re.search(r":status:\s*(\w+)", opts)
            found[rid] = status.group(1) if status else ""
    return found


def _split(ids):
    return [i for i in re.split(r"[,\s]+", ids) if i]


def test_every_requirement_has_a_test_and_every_test_a_requirement():
    """A requirement with status ``open`` (not built yet) or ``retired`` needs no test."""
    from tools import swift_needs

    status = {o["id"]: o.get("status", "") for _w, _m, _q, k, o in NEEDS if k == "req" and "id" in o}
    status.update((i, s) for i, s in _doc_reqs().items() if i.startswith("R_"))
    links = {
        o["id"]: _split(o.get("links", "") + "," + o.get("verifies", ""))
        for _w, _m, _q, k, o in NEEDS
        if k == "test" and "id" in o
    }
    swift, _errors = swift_needs.scan(ROOT / "ios", swift_needs.known_ids(ROOT))
    links.update(
        (i, [*n.get("links", ()), *n.get("verifies", ())]) for i, n in swift.items() if n["type"] == "test"
    )
    tested = {r for targets in links.values() for r in targets}
    gaps = {r for r, s in status.items() if r not in tested and s not in ("open", "retired")}
    gaps |= {t for t, targets in links.items() if not targets}
    new, stale = sorted(gaps - set(UNTRACED)), sorted(set(UNTRACED) - gaps)
    assert not new, "requirement without a test, or test without :links: (add the link):\n" + "\n".join(new)
    assert not stale, "traced or gone, delete from UNTRACED:\n" + "\n".join(stale)


def test_links_resolve_to_requirements():
    reqs = {o["id"] for _w, _m, _q, k, o in NEEDS if k == "req" and "id" in o} | set(_doc_reqs())
    bad = [
        "%s: %s links to unknown %s" % (w, o.get("id"), t)
        for w, _m, _q, _k, o in NEEDS
        for t in re.split(r"[,\s]+", o.get("links", ""))
        if t and t not in reqs
    ]
    assert not bad, "dangling :links: targets:\n" + "\n".join(bad)


def test_every_need_is_autodocd_in_api_md():
    api = _api_directives()
    bad = sorted({"%s (%s)" % (w, o.get("id")) for w, m, q, _k, o in NEEDS if not _rendered(m, q, api)})
    assert not bad, (
        "needs whose docstring docs/api.md never renders (add an auto*:: directive, else the "
        "need silently drops out of the sphinx-needs trace):\n" + "\n".join(bad)
    )


def test_swift_tags_resolve():
    """Swift ``- Requirement:``/``- Verifies:`` tags name existing R_/AD_ ids; a ``- Test:`` has ``- Verifies:``."""
    from tools import swift_needs

    known = swift_needs.known_ids(ROOT)
    _needs, errors = swift_needs.scan(ROOT / "ios", known)
    assert not errors, "\n".join(errors)
