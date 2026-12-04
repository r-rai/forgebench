# MiniMax Candidate Eval — Reward × Reasoning Effort (`v3-edit-blocks`, 19/19 Verified Tasks)

Harness `v3-edit-blocks` replaces raw unified-diff generation with the factory's own `FILE:` + `<<<<<<< SEARCH / ======= / >>>>>>> REPLACE` edit blocks (one shot, zero repair turns, any `.py` under `<src_root>/<package>/` allowed, applied strictly with `fuzzy_apply=False`).

- **Suite coverage (`19/19` tasks evaluated):**
  - **12 earlier `technical` `feature` tasks (`10` click + `2` marshmallow):** evaluated on `MiniMax-M3.1-Flash` across `low,medium,high` (`36` calls, `2026-12-03`).
  - **7 W9/W10 `business` `feature` (`3`) & `bugfix` (`4`) tasks:** evaluated on `MiniMax-M4` across `low,medium` (`14` calls, `2026-12-04`) against `base.patch`-applied buggy trees where `taskType == "bugfix"`.
- **Source of truth:** `seed/evidence/difficulty.json` (`byTaskType` + per-task labels) and `seed/demo-data.json` `tasks[].evalMatrix`.

## Derived Difficulty Summary Grouped by Task Type (`seed/evidence/difficulty.json`)

| Task Type | Total / Evaluated | `reject` (all solved) | `easy` (>50%) | `medium` (<=50%) | `hard` (0% solved) | `formatLimited` Tasks | Hard & `formatLimited` |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `feature` | `15 / 15` | `6` | `5` | `1` | `3` | `2` (`click-at-least-one-option-requirements`, `click-command-exception-interceptor`) | **`0 / 3`** |
| `bugfix` | `4 / 4` | `0` | `0` | `0` | `4` | `4` (all 4 `patch did not apply` against symptom-only bug reports + `base.patch`) | `4 / 4` |
| **Overall (`19/19`)** | **`19 / 19`** | **`6`** | **`5`** | **`1`** | **`7`** | **`6`** | `4 / 7` (`0 / 3` feature) |

> **Honest reading:** On `feature` tasks, `0/3` `hard` tasks are format-limited (`v3-edit-blocks` eliminates diff-format noise). On `bugfix` tasks, all 4 generated tasks are `business` / symptom-only reports paired with `base.patch`; in one-shot zero-repair mode (`MiniMax-M4`), search blocks failed to match cleanly against the patched buggy tree, so all 4 are honestly flagged `hard` + `formatLimited: true` rather than claimed as pure reasoning failures.

## `pallets/click@8.5.1` (`13` Tasks — `v3-edit-blocks`)

2,434 stable P2P tests each. Reward = `0.0` if any P2P fails or patch fails to apply, else passed F2P / total F2P.

| Task | Type | Style | low | medium | high | Derived Label (`difficulty.json`) | Eval Model |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- | :--- |
| `click-at-least-one-option-requirements` | `feature` | `technical` | 0.00 (0/8) — patch did not apply | 1.00 (8/8) | 1.00 (8/8) | `easy` (2/3, `formatLimited`) | `MiniMax-M3.1-Flash` |
| `click-badparameter-explicit-param-overwritten` | `bugfix` | `business` | 0.00 (0/2) — patch did not apply | 0.00 (0/2) — patch did not apply | — | `hard` (0/2, `formatLimited`) | `MiniMax-M4` |
| `click-byte-size-param-type` | `feature` | `technical` | 0.50 (3/6) — applied; partial | 0.83 (5/6) — applied; partial | 0.50 (3/6) — applied; partial | `hard` (0/3) | `MiniMax-M3.1-Flash` |
| `click-command-exception-interceptor` | `feature` | `technical` | 1.00 (6/6) | 1.00 (6/6) | 0.00 (0/6) — patch did not apply | `easy` (2/3, `formatLimited`) | `MiniMax-M3.1-Flash` |
| `click-command-lifecycle-hooks` | `feature` | `technical` | no score (no edit blocks in reply (`finish_reason=stop`)) | 0.00 (0/6) — patch did not apply | 1.00 (6/6) | `medium` (1/3) | `MiniMax-M3.1-Flash` |
| `click-duration-paramtype` | `feature` | `technical` | 1.00 (6/6) | 1.00 (6/6) | 0.83 (5/6) — applied; partial | `easy` (2/3) | `MiniMax-M3.1-Flash` |
| `click-grouped-help-sections` | `feature` | `technical` | 1.00 (6/6) | 1.00 (6/6) | 1.00 (6/6) | `reject` (3/3) | `MiniMax-M3.1-Flash` |
| `click-mutex-option-groups` | `feature` | `technical` | 1.00 (6/6) | 1.00 (6/6) | 1.00 (6/6) | `reject` (3/3) | `MiniMax-M3.1-Flash` |
| `click-ranked-help-ordering` | `feature` | `technical` | 0.00 (0/8) — patch did not apply | 0.88 (7/8) — applied; partial | no score (no edit blocks in reply (`finish_reason=stop`)) | `hard` (0/3) | `MiniMax-M3.1-Flash` |
| `click-result-channel-aware-output-assertions` | `feature` | `business` | 1.00 (7/7) | 1.00 (7/7) | — | `reject` (2/2) | `MiniMax-M4` |
| `click-runner-transcript-json` | `feature` | `technical` | 1.00 (6/6) | 1.00 (6/6) | 1.00 (6/6) | `reject` (3/3) | `MiniMax-M3.1-Flash` |
| `click-string-fails-to-decode-bytes-with` | `bugfix` | `business` | 0.00 (0/2) — patch did not apply | 0.00 (0/2) — patch did not apply | — | `hard` (0/2, `formatLimited`) | `MiniMax-M4` |
| `click-testing-env-mutation-capture` | `feature` | `technical` | 1.00 (6/6) | 0.83 (5/6) — applied; partial | 1.00 (6/6) | `easy` (2/3) | `MiniMax-M3.1-Flash` |

