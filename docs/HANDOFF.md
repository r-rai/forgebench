# Dual-Agent Handoff Log (Antigravity <-> Claude Code)

Keep this file under 80 lines. Overwrite resolved blocks so neither agent burns quota reading stale history.

## Current Milestone & Live Links
- **Phase:** Vertical Slice Verified (5x Harbor `0.25.0` Docker Tasks + Studio UI + Browser QA) -> Tag `slice`
- **Last Gate (`./scripts/verify.sh`):** PASS (`VERIFY_SUBMIT=1 FORGEBENCH_REQUIRE_5_TASKS=1` with Node 22 on `PATH`) · **Tag:** `slice`
- **Staging / Live URL:** Unified FastAPI + Vite Studio (`http://127.0.0.1:8000`; HF Spaces `Dockerfile` updated for clean git clone of `click@cf19179`, pending remote deploy)
- **Sponsor / Model API Ping:** PASS (`MiniMax-M3.1-Flash` at `https://api.minimax.io/v1`; `max_retries=0` hard `10000ms` timeout + seeded fallback verified in `backend/cli.py`)
- **Screenshots (`docs/assets/`):** `01-hero.png`, `02-workflow.png`, `03-result.png` verified via `browser` (`1440x900` + `390x844`, 0 console errors, 0 failed HTTP requests)

## Active Locks (Next Owner Action)
- **Worker 1/2/3 Slice Complete:** Parallel slice committed across `backend/`, `frontend/`, `harbor_tasks/`, `seed/`, `tests/`, `docs/assets/`, `README.md`, `Dockerfile`, `.env.example`.
- **Optional H18 Claude Code Audit (`sonnet`, 1 pass):** Diff `backend/app/schemas.py` <-> `frontend/src/lib/contracts.ts`, review `harbor_tasks/*/instruction.md` leak-freedom, then proceed to H32 Feature Freeze / `DEMO-SCRIPT.md` + HF Spaces Docker deploy.

## Requests (Cross-Lock Edits — Owner Applies & Deletes Line)
- **[H18 P1 — `harbor_tasks/click-duration-paramtype/instruction.md`]:** UNDERSPEC. `test_duration_shell_complete_filters_prefix_and_bounds` asserts the exact ordered list `["1m","15m","1h"]` for prefix `"1"`, which only follows from the hidden `_PRESETS` in `feature.patch` (`100ms,5s,30s,1m,5m,15m,1h,6h,1d`). Fix: list the presets and their order in step 4.
- **[H18 P1 — `harbor_tasks/click-runner-transcript-json/instruction.md`]:** UNDERSPEC. Tests use `match="empty stdout"` (`json()`) and `match="Expected exit code 0, got N"` (`assert_ok()`), but the instruction gives no message text. Fix: state both required substrings in steps 8–9. After either edit, re-run `harbor lint`, nop and oracle for that task.
- **[H18 P2 — `docs/SPEC.md` §4]:** Says `backend/harbor_tasks/`, but tasks live in root `harbor_tasks/` (`main.py:47`). The SSE `stage`/`result` events and the additive routes (`GET /api/tasks/{taskId}`, `/api/tasks/export-suite`, `GET .../generate/stream`) are not documented. Sync SPEC at H32.
- None. Note: Node 22 (`npm`) lives at `/home/ravi/.nvm/versions/node/v22.23.5/bin`; non-interactive hook shells without nvm on `PATH` fail step 3 of `scripts/verify.sh` unless Node is added to system `PATH`.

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
