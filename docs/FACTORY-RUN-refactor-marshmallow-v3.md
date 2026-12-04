# ForgeBench Factory Run Ledger — marshmallow-code/marshmallow

Recorded 2026-12-04T08:42:48+00:00 | Repo: `marshmallow-code/marshmallow@a38b7f684204` | Headline: **2 proposed → 0 accepted** | Model: `MiniMax-M3` (`reasoning_effort=medium`) | Total est. cost: `$0.1844`

Each proposal passes through Head 0 contract gates (AST + upstream `a38b7f684204`/`dev` non-existence + dedupe + anti-leak), blind dual-head synthesis (`Head A` search/replace edit blocks blind to tests, `Head B` pytest suite blind to Head A, resample once on disagreement), local worktree gates (`harbor lint`, `nop=0.0`, `oracle=1.0`, `1192/1192` P2P SHA-256, `4-8` F2P, `>=3` AST mutants, `novelty >= 0.55`), and optional Docker `harbor run` seal.

## Proposals

| # | Dimension | Contract | Head 0 | Head A / B | nop / oracle | F2P | Mutants | Novelty | Docker | Tokens (in / out) | Cost | Outcome |
| ---: | :--- | :--- | :---: | :---: | :---: | :---: | :---: | ---: | :---: | ---: | ---: | :--- |
| 1 | `constraints` | `marshmallow-refactor-extract-url-regex-parts` | PASS | ✗ / ✗ | — | — | — | — | — | 2,068 / 7,891 | $0.0101 | REJECTED |
| 2 | `param_types` | `marshmallow-refactor-extract-mapping-deserialization-helper` | PASS | ✓ / ✓ | 0.0 / 1.0 | 4/4 | 8/8 | 0.86 | 0.0 / 1.0 | 201,769 / 53,341 | $0.1743 | REJECTED |

## Rejection Log

- **#1 `marshmallow-refactor-extract-url-regex-parts`**: APITimeoutError: Request timed out.
- **#2 `marshmallow-refactor-extract-mapping-deserialization-helper`**: Judge/Policy P10: escalate (judge_split)

## Suite Composition

- **Curated baseline blueprints (marshmallow):** 0
- **Live Head 0 + Blind Dual-Head generated tasks accepted in this run:** 0

## Journey Lines

```
item=prop-02 route=refactor(1.00) probe=n/a gates=fail judge=uncertain rule=P10 rounds=1 cost=$0.17 time=677s
```
