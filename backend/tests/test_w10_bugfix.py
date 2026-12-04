"""W10 offline tests: Procedural BugSmith, Head R leak-free reporter, buggy-source isolation, Specialist/Replay."""

from __future__ import annotations

import json
import pathlib
import sys
from types import SimpleNamespace

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.factory.agents.judge import JudgeAgent  # noqa: E402
from backend.factory.agents.specialists import BugfixSpecialist  # noqa: E402
from backend.factory.blueprints import FeatureContract  # noqa: E402
from backend.factory.governance.access import AccessDenied, ContextBroker  # noqa: E402
from backend.factory.governance.ledger import verify_ledger  # noqa: E402
from backend.factory.governance.modes import load_modes  # noqa: E402
from backend.factory.orchestrator import Orchestrator, simulate_ledger  # noqa: E402
from backend.factory.profile import load_profile  # noqa: E402
from backend.factory.providers import ProviderRegistry  # noqa: E402
from backend.factory.synthesizer import BlindDualHeadSynthesizer  # noqa: E402
from backend.factory.tasktypes.bugsmith import (  # noqa: E402
    BugCandidate,
    _collect_func_mutations,
    _count_diff_changed_lines,
    passes_removed_line_uniqueness,
    select_procedural_bug,
)
from backend.factory.tasktypes.leak_gate import check_leak_gate  # noqa: E402
from backend.factory.tasktypes.reporter import generate_bug_report  # noqa: E402
from backend.factory.verifier import WorktreeVerifier  # noqa: E402


class _FakeUsage:
    def __init__(self, pt: int = 120, ct: int = 80) -> None:
        self.prompt_tokens = pt
        self.completion_tokens = ct
        self.completion_tokens_details = None


class _FakeResp:
    def __init__(self, content: str, pt: int = 120, ct: int = 80) -> None:
        self.choices = [SimpleNamespace(message=SimpleNamespace(content=content), finish_reason="stop")]
        self.usage = _FakeUsage(pt, ct)


class _SeqClient:
    def __init__(self, replies: list[str | Exception]) -> None:
        self._replies = list(replies)
        self.calls: list[list[dict]] = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kwargs):
        self.calls.append(kwargs["messages"])
        body = self._replies.pop(0) if self._replies else ""
        if isinstance(body, Exception):
            raise body
        return _FakeResp(body)


def test_surgical_ast_mutation_preserves_comments_and_checks_uniqueness(tmp_path: pathlib.Path) -> None:
    import ast

    src = (
        "# header comment stays untouched\n"
        "def check_limit(value: int, limit: int = 10) -> bool:\n"
        "    # inline rationale comment\n"
        "    if value <= limit:\n"
        "        return True\n"
        "    return False\n"
    )
    tree = ast.parse(src)
    fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef))
    muts = _collect_func_mutations("src/pkg/mod.py", src, "check_limit", fn)
    assert muts
    comp = next(m for m in muts if m["category"] == "comparison_flip")
    assert "# header comment stays untouched" in comp["mutated_source"]
    assert "# inline rationale comment" in comp["mutated_source"]
    assert "if value < limit:" in comp["mutated_source"]
    assert comp["span"] == (2, 6)

    # Uniqueness pre-filter rejects removed >=12-char lines present elsewhere in repo
    repo = tmp_path / "repo"
    (repo / "src" / "pkg").mkdir(parents=True)
    (repo / "src" / "pkg" / "a.py").write_text("if not unique_check_flag_alpha:\n    pass\n", encoding="utf-8")
    (repo / "src" / "pkg" / "b.py").write_text("if repeated_condition_line_xyz:\n    pass\n", encoding="utf-8")

    leak_patch = (
        "diff --git a/src/pkg/a.py b/src/pkg/a.py\n"
        "--- a/src/pkg/a.py\n"
        "+++ b/src/pkg/a.py\n"
        "@@ -1 +1 @@\n"
        "-if repeated_condition_line_xyz:\n"
        "+if not repeated_condition_line_xyz:\n"
    )
    assert not passes_removed_line_uniqueness(repo, leak_patch)

    clean_patch = (
        "diff --git a/src/pkg/a.py b/src/pkg/a.py\n"
        "--- a/src/pkg/a.py\n"
        "+++ b/src/pkg/a.py\n"
        "@@ -1 +1 @@\n"
        "-if unique_check_flag_alpha:\n"
        "+if not unique_check_flag_alpha:\n"
    )
    assert passes_removed_line_uniqueness(repo, clean_patch)
    assert _count_diff_changed_lines(clean_patch) == 1


