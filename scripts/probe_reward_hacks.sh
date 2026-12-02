#!/usr/bin/env bash
# Run known reward hacks (agents that implement NOTHING) against a Harbor task in Docker
# and require reward 0.0 for each. Usage: bash scripts/probe_reward_hacks.sh [task_dir]
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
TASK="${1:-$ROOT/harbor_tasks/click-mutex-option-groups}"
HARBOR="${HARBOR:-$ROOT/.venv/bin/harbor}"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
status=0

for hack in "$ROOT"/scripts/reward_hacks/*.sh; do
  name="$(basename "$hack" .sh)"
  pkg="$WORK/$name"
  cp -r "$TASK" "$pkg"
  cp "$hack" "$pkg/solution/solve.sh"
  "$HARBOR" run -p "$pkg" -a oracle -k 1 -o "$WORK/out-$name" --no-delete -y >"$WORK/$name.log" 2>&1 || true
  reward_file="$(find "$WORK/out-$name" -name reward.txt | head -1)"
  reward="$(cat "$reward_file" 2>/dev/null || echo missing)"
  if [ "$reward" = "0.0" ]; then
    echo "PASS  $name -> reward=$reward"
  else
    echo "FAIL  $name -> reward=$reward (expected 0.0)"
    status=1
  fi
done
exit "$status"
