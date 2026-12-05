"""S11.8 mock-only unit tests for advisory Gemini Decision 1 grounding pre-check."""

from __future__ import annotations

import importlib.util
import pathlib
from types import SimpleNamespace

import pytest

from backend.factory.agents.grounding_check import (
    GEMINI_DECISION_PRICE_INPUT_PER_MTOK,
    SAFETY_BLOCK_CODES,
    estimate_decision_cost_usd,
    merge_ungrounded_tests,
    run_grounding_precheck,
    sanitize_question_key,
)
from backend.factory.agents.judge import JudgeEvalResult, verify_grounding_map
from backend.factory.agents.schemas import (
    JudgeGroundingItem,
    JudgeOutput,
    JudgeScores,
    RouterOutput,
    RouterRankedType,
)
from backend.factory.agents.specialists import FeatureSpecialist
from backend.factory.blueprints import FeatureContract
from backend.factory.governance.ledger import verify_ledger
from backend.factory.governance.modes import load_modes
from backend.factory.orchestrator import Orchestrator, simulate_ledger
from backend.factory.providers import ProviderRegistry


def test_decision1_request_shape_and_sanitized_keys() -> None:
    seen_calls: list[dict] = []

    class _FakeDecisions:
        def create(self, **kwargs):
            seen_calls.append(kwargs)
            keys = list(kwargs["questions"].keys())
            return SimpleNamespace(
                answers={
                    k: SimpleNamespace(noul=0.92 if idx == 0 else 0.18, confidence=0.85, type="noul")
                    for idx, k in enumerate(keys)
                },
                usage=SimpleNamespace(total_input_tokens=4000, total_output_tokens=0),
                prompt_feedback=None,
            )

    fake_client = SimpleNamespace(decisions=_FakeDecisions())
    long_name = "test_" + ("very_long_name_part_" * 4) + "end"
    test_src = (
        "def test_grounded_case():\n    assert True\n\n"
        f"def {long_name}():\n    assert 1 == 2\n"
    )
    res = run_grounding_precheck(
        "## Acceptance criteria\n1. Grounded case works.\n",
        test_src,
        env={"GEMINI_API_KEY": "gm-key", "GEMINI_DECISION_MODEL_ID": "gemini-decision-1"},
        client_override=fake_client,
    )
    assert res.ran is True
    assert res.model == "gemini-decision-1"
    assert len(seen_calls) == 1
    req = seen_calls[0]
    assert req["model"] == "gemini-decision-1"
    assert "## Instruction" in req["input"]
    assert "def test_grounded_case():" in req["input"]
    assert f"def {long_name}():" in req["input"]

    q_keys = list(req["questions"].keys())
    assert len(q_keys) == 2
    for k in q_keys:
        assert len(k) <= 64
        assert all(c.isalnum() or c in "_-" for c in k)
        assert req["questions"][k]["type"] == "noul"
        assert "Answer only from the instruction text." in req["questions"][k]["instructions"]

    assert res.per_test["test_grounded_case"] == pytest.approx(0.92)
    assert res.per_test[long_name] == pytest.approx(0.18)
    assert res.flagged == [long_name]

    # Collision sanitization preserves <= 64 chars and uniqueness
    seen_set: set[str] = set()
    k1 = sanitize_question_key("test_" + "a" * 70 + "_1", seen_set)
    k2 = sanitize_question_key("test_" + "a" * 70 + "_2", seen_set)
    assert k1 != k2 and len(k1) <= 64 and len(k2) <= 64


