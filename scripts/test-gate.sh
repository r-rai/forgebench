#!/usr/bin/env bash
# Self-test for the kit's 0-token gates: scripts/verify.sh, scripts/guard-check.py,
# Claude hooks (.claude/hooks/*), Antigravity hooks (.agents/hooks/*), .githooks/pre-commit, and kickoff.sh.
# Fake keys & cloud DB URLs are assembled dynamically so this file never contains a secret literal.
set -uo pipefail

KIT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
W="$(mktemp -d)"
trap 'rm -rf "$W"' EXIT

mkdir -p "$W/bin"
if ! command -v npm >/dev/null 2>&1; then
  cat > "$W/bin/npm" <<'EOF'
#!/usr/bin/env bash
[ "$1" = run ] || exit 1; shift; [ "${1:-}" = --silent ] && shift
cmd=$(python3 -c 'import json,sys;print(json.load(open("package.json"))["scripts"][sys.argv[1]])' "$1") || exit 1
sh -c "$cmd"
EOF
  chmod +x "$W/bin/npm"
fi

# Always put a lightweight pnpm stub in $W/bin if pnpm isn't installed so lockfile routing is tested.
if ! command -v pnpm >/dev/null 2>&1; then
  cat > "$W/bin/pnpm" <<'EOF'
#!/usr/bin/env bash
[ "${1:-}" = --silent ] && shift
[ "${1:-}" = run ] && shift
cmd=$(python3 -c 'import json,sys;print(json.load(open("package.json"))["scripts"][sys.argv[1]])' "$1") || exit 1
PNPM_USED=1 sh -c "$cmd"
EOF
  chmod +x "$W/bin/pnpm"
fi
export PATH="$W/bin:$PATH"

rep() { printf "%${2}s" | tr ' ' "$1"; }
hexrep() { printf "%${2}s" | tr ' ' "$1"; }
pass=0; fail=0
check() { if [ "$2" = "$3" ]; then echo "PASS  $1"; pass=$((pass+1)); else echo "FAIL  $1 (got '$2', want '$3')"; fail=$((fail+1)); fi; }

# ------------------------------------------------------------------ kit structure & JSON schemas
python3 -c "import json;json.load(open('$KIT/.claude/settings.json'))" 2>/dev/null; check ".claude/settings.json is valid JSON" "$?" 0
python3 -c "import json;json.load(open('$KIT/.agents/hooks.json'))" 2>/dev/null; check ".agents/hooks.json is valid JSON" "$?" 0
python3 -c "import json;json.load(open('$KIT/.agents/permissions-recommended.json'))" 2>/dev/null; check ".agents/permissions-recommended.json is valid JSON" "$?" 0
[ -s "$KIT/GEMINI.md" ]; check "GEMINI.md exists and is non-empty" "$?" 0
[ -s "$KIT/CLAUDE.md" ]; check "CLAUDE.md exists and is non-empty" "$?" 0
[ ! -d "$KIT/.agent" ]; check "legacy .agent/ directory removed" "$?" 0
grep -q '^model:[[:space:]]*opus$' "$KIT/.claude/agents/architect.md"; check "architect subagent uses model: opus" "$?" 0
grep -q '^model:[[:space:]]*opus$' "$KIT/.claude/agents/judge-auditor.md"; check "judge-auditor subagent uses model: opus" "$?" 0
grep -q '^model:[[:space:]]*sonnet$' "$KIT/.claude/agents/surgical-debugger.md"; check "surgical-debugger subagent uses model: sonnet" "$?" 0

# ------------------------------------------------------------------ Claude guard-secrets.sh
G="$KIT/.claude/hooks/guard-secrets.sh"
guard() { printf '%s' "$1" | CLAUDE_PROJECT_DIR="$KIT" bash "$G" 2>/dev/null; echo $?; }

