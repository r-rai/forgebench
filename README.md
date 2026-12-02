# ForgeBench

Automated, contamination-free Harbor `v0.25.0` feature-task factory for `pallets/click@8.5.1` that turns an unmodified open-source commit into deterministically verified RLVR coding benchmarks (`NOP = 0.0`, `ORACLE = 1.0`, honest killed/total AST mutation score) with recorded MiniMax candidate-agent evaluation.

**Built for:** Innodata AI Hackathon 2026 — Challenge 01: Coding Task Factory · **Live Demo:** Local Interactive Studio (`http://localhost:8000` / `http://localhost:5173`, Hugging Face Spaces Docker target on port `7860`) · **One-Click Demo Mode:** `Run Demo Factory` on the landing page (zero sign-up) · **CLI Entrypoints:** `python -m backend.cli generate --count 5` & `python -m backend.cli validate --harbor`

## Verified Studio Screenshots

### 1. Interactive Landing Hero & KPI Strip (`1440x900`)
![ForgeBench Hero Studio](docs/assets/01-hero.png)

### 2. Progressive 5-Stage Pipeline & Before/After Harbor Diff (`param_types`)
![ForgeBench Progressive Workflow and Before/After Diff](docs/assets/02-workflow.png)

### 3. 5-Gate Validation, AST Mutation Score & Candidate Eval Arena (`MiniMax-M3.1-Flash`)
![ForgeBench Validation Evidence and Candidate Eval Arena](docs/assets/03-result.png)

## The Problem
Frontier AI post-training and RLVR evaluation teams need fresh, multi-file feature-development tasks grounded in real open-source repositories, yet manual task authoring is slow and existing benchmarks suffer from memorized GitHub PRs, underspecified prompts, and coupled or vacuous tests. ForgeBench automates the full pipeline from AST extension-point discovery to Docker-isolated Harbor `v0.25.0` verification on `pallets/click` release `8.5.1` (`cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`).

## What It Does
1. **Instant Demo Hook:** Opens directly into the Interactive Benchmark Studio above the fold (zero login wall) displaying `pallets/click@8.5.1` (`cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`) and a **5-Task Harbor `v0.25.0` Verification Matrix** (`NOP = 0.0`, `ORACLE = 1.0`, `Mutants Killed = killed/total`, MiniMax Eval Score from recorded real runs) with a prominent one-click **`Run Demo Factory`** (`Demo Mode`) button.
2. **Core Pipeline:** Streams `<300ms` progressive SSE stage feedback (`AST Cartography -> Contract & Novelty Lock -> Blind Dual-Head Synthesis -> Worktree + Mutation Score -> Harbor v0.25 Seal`) across 5 orthogonal `click` behavioral dimensions (`constraints`, `param_types`, `formatting`, `lifecycle`, `testing`).
3. **Verified Outcome:** Renders a side-by-side **Before (`base_commit`) vs. After (`instruction.md` + `solution/feature.patch` + `tests/test_feature.py` + `fail_to_pass.json`)** inspector, 5-gate validation & AST mutation evidence (killed and surviving mutants), pairwise novelty matrix, one-click `.zip` Harbor suite export, and a live **MiniMax Candidate Agent Eval Arena** computing exact fractional Harbor rewards (`0.0` if any regression fails, else `passed_F2P / total_F2P`).

## How It Works
```mermaid
flowchart LR
  UI["Web Studio / CLI"] --> AST["AST Cartographer + main Check"]
  AST --> SYN["Blind Dual-Head Synthesis"]
  SYN --> MUT["Worktree + AST Mutation Score"]
  MUT --> HARBOR["Harbor v0.25.0 Seal"]
  HARBOR --> EVAL["MiniMax Eval Arena"]
  SYN --> FB[("Seed Fallback (10s Guard)")]
  EVAL --> FB
```

**Anti-wrapper technical depth:**
- **Contract-First Task Blueprints, Optional Blind Dual-Head Synthesis & Upstream Non-Existence Guard (`backend/factory/`):** Parses `pallets/click` at `base_commit = cf19179e8e2fd54c601378cec9e0d21bb12b6fb1` via Python AST, verifies each contract's proposed public symbols do not already exist on a local clone of `pallets/click` `main`, and pins a strict `FeatureContract` IR (exact names, signatures, defaults, and error classes) per variation dimension. Pairwise AST/token novelty is computed against every other task in the suite.

