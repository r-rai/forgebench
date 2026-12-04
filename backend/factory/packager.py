"""Harbor 0.25.0 task package emitter, linter, and Docker verifier bridge."""

from __future__ import annotations

import hashlib
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tomllib

from backend.app.schemas import TaskPackageDetail, ValidationEvidence, VariationDimension

from .blueprints import FeatureContract, TaskBlueprint
from .cartographer import BASE_COMMIT
from .profile import RepoProfile, load_profile, profile_for_repo_url

ROOT_DIR = pathlib.Path(__file__).resolve().parents[2]
HARBOR_OUT_ROOT = ROOT_DIR / ".cache" / "harbor-runs"

ENVIRONMENT_DOCKERFILE = f"""FROM python:3.12-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends git less \\
    && rm -rf /var/lib/apt/lists/*

RUN git clone https://github.com/pallets/click.git /app \\
    && git checkout {BASE_COMMIT} \\
    && pip install --no-cache-dir -e . pytest==8.4.1
"""

TESTS_DOCKERFILE = """FROM python:3.12-slim

RUN apt-get update && apt-get install -y --no-install-recommends less \\
    && rm -rf /var/lib/apt/lists/* \\
    && pip install --no-cache-dir pytest==8.4.1 flit-core==3.12.0

WORKDIR /app

COPY . /tests/
"""

SOLVE_SH = """#!/usr/bin/env bash
set -euo pipefail

cd /app
git apply /solution/feature.patch
"""

TASK_GITIGNORE = """# Git
.git/

# OS
.DS_Store

# Python
__pycache__/
*.pyc
*.egg-info/
.venv/
.ruff_cache/
.mypy_cache/
.pytest_cache/

# Node
node_modules/

# Secrets
.env

# Harbor
dist.tar.gz
"""

# All grading logic lives in tests/grade.py (backend/factory/templates/grade.py) so it can be
# read, linted, and hardened; `python3 -I` keeps PYTHONPATH and the script dir off sys.path.
TEST_SH = """#!/usr/bin/env bash
set -uo pipefail

mkdir -p /logs/verifier
cd /tests
python3 -I /tests/grade.py
"""

GRADE_PY = (pathlib.Path(__file__).resolve().parent / "templates" / "grade.py").read_text(
    encoding="utf-8"
)
FB_STRUCTURE_PY = (pathlib.Path(__file__).resolve().parent / "templates" / "fb_structure.py").read_text(
    encoding="utf-8"
)

PROTECTED_ROOT_CONFIGS = ("pyproject.toml", "setup.cfg", "tox.ini", "pytest.ini", "setup.py", "conftest.py")


def build_integrity_manifest(
    repo_path: pathlib.Path, base_commit: str, p2p_expected_passed: int
) -> dict:
    """Describe the untouched base checkout so tests/grade.py can reject tampering."""

    def _git(*args: str) -> subprocess.CompletedProcess[bytes]:
        return subprocess.run(
            ["git", "-C", str(repo_path), *args], capture_output=True, timeout=30
        )

    listing = _git("ls-tree", "-r", "--name-only", base_commit)
    if listing.returncode != 0:
        raise RuntimeError(f"cannot list {base_commit} in {repo_path}: {listing.stderr!r}")
    files = listing.stdout.decode().splitlines()

    protected: dict[str, str] = {}
    for rel in files:
        if rel in PROTECTED_ROOT_CONFIGS or rel.endswith("/conftest.py"):
            blob = _git("show", f"{base_commit}:{rel}")
            if blob.returncode == 0:
                protected[rel] = hashlib.sha256(blob.stdout).hexdigest()

    return {
        "base_commit": base_commit,
        "p2p_expected_passed": p2p_expected_passed,
        "protected_files": dict(sorted(protected.items())),
        "root_py_files": sorted(f for f in files if "/" not in f and f.endswith(".py")),
        "tests_py_files": sorted(f for f in files if f.startswith("tests/") and f.endswith(".py")),
        "src_entries": sorted({f.split("/")[1] for f in files if f.startswith("src/") and f.count("/") >= 1}),
    }


