"""8.10 / G8 / H6 / P1-P15 policy table, adjacent precedence pairs, Orchestrator, and replay tests."""

from __future__ import annotations

import copy
import json
import pathlib
import random
import time

import pytest

from backend.factory.agents import Candidate
from backend.factory.agents.schemas import (
    JudgeFeedbackItem,
    JudgeOutput,
    JudgeScores,
    RouterOutput,
    RouterRankedType,
)
from backend.factory.agents.specialists import ProbeResult, Specialist
from backend.factory.blueprints import FeatureContract
from backend.factory.governance.ledger import append_event, create_ledger_header, verify_ledger
from backend.factory.governance.modes import load_modes
from backend.factory.orchestrator import (
    Orchestrator,
    format_journey_line,
    resume_from_review,
    run_parallel_slots,
    simulate_ledger,
)
from backend.factory.policy import DEFAULT_MODES, RULE_ORDER, decide


def _enforce_modes() -> dict:
    m = copy.deepcopy(DEFAULT_MODES)
    m["rules"]["P9"] = "enforce"
    for tt in m["judgeModes"]:
        for prov in m["judgeModes"][tt]:
            m["judgeModes"][tt][prov] = "enforce"
    return m


def _base_state(**overrides) -> dict:
    s = {
        "task_type": "feature",
        "calls_used": 1,
        "cost_usd": 0.05,
        "wall_clock_minutes": 1.0,
        "router_ran": True,
        "router_valid": True,
        "router_invalid_modules": [],
        "router_top_type": "feature",
        "router_confidence": 0.9,
        "router_margin": 0.7,
        "second_ranked_type": "refactor",
        "retrieval_no_match": False,
        "specialist_status": "built",
        "probe_passed": True,
        "gates_evaluated": True,
        "gates_passed": True,
        "judge_ran": True,
        "judge_verdict": "accept",
        "judge_scores": {
            "realism": 4,
            "clarity": 4,
            "traceability": 4,
            "scope": 4,
            "type_fit": 5,
            "leakage": 5,
        },
        "judge_feedback": [],
        "citations_valid": True,
        "revision_rounds": 0,
        "reroutes_used": 0,
        "router_resamples": 0,
        "judge_resamples": 0,
        "judge_provider": "gemini",
    }
    s.update(overrides)
    return s


