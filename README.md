# ForgeBench

Manual RLVR coding benchmarks leak via memorized PRs and coupled tests. ForgeBench is a **reusable coding-task factory, not a hand-made task set**. It reads a repository, proposes new features, and writes each task package: requirement (`instruction.md`), reference code (`solution/feature.patch`) and tests (`tests/`). Blind author agents write the parts, and deterministic Harbor `v0.25.0` gates (which always veto) prove every task gradable before it ships. **The submission suite is built on `pallets/click@8.5.1`.** The same pipeline, plugged into `marshmallow-code/marshmallow@4.4.0` with nothing changed but a profile file, shows that it can switch repositories.

```mermaid
flowchart LR
  AST["AST Cartographer / Repo Profile"] --> H0["Head 0 / Specialist (MiniMax Author)"]
  H0 --> CG{"Deterministic Gates (Veto P1)"}
  CG --> HB["Blind Verification (Head A / Head B / F2P / P2P / Mutants / Leak / Ambiguity)"]
  HB --> JDG["Calibrated Judge (Gemini / Panel)"]
  JDG --> POL{"Policy Table P1-P15"}
  POL -->|accept| OUT["harbor_tasks/ + Studio"]
  POL -->|uncertain / split| HUM["Human Review Queue (review.json)"]
  REQ["Business Request / Mining Slot"] --> RTR["Router (Gemini, thinking=low)"] --> H0
```

## Submission Suite & Reusability Proof

| Set | Tasks | Role |
| :--- | :--- | :--- |
| **Submission suite: `pallets/click@8.5.1` feature tasks** | **`11`** (`6` factory-generated + `5` curated baseline) | The Track 1 deliverable: new behaviour on the unmodified release commit, absent upstream, across all `5` click dimensions (`constraints 2`, `param_types 2`, `lifecycle 2`, `formatting 2`, `testing 3`). All `11` score Docker `nop = 0.0` / `oracle = 1.0` with `P2P = 2434/2434`. |
| Reusability proof: `marshmallow-code/marshmallow@4.4.0` | `4` feature tasks | The same factory code with a second profile (`backend/factory/profiles/marshmallow.json`): `P2P = 1192/1192`, `nop 0.0` / `oracle 1.0`. |
| Extension (outside Track 1 scope) | `4` bug-fix tasks (`2` click + `2` marshmallow) | The Participant Guide puts bug fixes out of scope, so these aren't part of the submission suite. They show the pipeline's procedural defect injection through a history-scrubbed `environment/base.patch`. |
| Refactor pipeline | `0` sealed | Built and run, and `4` candidates passed every deterministic gate, but none was sealed (see Disclosed Cuts). |

### Submission Suite Behaviour Variation (`11` `pallets/click` Feature Tasks)

