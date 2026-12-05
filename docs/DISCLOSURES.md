# ForgeBench Task Provenance, Calibration & Disclosed Cuts

This document records the full provenance of all `20` committed Harbor packages, difficulty/saturation disclosures, orchestrator calibration results, delivered Tier 1/2 capabilities, and remaining Tier 1/2 cuts.

## How the Committed Tasks Were Made

- **15 factory-generated tasks (tagged `generated` in `task.toml`):**
  - **W1–W4 `MiniMax-M3` `technical` `feature` tasks (`7` accepted across `5` runs, `$5.04`):**
    - `pallets/click@8.5.1` (`5` tasks, `13 → 5`): `click-command-exception-interceptor`, `click-testing-env-mutation-capture` ([Run 1](FACTORY-RUN.md)), `click-ranked-help-ordering`, `click-byte-size-param-type`, `click-at-least-one-option-requirements` ([Run 2](FACTORY-RUN-click-2.md)). Standard `## Grading Rules` footer normalization applied to Run 1's two click tasks (Docker re-verified `0.0 / 1.0`; see [`MANUAL-FIXES.md`](MANUAL-FIXES.md)).
    - `marshmallow-code/marshmallow@4.4.0` (`2` tasks, `16 → 2`): `marshmallow-validation-error-json-pointer`, `marshmallow-exact-type-validator` ([Runs 1–3](FACTORY-RUN-marshmallow.md), [`-2`](FACTORY-RUN-marshmallow-2.md), [`-3`](FACTORY-RUN-marshmallow-3.md)). Batch 2's placeholder-email disqualification introduced `_PLACEHOLDER_RE`.
  - **S11 `MiniMax-M4` orchestrated `feature` task (`1` accepted in `click` S11, `$1.37`):**
    - `pallets/click@8.5.1` (`1` task, `6 → 1` across `m4-2`/`m4-3`): `click-invocation-scopes` (`lifecycle`, `0.0 / 1.0` Docker, `8/8` F2P, `12/12` mutants, Judge `5/5`, `P7` accept in [Run `click-m4-3`](FACTORY-RUN-click-m4-3.md); replaces `click-command-exception-interceptor` in the 5-feature showcase).
  - **W9 `business` `feature` tasks (`3` accepted under ambiguity + black-box AST gates):**
    - `click-result-channel-aware-output-assertions` (`testing`), `marshmallow-canonical-error-json` (`formatting`), `marshmallow-semver-validator` (`constraints`).
  - **W10 procedural `bugfix` tasks (`4` accepted, outside Track 1 scope: `3` `escaped`, `1` `ci_red`, `$0.43` MiniMax):**
    - `click-badparameter-explicit-param-overwritten`, `click-string-fails-to-decode-bytes-with`, `marshmallow-long-malformed-urls-are-rejected-more`, `marshmallow-register-false-schema-registration`. All 4 inject defects via history-scrubbed `environment/base.patch`, reverse via `solution/feature.patch`, and pass `scripts/probe_bugfix_leaks.sh` (`4/4 PASS`).
    - *Historical drop disclosure:* `click-context-object-propagation` ([`factory-run-bugfix-click.json`](../seed/evidence/factory-run-bugfix-click.json)) and `click-paragraph-wrap-indentation` ([`factory-run-bugfix-click-2.json`](../seed/evidence/factory-run-bugfix-click-2.json)) passed every deterministic + Docker gate (`0.0/1.0`, `P2P=2434/2434`) and received a Judge `accept` verdict, but were dropped without a terminal decision when `P15` (`grounding_cap_revise`) requested a revision skipped for `bugfix` slots in `backend/cli.py`. `cli.py` now records a terminal `P10` escalation into `review.json` (historical ledgers preserved untouched per G11).
- **5 curated baseline tasks:** Hand-checked `FeatureContract` blueprints in `backend/factory/blueprints.py` (one per `click` dimension). Non-live `generate --profile click --count 5` reproduces them byte-for-byte.