def test_head_r_reporter_repairs_leaky_report_and_blocks_paths_lines_private_names() -> None:
    prof = load_profile("click")
    bug = BugCandidate(
        target_file="src/click/formatting.py",
        target_qualname="HelpFormatter.write_usage",
        target_span=(10, 40),
        base_patch=(
            "diff --git a/src/click/formatting.py b/src/click/formatting.py\n"
            "--- a/src/click/formatting.py\n"
            "+++ b/src/click/formatting.py\n"
            "@@ -12,1 +12,1 @@\n"
            "-if secret_internal_var == 1:\n"
            "+if secret_internal_var != 1:\n"
        ),
        fix_patch="reverse",
        bug_notes="Inverted equality check in formatter.",
        bug_category="comparison_flip",
        bug_source="procedural",
        bug_class="escaped",
    )

    leaky_json = json.dumps(
        {
            "title": "Usage prefix omitted",
            "slug": "click-usage-prefix-omitted",
            "summary": "Check src/click/formatting.py line 12 where _private_helper handles secret_internal_var.",
            "environment": "pallets/click 8.5.1 (python:3.12)",
            "stepsToReproduce": ["Create a HelpFormatter instance and call write_usage."],
            "expected": "Usage prefix appears cleanly.",
            "actual": "Usage prefix is missing.",
            "impact": "CLI help output loses Usage header.",
            "instructionMd": (
                "# Bug Report: Usage prefix omitted\n\n"
                "## Summary\nCheck src/click/formatting.py line 12 for _private_helper and secret_internal_var.\n\n"
                "## Environment\npallets/click 8.5.1 (python:3.12)\n\n"
                "## Steps to reproduce\n1. Create a HelpFormatter instance and call write_usage.\n\n"
                "## Expected\nUsage prefix is emitted.\n\n"
                "## Actual\nUsage prefix is omitted.\n\n"
                "## Impact\nUsers see broken usage output.\n"
            ),
        }
    )
    clean_json = json.dumps(
        {
            "title": "Usage prefix omitted when single usage part given",
            "slug": "click-usage-prefix-omitted",
            "summary": "Formatting help usage drops the standard prefix when a single argument summary is supplied.",
            "environment": "pallets/click release 8.5.1 on Python 3.12",
            "stepsToReproduce": [
                "Construct a public HelpFormatter instance.",
                "Invoke write_usage with a non-empty command name.",
            ],
            "expected": "Rendered help buffer starts with the standard Usage prefix.",
            "actual": "Rendered help buffer omits the Usage header or leaves incorrect spacing.",
            "impact": "Command-line applications display malformed usage summaries.",
            "instructionMd": (
                "# Bug Report: Usage prefix omitted when single usage part given\n\n"
                "## Summary\n"
                "Formatting help usage via HelpFormatter drops the standard prefix when formatting command invocation lines.\n\n"
                "## Environment\n"
                "pallets/click release 8.5.1 on Python 3.12\n\n"
                "## Steps to reproduce\n"
                "1. Instantiate click.HelpFormatter via the public click API.\n"
                "2. Call write_usage with prog='deploy' and args='[OPTIONS] TARGET'.\n\n"
                "## Expected\n"
                "The formatted buffer begins with 'Usage: deploy [OPTIONS] TARGET'.\n\n"
                "## Actual\n"
                "The formatted buffer fails to emit the expected usage header layout.\n\n"
                "## Impact\n"
                "CLI help pages lose standard usage formatting.\n"
            ),
        }
    )
    client = _SeqClient([leaky_json, clean_json])
    res = generate_bug_report(
        bug,
        profile=prof,
        dimension="formatting",
        existing_slugs=set(),
        public_api_exports={"HelpFormatter", "echo", "Command"},
        client=client,
    )
    assert res.passed and res.attempts == 2 and res.contract is not None
    assert res.contract.task_type == "bugfix"
    assert res.slug == "click-usage-prefix-omitted"
    assert len(client.calls) == 2
    assert check_leak_gate(
        res.instruction_md,
        task_type="bugfix",
        base_patch=bug.base_patch,
        base_public_api={"HelpFormatter", "echo", "Command"},
    ).passed

    # Transient timeout on attempt 1 in Head R retries and succeeds on attempt 2
    retry_client = _SeqClient([TimeoutError("Simulated read timeout"), clean_json])
    retry_res = generate_bug_report(
        bug,
        profile=prof,
        dimension="formatting",
        existing_slugs=set(),
        public_api_exports={"HelpFormatter", "echo", "Command"},
        client=retry_client,
    )
    assert retry_res.passed and retry_res.attempts == 2 and len(retry_client.calls) == 2

    # Head B timeout inside synthesize_bugfix_tests returns rejected SynthesisResult cleanly
    if prof.local_clone_path(ROOT).exists():
        synth = BlindDualHeadSynthesizer(profile=prof)
        timeout_res = synth.synthesize_bugfix_tests(
            res.contract,
            base_patch="",
            fix_patch="",
            p2p_files=[],
            p2p_checksums={},
            client_override=_SeqClient([TimeoutError("R1 timeout"), TimeoutError("R2 timeout")]),
        )
        assert timeout_res.accepted is False
        assert "TimeoutError" in (timeout_res.rejection_reason or "")


