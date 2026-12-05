"""W8 framework offline unit tests: fb_structure, blackbox gate, leak gate, templates, ambiguity, packager."""

from __future__ import annotations

import pathlib

from backend.factory.blueprints import BLUEPRINTS, FeatureContract, TaskBlueprint, TaskContract
from backend.factory.packager import HarborPackager, render_bugfix_environment_dockerfile, render_task_toml
from backend.factory.profile import load_profile
from backend.factory.tasktypes import get_task_type_spec
from backend.factory.tasktypes.ambiguity import run_ambiguity_gate
from backend.factory.tasktypes.blackbox_gate import check_blackbox_tests
from backend.factory.tasktypes.leak_gate import check_leak_gate
from backend.factory.tasktypes.templates import validate_instruction_template
from backend.factory.templates import fb_structure


def test_fb_structure_helpers_on_real_click_module() -> None:
    root_dir = pathlib.Path(__file__).resolve().parents[2]
    click_core = root_dir / ".cache" / "click" / "src" / "click" / "core.py"
    assert click_core.is_file(), f"Requires {click_core} local mirror"
    mod_arg = str(click_core)

    assert fb_structure.calls(mod_arg, "Command.invoke", "invoke_ctx") or fb_structure.calls(
        mod_arg, "Command.main", "make_context"
    )
    stmt_cnt = fb_structure.max_statements(mod_arg, "Command.make_context")
    assert stmt_cnt >= 5

    sig = fb_structure.signature_of(mod_arg, "Command.make_context")
    assert "info_name" in sig["paramNames"]
    assert "args" in sig["paramNames"]

    # Clone fingerprint check
    import ast

    sample = ast.parse("x = a + 1\ny = x * 2\nz = str(y)\n").body
    fp = fb_structure.ast_fingerprint(sample)
    sample_mod = pathlib.Path("/tmp/test_fb_clone_mod.py")
    sample_mod.write_text(
        "def helper():\n    p = q + 1\n    r = p * 2\n    s = str(r)\n    return s\n",
        encoding="utf-8",
    )
    try:
        assert fb_structure.has_clone(str(sample_mod), "helper", fp, min_stmts=3)
    finally:
        sample_mod.unlink(missing_ok=True)


def test_tasktypes_registry_and_blackbox_gate() -> None:
    assert TaskContract is FeatureContract
    feat = get_task_type_spec("feature")
    bug = get_task_type_spec("bugfix")
    ref = get_task_type_spec("refactor")
    assert (feat.f2p_min, feat.f2p_max, feat.min_mutants_killed) == (4, 8, 3)
    assert (bug.f2p_min, bug.f2p_max, bug.min_mutants_killed) == (2, 6, 0)
    assert (ref.f2p_min, ref.f2p_max, ref.min_mutants_killed) == (3, 8, 3)

    # Disallow private attributes, inspect.getsource, and fb_structure in non-refactor
    bad_priv = "import click\ndef test_priv():\n    c = click.Command('a')\n    assert c._hidden_attr == 1\n"
    res_priv = check_blackbox_tests(bad_priv, task_type="bugfix", package="click")
    assert not res_priv.passed

    bad_src = "import inspect, click\ndef test_src():\n    assert 'def' in inspect.getsource(click.Command)\n"
    res_src = check_blackbox_tests(bad_src, task_type="feature", package="click")
    assert not res_src.passed

    bad_fb = "import fb_structure\ndef test_s():\n    assert True\n"
    assert not check_blackbox_tests(bad_fb, task_type="bugfix", package="click").passed
    assert check_blackbox_tests(bad_fb, task_type="refactor", package="click").passed

    # Existing public package symbols must be permitted when passed via public_api_exports
    good_pub = (
        "import click\n"
        "from click.testing import CliRunner\n"
        "def test_ok():\n"
        "    runner = CliRunner()\n"
        "    click.echo('hi')\n"
        "    assert click.UsageError is not None\n"
    )
    assert check_blackbox_tests(
        good_pub,
        task_type="feature",
        package="click",
        public_api_exports={"CliRunner", "echo", "UsageError", "testing"},
        interface=["aliases"],
    ).passed


