# Dual-Agent Handoff Log (Antigravity <-> Claude Code)

Keep this file under 80 lines. Overwrite resolved blocks so neither agent burns quota reading stale history.

## Current Milestone & Live Links
- **Phase:** Score-Plan W4 Done (`v3-edit-blocks` eval + real difficulty labels) → Next: W5 (`repeatability.py`)
- **Last Gate (`./scripts/verify.sh`):** PASS (`VERIFY_FAST=1`, `61 passed` pytest, `13` Node, `12/12` Docker `nop=0.0`/`oracle=1.0`, `BYTE_IDENTITY_OK`) · **Tag:** `slice`
- **MiniMax Score-Plan Spend:** `$4.4838 / $15.00` cap (`W1: $0`, `W2: $2.2481`, `W3: $1.9558`, `W4: $0.2800` [`$0.0250` 10s-trial + `$0.2550` full 12×3 run])
- **Staging / Live URL:** Unified FastAPI + Vite Studio (`http://127.0.0.1:8000`; HF Spaces `Dockerfile` ready, pending remote push/deploy)
- **Sponsor / Model API Ping:** PASS (`MiniMax-M3` factory across `click` + `marshmallow`; `MiniMax-M3.1-Flash` evals recorded)
- **Screenshots (`docs/assets/`):** `01-hero.png`, `02-workflow.png`, `03-result.png` verified via `browser` (to be recaptured in W6)

