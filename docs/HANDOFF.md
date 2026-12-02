# Dual-Agent Handoff Log (Antigravity <-> Claude Code)

Keep this file under 80 lines. Overwrite resolved blocks so neither agent burns quota reading stale history.

## Current Milestone & Live Links
- **Phase:** Vertical Slice Verified (5x Harbor `0.25.0` Docker Tasks + Studio UI + Browser QA) -> Tag `slice`
- **Last Gate (`./scripts/verify.sh`):** PASS (`VERIFY_SUBMIT=1 FORGEBENCH_REQUIRE_5_TASKS=1` with Node 22 on `PATH`) · **Tag:** `slice`
- **Staging / Live URL:** Unified FastAPI + Vite Studio (`http://127.0.0.1:8000`; HF Spaces `Dockerfile` updated for clean git clone of `click@cf19179`, pending remote deploy)
- **Sponsor / Model API Ping:** PASS (`MiniMax-M3.1-Flash` at `https://api.minimax.io/v1`; `max_retries=0` hard `10000ms` timeout + seeded fallback verified in `backend/cli.py`)
- **Screenshots (`docs/assets/`):** `01-hero.png`, `02-workflow.png`, `03-result.png` verified via `browser` (`1440x900` + `390x844`, 0 console errors, 0 failed HTTP requests)

## Active Locks (Next Owner Action)
- **Pending merge → `main`: branch `claude/integrate-review-fixes`** (main `40012d8` + `init-9dc6ec` P0/P1 review fixes + `jovial-payne-262b1b` runnable exports). Re-verified on it: `test-gate` 96/0, `VERIFY_SUBMIT=1 FORGEBENCH_REQUIRE_5_TASKS=1` PASS (root 8, frontend 6, backend 12), `sync_frontend_seed.py --check` OK, `harbor lint` 5/5, Docker `nop=0.0`/`oracle=1.0` 5/5, reward-hack probes 2/2 → `0.0`. Old `init`/`jovial` worktrees still hold their uncommitted copies; don't resume work there.
- **Next Milestone (H32 Feature Freeze):** Create/lock `DEMO-SCRIPT.md` (120s walkthrough) + HF Spaces Docker deploy, then tag `freeze`.

## Requests (Cross-Lock Edits — Owner Applies & Deletes Line)
- **Owner (needs `MINIMAX_API_KEY`):** record REAL MiniMax scores: `EXTERNAL_TIMEOUT_MS=120000 .venv/bin/python -m backend.cli validate --eval --export-seed seed/demo-data.json && python3 scripts/sync_frontend_seed.py`. Until then the Studio shows MiniMax as "not evaluated" and `/api/eval/run` returns `409`. Run it in a checkout with `.env` (CLI reads `<repo root>/.env`; the Claude worktree has none), i.e. from the main checkout once branch `claude/integrate-review-fixes` is merged. Required for the demo video: the Eval Arena always sends `demoMode: true`, so it only replays recorded runs.
- **Worker 1 (risk, not fixed):** `python -m backend.cli generate` synthesis heads (`synthesizer.py` `max_tokens=2200`/`1800`, no `reasoning_effort`, 10s cap) hit the same M3-family reasoning problem as the eval did, so live generation very likely always falls back to curated blueprints. Apply the eval fix pattern there if live generate is shown in the demo.
- **Owner:** re-capture `docs/assets/01-03*.png` after the real eval is recorded (current shots show the old `3/3` mutants + invented MiniMax scores). `docs/SPEC.md` still says "3x/3/3 mutants" (frozen; `architect` to amend).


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

## Recent Decisions & Verified Outcomes
- **[H1-H4 Baseline `31d405b`]:** Locked `pallets/click@8.5.1` (`cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`), Harbor `0.25.0` (`schema_version="1.4"`, `network_mode="no-network"`), frozen schemas, and `MiniMax` `10s` guard.
- **[5x Docker-Verified Harbor Tasks (`harbor_tasks/` + `seed/demo-data.json`)]:**
  - `click-mutex-option-groups` (`constraints`): `nop=0.0`, `oracle=1.0`, `P2P=2434/2434`, `F2P=6/6`, `mutants=11/12`, `novelty=0.83`, MiniMax: not yet recorded
  - `click-duration-paramtype` (`param_types`): `nop=0.0`, `oracle=1.0`, `P2P=2434/2434`, `F2P=6/6`, `mutants=11/12`, `novelty=0.96`, MiniMax: not yet recorded
  - `click-grouped-help-sections` (`formatting`): `nop=0.0`, `oracle=1.0`, `P2P=2434/2434`, `F2P=6/6`, `mutants=9/10`, `novelty=0.95`, MiniMax: not yet recorded
  - `click-command-lifecycle-hooks` (`lifecycle`): `nop=0.0`, `oracle=1.0`, `P2P=2434/2434`, `F2P=6/6`, `mutants=10/12`, `novelty=0.83`, MiniMax: not yet recorded
  - `click-runner-transcript-json` (`testing`): `nop=0.0`, `oracle=1.0`, `P2P=2434/2434`, `F2P=6/6`, `mutants=10/10`, `novelty=0.96`, MiniMax: not yet recorded