**How the committed tasks were made (honest disclosure):** the 5 packages in `harbor_tasks/` come from 5 curated `FeatureContract` blueprints in `backend/factory/blueprints.py`, one per dimension. Each blueprint holds a hand-checked `instruction.md`, oracle `solution/feature.patch`, and `tests/test_feature.py`, written with AI coding-agent assistance (see the tools table below). `generate` without `--live` packages these blueprints. `generate --live` asks `MiniMax-M3` to re-synthesize the patch (Head A, never sees tests) and the F2P tests (Head B, never sees the patch) for the **same** contracts with a bounded `generate -> validate -> repair` loop, and accepts the result only if it scores `nop = 0.0` and `oracle = 1.0` locally; otherwise it falls back to the blueprint. The contracts themselves are not model-generated, and the factory currently covers exactly 5 dimensions (`--count` is capped at 5).
- **Two-Tier Deterministic Verifier, AST Mutation Engine & Harbor `0.25.0` Seal (`backend/cli.py`, `backend/app/main.py`, `harbor_tasks/`):** Runs the baseline `pallets/click` test suite 3x in an isolated git worktree of the clone to exclude flaky test files before locking `tests/pass_to_pass.json` with SHA-256 test-integrity verification. Then it evaluates up to 12 type-interleaved AST mutants of the oracle patch (raise-drop, comparison-flip, return-empty, bool-negate, boundary-shift, loop-skip) and reports the honest mutation score: killed/total, survivors included. The gate requires at least 3 killed. Finally it seals committed packages under `harbor_tasks/` for official `harbor lint`, `harbor run -a nop` (`reward = 0.0`), and `harbor run -a oracle` (`reward = 1.0`).

**Tamper-resistant grader (`tests/grade.py` in every task):** before any agent code runs, the verifier checks SHA-256 of the regression tests, `pyproject.toml` and every base `conftest.py`. It rejects new `conftest.py` files, root pytest/packaging configs, new test modules, and new top-level modules under `src/`. It then requires the exact baseline P2P pass count (`2434`) with pytest plugin autoload disabled, and runs each F2P test from `/tests` with `-c /dev/null`. `bash scripts/probe_reward_hacks.sh` replays two "implement nothing" exploits (a `src/pytest.py` shadow and a `pytest11` plugin that flips failures to passes) in Docker. Both scored `1.0` against the previous grader and score `0.0` now. Residual risk: F2P tests import the agent's `click` in-process, so arbitrary code inside `src/click/` is not sandboxed.

