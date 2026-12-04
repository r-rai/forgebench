# Submission Run Request (owner decision, 5 Dec)

Owner: Antigravity, Worker 1 (`backend/`, `.env.example`), with Worker 2 for the Studio panel in Phase C. Linked from `docs/HANDOFF.md` → Requests.
Deadlines: Phase A finishes by **6 Dec 08:00 IST**. Video is at 6 Dec 12:00 IST and submission at 6 Dec 21:55 IST.
Do the phases **in order**. Never run a live factory job while the provider code is being rewritten.

## Hard rules
- **Repo: `pallets/click` only (`--profile click`). No marshmallow work at all.**
  - No runs, edits, evals or re-verification on marshmallow.
  - It stays as it is on `main`: the reusability proof with 4 feature tasks.
- **Keep the verified 11-task click suite and its evidence unchanged.**
  - Add M4 tasks next to the 11. Don't delete or move any existing package.
  - **Re-running the evidence scripts is allowed and required**, because the `--check` generators fail if they aren't regenerated after new packages land.
  - "Unchanged" means that after regeneration, the per-task rows for the existing 11 slugs are byte-identical. Diff them by slug and paste the result into HANDOFF. Only the aggregates move from 11 to N.
  - New tasks get orthogonality and difficulty rows appended. If time runs out, disclose the gap; don't let a "19/19 diag"-style claim silently stop covering every package.
  - The pricing fix applies to new runs only. Old ledger costs, and so the `$13.64` figure, are not recomputed.
- **Every phase ends with all three:**
  - `VERIFY_SUBMIT=1 ./scripts/verify.sh` passes.
  - `bash scripts/judge_run.sh --quick` passes.
  - `request --simulate` still replays 25/26 ledgers.

## The 5 click submission features (the deck and video lead with these)
| Dimension | Task | New behaviour | Evidence today (M3) |
| :--- | :--- | :--- | :--- |
| `constraints` | `click-at-least-one-option-requirements` | at least one option in a group is required (`at_least_one_of`) | 8 F2P · 12/12 mutants killed |
| `param_types` | `click-byte-size-param-type` | `ByteSize` parameter type | 6 F2P · 12/12 · hard (0% solved) |
| `formatting` | `click-ranked-help-ordering` | ranked help ordering (`help_order`, `write_ranked_dl`) | 8 F2P · 10/12 · hard (0% solved) |
| `lifecycle` | `click-command-exception-interceptor` | per-command exception interception (`on_exception`) | 6 F2P · 11/12 |
| `testing` | `click-testing-env-mutation-capture` | `CliRunner` captures environment changes (`env_changes`) | 6 F2P · 12/12 |

- **Slot replacement:** an M4-authored orchestrated task replaces a dimension's slot only if it passes every gate and the Judge.
- Record which slot it replaced. Otherwise the M3 task stays in the slot.

## Phase A: M4 pricing, then the M4 orchestrated click run
1. **Pricing (owner-confirmed).**
   - `MiniMax-M4` costs `$0.80` / 1M uncached input, `$3.10` / 1M output and `$0.05` / 1M cached input reads.
   - There are **three** price paths today, and all three must price M4 correctly:
     - `backend/factory/providers.py:316-317`: `MINIMAX_SYNTH_PRICE_*`, default 0.30 / 1.20.
     - `backend/factory/synthesizer.py:397,414`: `MINIMAX_PRICE_*`, default 0.15 / 0.60. Check whether legacy-path synth calls are priced at Flash rates. If they are, an M4 run's `totalCostUsd` comes out 4–5× too low.
     - `backend/cli.py:156`, the report pricing.
   - Add cached-read pricing:
     - Read `usage.prompt_tokens_details.cached_tokens` when present.
     - Bill cached tokens at the cached rate and the rest at the input rate.
     - Record `cachedTokens` in the ledger.
   - In `.env.example`, set `MINIMAX_SYNTH_MODEL=MiniMax-M4` and the three M4 prices under the synth price vars. Values only, never keys.
   - Add a unit test that prices a fake M4 usage block.