P1="sk-""ant-api03-$(rep B 40)"
P2="sk-""proj-$(rep A 40)"
P3="github""_pat_$(rep C 45)"
P4="sk_""live_$(rep D 30)"
P5="hf""_$(rep E 34)"
P6="AI""za$(rep F 35)"
P7="AK""IA$(rep Q 16)"
P8="gh""p_$(rep G 36)"
P9="sk-""$(rep H 48)"
P10="gsk""_$(rep J 44)"
P11="pplx""-$(rep K 42)"
P12="tvly""-dev-$(rep L 28)"
P13="fc""-$(hexrep a 32)"
P14="r8""_$(rep M 36)"
P15="re""_$(rep N 28)"
P16="sbp""_$(hexrep b 40)"
P17="csk""-$(rep P 42)"
P18="postgresql://neondb_owner:npg_""SecretPass99@ep-cool-sky.neon.tech/neondb"

for k in "$P1" "$P2" "$P3" "$P4" "$P5" "$P6" "$P7" "$P8" "$P9" "$P10" "$P11" "$P12" "$P13" "$P14" "$P15" "$P16" "$P17" "$P18"; do
  check "claude guard blocks ${k:0:12}..." "$(guard "{\"content\":\"KEY=$k\"}")" 2
done
check "claude guard blocks key after JSON-escaped newline" "$(guard "{\"content\":\"a\\n$P9\"}")" 2
check "claude guard blocks key in 300KB payload" "$(guard "{\"content\":\"$P7 $(rep x 300000)\"}")" 2
check "claude guard allows id ending in s-k-dash" "$(guard "{\"content\":\"ta""sk-$(rep a 40)\"}")" 0
check "claude guard allows env-var reference" "$(guard '{"content":"const apiKey = process.env.ANTHROPIC_API_KEY"}')" 0
check "claude guard allows localhost DB URL" "$(guard '{"content":"postgresql://postgres:postgres@localhost:5432/dev"}')" 0
check "claude guard allows env-templated cloud DB URL" "$(guard '{"content":"postgresql://user:${DB_PASS}@ep-x.neon.tech/db"}')" 0

guard_cmd() {
  python3 -c 'import json,sys;print(json.dumps({"tool_input":{"command":sys.argv[1]}}))' "$1" | CLAUDE_PROJECT_DIR="$KIT" bash "$G" 2>/dev/null
  echo $?
}

# Destructive git/rm, hook bypass, and .env snooping
for bad in \
  'git push --force origin main' \
  'git push -f origin main' \
  'git reset --hard origin/main' \
  'rm -rf /' \
  'rm -rf ~/' \
  'git commit --no-verify -m "wip"' \
  'git commit -nm "wip"' \
  'git -c core.hooksPath=/tmp commit -m "wip"' \
  'cat .env' \
  'grep SECRET .env.local' \
  'tr a-z A-Z < .env'; do
  check "claude guard blocks cmd: $bad" "$(guard_cmd "$bad")" 2
done

check "claude guard blocks direct Read of .env" "$(guard '{"tool_input":{"file_path":"/repo/.env"}}')" 2
check "claude guard allows Read of .env.example" "$(guard '{"tool_input":{"file_path":"/repo/.env.example"}}')" 0

for ok in \
  'git push origin main' \
  'git push -u origin feature-fix' \
  'git commit -m "fix -n flag handling"' \
  'git config core.hooksPath .githooks' \
  'cat .env.example' \
  'cp .env.example .env' \
  'rm -rf node_modules' \
  'rm -rf /tmp/build-cache' \
  'rm -rf ~/proj/build' \
  'git reset --hard HEAD~1'; do
  check "claude guard allows cmd: $ok" "$(guard_cmd "$ok")" 0
done

# ------------------------------------------------------------------ Antigravity agy-pre-tool.sh
AGY_PRE="$KIT/.agents/hooks/agy-pre-tool.sh"
agy_pre() {
  printf '%s' "$1" | bash "$AGY_PRE" 2>/dev/null | python3 -c 'import json,sys;print(json.load(sys.stdin).get("decision","ERR"))'
}

