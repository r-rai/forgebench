# MiniMax Candidate Eval — Reward × Reasoning Effort (MiniMax-M3.1-Flash)

Recorded 2026-12-02T18:39:37+00:00 by `python -m backend.cli validate --eval --efforts low,medium,high,xhigh` on the 5 verified `pallets/click@cf19179` Harbor tasks. Reward = `0.0` if any of the 2434 P2P tests fails, else passed F2P / total F2P. A patch that does not apply scores `0.0`.

## Reward (F2P passed) per task

| Task | low | medium | high | xhigh |
| :--- | :---: | :---: | :---: | :---: |
| `click-mutex-option-groups` | 0.00 (0/6) — patch did not apply | 1.00 (6/6) | 0.00 (0/6) — patch did not apply | 0.00 (0/6) — patch did not apply |
| `click-duration-paramtype` | 0.00 (0/6) — applied; new tests failed | 1.00 (6/6) | 0.83 (5/6) — applied; partial | 1.00 (6/6) |
| `click-grouped-help-sections` | 0.00 (0/6) — patch did not apply | 0.00 (0/6) — patch did not apply | 0.00 (0/6) — patch did not apply | 0.00 (0/6) — patch did not apply |
| `click-command-lifecycle-hooks` | 0.00 (0/6) — patch did not apply | 0.00 (0/6) — patch did not apply | 0.00 (0/6) — patch did not apply | 0.00 (0/6) — patch did not apply |
| `click-runner-transcript-json` | 1.00 (6/6) | 0.00 (0/6) — patch did not apply | 0.00 (0/6) — patch did not apply | 0.00 (0/6) — patch did not apply |

## Totals per reasoning effort

| Effort | Mean reward | Solved (1.0) | Patch applied | Input tok | Output tok (reasoning) | Mean latency | Est. cost (USD) |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `low` | 0.20 | 1/5 | 2/5 | 177,993 | 7,082 (2,355) | 17s | $0.0309 |
| `medium` | 0.40 | 2/5 | 2/5 | 177,993 | 31,917 (25,321) | 48s | $0.0459 |
| `high` | 0.17 | 0/5 | 1/5 | 177,993 | 56,599 (50,093) | 80s | $0.0607 |
| `xhigh` | 0.20 | 1/5 | 1/5 | 177,993 | 88,082 (81,226) | 116s | $0.0795 |

Cost is an estimate at MiniMax list price $0.15 / 1M input and $0.60 / 1M output tokens (reasoning tokens bill as output); set `MINIMAX_PRICE_INPUT_PER_MTOK` / `MINIMAX_PRICE_OUTPUT_PER_MTOK` to re-price. Failed calls still count toward cost. Mean reward counts a failed call as `0.0`.

Each cell is a single sample at temperature 0.1, so repeated runs vary (a task solved at one level can fail at another, or in a rerun). Read the per-level totals as indicative, not as a ranking of reasoning levels.

Method note: the candidate sees the full line-numbered source of every target module and a prompt with format-only patch rules (standard unified diff, numeric hunk headers, no apply_patch syntax), identical for every level. Two harness revisions were made, each once, before this run. (1) Format rules were added after run 1 scored 0/20, mostly because replies mixed `git diff` with apply_patch syntax that `git apply` cannot parse. (2) Full files replaced 9,000-char excerpts after run 2 (`low` only): patches then parsed but failed on context mismatch, because the model saw only ~70-220 lines per file. The model's patches are never edited; only `*** Begin/End Patch` envelope lines are stripped.
