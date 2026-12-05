"""8.10 / H6 / G6 / G11 deterministic Orchestrator state machine, parallel slots, and ledger replay."""

from __future__ import annotations

import hashlib
import json
import os
import pathlib
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable, Iterable

from backend.factory import policy
from backend.factory.agents import (
    BugfixSpecialist,
    Candidate,
    FeatureSpecialist,
    JudgeAgent,
    RefactorSpecialist,
    RouterAgent,
    Specialist,
    merge_ungrounded_tests,
    rewrite_feedback_blind_safe,
    rubric_sha256,
    run_grounding_precheck,
)
from backend.factory.governance.guards import check_input, check_output
from backend.factory.governance.ledger import (
    append_event,
    canonical_json,
    create_ledger_header,
    verify_ledger,
)
from backend.factory.governance.modes import load_modes, modes_sha256
from backend.factory.profile import RepoProfile, load_profile
from backend.factory.providers import ProviderRegistry
from backend.factory.synthesizer import REVIEW_SCHEMA_VERSION


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def format_journey_line(summary: dict[str, Any]) -> str:
    """Format the 1-line journey summary required by §8.10."""
    item_id = summary.get("itemId") or summary.get("slug") or "item"
    route = summary.get("route") or summary.get("taskType") or "feature"
    conf = summary.get("routeConfidence")
    route_str = f"{route}({conf:.2f})" if isinstance(conf, (int, float)) else str(route)
    probe = summary.get("probe") or ("pass" if summary.get("probePassed", True) else "fail")
    gates = summary.get("gates") or ("pass" if summary.get("gatesPassed", True) else "fail")
    j_verdict = summary.get("judgeVerdict") or "none"
    j_mean = summary.get("judgeMean")
    judge_str = f"{j_verdict}({j_mean:.1f})" if isinstance(j_mean, (int, float)) else str(j_verdict)
    rule = summary.get("policyRule") or "P7"
    rounds = int(summary.get("rounds", 0))
    cost = float(summary.get("costUsd", 0.0))
    elapsed = int(round(float(summary.get("elapsedSec", summary.get("latencyMs", 0) / 1000.0))))
    return (
        f"item={item_id} route={route_str} probe={probe} gates={gates} "
        f"judge={judge_str} rule={rule} rounds={rounds} cost=${cost:.2f} time={elapsed}s"
    )


def run_parallel_slots(
    items: list[Any],
    fn: Callable[[int, Any], Any],
    *,
    max_concurrency: int = 3,
    seq_start: int = 1,
    trace_id: str = "",
) -> list[dict[str, Any]]:
    """H6 deterministic slot-ordered parallel executor.

    Pre-assigns slotIndex, seq, and spanId BEFORE submitting to ThreadPoolExecutor,
    then collects and returns results strictly in slot order regardless of completion order.
    """
    if not items:
        return []
    planned = [
        {
            "slotIndex": idx,
            "seq": seq_start + idx,
            "spanId": f"{(seq_start + idx):016x}",
            "traceId": trace_id,
            "item": item,
        }
        for idx, item in enumerate(items)
    ]

    results_by_slot: dict[int, Any] = {}
    workers = max(1, min(int(max_concurrency), len(planned)))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futs = {
            slot["slotIndex"]: pool.submit(fn, slot["slotIndex"], slot["item"])
            for slot in planned
        }
        for slot_idx in sorted(futs):
            results_by_slot[slot_idx] = futs[slot_idx].result()

    ordered: list[dict[str, Any]] = []
    for slot in planned:
        idx = slot["slotIndex"]
        ordered.append(
            {
                "slotIndex": idx,
                "seq": slot["seq"],
                "spanId": slot["spanId"],
                "traceId": slot["traceId"],
                "result": results_by_slot[idx],
            }
        )
    return ordered