### `pallets/click` Per-Effort Totals (`v3-edit-blocks` W12 Export)

| Effort | Mean reward | Solved (1.0) | Patch applied | Input tok | Output tok (reasoning) | Mean latency | Est. cost (USD) |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `low` (13 tasks) | 0.58 | 7/13 | 8/13 | 362,095 | 27,871 (12,653) | 27s | $0.0710 |
| `medium` (13 tasks) | 0.73 | 7/13 | 10/13 | 362,095 | 47,222 (30,792) | 43s | $0.0826 |
| `high` (10 tasks) | 0.73 | 6/10 | 8/10 | 350,807 | 78,990 (60,859) | 84s | $0.1000 |

## `marshmallow-code/marshmallow@4.4.0` (`6` Tasks — `v3-edit-blocks`)

1,192 stable P2P tests each. Reward = `0.0` if any P2P fails or patch fails to apply, else passed F2P / total F2P.

| Task | Type | Style | low | medium | high | Derived Label (`difficulty.json`) | Eval Model |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- | :--- |
| `marshmallow-canonical-error-json` | `feature` | `business` | 1.00 (7/7) | 1.00 (7/7) | — | `reject` (2/2) | `MiniMax-M4` |
| `marshmallow-exact-type-validator` | `feature` | `technical` | 1.00 (6/6) | 1.00 (6/6) | 1.00 (6/6) | `reject` (3/3) | `MiniMax-M3.1-Flash` |
| `marshmallow-long-malformed-urls-are-rejected-more` | `bugfix` | `business` | 0.00 (0/2) — patch did not apply | 0.00 (0/2) — patch did not apply | — | `hard` (0/2, `formatLimited`) | `MiniMax-M4` |
| `marshmallow-register-false-schema-registration` | `bugfix` | `business` | 0.00 (0/2) — patch did not apply | 0.00 (0/2) — patch did not apply | — | `hard` (0/2, `formatLimited`) | `MiniMax-M4` |
| `marshmallow-semver-validator` | `feature` | `business` | 0.00 (0/8) — applied; syntax/import error | 0.88 (7/8) — applied; partial | — | `hard` (0/2) | `MiniMax-M4` |
| `marshmallow-validation-error-json-pointer` | `feature` | `technical` | no score (no edit blocks in reply (`finish_reason=stop`)) | 1.00 (6/6) | 1.00 (6/6) | `easy` (2/3) | `MiniMax-M3.1-Flash` |

### `marshmallow-code/marshmallow` Per-Effort Totals (`v3-edit-blocks` W12 Export)

| Effort | Mean reward | Solved (1.0) | Patch applied | Input tok | Output tok (reasoning) | Mean latency | Est. cost (USD) |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `low` (6 tasks) | 0.33 | 2/6 | 3/6 | 24,573 | 16,710 (13,264) | 35s | $0.0137 |
| `medium` (6 tasks) | 0.65 | 3/6 | 4/6 | 24,573 | 27,202 (23,620) | 46s | $0.0200 |
| `high` (2 tasks) | 1.00 | 2/2 | 2/2 | 11,333 | 7,353 (6,168) | 27s | $0.0061 |

