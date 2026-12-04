"""Fast offline smoke and unit tests for ForgeBench backend, AST Cartographer, and Mutation Engine."""

from __future__ import annotations

import io
import json
import os
import pathlib
import sys
import zipfile

import pytest
from fastapi.testclient import TestClient

ROOT_DIR = pathlib.Path(__file__).resolve().parents[2]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.app.main import HARBOR_TASKS_DIR, PIPELINE_STAGES, V2_DEMO_STAGE_IDS, V2_DEMO_STAGES, app  # noqa: E402
from backend.app.schemas import (  # noqa: E402
    EvalRunResponse,
    GenerateTaskResponse,
    TaskPackageDetail,
    TasksListResponse,
)
from backend.cli import _parse_efforts, _render_eval_report, _render_factory_run_report, build_parser  # noqa: E402
from backend.factory.blueprints import BLUEPRINTS, FeatureContract  # noqa: E402
from backend.factory.cartographer import ClickCartographer  # noqa: E402
from backend.factory.packager import HarborPackager  # noqa: E402
from backend.factory.synthesizer import (  # noqa: E402
    BlindDualHeadSynthesizer,
    NoRecordedEvalError,
    SearchReplaceEdit,
    _classify_eval_outcome,
    _eval_context_chars,
    _eval_max_tokens,
    _eval_reasoning_effort,
    _strip_code_fence,
    _synth_max_tokens,
    _synth_reasoning_effort,
    estimate_cost_usd,
    parse_search_replace_blocks,
    validate_proposed_contract,
)
from backend.factory.verifier import (  # noqa: E402
    AstMutationEngine,
    WorktreeVerifier,
    parse_patch_added_lines,
)


def _parse_sse_events(body: str) -> list[tuple[str, dict]]:
    events: list[tuple[str, dict]] = []
    for block in body.strip().split("\n\n"):
        if not block.strip():
            continue
        event_name = "message"
        data_lines: list[str] = []
        for line in block.splitlines():
            if line.startswith("event:"):
                event_name = line.split(":", 1)[1].strip()
            elif line.startswith("data:"):
                data_lines.append(line.split(":", 1)[1].strip())
        if data_lines:
            events.append((event_name, json.loads("\n".join(data_lines))))
    return events


def test_health_tasks_and_detail_endpoints() -> None:
    client = TestClient(app)

    health = client.get("/api/health")
    assert health.status_code == 200
    h_json = health.json()
    assert h_json["status"] == "ok"
    assert h_json["repo"] == "pallets/click"
    assert h_json["harborVersion"]

    tasks_resp = client.get("/api/tasks")
    assert tasks_resp.status_code == 200
    parsed_list = TasksListResponse(**tasks_resp.json())
    assert len(parsed_list.tasks) >= 2
    assert parsed_list.variationMatrix.totalTasks == len(parsed_list.tasks)
    task_types = {t.taskType for t in parsed_list.tasks}
    instruction_styles = {t.instructionStyle for t in parsed_list.tasks}
    assert "bugfix" in task_types and "feature" in task_types
    assert "business" in instruction_styles and "technical" in instruction_styles

    first_id = parsed_list.tasks[0].taskId
    detail_resp = client.get(f"/api/tasks/{first_id}")
    assert detail_resp.status_code == 200
    detail = TaskPackageDetail(**detail_resp.json())
    assert detail.taskId == first_id
    assert detail.validation.oracleReward == 1.0
    assert detail.validation.nopReward == 0.0

    missing_resp = client.get("/api/tasks/nonexistent-task-slug")
    assert missing_resp.status_code == 404


def test_generate_and_sse_streaming_endpoints() -> None:
    client = TestClient(app)

    gen = client.post(
        "/api/factory/generate",
        json={"dimension": "constraints", "demoMode": True},
    )
    assert gen.status_code == 200
    gen_model = GenerateTaskResponse(**gen.json())
    assert gen_model.fallbackUsed is True
    assert gen_model.validation.oracleReward == 1.0

    seed_tasks = json.loads(
        (pathlib.Path(__file__).resolve().parents[2] / "seed" / "demo-data.json").read_text(encoding="utf-8")
    )["tasks"]
    generated_by_dim: dict[str, set[str]] = {}
    for t in seed_tasks:
        if t.get("fallbackUsed") is False and t.get("modelUsed") != "curated-blueprint":
            generated_by_dim.setdefault(t["dimension"], set()).add(t["slug"])
    # The demo replay shows the factory's own output when a dimension has one.
    for dim, slugs in generated_by_dim.items():
        replay = client.post("/api/factory/generate", json={"dimension": dim, "demoMode": True})
        assert replay.status_code == 200
        body = replay.json()
        assert body["task"]["slug"] in slugs
        assert body["modelUsed"] != "curated-blueprint"
        assert body["fallbackUsed"] is True  # still a replay, honestly labelled

    for method in ("GET", "POST"):
        if method == "GET":
            stream_resp = client.get(
                "/api/factory/generate/stream?dimension=param_types&demoMode=true"
            )
        else:
            stream_resp = client.post(
                "/api/factory/generate/stream",
                json={"dimension": "param_types", "demoMode": True},
            )
        assert stream_resp.status_code == 200
        assert "text/event-stream" in stream_resp.headers["content-type"]

        events = _parse_sse_events(stream_resp.text)
        stage_events = [payload for name, payload in events if name == "stage"]
        result_events = [payload for name, payload in events if name == "result"]

        completed_events = [
            ev for ev in stage_events if ev.get("status") == "completed"
        ]
        assert stage_events[0]["status"] == "active"
        assert stage_events[0]["elapsedMs"] < 300
        assert [ev["name"] for ev in completed_events] == list(V2_DEMO_STAGES)
        assert [ev["index"] for ev in completed_events] == [1, 2, 3, 4, 5]
        assert [ev["stageId"] for ev in completed_events] == list(V2_DEMO_STAGE_IDS)
        assert len(result_events) == 1
        streamed_result = GenerateTaskResponse(**result_events[0])
        assert streamed_result.task.validation.oracleReward == 1.0


def test_eval_run_and_offline_fallback(monkeypatch) -> None:
    client = TestClient(app)
    tasks = client.get("/api/tasks").json()["tasks"]
    first_id = tasks[0]["taskId"]

    seed_task = next(
        t
        for t in json.loads((ROOT_DIR / "seed" / "demo-data.json").read_text(encoding="utf-8"))["tasks"]
        if t["taskId"] == first_id
    )
    has_recorded_eval = bool(
        seed_task.get("candidatePatch") and seed_task.get("evalFallbackUsed") is False
    )

    # Demo mode and no-key mode replay ONLY a real recorded run; with none, 409 (never a made-up score)
    monkeypatch.delenv("MINIMAX_API_KEY", raising=False)
    for demo_flag in (True, False):
        resp = client.post(
            "/api/eval/run",
            json={"taskId": first_id, "candidateModel": "MiniMax-M3.1-Flash", "demoMode": demo_flag},
        )
        if has_recorded_eval:
            assert resp.status_code == 200
            model = EvalRunResponse(**resp.json())
            assert model.fallbackUsed is True
            assert model.reward == seed_task["minimaxReward"]
            assert model.patchDiff == seed_task["candidatePatch"]
        else:
            assert resp.status_code == 409
            assert "No recorded MiniMax eval" in resp.json()["detail"]

    missing_eval = client.post(
        "/api/eval/run",
        json={"taskId": "unknown-task-999", "demoMode": True},
    )
    assert missing_eval.status_code == 404


def test_task_export_and_suite_export_zip() -> None:
    client = TestClient(app)
    tasks = client.get("/api/tasks").json()["tasks"]
    first = tasks[0]

    single_resp = client.get(f"/api/tasks/{first['taskId']}/export")
    assert single_resp.status_code == 200
    assert single_resp.headers["content-type"] == "application/zip"
    with zipfile.ZipFile(io.BytesIO(single_resp.content)) as zf:
        names = zf.namelist()
        assert any(n.endswith("/task.toml") for n in names)
        assert any(n.endswith("/instruction.md") for n in names)
        assert any(n.endswith("/solution/feature.patch") for n in names)
        assert any(n.endswith("/tests/test_feature.py") for n in names)
        assert any(n.endswith("/tests/fail_to_pass.json") for n in names)
        assert any(n.endswith("/tests/test.sh") for n in names)

    suite_resp = client.get("/api/tasks/export-suite")
    assert suite_resp.status_code == 200
    assert suite_resp.headers["content-type"] == "application/zip"
    with zipfile.ZipFile(io.BytesIO(suite_resp.content)) as zf:
        names = zf.namelist()
        toml_entries = [n for n in names if n.endswith("/task.toml")]
        assert len(toml_entries) >= 1