**MiniMax eval scores are never invented:** the Studio only shows a MiniMax score that a real `validate --eval` run recorded in `seed/demo-data.json` (with the candidate's actual patch). Tasks without a recorded run show "not evaluated".

**Demo resilience:** Every external MiniMax API call enforces `<300ms` progressive SSE stage feedback, a `10000ms` (`10s`) hard timeout, and a deterministic `seed/demo-data.json` fallback (`fallbackUsed: true`, clearly badged as `"Recorded Run (Pre-Verified Harbor Output)"` when Docker or live keys are unavailable) so live evaluation never hangs.

## Run It Locally (3 Steps)
1. **Clone & configure environment:**
```bash
git clone https://github.com/r-rai/forgebench.git && cd forgebench
cp .env.example .env   # optional: add MINIMAX_API_KEY for live synthesis/eval; runs in seeded fallback mode without it
```
2. **Generate & verify Harbor `0.25.0` task packages via CLI:**
```bash
.venv/bin/python -m backend.cli generate --count 5 --output-dir harbor_tasks
.venv/bin/python -m backend.cli validate --harbor
# Record real MiniMax candidate-agent scores into the seed (needs MINIMAX_API_KEY), then sync the Studio fallback:
.venv/bin/python -m backend.cli validate --eval --export-seed seed/demo-data.json
python3 scripts/sync_frontend_seed.py
# Verify an individual task directly with Harbor v0.25.0:
harbor lint harbor_tasks/click-mutex-option-groups
harbor run -p harbor_tasks/click-mutex-option-groups -a nop -k 1 -o /tmp/harbor-nop --no-delete -y
harbor run -p harbor_tasks/click-mutex-option-groups -a oracle -k 1 -o /tmp/harbor-oracle --no-delete -y
```
3. **Run the FastAPI API & Interactive Web Studio:**
```bash
.venv/bin/uvicorn backend.app.main:app --host 0.0.0.0 --port 8000
# In a second terminal:
cd frontend && npm install && npm run dev
```
4. **Run offline contract & Harbor package tests:**
```bash
.venv/bin/python -m pytest -q tests/
```

## Sponsor Technologies & Attributions
| Sponsor / Ecosystem | Capability in Core Flow | Implementation Path |
| :--- | :--- | :--- |
| MiniMax (`MiniMax-M3`, `MiniMax-M3.1-Flash` at `https://api.minimax.io/v1`) | Powers optional live Blind Dual-Head re-synthesis/repair of the curated contracts (`MiniMax-M3`, `generate --live`) and Candidate Agent Eval Arena (`MiniMax-M3.1-Flash`) via OpenAI-compatible SSE with `10s` timeout + seeded fallback | `backend/factory/`, `backend/app/main.py` |
| Harbor Framework (`harbor==0.25.0`) | Official `schema_version = "1.4"` containerized benchmark specification, `harbor lint`, and Docker `-a nop` / `-a oracle` verification harness | `harbor_tasks/`, `backend/cli.py` |

## AI Tools, Models, Sponsor APIs & Libraries Used
| Name | Category | Role |
| :--- | :--- | :--- |
| `MiniMax-M3` | Runtime AI model (`https://api.minimax.io/v1`) | Optional live Blind Dual-Head patch & F2P test re-synthesis for the curated contracts + bounded repair loop |
| `MiniMax-M3.1-Flash` | Runtime AI model (`https://api.minimax.io/v1`) | Candidate coding-agent evaluation arena with fractional Harbor reward telemetry |
| `harbor==0.25.0` | Benchmark & container harness | Official task package format (`separate` verifier mode, `no-network`), `harbor lint`, `-a nop`/`-a oracle` execution |
| `pallets/click@8.5.1` | Foundation repository | Locked single target codebase (`cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`) for all generated tasks |
| `FastAPI` + `Pydantic v2` + `pytest` | Backend & test stack | Typed REST + `<300ms` SSE endpoints, schema validation, and deterministic test execution |
| `React 19` + `Vite` + `Tailwind CSS v4` | Frontend stack | Zero-login Interactive Benchmark Studio, Before/After diff inspector, and variation matrix |
| `Google Antigravity` (Gemini) | AI coding agent | Ideation, 3-worker parallel build, UI/design, browser QA, and documentation |
| `Claude Code` (Claude Opus & Sonnet) | AI coding agent | Architecture/contract freeze & rubric audit (Opus); surgical 2-strike debugging (Sonnet) |

**Process disclosure:** Built from scratch during the hackathon window using a zero-product-code agent harness (workspace rules, deterministic pre-commit/stop verification hooks, and doc templates) committed at kickoff; see git commit history.

## Solution Deck (`<= 5 MB`) & 120s Demo Video Checklist
- **120s Demo Video Storyboard (`docs/SPEC.md` §2):**
  - `0:00–0:10` **Visual Hook:** Studio opens above the fold (`1440x900`, zero login wall) on `pallets/click@8.5.1` (`cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`) with the 5-Task Harbor `v0.25.0` Verification Matrix; click **`Run Demo Factory`**.
  - `0:10–0:50` **Happy Path:** Show `<300ms` live SSE pipeline stages progressing through AST Cartography, Contract Lock, Blind Dual-Head Synthesis, Mutation Score, and Harbor Seal, then inspect the side-by-side Before/After `instruction.md`, `solution/feature.patch`, and `tests/test_feature.py`.
  - `0:50–1:25` **Depth & Model Proof:** Open the Validation & Mutation Evidence Panel (`nop = 0.0`, `oracle = 1.0`, killed/total AST mutation score) and run **`Evaluate Candidate Agent (MiniMax)`** to show live telemetry and fractional Harbor reward.
  - `1:25–2:00` **Resilience & Impact:** Show the 5-Dimension Variation Matrix, seeded fallback indicator (`fallbackUsed`), and 1-click `.zip` export of a `harbor run` verified `harbor_tasks/<slug>/` package.
- **PDF Solution Deck (`<= 5 MB`):**
  - Slide 1: ForgeBench title, Challenge 01 focus, and `pallets/click@8.5.1` scope lock.
  - Slide 2: Contamination & test-coupling problem in RLVR coding benchmarks.
  - Slide 3: Architecture diagram — AST Cartographer, `main`-branch guard, Blind Dual-Head synthesis (`MiniMax-M3`).
  - Slide 4: Deterministic 5-gate verification (`3x` P2P stability, SHA-256 checksums, AST mutation score, Harbor `0.25.0` `-a nop` / `-a oracle`).
  - Slide 5: 5-Dimension variation evidence & MiniMax Candidate Eval Arena results (`MiniMax-M3.1-Flash`).
  - Slide 6: Reproducible CLI + Interactive Studio links and full tool/model disclosure.

## Team
- `r-rai` — Solo builder (Architecture, Factory Pipeline, Harbor Verification, Studio & QA)

## License
MIT License
