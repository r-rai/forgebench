# Dual-Agent Handoff Log (Antigravity <-> Claude Code)

Keep this file under 80 lines. Overwrite resolved blocks so neither agent burns quota reading stale history.

## Current Milestone & Live Links
- **Phase:** **Submission sprint (4–6 Dec): execute `docs/SUBMISSION-PLAN.md` S0–S10 in order.** Scope (owner, 4 Dec): submission suite = `11` click feature tasks; marshmallow = reusability proof; bug-fix = disclosed extension outside Track 1 scope.
- **Last Gate (`VERIFY_SUBMIT=1 bash scripts/verify.sh`):** PASS (`89` root + `68` backend = `157` pytest, `21` Node tests, `tsc`, `vite build`, `README`/assets clean, `variation_matrix.py --check` PASS, `harbor lint` `19/19` PASS, `114/114` Docker repeatability `0.000` var, curated SHA `bdd630ca9cb6`) — clean-checkout auto-clones `.cache/{click,marshmallow}` on demand.
- **Docker Harbor Gate:** `19/19` PASS (`13/13` `click` `P2P=2434/2434` + `6/6` `marshmallow` `P2P=1192/1192`; all `nop=0.0` / `oracle=1.0`)
- **Budgets:** MiniMax v1 `$5.0431` · **v2 W8–W12 MiniMax:** `$7.2572 / $12.00` (+ v3 M4 evals; `$12.3003` scorecard ledgers; W10 bugfix `$0.4323 / $3.50`; W11 refactor `$1.9617 / $2.00`) · **Gemini:** `$1.3383` ledgers + `$0.3124` calibrations = `$1.6507 / $10.00` · **Groq:** `$0.00`
- **Staging / Live URL:** Unified FastAPI + Vite Studio (`http://127.0.0.1:8000`; `1440x900` & `390x844` E2E verified via `browser` subagent, `0` console/HTTP errors)
- **Screenshots (`docs/assets/`):** `01-hero.png`, `02-workflow.png`, `03-result.png` refreshed & host-verified (`Bugfix base.patch` + `By type:` + `Variation Matrix Coverage`)

## Active Locks & Final W12 Freeze Summary
- **Harbor Inventory (`19` tasks; R8 difficulty/tags & bugfix footers synced, Docker re-verified):** `pallets/click@8.5.1` (`13` = `5` curated + `6` feature + `2` bugfix) · `marshmallow-code/marshmallow@4.4.0` (`6` = `4` feature + `2` bugfix) · SWE-bench `19` rows (`exports/forgebench.swebench.jsonl`).
- **Variation Matrix (`seed/evidence/variation.json`):** `19` tasks across `14` cells (`15` feature, `4` bugfix | `12` technical, `7` business | `13` click, `6` marshmallow).
- **Eval Difficulty (`19/19`, `seed/evidence/difficulty.json`):** `6 reject / 5 easy / 1 medium / 7 hard` · **`feature` (`15/15`):** `6R/5E/1M/3H` (`0/3` hard format-limited) · **`bugfix` (`4/4`):** `0R/0E/0M/4H` (`4/4` format-limited on 1-shot edit blocks vs symptom-only bug reports + `base.patch`).
- **Scorecard (`seed/evidence/factory-scorecard.json`):** `31` runs, `91 proposed → 14 accepted` (`15.38%` yield) · `feature 64→10`, `bugfix 13→4 (30.77%)`, `refactor 14→0` (Tier 2 cut cleanly at `$1.9617 / $2.00` sub-cap without touching `$1.50` reserve; request-mode bugfix/refactor execution cut per Tier 2).
- **Quality Proofs:** `114/114` Docker repeatability (`0.000` var, identical SHA-256) · `19/19` diag / `0/799` off-diag orthogonality · `0` contamination hits · `29/43/0` blindness · `4/4` bugfix leak probes PASS · `3/3` reward hacks `0.0`.
- **Owner Remaining Checklist:** S0 publish (public repo + push `main` + move `freeze` tag to `main`) · deck + 120s video script with Claude in a new chat after S7 hand-back · record video `6 Dec 12:00 IST` · submit `6 Dec 21:55 IST`.

