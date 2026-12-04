# Dual-Agent Handoff Log (Antigravity <-> Claude Code)

Keep this file under 80 lines. Overwrite resolved blocks so neither agent burns quota reading stale history.

## Current Milestone & Live Links
- **Phase:** **Bugfix Calibration + W11 Refactor Pipeline Complete (ahead of CP3 `5 Dec 12:00 IST`)** → Next: **Phase 4B-2 (W12 v3 evals + `variation.json` + Studio polish + README/deck/storyboard + `VERIFY_SUBMIT=1` -> Freeze 6 Dec 08:00 IST)**
- **Last Gate (`verify.sh` + Full Suites):** PASS (`VERIFY_FAST=1`, `61` root + `66` backend = `127` pytest, `20` Node tests, `tsc`, `vite build`, `12` cards, `29/29` runs / `43/43` blindness checks `0` violations, all `6` W11 ledgers `request --simulate` PASS)
- **Budgets:** MiniMax v1 Score-Plan `$5.0431` · **v2 W8–W12 MiniMax:** `$7.2572 / $12.00` (`$12.3003` all ledgers; W10 bugfix `$0.4323 / $3.50`; W11 refactor `$1.9617 / $2.00`) · **Gemini:** `$1.3383` ledgers + `$0.3124` calibrations = `$1.6507 / $10.00` · **Groq:** `$0.00`
- **Staging / Live URL:** Unified FastAPI + Vite Studio (`http://127.0.0.1:8000`; HF Spaces `Dockerfile` ready, optional deploy)
- **Sponsor / Model API Ping:** PASS (`MiniMax-M3`, `MiniMax-M3.1-Flash` v3 evals, `gemini-3.8-flash` Router/Judge/solvers calibrated)
- **Screenshots (`docs/assets/`):** `01-hero.png`, `02-workflow.png`, `03-result.png` verified in W6; refresh after W12 Studio updates

## Active Locks & W11 + Bugfix Calibration Summary
- **Harbor Inventory (`19` tasks untouched from `fd5a8f5`):** `pallets/click@8.5.1` (`13` = `5` curated + `6` feature + `2` bugfix) · `marshmallow-code/marshmallow@4.4.0` (`6` = `4` feature + `2` bugfix) · SWE-bench `19` rows (`exports/forgebench.swebench.jsonl`).
- **Scorecard (`seed/evidence/factory-scorecard.json`):** `91 proposed → 14 accepted` (`15.38%` yield; `75` rejected, `2` escalated) · `feature 64→10`, `bugfix 13→4 (30.77%)`, `refactor 14→0` (Tier 2 live acceptance cut at `$1.9617 / $2.00` sub-cap, disclosed honestly).
- **W11 Refactor Pipeline Built & Tested:** `smells.py` (duplicate/branch/long-fn AST ranking), `verifier.py` (`compute_refactor_deltas`, `run_helper_p2p_mutation_check`), `synthesizer.py`/`packager.py`/`schemas.py` (`fb_structure.py` auto-injection, `refactorMetrics`), `RefactorSpecialist` + `cli.py`, `test_w11_refactor.py` (3/3 offline pass).
- **W11 Live Proof (`6` runs, `$1.9617` MiniMax / `$0.2883` Gemini):** `4` candidates passed deterministic + F2P + Docker Harbor `nop=0.0/oracle=1.0` + helper-P2P mutations (`8/10` on `click-refactor-resolve-version-metadata`, `8/8` on `marshmallow-refactor-extract-mapping-deserialization-helper`) and `2/2` ambiguity on `marshmallow` (`marshmallow-refactor-url-regex-parts-helper`, `marshmallow-refactor-deserialize-mapping-fields`), vetoed only at P10/P12 Judge policy before sub-cap (`$2.00`) stopped spend cleanly. All 6 ledgers replay `0` offline via `request --simulate`.
- **Calibrations (`seed/evidence/judge-calibration.json`):** `gemini/feature` `recall=0.9375`, `precision=0.8824`, `clean=0.50`, `advisory` (`$0.2118`); **`gemini/bugfix` `recall=0.75 (12/16)`, `precision=0.8571`, `clean=0.50`, `advisory` (`$0.0766`)**; `gemini` Router `--route-only` `raw=12/12`, `final=11/12` (`$0.0239`).
- **Remaining external step (owner):** Create `r-rai/forgebench` remote & push `main` + download official Innodata deck template (HF Space optional).
- **NEXT (Phase 4B-2 → Freeze 6 Dec 08:00 IST):** W12 v3 evals (`low,medium`) on W9/W10 new tasks + `difficulty.json` by type + `variation.json` matrix + Studio badges/filters/Before-vs-After/refactor-metrics UI + README/deck/storyboard + `VERIFY_SUBMIT=1` + tag `freeze`.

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
- **Bugfix Calibration + W11 Pipeline Hardening:** `modes.json`/`providers.py` set `thinking.solver="medium"` + Judge MiniMax->Gemini fallback; `judge.py` tuned for `refactor` helper `type_fit` & Trusted Facts P2P traceability.
- **19-Task Verified Corpus (`click` 13 + `marshmallow` 6):** `114/114` Docker repeatability (`0.0` var), `19/19` diag / `0/799` off-diag orthogonality, `43/43` blindness (`29` runs, `0` violations), `4/4` bugfix leak probes PASS.
