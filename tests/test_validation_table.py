"""Tests for scripts/validation_table.py and docs/VALIDATION-EVIDENCE.md freshness."""

from __future__ import annotations

import json
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
DOC = ROOT / "docs" / "VALIDATION-EVIDENCE.md"


def test_validation_table_check_and_contents() -> None:
    proc = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "validation_table.py"), "--check"],
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stderr

    text = DOC.read_text(encoding="utf-8")
    seed = json.loads((ROOT / "seed" / "demo-data.json").read_text(encoding="utf-8"))
    click_feature = [
        t["slug"] for t in seed["tasks"] if t.get("repo") == "pallets/click" and t.get("taskType") == "feature"
    ]
    marshmallow_feature = [
        t["slug"] for t in seed["tasks"] if t.get("repo") == "marshmallow-code/marshmallow" and t.get("taskType") == "feature"
    ]
    assert len(click_feature) == 11
    assert len(marshmallow_feature) == 4
    for slug in click_feature + marshmallow_feature:
        assert slug in text, f"missing {slug} in docs/VALIDATION-EVIDENCE.md"
