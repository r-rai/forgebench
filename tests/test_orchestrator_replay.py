"""Cross-cutting §8.10 orchestrator replay and --simulate tests."""

from __future__ import annotations

import json
import pathlib
import subprocess
import sys

import pytest

from backend.factory.governance.ledger import verify_ledger
from backend.factory.orchestrator import format_journey_line, simulate_ledger

ROOT = pathlib.Path(__file__).resolve().parents[1]
EVIDENCE_DIR = ROOT / "seed" / "evidence"
FIXTURES_DIR = EVIDENCE_DIR / "fixtures"

# Disclosed historical policy-evolution divergence: P13 was updated to yield to P10 once panel_votes exist.
KNOWN_REPLAY_DIVERGENCES: dict[str, list[tuple[str, str, str, str, str]]] = {
    "factory-run-business-marshmallow.json": [
        ("prop-01", "P13", "panel", "P10", "escalate"),
    ],
}


def _discover_v2_evidence_ledgers() -> list[pathlib.Path]:
    candidates = sorted(EVIDENCE_DIR.glob("factory-run-*.json"))
    req_run = EVIDENCE_DIR / "request-run.json"
    if req_run.is_file():
        candidates.append(req_run)
    out: list[pathlib.Path] = []
    for path in sorted(candidates, key=lambda p: p.name):
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict) and data.get("schemaVersion") == 2 and data.get("events"):
            out.append(path)
    return out


V2_EVIDENCE_LEDGERS = _discover_v2_evidence_ledgers()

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


def test_simulate_replays_early_reject_events_without_orchestrator_event() -> None:
    from backend.factory.orchestrator import simulate_ledger

    ledger = {
        "schemaVersion": 2,
        "runId": "run-early-reject",
        "traceId": "early-reject-trace",
        "events": [
            {
                "itemId": "prop-01",
                "agent": "head0",
                "round": 0,
                "name": "head0_reject",
                "verdict": "reject",
                "parsedOutput": {"passed": False, "reason": "APITimeoutError: Request timed out."},
                "costUsd": 0.0,
                "seq": 1,
            },
            {
                "itemId": "prop-02",
                "agent": "specialist",
                "round": 1,
                "name": "dual_head_reject",
                "verdict": "reject",
                "parsedOutput": {"taskType": "feature", "reason": "heads disagreed"},
                "costUsd": 0.04,
                "seq": 2,
            },
        ],
    }
    summaries = simulate_ledger(ledger)
    assert len(summaries) == 2
    for row in summaries:
        assert row["gates"] == "fail"
        assert row["policyRule"] == "P1"
        assert row["finalAction"] == "reject"


def test_generate_propose_defaults_to_orchestrated_and_legacy_disables(monkeypatch, tmp_path) -> None:
    from types import SimpleNamespace
    import backend.cli as cli_mod
    from backend.factory.profile import load_profile

    monkeypatch.setenv("MINIMAX_API_KEY", "dummy-key-for-unit-test")
    parser = cli_mod.build_parser()
    prof = load_profile("click")

    cartographer = SimpleNamespace(profile=prof)
    verifier = SimpleNamespace()
    packager = SimpleNamespace()
    synthesizer = SimpleNamespace(
        propose_contract=lambda *a, **kw: SimpleNamespace(
            passed=False,
            contract=None,
            rejection_reason="unit_test_stop",
            model_used="MiniMax-M3",
            attempts=[],
            prompt_tokens=0,
            completion_tokens=0,
            reasoning_tokens=0,
            cost_usd=0.0,
            latency_ms=0,
        )
    )

    for flag_set in ([], ["--legacy"]):
        out_ledger = tmp_path / ("default.json" if not flag_set else "legacy.json")
        args = parser.parse_args([
            "generate", "--profile", "click", "--propose", "1", "--live",
            "--ledger-out", str(out_ledger),
            *flag_set,
        ])
        rc = cli_mod._cmd_generate_propose(
            args,
            output_dir=tmp_path / "out",
            cartographer=cartographer,
            verifier=verifier,
            synthesizer=synthesizer,
            packager=packager,
            p2p_files=["tests/test_basic.py"],
            p2p_checksums={"tests/test_basic.py": "abc"},
            integrity={"p2pBaselineCount": 1},
        )
        assert rc == 1
        data = json.loads(out_ledger.read_text(encoding="utf-8"))
        if not flag_set:
            assert data.get("schemaVersion") == 2
            assert data.get("mode") == "orchestrated"
            assert any(e.get("agent") == "orchestrator" and e.get("policyRule") == "P1" for e in data.get("events", []))
        else:
            assert data.get("schemaVersion", 1) == 1
            assert data.get("mode") == "propose"


def test_v2_evidence_ledger_inventory_count() -> None:
    assert len(V2_EVIDENCE_LEDGERS) == 26


@pytest.mark.parametrize("ledger_path", V2_EVIDENCE_LEDGERS, ids=lambda p: p.name)
def test_all_v2_evidence_ledgers_replay_exact_or_disclosed_divergence(
    ledger_path: pathlib.Path,
) -> None:
    ledger = json.loads(ledger_path.read_text(encoding="utf-8"))
    ok_chain, errs = verify_ledger(ledger)
    assert ok_chain and not errs, f"{ledger_path.name} failed G11 integrity check: {errs}"

    summaries = simulate_ledger(ledger)
    assert summaries, f"{ledger_path.name} produced no item summaries"

    mismatches = [
        (
            row["itemId"],
            dec["recordedRule"],
            dec["recordedAction"],
            dec["replayedRule"],
            dec["replayedAction"],
        )
        for row in summaries
        for dec in row.get("decisions") or []
        if not dec.get("matched")
    ]

    expected_div = KNOWN_REPLAY_DIVERGENCES.get(ledger_path.name)
    if expected_div is not None:
        assert mismatches == expected_div
    else:
        assert mismatches == [], f"{ledger_path.name} replay mismatches: {mismatches}"
        assert all(row["allMatched"] for row in summaries)
