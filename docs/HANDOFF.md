# Dual-Agent Handoff Log (Antigravity <-> Claude Code)

Keep this file under 80 lines. Overwrite resolved blocks so neither agent burns quota reading stale history.

## Current Milestone & Live Links
- **Phase:** **CP3 Met (ahead of 5 Dec 12:00 IST)** → Next: **Phase 4 (W10 procedural bug-fix + W11 refactor + Tier 1 polish -> Freeze 6 Dec 08:00 IST)**
- **Last Gate (`verify.sh` + Full Suites):** PASS (`VERIFY_FAST=1`, `59` root + `59` backend = `118` pytest, `20` Node, `tsc`, `vite build`, `12` cards, `90/90` Docker repeatability `0.0` var, `15/15` diag / `0/791` off-diag, `29/29` blindness `0` violations)
- **Budgets:** MiniMax v1 Score-Plan `$5.0431` · **v2 W8–W12 MiniMax:** `$4.8632 / $12.00` (`$9.9063` total) · **Gemini:** `$0.6891` ledgers + `$0.2357` calibrations = `$0.9248 / $10.00` · **Groq:** `$0.00`
- **Staging / Live URL:** Unified FastAPI + Vite Studio (`http://127.0.0.1:8000`; HF Spaces `Dockerfile` ready, optional deploy)
- **Sponsor / Model API Ping:** PASS (`MiniMax-M3`, `MiniMax-M3.1-Flash` v3 evals, `gemini-3.8-flash` Router/Judge/solvers calibrated live)
- **Screenshots (`docs/assets/`):** `01-hero.png`, `02-workflow.png`, `03-result.png` verified at `1440x900` in W6 (`browser`, 0 console/HTTP errors, 0 mobile overflow)

## Active Locks & CP3 Verified Summary
- **Harbor Inventory (`15` tasks across `2` repos):** `pallets/click@8.5.1` (`11` = `5` curated + `6` generated) · `marshmallow-code/marshmallow@4.4.0` (`4` generated) · SWE-bench `15` rows (`exports/forgebench.swebench.jsonl`).
- **Scorecard (`seed/evidence/factory-scorecard.json`):** `64 proposed → 10 accepted` (`15.62%` yield; `52` rejected, `2` escalated) · By repo: `click 25→6`, `marshmallow 39→4` · By style: `technical 29→7`, `business 35→3`.
- **W9 Business & Request-Mode Acceptance:**
  - `click-result-channel-aware-output-assertions` (`testing`, `business`, `F2P=7/7`, `P2P=2434/2434`, `11/11` mutants, `ambiguity=3/3`, `P7`)
  - `marshmallow-canonical-error-json` (`formatting`, `business`, `F2P=7/7`, `P2P=1192/1192`, `11/12` mutants, `ambiguity=2/3`, `P7`)
  - `marshmallow-semver-validator` (`constraints`, `business` & sealed **request-mode** `req-03` via `factory-run-request-feature-6.json`, `F2P=8/8`, `P2P=1192/1192`, `11/12` mutants, `Judge=accept(5.0) P7`, exact `--simulate` replay)
- **Calibrations (`efe86e2`):** Gemini feature Judge `recall=0.9375 (15/16)`, `precision=0.8824`, `cleanAcceptRate=0.50`, `advisory` (`$0.2118`); Router `--route-only` `raw=12/12`, `final=11/12`, `oos P/R=1.00/1.00` (`$0.0239`). All v2 ledgers pass G11 SHA-256 chain & offline `--simulate` replay.
- **Empirical Tunings & CLI Default Flipped:** `budgets.gemini.thinking.solver="low"` synced to `solver-gemini.json`; `9000`-char `business` `instruction_md` cap (`synthesizer.py`); `FeatureSpecialist.precondition` `skipped_no_contract` (`P1` reject instead of false `P5` reroute); early-reject `P1` replay fix (`orchestrator.py`, `cli.py`); `generate --propose` flipped to `--orchestrated` default (`--legacy` kept until freeze).
- **Remaining external step (owner):** Create `r-rai/forgebench` remote & push `main` + download official Innodata deck template (HF Space optional).
- **NEXT (Phase 4 -> Freeze 6 Dec 08:00 IST):** W10 procedural `bugfix` live run (`marshmallow` + `click`), W11 procedural `refactor` live run, Tier 1 Studio/evidence polish, full gate + tag `freeze`.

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
- **15-Task Multi-Repo Proof (`click` 11 + `marshmallow` 4):** `15/15` diagonal, `0/791` off-diagonal F2P (`122` cells), `0/98` control, `90/90` Docker repeatability (`0.0` var, identical packaging SHA-256), `29/29` blindness audit (`0` violations), `3/3` Docker hack probes `0.0`, `v3-edit-blocks` eval `63.9%` solve.
