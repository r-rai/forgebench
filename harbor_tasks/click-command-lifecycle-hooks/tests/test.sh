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
    m = re.search(r"(\d+)\s+passed", p2p_proc.stdout)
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

(logs_dir / "reward.txt").write_text(f"{reward}\n")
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
    + "\n"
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