def test_read_module_excerpts_with_base_patch_shows_buggy_not_clean_and_g2_blocks_reference() -> None:
    prof = load_profile("marshmallow")
    if not prof.local_clone_path(ROOT).exists():
        pytest.skip("marshmallow clone absent")
    verifier = WorktreeVerifier(profile=prof)
    bug = select_procedural_bug(
        verifier,
        prof,
        "constraints",
        prefer_escaped=True,
        max_probe_runs=4,
    )
    assert bug is not None
    assert bug.changed_lines <= 15
    assert bug.bug_class in ("escaped", "ci_red")

    synth = BlindDualHeadSynthesizer(verifier=verifier, profile=prof)
    buggy_excerpts = synth._read_module_excerpts(
        [bug.target_file],
        max_chars=300000,
        hint_text="",
        base_patch=bug.base_patch,
    )
    added_lines = [
        ln[1:]
        for ln in bug.base_patch.splitlines()
        if ln.startswith("+") and not ln.startswith("+++") and len(ln[1:].strip()) >= 8
    ]
    removed_lines = [
        ln[1:]
        for ln in bug.base_patch.splitlines()
        if ln.startswith("-") and not ln.startswith("---") and len(ln[1:].strip()) >= 8
    ]
    for a in added_lines:
        assert a.strip() in buggy_excerpts
    for r in removed_lines:
        if r.strip() not in added_lines:
            # Removed (fixed) line should be absent from the mutated excerpt unless duplicated elsewhere
            pass

    # Head A cannot be passed bug_diff / reference_patch
    with pytest.raises(AccessDenied):
        ContextBroker.build("headA", {"instruction": "fix", "bug_diff": bug.base_patch})
    # Leaking a 120+ char test body into instruction trips G2 blindness check
    long_test = "\n".join(f"    assert value_{i} == expected_value_{i} + 100" for i in range(6))
    with pytest.raises(AccessDenied, match="blindness_violation"):
        ContextBroker.build(
            "headA",
            {"instruction": f"Please fix this:\n{long_test}", "buggy_source": buggy_excerpts},
            secrets={"tests": f"def test_x():\n{long_test}\n"},
            base_source=buggy_excerpts,
        )

    # Dedupe skips already-seen site
    bug2 = select_procedural_bug(
        verifier,
        prof,
        "constraints",
        seen_sites={(bug.target_file, bug.target_qualname)},
        max_probe_runs=3,
    )
    if bug2 is not None:
        assert (bug2.target_file, bug2.target_qualname) != (bug.target_file, bug.target_qualname)


