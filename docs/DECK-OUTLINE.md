# ForgeBench Solution Deck Outline (<= 6 Slides, PDF <= 5 MB)

> **Status:** W7 Prep (CP1). Ready to paste onto the **official Innodata deck template** once downloaded by the owner. Final W8–W12 orchestration stats and any cut disclosures will be frozen on **6 Dec 08:00 IST**.

---

## Slide 1 — Problem & One-Line Solution
- **Title:** ForgeBench — Multi-Repo Coding Task Factory for RLVR
- **Track:** Innodata AI Hackathon 2026 — Challenge 01: Coding Task Factory
- **Problem:** Frontier coding benchmarks saturate and leak via memorized GitHub PRs, underspecified prompts, and solution-coupled tests.
- **Solution:** A profile-driven, contamination-checked task factory (`RepoCartographer` → Head 0 → Blind Head A ‖ Head B → Deterministic Gates + Docker Harbor `v0.25.0` Seal) that ships verified feature tasks across multiple Python repositories with full rejection ledgers.

## Slide 2 — Factory Loop & Orchestration Architecture
- **Diagram:** `AST Cartographer` → `Head 0 (FeatureContract)` → `Contract Gates (additive, main-branch guard, dedupe, no-leak)` → `Blind Head A (edit blocks, no tests) ‖ Blind Head B (pytest F2P, no patch)` → `nop 0.0 / oracle 1.0 agreement` → `Seal Gates` → `harbor_tasks/<slug>/`.
- **Anti-Coupling Design:** Head A never sees tests; Head B never sees the patch. Code decides acceptance—not the author LLM.
- **W8–W12 Orchestration Slot (frozen at 6 Dec 08:00):** Business-language `request` mode → Router → Feature / Bugfix / Refactor specialists → Deterministic Gates (veto) → Grounded & Calibrated Judge (`P1–P15` policy table) → Human Review Queue (`review.json` + `resume`).

## Slide 3 — Deterministic Validation & Tamper-Resistant Gates
- **5-Gate Harbor Seal (`harbor==0.25.0`, `no-network`, `separate` verifier):**
  1. `harbor lint` schema check (`schema_version = "1.4"`).
  2. `3×` baseline P2P stability lock + SHA-256 checksums (`2434` tests on `click@8.5.1`, `1192` tests on `marshmallow@4.4.0`).
  3. Tamper-resistant `tests/grade.py`: rejects symlinks, shadowing `pytest.py`, new `conftest.py`, `pytest11` plugins, and tampered `.egg-info`; `3/3` Docker exploit probes score `0.0`.
  4. AST mutation testing: up to 12 type-interleaved mutants per task, requiring `>= 3` killed.
  5. **Repeatability Proof (`scripts/repeatability.py`):** `3×` Docker `nop` (`0.0`) & `3×` Docker `oracle` (`1.0`) across all 12 tasks (`72/72` runs, `0.000` reward variance) + identical SHA-256 directory trees across repeated non-live `generate` runs.

## Slide 4 — Meaningful Variation, Orthogonality & Real Difficulty
- **Variation Coverage:** **12 Harbor tasks** (`7` factory-generated + `5` curated baseline):
  - `pallets/click@8.5.1`: **10 tasks** covering **5/5** frozen dimensions (`constraints`, `param_types`, `formatting`, `lifecycle`, `testing`), with **5/5** dimensions covered by model-generated tasks.
  - `marshmallow-code/marshmallow@4.4.0`: **2 factory-generated tasks** across 2 dimensions (`formatting`, `constraints`; `10/10` and `12/12` mutants killed).
- **Behavioral Orthogonality (`scripts/orthogonality.py`):** `12/12` diagonal full pass, **`0/588` off-diagonal F2P passes** (`0.0%` across `92` same-repo pairs), `0/76` base-commit control.
- **Upstream Contamination (`scripts/contamination_search.py`):** **`0` GitHub issue/PR hits** across all **7 generated tasks** (`5` click + `2` marshmallow).
- **Real Difficulty Spread (`v3-edit-blocks` eval, `MiniMax-M3.1-Flash`):** `4 reject · 5 easy · 1 medium · 2 hard` (`0/2` hard format-limited; patch-apply rate jumped `40.0%` → `80.6%`, solve rate `24.0%` → `63.9%`).

## Slide 5 — Two-Repo Reusability & Honest Factory Ledger
- **Profile-Driven Reusability (`backend/factory/profiles/`):** Zero hardcoded repo logic in the factory loop; `RepoProfile` parameterizes clone path, upstream branch, `srcRoot`, `extraTestDeps`, and dimension targets.
- **Recorded Live Factory Runs (`MiniMax-M3`, `reasoning_effort=medium`):**
  - `pallets/click@8.5.1` (2 runs): `13 proposed → 5 accepted` (`$2.80` total, `$0.56` / accepted task).
  - `marshmallow-code/marshmallow@4.4.0` (3 runs): `16 proposed → 2 accepted` (`$2.25` total, `$1.12` / accepted task; 1 post-seal placeholder-email disqualification that added `_PLACEHOLDER_RE`).
  - **Combined Factory Synthesis Total:** `29 proposed → 7 accepted` across 5 runs (`$5.04` total, `$0.72` per accepted task; tracked in `seed/demo-data.json` `factoryRuns[]`).
- **W8–W12 Multi-Task-Type Ledger Slot:** (Populate at 6 Dec 08:00 freeze with business-language request mode, bug-fix, refactor, and Judge calibration metrics.)

## Slide 6 — How to Run It & AI Tooling Disclosure
- **3-Command Quickstart:**
  1. `git clone https://github.com/r-rai/forgebench.git && cd forgebench`
  2. `.venv/bin/python -m backend.cli validate --profile click --harbor` (and `--profile marshmallow`)
  3. `.venv/bin/uvicorn backend.app.main:app --port 8000` (zero-login Studio + one-click `Demo Mode` + Harbor `.zip` export)
- **Live Links:** GitHub repo, Hugging Face Spaces Demo URL, and 120s Demo Video URL (verified at freeze).
- **Honest AI Tool & Model Disclosure:**
  - `MiniMax-M3` / `MiniMax-M3.1-Flash`: factory authoring (`Head 0/A/B`) & candidate evaluation.
  - `Gemini` (`gemini-3.8-flash`) / `Groq`: W8–W12 checking roles (Router, ambiguity solvers, calibrated Judge) — populated per final freeze state.
  - `Harbor v0.25.0`, `FastAPI`, `React 19 + Vite`, `Google Antigravity`, `Claude Code`.
