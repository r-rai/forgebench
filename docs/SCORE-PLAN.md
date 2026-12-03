# ForgeBench Score-Improvement Plan (3 Dec 2026)

**Owner:** Antigravity, working as the 3 workers. Claude only steps in under the 2-strike rule.
**Deadline:** internal submission target is **6 Dec 2026, 21:55 IST**.
**Budget:** at most **$15 of MiniMax calls in total**. Check spend after every run against the ledger's `totalCostUsd`.

## Why
A judge-style audit on 3 Dec scored the project **7.6/10**:

| Criterion | Weight | Score | Main gap |
| :--- | ---: | ---: | :--- |
| Working Implementation | 25% | 7.5 | One recorded factory run, with 2 of 5 proposals accepted. |
| Accuracy & Validation | 25% | 9.0 | The difficulty signal is weak: 4 of 7 labels are `formatLimited`. |
| Meaningful Variation | 20% | 6.0 | Only 2 model-generated tasks, in 2 of 5 dimensions, on 1 repo. |
| Originality & Engineering | 15% | 8.5 | Reusability is claimed but has never been shown. |
| Practical Impact & Clarity | 15% | 6.5 | Click only. The README is dense. Repo, deploy, deck and video don't exist yet. |

The Track 1 explainer judges **the factory, not the tasks**, and asks for it to be **reusable across repositories** with **no hard-coding**. The brief also asks for evidence that the factory makes **different, reliable, repeatable** challenges.

So the biggest lever is to **run the same factory on a second repo (marshmallow)**. After that:
- add generated tasks on the click dimensions that only have curated tasks;
- make the difficulty signal real;
- add explicit repeatability evidence.

**Target:** about 8.6–8.9 / 10.

`main` at `1f85189` already wires `RepoProfile` into the factory. The slug regex, Grading Rules footer, prompts and P2P discovery already read the profile. What remains is listed under W1.

## Workstreams, in order

### W0 — Submission P0s (owner, ~1h, do first)
1. Create the public `github.com/r-rai/forgebench` and push `main`.
   - Check that `.github/workflows/verify.yml` and `harbor.yml` go green.
   - Check that the README clone URL resolves.
2. **Optional (owner decision, 4 Dec):** deploy the Hugging Face Space from the root `Dockerfile`, which replays recorded runs, and paste the URL into the README. Innodata doesn't require it; the required items are the public GitHub link, the demo video and the deck on the official template. Try it once. If the deploy fights you, drop it, and have the README point to the 3-command quickstart and the video. It never blocks CP1.
3. Download the **official Innodata deck template** from the submission tab now, so it doesn't block W7.

### W1 — Remove the last click-specific code (Worker 1, ~1.5h, $0)

| Where | Change |
| :--- | :--- |
| `backend/factory/cartographer.py:20` (`DEFAULT_CLICK_REPO`), and its use in `verifier.py` | Add an optional `localClone` field to the profile (default `.cache/<name>`) and resolve the clone from the profile. Rename `ClickCartographer` to `RepoCartographer`, keeping `ClickCartographer = RepoCartographer` as an alias. |
| `backend/cli.py` `_cmd_generate_propose` and `--dimensions` | Only iterate the dimensions the profile defines. A profile may define a subset; marshmallow has no `testing` dimension. |
| `backend/cli.py` `validate` | Only validate `harbor_tasks/*` whose `task.toml` `repo` matches `profile.repo_url`. |
| `backend/cli.py` report strings (`:145`, `:1126`, `:1148`, `:1205`) | Take the repo, commit and P2P count from the profile or the integrity manifest. |
| `backend/app/main.py:129`, `:174`, `:486` | Read the repo per task from `task.toml`. The SSE stage text uses the task's own repo and commit. `HealthResponse` may list `repos: [...]`; changes are additive only. |
| `backend/factory/packager.py:432` | Default tags use `profile.package`, not `"click"`. |
| `backend/factory/synthesizer.py` `_WORD_STOPWORDS` (`"click"`) | Add `profile.package` to the stopwords at call time. |
| `profile.py` and the env Dockerfile template | Add optional `extraTestDeps`, rendered into `pip install`, for repos that need test-only dependencies. |

**Guard:**
- Non-live `generate --count 5 --output-dir /tmp/regen` must still match the committed 5 curated click tasks byte for byte (`diff -rq -x __pycache__`).
- `tests/test_profile.py` must pass. Add a test that loads every `profiles/*.json`.

