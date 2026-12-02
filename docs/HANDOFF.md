# Dual-Agent Handoff Log (Antigravity <-> Claude Code)

Keep this file under 80 lines. Overwrite resolved blocks so neither agent burns quota reading stale history.

## Current Milestone & Live Links
- **Phase:** Vertical Slice Verified (5x Harbor `0.25.0` Docker Tasks + Studio UI + Browser QA) -> Tag `slice`
- **Last Gate (`./scripts/verify.sh`):** PASS (`VERIFY_SUBMIT=1 FORGEBENCH_REQUIRE_5_TASKS=1` with Node 22 on `PATH`) · **Tag:** `slice`
- **Staging / Live URL:** Unified FastAPI + Vite Studio (`http://127.0.0.1:8000`; HF Spaces `Dockerfile` updated for clean git clone of `click@cf19179`, pending remote deploy)
- **Sponsor / Model API Ping:** PASS (`MiniMax-M3.1-Flash` at `https://api.minimax.io/v1`; `max_retries=0` hard `10000ms` timeout + seeded fallback verified in `backend/cli.py`)
- **Screenshots (`docs/assets/`):** `01-hero.png`, `02-workflow.png`, `03-result.png` verified via `browser` (`1440x900` + `390x844`, 0 console errors, 0 failed HTTP requests)

## Active Locks (Next Owner Action)
- **`main` @ `8a328cb`** (re-verified 3 Dec: `test-gate` 96/0, `VERIFY_SUBMIT=1 FORGEBENCH_REQUIRE_5_TASKS=1` PASS). No git remote yet.
- **FACTORY PIVOT (P0), two parallel tracks split by file. Read `docs/FACTORY-PIVOT.md` "Ownership" first.** The Innodata explainer video says judges score a reusable, non-hard-coded factory. Ours ships 5 hand-written click blueprints.
  - **Antigravity (main checkout), pivot core:** Step 0 gate, Steps 1–3, #5 #6 #7, ledger run. Owns `cli.py`, `synthesizer.py`, `packager.py`, `blueprints.py`, `test_smoke.py`, `demo-data.json`, `seedSnapshot.ts`.
  - **Claude `/goal` (branch `claude/factory-addons`), add-ons:** #1 #2 #3 #4 #10, #8 UI, profile module. New files only, plus `sync_frontend_seed.py` + a small `App.tsx` mount.
  - **Merge:** rebase add-ons onto main after the ledger run, then wire in Step 4 → M6–M9.
  - **Feature freeze:** 5 Dec 22:00.
  - **Step 0 (Antigravity) is the go/no-go gate, due end of 3 Dec:**
    - fix Heads A/B in `synthesizer.py:285-386`
    - Head A emits search/replace edit blocks, and `feature.patch` comes from `git diff`
    - `generate --live` on 2 curated contracts
  - MiniMax test spend is user-approved: ≤ $10 for the pivot core, ≤ $2 for add-ons. Claude's worktree uses a `.env` symlink and never reads it.
  - Record the Step 0 outcome (A/B/C) here.
  - The README eval write-up, headline level, deploy and screenshots wait on the gate.
  - The deck must use the official Innodata template.
- **Claude (on request only):** H30-style contract-diff gate on the pivot (no `schemas.py`/`contracts.ts` changes expected), the `architect` SPEC amendment, and `surgical-debugger` after 2 failed strikes.
- **Next Milestone (H32 Feature Freeze):** after the pivot gate, create/lock `DEMO-SCRIPT.md` (120s walkthrough) + HF Spaces Docker deploy, then tag `freeze`.

## Requests (Cross-Lock Edits — Owner Applies & Deletes Line)
- **Owner (re-record only if tasks change):** `EXTERNAL_TIMEOUT_MS=1200000 .venv/bin/python -m backend.cli validate --eval --efforts low,medium,high,xhigh --export-seed seed/demo-data.json --eval-report docs/EVAL-MATRIX.md && python3 scripts/sync_frontend_seed.py` from the main checkout (needs `.env`). About 12 min and ~$0.22. The Studio headline score is the `low` row (`MINIMAX_REASONING_EFFORT`); the Eval Arena replays these recorded runs (`demoMode: true`).
- **Owner:** re-capture `docs/assets/01-03*.png`: current shots show the old `3/3` mutants + invented MiniMax scores. Real MiniMax scores are now recorded; see `docs/EVAL-MATRIX.md`. `docs/SPEC.md` still says "3x/3/3 mutants" (frozen; `architect` to amend).

