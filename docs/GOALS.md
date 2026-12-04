# Machine-Checkable Hackathon Goals — ForgeBench (Innodata AI Hackathon 2026)

Write verifiable end states backed by an executable command or host-verified browser artifact—never vague process prompts.

## Tier 1 — Code, Harbor Schema & Compliance Gate (0 Tokens, Enforced by Stop Hooks & Pre-Commit)
- [x] `./scripts/verify.sh` exits `0` (zero leaked secrets incl. MiniMax `sk-api-`/`sk-cp-` keys, zero placeholder tokens, clean frontend `typecheck` & `build`, clean Python `compileall` & `pytest -q` — with Node 22 on `PATH`).
- [x] Every generated Harbor package under `harbor_tasks/<task-slug>/` contains all 5 mandatory components (`task.toml`, leak-free `instruction.md`, `environment/Dockerfile`, `solution/solve.sh` + `solution/feature.patch`, and `tests/test.sh` + `tests/test_feature.py` + `tests/fail_to_pass.json` + `tests/pass_to_pass.json`).
- [x] Pre-submit (`VERIFY_SUBMIT=1 ./scripts/verify.sh`): exits `0` with zero leftover `[bracket]` template tokens in `README.md` / submission docs, and all local `docs/assets/*.png` images exist and are non-empty.
- [x] One-command judge script (`bash scripts/judge_run.sh`, plus `--quick`) passes all checks (`13/13 PASS`, `24m 57s` full / `5m 38s` `--quick`), and reproducible evidence generators (`scripts/validation_table.py`, `scripts/failure_gallery.py`, `scripts/variation_matrix.py`, `scripts/manual_fixes.py`) pass `--check`.
- [ ] Submission Deliverables Ready: 120s walkthrough demo video recorded & uploaded, solution deck PDF exported (`<= 5 MB`), `README.md` declares all models & tools, and downloadable `.zip` of all verified Harbor packages works (`GET /api/tasks/export-suite`).

## Tier 2 — Contract, MiniMax Ping, 5-Gate Verifier & Harbor Docker Gate (Worker 1)
- [ ] By H4: Live MiniMax API Ping (`https://api.minimax.io/v1`) succeeds with real `.env` key, `harbor==0.25.0` CLI is verified in `.venv`, and Hugging Face Space (`Docker`, port `7860`) walking skeleton URL returns HTTP `200`. (Local `MiniMax` + `harbor==0.25.0` verified; HF Space deploy is **optional** per the owner on 4 Dec: Innodata requires a GitHub link, a video and a deck, not a hosted URL.)
- [x] Primary endpoints `POST /api/factory/generate` and `POST /api/eval/run` return HTTP `200` with schema-valid JSON in `<10s`, and `/api/factory/generate/stream` emits `<300ms` progressive SSE stage feedback.
- [x] Missing `MINIMAX_API_KEY` or hosted Space without Docker triggers honest `"Recorded Run (Pre-Verified Harbor Output)"` replay from CLI-generated `seed/demo-data.json` (`fallbackUsed: true`)—never fabricated metrics.
- [x] Baseline `pallets/click@cf19179e8e2fd54c601378cec9e0d21bb12b6fb1` regression suite (`2,434` tests; plus `1,192` for `marshmallow@a38b7f6842042e65fd1a485ed152ca99f87880c0`) is run **3x** inside Docker to filter out any flaky tests before locking `tests/pass_to_pass.json`.
- [x] Each generated feature task includes **6–8 F2P tests** in `tests/fail_to_pass.json` (for meaningful fractional reward granularity) and passes blind solver + ambiguity checks.
- [x] `pytest -q` (and `npm run test:smoke` in `frontend/`) passes with `0` failures and `0` skipped tests in-process with **no running server, no network, and no API keys**.
- [x] **Track 1 submission suite (`11` `pallets/click@8.5.1` feature tasks: `6` factory-generated + `5` curated baseline)** plus **reusability proof (`4` `marshmallow@4.4.0` feature tasks)** and **disclosed out-of-scope extension (`4` procedural `bugfix` tasks)** pass the full validation matrix (`docs/VALIDATION-EVIDENCE.md`):
  - `harbor lint` passes with `0` errors (`19/19`).
  - `harbor run -p <task_dir> -a nop -k 1 -o <out_dir> --no-delete -y` writes `0.0` to `reward.txt` (`100%` P2P pass, `0%` F2P pass).
  - `harbor run -p <task_dir> -a oracle -k 1 -o <out_dir> --no-delete -y` writes `1.0` to `reward.txt` (`100%` F2P + P2P pass).
  - Automated AST mutation testing evaluates up to 12 mutants of `feature.patch`, reports the honest killed/total score (survivors listed), and kills `>= 3` (`119/127` across the 11 click feature tasks; `44/46` across the 4 marshmallow feature tasks).
  - Pairwise novelty & upstream non-existence check confirms distinct behavioral tasks across `pallets/click` and `marshmallow` modules (`19/19` diagonal, `0/799` off-diagonal F2P passes).
  - `bash scripts/probe_reward_hacks.sh` scores every known reward hack (`src/pytest.py` shadow, `pytest11` plugin) at `0.0` in Docker (`3/3`).

## Tier 3 — Visual Studio & Demo Gate (Workers 2 & 3)
- [x] Studio landing view renders above the fold at `1440x900` with realistic `pallets/click@cf19179e8e2fd54c601378cec9e0d21bb12b6fb1` + `marshmallow@a38b7f6842042e65fd1a485ed152ca99f87880c0` Harbor task data in `<3s` and zero login wall.
- [x] Clicking `Run Demo Factory` (`Demo Mode`) completes the end-to-end happy path with `<300ms` initial SSE stage feedback, visible "Before -> After" proof, `0` console errors, and `0` failed `4xx/5xx` requests.
- [x] Mobile viewport (`390x844`) renders with `0` horizontal overflow.
- [x] 3 host-verified screenshots copied from `<Artifact Directory Path>` into `docs/assets/01-hero.png`, `docs/assets/02-workflow.png`, `docs/assets/03-result.png`.

## Bounded `/goal` Recipes
- **Antigravity (`/goal`)**: Use for multi-step build, Harbor container verification, and browser QA slices on Gemini Ultra 5x (`./scripts/verify.sh` + `browser` subagent verification).
- **Claude Code (`/goal` — use sparingly on Claude Pro; never `/loop`)**:
  ```text
  /goal VERIFY_FAST=1 ./scripts/verify.sh and pytest -q both exit 0 with 0 failures. If not met after 5 fix attempts, stop and write the blocker to docs/HANDOFF.md.
  ```
