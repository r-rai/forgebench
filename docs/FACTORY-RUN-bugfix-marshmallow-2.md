# ForgeBench Factory Run Ledger — marshmallow-code/marshmallow

Recorded 2026-12-04T04:18:56+00:00 | Repo: `marshmallow-code/marshmallow@a38b7f684204` | Headline: **3 proposed → 2 accepted** | Model: `MiniMax-M3` (`reasoning_effort=medium`) | Total est. cost: `$0.1107`

Each proposal passes through Head 0 contract gates (AST + upstream `a38b7f684204`/`dev` non-existence + dedupe + anti-leak), blind dual-head synthesis (`Head A` search/replace edit blocks blind to tests, `Head B` pytest suite blind to Head A, resample once on disagreement), local worktree gates (`harbor lint`, `nop=0.0`, `oracle=1.0`, `1192/1192` P2P SHA-256, `4-8` F2P, `>=3` AST mutants, `novelty >= 0.55`), and optional Docker `harbor run` seal.

## Proposals

| # | Dimension | Contract | Head 0 | Head A / B | nop / oracle | F2P | Mutants | Novelty | Docker | Tokens (in / out) | Cost | Outcome |
| ---: | :--- | :--- | :---: | :---: | :---: | :---: | :---: | ---: | :---: | ---: | ---: | :--- |
| 1 | `constraints` | `marshmallow-long-malformed-urls-are-rejected-more` | PASS | ✓ / ✓ | 0.0 / 1.0 | 2/2 | 0/0 | 1.00 | 0.0 / 1.0 | 42,119 / 35,241 | $0.0654 | ACCEPTED |
| 2 | `param_types` | `—` | FAIL | — | — | — | — | — | — | 0 / 0 | $0.0000 | REJECTED |
| 3 | `lifecycle` | `marshmallow-register-false-schema-registration` | PASS | ✓ / ✓ | 0.0 / 1.0 | 2/2 | 0/0 | 1.00 | 0.0 / 1.0 | 55,848 / 9,286 | $0.0453 | ACCEPTED |

## Rejection Log

- **#2 `param_types`**: Head R leak/template gate: APITimeoutError: Request timed out.

## Suite Composition

- **Curated baseline blueprints (marshmallow):** 0
- **Live Head 0 + Blind Dual-Head generated tasks accepted in this run:** 2

## Journey Lines

```
item=prop-01 route=bugfix(1.00) probe=n/a gates=pass judge=accept rule=P7 rounds=1 cost=$0.07 time=466s
item=prop-03 route=bugfix(1.00) probe=n/a gates=pass judge=accept rule=P7 rounds=1 cost=$0.05 time=278s
```
