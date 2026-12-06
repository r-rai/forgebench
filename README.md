# ForgeBench

**A reusable, governed coding-task factory for RLVR — not a hand-made task set.**

Innodata AI Hackathon 2026 (Track 1: Coding Task Factory) · **`pallets/click@8.5.1`** (`12` verified feature tasks) · **Harbor `v0.25.0`** · **`120/120`** Docker repeats (`0.000` variance) · **`0/958`** off-diagonal orthogonality · **MIT**

[Our Approach](#our-approach-why-forgebench-stands-out) · [Submission Suite](#submission-suite--reusability-proof) · [Judge Verification](#quickstart--one-command-judge-verification) · [Docker & Deployment](#deployment-docker-cloud-run-hf-spaces-render) · [Metrics](#verified-metrics-summary) · [Submission Deck](https://docs.google.com/presentation/d/1CD_Tt4cPaFrK1YIvkRuk_lEGxjnq3zOk4lfOE3_iFTk/edit)

---

Manual RLVR coding benchmarks saturate and leak via memorized GitHub PRs, underspecified prompts, and solution-coupled tests. **ForgeBench** reads a repository at a pinned release commit, synthesizes *forward* feature contracts absent upstream, isolates blind author heads so patch and test writers never cross-see each other's work, and enforces deterministic **Harbor `v0.25.0`** + **AST mutation** gates that always veto before an advisory Judge ever sees a candidate.

**The submission suite targets `pallets/click@8.5.1` (`12` verified feature tasks across all `5` behaviour dimensions).** Plugging in `marshmallow-code/marshmallow@4.4.0` with nothing changed except a single JSON profile file (`backend/factory/profiles/marshmallow.json`) proves the factory switches repositories with zero code edits.

![ForgeBench Factory Loop](docs/deck/flow.png)

---

## Our Approach: Why ForgeBench Stands Out

1. **Factory-First, Profile-Driven Reusability (`0` Code Changes to Switch Repos):**
   Every repo-specific setting — clone URL, pinned `baseCommit`, source/test layout, Docker setup, test command, and the `5` behaviour dimensions — lives in a single profile file (`backend/factory/profiles/*.json`). The exact same factory code produced all `12` `pallets/click@8.5.1` submission tasks and `4` `marshmallow-code/marshmallow@4.4.0` reusability-proof tasks (`1,192/1,192` P2P, `44/46` mutants killed).

2. **Forward Synthesis + Blind Dual-Head Wall (Zero Leakage, Zero Coupling):**
   Instead of mining merged PRs that frontier models already memorized, **Head 0** synthesizes new features *forward* and contract gates verify every proposed symbol is absent from both `base_commit` and upstream `main` (`0` GitHub issue/PR hits across all `9` generated click tasks). A default-deny context broker isolates **Head A** (reference `feature.patch`, never sees tests) from **Head B** (`4–8` F2P tests, never sees the patch) — audited at **`0` blindness violations across `66` checks in `34` runs**.

3. **Code Decides, Models Advise (Deterministic Veto + AST Mutation Proof):**
   Every reward is computed by deterministic `pytest` inside a `no-network`, `separate`-verifier Harbor `v0.25.0` container (`0.0` if any P2P test fails, else `passed_F2P / total_F2P`). Every task must pass `harbor lint`, Docker `nop = 0.0` / `oracle = 1.0`, `3×` SHA-256-locked regression P2P (`2,434/2,434` click), AST Jaccard novelty (`< 0.45`), blind ambiguity checks, and **`>= 3` AST patch mutants killed** (`131/139` / `94.2%` across the click suite; `3/3` reward-hack probes score `0.0`). Deterministic Policy Table **`P1–P15`** (`backend/factory/policy.py`) guarantees neither the LLM Judge nor a human reviewer can override a failed gate.

4. **Cross-Family Governance, Glass-Box Ledger & Honest H5 Repo Memory:**
   Authors (`MiniMax-M3` / `MiniMax-M4`) and checkers (`gemini-3.8-flash` Router, blind solvers, and calibrated advisory Judge; advisory `gemini-decision-1` grounding pre-check; `Groq` free-tier fallback) come from separate model families. Every proposal — accepted or rejected (`119 → 15` across `36` runs, `$17.38` total / `$1.16` per accepted task) — is written to a hash-chained ledger (`30/31` exact offline replay). We also built **H5 hybrid repo memory** (`47` distilled lessons, `6` promoted procedural rules fed to Head 0 & Router only), ran it live on `MiniMax-M3.1-Flash` (`10 → 0`, `repeatFailureRate 0.78` vs `0.62` baseline), caught and fixed a P15 markdown-backtick quote-matching bug, and published every rejection, fix, and cut openly.

5. **Proven Behavioural Orthogonality (No Cosmetic Variants):**
   Across all `20` committed packages, running every task's F2P suite against every other same-repo solution scores **`20/20` diagonal passes and `0/958` off-diagonal F2P passes** (`0/114` base control) — proving no task's tests are satisfied by another task's implementation.

![ForgeBench 4-Lane Governed Architecture](docs/deck/architecture.png)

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

---

## Submission Suite & Reusability Proof

| Set | Tasks | Role |
| :--- | :--- | :--- |
| **Submission suite: `pallets/click@8.5.1` feature tasks** | **`12`** (`7` factory-generated + `5` curated baseline) | The Track 1 deliverable: new behaviour on the unmodified release commit, absent upstream, across all `5` click dimensions (`constraints 2`, `param_types 2`, `formatting 2`, `lifecycle 3`, `testing 3`). All `12` score Docker `nop = 0.0` / `oracle = 1.0` with `P2P = 2434/2434`. |
| Reusability proof: `marshmallow-code/marshmallow@4.4.0` | `4` feature tasks | The same factory code with a second profile (`backend/factory/profiles/marshmallow.json`): `P2P = 1192/1192`, `nop 0.0` / `oracle 1.0`. |
| Extension (outside Track 1 scope) | `4` bug-fix tasks (`2` click + `2` marshmallow) | The Participant Guide puts bug fixes out of scope, so these aren't part of the submission suite. They show the pipeline's procedural defect injection through a history-scrubbed `environment/base.patch`. |
| Refactor pipeline | `0` sealed | Built and run, and `4` candidates passed every deterministic gate, but none was sealed (see [Disclosures](docs/DISCLOSURES.md)). |

### Submission Suite Behaviour Variation (`12` `pallets/click` Feature Tasks)

<!-- BEGIN:CLICK_BEHAVIOUR_TABLE -->
| Slug | New Behaviour | Target Module(s) | Dimension | Variation Type | Difficulty | Source |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| [`click-at-least-one-option-requirements`](harbor_tasks/click-at-least-one-option-requirements/) | At-Least-One Option Requirement Groups (`at_least_one_of`, `OptionConstraint`, `add_option_constraint`) | `src/click/__init__.py`, `src/click/core.py`, `src/click/decorators.py` | `constraints` | `new rule` | `easy` | `generated` |
| [`click-mutex-option-groups`](harbor_tasks/click-mutex-option-groups/) | Mutually Exclusive Option Constraint Groups (`mutually_exclusive`, `constraint_groups`) | `src/click/core.py`, `src/click/decorators.py`, `src/click/__init__.py` | `constraints` | `new rule` | `easy (saturated)` | `curated` |
| [`click-grouped-help-sections`](harbor_tasks/click-grouped-help-sections/) | Grouped Option Help Sections (`help_group`, `write_grouped_dl`) | `src/click/formatting.py`, `src/click/core.py` | `formatting` | `new surface` | `easy (saturated)` | `curated` |
| [`click-ranked-help-ordering`](harbor_tasks/click-ranked-help-ordering/) | Ranked Help Definition Lists (`write_ranked_dl`, `help_order`) | `src/click/core.py`, `src/click/formatting.py` | `formatting` | `new rule` | `hard` | `generated` |
| [`click-command-exception-interceptor`](harbor_tasks/click-command-exception-interceptor/) | Per-command callback exception interception (`on_exception`) | `src/click/core.py` | `lifecycle` | `new interaction` | `easy` | `generated` |
| [`click-command-lifecycle-hooks`](harbor_tasks/click-command-lifecycle-hooks/) | Command Pre/Post Invocation Lifecycle Hooks (`before_invoke`, `after_invoke`, `before_invoke_hooks`, `after_invoke_hooks`) | `src/click/core.py`, `src/click/decorators.py`, `src/click/__init__.py` | `lifecycle` | `new interaction` | `medium` | `curated` |
| [`click-invocation-scopes`](harbor_tasks/click-invocation-scopes/) | Implement callback-local invocation scopes in `src/click/core.py` and export both new public symbols from `src/click/__init__.py` (`InvocationScope`, `get_invocation_scope`) | `src/click/__init__.py`, `src/click/core.py` | `lifecycle` | `new interaction` | `medium` | `generated` |
| [`click-byte-size-param-type`](harbor_tasks/click-byte-size-param-type/) | ByteSize parameter type (`ByteSize`) | `src/click/__init__.py`, `src/click/types.py` | `param_types` | `new surface` | `hard` | `generated` |
| [`click-duration-paramtype`](harbor_tasks/click-duration-paramtype/) | Human-Readable Duration ParamType (`Duration`, `DurationInfoDict`) | `src/click/types.py`, `src/click/__init__.py` | `param_types` | `new surface` | `easy` | `curated` |
| [`click-result-channel-aware-output-assertions`](harbor_tasks/click-result-channel-aware-output-assertions/) | Post-invocation, channel-specific output assertions (`assert_output`, `assert_output_contains`) | `src/click/testing.py` | `testing` | `new interaction` | `easy (saturated)` | `generated` |
| [`click-runner-transcript-json`](harbor_tasks/click-runner-transcript-json/) | CliRunner JSON Invocation & Execution Transcript Helpers (`stdout_lines`, `stderr_lines`, `assert_ok`, `invoke_json`) | `src/click/testing.py` | `testing` | `new surface` | `easy (saturated)` | `curated` |
| [`click-testing-env-mutation-capture`](harbor_tasks/click-testing-env-mutation-capture/) | CLI Runner Environment Mutation Capture (`EnvChange`, `diff_environment`, `env_changes`) | `src/click/testing.py` | `testing` | `new interaction` | `easy` | `generated` |
<!-- END:CLICK_BEHAVIOUR_TABLE -->

---

## Quickstart & One-Command Judge Verification

**1. Set up a fresh clone (Python 3.12, Node 22; no API keys needed, `.env` is optional):**
```bash
git clone https://github.com/r-rai/forgebench.git && cd forgebench
python3 -m venv .venv && .venv/bin/pip install -r backend/requirements.txt   # includes harbor==0.25.0
(cd frontend && npm ci && npm run build)                                     # builds frontend/dist/ served at /
```

**2. One-command judge verification (run after step 1; the first run clones pinned `pallets/click@cf19179` into `.cache/click`):**
```bash
bash scripts/judge_run.sh --quick  # offline curated parity (5/5) + ledger replay, skips Docker (~3 min)
bash scripts/judge_run.sh          # adds Docker Harbor nop/oracle on all 12 click tasks (~25 min; needs a running Docker daemon)
```

**3. Run the Studio:**
```bash
.venv/bin/uvicorn backend.app.main:app --host 0.0.0.0 --port 8000            # Studio + Demo Mode at http://127.0.0.1:8000
```
*(Optional CLI validation: `.venv/bin/python -m backend.cli validate --profile click --harbor`, or `--profile marshmallow`.)*

---

## Deployment (Docker, Cloud Run, HF Spaces, Render)

ForgeBench ships as a self-contained multi-stage `Dockerfile` (Node 22 frontend build + Python 3.12 runtime with `harbor==0.25.0`, pinned `click`/`marshmallow` clones, `.dockerignore` build-context isolation, and a built-in `/api/health` `HEALTHCHECK`). It starts immediately with **zero API keys** in pre-verified **Demo Mode** and automatically respects `${PORT:-7860}`.

**Local Docker (single command — Studio + Demo Mode at `:8000`):**
```bash
docker build -t forgebench .
docker run --rm -p 8000:7860 forgebench
```
*(To enable live LLM generation & candidate evaluation inside the container, pass `-e MINIMAX_API_KEY=... -e GEMINI_API_KEY=...`; any external call without keys or exceeding `10000ms` cleanly falls back to `seed/demo-data.json`.)*

**Cloud / PaaS Deployment Options:**
- **Hugging Face Spaces (Docker SDK):** Create a Docker Space, point it at this repository (default `PORT=7860` matches `EXPOSE 7860` directly), and optionally add `MINIMAX_API_KEY` / `GEMINI_API_KEY` as Space Secrets.
- **Google Cloud Run:** `gcloud run deploy forgebench --source . --port 7860 --allow-unauthenticated`
- **Render / Railway / Fly.io:** Connect the repo using the root `Dockerfile`; health check path is `/api/health`.

---

## Verified Metrics Summary

| Metric | Value | Source |
| :--- | :--- | :--- |
| **Submission suite (`pallets/click@8.5.1` features)** | `12` tasks (`7` generated + `5` curated; `5` dimensions; `79` F2P; `131/139` AST mutants killed) | [`docs/VALIDATION-EVIDENCE.md`](docs/VALIDATION-EVIDENCE.md) |
| **Reusability proof (`marshmallow@4.4.0` features)** | `4` tasks (`27` F2P; `44/46` AST mutants killed; `1192/1192` P2P) | [`docs/VALIDATION-EVIDENCE.md`](docs/VALIDATION-EVIDENCE.md) |
| **Total committed Harbor inventory** | `20` packages (`14` click + `6` marshmallow; `16` feature + `4` bugfix; `13` technical + `7` business; `20` SWE-bench JSONL rows) | [`seed/evidence/variation.json`](seed/evidence/variation.json) |
| **Docker repeatability & packaging parity** | `120/120` Docker runs (`0.000` variance across `3` nop + `3` oracle trials/task); `5/5` curated SHA-256 identical (`bdd630ca9cb6`) | [`seed/evidence/repeatability.json`](seed/evidence/repeatability.json) |
| **Factory run scorecard (`36` runs)** | `119` proposed → `15` accepted (`12.61%` yield; `$17.38` ledger spend: `$13.64` across `31` M3 runs + `$1.67` S10 M4 click + `$1.37` S11 M4 click + `$0.71` S12 Flash click, `$1.16`/accepted task; `feature 92→11`, `bugfix 13→4`, `refactor 14→0`) | [`seed/evidence/factory-scorecard.json`](seed/evidence/factory-scorecard.json) |
| **Behavioral orthogonality** | `20/20` diagonal pass, `0/958` off-diagonal F2P passes (`0/114` base control) | [`seed/evidence/orthogonality.json`](seed/evidence/orthogonality.json) |
| **Contamination & blindness audits** | `0` contamination hits on `14/15` generated tasks (`marshmallow-semver-validator`: `5` hits on the generic name `SemVer`); `34` runs / `66` checks / `0` blindness violations | [`seed/evidence/contamination.json`](seed/evidence/contamination.json), [`seed/evidence/blindness-audit.json`](seed/evidence/blindness-audit.json) |
| **H5 hybrid repo memory (`click`)** | `47` distilled lessons (`6` procedural rules promoted at `>=2` runs); hybrid BM25+module retrieval fed to Head 0 & Router only (`0` blindness violations; built and mock-tested; one memory-on batch, not a controlled A/B: Flash batch `repeatFailureRate = 0.7778` [`7/9`] vs `0.6154` baseline [`click 0.6047`]) | [`seed/memory/click.json`](seed/memory/click.json) |
| **Reward-hack & bugfix leak probes** | `3/3` reward-hack probes `0.0`; `4/4` bugfix leak probes PASS | `scripts/probe_reward_hacks.sh`, `scripts/probe_bugfix_leaks.sh` |
| **Empirical difficulty spread (`20/20` evaluated)** | `6 reject (saturated) / 5 easy / 2 medium / 7 hard` (`click-invocation-scopes` Flash eval: `medium`, `1/3` solved at `high`; `feature`: `6R/5E/2M/3H`; `bugfix`: `0R/0E/0M/4H` format-limited) | [`seed/evidence/difficulty.json`](seed/evidence/difficulty.json) |

## How ForgeBench Answers the Track 1 Brief

| What the explainer asks for | Where ForgeBench shows it |
| :--- | :--- |
| "It's about the factory, not the task": a pipeline you can reuse and switch to a different repository | Repo-specific settings live in one profile (`backend/factory/profiles/*.json`). The same code produced the click and marshmallow tasks (see Bring Your Own Repo). `36` recorded factory runs: `119` proposals → `15` accepted, with every rejection reason in a ledger ([5-gate failure gallery](docs/FAILURE-GALLERY.md)). |
| Task anatomy: requirement + reference code + tests | `instruction.md`, `solution/feature.patch`, and `tests/` (`test_feature.py`, `fail_to_pass.json`, `pass_to_pass.json`) in every Harbor package |
| Validation matrix: the base passes, the feature passes, and removing the feature fails the new tests | Docker `nop = 0.0` and `oracle = 1.0` on all tasks, the full P2P suite run `3×` to drop flaky tests, `>= 3` AST mutants of the patch killed per feature task, and `120/120` repeat runs with `0.000` variance ([per-task evidence](docs/VALIDATION-EVIDENCE.md)) |
| Meaningful variation, not cosmetic (a "Black Friday" vs. "Christmas" banner is weak) | `5` behaviour dimensions mapped to different modules, a novelty gate (AST Jaccard `< 0.45`), and a cross-task check: `0/958` off-diagonal F2P passes, so no task's tests are satisfied by another task's solution |
| Originality: guards and checkpoints inside the pipeline | Blind heads (`0` blindness violations in `66` checks), leak and ambiguity gates, a policy table where deterministic gates veto the LLM Judge, and tamper-resistant grading (`3/3` reward-hack probes score `0.0`) |

**How rewards are decided:** every reward comes from deterministic `pytest` in the separate Harbor verifier (`tests/grade.py`): `0.0` if any P2P test fails, otherwise `passed_F2P / total_F2P`. The LLM Judge only curates. It decides whether a gate-passing candidate ships (accept, revise or escalate to a human), never sets a reward, and cannot override a failed gate.

## Bring Your Own Repo

1. Write `backend/factory/profiles/<name>.json`: clone URL, release tag + full `baseCommit`, `srcRoot` / `package` / `testsRoot`, test command and extra test dependencies, the environment Dockerfile lines, and which modules map to each of the `5` variation dimensions (with a one-line behaviour description). `marshmallow.json` is a complete example.
2. Clone the repo at that commit into `.cache/<name>` (`git clone <cloneUrl> .cache/<name> && git -C .cache/<name> checkout <baseCommit>`).
3. Run the factory: `.venv/bin/python -m backend.cli generate --profile <name> --propose 8 --live --harbor --task-types feature,bugfix,refactor --styles technical,business`, then `validate --profile <name> --harbor`.

**Current limits:** Python repos with a `pytest` suite only (cartography and mutation testing use Python's `ast`). The profile is written by hand. The `5` variation dimensions are a fixed vocabulary that each profile maps onto its own modules.

## Run the factory with OpenAI or Claude

Set `LLM_PROVIDER` (and optional per-role overrides `LLM_AUTHOR_PROVIDER`, `LLM_CHECKER_PROVIDER`, `LLM_EVAL_PROVIDER`) in `.env` or on the command line — no code edits needed, `$2.00` default cap per provider in `backend/factory/governance/modes.json`:

```bash
# OpenAI (or any OpenAI-compatible endpoint via OPENAI_BASE_URL)
export LLM_PROVIDER=openai OPENAI_API_KEY=... OPENAI_MODEL=gpt-5 OPENAI_PRICE_INPUT_PER_MTOK=1.25 OPENAI_PRICE_OUTPUT_PER_MTOK=10.0
.venv/bin/python -m backend.cli generate --profile click --propose 2 --live --harbor --orchestrated
```

```bash
# Anthropic Claude (official anthropic SDK; defaults to claude-opus-5-5 at $4/$20/$0.20 per 1M)
export LLM_PROVIDER=anthropic ANTHROPIC_API_KEY=... ANTHROPIC_MODEL=claude-sonnet-5-5
.venv/bin/python -m backend.cli generate --profile click --propose 2 --live --harbor --orchestrated
```

```bash
# Recommended per-role split so the author does not grade itself (default Gemini checkers, or OpenAI checkers):
export LLM_AUTHOR_PROVIDER=anthropic ANTHROPIC_API_KEY=...
# Optional: override checkers separately instead of using default Gemini checkers:
# export LLM_CHECKER_PROVIDER=openai OPENAI_API_KEY=... OPENAI_MODEL=gpt-5
.venv/bin/python -m backend.cli generate --profile click --propose 2 --live --harbor --orchestrated
```
*(Setting only `LLM_PROVIDER` assigns every role to the same model and flags `sameModelAllRoles: true` in the ledger; leaving `LLM_PROVIDER` unset or setting `LLM_PROVIDER=minimax` uses the default MiniMax author + Gemini checkers.)*

**Built for:** Innodata AI Hackathon 2026 (Challenge 01: Coding Task Factory) · **Deep Docs:** [Validation Evidence](docs/VALIDATION-EVIDENCE.md) · [Failure Gallery](docs/FAILURE-GALLERY.md) · [Manual Fixes](docs/MANUAL-FIXES.md) · [Disclosures & Cuts](docs/DISCLOSURES.md) · [Architecture & CLI](docs/ARCHITECTURE-DETAILS.md) · [Governance & Policy P1–P15](docs/GOVERNANCE.md) · [Agent Cards](docs/AGENT-CARDS.md) · [Deck Content](docs/DECK-CONTENT.md) · [120s Storyboard](docs/STORYBOARD.md) · [Eval Matrix](docs/EVAL-MATRIX.md) · [Orchestration Plan](docs/ORCHESTRATION-PLAN.md)

## Verified Studio Screenshots (S12)

### 1. Landing Hero, KPI Strip (`20` Tasks) & `36`-Run Aggregate Factory Ledger
![ForgeBench Hero Studio](docs/assets/01-hero.png)

### 2. Feature Package Inspector (`click-invocation-scopes`) & 5-Gate Evidence
![ForgeBench Feature Inspector and 5-Gate Validation](docs/assets/02-workflow.png)

### 3. Evidence Card (`120/120` Docker, `0` Contamination) & `14×14` Orthogonality Grid (`0/958`)
![ForgeBench Evidence Card and Orthogonality Grid](docs/assets/03-result.png)

## Task Types, Instruction Styles & Orchestration (`§8.2` & `P1–P15`)

ForgeBench's submission suite is `feature` tasks. The pipeline can also build `bugfix` tasks (a disclosed extension; bug fixes are outside Track 1 scope) and has a `refactor` pipeline (`0` sealed). It supports two instruction styles (`technical`, `business`), governed by `backend/factory/tasktypes/` and deterministic orchestrator policy rules (`docs/GOVERNANCE.md`):

| Gate | `feature` (`16` in suite) | `bugfix` (`4` in suite) | `refactor` (`Tier 2` — pipeline verified, `0` sealed) |
| :--- | :--- | :--- | :--- |
| **Base state seen by agent** | `base_commit` | `base_commit` + history-scrubbed `environment/base.patch` | `base_commit` |
| **nop / oracle Harbor reward** | `0.0 / 1.0` | `0.0 / 1.0` | `0.0 / 1.0` |
| **P2P suite on oracle** | All pass (`2,434` click / `1,192` marshmallow) | All pass (`base.patch` reverts to failing F2P/P2P) | All pass (behaviour preserved) |
| **F2P count** | `4–8` | `2–6` | `3–8` (structural + behaviour) |
| **AST mutation gate** | `>= 3` patch mutants killed by F2P | Optional sibling evidence (`1–15` line fix) | `>= 3` mutants of new helper killed by existing P2P |
| **Blind solver / ambiguity** | `k=1` (`technical`), `k=3` >=2 pass (`business`) | `k=2`, `>= 1` passes | `k=2` >=1 passes (`k=3` >=2 if `business`) |
| **Leak & black-box AST gate** | No code/diff markers (`blackbox_gate` on `business`) | Symptom-only report; no paths, lines, `_private`, or patch diffs | No code; `fb_structure.py` helper assertions only |
| **Novelty / dedupe** | Symbols + AST Jaccard `< 0.45` (absent on `base` & `main`) | Unique `(file, qualname)` bug site | Unique `(file, qualnames)` + new helper absent upstream |

**Variation Matrix (`seed/evidence/variation.json`):** `20` total tasks across `14` populated cells — `byRepo`: `pallets/click` (`14`), `marshmallow-code/marshmallow` (`6`) · `byTaskType`: `feature` (`16`), `bugfix` (`4`) · `byStyle`: `technical` (`13`), `business` (`7`).

## Provenance & Honest Disclosures

All `15` factory-generated tasks (`14` `MiniMax-M3` + `1` `MiniMax-M4` [`click-invocation-scopes`] with `gemini-3.8-flash` Judge/Router) and `5` deterministic curated baseline tasks ship with full ledgers, calibration metrics, and post-emission manual fix records. Across S10 (`10` mining + `2` request proposals, `$1.67`, `0` accepted) and S11 (`6` mining proposals across `m4-2`/`m4-3`, `$1.37`, `1` accepted), orchestrated `MiniMax-M4` click runs accepted [`click-invocation-scopes`](harbor_tasks/click-invocation-scopes/) (`lifecycle`, Docker `0.0/1.0`, `12/12` mutants, Judge `5/5`, `P7` accept; replaces `click-command-exception-interceptor` in the 5-feature showcase), subsequently graded `medium` (`1/3` solved at `high`) via `MiniMax-M3.1-Flash` candidate eval (`20/20` evaluated in `difficulty.json`). In S12, an H5-memory-on orchestrated `MiniMax-M3.1-Flash` mining batch ([Run `click-flash-1`](docs/FACTORY-RUN-click-flash-1.md), `10` proposed → `0` accepted, `$0.2775` MiniMax + `$0.4292` Gemini = `$0.7067`, `0` `429`/`529` errors; `prop-10` reached Docker `0.0/1.0` & Judge `accept` before `P10` escalation) tested hybrid memory live (`repeatFailureRate = 0.7778` [`7/9`] vs `0.6154` baseline [`click 0.6047`]). Format-limited difficulty labels, `6` saturated feature tasks, `2` historical `P15` drops, `1` replay policy divergence, `gemini-decision-1` advisory grounding pre-check, and Tier 1/Tier 2 cuts (including the `0`-sealed `refactor` pipeline) are documented in full in [`docs/DISCLOSURES.md`](docs/DISCLOSURES.md) and [`docs/MANUAL-FIXES.md`](docs/MANUAL-FIXES.md).

## Sponsor Technologies, AI Tools & Libraries

| Name | Category | Role |
| :--- | :--- | :--- |
| `MiniMax-M3` & `MiniMax-M4` | Runtime AI models (`https://api.minimax.io/v1`) | Factory author (`MiniMax-M3` authored `14` generated tasks across `31` runs; `MiniMax-M4` priced at `$0.80`/`$3.10`/`$0.05` per 1M authored `click-invocation-scopes` [`lifecycle`] in S11 orchestrated click runs) |
| `MiniMax-M3.1-Flash` (Author) | Runtime AI model (`https://api.minimax.io/v1`) | S12 H5-memory-on orchestrated `click` mining author (`10` proposed → `0` accepted, `$0.2775` MiniMax + `$0.4292` Gemini = `$0.7067`) |
| `MiniMax-M3.1-Flash` & `MiniMax-M4` | Runtime AI models (`https://api.minimax.io/v1`) | Candidate evaluation arena (`v3-edit-blocks` harness in `docs/EVAL-MATRIX.md`: `13` technical tasks on Flash incl. `click-invocation-scopes`, `7` W9/W10 tasks on M4; `20/20` evaluated) |
| `Google Gemini (gemini-3.8-flash)` | Runtime AI model (`GEMINI_API_KEY`) | Router (`thinking=low`), ambiguity blind solvers (`thinking=medium`), and calibrated Judge (`thinking=medium`) |
| `Gemini Decision 1 (gemini-decision-1)` | Runtime AI model (`GEMINI_DECISION_MODEL_ID`, `v1beta` Decisions API) | Advisory per-test grounding pre-check in revise rounds; never a gate |
| `Groq` | Free-tier AI model (`GROQ_API_KEY`) | Free-tier fallback & multi-family Judge panel slot (`$0.00` spend) |
| `harbor==0.25.0` | Benchmark & container harness | `schema_version = "1.4"` packages (`separate` verifier, `no-network`), `harbor lint`, Docker `-a nop`/`-a oracle` |
| `pallets/click@8.5.1` & `marshmallow-code/marshmallow@4.4.0` | Foundation repositories | Multi-repo targets (`cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`, `a38b7f6842042e65fd1a485ed152ca99f87880c0`) |
| `FastAPI` + `Pydantic v2` + `pytest` | Backend & governance stack | Typed REST + `<300ms` SSE endpoints, AST cartography/mutation verification, `Orchestrator` policy engine, tamper-resistant `grade.py` |
| `React 19` + `Vite` + `Tailwind CSS v4` | Frontend stack | Zero-login Interactive Studio, type/style/repo filters, Bugfix `base.patch` Before/After inspector, Scorecard & Human Review Queue, offline ZIP export |
| `Google Antigravity` (Gemini) & `Claude Code` | AI coding agents | Antigravity 3-worker swarm build & browser QA; Claude Opus/Sonnet architecture/audit & `judge-auditor` pass |

**Process disclosure:** Built from scratch during the hackathon window using a zero-product-code agent harness (workspace rules, deterministic pre-commit/stop verification hooks, and doc templates) committed at kickoff; see git commit history and [`docs/ARCHITECTURE-DETAILS.md`](docs/ARCHITECTURE-DETAILS.md).

## Team & License
- `r-rai` — Solo builder (Architecture, Factory Pipeline, Governance, Harbor Verification, Studio & QA) · **License:** MIT