### W2 — Second repo: marshmallow (Worker 1, ~3h + run time, ≤ $4)
1. **Write `backend/factory/profiles/marshmallow.json`.**
   - Use the latest release tag and its full 40-character SHA, `srcRoot: "src"`, `package: "marshmallow"` and `testsRoot: "tests"`.
   - Set `extraTestDeps` from its test extras.
   - Use the same `environmentDockerfile` as click.
2. **Map the frozen dimensions** (`VariationDimension` stays unchanged). Write a marshmallow-specific `behaviour` description for each one:
   - `constraints` → `src/marshmallow/validate.py` (+ `__init__.py`)
   - `param_types` → `src/marshmallow/fields.py` (+ `__init__.py`)
   - `lifecycle` → `src/marshmallow/decorators.py`, `src/marshmallow/schema.py`
   - `formatting` → `src/marshmallow/error_store.py`, `src/marshmallow/exceptions.py`
3. **Clone into `.cache/marshmallow`.** Check the 3× stable P2P baseline, and that `harbor run -a nop` builds on a hand-made smoke package.
4. **Run the factory:**
   ```bash
   .venv/bin/python -m backend.cli generate --profile marshmallow --propose 8 --live --harbor --fetch-upstream \
     --ledger-out seed/evidence/factory-run-marshmallow.json --report-out docs/FACTORY-RUN-marshmallow.md
   ```
5. **Acceptance:** at least 2 accepted `marshmallow-*` tasks in at least 2 dimensions.
   - Each needs Docker nop `0.0` and oracle `1.0`, at least 3 mutants killed and 4–8 F2P tests.
   - Every rejection must be in the ledger.
6. **Fallback:** if the baseline is flaky or slower than 3 minutes, switch to `pallets/itsdangerous` and record why in HANDOFF.
   - If fewer than 2 tasks are accepted, run `--propose 4` once more and stop there.

### W3 — Click top-up on the curated-only dimensions (Worker 1, ≤ $4)
1. **Optional (≤1h):** add an indentation-tolerant fallback to `_apply_edit_blocks_in_worktree` (`synthesizer.py:787`).
   - Run it only after the exact and trailing-whitespace matches fail.
   - Accept it only when **exactly one** window's lines are equal after `strip()`.
   - Re-indent the replacement by the measured indent offset.
   - Add a unit test in `backend/tests/`.
   - In both earlier runs, edit blocks that didn't match the source caused 2 of the 3 rejections.
2. **Run the top-up:**
   ```bash
   .venv/bin/python -m backend.cli generate --propose 8 --dimensions constraints,param_types,formatting --live --harbor \
     --fetch-upstream --ledger-out seed/evidence/factory-run-click-2.json --report-out docs/FACTORY-RUN-click-2.md
   ```
3. **Acceptance:** model-generated click tasks cover at least 4 of the 5 dimensions.

### W4 — Candidate eval in the factory's own edit format (Worker 1, ~2h, ≤ $3)
1. In `run_candidate_eval` (`synthesizer.py:1719`), replace `_DIFF_FORMAT_RULES` (`:320`) with the search/replace edit-block format Head A uses.
   - Apply the edits with `_apply_edit_blocks_in_worktree`.
   - Allowed paths are any `.py` file under `src/<package>/`.
   - Send no repair feedback.
   - Record `evalHarness: "v3-edit-blocks"`.
2. Run `validate --eval --efforts low,medium --export-seed seed/demo-data.json` for each profile.
3. In `docs/EVAL-MATRIX.md`, keep the old unified-diff (v2) tables under "History".
4. Regenerate `seed/evidence/difficulty.json` with `scripts/difficulty_from_eval.py`, and write the labels into `task.toml`.
   - **Goal:** no labels limited by patch format, and a real spread across easy, medium and hard.
   - Report the honest result whatever it is.

### W5 — Reliability and repeatability evidence (Worker 3, ~1.5h, $0)
1. **New `scripts/repeatability.py`.** It writes `seed/evidence/repeatability.json` and needs a test in `tests/`. It covers 2 things:
   - **Grader:** Docker `harbor run` nop and oracle, 3 times per task. Record every reward; the variance should be 0.
   - **Packaging:** run non-live `generate` twice and record the SHA-256 of each output tree. The two hashes must match.
2. **Per-repo evidence scripts:**
   - `scripts/orthogonality.py`: only pair tasks from the same repo.
   - `scripts/contamination_search.py`: `--repo` comes from each task's `task.toml`.
   - Re-run both, then `scripts/export_swebench.py`.