## Active Locks (Next Owner Action)
- **Score-Plan W1–W4 landed on `main`:**
  - **W1 (`5ff798a`):** `RepoProfile` wired end-to-end (`RepoCartographer`, `localClone`/`defaultBranch`/`extraTestDeps`, multi-repo seed merge `factoryRuns[]` + `repos[]`, dynamic `main.py` SSE/health/eval).
  - **W2 (`68c996d`):** `marshmallow@4.4.0` (`a38b7f684204`, `1192` P2P): **16 proposed → 2 accepted** (`marshmallow-validation-error-json-pointer` [`formatting`, `10/10` mutants], `marshmallow-exact-type-validator` [`constraints`, `12/12` mutants]; Batch 2's `marshmallow-lifecycle-hook-priority` disqualified post-seal for literal placeholder email, adding `_PLACEHOLDER_RE`).
  - **W3 (`03a480f`):** Added unique indentation-tolerant fallback in `_apply_edit_blocks_in_worktree` + ran `click` top-up (`8 proposed → 3 accepted`, `$1.9558`: `click-ranked-help-ordering` [`formatting`, `8/8` F2P, `10/12` mutants], `click-byte-size-param-type` [`param_types`, `6/6` F2P, `12/12` mutants], `click-at-least-one-option-requirements` [`constraints`, `8/8` F2P, `12/12` mutants]; all 3 Docker `nop=0.0`/`oracle=1.0`, `0` contamination hits). Model-generated `click` tasks now cover **5/5** dimensions; suite is **12 tasks** (`10 click` + `2 marshmallow`).
  - **W4 (`1909284`, `v3-edit-blocks` eval, `$0.2800`):** Switched candidate eval to `FILE:`/`SEARCH/REPLACE` blocks + wired 240s CLI timeout; patch apply jumped `40.0%` (v2) → `80.6%` (`29/36`: `24/30` click + `5/6` marshmallow) and solve rate `24.0%` → `63.9%` (`23/36`). Difficulty spread across 12 tasks: **4 `reject` + 5 `easy` + 1 `medium` + 2 `hard`** (`0/2` hard `formatLimited`). Updated `EVAL-MATRIX.md`, `task.toml`, `blueprints.py`, `difficulty.json`.
- **Remaining external step (owner):** Create `r-rai/forgebench` remote & push `main` + download official Innodata deck template. HF Space deploy is **optional** (owner, 4 Dec): one attempt; it never blocks CP1.
- **NEXT (Antigravity):** W5 (`repeatability.py`) → W6 (Studio + screenshots) → W7 (README, pitch, `VERIFY_SUBMIT=1`).
- **QUEUED after W7: `docs/TASK-TYPES-PLAN.md` W8–W12** (separate `$12` cap — **owner approval: APPROVED (3 Dec)**).
  - **Amended by `docs/ORCHESTRATION-PLAN.md`** (read first): deterministic orchestrator + Router (request mode) + Judge (cited, calibrated) + human review queue + **Part G** boundaries/visibility/governance + **Part H** (scorecard, trusted facts, Pydantic output models, retrieval-grounded routing, repo-bound memory, parallel calls, Groq Judge, MCP server); `$12` split into sub-caps; replaces the cut order and "Done when".
  - **v1.1 (owner, 3 Dec):** Groq stays on its **free tier**. H7 becomes a provider registry with a **dormant Gemini provision** (`GEMINI_API_KEY` + `GEMINI_MODEL_ID`, $0 free tier). Authors stay MiniMax-only. Moving the Judge, ambiguity solvers or Router to Gemini needs a separate owner line here.
  - **v1.2 (owner, 4 Dec): Gemini paid tier, separate `$10` cap** (owner's API credits; MiniMax `$12` unchanged). Gemini does the checking roles (Router, ambiguity solvers, Judge once calibrated); MiniMax stays the only author. Owner added `GEMINI_API_KEY` (AI Studio) on 4 Dec; owner set `GEMINI_MODEL_ID=gemini-3.8-flash` on 4 Dec. **Prices CONFIRMED by owner (4 Dec) from Google's pricing page: `$0.75` input / `$3.75` output per 1M tokens** (intro rate to 31 Dec 2026; thinking tokens billed as output). Antigravity: enter these in `modes.json`; thinking level low for Router, medium for Judge and solvers. Not verified by Claude.
  - **H7 Groq judge: APPROVED (3 Dec).** The owner reports `GROQ_API_KEY` was added to `.env` on 3 Dec (not verified by Claude: `.env` reads are denied). Code must fall back to MiniMax if it's absent.
  - **ORCHESTRATION-PLAN is FINAL v1.2 (4 Dec):** follow its Executive summary schedule (CP1 4 Dec 12:00 → freeze 6 Dec 08:00 → video 6 Dec 12:00 → submit 6 Dec 20:00), its tiers and its worker owners. Change it only through an owner-approved request here.

## Requests (Cross-Lock Edits — Owner Applies & Deletes Line)
- **Owner:** re-capture `docs/assets/01-03*.png`: the Studio now opens with the Factory Run Ledger, 7 tasks with generated/curated badges, and a KPI tile without the "/ 5" cap.
- **Review P2 fixes (Claude, 3 Dec, done):**
  - The upstream `main` guard fails closed and records the checked SHA; `generate --fetch-upstream` refreshes `main`.
  - The standard Grading Rules footer is always applied, with the model's rules kept below it. It was applied to both generated tasks.
  - Head B is told not to assert annotations.
  - The #4 `hard` labels are in `task.toml` and the blueprints.
  - Live HTTP model calls are opt-in via `FORGEBENCH_ALLOW_LIVE_HTTP`.
  - All 4 edited tasks were re-linted and Docker-verified.

## Add-ons Track (Merged into `main`) — details: `docs/ADDONS-STATUS.md`
- **12-Task Multi-Repo Evidence:** Orthogonality `12/12` diagonal, `0/588` off-diagonal F2P across `92` same-repo pairs (`10*9 + 2*1`), `0/76` control (`orthogonality.json`); `12` SWE-bench rows (`forgebench.swebench.jsonl`); `0` contamination hits on all `5` click generated + `2` marshmallow tasks (`10` curated click hits, `contamination.json`).

## Escalations for Claude Code (`surgical-debugger` — 2-Strike Rule Only)
- None currently.

## Claude Usage Log (Claude Pro 5h + Weekly Cap — Opus: Architecture/Judging | Sonnet: Everything Else)
| Hour | Window | Model | Task | Size (S/M/L) |
| :--- | :--- | :--- | :--- | :--- |
| H0 | W1 | `sonnet` | Kickoff check (`/hooks`, `/usage`) | S |
| — | — | `opus` | Gate fix: `verify.sh` ARG_MAX crash from `.cache/harbor-runs` test scan | S |
| H18 | — | `sonnet` | H18 contract-diff gate + `instruction.md` leak/underspec review (read-only) | S |
| Slice+ | W? | `opus` | Full review + P0 honesty fixes (mutation score, novelty, MiniMax scores, README) | L |
| Slice+ | W? | `opus` | P1: spec-to-test gaps + grader hardening, Docker hack probes | L |
| Slice+ | W? | `opus` | Offline/fallback ZIP exports == on-disk `harbor_tasks/<slug>/` (branch `claude/jovial-payne-262b1b`) | M |
| Slice+ | — | `opus` | Integrate `init-9dc6ec` + `jovial-payne-262b1b` onto main (6 conflicts) + Docker re-verify | M |
| Slice+ | — | `opus` | MiniMax eval fix: reasoning budget + `reasoning_effort`, real error reasons | M |
| Slice+ | — | `opus` | Reasoning-effort eval matrix + token cost; 2 recording runs (~$0.13) | M |
| Slice+ | — | `opus` | State check, explainer-video review, factory-pivot scope (`docs/FACTORY-PIVOT.md`) | M |
| Pivot | — | `opus` | Add-ons track A1–A8 on `claude/factory-addons` (orthogonality, export, difficulty, contamination, Studio panels, Harbor CI, profile) | L |
| Pivot | — | `opus` | End-to-end review of merged `main` + P0/P1/P2 fixes (README/SPEC pivot copy, Factory Run Ledger panel, KPI `/5`, demo replays generated tasks, upstream guard, footer, difficulty, live-HTTP opt-in), merged to `main` | M |
| Pivot | — | `opus` | Observability/logging assessment (read-only): no generic stack; optional per-attempt raw I/O trace, post-freeze | S |
| Pivot | — | `opus` | Judge audit vs. rubric (`7.6/10`, verified tests/regen/Docker/SSE) + `docs/SCORE-PLAN.md` for Antigravity | M |
| Pivot | — | `opus` | Task-types design: bug fix / refactor / business-language + ambiguity, black-box, helper-mutation gates (`docs/TASK-TYPES-PLAN.md`) | M |
| Pivot | — | `opus` | Multi-agent orchestration design: Router → specialists → gates (veto) → Judge → policy → human (`docs/ORCHESTRATION-PLAN.md`); absorbs the per-attempt trace request | M |
| Pivot | — | `opus` | Scaler multi-agent review → ORCHESTRATION-PLAN Part G (boundaries, visibility, governance) + Judge rubric definitions, grounding map, P13, journey line, `--simulate` | M |
| Pivot | — | `opus` | Rest of the scaler course → ORCHESTRATION-PLAN Part H (H1–H8) + P14 | M |
| Pivot | — | `opus` | Final review → ORCHESTRATION-PLAN FINAL v1.0: schedule, tiers, owners, `--orchestrated` flag, P15 + rule order, G2/G1/G5/G11/H1/H4/H5/H7 fixes | M |
| Pivot | — | `opus` | v1.1: Groq free tier kept; H7 provider registry + dormant Gemini provision, authors fixed to MiniMax | S |
| Pivot | — | `opus` | v1.2: Gemini paid tier with `$10` cap for checking roles (Router, ambiguity solvers, calibrated Judge) | S |

## Recent Decisions & Verified Outcomes
- **[12-Task Multi-Repo Suite (`5` Curated Click + `5` Gen Click + `2` Gen Marshmallow)]:** Added W3 click tasks (`click-ranked-help-ordering`, `click-byte-size-param-type`, `click-at-least-one-option-requirements`) covering all 5/5 click dimensions; all 3 Docker `nop=0.0`/`oracle=1.0`.
- **[Live Factory Runs (`MiniMax-M3`, `reasoning_effort=medium`)]:** Click Run 1 (`5→2`, `$0.8392`), Click Run 2 (`8→3`, `$1.9558`); Marshmallow Run 1 (`8→1`, `$1.4330`), Run 2 (`4→0`, 1 placeholder-disqualified, `$0.2644`), Run 3 (`4→1`, `$0.5507`).
- **[Hardening & Eval Baseline (`docs/EVAL-MATRIX.md`)]:** Hardened `tests/grade.py` (`3/3` Docker hack probes -> `0.0`); v2 M3.1-Flash unified-diff matrix recorded for 7 click tasks (~`$0.28`), v3 edit-blocks eval next in W4.
