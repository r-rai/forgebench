# ForgeBench 120s Demo Video Storyboard

> **Recording Lock:** Record at **6 Dec 12:00 IST** using live Studio (`1440×900`, `http://127.0.0.1:8000`) + offline CLI `request --simulate --ledger ...` replay.

## Visual & Audio Plan (120 Seconds)

- **`0:00–0:15` — Hook & Multi-Repo Overview (Studio Landing, `1440×900`, Zero Login)**
  - **Screen:** Open ForgeBench Studio (`http://127.0.0.1:8000`) above the fold. Highlight the multi-repo header (`pallets/click@8.5.1 · marshmallow-code/marshmallow@4.4.0`), the KPI strip (**19 Verified Tasks**, **14 factory-generated**, **2 repos**, **0.0 / 1.0** NOP/ORACLE), and the **Factory Run Ledger** (`47 proposed → 14 accepted` across 11 accepted-yielding runs, `$0.49 / accepted task`, alongside the 31-run `Factory Scorecard`: `91 proposed → 14 accepted`).
  - **Voiceover:** State the RLVR benchmark contamination, underspecified business prompts, and test-coupling problem, and introduce ForgeBench as a governed multi-repo task factory combining blind dual-head synthesis, deterministic Harbor veto gates, and calibrated LLM judging.

- **`0:15–0:40` — One-Click Demo Mode & Feature Synthesis Pipeline**
  - **Screen:** Select a dimension (e.g., `lifecycle` or `formatting`) and click **`Run Demo Factory` (`Demo Mode`)**. Show the `<300ms` SSE pipeline stages stream live from AST Cartography through Contract Lock, Blind Dual-Head Synthesis, Mutation Score, and Harbor `v0.25.0` Seal, rendering `instruction.md`, `solution/feature.patch`, and `tests/test_feature.py`.
  - **Voiceover:** Explain blind isolation (`29` runs / `43` checks / `0` blindness violations)—Head A writes the implementation without seeing tests; Head B writes black-box pytest checks without seeing the patch.

- **`0:40–1:00` — Procedural Bug-Fix Task Beat (`bugfix (4)`, `base.patch` vs. `feature.patch`)**
  - **Screen:** Scroll to the **Variation Matrix**, click the **`bugfix (4)`** filter pill (`click-badparameter-explicit-param-overwritten`, `click-string-fails-to-decode-bytes-with`, `marshmallow-long-malformed-urls-are-rejected-more`, `marshmallow-register-false-schema-registration`), and select `click-badparameter-explicit-param-overwritten`. Show **`Before · Buggy State (base.patch)`** side-by-side with **`After · feature.patch`** and the **`Symptom-Only Bug Report · Leak-Free Report`** badges (`4/4` leak-probe pass).
  - **Voiceover:** Highlight how procedural bug-fix tasks inject defects via history-scrubbed `base.patch` into Docker, hide file paths/identifiers from the prompt (`4/4` `probe_bugfix_leaks.sh` pass), and verify `0.0 → 1.0` reward transition.

- **`1:00–1:25` — Evidence Card (`By type:`), Orthogonality & Contamination Proof**
  - **Screen:** Scroll to **Evidence Card** showing **`By type: bugfix (4/4 eval: 4H) · feature (15/15 eval: 6R/5E/1M/3H)`**, **`Variation Matrix Coverage (19 tasks · 14 cells)`**, **`0.000` variance across `114/114` Docker trials** (`d1a76e21cf09` identical SHA-256), and `0` upstream GitHub contamination hits across all `14` generated tasks — paired with the **Behavioral Orthogonality (`13×13` & `6×6`)** grid (`0/799` off-diagonal F2P passes).
  - **Voiceover:** Emphasize that every task is behaviorally distinct, zero-variance repeatable in Docker, and backed by full v3 difficulty & format-limitation telemetry.

- **`1:25–2:00` — Governed Orchestration Replay, Scorecard, Honest Cuts & Harbor Export**
  - **Screen:** Scroll to **Agent Timeline**, **Needs Decision / Human Review Queue**, and **Factory Scorecard (`31` runs, `91 → 14`)**, briefly flash a terminal running `.venv/bin/python -m backend.cli request --simulate --ledger docs/FACTORY-RUN-request-feature-1.json` (showing Router → Specialist → Deterministic Gates veto → Calibrated Judge → Policy `P1–P15` replay), then click **`Export Suite (.zip)`** to download a runnable Harbor `v0.25.0` bundle.
  - **Voiceover:** Summarize: deterministic gates always veto (`Judge` and `human` cannot override failed gates), Gemini Router/Judge calibrations and W11 refactor Tier 2 cuts are honestly recorded in the ledger, and every exported `.zip` validates `0.0 / 1.0` in Harbor.
