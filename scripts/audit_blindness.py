#!/usr/bin/env python3
"""Audit committed schema-v2 ledgers for G1/G2 blindness compliance.

Scans schemaVersion >= 2 ledgers under seed/evidence/ (including fixtures/)
and writes seed/evidence/blindness-audit.json.

Usage:
  python3 scripts/audit_blindness.py [--out PATH] [--ledgers PATH ...]
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import pathlib
from typing import Any

ROOT = pathlib.Path(__file__).resolve().parents[1]
EVIDENCE_DIR = ROOT / "seed" / "evidence"
DEFAULT_OUT = EVIDENCE_DIR / "blindness-audit.json"

# Code-fixed G1 forbid rules (forbid always wins, matching ORCHESTRATION-PLAN.md G1)
FORBIDDEN_KINDS: dict[str, frozenset[str]] = {
    "router": frozenset({
        "source_excerpt", "buggy_source", "tests", "reference_patch",
        "headA_output", "bug_diff", "bug_notes", "failing_test_output",
    }),
    "head0": frozenset({"tests", "reference_patch", "bug_notes"}),
    "headA": frozenset({
        "tests", "reference_patch", "bug_diff", "bug_notes",
        "judge_feedback_full", "memory_lessons",
    }),
    "headB": frozenset({
        "reference_patch", "headA_output", "bug_diff", "bug_notes",
        "memory_lessons",
    }),
    "headR": frozenset({"tests", "reference_patch"}),
    "bugsmith": frozenset({"tests"}),
    "judge": frozenset({"author_prompts", "memory_lessons"}),
    "grounding_check": frozenset({
        "author_prompts", "memory_lessons", "reference_patch",
        "headA_output", "bug_diff", "bug_notes",
    }),
    "candidate": frozenset({
        "tests", "reference_patch", "bug_diff", "bug_notes",
        "author_prompts", "memory_lessons",
    }),
}

AGENT_ROLES = frozenset(FORBIDDEN_KINDS.keys())


def discover_v2_ledgers(root: pathlib.Path = ROOT) -> list[pathlib.Path]:
    ev_dir = root / "seed" / "evidence"
    if not ev_dir.is_dir():
        return []
    found: list[pathlib.Path] = []
    for p in sorted(ev_dir.rglob("*.json")):
        if p.name in {
            "blindness-audit.json",
            "factory-scorecard.json",
            "judge-calibration.json",
            "router-calibration.json",
            "orthogonality.json",
            "difficulty.json",
            "contamination.json",
            "repeatability.json",
        }:
            continue
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if isinstance(data, dict) and int(data.get("schemaVersion") or 1) >= 2:
            found.append(p)
    return found


def audit_ledger(ledger: dict[str, Any], source: str) -> dict[str, Any]:
    events = ledger.get("events") or []
    checks = 0
    violations: list[dict[str, Any]] = []
    agents_covered: set[str] = set()

    for ev in events:
        agent = str(ev.get("agent") or "")
        seq = ev.get("seq")
        err = ev.get("error")

        if err == "blindness_violation" or ev.get("policyRule") == "blindness_violation":
            violations.append({
                "seq": seq,
                "agent": agent,
                "reason": "recorded_blindness_violation",
            })

        if agent in AGENT_ROLES:
            checks += 1
            agents_covered.add(agent)
            b_check = ev.get("blindnessCheck")
            if b_check != "pass":
                violations.append({
                    "seq": seq,
                    "agent": agent,
                    "reason": f"blindnessCheck={b_check!r}",
                })

            shown_kinds = {
                str(a.get("kind"))
                for a in (ev.get("artifactsShown") or [])
                if isinstance(a, dict) and a.get("kind")
            }
            forbidden = FORBIDDEN_KINDS.get(agent, frozenset())
            overlap = sorted(shown_kinds & forbidden)
            if overlap:
                violations.append({
                    "seq": seq,
                    "agent": agent,
                    "reason": f"forbidden_artifacts_shown:{','.join(overlap)}",
                })

    return {
        "runId": ledger.get("runId") or source,
        "source": source,
        "recordedAt": ledger.get("recordedAt"),
        "profile": ledger.get("profile"),
        "checks": checks,
        "violationsCount": len(violations),
        "violations": violations,
        "agentsCovered": sorted(agents_covered),
        "passed": len(violations) == 0,
    }


def run_audit(ledger_paths: list[pathlib.Path], root: pathlib.Path = ROOT) -> dict[str, Any]:
    runs: list[dict[str, Any]] = []
    for p in ledger_paths:
        data = json.loads(p.read_text(encoding="utf-8"))
        try:
            rel = p.relative_to(root).as_posix()
        except ValueError:
            rel = str(p)
        runs.append(audit_ledger(data, rel))

    total_checks = sum(r["checks"] for r in runs)
    total_violations = sum(r["violationsCount"] for r in runs)
    all_agents = sorted({a for r in runs for a in r["agentsCovered"]})
    return {
        "schemaVersion": 1,
        "auditedAt": datetime.now(timezone.utc).isoformat(),
        "runsAudited": len(runs),
        "totalChecks": total_checks,
        "totalViolations": total_violations,
        "passed": total_violations == 0,
        "agentsCovered": all_agents,
        "runs": runs,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Audit G2 blindness across committed v2 ledgers")
    parser.add_argument("--out", type=pathlib.Path, default=DEFAULT_OUT)
    parser.add_argument("--ledgers", type=pathlib.Path, nargs="*", default=None)
    args = parser.parse_args()

    paths = list(args.ledgers) if args.ledgers else discover_v2_ledgers(ROOT)
    report = run_audit(paths, ROOT)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(
        f"Wrote {args.out.relative_to(ROOT)}: "
        f"runs={report['runsAudited']} checks={report['totalChecks']} violations={report['totalViolations']}"
    )
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
