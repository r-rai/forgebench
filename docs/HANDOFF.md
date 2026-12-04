# Dual-Agent Handoff Log (Antigravity <-> Claude Code)

Keep this file under 80 lines. Overwrite resolved blocks so neither agent burns quota reading stale history.

## Current Milestone & Live Links
- **Phase:** **W12 Complete — Feature Freeze Ready (`git tag freeze`, ahead of 6 Dec 08:00 IST)**
- **Last Gate (`VERIFY_SUBMIT=1 bash scripts/verify.sh`):** PASS (`62` root + `66` backend = `128` pytest, `20` Node tests, `tsc`, `vite build`, `README`/assets clean, `variation_matrix.py --check` PASS, `audit_blindness.py` `29/43/0`)
- **Docker Harbor Gate:** `19/19` PASS (`13/13` `click` `P2P=2434/2434` + `6/6` `marshmallow` `P2P=1192/1192`; all `nop=0.0` / `oracle=1.0`)
- **Budgets:** MiniMax v1 `$5.0431` · **v2 W8–W12 MiniMax:** `$7.2572 / $12.00` (+ v3 M4 evals; `$12.3003` scorecard ledgers; W10 bugfix `$0.4323 / $3.50`; W11 refactor `$1.9617 / $2.00`) · **Gemini:** `$1.3383` ledgers + `$0.3124` calibrations = `$1.6507 / $10.00` · **Groq:** `$0.00`
- **Staging / Live URL:** Unified FastAPI + Vite Studio (`http://127.0.0.1:8000`; `1440x900` & `390x844` E2E verified via `browser` subagent, `0` console/HTTP errors)
- **Screenshots (`docs/assets/`):** `01-hero.png`, `02-workflow.png`, `03-result.png` refreshed & host-verified (`Bugfix base.patch` + `By type:` + `Variation Matrix Coverage`)

## Active Locks & Final W12 Freeze Summary
- **Harbor Inventory (`19` tasks untouched since `fd5a8f5`):** `pallets/click@8.5.1` (`13` = `5` curated + `6` feature + `2` bugfix) · `marshmallow-code/marshmallow@4.4.0` (`6` = `4` feature + `2` bugfix) · SWE-bench `19` rows (`exports/forgebench.swebench.jsonl`).
- **Variation Matrix (`seed/evidence/variation.json`):** `19` tasks across `14` cells (`15` feature, `4` bugfix | `12` technical, `7` business | `13` click, `6` marshmallow).
- **Eval Difficulty (`19/19`, `seed/evidence/difficulty.json`):** `6 reject / 5 easy / 1 medium / 7 hard` · **`feature` (`15/15`):** `6R/5E/1M/3H` (`0/3` hard format-limited) · **`bugfix` (`4/4`):** `0R/0E/0M/4H` (`4/4` format-limited on 1-shot edit blocks vs symptom-only bug reports + `base.patch`).
- **Scorecard (`seed/evidence/factory-scorecard.json`):** `31` runs, `91 proposed → 14 accepted` (`15.38%` yield) · `feature 64→10`, `bugfix 13→4 (30.77%)`, `refactor 14→0` (Tier 2 cut cleanly at `$1.9617 / $2.00` sub-cap without touching `$1.50` reserve; request-mode bugfix/refactor execution cut per Tier 2).
- **Quality Proofs:** `114/114` Docker repeatability (`0.000` var, identical SHA-256) · `19/19` diag / `0/799` off-diag orthogonality · `0` contamination hits · `29/43/0` blindness · `4/4` bugfix leak probes PASS · `3/3` reward hacks `0.0`.
- **Owner Remaining Checklist:** Record 120s demo video (`6 Dec 12:00 IST`) · Request Claude `judge-auditor` pass (`6 Dec 16:00 IST`) · Push `main` + `freeze` tag to `r-rai/forgebench` & paste `docs/DECK-OUTLINE.md` onto official template · Submit (`6 Dec 20:00 IST`).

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

## Recent Decisions & Verified Outcomes
- **GET `/api/tasks` Fix:** Forwarded `taskType` & `instructionStyle` on `TaskPackageSummary` in `backend/app/main.py`, unlocking `bugfix (4)` & `business (7)` Studio filter pills + assertions in `test_smoke.py`.
- **W12 Freeze Polish:** Merged eval matrices into `docs/EVAL-MATRIX.md`, updated `README.md` / `DECK-OUTLINE.md` / `STORYBOARD.md` with honest Tier 2 cuts & calibrated Gemini (`feature` `0.9375/0.50`, `bugfix` `0.75/0.50`, Router `12/12` raw / `11/12` final).
