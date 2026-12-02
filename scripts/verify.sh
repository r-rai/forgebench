#!/usr/bin/env bash
# Universal 0-token verification gate: Antigravity Stop hook, Claude Stop hook, git pre-commit, CI.
#   bash scripts/verify.sh                  full gate (milestones, freeze, CI)
#   VERIFY_FAST=1 bash scripts/verify.sh    skips production builds (Stop hooks + pre-commit)
#   VERIFY_SUBMIT=1 bash scripts/verify.sh  full gate + pre-submit README/asset/bracket checks (H44)
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
PATTERNS="scripts/secret-patterns.txt"
FAST="${VERIFY_FAST:-0}"
SUBMIT="${VERIFY_SUBMIT:-0}"
[ "$SUBMIT" = "1" ] && FAST="0"
TOTAL_STEPS=3
[ "$SUBMIT" = "1" ] && TOTAL_STEPS=4

SKIP_DIRS=(node_modules .git .next .nuxt .svelte-kit dist build out .venv venv __pycache__ .turbo coverage .cache)
EXCLUDES=()
for d in "${SKIP_DIRS[@]}"; do EXCLUDES+=("--exclude-dir=$d"); done

# ---------------------------------------------------------------- 1. secrets
echo "==> [1/$TOTAL_STEPS] Scanning for hardcoded secrets..."
if [ ! -f "$PATTERNS" ]; then
  echo "ERROR: $PATTERNS is missing; restore it from the kit." >&2
  exit 1
fi
set +e
if git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  # Tracked files plus untracked files that are not gitignored.
  git grep -nIE --untracked -f "$PATTERNS" -- . ":!$PATTERNS" >&2
else
  grep -rnIE "${EXCLUDES[@]}" --exclude='.env' --exclude='.env.*' --exclude="$(basename "$PATTERNS")" \
    -f "$PATTERNS" . >&2
fi
rc=$?
set -e
if [ "$rc" -eq 0 ]; then
  echo "ERROR: Potential hardcoded secret found (see above). Move it to .env and ensure .env is in .gitignore." >&2
  exit 1
elif [ "$rc" -gt 1 ]; then
  echo "ERROR: Secret scan itself failed (exit $rc)." >&2
  exit 1
fi

# ---------------------------------------------------------------- 2. placeholders
echo "==> [2/$TOTAL_STEPS] Checking placeholder strings in app source..."
DIRS=()
for d in src app frontend backend api lib server components pages seed; do
  [ -d "$d" ] && DIRS+=("$d")
done
if [ "${#DIRS[@]}" -gt 0 ]; then
  set +e
  grep -rnIEi "${EXCLUDES[@]}" \
    "([\"'\`](asdf|foo|test123|changeme|your_api_key|your-api-key|insert_key_here)[\"'\`]|lorem ipsum|(john|jane)[[:space:]]+doe|user@example\.com|todo:[[:space:]]*implement)" \
    "${DIRS[@]}" >&2
  rc=$?
  set -e
  if [ "$rc" -eq 0 ]; then
    echo "ERROR: Placeholder demo data detected. Replace with realistic fixtures from seed/demo-data.json." >&2
    exit 1
  elif [ "$rc" -gt 1 ]; then
    echo "ERROR: Placeholder scan itself failed (exit $rc)." >&2
    exit 1
  fi
fi

# ---------------------------------------------------------------- 3. stack checks
echo "==> [3/$TOTAL_STEPS] Running stack typecheck / build / smoke tests (fast=$FAST)..."
has_script() {
  if command -v node >/dev/null 2>&1; then
    (cd "$1" && node -e 'const s=(require("./package.json").scripts||{});process.exit(s[process.argv[1]]?0:1)' "$2")
  else
    python3 -c 'import json,sys;sys.exit(0 if json.load(open(sys.argv[1])).get("scripts",{}).get(sys.argv[2]) else 1)' "$1/package.json" "$2"
  fi
}

run_node_script() {
  local dir="$1" script="$2"
  if [ -f "$dir/pnpm-lock.yaml" ] || { [ "$dir" != "." ] && [ -f "pnpm-lock.yaml" ]; }; then
    if command -v pnpm >/dev/null 2>&1; then (cd "$dir" && pnpm --silent run "$script"); return; fi
  fi
  if [ -f "$dir/bun.lock" ] || [ -f "$dir/bun.lockb" ] || { [ "$dir" != "." ] && { [ -f "bun.lock" ] || [ -f "bun.lockb" ]; }; }; then
    if command -v bun >/dev/null 2>&1; then (cd "$dir" && bun run --silent "$script"); return; fi
  fi
  if [ -f "$dir/yarn.lock" ] || { [ "$dir" != "." ] && [ -f "yarn.lock" ]; }; then
    if command -v yarn >/dev/null 2>&1; then (cd "$dir" && yarn --silent run "$script"); return; fi
  fi
  if command -v npm >/dev/null 2>&1; then
    (cd "$dir" && npm run --silent "$script")
    return
  fi
  echo "ERROR: $dir/package.json exists but no Node package manager (npm/pnpm/bun/yarn) is on PATH." >&2
  exit 1
}