2. **Mining run (orchestrated, scaler-pattern path).** The run must exercise all of these:
   - agent cards and the access broker (G1, G7);
   - blind Head A / Head B (G2);
   - deterministic gates with veto (P1);
   - the Gemini Judge (advisory under P12) and policy P1–P15;
   - the hash-chained ledger (G11).

   Command:
   ```
   python -m backend.cli generate --profile click --propose 10 --live --harbor --orchestrated \
     --model MiniMax-M4 --fetch-upstream --task-types feature --styles technical,business \
     --ledger-out seed/evidence/factory-run-click-m4.json --report-out docs/FACTORY-RUN-click-m4.md
   ```
   Use 2 proposals per dimension, across all 5 dimensions. Acceptance gates are unchanged.
   - **The `$3` cap will probably bind:** M4 costs about 2.6× M3-synth and about 5× Flash.
   - Interleave the proposals by dimension: one per dimension first, then the second round. That way, if the cap hits, all 5 slots still have a candidate.
   - If `--propose` doesn't interleave, run `--propose 5` (one per dimension) first, then a second pass with whatever budget is left.
3. **Request-mode run (Router path):** run 1–2 click feature requests from `seed/requests.json`, the same way as `factory-run-request-feature-1.json`.
4. **Caps:**
   - `$3.00` MiniMax (from the ~`$4.74` left).
   - Gemini within its `$10` cap (~`$8.35` left).
   - Stop at the cap or 08:00 IST, whichever comes first.
5. **Evaluation:**
   - Evaluate M4-authored tasks with `MiniMax-M3.1-Flash`, so the author never grades itself.
   - Re-run `sync_frontend_seed.py`, `variation_matrix.py`, `factory_scorecard.py`, `repeatability.py`, `validation_table.py`, `failure_gallery.py`, `contamination_search.py` and `audit_blindness.py`.
   - Update the README / DISCLOSURES model rows and the 11 → N counts.
6. **Report in HANDOFF:**
   - the number of click tasks that went through `--orchestrated`;
   - the Judge verdicts;
   - the blindness result;
   - spend;
   - the final 5 (slug, author model, whether orchestrated).

   If 0 M4 tasks are accepted, record the ledger and the reasons, and tell Claude. Claude then reverts deck slides 2 and 9 to "MiniMax-M3 author".

## Phase B: judge-selectable LLM providers (OpenAI and Claude), modelled on the scaler projects
**Cut line: 6 Dec 18:00 IST.** Start only after Phase A's ledgers are committed. If B isn't green by the cut line, revert it so `main` keeps today's MiniMax path, and disclose it as cut.
Scaler pattern (`scaler-rag-project/code/config.py` + `llms.py`): one `config` module reads `.env`, and one factory function returns the client for the chosen mode. Judges set env vars and change no code.

- **One client factory.** Today three call sites build their own MiniMax clients:
  - `synthesizer.py:743`
  - `tasktypes/reporter.py:101`
  - `providers.py:431`

  Route all three through `ProviderRegistry` / one `make_client(role)`. A switch in `providers.py` alone would not reach the legacy synth path.
- **Selection env:**
  - `LLM_PROVIDER` = `minimax` (default; current behaviour byte-for-byte) | `openai` | `anthropic` | `gemini` | `groq`.
  - Per-role overrides: `LLM_AUTHOR_PROVIDER`, `LLM_CHECKER_PROVIDER` and `LLM_EVAL_PROVIDER`.
  - Keep author ≠ grader. If one model is set for every role, the ledger and the report must say so (`sameModelAllRoles: true`).
- **OpenAI.**
  - Uses the existing `openai` SDK.
  - Env: `OPENAI_API_KEY`, `OPENAI_BASE_URL` (optional; lets any OpenAI-compatible server work), `OPENAI_MODEL` (required, no hard-coded default) and `OPENAI_PRICE_INPUT_PER_MTOK` / `OPENAI_PRICE_OUTPUT_PER_MTOK` (required).
  - Missing values → `provider_misconfigured`, the same as the `GEMINI_MODEL_ID` pattern.
  - Reasoning models may need `max_completion_tokens` instead of `max_tokens`. Shape params per provider, and don't send MiniMax-only params.