check "agy pre-tool denies secret in write_file" "$(agy_pre "{\"toolCall\":{\"name\":\"write_file\",\"args\":{\"Path\":\"src/a.ts\",\"Content\":\"$P10\"}}}")" "deny"
check "agy pre-tool denies read_file on .env" "$(agy_pre '{"toolCall":{"name":"read_file","args":{"Path":"/repo/.env.local"}}}')" "deny"
check "agy pre-tool allows read_file on .env.example" "$(agy_pre '{"toolCall":{"name":"read_file","args":{"Path":"/repo/.env.example"}}}')" "allow"
check "agy pre-tool denies git commit --no-verify" "$(agy_pre '{"toolCall":{"name":"run_command","args":{"CommandLine":"git commit --no-verify -m x"}}}')" "deny"
check "agy pre-tool denies cat .env" "$(agy_pre '{"toolCall":{"name":"run_command","args":{"CommandLine":"cat .env"}}}')" "deny"
check "agy pre-tool asks on BypassSandbox=true" "$(agy_pre '{"toolCall":{"name":"run_command","args":{"CommandLine":"npm test","BypassSandbox":true}}}')" "ask"
check "agy pre-tool allows clean sandboxed run_command" "$(agy_pre '{"toolCall":{"name":"run_command","args":{"CommandLine":"npm test","BypassSandbox":false}}}')" "allow"

# ------------------------------------------------------------------ verify.sh
setup() {
  rm -rf "$W/r"; mkdir -p "$W/r"
  cp -r "$KIT/scripts" "$KIT/.claude" "$KIT/.agents" "$KIT/.githooks" "$KIT/docs" "$KIT/.gitignore" "$KIT/GEMINI.md" "$KIT/CLAUDE.md" "$W/r/"
  cd "$W/r"
}
v() { bash scripts/verify.sh >/dev/null 2>&1; echo $?; }

setup; mkdir src; echo 'const x = "asdf";' > src/a.ts
check "placeholder 'asdf' in src/ fails" "$(v)" 1
setup; mkdir backend; echo "name = 'foo'" > backend/a.py
check "single-quoted 'foo' in backend/ fails" "$(v)" 1
setup; mkdir src; echo 'const user = "John Doe";' > src/a.ts
check "placeholder 'John Doe' in src/ fails" "$(v)" 1
setup; mkdir src; echo 'const email = "user@example.com";' > src/a.ts
check "placeholder 'user@example.com' in src/ fails" "$(v)" 1
setup; mkdir src; echo 'const chartType = "bar"; const city = "Bengaluru";' > src/a.ts
check "legitimate chart type 'bar' and clean source passes" "$(v)" 0
setup; git init -q .; mkdir lib; echo "k = \"$P1\"" > lib/x.ts
check "secret in untracked file (git) fails" "$(v)" 1
setup; git init -q .; mkdir lib; echo "db = \"$P18\"" > lib/db.ts
check "cloud DB URL secret in untracked file (git grep ERE) fails" "$(v)" 1
setup; git init -q .; echo "ANTHROPIC_API_KEY=$P1" > .env
check ".env with key is ignored via .gitignore" "$(v)" 0
setup; echo "ANTHROPIC_API_KEY=$P1" > .env
check ".env skipped outside git" "$(v)" 0
setup; echo "x = '$P2'" > leak.py
check "secret outside git fails" "$(v)" 1
setup; mkdir frontend; echo '{"scripts":{"typecheck":"exit 1"}}' > frontend/package.json
check "frontend/ manifest: failing typecheck fails" "$(v)" 1
setup; touch pnpm-lock.yaml; echo '{"scripts":{"test:smoke":"exit 0"}}' > package.json
check "pnpm-lock.yaml routes cleanly through pnpm" "$(v)" 0
setup; echo '{"scripts":{"build":"exit 1","test:smoke":"exit 0"}}' > package.json
check "full mode runs build" "$(v)" 1
check "VERIFY_FAST=1 skips build" "$(VERIFY_FAST=1 bash scripts/verify.sh >/dev/null 2>&1; echo $?)" 0
setup; mkdir backend; touch backend/requirements.txt; echo 'def f(:' > backend/app.py
check "python syntax error in backend/ fails" "$(v)" 1
setup; touch requirements.txt; mkdir -p backend/tests; printf 'def test_x():\n    assert False\n' > backend/tests/test_x.py
check "root python project with failing (or unrunnable) nested tests fails" "$(v)" 1
if python3 -m pytest --version >/dev/null 2>&1; then
  setup; touch requirements.txt; mkdir -p backend/app backend/tests; touch backend/app/__init__.py
  echo 'def health(): return {"ok": True}' > backend/app/main.py
  printf 'from app.main import health\n\ndef test_h():\n    assert health()["ok"]\n' > backend/tests/test_smoke.py
  check "pytest: backend/tests can import app from a root project" "$(v)" 0
