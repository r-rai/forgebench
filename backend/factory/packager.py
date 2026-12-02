"""Harbor 0.25.0 task package emitter, linter, and Docker verifier bridge."""

from __future__ import annotations

import json
import os
import pathlib
import re
import subprocess
import sys

from backend.app.schemas import TaskPackageDetail, ValidationEvidence, VariationDimension

from .blueprints import TaskBlueprint
from .cartographer import BASE_COMMIT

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

TEST_SH = """#!/usr/bin/env bash
set -uo pipefail

mkdir -p /logs/verifier

APP_DIR="/logs/artifacts/app"
if [ ! -d "$APP_DIR" ]; then
  APP_DIR="/app"
fi
cd "$APP_DIR"

pip install --no-cache-dir --no-deps --no-build-isolation -e "$APP_DIR" >/dev/null 2>&1 || true

python3 - <<'PY'
import hashlib
import json
import os
import pathlib
import re
import subprocess

app_dir = pathlib.Path(os.getcwd())
tests_dir = pathlib.Path("/tests")
logs_dir = pathlib.Path("/logs/verifier")
f2p_nodes = json.loads((tests_dir / "fail_to_pass.json").read_text())
p2p_files = json.loads((tests_dir / "pass_to_pass.json").read_text())
checksums_file = tests_dir / "p2p_checksums.json"
expected_checksums = json.loads(checksums_file.read_text()) if checksums_file.is_file() else {}

# 1. Verify SHA-256 checksum integrity of baseline pass_to_pass tests
sha256_ok = bool(expected_checksums)
mismatched_files = []
for rel_path, expected_hash in expected_checksums.items():
    target = app_dir / rel_path
    if not target.is_file():
        sha256_ok = False
        mismatched_files.append(f"{rel_path}:missing")
        continue
    actual_hash = hashlib.sha256(target.read_bytes()).hexdigest()
    if actual_hash != expected_hash:
        sha256_ok = False
        mismatched_files.append(f"{rel_path}:modified")

env = os.environ.copy()
env["PYTHONPATH"] = str(app_dir / "src")

# 2. Run regression suite (pass_to_pass) only if checksums match
p2p_ok = False
p2p_passed_count = 0
p2p_proc_out = ""
p2p_proc_err = ""
if sha256_ok:
    p2p_proc = subprocess.run(
        ["pytest", "-q", *p2p_files],
        cwd=app_dir,
        env=env,
        capture_output=True,
        text=True,
    )
    p2p_proc_out = p2p_proc.stdout
    p2p_proc_err = p2p_proc.stderr
    p2p_ok = p2p_proc.returncode == 0
    m = re.search(r"(\\d+)\\s+passed", p2p_proc.stdout)
    p2p_passed_count = int(m.group(1)) if m else (len(p2p_files) if p2p_ok else 0)

# 3. Run each F2P node individually to compute exact fractional reward
f2p_passed = 0
f2p_results = {}
for node in f2p_nodes:
    target = str(tests_dir / node.removeprefix("tests/"))
    proc = subprocess.run(["pytest", "-q", target], cwd=app_dir, env=env, capture_output=True, text=True)
    passed = proc.returncode == 0
    f2p_results[node] = passed
    if passed:
        f2p_passed += 1

f2p_total = len(f2p_nodes)
reward = 0.0 if not (sha256_ok and p2p_ok) else round(f2p_passed / max(f2p_total, 1), 4)

(logs_dir / "reward.txt").write_text(f"{reward}\\n")
(logs_dir / "details.json").write_text(
    json.dumps(
        {
            "reward": reward,
            "p2p_sha256_verified": sha256_ok,
            "mismatched_p2p_files": mismatched_files,
            "p2p_passed": p2p_ok,
            "p2p_passed_count": p2p_passed_count,
            "f2p_passed": f2p_passed,
            "f2p_total": f2p_total,
            "f2p_results": f2p_results,
        },
        indent=2,
    )
    + "\\n"
)
print(
    f"SHA256={'OK' if sha256_ok else 'FAIL'} | P2P={'PASS' if p2p_ok else 'FAIL'} "
    f"| F2P={f2p_passed}/{f2p_total} | reward={reward}"
)
if not sha256_ok:
    print("SHA256 mismatch:", mismatched_files)
if sha256_ok and not p2p_ok:
    print("P2P tail:", p2p_proc_out[-500:], p2p_proc_err[-300:])
PY
"""


def render_task_toml(difficulty: str, tags: list[str]) -> str:
    tags_json = json.dumps(tags)
    return f"""schema_version = "1.4"
artifacts = ["/app"]

[metadata]
author_name = "ForgeBench"
difficulty = "{difficulty}"
category = "feature-development"
repo = "https://github.com/pallets/click"
base_commit = "{BASE_COMMIT}"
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
    return "harbor"


class HarborPackager:
    """Emits, lints, and runs Docker verification for Harbor 0.25.0 task packages."""

    def write_package(
        self,
        output_dir: pathlib.Path,
        blueprint: TaskBlueprint,
        feature_patch: str,
        test_feature_py: str,
        fail_to_pass: list[str],
        p2p_files: list[str],
        p2p_checksums: dict[str, str],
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
        (task_dir / "task.toml").write_text(
            render_task_toml(blueprint.difficulty, blueprint.tags), encoding="utf-8"
        )
        (task_dir / "instruction.md").write_text(
            contract.instruction_md.rstrip() + "\n", encoding="utf-8"
        )

        (env_dir / "Dockerfile").write_text(ENVIRONMENT_DOCKERFILE, encoding="utf-8")

        patch_body = feature_patch if feature_patch.endswith("\n") else feature_patch + "\n"
        (sol_dir / "feature.patch").write_text(patch_body, encoding="utf-8")
        solve_path = sol_dir / "solve.sh"
        solve_path.write_text(SOLVE_SH, encoding="utf-8")
        os.chmod(solve_path, 0o755)

        (tests_dir / "Dockerfile").write_text(TESTS_DOCKERFILE, encoding="utf-8")
        (tests_dir / "test_feature.py").write_text(
            test_feature_py.rstrip() + "\n", encoding="utf-8"
        )
        (tests_dir / "fail_to_pass.json").write_text(
            json.dumps(fail_to_pass, indent=2) + "\n", encoding="utf-8"
        )
        (tests_dir / "pass_to_pass.json").write_text(
            json.dumps(p2p_files, indent=2) + "\n", encoding="utf-8"
        )
        (tests_dir / "p2p_checksums.json").write_text(
            json.dumps(p2p_checksums, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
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
        return TaskPackageDetail(
            taskId=contract.task_id,
            slug=contract.slug,
            title=contract.title,
            dimension=contract.dimension,
            targetModules=contract.target_modules,
            baseCommit=BASE_COMMIT,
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