def render_bugfix_environment_dockerfile(profile: RepoProfile | None = None) -> str:
    """8.7 History-scrubbed Dockerfile for bug-fix environments with base.patch baked in."""
    prof = profile or load_profile("click")
    extra = (" " + " ".join(prof.extra_test_deps)) if prof.extra_test_deps else ""
    return (
        f"FROM python:{prof.python_version}-slim\n\n"
        "WORKDIR /app\n\n"
        "RUN apt-get update && apt-get install -y --no-install-recommends git less \\\n"
        "    && rm -rf /var/lib/apt/lists/*\n\n"
        "COPY base.patch /tmp/base.patch\n"
        f"RUN git clone {prof.clone_url} /app && cd /app && git checkout {prof.base_commit} \\\n"
        "    && git apply /tmp/base.patch && rm /tmp/base.patch \\\n"
        "    && rm -rf .git && git init -q && git add -A \\\n"
        "    && git -c user.name=ForgeBench -c user.email=forgebench@localhost commit -qm \"Initial import\" \\\n"
        f"    && pip install --no-cache-dir -e . pytest=={prof.pytest_version}{extra}\n"
    )


def render_task_toml(
    difficulty: str,
    tags: list[str],
    extra_metadata: dict | None = None,
    profile: RepoProfile | None = None,
) -> str:
    prof = profile or load_profile("click")
    tags_json = json.dumps(tags)
    filtered_extra: dict = {}
    for k, v in (extra_metadata or {}).items():
        if v is None:
            continue
        if k == "task_type" and v == "feature":
            continue
        if k == "instruction_style" and v == "technical":
            continue
        filtered_extra[k] = v
    extra_lines = ""
    if filtered_extra:
        rendered = []
        for k, v in filtered_extra.items():
            if isinstance(v, dict):
                pairs = ", ".join(f"{dk} = {json.dumps(dv)}" for dk, dv in v.items())
                rendered.append(f"{k} = {{{pairs}}}")
            else:
                rendered.append(f"{k} = {json.dumps(v)}")
        if rendered:
            extra_lines = "\n" + "\n".join(rendered)
    category = "bug-fix" if (extra_metadata or {}).get("task_type") == "bugfix" else "feature-development"
    return f"""schema_version = "1.4"
artifacts = ["/app"]

[metadata]
author_name = "ForgeBench"
difficulty = "{difficulty}"
category = "{category}"
repo = "{prof.repo_url}"
base_commit = "{prof.base_commit}"{extra_lines}
tags = {tags_json}

[verifier]
timeout_sec = 300.0
environment_mode = "separate"
collect = []

[verifier.env]

[agent]
timeout_sec = 600.0

[environment]
network_mode = "no-network"
build_timeout_sec = 600.0
os = "linux"
cpus = 2
memory_mb = 2048
storage_mb = 4096
mcp_servers = []

[environment.env]

[solution.env]
"""


def _find_harbor_bin() -> str:
    venv_harbor = ROOT_DIR / ".venv" / "bin" / "harbor"
    if venv_harbor.is_file():
        return str(venv_harbor)
    py_harbor = pathlib.Path(sys.executable).resolve().parent / "harbor"
    if py_harbor.is_file():
        return str(py_harbor)
    return shutil.which("harbor") or "harbor"


