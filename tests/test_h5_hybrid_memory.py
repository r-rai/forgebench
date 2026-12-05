"""Mock-only tests for H5 hybrid repo memory, deterministic distiller, and Head 0 wiring."""

from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import subprocess
import sys
from types import SimpleNamespace

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend import cli  # noqa: E402
from backend.factory.governance.ledger import append_event, create_ledger_header  # noqa: E402
from backend.factory.governance.modes import load_modes  # noqa: E402
from backend.factory.memory import (  # noqa: E402
    RepoMemoryStore,
    promote_procedural_rules,
    verify_evidence_reference,
)
from backend.factory.profile import DimensionProfile, RepoProfile, load_profile  # noqa: E402
from backend.factory.synthesizer import (  # noqa: E402
    BlindDualHeadSynthesizer,
    FeatureContract,
    ProposalResult,
    SynthesisResult,
    UpstreamCheckResult,
)
from scripts import audit_blindness, distill_memory  # noqa: E402


def _fixture_profile(name: str = "demo_pkg") -> RepoProfile:
    return RepoProfile(
        name=name,
        language="python",
        repo_url="https://github.com/example/demo-pkg",
        clone_url="https://github.com/example/demo-pkg.git",
        release_tag="1.0.0",
        base_commit="1234567890abcdef1234567890abcdef12345678",
        src_root="src",
        package="demo_pkg",
        public_api_module="src/demo_pkg/__init__.py",
        tests_root="tests",
        excluded_test_dirs=(),
        test_command=("pytest", "-q"),
        test_env={},
        python_version="3.12",
        pytest_version="8.0",
        environment_dockerfile_template="FROM python:3.12-slim",
        dimensions={
            "constraints": DimensionProfile(
                subsystem="core",
                modules=("src/demo_pkg/core.py",),
                behaviour="parameter validation constraints",
            )
        },
        default_branch="main",
    )


def _write_v2_ledger(path: pathlib.Path, *, run_id: str, profile: str, repo: str, items: list[dict]) -> dict:
    ledger = create_ledger_header(run_id=run_id, profile=profile, repo=repo, modes=load_modes())
    entries: list[dict] = []
    for idx, item in enumerate(items, 1):
        iid = item.get("itemId") or f"prop-{idx:02d}"
        for ev in item["events"]:
            payload = {"itemId": iid, **ev}
            append_event(ledger, payload)
        if "entry" in item:
            entries.append({"index": idx, "itemId": iid, **item["entry"]})
    ledger["entries"] = entries
    path.write_text(json.dumps(ledger, indent=2) + "\n", encoding="utf-8")
    return ledger


def test_distiller_check_idempotency_and_safety() -> None:
    proc = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "distill_memory.py"), "--profile", "click", "--check"],
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stderr

    r1 = distill_memory.render_memory("click")
    r2 = distill_memory.render_memory("click")
    assert r1 == r2

    data = json.loads(r1)
    assert data["profile"] == "click"
    lessons = data["lessons"]
    assert len(lessons) >= 4

    forbidden_snippets = ("def test_", "assert ", "diff --git", "@@ ", "<<<<<<< SEARCH")
    for ls in lessons:
        assert verify_evidence_reference(ls["evidence"]), f"Unverified evidence in {ls['lessonId']}"
        reason = str(ls.get("reason") or "")
        for snip in forbidden_snippets:
            assert snip not in reason, f"Leak snippet {snip!r} found in {ls['lessonId']}: {reason}"


