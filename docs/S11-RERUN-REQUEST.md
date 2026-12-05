# S11 Request: M4 click re-run (owner decision, 5 Dec)

Owner: Antigravity, Worker 1 (`backend/`, `.env.example`). Worker 3 handles the README and evidence docs in step 3. Linked from `docs/HANDOFF.md` → Requests.
Basis: Claude's review of `main` @ `501b5e6`. All three gates pass and the S10 spend figures match the ledgers. The first M4 run accepted 0 tasks, and much of that came from fixable issues. Fix them first, then re-run.
Do the steps **in order**.

## Hard rules (same as S10)
1. Repo: `pallets/click` only (`--profile click`). No marshmallow runs, edits, evals or re-verification.
2. Keep the 11 click tasks and their evidence unchanged.
   - After you regenerate evidence, the per-slug rows for those 11 must be byte-identical.
   - Paste the per-slug diff into HANDOFF.
3. Never edit or overwrite a committed ledger. They are hash-chained (G11).
   - That includes `factory-run-click-m4.json` and `factory-run-request-click-m4-1.json`.
   - New runs write new files (names below).
4. Caps for this re-run:
   - MiniMax `$3.00`. Pass `--max-minimax-usd 2.60`: the check runs only between slots, and one slot can cost about `$0.36`.
   - Gemini `≤ $2.00`, inside its `$10` cap. Gemini Decision 1 counts toward this cap too.
   - Stop at a cap or at 6 Dec 08:00 IST, whichever comes first.
5. Never run a live job while provider code is being changed. Finish step 1, get the gates green and commit, then start step 2.
6. Every step ends with all of:
   - `VERIFY_SUBMIT=1 ./scripts/verify.sh`
   - `bash scripts/judge_run.sh --quick`
   - `pytest tests/test_orchestrator_replay.py -q`
7. Acceptance gates and thresholds are unchanged. Nothing added in this task may veto an item or change P1–P15.

## Step 0 — Pre-flight (owner + Worker 1)
- In the S10 request run, `req-02` failed with a MiniMax 429: "Token Plan usage limit reached". That means the account was out of credit, not that the server was busy. **The owner must top up MiniMax before step 2.**
- Before the batch, make one minimal `MiniMax-M4` call (for example, a single-token completion).
  - If it returns a 429, stop and write a line in HANDOFF.
  - Do not start the batch.
- If step 1.8 landed, also make one `gemini-decision-1` call with a single `noul` question.
  - If it fails, unset `GEMINI_DECISION_MODEL_ID` and run step 2 without it. Record this in HANDOFF.

## Step 1 — Code fixes (Worker 1, no live calls; each needs a mock test)
1. **Separate the M4 and M3 price variables.**
   - Today both models read `MINIMAX_SYNTH_PRICE_*`. With `main`'s `.env.example`, an M3 call is priced at `$0.80` instead of `$0.30` (Claude's S10 request caused this).
   - M4 reads new variables, with these defaults:
     - `MINIMAX_M4_PRICE_INPUT_PER_MTOK`: 0.80
     - `MINIMAX_M4_PRICE_OUTPUT_PER_MTOK`: 3.10
     - `MINIMAX_M4_PRICE_CACHED_INPUT_PER_MTOK`: 0.05
   - M3 keeps `MINIMAX_SYNTH_PRICE_*` at 0.30 / 1.20.
   - Change all three price paths:
     - `providers.py` `estimate_provider_cost`
     - `synthesizer.py` `_minimax_model_rates`
     - the `cli.py` `_render_eval_report` pricing
   - In `.env.example`, keep `MINIMAX_SYNTH_MODEL=MiniMax-M4` for this run. Move the three M4 prices to the new names, and put back `MINIMAX_SYNTH_PRICE_INPUT_PER_MTOK=0.30` and `MINIMAX_SYNTH_PRICE_OUTPUT_PER_MTOK=1.20`.
   - Test: load the `.env.example` values, then price 1M input tokens for `MiniMax-M3` and for `MiniMax-M4`. Expect 0.30 and 0.80.
2. **Make `LLM_PROVIDER=minimax` behave exactly like leaving it unset.**
   - Today, setting it explicitly makes `resolve_role_chain` return `["minimax"]` for router and judge, which drops the Gemini Router and Judge.
   - Fix: an explicit `minimax` falls through to the default `modes.json` chains. Only a non-default value overrides them.
   - In `.env.example`, change the comment to: "unset or `minimax` = default MiniMax author + Gemini checkers".
   - Test: with `LLM_PROVIDER=minimax` and Gemini configured, router gives `["gemini","minimax"]`, and judge matches the result with the variable unset.
