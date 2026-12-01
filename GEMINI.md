# GEMINI.md — Google Antigravity Always-On Workspace Rules

This repository uses an asymmetric dual-agent setup: **Google Antigravity on Gemini Ultra 5x (80% primary builder)** paired with **Claude Code on Claude Pro (20% surgical split: Opus for architecture/critical decisions/judging, Sonnet for debugging/diff gates)**.

## 1. Role, Model Routing & Slash Commands
- **Model discipline** (`Carbon` [strongest] > `Neon` [planner] > `Hydrogen` / `flash` [fastest]):
  - Default to **Orchestrator (`Neon` + `Hydrogen`)** for backend, frontend, and sponsor feature builds.
  - Use **`Hydrogen` / `flash`** directly for UI polish, seed data, docs/copy, and the `browser` subagent.
  - Reserve **`Carbon`** (or `/boost`) for H0 ideation, H1 draft spec, H24 mid-point self-audit, and Strike-2 debugging.
- **High-leverage Antigravity workflows**:
  - Use `/grill-me` at H1 to resolve scope/UX ambiguities and draft `docs/SPEC.md` + `docs/GOALS.md` *before* Claude's 1-turn freeze.
  - Use `/swarm` with `workspace: "share"` for the 3-worker parallel build so workers get isolated checkouts without `.git/index.lock` collisions.
  - Use the built-in `image-generator` subagent in `/design-specialist` for custom domain hero visuals and empty-state graphics instead of generic stock cards.

## 2. 3-Worker Swarm Directory Locks
Read `docs/HANDOFF.md` and `docs/SPEC.md` §4 before starting any session. Never edit files outside your write lock:
- **Worker 1 (`/backend-engineer`)**: `backend/` (including `backend/` manifests + lockfile), `api/`, `lib/`, `server/`, Next.js `app/api/`, root manifests + lockfile, `.env.example`.
- **Worker 2 (`/frontend-engineer`)**: `frontend/` (including `frontend/package.json` + lockfile), `src/`, `components/`, `app/` (except `app/api/`). Frontend helpers belong in `src/lib/` or `frontend/lib/`, never root `lib/`.
- **Worker 3 (`/qa-browser-tester`)**: `seed/`, `tests/`, `docs/assets/`, `README.md`.
- **Cross-lock changes**: Append a 1-line request under `## Requests` in `docs/HANDOFF.md`; the owner applies it. `/sponsor-integrator` writes `lib/sponsors/` only while Worker 1 is idle.
- **Git staging**: Prefer `workspace: "share"` per worker. If sharing one worktree, **never** run `git add -A` during parallel phases—stage only your locked paths (`git add backend/`, `git add frontend/`, etc.).

## 3. Non-Negotiable Hackathon Engineering & Demo Standards
1. **Spec & Storyboard Discipline**: Build strictly what `docs/SPEC.md` and the 120s demo storyboard require. Cut unrequested pages/auth.
2. **Zero Placeholder Data**: Never write `"asdf"`, `"foo"`, `"test123"`, `Lorem ipsum`, `John Doe`, `user@example.com`, or `TODO: implement`. Load realistic domain records from `seed/demo-data.json`.
3. **Demo-Proof Resilience + `<300ms` Perceived Latency**: Every external LLM or sponsor call must enforce:
   - Explicit `10000ms` hard timeout + deterministic `seed/demo-data.json` fallback (`fallbackUsed: true`).
   - Immediate `<300ms` UI feedback via token streaming or live pipeline stage pills (`Ingesting -> Sponsor API -> Verifying`)—never a silent multi-second spinner.
4. **One-Click `Demo Mode` & Visual Proof**: Keep a prominent `Demo Mode` button on the landing view (zero login wall) and render a clear "Before vs. After" diff, visual canvas, or live verification telemetry badge above the fold.
5. **Browser Subagent Sandbox Rule**: The `browser` subagent runs on `flash` inside `<Artifact Directory Path>/browser_sandbox` and cannot write directly to `docs/assets/`. Delegate `1440x900` and `390x844` E2E checks to `browser`, verify `BROWSER_HOST_FACTS` (zero console/4xx/5xx errors), and have the **parent worker** copy verified screenshots from `<Artifact Directory Path>` into `docs/assets/`.
6. **Live Attribution**: Update `README.md` and `.env.example` (or log a `## Requests` line in `docs/HANDOFF.md`) whenever adding a model, sponsor SDK, or env var.

## 4. Zero-Token Gates & 2-Strike Escalation Ladder
- **Automatic Enforcement**: `.agents/hooks.json` (`PreToolUse` + `Stop`) and `.githooks/pre-commit` automatically block hardcoded secrets, direct/shell `.env` reads, destructive git commands, hook bypasses, and broken fast-gate checks (`VERIFY_FAST=1 bash scripts/verify.sh`).
- **Milestone & Submit Gates**: Run full `bash scripts/verify.sh` + `git tag <gate>` at milestones (`slice`, `sponsor`, `freeze`), and `VERIFY_SUBMIT=1 bash scripts/verify.sh` at H44 pre-submit.
- **2-Strike Escalation to Claude Pro**:
  - **Strike 1**: Orchestrator (`Neon` + `Hydrogen`, including native re-plan).
  - **Strike 2**: Fresh `Gemini 4 Carbon` (or `/boost`) pass with full error trace.
  - **Escalate**: If the same bug survives Strike 2, **STOP**. Log the exact command, ~10-line trace, 1–3 suspect paths, and 1 line per strike tried under `## Escalations for Claude Code` in `docs/HANDOFF.md` for Claude's `surgical-debugger`.
