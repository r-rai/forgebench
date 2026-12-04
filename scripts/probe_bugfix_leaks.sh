#!/usr/bin/env bash
# Docker history & leak probe for bug-fix Harbor packages (TASK-TYPES-PLAN §8.8).
# Asserts inside the built bug-fix container:
#   1. `git log --all --oneline | wc -l` == 1 (history scrubbed to single Initial import)
#   2. Neither /tmp/base.patch nor base.patch exists in container
#   3. Non-trivial removed lines from environment/base.patch are absent from /app
#
# Usage: bash scripts/probe_bugfix_leaks.sh [task_dir ...]
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
WORK="$(mktemp -d)"
IMAGES=()
cleanup() {
  for img in "${IMAGES[@]:-}"; do
    docker rmi -f "$img" >/dev/null 2>&1 || true
  done
  rm -rf "$WORK"
}
trap cleanup EXIT

TARGETS=()
if [ "$#" -gt 0 ]; then
  TARGETS=("$@")
else
  for d in "$ROOT"/harbor_tasks/*; do
    [ -f "$d/environment/base.patch" ] && TARGETS+=("$d")
  done
fi

if [ "${#TARGETS[@]}" -eq 0 ]; then
  echo "No bug-fix tasks with environment/base.patch found; skipping probe."
  exit 0
fi

status=0
for task_dir in "${TARGETS[@]}"; do
  slug="$(basename "$task_dir")"
  patch_file="$task_dir/environment/base.patch"
  if [ ! -f "$patch_file" ] || [ ! -f "$task_dir/environment/Dockerfile" ]; then
    echo "FAIL  $slug -> missing environment/base.patch or environment/Dockerfile"
    status=1
    continue
  fi

  # Extract unique removed lines from base.patch (the clean/fixed lines that must NOT appear in buggy /app)
  removed_file="$WORK/${slug}.removed"
  python3 - "$patch_file" "$removed_file" <<'PY'
import pathlib, sys
patch_text = pathlib.Path(sys.argv[1]).read_text(encoding="utf-8")
added = set()
removed = []
for raw in patch_text.splitlines():
    if raw.startswith("+++") or raw.startswith("---"):
        continue
    if raw.startswith("+"):
        added.add(raw[1:].strip())
    elif raw.startswith("-"):
        line = raw[1:].strip()
        if len(line) >= 12 and not line.startswith("#"):
            removed.append(line)
unique_removed = [ln for ln in dict.fromkeys(removed) if ln not in added]
pathlib.Path(sys.argv[2]).write_text("\n".join(unique_removed) + ("\n" if unique_removed else ""), encoding="utf-8")
PY

  img="forgebench-bugfix-probe-${slug}:tmp"
  IMAGES+=("$img")
  if ! docker build -q -t "$img" "$task_dir/environment" >"$WORK/${slug}.build.log" 2>&1; then
    echo "FAIL  $slug -> docker build failed (see $WORK/${slug}.build.log)"
    status=1
    continue
  fi

  commit_count="$(docker run --rm "$img" sh -c 'cd /app && git log --all --oneline | wc -l' | tr -d '[:space:]')"
  if [ "$commit_count" != "1" ]; then
    echo "FAIL  $slug -> expected 1 git commit in /app, got $commit_count"
    status=1
    continue
  fi

  patch_present="$(docker run --rm "$img" sh -c 'test -e /tmp/base.patch -o -e /app/base.patch && echo yes || echo no')"
  if [ "$patch_present" != "no" ]; then
    echo "FAIL  $slug -> base.patch leaked into container filesystem"
    status=1
    continue
  fi

  leak_found=0
  if [ -s "$removed_file" ]; then
    needles_b64="$(base64 -w0 "$removed_file" 2>/dev/null || base64 "$removed_file" | tr -d '\n')"
    if ! docker run --rm -e "PROBE_NEEDLES_B64=$needles_b64" "$img" python3 -c '
import base64, os, pathlib, sys
needles = [ln for ln in base64.b64decode(os.environ["PROBE_NEEDLES_B64"]).decode("utf-8").splitlines() if ln.strip()]
app = pathlib.Path("/app")
for path in app.rglob("*.py"):
    if ".git" in path.parts:
        continue
    text = path.read_text(encoding="utf-8", errors="ignore")
    for n in needles:
        if n in text:
            sys.stderr.write(f"LEAKED removed line {n!r} in {path}\n")
            sys.exit(1)
'; then
      leak_found=1
    fi
  fi

  if [ "$leak_found" -ne 0 ]; then
    echo "FAIL  $slug -> removed base.patch line still present in /app"
    status=1
  else
    echo "PASS  $slug -> commits=1, base_patch_clean=yes, removed_lines_absent=yes"
  fi
done

exit "$status"
