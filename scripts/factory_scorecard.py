#!/usr/bin/env python3
"""Compute the H1 Factory Scorecard from v1 and v2 ledgers, calibration files, and human reviews.

Reads:
  - seed/demo-data.json (`factoryRun` / `factoryRuns`)
  - seed/evidence/factory-run*.json
  - seed/evidence/request-run*.json
  - seed/evidence/judge-calibration.json (optional)
  - seed/evidence/router-calibration.json (optional)
  - review*.json / seed/evidence/review*.json (optional)

Writes:
  - seed/evidence/factory-scorecard.json

Usage:
  python3 scripts/factory_scorecard.py [--out PATH] [--ledgers PATH ...]
"""

from __future__ import annotations

import argparse
from collections import defaultdict
from datetime import datetime, timezone
import json
import pathlib
from typing import Any

ROOT = pathlib.Path(__file__).resolve().parents[1]
DEFAULT_OUT = ROOT / "seed" / "evidence" / "factory-scorecard.json"


def _classify_v1_rejection(reason: str | None, contract_gate_passed: bool) -> str:
    if not contract_gate_passed:
        return "contract_gate"
    if not reason:
        return "other"
    low = reason.lower()
    if "placeholder" in low or "post-seal" in low:
        return "placeholder_gate"
    if "head a failed" in low or "search text not found" in low or "syntaxerror" in low:
        return "headA_apply"
    if "head b" in low:
        return "headB_gate"
    if "heads disagreed" in low or "f2p=" in low or "nop=" in low or "oracle=" in low:
        return "f2p_agreement"
    if "timed out" in low or "apitimeouterror" in low:
        return "timeout"
    if "leak" in low:
        return "leak_gate"
    if "mutant" in low:
        return "mutation_gate"
    if "ambigu" in low or "underspecified" in low:
        return "ambiguity_gate"
    return "other"


def _repo_from_ledger(ledger: dict[str, Any], source_name: str = "") -> str:
    if ledger.get("repo"):
        return str(ledger["repo"])
    prof = str(ledger.get("profile") or "").lower()
    if prof == "marshmallow" or "marshmallow" in source_name.lower():
        return "marshmallow-code/marshmallow"
    return "pallets/click"


def _iso_duration_minutes(start_s: str | None, end_s: str | None) -> float | None:
    if not start_s or not end_s:
        return None
    try:
        s = datetime.fromisoformat(start_s.replace("Z", "+00:00"))
        e = datetime.fromisoformat(end_s.replace("Z", "+00:00"))
        return max(0.0, (e - s).total_seconds() / 60.0)
    except ValueError:
        return None


