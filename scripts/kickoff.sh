#!/usr/bin/env bash
# Idempotent Hour-0 hackathon kickoff bootstrapper.
# Safe to run multiple times: never overwrites existing SPEC.md, GOALS.md, or README.md.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

echo "==> [1/5] Cleaning Windows download metadata (*:Zone.Identifier)..."
find . -name '*:Zone.Identifier' -delete 2>/dev/null || true

echo "==> [2/5] Setting executable permissions on scripts & hooks..."
chmod +x scripts/*.sh .githooks/pre-commit
[ -d .claude/hooks ] && chmod +x .claude/hooks/*.sh 2>/dev/null || true
[ -d .agents/hooks ] && chmod +x .agents/hooks/*.sh 2>/dev/null || true

echo "==> [3/5] Initializing git repository & enabling .githooks/pre-commit..."
if ! git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  git init -b main
fi
git config core.hooksPath .githooks

echo "==> [4/5] Materializing working docs from templates (skipping existing files)..."
copy_if_missing() {
  if [ ! -f "$2" ]; then
    cp "$1" "$2"
    echo "    Created $2"
  else
    echo "    Kept existing $2"
  fi
}
copy_if_missing docs/SPEC-TEMPLATE.md docs/SPEC.md
copy_if_missing docs/GOALS-TEMPLATE.md docs/GOALS.md
copy_if_missing docs/README-TEMPLATE.md README.md

echo "==> [5/5] Running harness gate self-test..."
if [ "${KICKOFF_SKIP_SELFTEST:-0}" != "1" ]; then
  bash scripts/test-gate.sh
fi

cat <<'EOF'

==> KICKOFF READY
Next steps:
  1. Commit the clean harness before writing any product code:
       git add -A && git commit -m "Import agent harness (no product code)"
  2. In Antigravity (Gemini Ultra 5x):
       Run /ideation-strategist (H0-H1), then /grill-me to draft docs/SPEC.md + 120s storyboard.
  3. In Claude Code (Claude Pro — Opus for architect/judging, Sonnet for everything else):
       Run /hooks and /usage, then invoke `architect` (Opus) once to review & freeze docs/SPEC.md + docs/GOALS.md.
EOF
