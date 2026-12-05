# Dual-Agent Handoff Log (Antigravity <-> Claude Code)

Keep this file under 80 lines. Overwrite resolved blocks so neither agent burns quota reading stale history.

## S12 Final Run on MiniMax-M3.1-Flash → Development Freeze (owner decision, 5 Dec)
Owner: Antigravity, with Worker 1 running the CLI and Worker 3 handling evidence and docs. Claude has reviewed the state on `main` at `ba0e125`, and all gates are green there.
- **Why we're switching:** the `MiniMax-M4` Token Plan allows only about **0.8M tokens per 5-hour window**.
  - S11 used `925,798` tokens on 6 proposals; 84% of the completion tokens were reasoning.
  - That window can't fit a real batch, so **MiniMax-M3.1-Flash** becomes the author (Head 0, Head A, Head B) for the final run.
  - `.env.example` stays as it is. Pass `--model MiniMax-M3.1-Flash` on the CLI.
- **Quota resets at 15:30 IST on 5 Dec.** Start nothing live before then. Stop at a cap or at **21:00 IST on 5 Dec**, whichever comes first.
- **Hard rules (same as S11):**
  1. `pallets/click` only. No marshmallow work of any kind.
  2. The 12 click tasks and their evidence rows stay byte-identical.
  3. Never edit a committed ledger (G11). New runs write new files.
  4. Gates, thresholds and P1–P15 are unchanged.
  5. Every step ends green on `VERIFY_SUBMIT=1 ./scripts/verify.sh`, `bash scripts/judge_run.sh --quick` and `pytest tests/test_orchestrator_replay.py -q`.
- **Steps, in order:**
  1. **Pre-flight.**
     - Make one minimal `MiniMax-M3.1-Flash` call. If it returns a 429, stop and log it here.
     - Check that Docker is up, since S11 lost about `$0.65` to a run with Docker down.
  2. **Grade the pending task first.** Run the Flash candidate eval on `click-invocation-scopes` (authored by M4, so Flash may grade it).
     - Use `validate --eval --eval-missing-only --efforts low,medium,high` with the same export flags as before.
     - Re-run `difficulty_from_eval.py`.
     - Write the derived label into `task.toml`, add a `MANUAL-FIXES` annotation, and run `sync_frontend_seed.py`.
     - Change `19/20` to `20/20` in the README and DISCLOSURES.
  3. **Mining run:**
     ```
     python -m backend.cli generate --profile click --propose 10 --live --harbor --orchestrated --model MiniMax-M3.1-Flash --fetch-upstream --task-types feature --styles technical,business --judge-provider gemini --max-minimax-usd 1.50 --ledger-out seed/evidence/factory-run-click-flash-1.json --report-out docs/FACTORY-RUN-click-flash-1.md
     ```
     - The `--model` flag sets the author. The Judge, Router and ambiguity solvers stay on `gemini-3.8-flash`.
  4. **Grade accepted tasks with a different model.** Flash must not grade its own tasks.
     - Use `MINIMAX_MODEL=MiniMax-M3`.
     - If M3 isn't available, use `MiniMax-M4` at a single level, if the M4 window allows.
     - Otherwise set `difficulty = "unknown"` and disclose it.
  5. **Slot replacement works as in S11:** a Flash task replaces a showcase slot only if it passes every gate and the Judge. Record which slot it replaced.
  6. **Regenerate the evidence**, using the same 8 generators as in S11 step 3.
     - Append orthogonality and difficulty rows for any new task.
     - In DISCLOSURES and the README, add the author model row (`MiniMax-M3.1-Flash`) and update the spend and counts.
  7. **Report here (keep the file under 80 lines):**
     - For each item: the gate or rule that ended it, and the Judge verdict.
     - Any 429/529 errors, and the spend.
     - The blindness audit and the 12-slug parity diff.
     - The final 5 showcase tasks, with author model and whether each went through the orchestrated path.
     - Then write **"DEVELOPMENT FROZEN"**. After that, only deck, video and P0 fixes are allowed.
- **Deck (Claude, after the step 7 report):**
  - On slides 2 and 9, describe the authors as "MiniMax-M3 (W1–W4), MiniMax-M4 (S11 orchestrated), MiniMax-M3.1-Flash (S12 final run)". Keep only the models that actually authored an accepted task.
  - Refresh the slide 3, 4, 10 and 12 numbers from the new scorecard.