class HarborPackager:
    """Emits, lints, and runs Docker verification for Harbor 0.25.0 task packages."""

    def __init__(self, profile: RepoProfile | None = None) -> None:
        self.profile = profile or load_profile("click")

    def write_package(
        self,
        output_dir: pathlib.Path,
        blueprint: TaskBlueprint,
        feature_patch: str,
        test_feature_py: str,
        fail_to_pass: list[str],
        p2p_files: list[str],
        p2p_checksums: dict[str, str],
        integrity: dict,
        extra_tags: list[str] | None = None,
        extra_metadata: dict | None = None,
        base_patch: str | None = None,
    ) -> pathlib.Path:
        contract = blueprint.contract
        task_dir = output_dir / contract.slug
        env_dir = task_dir / "environment"
        sol_dir = task_dir / "solution"
        tests_dir = task_dir / "tests"
        for d in (task_dir, env_dir, sol_dir, tests_dir):
            d.mkdir(parents=True, exist_ok=True)

        (task_dir / ".gitignore").write_text(TASK_GITIGNORE, encoding="utf-8")
        (task_dir / "README.md").write_text(
            f"# harbor_tasks/{contract.slug}\n", encoding="utf-8"
        )
        tags = list(blueprint.tags)
        for tag in extra_tags or ():
            if tag not in tags:
                tags.append(tag)
        merged_meta = dict(extra_metadata or {})
        if contract.task_type != "feature":
            merged_meta.setdefault("task_type", contract.task_type)
        if contract.instruction_style != "technical":
            merged_meta.setdefault("instruction_style", contract.instruction_style)
        (task_dir / "task.toml").write_text(
            render_task_toml(
                blueprint.difficulty,
                tags,
                extra_metadata=merged_meta or None,
                profile=self.profile,
            ),
            encoding="utf-8",
        )
        (task_dir / "instruction.md").write_text(
            contract.instruction_md.rstrip() + "\n", encoding="utf-8"
        )

        if base_patch and base_patch.strip():
            bp_body = base_patch if base_patch.endswith("\n") else base_patch + "\n"
            (env_dir / "base.patch").write_text(bp_body, encoding="utf-8")
            (env_dir / "Dockerfile").write_text(
                render_bugfix_environment_dockerfile(self.profile), encoding="utf-8"
            )
        else:
            (env_dir / "Dockerfile").write_text(
                self.profile.render_environment_dockerfile(), encoding="utf-8"
            )

        patch_body = feature_patch if feature_patch.endswith("\n") else feature_patch + "\n"
        (sol_dir / "feature.patch").write_text(patch_body, encoding="utf-8")
        solve_path = sol_dir / "solve.sh"
        solve_path.write_text(SOLVE_SH, encoding="utf-8")
        os.chmod(solve_path, 0o755)

        (tests_dir / "Dockerfile").write_text(
            self.profile.render_tests_dockerfile(TESTS_DOCKERFILE), encoding="utf-8"
        )
        (tests_dir / "test_feature.py").write_text(
            test_feature_py.rstrip() + "\n", encoding="utf-8"
        )
        if contract.task_type == "refactor":
            (tests_dir / "fb_structure.py").write_text(FB_STRUCTURE_PY, encoding="utf-8")
        (tests_dir / "fail_to_pass.json").write_text(
            json.dumps(fail_to_pass, indent=2) + "\n", encoding="utf-8"
        )
        (tests_dir / "pass_to_pass.json").write_text(
            json.dumps(p2p_files, indent=2) + "\n", encoding="utf-8"
        )
        (tests_dir / "p2p_checksums.json").write_text(
            json.dumps(p2p_checksums, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
        (tests_dir / "integrity.json").write_text(
            json.dumps(integrity, indent=2) + "\n", encoding="utf-8"
        )
        (tests_dir / "grade.py").write_text(GRADE_PY, encoding="utf-8")
        test_sh_path = tests_dir / "test.sh"
        test_sh_path.write_text(TEST_SH, encoding="utf-8")
        os.chmod(test_sh_path, 0o755)

        return task_dir

    def run_harbor_lint(self, task_dir: pathlib.Path) -> tuple[bool, str]:
        harbor_bin = _find_harbor_bin()
        proc = subprocess.run(
            [harbor_bin, "lint", str(task_dir)],
            capture_output=True,
            text=True,
            timeout=60,
        )
        output = (proc.stdout + "\n" + proc.stderr).strip()
        return proc.returncode == 0, output

    def run_harbor_docker(
        self,
        task_dir: pathlib.Path,
        agent: str,
        out_root: pathlib.Path | None = None,
    ) -> dict:
        harbor_bin = _find_harbor_bin()
        dest = (out_root or HARBOR_OUT_ROOT) / f"{task_dir.name}-{agent}"
        dest.mkdir(parents=True, exist_ok=True)
        proc = subprocess.run(
            [
                harbor_bin,
                "run",
                "-p",
                str(task_dir),
                "-a",
                agent,
                "-k",
                "1",
                "-o",
                str(dest),
                "--no-delete",
                "-y",
            ],
            capture_output=True,
            text=True,
            timeout=600,
        )
        reward_files = sorted(
            dest.rglob("verifier/reward.txt"),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
        details_files = sorted(
            dest.rglob("verifier/details.json"),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
        reward = None
        details = {}
        if reward_files:
            try:
                reward = float(reward_files[0].read_text(encoding="utf-8").strip())
            except ValueError:
                reward = None
        if details_files:
            try:
                details = json.loads(details_files[0].read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                details = {}
        return {
            "returncode": proc.returncode,
            "reward": reward,
            "details": details,
            "out_dir": str(dest),
            "stdout": proc.stdout,
            "stderr": proc.stderr,
        }

    def load_package_detail(
        self,
        task_dir: pathlib.Path,
        blueprint: TaskBlueprint,
        validation: ValidationEvidence,
    ) -> TaskPackageDetail:
        contract = blueprint.contract
        p2p_list = json.loads(
            (task_dir / "tests" / "pass_to_pass.json").read_text(encoding="utf-8")
        )
        f2p_list = json.loads(
            (task_dir / "tests" / "fail_to_pass.json").read_text(encoding="utf-8")
        )
        toml_meta = tomllib.loads((task_dir / "task.toml").read_text(encoding="utf-8")).get("metadata", {})
        base_patch_file = task_dir / "environment" / "base.patch"
        base_patch_txt = base_patch_file.read_text(encoding="utf-8") if base_patch_file.is_file() else None
        raw_rm = toml_meta.get("refactor_metrics")
        if isinstance(raw_rm, str):
            try:
                raw_rm = json.loads(raw_rm)
            except json.JSONDecodeError:
                raw_rm = None
        refactor_metrics = (
            {str(k): int(v) for k, v in raw_rm.items()}
            if isinstance(raw_rm, dict)
            else None
        )
        return TaskPackageDetail(
            taskId=contract.task_id,
            slug=contract.slug,
            title=contract.title,
            dimension=contract.dimension,
            targetModules=contract.target_modules,
            baseCommit=self.profile.base_commit,
            instructionMd=(task_dir / "instruction.md").read_text(encoding="utf-8"),
            taskToml=(task_dir / "task.toml").read_text(encoding="utf-8"),
            dockerfile=(task_dir / "environment" / "Dockerfile").read_text(
                encoding="utf-8"
            ),
            featurePatch=(task_dir / "solution" / "feature.patch").read_text(
                encoding="utf-8"
            ),
            solveSh=(task_dir / "solution" / "solve.sh").read_text(encoding="utf-8"),
            testFeaturePy=(task_dir / "tests" / "test_feature.py").read_text(
                encoding="utf-8"
            ),
            testSh=(task_dir / "tests" / "test.sh").read_text(encoding="utf-8"),
            failToPass=f2p_list,
            passToPassCount=validation.p2pTotal or len(p2p_list),
            validation=validation,
            taskType=str(toml_meta.get("task_type") or getattr(contract, "task_type", "feature")),
            instructionStyle=str(toml_meta.get("instruction_style") or getattr(contract, "instruction_style", "technical")),
            basePatch=base_patch_txt,
            bugSource=str(toml_meta["bug_source"]) if toml_meta.get("bug_source") else None,
            bugClass=str(toml_meta["bug_class"]) if toml_meta.get("bug_class") else None,
            refactorMetrics=refactor_metrics,
        )

    @staticmethod
    def infer_dimension_from_task_toml(task_dir: pathlib.Path) -> VariationDimension | None:
        raw = (task_dir / "task.toml").read_text(encoding="utf-8")
        m = re.search(r"tags\s*=\s*\[([^\]]+)\]", raw)
        if not m:
            return None
        tags_raw = m.group(1)
        mapping: dict[str, VariationDimension] = {
            "constraints": "constraints",
            "param-types": "param_types",
            "param_types": "param_types",
            "formatting": "formatting",
            "lifecycle": "lifecycle",
            "testing": "testing",
        }
        for key, dim in mapping.items():
            if key in tags_raw:
                return dim
        return None

    @classmethod
    def load_generated_blueprint(
        cls,
        task_dir: pathlib.Path,
        profile: RepoProfile | None = None,
    ) -> TaskBlueprint:
        """Reconstruct a TaskBlueprint from an on-disk generated Harbor package."""
        toml_data = tomllib.loads((task_dir / "task.toml").read_text(encoding="utf-8"))
        meta = toml_data.get("metadata", {})
        resolved_profile = profile or (
            profile_for_repo_url(str(meta.get("repo", ""))) if meta.get("repo") else None
        )
        pkg_name = resolved_profile.package if resolved_profile else "click"
        dim = cls.infer_dimension_from_task_toml(task_dir) or "constraints"
        instruction_md = (task_dir / "instruction.md").read_text(encoding="utf-8")
        feature_patch = (task_dir / "solution" / "feature.patch").read_text(encoding="utf-8")
        test_feature_py = (task_dir / "tests" / "test_feature.py").read_text(encoding="utf-8")
        f2p_list = json.loads((task_dir / "tests" / "fail_to_pass.json").read_text(encoding="utf-8"))

        title = task_dir.name
        for line in instruction_md.splitlines():
            s = line.strip()
            if s.startswith("# "):
                title = s[2:].strip().removeprefix("Feature:").strip()
                break

        target_modules: list[str] = []
        for m in re.finditer(r"^diff --git a/(\S+) b/(\S+)", feature_patch, re.MULTILINE):
            mod = m.group(2)
            if mod not in target_modules:
                target_modules.append(mod)

        proposed_symbols = [
            str(s) for s in (meta.get("proposed_symbols") or []) if str(s).strip()
        ]
        if not proposed_symbols:
            for m in re.finditer(r"^\+\s*(?:def|class)\s+([A-Za-z][A-Za-z0-9_]*)", feature_patch, re.MULTILINE):
                sym = m.group(1)
                if sym not in proposed_symbols:
                    proposed_symbols.append(sym)

        tags = [str(t) for t in (meta.get("tags") or ["python", pkg_name, dim, "generated"])]
        task_id = str(meta.get("task_id") or task_dir.name)
        difficulty = str(meta.get("difficulty") or "medium")

        task_type = str(meta.get("task_type") or "feature")
        instruction_style = str(meta.get("instruction_style") or "technical")
        contract = FeatureContract(
            task_id=task_id,
            slug=task_dir.name,
            title=title,
            dimension=dim,
            target_modules=target_modules,
            proposed_symbols=proposed_symbols,
            public_api_contract=[],
            error_contracts=[],
            instruction_md=instruction_md,
            task_type=task_type if task_type in ("feature", "bugfix", "refactor") else "feature",  # type: ignore[arg-type]
            instruction_style=instruction_style if instruction_style in ("technical", "business") else "technical",  # type: ignore[arg-type]
        )
        return TaskBlueprint(
            contract=contract,
            difficulty=difficulty,
            tags=tags,
            feature_patch=feature_patch,
            test_feature_py=test_feature_py,
            fail_to_pass=f2p_list,
        )
