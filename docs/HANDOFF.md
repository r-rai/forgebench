# Dual-Agent Handoff Log (Antigravity <-> Claude Code)

Keep this file under 80 lines. Overwrite resolved blocks so neither agent burns quota reading stale history.

## Current Milestone & Live Links
- **Phase:** Score-Plan W1 Done (RepoProfile fully wired, click-specific code removed) → Next: W2 (`marshmallow`)
- **Last Gate (`./scripts/verify.sh`):** PASS (`VERIFY_FAST=1`, `58 passed` pytest, byte-identity guard PASS) · **Tag:** `slice`
- **MiniMax Score-Plan Spend:** `$0.0000 / $15.00` cap (`W1: $0.0000`)
- **Staging / Live URL:** Unified FastAPI + Vite Studio (`http://127.0.0.1:8000`; HF Spaces `Dockerfile` ready, pending remote push/deploy)
- **Sponsor / Model API Ping:** PASS (`MiniMax-M3` factory + `MiniMax-M3.1-Flash` evals recorded for all 7 tasks)
- **Screenshots (`docs/assets/`):** `01-hero.png`, `02-workflow.png`, `03-result.png` verified via `browser` (`1440x900` + `390x844`, 0 console errors, 0 failed HTTP requests)

## Active Locks (Next Owner Action)
- **All P0/P1/P2 review fixes landed on `main`:**
  - `RepoProfile` (`--profile click`) wired across `cartographer.py`, `verifier.py`, `packager.py`, `synthesizer.py`, `cli.py` behind a byte-identity guard (`tests/test_profile.py`).
  - Factory reliability: Round 2 resample on single-head failures, trailing-whitespace unique edit matching, bounded repair history, `_WORKTREE_LOCK`, closed-loop `--feedback review.json`, real live-HTTP `harbor lint` + CORS + SSE streaming.
  - Grader hardened (`grade.py`): rejects symlinks, root `*.py` shadows, tampered `.egg-info`, unchecked `pip install`, and spoofed stdout counts (`3/3` Docker reward-hack probes -> `0.0`); all 7 tasks Docker-verified (`nop=0.0`, `oracle=1.0`).
  - All 7 tasks evaluated across `low,medium,high,xhigh` (`docs/EVAL-MATRIX.md`) + Studio ZIP assets code-split (`seedFilesSnapshot.ts`).
- **Remaining external step (owner):** Push to GitHub remote (`harbor.yml` CI) + deploy Hugging Face Space + build official Innodata PDF deck.
- **SCORE-PLAN W1 complete (Antigravity):** `RepoCartographer`, `localClone`/`defaultBranch`/`extraTestDeps` in `profile.py`, profile-scoped `cli.py` + multi-repo additive seed export, dynamic `main.py` SSE/health/eval, `packager.py` + `synthesizer.py` package-agnostic, `test_all_profiles_load_cleanly`.
- **NEXT (Antigravity): W2 (`marshmallow`)** under `$15` total MiniMax cap.
- **QUEUED after W7: `docs/TASK-TYPES-PLAN.md` W8–W12** (bug fix, refactor, business-language + ambiguity gate).
  - Record W7's video and finalise its README numbers after W12.
  - Separate `$12` MiniMax cap: **owner approval: PENDING** (no live runs for W9–W11 until this reads APPROVED).

## Requests (Cross-Lock Edits — Owner Applies & Deletes Line)
- **Worker 1 (post-`freeze`, P3, only on the next live run you'd do anyway):** add a per-attempt raw trace to the Head A/B repair loops in `backend/factory/synthesizer.py`. Today only `repairs` survives. Write JSONL to `seed/evidence/` or a run-output directory, **never** `harbor_tasks/<slug>/` (byte-identity guard, `harbor lint`, sync). Per attempt: head, round, prompt/response SHA-256, parse/apply error fed back, gate outcome, tokens, latency. Exclude headers and the API key. Don't backfill accepted tasks.
- **Owner:** re-capture `docs/assets/01-03*.png`: the Studio now opens with the Factory Run Ledger, 7 tasks with generated/curated badges, and a KPI tile without the "/ 5" cap.
- **Review P2 fixes (Claude, 3 Dec, done):**
  - The upstream `main` guard fails closed and records the checked SHA; `generate --fetch-upstream` refreshes `main`.
  - The standard Grading Rules footer is always applied, with the model's rules kept below it. It was applied to both generated tasks.
  - Head B is told not to assert annotations.
  - The #4 `hard` labels are in `task.toml` and the blueprints.
  - Live HTTP model calls are opt-in via `FORGEBENCH_ALLOW_LIVE_HTTP`.
  - All 4 edited tasks were re-linted and Docker-verified.

## Add-ons Track (Merged into `main`) — details: `docs/ADDONS-STATUS.md`
- **7-Task Evidence Refreshed:** Orthogonality `7/7` diagonal, `0/252` off-diagonal F2P across 42 pairs, `0/42` base-commit control (`orthogonality.json`); SWE-bench JSONL `7` rows (`forgebench.swebench.jsonl`); difficulty `2` hard (format-limited) / `3` medium / `2` unlabelled generated (`difficulty.json`); contamination `10` hits across `42` queries (`0` hits on both generated tasks, `contamination.json`); Harbor CI matrix + Step 4 `profile.py` + `profiles/click.json` merged.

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

## Recent Decisions & Verified Outcomes
- **[7-Task Suite (`5` Curated + `2` Live Head 0 Generated, Docker-Verified)]:** `click-mutex-option-groups`, `click-duration-paramtype`, `click-grouped-help-sections`, `click-command-lifecycle-hooks`, `click-runner-transcript-json` (curated) + `click-command-exception-interceptor` (`lifecycle`, Round 1, `11/12` mutants, `0.74` novelty) & `click-testing-env-mutation-capture` (`testing`, Round 2 resample, `12/12` mutants, `0.71` novelty). All 7 pass `validate` (`nop=0.0`, `oracle=1.0`, `P2P=2434/2434`, `F2P=6/6`) and sync to `seed/demo-data.json` + `seedSnapshot.ts`.
- **[Step 0 & Steps 1–3 Live Runs (3 Dec, `MiniMax-M3`, `reasoning_effort=medium`)]:** Step 0 Outcome A (`2/2` accepted, `$0.2195`); Steps 1–3 (`docs/FACTORY-RUN.md`): `5 proposed → 2 accepted` (`$0.8392`; 3 rejections logged).
- **[MiniMax Eval Fix & Matrix (`docs/EVAL-MATRIX.md`)]:** M3.1-Flash candidate eval uses `reasoning_effort` (`low`, 8000+ max_tokens) + full target files; mean reward `0.20`/`0.40`/`0.17`/`0.20` across `low`/`medium`/`high`/`xhigh` (~`$0.22`).
- **[Hardening & Gate Fixes]:** Hardened `tests/grade.py` + `integrity.json` (`scripts/probe_reward_hacks.sh`); byte-identical offline/backend ZIPs (`sync_frontend_seed.py`); `verify.sh` ARG_MAX fix (`.cache`/`.claude` pruned).
