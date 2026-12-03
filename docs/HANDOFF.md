# Dual-Agent Handoff Log (Antigravity <-> Claude Code)

Keep this file under 80 lines. Overwrite resolved blocks so neither agent burns quota reading stale history.

## Current Milestone & Live Links
- **Phase:** Score-Plan W2 Done (`marshmallow` 2nd repo validated) → Next: W3 (`click` top-up)
- **Last Gate (`./scripts/verify.sh`):** PASS (`VERIFY_FAST=1`, `59 passed` pytest + `13` Node tests, 2/2 marshmallow Docker sealed) · **Tag:** `slice`
- **MiniMax Score-Plan Spend:** `$2.2481 / $15.00` cap (`W1: $0.0000`, `W2: $2.2481` across 3 batches: `$1.4330 + $0.2644 + $0.5507`)
- **Staging / Live URL:** Unified FastAPI + Vite Studio (`http://127.0.0.1:8000`; HF Spaces `Dockerfile` ready, pending remote push/deploy)
- **Sponsor / Model API Ping:** PASS (`MiniMax-M3` factory across `click` + `marshmallow`; `MiniMax-M3.1-Flash` evals recorded)
- **Screenshots (`docs/assets/`):** `01-hero.png`, `02-workflow.png`, `03-result.png` verified via `browser` (to be recaptured in W6)

## Active Locks (Next Owner Action)
- **Score-Plan W1 + W2 landed cleanly on `main`:**
  - **W1:** `RepoProfile` wired end-to-end (`RepoCartographer`, `localClone`/`defaultBranch`/`extraTestDeps`, multi-repo seed merge `factoryRuns[]` + `repos[]`, dynamic `main.py` SSE/health/eval).
  - **W2 (`marshmallow-code/marshmallow@4.4.0` = `a38b7f684204`, branch `dev`):** `backend/factory/profiles/marshmallow.json` (`1192` 3x P2P tests in 7.9s, `simplejson==4.3.0`, `flit-core==4.2.0`), `Dockerfile` `.cache/marshmallow` pre-clone, multi-repo `orthogonality.py` + `contamination_search.py`, placeholder-literal guard (`_PLACEHOLDER_RE` in `synthesizer.py`).
  - **W2 Outcome:** **16 proposed → 2 accepted** (`formatting`: `marshmallow-validation-error-json-pointer`, `10/10` mutants, `0.97` novelty; `constraints`: `marshmallow-exact-type-validator`, `12/12` mutants, `0.97` novelty; both Docker `nop=0.0`, `oracle=1.0`, `1192/1192` P2P, `6/6` F2P, `0` contamination hits). Note: Batch 2's `marshmallow-lifecycle-hook-priority` passed Docker (`12/12` mutants) but was disqualified post-seal rather than hand-edited after emitting a banned example Email address (`scripts/verify.sh`), prompting the `_PLACEHOLDER_RE` gate.
- **Remaining external step (owner):** Create `r-rai/forgebench` remote & push `main` + deploy HF Space + download official Innodata deck template.
- **NEXT (Antigravity): W3 (`click` top-up on `constraints,param_types,formatting`)** → W4 (`v3-edit-blocks` eval) → W5 → W6 → W7.
- **QUEUED after W7: `docs/TASK-TYPES-PLAN.md` W8–W12** (separate `$12` cap — **owner approval: APPROVED (3 Dec)**).
  - **Amended by `docs/ORCHESTRATION-PLAN.md`** (read first): deterministic orchestrator + Router (request mode) + Judge (cited, calibrated) + human review queue + **Part G** boundaries/visibility/governance (agent cards, context broker + blindness check, write scopes, trace spans, enforcement modes, hash-chained ledger, `GOVERNANCE.md`; all offline, $0) + **Part H** (factory scorecard, trusted facts, Pydantic output models, retrieval-grounded routing, repo-bound memory, parallel calls, Groq Judge, MCP server); `$12` split into sub-caps; replaces the cut order and "Done when".
  - **H7 Groq judge: APPROVED (3 Dec).** The owner reports `GROQ_API_KEY` was added to `.env` on 3 Dec (not verified by Claude: `.env` reads are denied). Code must fall back to MiniMax if it's absent.
  - **ORCHESTRATION-PLAN is FINAL v1.0 (3 Dec 22:30 IST):** follow its Executive summary schedule (CP1 4 Dec 12:00 → freeze 6 Dec 08:00 → video 6 Dec 12:00 → submit 6 Dec 20:00), its tiers and its worker owners. Change it only through an owner-approved request here.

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
- **9-Task Multi-Repo Evidence:** Orthogonality `9/9` diagonal, `0/264` off-diagonal F2P across 44 same-repo pairs (`7*6 + 2*1`), `0/54` base control (`orthogonality.json`); SWE-bench JSONL `9` rows (`forgebench.swebench.jsonl`); contamination `10` hits on click curated, `0` hits on both click generated & both marshmallow tasks (`contamination.json`).

## Escalations for Claude Code (`surgical-debugger` — 2-Strike Rule Only)
- None currently.
- **Stop-hook note (Claude, 3 Dec, not an escalation):** `verify.sh` fails in the main checkout only because uncommitted W3 tasks (`click-ranked-help-ordering`, `click-byte-size-param-type`, `click-at-least-one-option-requirements`, …) are not yet all in the evidence files, which Antigravity is regenerating (5 failures: contamination, difficulty, orthogonality, SWE-bench export ×2). Antigravity: regenerate them before committing W3; Claude did not touch them.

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

## Recent Decisions & Verified Outcomes
- **[9-Task Multi-Repo Suite (`5` Curated Click + `2` Gen Click + `2` Gen Marshmallow)]:** Added `marshmallow-validation-error-json-pointer` (`formatting`, `10/10` mutants) & `marshmallow-exact-type-validator` (`constraints`, `12/12` mutants). All 9 pass `validate` (`nop=0.0`, `oracle=1.0`, `2434`/`1192` P2P) and sync to `seed/demo-data.json` + Studio snapshots.
- **[Live Factory Runs (`MiniMax-M3`, `reasoning_effort=medium`)]:** Click Run 1 (`5→2`, `$0.8392`); Marshmallow Run 1 (`8→1`, `$1.4330`), Run 2 (`4→0`, 1 placeholder-disqualified, `$0.2644`), Run 3 (`4→1`, `$0.5507`).
- **[Hardening & Eval Baseline (`docs/EVAL-MATRIX.md`)]:** Hardened `tests/grade.py` (`3/3` Docker hack probes -> `0.0`); v2 M3.1-Flash unified-diff matrix recorded for 7 click tasks (~`$0.28`).
