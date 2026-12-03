# ForgeBench Architecture & Verification Details

This document holds the detailed engineering notes moved out of the first screen of `README.md` during W7 prep.

## 1. Anti-Wrapper Technical Depth

- **Profile-Driven Repo Cartography (`backend/factory/profile.py`, `backend/factory/cartographer.py`):**
  - `RepoProfile` (`backend/factory/profiles/click.json`, `backend/factory/profiles/marshmallow.json`) parameterizes `repo_url`, `release_tag`, `base_commit`, `default_branch`, `local_clone`, `src_root`, `tests_root`, `extra_test_deps`, and frozen dimension targets.
  - `RepoCartographer` parses target modules at `base_commit` via Python AST and enforces an **upstream non-existence guard** that fails closed if the target branch (`main` / `dev`) does not resolve, recording the exact checked SHA (`--fetch-upstream` refreshes first).
- **Contract-First Blind Dual-Head Synthesis (`backend/factory/synthesizer.py`):**
  - **Head 0** proposes a `FeatureContract` IR (exact public symbol names, signatures, defaults, error classes, and `instruction.md`) while receiving existing contracts as a "do not repeat" list rather than few-shot examples.
  - **Contract Gates** enforce additive-only changes, 1–3 real target files, non-existence on base and upstream default branch, pairwise AST/token novelty (`>= 0.55`), placeholder-free identifiers (`_PLACEHOLDER_RE`), and zero code leakage in `instruction.md`. Every instruction receives the standard `## Grading Rules` footer above any proposer rules.
  - **Blind Head A** generates `src/<package>/` edits as `FILE:` / `SEARCH` / `REPLACE` blocks (with a unique indentation-tolerant fallback in `_apply_edit_blocks_in_worktree`). Head A never sees `tests/test_feature.py`.
  - **Blind Head B** generates `tests/test_feature.py` pytest F2P tests (4–8 tests) from `instruction.md` and base source only. Head B never sees Head A's patch.
- **Two-Tier Deterministic Verifier & AST Mutation Engine (`backend/factory/verifier.py`, `backend/factory/packager.py`):**
  - Runs the upstream P2P suite 3× in an isolated git worktree at `base_commit` to exclude flaky files, then locks `tests/pass_to_pass.json` and `tests/p2p_checksums.json`.
  - Evaluates up to 12 type-interleaved AST mutants of the oracle patch (raise-drop, comparison-flip, return-empty, bool-negate, boundary-shift, loop-skip) and requires `>= 3` killed.
  - Seals each package under `harbor_tasks/<slug>/` (`schema_version = "1.4"`, `environment_mode = "separate"`, `network_mode = "no-network"`) with `harbor lint`, Docker `harbor run -a nop` (`0.0`), and Docker `harbor run -a oracle` (`1.0`).

## 2. Tamper-Resistant Grader (`tests/grade.py`)

Before any agent code runs inside the Harbor container, `tests/grade.py` checks SHA-256 checksums of all P2P regression tests, `pyproject.toml`, and base `conftest.py` files. It rejects:
- symlinks, new `conftest.py` files, and root pytest/packaging configs;
- root `*.py` shadowing modules (e.g., `/app/pytest.py`, `src/pytest.py`);
- new test modules outside `/tests`, unauthorized top-level modules under `src/`, or tampered `.egg-info` entries.

It checks `pip install` exit status, anchors the exact baseline P2P pass count (`2434` on `click`, `1192` on `marshmallow`) to pytest's final summary line with plugin autoload disabled (`PYTEST_DISABLE_PLUGIN_AUTOLOAD=1`), and runs F2P tests from `/tests` with `-c /dev/null`. `bash scripts/probe_reward_hacks.sh` replays three "implement nothing" exploits in Docker; all three score `0.0`. Residual risk: F2P tests import the agent's target package in-process, so arbitrary code inside `src/<package>/` itself is not OS-sandboxed beyond container isolation.

## 3. Demo Resilience & Honest Evidence Policy

- **Studio HTTP routes (`backend/app/main.py`):** Emit `<300ms` progressive SSE stage feedback and enforce a `10000ms` (`10s`) timeout. Live HTTP model calls (`demoMode: false`) are disabled unless `FORGEBENCH_ALLOW_LIVE_HTTP=1`.
- **Recorded MiniMax evals only:** The Studio never invents candidate-agent rewards; `EvalArena` replays only real `validate --eval` runs recorded in `seed/demo-data.json` (returning HTTP `409` if unrecorded).
- **v3-edit-blocks Eval (`docs/EVAL-MATRIX.md`, `seed/evidence/difficulty.json`):** `MiniMax-M3.1-Flash` evaluated in the factory's own edit-block format (`240s` CLI timeout, `evalHarness: "v3-edit-blocks"`) yields `80.6%` patch apply (`29/36`) and `63.9%` solve rate (`23/36`), with difficulty spread `4 reject · 5 easy · 1 medium · 2 hard` (`0/2` hard format-limited).
- **Multi-Repo Evidence Scripts (`scripts/`):**
  - `scripts/orthogonality.py` → `seed/evidence/orthogonality.json` (`12/12` diagonal, `0/588` off-diagonal F2P across `92` same-repo pairs).
  - `scripts/contamination_search.py` → `seed/evidence/contamination.json` (`0` GitHub issue/PR hits on all `7` generated tasks).
  - `scripts/repeatability.py` → `seed/evidence/repeatability.json` (`72/72` Docker `nop`/`oracle` runs with `0.000` variance + identical non-live `generate` SHA-256 trees).
  - `scripts/export_swebench.py` → `exports/forgebench.swebench.jsonl` (`12` SWE-bench rows).

## 4. Full CLI Reference

```bash
# Re-package the 5 curated click tasks byte-for-byte (no API key needed)
.venv/bin/python -m backend.cli generate --profile click --count 5 --output-dir /tmp/forgebench-regen

# Live factory run (requires MINIMAX_API_KEY in .env)
.venv/bin/python -m backend.cli generate --profile click --propose 5 --live --harbor --fetch-upstream \
  --ledger-out /tmp/factory-run.json --report-out docs/FACTORY-RUN.md
.venv/bin/python -m backend.cli generate --profile marshmallow --propose 8 --live --harbor --fetch-upstream \
  --ledger-out seed/evidence/factory-run-marshmallow.json --report-out docs/FACTORY-RUN-marshmallow.md

# Validate Harbor packages (local gates + Docker nop/oracle)
.venv/bin/python -m backend.cli validate --profile click --harbor
.venv/bin/python -m backend.cli validate --profile marshmallow --harbor

# Re-run candidate eval and evidence scripts, then sync Studio fallback
.venv/bin/python -m backend.cli validate --eval --efforts low,medium,high --export-seed seed/demo-data.json
python3 scripts/repeatability.py
python3 scripts/orthogonality.py
python3 scripts/contamination_search.py
python3 scripts/difficulty_from_eval.py --write-toml
python3 scripts/export_swebench.py
python3 scripts/sync_frontend_seed.py

# Offline verification suites
VERIFY_FAST=1 bash scripts/verify.sh
.venv/bin/python -m pytest -q tests/ backend/tests
(cd frontend && npm run typecheck && npm run build && npm run test:smoke)
```
