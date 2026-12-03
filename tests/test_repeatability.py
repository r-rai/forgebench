"""Repeatability evidence tests for seed/evidence/repeatability.json (W5).

Offline tests only: verify the committed repeatability ledger and pure helper
functions without invoking Docker or network APIs.
"""

from __future__ import annotations

import importlib.util
import json
import math
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "seed" / "evidence"
HARBOR_TASKS_DIR = ROOT / "harbor_tasks"


def _script():
    spec = importlib.util.spec_from_file_location("repeatability", ROOT / "scripts" / "repeatability.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _slugs() -> list[str]:
    return sorted(
        p.name for p in HARBOR_TASKS_DIR.iterdir()
        if p.is_dir() and not p.name.startswith(".") and (p / "task.toml").is_file()
    )


def test_repeatability_evidence_covers_every_task():
    rep_path = EVIDENCE / "repeatability.json"
    assert rep_path.is_file(), "re-run scripts/repeatability.py"
    data = json.loads(rep_path.read_text(encoding="utf-8"))

    expected_slugs = _slugs()
    grader = data["grader"]
    summary = grader["summary"]
    rows = grader["tasks"]

    assert [r["slug"] for r in rows] == expected_slugs
    assert summary["taskCount"] == len(expected_slugs)
    assert summary["trialsPerAgent"] >= 3
    assert summary["allNopZero"] is True
    assert summary["allOracleOne"] is True
    assert summary["zeroVarianceTasks"] == len(expected_slugs)
    assert summary["maxVariance"] == 0.0

    for row in rows:
        assert len(row["nopRewards"]) >= 3
        assert len(row["oracleRewards"]) >= 3
        assert all(r == 0.0 for r in row["nopRewards"])
        assert all(r == 1.0 for r in row["oracleRewards"])
        assert row["nopVariance"] == 0.0
        assert row["oracleVariance"] == 0.0
        assert row["zeroVariance"] is True

    pkg = data["packaging"]
    assert pkg["packageCount"] == 5
    assert pkg["treesIdentical"] is True
    assert pkg["matchesCommittedCurated"] is True
    assert len(pkg["run1Sha256"]) == 64
    assert pkg["run1Sha256"] == pkg["run2Sha256"]
    assert data["summary"]["graderZeroVariance"] is True
    assert data["summary"]["packagingIdentical"] is True
    assert data["summary"]["matchesCommittedCurated"] is True


def test_repeatability_helpers(tmp_path: pathlib.Path):
    mod = _script()
    assert mod.reward_variance([0.0, 0.0, 0.0]) == 0.0
    assert mod.reward_variance([1.0, 1.0, 1.0]) == 0.0
    assert math.isinf(mod.reward_variance([]))
    assert math.isinf(mod.reward_variance([1.0, None, 1.0]))
    assert mod.reward_variance([0.0, 1.0]) == 0.25

    tree_a = tmp_path / "a"
    tree_b = tmp_path / "b"
    for d in (tree_a, tree_b):
        (d / "sub").mkdir(parents=True)
        (d / "sub" / "hello.txt").write_text("hello\n", encoding="utf-8")
        sh = d / "run.sh"
        sh.write_text("#!/bin/sh\necho ok\n", encoding="utf-8")
        sh.chmod(0o755)
        (d / "__pycache__").mkdir()
        (d / "__pycache__" / "junk.pyc").write_bytes(b"pyc")

    sha_a, man_a = mod.hash_directory_tree(tree_a)
    sha_b, man_b = mod.hash_directory_tree(tree_b)
    assert sha_a == sha_b
    assert man_a == man_b
    assert "__pycache__/junk.pyc" not in man_a
    assert man_a["run.sh"].startswith("1:")
    assert man_a["sub/hello.txt"].startswith("0:")

    # Executable bit change changes tree hash.
    (tree_b / "run.sh").chmod(0o644)
    sha_b_mode, _ = mod.hash_directory_tree(tree_b)
    assert sha_b_mode != sha_a

    # Byte content change changes tree hash.
    (tree_b / "run.sh").chmod(0o755)
    (tree_b / "sub" / "hello.txt").write_text("hello!\n", encoding="utf-8")
    sha_b_bytes, _ = mod.hash_directory_tree(tree_b)
    assert sha_b_bytes != sha_a