def test_p1_to_p15_individual_rules_and_g8_explanations() -> None:
    modes = _enforce_modes()

    # P11 boundary
    d11 = decide(_base_state(calls_used=30), [], modes=modes)
    assert d11.rule == "P11" and d11.action == "defer" and d11.explanation

    # P2 router invalid -> resample then escalate
    d2a = decide(_base_state(router_valid=False, router_resamples=0), [], modes=modes)
    assert d2a.rule == "P2" and d2a.action == "resample_router"
    d2b = decide(_base_state(router_valid=False, router_resamples=1), [], modes=modes)
    assert d2b.rule == "P2" and d2b.action == "escalate"

    # P14 retrieval disagreement & agreement
    d14_dis = decide(_base_state(router_top_type="feature", retrieval_no_match=True), [], modes=modes)
    assert d14_dis.rule == "P14" and d14_dis.action == "escalate" and d14_dis.reason == "retrieval_disagrees"
    d14_oos = decide(_base_state(router_top_type="out_of_scope", retrieval_no_match=True), [], modes=modes)
    assert d14_oos.rule == "P14" and d14_oos.action == "reject"

    # P4 out_of_scope
    d4_hi = decide(_base_state(router_top_type="out_of_scope", router_confidence=0.85, retrieval_no_match=None), [], modes=modes)
    assert d4_hi.rule == "P4" and d4_hi.action == "reject"
    d4_lo = decide(_base_state(router_top_type="out_of_scope", router_confidence=0.65, retrieval_no_match=None), [], modes=modes)
    assert d4_lo.rule == "P4" and d4_lo.action == "escalate"

    # P3 unclear / low confidence / narrow margin
    d3 = decide(_base_state(router_top_type="unclear", clarifying_questions=["Which flag?"]), [], modes=modes)
    assert d3.rule == "P3" and d3.action == "escalate" and d3.reason == "needs_clarification"

    # P5 unsupported specialist
    d5 = decide(_base_state(specialist_status="type_unsupported"), [], modes=modes)
    assert d5.rule == "P5" and d5.action == "escalate" and d5.reason == "type_unsupported"

    # P6 probe fail -> reroute then escalate
    d6a = decide(_base_state(probe_passed=False, reroutes_used=0, second_ranked_type="bugfix"), [], modes=modes)
    assert d6a.rule == "P6" and d6a.action == "reroute" and d6a.reroute_type == "bugfix"
    d6b = decide(_base_state(probe_passed=False, reroutes_used=1), [], modes=modes)
    assert d6b.rule == "P6" and d6b.action == "escalate"

    # P1 gate veto (always enforce even if modes tries to weaken it)
    bad_modes = copy.deepcopy(modes)
    bad_modes["rules"]["P1"] = "advisory"
    d1 = decide(_base_state(gates_passed=False, failed_gate="mutants", human_decision="accept"), [], modes=bad_modes)
    assert d1.rule == "P1" and d1.action == "reject" and d1.mode == "enforce" and d1.reason == "mutants"

    # P13 revision loop
    fb_item = {"target": "headA", "criterion": "clarity", "quote": "empty prefix", "test": "test_empty"}
    d13 = decide(_base_state(revision_rounds=1, judge_verdict="revise", judge_feedback=[fb_item], prior_feedback=[fb_item]), [], modes=modes)
    assert d13.rule == "P13" and d13.action == "panel"

    # P15 contradiction + grounding cap auto-revise
    scores_low = {"realism": 4, "clarity": 4, "traceability": 2, "scope": 4, "type_fit": 4, "leakage": 4}
    d15_cap = decide(_base_state(judge_verdict="accept", judge_scores=scores_low, grounding_capped=True, ungrounded_tests=["test_extra"]), [], modes=modes)
    assert d15_cap.rule == "P15" and d15_cap.action == "revise" and d15_cap.feedback[0]["target"] == "headB"
    d15_res = decide(_base_state(judge_verdict="accept", judge_scores=scores_low, grounding_capped=False, judge_resamples=0), [], modes=modes)
    assert d15_res.rule == "P15" and d15_res.action == "resample_judge"

    # P7 accept
    d7 = decide(_base_state(), [], modes=modes)
    assert d7.rule == "P7" and d7.action == "accept"

    # P8 revise
    d8 = decide(_base_state(judge_verdict="revise", judge_feedback=[fb_item]), [], modes=modes)
    assert d8.rule == "P8" and d8.action == "revise"

    # P9 reject (enforce) vs P12 advisory
    d9 = decide(_base_state(judge_verdict="reject", judge_scores=scores_low), [], modes=modes)
    assert d9.rule == "P9" and d9.action == "reject" and d9.reason == "judge_traceability"
    d12 = decide(_base_state(judge_verdict="reject", judge_scores=scores_low), [], modes=DEFAULT_MODES)
    assert d12.rule == "P12" and d12.action == "escalate" and d12.would_have == "reject"

    # P10 panel & split
    d10_panel = decide(_base_state(judge_verdict="uncertain"), [], modes=modes)
    assert d10_panel.rule == "P10" and d10_panel.action == "panel"
    d10_split = decide(_base_state(judge_verdict="uncertain", panel_votes=["accept", "reject", "uncertain"]), [], modes=modes)
    assert d10_split.rule == "P10" and d10_split.action == "escalate" and d10_split.reason == "judge_split"