def test_decision1_cost_maths_and_gemini_cap_tracking() -> None:
    assert GEMINI_DECISION_PRICE_INPUT_PER_MTOK == pytest.approx(0.10)
    assert estimate_decision_cost_usd(1_000_000) == pytest.approx(0.10)
    assert estimate_decision_cost_usd(250_000) == pytest.approx(0.025)

    modes = load_modes()
    modes["budgets"]["gemini"]["totalCapUsd"] = 0.05
    reg = ProviderRegistry(
        modes=modes,
        env={"GEMINI_API_KEY": "gm-key", "GEMINI_DECISION_MODEL_ID": "gemini-decision-1"},
    )
    fake_client = SimpleNamespace(
        decisions=SimpleNamespace(
            create=lambda **kw: SimpleNamespace(
                answers={"test_a": SimpleNamespace(noul=0.20)},
                usage=SimpleNamespace(total_input_tokens=500_000, total_output_tokens=0),
                prompt_feedback=None,
            )
        )
    )
    res = run_grounding_precheck(
        "## Acceptance criteria\n1. Support a.\n",
        "def test_a():\n    assert True\n",
        registry=reg,
        env=reg.env,
        client_override=fake_client,
    )
    assert res.ran is True
    assert res.input_tokens == 500_000
    assert res.cost_usd == pytest.approx(0.05)
    assert reg.get_spend("gemini") == pytest.approx(0.05)

    # Next call exceeds $0.05 cap and skips via provider_cap
    res_cap = run_grounding_precheck(
        "## Acceptance criteria\n1. Support a.\n",
        "def test_a():\n    assert True\n",
        registry=reg,
        env=reg.env,
        client_override=fake_client,
    )
    assert res_cap.ran is False
    assert (res_cap.skipped_reason or "").startswith("provider_cap")


def test_decision1_off_when_unset_and_demo_mode_starts_with_zero_keys(monkeypatch) -> None:
    from fastapi.testclient import TestClient
    from backend.app.main import app

    called = {"n": 0}
    res = run_grounding_precheck(
        "## Acceptance criteria\n1. Support a.\n",
        "def test_a():\n    assert True\n",
        env={"GEMINI_API_KEY": "gm-key"},
        client_factory=lambda _k: called.__setitem__("n", called["n"] + 1),
    )
    assert res.ran is False
    assert res.skipped_reason == "disabled_unset"
    assert called["n"] == 0

    for key_var in (
        "MINIMAX_API_KEY",
        "GEMINI_API_KEY",
        "GEMINI_DECISION_MODEL_ID",
        "GROQ_API_KEY",
        "OPENAI_API_KEY",
        "ANTHROPIC_API_KEY",
    ):
        monkeypatch.delenv(key_var, raising=False)
    client = TestClient(app)
    assert client.get("/api/health").status_code == 200
    assert client.post("/api/factory/generate", json={"repo": "click", "dimension": "constraints", "demoMode": True}).status_code == 200


@pytest.mark.parametrize("err_code", sorted(SAFETY_BLOCK_CODES))
def test_decision1_safety_block_400_means_skipped(err_code: str) -> None:
    class _SafetyBlockError(Exception):
        def __init__(self, code: str) -> None:
            super().__init__(f"400 Bad Request: {code}")
            self.status_code = 400
            self.code = code

    modes = load_modes()
    reg = ProviderRegistry(
        modes=modes,
        env={"GEMINI_API_KEY": "gm-key", "GEMINI_DECISION_MODEL_ID": "gemini-decision-1"},
    )
    bad_client = SimpleNamespace(
        decisions=SimpleNamespace(
            create=lambda **kw: (_ for _ in ()).throw(_SafetyBlockError(err_code))
        )
    )
    res = run_grounding_precheck(
        "## Acceptance criteria\n1. Support a.\n",
        "def test_a():\n    assert True\n",
        registry=reg,
        env=reg.env,
        client_override=bad_client,
    )
    assert res.ran is False
    assert res.skipped_reason == "safety_blocked"
    assert reg.get_spend("gemini") == 0.0
    # Pipeline carries on with Judge's list alone
    assert merge_ungrounded_tests(["test_judge_only"], res.flagged) == ["test_judge_only"]


