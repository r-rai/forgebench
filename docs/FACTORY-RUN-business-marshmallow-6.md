# ForgeBench Factory Run Ledger — marshmallow-code/marshmallow

Recorded 2026-12-04T02:28:35+00:00 | Repo: `marshmallow-code/marshmallow@a38b7f684204` | Headline: **4 proposed → 1 accepted** | Model: `MiniMax-M3` (`reasoning_effort=medium`) | Total est. cost: `$0.5856`

Each proposal passes through Head 0 contract gates (AST + upstream `a38b7f684204`/`dev` non-existence + dedupe + anti-leak), blind dual-head synthesis (`Head A` search/replace edit blocks blind to tests, `Head B` pytest suite blind to Head A, resample once on disagreement), local worktree gates (`harbor lint`, `nop=0.0`, `oracle=1.0`, `1192/1192` P2P SHA-256, `4-8` F2P, `>=3` AST mutants, `novelty >= 0.55`), and optional Docker `harbor run` seal.

## Proposals

| # | Dimension | Contract | Head 0 | Head A / B | nop / oracle | F2P | Mutants | Novelty | Docker | Tokens (in / out) | Cost | Outcome |
| ---: | :--- | :--- | :---: | :---: | :---: | :---: | :---: | ---: | :---: | ---: | ---: | :--- |
| 1 | `formatting` | `marshmallow-canonical-error-json` | PASS | ✓ / ✓ | 0.0 / 1.0 | 7/7 | 11/12 | 0.69 | 0.0 / 1.0 | 134,564 / 103,550 | $0.1872 | ACCEPTED |
| 2 | `param_types` | `marshmallow-hex-bytes-field` | PASS | ✗ / ✗ | — | — | — | — | — | 18,684 / 19,119 | $0.0285 | REJECTED |
| 3 | `lifecycle` | `marshmallow-lifecycle-audit-trace` | PASS | ✗ / ✓ | — | — | — | — | — | 278,251 / 122,224 | $0.2301 | REJECTED |
| 4 | `formatting` | `marshmallow-validation-error-line-formatting` | PASS | ✓ / ✓ | — | — | — | — | — | 105,505 / 90,089 | $0.1398 | REJECTED |

## Rejection Log

- **#2 `marshmallow-hex-bytes-field`**: APITimeoutError: Request timed out.
- **#3 `marshmallow-lifecycle-audit-trace`**: round 2: Head A failed: Block #4 (src/marshmallow/schema.py): search text not found. First non-empty search line matches near line(s): 1102. Copy exact unmodified lines (with indentation, without 'N: ' prefixes).
- **#4 `marshmallow-validation-error-line-formatting`**: round 2 heads disagreed (nop=0.0, oracle=0.8571, F2P=6/7, p2p_ok=True)

## Suite Composition

- **Curated baseline blueprints (marshmallow):** 0
- **Live Head 0 + Blind Dual-Head generated tasks accepted in this run:** 1

## Journey Lines

```
item=prop-01 route=feature(1.00) probe=n/a gates=pass judge=accept rule=P7 rounds=1 cost=$0.19 time=728s
```