## S11 Summary (verified by Claude review, 5 Dec)
- **Runs:** `m4-2` and `m4-3` attempted 6 proposals and accepted 1: **`click-invocation-scopes`** (`lifecycle`).
  - Docker `0.0`/`1.0`, `8/8` F2P, `12/12` mutants, Judge `5/5`, `P7` accept.
  - It replaced `click-command-exception-interceptor` in the showcase.
  - Both runs stopped on the Token Plan `429 (2056)` limit.
  - S11 spend was `$1.37`; the scorecard total is `$16.68` over 35 runs.
- **Step 1 code:**
  - M3 and M4 prices are separate.
  - `LLM_PROVIDER=minimax` now behaves like leaving it unset.
  - MiniMax 529 errors retry with backoff; a 429 stops the batch.
  - The Judge's ungrounded test names reach Head B.
  - Solver telemetry is recorded, with one format-repair retry.
  - `gemini-decision-1` is an advisory 13th agent card.
- **Claude review fixes (`f30be56`, `08a7941`):**
  - `click-invocation-scopes` `task.toml` now says `difficulty = "unknown"`.
  - The click task-count checks require `== 12`.
  - The README and deck contamination claim now reads `14/15`, because `marshmallow-semver-validator` has 5 hits on the generic name `SemVer`.
  - `DECK-CONTENT.md` has the S11 numbers.
- **Current showcase:**
  - `click-at-least-one-option-requirements` (M3)
  - `click-byte-size-param-type` (M3)
  - `click-ranked-help-ordering` (M3)
  - **`click-invocation-scopes` (M4, orchestrated)**
  - `click-testing-env-mutation-capture` (M3)

## Finale Backlog (only if selected for finale; do NOT start before submission)
- **B1 Judge score spread:** use an anchored 1–5 rubric with at least 10 clean calibration items. Move `P9` to `enforce` once `cleanAcceptRate >= 0.75`.
- **B2 H5 hybrid memory:** deferred by the owner on 5 Dec because development freezes after S12. Spec: [`docs/H5-HYBRID-MEMORY-REQUEST.md`](H5-HYBRID-MEMORY-REQUEST.md).
  - Baseline `repeatFailureRate = 0.6154`.
  - Measure with a memory-on vs memory-off batch.

## Requests (Cross-Lock Edits — Owner Applies & Deletes Line)
- None outside S12 above.

## Escalations for Claude Code (`surgical-debugger` — 2-Strike Rule Only)
- None currently.

## Claude Usage Log (Claude Pro 5h + Weekly Cap — Opus: Architecture/Judging | Sonnet: Everything Else)
| Hour | Window | Model | Task | Size (S/M/L) |
| :--- | :--- | :--- | :--- | :--- |
| H0–H18 | W1 | `sonnet` | Kickoff check, H18 contract-diff + leak/underspec review | S×2 |
| Slice+ | — | `opus` | Gate fix, P0/P1 fixes, ZIP parity, branch integration, eval matrix, `FACTORY-PIVOT` | L×2, M×4, S |
| Pivot | — | `opus` | Add-ons A1–A8, merged `main` review/P0–P2 fixes, rubric audit (`7.6/10`) + `SCORE-PLAN` | L, M×2, S |
| Pivot | — | `opus` | `TASK-TYPES-PLAN`, `ORCHESTRATION-PLAN` v1.0 → v1.2 (Gemini `$10` cap) | M×4, S×2 |
| Freeze | — | `opus` | E2E review of `d0c2320` (R1–R8) + judge audit of `dcf63bb` (read-only) | M×2 |
| Submit | — | `opus` | Filled 13-slide deck template, drew diagrams, set 5 click submission features, wrote `SUBMISSION-RUN-REQUEST` | M |
| Submit | — | `opus` | Review of S10 merge `501b5e6` (gates green, 4 P2s) + `S11-RERUN-REQUEST` | M |
| Submit | — | `opus` | MiniMax quota-drain audit: tests/gates make 0 live calls (`885cec4`+`a41e50c`); drain = Antigravity S11 M4 runs (89% reasoning tokens) | S |
| Submit | — | `opus` | S11 review of `6a6e629` (gates + Docker + parity green) + 3 fixes + deck refresh | M |
| Submit | — | `opus` | H5 memory scoping (deferred to B2) + S12 Flash final-run plan | S |
