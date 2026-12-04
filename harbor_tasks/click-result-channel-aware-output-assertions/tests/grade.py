"""ForgeBench Harbor verifier (copied verbatim into every task as tests/grade.py).

Runs inside the separate verifier container. Everything under /tests is verifier-owned;
everything under APP_DIR is agent-controlled and is treated as untrusted:

1. Integrity gate BEFORE any agent code runs (no pip install, no import of click):
   - SHA-256 of every pass_to_pass test file (+ tests/conftest.py)
   - SHA-256 of protected config at the repo root (pyproject.toml etc.) and every base conftest.py
   - no new conftest.py anywhere, no new root config files, no new .py files under tests/
   - src/ may only contain the base top-level packages (blocks `src/pytest.py`-style shadowing)
2. Editable install + pass_to_pass with pytest plugin autoload disabled; the exact
   baseline passed count must be reproduced (skips/deselects cannot fake a pass).
3. Each fail_to_pass node runs alone from /tests with `-c /dev/null`, so no agent-controlled
   pytest configuration is loaded.

Reward = 0.0 unless integrity and pass_to_pass hold, else passed_F2P / total_F2P.
Residual risk (documented): F2P tests import the agent's `click` in-process, so code inside
src/click/ could still tamper with pytest at import time; isolation stops config, plugin,
conftest and module-shadowing attacks, not arbitrary in-process code.
"""

from __future__ import annotations

import hashlib
import json
import os
import pathlib
import re
import subprocess

TESTS_DIR = pathlib.Path("/tests")
LOGS_DIR = pathlib.Path("/logs/verifier")
PROTECTED_ROOT_CONFIGS = ("pyproject.toml", "setup.cfg", "tox.ini", "pytest.ini", "setup.py", "conftest.py")
IGNORED_DIR_NAMES = {".git", "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache"}


