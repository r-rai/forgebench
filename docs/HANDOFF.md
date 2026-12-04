# Dual-Agent Handoff Log (Antigravity <-> Claude Code)

Keep this file under 80 lines. Overwrite resolved blocks so neither agent burns quota reading stale history.

## Current Milestone & Live Links
- **Phase:** **W10 Complete (ahead of CP3 `5 Dec 12:00 IST`)** → Next: **Phase 4B (bugfix Judge calibration + W11 procedural refactor + W12 v3 eval/Studio/docs -> Freeze 6 Dec 08:00 IST)**
- **Last Gate (`verify.sh` + Full Suites):** PASS (`VERIFY_FAST=1`, `60` root + `63` backend = `123` pytest, `20` Node, `tsc`, `vite build`, `12` cards, `114/114` Docker repeatability `0.0` var, `19/19` diag / `0/799` off-diag across `126` cells / `0/106` control, `37/37` blindness across `23` runs `0` violations, `probe_bugfix_leaks.sh` `4/4` PASS)
- **Budgets:** MiniMax v1 Score-Plan `$5.0431` · **v2 W8–W12 MiniMax:** `$5.2955 / $12.00` (`$10.3386` total; W10 bugfix `$0.4323 / $3.50` sub-cap) · **Gemini:** `$1.0500` ledgers + `$0.2357` calibrations = `$1.2857 / $10.00` · **Groq:** `$0.00`
- **Staging / Live URL:** Unified FastAPI + Vite Studio (`http://127.0.0.1:8000`; HF Spaces `Dockerfile` ready, optional deploy)
- **Sponsor / Model API Ping:** PASS (`MiniMax-M3`, `MiniMax-M3.1-Flash` v3 evals, `gemini-3.8-flash` Router/Judge/solvers calibrated live)
- **Screenshots (`docs/assets/`):** `01-hero.png`, `02-workflow.png`, `03-result.png` verified at `1440x900` in W6 (`browser`, 0 console/HTTP errors, 0 mobile overflow)

## Active Locks & W10 Verified Summary
- **Harbor Inventory (`19` tasks across `2` repos):** `pallets/click@8.5.1` (`13` = `5` curated + `6` feature + `2` bugfix) · `marshmallow-code/marshmallow@4.4.0` (`6` = `4` feature + `2` bugfix) · SWE-bench `19` rows (`exports/forgebench.swebench.jsonl`, with `base_patch` for bugfix rows).
- **Scorecard (`seed/evidence/factory-scorecard.json`):** `77 proposed → 14 accepted` (`18.18%` yield; `61` rejected, `2` escalated) · By type: `feature 64→10`, `bugfix 13→4 (30.77%)` · By repo: `click 32→8`, `marshmallow 45→6` · By style: `technical 29→7`, `business 48→7`.
- **W10 Procedural Bug-Fix Acceptance (`4` tasks: `3 escaped` + `1 ci_red`; `2 marshmallow` + `2 click`; all `--simulate` replayable & `probe_bugfix_leaks.sh` PASS):**
  - `marshmallow-long-malformed-urls-are-rejected-more` (`escaped`, `constraints`, `F2P=2/2`, `P2P=1192/1192`, `P7`)
  - `marshmallow-register-false-schema-registration` (`ci_red`, `lifecycle`, `F2P=2/2`, `P2P=1192/1192`, `P7`)
  - `click-badparameter-explicit-param-overwritten` (`escaped`, `constraints`, `F2P=2/2`, `P2P=2434/2434`, `P7`)
  - `click-string-fails-to-decode-bytes-with` (`escaped`, `param_types`, `F2P=2/2`, `P2P=2434/2434`, `P7`)
- **Calibrations (`efe86e2`):** Gemini feature Judge `recall=0.9375 (15/16)`, `precision=0.8824`, `cleanAcceptRate=0.50`, `advisory` (`$0.2118`); Router `--route-only` `raw=12/12`, `final=11/12`, `oos P/R=1.00/1.00` (`$0.0239`). Bugfix Judge calibration next in Phase 4B. All v2 ledgers pass G11 SHA-256 chain & offline `--simulate` replay.
- **W10 Pipeline Additions:** `bugsmith.py` (AST mutations + removed-line uniqueness pre-filter), `reporter.py` (Head R + leak retry), `synthesizer.py` (buggy-worktree excerpts + `synthesize_bugfix_tests`), `access.py` (`## Steps to reproduce` setup exemption w/ assertion blocking), `leak_gate.py` (keyword guard), `export_swebench.py`/`orthogonality.py`/`sync_frontend_seed.py` bugfix support.
- **Remaining external step (owner):** Create `r-rai/forgebench` remote & push `main` + download official Innodata deck template (HF Space optional).
- **NEXT (Phase 4B -> Freeze 6 Dec 08:00 IST):** Bugfix Judge calibration (`<= $0.30`), W11 procedural `refactor` pipeline (`>= 2` tasks inside `$2.00`), W12 v3 evals (`low,medium`) on new tasks + `variation.json` + Studio badges/filters + README/deck/storyboard + `VERIFY_SUBMIT=1` + tag `freeze`.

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
- **19-Task Multi-Repo Proof (`click` 13 + `marshmallow` 6):** `19/19` diagonal, `0/799` off-diagonal F2P (`126` cells), `0/106` control, `114/114` Docker repeatability (`0.0` var, identical packaging SHA-256), `37/37` blindness audit across `23` runs (`0` violations), `4/4` bugfix leak probes `PASS`, `3/3` reward hack probes `0.0`.
