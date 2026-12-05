"""Cross-cutting G7 Agent Card & H3 Pydantic schema parity tests."""

from __future__ import annotations

import json
import pathlib
import subprocess
import sys

from backend.factory.agents.schemas import (
    BugSmithOutput,
    GroundingCheckOutput,
    Head0Contract,
    JudgeOutput,
    ReporterOutput,
    RouterOutput,
)
from backend.factory.governance.access import FIXED_FORBIDS, _CANONICAL_ROLE_MAP

ROOT = pathlib.Path(__file__).resolve().parents[1]
CARDS_DIR = ROOT / "backend" / "factory" / "agents" / "cards"

REQUIRED_CARD_FIELDS = {
    "name",
    "version",
    "purpose",
    "outOfScope",
    "model",
    "temperature",
    "reasoningEffort",
    "inputs",
    "forbiddenInputs",
    "outputSchema",
    "writeScope",
    "limits",
    "guards",
    "evaluation",
    "knownLimits",
    "owner",
    "lastReviewed",
}

ROLE_TO_SCHEMA = {
    "router": RouterOutput,
    "judge": JudgeOutput,
    "head0": Head0Contract,
    "headR": ReporterOutput,
    "bugsmith": BugSmithOutput,
    "grounding_check": GroundingCheckOutput,
}


def test_all_agent_cards_match_schema_forbids_and_markdown() -> None:
    card_files = sorted(CARDS_DIR.glob("*.json"))
    assert len(card_files) >= 13
    card_names = {p.stem for p in card_files}
    for required in ("router", "head0", "headA", "headB", "headR", "bugsmith", "judge", "candidate"):
        assert required in card_names, f"missing agent card {required}.json"

    for p in card_files:
        card = json.loads(p.read_text(encoding="utf-8"))
        missing = REQUIRED_CARD_FIELDS - set(card.keys())
        assert not missing, f"{p.name} missing fields: {sorted(missing)}"

        role = _CANONICAL_ROLE_MAP[card["name"]]
        assert FIXED_FORBIDS[role].issubset(set(card["forbiddenInputs"])), (
            f"{p.name} forbiddenInputs lacks code-fixed forbids for {role}"
        )

        model_cls = ROLE_TO_SCHEMA.get(role)
        if model_cls is not None:
            assert card["outputSchema"] == model_cls.model_json_schema(), (
                f"{p.name} outputSchema drifted from {model_cls.__name__}"
            )

        ev = card.get("evaluation") or {}
        ev_file = ev.get("evidenceFile")
        if ev_file:
            assert (ROOT / ev_file).exists() or ev_file.startswith("seed/evidence/"), (
                f"{p.name} evaluation.evidenceFile invalid: {ev_file}"
            )


def test_agent_cards_markdown_is_fresh() -> None:
    proc = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "render_agent_cards.py"), "--check"],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stderr or proc.stdout