def _apply_event_to_state(state: dict[str, Any], ev: dict[str, Any]) -> None:
    """Update pure policy state snapshot from one ledger event."""
    agent = str(ev.get("agent") or "")
    parsed = ev.get("parsedOutput") or {}
    if not isinstance(parsed, dict):
        parsed = {}

    cost = float(ev.get("costUsd") or 0.0)
    if cost > 0:
        state["cost_usd"] = round(float(state.get("cost_usd", 0.0)) + cost, 6)
    if agent not in ("orchestrator", "human", "gates", "probe"):
        state["calls_used"] = int(state.get("calls_used", 0)) + 1

    if agent == "router":
        state["router_ran"] = True
        state["router_valid"] = bool(parsed.get("valid", True)) and not ev.get("error")
        state["router_invalid_modules"] = list(parsed.get("invalidModules") or [])
        ranked = parsed.get("ranked") or []
        if ranked and isinstance(ranked, list) and isinstance(ranked[0], dict):
            state["router_top_type"] = ranked[0].get("type", "")
            c0 = float(ranked[0].get("confidence", 0.0))
            c1 = float(ranked[1].get("confidence", 0.0)) if len(ranked) > 1 else 0.0
            state["router_confidence"] = c0
            state["router_margin"] = round(c0 - c1, 6)
            if len(ranked) > 1:
                state["second_ranked_type"] = ranked[1].get("type")
        if "retrievalNoMatch" in parsed:
            state["retrieval_no_match"] = parsed["retrievalNoMatch"]
        if parsed.get("clarifyingQuestions"):
            state["clarifying_questions"] = list(parsed["clarifyingQuestions"])
        if parsed.get("taskType"):
            state["task_type"] = parsed["taskType"]

    elif agent in ("specialist", "head0", "headA", "headB", "headR", "bugsmith"):
        if parsed.get("status") == "type_unsupported":
            state["specialist_status"] = "type_unsupported"
        if parsed.get("status") == "revise_skipped":
            state["revise_unavailable"] = True
            state["revise_unavailable_reason"] = str(parsed.get("reason") or "revise_unavailable")
        if parsed.get("taskType"):
            state["task_type"] = parsed["taskType"]
        if ev.get("verdict") == "reject" or parsed.get("passed") is False:
            state["gates_evaluated"] = True
            state["gates_passed"] = False
            state["failed_gate"] = str(parsed.get("reason") or ev.get("error") or f"{agent}_reject")

    elif agent == "probe":
        state["probe_passed"] = bool(parsed.get("passed", ev.get("verdict") == "pass"))

    elif agent == "gates":
        state["gates_evaluated"] = True
        state["gates_passed"] = bool(parsed.get("passed", ev.get("verdict") == "pass"))
        if not state["gates_passed"]:
            state["failed_gate"] = str(parsed.get("failedGate") or parsed.get("reason") or "gate_failed")

    elif agent == "judge":
        state["judge_ran"] = True
        state["judge_verdict"] = str(parsed.get("verdict") or ev.get("verdict") or "uncertain")
        state["judge_scores"] = dict(parsed.get("scores") or {})
        state["judge_feedback"] = list(parsed.get("feedback") or [])
        state["citations_valid"] = bool(parsed.get("citationsValid", True))
        state["grounding_capped"] = bool(parsed.get("groundingCapped", False))
        state["ungrounded_tests"] = list(parsed.get("ungroundedTests") or [])
        state["untested_requirements"] = list(parsed.get("untestedRequirements") or [])
        state["judge_provider"] = str(ev.get("provider") or parsed.get("provider") or "minimax")
        if parsed.get("panelVotes"):
            state["panel_votes"] = list(parsed["panelVotes"])

    elif agent == "panel":
        votes = parsed.get("votes") or parsed.get("panelVotes")
        if isinstance(votes, list):
            state["panel_votes"] = list(votes)

    elif agent == "human":
        state["human_decision"] = parsed.get("decision") or ev.get("decision")

    elif agent == "orchestrator":
        if ev.get("name") == "gate all":
            state["gates_evaluated"] = True
            state["gates_passed"] = bool(parsed.get("passed", ev.get("verdict") == "pass"))
            if not state["gates_passed"]:
                state["failed_gate"] = str(parsed.get("failedGate") or parsed.get("reason") or "gate_failed")
        dec = ev.get("decision") or ev.get("verdict")
        if dec == "revise":
            state["revision_rounds"] = int(state.get("revision_rounds", 0)) + 1
        elif dec == "reroute":
            state["reroutes_used"] = int(state.get("reroutes_used", 0)) + 1
            if parsed.get("rerouteType"):
                state["task_type"] = parsed["rerouteType"]
                state["probe_passed"] = None
        elif dec == "resample_router":
            state["router_resamples"] = int(state.get("router_resamples", 0)) + 1
        elif dec == "resample_judge":
            state["judge_resamples"] = int(state.get("judge_resamples", 0)) + 1