def test_every_adjacent_pair_in_rule_order() -> None:
    """Test every adjacent pair (A, B) in RULE_ORDER: when both match, A wins over B."""
    assert RULE_ORDER == ("P11", "P2", "P14", "P4", "P3", "P5", "P6", "P1", "P13", "P15", "P7", "P8", "P9", "P10")
    modes = _enforce_modes()
    fb = {"target": "headA", "criterion": "clarity", "quote": "exact quote", "test": "test_q"}
    low_scores = {"realism": 4, "clarity": 2, "traceability": 4, "scope": 4, "type_fit": 4, "leakage": 4}

    pair_states = [
        ("P11", "P2", _base_state(calls_used=30, router_valid=False)),
        ("P2", "P14", _base_state(router_valid=False, retrieval_no_match=True)),
        ("P14", "P4", _base_state(router_top_type="out_of_scope", router_confidence=0.9, retrieval_no_match=False)),
        ("P4", "P3", _base_state(router_top_type="out_of_scope", router_confidence=0.5, router_margin=0.1, retrieval_no_match=None)),
        ("P3", "P5", _base_state(router_top_type="unclear", specialist_status="type_unsupported")),
        ("P5", "P6", _base_state(specialist_status="type_unsupported", probe_passed=False)),
        ("P6", "P1", _base_state(probe_passed=False, gates_passed=False)),
        ("P1", "P13", _base_state(gates_passed=False, revision_rounds=1, judge_feedback=[fb], prior_feedback=[fb])),
        ("P13", "P15", _base_state(revision_rounds=1, judge_verdict="accept", judge_scores=low_scores, judge_feedback=[fb], prior_feedback=[fb])),
        ("P15", "P7", _base_state(judge_verdict="accept", judge_scores=low_scores)),
        # P7 vs P8: accept condition vs revise condition are mutually exclusive on verdict, verify P7 wins on accept
        ("P7", "P8", _base_state(judge_verdict="accept", revision_rounds=0)),
        ("P8", "P9", _base_state(judge_verdict="revise", revision_rounds=0, judge_scores=low_scores)),
        ("P9", "P10", _base_state(judge_verdict="reject", citations_valid=True, judge_scores=low_scores, revision_rounds=2)),
    ]
    for idx, (winner, loser, st) in enumerate(pair_states):
        assert (winner, loser) == (RULE_ORDER[idx], RULE_ORDER[idx + 1])
        dec = decide(st, [], modes=modes)
        assert dec.rule == winner, f"Expected {winner} over {loser}, got {dec.rule}"


def test_h6_slot_ordered_parallelism_deterministic_across_5_runs() -> None:
    """H6: 5 runs with random sleep delays must produce byte-identical ledgers & headHash."""
    modes = load_modes()
    ledger_hashes: list[str] = []
    ledger_dumps: list[str] = []

    for run_idx in range(5):
        rng = random.Random(run_idx + 100)

        def _stub_worker(slot_idx: int, item: str) -> dict:
            time.sleep(rng.uniform(0.001, 0.015))
            return {"slot": slot_idx, "item": item, "ok": True}

        slots = run_parallel_slots(
            ["temp-0.2", "temp-0.5", "temp-0.8"],
            _stub_worker,
            max_concurrency=3,
            seq_start=1,
            trace_id="trace-h6-fixed",
        )
        ledger = create_ledger_header(
            run_id="run-h6-fixed",
            trace_id="trace-h6-fixed",
            modes=modes,
        )
        # Pin recordedAt and timestamps so hash comparison checks ordering determinism
        ledger["recordedAt"] = "2026-12-04T00:00:00+00:00"
        for s in slots:
            append_event(
                ledger,
                {
                    "seq": s["seq"],
                    "spanId": s["spanId"],
                    "traceId": s["traceId"],
                    "startTime": "2026-12-04T00:00:00+00:00",
                    "endTime": "2026-12-04T00:00:01+00:00",
                    "itemId": "req-h6",
                    "agent": "headA",
                    "parsedOutput": s["result"],
                },
            )
        ok, errs = verify_ledger(ledger)
        assert ok and not errs
        ledger_hashes.append(ledger["headHash"])
        ledger_dumps.append(json.dumps(ledger, sort_keys=True))

    assert len(set(ledger_hashes)) == 1
    assert len(set(ledger_dumps)) == 1