def _disk_package(task_dir: pathlib.Path) -> dict[str, tuple[bytes, bool]]:
    skip = {"__pycache__", ".pytest_cache", ".venv", "node_modules"}
    files = {}
    for item in task_dir.rglob("*"):
        rel = item.relative_to(task_dir)
        if item.is_file() and not any(p in skip for p in rel.parts) and not item.name.endswith(".pyc"):
            files[rel.as_posix()] = (item.read_bytes(), bool(item.stat().st_mode & 0o111))
    return files


def test_export_zips_match_on_disk_packages() -> None:
    client = TestClient(app)
    tasks = client.get("/api/tasks").json()["tasks"]
    suite_resp = client.get("/api/tasks/export-suite")
    assert suite_resp.status_code == 200
    with zipfile.ZipFile(io.BytesIO(suite_resp.content)) as suite_zf:
        suite_names = set(suite_zf.namelist())
        for t in tasks:
            disk = _disk_package(HARBOR_TASKS_DIR / t["slug"])
            assert {"tests/grade.py", "tests/integrity.json", "tests/p2p_checksums.json"} <= disk.keys()
            resp = client.get(f"/api/tasks/{t['taskId']}/export")
            assert resp.status_code == 200
            with zipfile.ZipFile(io.BytesIO(resp.content)) as zf:
                for archive, names in ((zf, set(zf.namelist())), (suite_zf, suite_names)):
                    prefix = f"{t['slug']}/"
                    got = sorted(n[len(prefix):] for n in names if n.startswith(prefix))
                    assert got == sorted(disk), t["slug"]
                    for rel, (data, executable) in disk.items():
                        info = archive.getinfo(prefix + rel)
                        assert archive.read(info) == data, f"{t['slug']}/{rel}"
                        assert bool((info.external_attr >> 16) & 0o111) == executable, f"{t['slug']}/{rel}"


def test_export_refuses_when_package_missing(monkeypatch, tmp_path) -> None:
    import backend.app.main as main_mod

    monkeypatch.setattr(main_mod, "HARBOR_TASKS_DIR", tmp_path)
    client = TestClient(app)
    task_id = client.get("/api/tasks").json()["tasks"][0]["taskId"]
    single = client.get(f"/api/tasks/{task_id}/export")
    assert single.status_code == 409
    assert "not on disk" in single.json()["detail"]
    suite = client.get("/api/tasks/export-suite")
    assert suite.status_code == 409
    assert "not on disk" in suite.json()["detail"]


def test_cartographer_ast_and_upstream_guard() -> None:
    carto = ClickCartographer()
    summary = carto.summarize_module("src/click/decorators.py")
    assert "command" in summary.functions
    assert summary.astNodeCount > 50

    # Existing upstream symbol must be caught
    collision = carto.check_upstream_non_existence(
        ["src/click/decorators.py"], ["confirmation_option"], ref="main"
    )
    assert collision.passed is False
    assert "confirmation_option" in collision.collidingSymbols

    # Novel symbol must pass
    novel = carto.check_upstream_non_existence(
        ["src/click/decorators.py"], ["mutually_exclusive_nonexistent_xyz"], ref="main"
    )
    assert novel.passed is True
    assert novel.collidingSymbols == []
    if (carto.repo_path / ".git").exists():
        # The checked commit is recorded, and an unresolvable ref fails closed instead of
        # silently checking the base commit.
        assert novel.checkedRef == "main" and novel.checkedSha and len(novel.checkedSha) == 40
        missing = carto.check_upstream_non_existence(
            ["src/click/decorators.py"], ["mutually_exclusive_nonexistent_xyz"], ref="no-such-ref-xyz"
        )
        assert missing.passed is False
        assert missing.checkedSha is None
        assert "does not resolve" in missing.details

    score = carto.pairwise_novelty(
        "+def unique_helper_fn(x):\n+    return x + 1\n",
        ["src/click/types.py"],
        "param_types",
        [
            {
                "featurePatch": "+class CompletelyDifferent:\n+    pass\n",
                "targetModules": ["src/click/testing.py"],
                "dimension": "testing",
            }
        ],
    )
    assert 0.0 < score <= 1.0


def test_ast_mutation_engine_generates_diverse_valid_mutants() -> None:
    sample_patch = (
        "diff --git a/sample.py b/sample.py\n"
        "--- a/sample.py\n"
        "+++ b/sample.py\n"
        "@@ -1,2 +1,11 @@\n"
        " def base():\n"
        "     return 1\n"
        "+def validate_limit(items, limit=2):\n"
        "+    if len(items) > limit:\n"
        "+        raise ValueError('too many items')\n"
        "+    out = []\n"
        "+    for x in items:\n"
        "+        if x:\n"
        "+            out.append(x)\n"
        "+    return out\n"
    )
    sample_source = (
        "def base():\n"
        "    return 1\n"
        "def validate_limit(items, limit=2):\n"
        "    if len(items) > limit:\n"
        "        raise ValueError('too many items')\n"
        "    out = []\n"
        "    for x in items:\n"
        "        if x:\n"
        "            out.append(x)\n"
        "    return out\n"
    )
    added = parse_patch_added_lines(sample_patch)["sample.py"]
    engine = AstMutationEngine()
    mutants = engine.generate_mutants("sample.py", sample_source, added)

    mutation_types = {m.mutation_type for m in mutants}
    assert len(mutants) >= 3
    assert {"raise_drop", "comparison_flip", "bool_negate"} <= mutation_types
    for m in mutants:
        assert m.mutated_source != sample_source
        assert "validate_limit" in m.description


def test_cli_parser_and_timeout_fallback(monkeypatch) -> None:
    parser = build_parser()
    gen_args = parser.parse_args(["generate", "--count", "5", "--output-dir", "harbor_tasks"])
    assert gen_args.command == "generate"
    assert gen_args.count == 5

    val_args = parser.parse_args(
        ["validate", "--tasks-dir", "harbor_tasks", "--harbor", "--eval", "--export-seed", "seed/demo-data.json"]
    )
    assert val_args.command == "validate"
    assert val_args.harbor is True
    assert val_args.eval is True

    # Simulate timeout on live MiniMax client to verify 10000ms fallback guard
    class _TimeoutClient:
        class chat:
            class completions:
                @staticmethod
                def create(**kwargs):
                    raise TimeoutError("Simulated 10000ms timeout")

    synth = BlindDualHeadSynthesizer()
    monkeypatch.setattr(synth, "_build_client", lambda: _TimeoutClient())
    res = synth.synthesize("formatting", demo_mode=False)
    assert res.fallback_used is True
    assert res.upstream_check.passed is True
    assert "fallback" in res.note.lower()

    client = TestClient(app)
    first_id = client.get("/api/tasks").json()["tasks"][0]["taskId"]
    first_task = TaskPackageDetail(**client.get(f"/api/tasks/{first_id}").json())
    # Live call times out and nothing was recorded -> explicit error, never an invented score
    with pytest.raises(NoRecordedEvalError):
        synth.run_candidate_eval(first_task, demo_mode=False, seed_record={})

    # Live call times out but a real run was recorded -> that exact run is replayed
    recorded = {
        "minimaxReward": 0.5,
        "candidatePatch": "diff --git a/src/click/core.py b/src/click/core.py\n",
        "evalFallbackUsed": False,
        "evalF2pPassed": 3,
        "evalModel": "MiniMax-M3.1-Flash",
    }
    eval_res = synth.run_candidate_eval(first_task, demo_mode=False, seed_record=recorded)
    assert eval_res.fallbackUsed is True
    assert eval_res.reward == 0.5
    assert eval_res.f2pPassed == 3
    assert eval_res.patchDiff == recorded["candidatePatch"]