### W6 — Studio (Worker 2, ~2h)
1. **Task cards:** add a repo badge (click / marshmallow) and a repo filter.
2. **Factory Run Ledger:**
   - Show all runs, grouped per repo.
   - The headline is the aggregate **N proposed → K accepted** with cost per accepted task.
   - Add `factoryRuns[]` to the seed and keep `factoryRun`; the change is additive only.
   - Update `scripts/sync_frontend_seed.py` to match.
3. **Evidence cards:** add a repeatability card and the v3 difficulty spread.
4. **After any change under `harbor_tasks/`:** run `python3 scripts/sync_frontend_seed.py`.
5. **Screenshots:** re-capture `docs/assets/01–03` at 1440×900 with 0 console errors.

### W7 — Clarity and pitch (Worker 3 + owner, ~3h, never cut)
1. **README first screen (≤25 lines):**
   - one-line problem;
   - factory diagram;
   - headline numbers across **both repos** (proposed → accepted, cost per task, tasks, dimensions);
   - a 3-command quickstart.

   Move the detail into `docs/`. Keep the honest-disclosure section, updated for the new runs.
2. **Deck:** use the **official Innodata template**: ≤6 slides, PDF, ≤5 MB. Slides:
   1. problem;
   2. factory loop;
   3. validation gates;
   4. variation and difficulty;
   5. two-repo reusability and the ledger;
   6. how to run it, plus the AI-tool disclosure.
3. **Video:** 120s, following README §Storyboard. Update it to show the marshmallow run. **Record it at 6 Dec 12:00 IST, a fixed time**, using whatever W8–W12 has delivered (see the `docs/ORCHESTRATION-PLAN.md` schedule).
4. **Final gate:** run `VERIFY_SUBMIT=1 ./scripts/verify.sh`, then tag `freeze`.

### W8–W12 — Bug-fix, refactor and business-language task types → `docs/TASK-TYPES-PLAN.md`
- Start after W7 prep, at **4 Dec 12:00 IST at the latest** (checkpoint CP1 in `docs/ORCHESTRATION-PLAN.md`, FINAL (latest version), which sets the schedule, tiers and owners).
- **Do W7 deck/video prep now. Record the video at 6 Dec 12:00 IST whatever state the work is in; finalise README numbers after the 6 Dec 08:00 feature freeze.**
- Has its own $12 MiniMax cap, approved by the owner on 3 Dec. The Groq Judge (H7) is approved and free-tier.

## Cut order if late (first cut → last cut)
1. W3 indentation fallback
2. W6 repo filter
3. W4 `medium` effort
4. W3 run
5. W5
6. W2

**W0 and W7 are never cut.**

## Guardrails
- **Never hand-edit a generated patch or test.** Any normalization must be disclosed in the README "How the committed tasks were made" section.
- **The `.env` file is read only by the CLI.** Never print, log or commit `MINIMAX_API_KEY`. Stop all live calls at $15 total.
- **After each workstream:**
  - `VERIFY_FAST=1 ./scripts/verify.sh`
  - `.venv/bin/python -m pytest -q tests/ backend/tests`
  - `validate --harbor --profile <name>` on the new tasks
  - update `docs/HANDOFF.md` (keep it under 80 lines)
- **Keep the swarm write locks in `CLAUDE.md`:**
  - Worker 1: `backend/` + profiles.
  - Worker 2: `frontend/`.
  - Worker 3: `seed/`, `tests/`, `docs/assets/`, `README.md` + new `scripts/`.
- **Escalation:** after 2 failed strikes on the same bug, write the escalation in HANDOFF for Claude's `surgical-debugger`.

## Done when
- [ ] The public repo is up and CI is green. If the optional HF Space was deployed, its URL loads; if not, the README says how to run it locally.
- [ ] `profiles/marshmallow.json` exists, with at least 2 Docker-sealed `marshmallow-*` tasks and their ledger.
- [ ] Generated click tasks cover at least 4 of 5 dimensions, and every run is in `factoryRuns[]`.
- [ ] Eval harness v3 has been recorded, and `difficulty.json` has no format-limited labels.
- [ ] `repeatability.json` shows 0 reward variance and identical tree hashes.
- [ ] Non-live click `generate` is still byte-identical to the committed tasks.
- [ ] The Studio shows both repos, all ledgers and the new evidence cards, and screenshots are re-captured.
- [ ] The README first screen is rewritten, the deck uses the official template, the video is linked, and `VERIFY_SUBMIT=1 verify.sh` passes.