class _StubSpecialist(Specialist):
    task_type = "feature"

    def build(self, brief, feedback=None):
        contract = FeatureContract(
            task_id="click-demo-req",
            slug="click-demo-req",
            title="Demo Feature",
            dimension="constraints",
            target_modules=["src/click/core.py"],
            proposed_symbols=["demo_option"],
            public_api_contract=["demo_option()"],
            error_contracts=["UsageError"],
            instruction_md="## Acceptance criteria\n1. Support demo_option.\n",
        )
        return Candidate(
            task_type="feature",
            status="built",
            contract=contract,
            feature_patch="diff --git a/src/click/core.py b/src/click/core.py\n+def demo_option(): pass\n",
            test_feature_py="def test_demo_option():\n    assert True\n",
            fail_to_pass=["tests/test_feature.py::test_demo_option"],
        )

    def revise(self, candidate, feedback_items):
        return candidate

    def precondition(self, candidate):
        return ProbeResult(passed=True, reason="symbols_absent")


class _StubRouter:
    def route(self, request_text, **kwargs):
        from backend.factory.agents.router import RouterResult

        return RouterResult(
            ok=True,
            output=RouterOutput(
                ranked=[RouterRankedType(type="feature", confidence=0.90), RouterRankedType(type="bugfix", confidence=0.10)],
                restatedRequirement="Add demo_option to click.",
                targetModules=["src/click/core.py"],
                rationale="Matches core command options.",
            ),
            valid=True,
            provider="gemini",
            model="gemini-3.8-flash",
            cost_usd=0.01,
        )


class _StubJudge:
    def evaluate(self, **kwargs):
        from backend.factory.agents.judge import JudgeEvalResult, verify_grounding_map
        from backend.factory.agents.schemas import JudgeGroundingItem

        out = JudgeOutput(
            verdict="accept",
            scores=JudgeScores(realism=5, clarity=4, traceability=5, scope=4, type_fit=5, leakage=5),
            feedback=[],
            grounding=[JudgeGroundingItem(requirement="AC1", quote="1. Support demo_option.", tests=["test_demo_option"])],
        )
        return JudgeEvalResult(
            ok=True,
            output=out,
            citations_valid=True,
            grounding_check=verify_grounding_map(out.grounding, kwargs["instruction"], kwargs["tests"]),
            provider="gemini",
            model="gemini-3.8-flash",
            calibrated=True,
            cost_usd=0.02,
        )