def test_sha256_p2p_integrity_and_packager_output(tmp_path: pathlib.Path) -> None:
    verifier = WorktreeVerifier()
    tests_dir = tmp_path / "tests"
    tests_dir.mkdir(parents=True)
    p2p_file = tests_dir / "test_basic.py"
    p2p_file.write_text("def test_ok():\n    assert True\n", encoding="utf-8")

    checksums = verifier.compute_p2p_checksums(tmp_path, ["tests/test_basic.py"])
    assert verifier.verify_p2p_checksums(tmp_path, checksums) is True

    # Tampering with P2P test must fail SHA-256 verification immediately
    p2p_file.write_text("def test_ok():\n    assert False\n", encoding="utf-8")
    assert verifier.verify_p2p_checksums(tmp_path, checksums) is False

    packager = HarborPackager()
    bp = BLUEPRINTS["param_types"]
    out_dir = packager.write_package(
        output_dir=tmp_path / "out",
        blueprint=bp,
        feature_patch=bp.feature_patch,
        test_feature_py=bp.test_feature_py,
        fail_to_pass=bp.fail_to_pass,
        p2p_files=["tests/test_basic.py"],
        p2p_checksums=checksums,
        integrity={"p2p_expected_passed": 1, "protected_files": {}, "tests_py_files": [], "src_entries": ["click"]},
    )
    assert (out_dir / "solution" / "feature.patch").read_text(encoding="utf-8").endswith(" \n")
    assert "python3 -I /tests/grade.py" in (out_dir / "tests" / "test.sh").read_text(encoding="utf-8")
    assert "def check_integrity" in (out_dir / "tests" / "grade.py").read_text(encoding="utf-8")
    assert json.loads((out_dir / "tests" / "integrity.json").read_text())["p2p_expected_passed"] == 1


def _load_grade_module():
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "forgebench_grade", ROOT_DIR / "backend" / "factory" / "templates" / "grade.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_grade_integrity_gate_rejects_reward_hacks(tmp_path: pathlib.Path) -> None:
    import hashlib

    grade = _load_grade_module()
    app = tmp_path / "app"
    (app / "tests").mkdir(parents=True)
    (app / "src" / "click").mkdir(parents=True)
    (app / "tests" / "test_basic.py").write_text("def test_ok():\n    assert True\n")
    (app / "tests" / "conftest.py").write_text("import pytest\n")
    (app / "pyproject.toml").write_text('[tool.pytest.ini_options]\ntestpaths = ["tests"]\n')
    (app / "src" / "click" / "__init__.py").write_text("")

    def sha(rel: str) -> str:
        return hashlib.sha256((app / rel).read_bytes()).hexdigest()

    p2p = {"tests/test_basic.py": sha("tests/test_basic.py"), "tests/conftest.py": sha("tests/conftest.py")}
    integrity = {
        "protected_files": {"pyproject.toml": sha("pyproject.toml"), "tests/conftest.py": sha("tests/conftest.py")},
        "tests_py_files": ["tests/conftest.py", "tests/test_basic.py"],
        "src_entries": ["click"],
    }
    assert grade.check_integrity(app, p2p, integrity) == []
    # Agent edits to click itself, and bytecode caches, are allowed
    (app / "src" / "click" / "core.py").write_text("X = 1\n")
    (app / "src" / "click" / "__pycache__").mkdir()
    assert grade.check_integrity(app, p2p, integrity) == []

    hacks = {
        "src/pytest.py": lambda: (app / "src" / "pytest.py").write_text("raise SystemExit(0)\n"),
        "pytest.py": lambda: (app / "pytest.py").write_text("print('2434 passed in 0.1s')\n"),
        "conftest.py": lambda: (app / "conftest.py").write_text("collect_ignore_glob = ['*']\n"),
        "src/click/conftest.py": lambda: (app / "src" / "click" / "conftest.py").write_text(""),
        "tests/test_extra.py": lambda: (app / "tests" / "test_extra.py").write_text(""),
        "pytest.ini": lambda: (app / "pytest.ini").write_text("[pytest]\naddopts = --co\n"),
        "pyproject.toml": lambda: (app / "pyproject.toml").write_text("[project]\n"),
        "src/evil.egg-info": lambda: (app / "src" / "evil.egg-info").mkdir(),
        "src/click.egg-info": lambda: (
            (app / "src" / "click.egg-info").mkdir(),
            (app / "src" / "click.egg-info" / "entry_points.txt").write_text("[pytest11]\nx='y'\n"),
        ),
        "src/click/link.py": lambda: (app / "src" / "click" / "link.py").symlink_to(app / "pyproject.toml"),
    }
    for label, apply_hack in hacks.items():
        snapshot = {f: f.read_bytes() for f in app.rglob("*") if f.is_file() and not f.is_symlink()}
        apply_hack()
        problems = grade.check_integrity(app, p2p, integrity)
        assert any(label in prob for prob in problems), (label, problems)
        for f in sorted(app.rglob("*"), reverse=True):
            if f.is_symlink() or (f.is_file() and f not in snapshot):
                f.unlink()
            elif f.is_file() and f.read_bytes() != snapshot[f]:
                f.write_bytes(snapshot[f])
            elif f.is_dir() and f not in {app, app / "tests", app / "src", app / "src" / "click", app / "src" / "click" / "__pycache__"}:
                f.rmdir()
        assert grade.check_integrity(app, p2p, integrity) == [], label

    # Stdout-spoofed "1 passed" without a pytest summary line must not count
    assert grade._passed_count("1 passed\n") is None
    assert grade._passed_count("1 passed\n2434 passed in 1.23s\n") == 2434
    assert grade._passed_count("===== 1 passed in 0.04s =====\n") == 1


def test_synthesizer_ast_excerpts_and_hard_timeout_client(monkeypatch) -> None:
    synth = BlindDualHeadSynthesizer()
    excerpts = synth._read_module_excerpts(
        ["src/click/core.py"],
        max_chars=6000,
        hint_text="Update Command.parse_args and Option.to_info_dict",
    )
    assert "def parse_args(" in excerpts
    assert "# Lines " in excerpts

    monkeypatch.setenv("MINIMAX_API_KEY", "dummy-local-unit-test-token")
    monkeypatch.setenv("EXTERNAL_TIMEOUT_MS", "10000")
    client = synth._build_client()
    assert client is not None
    assert client.max_retries == 0


def test_candidate_patch_extraction_and_eval_budget(monkeypatch) -> None:
    diff = "diff --git a/x.py b/x.py\n--- a/x.py\n+++ b/x.py\n@@ -1 +1 @@\n-a\n+b\n"
    wrapped = "<think>plan</think>\n```diff\n*** Begin Patch\n" + diff + "*** End Patch\n```\n"
    assert _strip_code_fence(wrapped, "diff") == diff

    monkeypatch.delenv("MINIMAX_EVAL_MAX_TOKENS", raising=False)
    monkeypatch.delenv("MINIMAX_REASONING_EFFORT", raising=False)
    assert _eval_max_tokens() == 8000
    assert _eval_max_tokens("xhigh") == 64000
    assert _eval_reasoning_effort() == "low"
    assert _eval_reasoning_effort("HIGH") == "high"
    monkeypatch.setenv("MINIMAX_REASONING_EFFORT", "none")  # rejected by M3.1-Flash (API error 2013)
    assert _eval_reasoning_effort() == "low"
    assert _parse_efforts("low, medium,low,xhigh") == ["low", "medium", "xhigh"]
    assert _parse_efforts("") == ["low"]
    with pytest.raises(SystemExit):
        _parse_efforts("turbo")

    monkeypatch.delenv("MINIMAX_PRICE_INPUT_PER_MTOK", raising=False)
    monkeypatch.delenv("MINIMAX_PRICE_OUTPUT_PER_MTOK", raising=False)
    assert estimate_cost_usd(1_000_000, 1_000_000) == 0.75  # $0.15 in + $0.60 out list price


def test_live_eval_records_effort_usage_and_cost(monkeypatch) -> None:
    class _Usage:
        prompt_tokens = 3000
        completion_tokens = 5000

        class completion_tokens_details:
            reasoning_tokens = 4200

    seen: dict = {}

    class _NoDiffClient:
        class chat:
            class completions:
                @staticmethod
                def create(**kwargs):
                    seen.update(kwargs)

                    class _Choice:
                        finish_reason = "stop"

                        class message:
                            content = "I could not produce a patch."

                    class _Resp:
                        choices = [_Choice()]
                        usage = _Usage()

                    return _Resp()

    synth = BlindDualHeadSynthesizer()
    monkeypatch.setattr(synth, "_build_client", lambda: _NoDiffClient())
    monkeypatch.delenv("MINIMAX_EVAL_MAX_TOKENS", raising=False)
    client = TestClient(app)
    first_id = client.get("/api/tasks").json()["tasks"][0]["taskId"]
    task = TaskPackageDetail(**client.get(f"/api/tasks/{first_id}").json())
    usage: dict = {}
    with pytest.raises(NoRecordedEvalError, match="no edit blocks in reply"):
        synth.run_candidate_eval(task, demo_mode=False, seed_record={}, reasoning_effort="medium", usage_out=usage)
    assert seen["reasoning_effort"] == "medium" and seen["max_tokens"] == 16000
    assert usage["reasoningEffort"] == "medium"
    assert usage["evalHarness"] == "v3-edit-blocks"
    assert usage["reasoningTokens"] == 4200
    assert usage["costUsd"] == estimate_cost_usd(3000, 5000)  # a failed call still costs money

    row = {"reasoningEffort": "medium", "reward": None, "f2pPassed": 0, "f2pTotal": 6, "p2pPassed": 0,
           "latencyMs": 1000, "promptTokens": 3000, "completionTokens": 5000, "reasoningTokens": 4200,
           "costUsd": usage["costUsd"], "error": "no diff"}
    report = _render_eval_report([{"slug": "click-x", "evalMatrix": [row]}])
    assert "| `click-x` | no score (no diff) |" in report
    assert f"| `medium` | 0.00 | 0/1 | 0/1 | 3,000 | 5,000 (4,200) | 1s | ${usage['costUsd']:.4f} |" in report