def test_leak_gate_and_templates() -> None:
    patch = (
        "diff --git a/src/click/core.py b/src/click/core.py\n"
        "--- a/src/click/core.py\n"
        "+++ b/src/click/core.py\n"
        "@@ -10,3 +10,3 @@\n"
        " def parse_args(ctx, args):\n"
        "-    secret_bug_flag = False\n"
        "+    secret_bug_flag = True\n"
        "     return args\n"
    )
    leaky = (
        "## Summary\nBug in src/click/core.py at line 11 where _internal_helper uses secret_bug_flag.\n"
        "## Environment\nclick 8.5.1\n## Steps to reproduce\nRun cmd.\n"
        "## Expected\nPass.\n## Actual\nFail.\n## Impact\nHigh.\n## Grading Rules\n- Rules.\n"
    )
    res_leak = check_leak_gate(leaky, task_type="bugfix", base_patch=patch)
    assert not res_leak.passed
    assert len(res_leak.violations) >= 3

    clean_bug = (
        "## Summary\nCommand parsing drops empty option list.\n"
        "## Environment\nclick 8.5.1\n"
        "## Steps to reproduce\n1. Invoke a command with no arguments via CliRunner.\n"
        "## Expected\nExit code is 0.\n"
        "## Actual\nRaises UsageError.\n"
        "## Impact\nBreaks zero-arg CLI commands.\n"
        "## Grading Rules\n- Fix in src/click/ only.\n"
    )
    assert check_leak_gate(clean_bug, task_type="bugfix", base_patch=patch).passed
    assert validate_instruction_template(clean_bug, task_type="bugfix").passed

    # Python keywords introduced by mutations (e.g. `pass`, `None`) must not block prose words
    kw_patch = "@@ -1,2 +1,2 @@\n def f():\n-    raise RuntimeError('err')\n+    pass\n"
    assert check_leak_gate(
        clean_bug.replace("Breaks zero-arg CLI commands.", "Cannot pass None without raising."),
        task_type="bugfix",
        base_patch=kw_patch,
    ).passed

    # Business template validation
    biz = (
        "## Context\nSupport CLI teams.\n"
        "## User story\nAs a CLI user I want duration bounds.\n"
        "## Acceptance criteria\n1. Reject negative.\n2. Accept ms.\n3. Reject over max.\n"
        "## Interface\n```python\nclass Duration: ...\n```\n"
        "## Out of scope\nAsync.\n"
        "## Grading Rules\n- Fix in src/click/.\n"
    )
    assert validate_instruction_template(biz, task_type="feature", instruction_style="business").passed


def test_ambiguity_gate_excludes_format_failures_and_refines_once() -> None:
    contract = BLUEPRINTS["constraints"].contract.model_copy(update={"instruction_style": "business"})
    calls = {"n": 0}

    def sample_fn(slot_idx: int, temp: float, c: FeatureContract) -> dict:
        calls["n"] += 1
        # Slot 0 has a persistent formatError (must be excluded from denominator)
        if slot_idx == 0:
            return {"formatError": True, "applied": False, "p2pOk": False, "f2pAllPassed": False}
        # First pass (before refine): only 1 of 2 valid passes -> triggers refine
        if c.title != "Refined":
            return {
                "formatError": False,
                "applied": True,
                "p2pOk": True,
                "f2pAllPassed": slot_idx == 1,
                "failingTests": ["test_ac2"] if slot_idx == 2 else [],
            }
        # After refine: both valid samples pass
        return {"formatError": False, "applied": True, "p2pOk": True, "f2pAllPassed": True, "failingTests": []}

    res = run_ambiguity_gate(
        sample_fn,
        contract,
        refine_fn=lambda c, failing: c.model_copy(update={"title": "Refined"}),
    )
    assert res.refined is True
    assert res.valid == 2
    assert res.passed == 2
    assert res.passed_gate is True


def test_packager_bugfix_dockerfile_fb_structure_and_toml_byte_identity(tmp_path: pathlib.Path) -> None:
    prof = load_profile("click")
    default_toml = render_task_toml("medium", ["python", "click"], extra_metadata={"task_type": "feature", "instruction_style": "technical"}, profile=prof)
    plain_toml = render_task_toml("medium", ["python", "click"], profile=prof)
    assert default_toml == plain_toml
    assert "task_type" not in default_toml

    bug_df = render_bugfix_environment_dockerfile(prof)
    assert "COPY base.patch /tmp/base.patch" in bug_df
    assert "rm -rf .git && git init -q && git add -A" in bug_df
    assert 'commit -qm "Initial import"' in bug_df

    # Refactor package copies tests/fb_structure.py and sets non-default task_type in task.toml
    packager = HarborPackager(profile=prof)
    ref_contract = BLUEPRINTS["constraints"].contract.model_copy(
        update={"slug": "click-ref-demo", "task_id": "click-ref-demo", "task_type": "refactor"}
    )
    ref_bp = TaskBlueprint(
        contract=ref_contract,
        difficulty="medium",
        tags=["python", "click"],
        feature_patch="diff --git a/src/click/core.py b/src/click/core.py\n",
        test_feature_py="import fb_structure\ndef test_ref():\n    assert True\n",
        fail_to_pass=["tests/test_feature.py::test_ref"],
    )
    tdir = packager.write_package(
        tmp_path,
        ref_bp,
        ref_bp.feature_patch,
        ref_bp.test_feature_py,
        ref_bp.fail_to_pass,
        ["tests/test_basic.py"],
        {"tests/test_basic.py": "abc"},
        {"base_commit": prof.base_commit, "p2p_expected_passed": 1},
    )
    assert (tdir / "tests" / "fb_structure.py").is_file()
    assert 'task_type = "refactor"' in (tdir / "task.toml").read_text(encoding="utf-8")