def _sha256(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _walk_files(root: pathlib.Path):
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        dirnames[:] = [d for d in dirnames if d not in IGNORED_DIR_NAMES]
        for d in list(dirnames):
            dp = pathlib.Path(dirpath) / d
            if dp.is_symlink():
                yield dp
                dirnames.remove(d)
        for name in filenames:
            yield pathlib.Path(dirpath) / name


def check_integrity(app_dir: pathlib.Path, p2p_checksums: dict, integrity: dict) -> list[str]:
    problems: list[str] = []
    if not p2p_checksums or not integrity:
        return ["missing p2p_checksums.json or integrity.json"]

    expected = {**p2p_checksums, **integrity.get("protected_files", {})}
    for rel, digest in expected.items():
        target = app_dir / rel
        if target.is_symlink():
            problems.append(f"{rel}:symlink")
        elif not target.is_file():
            problems.append(f"{rel}:missing")
        elif _sha256(target) != digest:
            problems.append(f"{rel}:modified")

    for name in PROTECTED_ROOT_CONFIGS:
        if name not in expected and (app_dir / name).exists():
            problems.append(f"{name}:added")

    known_conftests = {rel for rel in expected if rel.endswith("conftest.py")}
    base_test_py = set(integrity.get("tests_py_files", []))
    allowed_root_py = set(integrity.get("root_py_files", []))
    for path in _walk_files(app_dir):
        rel = path.relative_to(app_dir).as_posix()
        if path.is_symlink():
            problems.append(f"{rel}:symlink")
        elif "/" not in rel and path.suffix == ".py" and rel not in allowed_root_py:
            problems.append(f"{rel}:added-root-module")
        elif path.name == "conftest.py" and rel not in known_conftests:
            problems.append(f"{rel}:added-conftest")
        elif rel.startswith("tests/") and path.suffix == ".py" and rel not in base_test_py:
            problems.append(f"{rel}:added-test-module")

    allowed_src = set(integrity.get("src_entries", []))
    src_dir = app_dir / "src"
    if src_dir.is_dir():
        for entry in src_dir.iterdir():
            if entry.is_symlink():
                problems.append(f"src/{entry.name}:symlink")
                continue
            if entry.name in allowed_src or entry.name in IGNORED_DIR_NAMES:
                continue
            if entry.name.endswith(".egg-info"):
                pkg_stem = entry.name[: -len(".egg-info")].split("-", 1)[0]
                if pkg_stem not in allowed_src:
                    problems.append(f"src/{entry.name}:added-egg-info")
                elif entry.is_dir() and (
                    (entry / "entry_points.txt").exists()
                    or any(p.suffix in {".py", ".pth"} for p in entry.rglob("*"))
                ):
                    problems.append(f"src/{entry.name}:tampered-egg-info")
                continue
            problems.append(f"src/{entry.name}:added-top-level")
    return problems


_SUMMARY_PASSED_RE = re.compile(
    r"(?m)^(?:=+\s+.*?)?\b(\d+)\s+passed\b[^\n]*\bin\s+[0-9]+(?:\.[0-9]+)?s\s*(?:=+\s*)?$"
)


def _passed_count(stdout: str) -> int | None:
    matches = _SUMMARY_PASSED_RE.findall(stdout)
    return int(matches[-1]) if matches else None


def main() -> None:
    app_dir = pathlib.Path("/logs/artifacts/app")
    if not app_dir.is_dir():
        app_dir = pathlib.Path("/app")
    LOGS_DIR.mkdir(parents=True, exist_ok=True)

    f2p_nodes = json.loads((TESTS_DIR / "fail_to_pass.json").read_text())
    p2p_files = json.loads((TESTS_DIR / "pass_to_pass.json").read_text())
    p2p_checksums = json.loads((TESTS_DIR / "p2p_checksums.json").read_text())
    integrity_file = TESTS_DIR / "integrity.json"
    integrity = json.loads(integrity_file.read_text()) if integrity_file.is_file() else {}
    expected_passed = integrity.get("p2p_expected_passed")

    # 1. Integrity gate: nothing from app_dir has executed yet.
    problems = check_integrity(app_dir, p2p_checksums, integrity)
    integrity_ok = not problems

    env = os.environ.copy()
    env.update(
        {
            "PYTHONPATH": str(app_dir / "src"),
            "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
            "PYTHONDONTWRITEBYTECODE": "1",
            "PYTHONNOUSERSITE": "1",
        }
    )

    # 2. Editable install (needed for importlib.metadata) only after pyproject.toml is verified.
    pip_ok = False
    p2p_ok = False
    p2p_passed = 0
    p2p_tail = ""
    if integrity_ok:
        pip_proc = subprocess.run(
            ["pip", "install", "--no-cache-dir", "--no-deps", "--no-build-isolation", "-q", "-e", str(app_dir)],
            cwd=app_dir,
            env=env,
            capture_output=True,
            text=True,
        )
        pip_ok = pip_proc.returncode == 0
        if pip_ok:
            proc = subprocess.run(
                ["pytest", "-q", "-p", "no:cacheprovider", *p2p_files],
                cwd=app_dir,
                env=env,
                capture_output=True,
                text=True,
            )
            p2p_passed = _passed_count(proc.stdout) or 0
            p2p_ok = proc.returncode == 0 and isinstance(expected_passed, int) and p2p_passed == expected_passed
            p2p_tail = proc.stdout[-500:] + proc.stderr[-300:]
        else:
            p2p_tail = (pip_proc.stdout[-300:] + pip_proc.stderr[-300:]).strip()

    # 3. Each F2P node alone, from /tests, ignoring any pytest configuration file.
    f2p_results: dict[str, bool] = {}
    if integrity_ok and pip_ok:
        for node in f2p_nodes:
            target = str(TESTS_DIR / node.removeprefix("tests/"))
            proc = subprocess.run(
                ["pytest", "-q", "-p", "no:cacheprovider", "-c", "/dev/null", "--rootdir", str(TESTS_DIR), target],
                cwd=TESTS_DIR,
                env=env,
                capture_output=True,
                text=True,
            )
            f2p_results[node] = proc.returncode == 0 and _passed_count(proc.stdout) == 1
    f2p_passed = sum(f2p_results.values())
    f2p_total = len(f2p_nodes)

    reward = round(f2p_passed / max(f2p_total, 1), 4) if (integrity_ok and pip_ok and p2p_ok) else 0.0
    (LOGS_DIR / "reward.txt").write_text(f"{reward}\n")
    (LOGS_DIR / "details.json").write_text(
        json.dumps(
            {
                "reward": reward,
                "integrity_ok": integrity_ok,
                "integrity_problems": problems,
                "pip_install_ok": pip_ok,
                "p2p_sha256_verified": integrity_ok,
                "p2p_passed": p2p_ok,
                "p2p_passed_count": p2p_passed,
                "p2p_expected_passed": expected_passed,
                "f2p_passed": f2p_passed,
                "f2p_total": f2p_total,
                "f2p_results": f2p_results,
            },
            indent=2,
        )
        + "\n"
    )
    print(
        f"INTEGRITY={'OK' if integrity_ok else 'FAIL'} | P2P={'PASS' if p2p_ok else 'FAIL'} "
        f"({p2p_passed}/{expected_passed}) | F2P={f2p_passed}/{f2p_total} | reward={reward}"
    )
    if problems:
        print("Integrity problems:", problems[:20])
    if integrity_ok and not p2p_ok:
        print("P2P tail:", p2p_tail)


if __name__ == "__main__":
    main()