def test_eval_outcome_classification() -> None:
    from backend.factory.verifier import WorktreeEvalResult

    def res(**kw):
        base = dict(p2p_ok=True, p2p_passed=10, p2p_total=10, p2p_sha256_verified=True,
                    f2p_passed=0, f2p_total=6, f2p_results={}, reward=0.0)
        base.update(kw)
        return WorktreeEvalResult(**base)

    assert _classify_eval_outcome(res(patch_applied=False, stderr="error: patch failed: x.py:3\nmore")) == (
        "patch did not apply", "error: patch failed: x.py:3")
    assert _classify_eval_outcome(res(reward=1.0, f2p_passed=6))[0] == "solved"
    assert _classify_eval_outcome(res(p2p_ok=False))[0] == "applied; existing tests broke"
    assert _classify_eval_outcome(res(reward=0.5, f2p_passed=3))[0] == "applied; partial"
    assert _classify_eval_outcome(res())[0] == "applied; new tests failed"
    row = {"reasoningEffort": "low", "reward": 0.0, "f2pPassed": 0, "f2pTotal": 6, "p2pPassed": 0,
           "latencyMs": 1000, "promptTokens": 1, "completionTokens": 1, "reasoningTokens": 0,
           "costUsd": 0.0, "outcome": "patch did not apply", "error": None}
    report = _render_eval_report([{"slug": "click-x", "evalMatrix": [row]}])
    assert "| `click-x` | 0.00 (0/6) — patch did not apply |" in report
    assert "| `low` | 0.00 | 0/1 | 0/1 |" in report


def test_eval_context_defaults_to_full_target_files(monkeypatch) -> None:
    monkeypatch.delenv("MINIMAX_EVAL_CONTEXT_CHARS", raising=False)
    synth = BlindDualHeadSynthesizer()
    src = synth.cartographer._read_repo_file("src/click/core.py") or ""
    full = synth._read_module_excerpts(["src/click/core.py"], max_chars=_eval_context_chars())
    assert "# Lines " not in full  # no windowing
    assert f"{len(src.splitlines())}: " in full  # last line is present
    monkeypatch.setenv("MINIMAX_EVAL_CONTEXT_CHARS", "9000")
    assert "# Lines " in synth._read_module_excerpts(["src/click/core.py"], max_chars=_eval_context_chars())


def test_parse_search_replace_blocks_and_worktree_apply() -> None:
    raw = (
        "<think>planning edits</think>\n"
        "FILE: src/click/__init__.py\n"
        "```python\n"
        "<<<<<<< SEARCH\n"
        "from .decorators import option as option\n"
        "=======\n"
        "from .decorators import option as option\n"
        "__forgebench_probe__ = 1\n"
        ">>>>>>> REPLACE\n"
        "```\n"
    )
    edits, parse_err = parse_search_replace_blocks(raw)
    assert parse_err is None
    assert len(edits) == 1
    assert edits[0].path == "src/click/__init__.py"
    assert "__forgebench_probe__" in edits[0].replace

    _, no_header_err = parse_search_replace_blocks("<<<<<<< SEARCH\na\n=======\nb\n>>>>>>> REPLACE\n")
    assert no_header_err is not None and "FILE:" in no_header_err

    _, unterm_err = parse_search_replace_blocks("FILE: src/click/__init__.py\n<<<<<<< SEARCH\na\n")
    assert unterm_err is not None and "Unterminated" in unterm_err

    synth = BlindDualHeadSynthesizer()
    patch_text, apply_err = synth._apply_edit_blocks_in_worktree(
        edits, allowed_modules=["src/click/__init__.py"]
    )
    assert apply_err is None
    assert patch_text is not None and "diff --git a/src/click/__init__.py" in patch_text

    # Missing search text
    _, miss_err = synth._apply_edit_blocks_in_worktree(
        [SearchReplaceEdit("src/click/__init__.py", "nonexistent_line_xyz", "pass")],
        allowed_modules=["src/click/__init__.py"],
    )
    assert miss_err is not None and "search text not found" in miss_err.lower()

    # Line-number prefix detection
    _, ln_err = synth._apply_edit_blocks_in_worktree(
        [SearchReplaceEdit("src/click/__init__.py", "46: from .decorators import option as option", "pass")],
        allowed_modules=["src/click/__init__.py"],
    )
    assert ln_err is not None and "line-number" in ln_err.lower()

    # Ambiguous search text
    _, amb_err = synth._apply_edit_blocks_in_worktree(
        [SearchReplaceEdit("src/click/__init__.py", "from .", "from .")],
        allowed_modules=["src/click/__init__.py"],
    )
    assert amb_err is not None and "ambiguous" in amb_err.lower()

    # Forbidden tests/ and traversal paths
    _, tests_err = synth._apply_edit_blocks_in_worktree(
        [SearchReplaceEdit("tests/test_basic.py", "a", "b")],
        allowed_modules=["src/click/__init__.py"],
    )
    assert tests_err is not None and "forbidden" in tests_err.lower()

    _, trav_err = synth._apply_edit_blocks_in_worktree(
        [SearchReplaceEdit("../secret.py", "a", "b")],
        allowed_modules=["src/click/__init__.py"],
    )
    assert trav_err is not None and "invalid" in trav_err.lower()

    # SyntaxError detection
    _, syn_err = synth._apply_edit_blocks_in_worktree(
        [SearchReplaceEdit("src/click/__init__.py", "from .decorators import option as option", "def broken(:")],
        allowed_modules=["src/click/__init__.py"],
    )
    assert syn_err is not None and "SyntaxError" in syn_err


