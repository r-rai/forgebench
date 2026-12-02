# Dual-Agent Handoff Log (Antigravity <-> Claude Code)

Keep this file under 80 lines. Overwrite resolved blocks so neither agent burns quota reading stale history.

## Current Milestone & Live Links
- **Phase:** Vertical Slice Verified (5x Harbor `0.25.0` Docker Tasks + Studio UI + Browser QA) -> Tag `slice`
- **Last Gate (`./scripts/verify.sh`):** PASS (`VERIFY_SUBMIT=1 FORGEBENCH_REQUIRE_5_TASKS=1` with Node 22 on `PATH`) · **Tag:** `slice`
- **Staging / Live URL:** Unified FastAPI + Vite Studio (`http://127.0.0.1:8000`; HF Spaces `Dockerfile` updated for clean git clone of `click@cf19179`, pending remote deploy)
- **Sponsor / Model API Ping:** PASS (`MiniMax-M3.1-Flash` at `https://api.minimax.io/v1`; `max_retries=0` hard `10000ms` timeout + seeded fallback verified in `backend/cli.py`)
- **Screenshots (`docs/assets/`):** `01-hero.png`, `02-workflow.png`, `03-result.png` verified via `browser` (`1440x900` + `390x844`, 0 console errors, 0 failed HTTP requests)

## Active Locks (Next Owner Action)
- **H18 Audit Requests Resolved & Re-Verified:** Fixed both `instruction.md` underspecs (`harbor_tasks/`, `blueprints.py`, `seed/demo-data.json`) and synced `docs/SPEC.md` §4; re-verified `harbor lint`, Docker `nop=0.0`/`oracle=1.0`, and `VERIFY_SUBMIT=1`.
- **Next Milestone (H32 Feature Freeze):** Create/lock `DEMO-SCRIPT.md` (120s walkthrough) + HF Spaces Docker deploy, then tag `freeze`.

## Requests (Cross-Lock Edits — Owner Applies & Deletes Line)
- None.

## Escalations for Claude Code (`surgical-debugger` — 2-Strike Rule Only)
- None currently.

## Claude Usage Log (Claude Pro 5h + Weekly Cap — Opus: Architecture/Judging | Sonnet: Everything Else)
| Hour | Window | Model | Task | Size (S/M/L) |
| :--- | :--- | :--- | :--- | :--- |
| H0 | W1 | `sonnet` | Kickoff check (`/hooks`, `/usage`) | S |
| — | — | `opus` | Gate fix: `verify.sh` ARG_MAX crash from `.cache/harbor-runs` test scan | S |
| H18 | — | `sonnet` | H18 contract-diff gate + `instruction.md` leak/underspec review (read-only) | S |

## Recent Decisions & Verified Outcomes
- **[H1-H4 Baseline `31d405b`]:** Locked `pallets/click@8.5.1` (`cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`), Harbor `0.25.0` (`schema_version="1.4"`, `network_mode="no-network"`), frozen schemas, and `MiniMax` `10s` guard.
- **[5x Docker-Verified Harbor Tasks (`harbor_tasks/` + `seed/demo-data.json`)]:**
  - `click-mutex-option-groups` (`constraints`): `nop=0.0`, `oracle=1.0`, `P2P=2434/2434`, `F2P=6/6`, `mutants=3/3`, `novelty=0.96`, MiniMax `0.67`
  - `click-duration-paramtype` (`param_types`): `nop=0.0`, `oracle=1.0`, `P2P=2434/2434`, `F2P=6/6`, `mutants=3/3`, `novelty=0.96`, MiniMax `0.83`
  - `click-grouped-help-sections` (`formatting`): `nop=0.0`, `oracle=1.0`, `P2P=2434/2434`, `F2P=6/6`, `mutants=3/3`, `novelty=0.95`, MiniMax `0.83`
  - `click-command-lifecycle-hooks` (`lifecycle`): `nop=0.0`, `oracle=1.0`, `P2P=2434/2434`, `F2P=6/6`, `mutants=3/3`, `novelty=0.83`, MiniMax `0.67`
  - `click-runner-transcript-json` (`testing`): `nop=0.0`, `oracle=1.0`, `P2P=2434/2434`, `F2P=6/6`, `mutants=3/3`, `novelty=0.96`, MiniMax `1.00`
- **[Synthesis & Dockerfile Hardening]:** Enforced `max_retries=0`, AST-prioritized line-numbered excerpts, and `fuzzy_apply=True` only for noisy MiniMax candidate patches; updated `Dockerfile` to clone `pallets/click@cf19179` cleanly without `.cache/` in build context.
- **[Gate Fix — `verify.sh` ARG_MAX]:** `VERIFY_FAST=1` crashed (`.venv/bin/python: Argument list too long`, rc=126) because the `test_*.py` scan put every hit from `.cache/harbor-runs/*` click copies into `PYTHONPATH`. Now prunes `.cache`/`.claude` in the test scan, `compileall -x`, and placeholder `SKIP_DIRS`. Root `pyproject.toml` and `backend/pytest.ini` set `norecursedirs` (+`harbor-runs`). `backend/pytest.ini` used TOML list syntax, so `testpaths` was ignored and pytest searched recursively; now valid INI. `test-gate.sh` screenshot fixture now drops the kit's real `docs/assets` (was a false FAIL). Gate 95/0; fast verify on main tree passes.
- **[H18 Contract Gate — PASS]:** `schemas.py` is unchanged since `31d405b`. `contracts.ts` matches it field-for-field (13 models + `VariationDimension`). The only change since freeze is `str`→`string` in 6 fields, a TS compile fix. `seed/demo-data.json` validates against `TaskPackageDetail`. Leak check: no patch internals in any `instruction.md`. Two tasks are UNDERSPEC (see Requests).
- **[H18 P1/P2 Fixes & Re-Verification — PASS]:** Synced `click-duration-paramtype` ordered presets and `click-runner-transcript-json` error substrings across `harbor_tasks/*/instruction.md`, `backend/factory/blueprints.py`, and `seed/demo-data.json` (5/5 parity); synced `docs/SPEC.md` §4 (`harbor_tasks/`, SSE events, and all API routes). Re-ran `harbor lint`, Docker `nop=0.0`/`oracle=1.0` for both tasks, and `VERIFY_SUBMIT=1 FORGEBENCH_REQUIRE_5_TASKS=1 bash scripts/verify.sh` (root 7, frontend build + 4 smoke, backend 9).
