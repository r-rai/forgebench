# ForgeBench Factory Run Ledger — marshmallow-code/marshmallow

Recorded 2026-12-04T01:45:25+00:00 | Repo: `marshmallow-code/marshmallow@a38b7f684204` | Headline: **3 proposed → 0 accepted** | Model: `MiniMax-M3` (`reasoning_effort=medium`) | Total est. cost: `$0.0848`

Each proposal passes through Head 0 contract gates (AST + upstream `a38b7f684204`/`dev` non-existence + dedupe + anti-leak), blind dual-head synthesis (`Head A` search/replace edit blocks blind to tests, `Head B` pytest suite blind to Head A, resample once on disagreement), local worktree gates (`harbor lint`, `nop=0.0`, `oracle=1.0`, `1192/1192` P2P SHA-256, `4-8` F2P, `>=3` AST mutants, `novelty >= 0.55`), and optional Docker `harbor run` seal.

## Proposals

| # | Dimension | Contract | Head 0 | Head A / B | nop / oracle | F2P | Mutants | Novelty | Docker | Tokens (in / out) | Cost | Outcome |
| ---: | :--- | :--- | :---: | :---: | :---: | :---: | :---: | ---: | :---: | ---: | ---: | :--- |
| 1 | `formatting` | `marshmallow-validation-error-records` | PASS | ✓ / ✓ | 0.0 / 1.0 | 6/6 | 12/12 | 0.56 | 0.0 / 0.8333 | 38,315 / 47,823 | $0.0848 | REJECTED |
| 2 | `param_types` | `—` | FAIL | — | — | — | — | — | — | 0 / 0 | $0.0000 | REJECTED |
| 3 | `lifecycle` | `—` | FAIL | — | — | — | — | — | — | 0 / 0 | $0.0000 | REJECTED |

## Rejection Log

- **#1 `marshmallow-validation-error-records`**: Docker seal failed (nop=0.0, oracle=0.8333)
- **#2 `param_types`**: Head 0 contract gate: APITimeoutError: Request timed out.
- **#3 `lifecycle`**: Head 0 contract gate: APITimeoutError: Request timed out.

## Suite Composition

- **Curated baseline blueprints (marshmallow):** 0
- **Live Head 0 + Blind Dual-Head generated tasks accepted in this run:** 0

## Journey Lines

```
item=prop-01 route=feature(1.00) probe=n/a gates=fail judge=skip rule=P1 rounds=1 cost=$0.08 time=530s
```
