# ForgeBench

Manual RLVR coding benchmarks leak via memorized PRs and coupled tests. ForgeBench is a profile-driven task factory (`pallets/click@8.5.1`, `marshmallow-code/marshmallow@4.4.0`) where Head 0 proposes a contract and two blind heads write the patch and tests under deterministic Harbor `v0.25.0` gates.

```mermaid
flowchart LR
  AST["AST Cartographer"] --> H0["Head 0: Contract"] --> CG{"Contract + main Guard"}
  CG --> HA["Head A: Patch (no tests)"] & HB["Head B: Tests (no patch)"]
  HA & HB --> SEAL{"nop 0.0 / oracle 1.0 · P2P SHA-256 · >=3 Mutants · Docker Harbor"} --> OUT["harbor_tasks/ + Studio"]
```

**Across both repos:** **29 proposed → 7 accepted** across 5 live `MiniMax-M3` runs (`$5.04` total, `$0.72` / accepted task; `click` `13 → 5`, `marshmallow` `16 → 2`) · **12 Harbor tasks** (`7` generated + `5` curated; `5/5` click + `2` marshmallow dims) · **`0/588` off-diagonal F2P** · **`0` contamination hits** on all 7 generated tasks · **`72/72` Docker repeatability runs (`0.0` variance)** + identical SHA-256 packaging trees · **v3 difficulty:** `4 reject / 5 easy / 1 medium / 2 hard` (`0/2` hard format-limited).

**Quickstart (3 commands):**
```bash
git clone https://github.com/r-rai/forgebench.git && cd forgebench && cp .env.example .env
.venv/bin/python -m backend.cli validate --profile click --harbor   # + --profile marshmallow
.venv/bin/uvicorn backend.app.main:app --host 0.0.0.0 --port 8000  # Studio + Demo Mode at :8000
```

**Built for:** Innodata AI Hackathon 2026 (Challenge 01: Coding Task Factory) · **Deep Docs:** [Architecture & CLI](docs/ARCHITECTURE-DETAILS.md) · [Deck Outline](docs/DECK-OUTLINE.md) · [120s Storyboard](docs/STORYBOARD.md) · [Eval Matrix](docs/EVAL-MATRIX.md) · [Orchestration Plan](docs/ORCHESTRATION-PLAN.md)

## Verified Studio Screenshots

### 1. Multi-Repo Landing Hero, KPI Strip & Aggregate Factory Run Ledger (`1440x900`)
![ForgeBench Hero Studio](docs/assets/01-hero.png)

### 2. Progressive 5-Stage Pipeline, Before/After Diff & Multi-Repo Variation Matrix
![ForgeBench Progressive Workflow and Before/After Diff](docs/assets/02-workflow.png)

### 3. Validation Evidence, Candidate Eval Arena, Repeatability & Orthogonality
![ForgeBench Validation Evidence and Candidate Eval Arena](docs/assets/03-result.png)

## How the Committed Tasks Were Made (Honest Disclosure)

- **7 factory-generated tasks (tagged `generated` in `task.toml`):**
  - **`pallets/click@8.5.1` (`5` generated across `5/5` dimensions):**
    - Run 1 ([`docs/FACTORY-RUN.md`](docs/FACTORY-RUN.md), `5 proposed → 2 accepted`, `$0.84`): `click-command-exception-interceptor` (`lifecycle`), `click-testing-env-mutation-capture` (`testing`).
    - Run 2 ([`docs/FACTORY-RUN-click-2.md`](docs/FACTORY-RUN-click-2.md), `8 proposed → 3 accepted`, `$1.96`): `click-ranked-help-ordering` (`formatting`), `click-byte-size-param-type` (`param_types`), `click-at-least-one-option-requirements` (`constraints`).
  - **`marshmallow-code/marshmallow@4.4.0` (`2` generated across `2` dimensions):**
    - Runs 1–3 ([`docs/FACTORY-RUN-marshmallow.md`](docs/FACTORY-RUN-marshmallow.md), [`-2`](docs/FACTORY-RUN-marshmallow-2.md), [`-3`](docs/FACTORY-RUN-marshmallow-3.md); `16 proposed → 2 accepted`, `$2.25`): `marshmallow-validation-error-json-pointer` (`formatting`, `10/10` mutants), `marshmallow-exact-type-validator` (`constraints`, `12/12` mutants). Batch 2's `marshmallow-lifecycle-hook-priority` was disqualified post-seal for a literal placeholder email, prompting the deterministic `_PLACEHOLDER_RE` contract gate.
  - Only the standard `## Grading Rules` footer normalization was applied to Run 1's two `click` tasks (patch and tests unchanged; Docker re-verified `0.0` / `1.0`).
- **5 curated baseline tasks:** Hand-checked `FeatureContract` blueprints in `backend/factory/blueprints.py` (one per click dimension, written with AI coding-agent assistance). Non-live `generate --profile click --count 5` reproduces them byte-for-byte.
- **W8–W12 Orchestration Status:** Scheduled CP1 → Freeze (`docs/ORCHESTRATION-PLAN.md` v1.2). Final orchestration stats, Judge calibration results, and any scope cuts will be disclosed here at the **6 Dec 08:00 IST** feature freeze.

## Sponsor Technologies, AI Tools & Libraries

| Name | Category | Role |
| :--- | :--- | :--- |
| `MiniMax-M3` | Runtime AI model (`https://api.minimax.io/v1`) | Factory author: Head 0 `FeatureContract` proposer, blind Head A (edit blocks), blind Head B (F2P tests) |
| `MiniMax-M3.1-Flash` | Runtime AI model (`https://api.minimax.io/v1`) | Candidate coding-agent evaluation arena (`v3-edit-blocks` harness in `docs/EVAL-MATRIX.md`) |
| `harbor==0.25.0` | Benchmark & container harness | `schema_version = "1.4"` packages (`separate` verifier, `no-network`), `harbor lint`, Docker `-a nop`/`-a oracle` |
| `pallets/click@8.5.1` & `marshmallow-code/marshmallow@4.4.0` | Foundation repositories | Multi-repo targets (`cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`, `a38b7f6842042e65fd1a485ed152ca99f87880c0`) |
| `FastAPI` + `Pydantic v2` + `pytest` | Backend & test stack | Typed REST + `<300ms` SSE endpoints, AST cartography/mutation verification, tamper-resistant `grade.py` |
| `React 19` + `Vite` + `Tailwind CSS v4` | Frontend stack | Zero-login Interactive Studio, multi-repo ledgers/filters, Before/After inspector, offline ZIP export |
| `Google Antigravity` (Gemini) & `Claude Code` | AI coding agents | Antigravity 3-worker swarm build & QA; Claude Opus/Sonnet architecture/audit & 2-strike debugging |

**Process disclosure:** Built from scratch during the hackathon window using a zero-product-code agent harness (workspace rules, deterministic pre-commit/stop verification hooks, and doc templates) committed at kickoff; see git commit history and [`docs/ARCHITECTURE-DETAILS.md`](docs/ARCHITECTURE-DETAILS.md).

## Team & License
- `r-rai` — Solo builder (Architecture, Factory Pipeline, Harbor Verification, Studio & QA) · **License:** MIT
