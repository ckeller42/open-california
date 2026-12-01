#!/usr/bin/env python3
"""Fail when a Mermaid diagram in Sphinx docs (reST or MyST Markdown) is not linked to requirements.

A diagram is linked when either holds:

* it sits inside a sphinx-needs directive (default ``spec``; see ``--needs``) whose options have
  ``:links:`` -- the requirement then shows the diagram as a backlink and it is in ``needflow``;
* a line ``<LABEL>: :need:`ID``` (reST) or ``<LABEL>: {need}`ID``` (MyST) follows within 3 lines
  after the diagram.

``sphinx-build -W`` then fails on ids that do not exist. Finding no diagram at all is an error
(a check that checks nothing must not pass); ``--allow-empty`` turns that off.

Usage: python3 check_diagram_reqs.py [docs-dir] [--label Requirements] [--needs spec,impl]
                                     [--exclude superpowers] [--allow-empty]
       python3 check_diagram_reqs.py --self-test
Exit 1 on a miss.
"""

import re
import sys
from pathlib import Path

SKIP_DIRS = {"_build", "_api", ".venv", "_static", "node_modules"}
RST_DIR = re.compile(r"^(\s*)\.\. ([\w:-]+)::")
FENCE = re.compile(r"^(\s*)(`{3,}|:{3,})\s*(\{[\w:-]+\}|[\w-]+)?")
OPTION = re.compile(r"^\s*:([\w-]+):")


def _req_line(label: str) -> re.Pattern:
    return re.compile(re.escape(label) + r":.*(:need:|\{need\})`[^`]+`")


def _line_after(lines: list[str], last: int, label: str) -> bool:
    pat = _req_line(label)
    return any(pat.search(w) for w in lines[last + 1 : last + 4])


def _has_links(lines: list[str], start: int) -> bool:
    """True if the option block of the directive opened at ``start`` has ``:links:``."""
    for line in lines[start + 1 :]:
        m = OPTION.match(line)
        if not m:
            return False
        if m.group(1) == "links":
            return True
    return False


def misses_rst(text: str, label: str, needs: set[str]) -> tuple[int, list[int]]:
    lines = text.split("\n")
    found, out = 0, []
    for i, line in enumerate(lines):
        m = RST_DIR.match(line)
        if not m or m.group(2) != "mermaid":
            continue
        found += 1
        indent = len(m.group(1))
        inside = False
        want = indent
        for j in range(i - 1, -1, -1):  # the enclosing directives: lower indent, upwards
            pm = RST_DIR.match(lines[j])
            if pm and len(pm.group(1)) < want:
                want = len(pm.group(1))
                if pm.group(2) in needs and _has_links(lines, j):
                    inside = True
                    break
            if want == 0:
                break
        if inside:
            continue
        end = i + 1
        while end < len(lines) and (
            not lines[end].strip() or len(lines[end]) - len(lines[end].lstrip()) > indent
        ):
            end += 1
        last = end - 1
        while last > i and not lines[last].strip():
            last -= 1
        if not _line_after(lines, last, label):
            out.append(i + 1)
    return found, out


def misses_md(text: str, label: str, needs: set[str]) -> tuple[int, list[int]]:
    lines = text.split("\n")
    found, out = 0, []
    stack: list[tuple[str, int, str, bool, int]] = []  # (char, len, name, links, start line)
    for i, line in enumerate(lines):
        m = FENCE.match(line)
        if not m:
            continue
        run, name = m.group(2), (m.group(3) or "").strip("{}")
        if stack and run[0] == stack[-1][0] and len(run) >= stack[-1][1] and not m.group(3):
            ch, n, nm, links, start = stack.pop()  # a closing fence
            if nm == "mermaid":
                if not (any(s[3] for s in stack) or _line_after(lines, i, label)):
                    out.append(start + 1)
            continue
        if stack and stack[-1][2] not in needs and stack[-1][2] != "":
            # inside a code block that is not a directive container: no nesting
            if stack[-1][2] == "mermaid" or not m.group(3) or not m.group(3).startswith("{"):
                continue
        if name == "mermaid":
            found += 1
        stack.append((run[0], len(run), name, name in needs and _has_links(lines, i), i))
    return found, out


