#!/usr/bin/env bash
# Run one Harbor agent on one task in Docker and require an exact reward.
# Used by .github/workflows/harbor.yml (and runnable locally):
#   bash scripts/harbor_ci_check.sh harbor_tasks/<slug> nop 0.0
#   bash scripts/harbor_ci_check.sh harbor_tasks/<slug> oracle 1.0
set -euo pipefail

TASK="${1:?task dir}"
AGENT="${2:?agent (nop|oracle)}"
EXPECTED="${3:?expected reward}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
HARBOR="${HARBOR:-$(command -v harbor || echo "$ROOT/.venv/bin/harbor")}"
OUT="${HARBOR_CI_OUT:-$(mktemp -d)}/$(basename "$TASK")-$AGENT"

"$HARBOR" run -p "$TASK" -a "$AGENT" -k 1 -o "$OUT" -y || true
reward_file="$(find "$OUT" -name reward.txt 2>/dev/null | head -1)"
reward="$(cat "$reward_file" 2>/dev/null || echo missing)"
if python3 -c "import sys; sys.exit(0 if float(sys.argv[1]) == float(sys.argv[2]) else 1)" "$reward" "$EXPECTED" 2>/dev/null; then
  echo "PASS  $(basename "$TASK") -a $AGENT -> reward=$reward (expected $EXPECTED)"
else
  echo "FAIL  $(basename "$TASK") -a $AGENT -> reward=$reward (expected $EXPECTED)"
  find "$OUT" -name '*.log' -o -name 'test-stdout.txt' 2>/dev/null | head -5 | xargs -r tail -n 40
  exit 1
fi
