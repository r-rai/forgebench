"""Tests for scripts/variation_matrix.py and W12 difficulty byTaskType grouping."""

from __future__ import annotations

import json
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]


def test_variation_matrix_check_and_consistency() -> None:
    proc = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "variation_matrix.py"), "--check"],
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stderr

    var_path = ROOT / "seed" / "evidence" / "variation.json"
    var = json.loads(var_path.read_text(encoding="utf-8"))
    total = var["totalTasks"]
    assert total >= 19
    assert sum(var["byRepo"].values()) == total
    assert sum(var["byTaskType"].values()) == total
    assert sum(var["byStyle"].values()) == total
    assert sum(var["byDimension"].values()) == total
    assert sum(c["count"] for c in var["cells"]) == total

    diff_path = ROOT / "seed" / "evidence" / "difficulty.json"
    diff = json.loads(diff_path.read_text(encoding="utf-8"))
    assert "byTaskType" in diff
    for tt, expected_cnt in var["byTaskType"].items():
        assert tt in diff["byTaskType"]
        assert diff["byTaskType"][tt]["total"] == expected_cnt