## Difficulty Labels & Saturation Disclosure (`seed/evidence/difficulty.json`)

- **Pending Flash eval (`1/20` — `click-invocation-scopes`):** `19/20` committed packages have `MiniMax-M3.1-Flash` / `MiniMax-M4` difficulty labels. The newly accepted `MiniMax-M4` task `click-invocation-scopes` (`lifecycle`) has `difficulty = null` (`no evalMatrix recorded`) because `MiniMax-M3.1-Flash` shares the same `sk-cp-` Token Plan quota and hit `429 (2056)` immediately after `factory-run-click-m4-3.json`.
- **Format-limited `bugfix` `hard` labels (`4/4`):** All `4` bugfix tasks are labeled `difficulty = "hard"` in `task.toml` and `difficulty.json` because candidate evals failed with `patch did not apply` (`formatLimited: true`, `0/2` solved) under 1-shot `v3-edit-blocks` on symptom-only bug reports + `base.patch` — this reflects edit-format failures in the eval harness rather than unsolvable reasoning.
- **Saturated feature tasks (`6/15` evaluated):** `6` evaluated feature tasks (`click-grouped-help-sections`, `click-mutex-option-groups`, `click-runner-transcript-json`, `click-result-channel-aware-output-assertions`, `marshmallow-canonical-error-json`, `marshmallow-exact-type-validator`) solved at every evaluated reasoning level and are labeled `reject` (too easy / saturated) by our eval rule. Because Harbor `0.25.0`'s `Difficulty` enum accepts only `easy`, `medium`, `hard`, or `unknown`, their `task.toml` maps `reject -> difficulty = "easy"` with a `"saturated"` tag in `tags`, and they remain in the suite with full disclosure.

## Orchestrator Calibration, Replay & Spend Disclosure

- **`gemini-3.8-flash` Judge calibration (`seed/evidence/judge-calibration.json`):** `feature` (`recall=0.9375`, `precision=0.8824`, `cleanAcceptRate=0.50` -> `advisory` under Policy `P12`, `$0.2118`); `bugfix` (`recall=0.75`, `precision=0.8571`, `cleanAcceptRate=0.50` -> `advisory` under Policy `P12`, `$0.0766`). Router `--route-only` calibration: `12/12` raw route accuracy, `11/12` final policy accuracy (`$0.0239`).
- **Offline Ledger Replay (`tests/test_orchestrator_replay.py`):** `25/26` original schema-v2 ledgers + `4/4` M4 click ledgers (`29/30` total) in `seed/evidence/` replay identically under `--simulate`; `seed/evidence/factory-run-business-marshmallow.json` (`prop-01`, seq `12`) has 1 disclosed policy-evolution divergence (`P13 panel` recorded vs `P10 escalate` replayed after `P13` was updated to yield to `P10` once `panel_votes` exist — historical ledger preserved untouched per G11).
- **Historical Ledger Telemetry Fixes (S11):**
  - Historical `factory-run-request-click-m4-1.json` (`req-02`) mislabeled a failed candidate event as `"MiniMax-M3"` under `--model MiniMax-M4`; fixed going forward in `orchestrator.py` and `cli.py` (old ledger preserved per G11).
  - Historical `factory-run-request-click-m4-1.json` logged `$0.4256` on the `ambiguity_solver` event with `0` tokens and empty `model`; fixed going forward to record `model`, summed `tokens`, `cachedTokens`, and `retries`.
  - Blind ambiguity solvers (`run_blind_solver_sample`) allow one explicit format-repair retry when a solver response contains zero edit blocks (the `>= 2/3` pass threshold is unchanged).
  - Advisory grounding pre-check (`gemini-decision-1` via `google-genai` Decisions API) runs only when `P15` sends an item to `revise` (and `GEMINI_DECISION_MODEL_ID` is set), merging `noul < 0.5` test names into Head B only; it never vetoes or alters `P1–P15`.
