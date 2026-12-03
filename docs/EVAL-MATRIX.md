# MiniMax Candidate Eval — Reward × Reasoning Effort (`MiniMax-M3.1-Flash`, `v3-edit-blocks`)

Harness `v3-edit-blocks` replaces raw unified-diff generation with the factory's own `FILE:` + `<<<<<<< SEARCH / ======= / >>>>>>> REPLACE` edit blocks (one shot, zero repair turns, any `.py` under `<src_root>/<package>/` allowed, applied strictly with `fuzzy_apply=False`).

## v2 (Unified Diff) vs. v3 (Edit Blocks) Summary

| Metric | v2 (`git diff`, 7 click tasks × 25 calls) | v3 (`edit-blocks`, 10 click tasks × 30 calls) | v3 (`edit-blocks`, 2 marshmallow × 6 calls) | v3 Combined (12 tasks × 36 calls) |
| :--- | :---: | :---: | :---: | :---: |
| Patch applied rate | `10/25` (**40.0%**) | `24/30` (**80.0%**) | `5/6` (**83.3%**) | `29/36` (**80.6%**) |
| Solved (`1.00` F2P + full P2P) | `6/25` (**24.0%**) | `18/30` (**60.0%**) | `5/6` (**83.3%**) | `23/36` (**63.9%**) |
| Hard labels that are `formatLimited` | `3/3` hard (plus `1` medium) | `0/2` hard (`0` marshmallow) | `0` | **`0/2` hard** |
| Est. cost (this run) | `$0.2821` | `$0.2418` | `$0.0132` | `$0.2550` (`$0.2800` incl. 10s-timeout trial) |

## `pallets/click@cf19179` (`v3-edit-blocks`)

Recorded `2026-12-03T17:40:18+00:00` by `python -m backend.cli validate --profile click --eval --efforts low,medium,high` on the 10 verified `pallets/click@cf19179` Harbor tasks (2,434 P2P tests each).

| Task | low | medium | high | Derived Label (`difficulty.json`) |
| :--- | :---: | :---: | :---: | :--- |
| `click-mutex-option-groups` | 1.00 (6/6) | 1.00 (6/6) | 1.00 (6/6) | `reject` (3/3) |
| `click-at-least-one-option-requirements` | 0.00 (0/8) — patch did not apply | 1.00 (8/8) | 1.00 (8/8) | `easy` (2/3, `formatLimited`) |
| `click-duration-paramtype` | 1.00 (6/6) | 1.00 (6/6) | 0.83 (5/6) — applied; partial | `easy` (2/3) |
| `click-byte-size-param-type` | 0.50 (3/6) — applied; partial | 0.83 (5/6) — applied; partial | 0.50 (3/6) — applied; partial | `hard` (0/3, applied 3/3) |
| `click-grouped-help-sections` | 1.00 (6/6) | 1.00 (6/6) | 1.00 (6/6) | `reject` (3/3) |
| `click-ranked-help-ordering` | 0.00 (0/8) — patch did not apply | 0.88 (7/8) — applied; partial | no score (no edit blocks in reply (finish_reason=stop)) | `hard` (0/3, `7/8` partial) |
| `click-command-lifecycle-hooks` | no score (no edit blocks in reply (finish_reason=stop)) | 0.00 (0/6) — patch did not apply | 1.00 (6/6) | `medium` (1/3) |
| `click-command-exception-interceptor` | 1.00 (6/6) | 1.00 (6/6) | 0.00 (0/6) — patch did not apply | `easy` (2/3, `formatLimited`) |
| `click-runner-transcript-json` | 1.00 (6/6) | 1.00 (6/6) | 1.00 (6/6) | `reject` (3/3) |
| `click-testing-env-mutation-capture` | 1.00 (6/6) | 0.83 (5/6) — applied; partial | 1.00 (6/6) | `easy` (2/3) |

| Effort | Mean reward | Solved (1.0) | Patch applied | Input tok | Output tok (reasoning) | Mean latency | Est. cost (USD) |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `low` | 0.65 | 6/10 | 7/10 | 350,807 | 22,401 (8,240) | 28s | $0.0661 |
| `medium` | 0.85 | 6/10 | 9/10 | 350,807 | 38,445 (23,357) | 45s | $0.0757 |
| `high` | 0.73 | 6/10 | 8/10 | 350,807 | 78,990 (60,859) | 84s | $0.1000 |

## `marshmallow-code/marshmallow@a38b7f6` (`v3-edit-blocks`)

Recorded `2026-12-03T18:01:14+00:00` by `python -m backend.cli validate --profile marshmallow --eval --efforts low,medium,high` on the 2 verified `marshmallow-code/marshmallow@a38b7f6` Harbor tasks (1,192 P2P tests each).

| Task | low | medium | high | Derived Label (`difficulty.json`) |
| :--- | :---: | :---: | :---: | :--- |
| `marshmallow-exact-type-validator` | 1.00 (6/6) | 1.00 (6/6) | 1.00 (6/6) | `reject` (3/3) |
| `marshmallow-validation-error-json-pointer` | no score (no edit blocks in reply (finish_reason=stop)) | 1.00 (6/6) | 1.00 (6/6) | `easy` (2/3) |

