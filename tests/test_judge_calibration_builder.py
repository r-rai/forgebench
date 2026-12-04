"""Offline unit tests for scripts/judge_calibration.py 4-corruption builder (--dry-run)."""

from __future__ import annotations

import json
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import judge_calibration as jc  # noqa: E402


def test_deterministic_20_case_builder() -> None:
    seed = json.loads((ROOT / "seed" / "demo-data.json").read_text(encoding="utf-8"))
    tasks = jc.select_accepted_tasks(seed, task_type="feature", max_tasks=4)
    assert len(tasks) == 4

    cases_run1 = jc.build_calibration_cases(tasks, task_type="feature")
    cases_run2 = jc.build_calibration_cases(tasks, task_type="feature")
    assert cases_run1 == cases_run2
    assert len(cases_run1) == 20

    clean = [c for c in cases_run1 if c["corruption"] == "clean"]
    assert len(clean) == 4
    assert all(c["expectedFlagged"] is False for c in clean)

    for ctype in jc.CORRUPTION_TYPES:
        subset = [c for c in cases_run1 if c["corruption"] == ctype]
        assert len(subset) == 4
        assert all(c["expectedFlagged"] is True for c in subset)

    # Verify each corruption actually mutates the task meaningfully
    by_slug_clean = {c["slug"]: c for c in clean}
    for c in cases_run1:
        orig = by_slug_clean[c["slug"]]
        if c["corruption"] == "drop_criterion":
            assert len(c["instructionMd"]) < len(orig["instructionMd"])
            assert "## Grading Rules" in c["instructionMd"]
        elif c["corruption"] == "paste_patch_line":
            assert c["injectedPatchLine"] in c["instructionMd"]
            assert c["injectedPatchLine"] not in orig["instructionMd"]
        elif c["corruption"] == "relabel_refactor":
            assert c["taskType"] == "refactor"
            assert orig["taskType"] == "feature"
        elif c["corruption"] == "vague_rewrite":
            assert c["instructionMd"] != orig["instructionMd"]
            assert "appropriately" in c["instructionMd"].lower()


def test_score_provider_and_cohens_kappa() -> None:
    # Perfect detection on 20 cases
    seed = json.loads((ROOT / "seed" / "demo-data.json").read_text(encoding="utf-8"))
    tasks = jc.select_accepted_tasks(seed, task_type="feature", max_tasks=4)
    cases = jc.build_calibration_cases(tasks)

    perfect = [
        {
            "caseId": c["caseId"],
            "slug": c["slug"],
            "corruption": c["corruption"],
            "expectedFlagged": c["expectedFlagged"],
            "flagged": c["expectedFlagged"],
        }
        for c in cases
    ]
    metrics = jc.score_provider_results(perfect)
    assert metrics["recall"] == 1.0
    assert metrics["cleanAcceptRate"] == 1.0
    assert metrics["precision"] == 1.0
    assert metrics["meetsTargets"] is True
    assert metrics["recommendedP9Mode"] == "enforce"

    # Below 0.75 recall keeps P9 in advisory
    missed = [dict(r) for r in perfect]
    for r in missed:
        if r["corruption"] in {"drop_criterion", "vague_rewrite"}:
            r["flagged"] = False
    low_metrics = jc.score_provider_results(missed)
    assert low_metrics["recall"] == 0.5
    assert low_metrics["meetsTargets"] is False
    assert low_metrics["recommendedP9Mode"] == "advisory"

    kappa = jc.compute_cohens_kappa([r["flagged"] for r in perfect], [r["flagged"] for r in perfect])
    assert kappa == 1.0


def test_dry_run_cli_offline() -> None:
    proc = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "judge_calibration.py"), "--dry-run"],
        capture_output=True,
        text=True,
        check=True,
    )
    out = json.loads(proc.stdout)
    assert out["mode"] == "dry_run"
    assert out["totalCases"] == 20
    assert out["cleanCases"] == 4
    assert out["corruptedCases"] == 16


def test_bugfix_20_case_builder() -> None:
    seed = json.loads((ROOT / "seed" / "demo-data.json").read_text(encoding="utf-8"))
    tasks = jc.select_accepted_tasks(seed, task_type="bugfix", max_tasks=4)
    assert len(tasks) == 4
    cases = jc.build_calibration_cases(tasks, task_type="bugfix")
    assert len(cases) == 20
    clean_by_slug = {c["slug"]: c for c in cases if c["corruption"] == "clean"}
    for c in cases:
        if c["corruption"] == "drop_criterion":
            assert len(c["instructionMd"]) < len(clean_by_slug[c["slug"]]["instructionMd"])
        elif c["corruption"] == "relabel_refactor":
            assert c["taskType"] == "refactor"