<!-- BEGIN:CLICK_BEHAVIOUR_TABLE -->
| Slug | New Behaviour | Target Module(s) | Dimension | Variation Type | Difficulty | Source |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| [`click-at-least-one-option-requirements`](harbor_tasks/click-at-least-one-option-requirements/) | At-Least-One Option Requirement Groups (`at_least_one_of`, `OptionConstraint`, `add_option_constraint`) | `src/click/__init__.py`, `src/click/core.py`, `src/click/decorators.py` | `constraints` | `new rule` | `easy` | `generated` |
| [`click-mutex-option-groups`](harbor_tasks/click-mutex-option-groups/) | Mutually Exclusive Option Constraint Groups (`mutually_exclusive`, `constraint_groups`) | `src/click/core.py`, `src/click/decorators.py`, `src/click/__init__.py` | `constraints` | `new rule` | `easy (saturated)` | `curated` |
| [`click-grouped-help-sections`](harbor_tasks/click-grouped-help-sections/) | Grouped Option Help Sections (`help_group`, `write_grouped_dl`) | `src/click/formatting.py`, `src/click/core.py` | `formatting` | `new surface` | `easy (saturated)` | `curated` |
| [`click-ranked-help-ordering`](harbor_tasks/click-ranked-help-ordering/) | Ranked Help Definition Lists (`write_ranked_dl`, `help_order`) | `src/click/core.py`, `src/click/formatting.py` | `formatting` | `new rule` | `hard` | `generated` |
| [`click-command-exception-interceptor`](harbor_tasks/click-command-exception-interceptor/) | Per-command callback exception interception (`on_exception`) | `src/click/core.py` | `lifecycle` | `new interaction` | `easy` | `generated` |
| [`click-command-lifecycle-hooks`](harbor_tasks/click-command-lifecycle-hooks/) | Command Pre/Post Invocation Lifecycle Hooks (`before_invoke`, `after_invoke`, `before_invoke_hooks`, `after_invoke_hooks`) | `src/click/core.py`, `src/click/decorators.py`, `src/click/__init__.py` | `lifecycle` | `new interaction` | `medium` | `curated` |
| [`click-byte-size-param-type`](harbor_tasks/click-byte-size-param-type/) | ByteSize parameter type (`ByteSize`) | `src/click/__init__.py`, `src/click/types.py` | `param_types` | `new surface` | `hard` | `generated` |
| [`click-duration-paramtype`](harbor_tasks/click-duration-paramtype/) | Human-Readable Duration ParamType (`Duration`, `DurationInfoDict`) | `src/click/types.py`, `src/click/__init__.py` | `param_types` | `new surface` | `easy` | `curated` |
| [`click-result-channel-aware-output-assertions`](harbor_tasks/click-result-channel-aware-output-assertions/) | Post-invocation, channel-specific output assertions (`assert_output`, `assert_output_contains`) | `src/click/testing.py` | `testing` | `new interaction` | `easy (saturated)` | `generated` |
| [`click-runner-transcript-json`](harbor_tasks/click-runner-transcript-json/) | CliRunner JSON Invocation & Execution Transcript Helpers (`stdout_lines`, `stderr_lines`, `assert_ok`, `invoke_json`) | `src/click/testing.py` | `testing` | `new surface` | `easy (saturated)` | `curated` |
| [`click-testing-env-mutation-capture`](harbor_tasks/click-testing-env-mutation-capture/) | CLI Runner Environment Mutation Capture (`EnvChange`, `diff_environment`, `env_changes`) | `src/click/testing.py` | `testing` | `new interaction` | `easy` | `generated` |
<!-- END:CLICK_BEHAVIOUR_TABLE -->

## How ForgeBench Answers the Track 1 Brief

| What the explainer asks for | Where ForgeBench shows it |
| :--- | :--- |
| "It's about the factory, not the task": a pipeline you can reuse and switch to a different repository | Repo-specific settings live in one profile (`backend/factory/profiles/*.json`). The same code produced the click and marshmallow tasks (see Bring Your Own Repo). `31` recorded factory runs: `91` proposals → `14` accepted, with every rejection reason in a ledger ([5-gate failure gallery](docs/FAILURE-GALLERY.md)). |
| Task anatomy: requirement + reference code + tests | `instruction.md`, `solution/feature.patch`, and `tests/` (`test_feature.py`, `fail_to_pass.json`, `pass_to_pass.json`) in every Harbor package |
| Validation matrix: the base passes, the feature passes, and removing the feature fails the new tests | Docker `nop = 0.0` and `oracle = 1.0` on all tasks, the full P2P suite run `3×` to drop flaky tests, `>= 3` AST mutants of the patch killed per feature task, and `114/114` repeat runs with `0.000` variance ([per-task evidence](docs/VALIDATION-EVIDENCE.md)) |
| Meaningful variation, not cosmetic (a "Black Friday" vs. "Christmas" banner is weak) | `5` behaviour dimensions mapped to different modules, a novelty gate (AST Jaccard `< 0.45`), and a cross-task check: `0/799` off-diagonal F2P passes, so no task's tests are satisfied by another task's solution |
| Originality: guards and checkpoints inside the pipeline | Blind heads (`0` blindness violations in `43` checks), leak and ambiguity gates, a policy table where deterministic gates veto the LLM Judge, and tamper-resistant grading (`3/3` reward-hack probes score `0.0`) |

**How rewards are decided:** every reward comes from deterministic `pytest` in the separate Harbor verifier (`tests/grade.py`): `0.0` if any P2P test fails, otherwise `passed_F2P / total_F2P`. The LLM Judge only curates. It decides whether a gate-passing candidate ships (accept, revise or escalate to a human), never sets a reward, and cannot override a failed gate.

## Bring Your Own Repo