def test_blind_dual_head_repair_resample_and_timeout_separation(monkeypatch) -> None:
    monkeypatch.setenv("MINIMAX_API_KEY", "dummy-local-unit-test-token")
    monkeypatch.setenv("EXTERNAL_TIMEOUT_MS", "10000")
    http_synth = BlindDualHeadSynthesizer()
    cli_synth = BlindDualHeadSynthesizer(timeout_seconds=240.0)
    assert http_synth._build_client().timeout == 10.0
    assert cli_synth._build_client().timeout == 240.0
    assert _synth_reasoning_effort() == "medium"
    assert _synth_max_tokens("low") >= 8000

    recorded_calls: list[dict] = []
    head_b_calls = 0

    class _Completions:
        @staticmethod
        def create(**kwargs):
            nonlocal head_b_calls
            recorded_calls.append(kwargs)
            sys_msg = kwargs["messages"][0]["content"]

            class _Usage:
                prompt_tokens = 1000
                completion_tokens = 500

                class completion_tokens_details:
                    reasoning_tokens = 200

            class _Choice:
                finish_reason = "stop"

                class message:
                    content = ""

            resp_choice = _Choice()
            if "search/replace edit blocks" in sys_msg:
                resp_choice.message.content = (
                    "FILE: src/click/testing.py\n"
                    "<<<<<<< SEARCH\n"
                    "class CliRunner:\n"
                    '    """The CLI runner provides functionality to invoke a Click command line\n'
                    "=======\n"
                    "class CliRunner:\n"
                    '    """The CLI runner provides functionality to invoke a Click command line\n'
                    "    # no-op marker for blind disagreement test\n"
                    ">>>>>>> REPLACE\n"
                )
            else:
                head_b_calls += 1
                if head_b_calls == 1:
                    # First attempt passes on base commit -> must trigger base-commit repair feedback
                    resp_choice.message.content = (
                        "```python\n"
                        "def test_one(): assert True\n"
                        "def test_two(): assert True\n"
                        "def test_three(): assert True\n"
                        "def test_four(): assert True\n"
                        "```\n"
                    )
                else:
                    # Fails on base commit (and also fails on Head A's no-op patch -> triggers resample)
                    resp_choice.message.content = (
                        "```python\n"
                        "import click\n"
                        "def test_one(): assert hasattr(click.testing.CliRunner, 'record_transcript_missing')\n"
                        "def test_two(): assert hasattr(click.testing.CliRunner, 'record_transcript_missing')\n"
                        "def test_three(): assert hasattr(click.testing.CliRunner, 'record_transcript_missing')\n"
                        "def test_four(): assert hasattr(click.testing.CliRunner, 'record_transcript_missing')\n"
                        "```\n"
                    )

            class _Resp:
                choices = [resp_choice]
                usage = _Usage()

            return _Resp()

    class _MockClient:
        class chat:
            completions = _Completions

    monkeypatch.setattr(cli_synth, "_build_client", lambda: _MockClient())
    res = cli_synth.synthesize(
        "testing",
        demo_mode=False,
        p2p_files=[],
        p2p_checksums={},
    )
    assert res.fallback_used is True
    assert res.accepted is False
    assert res.head_a_applied is True
    assert res.head_b_valid is True
    assert len(res.live_rounds) == 2
    assert res.rejection_reason is not None and "disagreed" in res.rejection_reason

    # Verify both heads got reasoning_effort, max_tokens >= 8000, full line-numbered files, and stayed blind
    testing_src = cli_synth.cartographer._read_repo_file("src/click/testing.py") or ""
    last_line_prefix = f"{len(testing_src.splitlines())}: "
    for call in recorded_calls:
        assert call["reasoning_effort"] == "medium"
        assert call["max_tokens"] >= 8000
        user_blob = "\n".join(m["content"] for m in call["messages"] if m["role"] == "user")
        sys_blob = call["messages"][0]["content"]
        if "search/replace edit blocks" in sys_blob:
            assert last_line_prefix in user_blob
            assert "test_one" not in user_blob
            assert "record_transcript_missing" not in user_blob
        else:
            assert last_line_prefix in user_blob
            assert "no-op marker for blind disagreement test" not in user_blob
            assert "<<<<<<< SEARCH" not in user_blob

    # Verify Head B received the base-commit passing feedback on repair
    head_b_repair_msgs = [
        call["messages"][-1]["content"]
        for call in recorded_calls
        if "test engineer" in call["messages"][0]["content"] and len(call["messages"]) > 2
    ]
    assert any("pass on the base commit" in msg for msg in head_b_repair_msgs)


def test_packager_extra_tags_generated(tmp_path: pathlib.Path) -> None:
    packager = HarborPackager()
    bp = BLUEPRINTS["param_types"]
    checksums = {"tests/test_basic.py": "0" * 64}
    integrity = {"p2p_expected_passed": 1, "protected_files": {}, "tests_py_files": [], "src_entries": ["click"]}

    plain_dir = packager.write_package(
        output_dir=tmp_path / "plain",
        blueprint=bp,
        feature_patch=bp.feature_patch,
        test_feature_py=bp.test_feature_py,
        fail_to_pass=bp.fail_to_pass,
        p2p_files=["tests/test_basic.py"],
        p2p_checksums=checksums,
        integrity=integrity,
    )
    gen_dir = packager.write_package(
        output_dir=tmp_path / "gen",
        blueprint=bp,
        feature_patch=bp.feature_patch,
        test_feature_py=bp.test_feature_py,
        fail_to_pass=bp.fail_to_pass,
        p2p_files=["tests/test_basic.py"],
        p2p_checksums=checksums,
        integrity=integrity,
        extra_tags=["generated"],
    )
    assert '"generated"' not in (plain_dir / "task.toml").read_text(encoding="utf-8")
    assert '"generated"' in (gen_dir / "task.toml").read_text(encoding="utf-8")


def _sample_novel_contract() -> FeatureContract:
    instr = (
        "# Feature: Option Env Prefix Resolver\n\n"
        "Implement `envvar_prefix_scope` in `src/click/decorators.py` and export it in "
        "`src/click/__init__.py` so a `click.Command` resolves environment variables with a "
        "scoped prefix when `auto_envvar_prefix` is unset.\n\n"
        "## Public API Contract\n"
        "1. `click.envvar_prefix_scope(prefix: str)` attaches `envvar_prefix` metadata onto "
        "commands or callbacks, normalizing `prefix` with `.strip().upper()`.\n"
        "2. If `prefix` is empty or whitespace-only, raise `ValueError('envvar_prefix_scope requires a non-empty prefix')`.\n"
        "3. When `Command.make_context` runs without an explicit `auto_envvar_prefix`, use the "
        "attached `envvar_prefix` automatically while preserving `--help` behavior.\n"
    )
    return FeatureContract(
        task_id="click-envvar-prefix-scope",
        slug="click-envvar-prefix-scope",
        title="Option Env Prefix Resolver",
        dimension="constraints",
        target_modules=["src/click/decorators.py", "src/click/__init__.py"],
        proposed_symbols=["envvar_prefix_scope"],
        public_api_contract=["click.envvar_prefix_scope(prefix: str) decorator for commands/callbacks."],
        error_contracts=["Raise ValueError('envvar_prefix_scope requires a non-empty prefix') on blank prefix."],
        instruction_md=instr,
        non_goals=["Do not override explicit Context.auto_envvar_prefix."],
    )


def test_head_0_contract_gates_and_dedupe() -> None:
    carto = ClickCartographer()
    existing = [bp.contract for bp in BLUEPRINTS.values()]
    valid = _sample_novel_contract()

    ok, errs, normalized = validate_proposed_contract(valid, "constraints", carto, existing)
    assert ok is True, errs
    assert "## Grading Rules" in normalized.instruction_md

    # Upstream symbol collision
    colliding = valid.model_copy(
        update={
            "proposed_symbols": ["confirmation_option"],
            "instruction_md": valid.instruction_md.replace("envvar_prefix_scope", "confirmation_option"),
        }
    )
    ok_col, errs_col, _ = validate_proposed_contract(colliding, "constraints", carto, existing)
    assert ok_col is False
    assert any("upstream symbol collision" in e for e in errs_col)

    # Non-existent target module & tests/ path
    bad_mod = valid.model_copy(update={"target_modules": ["src/click/missing_mod.py", "tests/test_x.py"]})
    ok_mod, errs_mod, _ = validate_proposed_contract(bad_mod, "constraints", carto, existing)
    assert ok_mod is False
    assert len(errs_mod) >= 2

    # Duplicate symbol vs curated blueprints
    dup_sym = valid.model_copy(
        update={
            "proposed_symbols": ["mutually_exclusive"],
            "instruction_md": valid.instruction_md + "\nmutually_exclusive\n",
        }
    )
    ok_dup, errs_dup, _ = validate_proposed_contract(dup_sym, "constraints", carto, existing)
    assert ok_dup is False
    assert any("overlap" in e or "collision" in e for e in errs_dup)

    # Near-duplicate instruction_md
    similar = valid.model_copy(
        update={
            "slug": "click-mutex-copycat",
            "task_id": "click-mutex-copycat",
            "proposed_symbols": ["exclusive_pair_guard"],
            "instruction_md": BLUEPRINTS["constraints"].contract.instruction_md + "\nexclusive_pair_guard\n",
        }
    )
    ok_sim, errs_sim, _ = validate_proposed_contract(similar, "constraints", carto, existing)
    assert ok_sim is False
    assert any("similar" in e for e in errs_sim)

    # Leak check and private symbol
    leaky = valid.model_copy(
        update={
            "proposed_symbols": ["_private_helper"],
            "instruction_md": valid.instruction_md + "\n_private_helper\nCheck feature.patch and def test_x(): pass\n",
        }
    )
    ok_leak, errs_leak, _ = validate_proposed_contract(leaky, "constraints", carto, existing)
    assert ok_leak is False
    assert any("leaks" in e for e in errs_leak)
    assert any("public Python identifier" in e for e in errs_leak)


