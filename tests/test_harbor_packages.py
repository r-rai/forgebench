"""Cross-cutting offline tests for Harbor 0.25.0 packages, seed fixtures, and schema parity."""

from __future__ import annotations

import ast
import json
import os
import pathlib
import re
import tomllib

from pydantic import BaseModel

from backend.app import schemas
from backend.app.schemas import TaskPackageDetail, ValidationEvidence
from backend.factory.profile import available_profiles, load_profile, profile_for_repo_url

ROOT_DIR = pathlib.Path(__file__).resolve().parents[1]
HARBOR_TASKS_DIR = ROOT_DIR / "harbor_tasks"
SEED_PATH = ROOT_DIR / "seed" / "demo-data.json"
SCHEMAS_PATH = ROOT_DIR / "backend" / "app" / "schemas.py"
CONTRACTS_TS_PATH = ROOT_DIR / "frontend" / "src" / "lib" / "contracts.ts"

BASE_COMMIT = "cf19179e8e2fd54c601378cec9e0d21bb12b6fb1"
EXPECTED_DIMENSIONS = {"constraints", "param_types", "formatting", "lifecycle", "testing"}

REQUIRED_HARBOR_FILES = (
    "task.toml",
    "instruction.md",
    "environment/Dockerfile",
    "tests/Dockerfile",
    "solution/solve.sh",
    "solution/feature.patch",
    "tests/test.sh",
    "tests/test_feature.py",
    "tests/fail_to_pass.json",
    "tests/pass_to_pass.json",
)

PLACEHOLDER_PATTERN = re.compile(
    r"([\"'`](?:asdf|foo|test123|changeme|your_api_key|your-api-key|insert_key_here)[\"'`]"
    r"|lorem ipsum|(?:john|jane)\s+doe|user@example\.com|todo:\s*implement)",
    re.IGNORECASE,
)


def _iter_harbor_task_dirs() -> list[pathlib.Path]:
    if not HARBOR_TASKS_DIR.is_dir():
        return []
    return [
        entry
        for entry in sorted(HARBOR_TASKS_DIR.iterdir())
        if entry.is_dir() and not entry.name.startswith(".")
    ]


def _require_five_tasks() -> bool:
    return os.environ.get("FORGEBENCH_REQUIRE_5_TASKS") == "1"