1. Write `backend/factory/profiles/<name>.json`: clone URL, release tag + full `baseCommit`, `srcRoot` / `package` / `testsRoot`, test command and extra test dependencies, the environment Dockerfile lines, and which modules map to each of the `5` variation dimensions (with a one-line behaviour description). `marshmallow.json` is a complete example.
2. Clone the repo at that commit into `.cache/<name>` (`git clone <cloneUrl> .cache/<name> && git -C .cache/<name> checkout <baseCommit>`).
3. Run the factory: `.venv/bin/python -m backend.cli generate --profile <name> --propose 8 --live --harbor --task-types feature,bugfix,refactor --styles technical,business`, then `validate --profile <name> --harbor`.

**Current limits:** Python repos with a `pytest` suite only (cartography and mutation testing use Python's `ast`). The profile is written by hand. The `5` variation dimensions are a fixed vocabulary that each profile maps onto its own modules.

**All `19` committed tasks (Feature Freeze):** **19 Harbor tasks** (`13 pallets/click@8.5.1` + `6 marshmallow-code/marshmallow@4.4.0`; `14` factory-generated + `5` curated baseline; `15` feature + `4` bugfix; `12` technical + `7` business; `19` SWE-bench JSONL rows) · **Scorecard (`31` runs):** `91 proposed → 14 accepted` (`15.38%` yield; `$13.64` total ledger spend, **`$0.97`/accepted task**; `feature 64→10`, `bugfix 13→4 [30.77%]`, `refactor 14→0` Tier 2 cut; detailed `factoryRuns[]` subset shows `11 of 31` runs: `47 → 14` at `$6.84`) · **`114/114` Docker repeatability (`0.000` variance)** + identical packaging SHA-256 · **`19/19` diag / `0/799` off-diag orthogonality** (`0/106` base control) · **`0` contamination hits** across all `14` generated tasks · **`29` runs / `43` checks / `0` blindness violations** · **`4/4` bug-fix leak probes PASS** · **`3/3` reward-hack probes `0.0`** · **v3 difficulty (`19/19` evaluated):** `6 reject / 5 easy / 1 medium / 7 hard` (`feature`: `6R/5E/1M/3H`, `0/3` hard format-limited; `bugfix`: `0R/0E/0M/4H`, `4/4` format-limited).

**Quickstart (One-command judge verification — no API keys):**
```bash
bash scripts/judge_run.sh          # curated parity (5/5) + recorded ledger replay + 11 click Docker nop/oracle (24m 57s local)
bash scripts/judge_run.sh --quick  # offline curated parity + ledger replay only, skips Docker (5m 38s local)
```

**Quickstart (Docker — single command, Studio + Demo Mode at `:8000`):**
```bash
git clone https://github.com/r-rai/forgebench.git && cd forgebench
docker build -t forgebench . && docker run --rm -p 8000:7860 forgebench
```
*(The container listens on port `7860` per `Dockerfile`; `-p 8000:7860` exposes the Studio at `http://127.0.0.1:8000`.)*

**Quickstart (Local source on a fresh clone):**
```bash
git clone https://github.com/r-rai/forgebench.git && cd forgebench && cp .env.example .env
python3 -m venv .venv && .venv/bin/pip install -r backend/requirements.txt   # includes harbor==0.25.0
(cd frontend && npm ci && npm run build)                                     # builds frontend/dist/ served at /
.venv/bin/uvicorn backend.app.main:app --host 0.0.0.0 --port 8000            # Studio + Demo Mode at http://127.0.0.1:8000
```
*(Optional CLI validation: `.venv/bin/python -m backend.cli validate --profile click --harbor`, or `--profile marshmallow`.)*

**Built for:** Innodata AI Hackathon 2026 (Challenge 01: Coding Task Factory) · **Deep Docs:** [Validation Evidence](docs/VALIDATION-EVIDENCE.md) · [Failure Gallery](docs/FAILURE-GALLERY.md) · [Manual Fixes](docs/MANUAL-FIXES.md) · [Architecture & CLI](docs/ARCHITECTURE-DETAILS.md) · [Governance & Policy P1–P15](docs/GOVERNANCE.md) · [Agent Cards](docs/AGENT-CARDS.md) · [Deck Outline](docs/DECK-OUTLINE.md) · [120s Storyboard](docs/STORYBOARD.md) · [Eval Matrix](docs/EVAL-MATRIX.md) · [Orchestration Plan](docs/ORCHESTRATION-PLAN.md)

## Verified Studio Screenshots

### 1. Multi-Repo Landing Hero, KPI Strip & Aggregate Factory Run Ledger (`1440x900`)
![ForgeBench Hero Studio](docs/assets/01-hero.png)

### 2. Bugfix `Before (base.patch)` vs. `After (feature.patch)` Inspector & 5-Gate Evidence
![ForgeBench Bugfix Before After Diff and Validation](docs/assets/02-workflow.png)

### 3. Evidence Card (`By type:`, Repeatability, Variation Matrix) & Behavioral Orthogonality
![ForgeBench Evidence Card and Orthogonality Grid](docs/assets/03-result.png)

## Task Types, Instruction Styles & Orchestration (`§8.2` & `P1–P15`)

ForgeBench's submission suite is `feature` tasks. The pipeline can also build `bugfix` tasks (a disclosed extension; bug fixes are outside Track 1 scope) and has a `refactor` pipeline (`0` sealed). It supports two instruction styles (`technical`, `business`), governed by `backend/factory/tasktypes/` and deterministic orchestrator policy rules (`docs/GOVERNANCE.md`):

| Gate | `feature` (`15` in suite) | `bugfix` (`4` in suite) | `refactor` (`Tier 2` — pipeline verified, `0` sealed) |
| :--- | :--- | :--- | :--- |
| **Base state seen by agent** | `base_commit` | `base_commit` + history-scrubbed `environment/base.patch` | `base_commit` |
| **nop / oracle Harbor reward** | `0.0 / 1.0` | `0.0 / 1.0` | `0.0 / 1.0` |
| **P2P suite on oracle** | All pass (`2,434` click / `1,192` marshmallow) | All pass (`base.patch` reverts to failing F2P/P2P) | All pass (behaviour preserved) |
| **F2P count** | `4–8` | `2–6` | `3–8` (structural + behaviour) |
| **AST mutation gate** | `>= 3` patch mutants killed by F2P | Optional sibling evidence (`1–15` line fix) | `>= 3` mutants of new helper killed by existing P2P |
| **Blind solver / ambiguity** | `k=1` (`technical`), `k=3` >=2 pass (`business`) | `k=2`, `>= 1` passes | `k=2` >=1 passes (`k=3` >=2 if `business`) |
| **Leak & black-box AST gate** | No code/diff markers (`blackbox_gate` on `business`) | Symptom-only report; no paths, lines, `_private`, or patch diffs | No code; `fb_structure.py` helper assertions only |
| **Novelty / dedupe** | Symbols + AST Jaccard `< 0.45` (absent on `base` & `main`) | Unique `(file, qualname)` bug site | Unique `(file, qualnames)` + new helper absent upstream |

**Variation Matrix (`seed/evidence/variation.json`):** `19` total tasks across `14` populated cells — `byRepo`: `pallets/click` (`13`), `marshmallow-code/marshmallow` (`6`) · `byTaskType`: `feature` (`15`), `bugfix` (`4`) · `byStyle`: `technical` (`12`), `business` (`7`).

## How the Committed Tasks Were Made (Honest Disclosure)

- **14 factory-generated tasks (tagged `generated` in `task.toml`):**
  - **W1–W4 `technical` `feature` tasks (`7` accepted across `5` `MiniMax-M3` runs, `$5.04`):**
    - `pallets/click@8.5.1` (`5` tasks, `13 → 5`): `click-command-exception-interceptor`, `click-testing-env-mutation-capture` ([Run 1](docs/FACTORY-RUN.md)), `click-ranked-help-ordering`, `click-byte-size-param-type`, `click-at-least-one-option-requirements` ([Run 2](docs/FACTORY-RUN-click-2.md)). Standard `## Grading Rules` footer normalization applied to Run 1's two click tasks (Docker re-verified `0.0 / 1.0`).
    - `marshmallow-code/marshmallow@4.4.0` (`2` tasks, `16 → 2`): `marshmallow-validation-error-json-pointer`, `marshmallow-exact-type-validator` ([Runs 1–3](docs/FACTORY-RUN-marshmallow.md), [`-2`](docs/FACTORY-RUN-marshmallow-2.md), [`-3`](docs/FACTORY-RUN-marshmallow-3.md)). Batch 2's placeholder-email disqualification introduced `_PLACEHOLDER_RE`.
  - **W9 `business` `feature` tasks (`3` accepted under ambiguity + black-box AST gates):**
    - `click-result-channel-aware-output-assertions` (`testing`), `marshmallow-canonical-error-json` (`formatting`), `marshmallow-semver-validator` (`constraints`).
  - **W10 procedural `bugfix` tasks (`4` accepted: `3` `escaped`, `1` `ci_red`, `$0.43` MiniMax):**
    - `click-badparameter-explicit-param-overwritten`, `click-string-fails-to-decode-bytes-with`, `marshmallow-long-malformed-urls-are-rejected-more`, `marshmallow-register-false-schema-registration`. All 4 inject defects via history-scrubbed `environment/base.patch`, reverse via `solution/feature.patch`, and pass `scripts/probe_bugfix_leaks.sh` (`4/4 PASS`).
    - *Historical drop disclosure:* `click-context-object-propagation` (`seed/evidence/factory-run-bugfix-click.json`) and `click-paragraph-wrap-indentation` (`seed/evidence/factory-run-bugfix-click-2.json`) passed every deterministic + Docker gate (`0.0/1.0`, `P2P=2434/2434`) and received a Judge `accept` verdict, but were dropped without a terminal decision when `P15` (`grounding_cap_revise`) requested a revision skipped for `bugfix` slots in `backend/cli.py`. `cli.py` now records a terminal `P10` escalation into `review.json` (the historical ledgers are preserved untouched and were not re-run live).
- **5 curated baseline tasks:** Hand-checked `FeatureContract` blueprints in `backend/factory/blueprints.py` (one per `click` dimension). Non-live `generate --profile click --count 5` reproduces them byte-for-byte.
- **Difficulty Labels & Saturation Disclosure (`seed/evidence/difficulty.json`):**
  - **Format-limited `bugfix` `hard` labels (`4/4`):** All `4` bugfix tasks are labeled `difficulty = "hard"` in `task.toml` and `difficulty.json` because candidate evals failed with `patch did not apply` (`formatLimited: true`, `0/2` solved) under 1-shot `v3-edit-blocks` on symptom-only bug reports + `base.patch` — this reflects edit-format failures in the eval harness rather than unsolvable reasoning.
  - **Saturated feature tasks (`6/15`):** `6` shipped feature tasks (`click-grouped-help-sections`, `click-mutex-option-groups`, `click-runner-transcript-json`, `click-result-channel-aware-output-assertions`, `marshmallow-canonical-error-json`, `marshmallow-exact-type-validator`) solved at every evaluated reasoning level and are labeled `reject` (too easy / saturated) by our eval rule. Because Harbor `0.25.0`'s `Difficulty` enum accepts only `easy`, `medium`, `hard`, or `unknown`, their `task.toml` maps `reject -> difficulty = "easy"` with a `"saturated"` tag in `tags`, and they remain in the suite with full disclosure.
- **Orchestrator Calibration & Budget Disclosure (`seed/evidence/judge-calibration.json`, `docs/ORCHESTRATION-PLAN.md` v1.2):**
  - `gemini-3.8-flash` Judge calibration: `feature` (`recall=0.9375`, `precision=0.8824`, `cleanAcceptRate=0.50` -> `advisory` under Policy `P12`, `$0.2118`); `bugfix` (`recall=0.75`, `precision=0.8571`, `cleanAcceptRate=0.50` -> `advisory` under Policy `P12`, `$0.0766`). Router `--route-only` calibration: `12/12` raw route accuracy, `11/12` final policy accuracy (`$0.0239`).
  - **Offline Ledger Replay (`tests/test_orchestrator_replay.py`):** `25/26` schema-v2 ledgers in `seed/evidence/` replay identically under `--simulate`; `seed/evidence/factory-run-business-marshmallow.json` (`prop-01`, seq `12`) has 1 disclosed policy-evolution divergence (`P13 panel` recorded vs `P10 escalate` replayed after `P13` was updated to yield to `P10` once `panel_votes` exist — historical ledger preserved untouched per G11).
  - **Disclosed Cuts (Tier 1 & Tier 2):**
    1. **W11 procedural `refactor` sealed tasks (`refactor 14→0` sealed):** Full pipeline (`smells.py`, `compute_refactor_deltas`, `run_helper_p2p_mutation_check`, `fb_structure.py`, `RefactorSpecialist`, `test_w11_refactor.py`) is built, unit-tested, and live-verified across `6` runs (`14` proposed, `$1.9617 / $2.00` MiniMax sub-cap, `$0.2883` Gemini). `4` candidates passed deterministic + F2P + helper-P2P mutations (`8/10`, `8/8`) + Docker Harbor `0.0/1.0` + `2/2` ambiguity, vetoed at Policy `P10`/`P12` Judge review; spend stopped cleanly at the `$2.00` sub-cap without touching the `$1.50` reserve buffer.
    2. **Request-mode execution for `bugfix` and `refactor`:** cut per Tier 2 priority (`backend.cli request --simulate --ledger <path>` replays all recorded orchestrated ledgers offline).
    3. **H8 MCP server:** not built; CLI (`python3 -m backend.cli`) and REST/SSE HTTP API (`backend/app/main.py`) serve all factory and evaluation workflows.
    4. **G6 `export_traces.py` / OTLP wire exporter:** not built; OTel-shaped spans (`traceId`, `spanId`, `parentSpanId`, `attributes`) are stored directly inside schema-v2 ledgers.
    5. **Studio Agents panel:** not built; agent contracts live in `backend/factory/agents/cards/*.json` and `docs/AGENT-CARDS.md`, while the Studio renders `AgentTimeline`, `ScorecardPanel`, and `ReviewQueue`.
    6. **W10 LLM-rewrite bug injection:** not built; all `4` shipped `bugfix` tasks use deterministic `procedural` AST defect injection (`backend/factory/tasktypes/bugsmith.py`).
    7. **H5 repo-scoped memory (`seed/memory/`):** code exists (`backend/factory/governance/memory.py`), but `seed/memory/` was never populated during recorded factory runs.
    8. **W9 ambiguity auto-refine loop:** code exists (`run_ambiguity_gate` in `backend/factory/tasktypes/ambiguity.py`), but `refined: False` in every recorded run (all accepted tasks passed ambiguity on the initial pass).
  - **Spend Totals:** MiniMax v1 `$5.0431` + v2 W8–W12 `$7.2572 / $12.00` (`$12.3003` across all `31` scorecard ledgers, plus v3 Flash eval runs) · Gemini `$1.3383` ledgers + `$0.3124` calibrations = `$1.6507 / $10.00` · Groq `$0.00`.

## Sponsor Technologies, AI Tools & Libraries

| Name | Category | Role |
| :--- | :--- | :--- |
| `MiniMax-M3` | Runtime AI model (`https://api.minimax.io/v1`) | Sole factory author (`head0`, `headA_ref`, `headB`, `headR`, `bugsmith`) across `feature`, `bugfix`, `refactor` |
| `MiniMax-M3.1-Flash` & `MiniMax-M4` | Runtime AI models (`https://api.minimax.io/v1`) | Candidate evaluation arena (`v3-edit-blocks` harness in `docs/EVAL-MATRIX.md`: `12` technical tasks on Flash, `7` W9/W10 tasks on M4) |
| `Google Gemini (gemini-3.8-flash)` | Runtime AI model (`GEMINI_API_KEY`) | Router (`thinking=low`), ambiguity blind solvers (`thinking=medium`), and calibrated Judge (`thinking=medium`) |
| `Groq` | Free-tier AI model (`GROQ_API_KEY`) | Free-tier fallback & multi-family Judge panel slot (`$0.00` spend) |
| `harbor==0.25.0` | Benchmark & container harness | `schema_version = "1.4"` packages (`separate` verifier, `no-network`), `harbor lint`, Docker `-a nop`/`-a oracle` |
| `pallets/click@8.5.1` & `marshmallow-code/marshmallow@4.4.0` | Foundation repositories | Multi-repo targets (`cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`, `a38b7f6842042e65fd1a485ed152ca99f87880c0`) |
| `FastAPI` + `Pydantic v2` + `pytest` | Backend & governance stack | Typed REST + `<300ms` SSE endpoints, AST cartography/mutation verification, `Orchestrator` policy engine, tamper-resistant `grade.py` |
| `React 19` + `Vite` + `Tailwind CSS v4` | Frontend stack | Zero-login Interactive Studio, type/style/repo filters, Bugfix `base.patch` Before/After inspector, Scorecard & Human Review Queue, offline ZIP export |
| `Google Antigravity` (Gemini) & `Claude Code` | AI coding agents | Antigravity 3-worker swarm build & browser QA; Claude Opus/Sonnet architecture/audit & `judge-auditor` pass |

**Process disclosure:** Built from scratch during the hackathon window using a zero-product-code agent harness (workspace rules, deterministic pre-commit/stop verification hooks, and doc templates) committed at kickoff; see git commit history and [`docs/ARCHITECTURE-DETAILS.md`](docs/ARCHITECTURE-DETAILS.md).

## Team & License
- `r-rai` — Solo builder (Architecture, Factory Pipeline, Governance, Harbor Verification, Studio & QA) · **License:** MIT
