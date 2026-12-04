"""8.10 / G8 / G9 pure deterministic policy table P1-P15.

No I/O, no LLM calls, no wall clock. Same (state, events, modes) always returns the same Decision.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

RULE_ORDER: tuple[str, ...] = (
    "P11",
    "P2",
    "P14",
    "P4",
    "P3",
    "P5",
    "P6",
    "P1",
    "P13",
    "P15",
    "P7",
    "P8",
    "P9",
    "P10",
)

DEFAULT_MODES: dict[str, Any] = {
    "rules": {
        "P1": "enforce",
        "P2": "enforce",
        "P3": "enforce",
        "P4": "enforce",
        "P5": "enforce",
        "P6": "enforce",
        "P7": "enforce",
        "P8": "enforce",
        "P9": "advisory",
        "P10": "enforce",
        "P11": "enforce",
        "P12": "enforce",
        "P13": "enforce",
        "P14": "enforce",
        "P15": "enforce",
    },
    "judgeModes": {
        "feature": {"minimax": "advisory", "gemini": "advisory", "groq": "advisory"},
        "bugfix": {"minimax": "advisory", "gemini": "advisory", "groq": "advisory"},
        "refactor": {"minimax": "advisory", "gemini": "advisory", "groq": "advisory"},
    },
    "limits": {
        "maxCalls": 30,
        "maxRevisionRounds": 2,
        "maxReroutes": 1,
        "maxCostUsd": 0.60,
        "maxWallClockMinutes": 60,
        "maxConcurrency": 3,
    },
}


@dataclass(frozen=True)
class Decision:
    action: str  # accept | reject | revise | panel | escalate | reroute | defer | resample_router | resample_judge | allow
    rule: str
    reason: str
    mode: str = "enforce"
    inputs_used: dict[str, Any] = field(default_factory=dict)
    explanation: str = ""
    would_have: str | None = None
    feedback: list[dict[str, Any]] = field(default_factory=list)
    reroute_type: str | None = None


def _rule_mode(modes: dict[str, Any], rule: str) -> str:
    if rule == "P1":
        return "enforce"
    rules = modes.get("rules") if isinstance(modes, dict) else {}
    if not isinstance(rules, dict):
        return "enforce"
    mode = str(rules.get(rule, "enforce"))
    return mode if mode in ("enforce", "advisory", "log_only") else "enforce"


def _judge_p9_mode(modes: dict[str, Any], task_type: str, provider: str) -> str:
    jm = modes.get("judgeModes") if isinstance(modes, dict) else None
    if isinstance(jm, dict):
        per_type = jm.get(task_type)
        if isinstance(per_type, dict) and provider in per_type:
            m = str(per_type[provider])
            if m in ("enforce", "advisory", "log_only"):
                return m
    return _rule_mode(modes, "P9")


def _render_explanation(
    rule: str,
    action: str,
    reason: str,
    mode: str,
    inputs_used: dict[str, Any],
    reroute_type: str | None = None,
    would_have: str | None = None,
) -> str:
    """G8 template-only one-sentence decision explanation (never LLM-generated)."""
    templates = {
        "P1": f"Rejected under P1 (gate veto) because deterministic gate '{reason}' failed ({inputs_used}).",
        "P2": f"Action '{action}' triggered under P2 because Router output was invalid or targeted unknown modules ({inputs_used}).",
        "P3": f"Escalated to human review under P3 ({reason}) because Router confidence or margin was below threshold ({inputs_used}).",
        "P4": f"Action '{action}' triggered under P4 because Router classified the request as out_of_scope ({inputs_used}).",
        "P5": f"Escalated to human review under P5 because the specialist for '{inputs_used.get('taskType', 'unknown')}' is not yet active ({reason}).",
        "P6": (
            f"Rerouted to '{reroute_type}' under P6 because the misroute precondition probe failed ({inputs_used})."
            if action == "reroute"
            else f"Escalated under P6 after repeated misroute precondition probe failure ({inputs_used})."
        ),
        "P7": f"Accepted under P7 because all deterministic gates passed and Judge scored accept (min={inputs_used.get('minScore')}, mean={inputs_used.get('meanScore')}).",
        "P8": f"Sent back for revision under P8 (round {inputs_used.get('revisionRounds', 0) + 1}/{inputs_used.get('maxRevisionRounds', 2)}) with cited Judge feedback.",
        "P9": f"Rejected under P9 ({reason}) with mode='{mode}' and valid citations ({inputs_used}).",
        "P10": f"Action '{action}' triggered under P10 ({reason}) after Judge uncertainty or panel evaluation ({inputs_used}).",
        "P11": f"Deferred under P11 because limit '{reason}' would be exceeded ({inputs_used}).",
        "P12": f"Escalated under P12 (Judge P9 mode='{mode}', wouldHave='{would_have or 'reject'}') for human review of {reason}.",
        "P13": f"Escalated to Judge panel under P13 because round-2 feedback repeated a round-1 critique ({inputs_used}).",
        "P14": f"Action '{action}' triggered under P14 ({reason}) based on Router vs H4 retrieval scope check ({inputs_used}).",
        "P15": f"Action '{action}' triggered under P15 ({reason}) due to Judge score-verdict contradiction or grounding cap ({inputs_used}).",
    }
    return templates.get(rule, f"Decision '{action}' under {rule} ({reason}).")


def _apply_mode(
    *,
    action: str,
    rule: str,
    reason: str,
    inputs_used: dict[str, Any],
    modes: dict[str, Any],
    feedback: list[dict[str, Any]] | None = None,
    reroute_type: str | None = None,
    override_mode: str | None = None,
    would_have: str | None = None,
) -> Decision:
    eff_mode = override_mode or _rule_mode(modes, rule)
    eff_action = action
    eff_would = would_have
    if rule != "P1" and rule != "P12":
        if eff_mode == "advisory" and action in ("reject", "reroute"):
            eff_would = eff_would or action
            eff_action = "escalate"
        elif eff_mode == "log_only":
            eff_would = eff_would or action
            eff_action = "escalate" if action in ("reject", "reroute") else "allow"

    expl = _render_explanation(
        rule=rule,
        action=eff_action,
        reason=reason,
        mode=eff_mode,
        inputs_used=inputs_used,
        reroute_type=reroute_type,
        would_have=eff_would,
    )
    return Decision(
        action=eff_action,
        rule=rule,
        reason=reason,
        mode=eff_mode,
        inputs_used=inputs_used,
        explanation=expl,
        would_have=eff_would,
        feedback=list(feedback or []),
        reroute_type=reroute_type,
    )


def _extract_prior_feedback(state: dict[str, Any], events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    prior: list[dict[str, Any]] = []
    if isinstance(state.get("prior_feedback"), list):
        prior.extend(f for f in state["prior_feedback"] if isinstance(f, dict))
    # Exclude the latest judge event if it represents current round
    judge_events = [e for e in events if isinstance(e, dict) and e.get("agent") == "judge"]
    if len(judge_events) > 1:
        for je in judge_events[:-1]:
            parsed = je.get("parsedOutput") or {}
            if isinstance(parsed, dict):
                for fb in parsed.get("feedback") or []:
                    if isinstance(fb, dict):
                        prior.append(fb)
    return prior


def decide(
    state: dict[str, Any],
    events: list[dict[str, Any]],
    modes: dict[str, Any] | None = None,
) -> Decision:
    """Pure deterministic policy table evaluated strictly in RULE_ORDER."""
    cfg = modes or DEFAULT_MODES
    limits = cfg.get("limits") or DEFAULT_MODES["limits"]
    max_calls = int(limits.get("maxCalls", 30))
    max_rev = int(limits.get("maxRevisionRounds", 2))
    max_reroutes = int(limits.get("maxReroutes", 1))
    max_cost = float(limits.get("maxCostUsd", 0.60))
    max_wall_min = float(limits.get("maxWallClockMinutes", 60))

    # --- 1. P11: G5 limits and sub-cap ---
    calls_used = int(state.get("calls_used", 0))
    cost_usd = float(state.get("cost_usd", 0.0))
    wall_min = float(state.get("wall_clock_minutes", 0.0))
    next_cost = float(state.get("next_call_cost", 0.0))
    subcap_rem = state.get("subcap_remaining")
    exceeded_reason: str | None = None
    if state.get("next_call_would_exceed_cap"):
        exceeded_reason = "subcap_exceeded"
    elif subcap_rem is not None and next_cost > float(subcap_rem) + 1e-9:
        exceeded_reason = "subcap_exceeded"
    elif calls_used >= max_calls:
        exceeded_reason = "maxCalls"
    elif cost_usd >= max_cost - 1e-9:
        exceeded_reason = "maxCostUsd"
    elif wall_min >= max_wall_min:
        exceeded_reason = "maxWallClockMinutes"
    if exceeded_reason:
        return _apply_mode(
            action="defer",
            rule="P11",
            reason=exceeded_reason,
            inputs_used={
                "callsUsed": calls_used,
                "maxCalls": max_calls,
                "costUsd": round(cost_usd, 4),
                "maxCostUsd": max_cost,
                "wallClockMinutes": round(wall_min, 2),
                "subcapRemaining": subcap_rem,
            },
            modes=cfg,
        )

    # --- 2. P2: Router invalid ---
    router_ran = bool(state.get("router_ran", False))
    if router_ran:
        router_valid = bool(state.get("router_valid", True))
        invalid_mods = list(state.get("router_invalid_modules") or [])
        if not router_valid or invalid_mods:
            resamples = int(state.get("router_resamples", 0))
            action = "resample_router" if resamples < 1 else "escalate"
            return _apply_mode(
                action=action,
                rule="P2",
                reason="router_invalid",
                inputs_used={
                    "routerValid": router_valid,
                    "invalidModules": invalid_mods,
                    "routerResamples": resamples,
                },
                modes=cfg,
            )

    # --- 3. P14: Retrieval vs Router disagreement ---
    router_top = str(state.get("router_top_type") or "")
    retrieval_no_match = state.get("retrieval_no_match")
    if router_ran and retrieval_no_match is not None:
        if router_top == "out_of_scope" and retrieval_no_match is True:
            return _apply_mode(
                action="reject",
                rule="P14",
                reason="out_of_scope",
                inputs_used={"routerTopType": router_top, "retrievalNoMatch": True},
                modes=cfg,
            )
        if (router_top != "out_of_scope" and retrieval_no_match is True) or (
            router_top == "out_of_scope" and retrieval_no_match is False
        ):
            return _apply_mode(
                action="escalate",
                rule="P14",
                reason="retrieval_disagrees",
                inputs_used={"routerTopType": router_top, "retrievalNoMatch": bool(retrieval_no_match)},
                modes=cfg,
            )

    # --- 4. P4: Router out_of_scope ---
    router_conf = float(state.get("router_confidence", 1.0))
    if router_ran and router_top == "out_of_scope":
        act = "reject" if router_conf >= 0.8 else "escalate"
        return _apply_mode(
            action=act,
            rule="P4",
            reason="out_of_scope",
            inputs_used={"routerTopType": router_top, "routerConfidence": router_conf},
            modes=cfg,
        )

    # --- 5. P3: Router unclear / low confidence / narrow margin ---
    router_margin = float(state.get("router_margin", 1.0))
    if router_ran and (router_top == "unclear" or router_conf < 0.6 or router_margin < 0.2):
        questions = list(state.get("clarifying_questions") or [])
        fb = [{"clarifyingQuestions": questions}] if questions else []
        return _apply_mode(
            action="escalate",
            rule="P3",
            reason="needs_clarification",
            inputs_used={
                "routerTopType": router_top,
                "routerConfidence": router_conf,
                "routerMargin": router_margin,
            },
            modes=cfg,
            feedback=fb,
        )

    # --- 6. P5: Specialist unsupported ---
    spec_status = str(state.get("specialist_status") or "")
    if spec_status == "type_unsupported":
        return _apply_mode(
            action="escalate",
            rule="P5",
            reason="type_unsupported",
            inputs_used={"taskType": state.get("task_type", "unknown"), "specialistStatus": spec_status},
            modes=cfg,
        )

    # --- 7. P6: Misroute probe failed ---
    probe_passed = state.get("probe_passed")
    if probe_passed is False:
        reroutes_used = int(state.get("reroutes_used", 0))
        second_type = state.get("second_ranked_type")
        if reroutes_used < max_reroutes and second_type in ("feature", "bugfix", "refactor"):
            return _apply_mode(
                action="reroute",
                rule="P6",
                reason="misroute",
                inputs_used={
                    "probePassed": False,
                    "reroutesUsed": reroutes_used,
                    "secondRankedType": second_type,
                },
                modes=cfg,
                reroute_type=str(second_type),
            )
        return _apply_mode(
            action="escalate",
            rule="P6",
            reason="misroute",
            inputs_used={"probePassed": False, "reroutesUsed": reroutes_used},
            modes=cfg,
        )

    # --- 8. P1: Deterministic gate veto (ALWAYS enforce) ---
    gates_evaluated = bool(state.get("gates_evaluated", False))
    gates_passed = bool(state.get("gates_passed", False))
    human_decision = state.get("human_decision")
    if (gates_evaluated and not gates_passed) or (
        human_decision == "accept" and (not gates_evaluated or not gates_passed)
    ):
        failed_gate = (
            "gates_not_run"
            if not gates_evaluated
            else str(state.get("failed_gate") or "gate_failed")
        )
        return _apply_mode(
            action="reject",
            rule="P1",
            reason=failed_gate,
            inputs_used={
                "gatesEvaluated": gates_evaluated,
                "gatesPassed": gates_passed,
                "failedGate": failed_gate,
                "humanDecision": human_decision,
            },
            modes=cfg,
            override_mode="enforce",
        )

    # If Judge has not run yet (and specialist built + gates passed), allow pipeline to continue to Judge
    judge_ran = bool(state.get("judge_ran", False))
    if not judge_ran:
        return _apply_mode(
            action="allow",
            rule="P7",
            reason="awaiting_judge",
            inputs_used={"gatesPassed": gates_passed, "judgeRan": False},
            modes=cfg,
        )

    # Terminal escalation when a requested revision cannot run (e.g., procedural bugfix slots)
    if state.get("revise_unavailable"):
        esc_reason = str(state.get("revise_unavailable_reason") or "revise_unavailable")
        return _apply_mode(
            action="escalate",
            rule="P10",
            reason=esc_reason,
            inputs_used={
                "taskType": str(state.get("task_type") or "feature"),
                "revisionRounds": int(state.get("revision_rounds", 0)),
                "reason": esc_reason,
            },
            modes=cfg,
        )

    scores: dict[str, int] = {k: int(v) for k, v in (state.get("judge_scores") or {}).items()}
    verdict = str(state.get("judge_verdict") or "uncertain")
    citations_valid = bool(state.get("citations_valid", True))
    feedback = list(state.get("judge_feedback") or [])
    rev_rounds = int(state.get("revision_rounds", 0))
    task_type = str(state.get("task_type") or "feature")
    judge_provider = str(state.get("judge_provider") or "minimax")
    min_score = min(scores.values()) if scores else 0
    mean_score = round(sum(scores.values()) / len(scores), 2) if scores else 0.0

    # --- 9. P13: Revision loop detection ---
    if rev_rounds >= 1 and feedback and not state.get("panel_votes"):
        prior_fb = _extract_prior_feedback(state, events)
        prior_quotes = {
            (str(p.get("criterion", "")), str(p.get("quote", "")).strip())
            for p in prior_fb
            if str(p.get("quote", "")).strip()
        }
        prior_tests = {
            (str(p.get("criterion", "")), str(p.get("test", "")).strip())
            for p in prior_fb
            if str(p.get("test", "")).strip()
        }
        for fb in feedback:
            crit = str(fb.get("criterion", ""))
            q = str(fb.get("quote", "")).strip()
            t = str(fb.get("test", "")).strip()
            if (q and (crit, q) in prior_quotes) or (t and (crit, t) in prior_tests):
                return _apply_mode(
                    action="panel",
                    rule="P13",
                    reason="revision_loop",
                    inputs_used={"revisionRounds": rev_rounds, "repeatedCriterion": crit, "test": t, "quote": q[:60]},
                    modes=cfg,
                )

    # --- 10. P15: Score-verdict contradiction + grounding cap auto-revise ---
    any_le_2 = bool(scores) and any(s <= 2 for s in scores.values())
    all_ge_3 = bool(scores) and all(s >= 3 for s in scores.values())
    contradiction = (verdict == "accept" and any_le_2) or (verdict == "reject" and all_ge_3)
    grounding_capped = bool(state.get("grounding_capped", False))
    if contradiction and not state.get("panel_votes"):
        if grounding_capped and rev_rounds < max_rev:
            code_fb: list[dict[str, Any]] = []
            for tname in state.get("ungrounded_tests") or []:
                code_fb.append(
                    {
                        "target": "headB",
                        "criterion": "traceability",
                        "test": tname,
                        "issue": f"Test '{tname}' does not map to any stated requirement in grounding map.",
                    }
                )
            for req in state.get("untested_requirements") or []:
                code_fb.append(
                    {
                        "target": "headB",
                        "criterion": "traceability",
                        "quote": req,
                        "issue": f"Requirement '{req}' has no mapped test; add coverage or drop it in Head 0.",
                    }
                )
            return _apply_mode(
                action="revise",
                rule="P15",
                reason="grounding_cap_revise",
                inputs_used={
                    "verdict": verdict,
                    "minScore": min_score,
                    "groundingCapped": True,
                    "revisionRounds": rev_rounds,
                },
                modes=cfg,
                feedback=code_fb,
            )
        judge_resamples = int(state.get("judge_resamples", 0))
        act = "resample_judge" if judge_resamples < 1 else "panel"
        return _apply_mode(
            action=act,
            rule="P15",
            reason="score_verdict_contradiction",
            inputs_used={
                "verdict": verdict,
                "minScore": min_score,
                "allGe3": all_ge_3,
                "judgeResamples": judge_resamples,
            },
            modes=cfg,
        )

    # --- 11. P7: Accept ---
    if gates_evaluated and gates_passed and verdict == "accept" and all_ge_3 and mean_score >= 3.5:
        return _apply_mode(
            action="accept",
            rule="P7",
            reason="judge_accept",
            inputs_used={
                "gates": "all_pass",
                "verdict": verdict,
                "minScore": min_score,
                "meanScore": mean_score,
            },
            modes=cfg,
        )

    # --- 12. P8: Revise ---
    if verdict == "revise" and rev_rounds < max_rev and not state.get("panel_votes"):
        return _apply_mode(
            action="revise",
            rule="P8",
            reason="judge_revise",
            inputs_used={
                "verdict": verdict,
                "revisionRounds": rev_rounds,
                "maxRevisionRounds": max_rev,
                "feedbackCount": len(feedback),
            },
            modes=cfg,
            feedback=feedback,
        )

    # --- 13. P9 (modified by P12): Reject ---
    if verdict == "reject" and citations_valid and any_le_2 and not state.get("panel_votes"):
        lowest_crit = min(scores, key=lambda k: scores[k]) if scores else "quality"
        p9_mode = _judge_p9_mode(cfg, task_type, judge_provider)
        reason = f"judge_{lowest_crit}"
        inputs = {
            "verdict": verdict,
            "lowestCriterion": lowest_crit,
            "lowestScore": scores.get(lowest_crit),
            "taskType": task_type,
            "judgeProvider": judge_provider,
            "p9Mode": p9_mode,
        }
        if p9_mode == "advisory":
            return _apply_mode(
                action="escalate",
                rule="P12",
                reason=reason,
                inputs_used=inputs,
                modes=cfg,
                override_mode="advisory",
                would_have="reject",
            )
        if p9_mode == "log_only":
            return _apply_mode(
                action="escalate",
                rule="P12",
                reason=reason,
                inputs_used=inputs,
                modes=cfg,
                override_mode="log_only",
                would_have="reject",
            )
        return _apply_mode(
            action="reject",
            rule="P9",
            reason=reason,
            inputs_used=inputs,
            modes=cfg,
            override_mode="enforce",
        )

    # --- 14. P10: Panel ---
    panel_votes = state.get("panel_votes")
    if isinstance(panel_votes, list) and panel_votes:
        accepts = sum(1 for v in panel_votes if v == "accept")
        rejects = sum(1 for v in panel_votes if v == "reject")
        inputs = {"panel": panel_votes, "acceptVotes": accepts, "rejectVotes": rejects, "meanScore": mean_score}
        if accepts >= 2 and gates_evaluated and gates_passed:
            return _apply_mode(
                action="accept",
                rule="P10",
                reason="panel",
                inputs_used=inputs,
                modes=cfg,
            )
        if rejects >= 2:
            p9_mode = _judge_p9_mode(cfg, task_type, judge_provider)
            if p9_mode != "enforce":
                return _apply_mode(
                    action="escalate",
                    rule="P12",
                    reason="panel_reject",
                    inputs_used=inputs,
                    modes=cfg,
                    override_mode=p9_mode,
                    would_have="reject",
                )
            return _apply_mode(
                action="reject",
                rule="P10",
                reason="panel",
                inputs_used=inputs,
                modes=cfg,
            )
        return _apply_mode(
            action="escalate",
            rule="P10",
            reason="judge_split",
            inputs_used=inputs,
            modes=cfg,
        )

    return _apply_mode(
        action="panel",
        rule="P10",
        reason="judge_panel",
        inputs_used={
            "verdict": verdict,
            "citationsValid": citations_valid,
            "revisionRounds": rev_rounds,
            "meanScore": mean_score,
        },
        modes=cfg,
    )