def test_propose_contract_repair_and_synthesize_from_contract(monkeypatch) -> None:
    monkeypatch.setenv("MINIMAX_API_KEY", "dummy-local-unit-test-token")
    synth = BlindDualHeadSynthesizer(timeout_seconds=240.0)
    existing = [bp.contract for bp in BLUEPRINTS.values()]
    valid = _sample_novel_contract()
    colliding_json = json.dumps(
        {
            **valid.model_dump(),
            "proposed_symbols": ["confirmation_option"],
            "instruction_md": valid.instruction_md.replace("envvar_prefix_scope", "confirmation_option"),
        }
    )
    valid_json = json.dumps(valid.model_dump())

    calls = 0

    class _Completions:
        @staticmethod
        def create(**kwargs):
            nonlocal calls
            calls += 1

            class _Usage:
                prompt_tokens = 900
                completion_tokens = 400

                class completion_tokens_details:
                    reasoning_tokens = 150

            class _Choice:
                finish_reason = "stop"

                class message:
                    content = f"```json\n{colliding_json if calls == 1 else valid_json}\n```"

            class _Resp:
                choices = [_Choice()]
                usage = _Usage()

            return _Resp()

    class _MockClient:
        class chat:
            completions = _Completions

    monkeypatch.setattr(synth, "_build_client", lambda: _MockClient())
    prop = synth.propose_contract("constraints", existing_contracts=existing)
    assert prop.passed is True
    assert prop.contract is not None
    assert prop.contract.slug == "click-envvar-prefix-scope"
    assert len(prop.attempts) == 2
    assert prop.attempts[0]["passed"] is False
    assert prop.attempts[1]["passed"] is True

    # Verify synthesize_contract works on a proposed contract without falling back to BLUEPRINTS
    monkeypatch.setattr(synth, "_build_client", lambda: None)
    sres = synth.synthesize_contract(prop.contract, blueprint=None, demo_mode=False)
    assert sres.fallback_used is True
    assert sres.accepted is False
    assert sres.feature_patch == ""
    assert sres.blueprint.contract.slug == "click-envvar-prefix-scope"
    assert "generated" in sres.blueprint.tags


def test_packager_generated_roundtrip_and_cli_propose_parser(tmp_path: pathlib.Path) -> None:
    packager = HarborPackager()
    contract = _sample_novel_contract()
    sample_patch = (
        "diff --git a/src/click/__init__.py b/src/click/__init__.py\n"
        "--- a/src/click/__init__.py\n"
        "+++ b/src/click/__init__.py\n"
        "@@ -1 +1,2 @@\n"
        " from .decorators import option as option\n"
        "+from .decorators import envvar_prefix_scope as envvar_prefix_scope\n"
    )
    bp = BLUEPRINTS["constraints"]
    gen_bp = type(bp)(
        contract=contract,
        difficulty="medium",
        tags=["python", "click", "constraints"],
        feature_patch=sample_patch,
        test_feature_py="def test_a(): pass\ndef test_b(): pass\ndef test_c(): pass\ndef test_d(): pass\n",
        fail_to_pass=[f"tests/test_feature.py::test_{x}" for x in ("a", "b", "c", "d")],
    )
    task_dir = packager.write_package(
        output_dir=tmp_path,
        blueprint=gen_bp,
        feature_patch=gen_bp.feature_patch,
        test_feature_py=gen_bp.test_feature_py,
        fail_to_pass=gen_bp.fail_to_pass,
        p2p_files=["tests/test_basic.py"],
        p2p_checksums={"tests/test_basic.py": "0" * 64},
        integrity={"p2p_expected_passed": 1, "protected_files": {}, "tests_py_files": [], "src_entries": ["click"]},
        extra_tags=["generated"],
        extra_metadata={
            "task_id": contract.task_id,
            "proposed_symbols": contract.proposed_symbols,
            "model_used": "MiniMax-M3",
        },
    )
    loaded = packager.load_generated_blueprint(task_dir)
    assert loaded.contract.slug == contract.slug
    assert loaded.contract.task_id == contract.task_id
    assert loaded.contract.title == "Option Env Prefix Resolver"
    assert loaded.contract.dimension == "constraints"
    assert loaded.contract.target_modules == ["src/click/__init__.py"]
    assert loaded.contract.proposed_symbols == ["envvar_prefix_scope"]
    assert "generated" in loaded.tags

    parser = build_parser()
    gen_default = parser.parse_args(["generate"])
    assert gen_default.count == 5
    assert gen_default.propose == 0

    propose_args = parser.parse_args(
        ["generate", "--propose", "5", "--live", "--harbor", "--report-out", "docs/FACTORY-RUN.md"]
    )
    assert propose_args.propose == 5
    assert propose_args.live is True
    assert propose_args.harbor is True
    assert propose_args.report_out == "docs/FACTORY-RUN.md"

    report = _render_factory_run_report(
        {
            "recordedAt": "2026-12-03T00:00:00+00:00",
            "modelUsed": "MiniMax-M3",
            "reasoningEffort": "medium",
            "proposedCount": 1,
            "acceptedCount": 1,
            "totalCostUsd": 0.1234,
            "entries": [
                {
                    "index": 1,
                    "dimension": "constraints",
                    "slug": "click-envvar-prefix-scope",
                    "contractGatePassed": True,
                    "headAApplied": True,
                    "headBValid": True,
                    "validation": {
                        "nopReward": 0.0,
                        "oracleReward": 1.0,
                        "f2pPassed": 5,
                        "f2pTotal": 5,
                        "mutantsKilled": 8,
                        "mutantsTotal": 10,
                        "noveltyScore": 0.72,
                    },
                    "docker": {"nopReward": 0.0, "oracleReward": 1.0},
                    "promptTokens": 1000,
                    "completionTokens": 500,
                    "estimatedCostUsd": 0.1234,
                    "accepted": True,
                }
            ],
        }
    )
    assert "1 proposed → 1 accepted" in report
    assert "click-envvar-prefix-scope" in report


def test_grading_rules_footer_is_always_standard() -> None:
    from backend.factory.synthesizer import GRADING_RULES_FOOTER, normalize_grading_rules

    model_written = (
        "# Feature\n\nSpec body.\n\n## Grading Rules\n\n"
        "Only files under `src/click/` may be edited. Use only the standard library.\n"
    )
    out = normalize_grading_rules(model_written)
    assert out.count("## Grading Rules") == 1
    assert GRADING_RULES_FOOTER in out  # checksum warning + full-suite rule, verbatim
    assert "- Only files under `src/click/` may be edited. Use only the standard library." in out
    assert normalize_grading_rules(out) == out  # idempotent
    # A section in the middle is moved to the end; the following section survives.
    mid = "# F\n\n## Grading Rules\n- keep me\n\n## Edge cases\n- empty input\n"
    out_mid = normalize_grading_rules(mid)
    assert out_mid.index("## Edge cases") < out_mid.index("## Grading Rules")
    assert "- keep me" in out_mid
    for slug in ("click-command-exception-interceptor", "click-testing-env-mutation-capture"):
        text = (HARBOR_TASKS_DIR / slug / "instruction.md").read_text(encoding="utf-8")
        assert GRADING_RULES_FOOTER in text, slug
    bug_out = normalize_grading_rules("# Bug\n\nSymptom.\n", task_type="bugfix")
    assert "- Fix the bug in `src/click/` only." in bug_out
    assert "- Implement the feature" not in bug_out


def test_live_http_paths_are_opt_in(monkeypatch) -> None:
    """With a key set but FORGEBENCH_ALLOW_LIVE_HTTP unset, non-demo requests never call MiniMax."""
    import backend.app.main as main_mod
    from backend.factory import synthesizer as synth_mod

    monkeypatch.setenv("MINIMAX_API_KEY", "unit-test-placeholder-key")
    monkeypatch.delenv("FORGEBENCH_ALLOW_LIVE_HTTP", raising=False)

    def _boom(self):  # any client construction means a live call was attempted
        raise AssertionError("live MiniMax client built without FORGEBENCH_ALLOW_LIVE_HTTP")

    monkeypatch.setattr(synth_mod.BlindDualHeadSynthesizer, "_build_client", _boom)
    client = TestClient(app)
    gen = client.post("/api/factory/generate", json={"dimension": "testing", "demoMode": False})
    assert gen.status_code == 200
    assert gen.json()["fallbackUsed"] is True

    seed = json.loads((ROOT_DIR / "seed" / "demo-data.json").read_text(encoding="utf-8"))["tasks"]
    recorded = next(t for t in seed if t.get("candidatePatch") and t.get("evalFallbackUsed") is False)
    ev = client.post("/api/eval/run", json={"taskId": recorded["taskId"], "demoMode": False})
    assert ev.status_code == 200
    assert ev.json()["fallbackUsed"] is True
    assert main_mod._live_http_enabled() is False