def self_test() -> int:
    needs = {"spec"}
    ok_rst = ".. mermaid::\n\n   sequenceDiagram\n   A->>B: x\n\nRequirements: :need:`R_X`\n"
    bad_rst = ".. mermaid::\n\n   sequenceDiagram\n   A->>B: x\n\nSome text.\n"
    in_rst = ".. spec:: States\n   :id: S_X\n   :links: R_X\n\n   .. mermaid::\n\n      stateDiagram-v2\n      a --> b\n\nText.\n"
    nolinks_rst = in_rst.replace("   :links: R_X\n", "")
    assert misses_rst(ok_rst, "Requirements", needs) == (1, [])
    assert misses_rst(bad_rst, "Requirements", needs) == (1, [1])
    assert misses_rst(ok_rst.replace("Requirements", "Anforderungen"), "Anforderungen", needs) == (1, [])
    assert misses_rst(in_rst, "Requirements", needs) == (1, [])
    assert misses_rst(nolinks_rst, "Requirements", needs) == (1, [4])
    ok_md = "# T\n\n```mermaid\nsequenceDiagram\nA->>B: x\n```\n\nRequirements: {need}`R_X`\n"
    bad_md = "# T\n\n```mermaid\nsequenceDiagram\nA->>B: x\n```\n\nText.\n"
    in_md = "````{spec} States\n:id: S_X\n:links: R_X\n\n```mermaid\nstateDiagram-v2\na --> b\n```\n````\n\nText.\n"
    colon_md = in_md.replace("````", ":::")
    dir_md = "```{mermaid}\nflowchart LR\nA --> B\n```\nRequirements: {need}`R_X`\n"
    py_md = "```python\nx = 1\n```\n"
    assert misses_md(ok_md, "Requirements", needs) == (1, [])
    assert misses_md(bad_md, "Requirements", needs) == (1, [3])
    assert misses_md(in_md, "Requirements", needs) == (1, [])
    assert misses_md(colon_md, "Requirements", needs) == (1, [])
    assert misses_md(in_md.replace(":links: R_X\n", ""), "Requirements", needs) == (1, [4])
    assert misses_md(dir_md, "Requirements", needs) == (1, [])
    assert misses_md(py_md, "Requirements", needs) == (0, [])
    assert misses_md(ok_md.replace("{need}", ":need:"), "Requirements", needs) == (1, [])
    print("self-test ok")
    return 0


def main(argv: list[str]) -> int:
    if "--self-test" in argv:
        return self_test()
    opts = {"--label": "Requirements", "--needs": "spec", "--exclude": ""}
    rest, allow_empty, k = [], False, 0
    while k < len(argv):
        a = argv[k]
        if a in opts:
            if k + 1 >= len(argv):
                print(f"{a} needs a value", file=sys.stderr)
                return 2
            opts[a] = argv[k + 1]
            k += 2
            continue
        if a == "--allow-empty":
            allow_empty = True
        else:
            rest.append(a)
        k += 1
    label, needs = opts["--label"], {n for n in opts["--needs"].split(",") if n}
    skip = SKIP_DIRS | {d for d in opts["--exclude"].split(",") if d}
    docs = Path(rest[0] if rest else "docs")
    errors, total, nfiles = [], 0, 0
    for f in sorted([*docs.rglob("*.rst"), *docs.rglob("*.md")]):
        rel = f.relative_to(docs)
        if skip & set(rel.parts):
            continue
        fn = misses_rst if f.suffix == ".rst" else misses_md
        found, bad = fn(f.read_text(encoding="utf-8"), label, needs)
        total += found
        nfiles += bool(found)
        for n in bad:
            errors.append(
                f"{docs}/{rel.as_posix()}:{n}: mermaid diagram not in a linked need "
                f"({'/'.join(sorted(needs))} with :links:) and without a '{label}:' need line"
            )
    for e in errors:
        print(e, file=sys.stderr)
    print(f"checked {total} diagrams in {nfiles} files, {len(errors)} not linked")
    if total == 0 and not allow_empty:
        print(
            f"no mermaid diagram found under {docs} (wrong dir or format?); --allow-empty to accept",
            file=sys.stderr,
        )
        return 1
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
