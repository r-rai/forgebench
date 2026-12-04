# ForgeBench Solution Deck Outline (<= 6 Slides, PDF <= 5 MB)

> **Status:** Feature Freeze (W12). Final verified 19-task, multi-type orchestration numbers ready to paste onto the **official Innodata deck template**.

---

## Slide 1 — Problem & One-Line Solution
- **Title:** ForgeBench — Multi-Repo, Multi-Type Coding Task Factory for RLVR
- **Track:** Innodata AI Hackathon 2026 — Challenge 01: Coding Task Factory
- **Problem:** Frontier coding benchmarks saturate and leak via memorized GitHub PRs, underspecified business prompts, and solution-coupled tests.
- **Solution:** A governed, profile-driven task factory (`Router → Specialists [MiniMax Author] → Deterministic Gates [Veto P1] → Calibrated Judge [Gemini/Panel] → Harbor v0.25.0 Seal`) producing fresh **feature** and procedural **bugfix** tasks across multiple Python repositories with full rejection ledgers.

## Slide 2 — Factory Loop & Orchestration Architecture
- **Diagram:** `Business Request / Mining Slot` → `Router (Gemini, thinking=low)` → `Feature / Bugfix / Refactor Specialist (MiniMax-M3 author: Head 0 → Blind Head A ‖ Head B)` → `Deterministic Gates (P1 Veto: nop/oracle, P2P, F2P, mutants, leak, blackbox, ambiguity, novelty)` → `Calibrated Judge (Gemini, P1–P15)` → `Human Review Queue (review.json + resume)` → `harbor_tasks/<slug>/`.
- **Anti-Coupling & Governance:** Blind heads never cross-see patch vs. tests (`29` runs, `43` checks, `0` blindness violations); deterministic gates always veto (`cannot be overridden by Judge or human`); hash-chained ledgers replay offline via `request --simulate`.

## Slide 3 — Deterministic Validation & Tamper-Resistant Gates
- **Multi-Gate Harbor Seal (`harbor==0.25.0`, `no-network`, `separate` verifier):**
  1. `harbor lint` schema check (`schema_version = "1.4"`).
  2. `3×` baseline P2P stability lock + SHA-256 checksums (`2,434` tests on `click@8.5.1`, `1,192` tests on `marshmallow@4.4.0`).
  3. History-scrubbed `environment/base.patch` (`bugfix`) + tamper-resistant `tests/grade.py` (`3/3` Docker exploit probes score `0.0`; `4/4` `probe_bugfix_leaks.sh` PASS).
  4. AST mutation testing (`>= 3` patch mutants killed for `feature`; `>= 3` helper mutants killed by P2P for `refactor`) + ambiguity gate (`k=2`/`k=3` blind solvers).
  5. **Repeatability Proof (`scripts/repeatability.py`):** `3×` Docker `nop` (`0.0`) & `3×` Docker `oracle` (`1.0`) across all **19 tasks** (`114/114` Docker runs, `0.000` reward variance) + identical SHA-256 packaging trees (`d1a76e21cf09`).

## Slide 4 — Variation Coverage, Orthogonality & Real Difficulty
- **Variation Matrix (`seed/evidence/variation.json` — `19` tasks across `14` cells):**
  - `pallets/click@8.5.1` (`13` tasks): `5` curated + `6` generated `feature` + `2` procedural `bugfix` (covering `5/5` dimensions).
  - `marshmallow-code/marshmallow@4.4.0` (`6` tasks): `4` generated `feature` + `2` procedural `bugfix`.
  - Styles & Types: `15 feature` · `4 bugfix` | `12 technical` · `7 business`.
- **Behavioral Orthogonality (`scripts/orthogonality.py`):** `19/19` diagonal full pass, **`0/799` off-diagonal F2P passes** (`0.0%` across `126` same-repo pairs), `0/106` base control.
- **Upstream Contamination (`scripts/contamination_search.py`):** **`0` GitHub issue/PR hits** across all **14 generated tasks**.
- **Real Difficulty Spread (`19/19` evaluated, `v3-edit-blocks`):** `6 reject · 5 easy · 1 medium · 7 hard` — `feature` (`15/15`): `6R/5E/1M/3H` (`0/3` hard format-limited); `bugfix` (`4/4`): `0R/0E/0M/4H` (`4/4` format-limited in 1-shot mode against symptom-only bug reports + `base.patch`).

## Slide 5 — Two-Repo Factory Scorecard & Honest Tier 2 Disclosures
- **Aggregate Scorecard (`seed/evidence/factory-scorecard.json`, `31` runs):** `91 proposed → 14 accepted` (`15.38%` yield; `$13.64` total = `$12.30` MiniMax + `$1.34` Gemini + `$0.00` Groq):
  - `feature`: `64 → 10` (`15.62%`, including `3` W9 `business` tasks passing ambiguity + black-box gates)
  - `bugfix`: `13 → 4` (`30.77%`, `3 escaped` + `1 ci_red`, `$0.43` MiniMax)
  - `refactor`: `14 → 0` across `6` live runs (`$1.9617 / $2.00` sub-cap) — **disclosed Tier 2 cut**: `4` candidates passed deterministic + F2P + helper-P2P mutations (`8/10`, `8/8`) + Docker Harbor `0.0/1.0` + `2/2` ambiguity, vetoed at Policy `P10`/`P12` Judge review; stopped cleanly at sub-cap without touching the `$1.50` reserve buffer.
- **Calibrations (`gemini-3.8-flash`):** Router `--route-only` `12/12` raw / `11/12` final; Judge `feature` `recall=0.9375, clean=0.50 -> advisory`; `bugfix` `recall=0.75, clean=0.50 -> advisory`.

## Slide 6 — How to Run It & AI Tooling Attribution
- **3-Command Quickstart:**
  1. `git clone https://github.com/r-rai/forgebench.git && cd forgebench && cp .env.example .env`
  2. `.venv/bin/python -m backend.cli validate --profile click --harbor` (and `--profile marshmallow`)
  3. `.venv/bin/uvicorn backend.app.main:app --port 8000` (zero-login Studio + one-click `Demo Mode` + Harbor `.zip` export)
- **Live Links:** `https://github.com/r-rai/forgebench` (push at release) · Studio (`127.0.0.1:8000`) · 120s Demo Video (`6 Dec 12:00 IST`).
- **Honest AI Tool & Model Disclosure:** `MiniMax-M3` (sole factory author) · `MiniMax-M3.1-Flash` & `MiniMax-M4` (candidate evals) · `Gemini gemini-3.8-flash` (Router, blind solvers, calibrated Judge) · `Groq` free tier (panel fallback, `$0.00`) · `Harbor v0.25.0`, `FastAPI`, `React 19 + Vite`, `Google Antigravity`, `Claude Code`.
