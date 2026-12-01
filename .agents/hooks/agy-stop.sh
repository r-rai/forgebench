#!/usr/bin/env bash
# Deterministic Antigravity Stop hook (0 tokens). Runs VERIFY_FAST=1 before turn completion.
# Skips when continuationActive is true so a single failure never causes an infinite loop.
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
export PROJECT_ROOT="$ROOT"

exec python3 -c '
import json, os, pathlib, re, subprocess, sys

root = pathlib.Path(os.environ["PROJECT_ROOT"])
raw = sys.stdin.read()
try:
    payload = json.loads(raw) if raw.strip() else {}
except json.JSONDecodeError:
    payload = {}

if payload.get("continuationActive") is True:
    print(json.dumps({"decision": "stop"}))
    sys.exit(0)

term_reason = payload.get("terminationReason", "NO_TOOL_CALL")
if term_reason and term_reason != "NO_TOOL_CALL":
    print(json.dumps({"decision": "stop"}))
    sys.exit(0)

has_manifest = any(
    (root / d / m).is_file()
    for d in (".", "frontend", "backend")
    for m in ("package.json", "pyproject.toml", "requirements.txt")
)
if not has_manifest:
    print(json.dumps({"decision": "stop"}))
    sys.exit(0)

verify_script = root / "scripts" / "verify.sh"
if not verify_script.is_file():
    print(json.dumps({
        "decision": "continue",
        "reason": "scripts/verify.sh is missing; restore it from the kit."
    }))
    sys.exit(0)

env = os.environ.copy()
env["VERIFY_FAST"] = "1"
proc = subprocess.run(
    ["bash", str(verify_script)],
    cwd=str(root),
    env=env,
    stdout=subprocess.PIPE,
    stderr=subprocess.STDOUT,
    text=True,
)
if proc.returncode == 0:
    print(json.dumps({"decision": "stop"}))
    sys.exit(0)

clean = re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", proc.stdout or "")
tail = "\n".join(clean.strip().splitlines()[-25:])
reason = (
    "Verification gate failed (VERIFY_FAST=1 bash scripts/verify.sh).\n"
    "Fix issues inside your write lock. If caused by another worker, log it in docs/HANDOFF.md and stop:\n"
    f"{tail}"
)
print(json.dumps({"decision": "continue", "reason": reason}))
'
