# ForgeBench Task Provenance, Calibration & Disclosed Cuts

This document records the full provenance of all `19` committed Harbor packages, difficulty/saturation disclosures, orchestrator calibration results, and Tier 1 / Tier 2 cuts.

## How the Committed Tasks Were Made

- **14 factory-generated tasks (tagged `generated` in `task.toml`):**
  - **W1–W4 `technical` `feature` tasks (`7` accepted across `5` `MiniMax-M3` runs, `$5.04`):**
    - `pallets/click@8.5.1` (`5` tasks, `13 → 5`): `click-command-exception-interceptor`, `click-testing-env-mutation-capture` ([Run 1](FACTORY-RUN.md)), `click-ranked-help-ordering`, `click-byte-size-param-type`, `click-at-least-one-option-requirements` ([Run 2](FACTORY-RUN-click-2.md)). Standard `## Grading Rules` footer normalization applied to Run 1's two click tasks (Docker re-verified `0.0 / 1.0`; see [`MANUAL-FIXES.md`](MANUAL-FIXES.md)).
    - `marshmallow-code/marshmallow@4.4.0` (`2` tasks, `16 → 2`): `marshmallow-validation-error-json-pointer`, `marshmallow-exact-type-validator` ([Runs 1–3](FACTORY-RUN-marshmallow.md), [`-2`](FACTORY-RUN-marshmallow-2.md), [`-3`](FACTORY-RUN-marshmallow-3.md)). Batch 2's placeholder-email disqualification introduced `_PLACEHOLDER_RE`.
  - **W9 `business` `feature` tasks (`3` accepted under ambiguity + black-box AST gates):**
    - `click-result-channel-aware-output-assertions` (`testing`), `marshmallow-canonical-error-json` (`formatting`), `marshmallow-semver-validator` (`constraints`).
  - **W10 procedural `bugfix` tasks (`4` accepted, outside Track 1 scope: `3` `escaped`, `1` `ci_red`, `$0.43` MiniMax):**
    - `click-badparameter-explicit-param-overwritten`, `click-string-fails-to-decode-bytes-with`, `marshmallow-long-malformed-urls-are-rejected-more`, `marshmallow-register-false-schema-registration`. All 4 inject defects via history-scrubbed `environment/base.patch`, reverse via `solution/feature.patch`, and pass `scripts/probe_bugfix_leaks.sh` (`4/4 PASS`).
    - *Historical drop disclosure:* `click-context-object-propagation` ([`factory-run-bugfix-click.json`](../seed/evidence/factory-run-bugfix-click.json)) and `click-paragraph-wrap-indentation` ([`factory-run-bugfix-click-2.json`](../seed/evidence/factory-run-bugfix-click-2.json)) passed every deterministic + Docker gate (`0.0/1.0`, `P2P=2434/2434`) and received a Judge `accept` verdict, but were dropped without a terminal decision when `P15` (`grounding_cap_revise`) requested a revision skipped for `bugfix` slots in `backend/cli.py`. `cli.py` now records a terminal `P10` escalation into `review.json` (the historical ledgers are preserved untouched and were not re-run live).
- **5 curated baseline tasks:** Hand-checked `FeatureContract` blueprints in `backend/factory/blueprints.py` (one per `click` dimension). Non-live `generate --profile click --count 5` reproduces them byte-for-byte.

## Difficulty Labels & Saturation Disclosure (`seed/evidence/difficulty.json`)

- **Format-limited `bugfix` `hard` labels (`4/4`):** All `4` bugfix tasks are labeled `difficulty = "hard"` in `task.toml` and `difficulty.json` because candidate evals failed with `patch did not apply` (`formatLimited: true`, `0/2` solved) under 1-shot `v3-edit-blocks` on symptom-only bug reports + `base.patch` — this reflects edit-format failures in the eval harness rather than unsolvable reasoning.
- **Saturated feature tasks (`6/15`):** `6` shipped feature tasks (`click-grouped-help-sections`, `click-mutex-option-groups`, `click-runner-transcript-json`, `click-result-channel-aware-output-assertions`, `marshmallow-canonical-error-json`, `marshmallow-exact-type-validator`) solved at every evaluated reasoning level and are labeled `reject` (too easy / saturated) by our eval rule. Because Harbor `0.25.0`'s `Difficulty` enum accepts only `easy`, `medium`, `hard`, or `unknown`, their `task.toml` maps `reject -> difficulty = "easy"` with a `"saturated"` tag in `tags`, and they remain in the suite with full disclosure.

