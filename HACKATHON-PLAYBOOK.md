# Dual-Agent Hackathon Template Playbook (Gemini Ultra 5x + Claude Pro)

A rule-compliant, battle-hardened dual-agent harness built for an asymmetric quota setup: **Google Antigravity on Gemini Ultra 5x** (80% high-volume execution, isolated 3-worker `/swarm`, UI/design, browser QA, custom visuals, and pitch production) paired with **Claude Code on Claude Pro** (20% surgical split: **`opus`** for architecture, critical pivot decisions & final judging; **`sonnet`** for 2-strike debugging & contract-diff gates), backed by **shared 0-token lifecycle hooks** across both agents.

> **Compliance note:** Per [MLH](https://guide.mlh.com/general-information/judging-and-submissions/rules-for-your-hackathon) and [Devpost](https://info.devpost.com/blog/understanding-hackathon-submission-and-judging-criteria) rules, never carry pre-written product code into a hackathon. This kit contains **zero application code**—only reusable agent rules, skills, lifecycle hooks, verification gates, and operational templates.

## 0. Pre-Event Checklist (T-7 to T-1 Days, Zero Code)

Preparation allowed before kickoff: accounts, API keys, CLI logins, toolchain checks, and kit dry-runs. Application code is not.

1. **Read event rules** for `docs/SPEC.md` §1:
   - AI-tool policy and mandatory disclosure format.
   - Pre-existing code / starter-template policy.
   - Team size, track eligibility, and whether an open-source `LICENSE` file is required.
   - Submission fields, demo video duration limit (typically 2 or 3 min), and live Q&A format.
2. **Copy exact judging criteria & weights:** `judge-auditor` scores directly against the verbatim wording.
3. **Shortlist 3–4 sponsor APIs:** Request keys, credits, or sandbox access early (some approvals take hours), and note any custom key prefixes for `scripts/secret-patterns.txt`.
4. **Verify hosting & repo CLIs:** `gh auth status` plus one throwaway deploy on your target host (Vercel / Render / Fly.io / HF Spaces).
5. **Verify local toolchain:** `node -v`, `npm -v` (or `pnpm -v` / `bun -v`), `python3 --version` (or `uv --version`), `git --version`.
6. **Dry-run the kit:** Copy into `/tmp/kit-check`, run `bash scripts/kickoff.sh` (all self-tests PASS), and delete `/tmp/kit-check`.
7. **Check both quota meters:** Check Antigravity quota and Claude Code `/usage` (**both** the 5-hour window bar **and** the 7-day weekly cap).
8. **Assign human roles:** Antigravity driver, reviewer/deployer, demo narrator/video editor, and a sleep rota for 48h events.

## 1. Model Routing & 80/20 Quota Strategy

**Claude Pro** has **both** 5-hour rolling windows **and** a strict 7-day weekly token cap, whereas **Gemini Ultra 5x** provides ~5x larger sustained headroom. Enforce a clean **Opus vs. Sonnet split** on Claude:
- **`opus` ONLY for critical decisions, architecture & judging:** `architect` (`H1–H3` contract/scope freeze + any major H4 pivot decision) and `judge-auditor` (`H40` final independent rubric & compliance judgment). Because Antigravity drafts `SPEC.md` first and `.claude/settings.json` blocks lockfile reads, each Opus run stays under a few files—giving you full Opus judgment without blowing the weekly cap.
- **`sonnet` for everything else on Claude:** `surgical-debugger` (2-strike fixes) and `H18` / `H30` contract-diff checks.

**Antigravity model tiers:** `Carbon` (strongest reasoning / Pro-High) > `Neon` (planner) > `Hydrogen` / `flash` (fastest execution). Default to **Orchestrator (`Neon` + `Hydrogen`)** for builds, use `Hydrogen` / `flash` for UI/seed/docs/browser tasks, and reserve `Carbon` (or `/boost`) where deep reasoning saves rework.

| Stage / Workload | Platform | Model / Workflow | Quota Impact |
| :--- | :--- | :--- | :--- |
| H0–H1 Ideation, `/grill-me` & **draft `SPEC.md` + 120s storyboard** | **Antigravity** | `Gemini 4 Carbon` + `/ideation-strategist` | Medium (Ultra 5x) |
| H1–H3 **1-turn architectural cuts, contract lock & seed stub** | **Claude Code** | `architect` (**`opus`** — 1 focused session, then `/clear`) | Controlled Opus (W1) |
| H3–H4 Walking skeleton deploy + **15-min live Sponsor API Ping** | **Antigravity** | Orchestrator (`/backend-engineer`; **`opus`** only if pivot required) | Low (Ultra 5x) |
| H4–H18 3-worker parallel vertical slice | **Antigravity** | `/swarm` (`workspace: "share"`, `Neon` + `Hydrogen`) | High volume (Ultra 5x absorbs it) |
| H18 & H30 Contract-diff gate checks | **Claude Code** | Main session (`sonnet`, `git diff` of contract files only) | Very low (diff only) |
| H18–H26 Sponsor SDK adapters (1–2 tracks) | **Antigravity** | Orchestrator (`/sponsor-integrator`) | Medium (Ultra 5x) |
| H24 Mid-point rubric self-audit | **Antigravity** | `Gemini 4 Carbon` (fresh session; `judge-auditor` mini on **`opus`** only if weekly `<25%`) | Saves Opus weekly cap for H40 |
| H26–H30 Visual hierarchy, custom assets & UX polish | **Antigravity** | `Hydrogen` + `image-generator` subagent (`/design-specialist`) | Fast, low burn |
| Bug Strike 1 -> Strike 2 | **Antigravity** | Orchestrator -> `Gemini 4 Carbon` (or `/boost`) | Medium (Ultra 5x) |
| Hard bugs surviving 2 Antigravity strikes | **Claude Code** | `surgical-debugger` (`sonnet` via `docs/HANDOFF.md`) | Low (1–3 files only) |
| Secrets, `.env`, `--no-verify`, typecheck & build gates | **Both Hooks + Git** | `scripts/guard-check.py` + `scripts/verify.sh` | **0 tokens** |
| H32 Demo Script (Pass 1) & H32–H38 Browser E2E QA | **Antigravity** | `Hydrogen` + `browser` subagent (`flash`) | Low–Medium (Ultra 5x) |
| H40 Final independent repo, README & rubric judgment | **Claude Code** | `judge-auditor` (**`opus`**, read-only) | Controlled Opus (W8) |
| H43–H46 P0 fixes, Devpost copy, pitch deck & Take-2 video | **Antigravity** | `Neon` / `Hydrogen` (`/presentation-producer` Pass 2) | Medium (Ultra 5x) |

### Claude Pro Window Plan (5-Hour Rolling Resets + Weekly Cap Protection)

Start your first brief Claude check at kickoff so 5-hour window boundaries are predictable, check `/usage` before every Claude invocation, never read lockfiles (blocked automatically in `.claude/settings.json`), and log every session (with `opus` vs `sonnet`) in `docs/HANDOFF.md` -> `## Claude Usage Log`.

| 48h Window | 24h Window | Model | Planned Claude Spend |
| :--- | :--- | :--- | :--- |
| **W1 (H0–H5)** | **W1 (H0–H5)** | **`opus`** | Kickoff `/hooks` check (`sonnet`) + 1-turn `architect` (**`opus`**) contract freeze on draft `SPEC.md` |
| **W2–W3 (H5–H15)** | — | `sonnet` | **Idle weekly-cap reserve** (`surgical-debugger` escalations only; `opus` only if major pivot needed) |
| **W4 (≈H18)** | **W2 (≈H10)** | `sonnet` | Contract-diff check at the `slice` gate |
| **W5 (≈H24)** | **W3 (≈H12)** | — / **`opus`** | Default: run H24 audit on `Gemini 4 Carbon` to protect Opus weekly cap; run `judge-auditor` mini (**`opus`**) only if weekly bar `<25%` |
| **W6–W7 (H30–H40)** | **W4 (H15–H20)** | `sonnet` | H30 `sponsor` contract-diff check + **protected crunch reserve** for `surgical-debugger` |
| **W8 (H40–H43)** | **W5 (H21–H22)** | **`opus`** | Final `judge-auditor` (**`opus`**) full pass; Antigravity applies all P0 fixes |

**Contract-diff review prompt** (run in a fresh Claude `sonnet` session after tagging the gate):
```text
Run `git diff <previous-gate-tag>..HEAD --stat`, then diff only the API/schema/contract files named in docs/SPEC.md §4. List contract drift, missing <300ms stage feedback, missing seeded fallbacks, and missing 10s timeouts as P0/P1 with file:line. Do not read other files or edit anything.
```

## 2. Specialized Agents & Skills Roster

Every hackathon discipline maps to an Antigravity Skill (`.agents/skills/`), built-in Antigravity subagent, or Claude Code Subagent (`.claude/agents/`):

| Discipline | Skill / Subagent | Platform | Primary Deliverable |
| :--- | :--- | :--- | :--- |
| **Ideation & Draft Spec** | `/ideation-strategist` + `/grill-me` | Antigravity | 3 EV-scored concepts + draft `SPEC.md` (with 120s storyboard) |
| **Contract Freeze** | `architect` (**`opus`**) | Claude Code | Frozen `docs/SPEC.md`, `docs/GOALS.md` & 2–3 record seed stub |
| **Backend & Sponsor Ping** | `/backend-engineer` | Antigravity | H4 walking skeleton + live sponsor ping, typed API, `<300ms` stream/steps, offline smoke tests |
| **Frontend Slice** | `/frontend-engineer` | Antigravity | Hero view, one-click `Demo Mode`, `<300ms` stage pills, "Before -> After" visual proof |
| **Visual & Brand Polish** | `/design-specialist` + `image-generator` | Antigravity | Bespoke visuals, typography, WCAG contrast, `1440x900` & `390x844` polish |
| **Sponsor Adapters** | `/sponsor-integrator` | Antigravity | Isolated `lib/sponsors/*` modules, 10s timeout + fallback, UI telemetry badge, credits |
| **E2E Browser QA & Docs** | `/qa-browser-tester` + `browser` (`flash`) | Antigravity | 5–8 domain seed records, desktop/mobile E2E, `docs/assets/*.png` copy, H38 `README.md` |
| **2-Strike Debugging** | `surgical-debugger` (`sonnet`) | Claude Code | Minimal-diff root-cause fix scoped to `docs/HANDOFF.md` |
| **Rubric & Compliance Audit** | `judge-auditor` (**`opus`**) | Claude Code | Read-only weighted 1–5 Devpost scorecard + prioritized P0 fix list |
| **Demo Script & Pitch Pack** | `/presentation-producer` | Antigravity | Pass 1 (H32): 120s `DEMO-SCRIPT.md`; Pass 2 (H43): Devpost copy, 5-slide outline, README polish |

## 3. 3-Worker Swarm Isolation (`workspace: "share"` + Disjoint Locks)

Never run parallel subagent swarms in Claude Code on a Pro plan. Run parallel execution in **Google Antigravity** using **`/swarm` with `workspace: "share"`** (or `invoke_subagent` with `Workspace: "share"`), capped at **3 concurrent workers**:

| Swarm Worker | Skill | Owned Paths (Write Lock) | Read-Only Inputs |
| :--- | :--- | :--- | :--- |
| **Worker 1 (Backend)** | `/backend-engineer` | `backend/` (incl. backend manifest/lockfile), `api/`, `lib/`, `server/`, Next.js `app/api/`, root manifests + lockfile, `.env.example` | `docs/SPEC.md`, `docs/GOALS.md`, `seed/demo-data.json` |
| **Worker 2 (Frontend)** | `/frontend-engineer` | `frontend/` (incl. **`frontend/package.json` + lockfile**), `src/`, `components/`, `app/` (except `app/api/`) | `docs/SPEC.md`, `seed/demo-data.json` |
| **Worker 3 (QA & Docs)** | `/qa-browser-tester` | `seed/`, `tests/`, `docs/assets/`, `README.md` | `docs/SPEC.md`, live `localhost` / staging |

**Why this never collides:**
1. **`workspace: "share"`** gives each active worker an isolated git-worktree-style checkout sharing the underlying repository object store—eliminating `.git/index.lock` races and accidental cross-worker staging.
2. **Independent UI dependency installs:** Separating `frontend/` and `backend/` gives Worker 2 direct ownership of `frontend/package.json`, so installing `lucide-react`, `recharts`, or `framer-motion` never blocks on Worker 1.
3. **Single-worktree fallback rule:** If running multiple sessions in one checkout, **never** run `git add -A`; stage only owned directories (`git add backend/`, `git add frontend/`, `git add seed/ tests/`). Cross-lock changes go through `## Requests` in `docs/HANDOFF.md`.

## 4. Loops, Lifecycle Hooks & Circuit Breakers (Zero Runaway Burn)

1. **Dual-Agent Deterministic Lifecycle Hooks (`0 tokens`):**
   - **Shared `PreToolUse` Guard (`scripts/guard-check.py`):** Active automatically in **both** Antigravity (`.agents/hooks.json`) and Claude Code (`.claude/settings.json`). Blocks hardcoded secrets (`scripts/secret-patterns.txt`, including cloud DB URLs and sponsor keys), direct or shell reads of `.env` files (`cat .env`, `< .env`), destructive git/rm commands, and pre-commit bypasses (`git commit --no-verify` / `-n` / `core.hooksPath`).
   - **Shared `Stop` & Pre-Commit Gate (`VERIFY_FAST=1 bash scripts/verify.sh`):** Runs automatically when either Antigravity (`.agents/hooks/agy-stop.sh`) or Claude Code (`.claude/hooks/verify-stop.sh`) finishes a turn, and on every `git commit` (`.githooks/pre-commit`). Both Stop hooks check `continuationActive` / `stop_hook_active` so an out-of-lock failure costs **at most 1 turn** before logging to `docs/HANDOFF.md`.
2. **2-Strike Cross-Agent Escalation Ladder:**
   - **Strike 1:** Antigravity Orchestrator (`Neon` + `Hydrogen`, including native re-plan).
   - **Strike 2:** Fresh `Gemini 4 Carbon` (or `/boost`) pass with full trace.
   - **Escalate:** If the bug survives Strike 2, **stop iterating**. Write a compact block (exact command, ~10-line trace, 1–3 suspect paths, and 1 line per strike tried) under `## Escalations for Claude Code` in `docs/HANDOFF.md`, then invoke Claude's `surgical-debugger`.
3. **Bounded `/goal` Loops:** Use Antigravity `/goal` for multi-step build/QA slices on Ultra 5x. On Claude Code, always pair `/goal` with a 5-attempt give-up clause (never `/loop`), and cap headless runs with `--max-turns 10`.

## 5. Winning Public Hackathons: 3-Tier Gates & Judge Psychology

Define every milestone in `docs/GOALS.md` across three executable tiers while designing directly for exhausted judges skimming 50+ submissions:

- **Tier 1 — Code & Submit Gate (`0 tokens`):** `./scripts/verify.sh` exits `0` across `npm`/`pnpm`/`yarn`/`bun` and `python3`/`uv`. At H44, `VERIFY_SUBMIT=1 ./scripts/verify.sh` additionally verifies zero leftover `[bracket]` template tokens in `README.md` / `docs/DEVPOST-SUBMISSION.md` and confirms every local `docs/assets/*.png` image exists and is non-empty.
- **Tier 2 — Contract, `<300ms` Speed & Resilience Gate:** Offline in-process smoke tests pass with zero keys and zero network. Live calls emit **`<300ms` progressive stage feedback** (streaming or live step pills—never a 9s dead spinner in a 120s video), enforce a `10s` timeout, and fall back cleanly to `seed/demo-data.json`.
- **Tier 3 — Visual Proof & Sandbox-Safe Browser QA:** One-click `Demo Mode` on screen 1 (zero login wall), a **visceral "Before vs. After" visual diff or live telemetry canvas**, custom visuals via `image-generator`, and host-verified `1440x900` + `390x844` screenshots copied from `<Artifact Directory Path>` into `docs/assets/`. Non-web tracks (`AI Agent / MCP / CLI | Browser Extension | HF Space`) adapt Tier 3 via `docs/SPEC.md` §1.

## 6. Folder Structure Included in This Kit

```text
hackathon-agent-kit/
├── HACKATHON-PLAYBOOK.md                     # Complete operating manual & timeline
├── GEMINI.md                                 # Always-on Google Antigravity workspace rules
├── CLAUDE.md                                 # Concise Claude Code rules & quota guardrails
├── .gitignore                                # Ignores .env*, build output (keeps .env.example)
├── .gitattributes                            # Enforces LF line endings on shell & git hooks
├── .env.example                              # Variable names only; app must boot without keys
├── .github/workflows/verify.yml              # CI: gate self-test + full verify (npm/pnpm/yarn + pip/uv)
├── .githooks/
│   └── pre-commit                            # Fast gate on every commit by either agent
├── .agents/
│   ├── hooks.json                            # Automatic Antigravity PreToolUse + Stop hooks
│   ├── permissions-recommended.json          # Optional UI allowlist cheat-sheet
│   ├── hooks/
│   │   ├── agy-pre-tool.sh                   # Antigravity JSON adapter -> scripts/guard-check.py
│   │   └── agy-stop.sh                       # Antigravity Stop hook -> VERIFY_FAST=1 verify.sh
│   └── skills/
│       ├── ideation-strategist/SKILL.md      # EV-ranked concepts, /grill-me & draft SPEC.md
│       ├── backend-engineer/SKILL.md         # Worker 1: H4 skeleton+ping, API, <300ms stream, smoke
│       ├── frontend-engineer/SKILL.md        # Worker 2: Demo Mode, stage pills & Before/After UI
│       ├── design-specialist/SKILL.md        # Visual polish, WCAG contrast & image-generator assets
│       ├── sponsor-integrator/SKILL.md       # Isolated sponsor adapters, 10s fallback & UI badges
│       ├── qa-browser-tester/SKILL.md        # Worker 3: Seed data, browser E2E, asset copy & README
│       └── presentation-producer/SKILL.md    # Pass 1 (H32): 120s script; Pass 2 (H43): Devpost/deck
├── .claude/
│   ├── settings.json                         # Lockfile/.env deny rules + PreToolUse & Stop hooks
│   ├── hooks/
│   │   ├── guard-secrets.sh                  # Claude exit-2 adapter -> scripts/guard-check.py
│   │   └── verify-stop.sh                    # Claude Stop hook -> VERIFY_FAST=1 verify.sh
│   └── agents/
│       ├── architect.md                      # 1-turn Opus architecture, contract freeze & seed stub
│       ├── surgical-debugger.md              # Minimal-diff 2-strike Sonnet root-cause debugger
│       └── judge-auditor.md                  # Read-only Opus rubric & compliance judge simulator
├── docs/
│   ├── SPEC-TEMPLATE.md                      # Materialized to docs/SPEC.md by kickoff.sh
│   ├── GOALS-TEMPLATE.md                     # Materialized to docs/GOALS.md by kickoff.sh
│   ├── README-TEMPLATE.md                    # Materialized to README.md by kickoff.sh
│   └── HANDOFF.md                            # Shared <80-line baton: URLs, locks, escalations, quota
└── scripts/
    ├── kickoff.sh                            # Idempotent 1-command Hour-0 bootstrapper
    ├── verify.sh                             # Universal 0-token gate (normal, VERIFY_FAST, VERIFY_SUBMIT)
    ├── guard-check.py                        # Shared PreToolUse secret/.env/command/bypass guard
    ├── secret-patterns.txt                   # Shared POSIX ERE patterns (LLM, sponsor & cloud DB URLs)
    └── test-gate.sh                          # Automated self-test suite for all scripts & hooks
```

## 7. Quick Start at Hackathon Kickoff (First 5 Minutes)

1. **Create a fresh folder after official kickoff** (so every git commit timestamp sits cleanly inside the hackathon window), copy this kit in, and run the one-command bootstrapper:
   ```bash
   bash scripts/kickoff.sh
   git add -A && git commit -m "Import agent harness (no product code)"
   gh repo create --source . --private --push
   ```
   *(Make the repo public before final submission if required by event rules.)*
2. **Launch Antigravity (`Gemini 4 Carbon`):** Confirm `GEMINI.md`, `.agents/hooks.json`, and the 7 skills are active. Run `/ideation-strategist` (plus `/grill-me` if needed) to pick your highest-EV concept and draft `docs/SPEC.md` (including the 120s storyboard) + `docs/GOALS.md`.
3. **Launch Claude Code (`sonnet` default; subagents auto-select `opus` where configured):** Run `/hooks`, `/context`, and `/usage` (starts W1), then invoke `architect` (`opus`) once to make critical scope cuts, tighten contracts, write the 2–3 record `seed/demo-data.json` stub, and freeze `docs/SPEC.md` + `docs/GOALS.md`.

## 8. Reusable Sprint Timeline (48-Hour & 24-Hour Compression)

| 48h Window | 24h Window | Milestone | Owner | Skill / Subagent / Gate |
| :--- | :--- | :--- | :--- | :--- |
| **H0–H1.5** | **H0–H1** | Ideation, Track Stacking & Draft `SPEC.md` + 120s Storyboard | Antigravity (`Carbon`) | `/ideation-strategist` + `/grill-me` |
| **H1.5–H3** | **H1–H2** | 1-Turn Architectural Cuts, Contract Freeze & Seed Stub | Claude Code (**`opus`**) | `architect` -> `/clear` |
| **H3–H4** | **H2–H3** | **Walking Skeleton Deployed + 15-Min Live Sponsor API Ping** | Antigravity | `/backend-engineer` (use **`opus`** only if a failed ping forces a pivot) |
| **H4–H18** | **H3–H10** | 3-Worker Parallel Vertical Slice (`workspace: "share"`) | Antigravity | `/swarm`: `/backend-engineer` + `/frontend-engineer` + `/qa-browser-tester` |
| **H18** | **H10** | **Slice Gate:** full `verify.sh`, tag `slice`, contract-diff check | Claude Code (`sonnet`) | Main session contract-diff prompt (§1) |
| **H18–H26** | **H10–H14** | Native Sponsor Adapters + UI Telemetry Badges | Antigravity | `/sponsor-integrator` |
| **H24** | **H12** | Mid-Point Rubric Audit | Antigravity (`Carbon`) | Fresh-context rubric check (`judge-auditor` mini on **`opus`** only if weekly `<25%`) |
| **H26–H30** | **H14–H16** | Visual Hierarchy, Custom Assets & Mobile Polish | Antigravity | `/design-specialist` + `image-generator` |
| **H30** | **H16** | **Sponsor Gate:** full `verify.sh`, tag `sponsor`, diff check | Claude Code (`sonnet`) | Main session contract-diff prompt (§1) |
| **H30–H32** | **H16–H18** | 2-Strike Escalation Resolution (only if blockers remain) | Claude Code (`sonnet`) | `surgical-debugger` |
| **H32** | **H18** | **HARD FEATURE FREEZE + 120s Demo Script (`DEMO-SCRIPT.md`)** | Hooks + Antigravity | `./scripts/verify.sh`, tag `freeze`, `/presentation-producer` (Pass 1) |
| **H32–H38** | **H18–H20** | Browser E2E QA, **Take-1 Backup Video (`H34`)** & `README.md` Draft | Antigravity | `/qa-browser-tester` (`browser` on `flash`) + unlisted YouTube upload |
| **H40–H43** | **H21–H22** | Final Independent Rubric & Compliance Audit -> P0 Fixes | Claude (**`opus`**) -> Antigravity | `judge-auditor` (**`opus`**) -> Antigravity resolves P0s |
| **H43–H46** | **H22–H23** | Devpost Copy, Pitch Outline, Take-2 Video & Submit (-2h) | Antigravity | `/presentation-producer` (Pass 2) + `VERIFY_SUBMIT=1 ./scripts/verify.sh` |

## 9. Pre-Submit 8-Point Gate (Run at H44 / H22)

1. Run **`VERIFY_SUBMIT=1 bash ./scripts/verify.sh`**: clean production build, typecheck, smoke tests, zero secrets, zero mock placeholders, zero leftover `[bracket]` tokens in `README.md` / `docs/DEVPOST-SUBMISSION.md`, and all `docs/assets/*.png` screenshots verified non-empty. Confirm GitHub Actions CI on `main` is green.
2. Open the live URL, public GitHub repo, and YouTube demo video in a **logged-out incognito window**.
3. Confirm the working product is live on screen within **seconds `0:00–0:10`** of the video (no title slides, no sign-up wall).
4. Confirm `<300ms` progressive stage/streaming feedback works in live `Demo Mode` AND when testing fallback behavior.
5. Confirm **Live URL + One-Click `Demo Mode`** (or test credentials) sit on line 1 of both Devpost and `README.md`.
6. Confirm `README.md` attributes all runtime AI models, coding agents (Antigravity + Claude Code), sponsor SDKs, open-source libraries, and the kickoff harness disclosure.
7. Confirm every event constraint in `docs/SPEC.md` §1 is met (`LICENSE` file committed if open-source required, video duration within limit, all teammates added on Devpost, sponsor prize tracks checked).
8. Submit **at least 2 hours before the official deadline**; you can keep polishing text/video links up to T-30m without risking a submission lockout.
