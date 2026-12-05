# Dual-Agent Handoff Log (Antigravity <-> Claude Code)

Keep this file under 80 lines. Overwrite resolved blocks so neither agent burns quota reading stale history.

## S12: H5 hybrid memory + final run on MiniMax-M3.1-Flash → Development Freeze (owner, 5 Dec)
Owner: Antigravity (W1 `backend/`, W3 `scripts/` `seed/` `tests/` docs). Claude has reviewed `main` at `ba0e125`, and all gates are green.
- **Why Flash:**
  - The `MiniMax-M4` Token Plan allows about **0.8M tokens per 5 hours**, and S11 used `925,798` tokens on 6 proposals (84% reasoning).
  - **`MiniMax-M3.1-Flash` authors the final run** (Head 0, A and B), set with `--model`. `.env.example` is unchanged.
  - The Judge, Router and solvers stay on `gemini-3.8-flash`.
- **Window:**
  - Quota resets at **15:30 IST on 5 Dec**. Nothing live before then.
  - Hard stop at a cap or **22:00 IST**.
- **Rules (same as S11):**
  1. `pallets/click` only.
  2. The 12 click tasks and their evidence rows stay byte-identical.
  3. Never edit a committed ledger (G11).
  4. Gates, thresholds and P1–P15 are unchanged.
  5. No live job while code it uses is uncommitted.
  6. Every step ends green on `VERIFY_SUBMIT=1 ./scripts/verify.sh`, `bash scripts/judge_run.sh --quick` and `pytest tests/test_orchestrator_replay.py -q`.

**Steps:**
1. **Pre-flight (15:30 IST):**
   - One minimal `MiniMax-M3.1-Flash` call. If it returns a 429, stop and log it here.
   - Docker must be up.
2. **Grade the pending task (W1):** run the Flash eval on `click-invocation-scopes` (M4-authored, so Flash may grade it).
   - Use `validate --eval --eval-missing-only --efforts low,medium,high` with the usual export flags.
   - Run `difficulty_from_eval.py`, put the label in `task.toml`, add a `MANUAL-FIXES` annotation and run `sync_frontend_seed.py`.
   - Change `19/20` to `20/20` in the README and DISCLOSURES. Commit.
3. **H5 hybrid memory (submission version, no live calls; can start now in parallel on its own files):**
   - Follow steps 1–5 and 6.3–6.5 of [`docs/H5-HYBRID-MEMORY-REQUEST.md`](H5-HYBRID-MEMORY-REQUEST.md):
     - ledger distiller;
     - procedural rules;
     - hybrid retrieval;
     - feed to Head 0 in mining mode;
     - mock tests;
     - disclosures.
   - Skip the Studio Memory card (6.2); it moves to the finale.
   - Merge the `cli.py` wiring only after step 2 is committed.
   - **Cut line: 19:00 IST.** If it isn't green by then, revert it and run step 4 with `--no-memory`.
4. **Mining run, after step 3 is committed or cut** (memory is on by default for `--live`):
   ```
   python -m backend.cli generate --profile click --propose 10 --live --harbor --orchestrated --model MiniMax-M3.1-Flash --fetch-upstream --task-types feature --styles technical,business --judge-provider gemini --max-minimax-usd 1.50 --ledger-out seed/evidence/factory-run-click-flash-1.json --report-out docs/FACTORY-RUN-click-flash-1.md
   ```
5. **Grade accepted Flash tasks with another model.**
   - Use `MINIMAX_MODEL=MiniMax-M3`.
   - Otherwise use `MiniMax-M4` at one level, if the M4 window allows.
   - Otherwise set `difficulty = "unknown"` and disclose it.
   - Showcase slot replacement works as in S11 (every gate plus the Judge). Record which slot was replaced.
6. **Regenerate evidence** with the 8 generators from S11 step 3, plus `distill_memory.py`.
   - Append orthogonality and difficulty rows.
   - Update the README and DISCLOSURES: author model row, spend, counts.
   - H5 wording: "built and mock-tested; one memory-on batch, not a controlled A/B". Report that batch's `repeatFailureRate` against the `0.6154` baseline.
