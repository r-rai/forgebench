#!/usr/bin/env python3
"""H5 deterministic episodic distiller + procedural rule promoter.

Reads committed schema-v2 ledgers under `seed/evidence/` for the target profile,
extracts structured episodic lessons (skipping provider/infra failures), promotes
procedural rules when (module, gate) recurs across >=2 distinct runIds, and writes
`seed/memory/<profile>.json`.

Usage:
  python3 scripts/distill_memory.py [--profile click] [--check]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import re
import sys
from typing import Any

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.factory.memory import (  # noqa: E402
    DEFAULT_EVIDENCE_DIR,
    DEFAULT_MEMORY_DIR,
    promote_procedural_rules,
    verify_evidence_reference,
)
from backend.factory.profile import RepoProfile, load_profile  # noqa: E402

_SUMMARY_FILENAMES = frozenset(
    {
        "blindness-audit.json",
        "factory-scorecard.json",
        "judge-calibration.json",
        "router-calibration.json",
        "orthogonality.json",
        "difficulty.json",
        "contamination.json",
        "repeatability.json",
        "variation.json",
        "review.json",
    }
)

_INFRA_FAILURE_PATTERNS = (
    re.compile(r"\b429\b"),
    re.compile(r"token\s*plan", re.IGNORECASE),
    re.compile(r"usage\s+limit", re.IGNORECASE),
    re.compile(r"rate\s*limit", re.IGNORECASE),
    re.compile(r"minimaxquotaexhausted", re.IGNORECASE),
    re.compile(r"\b529\b"),
    re.compile(r"high\s+load", re.IGNORECASE),
    re.compile(r"internalservererror", re.IGNORECASE),
    re.compile(r"apitimeouterror", re.IGNORECASE),
    re.compile(r"timed\s*out", re.IGNORECASE),
    re.compile(r"timeout", re.IGNORECASE),
    re.compile(r"docker.*(?:down|daemon|not\s+running|cannot\s+connect|connection\s+refused)", re.IGNORECASE),
)

_NOVELTY_RE = re.compile(r"noveltyScore\s*=\s*[\d.]+\s*<\s*[\d.]+")
_AMBIGUITY_RE = re.compile(r"ambiguity\s*=\s*\d+/\d+\s*\w*")
_F2P_RE = re.compile(r"F2P\s*=\s*\d+/\d+")
_NOP_RE = re.compile(r"nop\s*=\s*[\d.]+")
_ORACLE_RE = re.compile(r"oracle\s*=\s*[\d.]+")
_LEN_RE = re.compile(r"length\s+(\d+)\s+must\s+be\s+between\s+(\d+)\s+and\s+(\d+)", re.IGNORECASE)
_SAFE_TEST_NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_.:-]{0,120}$")


def _is_infra_failure(text: str) -> bool:
    if not text:
        return False
    return any(pat.search(text) for pat in _INFRA_FAILURE_PATTERNS)


def _ledger_matches_profile(ledger: dict[str, Any], profile: RepoProfile) -> bool:
    prof = str(ledger.get("profile") or "").strip()
    repo = str(ledger.get("repo") or "").strip()
    if prof:
        return prof == profile.name
    return repo == profile.repo_slug


def _discover_profile_ledgers(
    evidence_dir: pathlib.Path,
    profile: RepoProfile,
) -> list[pathlib.Path]:
    if not evidence_dir.is_dir():
        return []
    found: list[pathlib.Path] = []
    for p in sorted(evidence_dir.glob("*.json")):
        if p.name in _SUMMARY_FILENAMES:
            continue
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(data, dict) or int(data.get("schemaVersion") or 1) < 2:
            continue
        if _ledger_matches_profile(data, profile):
            found.append(p)
    return found


def _match_entry(entries: list[dict[str, Any]], item_id: str) -> dict[str, Any]:
    for en in entries:
        if str(en.get("itemId") or "") == item_id:
            return en
    m = re.match(r"^prop-0*(\d+)$", item_id)
    if m:
        idx = int(m.group(1))
        for en in entries:
            if en.get("index") == idx:
                return en
    if len(entries) == 1:
        return entries[0]
    return {}


def _extract_module(
    item_events: list[dict[str, Any]],
    entry: dict[str, Any],
    profile: RepoProfile,
) -> str:
    mods = entry.get("targetModules")
    if isinstance(mods, list) and mods:
        first = str(mods[0] or "").strip()
        if first:
            return first
    for ev in item_events:
        po = ev.get("parsedOutput")
        if isinstance(po, dict):
            ev_mods = po.get("targetModules")
            if isinstance(ev_mods, list) and ev_mods:
                first = str(ev_mods[0] or "").strip()
                if first:
                    return first
    dim = str(entry.get("dimension") or "").strip()
    if dim and dim in profile.dimensions and profile.dimensions[dim].modules:
        return str(profile.dimensions[dim].modules[0])
    return "*"


def _collect_item_texts(item_events: list[dict[str, Any]], entry: dict[str, Any]) -> list[str]:
    texts: list[str] = []
    if entry.get("rejectionReason"):
        texts.append(str(entry["rejectionReason"]))
    for ev in item_events:
        if ev.get("error"):
            texts.append(str(ev["error"]))
        po = ev.get("parsedOutput")
        if isinstance(po, dict):
            for k in ("reason", "failedGate"):
                if po.get(k):
                    texts.append(str(po[k]))
    return texts


def _extract_ungrounded_test_names(item_events: list[dict[str, Any]]) -> list[str]:
    names: list[str] = []
    seen: set[str] = set()
    for ev in item_events:
        if ev.get("agent") != "judge":
            continue
        po = ev.get("parsedOutput")
        if not isinstance(po, dict):
            continue
        raw = po.get("ungroundedTests") or []
        if not isinstance(raw, list):
            continue
        for t in raw:
            name = str(t or "").strip()
            if name and _SAFE_TEST_NAME_RE.match(name) and name not in seen:
                seen.add(name)
                names.append(name)
    return names


def _classify_item(
    item_id: str,
    item_events: list[dict[str, Any]],
    entry: dict[str, Any],
    module: str,
) -> tuple[str, str, str]:
    """Return (kind, gate, structured_one_line_reason) strictly from recorded fields."""
    slug = str(entry.get("slug") or "").strip() or item_id
    terminal_ev = item_events[-1]
    rule = str(terminal_ev.get("policyRule") or entry.get("policyRule") or "").strip()
    ungrounded = _extract_ungrounded_test_names(item_events)

    judge_revise = any(
        (ev.get("agent") == "judge" and str(ev.get("verdict") or "") == "revise")
        or str(ev.get("policyRule") or "") in ("P15", "P10")
        for ev in item_events
    )
    if judge_revise:
        gate = "grounding_p15" if (rule in ("P15", "P10") or ungrounded) else "judge_revise"
        if ungrounded:
            shown = ", ".join(ungrounded[:5])
            reason = f"{slug}: {rule or 'revise'} ungroundedTests=[{shown}]"
        else:
            reason = f"{slug}: Judge/Policy {rule or 'revise'} requested revision"
        return "judge_critique", gate, reason

    # Check Head 0 failures
    head0_ev = next(
        (
            ev
            for ev in item_events
            if ev.get("agent") == "head0" or ev.get("name") in ("head0_reject", "head0_slug_collision")
        ),
        None,
    )
    if head0_ev is not None and head0_ev.get("verdict") == "reject":
        po = head0_ev.get("parsedOutput") if isinstance(head0_ev.get("parsedOutput"), dict) else {}
        raw_r = str(po.get("reason") or entry.get("rejectionReason") or "")
        low = raw_r.lower()
        if head0_ev.get("name") == "head0_slug_collision" or "collides with curated" in low:
            return "rejected_proposal", "head0_slug_collision", f"{slug}: Head 0 slug collided with curated blueprint"
        if "invalid json" in low or "json" in low:
            return "rejected_proposal", "head0_json", f"{slug}: Head 0 contract gate rejected malformed JSON"
        len_m = _LEN_RE.search(raw_r)
        if len_m:
            return (
                "rejected_proposal",
                "head0_length",
                f"{slug}: Head 0 instruction_md length {len_m.group(1)} outside [{len_m.group(2)}, {len_m.group(3)}]",
            )
        if "already exists" in low or "upstream" in low:
            return "rejected_proposal", "head0_upstream", f"{slug}: Head 0 symbol already exists upstream"
        return "rejected_proposal", "head0_contract", f"{slug}: Head 0 contract gate rejected proposal"

    # Check Head R / bugsmith / smell detector
    if any(ev.get("name") == "headR_reject" for ev in item_events):
        return "gate_failure_pattern", "headR_leak", f"{slug}: Head R leak/template gate rejected bug report"
    if any(ev.get("name") in ("bugsmith_reject", "smell_detector_empty") for ev in item_events):
        return "gate_failure_pattern", "candidate_empty", f"{slug}: no procedural candidate found in {module}"

    # Check deterministic gates event
    gate_ev = next(
        (
            ev
            for ev in reversed(item_events)
            if ev.get("agent") == "gates" and ev.get("verdict") == "fail"
        ),
        None,
    )
    if gate_ev is not None:
        po = gate_ev.get("parsedOutput") if isinstance(gate_ev.get("parsedOutput"), dict) else {}
        fg = str(po.get("failedGate") or "")
        fg_low = fg.lower()
        nov_m = _NOVELTY_RE.search(fg)
        if nov_m or "novelty" in fg_low:
            metric = nov_m.group(0) if nov_m else "novelty below threshold"
            return "gate_failure_pattern", "novelty", f"{slug}: novelty gate failed ({metric})"
        amb_m = _AMBIGUITY_RE.search(fg)
        if amb_m or "ambiguity" in fg_low:
            metric = amb_m.group(0) if amb_m else "ambiguity below threshold"
            return "gate_failure_pattern", "ambiguity", f"{slug}: ambiguity gate failed ({metric})"
        if "mutant" in fg_low:
            return "gate_failure_pattern", "mutation", f"{slug}: mutation gate failed"
        if "lint" in fg_low:
            return "gate_failure_pattern", "harbor_lint", f"{slug}: harbor lint gate failed"
        if "missing_contract" in fg_low or "missing_candidate_artifacts" in fg_low:
            # Check if a prior specialist event gives a sharper cause
            sp_errs = [str(ev.get("error") or "") for ev in item_events if ev.get("agent") == "specialist" and ev.get("error")]
            if any("edit block" in e.lower() or "search text" in e.lower() for e in sp_errs):
                return "gate_failure_pattern", "headA_apply", f"{slug}: Head A edit-block apply failed"
            if any("placeholder" in e.lower() for e in sp_errs):
                return "gate_failure_pattern", "placeholder", f"{slug}: forbidden placeholder check failed"
            return "gate_failure_pattern", "missing_artifacts", f"{slug}: deterministic gate failed ({fg})"
        return "gate_failure_pattern", "deterministic_gate", f"{slug}: deterministic gate failed ({rule or 'P1'})"

    # Check dual_head_reject
    dh_ev = next(
        (ev for ev in reversed(item_events) if ev.get("name") == "dual_head_reject"),
        None,
    )
    if dh_ev is not None:
        po = dh_ev.get("parsedOutput") if isinstance(dh_ev.get("parsedOutput"), dict) else {}
        raw_r = str(po.get("reason") or entry.get("rejectionReason") or "")
        low = raw_r.lower()
        if "heads disagreed" in low:
            parts = []
            for rx in (_NOP_RE, _ORACLE_RE, _F2P_RE):
                m = rx.search(raw_r)
                if m:
                    parts.append(m.group(0))
            metrics = ", ".join(parts) if parts else "F2P disagreement"
            return "gate_failure_pattern", "dual_head_f2p", f"{slug}: dual-head disagreement ({metrics})"
        if "oracle on fixed codebase failed" in low:
            m = _F2P_RE.search(raw_r)
            metric = m.group(0) if m else "F2P=0"
            return "gate_failure_pattern", "bugfix_oracle", f"{slug}: oracle on fixed codebase failed ({metric})"
        if "search text not found" in low or "edit block" in low or "patch did not apply" in low:
            return "gate_failure_pattern", "headA_apply", f"{slug}: Head A edit-block apply failed"
        if "syntaxerror" in low:
            return "gate_failure_pattern", "headA_syntax", f"{slug}: Head A AST syntax check failed"
        if "placeholder" in low:
            return "gate_failure_pattern", "placeholder", f"{slug}: forbidden placeholder check failed"
        if "head b" in low:
            return "gate_failure_pattern", "headB_test", f"{slug}: Head B test validation failed"
        return "gate_failure_pattern", "dual_head", f"{slug}: dual-head synthesis rejected"

    if rule in ("P5", "P6", "P12"):
        return "gate_failure_pattern", "misroute", f"{slug}: routed item escalated under {rule}"

    return "gate_failure_pattern", "other", f"{slug}: terminal rejection ({rule or terminal_ev.get('name') or 'reject'})"


def distill_lessons_for_profile(
    profile: RepoProfile,
    *,
    evidence_dir: pathlib.Path = DEFAULT_EVIDENCE_DIR,
    existing_path: pathlib.Path | None = None,
) -> dict[str, Any]:
    """Deterministically distill episodic lessons and promoted procedural rules for `profile`."""
    ledger_paths = _discover_profile_ledgers(evidence_dir, profile)
    episodic: list[dict[str, Any]] = []
    seen_event_hashes: set[str] = set()

    for lp in ledger_paths:
        ledger = json.loads(lp.read_text(encoding="utf-8"))
        run_id = str(ledger.get("runId") or "").strip()
        if not run_id:
            continue
        events = ledger.get("events") or []
        entries = ledger.get("entries") or []

        by_item: dict[str, list[dict[str, Any]]] = {}
        for ev in events:
            iid = str(ev.get("itemId") or "").strip()
            if not iid:
                continue
            by_item.setdefault(iid, []).append(ev)

        for iid, item_events in by_item.items():
            terminal_ev = item_events[-1]
            if (
                terminal_ev.get("policyRule") == "P7"
                or terminal_ev.get("verdict") == "accept"
                or terminal_ev.get("decision") == "accept"
            ):
                continue

            entry = _match_entry(entries, iid)
            all_texts = _collect_item_texts(item_events, entry)
            if any(_is_infra_failure(t) for t in all_texts):
                continue

            ev_hash = str(terminal_ev.get("hash") or "").strip()
            if not ev_hash:
                continue
            evidence = {"runId": run_id, "eventHash": ev_hash}
            if not verify_evidence_reference(evidence, ledger=ledger, evidence_dir=evidence_dir):
                continue

            module = _extract_module(item_events, entry, profile)
            kind, gate, reason = _classify_item(iid, item_events, entry, module)
            created_at = str(
                terminal_ev.get("startTime")
                or terminal_ev.get("endTime")
                or ledger.get("recordedAt")
                or ""
            )
            lesson_id = "les-" + hashlib.sha256(f"{run_id}{ev_hash}".encode("utf-8")).hexdigest()[:10]
            seen_event_hashes.add(ev_hash)
            episodic.append(
                {
                    "lessonId": lesson_id,
                    "kind": kind,
                    "module": module,
                    "gate": gate,
                    "reason": reason,
                    "evidence": evidence,
                    "createdAt": created_at,
                }
            )

    # Preserve pre-existing hand-seeded lessons not reproduced by the distiller only if evidence verifies
    preserved_seeded: list[dict[str, Any]] = []
    if existing_path is not None and existing_path.is_file():
        try:
            old_raw = json.loads(existing_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            old_raw = {}
        if old_raw.get("profile") == profile.name:
            for old_ls in old_raw.get("lessons") or []:
                if not isinstance(old_ls, dict) or old_ls.get("kind") == "procedural_rule":
                    continue
                ev = old_ls.get("evidence")
                if not isinstance(ev, dict):
                    continue
                ev_hash = str(ev.get("eventHash") or "")
                if ev_hash in seen_event_hashes:
                    continue
                if verify_evidence_reference(ev, evidence_dir=evidence_dir):
                    preserved_seeded.append(old_ls)

    all_episodic = [*episodic, *preserved_seeded]
    all_episodic.sort(key=lambda ls: (str(ls.get("createdAt") or ""), str(ls.get("lessonId") or "")))
    rules = promote_procedural_rules(episodic)

    return {
        "schemaVersion": 1,
        "profile": profile.name,
        "lessons": [*all_episodic, *rules],
    }


def render_memory(
    profile_name: str,
    *,
    evidence_dir: pathlib.Path = DEFAULT_EVIDENCE_DIR,
    existing_path: pathlib.Path | None = None,
    profile: RepoProfile | None = None,
) -> str:
    prof = profile or load_profile(profile_name)
    out_path = existing_path if existing_path is not None else (DEFAULT_MEMORY_DIR / f"{prof.name}.json")
    payload = distill_lessons_for_profile(
        prof,
        evidence_dir=evidence_dir,
        existing_path=out_path,
    )
    return json.dumps(payload, indent=2) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description="Distill H5 episodic lessons & procedural rules from v2 ledgers")
    parser.add_argument("--profile", default="click", help="Target repo profile (default: click)")
    parser.add_argument("--evidence-dir", type=pathlib.Path, default=DEFAULT_EVIDENCE_DIR)
    parser.add_argument("--out", type=pathlib.Path, default=None)
    parser.add_argument("--check", action="store_true", help="Exit non-zero if target memory JSON is stale")
    args = parser.parse_args()

    prof = load_profile(args.profile)
    out_path = args.out or (DEFAULT_MEMORY_DIR / f"{prof.name}.json")
    rendered = render_memory(
        prof.name,
        evidence_dir=args.evidence_dir,
        existing_path=out_path,
        profile=prof,
    )

    if args.check:
        if not out_path.is_file() or out_path.read_text(encoding="utf-8") != rendered:
            print(
                f"{out_path} is stale; run python3 scripts/distill_memory.py --profile {prof.name}",
                file=sys.stderr,
            )
            return 1
        print(f"OK: {out_path} is up to date.")
        return 0

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(rendered, encoding="utf-8")
    data = json.loads(rendered)
    lessons = data.get("lessons") or []
    rules = [ls for ls in lessons if ls.get("kind") == "procedural_rule"]
    print(f"Wrote {out_path}: {len(lessons)} lessons ({len(rules)} procedural rules)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