## Claude E2E Review of `d0c2320` (4 Dec, Opus) — All R1–R8 Resolved
- **Verified OK:** Docker nop `0.0`/oracle `1.0` re-run by Claude on 3 tasks (2 bugfix + `marshmallow-semver-validator`); click `8.5.1` / marshmallow `4.4.0` tags match the pinned SHAs; `base.patch` is applied, deleted and the git history reset in the image; `25/26` v2 ledgers replay exactly; Studio has `0` console errors; 1 request-mode task sealed end to end.
- **Resolved R1–R8:** All 8 items fixed across separate commits (`R1`–`R8`): on-demand `.cache/` clone + `simplejson`, fresh-clone README Quickstart, fail-closed `P1` `gates_not_run`, bugfix `revise_skipped` -> `P10` escalate + `review.json` + `"Escalated / not completed"`, 31-run Scorecard Studio headline, 26-ledger replay suite (`25` exact + `1` disclosed `P13->P10`), complete README Disclosed Cuts, and `task.toml` difficulty/`saturated` tags + bugfix `"Fix the bug"` footers + Docker/SHA refresh.

## Finale Backlog (owner, 4 Dec: only if selected for the finale; do NOT start before submission)
- **B1 Judge score spread:** The Judge's 1–5 scale works almost as pass/fail. `66/84` scores across all `15` Judge calls are `5`; `5/7` accepted items got `5` on all six criteria (the other 2 had some `4`s), so the Studio shows "Judge 5.0" on nearly everything. Calibration has only `4` clean items, and the Judge accepted `2` (`cleanAcceptRate 0.50`, hence advisory). Plan: anchored rubric (5 = exceptional, with a written example per score), a larger calibration set with ≥10 clean items, a score histogram in `judge-calibration.json`, and moving P9 to `enforce` once `cleanAcceptRate ≥ 0.75`. Needs new Gemini spend: get an owner budget line first.
- **B2 Demo stream:** `/api/factory/generate/stream` still replays the 5 legacy stages; for the finale, show Router → Specialist → Gates → Judge → Policy from a recorded v2 ledger (`request --simulate`).

## Requests (Cross-Lock Edits — Owner Applies & Deletes Line)
- None currently.

## Escalations for Claude Code (`surgical-debugger` — 2-Strike Rule Only)
- None currently.

## Claude Usage Log (Claude Pro 5h + Weekly Cap — Opus: Architecture/Judging | Sonnet: Everything Else)
| Hour | Window | Model | Task | Size (S/M/L) |
| :--- | :--- | :--- | :--- | :--- |
| H0–H18 | W1 | `sonnet` | Kickoff check, H18 contract-diff + leak/underspec review | S×2 |
| Slice+ | — | `opus` | Gate fix, P0/P1 fixes, ZIP parity, branch integration, eval matrix, `FACTORY-PIVOT` | L×2, M×4, S |
| Pivot | — | `opus` | Add-ons A1–A8, merged `main` review/P0–P2 fixes, rubric audit (`7.6/10`) + `SCORE-PLAN` | L, M×2, S |
| Pivot | — | `opus` | `TASK-TYPES-PLAN`, `ORCHESTRATION-PLAN` v1.0 (Parts G/H) → v1.1 → v1.2 (Gemini `$10` cap) | M×4, S×2 |
| Freeze | — | `opus` | E2E review of W5–W12 `main` (`d0c2320`): gates, Docker spot-check, replay, Studio, policy probes → R1–R8 (read-only, no code edits) | M |
| Freeze | — | `opus` | Judge review of `main` (`dcf63bb`): fresh-clone tests 157/157, `VERIFY_SUBMIT` PASS, Docker quickstart + 2 nop/oracle spot-checks OK; flagged repo-rule compliance + missing public repo (read-only) | M |

## Recent Decisions & Verified Outcomes
- **GET `/api/tasks` Fix:** Forwarded `taskType` & `instructionStyle` on `TaskPackageSummary` in `backend/app/main.py`, unlocking `bugfix (4)` & `business (7)` Studio filter pills + assertions in `test_smoke.py`.
- **W12 Freeze Polish:** Merged eval matrices into `docs/EVAL-MATRIX.md`, updated `README.md` / `DECK-OUTLINE.md` / `STORYBOARD.md` with honest Tier 2 cuts & calibrated Gemini (`feature` `0.9375/0.50`, `bugfix` `0.75/0.50`, Router `12/12` raw / `11/12` final).