def _normalize_ledger_items(ledger: dict[str, Any], source_name: str = "") -> list[dict[str, Any]]:
    """Normalize both v1 (propose) and v2 (orchestrated) ledger entries into uniform item records."""
    schema_version = int(ledger.get("schemaVersion") or 1)
    default_repo = _repo_from_ledger(ledger, source_name)
    default_profile = ledger.get("profile") or ("marshmallow" if "marshmallow" in default_repo else "click")
    recorded_at = str(ledger.get("recordedAt") or "")
    run_id = str(ledger.get("runId") or source_name or f"{default_profile}:{recorded_at}")
    default_task_type = ledger.get("taskType") or ("feature" if schema_version == 1 else "unknown")
    default_style = ledger.get("instructionStyle") or ("technical" if schema_version == 1 else "business")

    events = ledger.get("events") or []
    events_by_item: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for ev in events:
        iid = str(ev.get("itemId") or ledger.get("itemId") or "item-1")
        events_by_item[iid].append(ev)

    entries = ledger.get("entries") or []
    items: list[dict[str, Any]] = []

    if entries:
        for idx, entry in enumerate(entries):
            iid = str(entry.get("itemId") or entry.get("slug") or f"entry-{idx + 1}")
            item_events = events_by_item.get(iid, [])
            rounds = entry.get("rounds") or []
            accepted = bool(entry.get("accepted"))
            status = str(entry.get("status") or ("accepted" if accepted else "rejected"))
            escalated = status == "escalated" or bool(entry.get("escalationReason"))
            deferred = status == "deferred"
            rejected = (not accepted) and (not escalated) and (not deferred)

            rej_reason = entry.get("rejectionReason")
            if not rej_reason and rounds and not accepted:
                rej_reason = rounds[-1].get("rejectionReason")

            gate_reason: str | None = None
            if rejected:
                if entry.get("gateRejection"):
                    gate_reason = str(entry["gateRejection"])
                elif entry.get("policyRule") == "P4":
                    gate_reason = "out_of_scope"
                elif entry.get("policyRule") == "P9":
                    gate_reason = str(entry.get("rejectionReason") or "judge_reject")
                else:
                    gate_reason = _classify_v1_rejection(
                        rej_reason,
                        bool(entry.get("contractGatePassed", True)),
                    )

            # Costs: v1 ledgers are 100% MiniMax
            if schema_version >= 2 and ("minimaxCostUsd" in entry or "geminiCostUsd" in entry):
                mm_cost = float(entry.get("minimaxCostUsd") or 0.0)
                gem_cost = float(entry.get("geminiCostUsd") or 0.0)
                groq_cost = float(entry.get("groqCostUsd") or 0.0)
                cost = float(entry.get("costUsd") if entry.get("costUsd") is not None else (mm_cost + gem_cost + groq_cost))
            elif schema_version >= 2 and item_events:
                mm_cost = sum(float(ev.get("costUsd") or 0.0) for ev in item_events if ev.get("provider") == "minimax")
                gem_cost = sum(float(ev.get("costUsd") or 0.0) for ev in item_events if ev.get("provider") == "gemini")
                groq_cost = sum(float(ev.get("costUsd") or 0.0) for ev in item_events if ev.get("provider") == "groq")
                cost = float(entry.get("costUsd") if entry.get("costUsd") is not None else sum(float(ev.get("costUsd") or 0.0) for ev in item_events))
            else:
                cost = float(entry.get("costUsd") if entry.get("costUsd") is not None else (entry.get("estimatedCostUsd") or 0.0))
                mm_cost = cost
                gem_cost = 0.0
                groq_cost = 0.0

            latency_ms = float(entry.get("latencyMs") or sum(float(ev.get("latencyMs") or 0.0) for ev in item_events))

            # Revision rounds (P8)
            if "revisionRounds" in entry:
                rev_rounds = int(entry["revisionRounds"] or 0)
            elif item_events:
                rev_rounds = sum(1 for ev in item_events if ev.get("policyRule") == "P8")
            else:
                rev_rounds = 0

            sent_for_revision = rev_rounds > 0 or any(ev.get("policyRule") == "P8" for ev in item_events)
            judge_verdict = entry.get("judgeVerdict")
            if not judge_verdict and item_events:
                judge_evs = [ev for ev in item_events if ev.get("agent") == "judge"]
                if judge_evs:
                    judge_verdict = judge_evs[-1].get("verdict") or (judge_evs[-1].get("parsedOutput") or {}).get("verdict")

            human_decision = entry.get("humanDecision")
            if not human_decision and item_events:
                human_evs = [ev for ev in item_events if ev.get("agent") == "human"]
                if human_evs:
                    human_decision = human_evs[-1].get("decision") or human_evs[-1].get("verdict")

            items.append({
                "runId": run_id,
                "recordedAt": recorded_at,
                "schemaVersion": schema_version,
                "itemId": iid,
                "slug": entry.get("slug"),
                "repo": entry.get("repo") or default_repo,
                "profile": entry.get("profile") or default_profile,
                "taskType": entry.get("taskType") or default_task_type,
                "instructionStyle": entry.get("instructionStyle") or default_style,
                "targetModules": list(entry.get("targetModules") or []),
                "accepted": accepted,
                "rejected": rejected,
                "escalated": escalated,
                "deferred": deferred,
                "escalationReason": entry.get("escalationReason"),
                "gateReason": gate_reason,
                "rejectionReason": rej_reason,
                "revisionRounds": rev_rounds,
                "sentForRevision": sent_for_revision,
                "judgeVerdict": judge_verdict,
                "humanDecision": human_decision,
                "costUsd": cost,
                "minimaxCostUsd": mm_cost,
                "geminiCostUsd": gem_cost,
                "groqCostUsd": groq_cost,
                "latencyMs": latency_ms,
            })
    elif schema_version >= 2 and events_by_item:
        # Pure event-sourced v2 ledger without entries[] summary
        for iid, item_events in events_by_item.items():
            last_decision = [ev for ev in item_events if ev.get("agent") in {"orchestrator", "human"} and ev.get("decision")]
            final_dec = last_decision[-1]["decision"] if last_decision else str(ledger.get("status") or "escalated")
            final_rule = last_decision[-1].get("policyRule") if last_decision else None
            accepted = final_dec in {"accept", "accepted", "published"}
            escalated = final_dec in {"human", "escalate", "escalated"}
            deferred = final_dec in {"defer", "deferred"}
            rejected = (not accepted) and (not escalated) and (not deferred)

            mm_cost = sum(float(ev.get("costUsd") or 0.0) for ev in item_events if ev.get("provider") == "minimax")
            gem_cost = sum(float(ev.get("costUsd") or 0.0) for ev in item_events if ev.get("provider") == "gemini")
            groq_cost = sum(float(ev.get("costUsd") or 0.0) for ev in item_events if ev.get("provider") == "groq")
            cost = sum(float(ev.get("costUsd") or 0.0) for ev in item_events)
            latency_ms = sum(float(ev.get("latencyMs") or 0.0) for ev in item_events)
            rev_rounds = sum(1 for ev in item_events if ev.get("policyRule") == "P8")

            judge_evs = [ev for ev in item_events if ev.get("agent") == "judge"]
            judge_verdict = judge_evs[-1].get("verdict") if judge_evs else None
            human_evs = [ev for ev in item_events if ev.get("agent") == "human"]
            human_decision = human_evs[-1].get("decision") if human_evs else None

            esc_reason = None
            if escalated and last_decision:
                esc_reason = (last_decision[-1].get("inputsUsed") or {}).get("reason") or last_decision[-1].get("reason") or final_rule

            items.append({
                "runId": run_id,
                "recordedAt": recorded_at,
                "schemaVersion": schema_version,
                "itemId": iid,
                "slug": ledger.get("slug"),
                "repo": default_repo,
                "profile": default_profile,
                "taskType": default_task_type,
                "instructionStyle": default_style,
                "targetModules": list(ledger.get("targetModules") or []),
                "accepted": accepted,
                "rejected": rejected,
                "escalated": escalated,
                "deferred": deferred,
                "escalationReason": esc_reason,
                "gateReason": (final_rule if rejected else None),
                "rejectionReason": None,
                "revisionRounds": rev_rounds,
                "sentForRevision": rev_rounds > 0,
                "judgeVerdict": judge_verdict,
                "humanDecision": human_decision,
                "costUsd": cost,
                "minimaxCostUsd": mm_cost,
                "geminiCostUsd": gem_cost,
                "groqCostUsd": groq_cost,
                "latencyMs": latency_ms,
            })

    return items