## Add-ons Track (`claude/factory-addons`, not merged) — details: `docs/ADDONS-STATUS.md`
- **Done (A1–A8, gates green, $0 MiniMax):** #1 orthogonality, #3 SWE-bench JSONL, #4 difficulty (evidence only), #10 contamination, #8 review UI + evidence panels, #2 `harbor.yml`, Step 4 profile module (not wired in).
- **Real numbers:** orthogonality diagonal 5/5, off-diagonal 0/120 F2P, base control 0/30. Contamination (2 Dec 19:56Z): 10 hits on 34 queries (`Duration` 7, `help_group` 2, `mutually_exclusive` 1); lifecycle and transcript 0. Difficulty: 2 hard (format-limited), 3 medium, 0 rejected.
- **Merge (after M5):** rebase onto main → re-run the 4 evidence scripts + seed sync → write #4 labels into `task.toml` + Docker re-verify → `--ff-only` main → wire the profile (M6). Needs the user: GitHub repo + push for `harbor.yml`, README badge.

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

## Recent Decisions & Verified Outcomes
- **[H1-H4 Baseline `31d405b`]:** Locked `pallets/click@8.5.1` (`cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`), Harbor `0.25.0` (`schema_version="1.4"`, `network_mode="no-network"`), frozen schemas, and `MiniMax` `10s` guard.
- **[5x Docker-Verified Harbor Tasks (`harbor_tasks/` + `seed/demo-data.json`)]:**
  - `click-mutex-option-groups` (`constraints`): `nop=0.0`, `oracle=1.0`, `P2P=2434/2434`, `F2P=6/6`, `mutants=11/12`, `novelty=0.83`, MiniMax low `0.00`
  - `click-duration-paramtype` (`param_types`): `nop=0.0`, `oracle=1.0`, `P2P=2434/2434`, `F2P=6/6`, `mutants=11/12`, `novelty=0.96`, MiniMax low `0.00`
  - `click-grouped-help-sections` (`formatting`): `nop=0.0`, `oracle=1.0`, `P2P=2434/2434`, `F2P=6/6`, `mutants=9/10`, `novelty=0.95`, MiniMax low `0.00`
  - `click-command-lifecycle-hooks` (`lifecycle`): `nop=0.0`, `oracle=1.0`, `P2P=2434/2434`, `F2P=6/6`, `mutants=10/12`, `novelty=0.83`, MiniMax low `0.00`
  - `click-runner-transcript-json` (`testing`): `nop=0.0`, `oracle=1.0`, `P2P=2434/2434`, `F2P=6/6`, `mutants=10/10`, `novelty=0.96`, MiniMax low `1.00`