def test_orchestrator_end_to_end_replay_resume_and_quarantine(tmp_path: pathlib.Path) -> None:
    modes = load_modes()
    orch = Orchestrator(
        modes=modes,
        router=_StubRouter(),  # type: ignore[arg-type]
        judge=_StubJudge(),  # type: ignore[arg-type]
        specialists={"feature": _StubSpecialist()},
    )
    ledger = orch.create_ledger(run_id="run-e2e-1")
    res = orch.run_item(
        {"itemId": "req-01", "text": "Please add demo_option to Click commands."},
        ledger=ledger,
        symbol_summary="src/click/core.py: Command",
        gate_runner=lambda c: {"passed": True, "nopReward": 0.0, "oracleReward": 1.0, "p2pPassed": 10, "p2pTotal": 10, "mutantsKilled": 3},
    )
    assert res.status == "accepted"
    assert res.decision.rule == "P7"
    assert "rule=P7" in res.journey_line

    # Verify G11 hash chain and offline simulate_ledger exact replay
    ok_chain, errs = verify_ledger(ledger)
    assert ok_chain and not errs
    replayed = simulate_ledger(ledger, modes=modes)
    assert len(replayed) == 1
    assert replayed[0]["allMatched"] is True
    assert replayed[0]["policyRule"] == "P7"

    # Resume P1 gate veto: if a gate failed, human accept MUST be refused
    failed_ledger = create_ledger_header(run_id="run-fail-gate", modes=modes)
    append_event(failed_ledger, {"itemId": "req-bad", "agent": "gates", "verdict": "fail", "parsedOutput": {"passed": False, "failedGate": "mutants"}})
    rev_path = tmp_path / "review.json"
    rev_path.write_text(
        json.dumps(
            {
                "schema": "forgebench.review/v1",
                "decisions": [],
                "escalations": [
                    {
                        "escalationId": "esc-1",
                        "itemId": "req-bad",
                        "reason": "judge_split",
                        "decision": "accept",
                        "note": "trying to accept failed gate",
                        "decidedAt": "2026-12-04T00:00:00Z",
                    },
                    {
                        "escalationId": "esc-2",
                        "itemId": "req-clar",
                        "reason": "needs_clarification",
                        "decision": "clarify",
                        "clarification": "Use --demo flag on click.Command.",
                        "note": "clarified",
                        "decidedAt": "2026-12-04T00:00:00Z",
                    },
                    {
                        "escalationId": "esc-3",
                        "itemId": "req-rer",
                        "reason": "misroute",
                        "decision": "reroute",
                        "rerouteType": "bugfix",
                        "note": "it is a bugfix",
                        "decidedAt": "2026-12-04T00:00:00Z",
                    },
                    {
                        "escalationId": "esc-4",
                        "itemId": "req-rej",
                        "reason": "judge_clarity",
                        "decision": "reject",
                        "note": "too ambiguous",
                        "decidedAt": "2026-12-04T00:00:00Z",
                    },
                ],
            }
        ),
        encoding="utf-8",
    )
    resumed = resume_from_review(failed_ledger, rev_path, reviewer="Test Reviewer", modes=modes)
    assert resumed[0]["finalAction"] == "reject" and resumed[0]["policyRule"] == "P1" and not resumed[0]["accepted"]
    assert resumed[1]["finalAction"] == "clarify"
    assert resumed[2]["finalAction"] == "reroute"
    assert resumed[3]["finalAction"] == "reject"
    ok_after_resume, _ = verify_ledger(failed_ledger)
    assert ok_after_resume

    # Quarantine CLI round trip on temp seed + temp ledger
    from backend.cli import main as cli_main

    seed_tmp = tmp_path / "seed.json"
    seed_tmp.write_text(json.dumps({"tasks": [{"slug": "click-demo-req", "taskId": "click-demo-req", "status": "published"}]}), encoding="utf-8")
    ledger_tmp = tmp_path / "ledger.json"
    ledger_tmp.write_text(json.dumps(ledger), encoding="utf-8")
    rc = cli_main(["quarantine", "click-demo-req", "--reason", "test leak", "--seed", str(seed_tmp), "--ledger", str(ledger_tmp)])
    assert rc == 0
    updated_seed = json.loads(seed_tmp.read_text(encoding="utf-8"))
    assert updated_seed["tasks"][0]["status"] == "quarantined"
    ok_q, _ = verify_ledger(json.loads(ledger_tmp.read_text(encoding="utf-8")))
    assert ok_q

    jline = format_journey_line({"itemId": "req-04", "route": "bugfix", "routeConfidence": 0.82, "probe": "pass", "gates": "pass", "judgeVerdict": "accept", "judgeMean": 4.2, "policyRule": "P7", "rounds": 0, "costUsd": 0.21, "elapsedSec": 94})
    assert jline == "item=req-04 route=bugfix(0.82) probe=pass gates=pass judge=accept(4.2) rule=P7 rounds=0 cost=$0.21 time=94s"


