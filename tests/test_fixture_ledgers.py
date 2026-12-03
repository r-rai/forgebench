"""Offline tests verifying Schema-v2 fixture ledgers (G1/G2/G6/G8/G11) and audit_blindness.py."""

from __future__ import annotations

import hashlib
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import audit_blindness as ab  # noqa: E402

FIXTURES_DIR = ROOT / "seed" / "evidence" / "fixtures"
EXPECTED_FIXTURES = (
    "ledger-auto-accept.json",
    "ledger-revise-accept.json",
    "ledger-human-escalate.json",
)


def _canonical_event_hash(event: dict) -> str:
    payload = {k: v for k, v in event.items() if k != "hash"}
    canon = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canon.encode("utf-8")).hexdigest()


def test_fixture_ledgers_hash_chain_and_otel_spans() -> None:
    for fname in EXPECTED_FIXTURES:
        path = FIXTURES_DIR / fname
        assert path.is_file(), f"Missing fixture ledger {fname}"
        ledger = json.loads(path.read_text(encoding="utf-8"))

        assert ledger["schemaVersion"] == 2
        events = ledger["events"]
        assert len(events) >= 2

        expected_prev = "0" * 64
        for idx, ev in enumerate(events, start=1):
            assert ev["seq"] == idx
            assert ev["prevHash"] == expected_prev
            assert ev["hash"] == _canonical_event_hash(ev)
            expected_prev = ev["hash"]

            # G6 OTel GenAI trace span fields
            assert ev["traceId"] == ledger["runId"]
            assert ev["spanId"]
            assert ev["name"]
            assert ev["startTime"] and ev["endTime"]
            attrs = ev["attributes"]
            assert "gen_ai.request.model" in attrs
            assert "gen_ai.usage.input_tokens" in attrs
            assert "gen_ai.usage.output_tokens" in attrs

            # G2 blindness + G1 artifactsShown
            assert ev["blindnessCheck"] == "pass"
            assert isinstance(ev["artifactsShown"], list)

            # G8 decision explanations on orchestrator decisions
            if ev["agent"] == "orchestrator" and ev.get("policyRule"):
                assert ev["explanation"]
                assert isinstance(ev["inputsUsed"], dict) and ev["inputsUsed"]

        assert ledger["headHash"] == expected_prev


def test_audit_blindness_passes_on_committed_v2_ledgers() -> None:
    committed_audit = json.loads(
        (ROOT / "seed" / "evidence" / "blindness-audit.json").read_text(encoding="utf-8")
    )
    assert committed_audit["passed"] is True
    assert committed_audit["totalViolations"] == 0
    assert committed_audit["runsAudited"] >= 3

    paths = ab.discover_v2_ledgers(ROOT)
    recomputed = ab.run_audit(paths, ROOT)
    assert recomputed["passed"] is True
    assert recomputed["totalViolations"] == 0
    assert recomputed["runs"] == committed_audit["runs"]
