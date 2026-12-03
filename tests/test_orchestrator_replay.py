"""Cross-cutting §8.10 orchestrator replay and --simulate tests."""

from __future__ import annotations

import json
import pathlib
import subprocess
import sys

import pytest

from backend.factory.orchestrator import format_journey_line, simulate_ledger

ROOT = pathlib.Path(__file__).resolve().parents[1]
FIXTURES_DIR = ROOT / "seed" / "evidence" / "fixtures"

FIXTURE_LEDGERS = (
    ("ledger-auto-accept.json", "P7", "accept"),
    ("ledger-revise-accept.json", "P7", "accept"),
    ("ledger-human-escalate.json", "P3", "escalate"),
)


@pytest.mark.parametrize("filename,expected_rule,expected_action", FIXTURE_LEDGERS)
def test_fixture_ledger_replays_exact_decisions(
    filename: str, expected_rule: str, expected_action: str
) -> None:
    ledger = json.loads((FIXTURES_DIR / filename).read_text(encoding="utf-8"))
    summaries = simulate_ledger(ledger)
    assert len(summaries) == 1
    row = summaries[0]
    assert row["allMatched"] is True
    assert row["policyRule"] == expected_rule
    assert row["finalAction"] == expected_action
    assert row["decisions"], "expected at least one replayed orchestrator decision"
    assert all(d["matched"] for d in row["decisions"])
    assert "item=" in row["journeyLine"]
    assert f"rule={expected_rule}" in row["journeyLine"]


def test_format_journey_line_matches_plan_format() -> None:
    line = format_journey_line(
        {
            "itemId": "req-04",
            "route": "bugfix",
            "routeConfidence": 0.82,
            "probe": "pass",
            "gates": "pass",
            "judgeVerdict": "accept",
            "judgeMean": 4.2,
            "policyRule": "P7",
            "rounds": 0,
            "costUsd": 0.21,
            "elapsedSec": 94,
        }
    )
    assert (
        line
        == "item=req-04 route=bugfix(0.82) probe=pass gates=pass judge=accept(4.2) rule=P7 rounds=0 cost=$0.21 time=94s"
    )


def test_cli_request_simulate_replays_without_api_keys() -> None:
    ledger_path = FIXTURES_DIR / "ledger-revise-accept.json"
    proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "backend.cli",
            "request",
            "--simulate",
            "--ledger",
            str(ledger_path),
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert proc.returncode == 0, proc.stderr or proc.stdout
    assert "rule=P7" in proc.stdout
    assert "item=" in proc.stdout