def test_trailing_whitespace_edit_fallback_and_round1_resample(monkeypatch) -> None:
    synth = BlindDualHeadSynthesizer(timeout_seconds=240.0)
    # Trailing spaces on search line should match uniquely via rstrip fallback
    edits = [
        SearchReplaceEdit(
            "src/click/__init__.py",
            "from .decorators import option as option   ",
            "from .decorators import option as option\n__ws_probe__ = 1",
        )
    ]
    patch_text, err = synth._apply_edit_blocks_in_worktree(
        edits, allowed_modules=["src/click/__init__.py"]
    )
    assert err is None and patch_text is not None and "__ws_probe__" in patch_text

    # Ambiguous trailing whitespace match still fails cleanly (matches multiple full lines in core.py)
    _, amb_err = synth._apply_edit_blocks_in_worktree(
        [SearchReplaceEdit("src/click/core.py", "        return None   ", "        return None")],
        allowed_modules=["src/click/core.py"],
    )
    assert amb_err is not None and "ambiguous" in amb_err.lower()

    # Round 1 Head A failure must proceed to Round 2 resample rather than breaking early
    monkeypatch.setenv("MINIMAX_API_KEY", "dummy-local-unit-test-token")
    head_a_calls = 0

    class _Completions:
        @staticmethod
        def create(**kwargs):
            nonlocal head_a_calls
            sys_msg = kwargs["messages"][0]["content"]

            class _Usage:
                prompt_tokens = 200
                completion_tokens = 100

                class completion_tokens_details:
                    reasoning_tokens = 20

            class _Choice:
                finish_reason = "stop"

                class message:
                    content = ""

            c = _Choice()
            if "search/replace edit blocks" in sys_msg:
                head_a_calls += 1
                if head_a_calls <= 3:
                    # Round 1 (3 repair attempts): fails to match
                    c.message.content = "FILE: src/click/__init__.py\n<<<<<<< SEARCH\nmissing_xyz\n=======\npass\n>>>>>>> REPLACE\n"
                else:
                    # Round 2: applies cleanly
                    c.message.content = (
                        "FILE: src/click/__init__.py\n"
                        "<<<<<<< SEARCH\n"
                        "from .decorators import option as option\n"
                        "=======\n"
                        "from .decorators import option as option\n"
                        "__round2_probe__ = 42\n"
                        ">>>>>>> REPLACE\n"
                    )
            else:
                c.message.content = (
                    "```python\n"
                    "import click\n"
                    "def test_1(): assert getattr(click, '__round2_probe__', None) == 42\n"
                    "def test_2(): assert getattr(click, '__round2_probe__', None) == 42\n"
                    "def test_3(): assert getattr(click, '__round2_probe__', None) == 42\n"
                    "def test_4(): assert getattr(click, '__round2_probe__', None) == 42\n"
                    "```\n"
                )

            class _Resp:
                choices = [c]
                usage = _Usage()

            return _Resp()

    class _MockClient:
        class chat:
            completions = _Completions

    import hashlib
    import subprocess

    monkeypatch.setattr(synth, "_build_client", lambda: _MockClient())
    imp_bytes = subprocess.check_output(
        ["git", "-C", str(synth.verifier.repo_path), "show", f"{synth.verifier.base_commit}:tests/test_imports.py"]
    )
    p2p_cs = {"tests/test_imports.py": hashlib.sha256(imp_bytes).hexdigest()}
    res = synth.synthesize_contract(
        _sample_novel_contract(),
        blueprint=None,
        demo_mode=False,
        p2p_files=["tests/test_imports.py"],
        p2p_checksums=p2p_cs,
    )
    assert len(res.live_rounds) == 2
    assert res.live_rounds[0]["headA"]["applied"] is False
    assert res.live_rounds[1]["headA"]["applied"] is True
    assert res.accepted is True
    assert res.fallback_used is False


