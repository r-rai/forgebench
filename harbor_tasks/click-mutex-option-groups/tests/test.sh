#!/usr/bin/env bash
set -uo pipefail

mkdir -p /logs/verifier

APP_DIR="/logs/artifacts/app"
if [ ! -d "$APP_DIR" ]; then
  APP_DIR="/app"
fi
cd "$APP_DIR"

pip install --no-cache-dir --no-deps --no-build-isolation -e "$APP_DIR" >/dev/null 2>&1 || true

python3 - <<'PY'
import json
import os
import pathlib
import subprocess

app_dir = pathlib.Path(os.getcwd())
tests_dir = pathlib.Path("/tests")
logs_dir = pathlib.Path("/logs/verifier")
f2p_nodes = json.loads((tests_dir / "fail_to_pass.json").read_text())
p2p_files = json.loads((tests_dir / "pass_to_pass.json").read_text())

env = os.environ.copy()
env["PYTHONPATH"] = str(app_dir / "src")

# 1. Run regression suite (pass_to_pass)
p2p_proc = subprocess.run(
    ["pytest", "-q", *p2p_files],
    cwd=app_dir,
    env=env,
    capture_output=True,
    text=True,
)
p2p_ok = p2p_proc.returncode == 0

# 2. Run each F2P node individually to compute exact fractional reward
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
reward = 0.0 if not p2p_ok else round(f2p_passed / max(f2p_total, 1), 4)

(logs_dir / "reward.txt").write_text(f"{reward}\n")
(logs_dir / "details.json").write_text(
    json.dumps(
        {
            "reward": reward,
            "p2p_passed": p2p_ok,
            "f2p_passed": f2p_passed,
            "f2p_total": f2p_total,
            "f2p_results": f2p_results,
        },
        indent=2,
    )
    + "\n"
)
print(f"P2P={'PASS' if p2p_ok else 'FAIL'} | F2P={f2p_passed}/{f2p_total} | reward={reward}")
if not p2p_ok:
    print("P2P tail:", p2p_proc.stdout[-500:], p2p_proc.stderr[-300:])
PY
