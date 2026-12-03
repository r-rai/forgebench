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