- **[P1 Validity Fixes (Claude review)]:** `instruction.md` for mutex, duration and transcript now states every behavior the F2P tests assert (exact messages, completion presets, resolved `history` args/prog_name), plus a shared Grading Rules footer. `tests/test.sh` now runs the hardened `tests/grade.py` with `tests/integrity.json`. Re-verified in Docker: all 5 tasks `nop=0.0` / `oracle=1.0`. Two "implement nothing" hacks scored `1.0` on the old grader and `0.0` on the new one (`scripts/probe_reward_hacks.sh`).
- **[Runnable Exports (Claude)]:** Every export path now ships the exact on-disk package. `scripts/sync_frontend_seed.py` embeds each `harbor_tasks/<slug>/` file map in `seedSnapshot.ts` (`SEED_TASK_FILES`), and the offline `zipExport.ts` writes only those files, with the suite under `<slug>/` like the backend. The backend returns `409` instead of synthesizing a partial package when a task dir is missing. **After ANY edit under `harbor_tasks/`, re-run `python3 scripts/sync_frontend_seed.py`**, or the drift and parity tests fail. Both branches are now integrated on `claude/integrate-review-fixes` and the sync has been re-run.
- **[P0 Honesty Fixes (Claude review)]:** Mutation check now evaluates up to 12 mutants and reports killed/total (survivors listed; gate `>=3` killed). Novelty is unclamped and pairwise against all other tasks. Removed hardcoded `fallback_minimax_reward`; only real recorded `validate --eval` runs are shown (seed `candidatePatch` + `evalFallbackUsed: false`). The demo upstream guard checks the contract's real symbols. The frontend fallback is generated from the seed (`scripts/sync_frontend_seed.py`). README discloses the 5 curated blueprints.
- **[Synthesis & Dockerfile Hardening]:** Enforced `max_retries=0`, AST-prioritized line-numbered excerpts, and `fuzzy_apply=True` only for noisy MiniMax candidate patches; updated `Dockerfile` to clone `pallets/click@cf19179` cleanly without `.cache/` in build context.
- **[Gate Fix — `verify.sh` ARG_MAX]:** `VERIFY_FAST=1` crashed (`.venv/bin/python: Argument list too long`, rc=126) because the `test_*.py` scan put every hit from `.cache/harbor-runs/*` click copies and `.claude/worktrees/` into `PYTHONPATH` (~151 KB). Now prunes `.cache`/`.claude` in the test scan and de-duplicates test roots (413 bytes), and also excludes them in `compileall -x` and placeholder `SKIP_DIRS`. Root `pyproject.toml` and `backend/pytest.ini` set `norecursedirs` (+`harbor-runs`). `backend/pytest.ini` used TOML list syntax, so `testpaths` was ignored and pytest searched recursively; now valid INI. `test-gate.sh` screenshot fixture now drops the kit's real `docs/assets` (was a false FAIL). Gate 95/0; fast verify on main tree passes.
- **[H18 Contract Gate — PASS]:** `schemas.py` is unchanged since `31d405b`. `contracts.ts` matches it field-for-field (13 models + `VariationDimension`). The only change since freeze is `str`→`string` in 6 fields, a TS compile fix. `seed/demo-data.json` validates against `TaskPackageDetail`. Leak check: no patch internals in any `instruction.md`. Two tasks were UNDERSPEC (fixed, next entry).
- **[H18 P1/P2 Fixes & Re-Verification — PASS]:** Synced `click-duration-paramtype` ordered presets and `click-runner-transcript-json` error substrings across `harbor_tasks/*/instruction.md`, `backend/factory/blueprints.py`, and `seed/demo-data.json` (5/5 parity); synced `docs/SPEC.md` §4 (`harbor_tasks/`, SSE events, and all API routes). Re-ran `harbor lint`, Docker `nop=0.0`/`oracle=1.0` for both tasks, and `VERIFY_SUBMIT=1 FORGEBENCH_REQUIRE_5_TASKS=1 bash scripts/verify.sh` (root 7, frontend build + 4 smoke, backend 9).
- **[MiniMax Eval Fix (Claude, edited Worker 1 `synthesizer.py` + `.env.example` at user request)]:** `validate --eval` always reported UNAVAILABLE. Cause: M3.1-Flash always reasons before answering (thinking cannot be disabled, API error 2013). It timed out at 10s, and with a 180s cap it used all 3200 tokens reasoning (`finish=length`, empty content). The eval call now sends `reasoning_effort` (`MINIMAX_REASONING_EFFORT`, default `low`, ~30s) with `MINIMAX_EVAL_MAX_TOKENS` (default 8000). The fallback error names the real reason (no key / exception class / no diff). Extraction strips `*** Begin/End Patch` wrapper lines. The scorer is sound: the reference `feature.patch` scores 1.0 (2434/2434, 6/6) through the same `evaluate_patch_in_worktree` path. The first real M3.1-Flash candidate on `click-runner-transcript-json` scored 0.0 because its diff's context lines don't match `testing.py` (patch does not apply). That is a real model result.
- **[Reasoning-Effort Eval Matrix (Claude) — NOT yet recorded in seed]:** `validate --eval --efforts low,medium,high,xhigh --eval-report docs/EVAL-MATRIX.md` stores `evalMatrix` per task, with reward, outcome, tokens (incl. reasoning) and est. cost at list price $0.15/$0.60 per 1M. Run 1 (old prompt): 0/20; reasoning tokens scale with effort (low 5.9k → xhigh 81k total), total ~$0.12, 12¾ min; most replies mixed `git diff` with apply_patch syntax. Format-only rules were added once. Run 2 (`low` only, scratch): the format now parses, but 4/5 patches fail on context mismatch and 1 hit the 8k ceiling. Cause: the model sees only 9,000 chars of excerpts (~70–220 lines per file), so it edits unseen code (e.g. `core.py:1139` 0% shown). Open decision: give full target files, or publish the zeros with outcomes. `seed/demo-data.json` still has no eval.