def test_distiller_skips_infra_failures_and_promotes_rules(tmp_path: pathlib.Path) -> None:
    prof = _fixture_profile("fixture_repo")
    ev_dir = tmp_path / "evidence"
    ev_dir.mkdir(parents=True)

    _write_v2_ledger(
        ev_dir / "run1.json",
        run_id="run-fx-1",
        profile=prof.name,
        repo=prof.repo_slug,
        items=[
            {
                "itemId": "prop-01",
                "events": [
                    {
                        "agent": "gates",
                        "name": "deterministic_gates",
                        "verdict": "fail",
                        "parsedOutput": {"passed": False, "failedGate": "noveltyScore=0.40 < 0.55"},
                        "startTime": "2026-12-01T10:00:00+00:00",
                    },
                    {
                        "agent": "orchestrator",
                        "name": "decide P1",
                        "policyRule": "P1",
                        "verdict": "reject",
                        "startTime": "2026-12-01T10:00:01+00:00",
                    },
                ],
                "entry": {
                    "slug": "demo-one",
                    "dimension": "constraints",
                    "targetModules": ["src/demo_pkg/core.py"],
                    "accepted": False,
                },
            },
            {
                "itemId": "prop-02",
                "events": [
                    {
                        "agent": "head0",
                        "name": "head0_reject",
                        "verdict": "reject",
                        "parsedOutput": {"passed": False, "reason": "RateLimitError: Error code: 429 - Token Plan limit"},
                        "startTime": "2026-12-01T10:01:00+00:00",
                    },
                    {
                        "agent": "orchestrator",
                        "name": "decide P1",
                        "policyRule": "P1",
                        "verdict": "reject",
                        "startTime": "2026-12-01T10:01:01+00:00",
                    },
                ],
                "entry": {"slug": None, "dimension": "constraints", "accepted": False},
            },
            {
                "itemId": "prop-03",
                "events": [
                    {
                        "agent": "specialist",
                        "name": "dual_head_reject",
                        "verdict": "reject",
                        "parsedOutput": {"reason": "InternalServerError: Error code: 529 overloaded"},
                        "startTime": "2026-12-01T10:02:00+00:00",
                    }
                ],
                "entry": {"slug": "demo-529", "dimension": "constraints", "accepted": False},
            },
            {
                "itemId": "prop-04",
                "events": [
                    {
                        "agent": "specialist",
                        "name": "dual_head_reject",
                        "verdict": "reject",
                        "parsedOutput": {"reason": "APITimeoutError: Request timed out."},
                        "startTime": "2026-12-01T10:03:00+00:00",
                    }
                ],
                "entry": {"slug": "demo-to", "dimension": "constraints", "accepted": False},
            },
            {
                "itemId": "prop-05",
                "events": [
                    {
                        "agent": "gates",
                        "name": "deterministic_gates",
                        "verdict": "fail",
                        "error": "Docker daemon not running / connection refused",
                        "startTime": "2026-12-01T10:04:00+00:00",
                    }
                ],
                "entry": {"slug": "demo-docker", "dimension": "constraints", "accepted": False},
            },
        ],
    )

    # Single run with 1 real failure -> 1 episodic lesson, 0 rules
    out_one = distill_memory.distill_lessons_for_profile(prof, evidence_dir=ev_dir)
    episodic_one = [ls for ls in out_one["lessons"] if ls["kind"] != "procedural_rule"]
    rules_one = [ls for ls in out_one["lessons"] if ls["kind"] == "procedural_rule"]
    assert len(episodic_one) == 1
    assert episodic_one[0]["gate"] == "novelty"
    assert rules_one == []

    # Second distinct run with same (module, gate) -> 1 rule with support=2
    _write_v2_ledger(
        ev_dir / "run2.json",
        run_id="run-fx-2",
        profile=prof.name,
        repo=prof.repo_slug,
        items=[
            {
                "itemId": "prop-01",
                "events": [
                    {
                        "agent": "gates",
                        "name": "deterministic_gates",
                        "verdict": "fail",
                        "parsedOutput": {"passed": False, "failedGate": "noveltyScore=0.49 < 0.55"},
                        "startTime": "2026-12-02T10:00:00+00:00",
                    },
                    {
                        "agent": "orchestrator",
                        "name": "decide P1",
                        "policyRule": "P1",
                        "verdict": "reject",
                        "startTime": "2026-12-02T10:00:01+00:00",
                    },
                ],
                "entry": {
                    "slug": "demo-two",
                    "dimension": "constraints",
                    "targetModules": ["src/demo_pkg/core.py"],
                    "accepted": False,
                },
            }
        ],
    )

    out_two = distill_memory.distill_lessons_for_profile(prof, evidence_dir=ev_dir)
    rules_two = [ls for ls in out_two["lessons"] if ls["kind"] == "procedural_rule"]
    assert len(rules_two) == 1
    rule = rules_two[0]
    assert rule["support"] == 2
    assert rule["module"] == "src/demo_pkg/core.py"
    assert rule["gate"] == "novelty"
    assert len(rule["evidence"]) == 2
    assert verify_evidence_reference(rule["evidence"], evidence_dir=ev_dir)

    # Same (module, gate) twice inside 1 run must NOT promote a rule
    single_run_items = [
        {
            "lessonId": "les-a",
            "kind": "gate_failure_pattern",
            "module": "src/demo_pkg/core.py",
            "gate": "novelty",
            "reason": "a",
            "evidence": {"runId": "run-single", "eventHash": "a" * 64},
            "createdAt": "2026-12-01T00:00:00+00:00",
        },
        {
            "lessonId": "les-b",
            "kind": "gate_failure_pattern",
            "module": "src/demo_pkg/core.py",
            "gate": "novelty",
            "reason": "b",
            "evidence": {"runId": "run-single", "eventHash": "b" * 64},
            "createdAt": "2026-12-01T00:01:00+00:00",
        },
    ]
    assert promote_procedural_rules(single_run_items) == []