def simulate_ledger(
    ledger: dict[str, Any],
    modes: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """8.10 offline replay: step recorded events through pure policy.decide without API keys or Docker."""
    eff_modes = modes or {
        "rules": {**policy.DEFAULT_MODES["rules"], **(ledger.get("modes") or {})},
        "judgeModes": ledger.get("judgeModes") or policy.DEFAULT_MODES["judgeModes"],
        "limits": ledger.get("limits") or policy.DEFAULT_MODES["limits"],
    }
    events = ledger.get("events") or []
    by_item: dict[str, list[dict[str, Any]]] = {}
    for ev in events:
        if not isinstance(ev, dict):
            continue
        item_id = str(ev.get("itemId") or ev.get("slug") or "item-1")
        by_item.setdefault(item_id, []).append(ev)

    summaries: list[dict[str, Any]] = []
    for item_id, item_events in by_item.items():
        ordered = sorted(item_events, key=lambda e: int(e.get("seq", 0)))
        state: dict[str, Any] = {
            "task_type": "feature",
            "calls_used": 0,
            "cost_usd": 0.0,
            "revision_rounds": 0,
            "reroutes_used": 0,
            "router_resamples": 0,
            "judge_resamples": 0,
        }
        prior_events: list[dict[str, Any]] = []
        decisions_replayed: list[dict[str, Any]] = []
        all_matched = True

        for ev in ordered:
            if ev.get("agent") == "orchestrator" and ev.get("policyRule"):
                dec = policy.decide(state, prior_events, modes=eff_modes)
                rec_rule = ev.get("policyRule")
                rec_action = ev.get("decision") or ev.get("verdict")
                action_match = (dec.action == rec_action) or (
                    dec.action in ("escalate", "human") and rec_action in ("escalate", "human")
                )
                matched = (dec.rule == rec_rule) and action_match
                if not matched:
                    all_matched = False
                decisions_replayed.append(
                    {
                        "seq": ev.get("seq"),
                        "recordedRule": rec_rule,
                        "recordedAction": rec_action,
                        "replayedRule": dec.rule,
                        "replayedAction": dec.action,
                        "matched": matched,
                        "explanation": dec.explanation,
                    }
                )
            _apply_event_to_state(state, ev)
            prior_events.append(ev)

        scores = state.get("judge_scores") or {}
        j_mean = round(sum(scores.values()) / len(scores), 1) if scores else None
        last_dec = decisions_replayed[-1] if decisions_replayed else {}
        fallback_dec = None if last_dec else policy.decide(state, prior_events, modes=eff_modes)
        summary = {
            "itemId": item_id,
            "taskType": state.get("task_type", "feature"),
            "route": state.get("router_top_type") or state.get("task_type") or "feature",
            "routeConfidence": state.get("router_confidence"),
            "probe": "pass" if state.get("probe_passed", True) else "fail",
            "gates": "pass" if state.get("gates_passed", True) else "fail",
            "judgeVerdict": state.get("judge_verdict") or "none",
            "judgeMean": j_mean,
            "policyRule": last_dec.get("replayedRule") or (fallback_dec.rule if fallback_dec else "P7"),
            "finalAction": last_dec.get("replayedAction") or (fallback_dec.action if fallback_dec else "accept"),
            "rounds": state.get("revision_rounds", 0),
            "costUsd": round(float(state.get("cost_usd", 0.0)), 4),
            "elapsedSec": 0,
            "allMatched": all_matched,
            "decisions": decisions_replayed,
        }
        summary["journeyLine"] = format_journey_line(summary)
        summaries.append(summary)

    return summaries


@dataclass
class OrchestratorItemResult:
    item_id: str
    status: str  # accepted | judged | rejected | escalated | deferred
    decision: policy.Decision
    candidate: Candidate | None = None
    gate_report: dict[str, Any] = field(default_factory=dict)
    journey_line: str = ""


class Orchestrator:
    """Deterministic state machine driving Router -> Specialist -> Probe -> Gates -> Judge -> Policy."""

    def __init__(
        self,
        profile: RepoProfile | None = None,
        modes: dict[str, Any] | None = None,
        registry: ProviderRegistry | None = None,
        router: RouterAgent | None = None,
        judge: JudgeAgent | None = None,
        specialists: dict[str, Specialist] | None = None,
    ) -> None:
        self.profile = profile or load_profile("click")
        self.modes = modes or load_modes()
        self.registry = registry or ProviderRegistry(modes=self.modes)
        self.router = router or RouterAgent(profile=self.profile, registry=self.registry)
        self.judge = judge or JudgeAgent(registry=self.registry, modes=self.modes)
        self.specialists: dict[str, Specialist] = specialists or {
            "feature": FeatureSpecialist(profile=self.profile),
            "bugfix": BugfixSpecialist(profile=self.profile),
            "refactor": RefactorSpecialist(profile=self.profile),
        }

    def create_ledger(self, *, run_id: str | None = None, mode: str = "orchestrated") -> dict[str, Any]:
        return create_ledger_header(
            run_id=run_id,
            profile=self.profile.name,
            repo=self.profile.repo_slug,
            base_commit=self.profile.base_commit,
            mode=mode,
            modes=self.modes,
            modes_sha256_hex=modes_sha256(self.modes),
            rubric_sha256=rubric_sha256(),
        )

    def _record_decision(
        self,
        ledger: dict[str, Any],
        item_id: str,
        round_no: int,
        dec: policy.Decision,
    ) -> None:
        append_event(
            ledger,
            {
                "itemId": item_id,
                "agent": "orchestrator",
                "round": round_no,
                "name": f"decide {dec.rule}",
                "decision": dec.action,
                "verdict": dec.action,
                "policyRule": dec.rule,
                "reason": dec.reason,
                "mode": dec.mode,
                "inputsUsed": dec.inputs_used,
                "explanation": dec.explanation,
                "wouldHave": dec.would_have,
                "rerouteType": dec.reroute_type,
                "costUsd": 0.0,
            },
        )

    def run_item(
        self,
        item: dict[str, Any],
        *,
        ledger: dict[str, Any],
        symbol_summary: str = "",
        retrieval_results: list[dict[str, Any]] | None = None,
        retrieval_no_match: bool | None = None,
        memory_lessons: list[dict[str, Any]] | None = None,
        gate_runner: Callable[[Candidate], dict[str, Any]] | None = None,
        sub_cap_bucket: str | None = "request_demo",
        judge_override_chain: list[str] | None = None,
    ) -> OrchestratorItemResult:
        """Execute one request-mode or mining-mode item through the deterministic state machine."""
        t0 = time.monotonic()
        item_id = str(item.get("itemId") or item.get("slug") or "item-1")
        request_text = str(item.get("text") or item.get("requestText") or "")
        preset_type = item.get("taskType")
        is_request_mode = bool(request_text and not preset_type)

        state: dict[str, Any] = {
            "task_type": preset_type or "feature",
            "calls_used": 0,
            "cost_usd": 0.0,
            "wall_clock_minutes": 0.0,
            "revision_rounds": 0,
            "reroutes_used": 0,
            "router_resamples": 0,
            "judge_resamples": 0,
            "retrieval_no_match": retrieval_no_match,
        }
        item_events: list[dict[str, Any]] = []

        # G4 input guard on human text
        if request_text:
            g4_in = check_input(request_text, source="request", modes=self.modes)
            ev_g4 = append_event(
                ledger,
                {
                    "itemId": item_id,
                    "agent": "guard_input",
                    "round": 0,
                    "name": "guard input",
                    "verdict": g4_in.action,
                    "parsedOutput": {
                        "allowed": g4_in.allowed,
                        "action": g4_in.action,
                        "flags": g4_in.flags,
                        "wouldBlock": g4_in.would_block,
                        "reason": g4_in.reason,
                    },
                    "costUsd": 0.0,
                },
            )
            item_events.append(ev_g4)
            if not g4_in.allowed:
                dec = policy.Decision(
                    action="escalate" if g4_in.action == "escalate" else "reject",
                    rule="G4",
                    reason=g4_in.reason or "input_guard_blocked",
                    mode="enforce",
                    inputs_used={"flags": g4_in.flags},
                    explanation=f"Blocked/escalated by G4 input guard ({g4_in.reason}).",
                )
                return OrchestratorItemResult(
                    item_id=item_id,
                    status="escalated" if dec.action == "escalate" else "rejected",
                    decision=dec,
                    journey_line=format_journey_line(
                        {"itemId": item_id, "policyRule": "G4", "elapsedSec": time.monotonic() - t0}
                    ),
                )
            request_text = g4_in.sanitized_text

        # 1. Router (skipped in mining mode when preset_type is supplied)
        router_brief = ""
        if not preset_type:
            # Check P11 before router call
            pre_dec = policy.decide(state, item_events, modes=self.modes)
            if pre_dec.action == "defer":
                self._record_decision(ledger, item_id, 0, pre_dec)
                return OrchestratorItemResult(item_id=item_id, status="deferred", decision=pre_dec)

            r_res = self.router.route(
                request_text,
                symbol_summary=symbol_summary,
                retrieval_results=retrieval_results,
                memory_lessons=memory_lessons,
                sub_cap_bucket=sub_cap_bucket,
            )
            parsed_router = r_res.output.model_dump() if r_res.output else {}
            parsed_router["valid"] = r_res.valid
            parsed_router["invalidModules"] = r_res.invalid_modules
            if retrieval_no_match is not None:
                parsed_router["retrievalNoMatch"] = retrieval_no_match
            ev_r = append_event(
                ledger,
                {
                    "itemId": item_id,
                    "agent": "router",
                    "round": 0,
                    "name": f"invoke_agent router",
                    "provider": r_res.provider,
                    "model": r_res.model,
                    "inputSha256": _sha256_text(request_text),
                    "outputSha256": _sha256_text(canonical_json(parsed_router)),
                    "parsedOutput": parsed_router,
                    "artifactsShown": r_res.artifacts_shown,
                    "blindnessCheck": r_res.blindness_check,
                    "costUsd": r_res.cost_usd,
                    "tokens": {"input": r_res.prompt_tokens, "output": r_res.completion_tokens},
                    "latencyMs": r_res.latency_ms,
                    "error": r_res.error,
                },
            )
            item_events.append(ev_r)
            _apply_event_to_state(state, ev_r)
            if r_res.output:
                state["task_type"] = r_res.output.ranked[0].type
                router_brief = r_res.output.restatedRequirement
                item = {**item, "targetModules": list(r_res.output.targetModules)}

            dec = policy.decide(state, item_events, modes=self.modes)
            if dec.action in ("reject", "escalate", "defer", "resample_router"):
                self._record_decision(ledger, item_id, 0, dec)
                status = {"reject": "rejected", "defer": "deferred"}.get(dec.action, "escalated")
                jline = format_journey_line(
                    {
                        "itemId": item_id,
                        "route": state.get("router_top_type") or "unknown",
                        "routeConfidence": state.get("router_confidence"),
                        "probe": "skip",
                        "gates": "skip",
                        "judgeVerdict": "skip",
                        "policyRule": dec.rule,
                        "rounds": 0,
                        "costUsd": state.get("cost_usd", 0.0),
                        "elapsedSec": time.monotonic() - t0,
                    }
                )
                return OrchestratorItemResult(item_id=item_id, status=status, decision=dec, journey_line=jline)

        # 2. Specialist -> Probe -> Gates -> Judge loop (with up to maxRevisionRounds + 1 reroute)
        candidate: Candidate | None = None
        gate_report: dict[str, Any] = {}
        feedback_items: list[dict[str, Any]] = []
        round_no = 0
        while True:
            state["wall_clock_minutes"] = (time.monotonic() - t0) / 60.0
            pre_dec = policy.decide(state, item_events, modes=self.modes)
            if pre_dec.action == "defer":
                self._record_decision(ledger, item_id, round_no, pre_dec)
                return OrchestratorItemResult(
                    item_id=item_id, status="deferred", decision=pre_dec, candidate=candidate, gate_report=gate_report
                )

            t_type = str(state.get("task_type") or "feature")
            spec = self.specialists.get(t_type) or BugfixSpecialist()
            brief = {**item, "taskType": t_type, "router_brief": router_brief}
            if candidate is None or dec_reroute_pending(item_events):
                candidate = spec.build(brief, feedback=feedback_items or None)
            else:
                candidate = spec.revise(candidate, feedback_items)

            ev_sp = append_event(
                ledger,
                {
                    "itemId": item_id,
                    "agent": "specialist",
                    "round": round_no,
                    "name": f"invoke_agent {t_type}_specialist",
                    "provider": "minimax",
                    "model": (
                        (candidate.synthesis.model_used if candidate.synthesis and candidate.synthesis.model_used else "")
                        or getattr(candidate, "model_used", "")
                        or str(brief.get("model_override") or "").strip()
                        or os.environ.get("MINIMAX_SYNTH_MODEL", "MiniMax-M3").strip()
                        or "MiniMax-M3"
                    ),
                    "parsedOutput": {
                        "taskType": t_type,
                        "status": candidate.status,
                        "slug": candidate.contract.slug if candidate.contract else None,
                    },
                    "costUsd": candidate.cost_usd,
                    "tokens": {
                        "input": candidate.prompt_tokens,
                        "output": candidate.completion_tokens,
                        "cached": getattr(candidate, "cached_tokens", 0),
                    },
                    "cachedTokens": getattr(candidate, "cached_tokens", 0),
                    "retries": int(getattr(candidate, "retries", 0) or 0),
                    "error": candidate.error,
                },
            )
            item_events.append(ev_sp)
            _apply_event_to_state(state, ev_sp)

            if candidate.status == "type_unsupported":
                dec = policy.decide(state, item_events, modes=self.modes)
                self._record_decision(ledger, item_id, round_no, dec)
                return OrchestratorItemResult(
                    item_id=item_id, status="escalated", decision=dec, candidate=candidate
                )

            # Precondition probe (P6)
            probe_res = spec.precondition(candidate)
            ev_pr = append_event(
                ledger,
                {
                    "itemId": item_id,
                    "agent": "probe",
                    "round": round_no,
                    "name": "execute_tool misroute_probe",
                    "verdict": "pass" if probe_res.passed else "fail",
                    "parsedOutput": {"passed": probe_res.passed, "reason": probe_res.reason, **probe_res.details},
                    "costUsd": 0.0,
                },
            )
            item_events.append(ev_pr)
            _apply_event_to_state(state, ev_pr)

            if not probe_res.passed:
                dec = policy.decide(state, item_events, modes=self.modes)
                self._record_decision(ledger, item_id, round_no, dec)
                if dec.action == "reroute" and dec.reroute_type:
                    _apply_event_to_state(
                        state,
                        {"agent": "orchestrator", "decision": "reroute", "parsedOutput": {"rerouteType": dec.reroute_type}},
                    )
                    candidate = None
                    continue
                return OrchestratorItemResult(
                    item_id=item_id, status="escalated", decision=dec, candidate=candidate
                )

            # G4 output guard
            if candidate.contract:
                out_instr = check_output(candidate.contract.instruction_md, kind="instruction")
                if not out_instr.passed:
                    gate_report = {"passed": False, "failedGate": "outputGuard", "violations": out_instr.violations}
                elif gate_runner is not None:
                    gate_report = gate_runner(candidate)
                else:
                    gate_report = {
                        "passed": candidate.status == "built",
                        "failedGate": None if candidate.status == "built" else "synthesis_failed",
                        "nopReward": 0.0 if candidate.status == "built" else 1.0,
                        "oracleReward": 1.0 if candidate.status == "built" else 0.0,
                    }
            else:
                gate_report = {"passed": False, "failedGate": "missing_contract"}

            if isinstance(gate_report.get("ambiguity"), dict):
                amb_cost = float(gate_report.get("ambiguityCostUsd") or 0.0)
                amb_ref_cost = float(gate_report.get("ambiguityRefineCostUsd") or 0.0)
                amb_prov = str(gate_report.get("ambiguityProvider") or "gemini")
                amb_model = str(gate_report.get("ambiguityModel") or "")
                amb_tok = gate_report.get("ambiguityTokens") or {}
                amb_in = int(amb_tok.get("input", 0) or 0)
                amb_out = int(amb_tok.get("output", 0) or 0)
                amb_cached = int(gate_report.get("ambiguityCachedTokens", amb_tok.get("cached", 0)) or 0)
                amb_retries = int(gate_report.get("ambiguityRetries", 0) or 0)
                if amb_cost > 0 or gate_report["ambiguity"].get("k", 0) > 0:
                    ev_amb_payload: dict[str, Any] = {
                        "itemId": item_id,
                        "agent": "ambiguity_solver",
                        "round": round_no,
                        "name": "ambiguity_gate",
                        "provider": amb_prov,
                        "model": amb_model,
                        "verdict": "pass" if gate_report["ambiguity"].get("passedGate") else "fail",
                        "parsedOutput": gate_report["ambiguity"],
                        "tokens": {"input": amb_in, "output": amb_out, "cached": amb_cached},
                        "cachedTokens": amb_cached,
                        "costUsd": amb_cost,
                    }
                    if amb_retries:
                        ev_amb_payload["retries"] = amb_retries
                    ev_amb = append_event(ledger, ev_amb_payload)
                    item_events.append(ev_amb)
                    _apply_event_to_state(state, ev_amb)
                if amb_ref_cost > 0:
                    ev_ref = append_event(
                        ledger,
                        {
                            "itemId": item_id,
                            "agent": "head0",
                            "round": round_no,
                            "name": "ambiguity_refine",
                            "provider": "minimax",
                            "artifactsShown": (
                                [{"kind": "instruction", "sha256": _sha256_text(candidate.contract.instruction_md)}]
                                if candidate.contract is not None
                                else []
                            ),
                            "blindnessCheck": "pass",
                            "parsedOutput": {"refined": True},
                            "costUsd": amb_ref_cost,
                        },
                    )
                    item_events.append(ev_ref)
                    _apply_event_to_state(state, ev_ref)

            ev_g = append_event(
                ledger,
                {
                    "itemId": item_id,
                    "agent": "gates",
                    "round": round_no,
                    "name": "gate deterministic",
                    "verdict": "pass" if gate_report.get("passed") else "fail",
                    "parsedOutput": gate_report,
                    "costUsd": 0.0,
                },
            )
            item_events.append(ev_g)
            _apply_event_to_state(state, ev_g)

            if not gate_report.get("passed"):
                dec = policy.decide(state, item_events, modes=self.modes)
                self._record_decision(ledger, item_id, round_no, dec)
                jline = format_journey_line(
                    {
                        "itemId": item_id,
                        "route": state.get("router_top_type") or t_type,
                        "routeConfidence": state.get("router_confidence"),
                        "probe": "pass",
                        "gates": "fail",
                        "judgeVerdict": "skip",
                        "policyRule": dec.rule,
                        "rounds": round_no,
                        "costUsd": state.get("cost_usd", 0.0),
                        "elapsedSec": time.monotonic() - t0,
                    }
                )
                return OrchestratorItemResult(
                    item_id=item_id, status="rejected", decision=dec, candidate=candidate, gate_report=gate_report, journey_line=jline
                )

            # Judge evaluation
            assert candidate.contract is not None
            j_res = self.judge.evaluate(
                instruction=candidate.contract.instruction_md,
                tests=candidate.test_feature_py,
                reference_patch=candidate.feature_patch,
                gate_report=gate_report,
                task_type=t_type,
                instruction_style=candidate.contract.instruction_style,
                router_brief=router_brief,
                sub_cap_bucket=sub_cap_bucket,
                override_chain=judge_override_chain,
            )
            j_parsed = j_res.output.model_dump() if j_res.output else {}
            j_parsed["citationsValid"] = j_res.citations_valid
            j_parsed["groundingCapped"] = bool(j_res.grounding_check and j_res.grounding_check.traceability_capped)
            j_parsed["ungroundedTests"] = list(j_res.grounding_check.ungrounded_tests) if j_res.grounding_check else []
            j_parsed["untestedRequirements"] = list(j_res.grounding_check.untested_requirements) if j_res.grounding_check else []
            j_parsed["provider"] = j_res.provider

            ev_j = append_event(
                ledger,
                {
                    "itemId": item_id,
                    "agent": "judge",
                    "round": round_no,
                    "name": "invoke_agent judge",
                    "provider": j_res.provider,
                    "model": j_res.model,
                    "rubricSha256": j_res.rubric_sha256,
                    "parsedOutput": j_parsed,
                    "artifactsShown": j_res.artifacts_shown,
                    "blindnessCheck": j_res.blindness_check,
                    "costUsd": j_res.cost_usd,
                    "tokens": {"input": j_res.prompt_tokens, "output": j_res.completion_tokens},
                    "latencyMs": j_res.latency_ms,
                    "error": j_res.error,
                },
            )
            item_events.append(ev_j)
            _apply_event_to_state(state, ev_j)

            dec = policy.decide(state, item_events, modes=self.modes)
            if dec.action == "panel":
                panel_results = self.judge.run_panel(
                    instruction=candidate.contract.instruction_md,
                    tests=candidate.test_feature_py,
                    reference_patch=candidate.feature_patch,
                    gate_report=gate_report,
                    task_type=t_type,
                    instruction_style=candidate.contract.instruction_style,
                    router_brief=router_brief,
                    sub_cap_bucket=sub_cap_bucket,
                )
                votes = [state.get("judge_verdict", "uncertain")]
                for idx_p, pr in enumerate(panel_results, 1):
                    v = pr.output.verdict if pr.output else "uncertain"
                    votes.append(v)
                    ev_jp = append_event(
                        ledger,
                        {
                            "itemId": item_id,
                            "agent": f"judge_panel_{idx_p}",
                            "round": round_no,
                            "name": "invoke_agent judge_panel",
                            "provider": pr.provider,
                            "model": pr.model,
                            "parsedOutput": pr.output.model_dump() if pr.output else {"verdict": "uncertain"},
                            "costUsd": pr.cost_usd,
                        },
                    )
                    item_events.append(ev_jp)
                    _apply_event_to_state(state, ev_jp)
                ev_p = append_event(
                    ledger,
                    {
                        "itemId": item_id,
                        "agent": "panel",
                        "round": round_no,
                        "name": "decide P10_panel",
                        "parsedOutput": {"votes": votes},
                        "costUsd": 0.0,
                    },
                )
                item_events.append(ev_p)
                _apply_event_to_state(state, ev_p)
                dec = policy.decide(state, item_events, modes=self.modes)

            self._record_decision(ledger, item_id, round_no, dec)

            if dec.action == "revise":
                round_no += 1
                state["revision_rounds"] = round_no
                extra_ungrounded: list[str] = []
                if dec.rule == "P15" and candidate.contract is not None and candidate.test_feature_py:
                    gc_pre = run_grounding_precheck(
                        candidate.contract.instruction_md,
                        candidate.test_feature_py,
                        fail_to_pass=candidate.fail_to_pass,
                        registry=self.registry,
                        env=self.registry.env,
                        sub_cap_bucket=sub_cap_bucket,
                    )
                    if gc_pre.ran:
                        extra_ungrounded = list(gc_pre.flagged)
                        ev_gc = append_event(
                            ledger,
                            {
                                "itemId": item_id,
                                "agent": "grounding_check",
                                "round": round_no - 1,
                                "name": "invoke_agent grounding_check",
                                "provider": gc_pre.provider,
                                "model": gc_pre.model,
                                "parsedOutput": {
                                    "perTest": gc_pre.per_test,
                                    "flagged": gc_pre.flagged,
                                },
                                "artifactsShown": gc_pre.artifacts_shown,
                                "blindnessCheck": gc_pre.blindness_check,
                                "tokens": {"input": gc_pre.input_tokens, "output": 0},
                                "costUsd": gc_pre.cost_usd,
                                "latencyMs": gc_pre.latency_ms,
                            },
                        )
                        item_events.append(ev_gc)
                        _apply_event_to_state(state, ev_gc)
                feedback_items, _ = build_revise_feedback(
                    judge_feedback=j_res.output.feedback if j_res.output else None,
                    policy_feedback=dec.feedback,
                    judge_ungrounded_tests=(
                        list(j_res.grounding_check.ungrounded_tests) if j_res.grounding_check else None
                    ),
                    untested_requirements=(
                        list(j_res.grounding_check.untested_requirements) if j_res.grounding_check else None
                    ),
                    extra_ungrounded_tests=extra_ungrounded,
                )
                continue

            # §9.8: Request-mode bugfix stops at 'judged' and requires human accept before publishing
            if dec.action == "accept" and is_request_mode and t_type == "bugfix":
                final_status = "judged"
            elif dec.action == "accept":
                final_status = "accepted"
            elif dec.action == "reject":
                final_status = "rejected"
            elif dec.action == "defer":
                final_status = "deferred"
            else:
                final_status = "escalated"

            scores = state.get("judge_scores") or {}
            j_mean = round(sum(scores.values()) / len(scores), 1) if scores else None
            jline = format_journey_line(
                {
                    "itemId": item_id,
                    "route": state.get("router_top_type") or t_type,
                    "routeConfidence": state.get("router_confidence"),
                    "probe": "pass",
                    "gates": "pass",
                    "judgeVerdict": state.get("judge_verdict", "accept"),
                    "judgeMean": j_mean,
                    "policyRule": dec.rule,
                    "rounds": round_no,
                    "costUsd": state.get("cost_usd", 0.0),
                    "elapsedSec": time.monotonic() - t0,
                }
            )
            return OrchestratorItemResult(
                item_id=item_id,
                status=final_status,
                decision=dec,
                candidate=candidate,
                gate_report=gate_report,
                journey_line=jline,
            )


def build_revise_feedback(
    *,
    judge_feedback: list[Any] | None = None,
    policy_feedback: list[dict[str, Any]] | None = None,
    judge_ungrounded_tests: list[str] | None = None,
    untested_requirements: list[str] | None = None,
    extra_ungrounded_tests: list[str] | None = None,
) -> tuple[list[dict[str, Any]], list[str]]:
    """Combine blind-safe Judge feedback, P15 feedback, and ungrounded test names for Head B.

    Head A items stay strictly blind (criterion + test name only, never test bodies).
    Returns (combined_feedback_items, merged_ungrounded_test_names).
    """
    items: list[dict[str, Any]] = []
    if judge_feedback:
        items.extend(rewrite_feedback_blind_safe(list(judge_feedback)))
    seen_head_b_tests: set[str] = {
        str(fb.get("test") or "").split("::")[-1].strip()
        for fb in items
        if isinstance(fb, dict) and fb.get("target") == "headB" and fb.get("test")
    }
    for fb in policy_feedback or []:
        if not isinstance(fb, dict):
            continue
        tname = str(fb.get("test") or "").split("::")[-1].strip()
        if fb.get("target") == "headB" and tname:
            if tname in seen_head_b_tests:
                continue
            seen_head_b_tests.add(tname)
        items.append(dict(fb))

    merged_ungrounded = sorted(
        {
            str(t).split("::")[-1].strip()
            for t in [*(judge_ungrounded_tests or []), *(extra_ungrounded_tests or [])]
            if str(t).strip()
        }
    )
    for tname in merged_ungrounded:
        if tname not in seen_head_b_tests:
            seen_head_b_tests.add(tname)
            items.append(
                {
                    "target": "headB",
                    "criterion": "traceability",
                    "test": tname,
                    "issue": (
                        f"Test '{tname}' is not explicitly grounded in the instruction; "
                        "drop unrequested assertions or align strictly with the instruction."
                    ),
                }
            )
    for req in untested_requirements or []:
        r_str = str(req).strip()
        if r_str and not any(
            isinstance(fb, dict) and fb.get("target") == "headB" and fb.get("quote") == r_str
            for fb in items
        ):
            items.append(
                {
                    "target": "headB",
                    "criterion": "traceability",
                    "quote": r_str,
                    "issue": f"Requirement '{r_str}' has no mapped test; cover it explicitly.",
                }
            )
    return items, merged_ungrounded


def format_head_b_grounding_feedback(
    feedback_items: list[dict[str, Any]],
    ungrounded_tests: list[str] | None = None,
    untested_requirements: list[str] | None = None,
) -> str:
    """Format actionable Head B revision instructions from Judge/P15 grounding feedback."""
    lines: list[str] = []
    merged_tests = sorted(
        {
            *(str(t).split("::")[-1].strip() for t in (ungrounded_tests or []) if str(t).strip()),
            *(
                str(fb.get("test") or "").split("::")[-1].strip()
                for fb in feedback_items
                if isinstance(fb, dict)
                and (fb.get("target") == "headB" or fb.get("criterion") == "traceability")
                and fb.get("test")
            ),
        }
    )
    if merged_tests:
        lines.append(
            "Ungrounded tests (drop any assertion not explicitly stated in the instruction): "
            + ", ".join(merged_tests)
        )
    merged_reqs = sorted(
        {
            *(str(r).strip() for r in (untested_requirements or []) if str(r).strip()),
            *(
                str(fb.get("quote") or "").strip()
                for fb in feedback_items
                if isinstance(fb, dict)
                and fb.get("target") == "headB"
                and str(fb.get("quote") or "").strip().upper().startswith(("AC", "REQ"))
            ),
        }
    )
    if merged_reqs:
        lines.append("Uncovered requirements to test explicitly: " + ", ".join(merged_reqs))
    for fb in feedback_items:
        if not isinstance(fb, dict):
            continue
        if fb.get("target") == "headB" or fb.get("criterion") == "traceability":
            issue = str(fb.get("issue") or "").strip()
            if issue:
                lines.append(f"- {issue}")
    return "\n".join(dict.fromkeys(lines))


def dec_reroute_pending(events: list[dict[str, Any]]) -> bool:
    return bool(events and events[-1].get("agent") == "orchestrator" and events[-1].get("decision") == "reroute")


def _default_reviewer() -> str:
    try:
        proc = subprocess.run(["git", "config", "user.name"], capture_output=True, text=True, timeout=5)
        if proc.returncode == 0 and proc.stdout.strip():
            return proc.stdout.strip()
    except Exception:
        pass
    return "ForgeBench reviewer"


def resume_from_review(
    ledger: dict[str, Any],
    review_path: pathlib.Path,
    *,
    reviewer: str | None = None,
    modes: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """12.x `resume --review review.json --ledger <ledger>`: process human decisions with P1 gate veto."""
    ok_chain, chain_errs = verify_ledger(ledger)
    if ledger.get("schemaVersion") == 2 and not ok_chain:
        raise ValueError(f"Ledger failed G11 integrity check: {chain_errs}")

    raw = json.loads(review_path.read_text(encoding="utf-8"))
    if raw.get("schema") != REVIEW_SCHEMA_VERSION:
        raise ValueError(f"Unsupported review schema {raw.get('schema')!r}")

    eff_modes = modes or load_modes()
    eff_reviewer = reviewer or _default_reviewer()
    decided_at = datetime.now(timezone.utc).isoformat(timespec="seconds")

    # Index latest gate status per itemId from ledger events
    latest_gates: dict[str, tuple[bool, str]] = {}
    for ev in ledger.get("events") or []:
        if ev.get("agent") == "gates" or (ev.get("agent") == "orchestrator" and ev.get("name") == "gate all"):
            iid = str(ev.get("itemId") or ev.get("slug") or "")
            parsed = ev.get("parsedOutput") or {}
            passed = bool(parsed.get("passed", ev.get("verdict") == "pass"))
            failed_gate = str(parsed.get("failedGate") or "gate_failed")
            latest_gates[iid] = (passed, failed_gate)

    results: list[dict[str, Any]] = []
    for esc in raw.get("escalations") or []:
        iid = str(esc.get("itemId") or esc.get("escalationId") or "")
        decision = str(esc.get("decision") or "")
        if decision not in ("accept", "reject", "reroute", "clarify"):
            raise ValueError(f"Unknown escalation decision {decision!r} for {iid}")

        if decision == "clarify":
            clar = str(esc.get("clarification") or "")
            if len(clar) > 280:
                raise ValueError(f"Clarification for {iid} exceeds 280 characters ({len(clar)})")
            g4 = check_input(clar, source="clarify", modes=eff_modes)
            if not g4.allowed:
                raise ValueError(f"Clarification for {iid} blocked by G4 input guard: {g4.reason}")
            clar = g4.sanitized_text
            esc_payload = {**esc, "clarification": clar}
        else:
            esc_payload = dict(esc)

        append_event(
            ledger,
            {
                "itemId": iid,
                "agent": "human",
                "name": f"human {decision}",
                "decision": decision,
                "reviewer": eff_reviewer,
                "decidedAt": decided_at,
                "parsedOutput": esc_payload,
                "costUsd": 0.0,
            },
        )

        # P1 hard rule: human accept is refused if deterministic gates never ran or any gate failed
        if iid in latest_gates:
            gates_evaluated = True
            gates_passed, failed_gate = latest_gates[iid]
        else:
            gates_evaluated = False
            gates_passed, failed_gate = False, "gates_not_run"
        if decision == "accept" and (not gates_evaluated or not gates_passed):
            p1_dec = policy.decide(
                {
                    "gates_evaluated": gates_evaluated,
                    "gates_passed": gates_passed,
                    "failed_gate": failed_gate,
                    "human_decision": "accept",
                },
                [],
                modes=eff_modes,
            )
            append_event(
                ledger,
                {
                    "itemId": iid,
                    "agent": "orchestrator",
                    "name": "decide P1",
                    "decision": p1_dec.action,
                    "policyRule": p1_dec.rule,
                    "reason": p1_dec.reason,
                    "mode": "enforce",
                    "explanation": p1_dec.explanation,
                    "costUsd": 0.0,
                },
            )
            results.append(
                {
                    "itemId": iid,
                    "requestedDecision": "accept",
                    "finalAction": "reject",
                    "policyRule": p1_dec.rule,
                    "reason": p1_dec.reason,
                    "accepted": False,
                }
            )
        else:
            results.append(
                {
                    "itemId": iid,
                    "requestedDecision": decision,
                    "finalAction": decision,
                    "policyRule": "HUMAN",
                    "reason": esc.get("reason") or decision,
                    "accepted": decision == "accept",
                }
            )

    return results