ran=0
for d in . frontend backend; do
  [ -d "$d" ] || continue
  if [ -f "$d/package.json" ]; then
    ran=1
    echo "--- Node project: $d"
    if has_script "$d" typecheck; then run_node_script "$d" typecheck; fi
    if [ "$FAST" != "1" ] && has_script "$d" build; then run_node_script "$d" build; fi
    if has_script "$d" test:smoke; then run_node_script "$d" test:smoke; fi
  fi
  if [ -f "$d/pyproject.toml" ] || [ -f "$d/requirements.txt" ]; then
    ran=1
    echo "--- Python project: $d"
    USE_UV=0
    PY=python3
    if [ -x "$d/.venv/bin/python" ]; then
      PY="$ROOT/$d/.venv/bin/python"
    elif [ -x ".venv/bin/python" ]; then
      PY="$ROOT/.venv/bin/python"
    elif { [ -f "$d/uv.lock" ] || [ -f "uv.lock" ]; } && command -v uv >/dev/null 2>&1; then
      USE_UV=1
    fi

    # Avoid scanning backend/ or frontend/ twice when both root and sub-app have Python manifests.
    PRUNE_SUB=()
    if [ "$d" = "." ]; then
      { [ -f "backend/pyproject.toml" ] || [ -f "backend/requirements.txt" ]; } && PRUNE_SUB+=(-o -path './backend')
      { [ -f "frontend/pyproject.toml" ] || [ -f "frontend/requirements.txt" ]; } && PRUNE_SUB+=(-o -path './frontend')
    fi

    if [ "$USE_UV" = "1" ]; then
      (cd "$d" && uv run python -m compileall -q -x '(node_modules|\.venv|venv|\.git|\.cache|\.claude)/' .)
    else
      "$PY" -m compileall -q -x '(node_modules|\.venv|venv|\.git|\.cache|\.claude)/' "$d"
    fi

    # .cache/ (cloned repos, run artifacts) and .claude/ (agent worktrees) are not project code.
    test_files="$(find "$d" \( -name node_modules -o -name .venv -o -name venv -o -name .git \
      -o -name .cache -o -name .claude "${PRUNE_SUB[@]}" \) -prune -o \
      -type f \( -name 'test_*.py' -o -name '*_test.py' \) -print 2>/dev/null)"
    if [ -n "$test_files" ]; then
      extra=""
      while IFS= read -r f; do
        p="$(dirname "$f")"
        while [ "$p" != "." ] && [ "$(basename "$p")" != "tests" ]; do p="$(dirname "$p")"; done
        if [ "$(basename "$p")" = "tests" ]; then p="$(dirname "$p")"; else p="$(dirname "$f")"; fi
        # De-duplicate: one entry per test root keeps PYTHONPATH under the kernel's arg-size limit.
        case ":$extra:" in
          *":$ROOT/$p:"*) ;;
          *) extra="$extra:$ROOT/$p" ;;
        esac
      done <<<"$test_files"
      set +e
      if [ "$USE_UV" = "1" ]; then
        (cd "$d" && PYTHONPATH="${extra#:}${PYTHONPATH:+:$PYTHONPATH}" uv run pytest -q)
        rc=$?
      else
        if ! "$PY" -m pytest --version >/dev/null 2>&1; then
          echo "ERROR: Python tests exist under $d but pytest is not installed for $PY (pip install pytest)." >&2
          exit 1
        fi
        (cd "$d" && PYTHONPATH="${extra#:}${PYTHONPATH:+:$PYTHONPATH}" "$PY" -m pytest -q)
        rc=$?
      fi
      set -e
      # Exit 5 = no tests collected yet; allowed early in the event.
      if [ "$rc" -ne 0 ] && [ "$rc" -ne 5 ]; then exit "$rc"; fi
    fi
  fi
done
if [ "$ran" -eq 0 ]; then
  echo "No package.json / pyproject.toml / requirements.txt in ., frontend/ or backend/ yet; skipping stack checks."
fi

# ---------------------------------------------------------------- 4. pre-submit check (VERIFY_SUBMIT=1)
if [ "$SUBMIT" = "1" ]; then
  echo "==> [4/4] Running pre-submit submission readiness checks..."
  if [ ! -s "README.md" ]; then
    echo "ERROR: README.md is missing or empty." >&2
    exit 1
  fi
  DOC_TARGETS=("README.md")
  [ -f "docs/DEVPOST-SUBMISSION.md" ] && DOC_TARGETS+=("docs/DEVPOST-SUBMISSION.md")
  set +e
  grep -nIE "(\[(Project Name|URL|YouTube URL|repo URL|Sponsor|TBD|Model used at runtime|Names and roles)\]|<!-- Copied to README\.md at kickoff)" "${DOC_TARGETS[@]}" >&2
  rc=$?
  set -e
  if [ "$rc" -eq 0 ]; then
    echo "ERROR: Unfilled template placeholders remain in ${DOC_TARGETS[*]} (see above)." >&2
    exit 1
  fi
  python3 - <<'PY'
import re, sys, pathlib
readme = pathlib.Path("README.md").read_text(encoding="utf-8")
missing = []
for m in re.finditer(r'!\[[^\]]*\]\(([^)]+)\)', readme):
    target = m.group(1).strip().split()[0]
    if target.startswith(("http://", "https://", "data:")):
        continue
    p = pathlib.Path(target)
    if not p.is_file() or p.stat().st_size == 0:
        missing.append(target)
if missing:
    sys.stderr.write(f"ERROR: README.md references missing or empty local images: {', '.join(missing)}\n")
    sys.exit(1)
PY
fi

echo "==> VERIFY PASSED"