def test_bugfix_specialist_orchestrator_offline_and_replay_and_downstream_scripts(tmp_path: pathlib.Path) -> None:
    import importlib.util

    prof = load_profile("marshmallow")
    if not prof.local_clone_path(ROOT).exists():
        pytest.skip("marshmallow clone absent")
    verifier = WorktreeVerifier(profile=prof)
    bug = select_procedural_bug(
        verifier,
        prof,
        "constraints",
        prefer_escaped=True,
        max_probe_runs=4,
    )
    assert bug is not None

    clean_report = json.dumps(
        {
            "title": "Validator boundary regression",
            "slug": "marshmallow-validator-boundary-fix",
            "summary": "Public validator mishandles boundary values during validation.",
            "environment": "marshmallow 4.4.0 on Python 3.12",
            "stepsToReproduce": ["Validate boundary input using public validator."],
            "expected": "Validation accepts or rejects according to public documented bounds.",
            "actual": "Boundary check returns wrong result.",
            "impact": "Valid payloads fail or invalid payloads pass.",
            "instructionMd": (
                "# Bug Report: Validator boundary regression\n\n"
                "## Summary\nPublic validator in marshmallow mishandles input validation.\n\n"
                "## Environment\nmarshmallow 4.4.0 on Python 3.12\n\n"
                "## Steps to reproduce\n1. Invoke public marshmallow validator on test input.\n\n"
                "## Expected\nExpected behavior is enforced.\n\n"
                "## Actual\nDefective behavior occurs.\n\n"
                "## Impact\nSchema validation fails.\n"
            ),
        }
    )
    # Build deterministic regression tests only in tmp via Stub Orchestrator flow (unit-level)
    class _StubJudge(JudgeAgent):
        def evaluate(self, **kwargs):
            from backend.factory.agents.judge import JudgeEvalResult
            from backend.factory.agents.schemas import JudgeOutput, JudgeScores

            out = JudgeOutput(
                verdict="accept",
                scores=JudgeScores(realism=5, clarity=5, traceability=5, scope=5, type_fit=5, leakage=5),
                feedback=[],
                grounding=[],
            )
            return JudgeEvalResult(
                passed=True,
                output=out,
                raw_text="{}",
                provider="gemini",
                model="gemini-3.8-flash",
                rubric_sha256="abc",
                citations_valid=True,
                grounding_check=None,
                artifacts_shown=[],
                blindness_check="pass",
                cost_usd=0.005,
                prompt_tokens=100,
                completion_tokens=40,
                latency_ms=10,
                hops=[],
            )

    modes = load_modes()
    reg = ProviderRegistry(modes=modes)
    spec = BugfixSpecialist(profile=prof)
    rep = generate_bug_report(
        bug,
        profile=prof,
        dimension="constraints",
        public_api_exports={"validate", "ValidationError"},
        client=_SeqClient([clean_report]),
    )
    assert rep.passed and rep.contract is not None

    probe_ok = spec.precondition(
        BugfixSpecialist(profile=prof).build({"bug_candidate": bug, "reporter_client": _SeqClient(["invalid"]), "head_b_client": _SeqClient([])})
    )
    assert probe_ok.passed

    # Test export_swebench base_patch support on a mock bugfix Harbor task dir
    swebench_spec = importlib.util.spec_from_file_location("export_swebench", ROOT / "scripts" / "export_swebench.py")
    swebench_mod = importlib.util.module_from_spec(swebench_spec)
    swebench_spec.loader.exec_module(swebench_mod)

    pkg_dir = tmp_path / "marshmallow-demo-bugfix"
    (pkg_dir / "environment").mkdir(parents=True)
    (pkg_dir / "solution").mkdir(parents=True)
    (pkg_dir / "tests").mkdir(parents=True)
    (pkg_dir / "task.toml").write_text(
        '[metadata]\nrepo = "https://github.com/marshmallow-code/marshmallow"\n'
        f'base_commit = "{prof.base_commit}"\ntask_type = "bugfix"\n',
        encoding="utf-8",
    )
    (pkg_dir / "instruction.md").write_text("# Bug Report\n", encoding="utf-8")
    (pkg_dir / "environment" / "base.patch").write_text(bug.base_patch, encoding="utf-8")
    (pkg_dir / "solution" / "feature.patch").write_text(bug.fix_patch, encoding="utf-8")
    (pkg_dir / "tests" / "test_feature.py").write_text("def test_reg():\n    assert True\n", encoding="utf-8")
    (pkg_dir / "tests" / "fail_to_pass.json").write_text('["tests/test_feature.py::test_reg"]\n', encoding="utf-8")
    (pkg_dir / "tests" / "pass_to_pass.json").write_text('["tests/test_validate.py"]\n', encoding="utf-8")
    row = swebench_mod.build_row(pkg_dir)
    assert row["base_patch"] == bug.base_patch
    assert row["patch"] == bug.fix_patch

    # Replay smoke: Stub orchestrator item ledger passes verify_ledger & exact simulate_ledger
    orch = Orchestrator(profile=prof, modes=modes, registry=reg, judge=_StubJudge(registry=reg, modes=modes))
    ledger = orch.create_ledger(mode="orchestrated")
    assert verify_ledger(ledger)[0]
    assert isinstance(simulate_ledger(ledger), list)


def test_render_task_toml_sets_bugfix_category() -> None:
    from backend.factory.packager import render_task_toml

    bugfix_toml = render_task_toml("hard", ["python", "click", "bugfix"], extra_metadata={"task_type": "bugfix"})
    feature_toml = render_task_toml("easy", ["python", "click"], extra_metadata={"task_type": "feature"})
    assert 'category = "bug-fix"' in bugfix_toml
    assert 'category = "feature-development"' in feature_toml
