"""Offline tests for H1 Factory Scorecard (scripts/factory_scorecard.py)."""

from __future__ import annotations

import json
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import factory_scorecard as fs  # noqa: E402


def test_recompute_h1_metrics_from_v2_fixture_ledgers() -> None:
    fixtures_dir = ROOT / "seed" / "evidence" / "fixtures"
    ledgers = [
        (p.name, json.loads(p.read_text(encoding="utf-8")))
        for p in sorted(fixtures_dir.glob("ledger-*.json"))
    ]
    assert len(ledgers) == 3

    # Also test judge/human agreement + humanOverrideRate + repeatFailureRate with controlled extras
    mock_judge_cal = {"providers": {"gemini": {"feature": {"recall": 0.94, "cleanAcceptRate": 1.0}}}}
    mock_router_cal = {"accuracy": 0.92, "escalationPrecision": 1.0, "retrievalRecallAt5": 1.0}
    mock_reviews = [{
        "schema": "forgebench.review/v1",
        "decisions": [
            {"slug": "click-group-subcommand-aliases", "decision": "accept"},
            {"slug": "marshmallow-semver-validator", "decision": "reject"},
        ],
    }]

    sc = fs.build_scorecard(
        ledgers,
        judge_calibration=mock_judge_cal,
        router_calibration=mock_router_cal,
        reviews=mock_reviews,
    )
    ov = sc["overall"]

    # 3 items: req-01 (accepted, 0 rev), req-03 (accepted, 1 rev), req-09 (escalated)
    assert ov["counts"]["proposed"] == 3
    assert ov["counts"]["accepted"] == 2
    assert ov["counts"]["escalated"] == 1
    assert ov["counts"]["rejected"] == 0
    assert ov["yield"] == pytest.approx(2 / 3, abs=1e-4)

    # First-pass: 1 of 2 accepted had 0 revision rounds
    assert ov["firstPassRate"] == pytest.approx(0.5, abs=1e-4)
    # Revision success: 1 item sent for revision (P8), 1 accepted
    assert ov["revisionSuccessRate"] == pytest.approx(1.0, abs=1e-4)

    # Escalation rate by reason
    assert ov["escalationCounts"] == {"needs_clarification": 1}
    assert ov["escalationRate"] == {"needs_clarification": pytest.approx(1 / 3, abs=1e-4)}

    # Human override & judge-human agreement (1 agree, 1 override out of 2 reviewed)
    assert ov["humanOverrideRate"] == pytest.approx(0.5, abs=1e-4)
    assert ov["judgeHumanAgreement"] == pytest.approx(0.5, abs=1e-4)

    # Separate MiniMax & Gemini spend totals
    expected_mm = round(sum(l.get("minimaxCostUsd", 0.0) for _, l in ledgers), 6)
    expected_gem = round(sum(l.get("geminiCostUsd", 0.0) for _, l in ledgers), 6)
    expected_tot = round(expected_mm + expected_gem, 6)
    assert ov["spend"]["minimaxCostUsd"] == pytest.approx(expected_mm, abs=1e-6)
    assert ov["spend"]["geminiCostUsd"] == pytest.approx(expected_gem, abs=1e-6)
    assert ov["spend"]["totalCostUsd"] == pytest.approx(expected_tot, abs=1e-6)
    assert ov["costPerAccepted"] == pytest.approx(expected_tot / 2, abs=1e-5)
    assert ov["minutesPerAccepted"] > 0

    # Calibration summaries forwarded
    assert ov["judgeCalibration"] == {"recordedAt": None, "providers": mock_judge_cal["providers"], "cohensKappa": None}
    assert ov["routerAccuracy"] == mock_router_cal

    # Breakdowns populated
    assert set(sc["byRepo"].keys()) == {"pallets/click", "marshmallow-code/marshmallow"}
    assert set(sc["byTaskType"].keys()) == {"feature", "unclear"}
    assert set(sc["byInstructionStyle"].keys()) == {"business"}
    assert len(sc["byRun"]) == 3


def test_repeat_failure_and_gate_reject_rates() -> None:
    batch1 = {
        "schemaVersion": 2,
        "runId": "r1",
        "recordedAt": "2026-12-04T01:00:00+00:00",
        "profile": "click",
        "repo": "pallets/click",
        "entries": [{
            "itemId": "i1",
            "targetModules": ["src/click/core.py"],
            "accepted": False,
            "status": "rejected",
            "gateRejection": "leak_gate",
            "costUsd": 0.1,
            "minimaxCostUsd": 0.1,
            "geminiCostUsd": 0.0,
            "latencyMs": 60000,
        }],
    }
    batch2 = {
        "schemaVersion": 2,
        "runId": "r2",
        "recordedAt": "2026-12-04T02:00:00+00:00",
        "profile": "click",
        "repo": "pallets/click",
        "entries": [{
            "itemId": "i2",
            "targetModules": ["src/click/core.py"],
            "accepted": False,
            "status": "rejected",
            "gateRejection": "leak_gate",
            "costUsd": 0.1,
            "minimaxCostUsd": 0.1,
            "geminiCostUsd": 0.0,
            "latencyMs": 60000,
        }],
    }
    sc = fs.build_scorecard([("b1", batch1), ("b2", batch2)])
    ov = sc["overall"]
    assert ov["gateRejectCounts"] == {"leak_gate": 2}
    assert ov["gateRejectRate"] == {"leak_gate": 1.0}
    assert ov["repeatFailureRate"] == pytest.approx(0.5, abs=1e-4)


def test_committed_factory_scorecard_matches_recomputation() -> None:
    scorecard_path = ROOT / "seed" / "evidence" / "factory-scorecard.json"
    assert scorecard_path.is_file(), "seed/evidence/factory-scorecard.json must exist"
    committed = json.loads(scorecard_path.read_text(encoding="utf-8"))

    ledgers = fs.discover_default_ledgers(ROOT)
    ev_dir = ROOT / "seed" / "evidence"
    j_cal = json.loads((ev_dir / "judge-calibration.json").read_text(encoding="utf-8")) if (ev_dir / "judge-calibration.json").is_file() else None
    r_cal = json.loads((ev_dir / "router-calibration.json").read_text(encoding="utf-8")) if (ev_dir / "router-calibration.json").is_file() else None
    recomputed = fs.build_scorecard(ledgers, judge_calibration=j_cal, router_calibration=r_cal)

    assert committed["runCount"] == recomputed["runCount"]
    assert committed["overall"] == recomputed["overall"]
    assert committed["spendBreakdown"] == recomputed["spendBreakdown"]
    assert committed["byRepo"] == recomputed["byRepo"]
    assert committed["byTaskType"] == recomputed["byTaskType"]
    assert committed["byInstructionStyle"] == recomputed["byInstructionStyle"]
    assert committed["overall"]["counts"]["proposed"] >= 29
    assert committed["overall"]["counts"]["accepted"] >= 7