- **[P1 Validity Fixes (Claude review)]:** `instruction.md` for mutex, duration and transcript now states every behavior the F2P tests assert (exact messages, completion presets, resolved `history` args/prog_name), plus a shared Grading Rules footer. `tests/test.sh` now runs the hardened `tests/grade.py` with `tests/integrity.json`. Re-verified in Docker: all 5 tasks `nop=0.0` / `oracle=1.0`. Two "implement nothing" hacks scored `1.0` on the old grader and `0.0` on the new one (`scripts/probe_reward_hacks.sh`).
- **[Runnable Exports (Claude)]:** Every export path now ships the exact on-disk package. `scripts/sync_frontend_seed.py` embeds each `harbor_tasks/<slug>/` file map in `seedSnapshot.ts` (`SEED_TASK_FILES`), and the offline `zipExport.ts` writes only those files, with the suite under `<slug>/` like the backend. The backend returns `409` instead of synthesizing a partial package when a task dir is missing. **After ANY edit under `harbor_tasks/`, re-run `python3 scripts/sync_frontend_seed.py`**, or the drift and parity tests fail. Both branches are now integrated on `claude/integrate-review-fixes` and the sync has been re-run.
- **[P0 Honesty Fixes (Claude review)]:** Mutation check now evaluates up to 12 mutants and reports killed/total (survivors listed; gate `>=3` killed). Novelty is unclamped and pairwise against all other tasks. Removed hardcoded `fallback_minimax_reward`; only real recorded `validate --eval` runs are shown (seed `candidatePatch` + `evalFallbackUsed: false`). The demo upstream guard checks the contract's real symbols. The frontend fallback is generated from the seed (`scripts/sync_frontend_seed.py`). README discloses the 5 curated blueprints.
- **[Synthesis & Dockerfile Hardening]:** Enforced `max_retries=0`, AST-prioritized line-numbered excerpts, and `fuzzy_apply=True` only for noisy MiniMax candidate patches; updated `Dockerfile` to clone `pallets/click@cf19179` cleanly without `.cache/` in build context.
- **[Gate Fix — `verify.sh` ARG_MAX]:** `VERIFY_FAST=1` crashed (`.venv/bin/python: Argument list too long`, rc=126) because the `test_*.py` scan put every hit from `.cache/harbor-runs/*` click copies and `.claude/worktrees/` into `PYTHONPATH` (~151 KB). Now prunes `.cache`/`.claude` in the test scan and de-duplicates test roots (413 bytes), and also excludes them in `compileall -x` and placeholder `SKIP_DIRS`. Root `pyproject.toml` and `backend/pytest.ini` set `norecursedirs` (+`harbor-runs`). `backend/pytest.ini` used TOML list syntax, so `testpaths` was ignored and pytest searched recursively; now valid INI. `test-gate.sh` screenshot fixture now drops the kit's real `docs/assets` (was a false FAIL). Gate 95/0; fast verify on main tree passes.
- **[H18 Contract Gate — PASS]:** `schemas.py` is unchanged since `31d405b`. `contracts.ts` matches it field-for-field (13 models + `VariationDimension`). The only change since freeze is `str`→`string` in 6 fields, a TS compile fix. `seed/demo-data.json` validates against `TaskPackageDetail`. Leak check: no patch internals in any `instruction.md`. Two tasks were UNDERSPEC (fixed, next entry).
- **[H18 P1/P2 Fixes & Re-Verification — PASS]:** Synced `click-duration-paramtype` ordered presets and `click-runner-transcript-json` error substrings across `harbor_tasks/*/instruction.md`, `backend/factory/blueprints.py`, and `seed/demo-data.json` (5/5 parity); synced `docs/SPEC.md` §4 (`harbor_tasks/`, SSE events, and all API routes). Re-ran `harbor lint`, Docker `nop=0.0`/`oracle=1.0` for both tasks, and `VERIFY_SUBMIT=1 FORGEBENCH_REQUIRE_5_TASKS=1 bash scripts/verify.sh` (root 7, frontend build + 4 smoke, backend 9).
- **[MiniMax Eval Fix (Claude, edited Worker 1 `synthesizer.py` + `.env.example` at user request)]:** `validate --eval` always reported UNAVAILABLE. Cause: M3.1-Flash always reasons before answering (thinking cannot be disabled, API error 2013). It timed out at 10s, and with a 180s cap it used all 3200 tokens reasoning (`finish=length`, empty content). The eval call now sends `reasoning_effort` (`MINIMAX_REASONING_EFFORT`, default `low`, ~30s) with `MINIMAX_EVAL_MAX_TOKENS` (default 8000). The fallback error names the real reason (no key / exception class / no diff). Extraction strips `*** Begin/End Patch` wrapper lines. The scorer is sound: the reference `feature.patch` scores 1.0 (2434/2434, 6/6) through the same `evaluate_patch_in_worktree` path. The first real M3.1-Flash candidate on `click-runner-transcript-json` scored 0.0 because its diff's context lines don't match `testing.py` (patch does not apply). That is a real model result.
- **[Reasoning-Effort Eval Matrix — RECORDED (`docs/EVAL-MATRIX.md`)]:** Run 3 used full target files plus format-only diff rules (M3.1-Flash, 5 tasks × 4 levels, 12¼ min, ~$0.22 at list $0.15/$0.60 per 1M). Mean reward: low 0.20, medium 0.40, high 0.17, xhigh 0.20. Solved 1/2/0/1 of 5; patches applied 2/2/1/1 of 5. The dominant failure is still a patch that does not apply. Single samples are noisy: `mutex @ low` solved in the check run, failed here. Two harness revisions were made, each once and disclosed in the report: run 1 (excerpts, no format rules) 0/20 on apply_patch-syntax mixing; run 2 (format rules, excerpts) parsed but mismatched context, because only ~70–220 lines per file were shown. `evalMatrix` lives only in the seed; the contracts are unchanged.
