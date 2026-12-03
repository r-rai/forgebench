# Factory Add-ons — Status (merged to `main`, 3 Dec)

All 7-task evidence artifacts below come from real runs and are merged onto `main`. No invented scores or unverified claims are emitted.

| # | Add-on | Files | Result |
| :--- | :--- | :--- | :--- |
| 1 | Behavioral orthogonality (7×7 + base control) | `scripts/orthogonality.py` → `seed/evidence/orthogonality.json`, `tests/test_orthogonality.py` | 7 tasks: diagonal **7/7** fully pass, off-diagonal **0/252** F2P tests pass (0/42 cells with any pass), base-commit control **0/42**. |
| 3 | SWE-bench JSONL export | `scripts/export_swebench.py` → `exports/forgebench.swebench.jsonl`, `tests/test_swebench_export.py` | 7 rows. `test_patch` is a new-file diff of `tests/test_feature.py`, and `git apply` reproduces the file byte for byte. `PASS_TO_PASS` holds the 43 upstream test *files* (not node ids). |
| 4 | Eval-derived difficulty (indicative, n=1 per level) | `scripts/difficulty_from_eval.py` → `seed/evidence/difficulty.json`, `tests/test_difficulty.py` | 7/7 tasks evaluated across `low,medium,high,xhigh`: `hard` (`lifecycle-hooks`, `grouped-help`, `testing-env-mutation-capture`), `medium` (`duration`, `mutex`, `transcript`, `exception-interceptor`). 0 rejected. Applied to `task.toml` and Docker-verified. |
| 10 | Contamination search | `scripts/contamination_search.py` → `seed/evidence/contamination.json`, `tests/test_contamination.py` | 7 tasks, 42 queries (`is:issue` + `is:pr`), **10 hits** across curated tasks, **0 hits** on both generated tasks (`on_exception`, `EnvChange`, `diff_environment`, `env_changes`). |
| 8 (UI + CLI) | Studio panels + review queue + `--feedback` | `frontend/src/components/{OrthogonalityGrid,EvidenceCard,ReviewQueue}.tsx`, `frontend/src/lib/{evidenceSnapshot,review,seedFilesSnapshot}.ts`, `frontend/tests/evidence.test.mjs`, `docs/REVIEW-SCHEMA.md`, `backend/cli.py --feedback` | Build (code-split), smoke/evidence tests, and `--feedback review.json` Head 0 integration pass. |
| 2 | Harbor CI | `.github/workflows/harbor.yml`, `scripts/harbor_ci_check.sh`, `tests/test_harbor_workflow.py` | Matrix built from `harbor_tasks/*/task.toml`; `harbor lint` and Docker `nop=0.0`/`oracle=1.0` verified locally for all 7 tasks; ready to run once pushed to GitHub. |
| Step 4 | Repo profile (`--profile click`) | `backend/factory/profile.py`, `backend/factory/profiles/click.json`, `tests/test_profile.py` | **Wired end-to-end** through cartographer, verifier, packager, synthesizer, and CLI (`--profile`), with a byte-identity guard test covering all 5 curated packages. |