def test_hybrid_retrieval_ranking_and_profile_isolation(tmp_path: pathlib.Path) -> None:
    store_dir = tmp_path / "mem"
    store_dir.mkdir()

    fixture_payload = {
        "schemaVersion": 1,
        "profile": "fixture_pkg",
        "lessons": [
            {
                "lessonId": "les-0002",
                "kind": "gate_failure_pattern",
                "module": "src/fixture_pkg/core.py",
                "reason": "core constraint check failed",
                "evidence": {"runId": "r1", "eventHash": "1" * 64},
                "createdAt": "2026-12-01T00:00:00+00:00",
            },
            {
                "lessonId": "les-0001",
                "kind": "gate_failure_pattern",
                "module": "src/fixture_pkg/core.py",
                "reason": "core constraint check failed",
                "evidence": {"runId": "r1", "eventHash": "2" * 64},
                "createdAt": "2026-12-01T00:00:00+00:00",
            },
            {
                "lessonId": "rule-0001",
                "kind": "procedural_rule",
                "module": "src/fixture_pkg/core.py",
                "reason": "core validation pattern",
                "evidence": [{"runId": "r1", "eventHash": "3" * 64}, {"runId": "r2", "eventHash": "4" * 64}],
                "createdAt": "2026-12-01T00:00:00+00:00",
            },
            {
                "lessonId": "les-lex",
                "kind": "judge_critique",
                "module": "other/unrelated.py",
                "reason": "camelCase constraint validation formatting option decorator",
                "evidence": {"runId": "r1", "eventHash": "5" * 64},
                "createdAt": "2026-12-01T00:00:00+00:00",
            },
        ],
    }
    (store_dir / "fixture_pkg.json").write_text(json.dumps(fixture_payload), encoding="utf-8")
    (store_dir / "click.json").write_text(
        json.dumps(
            {
                "schemaVersion": 1,
                "profile": "click",
                "lessons": [
                    {
                        "lessonId": "les-click-only",
                        "kind": "rejected_proposal",
                        "module": "src/click/core.py",
                        "reason": "click only secret lesson",
                        "evidence": {"runId": "rc", "eventHash": "6" * 64},
                        "createdAt": "2026-12-01T00:00:00+00:00",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )

    fx_store = RepoMemoryStore("fixture_pkg", store_dir=store_dir)
    click_store = RepoMemoryStore("click", store_dir=store_dir)

    # Profile isolation
    fx_ids = {ls["lessonId"] for ls in fx_store.query_lessons(limit=10)}
    assert "les-click-only" not in fx_ids
    assert {ls["lessonId"] for ls in click_store.query_lessons(limit=10)} == {"les-click-only"}

    # Module match outranks lexical-only match, rule outranks episodic at equal module match
    ranked = fx_store.query_lessons(
        modules=["src/fixture_pkg/core.py"],
        query_text="camelCase constraint validation formatting option decorator",
        limit=4,
    )
    assert ranked[0]["lessonId"] == "rule-0001"
    # Among les-0001 and les-0002 (equal score), tie breaks deterministically by lessonId ascending
    core_ties = [ls["lessonId"] for ls in ranked if ls["lessonId"] in ("les-0001", "les-0002")]
    assert core_ties == ["les-0001", "les-0002"]
    # Every returned item includes score and scoreParts
    assert "score" in ranked[0] and "scoreParts" in ranked[0]

    # Legacy signature query_lessons(limit=10) still works
    legacy = fx_store.query_lessons(limit=10)
    assert len(legacy) == 4


def test_head0_memory_wiring_and_headA_headB_exclusion(
    tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    prof = load_profile("click")
    store_dir = tmp_path / "mem"
    store_dir.mkdir()
    mem_payload = {
        "schemaVersion": 1,
        "profile": "click",
        "lessons": [
            {
                "lessonId": "rule-test123456",
                "kind": "procedural_rule",
                "module": "src/click/decorators.py",
                "reason": "src/click/decorators.py: dual_head_f2p gate failed in 2 runs (2 items)",
                "evidence": [{"runId": "r1", "eventHash": "a" * 64}, {"runId": "r2", "eventHash": "b" * 64}],
                "createdAt": "2026-12-04T00:00:00+00:00",
            }
        ],
    }
    (store_dir / "click.json").write_text(json.dumps(mem_payload), encoding="utf-8")

    monkeypatch.setattr(
        cli,
        "RepoMemoryStore",
        lambda name: RepoMemoryStore(name, store_dir=store_dir),
    )

    seen_head0_feedback: list[list[dict]] = []
    seen_synth_kwargs: list[dict] = []

    class FakeCartographer:
        def __init__(self, profile: RepoProfile) -> None:
            self.profile = profile

    class FakeVerifier:
        pass

    class FakePackager:
        pass

    class FakeSynth:
        def __init__(self, profile: RepoProfile) -> None:
            self.cartographer = FakeCartographer(profile)

        def propose_contract(self, dimension, existing_contracts=None, **kwargs):
            seen_head0_feedback.append(list(kwargs.get("negative_feedback") or []))
            c = FeatureContract(
                task_id="click-mock-constraint",
                slug="click-mock-constraint",
                title="Mock Constraint",
                dimension=dimension,
                target_modules=["src/click/decorators.py"],
                proposed_symbols=["mock_constraint"],
                public_api_contract=["mock_constraint()"],
                error_contracts=[],
                instruction_md="## Context\nMock.\n\n## Grading Rules\nEdit src/click/ only.",
                non_goals=[],
            )
            return ProposalResult(
                contract=c,
                dimension=dimension,
                passed=True,
                rejection_reason=None,
                model_used="MiniMax-M3.1-Flash",
                prompt_tokens=10,
                completion_tokens=10,
                cost_usd=0.001,
            )

        def synthesize_contract(self, contract, **kwargs):
            seen_synth_kwargs.append(dict(kwargs))
            return SynthesisResult(
                contract=contract,
                blueprint=None,
                feature_patch="",
                test_feature_py="",
                fail_to_pass=[],
                upstream_check=UpstreamCheckResult(passed=True, checkedRef="main", details="ok"),
                novelty_score=0.9,
                model_used="MiniMax-M3.1-Flash",
                fallback_used=False,
                latency_ms=10,
                head_a_applied=False,
                head_b_valid=False,
                accepted=False,
                rejection_reason="mock stop after head0",
            )

    monkeypatch.setattr(cli, "ProviderRegistry", lambda modes=None: object())
    monkeypatch.setattr(cli, "JudgeAgent", lambda registry=None, modes=None: object())

    # 1. Default (--memory on under --live): Head 0 sees memory, Head A/B never see it, ledger records it
    ledger_path = tmp_path / "ledger-on.json"
    args_on = argparse.Namespace(
        live=True,
        propose=1,
        dimensions="constraints",
        task_types="feature",
        styles="technical",
        legacy=False,
        model="MiniMax-M3.1-Flash",
        reasoning_effort="",
        max_minimax_usd=0.0,
        judge_provider="gemini",
        feedback="",
        harbor=False,
        ledger_out=str(ledger_path),
        report_out="",
        memory=None,
    )
    cli._cmd_generate_propose(
        args_on,
        tmp_path / "out",
        FakeCartographer(prof),
        FakeVerifier(),
        FakeSynth(prof),
        FakePackager(),
        [],
        {},
        {},
    )
    assert len(seen_head0_feedback) == 1
    assert any(fb.get("source") == "memory" and fb.get("lessonId") == "rule-test123456" for fb in seen_head0_feedback[0])
    assert len(seen_synth_kwargs) == 1
    assert "negative_feedback" not in seen_synth_kwargs[0]
    assert "memory_lessons" not in seen_synth_kwargs[0]
    assert not seen_synth_kwargs[0].get("head_b_feedback")

    saved_ledger = json.loads(ledger_path.read_text(encoding="utf-8"))
    head0_events = [ev for ev in saved_ledger["events"] if ev.get("agent") == "head0"]
    assert len(head0_events) == 1
    h0_ev = head0_events[0]
    assert h0_ev["parsedOutput"]["memoryLessonIds"] == ["rule-test123456"]
    assert "rule-test123456" in h0_ev["parsedOutput"]["memoryScores"]
    assert any(a.get("kind") == "memory_lessons" for a in h0_ev.get("artifactsShown") or [])
    assert audit_blindness.audit_ledger(saved_ledger, "memory_test")["passed"]

    # Also confirm prompt builder puts memory items BEFORE in-batch feedback and keeps last 12
    real_synth = BlindDualHeadSynthesizer.__new__(BlindDualHeadSynthesizer)
    real_synth.profile = prof
    real_synth.repo_name = prof.repo_slug
    real_synth.release_label = prof.release_tag
    real_synth.cartographer = SimpleNamespace()
    real_synth.verifier = SimpleNamespace(base_commit=prof.base_commit)
    real_synth._build_client = lambda: SimpleNamespace(
        chat=SimpleNamespace(
            completions=SimpleNamespace(
                create=lambda **kw: SimpleNamespace(
                    choices=[SimpleNamespace(message=SimpleNamespace(content="{}"))],
                    usage=SimpleNamespace(prompt_tokens=1, completion_tokens=1),
                )
            )
        )
    )
    real_synth._build_head0_context = lambda dim: "mock_ast"
    captured_msgs: list[list[dict]] = []

    class CapClient:
        class chat:
            class completions:
                @staticmethod
                def create(**kw):
                    captured_msgs.append(kw["messages"])
                    return SimpleNamespace(
                        choices=[SimpleNamespace(message=SimpleNamespace(content="not json"))],
                        usage=SimpleNamespace(prompt_tokens=1, completion_tokens=1),
                    )

    real_synth.propose_contract(
        "constraints",
        existing_contracts=[],
        negative_feedback=[
            {"slug": "procedural_rule:src/click/decorators.py", "reason": "MEMORY_LESSON_TEXT", "source": "memory"},
            {"slug": "in-batch-item", "reason": "IN_BATCH_TEXT", "source": "run_rejection"},
        ],
        client_override=CapClient(),
    )
    user_msg = captured_msgs[0][1]["content"]
    assert "MEMORY_LESSON_TEXT" in user_msg and "IN_BATCH_TEXT" in user_msg
    assert user_msg.index("MEMORY_LESSON_TEXT") < user_msg.index("IN_BATCH_TEXT")

    # 2. --no-memory passes zero memory lessons
    seen_head0_feedback.clear()
    ledger_off = tmp_path / "ledger-off.json"
    args_off = argparse.Namespace(**{**vars(args_on), "memory": False, "ledger_out": str(ledger_off)})
    cli._cmd_generate_propose(
        args_off,
        tmp_path / "out",
        FakeCartographer(prof),
        FakeVerifier(),
        FakeSynth(prof),
        FakePackager(),
        [],
        {},
        {},
    )
    assert seen_head0_feedback == [[]]

    # 3. --simulate never queries memory
    sim_ledger = create_ledger_header(run_id="run-sim", profile="click", repo="pallets/click", modes=load_modes())
    append_event(sim_ledger, {"itemId": "req-1", "agent": "guard_input", "verdict": "allow", "round": 0})
    sim_path = tmp_path / "sim.json"
    sim_path.write_text(json.dumps(sim_ledger), encoding="utf-8")
    monkeypatch.setattr(
        cli,
        "RepoMemoryStore",
        lambda name: (_ for _ in ()).throw(AssertionError("RepoMemoryStore must not be called under --simulate")),
    )
    rc = cli._cmd_request(argparse.Namespace(simulate=True, ledger=str(sim_path)))
    assert rc == 0


def test_blindness_audit_allows_head0_memory_forbids_headA(tmp_path: pathlib.Path) -> None:
    sha = hashlib.sha256(b"lesson").hexdigest()

    ledger_ok = create_ledger_header(run_id="run-b-ok", profile="click", repo="pallets/click", modes=load_modes())
    append_event(
        ledger_ok,
        {
            "itemId": "prop-01",
            "agent": "head0",
            "round": 0,
            "blindnessCheck": "pass",
            "artifactsShown": [{"kind": "memory_lessons", "sha256": sha}],
        },
    )
    res_ok = audit_blindness.audit_ledger(ledger_ok, "fixture-ok")
    assert res_ok["passed"] and res_ok["violationsCount"] == 0

    ledger_bad = create_ledger_header(run_id="run-b-bad", profile="click", repo="pallets/click", modes=load_modes())
    append_event(
        ledger_bad,
        {
            "itemId": "prop-01",
            "agent": "headA",
            "round": 1,
            "blindnessCheck": "pass",
            "artifactsShown": [{"kind": "memory_lessons", "sha256": sha}],
        },
    )
    res_bad = audit_blindness.audit_ledger(ledger_bad, "fixture-bad")
    assert not res_bad["passed"]
    assert res_bad["violationsCount"] >= 1
    assert any("memory_lessons" in v["reason"] for v in res_bad["violations"])