else
  echo "SKIP  pytest not installed: nested-import pass case (CI runs it)"
fi

# VERIFY_SUBMIT=1 pre-submit checks
setup; cp docs/README-TEMPLATE.md README.md
check "VERIFY_SUBMIT=1 fails on unfilled README-TEMPLATE" "$(VERIFY_SUBMIT=1 bash scripts/verify.sh >/dev/null 2>&1; echo $?)" 1
setup; rm -rf docs/assets; printf '# PulseGuard\n\n![Hero](docs/assets/01-hero.png)\n' > README.md
check "VERIFY_SUBMIT=1 fails on missing local screenshot" "$(VERIFY_SUBMIT=1 bash scripts/verify.sh >/dev/null 2>&1; echo $?)" 1
mkdir -p docs/assets; printf 'PNGDATA' > docs/assets/01-hero.png
check "VERIFY_SUBMIT=1 passes when README filled & screenshot exists" "$(VERIFY_SUBMIT=1 bash scripts/verify.sh >/dev/null 2>&1; echo $?)" 0

# ------------------------------------------------------------------ Claude verify-stop.sh & Antigravity agy-stop.sh
S() { printf '%s' "$1" | CLAUDE_PROJECT_DIR="$W/r" bash .claude/hooks/verify-stop.sh 2>"$W/stderr"; echo $?; }
AGY_STOP() {
  printf '%s' "$1" | bash .agents/hooks/agy-stop.sh 2>/dev/null | python3 -c 'import json,sys;print(json.load(sys.stdin).get("decision","ERR"))'
}

setup; chmod -x scripts/verify.sh; mkdir src; printf 'const p = "C:\\\\x\\\\y"; const z = "asdf";\n' > src/a.ts; echo '{}' > package.json
check "claude stop hook blocks even if verify.sh not executable" "$(S '{}')" 2
grep -q "Placeholder" "$W/stderr"; check "claude stop hook stderr carries the reason" "$?" 0
check "claude stop hook skips on stop_hook_active retry" "$(S '{"stop_hook_active": true}')" 0
check "agy stop hook continues on failing fast gate" "$(AGY_STOP '{"terminationReason":"NO_TOOL_CALL","continuationActive":false}')" "continue"
check "agy stop hook stops on continuationActive=true" "$(AGY_STOP '{"terminationReason":"NO_TOOL_CALL","continuationActive":true}')" "stop"
check "agy stop hook stops on USER_CANCELED" "$(AGY_STOP '{"terminationReason":"USER_CANCELED","continuationActive":false}')" "stop"
setup; check "claude stop hook skips with no manifest" "$(S '{}')" 0
check "agy stop hook stops with no manifest" "$(AGY_STOP '{"terminationReason":"NO_TOOL_CALL","continuationActive":false}')" "stop"

# ------------------------------------------------------------------ pre-commit & kickoff.sh
setup; git init -q .; git config core.hooksPath .githooks; mkdir src; echo 'const x = "test123";' > src/a.ts; git add -A
git -c user.email=gate@test -c user.name=gate commit -qm t >/dev/null 2>&1; check "pre-commit blocks placeholder commit" "$?" 1

setup
KICKOFF_SKIP_SELFTEST=1 bash scripts/kickoff.sh >/dev/null 2>&1; check "kickoff.sh exits 0" "$?" 0
check "kickoff.sh sets core.hooksPath=.githooks" "$(git config core.hooksPath)" ".githooks"
[ -f docs/SPEC.md ] && [ -f docs/GOALS.md ] && [ -f README.md ]; check "kickoff.sh materializes SPEC/GOALS/README" "$?" 0
echo "# Custom Spec" > docs/SPEC.md
KICKOFF_SKIP_SELFTEST=1 bash scripts/kickoff.sh >/dev/null 2>&1
check "kickoff.sh preserves existing docs/SPEC.md" "$(cat docs/SPEC.md)" "# Custom Spec"

cd "$KIT"
echo "== $pass passed, $fail failed"
[ "$fail" -eq 0 ]
