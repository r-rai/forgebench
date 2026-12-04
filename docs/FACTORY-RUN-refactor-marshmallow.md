# ForgeBench Factory Run Ledger — marshmallow-code/marshmallow

Recorded 2026-12-04T08:05:59+00:00 | Repo: `marshmallow-code/marshmallow@a38b7f684204` | Headline: **3 proposed → 0 accepted** | Model: `MiniMax-M3` (`reasoning_effort=medium`) | Total est. cost: `$0.4594`

Each proposal passes through Head 0 contract gates (AST + upstream `a38b7f684204`/`dev` non-existence + dedupe + anti-leak), blind dual-head synthesis (`Head A` search/replace edit blocks blind to tests, `Head B` pytest suite blind to Head A, resample once on disagreement), local worktree gates (`harbor lint`, `nop=0.0`, `oracle=1.0`, `1192/1192` P2P SHA-256, `4-8` F2P, `>=3` AST mutants, `novelty >= 0.55`), and optional Docker `harbor run` seal.

## Proposals

| # | Dimension | Contract | Head 0 | Head A / B | nop / oracle | F2P | Mutants | Novelty | Docker | Tokens (in / out) | Cost | Outcome |
| ---: | :--- | :--- | :---: | :---: | :---: | :---: | :---: | ---: | :---: | ---: | ---: | :--- |
| 1 | `constraints` | `marshmallow-refactor-url-regex-parts-helper` | PASS | ✓ / ✓ | 0.0 / 1.0 | 4/4 | 4/4 | 0.73 | 0.0 / 1.0 | 87,444 / 42,820 | $0.0974 | REJECTED |
| 2 | `param_types` | `marshmallow-refactor-mapping-deserialize-helper` | PASS | ✓ / ✓ | — | — | — | — | — | 282,117 / 70,901 | $0.1697 | REJECTED |
| 3 | `lifecycle` | `marshmallow-refactor-unknown-fields-helper` | PASS | ✓ / ✓ | 0.0 / 1.0 | 5/5 | 7/8 | 0.85 | — | 202,872 / 72,455 | $0.1923 | REJECTED |

## Rejection Log

- **#1 `marshmallow-refactor-url-regex-parts-helper`**: Judge/Policy P12: escalate (judge_type_fit)
- **#2 `marshmallow-refactor-mapping-deserialize-helper`**: round 2 heads disagreed (nop=0.0, oracle=0.6, F2P=3/5, p2p_ok=True)
- **#3 `marshmallow-refactor-unknown-fields-helper`**: ambiguity=0/2 passed

## Suite Composition

- **Curated baseline blueprints (marshmallow):** 0
- **Live Head 0 + Blind Dual-Head generated tasks accepted in this run:** 0

## Journey Lines

```
item=prop-01 route=refactor(1.00) probe=n/a gates=fail judge=reject rule=P12 rounds=1 cost=$0.10 time=471s
item=prop-03 route=refactor(1.00) probe=n/a gates=fail judge=skip rule=P1 rounds=1 cost=$0.19 time=851s
```
