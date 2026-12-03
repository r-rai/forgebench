"""Cross-cutting G11 hash-chain ledger integrity tests."""

from __future__ import annotations

import copy
import json
import pathlib

from backend.factory.governance.ledger import verify_ledger

ROOT = pathlib.Path(__file__).resolve().parents[1]
FIXTURES_DIR = ROOT / "seed" / "evidence" / "fixtures"


def test_all_committed_v2_ledgers_verify_and_tampering_fails() -> None:
    v2_files = sorted(FIXTURES_DIR.glob("ledger-*.json"))
    assert len(v2_files) >= 3
    for p in v2_files:
        ledger = json.loads(p.read_text(encoding="utf-8"))
        assert ledger.get("schemaVersion") == 2
        ok, errs = verify_ledger(ledger)
        assert ok, f"{p.name} failed G11 integrity: {errs}"

        # Tampering with an event field must invalidate the chain
        tampered = copy.deepcopy(ledger)
        tampered["events"][0]["costUsd"] = 99.99
        ok_bad, errs_bad = verify_ledger(tampered)
        assert not ok_bad
        assert errs_bad