def test_p13_and_p15_yield_to_p10_once_panel_votes_recorded() -> None:
    from backend.factory.policy import decide

    fb = [{"criterion": "leakage", "quote": "Both subclass marshmallow.validate.Validator"}]
    events = [
        {
            "agent": "judge",
            "parsedOutput": {"verdict": "revise", "feedback": fb},
        },
        {
            "agent": "judge",
            "parsedOutput": {"verdict": "revise", "feedback": fb},
        },
    ]
    base_state = {
        "gates_evaluated": True,
        "gates_passed": True,
        "judge_ran": True,
        "judge_verdict": "revise",
        "judge_scores": {"realism": 5, "clarity": 5, "traceability": 5, "scope": 5, "type_fit": 5, "leakage": 1},
        "judge_feedback": fb,
        "revision_rounds": 1,
    }
    dec1 = decide(base_state, events)
    assert dec1.rule == "P13" and dec1.action == "panel"

    after_panel = {**base_state, "panel_votes": ["revise", "accept", "accept"]}
    dec2 = decide(after_panel, events)
    assert dec2.rule == "P10" and dec2.action == "accept"


def test_human_accept_fails_closed_when_gates_not_run(tmp_path: pathlib.Path) -> None:
    """R3: human accept and P7/P10 accept must fail closed when gates were never evaluated."""
    modes = load_modes()

    # Pure policy checks with gates_evaluated=False
    d_human = decide(_base_state(gates_evaluated=False, gates_passed=False, human_decision="accept"), [], modes=modes)
    assert d_human.rule == "P1" and d_human.action == "reject" and d_human.reason == "gates_not_run"

    d_p7 = decide(_base_state(gates_evaluated=False, gates_passed=True), [], modes=modes)
    assert not (d_p7.rule == "P7" and d_p7.action == "accept")

    d_p10 = decide(
        _base_state(gates_evaluated=False, gates_passed=True, judge_verdict="uncertain", panel_votes=["accept", "accept", "reject"]),
        [],
        modes=modes,
    )
    assert not (d_p10.rule == "P10" and d_p10.action == "accept")

    # Resume probe against a copy of seed/evidence/factory-run-request-feature-2.json (req-cli-1 escalated at P5)
    root = pathlib.Path(__file__).resolve().parents[2]
    src_ledger = root / "seed" / "evidence" / "factory-run-request-feature-2.json"
    ledger_copy = json.loads(src_ledger.read_text(encoding="utf-8"))
    rev_path = tmp_path / "review.json"
    rev_path.write_text(
        json.dumps(
            {
                "schema": "forgebench.review/v1",
                "decisions": [],
                "escalations": [
                    {
                        "escalationId": "esc-req-cli-1",
                        "itemId": "req-cli-1",
                        "reason": "type_unsupported",
                        "decision": "accept",
                        "note": "override attempt without candidate or gates",
                        "decidedAt": "2026-12-04T12:00:00Z",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    resumed = resume_from_review(ledger_copy, rev_path, reviewer="Test Reviewer", modes=modes)
    assert len(resumed) == 1
    assert resumed[0]["itemId"] == "req-cli-1"
    assert resumed[0]["finalAction"] == "reject"
    assert resumed[0]["policyRule"] == "P1"
    assert resumed[0]["reason"] == "gates_not_run"
    assert resumed[0]["accepted"] is False
    ok_chain, errs = verify_ledger(ledger_copy)
    assert ok_chain and not errs


def test_orchestrated_runs_end_with_terminal_decision_including_bugfix_revise(
    monkeypatch, tmp_path: pathlib.Path
) -> None:
    """R4: every item in Orchestrator and cli._cmd_generate_propose ends with accept|reject|escalate|defer."""
    from types import SimpleNamespace
    import backend.cli as cli_mod
    from backend.app.schemas import ValidationEvidence
    from backend.factory.agents.judge import JudgeEvalResult, verify_grounding_map
    from backend.factory.agents.schemas import JudgeGroundingItem
    from backend.factory.blueprints import TaskBlueprint
    from backend.factory.profile import load_profile

    modes = load_modes()
    terminal_actions = {"accept", "reject", "escalate", "defer"}

    # 1. Orchestrator.run_item paths: accept, gate reject, and budget defer
    orch = Orchestrator(
        modes=modes,
        router=_StubRouter(),  # type: ignore[arg-type]
        judge=_StubJudge(),  # type: ignore[arg-type]
        specialists={"feature": _StubSpecialist()},
    )
    l_acc = orch.create_ledger(run_id="run-term-acc")
    r_acc = orch.run_item(
        {"itemId": "req-acc", "text": "Add demo option"},
        ledger=l_acc,
        gate_runner=lambda c: {"passed": True, "nopReward": 0.0, "oracleReward": 1.0},
    )
    assert r_acc.decision.action in terminal_actions

    l_rej = orch.create_ledger(run_id="run-term-rej")
    r_rej = orch.run_item(
        {"itemId": "req-rej", "text": "Add demo option"},
        ledger=l_rej,
        gate_runner=lambda c: {"passed": False, "failedGate": "mutants"},
    )
    assert r_rej.decision.action in terminal_actions

    tight_modes = copy.deepcopy(modes)
    tight_modes["limits"]["maxCalls"] = 1
    orch_def = Orchestrator(
        modes=tight_modes,
        router=_StubRouter(),  # type: ignore[arg-type]
        judge=_StubJudge(),  # type: ignore[arg-type]
        specialists={"feature": _StubSpecialist()},
    )
    l_def = orch_def.create_ledger(run_id="run-term-def")
    r_def = orch_def.run_item({"itemId": "req-def", "text": "Add demo option"}, ledger=l_def)
    assert r_def.decision.action == "defer"

    # 2. cli._cmd_generate_propose bugfix slot hitting P15 revise must escalate cleanly (never drop)
    monkeypatch.setenv("MINIMAX_API_KEY", "dummy-key-for-unit-test")
    prof = load_profile("click")
    contract = FeatureContract(
        task_id="click-bugfix-revise-probe",
        slug="click-bugfix-revise-probe",
        title="Bugfix Revise Escalation Probe",
        dimension="constraints",
        task_type="bugfix",
        instruction_style="business",
        target_modules=["src/click/core.py"],
        proposed_symbols=[],
        public_api_contract=["Command.make_context"],
        error_contracts=["UsageError"],
        instruction_md="## Summary\nCommand misses flag check.\n\n## Acceptance criteria\n1. Preserve parent flag.\n",
    )
    bp = TaskBlueprint(
        contract=contract,
        difficulty="hard",
        tags=["python", "click", "generated", "bugfix"],
        feature_patch="diff --git a/src/click/core.py b/src/click/core.py\n+    pass\n",
        test_feature_py="def test_parent_flag():\n    assert True\n",
        fail_to_pass=["tests/test_feature.py::test_parent_flag"],
    )
    fake_synth = SimpleNamespace(
        model_used="MiniMax-M3",
        feature_patch=bp.feature_patch,
        test_feature_py=bp.test_feature_py,
        fail_to_pass=bp.fail_to_pass,
        novelty_score=1.0,
        head_a_applied=True,
        head_b_valid=True,
        live_rounds=[],
        blueprint=bp,
    )

    monkeypatch.setattr(
        cli_mod,
        "_run_bugfix_proposal_slot",
        lambda **kw: (
            {
                "contract": contract,
                "synth": fake_synth,
                "prop_attempts": 1,
                "base_patch": "diff --git a/src/click/core.py b/src/click/core.py\n",
                "extra_tags": ["generated", "bugfix", "escaped"],
                "extra_metadata": {"task_type": "bugfix"},
                "bug_source": "procedural",
                "bug_class": "escaped",
                "tot_in": 100,
                "tot_out": 50,
                "tot_reason": 0,
                "synth_cost": 0.01,
                "tot_cost": 0.01,
                "tot_lat": 1000,
                "ambiguity_summary": {"k": 2, "valid": 2, "passed": 2, "passedGate": True},
                "amb_solver_cost": 0.0,
                "amb_solver_provider": "gemini",
            },
            None,
        ),
    )
    stage_dir = tmp_path / "stage_pkg"
    stage_dir.mkdir()
    monkeypatch.setattr(
        cli_mod,
        "_package_and_verify_gates",
        lambda *a, **kw: (
            stage_dir,
            ValidationEvidence(
                harborLintPassed=True,
                nopReward=0.0,
                oracleReward=1.0,
                f2pPassed=1,
                f2pTotal=1,
                p2pPassed=10,
                p2pTotal=10,
                p2pSha256Verified=True,
                mutantsKilled=0,
                mutantsTotal=0,
                noveltyScore=1.0,
            ),
            [],
            {"nopReward": 0.0, "oracleReward": 1.0},
        ),
    )

    def _fake_judge_eval(self, **kwargs):
        out = JudgeOutput(
            verdict="accept",
            scores=JudgeScores(realism=5, clarity=5, traceability=2, scope=4, type_fit=5, leakage=5),
            feedback=[],
            grounding=[JudgeGroundingItem(requirement="AC1", quote="1. Preserve parent flag.", tests=["test_parent_flag"])],
        )
        gc = verify_grounding_map(out.grounding, kwargs["instruction"], kwargs["tests"])
        gc.traceability_capped = True
        gc.untested_requirements = ["AC1"]
        return JudgeEvalResult(
            ok=True,
            output=out,
            citations_valid=True,
            grounding_check=gc,
            provider="gemini",
            model="gemini-3.8-flash",
            calibrated=True,
            cost_usd=0.002,
        )

    monkeypatch.setattr(cli_mod.JudgeAgent, "evaluate", _fake_judge_eval)

    ledger_out = tmp_path / "ledger.json"
    parser = cli_mod.build_parser()
    args = parser.parse_args(
        [
            "generate",
            "--profile",
            "click",
            "--propose",
            "1",
            "--task-types",
            "bugfix",
            "--styles",
            "business",
            "--dimensions",
            "constraints",
            "--live",
            "--ledger-out",
            str(ledger_out),
        ]
    )
    rc = cli_mod._cmd_generate_propose(
        args,
        output_dir=tmp_path / "out",
        cartographer=SimpleNamespace(profile=prof),
        verifier=SimpleNamespace(),
        synthesizer=SimpleNamespace(),
        packager=SimpleNamespace(),
        p2p_files=["tests/test_basic.py"],
        p2p_checksums={"tests/test_basic.py": "abc"},
        integrity={"p2p_expected_passed": 1},
    )
    assert rc == 1
    written = json.loads(ledger_out.read_text(encoding="utf-8"))
    ok_chain, errs = verify_ledger(written)
    assert ok_chain and not errs
    orch_events = [ev for ev in written["events"] if ev.get("agent") == "orchestrator"]
    assert orch_events[-1]["decision"] == "escalate"
    assert orch_events[-1]["policyRule"] == "P10"
    assert orch_events[-1]["reason"] == "bugfix_revise_unsupported"
    assert written["entries"][0]["status"] == "escalated"

    replayed = simulate_ledger(written)
    assert len(replayed) == 1
    assert replayed[0]["allMatched"] is True
    assert replayed[0]["finalAction"] in terminal_actions
    assert replayed[0]["finalAction"] == "escalate"

    review_path = tmp_path / "review.json"
    assert review_path.is_file()
    review_data = json.loads(review_path.read_text(encoding="utf-8"))
    assert review_data["schema"] == "forgebench.review/v1"
    assert len(review_data["escalations"]) == 1
    assert review_data["escalations"][0]["slug"] == "click-bugfix-revise-probe"
    assert review_data["escalations"][0]["reason"] == "bugfix_revise_unsupported"