def _extract_test_functions(source: str) -> set[str]:
    tree = ast.parse(source)
    return {
        node.name
        for node in ast.walk(tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and node.name.startswith("test_")
    }


def _parse_ts_interfaces(ts_source: str) -> dict[str, set[str]]:
    interfaces: dict[str, set[str]] = {}
    block_pattern = re.compile(
        r"export\s+interface\s+(\w+)\s*\{([^}]*)\}",
        re.MULTILINE | re.DOTALL,
    )
    field_pattern = re.compile(r"^\s*([A-Za-z_][A-Za-z0-9_]*)\??\s*:", re.MULTILINE)
    for name, body in block_pattern.findall(ts_source):
        interfaces[name] = set(field_pattern.findall(body))
    return interfaces


def _parse_ts_variation_dimensions(ts_source: str) -> set[str]:
    match = re.search(
        r"export\s+type\s+VariationDimension\s*=\s*([^;]+);",
        ts_source,
        re.DOTALL,
    )
    assert match is not None, "VariationDimension type missing from contracts.ts"
    return set(re.findall(r'"([a-z_]+)"', match.group(1)))


def test_harbor_package_structure_and_files() -> None:
    task_dirs = _iter_harbor_task_dirs()
    assert len(task_dirs) >= 1, "Expected at least one Harbor task package under harbor_tasks/"

    for task_dir in task_dirs:
        for rel_path in REQUIRED_HARBOR_FILES:
            target = task_dir / rel_path
            assert target.is_file(), f"{task_dir.name}: missing required file {rel_path}"
            assert target.stat().st_size > 0, f"{task_dir.name}: empty file {rel_path}"

        patch_text = (task_dir / "solution" / "feature.patch").read_text(encoding="utf-8")
        assert "diff --git" in patch_text or ("--- " in patch_text and "+++ " in patch_text), (
            f"{task_dir.name}: solution/feature.patch must be a valid unified diff"
        )

        env_dockerfile = (task_dir / "environment" / "Dockerfile").read_text(encoding="utf-8")
        toml_data = tomllib.loads((task_dir / "task.toml").read_text(encoding="utf-8"))
        meta = toml_data.get("metadata", {})
        prof = profile_for_repo_url(str(meta.get("repo", "")))
        assert prof is not None, f"{task_dir.name}: unknown repo {meta.get('repo')!r}"
        assert prof.repo_slug in env_dockerfile
        assert prof.base_commit in env_dockerfile

        test_source = (task_dir / "tests" / "test_feature.py").read_text(encoding="utf-8")
        fn_names = _extract_test_functions(test_source)
        assert len(fn_names) >= 1, f"{task_dir.name}: tests/test_feature.py defines no test_* functions"


def test_harbor_task_toml_invariants() -> None:
    task_dirs = _iter_harbor_task_dirs()
    assert len(task_dirs) >= 1

    for task_dir in task_dirs:
        toml_data = tomllib.loads((task_dir / "task.toml").read_text(encoding="utf-8"))
        assert toml_data.get("schema_version") == "1.4"
        assert toml_data.get("artifacts") == ["/app"]

        metadata = toml_data.get("metadata", {})
        prof = profile_for_repo_url(str(metadata.get("repo", "")))
        assert prof is not None, f"{task_dir.name}: unknown repo {metadata.get('repo')!r}"
        assert metadata.get("base_commit") == prof.base_commit
        assert prof.repo_slug in str(metadata.get("repo", ""))

        verifier = toml_data.get("verifier", {})
        assert verifier.get("environment_mode") == "separate"

        environment = toml_data.get("environment", {})
        assert environment.get("network_mode") == "no-network"


def test_harbor_anti_leak_and_test_manifests() -> None:
    task_dirs = _iter_harbor_task_dirs()
    assert len(task_dirs) >= 1
    strict_5 = _require_five_tasks()

    for task_dir in task_dirs:
        instruction = (task_dir / "instruction.md").read_text(encoding="utf-8")
        lower_instruction = instruction.lower()
        assert "feature.patch" not in lower_instruction, f"{task_dir.name}: instruction.md leaks feature.patch"
        assert "/solution/" not in lower_instruction, f"{task_dir.name}: instruction.md leaks /solution/"
        assert not PLACEHOLDER_PATTERN.search(instruction), (
            f"{task_dir.name}: instruction.md contains placeholder text"
        )

        test_source = (task_dir / "tests" / "test_feature.py").read_text(encoding="utf-8")
        defined_tests = _extract_test_functions(test_source)

        f2p = json.loads((task_dir / "tests" / "fail_to_pass.json").read_text(encoding="utf-8"))
        assert isinstance(f2p, list) and len(f2p) > 0
        assert all(isinstance(item, str) and item.strip() for item in f2p)
        if strict_5:
            assert 4 <= len(f2p) <= 8, f"{task_dir.name}: expected 4-8 F2P tests, got {len(f2p)}"

        for node in f2p:
            func_name = node.split("::")[-1]
            assert func_name in defined_tests, (
                f"{task_dir.name}: fail_to_pass node {node!r} not found in tests/test_feature.py"
            )

        p2p = json.loads((task_dir / "tests" / "pass_to_pass.json").read_text(encoding="utf-8"))
        assert isinstance(p2p, list) and len(p2p) > 0
        assert all(isinstance(item, str) and item.strip() for item in p2p)


def test_seed_demo_data_schema_and_validation_invariants() -> None:
    raw_text = SEED_PATH.read_text(encoding="utf-8")
    assert not PLACEHOLDER_PATTERN.search(raw_text), "seed/demo-data.json contains placeholder text"

    seed = json.loads(raw_text)
    assert seed.get("repo") == "pallets/click"
    assert seed.get("baseCommit") == BASE_COMMIT

    tasks = seed.get("tasks", [])
    assert isinstance(tasks, list) and len(tasks) >= 2

    known_base_commits = {load_profile(name).base_commit for name in available_profiles()}
    for raw_task in tasks:
        detail_payload = {k: v for k, v in raw_task.items() if k != "minimaxReward"}
        detail = TaskPackageDetail.model_validate(detail_payload)
        evidence = ValidationEvidence.model_validate(raw_task["validation"])

        assert detail.baseCommit in known_base_commits
        assert len(detail.failToPass) == evidence.f2pTotal >= 1
        assert evidence.harborLintPassed is True
        assert evidence.nopReward == 0.0
        assert evidence.oracleReward == 1.0
        assert evidence.p2pSha256Verified is True
        # Honest mutation score: every evaluated mutant is listed, killed or survived.
        min_mutants = 3 if (detail.taskType or "feature") == "feature" else 0
        assert len(evidence.mutants) == evidence.mutantsTotal
        assert evidence.mutantsKilled == sum(1 for m in evidence.mutants if m.killed)
        assert min_mutants <= evidence.mutantsKilled <= evidence.mutantsTotal
        for mutant in evidence.mutants:
            assert mutant.killed is (mutant.reward < 1.0)

        # A MiniMax score may only appear alongside the real recorded run that produced it.
        if raw_task.get("minimaxReward") is not None:
            assert raw_task.get("evalFallbackUsed") is False
            cand_patch = raw_task.get("candidatePatch") or ""
            assert "diff" in cand_patch or "<<<<<<< SEARCH" in cand_patch


def test_python_typescript_contract_parity() -> None:
    ts_source = CONTRACTS_TS_PATH.read_text(encoding="utf-8")
    ts_interfaces = _parse_ts_interfaces(ts_source)
    ts_dimensions = _parse_ts_variation_dimensions(ts_source)

    py_dimensions = set(schemas.VariationDimension.__args__)  # type: ignore[attr-defined]
    assert ts_dimensions == py_dimensions

    schema_ast = ast.parse(SCHEMAS_PATH.read_text(encoding="utf-8"))
    model_names = [
        node.name
        for node in schema_ast.body
        if isinstance(node, ast.ClassDef)
        and any(isinstance(base, ast.Name) and base.id == "BaseModel" for base in node.bases)
    ]
    assert len(model_names) >= 10

    for model_name in model_names:
        model_cls = getattr(schemas, model_name)
        assert issubclass(model_cls, BaseModel)
        assert model_name in ts_interfaces, f"Model {model_name} missing from contracts.ts"

        py_fields = set(model_cls.model_fields.keys())
        ts_fields = ts_interfaces[model_name]
        assert py_fields == ts_fields, (
            f"Field mismatch for {model_name}: python={sorted(py_fields)} vs ts={sorted(ts_fields)}"
        )


def test_five_task_milestone_gate() -> None:
    task_dirs = _iter_harbor_task_dirs()
    seed = json.loads(SEED_PATH.read_text(encoding="utf-8"))
    seed_tasks = seed.get("tasks", [])

    if not _require_five_tasks():
        assert len(task_dirs) >= 1
        assert len(seed_tasks) >= 2
        return

    assert len(task_dirs) >= 5, f"Expected >= 5 Harbor task dirs, found {len(task_dirs)}"
    assert len(seed_tasks) >= 5, f"Expected >= 5 seed tasks, found {len(seed_tasks)}"

    covered_dimensions = {task["dimension"] for task in seed_tasks}
    assert covered_dimensions >= EXPECTED_DIMENSIONS, (
        f"Missing dimensions: {sorted(EXPECTED_DIMENSIONS - covered_dimensions)}"
    )
    assert len({task["taskId"] for task in seed_tasks}) == len(seed_tasks)
    assert len({task["slug"] for task in seed_tasks}) == len(seed_tasks)


def test_frontend_seed_snapshot_matches_seed() -> None:
    """The Studio's offline fallback must be generated from the CLI-verified seed, never hand-edited."""
    import subprocess
    import sys

    root = SEED_PATH.parents[1]
    proc = subprocess.run(
        [sys.executable, str(root / "scripts" / "sync_frontend_seed.py"), "--check"],
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stderr