## Orchestrator Calibration, Replay & Spend Disclosure

- **`gemini-3.8-flash` Judge calibration (`seed/evidence/judge-calibration.json`):** `feature` (`recall=0.9375`, `precision=0.8824`, `cleanAcceptRate=0.50` -> `advisory` under Policy `P12`, `$0.2118`); `bugfix` (`recall=0.75`, `precision=0.8571`, `cleanAcceptRate=0.50` -> `advisory` under Policy `P12`, `$0.0766`). Router `--route-only` calibration: `12/12` raw route accuracy, `11/12` final policy accuracy (`$0.0239`).
- **Offline Ledger Replay (`tests/test_orchestrator_replay.py`):** `25/26` original schema-v2 ledgers + `2/2` new M4 click ledgers (`27/28` total) in `seed/evidence/` replay identically under `--simulate`; `seed/evidence/factory-run-business-marshmallow.json` (`prop-01`, seq `12`) has 1 disclosed policy-evolution divergence (`P13 panel` recorded vs `P10 escalate` replayed after `P13` was updated to yield to `P10` once `panel_votes` exist — historical ledger preserved untouched per G11).
- **Spend Totals:** Pre-M4 (`31` runs): MiniMax v1 `$5.0431` + v2 W8–W12 `$7.2572 / $12.00` (`$12.3003`, `$13.6386` total ledger spend) · Gemini `$1.3383` ledgers + `$0.3124` calibrations = `$1.6507 / $10.00`. M4 Click Orchestrated Runs (`2` runs, `MiniMax-M4` at `$0.80/$3.10/$0.05` per 1M, `0` accepted): MiniMax `$1.2162` (`$1.0501` mining + `$0.1661` request, `177,768` cached tokens; halted by MiniMax `529`/`429` limits) + Gemini `$0.4494` (`$0.0195` Judge + `$0.4299` Router/Ambiguity) = `$1.6656` (`$15.3042` combined across `33` scorecard runs; Gemini cumulative `$2.1001 / $10.00`) · Groq `$0.00`.

## Disclosed Cuts (Tier 1 & Tier 2)

1. **W11 procedural `refactor` sealed tasks (`refactor 14→0` sealed):** Full pipeline (`smells.py`, `compute_refactor_deltas`, `run_helper_p2p_mutation_check`, `fb_structure.py`, `RefactorSpecialist`, `test_w11_refactor.py`) is built, unit-tested, and live-verified across `6` runs (`14` proposed, `$1.9617 / $2.00` MiniMax sub-cap, `$0.2883` Gemini). `4` candidates passed deterministic + F2P + helper-P2P mutations (`8/10`, `8/8`) + Docker Harbor `0.0/1.0` + `2/2` ambiguity, vetoed at Policy `P10`/`P12` Judge review; spend stopped cleanly at the `$2.00` sub-cap without touching the `$1.50` reserve buffer.
2. **Request-mode execution for `bugfix` and `refactor`:** cut per Tier 2 priority (`backend.cli request --simulate --ledger <path>` replays all recorded orchestrated ledgers offline).
3. **H8 MCP server:** not built; CLI (`python3 -m backend.cli`) and REST/SSE HTTP API (`backend/app/main.py`) serve all factory and evaluation workflows.
4. **G6 `export_traces.py` / OTLP wire exporter:** not built; OTel-shaped spans (`traceId`, `spanId`, `parentSpanId`, `attributes`) are stored directly inside schema-v2 ledgers.
5. **Studio Agents panel:** not built; agent contracts live in `backend/factory/agents/cards/*.json` and [`AGENT-CARDS.md`](AGENT-CARDS.md), while the Studio renders `AgentTimeline`, `ScorecardPanel`, and `ReviewQueue`.
6. **W10 LLM-rewrite bug injection:** not built; all `4` shipped `bugfix` tasks use deterministic `procedural` AST defect injection (`backend/factory/tasktypes/bugsmith.py`).
7. **H5 repo-scoped memory (`seed/memory/`):** code exists (`backend/factory/governance/memory.py`), but `seed/memory/` was never populated during recorded factory runs.
8. **W9 ambiguity auto-refine loop:** code exists (`run_ambiguity_gate` in `backend/factory/tasktypes/ambiguity.py`), but `refined: False` in every recorded run (all accepted tasks passed ambiguity on the initial pass).
