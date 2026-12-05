#!/usr/bin/env bash
# One-command offline + Docker verification for ForgeBench judges (no API keys required).
# Usage:
#   bash scripts/judge_run.sh          # full run (curated parity + ledger replay + 11 Docker click tasks)
#   bash scripts/judge_run.sh --quick  # offline checks only (skips Docker nop/oracle)
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

QUICK=0
for arg in "$@"; do
  case "$arg" in
    --quick) QUICK=1 ;;
    -h|--help)
      echo "Usage: bash scripts/judge_run.sh [--quick]"
      exit 0
      ;;
    *)
      echo "Unknown argument: $arg" >&2
      exit 2
      ;;
  esac
done

if [ -x "$ROOT/.venv/bin/python" ]; then
  PY="$ROOT/.venv/bin/python"
else
  PY="$(command -v python3)"
fi

TMP_GEN="$(mktemp -d)"
export HARBOR_CI_OUT="$(mktemp -d)"
cleanup() {
  rm -rf "$TMP_GEN" "$HARBOR_CI_OUT"
}
trap cleanup EXIT

START_TS="$(date +%s)"
PASS_COUNT=0
FAIL_COUNT=0
SKIP_COUNT=0
MATRIX_ROWS=()

record_row() {
  local check="$1" status="$2" detail="$3"
  MATRIX_ROWS+=("$check|$status|$detail")
  case "$status" in
    PASS) PASS_COUNT=$((PASS_COUNT + 1)) ;;
    FAIL) FAIL_COUNT=$((FAIL_COUNT + 1)) ;;
    SKIP) SKIP_COUNT=$((SKIP_COUNT + 1)) ;;
  esac
}

echo "==> [1/3] Regenerating 5 curated click tasks offline and diffing against harbor_tasks/..."
if "$PY" -m backend.cli generate --profile click --count 5 --output-dir "$TMP_GEN" >/dev/null 2>&1; then
  gen_dirs=()
  while IFS= read -r d; do
    [ -n "$d" ] && gen_dirs+=("$d")
  done < <(find "$TMP_GEN" -mindepth 1 -maxdepth 1 -type d | sort)

  if [ "${#gen_dirs[@]}" -ne 5 ]; then
    record_row "curated-parity" "FAIL" "expected 5 regenerated dirs, got ${#gen_dirs[@]}"
  else
    diff_fail=0
    for d in "${gen_dirs[@]}"; do
      slug="$(basename "$d")"
      if [ ! -d "$ROOT/harbor_tasks/$slug" ]; then
        echo "FAIL  curated parity: missing harbor_tasks/$slug"
        diff_fail=1
      elif ! diff -rq -x '__pycache__' "$d" "$ROOT/harbor_tasks/$slug" >/dev/null; then
        echo "FAIL  curated parity: diff detected for $slug"
        diff -rq -x '__pycache__' "$d" "$ROOT/harbor_tasks/$slug" || true
        diff_fail=1
      fi
    done
    if [ "$diff_fail" -eq 0 ]; then
      echo "PASS  curated parity: 5/5 byte-identical"
      record_row "curated-parity (5 curated)" "PASS" "diff -rq clean across 5/5 packages"
    else
      record_row "curated-parity (5 curated)" "FAIL" "curated package mismatch"
    fi
  fi
else
  echo "FAIL  curated regeneration command failed"
  record_row "curated-parity (5 curated)" "FAIL" "backend.cli generate failed"
fi

echo "==> [2/3] Replaying recorded live orchestrated run offline (factory-run-request-feature-6.json)..."
REPLAY_LEDGER="seed/evidence/factory-run-request-feature-6.json"
if replay_out="$("$PY" -m backend.cli request --simulate --ledger "$REPLAY_LEDGER" 2>&1)"; then
  echo "$replay_out"
  if echo "$replay_out" | grep -q "gates=pass" && echo "$replay_out" | grep -q "rule=P7"; then
    record_row "ledger-replay (request-6)" "PASS" "$replay_out"
  else
    record_row "ledger-replay (request-6)" "FAIL" "unexpected replay output: $replay_out"
  fi