Cost is an estimate at MiniMax list price $0.15 / 1M input and $0.60 / 1M output tokens (reasoning tokens bill as output); set `MINIMAX_PRICE_INPUT_PER_MTOK` / `MINIMAX_PRICE_OUTPUT_PER_MTOK` to re-price. Failed calls still count toward cost. Mean reward counts a failed call as `0.0`.

Each cell is a single sample at temperature 0.1, so repeated runs vary (a task solved at one level can fail at another, or in a rerun). Read the per-level totals as indicative, not as a ranking of reasoning levels.

Method note: harness `v3-edit-blocks` — the candidate sees the full line-numbered source of every target module (with `base.patch` applied for `bugfix` tasks) and emits `FILE:` + `<<<<<<< SEARCH / ======= / >>>>>>> REPLACE` edit blocks (zero repair turns; allowed edits include any `.py` file under the target package root).

---

## History — Unified-Diff Harness (v2 vs. v3 on Initial 12 `technical` `feature` Tasks)

| Metric | v2 (`git diff`, 7 click tasks × 25 calls) | v3 (`edit-blocks`, 10 click tasks × 30 calls) | v3 (`edit-blocks`, 2 marshmallow × 6 calls) | v3 Combined (12 tasks × 36 calls) |
| :--- | :---: | :---: | :---: | :---: |
| Patch applied rate | `10/25` (**40.0%**) | `24/30` (**80.0%**) | `5/6` (**83.3%**) | `29/36` (**80.6%**) |
| Solved (`1.00` F2P + full P2P) | `6/25` (**24.0%**) | `18/30` (**60.0%**) | `5/6` (**83.3%**) | `23/36` (**63.9%**) |
| Hard labels that are `formatLimited` | `3/3` hard (plus `1` medium) | `0/2` hard (`0` marshmallow) | `0` | **`0/2` hard** |
| Est. cost (this run) | `$0.2821` | `$0.2418` | `$0.0132` | `$0.2550` (`$0.2800` incl. 10s-timeout trial) |

Recorded 2026-12-02T18:39:37+00:00 by `python -m backend.cli validate --eval --efforts low,medium,high,xhigh` on the 7 verified `pallets/click@cf19179` Harbor tasks (v2 unified diff):

| Task | low | medium | high | xhigh |
| :--- | :---: | :---: | :---: | :---: |
| `click-mutex-option-groups` | 0.00 (0/6) — patch did not apply | 1.00 (6/6) | 0.00 (0/6) — patch did not apply | 0.00 (0/6) — patch did not apply |
| `click-duration-paramtype` | 0.00 (0/6) — applied; new tests failed | 1.00 (6/6) | 0.83 (5/6) — applied; partial | 1.00 (6/6) |
| `click-grouped-help-sections` | 0.00 (0/6) — patch did not apply | 0.00 (0/6) — patch did not apply | 0.00 (0/6) — patch did not apply | 0.00 (0/6) — patch did not apply |
| `click-command-lifecycle-hooks` | 0.00 (0/6) — patch did not apply | 0.00 (0/6) — patch did not apply | 0.00 (0/6) — patch did not apply | 0.00 (0/6) — patch did not apply |
| `click-command-exception-interceptor` | 1.00 (6/6) | 0.00 (0/6) — applied; new tests failed | 1.00 (6/6) | no score (APITimeoutError) |
| `click-runner-transcript-json` | 1.00 (6/6) | 0.00 (0/6) — patch did not apply | 0.00 (0/6) — patch did not apply | 0.00 (0/6) — patch did not apply |
| `click-testing-env-mutation-capture` | 0.00 (0/6) — patch did not apply | 0.00 (4/6) — applied; existing tests broke | 0.00 (0/6) — patch did not apply | 0.00 (0/6) — patch did not apply |

| Effort | Mean reward | Solved (1.0) | Patch applied | Input tok | Output tok (reasoning) | Mean latency | Est. cost (USD) |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `low` | 0.29 | 2/7 | 3/7 | 232,537 | 9,639 (3,159) | 16s | $0.0407 |
| `medium` | 0.29 | 2/7 | 4/7 | 232,537 | 42,491 (33,976) | 53s | $0.0604 |
| `high` | 0.26 | 1/7 | 2/7 | 232,537 | 85,926 (77,326) | 81s | $0.0864 |
| `xhigh` | 0.14 | 1/7 | 1/7 | 188,100 | 110,634 (102,615) | 100s | $0.0946 |