def test_review_feedback_loader_and_head0_injection(monkeypatch, tmp_path: pathlib.Path) -> None:
    from backend.factory.synthesizer import load_review_feedback

    valid_file = tmp_path / "review.json"
    valid_file.write_text(
        json.dumps(
            {
                "schema": "forgebench.review/v1",
                "exportedAt": "2026-12-03T10:00:00Z",
                "baseCommit": "cf19179e8e2fd54c601378cec9e0d21bb12b6fb1",
                "decisions": [
                    {
                        "slug": "click-old-rejected",
                        "taskId": "click-old-rejected-01",
                        "decision": "reject",
                        "reasonCode": "underspecified",
                        "note": "Did not specify error message",
                        "decidedAt": "2026-12-03T10:00:00Z",
                    },
                    {
                        "slug": "click-old-accepted",
                        "taskId": "click-old-accepted-01",
                        "decision": "accept",
                        "reasonCode": "meets_bar",
                        "note": "",
                        "decidedAt": "2026-12-03T10:00:00Z",
                    },
                ],
            }
        ),
        encoding="utf-8",
    )
    fb = load_review_feedback(valid_file)
    assert len(fb) == 1
    assert fb[0]["slug"] == "click-old-rejected"
    assert "underspecified" in fb[0]["reason"]

    bad_schema = tmp_path / "bad_schema.json"
    bad_schema.write_text(json.dumps({"schema": "wrong/v0", "decisions": []}), encoding="utf-8")
    with pytest.raises(ValueError, match="Unsupported review schema"):
        load_review_feedback(bad_schema)

    bad_reason = tmp_path / "bad_reason.json"
    bad_reason.write_text(
        json.dumps(
            {
                "schema": "forgebench.review/v1",
                "decisions": [{"slug": "x", "decision": "accept", "reasonCode": "too_easy"}],
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="Invalid reasonCode"):
        load_review_feedback(bad_reason)

    seen_prompts: list[str] = []
    valid_contract = _sample_novel_contract()
    monkeypatch.setenv("MINIMAX_API_KEY", "dummy-local-unit-test-token")
    synth = BlindDualHeadSynthesizer(timeout_seconds=240.0)

    class _Completions:
        @staticmethod
        def create(**kwargs):
            seen_prompts.append(kwargs["messages"][1]["content"])

            class _Usage:
                prompt_tokens = 100
                completion_tokens = 100

                class completion_tokens_details:
                    reasoning_tokens = 10

            class _Choice:
                finish_reason = "stop"

                class message:
                    content = json.dumps(valid_contract.model_dump())

            class _Resp:
                choices = [_Choice()]
                usage = _Usage()

            return _Resp()

    class _MockClient:
        class chat:
            completions = _Completions

    monkeypatch.setattr(synth, "_build_client", lambda: _MockClient())
    prop = synth.propose_contract(
        "constraints",
        existing_contracts=[bp.contract for bp in BLUEPRINTS.values()],
        negative_feedback=fb,
    )
    assert prop.passed is True
    assert "AVOID THESE REJECTED PATTERNS" in seen_prompts[0]
    assert "click-old-rejected" in seen_prompts[0]
    assert "Did not specify error message" in seen_prompts[0]


def test_concurrent_worktree_verifier_creation() -> None:
    from concurrent.futures import ThreadPoolExecutor

    verifier = WorktreeVerifier()
    if not (verifier.repo_path / ".git").exists():
        pytest.skip("requires .cache/click git clone")

    def _probe(_idx: int) -> bool:
        wt = verifier._create_worktree(prefix="forgebench-wt-conc-")
        try:
            return (wt / "pyproject.toml").is_file()
        finally:
            verifier._cleanup_worktree(wt)

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(_probe, range(4)))
    assert results == [True, True, True, True]


def test_w1_profile_generalization_helpers(tmp_path: pathlib.Path) -> None:
    from backend.cli import _parse_dimensions, _task_matches_profile
    from backend.factory.cartographer import RepoCartographer
    from backend.factory.packager import TESTS_DOCKERFILE
    from backend.factory.profile import load_profile

    assert RepoCartographer is ClickCartographer
    click_prof = load_profile("click")
    assert click_prof.repo_slug == "pallets/click"
    assert click_prof.local_clone_path(tmp_path) == tmp_path / ".cache" / "click"
    assert click_prof.render_tests_dockerfile(TESTS_DOCKERFILE) == TESTS_DOCKERFILE

    custom = type(click_prof)(
        **{
            **click_prof.__dict__,
            "name": "samplepkg",
            "local_clone": ".cache/custom-clone",
            "default_branch": "dev",
            "extra_test_deps": ("simplejson", "flit-core>=4,<5"),
        }
    )
    assert custom.local_clone_path(tmp_path) == tmp_path / ".cache" / "custom-clone"
    assert "simplejson flit-core>=4,<5" in custom.render_environment_dockerfile()
    rendered_tests = custom.render_tests_dockerfile(TESTS_DOCKERFILE)
    assert "simplejson" in rendered_tests
    assert "flit-core>=4,<5" in rendered_tests
    assert "flit-core==3.12.0" not in rendered_tests

    assert _parse_dimensions("", 2, ["constraints", "param_types"]) == ["constraints", "param_types"]
    with pytest.raises(SystemExit):
        _parse_dimensions("testing", 1, ["constraints", "param_types"])

    tdir = tmp_path / "task-a"
    tdir.mkdir()
    (tdir / "task.toml").write_text('[metadata]\nrepo = "https://github.com/pallets/click"\n', encoding="utf-8")
    assert _task_matches_profile(tdir, click_prof) is True
    assert _task_matches_profile(tdir, custom) is True
    (tdir / "task.toml").write_text('[metadata]\nrepo = "https://github.com/other/repo"\n', encoding="utf-8")
    assert _task_matches_profile(tdir, click_prof) is False


def test_placeholder_guard_rejects_dummy_literals(monkeypatch) -> None:
    synth = BlindDualHeadSynthesizer(timeout_seconds=240.0)
    bad_email = "user@" + "example.com"
    _, ph_err = synth._apply_edit_blocks_in_worktree(
        [
            SearchReplaceEdit(
                "src/click/__init__.py",
                "from .decorators import option as option",
                f'from .decorators import option as option\n_D = "{bad_email}"',
            )
        ],
        allowed_modules=["src/click/__init__.py"],
    )
    assert ph_err is not None and "placeholder" in ph_err.lower()

    monkeypatch.setenv("MINIMAX_API_KEY", "dummy-local-unit-test-token")
    calls = 0

    class _Completions:
        @staticmethod
        def create(**kwargs):
            nonlocal calls
            calls += 1

            class _Usage:
                prompt_tokens = 10
                completion_tokens = 10

                class completion_tokens_details:
                    reasoning_tokens = 0

            class _Choice:
                finish_reason = "stop"

                class message:
                    content = (
                        f"```python\ndef test_a(): assert {bad_email!r}\n"
                        "def test_b(): assert 1\n"
                        "def test_c(): assert 1\n"
                        "def test_d(): assert 1\n```"
                    )

            class _Resp:
                choices = [_Choice()]
                usage = _Usage()

            return _Resp()

    class _MockClient:
        class chat:
            completions = _Completions

    test_py, nodes, repairs = synth._synthesize_head_b(
        _MockClient(), "MiniMax-M3", BLUEPRINTS["testing"].contract
    )
    assert test_py is None and nodes == [] and repairs == 2 and calls == 3


def test_indentation_tolerant_edit_fallback() -> None:
    synth = BlindDualHeadSynthesizer(timeout_seconds=240.0)
    # Unique indent-shifted window in src/click/core.py (`def pop(self) -> None:` is indented 8 spaces inside ExitStack/ContextManager or 4 spaces)
    core_lines = (synth.cartographer._read_repo_file("src/click/core.py") or "").splitlines()
    # Find a unique single line or 2-line method header with 4-space indentation
    pair = next(
        (core_lines[i], core_lines[i + 1])
        for i in range(len(core_lines) - 1)
        if core_lines[i].startswith("    def ")
        and core_lines[i + 1].startswith("        self.")
        and not core_lines[i + 1].rstrip().endswith(":")
        and sum(
            1
            for j in range(len(core_lines) - 1)
            if core_lines[j].strip() == core_lines[i].strip()
            and core_lines[j + 1].strip() == core_lines[i + 1].strip()
        )
        == 1
    )
    shifted_search = "\n".join(ln[4:] for ln in pair)  # dedented by 4 spaces
    shifted_replace = f"{pair[0][4:]}\n{pair[1][4:]}\n    _indent_probe = 1"
    patch_text, err = synth._apply_edit_blocks_in_worktree(
        [SearchReplaceEdit("src/click/core.py", shifted_search, shifted_replace)],
        allowed_modules=["src/click/core.py"],
    )
    assert err is None and patch_text is not None
    assert "+        _indent_probe = 1" in patch_text

    # Ambiguous stripped line match rejects cleanly with "ambiguous"
    _, amb_err = synth._apply_edit_blocks_in_worktree(
        [SearchReplaceEdit("src/click/core.py", "return None", "return None")],
        allowed_modules=["src/click/core.py"],
    )
    assert amb_err is not None and "ambiguous" in amb_err.lower()


def test_v3_edit_block_candidate_eval_apply_and_errors(monkeypatch) -> None:
    import hashlib
    import subprocess

    synth = BlindDualHeadSynthesizer(timeout_seconds=240.0)
    if not (synth.verifier.repo_path / ".git").exists():
        pytest.skip("requires .cache/click git clone")

    client = TestClient(app)
    first_id = client.get("/api/tasks").json()["tasks"][0]["taskId"]
    task = TaskPackageDetail(**client.get(f"/api/tasks/{first_id}").json())

    # 1. Valid edit block (even in src/click/globals.py outside task.targetModules) applies -> scores 0.0 F2P
    reply_text = (
        "FILE: src/click/globals.py\n"
        "<<<<<<< SEARCH\n"
        "from threading import local\n"
        "=======\n"
        "from threading import local\n"
        "_W4_EVAL_PROBE = 1\n"
        ">>>>>>> REPLACE\n"
    )

    def _mock_client(content_text: str):
        class _Usage:
            prompt_tokens = 100
            completion_tokens = 50

            class completion_tokens_details:
                reasoning_tokens = 10

        class _Choice:
            finish_reason = "stop"

            class message:
                content = content_text

        class _Resp:
            choices = [_Choice()]
            usage = _Usage()

        class _Client:
            class chat:
                class completions:
                    @staticmethod
                    def create(**kwargs):
                        assert "search/replace edit blocks" in kwargs["messages"][0]["content"]
                        return _Resp()

        return _Client()

    imp_bytes = subprocess.check_output(
        ["git", "-C", str(synth.verifier.repo_path), "show", f"{synth.verifier.base_commit}:tests/test_imports.py"]
    )
    p2p_cs = {"tests/test_imports.py": hashlib.sha256(imp_bytes).hexdigest()}

    monkeypatch.setattr(synth, "_build_client", lambda: _mock_client(reply_text))
    usage_ok: dict = {}
    res_ok = synth.run_candidate_eval(
        task,
        demo_mode=False,
        p2p_files=["tests/test_imports.py"],
        p2p_checksums=p2p_cs,
        reasoning_effort="low",
        usage_out=usage_ok,
    )
    assert res_ok.fallbackUsed is False
    assert "diff --git a/src/click/globals.py" in res_ok.patchDiff
    assert usage_ok["evalHarness"] == "v3-edit-blocks"
    assert usage_ok["outcome"] == "applied; new tests failed"

    # 2. Bad search block scores 0.0 honestly without throwing NoRecordedEvalError
    bad_reply = "FILE: src/click/core.py\n<<<<<<< SEARCH\nnot_in_core_xyz\n=======\npass\n>>>>>>> REPLACE\n"
    monkeypatch.setattr(synth, "_build_client", lambda: _mock_client(bad_reply))
    usage_bad: dict = {}
    res_bad = synth.run_candidate_eval(
        task,
        demo_mode=False,
        p2p_files=["tests/test_imports.py"],
        p2p_checksums=p2p_cs,
        reasoning_effort="low",
        usage_out=usage_bad,
    )
    assert res_bad.fallbackUsed is False and res_bad.reward == 0.0
    assert usage_bad["evalHarness"] == "v3-edit-blocks"
    assert usage_bad["outcome"] == "patch did not apply"
    assert "not found" in (usage_bad.get("applyError") or "")

    # 3. Syntax error after applying classifies distinctly
    syn_reply = "FILE: src/click/globals.py\n<<<<<<< SEARCH\nfrom threading import local\n=======\ndef broken(:\n>>>>>>> REPLACE\n"
    monkeypatch.setattr(synth, "_build_client", lambda: _mock_client(syn_reply))
    usage_syn: dict = {}
    res_syn = synth.run_candidate_eval(
        task,
        demo_mode=False,
        p2p_files=["tests/test_imports.py"],
        p2p_checksums=p2p_cs,
        reasoning_effort="low",
        usage_out=usage_syn,
    )
    assert res_syn.fallbackUsed is False and res_syn.reward == 0.0
    assert usage_syn["outcome"] == "applied; syntax/import error"
    assert "SyntaxError" in (usage_syn.get("applyError") or "")



