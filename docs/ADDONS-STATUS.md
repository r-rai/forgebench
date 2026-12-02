# Factory Add-ons — Status (branch `claude/factory-addons`, 3 Dec)

This is the add-ons track from `docs/FACTORY-PIVOT.md`, "Ownership: two parallel tracks". Every number below comes from a real run in this worktree. No MiniMax calls were made ($0 spent). No file owned by the pivot core was edited, and `schemas.py` / `contracts.ts` are unchanged.

| # | Add-on | Files | Result |
| :--- | :--- | :--- | :--- |
| 1 | Behavioral orthogonality (N×N + base control) | `scripts/orthogonality.py` → `seed/evidence/orthogonality.json`, `tests/test_orthogonality.py` | 5 tasks: diagonal **5/5** fully pass, off-diagonal **0/120** F2P tests pass (0/20 cells with any pass), base-commit control **0/30**. 80.7 s, `run_p2p=False`. |
| 3 | SWE-bench JSONL export | `scripts/export_swebench.py` → `exports/forgebench.swebench.jsonl`, `tests/test_swebench_export.py` | 5 rows. `test_patch` is a new-file diff of `tests/test_feature.py`, and `git apply` reproduces the file byte for byte. `PASS_TO_PASS` holds the 43 upstream test *files* (not node ids). |
| 4 | Eval-derived difficulty (indicative, n=1 per level) | `scripts/difficulty_from_eval.py` → `seed/evidence/difficulty.json`, `tests/test_difficulty.py` | lifecycle **hard** (0/4), grouped-help **hard** (0/4), duration **medium** (2/4), mutex **medium** (1/4), transcript **medium** (1/4). 0 rejected. Both "hard" labels are `formatLimited`: every miss was "patch did not apply". `task.toml` is not written yet (all say `medium` today). |
| 10 | Contamination search | `scripts/contamination_search.py` → `seed/evidence/contamination.json`, `tests/test_contamination.py` | Run at 2026-12-02T19:56Z: 17 symbols, 34 queries (`is:issue` + `is:pr`), **10 hits**. `Duration` 2 issues + 5 PRs; `help_group` 2 issues (#373 open, #604 closed); `mutually_exclusive` 1 issue (#257, 2014). lifecycle and transcript: 0. A hit means prior upstream discussion, not proof of leakage. |
| 8 (UI) | Studio panels + review queue | `frontend/src/components/{OrthogonalityGrid,EvidenceCard,ReviewQueue}.tsx`, `frontend/src/lib/{evidenceSnapshot,review}.ts`, `frontend/tests/evidence.test.mjs`, `docs/REVIEW-SCHEMA.md`, App.tsx mount, `sync_frontend_seed.py` | Build and smoke tests pass (6 + 5). Local Studio on :8011: all 3 panels render, a reject decision persisted across a reload, 0 console messages. `seedSnapshot.ts` output stayed byte-identical. |
| 2 | Harbor CI | `.github/workflows/harbor.yml`, `scripts/harbor_ci_check.sh`, `tests/test_harbor_workflow.py` | The matrix is built from `harbor_tasks/*/task.toml` at run time. `harbor lint` passed on all 5 locally. The check script passed in Docker on `click-runner-transcript-json` (nop 0.0, oracle 1.0). Not run on GitHub yet: no remote. |
| Step 4 | Repo profile module (not wired in) | `backend/factory/profile.py`, `backend/factory/profiles/click.json`, `tests/test_profile.py` | Equals `BASE_COMMIT` and `DIMENSION_MODULES`, and renders `ENVIRONMENT_DOCKERFILE` and every task's `environment/Dockerfile` byte for byte. |

Skipped: nothing in A1–A8. Not in this track: #5, #6, #7, #8 `--feedback`, #9 (pivot core / ledger).

## Merge steps still pending (after the pivot core's M5 ledger run lands on `main`)
1. `git rebase main` on `claude/factory-addons`. Expected conflicts: `docs/HANDOFF.md`, plus `frontend/src/App.tsx` / `scripts/sync_frontend_seed.py` if the pivot core touched them.
2. Re-run the evidence over all tasks, including the generated ones. The evidence tests fail on any new task dir until this is done:
   `python3 scripts/orthogonality.py` (needs `.cache/click`, ~16 s per cell), `python3 scripts/export_swebench.py`, `python3 scripts/difficulty_from_eval.py` (tasks without an `evalMatrix` get `label: null`), `python3 scripts/contamination_search.py` (needs `gh auth`, ~5 min), then `python3 scripts/sync_frontend_seed.py`.
3. Apply #4 to `task.toml` (today: lifecycle and grouped-help `medium` → `hard`), then run the seed sync, `harbor lint`, Docker nop/oracle and both gates.
4. `tests/test_profile.py` pins the constants as they are on this branch. If the pivot core changed `BASE_COMMIT`, `DIMENSION_MODULES` or `ENVIRONMENT_DOCKERFILE`, update `profiles/click.json` to match.
5. Fast-forward `main` (`--ff-only`). Then wire the profile into the cartographer, verifier, packager and prompts (M6) behind the byte-identity guard.
6. Needs the user: create the GitHub repo and push so `harbor.yml` runs; then add the README badge `N/N nop=0.0 · oracle=1.0` and the README lines for #1/#3/#4/#10 (README belongs to the pivot core).