3. **Retry on 529 only, with backoff.** In S10, 5 of the 10 mining proposals (`prop-06..10`) were lost to MiniMax `529` ("cluster under high load").
   - On a 529 or other 5xx from MiniMax, retry up to 3 times, waiting about 15s, 45s, then 90s, with jitter.
   - Never retry a 429. If the 429 message says "Token Plan" or "usage limit", stop the whole batch.
   - Record `retries` on the event.
   - Test: the 529 path retries and then succeeds. A 429 stops the batch.
4. **Pass the Judge's ungrounded tests to the revise round.**
   - In S10, `prop-05` (`click-result-exit-exception-assertions`) passed Docker 0.0/1.0, and the Gemini Judge voted `accept`. P15 still capped it because the Judge rated traceability 2 and left `feedback` empty.
   - The revise round therefore had nothing to work from. Ungrounded tests went from 3 to 8, and P10 escalated it.
   - Fix: when P15 sends an item to `revise`, pass the Judge's `ungroundedTests` names into the revise round. Either:
     - feed them to Head 0's instruction refine, so it adds the missing requirement text; or
     - feed them to Head B, so it drops assertions that aren't in the instruction.
   - Keep blindness: give test names only, never test bodies to Head A.
   - Re-run `audit_blindness.py`. It must still show 0 violations.
   - Test with a fixture ledger.
5. **Fix the model name on failed specialist events** (`orchestrator.py` around line 545).
   - A failed candidate is hard-coded as `"MiniMax-M3"`, so `req-02` shows M3 under `--model MiniMax-M4`.
   - Use the requested model (`brief["model_override"]`, else `MINIMAX_SYNTH_MODEL`).
6. **Record what the ambiguity solvers used.**
   - The `ambiguity_solver` event records `$0.4256` with no tokens and no model. That's most of the S10 Gemini spend, and it can't be traced back.
   - Record `model`, `tokens.input`, `tokens.output` and `cachedTokens` (summed over all solvers) on that event.
7. **Allow one format-repair retry for ambiguity solvers.**
   - In S10, 2 of 3 Gemini solvers returned no `FILE:` / SEARCH/REPLACE blocks, so the gate failed on output format, not on ambiguity.
   - Allow one format-repair retry per solver whose output has no edit blocks. Keep the pass threshold (≥2/3) as it is.
   - Disclose this in `docs/DISCLOSURES.md`.
