"""Tests for scripts/failure_gallery.py and docs/FAILURE-GALLERY.md freshness."""

from __future__ import annotations

import json
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
DOC = ROOT / "docs" / "FAILURE-GALLERY.md"


def test_failure_gallery_check_and_verbatim_reasons() -> None:
    proc = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "failure_gallery.py"), "--check"],
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stderr

    text = DOC.read_text(encoding="utf-8")
    rows = [
        line
        for line in text.splitlines()
        if line.startswith("| `") and "seed/evidence/" in line
    ]
    assert len(rows) == 5, f"Expected 5 failure gallery rows, got {len(rows)}"

    gates: set[str] = set()
    for row in rows:
        parts = [c.strip() for c in row.strip("|").split("|")]
        assert len(parts) == 5
        gate = parts[2]
        reason = parts[3].strip("`").replace("\\|", "|")
        m = re.search(r"seed/evidence/[^`)\s]+\.json", parts[4])
        assert m, f"missing run file path in {parts[4]!r}"
        ledger = json.loads((ROOT / m.group(0)).read_text(encoding="utf-8"))
        reasons_in_ledger = [
            str(e.get("rejectionReason") or "")
            for e in ledger.get("entries", [])
            if not e.get("accepted")
        ]
        assert reason in reasons_in_ledger, f"reason {reason!r} not verbatim in {m.group(0)}"
        gates.add(gate)

    assert len(gates) == 5, f"Expected 5 distinct gates, got {gates}"
