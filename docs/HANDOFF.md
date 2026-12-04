# Dual-Agent Handoff Log (Antigravity <-> Claude Code)

Keep this file under 80 lines. Overwrite resolved blocks so neither agent burns quota reading stale history.

## Current Milestone & Hand-Back to Claude (Presentation Chat)
- **Phase:** **S1–S9 Complete (5 Dec 00:45 IST); ready for Claude deck + 120s video script + owner S0 publish.**
- **Scope (owner, 4 Dec):** Submission suite = `11` `pallets/click@8.5.1` feature tasks; `marshmallow` (`4` feature) = reusability proof; `4` bugfix tasks = disclosed extension outside Track 1 scope.
- **Final Click-Suite Numbers (with sources):**
  - `11` `pallets/click@8.5.1` feature tasks (`6` generated + `5` curated) across `5` dims (`constraints 2`, `formatting 2`, `lifecycle 2`, `param_types 2`, `testing 3`) and `3` variation types (`new interaction 4`, `new surface 4`, `new rule 3`) [`seed/evidence/variation.json`].
  - `11/11` Docker `nop=0.0` / `oracle=1.0`, `71` F2P tests, `2434/2434` P2P, `119/127` (`93.7%`) AST mutants killed [`seed/demo-data.json`, `docs/VALIDATION-EVIDENCE.md`].
  - `66/66` click repeat runs (`114/114` across all `19` packages: `0.000` variance; curated SHA `bdd630ca9cb6`) [`seed/evidence/repeatability.json`].
  - Eval difficulty (`11` click feature): `4 reject (saturated) / 4 easy / 1 medium / 2 hard` [`seed/evidence/difficulty.json`].
  - Repo-wide proofs: `19/19` diag / `0/799` off-diag orthogonality (`0/106` base) [`seed/evidence/orthogonality.json`]; `0` contamination hits [`seed/evidence/contamination.json`]; `29` runs / `43` checks / `0` blindness violations [`seed/evidence/blindness-audit.json`]; `31` factory runs `91→14` (`15.38%` yield, `$13.64` spend) [`seed/evidence/factory-scorecard.json`].
- **`scripts/judge_run.sh` Output & Wall-Clock Time:**
  - Full (`bash scripts/judge_run.sh`): `Summary: PASS=13 FAIL=0 SKIP=0 | Wall-clock: 24m 57s (1497s)` (`curated-parity 5/5 PASS`, `ledger-replay request-6 PASS [rule=P7]`, `11/11` Docker `click` feature tasks `nop=0.0, oracle=1.0 PASS`).
  - Quick (`bash scripts/judge_run.sh --quick`): `Summary: PASS=2 FAIL=0 SKIP=1 | Wall-clock: 5m 38s (338s)`.
- **Generated Evidence & Table Paths:**
  - Validation table: [`docs/VALIDATION-EVIDENCE.md`](docs/VALIDATION-EVIDENCE.md) (`scripts/validation_table.py --check`)
  - Failure gallery (`5` rejected click proposals, `5` gates, verbatim reasons): [`docs/FAILURE-GALLERY.md`](docs/FAILURE-GALLERY.md) (`scripts/failure_gallery.py --check`)
  - Manual-fixes ledger (`12` commits touching `harbor_tasks/` since `31d405b`): [`docs/MANUAL-FIXES.md`](docs/MANUAL-FIXES.md) (`scripts/manual_fixes.py --check`)
  - Behaviour variation table: `README.md` (`<!-- BEGIN:CLICK_BEHAVIOUR_TABLE -->`, `scripts/variation_matrix.py --check`)
  - Disclosures & cuts: [`docs/DISCLOSURES.md`](docs/DISCLOSURES.md) · Refreshed goals: [`docs/GOALS.md`](docs/GOALS.md)
- **Sprint Steps Completed vs. Cut:**
  - **Done:** `S1` (`162cb4f`, clean-clone backend `70/70` without `.venv`), `S2` (`4c31adb`), `S3` (`9bd64be`), `S4` (`623ebe1`), `S5` (`793cd92`), `S6` (`147211e`), `S7` (`6de929c`), `S8` (`40c6375` + `2d1322e`, `category = "bug-fix"` + `114/114` repeatability), `S9` (`893cf6f`, demo SSE replays v2 `Router→Specialist→Gates→Judge→Policy`).
  - **Skipped / Cut:** `S0` (owner publishes repo/tag/CI badge); `S10` (cut to spend `$0.00` of remaining `$4.74` MiniMax / `$8.35` Gemini and avoid invalidating `difficulty.json` / `orthogonality.json` / `repeatability.json` parity on the verified 11-task click suite).
- **Final Gate (`VERIFY_SUBMIT=1 bash scripts/verify.sh`):** PASS (`93` root + `71` backend = `164` pytest, `21` Node tests, `tsc`, `vite build`, README/asset/placeholder checks, all 4 `--check` generators PASS).
- **Owner Remaining:** S0 publish (`github.com/r-rai/forgebench` + `freeze` tag + CI badge) · Claude deck + 120s video script · record video `6 Dec 12:00 IST` · submit `6 Dec 21:55 IST`.

## Finale Backlog (owner, 4 Dec: only if selected for the finale; do NOT start before submission)
- **B1 Judge score spread:** Anchored 1–5 rubric, >=10 clean calibration items, score histogram, and move `P9` to `enforce` at `cleanAcceptRate >= 0.75` (requires new owner Gemini budget).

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
| Pivot | — | `opus` | `TASK-TYPES-PLAN`, `ORCHESTRATION-PLAN` v1.0 → v1.2 (Gemini `$10` cap) | M×4, S×2 |
| Freeze | — | `opus` | E2E review of `d0c2320` (R1–R8) + judge audit of `dcf63bb` (read-only) | M×2 |
