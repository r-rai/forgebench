# Dual-Agent Handoff Log (Antigravity <-> Claude Code)

Keep this file under 80 lines. Overwrite resolved blocks so neither agent burns quota reading stale history.

## Current Milestone & Live Links
- **Phase:** **W12 Complete — Feature Freeze Ready (`git tag freeze`, ahead of 6 Dec 08:00 IST)**
- **Last Gate (`VERIFY_SUBMIT=1 bash scripts/verify.sh`):** PASS **only with local `.cache/click` + `.cache/marshmallow`**; a fresh clone fails 12 backend tests (see Claude review R1) (`62` root + `66` backend = `128` pytest, `20` Node tests, `tsc`, `vite build`, `README`/assets clean, `variation_matrix.py --check` PASS, `audit_blindness.py` `29/43/0`)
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

## Claude E2E Review of `d0c2320` (4 Dec, Opus) — Open Items for Antigravity (delete each line when fixed)
- **Verified OK:** Docker nop `0.0`/oracle `1.0` re-run by Claude on 3 tasks (2 bugfix + `marshmallow-semver-validator`); click `8.5.1` / marshmallow `4.4.0` tags match the pinned SHAs; `base.patch` is applied, deleted and the git history reset in the image; `25/26` v2 ledgers replay exactly; Studio has `0` console errors; 1 request-mode task sealed end to end.
- **R1 P0 (W1+W3):** 12 backend tests (`test_smoke.py` ×8, `test_w11_refactor.py` ×3, `test_w8_framework.py` ×1) need the gitignored `.cache/{click,marshmallow}`, so GitHub CI (`verify.yml`, clean checkout) goes red. Fix: a fixture that clones the pinned SHA on demand (skip only if offline), or a clone step in CI. Must be green before pushing to `r-rai/forgebench`.
- **R2 P0 (W3):** The README Quickstart is broken on a fresh clone: no venv/`pip install`, no `harbor`, and `frontend/dist` is gitignored, so `/` returns 404 (`main.py` serves the Studio only if `dist/index.html` exists). Add the install + `cd frontend && npm ci && npm run build` steps, or lead with `docker build`/`docker run`.
- **R3 P1 (W1):** Human accept fails open. `resume_from_review` treats a missing gate result as passed (`latest_gates.get(iid, (True, ""))`), and so does `policy.py` (`gates_passed` defaults to `True`). Probe: `resume` with accept on `req-cli-1` of `factory-run-request-feature-2.json` (escalated at P5, no candidate) returns `final=accept rule=HUMAN`. Require gates evaluated **and** passed (P1 veto when not run); add a test.
- **R4 P1 (W1):** A bugfix `revise` decision is never acted on: in `cli.py` the revise branch is guarded by `slot_type != "bugfix"`, so the item ends with no terminal decision. Gate-passing, Judge-accepted `click-context-object-propagation` (`bugfix-click`) and `click-paragraph-wrap-indentation` (`bugfix-click-2`) were dropped and the Studio labels them "Rejected at seal gate". Record a terminal decision (escalate to `review.json`, or revise), and fix the label. Note that `cli.py` duplicates the `Orchestrator` loop, so they can drift.
- **R5 P1 (W2/W3):** The Studio ledger headline `47 → 14 · $0.49/task · "all 11 runs"` counts only 11 of the 31 scorecard runs (`91 → 14`, `15.38%`). Per H1, drive the tile from `factory-scorecard.json`, or label it "11 of 31 runs" with true cost per accepted task.
- **R6 P1 (W3):** `request --simulate --ledger seed/evidence/factory-run-business-marshmallow.json` exits `1`: P13 was recorded but P10 is replayed, because the policy changed after the run. Don't edit the ledger; disclose it and parametrize `test_orchestrator_replay.py` over every v2 `seed/evidence` ledger, with this one as an expected divergence.
- **R7 P2 (W3):** The README cut list omits H8 MCP server, G6 `export_traces.py`, the Studio Agents panel, W10 LLM-rewrite bugs (all `procedural`), H5 memory (built, `seed/memory/` never populated) and the W9 refine loop (`refined: False` everywhere). Done-when requires each one to be built or disclosed.
- **R8 P2 (W1/W3):** 11/19 `task.toml` difficulty labels disagree with `difficulty.json`; 6 shipped tasks are labelled `reject` (too easy) by our own rule (incl. 2 of 3 W9 business tasks). Sync the labels (check which values Harbor accepts) or explain in the README. Nits: the bugfix footer says "Implement the feature"; the Judge scored `5/5` on every criterion for all accepted items; the Demo SSE stream still shows the 5 legacy stages, not Router → Judge → Policy.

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

## Recent Decisions & Verified Outcomes
- **GET `/api/tasks` Fix:** Forwarded `taskType` & `instructionStyle` on `TaskPackageSummary` in `backend/app/main.py`, unlocking `bugfix (4)` & `business (7)` Studio filter pills + assertions in `test_smoke.py`.
- **W12 Freeze Polish:** Merged eval matrices into `docs/EVAL-MATRIX.md`, updated `README.md` / `DECK-OUTLINE.md` / `STORYBOARD.md` with honest Tier 2 cuts & calibrated Gemini (`feature` `0.9375/0.50`, `bugfix` `0.75/0.50`, Router `12/12` raw / `11/12` final).
