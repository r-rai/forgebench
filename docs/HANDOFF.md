# Dual-Agent Handoff Log (Antigravity <-> Claude Code)

Keep this file under 80 lines. Overwrite resolved blocks so neither agent burns quota reading stale history.

## Current Milestone & Live Links
- **Phase:** **CP1 Met (SCORE-PLAN W1–W6 + W7 prep DONE)** → Next: `/swarm` W8–W12 (H7 provider registry + Tier 0 offline)
- **Last Gate (`./scripts/verify.sh`):** PASS (`VERIFY_FAST=1`, pytest + 14 Node, `72/72` Docker repeatability `0.0` variance, packaging SHA `d1a76e21cf09`) · **Tag:** `slice`
- **MiniMax Score-Plan Spend:** `$4.4838 / $15.00` (`W1: $0`, `W2: $2.2481`, `W3: $1.9558`, `W4: $0.2800`, `W5–W7 prep: $0`) · **W8–W12 Cap:** `$12` MiniMax + `$10` Gemini (`$0` Groq)
- **Staging / Live URL:** Unified FastAPI + Vite Studio (`http://127.0.0.1:8000`; HF Spaces `Dockerfile` ready, optional deploy)
- **Sponsor / Model API Ping:** PASS (`MiniMax-M3` across `click` + `marshmallow`; `MiniMax-M3.1-Flash` v3 evals recorded)
- **Screenshots (`docs/assets/`):** `01-hero.png`, `02-workflow.png`, `03-result.png` re-captured at `1440x900` in W6 (`browser`, 0 console/HTTP errors, 0 mobile overflow)

## Active Locks (Next Owner Action)
- **SCORE-PLAN W1–W6 + W7 Prep landed on `main`:**
  - **W1–W4:** Multi-repo `RepoProfile` (`click@8.5.1` + `marshmallow@4.4.0`), 12 tasks (`5` curated + `5` gen click across 5/5 dims + `2` gen marshmallow), `v3-edit-blocks` eval (`80.6%` apply, `63.9%` solve; `4 reject / 5 easy / 1 medium / 2 hard`, `0/2` hard format-limited).
  - **W5 (`scripts/repeatability.py`):** `72/72` Docker `harbor run` trials (`3x` nop=`0.0` + `3x` oracle=`1.0` per task, `0.0` variance) + `2x` non-live `generate` identical 75-file SHA-256 (`d1a76e21cf09`) matching committed curated packages.
  - **W6 (Multi-repo Studio):** Added repo badges/filters, aggregate `FACTORY_RUNS` ledger (`29 → 7`, `$5.04`, `$0.72/task`), v3 difficulty spread, `REPEATABILITY` card, per-repo `OrthogonalityGrid` tabs, and refreshed `docs/assets/01-03*.png`.
  - **W7 Prep:** `README.md` (<=25-line first screen), `docs/DECK-OUTLINE.md`, `docs/STORYBOARD.md`, `docs/ARCHITECTURE-DETAILS.md`.
- **Remaining external step (owner):** Create `r-rai/forgebench` remote & push `main` + download official Innodata deck template (HF Space optional).
- **W8–W12 Execution Rules (`docs/ORCHESTRATION-PLAN.md` FINAL v1.2, 4 Dec — single source of truth):**
  - Run `/swarm` with `workspace: "share"` (W1 backend, W2 frontend, W3 tests/seed/scripts/docs). Build H7 + Tier 0 first, Tier 1 next, Tier 2 only if CP3 met.
  - Keep `generate --propose` as default; build orchestrator behind `--orchestrated`; flip default only after 1 live proposal passes & replays exactly; keep `--legacy` until freeze (`6 Dec 08:00`).
  - **Models:** MiniMax is the ONLY author (not configurable). Gemini (`GEMINI_API_KEY`, `GEMINI_MODEL_ID=gemini-3.8-flash` from env) runs checking roles (Router thinking `low`; ambiguity solvers & calibrated Judge thinking `medium`; prices in `modes.json`: `$0.75` in / `$3.75` out per 1M). Groq free tier (`GROQ_API_KEY`, `<=1/min`, `<=25/day`) + MiniMax fallback per H7. Separate `$10` Gemini cap (cost reserved per call).
  - **Schedule:** CP2 `5 Dec 00:00` → CP3 `5 Dec 12:00` → Freeze `6 Dec 08:00` → Video `6 Dec 12:00` → Claude `judge-auditor` `6 Dec 16:00` → Submit `6 Dec 20:00`.

## Requests (Cross-Lock Edits — Owner Applies & Deletes Line)
- None currently (W6 screenshots re-captured and verified).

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
- **[12-Task Multi-Repo Suite (`5` Curated Click + `5` Gen Click + `2` Gen Marshmallow)]:** `12/12` diagonal, `0/588` off-diagonal F2P (`92` pairs), `0` contamination hits on all `7` generated tasks, `12` SWE-bench rows.
- **[Live Factory Runs (`MiniMax-M3`)]:** `29 proposed → 7 accepted` (`$5.0431`, `$0.72/task`): Click (`5→2` `$0.84`, `8→3` `$1.96`), Marshmallow (`8→1` `$1.43`, `4→0` `$0.26`, `4→1` `$0.55`).
- **[Repeatability & Hardening]:** `3/3` Docker hack probes `0.0`; `v3-edit-blocks` eval (`63.9%` solve); `72/72` Docker repeatability (`0.0` variance) + identical packaging tree hash.