def test_decision1_merges_with_judge_advisory_only_replays_and_passes_blindness(monkeypatch) -> None:
    root = pathlib.Path(__file__).resolve().parents[2]
    audit_spec = importlib.util.spec_from_file_location("audit_blindness", root / "scripts" / "audit_blindness.py")
    assert audit_spec and audit_spec.loader
    audit_mod = importlib.util.module_from_spec(audit_spec)
    audit_spec.loader.exec_module(audit_mod)

    # Judge flags test_judge_ungrounded; Decision 1 (noul < 0.5) also flags test_decision_flagged
    assert merge_ungrounded_tests(["test_judge_ungrounded"], ["test_decision_flagged", "test_judge_ungrounded"]) == [
        "test_decision_flagged",
        "test_judge_ungrounded",
    ]

    fake_decisions_client = SimpleNamespace(
        decisions=SimpleNamespace(
            create=lambda **kw: SimpleNamespace(
                answers={
                    "test_ok": SimpleNamespace(noul=0.91),
                    "test_judge_ungrounded": SimpleNamespace(noul=0.35),
                    "test_decision_flagged": SimpleNamespace(noul=0.22),
                },
                usage=SimpleNamespace(total_input_tokens=10_000, total_output_tokens=0),
                prompt_feedback=None,
            )
        )
    )
    monkeypatch.setattr(
        "backend.factory.agents.grounding_check._default_decision_client",
        lambda _api_key: fake_decisions_client,
    )

    synth_calls: list[dict] = []

    class _FakeSynth:
        def __init__(self) -> None:
            self.round = 0

        def propose_contract(self, *a, **kw):
            return SimpleNamespace(
                passed=True,
                contract=FeatureContract(
                    task_id="click-gc-demo",
                    slug="click-gc-demo",
                    title="Grounding Check Demo",
                    dimension="testing",
                    target_modules=["src/click/testing.py"],
                    proposed_symbols=["assert_gc"],
                    public_api_contract=["assert_gc()"],
                    error_contracts=["AssertionError"],
                    instruction_md="## Acceptance criteria\n1. Support assert_gc.\n",
                ),
                cost_usd=0.01,
                prompt_tokens=100,
                completion_tokens=40,
                cached_tokens=0,
                model_used="MiniMax-M4",
                retries=0,
                quota_exhausted=False,
            )

        def synthesize_contract(self, contract, **kwargs):
            self.round += 1
            synth_calls.append(
                {
                    "judge_feedback_names": kwargs.get("judge_feedback_names", ""),
                    "head_b_feedback": kwargs.get("head_b_feedback", ""),
                }
            )
            if self.round == 1:
                test_py = (
                    "def test_ok():\n    assert True\n"
                    "def test_judge_ungrounded():\n    assert True\n"
                    "def test_decision_flagged():\n    assert True\n"
                )
                f2p = [
                    "tests/test_feature.py::test_ok",
                    "tests/test_feature.py::test_judge_ungrounded",
                    "tests/test_feature.py::test_decision_flagged",
                ]
            else:
                test_py = "def test_ok():\n    assert True\n"
                f2p = ["tests/test_feature.py::test_ok"]
            return SimpleNamespace(
                contract=contract,
                blueprint=None,
                feature_patch="diff --git a/src/click/testing.py b/src/click/testing.py\n+pass\n",
                test_feature_py=test_py,
                fail_to_pass=f2p,
                accepted=True,
                fallback_used=False,
                model_used="MiniMax-M4",
                estimated_cost_usd=0.03,
                total_prompt_tokens=200,
                total_completion_tokens=60,
                total_cached_tokens=0,
                rejection_reason=None,
                retries=0,
                quota_exhausted=False,
            )

    class _FakeCart:
        def check_upstream_non_existence(self, *a, **kw):
            return SimpleNamespace(passed=True, collidingSymbols=[])

    class _StubRouter:
        def route(self, request_text, **kwargs):
            from backend.factory.agents.router import RouterResult

            return RouterResult(
                ok=True,
                output=RouterOutput(
                    ranked=[RouterRankedType(type="feature", confidence=0.95), RouterRankedType(type="bugfix", confidence=0.05)],
                    restatedRequirement="Add assert_gc.",
                    targetModules=["src/click/testing.py"],
                    rationale="Feature",
                ),
                valid=True,
                provider="gemini",
                model="gemini-3.8-flash",
                cost_usd=0.002,
            )

    class _Judge:
        def __init__(self) -> None:
            self.calls = 0

        def evaluate(self, **kwargs):
            self.calls += 1
            if self.calls == 1:
                out = JudgeOutput(
                    verdict="accept",
                    scores=JudgeScores(realism=5, clarity=5, traceability=5, scope=5, type_fit=5, leakage=5),
                    feedback=[],
                    grounding=[
                        JudgeGroundingItem(requirement="AC1", quote="1. Support assert_gc.", tests=["test_ok", "test_decision_flagged"])
                    ],
                )
                gc = verify_grounding_map(out.grounding, kwargs["instruction"], kwargs["tests"])
                assert gc.ungrounded_tests == ["test_judge_ungrounded"]
                out = out.model_copy(update={"scores": out.scores.model_copy(update={"traceability": 2})})
            else:
                out = JudgeOutput(
                    verdict="accept",
                    scores=JudgeScores(realism=5, clarity=5, traceability=5, scope=5, type_fit=5, leakage=5),
                    feedback=[],
                    grounding=[JudgeGroundingItem(requirement="AC1", quote="1. Support assert_gc.", tests=["test_ok"])],
                )
                gc = verify_grounding_map(out.grounding, kwargs["instruction"], kwargs["tests"])
            return JudgeEvalResult(
                ok=True,
                output=out,
                citations_valid=True,
                grounding_check=gc,
                provider="gemini",
                model="gemini-3.8-flash",
                calibrated=True,
                cost_usd=0.004,
            )

    modes = load_modes()
    reg = ProviderRegistry(
        modes=modes,
        env={
            "MINIMAX_API_KEY": "mm-key",
            "GEMINI_API_KEY": "gm-key",
            "GEMINI_MODEL_ID": "gemini-3.8-flash",
            "GEMINI_DECISION_MODEL_ID": "gemini-decision-1",
        },
    )
    orch = Orchestrator(
        modes=modes,
        registry=reg,
        router=_StubRouter(),  # type: ignore[arg-type]
        judge=_Judge(),  # type: ignore[arg-type]
        specialists={"feature": FeatureSpecialist(synthesizer=_FakeSynth(), cartographer=_FakeCart())},  # type: ignore[arg-type]
    )
    ledger = orch.create_ledger(run_id="run-gc-e2e")
    res = orch.run_item(
        {"itemId": "prop-05", "text": "Add assert_gc.", "model_override": "MiniMax-M4"},
        ledger=ledger,
        symbol_summary="src/click/testing.py: Result",
        gate_runner=lambda c: {"passed": True, "nopReward": 0.0, "oracleReward": 1.0, "p2pPassed": 10, "p2pTotal": 10},
    )
    assert res.status == "accepted"
    assert res.decision.rule == "P7"
    # Merged ungrounded tests fed to Head B, never Head A
    assert "test_judge_ungrounded" in synth_calls[1]["head_b_feedback"]
    assert "test_decision_flagged" in synth_calls[1]["head_b_feedback"]
    assert synth_calls[1]["judge_feedback_names"] == ""

    gc_events = [e for e in ledger["events"] if e.get("agent") == "grounding_check"]
    assert len(gc_events) == 1
    gc_ev = gc_events[0]
    assert gc_ev["provider"] == "gemini"
    assert gc_ev["model"] == "gemini-decision-1"
    assert gc_ev["parsedOutput"]["flagged"] == ["test_decision_flagged", "test_judge_ungrounded"]
    assert gc_ev["tokens"] == {"input": 10_000, "output": 0}
    assert gc_ev["costUsd"] == pytest.approx(0.001)

    ok_chain, errs = verify_ledger(ledger)
    assert ok_chain and not errs
    replayed = simulate_ledger(ledger, modes=modes)
    assert replayed[0]["allMatched"] is True
    assert replayed[0]["policyRule"] == "P7"
    assert audit_mod.audit_ledger(ledger, "gc-e2e")["violationsCount"] == 0