- **Provider Selection (`LLM_PROVIDER`):** `14` generated tasks were authored by `MiniMax-M3` and `1` (`click-invocation-scopes`) by `MiniMax-M4` in live orchestrated `click` runs. OpenAI, Anthropic Claude, Gemini, and Groq are judge-selectable via `LLM_PROVIDER` (setting `LLM_PROVIDER=minimax` behaves like leaving it unset) and per-role overrides (`LLM_AUTHOR_PROVIDER`, `LLM_CHECKER_PROVIDER`, `LLM_EVAL_PROVIDER`), mock-tested end-to-end without live factory yield calibration.
- **Spend Totals:** Pre-M4 (`31` runs): MiniMax `$12.3003` (`$5.0431` v1 + `$7.2572` v2), Gemini `$1.3383` ledgers + `$0.3124` calib = `$1.6507`. S10 M4 click (`2` runs, `0` accepted): MiniMax `$1.2162` + Gemini `$0.4494` = `$1.6656`. S11 M4 click (`2` runs, `1` accepted): MiniMax `$1.3603` (`$0.3045` `m4-2` + `$1.0558` `m4-3`, both halted cleanly on Token Plan `429 (2056)`) + Gemini `$0.0105` Judge = `$1.3708` (plus `$0.000018` M4 & `$0.000014` Decision 1 pre-flights, and `~$0.65` in an aborted pre-Docker attempt). Combined across `35` scorecard runs: **`$16.6751`** (`$14.8768` MiniMax + `$1.7982` Gemini ledgers; cumulative Gemini `$2.1106 / $10.00` · Groq `$0.00`).

## Delivered Later in S10/S11 (Moved Out of Cuts)

- **Studio Agents & Policy panel:** Built in `frontend/src/components/AgentsPolicyPanel.tsx` and `frontend/src/lib/agentsPolicy.ts`, rendering all `13` agent cards (`backend/factory/agents/cards/*.json`, including `grounding_check`) and per-run Router/Specialist/Gate/Judge/Policy/G11 hash-chain provenance from `seed/evidence/*.json`.
- **H5 repo-scoped memory (`seed/memory/click.json`):** Populated from the M4 click orchestrated ledgers via `RepoMemoryStore("click")` with verified `eventHash` references (`seed/memory/` stays disabled during `--simulate` offline replay).

## Remaining Disclosed Cuts (Tier 1 & Tier 2)

1. **W11 procedural `refactor` sealed tasks (`refactor 14→0` sealed):** Full pipeline (`smells.py`, `compute_refactor_deltas`, `run_helper_p2p_mutation_check`, `fb_structure.py`, `RefactorSpecialist`, `test_w11_refactor.py`) is built, unit-tested, and live-verified across `6` runs (`14` proposed, `$1.9617 / $2.00` MiniMax sub-cap, `$0.2883` Gemini). `4` candidates passed deterministic + F2P + helper-P2P mutations (`8/10`, `8/8`) + Docker Harbor `0.0/1.0` + `2/2` ambiguity, vetoed at Policy `P10`/`P12` Judge review.
2. **Request-mode execution for `bugfix` and `refactor`:** Cut per Tier 2 priority (`backend.cli request --simulate --ledger <path>` replays all recorded orchestrated ledgers offline).
3. **H8 MCP server:** Not built; CLI (`python3 -m backend.cli`) and REST/SSE HTTP API (`backend/app/main.py`) serve all factory and evaluation workflows.
4. **G6 `export_traces.py` / OTLP wire exporter:** Not built; OTel-shaped spans (`traceId`, `spanId`, `parentSpanId`, `attributes`) are stored directly inside schema-v2 ledgers.
5. **W10 LLM-rewrite bug injection:** Not built; all `4` shipped `bugfix` tasks use deterministic `procedural` AST defect injection (`backend/factory/tasktypes/bugsmith.py`).
6. **W9 ambiguity auto-refine loop:** Code exists (`run_ambiguity_gate` in `backend/factory/tasktypes/ambiguity.py`), but `refined: False` in every recorded run.