- **Anthropic (Claude).**
  - Use the **official `anthropic` Python SDK** (add `anthropic` to `backend/requirements.txt`), **not** an OpenAI-compatibility shim.
  - Call: `client.messages.create(model=..., max_tokens=..., system=..., messages=[...])`. Read text from content blocks where `block.type == "text"`.
  - Env:
    - `ANTHROPIC_API_KEY` (the SDK also accepts an `ant auth login` profile).
    - `ANTHROPIC_MODEL`, default `claude-opus-5-5`; `claude-sonnet-5-5` is the cheaper option.
    - Price vars. Defaults: Opus 5.5 `$4` in / `$20` out / `$0.20` cache read; Sonnet 5.5 `$2` / `$10` / `$0.10`.
  - Model rules for current Claude models:
    - Don't send `temperature` / `top_p` / `top_k`.
    - Don't send `thinking: {type: "disabled"}` or `budget_tokens` (they return 400).
    - Map our `reasoning_effort` to `output_config={"effort": "low"|"medium"|"high"}`.
    - No assistant prefill.
    - Use streaming (`messages.stream(...).get_final_message()`) when `max_tokens` > 16000.
    - Check `stop_reason == "refusal"` before reading content, and record it as `provider_error`.
    - Move the OpenAI-shaped system-role messages into the `system=` parameter. A `system` role inside `messages[0]` returns a 400.
    - Refusal fallback: use `client.beta.messages.create(..., betas=["server-side-fallback-2026-07-01"], fallbacks="default")`. The ledger must then record `response.model`, the model that actually served the call, not the model requested. This keeps the author≠grader and disclosure claims true.
  - Usage maps to the ledger as follows: `input_tokens` → prompt tokens, `output_tokens` → completion tokens, `cache_read_input_tokens` → `cachedTokens`.
- **Registry.**
  - Add `openai` and `anthropic` to `_spent`, `_reserved`, `_call_timestamps` and `_check_provider_config`.
  - Add a budget entry in `governance/modes.json` with a default USD cap of `$2.00` each, so a judge's key can't drain.
  - Ledger `provider` / `model` fields record the real provider. Replay of the old ledgers must not change.
- **Docs.**
  - `.env.example` gets a commented "Bring your own model" block: names only, empty keys.
  - Add a README section "Run the factory with OpenAI or Claude" with two 3-line examples.
  - Add a DISCLOSURES row: submission tasks were authored by MiniMax; other providers are supported but unvalidated for yield.
- **Tests (no live calls).** Use the existing `client_factory` hook to mock each provider. Cover:
  - selection precedence;
  - misconfigured paths;
  - Anthropic param shaping (no `temperature`, effort mapping);
  - cost maths with cached tokens.

  Demo mode must still start with zero keys.

## Phase C: make the scaler patterns visible (time-boxed; cut line 6 Dec 15:00 IST)
1. **(Worker 2) Studio "Agents & Policy" panel. Start now, in parallel with Phase A.** It only reads existing ledgers and cards, so it doesn't need to wait for A or B. It reads the 12 agent cards in `backend/factory/agents/cards/` and the latest orchestrated ledger, and shows, per run:
   - Router decision;
   - specialist cards used;
   - gate vetoes;
   - Judge verdict;
   - the policy rule that fired (P1–P15);
   - ledger hash-chain status.

   Read-only; use the existing ledger JSON.
2. **(Worker 1) Populate H5 memory** from the M4 run's accepted and rejected ledgers, if the code path exists and stays deterministic in replay.
3. **H8 MCP server and G6 OTLP exporter:** stay cut. Keep them listed as cut in `docs/DISCLOSURES.md`, with one line each saying why.