def _normalize_judge_verdict(v: str | None) -> str | None:
    if not v:
        return None
    low = v.lower()
    if low in {"accept", "accepted"}:
        return "accept"
    if low in {"reject", "rejected", "revise"}:
        return "reject" if low in {"reject", "rejected"} else "revise"
    return low


def _normalize_human_decision(d: str | None) -> str | None:
    if not d:
        return None
    low = d.lower()
    if low in {"accept", "accepted"}:
        return "accept"
    if low in {"reject", "rejected"}:
        return "reject"
    return low


def _compute_bucket_metrics(
    items: list[dict[str, Any]],
    *,
    repeat_failure_items: int = 0,
    total_rejected_for_repeat: int = 0,
    reviews_by_item: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    proposed = len(items)
    accepted_items = [it for it in items if it["accepted"]]
    accepted = len(accepted_items)
    rejected_items = [it for it in items if it["rejected"]]
    rejected = len(rejected_items)
    escalated_items = [it for it in items if it["escalated"]]
    escalated = len(escalated_items)
    deferred = sum(1 for it in items if it["deferred"])

    total_cost = round(sum(it["costUsd"] for it in items), 6)
    minimax_cost = round(sum(it["minimaxCostUsd"] for it in items), 6)
    gemini_cost = round(sum(it["geminiCostUsd"] for it in items), 6)
    groq_cost = round(sum(it["groqCostUsd"] for it in items), 6)
    total_minutes = round(sum(it["latencyMs"] for it in items) / 60000.0, 4)

    first_pass_accepted = sum(1 for it in accepted_items if it["revisionRounds"] == 0)
    revised_items = [it for it in items if it["sentForRevision"]]
    revised_accepted = sum(1 for it in revised_items if it["accepted"])

    gate_counts: dict[str, int] = defaultdict(int)
    for it in rejected_items:
        gate = it.get("gateReason") or "other"
        gate_counts[gate] += 1

    esc_counts: dict[str, int] = defaultdict(int)
    for it in escalated_items:
        reason = it.get("escalationReason") or "unspecified"
        esc_counts[reason] += 1

    # Human override & judge-human agreement
    reviews_by_item = reviews_by_item or {}
    human_decisions = 0
    human_overrides = 0
    compared = 0
    agreed = 0
    for it in items:
        h_dec = _normalize_human_decision(it.get("humanDecision"))
        if not h_dec:
            key = it.get("slug") or it.get("itemId")
            if key and key in reviews_by_item:
                h_dec = _normalize_human_decision(reviews_by_item[key].get("decision"))
        if h_dec not in {"accept", "reject"}:
            continue
        human_decisions += 1
        j_ver = _normalize_judge_verdict(it.get("judgeVerdict"))
        if j_ver in {"accept", "reject"}:
            compared += 1
            if h_dec == j_ver:
                agreed += 1
            else:
                human_overrides += 1

    return {
        "counts": {
            "proposed": proposed,
            "accepted": accepted,
            "rejected": rejected,
            "escalated": escalated,
            "deferred": deferred,
            "firstPassAccepted": first_pass_accepted,
            "sentForRevision": len(revised_items),
            "revisionAccepted": revised_accepted,
            "humanDecisions": human_decisions,
            "humanOverrides": human_overrides,
            "judgeHumanCompared": compared,
            "judgeHumanAgreed": agreed,
        },
        "yield": round(accepted / proposed, 4) if proposed else None,
        "costPerAccepted": round(total_cost / accepted, 6) if accepted else None,
        "minutesPerAccepted": round(total_minutes / accepted, 4) if accepted else None,
        "firstPassRate": round(first_pass_accepted / accepted, 4) if accepted else None,
        "gateRejectCounts": dict(sorted(gate_counts.items())),
        "gateRejectRate": {
            k: round(v / proposed, 4) for k, v in sorted(gate_counts.items())
        } if proposed else {},
        "escalationCounts": dict(sorted(esc_counts.items())),
        "escalationRate": {
            k: round(v / proposed, 4) for k, v in sorted(esc_counts.items())
        } if proposed else {},
        "humanOverrideRate": round(human_overrides / human_decisions, 4) if human_decisions else None,
        "revisionSuccessRate": round(revised_accepted / len(revised_items), 4) if revised_items else None,
        "judgeHumanAgreement": round(agreed / compared, 4) if compared else None,
        "repeatFailureRate": (
            round(repeat_failure_items / total_rejected_for_repeat, 4)
            if total_rejected_for_repeat
            else None
        ),
        "spend": {
            "totalCostUsd": total_cost,
            "minimaxCostUsd": minimax_cost,
            "geminiCostUsd": gemini_cost,
            "groqCostUsd": groq_cost,
        },
        "totalMinutes": total_minutes,
    }


def _compute_repeat_failures(items: list[dict[str, Any]]) -> tuple[int, int, dict[str, tuple[int, int]]]:
    """Compute H5 repeatFailureRate chronologically per repo across batches."""
    seen_by_repo: dict[str, set[tuple[str, str]]] = defaultdict(set)
    # Group items into (repo, runId, recordedAt) batches sorted chronologically
    batches: dict[tuple[str, str, str], list[dict[str, Any]]] = defaultdict(list)
    for it in items:
        batches[(it["repo"], it["recordedAt"], it["runId"])].append(it)

    total_repeat = 0
    total_rejected = 0
    by_repo_counts: dict[str, list[int]] = defaultdict(lambda: [0, 0])

    for (repo, _rec, _rid) in sorted(batches.keys()):
        batch_keys: set[tuple[str, str]] = set()
        for it in batches[(repo, _rec, _rid)]:
            if not it["rejected"]:
                continue
            total_rejected += 1
            by_repo_counts[repo][1] += 1
            reason = it.get("gateReason") or "other"
            modules = it.get("targetModules") or ["*"]
            pairs = {(m, reason) for m in modules}
            if any(p in seen_by_repo[repo] for p in pairs):
                total_repeat += 1
                by_repo_counts[repo][0] += 1
            batch_keys.update(pairs)
        seen_by_repo[repo].update(batch_keys)

    return total_repeat, total_rejected, {k: (v[0], v[1]) for k, v in by_repo_counts.items()}


def _summarize_judge_calibration(cal: dict[str, Any] | None) -> dict[str, Any] | None:
    if not cal:
        return None
    if "providers" in cal:
        return {
            "recordedAt": cal.get("recordedAt"),
            "providers": cal["providers"],
            "cohensKappa": cal.get("cohensKappa"),
        }
    return cal


def _summarize_router_calibration(cal: dict[str, Any] | None) -> dict[str, Any] | None:
    if not cal:
        return None
    return cal


def build_scorecard(
    ledgers: list[tuple[str, dict[str, Any]]],
    *,
    judge_calibration: dict[str, Any] | None = None,
    router_calibration: dict[str, Any] | None = None,
    reviews: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Compute the full H1 factory scorecard from normalized ledgers and calibration artifacts."""
    all_items: list[dict[str, Any]] = []
    run_meta: dict[str, dict[str, Any]] = {}

    for source_name, ledger in ledgers:
        norm = _normalize_ledger_items(ledger, source_name)
        all_items.extend(norm)
        if norm:
            rid = norm[0]["runId"]
            run_meta[rid] = {
                "runId": rid,
                "source": source_name,
                "recordedAt": ledger.get("recordedAt"),
                "schemaVersion": int(ledger.get("schemaVersion") or 1),
                "mode": ledger.get("mode") or "propose",
                "profile": ledger.get("profile") or norm[0]["profile"],
                "repo": _repo_from_ledger(ledger, source_name),
            }

    reviews_by_item: dict[str, dict[str, Any]] = {}
    for rev in reviews or []:
        for dec in rev.get("decisions") or []:
            if dec.get("slug"):
                reviews_by_item[dec["slug"]] = dec
        for esc in rev.get("escalations") or []:
            if esc.get("itemId"):
                reviews_by_item[esc["itemId"]] = esc

    rep_total, rej_total, rep_by_repo = _compute_repeat_failures(all_items)

    overall = _compute_bucket_metrics(
        all_items,
        repeat_failure_items=rep_total,
        total_rejected_for_repeat=rej_total,
        reviews_by_item=reviews_by_item,
    )
    overall["judgeCalibration"] = _summarize_judge_calibration(judge_calibration)
    overall["routerAccuracy"] = _summarize_router_calibration(router_calibration)

    # Breakdowns: byRun, byTaskType, byRepo, byInstructionStyle, byRunTypeRepoStyle
    by_run: list[dict[str, Any]] = []
    items_by_run: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for it in all_items:
        items_by_run[it["runId"]].append(it)
    for rid, meta in sorted(run_meta.items(), key=lambda kv: (str(kv[1].get("recordedAt") or ""), kv[0])):
        b = _compute_bucket_metrics(items_by_run[rid], reviews_by_item=reviews_by_item)
        by_run.append({**meta, **b})

    def _group_by(field: str) -> dict[str, Any]:
        grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for it in all_items:
            grouped[str(it.get(field) or "unknown")].append(it)
        out: dict[str, Any] = {}
        for k in sorted(grouped):
            r_cnt, t_rej = rep_by_repo.get(k, (0, 0)) if field == "repo" else (0, 0)
            out[k] = _compute_bucket_metrics(
                grouped[k],
                repeat_failure_items=r_cnt,
                total_rejected_for_repeat=t_rej,
                reviews_by_item=reviews_by_item,
            )
        return out

    combo_grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for it in all_items:
        key = f"{it['runId']}|{it['taskType']}|{it['repo']}|{it['instructionStyle']}"
        combo_grouped[key].append(it)
    by_combo = {
        k: _compute_bucket_metrics(v, reviews_by_item=reviews_by_item)
        for k, v in sorted(combo_grouped.items())
    }

    v1_mm = round(sum(it["minimaxCostUsd"] for it in all_items if it["schemaVersion"] == 1), 6)
    v2_mm = round(sum(it["minimaxCostUsd"] for it in all_items if it["schemaVersion"] >= 2), 6)
    v2_gem = round(sum(it["geminiCostUsd"] for it in all_items if it["schemaVersion"] >= 2), 6)

    return {
        "schemaVersion": 1,
        "generatedAt": datetime.now(timezone.utc).isoformat(),
        "runCount": len(by_run),
        "overall": overall,
        "spendBreakdown": {
            "minimaxTotalUsd": overall["spend"]["minimaxCostUsd"],
            "minimaxV1ScorePlanUsd": v1_mm,
            "minimaxV2OrchestrationUsd": v2_mm,
            "minimaxV2CapUsd": 12.0,
            "geminiTotalUsd": v2_gem,
            "geminiCapUsd": 10.0,
            "groqTotalUsd": overall["spend"]["groqCostUsd"],
            "groqCapUsd": 0.0,
        },
        "judgeCalibration": overall["judgeCalibration"],
        "routerAccuracy": overall["routerAccuracy"],
        "byRun": by_run,
        "byTaskType": _group_by("taskType"),
        "byRepo": _group_by("repo"),
        "byInstructionStyle": _group_by("instructionStyle"),
        "byRunTypeRepoStyle": by_combo,
    }


def discover_default_ledgers(root: pathlib.Path = ROOT) -> list[tuple[str, dict[str, Any]]]:
    """Load ledgers from seed/demo-data.json, seed/evidence/factory-run*.json, and request-run*.json."""
    ledgers: list[tuple[str, dict[str, Any]]] = []
    seen_keys: set[tuple[str, str, str]] = set()

    def _add(label: str, data: dict[str, Any]) -> None:
        key = (
            str(data.get("recordedAt") or ""),
            str(data.get("profile") or _repo_from_ledger(data, label)),
            str(data.get("mode") or ""),
        )
        if key in seen_keys and key[0]:
            return
        seen_keys.add(key)
        ledgers.append((label, data))

    ev_dir = root / "seed" / "evidence"
    for pattern in ("factory-run*.json", "request-run*.json"):
        for path in sorted(ev_dir.glob(pattern)):
            _add(path.name, json.loads(path.read_text(encoding="utf-8")))

    demo_path = root / "seed" / "demo-data.json"
    if demo_path.is_file():
        demo = json.loads(demo_path.read_text(encoding="utf-8"))
        if demo.get("factoryRun"):
            _add("demo-data.json#factoryRun", demo["factoryRun"])
        for i, fr in enumerate(demo.get("factoryRuns") or []):
            _add(f"demo-data.json#factoryRuns[{i}]", fr)

    return ledgers


def main() -> int:
    parser = argparse.ArgumentParser(description="Compute H1 Factory Scorecard")
    parser.add_argument("--out", type=pathlib.Path, default=DEFAULT_OUT)
    parser.add_argument("--ledgers", type=pathlib.Path, nargs="*", default=None)
    args = parser.parse_args()

    if args.ledgers:
        ledgers = [(p.name, json.loads(p.read_text(encoding="utf-8"))) for p in args.ledgers]
    else:
        ledgers = discover_default_ledgers(ROOT)

    ev_dir = ROOT / "seed" / "evidence"
    judge_cal_path = ev_dir / "judge-calibration.json"
    router_cal_path = ev_dir / "router-calibration.json"
    judge_cal = json.loads(judge_cal_path.read_text(encoding="utf-8")) if judge_cal_path.is_file() else None
    router_cal = json.loads(router_cal_path.read_text(encoding="utf-8")) if router_cal_path.is_file() else None

    reviews: list[dict[str, Any]] = []
    for rp in sorted(list(ROOT.glob("review*.json")) + list(ev_dir.glob("review*.json"))):
        reviews.append(json.loads(rp.read_text(encoding="utf-8")))

    scorecard = build_scorecard(
        ledgers,
        judge_calibration=judge_cal,
        router_calibration=router_cal,
        reviews=reviews,
    )
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(scorecard, indent=2) + "\n", encoding="utf-8")
    ov = scorecard["overall"]
    print(
        f"Wrote {args.out.relative_to(ROOT)}: "
        f"proposed={ov['counts']['proposed']} accepted={ov['counts']['accepted']} "
        f"yield={ov['yield']} totalCostUsd=${ov['spend']['totalCostUsd']:.4f} "
        f"(minimax=${ov['spend']['minimaxCostUsd']:.4f}, gemini=${ov['spend']['geminiCostUsd']:.4f})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