8. **Gemini Decision 1 grounding pre-check (advisory only; owner-approved 5 Dec; time-boxed).**
   - About the model (from Google's AI Studio docs):
     - `gemini-decision-1` answers typed questions with calibrated probabilities. It writes no text and bills no output tokens.
     - Price: `$0.10` / 1M input. The shared input is billed once per request.
     - It takes 1–1,000 questions per call and has a 262k-token input limit.
     - It uses the Decisions API only, not the OpenAI-compatible endpoint, and has no caching or Batch API.
   - **Adapter:**
     - Add `google-genai>=3.2` to `backend/requirements.txt`.
     - Call `client.decisions.create(model=..., input=..., questions={...})` with `api_version="v1beta"`.
     - Reuse `GEMINI_API_KEY`. New env: `GEMINI_DECISION_MODEL_ID=gemini-decision-1`. Add it commented out in `.env.example`; unset = off.
     - Price `$0.10` / 1M input and count it toward the Gemini cap in `ProviderRegistry`.
     - A safety-block 400 (`error.code` of `safety`, `prohibited_content`, `blocklist`, `content_blocked`) and any other error both mean "skipped". The pipeline carries on with the Judge's list alone.
     - Demo mode must still start with zero keys.
   - **Use:** when P15 sends an item to `revise`, make one call before the revise round.
     - `input` = the instruction text plus the bodies of the new F2P tests.
     - `questions` = one `noul` question per F2P test, keyed by the test name (sanitised to `[A-Za-z0-9_-]`, at most 64 characters). Instruction: "Does the instruction explicitly state the behaviour this test asserts? Answer only from the instruction text."
     - Tests with `noul < 0.5` join the Judge's `ungroundedTests`. Pass the combined, de-duplicated list into the revise round (step 1.4).
   - **Advisory only.**
     - It never vetoes and never changes P1–P15 or any threshold.
     - It never feeds anything to Head A; test names go only to Head 0 refine or Head B.
     - The input is model-authored and could argue for its own classification, which is why this check can only advise.
   - **Ledger:** add an event `agent: "grounding_check"` with:
     - `provider: "gemini"`, `model: "gemini-decision-1"`;
     - `parsedOutput.perTest` (`{test: noul}`), `parsedOutput.flagged`;
     - `tokens.input`, `costUsd`, `latencyMs`.
     - `--simulate` replay must treat it as a recorded event. Old ledgers must still replay as before (25/26 + 2/2).
   - **Mock-only tests:**
     - the request shape (question keys, `noul` type);
     - the threshold merge with the Judge's list;
     - cost maths;
     - off when the variable is unset;
     - a safety 400 means skipped.
   - Add the new agent to `backend/factory/agents/cards/` and to `docs/AGENT-CARDS.md`, so the Studio "Agents & Policy" panel shows 13 cards.
   - **Cut line:** if 1.8 isn't green within 3 hours of starting, revert it. Run step 2 without it and disclose it as cut. Steps 1.1–1.7 do not wait on it.

Commit step 1 once the gates are green (1.8 may be a separate commit). Do not edit any old ledger.

## Step 2 — Live M4 runs (after step 1 is committed and the pre-flight passed)
Mining run (orchestrated). It interleaves by dimension: one proposal per dimension first, then a second round.
```
python -m backend.cli generate --profile click --propose 10 --live --harbor --orchestrated \
  --model MiniMax-M4 --fetch-upstream --task-types feature --styles technical,business \
  --judge-provider gemini --max-minimax-usd 2.60 \
  --ledger-out seed/evidence/factory-run-click-m4-2.json --report-out docs/FACTORY-RUN-click-m4-2.md
```
- If budget is left and every slot returned something, run one request-mode item, using the request that hit the 429.
  - Write it to `--ledger-out seed/evidence/factory-run-request-click-m4-2.json`.
  - Pass `--model MiniMax-M4 --judge-provider gemini`, and `--max-minimax-usd` set to whatever is left.
- Evaluate any accepted M4 task with `MiniMax-M3.1-Flash`. The author must not grade its own task.
- **Slot replacement is unchanged:** an M4 task replaces a dimension's M3 slot only if it passes every gate and the Judge. Record which slot it replaced.
- `esc-prop-05` in `seed/evidence/review.json` stays untouched unless the owner adds a decision line in HANDOFF.

## Step 3 — Evidence and docs
1. Re-run all of these:
   - `sync_frontend_seed.py`
   - `variation_matrix.py`
   - `factory_scorecard.py`
   - `repeatability.py`
   - `validation_table.py`
   - `failure_gallery.py`
   - `contamination_search.py`
   - `audit_blindness.py`
2. New tasks get rows appended for orthogonality and difficulty. If time runs out, disclose the gap; don't leave a "N/N" claim that no longer covers every package.
3. Update the README and DISCLOSURES model rows, spend, and counts.
   - Add `Gemini Decision 1 (gemini-decision-1)` to the README's Sponsor Technologies, AI Tools & Libraries table. Role: "advisory per-test grounding pre-check in revise rounds; never a gate".
   - In `DISCLOSURES.md`, add one line each for:
     - the `req-02` model mislabel (fixed going forward);
     - the ambiguity event with no tokens or model (fixed going forward);
     - the solver format-repair retry;
     - Gemini Decision 1 as an advisory grounding pre-check (or as cut, if 1.8 was reverted).
   - Move items 5 (Agents & Policy panel) and 7 (H5 memory) out of "Disclosed Cuts", because they are built now.
4. README "Run the factory with OpenAI or Claude": add a per-role example. Setting only `LLM_PROVIDER` gives every role the same model, so the author grades itself. For example:
   - `LLM_AUTHOR_PROVIDER=anthropic`
   - default checkers, or `LLM_CHECKER_PROVIDER=openai`
   - Add a note that `sameModelAllRoles: true` is flagged.

## Step 4 — Report in HANDOFF (keep it under 80 lines)
- Proposals attempted and finished, and how many were lost to 529 or 429, with retry counts.
- For each item: the gate or rule that ended it, the Judge verdict, and the ungrounded tests before and after the revise round.
- Grounding pre-check (if it ran): how many calls, tests flagged by Decision 1 versus by the Judge (overlap and differences), its cost, and whether the revised item then cleared P15.
- Blindness audit result and spend (MiniMax and Gemini, plus totals; Decision 1 listed separately).
- The 11-slug parity diff.
- The final 5 submission features: slug, author model, and whether each went through the orchestrated path.
- **If ≥1 M4 task is accepted:** the deck keeps "MiniMax-M4 for the submission run". Say which slot it took.
- **If 0 are accepted:** say so, and Claude reverts deck slides 2 and 9 to "MiniMax-M3 author".