else
  echo "$replay_out"
  record_row "ledger-replay (request-6)" "FAIL" "simulate command exited non-zero"
fi

echo "==> [3/3] Checking Docker Harbor nop=0.0 & oracle=1.0 on the 11 click feature tasks..."
CLICK_TASKS=()
while IFS= read -r slug; do
  [ -n "$slug" ] && CLICK_TASKS+=("$slug")
done < <("$PY" - <<'PY'
import pathlib, tomllib

harbor_dir = pathlib.Path("harbor_tasks")
for task_dir in sorted(p for p in harbor_dir.iterdir() if p.is_dir() and (p / "task.toml").is_file()):
    meta = tomllib.loads((task_dir / "task.toml").read_text(encoding="utf-8")).get("metadata", {})
    repo = str(meta.get("repo", ""))
    task_type = str(meta.get("task_type") or "feature")
    if "pallets/click" in repo and task_type == "feature":
        print(task_dir.name)
PY
)

if [ "${#CLICK_TASKS[@]}" -lt 11 ]; then
  echo "FAIL  expected >= 11 click feature tasks, found ${#CLICK_TASKS[@]}"
  record_row "click-suite-discovery" "FAIL" "found ${#CLICK_TASKS[@]} tasks (expected >= 11)"
elif [ "$QUICK" -eq 1 ]; then
  echo "SKIP  Docker Harbor nop/oracle checks skipped (--quick) for ${#CLICK_TASKS[@]} click feature tasks"
  record_row "docker-harbor (${#CLICK_TASKS[@]} click)" "SKIP" "skipped via --quick"
else
  for slug in "${CLICK_TASKS[@]}"; do
    if nop_out="$(bash "$ROOT/scripts/harbor_ci_check.sh" "$ROOT/harbor_tasks/$slug" nop 0.0 2>&1)"; then
      echo "$nop_out"
      nop_ok=1
    else
      echo "$nop_out"
      nop_ok=0
    fi

    if ora_out="$(bash "$ROOT/scripts/harbor_ci_check.sh" "$ROOT/harbor_tasks/$slug" oracle 1.0 2>&1)"; then
      echo "$ora_out"
      ora_ok=1
    else
      echo "$ora_out"
      ora_ok=0
    fi

    if [ "$nop_ok" -eq 1 ] && [ "$ora_ok" -eq 1 ]; then
      record_row "docker:$slug" "PASS" "nop=0.0, oracle=1.0"
    else
      record_row "docker:$slug" "FAIL" "nop_ok=$nop_ok oracle_ok=$ora_ok"
    fi
  done
fi

END_TS="$(date +%s)"
ELAPSED=$((END_TS - START_TS))
MINS=$((ELAPSED / 60))
SECS=$((ELAPSED % 60))
if [ "$MINS" -gt 0 ]; then
  WALL="${MINS}m ${SECS}s (${ELAPSED}s)"
else
  WALL="${ELAPSED}s"
fi

echo ""
echo "================================================================================"
echo "ForgeBench Judge Verification Matrix"
echo "================================================================================"
printf "%-50s | %-6s | %s\n" "Check" "Status" "Detail"
printf "%-50s-+-%-6s-+-%s\n" "--------------------------------------------------" "------" "------------------------------"
for row in "${MATRIX_ROWS[@]}"; do
  IFS='|' read -r col_check col_status col_detail <<<"$row"
  printf "%-50s | %-6s | %s\n" "$col_check" "$col_status" "$col_detail"
done
echo "================================================================================"
echo "Summary: PASS=$PASS_COUNT FAIL=$FAIL_COUNT SKIP=$SKIP_COUNT | Wall-clock: $WALL"

if [ "$FAIL_COUNT" -gt 0 ]; then
  exit 1
fi
exit 0