def test_blind_solver_json_edits_and_repair(monkeypatch) -> None:
    from backend.factory.providers import ProviderCallResult
    from backend.factory.synthesizer import BlindDualHeadSynthesizer

    synth = BlindDualHeadSynthesizer()
    bp = BLUEPRINTS["constraints"]

    bad_resp = ProviderCallResult(
        ok=True, provider="gemini", model="gemini-3.8-flash", content='{"edits": []}', cost_usd=0.005, latency_ms=100
    )
    good_resp = ProviderCallResult(
        ok=True,
        provider="gemini",
        model="gemini-3.8-flash",
        content=(
            '{"edits": [{"path": "b/src/click/core.py", '
            '"search": "class Group(Command):", '
            '"replace": "class Group(Command):\\n    pass"}]}'
        ),
        cost_usd=0.007,
        latency_ms=120,
    )
    calls: list[dict] = []

    class FakeReg:
        def call_role(self, role: str, messages: list[dict[str, str]], **kwargs):
            calls.append({"role": role, "messages": messages, **kwargs})
            return bad_resp if len(calls) == 1 else good_resp

    class FakeOra:
        reward = 1.0
        f2p_passed = len(bp.fail_to_pass)
        f2p_total = len(bp.fail_to_pass)
        f2p_results = {n: True for n in bp.fail_to_pass}

    monkeypatch.setattr(synth, "_apply_edit_blocks_in_worktree", lambda *a, **kw: ("diff --git a/x b/x\n", None))
    monkeypatch.setattr(synth.verifier, "evaluate_patch_in_worktree", lambda *a, **kw: FakeOra())

    res = synth.run_blind_solver_sample(
        bp.contract,
        temperature=0.2,
        provider_registry=FakeReg(),
        p2p_files=[],
        p2p_checksums={},
        test_feature_py=bp.test_feature_py,
        fail_to_pass=bp.fail_to_pass,
    )
    assert len(calls) == 2
    assert calls[0]["json_mode"] is True
    assert res["formatError"] is False
    assert res["applied"] is True
    assert res["f2pAllPassed"] is True
    assert res["provider"] == "gemini"
    assert res["costUsd"] == 0.012


def test_synthesize_contract_blind_2x2_cross_pair(monkeypatch) -> None:
    from types import SimpleNamespace
    from backend.factory.synthesizer import BlindDualHeadSynthesizer

    synth = BlindDualHeadSynthesizer()
    bp = BLUEPRINTS["constraints"]

    head_a_patches = ["patch_a1", "patch_a2"]
    head_b_suites = [
        ("tests_b1", ["tests/test_feature.py::test_1", "tests/test_feature.py::test_2", "tests/test_feature.py::test_3", "tests/test_feature.py::test_4"]),
        ("tests_b2", ["tests/test_feature.py::test_1", "tests/test_feature.py::test_2", "tests/test_feature.py::test_3", "tests/test_feature.py::test_4"]),
    ]
    a_calls = iter(head_a_patches)
    b_calls = iter(head_b_suites)

    monkeypatch.setattr(synth, "_build_client", lambda: object())
    monkeypatch.setattr(synth, "_synthesize_head_a", lambda *a, **kw: (next(a_calls), 0))
    monkeypatch.setattr(synth, "_synthesize_head_b", lambda *a, **kw: (*next(b_calls), 0))
    monkeypatch.setattr(
        synth.cartographer,
        "check_upstream_non_existence",
        lambda *a, **kw: SimpleNamespace(passed=True, conflicting_symbols=[]),
    )

    def fake_eval(patch, test_py, nodes, *a, **kw):
        if patch is None:
            return SimpleNamespace(reward=0.0, f2p_passed=0, f2p_total=len(nodes), p2p_ok=True, f2p_results={})
        # (a1, b1) disagrees, (a2, b2) disagrees, but cross-pair (a1, b2) agrees cleanly!
        win = (patch == "patch_a1" and test_py == "tests_b2")
        return SimpleNamespace(
            reward=1.0 if win else 0.75,
            f2p_passed=4 if win else 3,
            f2p_total=4,
            p2p_ok=True,
            f2p_results={n: True for n in nodes},
        )

    monkeypatch.setattr(synth.verifier, "evaluate_patch_in_worktree", fake_eval)

    res = synth.synthesize_contract(bp.contract, demo_mode=False, p2p_files=[], p2p_checksums={})
    assert res.accepted is True
    assert res.fallback_used is False
    assert res.feature_patch == "patch_a1"
    assert res.test_feature_py == "tests_b2"
    assert res.live_rounds[-1].get("crossPair") is True


