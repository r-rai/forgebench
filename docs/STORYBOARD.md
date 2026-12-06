# ForgeBench 120s Demo Video Storyboard

> **Script:** See [`docs/DEMO-SCRIPT.md`](DEMO-SCRIPT.md) for the exact shot-by-shot cues, teleprompter script (`262` spoken words), and pre-recording setup.
> **Recording Target:** Live ForgeBench Studio (`1440×900`, `http://127.0.0.1:8000`) + `docs/deck/architecture.png` + offline CLI `request --simulate --ledger seed/evidence/factory-run-click-m4-3.json` + `bash scripts/judge_run.sh --quick`.

## Visual & Audio Plan (120 Seconds)

- **`0:00–0:12` — Hook & Live Studio Landing (`1440×900`, Zero Login)**
  - **Screen:** Open ForgeBench Studio (`http://127.0.0.1:8000`) above the fold. Frame the multi-repo header (`pallets/click@8.5.1 · marshmallow-code/marshmallow@4.4.0`), KPI strip (`20 Verified Tasks`, `15 factory-generated`, `0.0 / 1.0` NOP/ORACLE, `175/185` mutants), and the `36`-run **Factory Run Ledger** (`119 → 15`, `$1.16 / accepted task`).
  - **Voiceover:** State the RLVR benchmark contamination and test-coupling problem, and introduce ForgeBench as a reusable coding-task factory building verified Harbor `v0.25.0` tasks for pinned Python repositories (one JSON profile per repo).

- **`0:12–0:42` — One-Click `Demo Mode`, Blind Wall & `click-invocation-scopes`**
  - **Screen:** Click **`Run Demo Factory` (`DEMO MODE`)** showing `<300ms` SSE stage streaming, then open S11 `MiniMax-M4` orchestrated task **`click-invocation-scopes`** (`feature.patch` + **5-Gate Validation & AST Mutation Evidence**: `harbor lint PASS`, `NOP 0.0`, `ORACLE 1.0`, `2,434/2,434 P2P`, `12/12` AST mutants, `0.63` novelty).
  - **Voiceover:** Explain forward synthesis (`0` upstream GitHub hits), the default-deny context broker (`0` blindness violations in `66` checks across `34` runs), and deterministic Docker/mutation proof.

- **`0:42–1:08` — Evidence Card, `0/958` Orthogonality & `marshmallow` Reusability Proof**
  - **Screen:** Scroll to **Evidence Card** (`120/120 Docker`, `0.000` variance, `bdd630ca9cb6` SHA-256, `0` contamination hits) and **Behavioral Orthogonality (`14×14`)** (`0/958` off-diagonal F2P passes). Click the **`marshmallow (6×6)`** tab (`4` verified `marshmallow@4.4.0` feature tasks, `1,192/1,192` P2P).
  - **Voiceover:** Highlight `94.2%` (`131/139`) click mutants killed, `3/3` reward-hack probes `0.0`, `120/120` repeatability, `0/958` cross-task orthogonality, and switching repos via one JSON profile with zero code edits.

- **`1:08–1:38` — 4-Lane Architecture, Policy Veto & Radical Honesty**
  - **Screen:** Flash `docs/deck/architecture.png` (~6s), then run `.venv/bin/python -m backend.cli request --simulate --ledger seed/evidence/factory-run-click-m4-3.json` in terminal (`prop-01..03,05` vetoed at `rule=P1`; `prop-04` `judge=accept(5.0) rule=P7`), and glance at the **Human Review Queue**.
  - **Voiceover:** Emphasize **code decides, models advise** (`MiniMax` authors, `gemini-3.8-flash` checks, Policy `P1–P15` always vetoes), hash-chained ledger (`36` runs, `119 → 15`), and radical honesty (all rejections, S12 Flash `10 → 0` memory test, and P15 quote-match fix published).

- **`1:38–2:00` — Harbor `.zip` Export, One-Command Judge Verification & Closing**
  - **Screen:** Click **`Export Suite (.zip)`** in Studio, flash the green `bash scripts/judge_run.sh --quick` PASS matrix in terminal, and end cleanly.
  - **Voiceover:** Highlight `$0` / no-API-key judge re-verification (`scripts/judge_run.sh`), `$1.16` per accepted task, and close on: *"ForgeBench — it's the factory, not the tasks."*