7. **Report here (keep under 80 lines):**
   - For each item: the gate or rule that ended it, and the Judge verdict.
   - 429/529 errors and spend.
   - H5 lesson and rule counts, and which lesson IDs were fed per slot.
   - The blindness audit and the 12-slug parity diff.
   - The final 5 showcase tasks, with author model and whether each was orchestrated.
   - Then write **"DEVELOPMENT FROZEN"**. After that, only deck, video and P0 fixes are allowed.
- **Claude, after step 7:**
  - On slides 2 and 9, list the authors that actually produced an accepted task: M3 (W1–W4), M4 (S11), Flash (S12).
  - Add H5 to slides 3 and 4.
  - Refresh the slide 3, 4, 10 and 12 numbers.

## S11 Summary (verified by Claude review, 5 Dec)
- **Result:** `m4-2` and `m4-3` attempted 6 proposals and accepted 1, **`click-invocation-scopes`** (`lifecycle`): Docker `0.0`/`1.0`, `8/8` F2P, `12/12` mutants, Judge `5/5`, `P7`.
  - It replaced `click-command-exception-interceptor` in the showcase.
  - Both runs stopped on the `429 (2056)` Token Plan limit. Spend was `$1.37`; the scorecard shows `$16.68` over 35 runs.
- **Claude review fixes (`f30be56`, `08a7941`):**
  - the new task's `task.toml` says `difficulty = "unknown"`;
  - the click task-count checks require `== 12`;
  - the contamination claim now reads `14/15` (`SemVer` hits);
  - `DECK-CONTENT.md` has the S11 numbers.
- **Showcase:**
  - `click-at-least-one-option-requirements` (M3)
  - `click-byte-size-param-type` (M3)
  - `click-ranked-help-ordering` (M3)
  - **`click-invocation-scopes` (M4, orchestrated)**
  - `click-testing-env-mutation-capture` (M3)

## Finale Backlog (only if selected for finale)
- **B1 Judge score spread:** an anchored 1–5 rubric with at least 10 clean calibration items; `P9` moves to `enforce` once `cleanAcceptRate >= 0.75`.
- **B2 H5 improvements:**
  - a controlled memory-on vs memory-off A/B on `repeatFailureRate` and yield;
  - the Studio Memory card;
  - lessons fed to the revise rounds.

## Escalations for Claude Code (`surgical-debugger` — 2-Strike Rule Only)
- None currently.

## Claude Usage Log (Opus: Architecture/Judging | Sonnet: Everything Else)
| Phase | Model | Task | Size |
| :--- | :--- | :--- | :--- |
| H0–H18 | `sonnet` | Kickoff check, H18 contract-diff + leak/underspec review | S×2 |
| Slice+ | `opus` | Gate fix, P0/P1 fixes, ZIP parity, branch integration, eval matrix, `FACTORY-PIVOT` | L×2, M×4, S |
| Pivot | `opus` | Add-ons A1–A8, `main` review/P0–P2 fixes, rubric audit (`7.6/10`) + `SCORE-PLAN` | L, M×2, S |
| Pivot | `opus` | `TASK-TYPES-PLAN`, `ORCHESTRATION-PLAN` v1.0 → v1.2 | M×4, S×2 |
| Freeze | `opus` | E2E review of `d0c2320` (R1–R8) + judge audit of `dcf63bb` | M×2 |
| Submit | `opus` | 13-slide deck, diagrams, 5 showcase features, `SUBMISSION-RUN-REQUEST` | M |
| Submit | `opus` | S10 review `501b5e6` + `S11-RERUN-REQUEST`; MiniMax quota-drain audit | M, S |
| Submit | `opus` | S11 review of `6a6e629` (gates/Docker/parity green) + 3 fixes + deck refresh | M |
| Submit | `opus` | H5 hybrid-memory spec + S12 Flash final-run plan | S |
