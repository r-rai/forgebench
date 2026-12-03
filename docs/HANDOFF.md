# Dual-Agent Handoff Log (Antigravity <-> Claude Code)

Keep this file under 80 lines. Overwrite resolved blocks so neither agent burns quota reading stale history.

## Current Milestone & Live Links
- **Phase:** Vertical Slice Verified (5x Harbor `0.25.0` Docker Tasks + Studio UI + Browser QA) -> Tag `slice`
- **Last Gate (`./scripts/verify.sh`):** PASS (`VERIFY_SUBMIT=1 FORGEBENCH_REQUIRE_5_TASKS=1` with Node 22 on `PATH`) · **Tag:** `slice`
- **Staging / Live URL:** Unified FastAPI + Vite Studio (`http://127.0.0.1:8000`; HF Spaces `Dockerfile` updated for clean git clone of `click@cf19179`, pending remote deploy)
- **Sponsor / Model API Ping:** PASS (`MiniMax-M3.1-Flash` at `https://api.minimax.io/v1`; `max_retries=0` hard `10000ms` timeout + seeded fallback verified in `backend/cli.py`)
- **Screenshots (`docs/assets/`):** `01-hero.png`, `02-workflow.png`, `03-result.png` verified via `browser` (`1440x900` + `390x844`, 0 console errors, 0 failed HTTP requests)

## Active Locks (Next Owner Action)
- **`main` = `c874354` + `claude/factory-addons` (`7613e9b`) merged.** No git remote yet.
- **FACTORY PIVOT (P0):** Steps 0–3 DONE on `main` (`c874354`: Head 0 + blind dual-head edit blocks + `--propose N --live --harbor` ledger, **5 proposed → 2 accepted**, Docker-sealed, `$0.8392`); `claude/factory-addons` merged onto `main` (add-ons #1/#2/#3/#4/#8/#10 + `profile.py`).
  - **Next (M6–M9):** wire `backend/factory/profile.py` (`profiles/click.json`) behind byte-identity guard (non-live `generate` already reproduces the 5 curated packages byte for byte, checked 3 Dec), re-capture screenshots, create GitHub remote + HF deploy. Studio/README/SPEC pivot copy: done (merged from `claude/review-fixes`).
  - The deck must use the official Innodata template.
- **Claude (on request only):** H30-style contract-diff gate on the pivot, `architect` SPEC amendment, and `surgical-debugger` after 2 failed strikes.
- **Next Milestone (H32 Feature Freeze):** create/lock `DEMO-SCRIPT.md` (120s walkthrough) + HF Spaces Docker deploy, then tag `freeze`.

## Requests (Cross-Lock Edits — Owner Applies & Deletes Line)
- **Owner:** re-capture `docs/assets/01-03*.png`: the Studio now opens with the Factory Run Ledger, 7 tasks with generated/curated badges, and a KPI tile without the "/ 5" cap.
- **Review P2 fixes (Claude, 3 Dec, done):**
  - The upstream `main` guard fails closed and records the checked SHA; `generate --fetch-upstream` refreshes `main`.
  - The standard Grading Rules footer is always applied, with the model's rules kept below it. It was applied to both generated tasks.
  - Head B is told not to assert annotations.
  - The #4 `hard` labels are in `task.toml` and the blueprints.
  - Live HTTP model calls are opt-in via `FORGEBENCH_ALLOW_LIVE_HTTP`.
  - All 4 edited tasks were re-linted and Docker-verified.

## Add-ons Track (Merged into `main`) — details: `docs/ADDONS-STATUS.md`
- **7-Task Evidence Refreshed:** Orthogonality `7/7` diagonal, `0/252` off-diagonal F2P across 42 pairs, `0/42` base-commit control (`orthogonality.json`); SWE-bench JSONL `7` rows (`forgebench.swebench.jsonl`); difficulty `2` hard (format-limited) / `3` medium / `2` unlabelled generated (`difficulty.json`); contamination `10` hits across `42` queries (`0` hits on both generated tasks, `contamination.json`); Harbor CI matrix + Step 4 `profile.py` + `profiles/click.json` merged.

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
| Pivot | — | `opus` | End-to-end review of merged `main` + P0/P1/P2 fixes (README/SPEC pivot copy, Factory Run Ledger panel, KPI `/5`, demo replays generated tasks, upstream guard, footer, difficulty, live-HTTP opt-in), merged to `main` | M |

## Recent Decisions & Verified Outcomes
- **[7-Task Suite (`5` Curated + `2` Live Head 0 Generated, Docker-Verified)]:** `click-mutex-option-groups`, `click-duration-paramtype`, `click-grouped-help-sections`, `click-command-lifecycle-hooks`, `click-runner-transcript-json` (curated) + `click-command-exception-interceptor` (`lifecycle`, Round 1, `11/12` mutants, `0.74` novelty) & `click-testing-env-mutation-capture` (`testing`, Round 2 resample, `12/12` mutants, `0.71` novelty). All 7 pass `validate` (`nop=0.0`, `oracle=1.0`, `P2P=2434/2434`, `F2P=6/6`) and sync to `seed/demo-data.json` + `seedSnapshot.ts`.
- **[Step 0 & Steps 1–3 Live Runs (3 Dec, `MiniMax-M3`, `reasoning_effort=medium`)]:** Step 0 Outcome A (`2/2` accepted, `$0.2195`); Steps 1–3 (`docs/FACTORY-RUN.md`): `5 proposed → 2 accepted` (`$0.8392`; 3 rejections logged).
- **[MiniMax Eval Fix & Matrix (`docs/EVAL-MATRIX.md`)]:** M3.1-Flash candidate eval uses `reasoning_effort` (`low`, 8000+ max_tokens) + full target files; mean reward `0.20`/`0.40`/`0.17`/`0.20` across `low`/`medium`/`high`/`xhigh` (~`$0.22`).
- **[Hardening & Gate Fixes]:** Hardened `tests/grade.py` + `integrity.json` (`scripts/probe_reward_hacks.sh`); byte-identical offline/backend ZIPs (`sync_frontend_seed.py`); `verify.sh` ARG_MAX fix (`.cache`/`.claude` pruned).
