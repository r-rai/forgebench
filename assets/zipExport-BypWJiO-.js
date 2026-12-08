const E={s0:{content:`# Git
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
`,executable:!1},s1:{content:`FROM python:3.12-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends git less \\
    && rm -rf /var/lib/apt/lists/*

RUN git clone https://github.com/pallets/click.git /app \\
    && git checkout cf19179e8e2fd54c601378cec9e0d21bb12b6fb1 \\
    && pip install --no-cache-dir -e . pytest==8.4.1
`,executable:!1},s2:{content:`#!/usr/bin/env bash
set -euo pipefail

cd /app
git apply /solution/feature.patch
`,executable:!0},s3:{content:`FROM python:3.12-slim

RUN apt-get update && apt-get install -y --no-install-recommends less \\
    && rm -rf /var/lib/apt/lists/* \\
    && pip install --no-cache-dir pytest==8.4.1 flit-core==3.12.0

WORKDIR /app

COPY . /tests/
`,executable:!1},s4:{content:`"""ForgeBench Harbor verifier (copied verbatim into every task as tests/grade.py).

Runs inside the separate verifier container. Everything under /tests is verifier-owned;
everything under APP_DIR is agent-controlled and is treated as untrusted:

1. Integrity gate BEFORE any agent code runs (no pip install, no import of click):
   - SHA-256 of every pass_to_pass test file (+ tests/conftest.py)
   - SHA-256 of protected config at the repo root (pyproject.toml etc.) and every base conftest.py
   - no new conftest.py anywhere, no new root config files, no new .py files under tests/
   - src/ may only contain the base top-level packages (blocks \`src/pytest.py\`-style shadowing)
2. Editable install + pass_to_pass with pytest plugin autoload disabled; the exact
   baseline passed count must be reproduced (skips/deselects cannot fake a pass).
3. Each fail_to_pass node runs alone from /tests with \`-c /dev/null\`, so no agent-controlled
   pytest configuration is loaded.

Reward = 0.0 unless integrity and pass_to_pass hold, else passed_F2P / total_F2P.
Residual risk (documented): F2P tests import the agent's \`click\` in-process, so code inside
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
    r"(?m)^(?:=+\\s+.*?)?\\b(\\d+)\\s+passed\\b[^\\n]*\\bin\\s+[0-9]+(?:\\.[0-9]+)?s\\s*(?:=+\\s*)?$"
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
    (LOGS_DIR / "reward.txt").write_text(f"{reward}\\n")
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
        + "\\n"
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
`,executable:!1},s5:{content:`{
  "base_commit": "cf19179e8e2fd54c601378cec9e0d21bb12b6fb1",
  "p2p_expected_passed": 2434,
  "protected_files": {
    "pyproject.toml": "065139a409d3a70ebc14d554922e9dbc8a2d0f05ab751b9d7425e1c067aae074",
    "tests/conftest.py": "192be82444d6048fd222e2d73cd5c3bec768d65c6e10c0ffc230f307f363590b"
  },
  "root_py_files": [],
  "tests_py_files": [
    "tests/conftest.py",
    "tests/test_abort_interrupt.py",
    "tests/test_arguments.py",
    "tests/test_basic.py",
    "tests/test_chain.py",
    "tests/test_command_decorators.py",
    "tests/test_commands.py",
    "tests/test_compat.py",
    "tests/test_context.py",
    "tests/test_custom_classes.py",
    "tests/test_defaults.py",
    "tests/test_deprecations.py",
    "tests/test_exceptions/__init__.py",
    "tests/test_exceptions/test_FileError.py",
    "tests/test_formatting.py",
    "tests/test_imports.py",
    "tests/test_info_dict.py",
    "tests/test_normalization.py",
    "tests/test_options.py",
    "tests/test_parser.py",
    "tests/test_shell_completion.py",
    "tests/test_stream_lifecycle.py",
    "tests/test_termui.py",
    "tests/test_testing.py",
    "tests/test_types/__init__.py",
    "tests/test_types/test_Choice.py",
    "tests/test_types/test_File.py",
    "tests/test_types/test_FloatRange.py",
    "tests/test_types/test_FuncParamType.py",
    "tests/test_types/test_IntRange.py",
    "tests/test_types/test_ParamType.py",
    "tests/test_types/test_Path.py",
    "tests/test_types/test_convert_type.py",
    "tests/test_utils/__init__.py",
    "tests/test_utils/test_KeepOpenFile.py",
    "tests/test_utils/test_LazyFile.py",
    "tests/test_utils/test__detect_program_name.py",
    "tests/test_utils/test__expand_args.py",
    "tests/test_utils/test_confirm.py",
    "tests/test_utils/test_echo.py",
    "tests/test_utils/test_echo_via_pager.py",
    "tests/test_utils/test_format_filename.py",
    "tests/test_utils/test_make_default_short_help.py",
    "tests/test_utils/test_open_file.py",
    "tests/test_utils/test_prompt.py",
    "tests/test_utils/test_sentinel.py",
    "tests/test_utils/test_style.py",
    "tests/typing/typing_aliased_group.py",
    "tests/typing/typing_confirmation_option.py",
    "tests/typing/typing_edit.py",
    "tests/typing/typing_group_kw_options.py",
    "tests/typing/typing_help_option.py",
    "tests/typing/typing_options.py",
    "tests/typing/typing_password_option.py",
    "tests/typing/typing_path.py",
    "tests/typing/typing_progressbar.py",
    "tests/typing/typing_prompt.py",
    "tests/typing/typing_simple_example.py",
    "tests/typing/typing_version_option.py"
  ],
  "src_entries": [
    "click"
  ]
}
`,executable:!1},s6:{content:`{
  "tests/conftest.py": "192be82444d6048fd222e2d73cd5c3bec768d65c6e10c0ffc230f307f363590b",
  "tests/test_abort_interrupt.py": "4c3028bc1853a51590d632a068491485df8aab8fce373a99d3407dd2ad1fd8a2",
  "tests/test_arguments.py": "81cbd0411afd4ba5b1f55f525dfc6a33b867be350cdd63636e3f40a89c8d9da4",
  "tests/test_basic.py": "426d272517757ff8f202ffba9d1964645ca3e553a80d162bc82bacdd430392f0",
  "tests/test_chain.py": "32247d8a208c84e571a89e87cbce389cc9aac08e98ece741c7d53fca0c63d881",
  "tests/test_command_decorators.py": "234ede359da2839923af2436056680bab68bdba622bf596452bbfbe1e1cfd6fa",
  "tests/test_commands.py": "96e2be17eb2b8275c0feb022ab8351f6d2c80e5ac44a1e07796b3e2f086638f8",
  "tests/test_compat.py": "6f697f0112a67a62d2d6daf038f9a4934210bd583881fba773ed83fdbdb10c19",
  "tests/test_context.py": "4d381781fe658fc99f3f04e083a01b51868171cb5b99436e1235281e0b518736",
  "tests/test_custom_classes.py": "9d403c3b960ca927170645dcb144db33eb42c705208b6fa3b235c54889eee8e0",
  "tests/test_defaults.py": "c02b88eefe0730b57738348be673db3623158807836b9c2454a7eb79d302e9d0",
  "tests/test_deprecations.py": "1b384f420f17b274e9552386da4e2b94643349b79219f84fa0b0fe5c0d842a0a",
  "tests/test_exceptions/test_FileError.py": "e7f41a4a972295091744c34d6a8696bf5418d328b9577f0ccc6aee73d4bb1864",
  "tests/test_formatting.py": "1b1acb19eefa7ca692d6af10d8f39e690d410adc633360111f37310312304012",
  "tests/test_imports.py": "77357638cb04fda1e89abd7c4d3caf54194982270938fed8ca9029965ed5477b",
  "tests/test_info_dict.py": "11cf88b0a4e6989dab1e1c1101266ba48f281f56f1062a6e38189b47e1fa1b21",
  "tests/test_normalization.py": "5619fb315c33b79976693893dde41e84cd5e806e0c3e5bea15346f0fafa934e0",
  "tests/test_options.py": "be0c610c8a6ee0fc5d1187094a0f2051b53e3f706bcda572fc684eb721efffc3",
  "tests/test_parser.py": "9e3a95fb896166e23bb8070de55a7d81a72a95c0b4909da659e54274b1615069",
  "tests/test_shell_completion.py": "d45f0b1b42850463a3a07273989518d477f8b19c4ca0d8ef74dc29c309276bd8",
  "tests/test_stream_lifecycle.py": "c36fbe184f4bff7e6c1ce2fdd10f750a1eb2e5c1f5287084c04cf4a8d2d4b935",
  "tests/test_termui.py": "c49f423064842109a4318d6901de8fcb1a73be7ad6d751d58374b9a9fe6542f0",
  "tests/test_testing.py": "e2a9dfff8d770ed320141cff363f1d0611dea66a9981383b2d6a39d1d5152d11",
  "tests/test_types/test_Choice.py": "00398174bd05739ea5feff67cec1c87d7cabe77368d0c9c79a88289bfc60a435",
  "tests/test_types/test_File.py": "b443f6b8709a6e3901a80f18b9b68d2ae8733f1fda0802d43b5e435b3c972422",
  "tests/test_types/test_FloatRange.py": "b2744a9ada9809ae7331e7d203b21917b313073968ada6d5cb71f04bdc3a4bfe",
  "tests/test_types/test_FuncParamType.py": "ff71310ada46542d4767bce3c4fce55e7bdc066e69c9a0daadc59ee8cec9f2a2",
  "tests/test_types/test_IntRange.py": "b986a2438d9e41724153c7c60b64f23854f9732eb00d22c13d2f8e116f75d7eb",
  "tests/test_types/test_ParamType.py": "9ba1c6607699c2a549927d95bbcc3f270bbf1c92b44a1092be6fc2cf9be79eaa",
  "tests/test_types/test_Path.py": "d89c66c6c3dab685fb14ff32fb273d740a0c8a2e5fa6b5e1b6384eb80b0fc05d",
  "tests/test_types/test_convert_type.py": "230b310b02310195d5cec6f1e4249f563c545249128a2d23b76774c3b9758c3d",
  "tests/test_utils/test_KeepOpenFile.py": "cf78133881a317725a200ea7175fc6ea2e10553114f4647c7c00d0ef44e257db",
  "tests/test_utils/test_LazyFile.py": "d279f5f2c835167c0af587ac0399f7248e6a4887152701f6463278f46bca5f96",
  "tests/test_utils/test__detect_program_name.py": "a1576feac3cb21c61871b22d25d3a14d9c4aebb84558347aa5d195b965053f46",
  "tests/test_utils/test__expand_args.py": "053964b08e615adbbd22eb0d9f380a71d3ea3124ac8e284635790f459df9ee94",
  "tests/test_utils/test_confirm.py": "0b4cad2a99a48421342f65c313e0d21a00ecbe14401c559c8f381e9e4ae99c2b",
  "tests/test_utils/test_echo.py": "6cdb48f484132e42311548c1e37aed8feb385ab3face412ab955a12cb54610e9",
  "tests/test_utils/test_echo_via_pager.py": "df5e4ad23c8a0ea72fd88154323f6bc20f300c7098959ebecbd91ace7deeb98c",
  "tests/test_utils/test_format_filename.py": "d961c6fa256ab170dc6939b059ab63ad91ac8ae545459130780b2b15fbd1498f",
  "tests/test_utils/test_make_default_short_help.py": "0aef0e5d3dc10c7ab6f2f09f3177f99d7d31664968d881b4b6f009af5bd11b2c",
  "tests/test_utils/test_open_file.py": "d42a97682952291cd20d73a1f54f8b5500f63675b643c7db82e8bc4265f3de5d",
  "tests/test_utils/test_prompt.py": "5112b833b5befd5303972ef5319939dbb54ab89d31a4c90943f6ef631cf0c11e",
  "tests/test_utils/test_sentinel.py": "7d37d0d6341d70972ad09d4178a3fd92f28de40e0ccd573230daaed2b6f31599",
  "tests/test_utils/test_style.py": "b103de00a8e5f72e4e649018fb6610ac260b8be2696cf3713f60e681197bcb50"
}
`,executable:!1},s7:{content:`[
  "tests/test_abort_interrupt.py",
  "tests/test_arguments.py",
  "tests/test_basic.py",
  "tests/test_chain.py",
  "tests/test_command_decorators.py",
  "tests/test_commands.py",
  "tests/test_compat.py",
  "tests/test_context.py",
  "tests/test_custom_classes.py",
  "tests/test_defaults.py",
  "tests/test_deprecations.py",
  "tests/test_exceptions/test_FileError.py",
  "tests/test_formatting.py",
  "tests/test_imports.py",
  "tests/test_info_dict.py",
  "tests/test_normalization.py",
  "tests/test_options.py",
  "tests/test_parser.py",
  "tests/test_shell_completion.py",
  "tests/test_stream_lifecycle.py",
  "tests/test_termui.py",
  "tests/test_testing.py",
  "tests/test_types/test_Choice.py",
  "tests/test_types/test_File.py",
  "tests/test_types/test_FloatRange.py",
  "tests/test_types/test_FuncParamType.py",
  "tests/test_types/test_IntRange.py",
  "tests/test_types/test_ParamType.py",
  "tests/test_types/test_Path.py",
  "tests/test_types/test_convert_type.py",
  "tests/test_utils/test_KeepOpenFile.py",
  "tests/test_utils/test_LazyFile.py",
  "tests/test_utils/test__detect_program_name.py",
  "tests/test_utils/test__expand_args.py",
  "tests/test_utils/test_confirm.py",
  "tests/test_utils/test_echo.py",
  "tests/test_utils/test_echo_via_pager.py",
  "tests/test_utils/test_format_filename.py",
  "tests/test_utils/test_make_default_short_help.py",
  "tests/test_utils/test_open_file.py",
  "tests/test_utils/test_prompt.py",
  "tests/test_utils/test_sentinel.py",
  "tests/test_utils/test_style.py"
]
`,executable:!1},s8:{content:`#!/usr/bin/env bash
set -uo pipefail

mkdir -p /logs/verifier
cd /tests
python3 -I /tests/grade.py
`,executable:!0},s9:{content:`FROM python:3.12-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends git less \\
    && rm -rf /var/lib/apt/lists/*

COPY base.patch /tmp/base.patch
RUN git clone https://github.com/pallets/click.git /app && cd /app && git checkout cf19179e8e2fd54c601378cec9e0d21bb12b6fb1 \\
    && git apply /tmp/base.patch && rm /tmp/base.patch \\
    && rm -rf .git && git init -q && git add -A \\
    && git -c user.name=ForgeBench -c user.email=forgebench@localhost commit -qm "Initial import" \\
    && pip install --no-cache-dir -e . pytest==8.4.1
`,executable:!1},s10:{content:`FROM python:3.12-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends git less \\
    && rm -rf /var/lib/apt/lists/*

RUN git clone https://github.com/marshmallow-code/marshmallow.git /app \\
    && git checkout a38b7f6842042e65fd1a485ed152ca99f87880c0 \\
    && pip install --no-cache-dir -e . pytest==8.4.1 simplejson==4.3.0 flit-core==4.2.0
`,executable:!1},s11:{content:`FROM python:3.12-slim

RUN apt-get update && apt-get install -y --no-install-recommends less \\
    && rm -rf /var/lib/apt/lists/* \\
    && pip install --no-cache-dir pytest==8.4.1 flit-core==4.2.0 simplejson==4.3.0

WORKDIR /app

COPY . /tests/
`,executable:!1},s12:{content:`{
  "base_commit": "a38b7f6842042e65fd1a485ed152ca99f87880c0",
  "p2p_expected_passed": 1192,
  "protected_files": {
    "pyproject.toml": "60b75cf8b9fcd58af056090b42090949b354db5a85ba5a444e65fff07d1e6147",
    "tests/conftest.py": "8a6e204dade8798c79bd6f51b5343c7f439316afe7a9e5225265ddec4d185057",
    "tox.ini": "b8f6192739057d54ce4a8db5ec3f55548d4d9964d1a0cd905b130bbaf1a7ec9d"
  },
  "root_py_files": [],
  "tests_py_files": [
    "tests/__init__.py",
    "tests/base.py",
    "tests/conftest.py",
    "tests/foo_serializer.py",
    "tests/mypy_test_cases/test_class_registry.py",
    "tests/mypy_test_cases/test_schema.py",
    "tests/mypy_test_cases/test_validation_error.py",
    "tests/test_context.py",
    "tests/test_decorators.py",
    "tests/test_deserialization.py",
    "tests/test_error_store.py",
    "tests/test_exceptions.py",
    "tests/test_fields.py",
    "tests/test_options.py",
    "tests/test_registry.py",
    "tests/test_schema.py",
    "tests/test_serialization.py",
    "tests/test_utils.py",
    "tests/test_validate.py"
  ],
  "src_entries": [
    "marshmallow"
  ]
}
`,executable:!1},s13:{content:`{
  "tests/conftest.py": "8a6e204dade8798c79bd6f51b5343c7f439316afe7a9e5225265ddec4d185057",
  "tests/test_context.py": "bc61a1b174d0d7989271d03a7f1f0a3b87de30432d659110ce19aa8c5d6450e7",
  "tests/test_decorators.py": "3a54f3f7811a0e887d54a625fba273b4c3d5bcb9c14fca538e3bd04e0b99bb31",
  "tests/test_deserialization.py": "ae87c28a37a91c8fb88c5e3de5c4aeb9567b35daf7a159f63d36363640cb0b93",
  "tests/test_error_store.py": "2a853840c2ea55199ecf3378e5f8b959653062ac3b97edcbac41bed316d8a5f9",
  "tests/test_exceptions.py": "bf954d10a9e9f04b0ee3fcfff18489853fa8f3ccf3f88cc84f35d96655609b77",
  "tests/test_fields.py": "9e38263a61a18ca553987c5d54fc907ec002a3b2a6a9a8b17bbae292e2504f95",
  "tests/test_options.py": "fa082be0d94ac0aefea9e3a3776ae825fdde936aeb09b722cb3d759a3b9dca06",
  "tests/test_registry.py": "78ae8b05c788c3612a4a71f6f2f6f6b7b0660f9f171f12f52d223e06d8dbfcfa",
  "tests/test_schema.py": "6fbcb8b2e2cd16584f71ebac4532f63bb6bf0a5605055928ad37483beb49cad8",
  "tests/test_serialization.py": "a32d3cfca7594db21a0c530205518092715f751ea41ea57e9c09680ebfea3235",
  "tests/test_utils.py": "3f6d5a22032a1196a2dc35739b8c77175e80d98673e5359ac26ba36d8f9330f8",
  "tests/test_validate.py": "b7ad44c81288170e1b45743269bf7c00f2b76f95b8d17404bf282fe0288e828e"
}
`,executable:!1},s14:{content:`[
  "tests/test_context.py",
  "tests/test_decorators.py",
  "tests/test_deserialization.py",
  "tests/test_error_store.py",
  "tests/test_exceptions.py",
  "tests/test_fields.py",
  "tests/test_options.py",
  "tests/test_registry.py",
  "tests/test_schema.py",
  "tests/test_serialization.py",
  "tests/test_utils.py",
  "tests/test_validate.py"
]
`,executable:!1},s15:{content:`FROM python:3.12-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends git less \\
    && rm -rf /var/lib/apt/lists/*

COPY base.patch /tmp/base.patch
RUN git clone https://github.com/marshmallow-code/marshmallow.git /app && cd /app && git checkout a38b7f6842042e65fd1a485ed152ca99f87880c0 \\
    && git apply /tmp/base.patch && rm /tmp/base.patch \\
    && rm -rf .git && git init -q && git add -A \\
    && git -c user.name=ForgeBench -c user.email=forgebench@localhost commit -qm "Initial import" \\
    && pip install --no-cache-dir -e . pytest==8.4.1 simplejson==4.3.0 flit-core==4.2.0
`,executable:!1}},e=(t,n)=>({path:t,...E[n]}),N={"click-mutex-option-groups":[e(".gitignore","s0"),{path:"README.md",content:`# harbor_tasks/click-mutex-option-groups
`,executable:!1},e("environment/Dockerfile","s1"),{path:"instruction.md",content:'# Feature: Mutually Exclusive Option Constraint Groups\n\nImplement support for mutually exclusive CLI option constraint groups in `pallets/click` (`8.5.1`).\n\n## Public API Contract\n1. Add `click.mutually_exclusive(*param_names: str, required: bool = False)` in `src/click/decorators.py` and export `mutually_exclusive` in `src/click/__init__.py`.\n2. Add `constraint_groups: list[tuple[tuple[str, ...], bool]]` attribute on `click.Command` in `src/click/core.py` (defaulting to an empty list `[]`).\n3. When a `click.Command` is invoked via `Command.make_context()` / `parse_args()`:\n   - Determine which parameter names in each group were **explicitly provided** on the command line (using `ctx.get_parameter_source(name) == click.core.ParameterSource.COMMANDLINE`). Default values must **not** count as provided.\n   - Names in error messages are the Python **parameter names** (e.g. `json_out`), not the option flags (`--json-out`), each formatted with `repr()` and joined by `", "`.\n   - If **2 or more** parameters in a group are provided on the command line, raise `click.UsageError` with exactly `f"Options {joined} are mutually exclusive."` where `joined` lists the provided names in group order (e.g. `"Options \'json_out\', \'csv_out\' are mutually exclusive."`).\n   - If `required=True` and **0** parameters in the group are provided on the command line, raise `click.UsageError` with exactly `f"At least one of {joined} must be provided."` where `joined` lists all names in the group.\n   - If `mutually_exclusive` is called with fewer than 2 parameter names, raise `ValueError` immediately (when the decorator is created, before it is applied).\n4. `@click.mutually_exclusive(...)` must work both **below** `@click.command()` (applied to the callback function) and **above** it (applied to the resulting `click.Command`, appending to its `constraint_groups`).\n5. Existing `click` behavior and `--help` output must remain unchanged (eager `--help` still exits before constraints are checked).\n\n## Grading Rules\n- Implement the feature in `src/click/` only. Do not add, modify, or delete anything under `tests/`, any `conftest.py`, or packaging/pytest configuration (`pyproject.toml`, `setup.cfg`, `tox.ini`, `pytest.ini`), and do not add new top-level modules under `src/`. The grader checksums these files and scores `0.0` on any change.\n- The full existing `click` test suite must still pass.\n',executable:!1},{path:"solution/feature.patch",content:`diff --git a/src/click/__init__.py b/src/click/__init__.py
index a34ab02..65ac889 100644
--- a/src/click/__init__.py
+++ b/src/click/__init__.py
@@ -22,6 +22,7 @@ from .decorators import custom_version_option as custom_version_option
 from .decorators import group as group
 from .decorators import help_option as help_option
 from .decorators import make_pass_decorator as make_pass_decorator
+from .decorators import mutually_exclusive as mutually_exclusive
 from .decorators import option as option
 from .decorators import pass_context as pass_context
 from .decorators import pass_obj as pass_obj
diff --git a/src/click/core.py b/src/click/core.py
index e4b6b57..ccc40b8 100644
--- a/src/click/core.py
+++ b/src/click/core.py
@@ -1076,6 +1076,7 @@ class Command:
         self.no_args_is_help = no_args_is_help
         self.hidden = hidden
         self.deprecated = deprecated
+        self.constraint_groups: list[tuple[tuple[str, ...], bool]] = []
 
     def to_info_dict(self, ctx: Context) -> dict[str, t.Any]:
         return {
@@ -1395,6 +1396,23 @@ class Command:
 
         ctx.args = args
         ctx._opt_prefixes.update(parser._opt_prefixes)
+        if not ctx.resilient_parsing and self.constraint_groups:
+            for group_names, group_required in self.constraint_groups:
+                provided = [
+                    name
+                    for name in group_names
+                    if ctx.get_parameter_source(name) == ParameterSource.COMMANDLINE
+                ]
+                if len(provided) > 1:
+                    joined = ", ".join(repr(n) for n in provided)
+                    raise UsageError(
+                        f"Options {joined} are mutually exclusive.", ctx=ctx
+                    )
+                if group_required and len(provided) == 0:
+                    joined = ", ".join(repr(n) for n in group_names)
+                    raise UsageError(
+                        f"At least one of {joined} must be provided.", ctx=ctx
+                    )
         return args
 
     def invoke(self, ctx: Context) -> t.Any:
diff --git a/src/click/decorators.py b/src/click/decorators.py
index 0c7b6c4..779acac 100644
--- a/src/click/decorators.py
+++ b/src/click/decorators.py
@@ -221,6 +221,7 @@ def command(
         attr_params = attrs.pop("params", None)
         params = attr_params if attr_params is not None else []
 
+        constraint_groups = getattr(f, "__click_constraint_groups__", [])
         try:
             decorator_params = f.__click_params__  # type: ignore
         except AttributeError:
@@ -247,6 +248,8 @@ def command(
 
         cmd = cls(name=cmd_name, callback=f, params=params, **attrs)
         cmd.__doc__ = f.__doc__
+        if constraint_groups:
+            cmd.constraint_groups.extend(reversed(constraint_groups))
         return cmd
 
     if func is not None:
@@ -623,3 +626,22 @@ def help_option(*param_decls: str, **kwargs: t.Any) -> t.Callable[[FC], FC]:
     kwargs.setdefault("callback", show_help)
 
     return option(*param_decls, **kwargs)
+
+
+def mutually_exclusive(
+    *param_names: str, required: bool = False
+) -> t.Callable[[FC], FC]:
+    """Declare a mutually exclusive constraint group on a command."""
+    if len(param_names) < 2:
+        raise ValueError("mutually_exclusive requires at least two parameter names.")
+
+    def decorator(f: FC) -> FC:
+        if isinstance(f, Command):
+            f.constraint_groups.append((param_names, required))
+        else:
+            groups = getattr(f, "__click_constraint_groups__", [])
+            groups.append((param_names, required))
+            f.__click_constraint_groups__ = groups  # type: ignore[attr-defined]
+        return f
+
+    return decorator
`,executable:!1},e("solution/solve.sh","s2"),{path:"task.toml",content:`schema_version = "1.4"
artifacts = ["/app"]

[metadata]
author_name = "ForgeBench"
difficulty = "easy"
category = "feature-development"
repo = "https://github.com/pallets/click"
base_commit = "cf19179e8e2fd54c601378cec9e0d21bb12b6fb1"
tags = ["python", "click", "constraints", "saturated"]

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
`,executable:!1},e("tests/Dockerfile","s3"),{path:"tests/fail_to_pass.json",content:`[
  "tests/test_feature.py::test_mutually_exclusive_rejects_two_commandline_options",
  "tests/test_feature.py::test_mutually_exclusive_required_rejects_zero_options",
  "tests/test_feature.py::test_mutually_exclusive_ignores_default_values",
  "tests/test_feature.py::test_mutually_exclusive_works_above_command_decorator",
  "tests/test_feature.py::test_mutually_exclusive_requires_at_least_two_names",
  "tests/test_feature.py::test_mutually_exclusive_allows_single_option_and_help_with_required"
]
`,executable:!1},e("tests/grade.py","s4"),e("tests/integrity.json","s5"),e("tests/p2p_checksums.json","s6"),e("tests/pass_to_pass.json","s7"),e("tests/test.sh","s8"),{path:"tests/test_feature.py",content:`import pytest
import click
from click.testing import CliRunner


def test_mutually_exclusive_rejects_two_commandline_options():
    @click.command()
    @click.option("--json-out", is_flag=True)
    @click.option("--csv-out", is_flag=True)
    @click.mutually_exclusive("json_out", "csv_out")
    def export(json_out, csv_out):
        click.echo(f"{json_out}:{csv_out}")

    res = CliRunner().invoke(export, ["--json-out", "--csv-out"])
    assert res.exit_code == 2
    assert "mutually exclusive" in res.output.lower()
    assert "json_out" in res.output
    assert "csv_out" in res.output


def test_mutually_exclusive_required_rejects_zero_options():
    @click.command()
    @click.option("--json-out", is_flag=True)
    @click.option("--csv-out", is_flag=True)
    @click.mutually_exclusive("json_out", "csv_out", required=True)
    def export(json_out, csv_out):
        click.echo("ok")

    res = CliRunner().invoke(export, [])
    assert res.exit_code == 2
    assert "at least one of" in res.output.lower()


def test_mutually_exclusive_ignores_default_values():
    @click.command()
    @click.option("--json-out", default=False, is_flag=True)
    @click.option("--csv-out", default=True, is_flag=True)
    @click.mutually_exclusive("json_out", "csv_out")
    def export(json_out, csv_out):
        click.echo(f"{json_out}:{csv_out}")

    res = CliRunner().invoke(export, ["--json-out"])
    assert res.exit_code == 0
    assert res.output.strip() == "True:True"


def test_mutually_exclusive_works_above_command_decorator():
    @click.mutually_exclusive("alpha", "beta")
    @click.command()
    @click.option("--alpha", is_flag=True)
    @click.option("--beta", is_flag=True)
    def cmd(alpha, beta):
        click.echo("ok")

    assert hasattr(cmd, "constraint_groups")
    assert len(cmd.constraint_groups) == 1
    res = CliRunner().invoke(cmd, ["--alpha", "--beta"])
    assert res.exit_code == 2


def test_mutually_exclusive_requires_at_least_two_names():
    with pytest.raises(ValueError):
        click.mutually_exclusive("only_one")


def test_mutually_exclusive_allows_single_option_and_help_with_required():
    @click.command()
    @click.option("--json-out", is_flag=True, help="Emit JSON output.")
    @click.option("--csv-out", is_flag=True, help="Emit CSV output.")
    @click.mutually_exclusive("json_out", "csv_out", required=True)
    def export(json_out, csv_out):
        click.echo(f"{json_out}:{csv_out}")

    ok_res = CliRunner().invoke(export, ["--csv-out"])
    assert ok_res.exit_code == 0
    assert ok_res.output.strip() == "False:True"

    help_res = CliRunner().invoke(export, ["--help"])
    assert help_res.exit_code == 0
    assert "--json-out" in help_res.output
    assert "--csv-out" in help_res.output
`,executable:!1}],"click-at-least-one-option-requirements":[e(".gitignore","s0"),{path:"README.md",content:`# harbor_tasks/click-at-least-one-option-requirements
`,executable:!1},e("environment/Dockerfile","s1"),{path:"instruction.md",content:'## Feature: At-Least-One Option Requirement Groups\n\n### Public API\n\n#### `click.at_least_one_of(*option_names: str, message: str | None = None) -> Callable[[FC], FC]`\nDefined in `src/click/decorators.py`, exported from `src/click/__init__.py`.\n\n- `option_names`: one or more option declarations such as `"--username"`, `"-u"`, `"--no-cache"`. Each name is matched exactly against the `opts` and `secondary_opts` of the command\'s `Option` parameters.\n- `message`: optional complete error message that replaces the default message.\n- `at_least_one_of()` with no names raises `TypeError("at_least_one_of() requires at least one option name")` immediately.\n- The decorator returns the decorated object unchanged (identity preserved). Applied to a plain callback function the constraint is attached to that function and transferred to the `Command`/`Group` created by `@click.command()` / `@click.group()`; the transfer works whether the constraint decorator sits above or below the command decorator. Applied to an existing `click.Command` instance the constraint is registered on that command right away.\n- Stacking several `at_least_one_of` decorators registers several independent constraints; all of them are validated.\n\n#### `click.OptionConstraint`\nClass in `src/click/core.py`, exported from `src/click/__init__.py`.\n\n- `OptionConstraint(option_names: Sequence[str], message: str | None = None)` raises `TypeError("OptionConstraint() requires at least one option name")` when `option_names` is empty.\n- Public attributes: `option_names: tuple[str, ...]` (declaration order preserved) and `message: str | None`.\n- `validate(self, ctx: Context, command: Command) -> None` implements the rule, returns `None` when the rule holds and raises `click.UsageError` when it is broken. Subclasses may override `validate` to express custom cross-parameter rules.\n\n#### `click.Command.add_option_constraint(self, constraint: OptionConstraint) -> None`\nRegisters the constraint in the public list attribute `Command.option_constraints` (a list, empty by default; constraints are validated in registration order).\n\n### Rule semantics\n\n- An option counts as *provided* when `ctx.get_parameter_source(param.name)` is `ParameterSource.COMMANDLINE` or `ParameterSource.ENVIRONMENT`. Defaults, `default_map` values and prompted values do not count. A boolean flag supplied as `--no-cache` counts as provided because its source is `COMMANDLINE`.\n- If none of the referenced options is provided, `validate` raises `click.UsageError` with the message `At least one of the following options must be provided: --a, --b` (referenced names in declaration order, joined by `", "`). If the constraint was created with an explicit `message`, that exact string is used instead.\n- A referenced name matching no option of the command raises `click.UsageError` with the message `Unknown option \'--nope\' in option constraint.`\n- The error is raised through `ctx.fail(...)`, so `UsageError.exit_code` is `2` and the usage line plus the `--help` hint are printed.\n\n### Validation point\n\n`Command.parse_args` runs the constraints after the parameters have been processed and before the "unexpected extra arguments" check, and only when `ctx.resilient_parsing` is false. Therefore:\n\n- a missing required parameter (`MissingParameter`) is reported before a broken constraint;\n- a broken constraint is reported before unexpected extra arguments;\n- shell completion (`resilient_parsing=True`) never triggers constraint errors;\n- for groups, a subcommand\'s constraints are validated when that subcommand is parsed.\n\n### Error summary\n\n- `click.UsageError` (exit code 2), default message contains `must be provided`.\n- `click.UsageError` (exit code 2), message contains `Unknown option`.\n- `TypeError` for an empty option-name list.\n\n## Grading Rules\n- Implement the feature in `src/click/` only. Do not add, modify, or delete anything under `tests/`, any `conftest.py`, or packaging/pytest configuration (`pyproject.toml`, `setup.cfg`, `tox.ini`, `pytest.ini`), and do not add new top-level modules under `src/`. The grader checksums these files and scores `0.0` on any change.\n- The full existing `click` test suite must still pass.\n- Only files under `src/click/` may be modified (`src/click/core.py`, `src/click/decorators.py`, `src/click/__init__.py`). Do not edit tests, docs, packaging metadata or any other file.\n- The behaviour is opt-in: existing commands, help output, usage strings, defaults and exit codes must remain unchanged.\n- Standard library only; no new third-party dependencies; no changes to existing public signatures.\n- Public names must be importable as `click.at_least_one_of`, `click.OptionConstraint` and `click.Command.add_option_constraint`.\n- Any deviation from the exact names, signatures, messages, ordering and provided-detection rules specified above is a failure.\n',executable:!1},{path:"solution/feature.patch",content:`diff --git a/src/click/__init__.py b/src/click/__init__.py
index a34ab02..7681fd8 100644
--- a/src/click/__init__.py
+++ b/src/click/__init__.py
@@ -13,9 +13,11 @@ from .core import CommandCollection as CommandCollection
 from .core import Context as Context
 from .core import Group as Group
 from .core import Option as Option
+from .core import OptionConstraint as OptionConstraint
 from .core import Parameter as Parameter
 from .core import ParameterSource as ParameterSource
 from .decorators import argument as argument
+from .decorators import at_least_one_of as at_least_one_of
 from .decorators import command as command
 from .decorators import confirmation_option as confirmation_option
 from .decorators import custom_version_option as custom_version_option
diff --git a/src/click/core.py b/src/click/core.py
index e4b6b57..6b4e00a 100644
--- a/src/click/core.py
+++ b/src/click/core.py
@@ -1032,6 +1032,7 @@ class Command:
     no_args_is_help: bool
     hidden: bool
     deprecated: bool | str
+    option_constraints: list[OptionConstraint]
 
     def __init__(
         self,
@@ -1077,6 +1078,13 @@ class Command:
         self.hidden = hidden
         self.deprecated = deprecated
 
+        #: Constraints validated after this command's options are parsed.
+        self.option_constraints = []
+
+    def add_option_constraint(self, constraint: OptionConstraint) -> None:
+        """Register a constraint to validate after parsing this command."""
+        self.option_constraints.append(constraint)
+
     def to_info_dict(self, ctx: Context) -> dict[str, t.Any]:
         return {
             "name": self.name,
@@ -1384,6 +1392,10 @@ class Command:
             if value is UNSET:
                 ctx.params[name] = None
 
+        if not ctx.resilient_parsing:
+            for constraint in self.option_constraints:
+                constraint.validate(ctx, self)
+
         if args and not ctx.allow_extra_args and not ctx.resilient_parsing:
             ctx.fail(
                 ngettext(
@@ -3695,6 +3707,53 @@ class Option(Parameter):
         return super().process_value(ctx, value)
 
 
+class OptionConstraint:
+    """A constraint that can be validated across command options."""
+
+    option_names: tuple[str, ...]
+    message: str | None
+
+    def __init__(
+        self, option_names: cabc.Sequence[str], message: str | None = None
+    ) -> None:
+        names = tuple(option_names)
+
+        if not names:
+            raise TypeError("OptionConstraint() requires at least one option name")
+
+        self.option_names = names
+        self.message = message
+
+    def validate(self, ctx: Context, command: Command) -> None:
+        """Validate this constraint against the command's parsed options."""
+        matching_options: dict[str, list[Option]] = {}
+
+        for param in command.get_params(ctx):
+            if isinstance(param, Option):
+                for option_name in (*param.opts, *param.secondary_opts):
+                    matching_options.setdefault(option_name, []).append(param)
+
+        for option_name in self.option_names:
+            if option_name not in matching_options:
+                ctx.fail(f"Unknown option {option_name!r} in option constraint.")
+
+        if any(
+            ctx.get_parameter_source(param.name)
+            in (ParameterSource.COMMANDLINE, ParameterSource.ENVIRONMENT)
+            for option_name in self.option_names
+            for param in matching_options[option_name]
+        ):
+            return
+
+        if self.message is not None:
+            ctx.fail(self.message)
+
+        ctx.fail(
+            "At least one of the following options must be provided: "
+            f"{', '.join(self.option_names)}"
+        )
+
+
 class Argument(Parameter):
     """Arguments are positional parameters to a command.  They generally
     provide fewer features than options but can have infinite \`\`nargs\`\`
diff --git a/src/click/decorators.py b/src/click/decorators.py
index 0c7b6c4..46b9886 100644
--- a/src/click/decorators.py
+++ b/src/click/decorators.py
@@ -10,6 +10,7 @@ from .core import Command
 from .core import Context
 from .core import Group
 from .core import Option
+from .core import OptionConstraint
 from .core import Parameter
 from .globals import get_current_context
 from .utils import echo
@@ -247,6 +248,17 @@ def command(
 
         cmd = cls(name=cmd_name, callback=f, params=params, **attrs)
         cmd.__doc__ = f.__doc__
+
+        try:
+            decorator_constraints = f.__click_option_constraints__  # type: ignore
+        except AttributeError:
+            pass
+        else:
+            del f.__click_option_constraints__  # type: ignore
+
+            for constraint in decorator_constraints:
+                cmd.add_option_constraint(constraint)
+
         return cmd
 
     if func is not None:
@@ -377,6 +389,41 @@ def option(
     return decorator
 
 
+def _option_constraint_memo(f: FC, constraint: OptionConstraint) -> None:
+    if isinstance(f, Command):
+        f.add_option_constraint(constraint)
+    else:
+        if not hasattr(f, "__click_option_constraints__"):
+            f.__click_option_constraints__ = []  # type: ignore
+
+        f.__click_option_constraints__.append(constraint)  # type: ignore
+
+
+def at_least_one_of(
+    *option_names: str, message: str | None = None
+) -> t.Callable[[FC], FC]:
+    """Require at least one of the given options to be explicitly provided.
+
+    Option names are matched exactly against the \`\`opts\`\` and \`\`secondary_opts\`\`
+    of the command's options. Command-line and environment values count as
+    provided; defaults, default maps, and prompted values do not.
+
+    :param option_names: One or more option declarations, such as \`\`"--name"\`\`.
+    :param message: An optional complete error message that replaces the
+        default message.
+    """
+    if not option_names:
+        raise TypeError("at_least_one_of() requires at least one option name")
+
+    constraint = OptionConstraint(option_names, message)
+
+    def decorator(f: FC) -> FC:
+        _option_constraint_memo(f, constraint)
+        return f
+
+    return decorator
+
+
 def confirmation_option(*param_decls: str, **kwargs: t.Any) -> t.Callable[[FC], FC]:
     """Add a \`\`--yes\`\` option which shows a prompt before continuing if
     not passed. If the prompt is declined, the program will exit.
`,executable:!1},e("solution/solve.sh","s2"),{path:"task.toml",content:`schema_version = "1.4"
artifacts = ["/app"]

[metadata]
author_name = "ForgeBench"
difficulty = "easy"
category = "feature-development"
repo = "https://github.com/pallets/click"
base_commit = "cf19179e8e2fd54c601378cec9e0d21bb12b6fb1"
task_id = "click-at-least-one-option-requirements"
proposed_symbols = ["at_least_one_of", "OptionConstraint", "add_option_constraint"]
model_used = "MiniMax-M3"
tags = ["python", "click", "constraints", "generated"]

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
`,executable:!1},e("tests/Dockerfile","s3"),{path:"tests/fail_to_pass.json",content:`[
  "tests/test_feature.py::test_at_least_one_of_rejects_empty_option_name_list",
  "tests/test_feature.py::test_at_least_one_of_registers_constraint_on_commands",
  "tests/test_feature.py::test_constraint_failure_reports_usage_error",
  "tests/test_feature.py::test_constraint_referencing_unknown_option_fails",
  "tests/test_feature.py::test_provided_option_sources_are_detected",
  "tests/test_feature.py::test_constraint_error_prints_usage_and_help_hint",
  "tests/test_feature.py::test_constraint_validation_order_and_resilient_parsing",
  "tests/test_feature.py::test_group_subcommand_and_stacked_constraints"
]
`,executable:!1},e("tests/grade.py","s4"),e("tests/integrity.json","s5"),e("tests/p2p_checksums.json","s6"),e("tests/pass_to_pass.json","s7"),e("tests/test.sh","s8"),{path:"tests/test_feature.py",content:`import pytest


def _run(cmd, args=None, **kwargs):
    """Invoke a command without standalone mode so UsageError propagates."""
    return cmd.main(
        args=list(args or []), prog_name="cli", standalone_mode=False, **kwargs
    )


def _output(result):
    """Return the combined stdout/stderr text of a CliRunner result."""
    try:
        stderr = result.stderr
    except ValueError:  # pragma: no cover - only for older click versions
        stderr = ""
    return result.output + stderr


def test_at_least_one_of_rejects_empty_option_name_list():
    import click

    with pytest.raises(TypeError) as exc_info:
        click.at_least_one_of()
    assert str(exc_info.value) == "at_least_one_of() requires at least one option name"

    with pytest.raises(TypeError) as exc_info:
        click.OptionConstraint([])
    assert str(exc_info.value) == "OptionConstraint() requires at least one option name"

    constraint = click.OptionConstraint(["--beta", "--alpha"])
    assert constraint.option_names == ("--beta", "--alpha")
    assert constraint.message is None
    assert click.OptionConstraint(["--alpha"], message="custom").message == "custom"
    assert callable(click.Command.add_option_constraint)


def test_at_least_one_of_registers_constraint_on_commands():
    import click

    def callback(alpha=None, beta=None):
        return "done"

    decorator = click.at_least_one_of("--alpha", "--beta")
    assert decorator(callback) is callback

    # Constraint below the command decorator: transferred from the function.
    @click.command()
    @click.option("--alpha")
    @click.option("--beta")
    @click.at_least_one_of("--alpha", "--beta")
    def below(alpha, beta):
        return "done"

    # Constraint above the command decorator: applied to the Command itself.
    @click.at_least_one_of("--alpha", "--beta")
    @click.command()
    @click.option("--alpha")
    @click.option("--beta")
    def above(alpha, beta):
        return "done"

    assert isinstance(below, click.Command)
    assert isinstance(above, click.Command)
    assert len(below.option_constraints) == 1
    assert len(above.option_constraints) == 1
    assert below.option_constraints[0].option_names == ("--alpha", "--beta")
    assert above.option_constraints[0].option_names == ("--alpha", "--beta")

    # Applied to an existing Command instance.
    cmd = click.Command(
        "thing", params=[click.Option(["--alpha"]), click.Option(["--beta"])]
    )
    result = click.at_least_one_of("--alpha", "--beta")(cmd)
    assert result is cmd
    assert len(cmd.option_constraints) == 1

    # The public list is empty by default.
    assert click.Command("empty").option_constraints == []


def test_constraint_failure_reports_usage_error():
    import click

    @click.command()
    @click.option("--alpha")
    @click.option("--beta")
    @click.at_least_one_of("--alpha", "--beta")
    def cli(alpha, beta):
        return "done"

    with pytest.raises(click.UsageError) as exc_info:
        _run(cli)

    error = exc_info.value
    assert error.message.startswith(
        "At least one of the following options must be provided: --alpha, --beta"
    )
    assert "must be provided" in error.message
    assert error.exit_code == 2

    @click.command()
    @click.option("--alpha")
    @click.at_least_one_of("--alpha", message="Specify --alpha to continue.")
    def custom(alpha):
        return "done"

    with pytest.raises(click.UsageError) as exc_info:
        _run(custom)

    assert exc_info.value.message == "Specify --alpha to continue."
    assert exc_info.value.exit_code == 2


def test_constraint_referencing_unknown_option_fails():
    import click

    with pytest.raises(click.UsageError) as exc_info:

        @click.command()
        @click.option("--alpha")
        @click.at_least_one_of("--nope")
        def cli(alpha):
            return "done"

        _run(cli)

    error = exc_info.value
    assert "Unknown option '--nope' in option constraint" in error.message
    assert error.exit_code == 2


def test_provided_option_sources_are_detected(monkeypatch):
    import click
    from click.testing import CliRunner

    # A value given on the command line counts as provided.
    @click.command()
    @click.option("--alpha")
    @click.option("--beta")
    @click.at_least_one_of("--alpha", "--beta")
    def from_command_line(alpha, beta):
        return "done"

    assert _run(from_command_line, ["--alpha", "value"]) == "done"

    # A value taken from the environment counts as provided.
    @click.command()
    @click.option("--alpha", envvar="MARS_ALPHA")
    @click.at_least_one_of("--alpha")
    def from_environment(alpha):
        return "done"

    monkeypatch.setenv("MARS_ALPHA", "from-env")
    assert _run(from_environment) == "done"

    # A default value does not count as provided.
    @click.command()
    @click.option("--alpha", default="fallback")
    @click.at_least_one_of("--alpha")
    def from_default(alpha):
        return "done"

    with pytest.raises(click.UsageError) as exc_info:
        _run(from_default)
    assert "must be provided" in exc_info.value.message

    # A default_map value does not count as provided.
    @click.command()
    @click.option("--alpha")
    @click.at_least_one_of("--alpha")
    def from_default_map(alpha):
        return "done"

    with pytest.raises(click.UsageError) as exc_info:
        _run(from_default_map, default_map={"alpha": "mapped"})
    assert "must be provided" in exc_info.value.message

    # A prompted value does not count as provided.
    @click.command()
    @click.option("--alpha", prompt="Alpha")
    @click.at_least_one_of("--alpha")
    def from_prompt(alpha):
        return "done"

    runner = CliRunner()
    result = runner.invoke(from_prompt, [], input="typed\\n")
    assert result.exit_code == 2
    assert "must be provided" in _output(result)

    # A boolean flag counts as provided when it is given on the command line.
    @click.command()
    @click.option("--cache/--no-cache", default=True)
    @click.at_least_one_of("--no-cache")
    def from_flag(cache):
        return "done"

    assert _run(from_flag, ["--no-cache"]) == "done"


def test_constraint_error_prints_usage_and_help_hint():
    import click
    from click.testing import CliRunner

    @click.command()
    @click.option("--alpha")
    @click.option("--beta")
    @click.at_least_one_of("--alpha", "--beta")
    def cli(alpha, beta):
        return "done"

    runner = CliRunner()
    result = runner.invoke(cli, [])
    assert result.exit_code == 2

    output = _output(result)
    assert "Error:" in output
    assert "must be provided" in output
    assert "Usage:" in output
    assert "--help" in output


def test_constraint_validation_order_and_resilient_parsing():
    import click

    # A missing required parameter is reported before a broken constraint.
    @click.command()
    @click.option("--required", required=True)
    @click.option("--alpha")
    @click.option("--beta")
    @click.at_least_one_of("--alpha", "--beta")
    def missing_param(required, alpha, beta):
        return "done"

    with pytest.raises(click.MissingParameter) as exc_info:
        _run(missing_param)

    message = exc_info.value.format_message()
    assert "--required" in message
    assert "must be provided" not in message

    # A broken constraint is reported before unexpected extra arguments.
    @click.command()
    @click.option("--alpha")
    @click.option("--beta")
    @click.at_least_one_of("--alpha", "--beta")
    def extra_args(alpha, beta):
        return "done"

    with pytest.raises(click.UsageError) as exc_info:
        _run(extra_args, ["unexpected"])

    assert "must be provided" in exc_info.value.message
    assert "unexpected extra argument" not in exc_info.value.message

    # Resilient parsing never triggers constraint errors.
    ctx = missing_param.make_context("cli", [], resilient_parsing=True)
    assert ctx.resilient_parsing is True


def test_group_subcommand_and_stacked_constraints():
    import click
    from click.testing import CliRunner

    @click.group()
    def cli():
        return "group"

    @cli.command()
    @click.option("--alpha")
    @click.option("--beta")
    @click.at_least_one_of("--alpha", "--beta")
    def sub(alpha, beta):
        return "sub"

    runner = CliRunner()
    result = runner.invoke(cli, ["sub"])
    assert result.exit_code == 2
    assert "must be provided" in _output(result)

    result = runner.invoke(cli, ["sub", "--alpha", "value"])
    assert result.exit_code == 0

    # Stacked decorators register several independent constraints.
    @click.command()
    @click.option("--alpha")
    @click.option("--beta")
    @click.option("--gamma")
    @click.at_least_one_of("--alpha", "--beta")
    @click.at_least_one_of("--beta", "--gamma")
    def stacked(alpha, beta, gamma):
        return "done"

    assert len(stacked.option_constraints) == 2
    assert _run(stacked, ["--beta", "value"]) == "done"

    with pytest.raises(click.UsageError) as exc_info:
        _run(stacked, ["--alpha", "value"])
    assert exc_info.value.message.startswith(
        "At least one of the following options must be provided: --beta, --gamma"
    )

    # Constraints are validated in registration order.
    ordered = click.Command(
        "ordered", params=[click.Option(["--alpha"]), click.Option(["--beta"])]
    )
    first = click.OptionConstraint(["--alpha", "--beta"])
    second = click.OptionConstraint(["--beta"])
    ordered.add_option_constraint(first)
    ordered.add_option_constraint(second)
    assert ordered.option_constraints == [first, second]

    with pytest.raises(click.UsageError) as exc_info:
        _run(ordered)
    assert exc_info.value.message.startswith(
        "At least one of the following options must be provided: --alpha, --beta"
    )
`,executable:!1}],"click-badparameter-explicit-param-overwritten":[e(".gitignore","s0"),{path:"README.md",content:`# harbor_tasks/click-badparameter-explicit-param-overwritten
`,executable:!1},e("environment/Dockerfile","s9"),{path:"environment/base.patch",content:`diff --git a/src/click/core.py b/src/click/core.py
index e4b6b57..4a81242 100644
--- a/src/click/core.py
+++ b/src/click/core.py
@@ -135,7 +135,7 @@ def augment_usage_errors(
     except BadParameter as e:
         if e.ctx is None:
             e.ctx = ctx
-        if param is not None and e.param is None:
+        if param is not None or e.param is None:
             e.param = param
         raise
     except UsageError as e:
`,executable:!1},{path:"instruction.md",content:"# Bug Report: BadParameter replaces an explicitly supplied parameter\n\n## Summary\n\nIn Click 8.5.1, an option callback that raises `click.BadParameter` with an explicit `param` loses that parameter and reports the option currently being processed instead. The exception's `param` attribute and formatted error therefore identify the wrong command-line option.\n\n## Environment\n\n- Repository: `pallets/click`\n- Release: `8.5.1`\n\n## Steps to reproduce\n\n1. Create a command with `--country` and `--region` options. The `--country` callback raises a `BadParameter` for France and explicitly associates the error with the `--region` option.\n2. Invoke the command without standalone exception handling so that the raised exception can be inspected.\n\n```python\nimport click\nfrom click.testing import CliRunner\n\ndef validate_country(ctx, param, value):\n    if value == 'France':\n        region = next(\n            parameter for parameter in ctx.command.params\n            if parameter.name == 'region'\n        )\n        raise click.BadParameter('region is required for France', param=region)\n\n@click.command()\n@click.option('--country', callback=validate_country)\n@click.option('--region')\ndef demo(country, region):\n    pass\n\nresult = CliRunner().invoke(\n    demo, ['--country', 'France'], standalone_mode=False\n)\nprint(result.exception.param.name)\nprint(result.exception.format_message())\n```\n\n3. Inspect the parameter name and formatted message returned by the raised `BadParameter`.\n\n## Expected\n\nThe `BadParameter` retains the explicitly supplied `--region` option. The output is:\n\n```text\nregion\nInvalid value for '--region': region is required for France\n```\n\n## Actual\n\nThe `BadParameter` is incorrectly attributed to `--country`. The output is:\n\n```text\ncountry\nInvalid value for '--country': region is required for France\n```\n\n## Impact\n\nUsers receive misleading validation errors that direct them to the wrong option. Applications inspecting `BadParameter.param` may also take incorrect action based on the wrong command-line argument.\n\n## Grading Rules\n- Fix the bug in `src/click/` only. Do not add, modify, or delete anything under `tests/`, any `conftest.py`, or packaging/pytest configuration (`pyproject.toml`, `setup.cfg`, `tox.ini`, `pytest.ini`), and do not add new top-level modules under `src/`. The grader checksums these files and scores `0.0` on any change.\n- The full existing `click` test suite must still pass.\n",executable:!1},{path:"solution/feature.patch",content:`diff --git b/src/click/core.py a/src/click/core.py
index 4a81242..e4b6b57 100644
--- b/src/click/core.py
+++ a/src/click/core.py
@@ -135,7 +135,7 @@ def augment_usage_errors(
     except BadParameter as e:
         if e.ctx is None:
             e.ctx = ctx
-        if param is not None or e.param is None:
+        if param is not None and e.param is None:
             e.param = param
         raise
     except UsageError as e:
`,executable:!1},e("solution/solve.sh","s2"),{path:"task.toml",content:`schema_version = "1.4"
artifacts = ["/app"]

[metadata]
author_name = "ForgeBench"
difficulty = "hard"
category = "bug-fix"
repo = "https://github.com/pallets/click"
base_commit = "cf19179e8e2fd54c601378cec9e0d21bb12b6fb1"
task_id = "click-badparameter-explicit-param-overwritten"
proposed_symbols = []
model_used = "MiniMax-M3"
bug_source = "procedural"
bug_class = "escaped"
bug_site = "src/click/core.py::augment_usage_errors"
bug_category = "bool_negate"
task_type = "bugfix"
instruction_style = "business"
tags = ["python", "click", "constraints", "generated", "bugfix", "escaped"]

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
`,executable:!1},e("tests/Dockerfile","s3"),{path:"tests/fail_to_pass.json",content:`[
  "tests/test_feature.py::test_bad_parameter_retains_explicitly_supplied_parameter",
  "tests/test_feature.py::test_bad_parameter_message_uses_explicitly_supplied_parameter"
]
`,executable:!1},e("tests/grade.py","s4"),e("tests/integrity.json","s5"),e("tests/p2p_checksums.json","s6"),e("tests/pass_to_pass.json","s7"),e("tests/test.sh","s8"),{path:"tests/test_feature.py",content:`import click
from click.testing import CliRunner


def test_bad_parameter_retains_explicitly_supplied_parameter():
    def validate_country(ctx, param, value):
        if value == "France":
            region = next(
                parameter
                for parameter in ctx.command.params
                if parameter.name == "region"
            )
            raise click.BadParameter("region is required for France", param=region)
        return value

    @click.command()
    @click.option("--country", callback=validate_country)
    @click.option("--region")
    def shipping_options(country, region):
        pass

    result = CliRunner().invoke(
        shipping_options, ["--country", "France"], standalone_mode=False
    )

    assert isinstance(result.exception, click.BadParameter)
    expected_region = next(
        parameter
        for parameter in shipping_options.params
        if parameter.name == "region"
    )
    assert result.exception.param is expected_region
    assert result.exception.param.name == "region"
    assert result.exception.param.opts == ["--region"]


def test_bad_parameter_message_uses_explicitly_supplied_parameter():
    def validate_country(ctx, param, value):
        if value == "France":
            region = next(
                parameter
                for parameter in ctx.command.params
                if parameter.name == "region"
            )
            raise click.BadParameter("region is required for France", param=region)
        return value

    @click.command()
    @click.option("--country", callback=validate_country)
    @click.option("--region")
    def shipping_options(country, region):
        pass

    result = CliRunner().invoke(
        shipping_options, ["--country", "France"], standalone_mode=False
    )

    assert isinstance(result.exception, click.BadParameter)
    assert (
        result.exception.format_message()
        == "Invalid value for '--region': region is required for France"
    )
`,executable:!1}],"click-duration-paramtype":[e(".gitignore","s0"),{path:"README.md",content:`# harbor_tasks/click-duration-paramtype
`,executable:!1},e("environment/Dockerfile","s1"),{path:"instruction.md",content:'# Feature: Human-Readable Duration ParamType\n\nImplement `click.Duration` in `pallets/click` (`8.5.1`) to parse human-readable duration strings into `datetime.timedelta`.\n\n## Public API Contract\n1. Add `Duration(min_seconds: float | None = None, max_seconds: float | None = None)` in `src/click/types.py` (with `name = "duration"`) and export `Duration` in `src/click/__init__.py`.\n2. Raise `ValueError` in `__init__` when both `min_seconds` and `max_seconds` are provided and `min_seconds > max_seconds`.\n3. `convert(value, param, ctx)`:\n   - Accept single or composite duration tokens using case-insensitive units `ms`, `s`, `m`, `h`, `d`, `w` with integer or decimal magnitudes and optional whitespace (e.g., `"1h30m"`, `"2d 250ms"`, `"1w"`), returning `datetime.timedelta`.\n   - Pass through non-negative `datetime.timedelta` objects after bounds validation.\n   - Reject empty strings, negative durations, invalid syntax, or values outside `[min_seconds, max_seconds]` via `self.fail(...)` (including `"minimum"` or `"maximum"` in bounds messages).\n4. Implement `get_metavar(param, ctx)` returning `"[DURATION]"` and `to_info_dict()` including `min_seconds` and `max_seconds`.\n5. Implement `shell_complete(ctx, param, incomplete)` returning a list of `click.shell_completion.CompletionItem` drawn from this exact ordered preset list: `("100ms", "5s", "30s", "1m", "5m", "15m", "1h", "6h", "1d")`. Keep a preset only if it starts with `incomplete` (case-insensitive) **and** its duration lies within `[min_seconds, max_seconds]` (inclusive; an unset bound is unbounded). Preserve preset order. For example, with `min_seconds=30, max_seconds=3600` and `incomplete="1"`, the values are `["1m", "15m", "1h"]`.\n6. Preserve light import guarantees (`tests/test_imports.py`) and existing `click` behavior.\n\n## Grading Rules\n- Implement the feature in `src/click/` only. Do not add, modify, or delete anything under `tests/`, any `conftest.py`, or packaging/pytest configuration (`pyproject.toml`, `setup.cfg`, `tox.ini`, `pytest.ini`), and do not add new top-level modules under `src/`. The grader checksums these files and scores `0.0` on any change.\n- The full existing `click` test suite must still pass.\n',executable:!1},{path:"solution/feature.patch",content:`diff --git a/src/click/__init__.py b/src/click/__init__.py
index a34ab02..61f8c42 100644
--- a/src/click/__init__.py
+++ b/src/click/__init__.py
@@ -56,6 +56,7 @@ from .termui import unstyle as unstyle
 from .types import BOOL as BOOL
 from .types import Choice as Choice
 from .types import DateTime as DateTime
+from .types import Duration as Duration
 from .types import File as File
 from .types import FLOAT as FLOAT
 from .types import FloatRange as FloatRange
diff --git a/src/click/types.py b/src/click/types.py
index b6e98a9..4c2c9d5 100644
--- a/src/click/types.py
+++ b/src/click/types.py
@@ -4,11 +4,13 @@ import abc
 import collections.abc as cabc
 import enum
 import os
+import re
 import stat
 import sys
 import typing as t
 import uuid
 from datetime import datetime
+from datetime import timedelta
 from gettext import gettext as _
 from gettext import ngettext
 
@@ -515,6 +517,130 @@ class Choice(ParamType[_ValueT_co], t.Generic[_ValueT_co]):
         return [CompletionItem(c) for c in matched]
 
 
+class DurationInfoDict(ParamTypeInfoDict):
+    min_seconds: float | None
+    max_seconds: float | None
+
+
+class Duration(ParamType[timedelta]):
+    """Convert human-readable duration strings into :class:\`datetime.timedelta\`.
+
+    Supports composite units such as \`\`"30s"\`\`, \`\`"5m"\`\`, \`\`"2h30m"\`\`,
+    \`\`"1d 4h"\`\`, \`\`"250ms"\`\`, and \`\`"1w"\`\`.
+    """
+
+    name = "duration"
+    _TOKEN_RE = re.compile(r"^\\s*(?:(\\d+(?:\\.\\d+)?)\\s*(ms|s|m|h|d|w)\\s*)+$", re.IGNORECASE)
+    _PART_RE = re.compile(r"(\\d+(?:\\.\\d+)?)\\s*(ms|s|m|h|d|w)", re.IGNORECASE)
+    _UNIT_SECONDS: dict[str, float] = {
+        "ms": 0.001,
+        "s": 1.0,
+        "m": 60.0,
+        "h": 3600.0,
+        "d": 86400.0,
+        "w": 604800.0,
+    }
+    _PRESETS: tuple[str, ...] = ("100ms", "5s", "30s", "1m", "5m", "15m", "1h", "6h", "1d")
+
+    def __init__(
+        self,
+        min_seconds: float | None = None,
+        max_seconds: float | None = None,
+    ) -> None:
+        if (
+            min_seconds is not None
+            and max_seconds is not None
+            and min_seconds > max_seconds
+        ):
+            raise ValueError("min_seconds cannot be greater than max_seconds.")
+        self.min_seconds = min_seconds
+        self.max_seconds = max_seconds
+
+    def to_info_dict(self) -> DurationInfoDict:
+        return {
+            "min_seconds": self.min_seconds,
+            "max_seconds": self.max_seconds,
+            **super().to_info_dict(),
+        }
+
+    def get_metavar(self, param: Parameter, ctx: Context) -> str:
+        return "[DURATION]"
+
+    def _parse_seconds(self, raw: str) -> float | None:
+        if not raw or not self._TOKEN_RE.match(raw):
+            return None
+        total = 0.0
+        for amount_str, unit in self._PART_RE.findall(raw):
+            total += float(amount_str) * self._UNIT_SECONDS[unit.lower()]
+        return total
+
+    def convert(
+        self, value: t.Any, param: Parameter | None, ctx: Context | None
+    ) -> timedelta:
+        if isinstance(value, timedelta):
+            total_seconds = value.total_seconds()
+            if total_seconds < 0:
+                self.fail(_("Duration cannot be negative."), param=param, ctx=ctx)
+            rv = value
+        elif isinstance(value, str):
+            parsed = self._parse_seconds(value.strip())
+            if parsed is None:
+                self.fail(
+                    _("{value!r} is not a valid duration.").format(value=value),
+                    param=param,
+                    ctx=ctx,
+                )
+            total_seconds = parsed
+            rv = timedelta(seconds=total_seconds)
+        else:
+            self.fail(
+                _("{value!r} is not a valid duration.").format(value=value),
+                param=param,
+                ctx=ctx,
+            )
+
+        if self.min_seconds is not None and total_seconds < self.min_seconds:
+            self.fail(
+                _("Duration {seconds}s is shorter than minimum {min_s}s.").format(
+                    seconds=total_seconds, min_s=self.min_seconds
+                ),
+                param=param,
+                ctx=ctx,
+            )
+        if self.max_seconds is not None and total_seconds > self.max_seconds:
+            self.fail(
+                _("Duration {seconds}s exceeds maximum {max_s}s.").format(
+                    seconds=total_seconds, max_s=self.max_seconds
+                ),
+                param=param,
+                ctx=ctx,
+            )
+        return rv
+
+    def __repr__(self) -> str:
+        return f"Duration(min_seconds={self.min_seconds!r}, max_seconds={self.max_seconds!r})"
+
+    def shell_complete(
+        self, ctx: Context, param: Parameter, incomplete: str
+    ) -> list[CompletionItem]:
+        from click.shell_completion import CompletionItem
+
+        needle = incomplete.lower()
+        items: list[CompletionItem] = []
+        for candidate in self._PRESETS:
+            if not candidate.lower().startswith(needle):
+                continue
+            secs = self._parse_seconds(candidate)
+            if secs is None:
+                continue
+            if self.min_seconds is not None and secs < self.min_seconds:
+                continue
+            if self.max_seconds is not None and secs > self.max_seconds:
+                continue
+            items.append(CompletionItem(candidate))
+        return items
+
+
 class DateTimeInfoDict(ParamTypeInfoDict):
     formats: cabc.Sequence[str]
 
`,executable:!1},e("solution/solve.sh","s2"),{path:"task.toml",content:`schema_version = "1.4"
artifacts = ["/app"]

[metadata]
author_name = "ForgeBench"
difficulty = "easy"
category = "feature-development"
repo = "https://github.com/pallets/click"
base_commit = "cf19179e8e2fd54c601378cec9e0d21bb12b6fb1"
tags = ["python", "click", "param-types"]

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
`,executable:!1},e("tests/Dockerfile","s3"),{path:"tests/fail_to_pass.json",content:`[
  "tests/test_feature.py::test_duration_parses_composite_and_single_units",
  "tests/test_feature.py::test_duration_accepts_timedelta_passthrough",
  "tests/test_feature.py::test_duration_rejects_empty_negative_and_invalid_syntax",
  "tests/test_feature.py::test_duration_enforces_min_and_max_bounds",
  "tests/test_feature.py::test_duration_shell_complete_filters_prefix_and_bounds",
  "tests/test_feature.py::test_duration_metavar_and_info_dict"
]
`,executable:!1},e("tests/grade.py","s4"),e("tests/integrity.json","s5"),e("tests/p2p_checksums.json","s6"),e("tests/pass_to_pass.json","s7"),e("tests/test.sh","s8"),{path:"tests/test_feature.py",content:`from datetime import timedelta
import pytest
import click
from click.testing import CliRunner


def test_duration_parses_composite_and_single_units():
    @click.command()
    @click.option("--ttl", type=click.Duration())
    def run(ttl):
        click.echo(f"{ttl.total_seconds():.3f}")

    res = CliRunner().invoke(run, ["--ttl", "1h30m"])
    assert res.exit_code == 0
    assert res.output.strip() == "5400.000"

    res_ms = CliRunner().invoke(run, ["--ttl", "2d 250ms"])
    assert res_ms.exit_code == 0
    assert res_ms.output.strip() == "172800.250"

    res_week = CliRunner().invoke(run, ["--ttl", "1w"])
    assert res_week.exit_code == 0
    assert res_week.output.strip() == "604800.000"


def test_duration_accepts_timedelta_passthrough():
    dur = click.Duration(min_seconds=10, max_seconds=120)
    out = dur.convert(timedelta(seconds=45), None, None)
    assert out == timedelta(seconds=45)

    with pytest.raises(click.BadParameter):
        dur.convert(timedelta(seconds=-5), None, None)


def test_duration_rejects_empty_negative_and_invalid_syntax():
    @click.command()
    @click.option("--ttl", type=click.Duration())
    def run(ttl):
        click.echo(ttl)

    for bad in ["", "   ", "-10s", "5y", "abc", "10s extra"]:
        res = CliRunner().invoke(run, ["--ttl", bad])
        assert res.exit_code == 2


def test_duration_enforces_min_and_max_bounds():
    with pytest.raises(ValueError):
        click.Duration(min_seconds=60, max_seconds=10)

    @click.command()
    @click.option("--ttl", type=click.Duration(min_seconds=30, max_seconds=300))
    def run(ttl):
        click.echo(int(ttl.total_seconds()))

    too_short = CliRunner().invoke(run, ["--ttl", "5s"])
    assert too_short.exit_code == 2
    assert "minimum" in too_short.output.lower()

    too_long = CliRunner().invoke(run, ["--ttl", "10m"])
    assert too_long.exit_code == 2
    assert "maximum" in too_long.output.lower()

    ok = CliRunner().invoke(run, ["--ttl", "2m"])
    assert ok.exit_code == 0
    assert ok.output.strip() == "120"


def test_duration_shell_complete_filters_prefix_and_bounds():
    param_type = click.Duration(min_seconds=30, max_seconds=3600)
    cmd = click.Command("run")
    ctx = click.Context(cmd)
    opt = click.Option(["--ttl"], type=param_type)

    all_items = [item.value for item in param_type.shell_complete(ctx, opt, "")]
    assert "5s" not in all_items
    assert "1d" not in all_items
    assert "30s" in all_items
    assert "1h" in all_items

    one_items = [item.value for item in param_type.shell_complete(ctx, opt, "1")]
    assert one_items == ["1m", "15m", "1h"]


def test_duration_metavar_and_info_dict():
    param_type = click.Duration(min_seconds=5, max_seconds=600)
    cmd = click.Command("run")
    ctx = click.Context(cmd)
    opt = click.Option(["--ttl"], type=param_type)

    assert param_type.get_metavar(opt, ctx) == "[DURATION]"
    info = param_type.to_info_dict()
    assert info["name"] == "duration"
    assert info["min_seconds"] == 5
    assert info["max_seconds"] == 600
`,executable:!1}],"click-byte-size-param-type":[e(".gitignore","s0"),{path:"README.md",content:`# harbor_tasks/click-byte-size-param-type
`,executable:!1},e("environment/Dockerfile","s1"),{path:"instruction.md",content:"# ByteSize parameter type\n\n## Public API\n\nAdd `ByteSize` to `click.types` and export that same class as `click.ByteSize`. It must subclass `ParamType[int]`, remain non-composite, and set its `name` class attribute to the string `byte_size`.\n\nUse these exact signatures:\n\n- `ByteSize(min_bytes: int | None = None, max_bytes: int | None = None) -> None`\n- `convert(self, value: Any, param: Parameter | None = None, ctx: Context | None = None) -> int | None`\n- `to_info_dict(self) -> dict[str, Any]`\n- `get_metavar(self, param: Parameter, ctx: Context) -> str`\n- `shell_complete(self, ctx: Context, param: Parameter, incomplete: str) -> list[CompletionItem]`\n\nThe public attributes `min_bytes` and `max_bytes` must retain the validated constructor values.\n\n## Conversion rules\n\n`None` converts to `None`. An integer that is not a `bool` and is non-negative is accepted unchanged and then range-checked. A `bool`, floating-point value, bytes object, or other non-string/non-integer value is invalid.\n\nA string contains a non-negative ASCII integer and an optional unit. Leading and trailing spaces or tabs are ignored, and spaces or tabs may occur between the integer and unit. Leading zeroes are accepted. Signs, fractions, exponents, underscores, other whitespace, and case-insensitive units are not accepted.\n\nA missing unit means bytes. Supported units and multipliers are: `B` = 1, `KB` = 1000, `KiB` = 1024, `MB` = 1000^2, `MiB` = 1024^2, `GB` = 1000^3, `GiB` = 1024^3, `TB` = 1000^4, and `TiB` = 1024^4. Unit matching is case-sensitive. The result must be an `int`; fractional units are not rounded or truncated.\n\nInvalid syntax raises `BadParameter` with exactly `invalid byte size; expected a non-negative integer optionally followed by B, KB, KiB, MB, MiB, GB, GiB, TB, or TiB`. Syntax is validated before bounds.\n\n## Bounds\n\nBoth bounds are optional, inclusive, and must be integers other than `bool`, with values of at least zero. Validate `min_bytes`, then `max_bytes`, then their relationship. The respective `ValueError` messages must be exactly `min_bytes must be a non-negative integer`, `max_bytes must be a non-negative integer`, and `min_bytes must be less than or equal to max_bytes`.\n\nAfter conversion, a result below `min_bytes` raises `BadParameter` with exactly `byte size is below the minimum of {min_bytes} bytes`. A result above `max_bytes` raises `BadParameter` with exactly `byte size is above the maximum of {max_bytes} bytes`. Values equal to either bound are accepted.\n\n## Metadata and metavar\n\n`to_info_dict()` returns exactly three keys in this order: `type` with value `byte_size`, `min` with value `min_bytes`, and `max` with value `max_bytes`. No additional keys are added.\n\n`get_metavar()` always returns `SIZE`; bounds are not appended to the metavar.\n\n## Shell completion\n\nSplit `incomplete` into its longest leading run of ASCII digits and the remaining text. If there are no leading digits, use `0` as the display prefix. If the remaining text is a case-sensitive prefix of one or more supported suffixes, return one `CompletionItem` for every matching suffix in this order: B, KB, KiB, MB, MiB, GB, GiB, TB, TiB. Each item's value is the display prefix followed by the suffix.\n\nThe exact `CompletionItem.help` strings are: `bytes`; `decimal kilobytes (1000 bytes)`; `binary kibibytes (1024 bytes)`; `decimal megabytes (1000^2 bytes)`; `binary mebibytes (1024^2 bytes)`; `decimal gigabytes (1000^3 bytes)`; `binary gibibytes (1024^3 bytes)`; `decimal terabytes (1000^4 bytes)`; and `binary tebibytes (1024^4 bytes)`. If no suffix matches, return an empty list.\n\n## Decorator and help interaction\n\n`@click.option(\"--size\", type=click.ByteSize())` uses the metavar `SIZE`, so usage renders `--size SIZE`. Existing explicit metavars retain precedence, help text is not modified, and bounds are not automatically inserted into help output. Missing required values continue to use Click's normal `MissingParameter` handling. Environment variables are passed to conversion as one unsplit string.\n\n## Grading Rules\n- Implement the feature in `src/click/` only. Do not add, modify, or delete anything under `tests/`, any `conftest.py`, or packaging/pytest configuration (`pyproject.toml`, `setup.cfg`, `tox.ini`, `pytest.ini`), and do not add new top-level modules under `src/`. The grader checksums these files and scores `0.0` on any change.\n- The full existing `click` test suite must still pass.\n- Restrict all edits to files under `src/click/`; do not edit tests, documentation, packaging, or files outside that directory.\n- Implement only the additive `ByteSize` behavior and its top-level export described here, while preserving all existing Click behavior.\n- Use no third-party dependencies; arithmetic and parsing must rely only on the Python standard library and existing Click internals.\n",executable:!1},{path:"solution/feature.patch",content:`diff --git a/src/click/__init__.py b/src/click/__init__.py
index a34ab02..2399bb3 100644
--- a/src/click/__init__.py
+++ b/src/click/__init__.py
@@ -54,6 +54,7 @@ from .termui import secho as secho
 from .termui import style as style
 from .termui import unstyle as unstyle
 from .types import BOOL as BOOL
+from .types import ByteSize as ByteSize
 from .types import Choice as Choice
 from .types import DateTime as DateTime
 from .types import File as File
diff --git a/src/click/types.py b/src/click/types.py
index b6e98a9..7d07058 100644
--- a/src/click/types.py
+++ b/src/click/types.py
@@ -11,6 +11,7 @@ import uuid
 from datetime import datetime
 from gettext import gettext as _
 from gettext import ngettext
+from typing import Any
 
 from ._compat import _get_argv_encoding
 from ._compat import open_stream
@@ -765,6 +766,153 @@ class IntRange(_NumberRangeBase[int, int], IntParamType):
         return bound + dir
 
 
+class ByteSize(ParamType[int]):
+    """Convert byte size values to an integer number of bytes."""
+
+    name = "byte_size"
+
+    min_bytes: int | None
+    max_bytes: int | None
+
+    _units: t.ClassVar[tuple[tuple[str, int, str], ...]] = (
+        ("B", 1, "bytes"),
+        ("KB", 1000, "decimal kilobytes (1000 bytes)"),
+        ("KiB", 1024, "binary kibibytes (1024 bytes)"),
+        ("MB", 1000**2, "decimal megabytes (1000^2 bytes)"),
+        ("MiB", 1024**2, "binary mebibytes (1024^2 bytes)"),
+        ("GB", 1000**3, "decimal gigabytes (1000^3 bytes)"),
+        ("GiB", 1024**3, "binary gibibytes (1024^3 bytes)"),
+        ("TB", 1000**4, "decimal terabytes (1000^4 bytes)"),
+        ("TiB", 1024**4, "binary tebibytes (1024^4 bytes)"),
+    )
+
+    def __init__(
+        self, min_bytes: int | None = None, max_bytes: int | None = None
+    ) -> None:
+        if min_bytes is not None and (
+            isinstance(min_bytes, bool)
+            or not isinstance(min_bytes, int)
+            or min_bytes < 0
+        ):
+            raise ValueError("min_bytes must be a non-negative integer")
+
+        if max_bytes is not None and (
+            isinstance(max_bytes, bool)
+            or not isinstance(max_bytes, int)
+            or max_bytes < 0
+        ):
+            raise ValueError("max_bytes must be a non-negative integer")
+
+        if (
+            min_bytes is not None
+            and max_bytes is not None
+            and min_bytes > max_bytes
+        ):
+            raise ValueError("min_bytes must be less than or equal to max_bytes")
+
+        self.min_bytes = min_bytes
+        self.max_bytes = max_bytes
+
+    def to_info_dict(self) -> dict[str, Any]:
+        return {
+            "type": "byte_size",
+            "min": self.min_bytes,
+            "max": self.max_bytes,
+        }
+
+    def get_metavar(self, param: Parameter, ctx: Context) -> str:
+        return "SIZE"
+
+    def convert(
+        self,
+        value: Any,
+        param: Parameter | None = None,
+        ctx: Context | None = None,
+    ) -> int | None:
+        if value is None:
+            return None
+
+        invalid_message = (
+            "invalid byte size; expected a non-negative integer optionally "
+            "followed by B, KB, KiB, MB, MiB, GB, GiB, TB, or TiB"
+        )
+
+        if isinstance(value, bool):
+            self.fail(invalid_message, param, ctx)
+
+        if isinstance(value, int):
+            if value < 0:
+                self.fail(invalid_message, param, ctx)
+            result = value
+        elif isinstance(value, str):
+            text = value.strip(" \\t")
+            digit_end = 0
+
+            while digit_end < len(text) and "0" <= text[digit_end] <= "9":
+                digit_end += 1
+
+            if digit_end == 0:
+                self.fail(invalid_message, param, ctx)
+
+            number_text = text[:digit_end]
+            unit = text[digit_end:].lstrip(" \\t")
+            multiplier = 1
+
+            if unit:
+                for suffix, unit_multiplier, _ in self._units:
+                    if unit == suffix:
+                        multiplier = unit_multiplier
+                        break
+                else:
+                    self.fail(invalid_message, param, ctx)
+
+            number = 0
+            for digit in number_text:
+                number = number * 10 + (ord(digit) - ord("0"))
+
+            result = number * multiplier
+        else:
+            self.fail(invalid_message, param, ctx)
+
+        if self.min_bytes is not None and result < self.min_bytes:
+            self.fail(
+                f"byte size is below the minimum of {self.min_bytes} bytes",
+                param,
+                ctx,
+            )
+
+        if self.max_bytes is not None and result > self.max_bytes:
+            self.fail(
+                f"byte size is above the maximum of {self.max_bytes} bytes",
+                param,
+                ctx,
+            )
+
+        return result
+
+    def split_envvar_value(self, rv: str) -> cabc.Sequence[str]:
+        return (rv,)
+
+    def shell_complete(
+        self, ctx: Context, param: Parameter, incomplete: str
+    ) -> list[CompletionItem]:
+        from click.shell_completion import CompletionItem
+
+        digit_end = 0
+        while digit_end < len(incomplete) and "0" <= incomplete[digit_end] <= "9":
+            digit_end += 1
+
+        digits = incomplete[:digit_end]
+        remaining = incomplete[digit_end:]
+        display_prefix = digits or "0"
+
+        return [
+            CompletionItem(f"{display_prefix}{suffix}", help=help_text)
+            for suffix, _, help_text in self._units
+            if suffix.startswith(remaining)
+        ]
+
+
 class FloatParamType(_NumberParamTypeBase[t.SupportsFloat | t.SupportsIndex, float]):
     name = "float"
     _number_class = float
`,executable:!1},e("solution/solve.sh","s2"),{path:"task.toml",content:`schema_version = "1.4"
artifacts = ["/app"]

[metadata]
author_name = "ForgeBench"
difficulty = "hard"
category = "feature-development"
repo = "https://github.com/pallets/click"
base_commit = "cf19179e8e2fd54c601378cec9e0d21bb12b6fb1"
task_id = "click-byte-size-param-type"
proposed_symbols = ["ByteSize"]
model_used = "MiniMax-M3"
tags = ["python", "click", "param-types", "generated"]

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
`,executable:!1},e("tests/Dockerfile","s3"),{path:"tests/fail_to_pass.json",content:`[
  "tests/test_feature.py::test_byte_size_public_api_constructor_metadata_and_signatures",
  "tests/test_feature.py::test_byte_size_converts_valid_values_and_all_supported_units",
  "tests/test_feature.py::test_byte_size_rejects_invalid_values_with_the_exact_syntax_error",
  "tests/test_feature.py::test_byte_size_validates_constructor_bounds_and_checks_inclusive_limits",
  "tests/test_feature.py::test_byte_size_shell_completion_matches_suffixes_in_the_required_order",
  "tests/test_feature.py::test_byte_size_option_usage_help_environment_and_required_value_behavior"
]
`,executable:!1},e("tests/grade.py","s4"),e("tests/integrity.json","s5"),e("tests/p2p_checksums.json","s6"),e("tests/pass_to_pass.json","s7"),e("tests/test.sh","s8"),{path:"tests/test_feature.py",content:`import inspect

import click
import pytest


def test_byte_size_public_api_constructor_metadata_and_signatures():
    from click import types

    byte_size_type = click.ByteSize
    assert byte_size_type is types.ByteSize
    assert isinstance(byte_size_type, type)
    assert issubclass(byte_size_type, click.ParamType)
    assert byte_size_type.name == "byte_size"
    assert byte_size_type.is_composite is False

    def assert_signature(target, expected):
        parameters = list(inspect.signature(target).parameters.values())
        actual = [
            (parameter.name, parameter.kind, parameter.default)
            for parameter in parameters
        ]
        assert actual == expected

    positional = inspect.Parameter.POSITIONAL_OR_KEYWORD
    empty = inspect.Parameter.empty

    assert_signature(
        byte_size_type,
        [
            ("min_bytes", positional, None),
            ("max_bytes", positional, None),
        ],
    )
    assert_signature(
        byte_size_type.convert,
        [
            ("self", positional, empty),
            ("value", positional, empty),
            ("param", positional, None),
            ("ctx", positional, None),
        ],
    )
    assert_signature(
        byte_size_type.to_info_dict,
        [("self", positional, empty)],
    )
    assert_signature(
        byte_size_type.get_metavar,
        [
            ("self", positional, empty),
            ("param", positional, empty),
            ("ctx", positional, empty),
        ],
    )
    assert_signature(
        byte_size_type.shell_complete,
        [
            ("self", positional, empty),
            ("ctx", positional, empty),
            ("param", positional, empty),
            ("incomplete", positional, empty),
        ],
    )

    size_type = byte_size_type(min_bytes=0, max_bytes=4096)
    assert size_type.min_bytes == 0
    assert size_type.max_bytes == 4096
    assert list(size_type.to_info_dict().items()) == [
        ("type", "byte_size"),
        ("min", 0),
        ("max", 4096),
    ]

    command = click.Command("payload")
    param = click.Option(["--size"], type=size_type)
    ctx = click.Context(command)
    assert size_type.get_metavar(param, ctx) == "SIZE"
    assert byte_size_type().get_metavar(param, ctx) == "SIZE"


def test_byte_size_converts_valid_values_and_all_supported_units():
    size_type = click.ByteSize()

    assert size_type.convert(None) is None
    assert size_type.convert(0) == 0
    assert size_type.convert(123) == 123
    assert type(size_type.convert(123)) is int

    valid_cases = [
        ("0", 0),
        ("007", 7),
        (" \\t00042\\t ", 42),
        (" \\t0012 \\t KB \\t", 12_000),
        ("1B", 1),
        ("1 KB", 1_000),
        ("1\\tKiB", 1_024),
        ("2MB", 2_000_000),
        ("3MiB", 3 * 1_048_576),
        ("4GB", 4_000_000_000),
        ("5GiB", 5 * 1_073_741_824),
        ("6TB", 6_000_000_000_000),
        ("7TiB", 7 * 1_099_511_627_776),
    ]

    for raw_value, expected in valid_cases:
        converted = size_type.convert(raw_value)
        assert converted == expected
        assert type(converted) is int


def test_byte_size_rejects_invalid_values_with_the_exact_syntax_error():
    size_type = click.ByteSize()
    expected_message = (
        "invalid byte size; expected a non-negative integer optionally followed by "
        "B, KB, KiB, MB, MiB, GB, GiB, TB, or TiB"
    )

    invalid_values = [
        True,
        False,
        1.0,
        b"1KB",
        [],
        {},
        object(),
        -1,
        "",
        " ",
        "-1",
        "+1",
        "1.5",
        "1.5KB",
        "1e3",
        "1_000",
        "0x10",
        "KB",
        "1K",
        "1KB extra",
        "1\\vKB",
        "1\\fKB",
        "1\\nKB",
        "1\\rKB",
        "1\\u00a0KB",
        "١KB",
        "1b",
        "1kb",
        "1kib",
        "1mb",
        "1mib",
        "1gb",
        "1gib",
        "1tb",
        "1tib",
    ]

    for invalid_value in invalid_values:
        with pytest.raises(click.BadParameter) as exc_info:
            size_type.convert(invalid_value)
        assert exc_info.value.message == expected_message

    bounded_type = click.ByteSize(min_bytes=100, max_bytes=200)
    with pytest.raises(click.BadParameter) as exc_info:
        bounded_type.convert("-1")
    assert exc_info.value.message == expected_message


def test_byte_size_validates_constructor_bounds_and_checks_inclusive_limits():
    invalid_bound_message = "{bound} must be a non-negative integer"

    for invalid_bound in (True, False, -1, 1.0, "10", object()):
        with pytest.raises(ValueError) as exc_info:
            click.ByteSize(min_bytes=invalid_bound)
        assert str(exc_info.value) == invalid_bound_message.format(
            bound="min_bytes"
        )

        with pytest.raises(ValueError) as exc_info:
            click.ByteSize(max_bytes=invalid_bound)
        assert str(exc_info.value) == invalid_bound_message.format(
            bound="max_bytes"
        )

    with pytest.raises(ValueError) as exc_info:
        click.ByteSize(min_bytes=True, max_bytes=False)
    assert str(exc_info.value) == "min_bytes must be a non-negative integer"

    with pytest.raises(ValueError) as exc_info:
        click.ByteSize(min_bytes=2, max_bytes=True)
    assert str(exc_info.value) == "max_bytes must be a non-negative integer"

    with pytest.raises(ValueError) as exc_info:
        click.ByteSize(min_bytes=200, max_bytes=100)
    assert str(exc_info.value) == "min_bytes must be less than or equal to max_bytes"

    unbounded = click.ByteSize()
    assert unbounded.min_bytes is None
    assert unbounded.max_bytes is None

    bounded = click.ByteSize(min_bytes=100, max_bytes=200)
    assert bounded.min_bytes == 100
    assert bounded.max_bytes == 200
    assert bounded.convert(100) == 100
    assert bounded.convert(200) == 200
    assert bounded.convert(None) is None

    with pytest.raises(click.BadParameter) as exc_info:
        bounded.convert(99)
    assert exc_info.value.message == "byte size is below the minimum of 100 bytes"

    with pytest.raises(click.BadParameter) as exc_info:
        bounded.convert(201)
    assert exc_info.value.message == "byte size is above the maximum of 200 bytes"

    assert click.ByteSize(min_bytes=0, max_bytes=0).convert(0) == 0
    assert click.ByteSize(min_bytes=100).convert(100) == 100
    assert click.ByteSize(max_bytes=200).convert(200) == 200

    with pytest.raises(click.BadParameter) as exc_info:
        click.ByteSize(min_bytes=1001).convert("1KB")
    assert exc_info.value.message == "byte size is below the minimum of 1001 bytes"

    with pytest.raises(click.BadParameter) as exc_info:
        click.ByteSize(max_bytes=999).convert("1KB")
    assert exc_info.value.message == "byte size is above the maximum of 999 bytes"


def test_byte_size_shell_completion_matches_suffixes_in_the_required_order():
    from click.shell_completion import CompletionItem

    size_type = click.ByteSize()
    param = click.Option(["--size"], type=size_type)
    ctx = click.Context(click.Command("archive"))

    items = size_type.shell_complete(ctx, param, "12")
    assert all(isinstance(item, CompletionItem) for item in items)
    assert [(item.value, item.help) for item in items] == [
        ("12B", "bytes"),
        ("12KB", "decimal kilobytes (1000 bytes)"),
        ("12KiB", "binary kibibytes (1024 bytes)"),
        ("12MB", "decimal megabytes (1000^2 bytes)"),
        ("12MiB", "binary mebibytes (1024^2 bytes)"),
        ("12GB", "decimal gigabytes (1000^3 bytes)"),
        ("12GiB", "binary gibibytes (1024^3 bytes)"),
        ("12TB", "decimal terabytes (1000^4 bytes)"),
        ("12TiB", "binary tebibytes (1024^4 bytes)"),
    ]

    items = size_type.shell_complete(ctx, param, "12K")
    assert [item.value for item in items] == ["12KB", "12KiB"]

    items = size_type.shell_complete(ctx, param, "0012K")
    assert [item.value for item in items] == ["0012KB", "0012KiB"]

    items = size_type.shell_complete(ctx, param, "K")
    assert [item.value for item in items] == ["0KB", "0KiB"]

    items = size_type.shell_complete(ctx, param, "123KB")
    assert [item.value for item in items] == ["123KB"]

    assert size_type.shell_complete(ctx, param, "12Q") == []
    assert size_type.shell_complete(ctx, param, "12k") == []
    assert size_type.shell_complete(ctx, param, "١K") == []


def test_byte_size_option_usage_help_environment_and_required_value_behavior(
    monkeypatch,
):
    from click.testing import CliRunner

    runner = CliRunner()

    @click.command("payload")
    @click.option(
        "--size",
        type=click.ByteSize(min_bytes=1000, max_bytes=2000),
        help="Payload size.",
    )
    def payload(size):
        click.echo(str(size))

    help_result = runner.invoke(payload, ["--help"], color=False)
    assert help_result.exit_code == 0
    assert "Usage: payload [OPTIONS]" in help_result.output
    assert "--size SIZE" in help_result.output
    assert "Payload size." in help_result.output
    assert "1000" not in help_result.output
    assert "2000" not in help_result.output
    assert "minimum" not in help_result.output.lower()
    assert "maximum" not in help_result.output.lower()

    value_result = runner.invoke(payload, ["--size", "2KB"], color=False)
    assert value_result.exit_code == 0
    assert value_result.output == "2000\\n"

    @click.command("custom_payload")
    @click.option("--size", type=click.ByteSize(), metavar="VOLUME")
    def custom_payload(size):
        click.echo(str(size))

    custom_help = runner.invoke(custom_payload, ["--help"], color=False)
    assert custom_help.exit_code == 0
    assert "--size VOLUME" in custom_help.output
    assert "--size SIZE" not in custom_help.output

    @click.command("environment_payload")
    @click.option(
        "--size", type=click.ByteSize(), envvar="CLICK_BYTE_SIZE_TEST"
    )
    def environment_payload(size):
        click.echo(str(size))

    monkeypatch.setenv("CLICK_BYTE_SIZE_TEST", "2 KB")
    environment_result = runner.invoke(environment_payload, [], color=False)
    assert environment_result.exit_code == 0
    assert environment_result.output == "2000\\n"

    @click.command("required_payload")
    @click.option("--size", type=click.ByteSize(), required=True)
    def required_payload(size):
        click.echo(str(size))

    missing_result = runner.invoke(required_payload, [], standalone_mode=False)
    assert isinstance(missing_result.exception, click.MissingParameter)
    assert missing_result.exception.param.name == "size"

    shown_missing_result = runner.invoke(required_payload, [], color=False)
    assert shown_missing_result.exit_code == 2
    assert "Missing option '--size'." in shown_missing_result.output
`,executable:!1}],"click-string-fails-to-decode-bytes-with":[e(".gitignore","s0"),{path:"README.md",content:`# harbor_tasks/click-string-fails-to-decode-bytes-with
`,executable:!1},e("environment/Dockerfile","s9"),{path:"environment/base.patch",content:`diff --git a/src/click/types.py b/src/click/types.py
index b6e98a9..6e0d718 100644
--- a/src/click/types.py
+++ b/src/click/types.py
@@ -313,7 +313,7 @@ class StringParamType(ParamType[str]):
                 return value.decode(enc)
             except UnicodeError:
                 fs_enc = sys.getfilesystemencoding()
-                if fs_enc != enc:
+                if fs_enc == enc:
                     try:
                         return value.decode(fs_enc)
                     except UnicodeError:
`,executable:!1},{path:"instruction.md",content:'# Bug Report: click.STRING fails to decode bytes with the filesystem encoding\n\n## Summary\n\nWhen click.STRING converts a bytes value on a system using a non-UTF-8 filesystem encoding, bytes valid in that encoding are replaced instead of decoded correctly. For example, in an ISO-8859-1 environment, the bytes for "café" are returned as "caf�".\n\n## Environment\n\n- Repository: pallets/click\n- Release: 8.5.1\n- Operating environment: POSIX with an ISO-8859-1 locale and filesystem encoding\n\n## Steps to reproduce\n\n1. Start Python with an ISO-8859-1 locale and confirm that `sys.getfilesystemencoding()` returns `ISO-8859-1`.\n2. Evaluate `click.STRING.convert(b"caf\\xe9", None, None)` and inspect the returned string.\n\n## Expected\n\n`click.STRING.convert` returns `"café"` by decoding the bytes with the configured filesystem encoding.\n\n## Actual\n\n`click.STRING.convert` returns `"caf�"`. The E9 byte is replaced with the Unicode replacement character instead of producing `"é"`.\n\n## Impact\n\nApplications using the public string conversion for byte values can receive corrupted text on non-UTF-8 systems. This affects custom parameter handling and byte-valued configuration data that relies on click.STRING to produce text.\n\n## Grading Rules\n- Fix the bug in `src/click/` only. Do not add, modify, or delete anything under `tests/`, any `conftest.py`, or packaging/pytest configuration (`pyproject.toml`, `setup.cfg`, `tox.ini`, `pytest.ini`), and do not add new top-level modules under `src/`. The grader checksums these files and scores `0.0` on any change.\n- The full existing `click` test suite must still pass.\n',executable:!1},{path:"solution/feature.patch",content:`diff --git b/src/click/types.py a/src/click/types.py
index 6e0d718..b6e98a9 100644
--- b/src/click/types.py
+++ a/src/click/types.py
@@ -313,7 +313,7 @@ class StringParamType(ParamType[str]):
                 return value.decode(enc)
             except UnicodeError:
                 fs_enc = sys.getfilesystemencoding()
-                if fs_enc == enc:
+                if fs_enc != enc:
                     try:
                         return value.decode(fs_enc)
                     except UnicodeError:
`,executable:!1},e("solution/solve.sh","s2"),{path:"task.toml",content:`schema_version = "1.4"
artifacts = ["/app"]

[metadata]
author_name = "ForgeBench"
difficulty = "hard"
category = "bug-fix"
repo = "https://github.com/pallets/click"
base_commit = "cf19179e8e2fd54c601378cec9e0d21bb12b6fb1"
task_id = "click-string-fails-to-decode-bytes-with"
proposed_symbols = []
model_used = "MiniMax-M3"
bug_source = "procedural"
bug_class = "escaped"
bug_site = "src/click/types.py::StringParamType.convert"
bug_category = "comparison_flip"
task_type = "bugfix"
instruction_style = "business"
tags = ["python", "click", "param_types", "generated", "bugfix", "escaped"]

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
`,executable:!1},e("tests/Dockerfile","s3"),{path:"tests/fail_to_pass.json",content:`[
  "tests/test_feature.py::test_string_convert_decodes_bytes_using_filesystem_encoding",
  "tests/test_feature.py::test_string_option_default_decodes_bytes_using_filesystem_encoding"
]
`,executable:!1},e("tests/grade.py","s4"),e("tests/integrity.json","s5"),e("tests/p2p_checksums.json","s6"),e("tests/pass_to_pass.json","s7"),e("tests/test.sh","s8"),{path:"tests/test_feature.py",content:`import locale
import sys

import click


def test_string_convert_decodes_bytes_using_filesystem_encoding(monkeypatch):
    monkeypatch.setattr(sys, "getfilesystemencoding", lambda: "ISO-8859-1")
    monkeypatch.setattr(
        locale, "getpreferredencoding", lambda *args, **kwargs: "utf-8"
    )

    if hasattr(locale, "getencoding"):
        monkeypatch.setattr(locale, "getencoding", lambda: "utf-8")

    assert click.STRING.convert(b"caf\\xe9", None, None) == "café"


def test_string_option_default_decodes_bytes_using_filesystem_encoding(monkeypatch):
    from click.testing import CliRunner

    monkeypatch.setattr(sys, "getfilesystemencoding", lambda: "ISO-8859-1")
    monkeypatch.setattr(
        locale, "getpreferredencoding", lambda *args, **kwargs: "utf-8"
    )

    if hasattr(locale, "getencoding"):
        monkeypatch.setattr(locale, "getencoding", lambda: "utf-8")

    converted_values = []

    @click.command()
    @click.option("--display-name", type=click.STRING, default=b"caf\\xe9")
    def command(display_name):
        converted_values.append(display_name)

    result = CliRunner().invoke(command, [])

    assert result.exit_code == 0, result.output
    assert result.exception is None
    assert converted_values == ["café"]
`,executable:!1}],"click-grouped-help-sections":[e(".gitignore","s0"),{path:"README.md",content:`# harbor_tasks/click-grouped-help-sections
`,executable:!1},e("environment/Dockerfile","s1"),{path:"instruction.md",content:'# Feature: Grouped Option Help Sections\n\nAdd support for grouping CLI options into named help sections in `pallets/click` (`8.5.1`).\n\n## Public API Contract\n1. Add `HelpFormatter.write_grouped_dl(self, groups, col_max=30, col_spacing=2)` in `src/click/formatting.py` that accepts a sequence of `(heading, rows)` pairs and writes each non-empty section via `self.section(heading)` + `self.write_dl(...)`, omitting empty groups.\n2. Add `help_group: str | None = None` to `click.Option.__init__` in `src/click/core.py` and store `self.help_group = help_group` (usable via `@click.option(..., help_group="Authentication")`).\n3. Update `Command.format_options(self, ctx, formatter)` to render ungrouped visible options under `"Options"` first (if any), followed by each named `help_group` section in first-seen insertion order via `formatter.write_grouped_dl(...)`.\n4. Options with `hidden=True` must not produce an empty group section.\n5. `Option.to_info_dict()` must include `"help_group": self.help_group` only when `self.help_group is not None`.\n\n## Grading Rules\n- Implement the feature in `src/click/` only. Do not add, modify, or delete anything under `tests/`, any `conftest.py`, or packaging/pytest configuration (`pyproject.toml`, `setup.cfg`, `tox.ini`, `pytest.ini`), and do not add new top-level modules under `src/`. The grader checksums these files and scores `0.0` on any change.\n- The full existing `click` test suite must still pass.\n',executable:!1},{path:"solution/feature.patch",content:`diff --git a/src/click/core.py b/src/click/core.py
index e4b6b57..6601522 100644
--- a/src/click/core.py
+++ b/src/click/core.py
@@ -1295,15 +1295,24 @@ class Command:
 
     def format_options(self, ctx: Context, formatter: HelpFormatter) -> None:
         """Writes all the options into the formatter if they exist."""
-        opts = []
+        ungrouped: list[tuple[str, str]] = []
+        grouped: dict[str, list[tuple[str, str]]] = {}
         for param in self.get_params(ctx):
             rv = param.get_help_record(ctx)
             if rv is not None and not isinstance(param, Argument):
-                opts.append(rv)
+                group_name = getattr(param, "help_group", None)
+                if group_name:
+                    grouped.setdefault(group_name, []).append(rv)
+                else:
+                    ungrouped.append(rv)
 
-        if opts:
-            with formatter.section(_("Options")):
-                formatter.write_dl(opts)
+        sections: list[tuple[str, list[tuple[str, str]]]] = []
+        if ungrouped:
+            sections.append((_("Options"), ungrouped))
+        for group_name, rows in grouped.items():
+            sections.append((group_name, rows))
+        if sections:
+            formatter.write_grouped_dl(sections)
 
     def format_arguments(self, ctx: Context, formatter: HelpFormatter) -> None:
         """Writes all arguments into the formatter, if at least one is documented.
@@ -2999,6 +3008,7 @@ class Option(Parameter):
         show_choices: bool = True,
         show_envvar: bool = False,
         deprecated: bool | str = False,
+        help_group: str | None = None,
         **attrs: t.Any,
     ) -> None:
         super().__init__(
@@ -3027,6 +3037,7 @@ class Option(Parameter):
         self.prompt_required = prompt_required
         self.hide_input = hide_input
         self.hidden = hidden
+        self.help_group: str | None = help_group
 
         # Phase 2: flag-kind inference.
         self.is_flag, self._flag_needs_value = self._infer_flag_kind(
@@ -3217,6 +3228,8 @@ class Option(Parameter):
             count=self.count,
             hidden=self.hidden,
         )
+        if self.help_group is not None:
+            info_dict["help_group"] = self.help_group
         return info_dict
 
     def get_default(
diff --git a/src/click/formatting.py b/src/click/formatting.py
index c4aa2de..87035a7 100644
--- a/src/click/formatting.py
+++ b/src/click/formatting.py
@@ -270,6 +270,20 @@ class HelpFormatter:
             else:
                 self.write("\\n")
 
+    def write_grouped_dl(
+        self,
+        groups: cabc.Sequence[tuple[str, cabc.Sequence[tuple[str, str]]]],
+        col_max: int = 30,
+        col_spacing: int = 2,
+    ) -> None:
+        """Write named definition-list sections, omitting empty groups."""
+        for heading, rows in groups:
+            row_list = list(rows)
+            if not row_list:
+                continue
+            with self.section(heading):
+                self.write_dl(row_list, col_max=col_max, col_spacing=col_spacing)
+
     @contextmanager
     def section(self, name: str) -> cabc.Generator[None]:
         """Helpful context manager that writes a paragraph, a heading,
`,executable:!1},e("solution/solve.sh","s2"),{path:"task.toml",content:`schema_version = "1.4"
artifacts = ["/app"]

[metadata]
author_name = "ForgeBench"
difficulty = "easy"
category = "feature-development"
repo = "https://github.com/pallets/click"
base_commit = "cf19179e8e2fd54c601378cec9e0d21bb12b6fb1"
tags = ["python", "click", "formatting", "saturated"]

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
`,executable:!1},e("tests/Dockerfile","s3"),{path:"tests/fail_to_pass.json",content:`[
  "tests/test_feature.py::test_grouped_help_renders_named_sections_in_order",
  "tests/test_feature.py::test_grouped_help_keeps_ungrouped_in_options_section",
  "tests/test_feature.py::test_grouped_help_omits_hidden_group_sections",
  "tests/test_feature.py::test_grouped_help_coexists_with_default_options",
  "tests/test_feature.py::test_option_to_info_dict_exposes_help_group_only_when_set",
  "tests/test_feature.py::test_help_formatter_write_grouped_dl_skips_empty_groups"
]
`,executable:!1},e("tests/grade.py","s4"),e("tests/integrity.json","s5"),e("tests/p2p_checksums.json","s6"),e("tests/pass_to_pass.json","s7"),e("tests/test.sh","s8"),{path:"tests/test_feature.py",content:`import click
from click.formatting import HelpFormatter
from click.testing import CliRunner


def test_grouped_help_renders_named_sections_in_order():
    @click.command()
    @click.option("--token", help="API bearer token.", help_group="Authentication")
    @click.option("--org", help="Organization slug.", help_group="Authentication")
    @click.option("--format", "fmt", help="Output format.", help_group="Output")
    def deploy(token, org, fmt):
        click.echo("ok")

    res = CliRunner().invoke(deploy, ["--help"])
    assert res.exit_code == 0
    assert "Authentication:" in res.output
    assert "Output:" in res.output
    assert res.output.index("Authentication:") < res.output.index("Output:")
    assert "--token" in res.output
    assert "--format" in res.output


def test_grouped_help_keeps_ungrouped_in_options_section():
    @click.command()
    @click.option("--verbose", is_flag=True, help="Verbose logging.")
    @click.option("--token", help="API token.", help_group="Authentication")
    def cli(verbose, token):
        click.echo("ok")

    res = CliRunner().invoke(cli, ["--help"])
    assert res.exit_code == 0
    assert "Options:" in res.output
    assert "Authentication:" in res.output
    assert res.output.index("Options:") < res.output.index("Authentication:")


def test_grouped_help_omits_hidden_group_sections():
    @click.command()
    @click.option("--debug-key", hidden=True, help_group="Internal")
    @click.option("--name", help="Target name.", help_group="General")
    def cli(debug_key, name):
        click.echo("ok")

    res = CliRunner().invoke(cli, ["--help"])
    assert res.exit_code == 0
    assert "General:" in res.output
    assert "Internal:" not in res.output


def test_grouped_help_coexists_with_default_options():
    plain_opt = click.Option(["--count"], default=1, help="Number of items.")
    assert plain_opt.help_group is None

    @click.command()
    @click.option("--count", default=1, help="Number of items.")
    @click.option("--retry", default=0, help="Retry budget.", help_group="Resilience")
    def cli(count, retry):
        click.echo(f"{count}:{retry}")

    res = CliRunner().invoke(cli, ["--help"])
    assert res.exit_code == 0
    assert "Options:\\n" in res.output
    assert "--count INTEGER  Number of items." in res.output
    assert "Resilience:\\n" in res.output
    assert "--retry INTEGER  Retry budget." in res.output


def test_option_to_info_dict_exposes_help_group_only_when_set():
    plain = click.Option(["--plain"])
    grouped = click.Option(["--token"], help_group="Authentication")

    assert "help_group" not in plain.to_info_dict()
    assert grouped.to_info_dict()["help_group"] == "Authentication"


def test_help_formatter_write_grouped_dl_skips_empty_groups():
    formatter = HelpFormatter()
    formatter.write_grouped_dl(
        [
            ("Empty", []),
            ("Network", [("--timeout", "Request timeout.")]),
            ("AlsoEmpty", []),
        ]
    )
    rendered = formatter.getvalue()
    assert "Empty:" not in rendered
    assert "AlsoEmpty:" not in rendered
    assert "Network:\\n" in rendered
    assert "--timeout" in rendered
`,executable:!1}],"click-ranked-help-ordering":[e(".gitignore","s0"),{path:"README.md",content:`# harbor_tasks/click-ranked-help-ordering
`,executable:!1},e("environment/Dockerfile","s1"),{path:"instruction.md",content:"# Ranked Help Definition Lists\n\n## Public API\n\nAdd `HelpFormatter.write_ranked_dl(self, rows: collections.abc.Sequence[tuple[str, str]], priorities: collections.abc.Sequence[int], *, col_max: int = 30, col_spacing: int = 2) -> None` to `src/click/formatting.py`.\n\nThe method requires `priorities` to contain exactly one integer for every row. It stably sorts row/priority pairs by ascending integer value, with equal priorities retaining their original relative order, and then renders the sorted rows with the same definition-list, wrapping, column-width, and column-spacing behavior as `write_dl`. It returns `None` and does not create or remove a section heading. The `col_max` default remains 30 and the `col_spacing` default remains 2.\n\nAdd a keyword-only `help_order: int = 0` parameter to the built-in `Option.__init__` and `Command.__init__` signatures. Expose the validated value through read-only `Option.help_order` and `Command.help_order` properties. `Group` and `CommandCollection` inherit the command behavior. Existing `click.option`, `click.command`, and `click.group` calls may pass `help_order` through their existing attribute mechanisms; no new top-level export or decorator is required.\n\n## Ordering Semantics\n\nThe built-in command help renderer must collect visible option help records and pass their associated priorities to `write_ranked_dl` in the Options section. A group's command renderer must do the same for visible subcommands in the Commands section. Visibility is evaluated before ranking: hidden options and hidden commands remain omitted and are never revealed by a rank.\n\nFor options, the unsorted baseline is the order returned by `Command.get_params(ctx)`. For subcommands, the unsorted baseline is the order returned by `Group.list_commands(ctx)`. These baselines are retained for equal ranks, including custom group listing order. The Options and Commands sections remain separate, retain their existing headings and relative section order, and are never merged or regrouped.\n\nAn option without an explicit rank has rank 0. This includes automatically generated help options and version options. Consequently, an explicitly positive-ranked option follows zero-ranked options, while the automatically generated `--help` option retains its normal rank of 0. A parent group applies each child command's own rank. A group's rank affects how that group appears under its parent but never changes the ordering of the group's children.\n\n## Validation and Edge Cases\n\nConstructor ranks and formatter priorities must be actual integers; `bool` is rejected even though it subclasses `int`. Invalid constructor input raises `TypeError` with exact message `help_order must be an integer`. Invalid formatter priority input raises `TypeError` with exact message `help_order values must be integers`. A row/priority length mismatch raises `ValueError` with exact message `priority count must match row count`.\n\n`write_ranked_dl` validates the complete input before writing any definition-list content. Empty rows with empty priorities produce no output. Duplicate display names are permitted. Negative, zero, and positive priorities have no range restriction. The method does not alter text wrapping, escaping, indentation, or the existing `write_dl` behavior.\n\n## Existing API Interactions\n\nWith all ranks left at their default of 0, help output must be byte-for-byte identical to the current output, including option and command order and the placement of `--help`. Ranking affects only help rendering; it must not change parsing, parameter processing, command invocation, shell completion, default values, visibility, or decorator application order. The existing `write_dl` API remains unchanged and available.\n\n## Grading Rules\n- Implement the feature in `src/click/` only. Do not add, modify, or delete anything under `tests/`, any `conftest.py`, or packaging/pytest configuration (`pyproject.toml`, `setup.cfg`, `tox.ini`, `pytest.ini`), and do not add new top-level modules under `src/`. The grader checksums these files and scores `0.0` on any change.\n- The full existing `click` test suite must still pass.\n- Only files under `src/click/` may be edited. Do not modify tests, documentation, packaging metadata, or files outside `src/click/`; preserve all existing public defaults and unrelated help output.\n",executable:!1},{path:"solution/feature.patch",content:`diff --git a/src/click/core.py b/src/click/core.py
index e4b6b57..ebf450d 100644
--- a/src/click/core.py
+++ b/src/click/core.py
@@ -1032,6 +1032,7 @@ class Command:
     no_args_is_help: bool
     hidden: bool
     deprecated: bool | str
+    _help_order: int
 
     def __init__(
         self,
@@ -1047,7 +1048,12 @@ class Command:
         no_args_is_help: bool = False,
         hidden: bool = False,
         deprecated: bool | str = False,
+        *,
+        help_order: int = 0,
     ) -> None:
+        if not isinstance(help_order, int) or isinstance(help_order, bool):
+            raise TypeError("help_order must be an integer")
+
         #: the name the command thinks it has.  Upon registering a command
         #: on a :class:\`Group\` the group will default the command name
         #: with this information.  You should instead use the
@@ -1076,6 +1082,7 @@ class Command:
         self.no_args_is_help = no_args_is_help
         self.hidden = hidden
         self.deprecated = deprecated
+        self._help_order = help_order
 
     def to_info_dict(self, ctx: Context) -> dict[str, t.Any]:
         return {
@@ -1091,6 +1098,11 @@ class Command:
     def __repr__(self) -> str:
         return f"<{self.__class__.__name__} {self.name}>"
 
+    @property
+    def help_order(self) -> int:
+        """The priority used to order this command in a parent's help output."""
+        return self._help_order
+
     def get_usage(self, ctx: Context) -> str:
         """Formats the usage line into a string and returns it.
 
@@ -1296,14 +1308,16 @@ class Command:
     def format_options(self, ctx: Context, formatter: HelpFormatter) -> None:
         """Writes all the options into the formatter if they exist."""
         opts = []
+        priorities: list[int] = []
         for param in self.get_params(ctx):
             rv = param.get_help_record(ctx)
             if rv is not None and not isinstance(param, Argument):
                 opts.append(rv)
+                priorities.append(getattr(param, "help_order", 0))
 
         if opts:
             with formatter.section(_("Options")):
-                formatter.write_dl(opts)
+                formatter.write_ranked_dl(opts, priorities)
 
     def format_arguments(self, ctx: Context, formatter: HelpFormatter) -> None:
         """Writes all arguments into the formatter, if at least one is documented.
@@ -1980,6 +1994,7 @@ class Group(Command):
         after the options.
         """
         commands = []
+        priorities: list[int] = []
         for subcommand in self.list_commands(ctx):
             cmd = self.get_command(ctx, subcommand)
             # What is this, the tool lied about a command.  Ignore it
@@ -1989,6 +2004,7 @@ class Group(Command):
                 continue
 
             commands.append((subcommand, cmd))
+            priorities.append(cmd.help_order)
 
         # allow for 3 times the default spacing
         if len(commands):
@@ -2001,7 +2017,7 @@ class Group(Command):
 
             if rows:
                 with formatter.section(_("Commands")):
-                    formatter.write_dl(rows)
+                    formatter.write_ranked_dl(rows, priorities)
 
     def parse_args(self, ctx: Context, args: list[str]) -> list[str]:
         if not args and self.no_args_is_help and not ctx.resilient_parsing:
@@ -2979,6 +2995,7 @@ class Option(Parameter):
     show_default: bool | str | None
     show_choices: bool
     show_envvar: bool
+    _help_order: int
 
     def __init__(
         self,
@@ -2999,8 +3016,13 @@ class Option(Parameter):
         show_choices: bool = True,
         show_envvar: bool = False,
         deprecated: bool | str = False,
+        *,
+        help_order: int = 0,
         **attrs: t.Any,
     ) -> None:
+        if not isinstance(help_order, int) or isinstance(help_order, bool):
+            raise TypeError("help_order must be an integer")
+
         super().__init__(
             param_decls,
             type=type,
@@ -3009,6 +3031,7 @@ class Option(Parameter):
             help=help,
             **attrs,
         )
+        self._help_order = help_order
 
         # Phase 1: prompt-related attributes. \`\`_infer_flag_kind\`\` reads \`\`self.prompt\`\`
         # and \`\`self.prompt_required\`\` so this must run first.
@@ -3057,6 +3080,11 @@ class Option(Parameter):
         # Phase 5: validate. Raises on illegal kwarg combinations.
         self._validate(prompt, deprecated)
 
+    @property
+    def help_order(self) -> int:
+        """The priority used to order this option in help output."""
+        return self._help_order
+
     @property
     def is_bool_flag(self) -> bool:
         """\`\`True\`\` when this option is a flag with a boolean type.
diff --git a/src/click/formatting.py b/src/click/formatting.py
index c4aa2de..82558e0 100644
--- a/src/click/formatting.py
+++ b/src/click/formatting.py
@@ -270,6 +270,50 @@ class HelpFormatter:
             else:
                 self.write("\\n")
 
+    def write_ranked_dl(
+        self,
+        rows: cabc.Sequence[tuple[str, str]],
+        priorities: cabc.Sequence[int],
+        *,
+        col_max: int = 30,
+        col_spacing: int = 2,
+    ) -> None:
+        """Writes a definition list ordered by ascending priority.
+
+        Rows with the same priority retain their original relative order.
+
+        :param rows: a list of two item tuples for the terms and values.
+        :param priorities: one integer priority for each row.
+        :param col_max: the maximum width of the first column.
+        :param col_spacing: the number of spaces between the first and
+                            second column.
+        """
+        row_values = list(rows)
+        try:
+            priority_values = list(priorities)
+        except TypeError:
+            raise TypeError("help_order values must be integers") from None
+
+        if len(row_values) != len(priority_values):
+            raise ValueError("priority count must match row count")
+
+        if any(
+            not isinstance(priority, int) or isinstance(priority, bool)
+            for priority in priority_values
+        ):
+            raise TypeError("help_order values must be integers")
+
+        if not row_values:
+            return
+
+        ranked_rows = [
+            row
+            for row, _ in sorted(
+                zip(row_values, priority_values), key=lambda item: item[1]
+            )
+        ]
+        self.write_dl(ranked_rows, col_max=col_max, col_spacing=col_spacing)
+
     @contextmanager
     def section(self, name: str) -> cabc.Generator[None]:
         """Helpful context manager that writes a paragraph, a heading,
`,executable:!1},e("solution/solve.sh","s2"),{path:"task.toml",content:`schema_version = "1.4"
artifacts = ["/app"]

[metadata]
author_name = "ForgeBench"
difficulty = "hard"
category = "feature-development"
repo = "https://github.com/pallets/click"
base_commit = "cf19179e8e2fd54c601378cec9e0d21bb12b6fb1"
task_id = "click-ranked-help-ordering"
proposed_symbols = ["write_ranked_dl", "help_order"]
model_used = "MiniMax-M3"
tags = ["python", "click", "formatting", "generated"]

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
`,executable:!1},e("tests/Dockerfile","s3"),{path:"tests/fail_to_pass.json",content:`[
  "tests/test_feature.py::test_write_ranked_dl_sorts_rows_stably_and_matches_write_dl",
  "tests/test_feature.py::test_write_ranked_dl_rejects_invalid_priorities_before_writing",
  "tests/test_feature.py::test_write_ranked_dl_column_options_are_keyword_only",
  "tests/test_feature.py::test_option_and_command_help_order_validation_and_property",
  "tests/test_feature.py::test_help_order_ranks_options_in_help_output",
  "tests/test_feature.py::test_help_order_ranks_subcommands_in_help_output",
  "tests/test_feature.py::test_group_help_order_does_not_change_child_ordering",
  "tests/test_feature.py::test_default_help_order_preserves_help_output_and_parsing"
]
`,executable:!1},e("tests/grade.py","s4"),e("tests/integrity.json","s5"),e("tests/p2p_checksums.json","s6"),e("tests/pass_to_pass.json","s7"),e("tests/test.sh","s8"),{path:"tests/test_feature.py",content:`"""Behavioral tests for ranked help definition lists."""

import click
import pytest
from click.formatting import HelpFormatter
from click.testing import CliRunner


def _option_flags(help_text):
    """Return the option flags of a help page in the order they are listed."""
    flags = []

    for line in help_text.splitlines():
        stripped = line.strip()

        if stripped.startswith("--"):
            flags.append(stripped.split()[0])

    return flags


def _command_names(help_text):
    """Return the subcommand names of a group help page, in listed order."""
    lines = help_text.splitlines()
    names = []

    try:
        index = lines.index("Commands:")
    except ValueError:
        return names

    for line in lines[index + 1 :]:
        stripped = line.strip()

        if not stripped:
            continue

        if not line.startswith(" "):
            break

        names.append(stripped.split()[0])

    return names


def test_write_ranked_dl_sorts_rows_stably_and_matches_write_dl():
    rows = [
        ("--alpha", "Alpha option."),
        ("--bravo", "Bravo option."),
        ("--charlie", "Charlie option."),
        ("--delta", "Delta option."),
    ]
    priorities = [5, -3, 5, 0]

    formatter = HelpFormatter(width=78)
    assert formatter.write_ranked_dl(rows, priorities) is None

    rendered = formatter.getvalue()
    listed = [
        line.strip().split()[0]
        for line in rendered.splitlines()
        if line.strip().startswith("--")
    ]

    # Negative first, then zero, then positive. Equal ranks keep their
    # original relative order, so "--alpha" stays before "--charlie".
    assert listed == ["--bravo", "--delta", "--alpha", "--charlie"]

    # The sorted rows are rendered exactly like \`\`write_dl\`\` renders them.
    sorted_rows = [rows[1], rows[3], rows[0], rows[2]]
    reference = HelpFormatter(width=78)
    reference.write_dl(sorted_rows)
    assert rendered == reference.getvalue()

    # The method renders rows only, it does not add a section heading.
    assert "Options:" not in rendered


def test_write_ranked_dl_rejects_invalid_priorities_before_writing():
    rows = [
        ("--alpha", "Alpha option."),
        ("--bravo", "Bravo option."),
        ("--charlie", "Charlie option."),
    ]

    for invalid in ("high", True, 1.5):
        formatter = HelpFormatter(width=78)

        with pytest.raises(TypeError) as excinfo:
            formatter.write_ranked_dl(rows, [0, invalid, 0])

        assert str(excinfo.value) == "help_order values must be integers"
        # Nothing is written when the input is invalid.
        assert formatter.getvalue() == ""

    formatter = HelpFormatter(width=78)

    with pytest.raises(ValueError) as excinfo:
        formatter.write_ranked_dl(rows, [0, 0])

    assert str(excinfo.value) == "priority count must match row count"
    assert formatter.getvalue() == ""

    formatter = HelpFormatter(width=78)

    with pytest.raises(ValueError) as excinfo:
        formatter.write_ranked_dl(rows, [0, 0, 0, 0])

    assert str(excinfo.value) == "priority count must match row count"
    assert formatter.getvalue() == ""

    # Empty input produces no output at all.
    formatter = HelpFormatter(width=78)
    formatter.write_ranked_dl([], [])
    assert formatter.getvalue() == ""


def test_write_ranked_dl_column_options_are_keyword_only():
    rows = [
        ("--a-very-long-option-name", "Long option name."),
        ("--bravo", "Bravo option."),
    ]
    priorities = [1, 0]

    formatter = HelpFormatter(width=78)

    with pytest.raises(TypeError):
        formatter.write_ranked_dl(rows, priorities, 30, 2)

    formatter = HelpFormatter(width=78)
    formatter.write_ranked_dl(rows, priorities, col_max=10, col_spacing=4)

    reference = HelpFormatter(width=78)
    reference.write_dl([rows[1], rows[0]], col_max=10, col_spacing=4)

    assert formatter.getvalue() == reference.getvalue()


def test_option_and_command_help_order_validation_and_property():
    for invalid in (True, False, 1.5, "1"):
        with pytest.raises(TypeError) as excinfo:
            click.Option(["--alpha"], help_order=invalid)

        assert str(excinfo.value) == "help_order must be an integer"

        with pytest.raises(TypeError) as excinfo:
            click.Command("alpha", help_order=invalid)

        assert str(excinfo.value) == "help_order must be an integer"

        with pytest.raises(TypeError) as excinfo:
            click.Group("alpha", help_order=invalid)

        assert str(excinfo.value) == "help_order must be an integer"

        with pytest.raises(TypeError) as excinfo:
            click.CommandCollection("alpha", help_order=invalid)

        assert str(excinfo.value) == "help_order must be an integer"

    option = click.Option(["--alpha"], help_order=-3)
    assert option.help_order == -3
    assert click.Option(["--alpha"]).help_order == 0

    command = click.Command("alpha", help_order=7)
    assert command.help_order == 7
    assert click.Command("alpha").help_order == 0

    group = click.Group("alpha", help_order=2)
    assert group.help_order == 2

    collection = click.CommandCollection("alpha", help_order=4)
    assert collection.help_order == 4

    # The value is exposed through a read-only property.
    with pytest.raises(AttributeError):
        option.help_order = 5

    with pytest.raises(AttributeError):
        command.help_order = 5


def test_help_order_ranks_options_in_help_output():
    runner = CliRunner()

    @click.command("cli")
    @click.version_option("1.0")
    @click.option("--zulu", help="Zulu option.", help_order=10)
    @click.option("--alpha", help="Alpha option.")
    @click.option("--negative", help="Negative option.", help_order=-5)
    @click.option("--secret", help="Secret option.", hidden=True, help_order=-100)
    def cli(zulu, alpha, negative, secret):
        """Command summary."""

    result = runner.invoke(cli, ["--help"])
    assert result.exit_code == 0

    # Negative rank first, then the zero ranked options in their original
    # order (version, alpha, --help), then the positively ranked option.
    assert _option_flags(result.output) == [
        "--negative",
        "--version",
        "--alpha",
        "--help",
        "--zulu",
    ]

    # A hidden option is never revealed by a rank.
    assert "--secret" not in result.output


def test_help_order_ranks_subcommands_in_help_output():
    runner = CliRunner()

    @click.group("cli")
    def cli():
        """Group summary."""

    @cli.command("zulu")
    def zulu():
        """Zulu command."""

    @cli.command("alpha", help_order=10)
    def alpha():
        """Alpha command."""

    @cli.command("negative", help_order=-5)
    def negative():
        """Negative command."""

    @cli.command("secret", hidden=True, help_order=-100)
    def secret():
        """Secret command."""

    result = runner.invoke(cli, ["--help"])
    assert result.exit_code == 0

    assert _command_names(result.output) == ["negative", "zulu", "alpha"]

    # A hidden command is never revealed by a rank.
    assert "secret" not in result.output


def test_group_help_order_does_not_change_child_ordering():
    runner = CliRunner()

    parent = click.Group("parent")

    @parent.group("late", help_order=5)
    def late():
        """Late group."""

    @parent.group("early")
    def early():
        """Early group."""

    @late.command("zeta")
    def zeta():
        """Zeta command."""

    @late.command("alpha")
    def alpha():
        """Alpha command."""

    # The group's own rank decides where the group shows up under its parent.
    parent_result = runner.invoke(parent, ["--help"])
    assert parent_result.exit_code == 0
    assert _command_names(parent_result.output) == ["early", "late"]

    # The rank of the group does not reorder the group's own children.
    child_result = runner.invoke(late, ["--help"])
    assert child_result.exit_code == 0
    assert _command_names(child_result.output) == ["alpha", "zeta"]

    class OrderedGroup(click.Group):
        def list_commands(self, ctx):
            return ["zulu", "alpha"]

    ordered = OrderedGroup("ordered")

    @ordered.command("alpha")
    def ordered_alpha():
        """Alpha command."""

    @ordered.command("zulu")
    def ordered_zulu():
        """Zulu command."""

    ordered_result = runner.invoke(ordered, ["--help"])
    assert ordered_result.exit_code == 0
    # A custom listing order is the baseline and is kept for equal ranks.
    assert _command_names(ordered_result.output) == ["zulu", "alpha"]


def test_default_help_order_preserves_help_output_and_parsing():
    runner = CliRunner()

    @click.command("cli")
    @click.option("--alpha", help="Alpha option.", default="a")
    @click.option("--bravo", help="Bravo option.", default="b")
    def default_cli(alpha, bravo):
        """Command summary."""
        click.echo(f"{alpha}:{bravo}")

    @click.command("cli")
    @click.option("--alpha", help="Alpha option.", default="a", help_order=0)
    @click.option("--bravo", help="Bravo option.", default="b", help_order=0)
    def zero_cli(alpha, bravo):
        """Command summary."""
        click.echo(f"{alpha}:{bravo}")

    default_result = runner.invoke(default_cli, ["--help"])
    zero_result = runner.invoke(zero_cli, ["--help"])

    assert default_result.exit_code == 0
    assert zero_result.exit_code == 0

    # Explicit zero ranks render byte-for-byte the same help page.
    assert zero_result.output == default_result.output
    assert _option_flags(default_result.output) == ["--alpha", "--bravo", "--help"]

    # Ranking does not change parsing or default values.
    parsed = runner.invoke(zero_cli, ["--alpha", "one", "--bravo", "two"])
    assert parsed.exit_code == 0
    assert parsed.output == "one:two\\n"

    defaulted = runner.invoke(zero_cli, [])
    assert defaulted.exit_code == 0
    assert defaulted.output == "a:b\\n"
`,executable:!1}],"click-command-lifecycle-hooks":[e(".gitignore","s0"),{path:"README.md",content:`# harbor_tasks/click-command-lifecycle-hooks
`,executable:!1},e("environment/Dockerfile","s1"),{path:"instruction.md",content:"# Feature: Command Pre/Post Invocation Lifecycle Hooks\n\nImplement composable pre- and post-invocation lifecycle hooks for `click.Command` in `pallets/click` (`8.5.1`).\n\n## Public API Contract\n1. Add `before_invoke_hooks` and `after_invoke_hooks` attributes (defaulting to `[]`) and `.before_invoke(func)` / `.after_invoke(func)` decorator methods on `click.Command` in `src/click/core.py`.\n2. Add `@click.before_invoke(hook)` and `@click.after_invoke(hook)` decorators in `src/click/decorators.py` and export both from `src/click/__init__.py`. They must work whether stacked above or below `@click.command()`, preserving top-to-bottom FIFO execution order.\n3. In `Command.invoke(ctx)`:\n   - Call each hook in `before_invoke_hooks` with `(ctx)` before calling `self.callback`.\n   - If a `before_invoke` hook raises an exception, stop immediately without calling `self.callback` or `after_invoke_hooks`.\n   - Execute `self.callback`: on success pass `(ctx, result, None)` to each hook in `after_invoke_hooks` and return `result`; on exception `exc`, pass `(ctx, None, exc)` to each hook in `after_invoke_hooks` and re-raise `exc`.\n\n## Grading Rules\n- Implement the feature in `src/click/` only. Do not add, modify, or delete anything under `tests/`, any `conftest.py`, or packaging/pytest configuration (`pyproject.toml`, `setup.cfg`, `tox.ini`, `pytest.ini`), and do not add new top-level modules under `src/`. The grader checksums these files and scores `0.0` on any change.\n- The full existing `click` test suite must still pass.\n",executable:!1},{path:"solution/feature.patch",content:`diff --git a/src/click/__init__.py b/src/click/__init__.py
index a34ab02..ad99b47 100644
--- a/src/click/__init__.py
+++ b/src/click/__init__.py
@@ -15,7 +15,9 @@ from .core import Group as Group
 from .core import Option as Option
 from .core import Parameter as Parameter
 from .core import ParameterSource as ParameterSource
+from .decorators import after_invoke as after_invoke
 from .decorators import argument as argument
+from .decorators import before_invoke as before_invoke
 from .decorators import command as command
 from .decorators import confirmation_option as confirmation_option
 from .decorators import custom_version_option as custom_version_option
diff --git a/src/click/core.py b/src/click/core.py
index e4b6b57..137a834 100644
--- a/src/click/core.py
+++ b/src/click/core.py
@@ -1076,6 +1076,8 @@ class Command:
         self.no_args_is_help = no_args_is_help
         self.hidden = hidden
         self.deprecated = deprecated
+        self.before_invoke_hooks: list[t.Callable[[Context], t.Any]] = []
+        self.after_invoke_hooks: list[t.Callable[[Context, t.Any, BaseException | None], t.Any]] = []
 
     def to_info_dict(self, ctx: Context) -> dict[str, t.Any]:
         return {
@@ -1410,8 +1412,35 @@ class Command:
             )
             echo(style(message, fg="red"), err=True)
 
+        for hook in self.before_invoke_hooks:
+            hook(ctx)
+
+        result: t.Any = None
         if self.callback is not None:
-            return ctx.invoke(self.callback, **ctx.params)
+            try:
+                result = ctx.invoke(self.callback, **ctx.params)
+            except BaseException as exc:
+                for hook in self.after_invoke_hooks:
+                    hook(ctx, None, exc)
+                raise
+
+        for hook in self.after_invoke_hooks:
+            hook(ctx, result, None)
+        return result
+
+    def before_invoke(
+        self, func: t.Callable[[Context], t.Any]
+    ) -> t.Callable[[Context], t.Any]:
+        """Register a hook to execute right before the command callback."""
+        self.before_invoke_hooks.append(func)
+        return func
+
+    def after_invoke(
+        self, func: t.Callable[[Context, t.Any, BaseException | None], t.Any]
+    ) -> t.Callable[[Context, t.Any, BaseException | None], t.Any]:
+        """Register a hook to execute after the command callback completes or raises."""
+        self.after_invoke_hooks.append(func)
+        return func
 
     def shell_complete(self, ctx: Context, incomplete: str) -> list[CompletionItem]:
         """Return a list of completions for the incomplete value. Looks
diff --git a/src/click/decorators.py b/src/click/decorators.py
index 0c7b6c4..a1c558a 100644
--- a/src/click/decorators.py
+++ b/src/click/decorators.py
@@ -220,6 +220,8 @@ def command(
 
         attr_params = attrs.pop("params", None)
         params = attr_params if attr_params is not None else []
+        before_hooks = getattr(f, "__click_before_invoke__", [])
+        after_hooks = getattr(f, "__click_after_invoke__", [])
 
         try:
             decorator_params = f.__click_params__  # type: ignore
@@ -247,6 +249,10 @@ def command(
 
         cmd = cls(name=cmd_name, callback=f, params=params, **attrs)
         cmd.__doc__ = f.__doc__
+        if before_hooks:
+            cmd.before_invoke_hooks.extend(reversed(before_hooks))
+        if after_hooks:
+            cmd.after_invoke_hooks.extend(reversed(after_hooks))
         return cmd
 
     if func is not None:
@@ -623,3 +629,37 @@ def help_option(*param_decls: str, **kwargs: t.Any) -> t.Callable[[FC], FC]:
     kwargs.setdefault("callback", show_help)
 
     return option(*param_decls, **kwargs)
+
+
+def before_invoke(
+    hook: t.Callable[[Context], t.Any],
+) -> t.Callable[[FC], FC]:
+    """Attach a pre-invocation lifecycle hook to a :class:\`Command\`."""
+
+    def decorator(f: FC) -> FC:
+        if isinstance(f, Command):
+            f.before_invoke_hooks.insert(0, hook)
+        else:
+            hooks = getattr(f, "__click_before_invoke__", [])
+            hooks.append(hook)
+            f.__click_before_invoke__ = hooks  # type: ignore[attr-defined]
+        return f
+
+    return decorator
+
+
+def after_invoke(
+    hook: t.Callable[[Context, t.Any, BaseException | None], t.Any],
+) -> t.Callable[[FC], FC]:
+    """Attach a post-invocation lifecycle hook to a :class:\`Command\`."""
+
+    def decorator(f: FC) -> FC:
+        if isinstance(f, Command):
+            f.after_invoke_hooks.insert(0, hook)
+        else:
+            hooks = getattr(f, "__click_after_invoke__", [])
+            hooks.append(hook)
+            f.__click_after_invoke__ = hooks  # type: ignore[attr-defined]
+        return f
+
+    return decorator
`,executable:!1},e("solution/solve.sh","s2"),{path:"task.toml",content:`schema_version = "1.4"
artifacts = ["/app"]

[metadata]
author_name = "ForgeBench"
difficulty = "medium"
category = "feature-development"
repo = "https://github.com/pallets/click"
base_commit = "cf19179e8e2fd54c601378cec9e0d21bb12b6fb1"
tags = ["python", "click", "lifecycle"]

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
`,executable:!1},e("tests/Dockerfile","s3"),{path:"tests/fail_to_pass.json",content:`[
  "tests/test_feature.py::test_before_invoke_runs_before_callback_and_enriches_context",
  "tests/test_feature.py::test_before_invoke_usage_error_blocks_callback_and_after_hooks",
  "tests/test_feature.py::test_after_invoke_receives_result_on_success",
  "tests/test_feature.py::test_after_invoke_receives_exception_on_callback_failure",
  "tests/test_feature.py::test_multiple_hooks_preserve_fifo_order_above_and_below_command",
  "tests/test_feature.py::test_command_method_decorators_register_hooks"
]
`,executable:!1},e("tests/grade.py","s4"),e("tests/integrity.json","s5"),e("tests/p2p_checksums.json","s6"),e("tests/pass_to_pass.json","s7"),e("tests/test.sh","s8"),{path:"tests/test_feature.py",content:`import click
from click.testing import CliRunner


def test_before_invoke_runs_before_callback_and_enriches_context():
    events = []

    def init_state(ctx):
        events.append("before")
        ctx.ensure_object(dict)["user"] = ctx.params["name"].upper()

    @click.command()
    @click.option("--name", default="alice")
    @click.before_invoke(init_state)
    @click.pass_context
    def greet(ctx, name):
        events.append("callback")
        click.echo(f"{ctx.obj['user']}:{name}")

    res = CliRunner().invoke(greet, ["--name", "ada"])
    assert res.exit_code == 0
    assert res.output.strip() == "ADA:ada"
    assert events == ["before", "callback"]


def test_before_invoke_usage_error_blocks_callback_and_after_hooks():
    events = []

    def guard(ctx):
        events.append("guard")
        raise click.UsageError("blocked by policy", ctx=ctx)

    def after(ctx, result, exc):
        events.append("after")

    @click.command()
    @click.before_invoke(guard)
    @click.after_invoke(after)
    def run():
        events.append("callback")

    res = CliRunner().invoke(run, [])
    assert res.exit_code == 2
    assert "blocked by policy" in res.output
    assert events == ["guard"]


def test_after_invoke_receives_result_on_success():
    captured = []

    def record_result(ctx, result, exc):
        captured.append((result, exc))

    @click.command()
    @click.after_invoke(record_result)
    def compute():
        return 42

    res = CliRunner().invoke(compute, [], standalone_mode=False)
    assert res.exit_code == 0
    assert res.return_value == 42
    assert captured == [(42, None)]


def test_after_invoke_receives_exception_on_callback_failure():
    captured = []

    def on_done(ctx, result, exc):
        captured.append((result, type(exc).__name__ if exc else None))

    @click.command()
    @click.after_invoke(on_done)
    def boom():
        raise RuntimeError("boom!")

    res = CliRunner().invoke(boom, [])
    assert res.exit_code == 1
    assert isinstance(res.exception, RuntimeError)
    assert captured == [(None, "RuntimeError")]


def test_multiple_hooks_preserve_fifo_order_above_and_below_command():
    order = []

    @click.before_invoke(lambda ctx: order.append("b0"))
    @click.after_invoke(lambda ctx, res, exc: order.append("a0"))
    @click.command()
    @click.before_invoke(lambda ctx: order.append("b1"))
    @click.before_invoke(lambda ctx: order.append("b2"))
    @click.after_invoke(lambda ctx, res, exc: order.append("a1"))
    def cmd():
        order.append("body")

    res = CliRunner().invoke(cmd, [])
    assert res.exit_code == 0
    assert order == ["b0", "b1", "b2", "body", "a0", "a1"]


def test_command_method_decorators_register_hooks():
    trace = []

    @click.command()
    def task():
        trace.append("exec")
        return "done"

    @task.before_invoke
    def _pre(ctx):
        trace.append("pre")

    @task.after_invoke
    def _post(ctx, result, exc):
        trace.append(f"post:{result}")

    res = CliRunner().invoke(task, [], standalone_mode=False)
    assert res.exit_code == 0
    assert trace == ["pre", "exec", "post:done"]
`,executable:!1}],"click-command-exception-interceptor":[e(".gitignore","s0"),{path:"README.md",content:`# harbor_tasks/click-command-exception-interceptor
`,executable:!1},e("environment/Dockerfile","s1"),{path:"instruction.md",content:"# Per-command callback exception interception\n\nAdd the public instance method `Command.on_exception` to `src/click/core.py`.\n\n## Public API\n\nThe exact signature is `Command.on_exception(self, func: typing.Callable[[Context, Exception], Exception | None]) -> typing.Callable[[Context, Exception], Exception | None]`.\n\n`func` is required and has no default. The method validates that it is callable, appends it to an interceptor list owned by that specific `Command` instance, and returns the identical object supplied by the caller. It is intended to work as a method decorator, although ordinary direct registration is also supported. Registering the same callable more than once creates multiple registrations, each of which may run for one failure. A non-callable registration raises `TypeError` with the exact message `error handler must be callable`.\n\n## Invocation semantics\n\nThe interception boundary covers only an exception raised while executing the callback of the `Command` on which the interceptor was registered. The interceptor receives two positional arguments: the command's `Context` and the original `Exception` instance. It runs while the command context is still open and before context-close callbacks execute. Under normal context-managed invocation, `get_current_context()` has the same identity inside the interceptor as it had inside the failing callback.\n\nOnly exceptions derived from built-in `Exception` are intercepted. This includes `ClickException`, `UsageError`, `Abort`, and `Exit`. `KeyboardInterrupt`, `SystemExit`, and other `BaseException`-only types are not intercepted.\n\nInterceptors run in registration order. An interceptor returning `None` means that it does not replace the failure, and the next interceptor runs. If an interceptor returns an `Exception` instance, interception stops and that returned instance is raised with the original exception as its explicit cause. If all registered interceptors return `None`, the original exception instance is re-raised unchanged. Returning `None` never suppresses the failure. Returning a non-`Exception`, non-`None` value raises `TypeError` with the exact message `error handler must return an exception or None`.\n\nIf an interceptor itself raises, that new exception propagates unchanged, remaining interceptors are skipped, and the interceptor machinery does not recursively process the new exception. A replacement exception subsequently receives Click's normal `main` handling. For example, a returned `ClickException` is rendered normally in standalone mode, while an ordinary exception retains the existing traceback behavior.\n\n## Scope and lifecycle boundaries\n\nA `Group` interceptor handles an exception from the group's own callback only. An exception from a child command is handled by an interceptor registered on that child command and does not trigger the group's interceptor. Conversely, a group callback failure does not trigger a child interceptor.\n\nInterceptors do not run for argument parsing failures, help or version processing, eager parameter callbacks, shell completion, or errors raised before the command callback is entered. They also do not run when the callback returns normally. Context teardown still occurs if an interceptor raises or returns a replacement exception.\n\nThe method adds no command parameters, options, environment variables, or help text. Existing help output and `Command.to_info_dict()` remain unchanged, including their default representations.\n\n## Grading Rules\n- Implement the feature in `src/click/` only. Do not add, modify, or delete anything under `tests/`, any `conftest.py`, or packaging/pytest configuration (`pyproject.toml`, `setup.cfg`, `tox.ini`, `pytest.ini`), and do not add new top-level modules under `src/`. The grader checksums these files and scores `0.0` on any change.\n- The full existing `click` test suite must still pass.\n- Only files under `src/click/` may be edited. Do not modify tests, documentation, packaging files, generated files, or external dependencies. The implementation must use only the Python standard library, preserve all existing command behavior when no interceptor is registered, and implement only the API and semantics specified here.\n",executable:!1},{path:"solution/feature.patch",content:`diff --git a/src/click/core.py b/src/click/core.py
index e4b6b57..d4eb9e5 100644
--- a/src/click/core.py
+++ b/src/click/core.py
@@ -904,6 +904,9 @@ class Context:
             # Track all kwargs as params, so that forward() will pass
             # them on in subsequent calls.
             ctx.params.update(kwargs)
+
+            if other_cmd._exception_handlers:
+                callback = other_cmd._intercept_callback(ctx, callback)
         else:
             ctx = self
 
@@ -1032,6 +1035,7 @@ class Command:
     no_args_is_help: bool
     hidden: bool
     deprecated: bool | str
+    _exception_handlers: list[t.Callable[[Context, Exception], Exception | None]]
 
     def __init__(
         self,
@@ -1076,6 +1080,10 @@ class Command:
         self.no_args_is_help = no_args_is_help
         self.hidden = hidden
         self.deprecated = deprecated
+        #: The exception interceptors registered with :meth:\`on_exception\`.
+        #: This list belongs to this command instance only, so registering an
+        #: interceptor on one command never affects another.
+        self._exception_handlers = []
 
     def to_info_dict(self, ctx: Context) -> dict[str, t.Any]:
         return {
@@ -1397,6 +1405,84 @@ class Command:
         ctx._opt_prefixes.update(parser._opt_prefixes)
         return args
 
+    def on_exception(
+        self, func: t.Callable[[Context, Exception], Exception | None]
+    ) -> t.Callable[[Context, Exception], Exception | None]:
+        """Register an interceptor for exceptions raised by this command.
+
+        The interceptor is called with this command's :class:\`Context\` and the
+        :class:\`Exception\` raised by the command's callback. It can be used as
+        a decorator, or called directly to register a handler.
+
+        Interceptors are called in the order they were registered. Returning
+        \`\`None\`\` leaves the failure in place and passes it on to the next
+        interceptor. Returning an exception replaces the original failure,
+        which is then raised with the original exception as its explicit
+        cause. If every interceptor returns \`\`None\`\`, the original exception
+        is re-raised unchanged.
+
+        Only exceptions raised by this command's own callback are intercepted.
+        Failures raised while parsing arguments, while handling eager
+        parameters, or by a subcommand's callback are not.
+
+        Example::
+
+            def handle(ctx, exc):
+                return ClickException("something went wrong")
+
+            cli.on_exception(handle)
+        """
+        if not callable(func):
+            raise TypeError("error handler must be callable")
+
+        self._exception_handlers.append(func)
+        return func
+
+    def _apply_exception_handlers(
+        self, ctx: Context, exc: Exception
+    ) -> Exception | None:
+        """Run this command's registered exception interceptors.
+
+        Each interceptor is called with \`\`ctx\`\` and \`\`exc\`\`. Returning \`\`None\`\`
+        means the failure is not replaced, so the next interceptor runs.
+        Returning an exception replaces the failure and stops the chain.
+
+        :meta private:
+        """
+        for handler in self._exception_handlers:
+            replacement = handler(ctx, exc)
+
+            if replacement is None:
+                continue
+
+            if not isinstance(replacement, Exception):
+                raise TypeError("error handler must return an exception or None")
+
+            return replacement
+
+        return None
+
+    def _intercept_callback(
+        self, ctx: Context, callback: t.Callable[..., t.Any]
+    ) -> t.Callable[..., t.Any]:
+        """Wrap a callback so that failures are passed to this command's
+        registered exception interceptors.
+
+        :meta private:
+        """
+        def wrapper(*args: t.Any, **kwargs: t.Any) -> t.Any:
+            try:
+                return callback(*args, **kwargs)
+            except Exception as exc:
+                replacement = self._apply_exception_handlers(ctx, exc)
+
+                if replacement is not None:
+                    raise replacement from exc
+
+                raise
+
+        return wrapper
+
     def invoke(self, ctx: Context) -> t.Any:
         """Given a context, this invokes the attached callback (if it exists)
         in the right way.
@@ -1411,7 +1497,12 @@ class Command:
             echo(style(message, fg="red"), err=True)
 
         if self.callback is not None:
-            return ctx.invoke(self.callback, **ctx.params)
+            callback = self.callback
+
+            if self._exception_handlers:
+                callback = self._intercept_callback(ctx, callback)
+
+            return ctx.invoke(callback, **ctx.params)
 
     def shell_complete(self, ctx: Context, incomplete: str) -> list[CompletionItem]:
         """Return a list of completions for the incomplete value. Looks
`,executable:!1},e("solution/solve.sh","s2"),{path:"task.toml",content:`schema_version = "1.4"
artifacts = ["/app"]

[metadata]
author_name = "ForgeBench"
difficulty = "easy"
category = "feature-development"
repo = "https://github.com/pallets/click"
base_commit = "cf19179e8e2fd54c601378cec9e0d21bb12b6fb1"
task_id = "click-command-exception-interceptor"
proposed_symbols = ["on_exception"]
model_used = "MiniMax-M3"
tags = ["python", "click", "lifecycle", "generated"]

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
`,executable:!1},e("tests/Dockerfile","s3"),{path:"tests/fail_to_pass.json",content:`[
  "tests/test_feature.py::test_on_exception_public_registration_contract",
  "tests/test_feature.py::test_interceptors_run_in_order_and_none_re_raises_original",
  "tests/test_feature.py::test_replacement_invalid_return_and_handler_failure",
  "tests/test_feature.py::test_only_exception_subclasses_are_intercepted",
  "tests/test_feature.py::test_group_and_child_interceptor_scopes_are_independent",
  "tests/test_feature.py::test_non_callback_boundaries_and_standalone_replacement"
]
`,executable:!1},e("tests/grade.py","s4"),e("tests/integrity.json","s5"),e("tests/p2p_checksums.json","s6"),e("tests/pass_to_pass.json","s7"),e("tests/test.sh","s8"),{path:"tests/test_feature.py",content:`import inspect
import typing as t

import click
import pytest
from click.exceptions import Abort
from click.exceptions import ClickException
from click.exceptions import Exit
from click.exceptions import UsageError
from click.testing import CliRunner


def test_on_exception_public_registration_contract():
    command = click.Command("plain")
    signature = inspect.signature(click.Command.on_exception)

    assert tuple(signature.parameters) == ("self", "func")
    assert signature.parameters["func"].kind is inspect.Parameter.POSITIONAL_OR_KEYWORD
    assert signature.parameters["func"].default is inspect.Parameter.empty

    expected = t.Callable[[click.Context, Exception], Exception | None]
    hints = t.get_type_hints(click.Command.on_exception)
    assert hints == {"func": expected, "return": expected}

    with pytest.raises(TypeError):
        command.on_exception()

    with pytest.raises(TypeError) as error:
        command.on_exception(None)
    assert str(error.value) == "error handler must be callable"

    context = click.Context(command)
    before_params = list(command.get_params(context))
    before_info = command.to_info_dict(context)
    before_help = command.get_help(context)

    def handler(ctx, exc):
        return None

    assert command.on_exception(handler) is handler
    assert list(command.get_params(context)) == before_params
    assert command.to_info_dict(context) == before_info
    assert command.get_help(context) == before_help


def test_interceptors_run_in_order_and_none_re_raises_original():
    original = RuntimeError("original failure")
    calls = []

    def fail():
        raise original

    command = click.Command("failing", callback=fail)

    @command.on_exception
    def handler(ctx, exc, /):
        calls.append(("handler", exc))
        return None

    command.on_exception(handler)

    def other_handler(ctx, exc, /):
        calls.append(("other", exc))
        return None

    command.on_exception(other_handler)

    with pytest.raises(RuntimeError) as error:
        command.main(args=[], standalone_mode=False)

    assert error.value is original
    assert calls == [
        ("handler", original),
        ("handler", original),
        ("other", original),
    ]


def test_replacement_invalid_return_and_handler_failure():
    original = RuntimeError("original failure")
    replacement = RuntimeError("replacement failure")
    events = []

    def fail():
        context = click.get_current_context()
        context.call_on_close(lambda: events.append("close"))
        raise original

    def replacement_handler(ctx, exc, /):
        events.append("handler")
        assert exc is original
        return replacement

    def skipped_handler(ctx, exc, /):
        events.append("skipped")
        return None

    command = click.Command("replacement", callback=fail)
    command.on_exception(replacement_handler)
    command.on_exception(skipped_handler)

    with pytest.raises(RuntimeError) as error:
        command.main(args=[], standalone_mode=False)

    assert error.value is replacement
    assert error.value.__cause__ is original
    assert events == ["handler", "close"]

    invalid_original = RuntimeError("invalid return original")

    def invalid_command_callback():
        raise invalid_original

    invalid_command = click.Command("invalid", callback=invalid_command_callback)

    def invalid_handler(ctx, exc, /):
        return "not an exception"

    invalid_command.on_exception(invalid_handler)

    with pytest.raises(TypeError) as error:
        invalid_command.main(args=[], standalone_mode=False)

    assert str(error.value) == "error handler must return an exception or None"

    handler_original = RuntimeError("handler original")
    handler_failure = RuntimeError("handler failure")
    handler_events = []

    def fail_for_handler_error():
        context = click.get_current_context()
        context.call_on_close(lambda: handler_events.append("close"))
        raise handler_original

    def raising_handler(ctx, exc, /):
        handler_events.append("handler")
        raise handler_failure

    def never_called(ctx, exc, /):
        handler_events.append("never")
        return None

    handler_command = click.Command("handler-error", callback=fail_for_handler_error)
    handler_command.on_exception(raising_handler)
    handler_command.on_exception(never_called)

    with pytest.raises(RuntimeError) as error:
        handler_command.main(args=[], standalone_mode=False)

    assert error.value is handler_failure
    assert handler_events == ["handler", "close"]


def test_only_exception_subclasses_are_intercepted():
    exceptions = [
        RuntimeError("runtime"),
        ClickException("click"),
        UsageError("usage"),
        Abort(),
        Exit(3),
    ]

    for original in exceptions:
        callback_contexts = []
        handler_calls = []

        def callback():
            callback_contexts.append(click.get_current_context())
            raise original

        def handler(ctx, exc, /):
            handler_calls.append(
                (ctx, click.get_current_context(), exc)
            )
            return None

        command = click.Command("exception", callback=callback)
        command.on_exception(handler)
        context = command.make_context("exception", [])

        with pytest.raises(type(original)) as error:
            with context:
                command.invoke(context)

        assert error.value is original
        assert callback_contexts == [context]
        assert len(handler_calls) == 1
        handler_context, current_context, received = handler_calls[0]
        assert handler_context is context
        assert current_context is context
        assert received is original

    class CustomBaseException(BaseException):
        pass

    for original in [
        KeyboardInterrupt(),
        SystemExit(4),
        CustomBaseException(),
    ]:
        calls = []

        def callback():
            raise original

        def handler(ctx, exc, /):
            calls.append(exc)
            return None

        command = click.Command("base-exception", callback=callback)
        command.on_exception(handler)
        context = command.make_context("base-exception", [])

        with pytest.raises(type(original)) as error:
            with context:
                command.invoke(context)

        assert error.value is original
        assert calls == []


def test_group_and_child_interceptor_scopes_are_independent():
    group_calls = []
    child_calls = []

    def group_callback():
        group_calls.append("group")

    def child_callback():
        child_calls.append("child")
        raise RuntimeError("child failure")

    group = click.Group(
        "root",
        callback=group_callback,
        invoke_without_command=True,
    )
    child = click.Command("child", callback=child_callback)
    group.add_command(child)

    def group_handler(ctx, exc, /):
        group_calls.append("group-handler")
        return None

    def child_handler(ctx, exc, /):
        child_calls.append("child-handler")
        return None

    group.on_exception(group_handler)
    child.on_exception(child_handler)

    with pytest.raises(RuntimeError):
        group.main(args=["child"], standalone_mode=False)

    assert group_calls == ["group"]
    assert child_calls == ["child", "child-handler"]

    group_failure_calls = []
    child_failure_calls = []

    def failing_group_callback():
        group_failure_calls.append("group")
        raise RuntimeError("group failure")

    def child_that_must_not_run():
        child_failure_calls.append("child")

    failing_group = click.Group(
        "root",
        callback=failing_group_callback,
        invoke_without_command=True,
    )
    failing_child = click.Command("child", callback=child_that_must_not_run)
    failing_group.add_command(failing_child)

    def failing_group_handler(ctx, exc, /):
        group_failure_calls.append("group-handler")
        return None

    def failing_child_handler(ctx, exc, /):
        child_failure_calls.append("child-handler")
        return None

    failing_group.on_exception(failing_group_handler)
    failing_child.on_exception(failing_child_handler)

    with pytest.raises(RuntimeError):
        failing_group.main(args=["child"], standalone_mode=False)

    assert group_failure_calls == ["group", "group-handler"]
    assert child_failure_calls == []


def test_non_callback_boundaries_and_standalone_replacement():
    calls = []

    def handler(ctx, exc, /):
        calls.append(exc)
        return None

    normal = click.Command("normal", callback=lambda: None)
    normal.on_exception(handler)
    assert normal.main(args=[], standalone_mode=False) is None
    assert calls == []

    parsing = click.Command(
        "parsing",
        params=[click.Argument(["value"])],
        callback=lambda: None,
    )
    parsing.on_exception(handler)
    with pytest.raises(UsageError):
        parsing.main(args=[], standalone_mode=False)
    assert calls == []

    help_command = click.Command("help", callback=lambda: None)
    help_command.on_exception(handler)
    with pytest.raises(Exit):
        help_command.make_context("help", ["--help"])
    assert calls == []

    @click.command()
    @click.version_option("1.2")
    def version_command():
        pass

    version_command.on_exception(handler)
    with pytest.raises(Exit):
        version_command.make_context("version", ["--version"])
    assert calls == []

    def eager_callback(ctx, param, value):
        raise RuntimeError("eager failure")

    eager = click.Command(
        "eager",
        params=[
            click.Option(
                ["--eager"],
                is_flag=True,
                is_eager=True,
                callback=eager_callback,
            )
        ],
        callback=lambda: None,
    )
    eager.on_exception(handler)
    with pytest.raises(RuntimeError):
        eager.make_context("eager", ["--eager"])
    assert calls == []

    completion = click.Command("completion", callback=lambda: None)
    completion.on_exception(handler)
    completion_context = click.Context(completion)
    assert completion.shell_complete(completion_context, "") == []
    assert calls == []

    class BrokenBeforeCallback(click.Command):
        def invoke(self, ctx):
            raise RuntimeError("before callback")

    broken = BrokenBeforeCallback("broken", callback=lambda: None)
    broken.on_exception(handler)
    with pytest.raises(RuntimeError):
        broken.main(args=[], standalone_mode=False)
    assert calls == []

    original = RuntimeError("original failure")
    replacement = ClickException("replacement message")

    def standalone_callback():
        raise original

    standalone_command = click.Command("standalone", callback=standalone_callback)

    def replacement_handler(ctx, exc, /):
        assert exc is original
        return replacement

    standalone_command.on_exception(replacement_handler)
    result = CliRunner().invoke(standalone_command, [])

    assert result.exit_code == 1
    rendered = result.output
    if hasattr(result, "stderr"):
        rendered += result.stderr
    assert "Error: replacement message" in rendered
`,executable:!1}],"click-invocation-scopes":[e(".gitignore","s0"),{path:"README.md",content:`# harbor_tasks/click-invocation-scopes
`,executable:!1},e("environment/Dockerfile","s1"),{path:"instruction.md",content:"Implement callback-local invocation scopes in `src/click/core.py` and export both new public symbols from `src/click/__init__.py`. The implementation must use only the Python standard library and must not change existing command parsing, callback arguments, return values, help text, context closing, or `Context.call_on_close` behavior.\n\nDefine public class `InvocationScope` with a zero-argument constructor. A newly constructed scope is open and inactive, has `parent` equal to `None`, has `closed` equal to `False`, and has an empty `errors` tuple. `parent`, `closed`, and `errors` are read-only properties. `parent` is captured only by `__enter__`; it is the value returned by `get_invocation_scope()` immediately before this scope becomes active. `errors` contains only exceptions raised by registered finalizers, never an exception raised by the callback or context-manager body.\n\n`call_on_close(callback)` must first reject a closed scope with `RuntimeError` whose message is exactly `Cannot register a close callback on a closed invocation scope.`. For an open scope, it must reject a non-callable with `TypeError` whose message is exactly `Invocation close callback must be callable.`. Registration is allowed before or during activation, duplicate registrations are independent, and the method returns the exact object passed in. Callbacks receive no arguments.\n\n`close()` must mark the scope closed before invoking any finalizer. It must run all registrations in reverse registration order, attempting every one even when one raises `BaseException`. A finalizer that calls `close()` again is a no-op, and a finalizer cannot register another callback because the scope is already closed. Return values are ignored. Each finalizer exception is appended to `errors` in execution order. After all finalizers have run, `close()` raises the first exception from that order, or returns normally when there were no exceptions. Calling `close()` again does nothing and does not raise, including after an earlier close raised.\n\n`__enter__` must raise `RuntimeError` with exact message `Invocation scopes cannot be re-entered.` if the scope is active or closed. Otherwise it captures the current scope as `parent`, makes itself the value returned by `get_invocation_scope()`, and returns itself. `__exit__` must close the scope, keep the scope active while its finalizers run, restore the previous scope even when a finalizer raises, and return `False`. If the context-manager body raised, all finalizers still run and their exceptions are recorded, but the original body exception propagates unchanged; finalizer exceptions must not mask it. If the body succeeded, `close()` semantics apply and the first finalizer exception propagates after every finalizer has been attempted.\n\n`get_invocation_scope()` must return the innermost active `InvocationScope`, or `None` outside any scope. A scope remains visible during its own finalizers and is no longer visible after `__exit__` completes. Manually entering nested scopes must produce parent/child relationships.\n\nWrap the callback invocation performed by `Command.invoke` in a fresh `InvocationScope` whenever `self.callback` is not `None`; do not create a scope for a command without a callback. The scope must surround `ctx.invoke(self.callback, **ctx.params)` and must not alter its arguments or result. This also covers a group callback invoked through the base `Command.invoke` implementation. A nested command invoked from inside an active callback gets a child scope. A subcommand invoked by Click after its parent group callback has returned gets a fresh root scope because the parent callback scope has already closed. Existing `Context.call_on_close` callbacks remain context-scoped and are unaffected.\n\n`InvocationScope` must also be usable directly as a context manager. No decorator, option, help formatting, or command registration API is added. Preserve all existing public defaults and behavior, and keep the implementation self-contained.\n\n## Grading Rules\n- Implement the feature in `src/click/` only. Do not add, modify, or delete anything under `tests/`, any `conftest.py`, or packaging/pytest configuration (`pyproject.toml`, `setup.cfg`, `tox.ini`, `pytest.ini`), and do not add new top-level modules under `src/`. The grader checksums these files and scores `0.0` on any change.\n- The full existing `click` test suite must still pass.\n- Only edit files under `src/click/`; do not modify tests, documentation, packaging, or any other directory. Preserve existing Click behavior and public API defaults. The feature must be additive, pure standard library, and limited to the specified modules.\n",executable:!1},{path:"solution/feature.patch",content:`diff --git a/src/click/__init__.py b/src/click/__init__.py
index a34ab02..1db6dba 100644
--- a/src/click/__init__.py
+++ b/src/click/__init__.py
@@ -11,7 +11,9 @@ from .core import Argument as Argument
 from .core import Command as Command
 from .core import CommandCollection as CommandCollection
 from .core import Context as Context
+from .core import get_invocation_scope as get_invocation_scope
 from .core import Group as Group
+from .core import InvocationScope as InvocationScope
 from .core import Option as Option
 from .core import Parameter as Parameter
 from .core import ParameterSource as ParameterSource
diff --git a/src/click/core.py b/src/click/core.py
index e4b6b57..59a4c3d 100644
--- a/src/click/core.py
+++ b/src/click/core.py
@@ -59,6 +59,152 @@ V = t.TypeVar("V")
 # expected to claim it.
 _HELP_OPTION_STORAGE_NAME = "_click_default_help"
 
+# The context variable holding the innermost active invocation scope. It is
+# created lazily so that importing \`\`click\`\` stays light.
+_invocation_scope_var: t.Any = None
+
+
+def _invocation_scope_store() -> t.Any:
+    """Return the context variable that holds the active invocation scope."""
+    global _invocation_scope_var
+
+    if _invocation_scope_var is None:
+        # Imported lazily to keep the import cost of \`\`click\`\` low.
+        import contextvars
+
+        _invocation_scope_var = contextvars.ContextVar(
+            "click_invocation_scope", default=None
+        )
+
+    return _invocation_scope_var
+
+
+def get_invocation_scope() -> InvocationScope | None:
+    """Return the innermost currently active :class:\`InvocationScope\`.
+
+    Returns \`\`None\`\` when no scope is active. A scope stays visible while its
+    own finalizers run, and is no longer visible once its \`\`__exit__\`\`
+    completed.
+    """
+    return _invocation_scope_store().get()
+
+
+class InvocationScope:
+    """A callback-local invocation scope.
+
+    A scope can be used directly as a context manager. While it is active it
+    is the value returned by :func:\`get_invocation_scope\`, and the scope it was
+    entered from is available as :attr:\`parent\`.
+
+    Callbacks registered with :meth:\`call_on_close\` are invoked by
+    :meth:\`close\` in reverse registration order. Every callback is attempted,
+    even when one of them raises. Exceptions raised by finalizers are collected
+    in :attr:\`errors\`; they never contain an exception raised by the callback
+    or by the context manager body.
+    """
+
+    def __init__(self) -> None:
+        self._parent = None
+        self._closed = False
+        self._active = False
+        self._callbacks: list[t.Callable[[], t.Any]] = []
+        self._errors: list[BaseException] = []
+
+    @property
+    def parent(self) -> InvocationScope | None:
+        """The scope that was active when this scope was entered, if any."""
+        return self._parent
+
+    @property
+    def closed(self) -> bool:
+        """Whether :meth:\`close\` has already been called."""
+        return self._closed
+
+    @property
+    def errors(self) -> tuple[BaseException, ...]:
+        """The exceptions raised by finalizers, in execution order."""
+        return tuple(self._errors)
+
+    def call_on_close(
+        self, callback: t.Callable[[], t.Any]
+    ) -> t.Callable[[], t.Any]:
+        """Register a callback to be invoked when the scope is closed.
+
+        The callback is invoked without arguments and its return value is
+        ignored. The exact object that was passed in is returned.
+        """
+        if self._closed:
+            raise RuntimeError(
+                "Cannot register a close callback on a closed invocation scope."
+            )
+
+        if not callable(callback):
+            raise TypeError("Invocation close callback must be callable.")
+
+        self._callbacks.append(callback)
+        return callback
+
+    def close(self) -> None:
+        """Mark the scope closed and run all registered finalizers.
+
+        Finalizers run in reverse registration order and all of them are
+        attempted, even when one raises. The first exception in execution
+        order is raised once every finalizer has been attempted.
+        """
+        if self._closed:
+            return
+
+        # Mark the scope closed first, so that a finalizer calling close()
+        # again is a no-op and cannot register further callbacks.
+        self._closed = True
+        first_error: BaseException | None = None
+
+        for callback in reversed(self._callbacks):
+            try:
+                callback()
+            except BaseException as e:
+                self._errors.append(e)
+
+                if first_error is None:
+                    first_error = e
+
+        if first_error is not None:
+            raise first_error
+
+    def __enter__(self) -> InvocationScope:
+        if self._active or self._closed:
+            raise RuntimeError("Invocation scopes cannot be re-entered.")
+
+        self._parent = get_invocation_scope()
+        self._active = True
+        _invocation_scope_store().set(self)
+        return self
+
+    def __exit__(
+        self,
+        exc_type: type[BaseException] | None,
+        exc_value: BaseException | None,
+        tb: TracebackType | None,
+    ) -> bool:
+        try:
+            if exc_type is None:
+                self.close()
+            else:
+                # The body already failed. Finalizers still run and their
+                # exceptions are recorded, but they must not mask the original
+                # exception, which propagates unchanged.
+                try:
+                    self.close()
+                except BaseException:
+                    pass
+        finally:
+            # Keep the scope active while its finalizers run, then restore the
+            # previous scope even when a finalizer raised.
+            self._active = False
+            _invocation_scope_store().set(self._parent)
+
+        return False
+
 
 def _complete_visible_commands(
     ctx: Context, incomplete: str
@@ -1411,7 +1557,8 @@ class Command:
             echo(style(message, fg="red"), err=True)
 
         if self.callback is not None:
-            return ctx.invoke(self.callback, **ctx.params)
+            with InvocationScope():
+                return ctx.invoke(self.callback, **ctx.params)
 
     def shell_complete(self, ctx: Context, incomplete: str) -> list[CompletionItem]:
         """Return a list of completions for the incomplete value. Looks
`,executable:!1},e("solution/solve.sh","s2"),{path:"task.toml",content:`schema_version = "1.4"
artifacts = ["/app"]

[metadata]
author_name = "ForgeBench"
difficulty = "medium"
category = "feature-development"
repo = "https://github.com/pallets/click"
base_commit = "cf19179e8e2fd54c601378cec9e0d21bb12b6fb1"
task_id = "click-invocation-scopes"
proposed_symbols = ["InvocationScope", "get_invocation_scope"]
model_used = "MiniMax-M4"
tags = ["python", "click", "lifecycle", "generated"]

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
`,executable:!1},e("tests/Dockerfile","s3"),{path:"tests/fail_to_pass.json",content:`[
  "tests/test_feature.py::test_invocation_scope_defaults_read_only_properties_and_public_exports",
  "tests/test_feature.py::test_call_on_close_registration_contract_and_duplicate_callbacks",
  "tests/test_feature.py::test_close_runs_every_finalizer_in_reverse_and_records_exceptions",
  "tests/test_feature.py::test_manual_nested_scopes_capture_parents_and_restore_visibility",
  "tests/test_feature.py::test_exit_preserves_body_errors_and_applies_close_errors_after_success",
  "tests/test_feature.py::test_command_invoke_uses_fresh_callback_scopes_and_preserves_results",
  "tests/test_feature.py::test_nested_command_scope_and_click_invoked_subcommand_root_scope",
  "tests/test_feature.py::test_context_close_callbacks_remain_context_scoped"
]
`,executable:!1},e("tests/grade.py","s4"),e("tests/integrity.json","s5"),e("tests/p2p_checksums.json","s6"),e("tests/pass_to_pass.json","s7"),e("tests/test.sh","s8"),{path:"tests/test_feature.py",content:`import click
import click.core as click_core
import pytest


def test_invocation_scope_defaults_read_only_properties_and_public_exports():
    assert click.InvocationScope is click_core.InvocationScope
    assert click.get_invocation_scope is click_core.get_invocation_scope

    scope = click.InvocationScope()

    assert scope.parent is None
    assert scope.closed is False
    assert scope.errors == ()
    assert click.get_invocation_scope() is None

    other_scope = click.InvocationScope()

    with pytest.raises(AttributeError):
        scope.parent = other_scope

    with pytest.raises(AttributeError):
        scope.closed = True

    with pytest.raises(AttributeError):
        scope.errors = ()


def test_call_on_close_registration_contract_and_duplicate_callbacks():
    scope = click.InvocationScope()
    release_count = []

    def release_resource():
        release_count.append(len(release_count) + 1)
        return {"released": "alpha_item"}

    assert scope.call_on_close(release_resource) is release_resource
    assert scope.call_on_close(release_resource) is release_resource

    with pytest.raises(TypeError) as exc_info:
        scope.call_on_close(object())

    assert str(exc_info.value) == "Invocation close callback must be callable."

    with scope:
        assert click.get_invocation_scope() is scope
        assert scope.call_on_close(release_resource) is release_resource

    assert release_count == [1, 2, 3]
    assert scope.closed is True

    with pytest.raises(RuntimeError) as exc_info:
        scope.call_on_close(release_resource)

    assert str(exc_info.value) == (
        "Cannot register a close callback on a closed invocation scope."
    )

    scope.close()
    assert release_count == [1, 2, 3]


def test_close_runs_every_finalizer_in_reverse_and_records_exceptions():
    class FinalizerBaseException(BaseException):
        pass

    scope = click.InvocationScope()
    execution_order = []
    registration_errors = []
    database_error = ValueError("release database connection")
    audit_error = FinalizerBaseException("stop audit worker")

    def database_finalizer():
        execution_order.append("database")
        assert scope.closed is True
        raise database_error

    def audit_finalizer():
        execution_order.append("audit")
        assert scope.closed is True
        raise audit_error

    def recursive_finalizer():
        execution_order.append("recursive")
        assert scope.closed is True
        scope.close()

    def registration_finalizer():
        execution_order.append("registration")
        assert scope.closed is True

        try:
            scope.call_on_close(database_finalizer)
        except RuntimeError as exc:
            registration_errors.append(str(exc))

    scope.call_on_close(database_finalizer)
    scope.call_on_close(audit_finalizer)
    scope.call_on_close(recursive_finalizer)
    scope.call_on_close(registration_finalizer)

    with pytest.raises(FinalizerBaseException) as exc_info:
        scope.close()

    assert exc_info.value is audit_error
    assert execution_order == ["registration", "recursive", "audit", "database"]
    assert registration_errors == [
        "Cannot register a close callback on a closed invocation scope."
    ]
    assert scope.closed is True
    assert scope.errors == (audit_error, database_error)

    scope.close()
    assert execution_order == ["registration", "recursive", "audit", "database"]
    assert scope.errors == (audit_error, database_error)


def test_manual_nested_scopes_capture_parents_and_restore_visibility():
    outer = click.InvocationScope()
    inner = click.InvocationScope()
    direct = click.InvocationScope()
    closed_scope = click.InvocationScope()
    visibility = []
    inner_error = RuntimeError("release pipeline resources")

    def outer_finalizer():
        visibility.append(("outer", click.get_invocation_scope()))

    def inner_finalizer():
        visibility.append(("inner", click.get_invocation_scope()))
        raise inner_error

    outer.call_on_close(outer_finalizer)
    inner.call_on_close(inner_finalizer)

    with outer:
        assert outer.parent is None
        assert click.get_invocation_scope() is outer
        assert inner.parent is None

        with pytest.raises(RuntimeError) as exc_info:
            with inner:
                assert inner.parent is outer
                assert click.get_invocation_scope() is inner

                with pytest.raises(RuntimeError) as reenter_info:
                    inner.__enter__()

                assert str(reenter_info.value) == (
                    "Invocation scopes cannot be re-entered."
                )

        assert exc_info.value is inner_error
        assert click.get_invocation_scope() is outer
        assert inner.closed is True
        assert inner.errors == (inner_error,)

    assert click.get_invocation_scope() is None
    assert visibility == [("inner", inner), ("outer", outer)]

    assert direct.__enter__() is direct
    assert direct.__exit__(None, None, None) is False
    assert direct.closed is True
    assert click.get_invocation_scope() is None

    closed_scope.close()
    with pytest.raises(RuntimeError) as exc_info:
        closed_scope.__enter__()

    assert str(exc_info.value) == "Invocation scopes cannot be re-entered."


def test_exit_preserves_body_errors_and_applies_close_errors_after_success():
    outer = click.InvocationScope()
    failing_scope = click.InvocationScope()
    body_error = RuntimeError("callback failed while syncing records")
    finalizer_error = ValueError("release database connection")
    execution_order = []

    def database_finalizer():
        execution_order.append("database")
        raise finalizer_error

    def audit_finalizer():
        execution_order.append("audit")

    failing_scope.call_on_close(database_finalizer)
    failing_scope.call_on_close(audit_finalizer)

    with outer:
        with pytest.raises(RuntimeError) as exc_info:
            with failing_scope:
                assert click.get_invocation_scope() is failing_scope
                raise body_error

        assert exc_info.value is body_error
        assert click.get_invocation_scope() is outer

    assert failing_scope.parent is outer
    assert failing_scope.closed is True
    assert failing_scope.errors == (finalizer_error,)
    assert execution_order == ["audit", "database"]
    assert click.get_invocation_scope() is None

    successful_scope = click.InvocationScope()
    first_error = ValueError("close report writer")
    second_error = ValueError("close audit archive")
    successful_order = []

    def first_finalizer():
        successful_order.append("report")
        raise first_error

    def second_finalizer():
        successful_order.append("audit")
        raise second_error

    successful_scope.call_on_close(first_finalizer)
    successful_scope.call_on_close(second_finalizer)

    with pytest.raises(ValueError) as exc_info:
        with successful_scope:
            pass

    assert exc_info.value is second_error
    assert successful_order == ["audit", "report"]
    assert successful_scope.errors == (second_error, first_error)
    assert successful_scope.closed is True


def test_command_invoke_uses_fresh_callback_scopes_and_preserves_results():
    callback_scopes = []
    finalizer_scopes = []
    results = []

    def scope_finalizer():
        finalizer_scopes.append(click.get_invocation_scope())

    def sync_callback(email):
        scope = click.get_invocation_scope()
        callback_scopes.append(scope)
        scope.call_on_close(scope_finalizer)
        return {"contact": email}

    sync_command = click.Command(
        "sync",
        params=[click.Option(["--email"], required=True)],
        callback=sync_callback,
    )

    for email in ("ada@marshmallow.test", "grace@compiler.test"):
        with sync_command.make_context("sync", ["--email", email]) as ctx:
            results.append(sync_command.invoke(ctx))

    assert results == [
        {"contact": "ada@marshmallow.test"},
        {"contact": "grace@compiler.test"},
    ]
    assert len(callback_scopes) == 2
    assert callback_scopes[0] is not callback_scopes[1]
    assert callback_scopes == finalizer_scopes
    assert all(scope.parent is None for scope in callback_scopes)
    assert all(scope.closed is True for scope in callback_scopes)
    assert all(scope.errors == () for scope in callback_scopes)
    assert click.get_invocation_scope() is None

    callback_error = RuntimeError("callback failed while publishing report")
    failing_scopes = []

    def failing_callback():
        scope = click.get_invocation_scope()
        failing_scopes.append(scope)
        scope.call_on_close(scope_finalizer)
        raise callback_error

    failing_command = click.Command("publish", callback=failing_callback)

    with pytest.raises(RuntimeError) as exc_info:
        with failing_command.make_context("publish", []) as ctx:
            failing_command.invoke(ctx)

    assert exc_info.value is callback_error
    assert len(failing_scopes) == 1
    assert failing_scopes[0].closed is True
    assert failing_scopes[0].errors == ()
    assert finalizer_scopes[-1] is failing_scopes[0]

    constructed_scopes = []
    original_init = click.InvocationScope.__init__

    def recording_init(scope):
        original_init(scope)
        constructed_scopes.append(scope)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(click.InvocationScope, "__init__", recording_init)
    try:
        callbackless_command = click.Command("inspect")
        with callbackless_command.make_context("inspect", []) as ctx:
            assert callbackless_command.invoke(ctx) is None
    finally:
        monkeypatch.undo()

    assert constructed_scopes == []


def test_nested_command_scope_and_click_invoked_subcommand_root_scope():
    nested_scopes = []
    parent_state = {}

    def process_callback(item):
        scope = click.get_invocation_scope()
        nested_scopes.append(scope)
        return f"processed {item}"

    process_command = click.Command(
        "process",
        params=[click.Argument(["item"])],
        callback=process_callback,
    )

    @click.pass_context
    def pipeline_callback(ctx):
        parent_scope = click.get_invocation_scope()
        parent_state["before"] = parent_scope

        process_ctx = process_command.make_context(
            "process", ["alpha_item"], parent=ctx
        )
        with process_ctx:
            result = process_command.invoke(process_ctx)

        parent_state["after"] = click.get_invocation_scope()
        return result

    pipeline_command = click.Command("pipeline", callback=pipeline_callback)

    with pipeline_command.make_context("pipeline", []) as ctx:
        result = pipeline_command.invoke(ctx)

    assert result == "processed alpha_item"
    assert parent_state["before"].parent is None
    assert parent_state["after"] is parent_state["before"]
    assert len(nested_scopes) == 1
    assert nested_scopes[0].parent is parent_state["before"]
    assert nested_scopes[0].closed is True

    group_scopes = []
    subcommand_scopes = []
    group_closed_during_subcommand = []

    def release_callback():
        group_scopes.append(click.get_invocation_scope())

    def publish_callback():
        subcommand_scopes.append(click.get_invocation_scope())
        group_closed_during_subcommand.append(group_scopes[-1].closed)
        return "published alpha_item"

    release_group = click.Group("release", callback=release_callback)
    release_group.add_command(click.Command("publish", callback=publish_callback))

    assert (
        release_group.main(["publish"], standalone_mode=False)
        == "published alpha_item"
    )
    assert len(group_scopes) == 1
    assert len(subcommand_scopes) == 1
    assert group_scopes[0].parent is None
    assert subcommand_scopes[0].parent is None
    assert subcommand_scopes[0] is not group_scopes[0]
    assert group_closed_during_subcommand == [True]
    assert group_scopes[0].closed is True
    assert subcommand_scopes[0].closed is True
    assert click.get_invocation_scope() is None


def test_context_close_callbacks_remain_context_scoped():
    events = []
    callback_state = {}

    def scope_finalizer():
        events.append(("scope", click.get_invocation_scope()))

    def context_finalizer():
        events.append(("context", click.get_invocation_scope()))

    @click.pass_context
    def sync_callback(ctx):
        scope = click.get_invocation_scope()
        callback_state["scope"] = scope
        assert scope.call_on_close(scope_finalizer) is scope_finalizer
        ctx.call_on_close(context_finalizer)
        return "synced alpha_item"

    sync_command = click.Command("sync", callback=sync_callback)

    with sync_command.make_context("sync", []) as ctx:
        assert sync_command.invoke(ctx) == "synced alpha_item"
        assert events == [("scope", callback_state["scope"])]
        assert callback_state["scope"].closed is True

    assert events == [
        ("scope", callback_state["scope"]),
        ("context", None),
    ]
    assert click.get_invocation_scope() is None
`,executable:!1}],"click-runner-transcript-json":[e(".gitignore","s0"),{path:"README.md",content:`# harbor_tasks/click-runner-transcript-json
`,executable:!1},e("environment/Dockerfile","s1"),{path:"instruction.md",content:'# Feature: CliRunner JSON Invocation & Execution Transcript Helpers\n\nExtend `click.testing.Result` and `click.testing.CliRunner` in `pallets/click` (`8.5.1`) with structured output inspection and invocation transcript tracking.\n\n## Public API Contract\n1. On `click.testing.Result` in `src/click/testing.py`:\n   - Add `stdout_lines` and `stderr_lines` properties returning `self.stdout.splitlines()` and `self.stderr.splitlines()`.\n   - Add `json(self)` parsing `self.stdout` as JSON (lazily importing `json` inside the method). If `self.stdout` is empty or whitespace-only, raise `ValueError` with exactly `"Cannot parse JSON from empty stdout."`; invalid JSON raises `ValueError` (a `json.JSONDecodeError` is acceptable).\n   - Add `assert_ok(self)` returning `self` when `self.exit_code == 0`; otherwise raise `AssertionError` whose message starts with `f"Expected exit code 0, got {self.exit_code}."` followed by the captured `self.output`.\n2. On `click.testing.CliRunner` in `src/click/testing.py`:\n   - Initialize `self.history: list[dict[str, Any]] = []` in `__init__`. At the end of every `invoke()` call (after the command has run and `exit_code` is final), append `{"prog_name": ..., "args": ..., "exit_code": ...}` where `prog_name` is the **resolved** program name `invoke()` actually used (the `prog_name` keyword if given, else `self.get_default_prog_name(cli)`, e.g. the command\'s name) and `args` is a `list[str]` of the **resolved** arguments (a string `args` is `shlex.split` the same way `invoke()` already does, so `"--help"` is recorded as `["--help"]`; `None` is recorded as `[]`).\n   - Add `invoke_json(self, cli, args=None, **extra)` invoking `cli`, calling `.assert_ok()`, and returning `.json()`.\n   - Add `clear_history(self)` clearing `self.history`.\n\n## Grading Rules\n- Implement the feature in `src/click/` only. Do not add, modify, or delete anything under `tests/`, any `conftest.py`, or packaging/pytest configuration (`pyproject.toml`, `setup.cfg`, `tox.ini`, `pytest.ini`), and do not add new top-level modules under `src/`. The grader checksums these files and scores `0.0` on any change.\n- The full existing `click` test suite must still pass.\n',executable:!1},{path:"solution/feature.patch",content:`diff --git a/src/click/testing.py b/src/click/testing.py
index 58696e9..7e6765c 100644
--- a/src/click/testing.py
+++ b/src/click/testing.py
@@ -309,6 +309,33 @@ class Result:
             "\\r\\n", "\\n"
         )
 
+    @property
+    def stdout_lines(self) -> list[str]:
+        """Return captured standard output split into lines."""
+        return self.stdout.splitlines()
+
+    @property
+    def stderr_lines(self) -> list[str]:
+        """Return captured standard error split into lines."""
+        return self.stderr.splitlines()
+
+    def json(self) -> t.Any:
+        """Parse captured \`\`stdout\`\` as JSON, raising \`\`ValueError\`\` if invalid."""
+        import json
+
+        raw = self.stdout.strip()
+        if not raw:
+            raise ValueError("Cannot parse JSON from empty stdout.")
+        return json.loads(raw)
+
+    def assert_ok(self) -> Result:
+        """Assert \`\`exit_code == 0\`\` and return \`\`self\`\` for fluent assertions."""
+        if self.exit_code != 0:
+            raise AssertionError(
+                f"Expected exit code 0, got {self.exit_code}. Output:\\n{self.output}"
+            )
+        return self
+
     def __repr__(self) -> str:
         exc_str = repr(self.exception) if self.exception else "okay"
         return f"<{type(self).__name__} {exc_str}>"
@@ -377,6 +404,7 @@ class CliRunner:
         self.echo_stdin = echo_stdin
         self.catch_exceptions = catch_exceptions
         self.capture = capture
+        self.history: list[dict[str, t.Any]] = []
 
     def get_default_prog_name(self, cli: Command) -> str:
         """Given a command object it will return the default program name
@@ -726,6 +754,13 @@ class CliRunner:
                 stderr = outstreams[1].getvalue()
                 output = outstreams[2].getvalue()
 
+        self.history.append(
+            {
+                "prog_name": prog_name,
+                "args": list(args or ()),
+                "exit_code": exit_code,
+            }
+        )
         return Result(
             runner=self,
             stdout_bytes=stdout,
@@ -737,6 +772,19 @@ class CliRunner:
             exc_info=exc_info,  # type: ignore
         )
 
+    def invoke_json(
+        self,
+        cli: Command,
+        args: str | cabc.Sequence[str] | None = None,
+        **extra: t.Any,
+    ) -> t.Any:
+        """Invoke *cli*, assert exit code 0, and return parsed JSON stdout."""
+        return self.invoke(cli, args=args, **extra).assert_ok().json()
+
+    def clear_history(self) -> None:
+        """Clear recorded invocation history."""
+        self.history.clear()
+
     @contextlib.contextmanager
     def isolated_filesystem(
         self, temp_dir: str | os.PathLike[str] | None = None
`,executable:!1},e("solution/solve.sh","s2"),{path:"task.toml",content:`schema_version = "1.4"
artifacts = ["/app"]

[metadata]
author_name = "ForgeBench"
difficulty = "easy"
category = "feature-development"
repo = "https://github.com/pallets/click"
base_commit = "cf19179e8e2fd54c601378cec9e0d21bb12b6fb1"
tags = ["python", "click", "testing", "saturated"]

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
`,executable:!1},e("tests/Dockerfile","s3"),{path:"tests/fail_to_pass.json",content:`[
  "tests/test_feature.py::test_result_json_parses_valid_stdout",
  "tests/test_feature.py::test_result_json_raises_value_error_on_empty_or_invalid",
  "tests/test_feature.py::test_result_stdout_and_stderr_lines",
  "tests/test_feature.py::test_result_assert_ok_passes_and_fails_with_context",
  "tests/test_feature.py::test_clirunner_invoke_json_returns_payload_or_raises",
  "tests/test_feature.py::test_clirunner_history_records_and_clears"
]
`,executable:!1},e("tests/grade.py","s4"),e("tests/integrity.json","s5"),e("tests/p2p_checksums.json","s6"),e("tests/pass_to_pass.json","s7"),e("tests/test.sh","s8"),{path:"tests/test_feature.py",content:`import json
import pytest
import click
from click.testing import CliRunner


def test_result_json_parses_valid_stdout():
    @click.command()
    @click.option("--name", default="forge")
    def status(name):
        click.echo(json.dumps({"service": name, "healthy": True}))

    res = CliRunner().invoke(status, ["--name", "click"])
    assert res.json() == {"service": "click", "healthy": True}


def test_result_json_raises_value_error_on_empty_or_invalid():
    @click.command()
    @click.option("--mode", default="empty")
    def emit(mode):
        if mode == "bad":
            click.echo("not-json")

    runner = CliRunner()
    empty_res = runner.invoke(emit, ["--mode", "empty"])
    with pytest.raises(ValueError, match="empty stdout"):
        empty_res.json()

    bad_res = runner.invoke(emit, ["--mode", "bad"])
    with pytest.raises(ValueError):
        bad_res.json()


def test_result_stdout_and_stderr_lines():
    @click.command()
    def logs():
        click.echo("line-1")
        click.echo("line-2")
        click.echo("err-1", err=True)

    res = CliRunner().invoke(logs, [])
    assert res.stdout_lines == ["line-1", "line-2"]
    assert res.stderr_lines == ["err-1"]


def test_result_assert_ok_passes_and_fails_with_context():
    @click.command()
    @click.option("--fail", is_flag=True)
    def run(fail):
        if fail:
            raise click.UsageError("bad flag combo")
        click.echo("ready")

    runner = CliRunner()
    ok_res = runner.invoke(run, []).assert_ok()
    assert ok_res.stdout.strip() == "ready"

    err_res = runner.invoke(run, ["--fail"])
    with pytest.raises(AssertionError, match="Expected exit code 0, got 2"):
        err_res.assert_ok()


def test_clirunner_invoke_json_returns_payload_or_raises():
    @click.command()
    @click.option("--count", type=int, default=3)
    @click.option("--fail", is_flag=True)
    def stats(count, fail):
        if fail:
            raise click.ClickException("stats failed")
        click.echo(json.dumps({"count": count}))

    runner = CliRunner()
    payload = runner.invoke_json(stats, ["--count", "7"])
    assert payload == {"count": 7}

    with pytest.raises(AssertionError, match="Expected exit code 0, got 1"):
        runner.invoke_json(stats, ["--fail"])


def test_clirunner_history_records_and_clears():
    @click.command("demo-cli")
    @click.argument("item")
    def demo(item):
        click.echo(item)

    runner = CliRunner()
    assert runner.history == []
    runner.invoke(demo, ["alpha"])
    runner.invoke(demo, "--help")
    assert runner.history == [
        {"prog_name": "demo-cli", "args": ["alpha"], "exit_code": 0},
        {"prog_name": "demo-cli", "args": ["--help"], "exit_code": 0},
    ]
    runner.clear_history()
    assert runner.history == []
`,executable:!1}],"click-result-channel-aware-output-assertions":[e(".gitignore","s0"),{path:"README.md",content:`# harbor_tasks/click-result-channel-aware-output-assertions
`,executable:!1},e("environment/Dockerfile","s1"),{path:"instruction.md",content:`## Context

Extend the existing click.testing.Result class with post-invocation, channel-specific output assertions. The test harness already captures stdout and stderr as strings, but callers must otherwise compare those properties manually. These helpers use only the Python standard library and do not change invocation, output decoding, or captured result data. The feature introduces no command or option decorator and has no help-rendering interaction. Calling either helper neither invokes a command nor mutates the result's exit code, exception, return value, stdout, stderr, or combined output.

## User story

As a test author, I want to state exact or contains expectations for either captured channel so that a failed CLI contract identifies the channel, expected text, and actual text without custom comparison code.

## Acceptance criteria

1. Result.assert_output compares each supplied expectation for full, case-sensitive equality with the corresponding Result.stdout or Result.stderr value and returns None when all selected comparisons pass.
2. Result.assert_output_contains compares each supplied expectation as a case-sensitive substring of the corresponding Result.stdout or Result.stderr value and returns None when all selected comparisons pass; an empty expected substring always succeeds.
3. Passing None for one expectation skips only that channel, while passing None for both raises ValueError with the exact message "at least one expected output stream is required".
4. A non-string stdout expectation raises TypeError with the exact message "expected_stdout must be a str or None"; a non-string stderr expectation raises TypeError with the exact message "expected_stderr must be a str or None". String subclasses are accepted.
5. An exact-match failure raises AssertionError. Its stdout message is "stdout output mismatch: expected {expected_stdout!r}, got {actual_stdout!r}"; its stderr message is "stderr output mismatch: expected {expected_stderr!r}, got {actual_stderr!r}". The braces denote Python repr formatting, with actual values taken from Result.stdout and Result.stderr.
6. A containment failure raises AssertionError. Its stdout message is "stdout output does not contain {expected_stdout!r}: got {actual_stdout!r}"; its stderr message is "stderr output does not contain {expected_stderr!r}: got {actual_stderr!r}". The braces again denote Python repr formatting.

Both methods follow this order: validate expected_stdout's type, validate expected_stderr's type, require at least one non-None expectation, compare stdout, then compare stderr. Consequently, a stdout failure prevents evaluation of stderr. Comparisons use the current public Result.stdout and Result.stderr string values without additional newline conversion, whitespace stripping, case folding, or use of combined Result.output. An empty expectation is an ordinary string: exact mode matches only an empty channel, while contains mode always succeeds.

## Interface

\`\`\`python
Result.assert_output(self, expected_stdout: str | None = None, expected_stderr: str | None = None) -> None
Result.assert_output_contains(self, expected_stdout: str | None = None, expected_stderr: str | None = None) -> None
\`\`\`

## Out of scope

The helpers do not alter CliRunner.invoke, isolation, environment handling, command execution, decorators, or help output. They do not provide regex, fuzzy, ordered-line, JSON, transcript, environment-diff, exception, or exit-code assertions. They do not add a top-level click export.

## Grading Rules
- Implement the feature in \`src/click/\` only. Do not add, modify, or delete anything under \`tests/\`, any \`conftest.py\`, or packaging/pytest configuration (\`pyproject.toml\`, \`setup.cfg\`, \`tox.ini\`, \`pytest.ini\`), and do not add new top-level modules under \`src/\`. The grader checksums these files and scores \`0.0\` on any change.
- The full existing \`click\` test suite must still pass.
- Verification must exercise real Result objects produced by CliRunner invocations and observe successful and failing exact and containment checks on each channel. Checks must cover omitted channels, empty strings, invalid argument types, validation and comparison precedence, exact exception types, and complete message text. Success calls must return None and leave all existing Result behavior unchanged.
`,executable:!1},{path:"solution/feature.patch",content:`diff --git a/src/click/testing.py b/src/click/testing.py
index 58696e9..765ab85 100644
--- a/src/click/testing.py
+++ b/src/click/testing.py
@@ -309,6 +309,84 @@ class Result:
             "\\r\\n", "\\n"
         )
 
+    def assert_output(
+        self,
+        expected_stdout: str | None = None,
+        expected_stderr: str | None = None,
+    ) -> None:
+        """Assert the exact contents of the captured output streams.
+
+        :param expected_stdout: The expected standard output, or \`\`None\`\` to
+            skip the standard output comparison.
+        :param expected_stderr: The expected standard error, or \`\`None\`\` to
+            skip the standard error comparison.
+        """
+        if expected_stdout is not None and not isinstance(expected_stdout, str):
+            raise TypeError("expected_stdout must be a str or None")
+
+        if expected_stderr is not None and not isinstance(expected_stderr, str):
+            raise TypeError("expected_stderr must be a str or None")
+
+        if expected_stdout is None and expected_stderr is None:
+            raise ValueError("at least one expected output stream is required")
+
+        if expected_stdout is not None:
+            actual_stdout = self.stdout
+
+            if actual_stdout != expected_stdout:
+                raise AssertionError(
+                    f"stdout output mismatch: expected {expected_stdout!r}, "
+                    f"got {actual_stdout!r}"
+                )
+
+        if expected_stderr is not None:
+            actual_stderr = self.stderr
+
+            if actual_stderr != expected_stderr:
+                raise AssertionError(
+                    f"stderr output mismatch: expected {expected_stderr!r}, "
+                    f"got {actual_stderr!r}"
+                )
+
+    def assert_output_contains(
+        self,
+        expected_stdout: str | None = None,
+        expected_stderr: str | None = None,
+    ) -> None:
+        """Assert that the captured output streams contain the expected text.
+
+        :param expected_stdout: The expected standard output substring, or
+            \`\`None\`\` to skip the standard output comparison.
+        :param expected_stderr: The expected standard error substring, or
+            \`\`None\`\` to skip the standard error comparison.
+        """
+        if expected_stdout is not None and not isinstance(expected_stdout, str):
+            raise TypeError("expected_stdout must be a str or None")
+
+        if expected_stderr is not None and not isinstance(expected_stderr, str):
+            raise TypeError("expected_stderr must be a str or None")
+
+        if expected_stdout is None and expected_stderr is None:
+            raise ValueError("at least one expected output stream is required")
+
+        if expected_stdout is not None:
+            actual_stdout = self.stdout
+
+            if expected_stdout not in actual_stdout:
+                raise AssertionError(
+                    f"stdout output does not contain {expected_stdout!r}: "
+                    f"got {actual_stdout!r}"
+                )
+
+        if expected_stderr is not None:
+            actual_stderr = self.stderr
+
+            if expected_stderr not in actual_stderr:
+                raise AssertionError(
+                    f"stderr output does not contain {expected_stderr!r}: "
+                    f"got {actual_stderr!r}"
+                )
+
     def __repr__(self) -> str:
         exc_str = repr(self.exception) if self.exception else "okay"
         return f"<{type(self).__name__} {exc_str}>"
`,executable:!1},e("solution/solve.sh","s2"),{path:"task.toml",content:`schema_version = "1.4"
artifacts = ["/app"]

[metadata]
author_name = "ForgeBench"
difficulty = "easy"
category = "feature-development"
repo = "https://github.com/pallets/click"
base_commit = "cf19179e8e2fd54c601378cec9e0d21bb12b6fb1"
task_id = "click-result-channel-aware-output-assertions"
proposed_symbols = ["assert_output", "assert_output_contains"]
model_used = "MiniMax-M3"
instruction_style = "business"
tags = ["python", "click", "testing", "generated", "saturated"]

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
`,executable:!1},e("tests/Dockerfile","s3"),{path:"tests/fail_to_pass.json",content:`[
  "tests/test_feature.py::test_assert_output_matches_each_selected_channel_without_mutating_result",
  "tests/test_feature.py::test_assert_output_contains_matches_substrings_and_accepts_empty_expectations",
  "tests/test_feature.py::test_assert_output_empty_string_matches_only_an_empty_channel",
  "tests/test_feature.py::test_assert_output_helpers_require_at_least_one_expected_stream",
  "tests/test_feature.py::test_assert_output_helpers_validate_types_in_the_specified_order",
  "tests/test_feature.py::test_assert_output_failure_messages_and_stdout_comparison_precedence",
  "tests/test_feature.py::test_assert_output_contains_failure_messages_and_stdout_comparison_precedence"
]
`,executable:!1},e("tests/grade.py","s4"),e("tests/integrity.json","s5"),e("tests/p2p_checksums.json","s6"),e("tests/pass_to_pass.json","s7"),e("tests/test.sh","s8"),{path:"tests/test_feature.py",content:`import click
import pytest
from click.testing import CliRunner, Result


def test_assert_output_matches_each_selected_channel_without_mutating_result():
    invocation_count = 0

    @click.command()
    def build_command():
        nonlocal invocation_count
        invocation_count += 1
        click.echo("Build 27 completed successfully")
        click.echo("Warning: artifact upload failed", err=True)
        return {"build_number": 27}

    result = CliRunner().invoke(build_command)

    assert isinstance(result, Result)
    assert result.exit_code == 0
    assert result.stdout == "Build 27 completed successfully\\n"
    assert result.stderr == "Warning: artifact upload failed\\n"

    state = (
        result.exit_code,
        result.exception,
        result.return_value,
        result.stdout,
        result.stderr,
        result.output,
        result.stdout_bytes,
        result.stderr_bytes,
        result.output_bytes,
        result.exc_info,
    )

    assert (
        result.assert_output(
            expected_stdout="Build 27 completed successfully\\n",
            expected_stderr=None,
        )
        is None
    )
    assert (
        result.assert_output(
            expected_stdout=None,
            expected_stderr="Warning: artifact upload failed\\n",
        )
        is None
    )
    assert (
        result.assert_output(
            expected_stdout="Build 27 completed successfully\\n",
            expected_stderr="Warning: artifact upload failed\\n",
        )
        is None
    )

    assert invocation_count == 1
    assert state == (
        result.exit_code,
        result.exception,
        result.return_value,
        result.stdout,
        result.stderr,
        result.output,
        result.stdout_bytes,
        result.stderr_bytes,
        result.output_bytes,
        result.exc_info,
    )


def test_assert_output_contains_matches_substrings_and_accepts_empty_expectations():
    invocation_count = 0

    @click.command()
    def build_command():
        nonlocal invocation_count
        invocation_count += 1
        click.echo("Build 27 completed successfully")
        click.echo("Warning: artifact upload failed", err=True)
        return {"build_number": 27}

    result = CliRunner().invoke(build_command)

    state = (
        result.exit_code,
        result.exception,
        result.return_value,
        result.stdout,
        result.stderr,
        result.output,
        result.stdout_bytes,
        result.stderr_bytes,
        result.output_bytes,
        result.exc_info,
    )

    assert (
        result.assert_output_contains(
            expected_stdout="Build 27",
            expected_stderr=None,
        )
        is None
    )
    assert (
        result.assert_output_contains(
            expected_stdout=None,
            expected_stderr="artifact upload",
        )
        is None
    )
    assert (
        result.assert_output_contains(
            expected_stdout="Build 27",
            expected_stderr="artifact upload",
        )
        is None
    )
    assert result.assert_output_contains(expected_stdout="", expected_stderr="") is None

    assert invocation_count == 1
    assert state == (
        result.exit_code,
        result.exception,
        result.return_value,
        result.stdout,
        result.stderr,
        result.output,
        result.stdout_bytes,
        result.stderr_bytes,
        result.output_bytes,
        result.exc_info,
    )


def test_assert_output_empty_string_matches_only_an_empty_channel():
    @click.command()
    def stdout_command():
        click.echo("Build 27 completed successfully")

    stdout_result = CliRunner().invoke(stdout_command)

    with pytest.raises(AssertionError):
        stdout_result.assert_output(expected_stdout="", expected_stderr=None)

    assert stdout_result.assert_output(expected_stdout=None, expected_stderr="") is None

    @click.command()
    def silent_command():
        pass

    empty_result = CliRunner().invoke(silent_command)

    assert empty_result.stdout == ""
    assert empty_result.stderr == ""
    assert empty_result.assert_output(expected_stdout="", expected_stderr="") is None


def test_assert_output_helpers_require_at_least_one_expected_stream():
    @click.command()
    def build_command():
        click.echo("Build 27 completed successfully")
        click.echo("Warning: artifact upload failed", err=True)

    result = CliRunner().invoke(build_command)

    for method_name in ("assert_output", "assert_output_contains"):
        method = getattr(result, method_name)

        with pytest.raises(ValueError) as default_args_error:
            method()

        assert type(default_args_error.value) is ValueError
        assert str(default_args_error.value) == "at least one expected output stream is required"

        with pytest.raises(ValueError) as explicit_args_error:
            method(expected_stdout=None, expected_stderr=None)

        assert type(explicit_args_error.value) is ValueError
        assert (
            str(explicit_args_error.value)
            == "at least one expected output stream is required"
        )


def test_assert_output_helpers_validate_types_in_the_specified_order():
    @click.command()
    def build_command():
        click.echo("Build 27 completed successfully")
        click.echo("Warning: artifact upload failed", err=True)

    result = CliRunner().invoke(build_command)

    class ExpectedText(str):
        pass

    for method_name in ("assert_output", "assert_output_contains"):
        method = getattr(result, method_name)

        with pytest.raises(TypeError) as stdout_type_error:
            method(expected_stdout=42, expected_stderr=object())

        assert type(stdout_type_error.value) is TypeError
        assert str(stdout_type_error.value) == "expected_stdout must be a str or None"

        with pytest.raises(TypeError) as stderr_type_error:
            method(
                expected_stdout="Build 26 completed successfully\\n",
                expected_stderr=object(),
            )

        assert type(stderr_type_error.value) is TypeError
        assert str(stderr_type_error.value) == "expected_stderr must be a str or None"

        with pytest.raises(TypeError) as stderr_before_required_error:
            method(expected_stdout=None, expected_stderr=object())

        assert type(stderr_before_required_error.value) is TypeError
        assert (
            str(stderr_before_required_error.value)
            == "expected_stderr must be a str or None"
        )

        if method_name == "assert_output":
            stdout_expectation = ExpectedText("Build 27 completed successfully\\n")
            stderr_expectation = ExpectedText("Warning: artifact upload failed\\n")
        else:
            stdout_expectation = ExpectedText("Build 27")
            stderr_expectation = ExpectedText("artifact upload")

        assert (
            method(
                expected_stdout=stdout_expectation,
                expected_stderr=stderr_expectation,
            )
            is None
        )


def test_assert_output_failure_messages_and_stdout_comparison_precedence():
    @click.command()
    def build_command():
        click.echo("Build 27 completed successfully")
        click.echo("Warning: artifact upload failed", err=True)

    result = CliRunner().invoke(build_command)

    with pytest.raises(AssertionError) as stdout_error:
        result.assert_output(
            expected_stdout="build 27",
            expected_stderr="Warning: artifact upload failed\\n",
        )

    assert type(stdout_error.value) is AssertionError
    assert str(stdout_error.value) == (
        "stdout output mismatch: expected 'build 27', "
        "got 'Build 27 completed successfully\\\\n'"
    )

    with pytest.raises(AssertionError) as stderr_error:
        result.assert_output(
            expected_stdout="Build 27 completed successfully\\n",
            expected_stderr="Warning: artifact upload",
        )

    assert type(stderr_error.value) is AssertionError
    assert str(stderr_error.value) == (
        "stderr output mismatch: expected 'Warning: artifact upload', "
        "got 'Warning: artifact upload failed\\\\n'"
    )

    with pytest.raises(AssertionError) as precedence_error:
        result.assert_output(
            expected_stdout="build 27",
            expected_stderr="Warning: artifact upload",
        )

    assert type(precedence_error.value) is AssertionError
    assert str(precedence_error.value) == (
        "stdout output mismatch: expected 'build 27', "
        "got 'Build 27 completed successfully\\\\n'"
    )


def test_assert_output_contains_failure_messages_and_stdout_comparison_precedence():
    @click.command()
    def build_command():
        click.echo("Build 27 completed successfully")
        click.echo("Warning: artifact upload failed", err=True)

    result = CliRunner().invoke(build_command)

    with pytest.raises(AssertionError) as stdout_error:
        result.assert_output_contains(
            expected_stdout="build 27",
            expected_stderr="Warning: artifact upload failed",
        )

    assert type(stdout_error.value) is AssertionError
    assert str(stdout_error.value) == (
        "stdout output does not contain 'build 27': "
        "got 'Build 27 completed successfully\\\\n'"
    )

    with pytest.raises(AssertionError) as stderr_error:
        result.assert_output_contains(
            expected_stdout="Build 27",
            expected_stderr="registry unavailable",
        )

    assert type(stderr_error.value) is AssertionError
    assert str(stderr_error.value) == (
        "stderr output does not contain 'registry unavailable': "
        "got 'Warning: artifact upload failed\\\\n'"
    )

    with pytest.raises(AssertionError) as precedence_error:
        result.assert_output_contains(
            expected_stdout="build 27",
            expected_stderr="registry unavailable",
        )

    assert type(precedence_error.value) is AssertionError
    assert str(precedence_error.value) == (
        "stdout output does not contain 'build 27': "
        "got 'Build 27 completed successfully\\\\n'"
    )
`,executable:!1}],"click-testing-env-mutation-capture":[e(".gitignore","s0"),{path:"README.md",content:`# harbor_tasks/click-testing-env-mutation-capture
`,executable:!1},e("environment/Dockerfile","s1"),{path:"instruction.md",content:'# CLI Runner Environment Mutation Capture\n\n## Motivation\nCommands under test frequently mutate `os.environ` (exporting a credential, extending `PATH`, ...). `CliRunner.invoke()` restores the runner-managed environment afterwards and offers no way to observe what the command itself changed. This feature adds a public, standard-library-only way to inspect those mutations.\n\n## New public symbols (all in `src/click/testing.py`, i.e. `click.testing`)\n\n### 1. `EnvChange`\n- `EnvChange` is a frozen dataclass (`dataclasses.dataclass(frozen=True)`) with exactly three positional-or-keyword fields, in this order, and no defaults:\n  - `name: str` - environment variable name, exactly as stored in `os.environ`.\n  - `before: str | None` - value observed before the command body ran; `None` means the variable did not exist.\n  - `after: str | None` - value observed after the command body finished; `None` means the variable no longer exists.\n- Generated `__eq__` compares only those three fields; `__hash__` is generated, so instances are hashable.\n- Instances are immutable: assigning to any attribute raises `dataclasses.FrozenInstanceError` (a subclass of `AttributeError`) whose message contains `cannot assign to field`.\n- `EnvChange.kind` is a read-only property returning `str`:\n  - `"added"` - `before is None` and `after is not None`\n  - `"removed"` - `before is not None` and `after is None`\n  - `"changed"` - both are not `None` and the values differ\n  - `"unchanged"` - both are `None`, or both are not `None` and equal\n\n### 2. `diff_environment`\n- Exact signature: `diff_environment(before: Mapping[str, str], after: Mapping[str, str]) -> tuple[EnvChange, ...]`. Two required positional-or-keyword parameters, no defaults, no keyword-only parameters.\n- Returns a tuple of `EnvChange` describing the difference from `before` to `after`:\n  - key only in `after` -> `EnvChange(key, None, after[key])` (kind `"added"`)\n  - key only in `before` -> `EnvChange(key, before[key], None)` (kind `"removed"`)\n  - key in both with different values -> `EnvChange(key, before[key], after[key])` (kind `"changed"`)\n  - key in both with equal values -> not reported\n- The tuple is ordered by `name` ascending, using Python\'s default (case-sensitive) string ordering.\n- Returns `()` when the two mappings are equivalent.\n- Errors: if either argument is not a `collections.abc.Mapping`, raise `TypeError` whose message contains `diff_environment() requires mappings of environment variables`; if any key or value is not a `str`, raise `TypeError` whose message contains `environment variable names and values must be strings`.\n\n### 3. `Result.env_changes`\n- `Result` exposes a new read-only attribute/property `env_changes` of type `tuple[EnvChange, ...]`. It is always a tuple, never `None`.\n- It is populated by `CliRunner.invoke()` only; a `Result` created outside `CliRunner.invoke()` has `env_changes == ()`.\n- The tuple contains exactly the environment mutations performed by the command body during that invocation, sorted by `name` ascending (same rule as `diff_environment`).\n- Overrides supplied through `CliRunner(env=...)` or `CliRunner.invoke(..., env=...)` are NOT reported: the baseline snapshot is taken after those overrides are applied, so only changes made by the command itself appear.\n- Captured entry semantics:\n  - variable created by the command -> `EnvChange(name, None, value)`, kind `"added"`\n  - variable deleted by the command (`os.environ.pop` / `del os.environ[...]`) -> `EnvChange(name, old_value, None)`, kind `"removed"`\n  - variable whose value changed -> kind `"changed"`\n  - assigning the same value again -> not reported\n  - popping a variable that does not exist -> not reported\n  - an empty string is a value, not absence: `EnvChange("X", None, "")` is `"added"` and `EnvChange("X", "", None)` is `"removed"`\n- If the command raises and `catch_exceptions=False`, `invoke()` re-raises and no `Result` is produced; captured data is discarded.\n- If the command raises and the exception is caught, the `Result` still reports the mutations performed before the exception.\n- Successive invocations never share data: each `Result.env_changes` describes only its own invocation.\n- The data may be attached to `Result` through a new trailing keyword-only parameter `env_changes: Sequence[EnvChange] = ()` on `Result.__init__` (the default must keep `()` and existing positional call sites must keep working), or an equivalent private mechanism.\n\n## Behaviour that must not change\n- `CliRunner.invoke`, `CliRunner.isolation`, `CliRunner.make_env`, `make_input_stream` and all existing `Result` attributes (`output`, `stdout`, `stderr`, `exit_code`, `exception`, and any others) keep their current signatures and semantics.\n- No decorator, option, argument, group, command, prompt or help-formatter behaviour changes; `--help` output stays byte-for-byte identical.\n- `EnvChange`, `diff_environment` and `Result.env_changes` are NOT exported from the top-level `click` namespace; `src/click/__init__.py` stays unchanged. They are reachable only as `click.testing.<name>`.\n- Standard library only (`dataclasses`, `collections.abc`, `os`); no new dependencies.\n\n## Grading Rules\n- Implement the feature in `src/click/` only. Do not add, modify, or delete anything under `tests/`, any `conftest.py`, or packaging/pytest configuration (`pyproject.toml`, `setup.cfg`, `tox.ini`, `pytest.ini`), and do not add new top-level modules under `src/`. The grader checksums these files and scores `0.0` on any change.\n- The full existing `click` test suite must still pass.\n- Only files under `src/click/` may be created or modified; in practice this means `src/click/testing.py` only. Do not add or edit files under `tests/`, `docs/`, `examples/`, or any repository-root configuration file.\n- Existing click behaviour and existing tests must keep passing unchanged; the feature must be strictly additive.\n- Implementations must match the names, signatures, defaults, ordering, error types and message substrings specified above; no extra public symbols are required.\n- The implementation must be pure standard-library Python and roughly 40-120 lines of new code in `src/click/testing.py`.\n',executable:!1},{path:"solution/feature.patch",content:`diff --git a/src/click/testing.py b/src/click/testing.py
index 58696e9..1123c44 100644
--- a/src/click/testing.py
+++ b/src/click/testing.py
@@ -9,6 +9,7 @@ import shlex
 import sys
 import tempfile
 import typing as t
+from dataclasses import dataclass
 from types import TracebackType
 
 from . import _compat
@@ -228,6 +229,63 @@ def make_input_stream(
     return io.BytesIO(input)
 
 
+@dataclass(frozen=True)
+class EnvChange:
+    """A change to an environment variable."""
+
+    name: str
+    before: str | None
+    after: str | None
+
+    @property
+    def kind(self) -> str:
+        """The type of change made to the environment variable."""
+        if self.before is None:
+            if self.after is None:
+                return "unchanged"
+            return "added"
+        if self.after is None:
+            return "removed"
+        if self.before != self.after:
+            return "changed"
+        return "unchanged"
+
+
+def diff_environment(
+    before: cabc.Mapping[str, str], after: cabc.Mapping[str, str]
+) -> tuple[EnvChange, ...]:
+    """Return the environment variable changes between two mappings.
+
+    The returned changes are ordered by variable name.
+    """
+    if not isinstance(before, cabc.Mapping) or not isinstance(
+        after, cabc.Mapping
+    ):
+        raise TypeError(
+            "diff_environment() requires mappings of environment variables"
+        )
+
+    for mapping in (before, after):
+        for name, value in mapping.items():
+            if not isinstance(name, str) or not isinstance(value, str):
+                raise TypeError(
+                    "environment variable names and values must be strings"
+                )
+
+    changes: list[EnvChange] = []
+
+    for name in sorted(before.keys() | after.keys()):
+        before_value = before[name] if name in before else None
+        after_value = after[name] if name in after else None
+
+        if before_value == after_value:
+            continue
+
+        changes.append(EnvChange(name, before_value, after_value))
+
+    return tuple(changes)
+
+
 class Result:
     """Holds the captured result of an invoked CLI script.
 
@@ -241,6 +299,7 @@ class Result:
     :param exception: The exception that happened if one did.
     :param exc_info: Exception information (exception type, exception instance,
         traceback type).
+    :param env_changes: The environment changes made during the invocation.
 
     .. versionchanged:: 8.2
         \`\`stderr_bytes\`\` no longer optional, \`\`output_bytes\`\` introduced and
@@ -269,6 +328,8 @@ class Result:
         exit_code: int,
         exception: BaseException | None,
         exc_info: ExceptionInfo | None = None,
+        *,
+        env_changes: cabc.Sequence[EnvChange] = (),
     ) -> None:
         self.runner = runner
         self.stdout_bytes = stdout_bytes
@@ -278,6 +339,12 @@ class Result:
         self.exit_code = exit_code
         self.exception = exception
         self.exc_info = exc_info
+        self._env_changes = tuple(env_changes)
+
+    @property
+    def env_changes(self) -> tuple[EnvChange, ...]:
+        """The environment changes made during the invocation."""
+        return self._env_changes
 
     @property
     def output(self) -> str:
@@ -662,7 +729,13 @@ class CliRunner:
             except OSError:
                 cap_out = cap_err = None
 
+        env_changes: tuple[EnvChange, ...] = ()
+
         with self.isolation(input=input, env=env, color=color) as outstreams:
+            # The isolation context has already applied all environment
+            # overrides, so this snapshot only precedes the command body.
+            env_before = dict(os.environ)
+
             # Point the captured streams' fileno() at the saved (original)
             # fd so that C-level consumers like faulthandler keep working
             # while fd 1/2 are redirected to the capture tmpfile.
@@ -708,6 +781,7 @@ class CliRunner:
                 exit_code = 1
                 exc_info = sys.exc_info()
             finally:
+                env_changes = diff_environment(env_before, os.environ)
                 sys.stdout.flush()
                 sys.stderr.flush()
 
@@ -735,6 +809,7 @@ class CliRunner:
             exit_code=exit_code,
             exception=exception,
             exc_info=exc_info,  # type: ignore
+            env_changes=env_changes,
         )
 
     @contextlib.contextmanager
`,executable:!1},e("solution/solve.sh","s2"),{path:"task.toml",content:`schema_version = "1.4"
artifacts = ["/app"]

[metadata]
author_name = "ForgeBench"
difficulty = "easy"
category = "feature-development"
repo = "https://github.com/pallets/click"
base_commit = "cf19179e8e2fd54c601378cec9e0d21bb12b6fb1"
task_id = "click-testing-env-mutation-capture"
proposed_symbols = ["EnvChange", "diff_environment", "env_changes"]
model_used = "MiniMax-M3"
tags = ["python", "click", "testing", "generated"]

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
`,executable:!1},e("tests/Dockerfile","s3"),{path:"tests/fail_to_pass.json",content:`[
  "tests/test_feature.py::test_env_change_dataclass_contract",
  "tests/test_feature.py::test_env_change_kind_property",
  "tests/test_feature.py::test_diff_environment_reports_changes",
  "tests/test_feature.py::test_diff_environment_type_errors",
  "tests/test_feature.py::test_invoke_captures_environment_mutations",
  "tests/test_feature.py::test_env_changes_are_independent_and_survive_exceptions"
]
`,executable:!1},e("tests/grade.py","s4"),e("tests/integrity.json","s5"),e("tests/p2p_checksums.json","s6"),e("tests/pass_to_pass.json","s7"),e("tests/test.sh","s8"),{path:"tests/test_feature.py",content:`"""Behavioral tests for CLI runner environment mutation capture."""

import dataclasses
import inspect
import os

import pytest

import click


def test_env_change_dataclass_contract():
    import click.testing as testing

    EnvChange = testing.EnvChange

    # Frozen dataclass with exactly three positional-or-keyword fields.
    assert dataclasses.is_dataclass(EnvChange)
    fields = dataclasses.fields(EnvChange)
    assert [f.name for f in fields] == ["name", "before", "after"]
    assert all(f.default is dataclasses.MISSING for f in fields)
    assert all(f.default_factory is dataclasses.MISSING for f in fields)

    positional = EnvChange("A", None, "x")
    keyword = EnvChange(name="A", before=None, after="x")
    assert positional == keyword
    assert positional != EnvChange("A", None, "y")
    assert positional != EnvChange("A", "b", "x")
    assert positional != EnvChange("B", None, "x")

    # Generated __hash__ makes instances hashable.
    assert hash(positional) == hash(keyword)
    assert len({positional, keyword}) == 1

    # Only three arguments are accepted.
    with pytest.raises(TypeError):
        EnvChange("A", None, "x", "extra")  # type: ignore[call-arg]

    # Instances are immutable.
    with pytest.raises(dataclasses.FrozenInstanceError) as exc_info:
        positional.name = "B"  # type: ignore[misc]
    assert "cannot assign to field" in str(exc_info.value)
    assert issubclass(dataclasses.FrozenInstanceError, AttributeError)

    # The feature is not exported from the top-level namespace.
    assert not hasattr(click, "EnvChange")
    assert not hasattr(click, "diff_environment")


def test_env_change_kind_property():
    import click.testing as testing

    EnvChange = testing.EnvChange

    assert EnvChange("X", None, "v").kind == "added"
    assert EnvChange("X", "v", None).kind == "removed"
    assert EnvChange("X", "a", "b").kind == "changed"
    assert EnvChange("X", "a", "a").kind == "unchanged"
    assert EnvChange("X", None, None).kind == "unchanged"

    change = EnvChange("X", None, "v")
    assert isinstance(change.kind, str)

    descriptor = inspect.getattr_static(type(change), "kind")
    assert isinstance(descriptor, property)

    # The property is read-only.
    with pytest.raises(AttributeError):
        change.kind = "changed"  # type: ignore[misc]


def test_diff_environment_reports_changes():
    import click.testing as testing

    diff = testing.diff_environment

    signature = inspect.signature(diff)
    params = list(signature.parameters.values())
    assert [p.name for p in params] == ["before", "after"]
    assert all(p.kind is inspect.Parameter.POSITIONAL_OR_KEYWORD for p in params)
    assert all(p.default is inspect.Parameter.empty for p in params)

    # Equivalent mappings produce an empty tuple.
    assert diff({}, {}) == ()
    assert diff({"A": "1"}, {"A": "1"}) == ()
    assert isinstance(diff({}, {}), tuple)

    added = diff({}, {"B": "2"})
    assert added == (testing.EnvChange("B", None, "2"),)
    assert added[0].kind == "added"

    removed = diff({"A": "1"}, {})
    assert removed == (testing.EnvChange("A", "1", None),)
    assert removed[0].kind == "removed"

    changed = diff({"A": "1"}, {"A": "2"})
    assert changed == (testing.EnvChange("A", "1", "2"),)
    assert changed[0].kind == "changed"

    # Equal values are not reported.
    assert diff({"A": "1", "B": "2"}, {"A": "1", "B": "3"}) == (
        testing.EnvChange("B", "2", "3"),
    )

    # Ordering is by name ascending using default (case-sensitive) ordering.
    names = [
        change.name
        for change in diff(
            {"b": "1", "A": "1", "C": "1"}, {"b": "2", "A": "2", "D": "2"}
        )
    ]
    assert names == ["A", "C", "D", "b"]


def test_diff_environment_type_errors():
    import click.testing as testing

    diff = testing.diff_environment

    with pytest.raises(TypeError) as exc_info:
        diff({"A": "1"}, ["not", "a", "mapping"])
    assert "diff_environment() requires mappings of environment variables" in str(
        exc_info.value
    )

    with pytest.raises(TypeError) as exc_info:
        diff(None, {})
    assert "diff_environment() requires mappings of environment variables" in str(
        exc_info.value
    )

    with pytest.raises(TypeError) as exc_info:
        diff({1: "x"}, {})
    assert "environment variable names and values must be strings" in str(exc_info.value)

    with pytest.raises(TypeError) as exc_info:
        diff({}, {"A": 1})
    assert "environment variable names and values must be strings" in str(exc_info.value)

    with pytest.raises(TypeError) as exc_info:
        diff({}, {"A": None})
    assert "environment variable names and values must be strings" in str(exc_info.value)


def test_invoke_captures_environment_mutations():
    import click.testing as testing

    added = "CLICK_TEST_ENV_ADDED"
    changed = "CLICK_TEST_ENV_CHANGED"
    removed = "CLICK_TEST_ENV_REMOVED"
    same = "CLICK_TEST_ENV_SAME"
    empty = "CLICK_TEST_ENV_EMPTY"
    empty_popped = "CLICK_TEST_ENV_EMPTYPOP"
    missing = "CLICK_TEST_ENV_MISSING"

    tracked = (added, changed, removed, same, empty, empty_popped, missing)
    original = {name: os.environ.get(name) for name in tracked}

    @click.command()
    def cli():
        os.environ[added] = "new"
        os.environ[changed] = "new"
        os.environ.pop(removed, None)
        os.environ[same] = "same"
        os.environ[empty] = ""
        os.environ.pop(empty_popped, None)
        os.environ.pop(missing, None)

    runner = testing.CliRunner(
        env={
            added: None,
            changed: "old",
            removed: "old",
            same: "same",
            empty: None,
            empty_popped: "",
            missing: None,
        }
    )
    result = runner.invoke(cli)
    assert result.exit_code == 0, result.output

    changes = result.env_changes
    assert isinstance(changes, tuple)
    by_name = {change.name: change for change in changes}

    # Overrides are not reported; only command mutations are.
    assert set(by_name) == {added, changed, removed, empty, empty_popped}

    assert by_name[added] == testing.EnvChange(added, None, "new")
    assert by_name[added].kind == "added"
    assert by_name[changed] == testing.EnvChange(changed, "old", "new")
    assert by_name[changed].kind == "changed"
    assert by_name[removed] == testing.EnvChange(removed, "old", None)
    assert by_name[removed].kind == "removed"
    # An empty string is a value, not absence.
    assert by_name[empty] == testing.EnvChange(empty, None, "")
    assert by_name[empty].kind == "added"
    assert by_name[empty_popped] == testing.EnvChange(empty_popped, "", None)
    assert by_name[empty_popped].kind == "removed"

    # Re-assigning the same value and popping a missing variable are ignored.
    assert same not in by_name
    assert missing not in by_name

    # Sorted by name ascending.
    assert [change.name for change in changes] == sorted(
        change.name for change in changes
    )

    # The runner restores the environment afterwards.
    for name, value in original.items():
        assert os.environ.get(name) == value

    # An invocation that changes nothing reports nothing, not even overrides.
    @click.command()
    def noop():
        pass

    override_only = runner.invoke(noop, env={"CLICK_TEST_ENV_OVERRIDE": "value"})
    assert override_only.exit_code == 0
    assert override_only.env_changes == ()


def test_env_changes_are_independent_and_survive_exceptions():
    import click.testing as testing

    # A result created outside of CliRunner.invoke() has no changes.
    runner = testing.CliRunner()
    manual = testing.Result(runner, b"", b"", b"", None, 0, None)
    assert manual.env_changes == ()
    assert isinstance(manual.env_changes, tuple)

    first = "CLICK_TEST_ENV_FIRST"
    second = "CLICK_TEST_ENV_SECOND"

    @click.command()
    def cmd_first():
        os.environ[first] = "1"

    @click.command()
    def cmd_second():
        os.environ[second] = "2"

    shared_runner = testing.CliRunner(env={first: None, second: None})
    result_first = shared_runner.invoke(cmd_first)
    result_second = shared_runner.invoke(cmd_second)

    # Successive invocations never share data.
    assert [c.name for c in result_first.env_changes] == [first]
    assert [c.name for c in result_second.env_changes] == [second]
    assert result_first.env_changes[0] == testing.EnvChange(first, None, "1")
    assert result_second.env_changes[0] == testing.EnvChange(second, None, "2")

    boom = "CLICK_TEST_ENV_BOOM"

    @click.command()
    def cmd_boom():
        os.environ[boom] = "boom"
        raise ValueError("boom")

    # A caught exception still reports the mutations performed before it.
    caught = testing.CliRunner(env={boom: None}).invoke(cmd_boom)
    assert caught.exit_code == 1
    assert isinstance(caught.exception, ValueError)
    assert caught.env_changes == (testing.EnvChange(boom, None, "boom"),)

    # With catch_exceptions=False the exception is re-raised and no result exists.
    strict = testing.CliRunner(env={boom: None}, catch_exceptions=False)
    with pytest.raises(ValueError):
        strict.invoke(cmd_boom)
`,executable:!1}],"marshmallow-exact-type-validator":[e(".gitignore","s0"),{path:"README.md",content:`# harbor_tasks/marshmallow-exact-type-validator
`,executable:!1},e("environment/Dockerfile","s10"),{path:"instruction.md",content:"# ExactType validator\n\n## Purpose\n\nAdd `marshmallow.validate.ExactType`, a public `Validator` subclass that checks an exact runtime type after field deserialization or during manual/schema validation. It is intended for invariants that require an exact class rather than an instance of a subclass.\n\n## Public API\n\n- Define `ExactType.__init__(self, expected: type | tuple[type, ...], *, error: str | None = None) -> None`.\n- The public constructor call is `ExactType(expected, *, error=None)`; `error` is keyword-only and defaults to `None`.\n- `expected` accepts either one class or a nonempty tuple of classes. Repeated tuple entries are ignored after their first occurrence, while the order of distinct entries is retained.\n- Define `ExactType.__call__(self, value: Any) -> Any`. It returns the original value object unchanged on success.\n- Matching uses exact runtime identity: `type(value)` must be one of the configured classes. It must not use `isinstance`, so subclasses do not match. For example, `bool` does not satisfy an expectation of `int`, and a `str` subclass does not satisfy an expectation of `str`.\n- Expose the class from `marshmallow.validate`. Do not add a top-level `marshmallow.ExactType` export.\n\n## Failure messages\n\nA type-label function renders a class as its `__qualname__` when its module is `builtins`, and otherwise as `<module>.<qualname>`. Thus built-ins render as `str`, `int`, `bool`, and `NoneType`, while other classes include their module.\n\nThe expected label is the single type label when there is one distinct expected type. With multiple distinct expected types, it is their labels in configured order, comma-space separated and enclosed in parentheses. The actual label always describes `type(value)` using the same rules.\n\nThe default detail is exactly `Invalid type: expected <expected-label>, got <actual-label>.`. A non-`None` `error` replaces only the detail text verbatim; no interpolation or formatting is performed on it. An empty custom error string is valid and produces an empty detail list.\n\nEvery mismatch raises `marshmallow.ValidationError` whose `.messages` value is exactly `{\"type\": [detail]}`. The validator does not assign a field name itself; normal Marshmallow field-name or schema-level wrapping applies when the validator is used through the framework.\n\n## Configuration errors\n\nValidate configuration before constructing the validator. A non-class, non-tuple `expected` raises `TypeError` with message `expected must be a type or a tuple of types`. An empty tuple raises `ValueError` with message `expected must contain at least one type`. A tuple containing a non-class raises `TypeError` with message `expected tuple entries must be types`. After `expected` is validated, a non-string, non-`None` `error` raises `TypeError` with message `error must be a string or None`.\n\n## Field and schema integration\n\n`ExactType` follows the normal callable validator protocol and may be supplied through a field's `validate` argument. It observes the value after that field's normal deserialization, does not coerce values, and does not alter the field's built-in type behavior. Missing-value and required handling remain exactly as provided by Marshmallow; this validator does not make a field required.\n\nThe class may also be called from a `@validates` or `@validates_schema` handler. It does not register a schema decorator, does not create schema-level methods, and does not modify field help metadata or generated schema documentation.\n\n## Grading Rules\n- Implement the feature in `src/marshmallow/` only. Do not add, modify, or delete anything under `tests/`, any `conftest.py`, or packaging/pytest configuration (`pyproject.toml`, `setup.cfg`, `tox.ini`, `pytest.ini`), and do not add new top-level modules under `src/`. The grader checksums these files and scores `0.0` on any change.\n- The full existing `marshmallow` test suite must still pass.\n- Restrict source edits to `src/marshmallow/`; for this proposal, only `src/marshmallow/validate.py` is in scope.\n- Do not edit tests, documentation, packaging, generated files, or unrelated modules.\n- Preserve all existing public behavior and defaults; implement only `ExactType`.\n",executable:!1},{path:"solution/feature.patch",content:`diff --git a/src/marshmallow/validate.py b/src/marshmallow/validate.py
index 35c0e8bc..3df39176 100644
--- a/src/marshmallow/validate.py
+++ b/src/marshmallow/validate.py
@@ -42,6 +42,78 @@ class Validator(ABC):
     def __call__(self, value: typing.Any) -> typing.Any: ...
 
 
+def _type_label(cls: type) -> str:
+    """Return the qualified name used to identify a type in error messages."""
+    if cls.__module__ == "builtins":
+        return cls.__qualname__
+    return f"{cls.__module__}.{cls.__qualname__}"
+
+
+class ExactType(Validator):
+    """Validator which succeeds if the value has an exact runtime type.
+
+    Subclasses of an expected type do not match.
+
+    :param expected: A type or a nonempty tuple of types.
+    :param error: Error message to raise in case of a validation error.
+    """
+
+    default_message = "Invalid type: expected {expected}, got {actual}."
+
+    def __init__(
+        self,
+        expected: type | tuple[type, ...],
+        *,
+        error: str | None = None,
+    ) -> None:
+        if isinstance(expected, type):
+            expected_types = (expected,)
+        elif isinstance(expected, tuple):
+            expected_types = tuple(expected)
+            if not expected_types:
+                raise ValueError("expected must contain at least one type")
+            if any(not isinstance(entry, type) for entry in expected_types):
+                raise TypeError("expected tuple entries must be types")
+        else:
+            raise TypeError("expected must be a type or a tuple of types")
+
+        distinct_types: list[type] = []
+        for expected_type in expected_types:
+            if not any(
+                expected_type is distinct_type for distinct_type in distinct_types
+            ):
+                distinct_types.append(expected_type)
+
+        if error is not None and not isinstance(error, str):
+            raise TypeError("error must be a string or None")
+
+        self.expected = tuple(distinct_types)
+        self.error = error
+
+        expected_labels = [_type_label(cls) for cls in self.expected]
+        self._expected_label = ", ".join(expected_labels)
+        if len(expected_labels) > 1:
+            self._expected_label = f"({self._expected_label})"
+
+    def _repr_args(self) -> str:
+        return f"expected={self.expected!r}"
+
+    def __call__(self, value: typing.Any) -> typing.Any:
+        actual_type = type(value)
+        if any(actual_type is expected_type for expected_type in self.expected):
+            return value
+
+        if self.error is None:
+            detail = self.default_message.format(
+                expected=self._expected_label,
+                actual=_type_label(actual_type),
+            )
+        else:
+            detail = self.error
+
+        raise ValidationError({"type": [detail]})
+
+
 class And(Validator):
     """Compose multiple validators and combine their error messages.
 
`,executable:!1},e("solution/solve.sh","s2"),{path:"task.toml",content:`schema_version = "1.4"
artifacts = ["/app"]

[metadata]
author_name = "ForgeBench"
difficulty = "easy"
category = "feature-development"
repo = "https://github.com/marshmallow-code/marshmallow"
base_commit = "a38b7f6842042e65fd1a485ed152ca99f87880c0"
task_id = "marshmallow-exact-type-validator"
proposed_symbols = ["ExactType"]
model_used = "MiniMax-M3"
tags = ["python", "marshmallow", "constraints", "generated", "saturated"]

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
`,executable:!1},e("tests/Dockerfile","s11"),{path:"tests/fail_to_pass.json",content:`[
  "tests/test_feature.py::test_exact_type_public_api_and_constructor_signature",
  "tests/test_feature.py::test_exact_type_configuration_errors",
  "tests/test_feature.py::test_exact_type_matches_only_exact_runtime_types_and_returns_original",
  "tests/test_feature.py::test_exact_type_default_messages_and_type_labels",
  "tests/test_feature.py::test_exact_type_custom_error_is_used_verbatim",
  "tests/test_feature.py::test_exact_type_field_and_schema_integration"
]
`,executable:!1},e("tests/grade.py","s4"),e("tests/integrity.json","s12"),e("tests/p2p_checksums.json","s13"),e("tests/pass_to_pass.json","s14"),e("tests/test.sh","s8"),{path:"tests/test_feature.py",content:`import pytest
from marshmallow import Schema, ValidationError, fields, validates, validates_schema


def test_exact_type_public_api_and_constructor_signature():
    import inspect
    import marshmallow
    import marshmallow.validate
    from marshmallow.validate import ExactType, Validator

    assert issubclass(ExactType, Validator)
    assert marshmallow.validate.ExactType is ExactType
    assert not hasattr(marshmallow, "ExactType")
    assert not hasattr(ExactType, "schema")
    assert not hasattr(Schema(), "ExactType")

    signature = inspect.signature(ExactType.__init__)
    assert tuple(signature.parameters) == ("self", "expected", "error")
    assert (
        signature.parameters["expected"].kind
        is inspect.Parameter.POSITIONAL_OR_KEYWORD
    )
    assert signature.parameters["expected"].default is inspect.Parameter.empty
    assert signature.parameters["error"].kind is inspect.Parameter.KEYWORD_ONLY
    assert signature.parameters["error"].default is None


def test_exact_type_configuration_errors():
    from marshmallow.validate import ExactType

    for invalid_expected in ("str", 42, None, [str]):
        with pytest.raises(TypeError) as exc_info:
            ExactType(invalid_expected)
        assert str(exc_info.value) == "expected must be a type or a tuple of types"

    with pytest.raises(ValueError) as exc_info:
        ExactType(())
    assert str(exc_info.value) == "expected must contain at least one type"

    for invalid_tuple in ((str, "int"), (str, 42), (42, str)):
        with pytest.raises(TypeError) as exc_info:
            ExactType(invalid_tuple)
        assert str(exc_info.value) == "expected tuple entries must be types"

    with pytest.raises(TypeError) as exc_info:
        ExactType(str, error=42)
    assert str(exc_info.value) == "error must be a string or None"

    with pytest.raises(TypeError) as exc_info:
        ExactType("str", error=42)
    assert str(exc_info.value) == "expected must be a type or a tuple of types"


def test_exact_type_matches_only_exact_runtime_types_and_returns_original():
    from marshmallow.validate import ExactType

    class Text(str):
        pass

    class WholeNumber(int):
        pass

    text = Text("alpha_item")
    whole_number = WholeNumber(7)

    assert ExactType(Text)(text) is text
    assert ExactType(WholeNumber)(whole_number) is whole_number

    string_value = "alpha_item"
    integer_value = 7
    assert ExactType((str, int))(string_value) is string_value
    assert ExactType((str, int))(integer_value) is integer_value

    for value, expected_type in (
        (text, str),
        (whole_number, int),
        (True, int),
    ):
        with pytest.raises(ValidationError):
            ExactType(expected_type)(value)


def test_exact_type_default_messages_and_type_labels():
    from collections import OrderedDict
    from marshmallow.validate import ExactType

    class Text(str):
        pass

    def assert_mismatch(validator, value, detail):
        with pytest.raises(ValidationError) as exc_info:
            validator(value)
        assert exc_info.value.messages == {"type": [detail]}

    assert_mismatch(
        ExactType(str),
        42,
        "Invalid type: expected str, got int.",
    )
    assert_mismatch(
        ExactType(int),
        True,
        "Invalid type: expected int, got bool.",
    )
    assert_mismatch(
        ExactType(type(None)),
        "alpha_item",
        "Invalid type: expected NoneType, got str.",
    )
    assert_mismatch(
        ExactType(str),
        None,
        "Invalid type: expected str, got NoneType.",
    )
    assert_mismatch(
        ExactType(OrderedDict),
        {},
        "Invalid type: expected collections.OrderedDict, got dict.",
    )
    assert_mismatch(
        ExactType(dict),
        OrderedDict(),
        "Invalid type: expected dict, got collections.OrderedDict.",
    )
    assert_mismatch(
        ExactType((bool, str, bool, OrderedDict)),
        1,
        "Invalid type: expected (bool, str, collections.OrderedDict), got int.",
    )
    assert_mismatch(
        ExactType((str,)),
        1,
        "Invalid type: expected str, got int.",
    )

    text_type_label = f"{Text.__module__}.{Text.__qualname__}"
    assert_mismatch(
        ExactType(str),
        Text("alpha_item"),
        f"Invalid type: expected str, got {text_type_label}.",
    )


def test_exact_type_custom_error_is_used_verbatim():
    from marshmallow.validate import ExactType

    custom_error = "Expected an exact type: {expected}; received {actual}."
    with pytest.raises(ValidationError) as exc_info:
        ExactType(int, error=custom_error)(True)
    assert exc_info.value.messages == {"type": [custom_error]}

    with pytest.raises(ValidationError) as exc_info:
        ExactType(int, error="")("alpha_item")
    assert exc_info.value.messages == {"type": [""]}

    value = 7
    assert ExactType(int, error=custom_error)(value) is value


def test_exact_type_field_and_schema_integration():
    from marshmallow.validate import ExactType

    class ExactFieldSchema(Schema):
        count = fields.Integer(validate=ExactType(int))
        raw_count = fields.Raw(validate=ExactType(int))

    class PlainIntegerSchema(Schema):
        count = fields.Integer()

    class RequiredExactSchema(Schema):
        count = fields.Integer(required=True, validate=ExactType(int))

    class Marker:
        pass

    class MarkerSchema(Schema):
        marker = fields.Raw(validate=ExactType(Marker))

    class FieldHookSchema(Schema):
        count = fields.Raw()

        @validates("count")
        def check_count(self, value, **kwargs):
            ExactType(int)(value)

    class SchemaHookSchema(Schema):
        count = fields.Raw()

        @validates_schema
        def check_payload(self, data, **kwargs):
            ExactType(int)(data["count"])

    def contains_detail(messages, detail):
        if messages == detail:
            return True
        if isinstance(messages, dict):
            return any(contains_detail(value, detail) for value in messages.values())
        if isinstance(messages, (list, tuple)):
            return any(contains_detail(value, detail) for value in messages)
        return False

    schema = ExactFieldSchema()
    assert schema.load({"count": "42", "raw_count": 7}) == {
        "count": 42,
        "raw_count": 7,
    }
    assert schema.load({}) == {}

    with pytest.raises(ValidationError) as exact_error:
        schema.load({"count": "not-an-integer"})
    with pytest.raises(ValidationError) as plain_error:
        PlainIntegerSchema().load({"count": "not-an-integer"})
    assert exact_error.value.messages == plain_error.value.messages

    with pytest.raises(ValidationError) as exc_info:
        RequiredExactSchema().load({})
    assert exc_info.value.messages == {
        "count": ["Missing data for required field."],
    }

    marker = Marker()
    loaded = MarkerSchema().load({"marker": marker})
    assert loaded["marker"] is marker

    documented_field = fields.Integer(
        metadata={"help": "An exact integer."},
        validate=ExactType(int),
    )
    assert documented_field.metadata == {"help": "An exact integer."}

    detail = "Invalid type: expected int, got bool."
    with pytest.raises(ValidationError) as exc_info:
        schema.load({"count": 1, "raw_count": True})
    assert "count" not in exc_info.value.messages
    assert "raw_count" in exc_info.value.messages
    assert contains_detail(exc_info.value.messages["raw_count"], detail)

    with pytest.raises(ValidationError) as exc_info:
        FieldHookSchema().load({"count": True})
    assert "count" in exc_info.value.messages
    assert contains_detail(exc_info.value.messages["count"], detail)

    with pytest.raises(ValidationError) as exc_info:
        SchemaHookSchema().load({"count": True})
    assert exc_info.value.messages == {"type": [detail]}
`,executable:!1}],"marshmallow-long-malformed-urls-are-rejected-more":[e(".gitignore","s0"),{path:"README.md",content:`# harbor_tasks/marshmallow-long-malformed-urls-are-rejected-more
`,executable:!1},e("environment/Dockerfile","s15"),{path:"environment/base.patch",content:`diff --git a/src/marshmallow/validate.py b/src/marshmallow/validate.py
index 35c0e8bc..4f3636fe 100644
--- a/src/marshmallow/validate.py
+++ b/src/marshmallow/validate.py
@@ -223,7 +223,7 @@ class URL(Validator):
         # Check first if the scheme is valid
         scheme = None
         if "://" in value:
-            scheme = value.split("://", maxsplit=1)[0].lower()
+            scheme = value.split("://", maxsplit=2)[0].lower()
             if scheme not in self.schemes:
                 raise ValidationError(message)
 
`,executable:!1},{path:"instruction.md",content:`# Bug Report: Long malformed URLs are rejected more slowly by URL validation

## Summary

Passing a long malformed value with two literal \`://\` sequences to the public \`URL\` validator causes an additional search across the entire gap before the URL format check runs. Both values are still rejected, but the repeated-delimiter value takes longer to reject, so the cost grows with user-controlled input size.

## Environment

- Repository: \`marshmallow-code/marshmallow\`
- Release: \`4.4.0\`

## Steps to reproduce

Use the public \`URL\` validator with two large malformed values:

\`\`\`python
from time import perf_counter

from marshmallow.exceptions import ValidationError
from marshmallow.validate import URL

validator = URL()
validator("https://www.python.org/")

control_value = "https://www.python.org/ " + ("a" * 10_000_000)
test_value = control_value + "://docs.python.org/3/"


def elapsed(value):
    started = perf_counter()
    try:
        validator(value)
    except ValidationError:
        return perf_counter() - started
    return None


print(elapsed(control_value))
print(elapsed(test_value))
\`\`\`

Run each measurement in a fresh process after the warm-up call. Both values raise \`ValidationError\` because of the space immediately after the valid prefix, but the value containing the second \`://\` sequence takes longer to reject.

## Expected

The repeated-delimiter value should not incur an additional search through the 10 MB gap. Its rejection time should remain comparable to the control value because both values encounter the same invalid space at the same position.

## Actual

The \`URL\` validator searches for another \`://\` sequence throughout the 10 MB gap before performing the format check. Consequently, \`test_value\` takes longer to reject than \`control_value\`, and enlarging the gap increases the difference, although the validation result is unchanged.

## Impact

Applications validating large, user-controlled URL strings can incur avoidable CPU consumption and higher rejection latency. Repeated or concurrent submissions can amplify the cost; valid URL acceptance and the final validation results are unaffected.

## Grading Rules
- Fix the bug in \`src/marshmallow/\` only. Do not add, modify, or delete anything under \`tests/\`, any \`conftest.py\`, or packaging/pytest configuration (\`pyproject.toml\`, \`setup.cfg\`, \`tox.ini\`, \`pytest.ini\`), and do not add new top-level modules under \`src/\`. The grader checksums these files and scores \`0.0\` on any change.
- The full existing \`marshmallow\` test suite must still pass.
`,executable:!1},{path:"solution/feature.patch",content:`diff --git b/src/marshmallow/validate.py a/src/marshmallow/validate.py
index 4f3636fe..35c0e8bc 100644
--- b/src/marshmallow/validate.py
+++ a/src/marshmallow/validate.py
@@ -223,7 +223,7 @@ class URL(Validator):
         # Check first if the scheme is valid
         scheme = None
         if "://" in value:
-            scheme = value.split("://", maxsplit=2)[0].lower()
+            scheme = value.split("://", maxsplit=1)[0].lower()
             if scheme not in self.schemes:
                 raise ValidationError(message)
 
`,executable:!1},e("solution/solve.sh","s2"),{path:"task.toml",content:`schema_version = "1.4"
artifacts = ["/app"]

[metadata]
author_name = "ForgeBench"
difficulty = "hard"
category = "bug-fix"
repo = "https://github.com/marshmallow-code/marshmallow"
base_commit = "a38b7f6842042e65fd1a485ed152ca99f87880c0"
task_id = "marshmallow-long-malformed-urls-are-rejected-more"
proposed_symbols = []
model_used = "MiniMax-M3"
bug_source = "procedural"
bug_class = "escaped"
bug_site = "src/marshmallow/validate.py::URL.__call__"
bug_category = "boundary_shift"
task_type = "bugfix"
instruction_style = "business"
tags = ["python", "marshmallow", "constraints", "generated", "bugfix", "escaped"]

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
`,executable:!1},e("tests/Dockerfile","s11"),{path:"tests/fail_to_pass.json",content:`[
  "tests/test_feature.py::test_url_rejects_long_malformed_repeated_delimiter_without_second_split",
  "tests/test_feature.py::test_url_repeated_delimiter_does_not_require_a_second_delimiter_scan"
]
`,executable:!1},e("tests/grade.py","s4"),e("tests/integrity.json","s12"),e("tests/p2p_checksums.json","s13"),e("tests/pass_to_pass.json","s14"),e("tests/test.sh","s8"),{path:"tests/test_feature.py",content:`import pytest

from marshmallow.exceptions import ValidationError
from marshmallow.validate import URL


def test_url_rejects_long_malformed_repeated_delimiter_without_second_split():
    split_results = []

    class AuditedURL(str):
        def split(self, sep=None, maxsplit=-1):
            parts = super().split(sep, maxsplit)
            split_results.append(parts)
            return parts

    path_segment = "alpha_item/" * 100_000
    control_value = AuditedURL(
        "https://www.python.org/ " + path_segment
    )
    repeated_delimiter_value = AuditedURL(
        "https://www.python.org/ "
        + path_segment
        + "://docs.python.org/3/"
    )

    validator = URL()

    with pytest.raises(ValidationError) as control_error:
        validator(control_value)

    with pytest.raises(ValidationError) as repeated_error:
        validator(repeated_delimiter_value)

    assert control_error.value.messages == ["Not a valid URL."]
    assert repeated_error.value.messages == ["Not a valid URL."]

    # Extracting the scheme only requires the first delimiter. A third split
    # component means the validator unnecessarily searched for the second one.
    assert all(len(parts) <= 2 for parts in split_results)


def test_url_repeated_delimiter_does_not_require_a_second_delimiter_scan():
    class FirstDelimiterOnlyURL(str):
        def split(self, sep=None, maxsplit=-1):
            parts = super().split(sep, maxsplit)
            if sep == "://" and len(parts) > 2:
                raise AssertionError(
                    "URL validation searched beyond the first URL delimiter"
                )
            return parts

    malformed_value = FirstDelimiterOnlyURL(
        "https://api.marshmallow.test/ "
        + "alpha_item/" * 100_000
        + "://docs.python.org/3/"
    )
    validator = URL(schemes={"https"})

    with pytest.raises(ValidationError) as error:
        validator(malformed_value)

    assert error.value.messages == ["Not a valid URL."]
`,executable:!1}],"marshmallow-semver-validator":[e(".gitignore","s0"),{path:"README.md",content:`# harbor_tasks/marshmallow-semver-validator
`,executable:!1},e("environment/Dockerfile","s10"),{path:"instruction.md",content:"## Context\n\n`marshmallow.validate` provides reusable field constraints, but it has no validator for semantic versions. API schemas frequently need to accept only well-formed version identifiers without implementing the SemVer grammar in every schema. This feature adds one lexical constraint validator; it does not compare versions or determine precedence.\n\n## User story\n\nAs a schema author, I want to configure a `SemVer` validator so that string fields reject malformed semantic versions during normal marshmallow validation. The validator should support stable releases by default and let the schema owner explicitly permit prerelease identifiers and build metadata.\n\n## Acceptance criteria\n\n1. `SemVer()` accepts an exact stable semantic version such as `1.2.3` and returns None without raising an exception.\n2. Prerelease metadata is rejected when `allow_prerelease` is False and accepted when it is True, subject to valid SemVer prerelease syntax.\n3. Build metadata is rejected when `allow_build` is False and accepted when it is True, subject to valid SemVer build-metadata syntax.\n4. Core numeric components and purely numeric prerelease identifiers cannot contain leading zeroes, while build identifiers remain opaque metadata and may contain numeric leading zeroes.\n5. Every invalid value raises `marshmallow.ValidationError` whose `messages` attribute is a one-item list containing the rendered default or custom message.\n6. A custom error template replaces each exact `{input}` token with the rejected value's text form and does not use repr formatting.\n\n## Interface\n\n```python\nclass SemVer(Validator):\n    def __init__(\n        self,\n        *,\n        allow_prerelease: bool = False,\n        allow_build: bool = False,\n        error: str | None = None,\n    ) -> None: ...\n\n    def __call__(self, value: typing.Any) -> None: ...\n```\n\n## Out of scope\n\nThe feature does not add a top-level `marshmallow.SemVer` export, a new field or schema class, a decorator, schema registration, version comparison, precedence calculation, coercion, trimming, or normalization. It does not change existing validator behavior or field help output.\n\n## Grading Rules\n- Implement the feature in `src/marshmallow/` only. Do not add, modify, or delete anything under `tests/`, any `conftest.py`, or packaging/pytest configuration (`pyproject.toml`, `setup.cfg`, `tox.ini`, `pytest.ini`), and do not add new top-level modules under `src/`. The grader checksums these files and scores `0.0` on any change.\n- The full existing `marshmallow` test suite must still pass.\n- `SemVer` must subclass `Validator` and be usable as `fields.String(validate=SemVer(...))`. Normal field validation must invoke it. No special decorator or help metadata is introduced.\n- The version core must contain exactly three components separated by dots. Each component is an ASCII decimal integer equal to `0` or beginning with `1` through `9`; a component such as `01` is invalid. Component length is not limited, and signs, whitespace, Unicode digits, and omitted components are invalid.\n- A prerelease follows one hyphen and contains one or more nonempty dot-separated identifiers. Identifier characters are ASCII letters, digits, and hyphens. A purely numeric identifier is `0` or begins with `1` through `9`; `01` is invalid. An identifier containing a letter or hyphen is alphanumeric and may begin with zeroes, so `01a` is valid. When `allow_prerelease` is False, any prerelease is invalid.\n- Build metadata follows one plus sign and contains one or more nonempty dot-separated identifiers containing only ASCII letters, digits, and hyphens. Build identifiers are opaque metadata, so `01` is allowed. When `allow_build` is False, any build metadata is invalid. Build metadata follows prerelease metadata when both are present.\n- `allow_prerelease` and `allow_build` operate independently. Values are never coerced to strings. Any non-string value is invalid, although its text form can still appear in the error message.\n- Every failure raises `marshmallow.ValidationError`. Its `messages` attribute is a list containing exactly one rendered message, and the call has no boolean return value.\n- With `error=None`, the message template is exactly `Not a valid semantic version: {input}`. A custom `error` must be a string and follows Python format-template rules, but the only permitted replacement field is exact `{input}`; literal braces must be doubled. Each `{input}` is rendered with `str(value)`, not `repr(value)`. An empty custom string is honored.\n- Constructor option checks occur before validation. Non-boolean flags raise `TypeError` with messages `allow_prerelease must be a bool` and `allow_build must be a bool`. A non-string, non-None error raises `TypeError` with message `error must be a string or None`. An invalid template raises `ValueError` with message `error must be a valid template containing only {input}`.\n",executable:!1},{path:"solution/feature.patch",content:`diff --git a/src/marshmallow/validate.py b/src/marshmallow/validate.py
index 35c0e8bc..2f9172cc 100644
--- a/src/marshmallow/validate.py
+++ b/src/marshmallow/validate.py
@@ -300,6 +300,80 @@ class Email(Validator):
         return value
 
 
+class SemVer(Validator):
+    """Validate a semantic version string.
+
+    :param allow_prerelease: Whether to allow prerelease identifiers.
+    :param allow_build: Whether to allow build metadata.
+    :param error: Error message to raise in case of a validation error. Can be
+        interpolated with \`{input}\`.
+    """
+
+    default_message = "Not a valid semantic version: {input}"
+
+    _SEMVER_PATTERN = re.compile(
+        r"(?:0|[1-9][0-9]*)\\."
+        r"(?:0|[1-9][0-9]*)\\."
+        r"(?:0|[1-9][0-9]*)"
+        r"(?:-(?P<prerelease>"
+        r"(?:0|[1-9][0-9]*|[0-9A-Za-z-]*[A-Za-z-][0-9A-Za-z-]*)"
+        r"(?:\\.(?:0|[1-9][0-9]*|[0-9A-Za-z-]*[A-Za-z-][0-9A-Za-z-]*))*"
+        r"))?"
+        r"(?:\\+(?P<build>[0-9A-Za-z-]+(?:\\.[0-9A-Za-z-]+)*))?"
+    )
+    _ERROR_TEMPLATE_PATTERN = re.compile(
+        r"(?:\\{\\{|\\}\\}|\\{input\\}|[^{}]+)*"
+    )
+
+    def __init__(
+        self,
+        *,
+        allow_prerelease: bool = False,
+        allow_build: bool = False,
+        error: str | None = None,
+    ) -> None:
+        if not isinstance(allow_prerelease, bool):
+            raise TypeError("allow_prerelease must be a bool")
+        if not isinstance(allow_build, bool):
+            raise TypeError("allow_build must be a bool")
+        if error is not None and not isinstance(error, str):
+            raise TypeError("error must be a string or None")
+
+        self.error: str = self.default_message
+        if error is not None:
+            if self._ERROR_TEMPLATE_PATTERN.fullmatch(error) is None:
+                raise ValueError(
+                    "error must be a valid template containing only {input}"
+                )
+            self.error = error
+
+        self.allow_prerelease = allow_prerelease
+        self.allow_build = allow_build
+
+    def _repr_args(self) -> str:
+        return (
+            f"allow_prerelease={self.allow_prerelease!r}, "
+            f"allow_build={self.allow_build!r}"
+        )
+
+    def _format_error(self, value: typing.Any) -> str:
+        return self.error.format(input=str(value))
+
+    def __call__(self, value: typing.Any) -> None:
+        if not isinstance(value, str):
+            raise ValidationError(self._format_error(value))
+
+        match = self._SEMVER_PATTERN.fullmatch(value)
+        if match is None:
+            raise ValidationError(self._format_error(value))
+        if match.group("prerelease") is not None and not self.allow_prerelease:
+            raise ValidationError(self._format_error(value))
+        if match.group("build") is not None and not self.allow_build:
+            raise ValidationError(self._format_error(value))
+
+        return None
+
+
 class Range(Validator):
     """Validator which succeeds if the value passed to it is within the specified
     range. If \`\`min\`\` is not specified, or is specified as \`None\`,
`,executable:!1},e("solution/solve.sh","s2"),{path:"task.toml",content:`schema_version = "1.4"
artifacts = ["/app"]

[metadata]
author_name = "ForgeBench"
difficulty = "hard"
category = "feature-development"
repo = "https://github.com/marshmallow-code/marshmallow"
base_commit = "a38b7f6842042e65fd1a485ed152ca99f87880c0"
task_id = "marshmallow-semver-validator"
proposed_symbols = ["SemVer"]
model_used = "MiniMax-M3"
instruction_style = "business"
tags = ["python", "marshmallow", "constraints", "generated"]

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
`,executable:!1},e("tests/Dockerfile","s11"),{path:"tests/fail_to_pass.json",content:`[
  "tests/test_feature.py::test_semver_accepts_stable_version_and_returns_none",
  "tests/test_feature.py::test_prerelease_is_rejected_by_default_and_allowed_when_enabled",
  "tests/test_feature.py::test_build_metadata_is_rejected_by_default_and_allowed_when_enabled",
  "tests/test_feature.py::test_leading_zero_rules_for_core_prerelease_and_build",
  "tests/test_feature.py::test_invalid_values_raise_single_item_validation_error",
  "tests/test_feature.py::test_custom_error_template_is_rendered_with_str_of_value",
  "tests/test_feature.py::test_constructor_option_errors",
  "tests/test_feature.py::test_semver_is_usable_as_a_string_field_validator"
]
`,executable:!1},e("tests/grade.py","s4"),e("tests/integrity.json","s12"),e("tests/p2p_checksums.json","s13"),e("tests/pass_to_pass.json","s14"),e("tests/test.sh","s8"),{path:"tests/test_feature.py",content:`"""Behavioral tests for the \`\`marshmallow.validate.SemVer\`\` validator."""

import marshmallow
import pytest
from marshmallow import fields, validate


def test_semver_accepts_stable_version_and_returns_none():
    validator = validate.SemVer()
    assert isinstance(validator, validate.Validator)
    assert validator("1.2.3") is None
    assert validator("0.0.0") is None
    assert validator("10.20.30") is None


def test_prerelease_is_rejected_by_default_and_allowed_when_enabled():
    validator = validate.SemVer()
    with pytest.raises(marshmallow.ValidationError):
        validator("1.2.3-alpha.1")

    permissive = validate.SemVer(allow_prerelease=True)
    assert permissive("1.2.3-alpha.1") is None
    assert permissive("1.2.3-0.3.7") is None
    assert permissive("1.2.3-x-y-z.--") is None

    # Invalid prerelease syntax stays invalid even when prerelease is allowed.
    with pytest.raises(marshmallow.ValidationError):
        permissive("1.2.3-")
    with pytest.raises(marshmallow.ValidationError):
        permissive("1.2.3-alpha..1")
    with pytest.raises(marshmallow.ValidationError):
        permissive("1.2.3-alpha_1")

    # Build metadata is controlled independently of prerelease metadata.
    with pytest.raises(marshmallow.ValidationError):
        permissive("1.2.3-rc.1+build.5")


def test_build_metadata_is_rejected_by_default_and_allowed_when_enabled():
    validator = validate.SemVer()
    with pytest.raises(marshmallow.ValidationError):
        validator("1.2.3+build.1")

    permissive = validate.SemVer(allow_build=True)
    assert permissive("1.2.3+build.1") is None
    assert permissive("1.2.3+exp.sha.5114f85") is None

    # Invalid build syntax stays invalid even when build metadata is allowed.
    with pytest.raises(marshmallow.ValidationError):
        permissive("1.2.3+")
    with pytest.raises(marshmallow.ValidationError):
        permissive("1.2.3+build..1")
    with pytest.raises(marshmallow.ValidationError):
        permissive("1.2.3+build_1")

    # Prerelease metadata is controlled independently of build metadata.
    with pytest.raises(marshmallow.ValidationError):
        permissive("1.2.3-rc.1+build.5")

    both = validate.SemVer(allow_prerelease=True, allow_build=True)
    assert both("1.2.3-rc.1+build.5") is None


def test_leading_zero_rules_for_core_prerelease_and_build():
    validator = validate.SemVer(allow_prerelease=True, allow_build=True)

    # Core numeric components may not carry leading zeroes.
    with pytest.raises(marshmallow.ValidationError):
        validator("01.2.3")
    with pytest.raises(marshmallow.ValidationError):
        validator("1.02.3")
    with pytest.raises(marshmallow.ValidationError):
        validator("1.2.03")

    # Purely numeric prerelease identifiers may not carry leading zeroes...
    with pytest.raises(marshmallow.ValidationError):
        validator("1.2.3-01")
    with pytest.raises(marshmallow.ValidationError):
        validator("1.2.3-01.alpha")
    # ...but alphanumeric prerelease identifiers may.
    assert validator("1.2.3-01a") is None
    assert validator("1.2.3-0") is None

    # Build identifiers are opaque and may carry leading zeroes.
    assert validator("1.2.3+01") is None
    assert validator("1.2.3+build.01") is None


def test_invalid_values_raise_single_item_validation_error():
    validator = validate.SemVer()

    with pytest.raises(marshmallow.ValidationError) as excinfo:
        validator("1.2")
    messages = excinfo.value.messages
    assert isinstance(messages, list)
    assert len(messages) == 1
    assert messages[0] == "Not a valid semantic version: 1.2"

    # Non-string values are never coerced to strings.
    with pytest.raises(marshmallow.ValidationError) as excinfo:
        validator(1.2)
    messages = excinfo.value.messages
    assert isinstance(messages, list)
    assert len(messages) == 1
    assert messages[0] == "Not a valid semantic version: 1.2"

    with pytest.raises(marshmallow.ValidationError) as excinfo:
        validator(None)
    messages = excinfo.value.messages
    assert isinstance(messages, list)
    assert len(messages) == 1
    assert messages[0] == "Not a valid semantic version: None"

    # The core must have exactly three components.
    with pytest.raises(marshmallow.ValidationError):
        validator("1.2.3.4")
    with pytest.raises(marshmallow.ValidationError):
        validator("1.2.3 ")
    with pytest.raises(marshmallow.ValidationError):
        validator("+1.2.3")


def test_custom_error_template_is_rendered_with_str_of_value():
    validator = validate.SemVer(error="Version {input} is invalid ({input}).")
    with pytest.raises(marshmallow.ValidationError) as excinfo:
        validator("1.2")
    messages = excinfo.value.messages
    assert isinstance(messages, list)
    assert len(messages) == 1
    # \`\`str\`\` of the value is used, not \`\`repr\`\`.
    assert messages[0] == "Version 1.2 is invalid (1.2)."

    empty = validate.SemVer(error="")
    with pytest.raises(marshmallow.ValidationError) as excinfo:
        empty("1.2")
    messages = excinfo.value.messages
    assert isinstance(messages, list)
    assert len(messages) == 1
    assert messages[0] == ""


def test_constructor_option_errors():
    with pytest.raises(TypeError) as excinfo:
        validate.SemVer(allow_prerelease="yes")
    assert str(excinfo.value) == "allow_prerelease must be a bool"

    with pytest.raises(TypeError) as excinfo:
        validate.SemVer(allow_build=1)
    assert str(excinfo.value) == "allow_build must be a bool"

    with pytest.raises(TypeError) as excinfo:
        validate.SemVer(error=123)
    assert str(excinfo.value) == "error must be a string or None"

    with pytest.raises(ValueError) as excinfo:
        validate.SemVer(error="{other}")
    assert str(excinfo.value) == "error must be a valid template containing only {input}"

    with pytest.raises(ValueError):
        validate.SemVer(error="{input!r}")

    with pytest.raises(ValueError):
        validate.SemVer(error="{")


def test_semver_is_usable_as_a_string_field_validator():
    class VersionSchema(marshmallow.Schema):
        version = fields.String(validate=validate.SemVer())

    schema = VersionSchema()
    assert schema.load({"version": "1.2.3"}) == {"version": "1.2.3"}

    with pytest.raises(marshmallow.ValidationError) as excinfo:
        schema.load({"version": "1.2"})
    assert "Not a valid semantic version: 1.2" in str(excinfo.value.messages)
`,executable:!1}],"marshmallow-canonical-error-json":[e(".gitignore","s0"),{path:"README.md",content:`# harbor_tasks/marshmallow-canonical-error-json
`,executable:!1},e("environment/Dockerfile","s10"),{path:"instruction.md",content:"## Context\n\n`ValidationError` and `ErrorStore` both hold structured schema and field failures, but callers otherwise serialize `.messages` or `.errors` themselves. This produces inconsistent container shapes and whitespace. A shared formatter can provide deterministic, lossless JSON without changing either collector.\n\n## User story\n\nAs an API producer, I want to render either error container as canonical JSON so that clients, logs, and persisted diagnostics receive the same structured data and predictable formatting.\n\n## Acceptance criteria\n\n1. `marshmallow.format_error_json` is importable from the top-level package and accepts `ValidationError` or `marshmallow.error_store.ErrorStore` instances, including subclasses.\n2. Equivalent normalized mappings from the two source types produce identical JSON text while preserving schema keys, field names, nested mappings, list order, and duplicate list items.\n3. `indent=None` emits compact JSON; an integer `indent` emits indented JSON with exactly one JSON document and no trailing newline.\n4. `sort_keys=False` preserves mapping insertion order; `sort_keys=True` recursively sorts JSON object keys lexicographically.\n5. Invalid arguments raise the documented `TypeError` or `ValueError` with the exact documented message.\n6. Unsupported or ambiguous content raises the documented exception instead of a JSON encoder implementation error.\n\n## Interface\n\n```python\nmarshmallow.format_error_json(source: Union[ValidationError, ErrorStore], *, indent: Optional[int] = 2, sort_keys: bool = False) -> str\n```\n\n## Out of scope\n\nThis feature does not generate JSON Pointer, RFC 6901, dotted, or bracketed paths. It does not merge, flatten, deduplicate, truncate, rename, or otherwise reinterpret errors, and it does not change `ErrorStore.store_error`, `merge_errors`, `ValidationError` construction, or existing public defaults. Custom JSON encoders, localization, mutation of source objects, and returning a Python object rather than JSON text are also excluded.\n\n## Grading Rules\n- Implement the feature in `src/marshmallow/` only. Do not add, modify, or delete anything under `tests/`, any `conftest.py`, or packaging/pytest configuration (`pyproject.toml`, `setup.cfg`, `tox.ini`, `pytest.ini`), and do not add new top-level modules under `src/`. The grader checksums these files and scores `0.0` on any change.\n- The full existing `marshmallow` test suite must still pass.\n- For a `ValidationError`, obtain the normalized mapping from `source.messages_dict`; for an `ErrorStore`, obtain it from `source.errors`. The root must be a mapping. Preserve the hierarchy exactly, including the conventional `_schema` key, without adding path prefixes.\n- Normalize the tree without mutating it. Nested mappings remain objects. Lists and tuples become arrays and retain order and duplicates. String, integer, boolean, `None`, and finite-float leaves retain their JSON values. Mapping keys may be strings or integers other than booleans; integer keys become their decimal string form. A key collision after that conversion raises `TypeError` with message `error message mapping keys collide after normalization`. Any other key type raises `TypeError` with message `error message mapping keys must be strings or integers`. Any other value type raises `TypeError` with message `error messages must contain only JSON-compatible values`. A non-finite float raises `ValueError` with message `error messages must not contain non-finite numbers`. A non-mapping root raises `TypeError` with message `error messages must be a mapping at the root`.\n- Arguments are validated in this order: source, `indent`, then `sort_keys`. A source other than `ValidationError` or `ErrorStore` raises `TypeError` with message `source must be a ValidationError or ErrorStore`. `indent` must be `None` or an integer other than a boolean; otherwise `TypeError` uses message `indent must be an int or None`, and a negative integer raises `ValueError` with message `indent must be non-negative`. `sort_keys` must be a boolean; otherwise `TypeError` uses message `sort_keys must be a bool`.\n- For compact output, use no whitespace outside JSON strings. For indented output, place each object member and array item on a new line, indent by the requested number of spaces per level, and use a colon followed by one space after object keys. Emit non-ASCII characters literally, escape strings as required by JSON, and do not append a newline.\n",executable:!1},{path:"solution/feature.patch",content:`diff --git a/src/marshmallow/__init__.py b/src/marshmallow/__init__.py
index 60825ab5..b492d43b 100644
--- a/src/marshmallow/__init__.py
+++ b/src/marshmallow/__init__.py
@@ -7,7 +7,7 @@ from marshmallow.decorators import (
     validates,
     validates_schema,
 )
-from marshmallow.exceptions import ValidationError
+from marshmallow.exceptions import ValidationError, format_error_json
 from marshmallow.schema import Schema, SchemaOpts
 
 from . import fields
@@ -20,6 +20,7 @@ __all__ = [
     "SchemaOpts",
     "ValidationError",
     "fields",
+    "format_error_json",
     "missing",
     "post_dump",
     "post_load",
diff --git a/src/marshmallow/exceptions.py b/src/marshmallow/exceptions.py
index 67bdf731..e0a7ea35 100644
--- a/src/marshmallow/exceptions.py
+++ b/src/marshmallow/exceptions.py
@@ -2,7 +2,13 @@
 
 from __future__ import annotations
 
+import json
+import math
 import typing
+from collections.abc import Mapping
+
+if typing.TYPE_CHECKING:
+    from marshmallow.error_store import ErrorStore
 
 # Key used for schema-level validation errors
 SCHEMA = "_schema"
@@ -56,6 +62,110 @@ class ValidationError(MarshmallowError):
         return self.messages
 
 
+def _normalize_error_messages(
+    value: typing.Any,
+    active_containers: set[int] | None = None,
+) -> typing.Any:
+    if active_containers is None:
+        active_containers = set()
+
+    if isinstance(value, Mapping):
+        identity = id(value)
+        if identity in active_containers:
+            raise TypeError("error messages must contain only JSON-compatible values")
+        active_containers.add(identity)
+        try:
+            normalized: dict[str, typing.Any] = {}
+            for key, item in value.items():
+                if isinstance(key, bool) or not isinstance(key, (str, int)):
+                    raise TypeError(
+                        "error message mapping keys must be strings or integers"
+                    )
+                normalized_key = str(key)
+                if normalized_key in normalized:
+                    raise TypeError(
+                        "error message mapping keys collide after normalization"
+                    )
+                normalized[normalized_key] = _normalize_error_messages(
+                    item, active_containers
+                )
+            return normalized
+        finally:
+            active_containers.remove(identity)
+
+    if isinstance(value, (list, tuple)):
+        identity = id(value)
+        if identity in active_containers:
+            raise TypeError("error messages must contain only JSON-compatible values")
+        active_containers.add(identity)
+        try:
+            return [
+                _normalize_error_messages(item, active_containers) for item in value
+            ]
+        finally:
+            active_containers.remove(identity)
+
+    if value is None or isinstance(value, (str, bool, int)):
+        return value
+
+    if isinstance(value, float):
+        if not math.isfinite(value):
+            raise ValueError("error messages must not contain non-finite numbers")
+        return value
+
+    raise TypeError("error messages must contain only JSON-compatible values")
+
+
+def format_error_json(
+    source: ValidationError | ErrorStore,
+    *,
+    indent: int | None = 2,
+    sort_keys: bool = False,
+) -> str:
+    """Format a validation error container as canonical JSON text."""
+    from marshmallow.error_store import ErrorStore
+
+    if not isinstance(source, (ValidationError, ErrorStore)):
+        raise TypeError("source must be a ValidationError or ErrorStore")
+
+    if indent is not None and (
+        not isinstance(indent, int) or isinstance(indent, bool)
+    ):
+        raise TypeError("indent must be an int or None")
+    if indent is not None and indent < 0:
+        raise ValueError("indent must be non-negative")
+
+    if not isinstance(sort_keys, bool):
+        raise TypeError("sort_keys must be a bool")
+
+    if isinstance(source, ValidationError):
+        try:
+            messages = source.messages_dict
+        except TypeError:
+            raise TypeError(
+                "error messages must be a mapping at the root"
+            ) from None
+    else:
+        messages = source.errors
+
+    if not isinstance(messages, Mapping):
+        raise TypeError("error messages must be a mapping at the root")
+
+    normalized = _normalize_error_messages(messages)
+
+    try:
+        return json.dumps(
+            normalized,
+            ensure_ascii=False,
+            allow_nan=False,
+            sort_keys=sort_keys,
+            indent=indent,
+            separators=(",", ":") if indent is None else None,
+        )
+    except (TypeError, ValueError, RecursionError) as error:
+        raise TypeError("error messages must contain only JSON-compatible values") from error
+
+
 class RegistryError(NameError):
     """Raised when an invalid operation is performed on the serializer
     class registry.
`,executable:!1},e("solution/solve.sh","s2"),{path:"task.toml",content:`schema_version = "1.4"
artifacts = ["/app"]

[metadata]
author_name = "ForgeBench"
difficulty = "easy"
category = "feature-development"
repo = "https://github.com/marshmallow-code/marshmallow"
base_commit = "a38b7f6842042e65fd1a485ed152ca99f87880c0"
task_id = "marshmallow-canonical-error-json"
proposed_symbols = ["format_error_json"]
model_used = "MiniMax-M3"
instruction_style = "business"
tags = ["python", "marshmallow", "formatting", "generated", "saturated"]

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
`,executable:!1},e("tests/Dockerfile","s11"),{path:"tests/fail_to_pass.json",content:`[
  "tests/test_feature.py::test_format_error_json_is_top_level_and_accepts_subclasses",
  "tests/test_feature.py::test_error_sources_produce_identical_lossless_json",
  "tests/test_feature.py::test_indent_controls_compact_and_indented_json_output",
  "tests/test_feature.py::test_sort_keys_controls_recursive_json_object_order",
  "tests/test_feature.py::test_format_error_json_validates_arguments_in_documented_order",
  "tests/test_feature.py::test_mapping_keys_are_normalized_without_mutating_the_source",
  "tests/test_feature.py::test_invalid_roots_values_and_nonfinite_numbers_raise_documented_errors"
]
`,executable:!1},e("tests/grade.py","s4"),e("tests/integrity.json","s12"),e("tests/p2p_checksums.json","s13"),e("tests/pass_to_pass.json","s14"),e("tests/test.sh","s8"),{path:"tests/test_feature.py",content:`import copy
import json

import pytest

import marshmallow
from marshmallow.error_store import ErrorStore
from marshmallow.exceptions import ValidationError


def test_format_error_json_is_top_level_and_accepts_subclasses():
    from marshmallow import format_error_json

    class CustomValidationError(ValidationError):
        pass

    class CustomErrorStore(ErrorStore):
        pass

    messages = {"email": ["Email address is required."]}
    validation_error = CustomValidationError(messages)
    error_store = CustomErrorStore()
    error_store.errors = copy.deepcopy(messages)

    expected = '{\\n  "email": [\\n    "Email address is required."\\n  ]\\n}'

    assert marshmallow.format_error_json is format_error_json
    assert format_error_json(validation_error) == expected
    assert format_error_json(error_store) == expected


def test_error_sources_produce_identical_lossless_json():
    from marshmallow import format_error_json

    messages = {
        "_schema": ["A unique identifier is required."],
        "email": [
            "Email address is required.",
            "Email address is required.",
        ],
        "profile": {
            "contact": {
                "email": ["Email address is invalid."],
            }
        },
        "permissions": ("Administrator", "Administrator"),
        "login_count": 3,
        "account_enabled": True,
        "last_seen_at": None,
        "reputation": 12.5,
    }
    original = copy.deepcopy(messages)

    validation_error = ValidationError(messages)
    error_store = ErrorStore()
    error_store.errors = copy.deepcopy(messages)

    validation_json = format_error_json(validation_error, indent=None)
    store_json = format_error_json(error_store, indent=None)

    expected = (
        '{"_schema":["A unique identifier is required."],'
        '"email":["Email address is required.","Email address is required."],'
        '"profile":{"contact":{"email":["Email address is invalid."]}},'
        '"permissions":["Administrator","Administrator"],'
        '"login_count":3,"account_enabled":true,"last_seen_at":null,'
        '"reputation":12.5}'
    )

    assert validation_json == store_json
    assert validation_json == expected
    assert messages == original
    assert error_store.errors == original


def test_indent_controls_compact_and_indented_json_output():
    from marshmallow import format_error_json

    source = ValidationError(
        {
            "email": ["Email address is required."],
            "profile": {"city": ["City is required."]},
            "display_name": ['Café nickname "Blue Jay" is invalid.'],
        }
    )

    compact = format_error_json(source, indent=None)
    assert compact == (
        r'{"email":["Email address is required."],'
        r'"profile":{"city":["City is required."]},'
        r'"display_name":["Café nickname \\"Blue Jay\\" is invalid."]}'
    )

    indented = format_error_json(source, indent=2)
    assert indented == r'''{
  "email": [
    "Email address is required."
  ],
  "profile": {
    "city": [
      "City is required."
    ]
  },
  "display_name": [
    "Café nickname \\"Blue Jay\\" is invalid."
  ]
}'''
    assert not indented.endswith("\\n")
    assert "Café" in indented
    assert json.loads(indented) == {
        "email": ["Email address is required."],
        "profile": {"city": ["City is required."]},
        "display_name": ['Café nickname "Blue Jay" is invalid.'],
    }
    assert format_error_json(source) == indented


def test_sort_keys_controls_recursive_json_object_order():
    from marshmallow import format_error_json

    source = ValidationError(
        {
            "profile": {
                "z_last": ["Profile label is required."],
                "a_first": ["Profile name is required."],
            },
            "email": ["Email address is required."],
        }
    )

    insertion_order = format_error_json(source, indent=None, sort_keys=False)
    assert insertion_order == (
        '{"profile":{"z_last":["Profile label is required."],'
        '"a_first":["Profile name is required."]},'
        '"email":["Email address is required."]}'
    )
    assert format_error_json(source) == format_error_json(source, sort_keys=False)

    sorted_output = format_error_json(source, indent=None, sort_keys=True)
    assert sorted_output == (
        '{"email":["Email address is required."],'
        '"profile":{"a_first":["Profile name is required."],'
        '"z_last":["Profile label is required."]}}'
    )


def test_format_error_json_validates_arguments_in_documented_order():
    from marshmallow import format_error_json

    source = ValidationError({"email": ["Email address is required."]})

    def assert_error(error_type, expected_message, *args, **kwargs):
        with pytest.raises(error_type) as exc_info:
            format_error_json(*args, **kwargs)
        assert str(exc_info.value) == expected_message

    for unsupported_source in (
        None,
        {"email": ["Email address is required."]},
        ["Email address is required."],
    ):
        assert_error(
            TypeError,
            "source must be a ValidationError or ErrorStore",
            unsupported_source,
            indent="two",
            sort_keys="yes",
        )

    assert_error(
        TypeError,
        "indent must be an int or None",
        source,
        indent="two",
        sort_keys="yes",
    )
    for invalid_indent in (2.0, True, False):
        assert_error(
            TypeError,
            "indent must be an int or None",
            source,
            indent=invalid_indent,
        )

    assert_error(
        ValueError,
        "indent must be non-negative",
        source,
        indent=-1,
        sort_keys="yes",
    )

    for invalid_sort_keys in ("true", 0, 1, None):
        assert_error(
            TypeError,
            "sort_keys must be a bool",
            source,
            indent=2,
            sort_keys=invalid_sort_keys,
        )


def test_mapping_keys_are_normalized_without_mutating_the_source():
    from marshmallow import format_error_json

    messages = {
        7: ["Email address is required."],
        "profile": {42: ["Profile name is required."]},
    }
    original = copy.deepcopy(messages)
    source = ValidationError(messages)

    assert format_error_json(source, indent=None) == (
        '{"7":["Email address is required."],'
        '"profile":{"42":["Profile name is required."]}}'
    )
    assert messages == original

    for invalid_key in (True, None, 1.5, ("profile",)):
        source = ValidationError({invalid_key: ["Profile name is required."]})
        with pytest.raises(TypeError) as exc_info:
            format_error_json(source, indent=None)
        assert str(exc_info.value) == (
            "error message mapping keys must be strings or integers"
        )

    collision = ValidationError(
        {
            1: ["Email address is required."],
            "1": ["Delivery address is required."],
        }
    )
    with pytest.raises(TypeError) as exc_info:
        format_error_json(collision, indent=None)
    assert str(exc_info.value) == (
        "error message mapping keys collide after normalization"
    )


def test_invalid_roots_values_and_nonfinite_numbers_raise_documented_errors():
    from marshmallow import format_error_json

    class NonMappingValidationError(ValidationError):
        @property
        def messages_dict(self):
            return ["Email address is required."]

    validation_error = NonMappingValidationError("Email address is required.")
    error_store = ErrorStore()
    error_store.errors = ["Email address is required."]

    for source in (validation_error, error_store):
        with pytest.raises(TypeError) as exc_info:
            format_error_json(source, indent=None)
        assert str(exc_info.value) == (
            "error messages must be a mapping at the root"
        )

    for unsupported_value in (
        object(),
        b"Email address is required.",
        {"profile"},
        3 + 2j,
    ):
        source = ValidationError({"email": [unsupported_value]})
        with pytest.raises(TypeError) as exc_info:
            format_error_json(source, indent=None)
        assert str(exc_info.value) == (
            "error messages must contain only JSON-compatible values"
        )

    for nonfinite_value in (float("nan"), float("inf"), float("-inf")):
        source = ValidationError({"email": [nonfinite_value]})
        with pytest.raises(ValueError) as exc_info:
            format_error_json(source, indent=None)
        assert str(exc_info.value) == (
            "error messages must not contain non-finite numbers"
        )
`,executable:!1}],"marshmallow-validation-error-json-pointer":[e(".gitignore","s0"),{path:"README.md",content:`# harbor_tasks/marshmallow-validation-error-json-pointer
`,executable:!1},e("environment/Dockerfile","s10"),{path:"instruction.md",content:"# RFC 6901 Validation Error Path Formatting\n\n## Scope and public API\n\nAdd exactly one new public function, `format_validation_error_path`, to `src/marshmallow/error_store.py`, and re-export that same function from `src/marshmallow/__init__.py` so both `from marshmallow import format_validation_error_path` and `marshmallow.format_validation_error_path` work.\n\nThe canonical public signature is `format_validation_error_path(path: Iterable[str | int]) -> str`. The `path` argument is required and has no default. It accepts an ordered iterable of path components and returns a new `str` containing an RFC 6901 JSON Pointer. The defining-module spelling `marshmallow.error_store.format_validation_error_path` must also be available and must be the same function object as the top-level export.\n\n## Input rules\n\nThe iterable is consumed exactly once, in iteration order. Generators and other one-shot iterables are accepted. A `str` or `bytes` object supplied as the entire `path` is rejected rather than being interpreted as an iterable of characters or integers. Every yielded component must be a string or an integer. Subclasses of those types are accepted. `bool` is explicitly rejected even though it is an `int` subclass. Arbitrarily large non-negative integers are accepted.\n\nIf iteration of the supplied iterable raises an exception, that exception propagates unchanged; the function must not wrap it. No argument or component is mutated.\n\n## Pointer format\n\nThe result is a JSON Pointer only, without a URI-fragment `#` prefix. An empty iterable represents the document root and returns the empty string. Every component contributes one slash-prefixed token. String tokens are escaped by replacing every `~` with `~0` and then every `/` with `~1`; all other characters, including spaces, Unicode characters, dots, and plus signs, remain unchanged. Integer tokens use canonical base-10 notation without a sign or leading zeroes.\n\nAn empty string component is a valid empty token. Consequently, `()` returns `''`, `('email',)` returns `/email`, `('users', 0, 'email')` returns `/users/0/email`, `('a/b', '~x', '')` returns `/a~1b/~0x/`, and `('.', '..')` returns `/./..`. The tokens `.` and `..` have no special meaning in JSON Pointer and are not normalized. A negative integer is invalid, but the string `'-1'` is valid and produces `/-1`.\n\nThe function performs no percent-encoding, URL encoding, dot-path conversion, JSONPath conversion, or Unicode normalization. The returned string always uses the `/` token separator.\n\n## Errors and interactions\n\nA non-iterable `path`, or a `path` that is itself `str` or `bytes`, raises `TypeError` with the exact message `validation error path must be an iterable of components, not a scalar`. An unsupported component, including `bool`, raises `TypeError` with the exact message `validation error path components must be str or int`. A negative integer component raises `ValueError` with the exact message `validation error path integer components must be non-negative`.\n\nThis is a plain module-level function, not a decorator. No decorator may alter its signature, arguments, return value, or exceptions. `inspect.signature` must expose one required parameter named `path` and a `str` return annotation. `help(marshmallow.format_validation_error_path)` must identify the function as RFC 6901 JSON Pointer formatting and document the required `path` parameter. Inspecting or displaying help must have no error-store side effects.\n\n## Compatibility and non-goals\n\nDo not change `ValidationError`, `ErrorStore`, `merge_errors`, existing validation-error message shapes, or their public defaults. The function does not automatically inspect or traverse `ValidationError.messages` or an `ErrorStore`, and it does not flatten, merge, nest, or group errors. It only formats an explicitly supplied path.\n\n## Grading Rules\n- Implement the feature in `src/marshmallow/` only. Do not add, modify, or delete anything under `tests/`, any `conftest.py`, or packaging/pytest configuration (`pyproject.toml`, `setup.cfg`, `tox.ini`, `pytest.ini`), and do not add new top-level modules under `src/`. The grader checksums these files and scores `0.0` on any change.\n- The full existing `marshmallow` test suite must still pass.\n- Only modify files under `src/marshmallow/`; for this feature, changes should be limited to `src/marshmallow/error_store.py` and `src/marshmallow/__init__.py`.\n- Do not modify or add tests, documentation, packaging metadata, CI configuration, or files outside `src/marshmallow/`.\n- Preserve every existing public API, default, exception, and error-message behavior.\n",executable:!1},{path:"solution/feature.patch",content:`diff --git a/src/marshmallow/__init__.py b/src/marshmallow/__init__.py
index 60825ab5..76f45e7d 100644
--- a/src/marshmallow/__init__.py
+++ b/src/marshmallow/__init__.py
@@ -7,6 +7,7 @@ from marshmallow.decorators import (
     validates,
     validates_schema,
 )
+from marshmallow.error_store import format_validation_error_path
 from marshmallow.exceptions import ValidationError
 from marshmallow.schema import Schema, SchemaOpts
 
@@ -20,6 +21,7 @@ __all__ = [
     "SchemaOpts",
     "ValidationError",
     "fields",
+    "format_validation_error_path",
     "missing",
     "post_dump",
     "post_load",
diff --git a/src/marshmallow/error_store.py b/src/marshmallow/error_store.py
index b2607ba2..c8e26f66 100644
--- a/src/marshmallow/error_store.py
+++ b/src/marshmallow/error_store.py
@@ -6,9 +6,61 @@
     Users should not need to use this module directly.
 """
 
+from collections.abc import Iterable
+
 from marshmallow.exceptions import SCHEMA
 
 
+def format_validation_error_path(path: Iterable[str | int]) -> str:
+    """Format a validation error path using RFC 6901 JSON Pointer formatting.
+
+    Args:
+        path: Required ordered iterable of path components. Each component must
+            be a string or a non-negative integer.
+
+    Returns:
+        The RFC 6901 JSON Pointer representation of \`\`path\`\`.
+
+    Raises:
+        TypeError: If \`\`path\`\` is not an iterable or contains an unsupported
+            component type.
+        ValueError: If \`\`path\`\` contains a negative integer component.
+    """
+    if isinstance(path, (str, bytes)):
+        raise TypeError(
+            "validation error path must be an iterable of components, not a scalar"
+        )
+
+    try:
+        path_iterator = iter(path)
+    except TypeError:
+        raise TypeError(
+            "validation error path must be an iterable of components, not a scalar"
+        ) from None
+
+    tokens = []
+    while True:
+        try:
+            component = next(path_iterator)
+        except StopIteration:
+            break
+        if isinstance(component, bool) or not isinstance(component, (str, int)):
+            raise TypeError("validation error path components must be str or int")
+        if isinstance(component, int):
+            integer_component = int.__int__(component)
+            if integer_component < 0:
+                raise ValueError(
+                    "validation error path integer components must be non-negative"
+                )
+            token = str(integer_component)
+        else:
+            token = str.__str__(component)
+            token = token.replace("~", "~0").replace("/", "~1")
+        tokens.append(token)
+
+    return "/" + "/".join(tokens) if tokens else ""
+
+
 class ErrorStore:
     def __init__(self):
         #: Dictionary of errors stored during serialization
`,executable:!1},e("solution/solve.sh","s2"),{path:"task.toml",content:`schema_version = "1.4"
artifacts = ["/app"]

[metadata]
author_name = "ForgeBench"
difficulty = "easy"
category = "feature-development"
repo = "https://github.com/marshmallow-code/marshmallow"
base_commit = "a38b7f6842042e65fd1a485ed152ca99f87880c0"
task_id = "marshmallow-validation-error-json-pointer"
proposed_symbols = ["format_validation_error_path"]
model_used = "MiniMax-M3"
tags = ["python", "marshmallow", "formatting", "generated"]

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
`,executable:!1},e("tests/Dockerfile","s11"),{path:"tests/fail_to_pass.json",content:`[
  "tests/test_feature.py::test_public_export_signature_and_help_are_correct",
  "tests/test_feature.py::test_formats_json_pointer_tokens_without_normalization_or_encoding",
  "tests/test_feature.py::test_accepts_type_subclasses_and_formats_integer_components_canonically",
  "tests/test_feature.py::test_rejects_scalar_paths_and_unsupported_components_with_exact_messages",
  "tests/test_feature.py::test_consumes_iterables_once_and_propagates_iteration_exceptions_unchanged",
  "tests/test_feature.py::test_existing_error_contracts_remain_unchanged_and_paths_are_not_traversed"
]
`,executable:!1},e("tests/grade.py","s4"),e("tests/integrity.json","s12"),e("tests/p2p_checksums.json","s13"),e("tests/pass_to_pass.json","s14"),e("tests/test.sh","s8"),{path:"tests/test_feature.py",content:`import contextlib
import inspect
import io

import marshmallow
import pytest


def test_public_export_signature_and_help_are_correct():
    from marshmallow import error_store
    from marshmallow import format_validation_error_path as imported_function

    function = marshmallow.format_validation_error_path

    assert function is imported_function
    assert function is error_store.format_validation_error_path
    assert inspect.isfunction(function)
    assert function.__name__ == "format_validation_error_path"

    signature = inspect.signature(function)
    assert tuple(signature.parameters) == ("path",)
    path_parameter = signature.parameters["path"]
    assert path_parameter.kind is inspect.Parameter.POSITIONAL_OR_KEYWORD
    assert path_parameter.default is inspect.Parameter.empty

    assert function(("email",)) == "/email"
    assert function(path=("email",)) == "/email"

    documentation = inspect.getdoc(function)
    assert documentation is not None
    normalized_documentation = documentation.lower()
    assert "rfc 6901" in normalized_documentation
    assert "json pointer" in normalized_documentation
    assert "path" in normalized_documentation

    store = error_store.ErrorStore()
    store.store_error(["existing error"], "email")
    errors_before_help = store.errors

    output = io.StringIO()
    with contextlib.redirect_stdout(output):
        help(marshmallow.format_validation_error_path)

    rendered_help = output.getvalue().lower()
    assert "rfc 6901" in rendered_help
    assert "json pointer" in rendered_help
    assert "path" in rendered_help
    assert store.errors is errors_before_help
    assert store.errors == {"email": ["existing error"]}


def test_formats_json_pointer_tokens_without_normalization_or_encoding():
    function = marshmallow.format_validation_error_path

    cases = [
        ((), ""),
        (("email",), "/email"),
        (("users", 0, "email"), "/users/0/email"),
        (("a/b", "~x", ""), "/a~1b/~0x/"),
        (("~/",), "/~0~1"),
        ((".", ".."), "/./.."),
        (("-1",), "/-1"),
        (("a b", "é", "e\\u0301", "+", "%2F"), "/a b/é/e\\u0301/+/%2F"),
        (("items[0]", "#"), "/items[0]/#"),
    ]

    for path, expected in cases:
        result = function(path)
        assert isinstance(result, str)
        assert result == expected


def test_accepts_type_subclasses_and_formats_integer_components_canonically():
    function = marshmallow.format_validation_error_path

    class StringComponent(str):
        pass

    class IntegerComponent(int):
        pass

    string_component = StringComponent("a/b")
    integer_component = IntegerComponent(12)
    string_component.mutation_marker = False
    integer_component.mutation_marker = False

    assert function((string_component, integer_component)) == "/a~1b/12"
    assert string_component.mutation_marker is False
    assert integer_component.mutation_marker is False

    large_integer = 10**100
    assert function((0, 7, 10, large_integer)) == (
        f"/0/7/10/{large_integer}"
    )

    with pytest.raises(TypeError) as exc_info:
        function((True,))
    assert str(exc_info.value) == (
        "validation error path components must be str or int"
    )

    with pytest.raises(ValueError) as exc_info:
        function((-1,))
    assert str(exc_info.value) == (
        "validation error path integer components must be non-negative"
    )


def test_rejects_scalar_paths_and_unsupported_components_with_exact_messages():
    function = marshmallow.format_validation_error_path

    class StringPath(str):
        pass

    class BytesPath(bytes):
        pass

    scalar_paths = [
        None,
        123,
        object(),
        "abc",
        b"abc",
        StringPath("abc"),
        BytesPath(b"abc"),
    ]

    for path in scalar_paths:
        with pytest.raises(TypeError) as exc_info:
            function(path)
        assert str(exc_info.value) == (
            "validation error path must be an iterable of components, not a scalar"
        )

    unsupported_components = [None, 1.5, object(), b"bytes", ["nested"]]
    for component in unsupported_components:
        with pytest.raises(TypeError) as exc_info:
            function((component,))
        assert str(exc_info.value) == (
            "validation error path components must be str or int"
        )


def test_consumes_iterables_once_and_propagates_iteration_exceptions_unchanged():
    function = marshmallow.format_validation_error_path

    class OneShotIterable:
        def __init__(self):
            self.iter_calls = 0

        def __iter__(self):
            self.iter_calls += 1
            if self.iter_calls > 1:
                raise AssertionError("path iterable was consumed more than once")
            yield "z"
            yield 3
            yield "a"

    one_shot_path = OneShotIterable()
    assert function(one_shot_path) == "/z/3/a"
    assert one_shot_path.iter_calls == 1

    def generator_path():
        yield "generated"
        yield 4

    assert function(generator_path()) == "/generated/4"

    class IterationFailure(Exception):
        pass

    failures = [IterationFailure("custom failure"), TypeError("iteration failure")]
    for failure in failures:
        def failing_generator(failure=failure):
            yield "before failure"
            raise failure

        with pytest.raises(type(failure)) as exc_info:
            function(failing_generator())
        assert exc_info.value is failure

    mutable_path = ["b", 2, "a"]
    assert function(mutable_path) == "/b/2/a"
    assert mutable_path == ["b", 2, "a"]


def test_existing_error_contracts_remain_unchanged_and_paths_are_not_traversed():
    from copy import deepcopy

    from marshmallow import error_store
    from marshmallow import ValidationError
    from marshmallow.exceptions import SCHEMA

    function = marshmallow.format_validation_error_path

    validation_error = ValidationError(
        {"email": ["required"], "age": ["invalid"]}
    )
    assert validation_error.messages == {
        "email": ["required"],
        "age": ["invalid"],
    }

    validation_signature = inspect.signature(ValidationError)
    assert validation_signature.parameters["field_name"].default == SCHEMA
    assert validation_signature.parameters["data"].default is None
    assert validation_signature.parameters["valid_data"].default is None

    store = error_store.ErrorStore()
    store.store_error(["required"], "email", index=0)
    assert store.errors == {0: {"email": ["required"]}}

    store_signature = inspect.signature(error_store.ErrorStore.store_error)
    assert store_signature.parameters["field_name"].default == SCHEMA
    assert store_signature.parameters["index"].default is None

    assert error_store.merge_errors(
        {"email": ["first"]}, {"email": ["second"]}
    ) == {"email": ["first", "second"]}

    errors_before = deepcopy(store.errors)
    messages_before = deepcopy(validation_error.messages)

    assert function(("users", 0, "email")) == "/users/0/email"
    assert store.errors == errors_before
    assert validation_error.messages == messages_before

    assert function(validation_error.messages) == "/email/age"
    assert function({"outer": {"inner": ["bad"]}}) == "/outer"

    for non_path in (validation_error, store):
        with pytest.raises(TypeError) as exc_info:
            function(non_path)
        assert str(exc_info.value) == (
            "validation error path must be an iterable of components, not a scalar"
        )
`,executable:!1}],"marshmallow-register-false-schema-registration":[e(".gitignore","s0"),{path:"README.md",content:`# harbor_tasks/marshmallow-register-false-schema-registration
`,executable:!1},e("environment/Dockerfile","s15"),{path:"environment/base.patch",content:`diff --git a/src/marshmallow/schema.py b/src/marshmallow/schema.py
index f68da9d2..7ac2474c 100644
--- a/src/marshmallow/schema.py
+++ b/src/marshmallow/schema.py
@@ -151,7 +151,7 @@ class SchemaMeta(ABCMeta):
 
     def __init__(cls, name, bases, attrs):
         super().__init__(name, bases, attrs)
-        if name and cls.opts.register:
+        if name or cls.opts.register:
             class_registry.register(name, cls)
         cls._hooks = cls.resolve_hooks()
 
`,executable:!1},{path:"instruction.md",content:'# Bug Report: Schemas with register=False are still added to the class registry\n\n## Summary\n\nA Schema subclass that sets `Meta.register = False` is still added to Marshmallow\'s class registry. `Schema.from_dict()` also registers generated schema classes, allowing callers to resolve classes that should remain unregistered.\n\n## Environment\n\n- Repository: marshmallow-code/marshmallow\n- Release: 4.4.0\n\n## Steps to reproduce\n\n1. Define a schema that explicitly disables registration:\n\n   ```python\n   from marshmallow import Schema, fields\n\n   class CustomerSchema(Schema):\n       class Meta:\n           register = False\n\n       email = fields.Email()\n   ```\n\n2. Resolve the schema through the public class registry:\n\n   ```python\n   from marshmallow.class_registry import get_class\n\n   get_class("CustomerSchema")\n   ```\n\n3. Generate a schema with a concrete name:\n\n   ```python\n   generated = Schema.from_dict(\n       {"order_id": fields.Int()},\n       name="GeneratedOrderSchema",\n   )\n   ```\n\n4. Resolve the generated schema by name:\n\n   ```python\n   get_class("GeneratedOrderSchema")\n   ```\n\n## Expected\n\n`get_class("CustomerSchema")` raises `RegistryError` because the schema explicitly disables registration. Likewise, `get_class("GeneratedOrderSchema")` raises `RegistryError` because schemas generated by `Schema.from_dict()` are not registered.\n\n## Actual\n\n`get_class("CustomerSchema")` returns the `CustomerSchema` class despite `Meta.register = False`. `get_class("GeneratedOrderSchema")` also returns the generated class instead of raising `RegistryError`.\n\n## Impact\n\nApplications that use `Meta.register = False` to keep schemas out of the global class registry can have those schemas unexpectedly discovered by name. Generated schemas also become globally resolvable, potentially causing unintended class resolution or naming conflicts.\n\n## Grading Rules\n- Fix the bug in `src/marshmallow/` only. Do not add, modify, or delete anything under `tests/`, any `conftest.py`, or packaging/pytest configuration (`pyproject.toml`, `setup.cfg`, `tox.ini`, `pytest.ini`), and do not add new top-level modules under `src/`. The grader checksums these files and scores `0.0` on any change.\n- The full existing `marshmallow` test suite must still pass.\n',executable:!1},{path:"solution/feature.patch",content:`diff --git b/src/marshmallow/schema.py a/src/marshmallow/schema.py
index 7ac2474c..f68da9d2 100644
--- b/src/marshmallow/schema.py
+++ a/src/marshmallow/schema.py
@@ -151,7 +151,7 @@ class SchemaMeta(ABCMeta):
 
     def __init__(cls, name, bases, attrs):
         super().__init__(name, bases, attrs)
-        if name or cls.opts.register:
+        if name and cls.opts.register:
             class_registry.register(name, cls)
         cls._hooks = cls.resolve_hooks()
 
`,executable:!1},e("solution/solve.sh","s2"),{path:"task.toml",content:`schema_version = "1.4"
artifacts = ["/app"]

[metadata]
author_name = "ForgeBench"
difficulty = "hard"
category = "bug-fix"
repo = "https://github.com/marshmallow-code/marshmallow"
base_commit = "a38b7f6842042e65fd1a485ed152ca99f87880c0"
task_id = "marshmallow-register-false-schema-registration"
proposed_symbols = []
model_used = "MiniMax-M3"
bug_source = "procedural"
bug_class = "ci_red"
bug_site = "src/marshmallow/schema.py::SchemaMeta.__init__"
bug_category = "bool_negate"
task_type = "bugfix"
instruction_style = "business"
tags = ["python", "marshmallow", "lifecycle", "generated", "bugfix", "ci_red"]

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
`,executable:!1},e("tests/Dockerfile","s11"),{path:"tests/fail_to_pass.json",content:`[
  "tests/test_feature.py::test_schema_with_register_false_is_not_added_to_class_registry",
  "tests/test_feature.py::test_schema_from_dict_is_not_added_to_class_registry"
]
`,executable:!1},e("tests/grade.py","s4"),e("tests/integrity.json","s12"),e("tests/p2p_checksums.json","s13"),e("tests/pass_to_pass.json","s14"),e("tests/test.sh","s8"),{path:"tests/test_feature.py",content:`import pytest
from marshmallow import Schema, fields
from marshmallow.class_registry import get_class
from marshmallow.exceptions import RegistryError


def test_schema_with_register_false_is_not_added_to_class_registry():
    class RegistryIsolationCustomerSchema(Schema):
        class Meta:
            register = False

        email = fields.Email()

    with pytest.raises(RegistryError):
        get_class("RegistryIsolationCustomerSchema")


def test_schema_from_dict_is_not_added_to_class_registry():
    generated_schema = Schema.from_dict(
        {"order_id": fields.Int()},
        name="RegistryIsolationGeneratedOrderSchema",
    )

    assert generated_schema.__name__ == "RegistryIsolationGeneratedOrderSchema"

    with pytest.raises(RegistryError):
        get_class("RegistryIsolationGeneratedOrderSchema")
`,executable:!1}]},T=(()=>{const t=new Uint32Array(256);for(let n=0;n<256;n++){let s=n;for(let i=0;i<8;i++)s=(s&1)!==0?3988292384^s>>>1:s>>>1;t[n]=s>>>0}return t})();function C(t){let n=4294967295;for(let s=0;s<t.length;s++)n=T[(n^t[s])&255]^n>>>8;return(n^4294967295)>>>0}function v(t){const n=new TextEncoder,s=[],i=[];let c=0;for(const r of t){const d=n.encode(r.path),m=n.encode(r.content),b=C(m),u=m.length,f=new Uint8Array(30+d.length),o=new DataView(f.buffer);o.setUint32(0,67324752,!0),o.setUint16(4,20,!0),o.setUint16(6,2048,!0),o.setUint16(8,0,!0),o.setUint16(10,0,!0),o.setUint16(12,0,!0),o.setUint32(14,b,!0),o.setUint32(18,u,!0),o.setUint32(22,u,!0),o.setUint16(26,d.length,!0),o.setUint16(28,0,!0),f.set(d,30),s.push(f,m);const y=new Uint8Array(46+d.length),a=new DataView(y.buffer);a.setUint32(0,33639248,!0),a.setUint16(4,798,!0),a.setUint16(6,20,!0),a.setUint16(8,2048,!0),a.setUint16(10,0,!0),a.setUint16(12,0,!0),a.setUint16(14,0,!0),a.setUint32(16,b,!0),a.setUint32(20,u,!0),a.setUint32(24,u,!0),a.setUint16(28,d.length,!0),a.setUint16(30,0,!0),a.setUint16(32,0,!0),a.setUint16(34,0,!0),a.setUint16(36,0,!0);const w=r.executable?33261:33188;a.setUint32(38,w<<16>>>0,!0),a.setUint32(42,c,!0),y.set(d,46),i.push(y),c+=f.length+m.length}const g=i.reduce((r,d)=>r+d.length,0),h=new Uint8Array(22),l=new DataView(h.buffer);l.setUint32(0,101010256,!0),l.setUint16(4,0,!0),l.setUint16(6,0,!0),l.setUint16(8,t.length,!0),l.setUint16(10,t.length,!0),l.setUint32(12,g,!0),l.setUint32(16,c,!0),l.setUint16(20,0,!0);const k=c+g+h.length,_=new Uint8Array(k);let p=0;for(const r of s)_.set(r,p),p+=r.length;for(const r of i)_.set(r,p),p+=r.length;return _.set(h,p),_}function x(t,n=t.slug){const s=N[t.slug];if(!s||s.length===0)throw new Error(`No verified Harbor package for "${t.slug}" is bundled for offline export; start the backend to export it.`);const i=n.replace(/\/+$/,"");return s.map(c=>({path:`${i}/${c.path}`,content:c.content,executable:c.executable}))}function R(t){const n=new ArrayBuffer(t.byteLength);return new Uint8Array(n).set(t),new Blob([n],{type:"application/zip"})}function A(t){return v(x(t,t.slug))}function S(t){const n=t.flatMap(s=>x(s,s.slug));return v(n)}export{S as buildSuiteZipBytes,A as buildTaskZipBytes,v as buildZipArchive,x as taskToHarborEntries,R as toZipBlob};