| Effort | Mean reward | Solved (1.0) | Patch applied | Input tok | Output tok (reasoning) | Mean latency | Est. cost (USD) |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `low` | 0.50 | 1/2 | 1/2 | 11,333 | 2,072 (888) | 10s | $0.0029 |
| `medium` | 1.00 | 2/2 | 2/2 | 11,333 | 4,082 (3,028) | 19s | $0.0041 |
| `high` | 1.00 | 2/2 | 2/2 | 11,333 | 7,353 (6,168) | 27s | $0.0061 |

Cost is an estimate at MiniMax list price $0.15 / 1M input and $0.60 / 1M output tokens (reasoning tokens bill as output); set `MINIMAX_PRICE_INPUT_PER_MTOK` / `MINIMAX_PRICE_OUTPUT_PER_MTOK` to re-price. Failed calls still count toward cost. Mean reward counts a failed call as `0.0`.

Each cell is a single sample at temperature 0.1, so repeated runs vary (a task solved at one level can fail at another, or in a rerun). Read the per-level totals as indicative, not as a ranking of reasoning levels.

Method note: harness `v3-edit-blocks` — the candidate sees the full line-numbered source of every target module and emits `FILE:` + `<<<<<<< SEARCH / ======= / >>>>>>> REPLACE` edit blocks (zero repair turns; allowed edits include any `.py` file under the target package root).

---

## History — Unified-Diff Harness (v2)

# MiniMax Candidate Eval — Reward × Reasoning Effort (MiniMax-M3.1-Flash)

Recorded 2026-12-02T18:39:37+00:00 by `python -m backend.cli validate --eval --efforts low,medium,high,xhigh` on the 7 verified `pallets/click@cf19179` Harbor tasks. Reward = `0.0` if any of the 2434 P2P tests fails, else passed F2P / total F2P. A patch that does not apply scores `0.0`.

## Reward (F2P passed) per task

| Task | low | medium | high | xhigh |
| :--- | :---: | :---: | :---: | :---: |
| `click-mutex-option-groups` | 0.00 (0/6) — patch did not apply | 1.00 (6/6) | 0.00 (0/6) — patch did not apply | 0.00 (0/6) — patch did not apply |
| `click-duration-paramtype` | 0.00 (0/6) — applied; new tests failed | 1.00 (6/6) | 0.83 (5/6) — applied; partial | 1.00 (6/6) |
| `click-grouped-help-sections` | 0.00 (0/6) — patch did not apply | 0.00 (0/6) — patch did not apply | 0.00 (0/6) — patch did not apply | 0.00 (0/6) — patch did not apply |
| `click-command-lifecycle-hooks` | 0.00 (0/6) — patch did not apply | 0.00 (0/6) — patch did not apply | 0.00 (0/6) — patch did not apply | 0.00 (0/6) — patch did not apply |
| `click-command-exception-interceptor` | 1.00 (6/6) | 0.00 (0/6) — applied; new tests failed | 1.00 (6/6) | no score (APITimeoutError) |
| `click-runner-transcript-json` | 1.00 (6/6) | 0.00 (0/6) — patch did not apply | 0.00 (0/6) — patch did not apply | 0.00 (0/6) — patch did not apply |
| `click-testing-env-mutation-capture` | 0.00 (0/6) — patch did not apply | 0.00 (4/6) — applied; existing tests broke | 0.00 (0/6) — patch did not apply | 0.00 (0/6) — patch did not apply |

## Totals per reasoning effort

| Effort | Mean reward | Solved (1.0) | Patch applied | Input tok | Output tok (reasoning) | Mean latency | Est. cost (USD) |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `low` | 0.29 | 2/7 | 3/7 | 232,537 | 9,639 (3,159) | 16s | $0.0407 |
| `medium` | 0.29 | 2/7 | 4/7 | 232,537 | 42,491 (33,976) | 53s | $0.0604 |
| `high` | 0.26 | 1/7 | 2/7 | 232,537 | 85,926 (77,326) | 81s | $0.0864 |
| `xhigh` | 0.14 | 1/7 | 1/7 | 188,100 | 110,634 (102,615) | 100s | $0.0946 |

Cost is an estimate at MiniMax list price $0.15 / 1M input and $0.60 / 1M output tokens (reasoning tokens bill as output); set `MINIMAX_PRICE_INPUT_PER_MTOK` / `MINIMAX_PRICE_OUTPUT_PER_MTOK` to re-price. Failed calls still count toward cost. Mean reward counts a failed call as `0.0`.

Each cell is a single sample at temperature 0.1, so repeated runs vary (a task solved at one level can fail at another, or in a rerun). Read the per-level totals as indicative, not as a ranking of reasoning levels.

Method note: the candidate sees the full line-numbered source of every target module and a prompt with format-only patch rules (standard unified diff, numeric hunk headers, no apply_patch syntax), identical for every level. Two harness revisions were made, each once, before this run. (1) Format rules were added after run 1 scored 0/20, mostly because replies mixed `git diff` with apply_patch syntax that `git apply` cannot parse. (2) Full files replaced 9,000-char excerpts after run 2 (`low` only): patches then parsed but failed on context mismatch, because the model saw only ~70-220 lines per file. The model's patches are never edited; only `*** Begin/End Patch` envelope lines are stripped.