def test_s11_blind_solver_format_repair_retry_with_edit_blocks(monkeypatch) -> None:
    from backend.factory.providers import ProviderCallResult
    from backend.factory.synthesizer import BlindDualHeadSynthesizer

    synth = BlindDualHeadSynthesizer()
    bp = BLUEPRINTS["constraints"]
    contract = bp.contract.model_copy(update={"instruction_style": "business"})

    no_blocks_resp = ProviderCallResult(
        ok=True,
        provider="gemini",
        model="gemini-3.8-flash",
        content="Here is my explanation of the change without edit blocks.",
        prompt_tokens=1000,
        completion_tokens=100,
        cached_tokens=20,
        cost_usd=0.002,
        latency_ms=80,
    )
    edit_blocks_resp = ProviderCallResult(
        ok=True,
        provider="gemini",
        model="gemini-3.8-flash",
        content=(
            "FILE: src/click/core.py\n"
            "<<<<<<< SEARCH\n"
            "class Group(Command):\n"
            "=======\n"
            "class Group(Command):\n"
            "    pass\n"
            ">>>>>>> REPLACE\n"
        ),
        prompt_tokens=1200,
        completion_tokens=150,
        cached_tokens=30,
        cost_usd=0.003,
        latency_ms=90,
    )
    calls_by_slot: dict[int, list[dict]] = {0: [], 1: [], 2: []}

    class _FakeReg:
        def call_role(self, role: str, messages: list[dict[str, str]], **kwargs):
            # Slot 0 needs format repair; slots 1 & 2 succeed immediately
            if kwargs["temperature"] == 0.2:
                calls_by_slot[0].append(kwargs)
                return no_blocks_resp if len(calls_by_slot[0]) == 1 else edit_blocks_resp
            slot = 1 if kwargs["temperature"] == 0.5 else 2
            calls_by_slot[slot].append(kwargs)
            return edit_blocks_resp

    class _FakeOra:
        reward = 1.0
        f2p_passed = len(bp.fail_to_pass)
        f2p_total = len(bp.fail_to_pass)
        p2p_ok = True
        f2p_results = {n: True for n in bp.fail_to_pass}

    monkeypatch.setattr(synth, "_apply_edit_blocks_in_worktree", lambda *a, **kw: ("diff --git a/x b/x\n", None))
    monkeypatch.setattr(synth.verifier, "evaluate_patch_in_worktree", lambda *a, **kw: _FakeOra())

    reg = _FakeReg()
    amb = run_ambiguity_gate(
        lambda _idx, temp, c: synth.run_blind_solver_sample(
            c,
            temperature=temp,
            provider_registry=reg,
            p2p_files=[],
            p2p_checksums={},
            test_feature_py=bp.test_feature_py,
            fail_to_pass=bp.fail_to_pass,
        ),
        contract,
        max_concurrency=1,
    )
    # Slot 0 used 1 internal format-repair retry (json_mode=False) and was NOT double-retried by run_ambiguity_gate
    assert len(calls_by_slot[0]) == 2
    assert calls_by_slot[0][0]["json_mode"] is True
    assert calls_by_slot[0][1]["json_mode"] is False
    assert amb.valid == 3
    assert amb.passed == 3
    assert amb.passed_gate is True
    assert amb.sample_results[0]["formatRepairUsed"] is True
    assert amb.sample_results[0]["promptTokens"] == 2200
    assert amb.sample_results[0]["completionTokens"] == 250
    assert amb.sample_results[0]["cachedTokens"] == 50
