# ForgeBench 120s Demo Video Storyboard

> **Recording Lock:** Record at **6 Dec 12:00 IST** regardless of W8–W12 state, using live Studio (`1440×900`) + `--simulate` replay / recorded runs.

## Visual & Audio Plan (120 Seconds)

- **`0:00–0:15` — Hook & Multi-Repo Overview (Studio Landing, `1440×900`, Zero Login)**
  - **Screen:** Open ForgeBench Studio (`http://127.0.0.1:8000`) above the fold. Point out the multi-repo header (`pallets/click@8.5.1 · marshmallow-code/marshmallow@4.4.0`), the KPI strip (**12 Verified Tasks**, **7 factory-generated**, **2 repos**, **0.0 / 1.0** NOP/ORACLE), and the **Factory Run Ledger** (`29 proposed → 7 accepted` across 5 live runs, grouped by repo, showing every rejection reason).
  - **Voiceover:** State the RLVR benchmark contamination & test-coupling problem, and introduce ForgeBench as a reusable, profile-driven coding task factory with blind dual-head synthesis and deterministic Harbor sealing.

- **`0:15–0:45` — One-Click Demo Mode & Before/After Harbor Diff**
  - **Screen:** Select a dimension (e.g., `lifecycle` or `formatting`) and click **`Run Demo Factory` (`Demo Mode`)**. Watch the `<300ms` SSE pipeline stages stream live from AST Cartography through Contract Lock, Blind Dual-Head Synthesis, Mutation Score, and Harbor `v0.25.0` Seal. Inspect the side-by-side **Before (`base_commit`) vs. After** view (`instruction.md`, `solution/feature.patch`, `tests/test_feature.py`).
  - **Voiceover:** Explain blind isolation—Head A writes the implementation without seeing tests; Head B writes pytest F2P tests without seeing the patch—and the upstream `main`-branch non-existence guard.

- **`0:45–1:15` — Multi-Repo Matrix, Validation Gates & Candidate Eval**
  - **Screen:** Scroll to the **5-Dimension Multi-Repo Variation Matrix**. Click the `marshmallow` repo filter pill to show the 2 generated `marshmallow` tasks (`marshmallow-validation-error-json-pointer`, `marshmallow-exact-type-validator`), then switch back to `All (12)`. Open Validation Evidence (`10/10` or `12/12` AST mutants killed) and run **`Evaluate Candidate Agent (MiniMax)`** to show recorded `MiniMax-M3.1-Flash` fractional Harbor reward.
  - **Voiceover:** Highlight zero hardcoded repo assumptions (`RepoProfile`), tamper-resistant `grade.py`, and real `v3-edit-blocks` difficulty calibration (`4 reject · 5 easy · 1 medium · 2 hard`, `0/2` hard format-limited).

- **`1:15–1:40` — Repeatability, Orthogonality & Contamination Evidence**
  - **Screen:** Show the **Evidence Card** (v3 difficulty spread, **Reliability & Repeatability** `0.000` variance across `72/72` Docker trials + identical packaging SHA-256, and `0` upstream GitHub hits across all 7 generated tasks) alongside the **Behavioral Orthogonality Grid** (switch between `click` 10×10 and `marshmallow` 2×2 tabs: `0/588` off-diagonal F2P passes).
  - **Voiceover:** Show that every generated task is behaviorally distinct, contamination-free, and deterministically repeatable in Docker.

- **`1:40–2:00` — W8–W12 Orchestration Replay & Harbor Export (Finalize at Freeze)**
  - **Screen:** *(W8–W12 slot — populate at 6 Dec 08:00 freeze)* Show **Needs Decision / Agent Timeline / Scorecard** (or CLI `request --simulate --ledger ...` journey lines: Router → Specialist → Gates veto → Grounded Judge → Policy `P1–P15`), then click **`Export Suite (.zip)`** to download a runnable Harbor `v0.25.0` archive.
  - **Voiceover:** Summarize: deterministic gates always veto, every LLM decision is policy-table governed and replayable offline, and every exported `.zip` matches `harbor_tasks/` byte-for-byte.
