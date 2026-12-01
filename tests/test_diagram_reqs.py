"""Every Mermaid diagram of the product docs is linked to the requirements it shows.

.. req:: Every product-docs diagram sits in a spec need that links requirements
   :id: R_DIAGRAMS_LINKED

   Each Mermaid diagram of the documentation site (``docs/building-the-docs.md`` "Diagrams
   and requirements") shall sit in a ``spec`` need with ``:links:`` to the ``R_`` ids it shows, so
   a requirement page lists its diagrams as backlinks. ``tools/check_diagram_reqs.py`` checks
   this; the lab notes in ``docs/business-logic/`` are out of scope (the evidence build has no
   requirements to link).
"""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CHECK = [sys.executable, str(ROOT / "tools" / "check_diagram_reqs.py")]


def _run(*args):
    return subprocess.run([*CHECK, *args], cwd=ROOT, capture_output=True, text=True)


def test_the_checker_catches_an_unlinked_diagram():
    """The checker passes its own known-good and known-bad fixtures.

    .. test:: The diagram checker fails on an unlinked diagram
       :id: T_DIAGRAMS_CHECKER
       :links: R_DIAGRAMS_LINKED
    """
    r = _run("--self-test")
    assert r.returncode == 0, r.stdout + r.stderr


def test_every_product_diagram_is_linked():
    """No Mermaid diagram of the product docs lacks a linked spec need.

    .. test:: Every product-docs diagram is linked to requirements
       :id: T_DIAGRAMS_LINKED
       :links: R_DIAGRAMS_LINKED
    """
    r = _run("docs", "--exclude", "superpowers,business-logic")
    assert r.returncode == 0, r.stdout + r.stderr
