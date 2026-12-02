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
- **Owner (needs `MINIMAX_API_KEY`):** record REAL MiniMax scores: `.venv/bin/python -m backend.cli validate --eval --export-seed seed/demo-data.json && python3 scripts/sync_frontend_seed.py`. Until then the Studio shows MiniMax as "not evaluated" and `/api/eval/run` returns `409`. Run it in a checkout with `.env` (CLI reads `<repo root>/.env`; the Claude worktree has none), i.e. after merging branch `claude/init-9dc6ec` into `main`. Required for the demo video: the Eval Arena always sends `demoMode: true`, so it only replays recorded runs.
- **Owner:** re-capture `docs/assets/01-03*.png` after the real eval is recorded (current shots show the old `3/3` mutants + invented MiniMax scores). `docs/SPEC.md` still says "3x/3/3 mutants" (frozen; `architect` to amend).
- None. Note: Node 22 (`npm`) lives at `/home/ravi/.nvm/versions/node/v22.23.5/bin`; non-interactive hook shells without nvm on `PATH` fail step 3 of `scripts/verify.sh` unless Node is added to system `PATH`.

## Escalations for Claude Code (`surgical-debugger` — 2-Strike Rule Only)
- None currently.

## Claude Usage Log (Claude Pro 5h + Weekly Cap — Opus: Architecture/Judging | Sonnet: Everything Else)
| Hour | Window | Model | Task | Size (S/M/L) |
| :--- | :--- | :--- | :--- | :--- |
| H0 | W1 | `sonnet` | Kickoff check (`/hooks`, `/usage`) | S |
| Slice+ | W? | `opus` | Full review + P0 honesty fixes (mutation score, novelty, MiniMax scores, README) | L |
| Slice+ | W? | `opus` | P1: spec-to-test gaps + grader hardening, Docker hack probes | L |

## Recent Decisions & Verified Outcomes
- **[H1-H4 Baseline `31d405b`]:** Locked `pallets/click@8.5.1` (`cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`), Harbor `0.25.0` (`schema_version="1.4"`, `network_mode="no-network"`), frozen schemas, and `MiniMax` `10s` guard.
- **[5x Docker-Verified Harbor Tasks (`harbor_tasks/` + `seed/demo-data.json`)]:**
  - `click-mutex-option-groups` (`constraints`): `nop=0.0`, `oracle=1.0`, `P2P=2434/2434`, `F2P=6/6`, `mutants=11/12`, `novelty=0.83`, MiniMax: not yet recorded
  - `click-duration-paramtype` (`param_types`): `nop=0.0`, `oracle=1.0`, `P2P=2434/2434`, `F2P=6/6`, `mutants=11/12`, `novelty=0.96`, MiniMax: not yet recorded
  - `click-grouped-help-sections` (`formatting`): `nop=0.0`, `oracle=1.0`, `P2P=2434/2434`, `F2P=6/6`, `mutants=9/10`, `novelty=0.95`, MiniMax: not yet recorded
  - `click-command-lifecycle-hooks` (`lifecycle`): `nop=0.0`, `oracle=1.0`, `P2P=2434/2434`, `F2P=6/6`, `mutants=10/12`, `novelty=0.83`, MiniMax: not yet recorded
  - `click-runner-transcript-json` (`testing`): `nop=0.0`, `oracle=1.0`, `P2P=2434/2434`, `F2P=6/6`, `mutants=10/10`, `novelty=0.96`, MiniMax: not yet recorded
- **[verify.sh arg-size fix]:** From the main checkout, `verify.sh` collected ~1,000 test files under gitignored `.cache/` (click clone + Harbor run artifacts) and `.claude/worktrees/`, so `PYTHONPATH` reached 151 KB and Python failed with "Argument list too long". It now prunes `.cache`/`.claude` and de-duplicates entries (413 bytes). Pre-existing, unrelated: `test-gate.sh` fails "VERIFY_SUBMIT=1 fails on missing local screenshot" on `main` too.
- **[P1 Validity Fixes (Claude review)]:** `instruction.md` for mutex, duration and transcript now states every behavior the F2P tests assert (exact messages, completion presets, resolved `history` args/prog_name), plus a shared Grading Rules footer. `tests/test.sh` now runs the hardened `tests/grade.py` with `tests/integrity.json`. Re-verified in Docker: all 5 tasks `nop=0.0` / `oracle=1.0`. Two "implement nothing" hacks scored `1.0` on the old grader and `0.0` on the new one (`scripts/probe_reward_hacks.sh`).
- **[P0 Honesty Fixes (Claude review)]:** Mutation check now evaluates up to 12 mutants and reports killed/total (survivors listed; gate `>=3` killed). Novelty is unclamped and pairwise against all other tasks. Removed hardcoded `fallback_minimax_reward`; only real recorded `validate --eval` runs are shown (seed `candidatePatch` + `evalFallbackUsed: false`). The demo upstream guard checks the contract's real symbols. The frontend fallback is generated from the seed (`scripts/sync_frontend_seed.py`). README discloses the 5 curated blueprints.
- **[Synthesis & Dockerfile Hardening]:** Enforced `max_retries=0`, AST-prioritized line-numbered excerpts, and `fuzzy_apply=True` only for noisy MiniMax candidate patches; updated `Dockerfile` to clone `pallets/click@cf19179` cleanly without `.cache/` in build context.
