# ForgeBench Factory Run Ledger — marshmallow-code/marshmallow

Recorded 2026-12-03T13:50:14+00:00 | Repo: `marshmallow-code/marshmallow@a38b7f684204` | Headline: **8 proposed → 1 accepted** | Model: `MiniMax-M3` (`reasoning_effort=medium`) | Total est. cost: `$1.4330`

Each proposal passes through Head 0 contract gates (AST + upstream `a38b7f684204`/`dev` non-existence + dedupe + anti-leak), blind dual-head synthesis (`Head A` search/replace edit blocks blind to tests, `Head B` pytest suite blind to Head A, resample once on disagreement), local worktree gates (`harbor lint`, `nop=0.0`, `oracle=1.0`, `1192/1192` P2P SHA-256, `4-8` F2P, `>=3` AST mutants, `novelty >= 0.55`), and optional Docker `harbor run` seal.

## Proposals

| # | Dimension | Contract | Head 0 | Head A / B | nop / oracle | F2P | Mutants | Novelty | Docker | Tokens (in / out) | Cost | Outcome |
| ---: | :--- | :--- | :---: | :---: | :---: | :---: | :---: | ---: | :---: | ---: | ---: | :--- |
| 1 | `constraints` | `marshmallow-mapping-key-set-validator` | PASS | ✓ / ✓ | — | — | — | — | — | 43,833 / 51,648 | $0.0751 | REJECTED |
| 2 | `param_types` | `marshmallow-exact-rational-field` | PASS | ✓ / ✓ | — | — | — | — | — | 261,272 / 104,248 | $0.2035 | REJECTED |
| 3 | `lifecycle` | `marshmallow-lifecycle-hook-trace` | PASS | ✓ / ✓ | — | — | — | — | — | 315,673 / 154,402 | $0.2800 | REJECTED |
| 4 | `formatting` | `marshmallow-flatten-validation-error-records` | PASS | ✓ / ✓ | — | — | — | — | — | 125,379 / 133,062 | $0.1973 | REJECTED |
| 5 | `constraints` | `marshmallow-sorted-iterable-validator` | PASS | ✓ / ✓ | — | — | — | — | — | 130,135 / 89,015 | $0.1459 | REJECTED |
| 6 | `param_types` | `marshmallow-byte-size-field` | PASS | ✓ / ✓ | — | — | — | — | — | 261,969 / 104,387 | $0.2039 | REJECTED |
| 7 | `lifecycle` | `marshmallow-lifecycle-context-injection` | PASS | ✗ / ✓ | — | — | — | — | — | 265,571 / 138,248 | $0.2456 | REJECTED |
| 8 | `formatting` | `marshmallow-validation-error-json-pointer` | PASS | ✓ / ✓ | 0.0 / 1.0 | 6/6 | 10/10 | 0.97 | 0.0 / 1.0 | 60,921 / 52,929 | $0.0818 | ACCEPTED |

## Rejection Log

- **#1 `marshmallow-mapping-key-set-validator`**: APITimeoutError: Request timed out.
- **#2 `marshmallow-exact-rational-field`**: round 2 heads disagreed (nop=0.0, oracle=0.8333, F2P=5/6, p2p_ok=True)
- **#3 `marshmallow-lifecycle-hook-trace`**: round 2 heads disagreed (nop=0.0, oracle=0.6667, F2P=4/6, p2p_ok=True)
- **#4 `marshmallow-flatten-validation-error-records`**: round 2 heads disagreed (nop=0.0, oracle=0.6667, F2P=4/6, p2p_ok=True)
- **#5 `marshmallow-sorted-iterable-validator`**: round 2 heads disagreed (nop=0.0, oracle=0.375, F2P=3/8, p2p_ok=True)
- **#6 `marshmallow-byte-size-field`**: round 2 heads disagreed (nop=0.0, oracle=0.6667, F2P=4/6, p2p_ok=True)
- **#7 `marshmallow-lifecycle-context-injection`**: round 2: Head A failed: Block #6 (src/marshmallow/schema.py): search text not found. First non-empty search line matches near line(s): 1182. Copy exact unmodified lines (with indentation, without 'N: ' prefixes).

## Suite Composition

- **Curated baseline blueprints (marshmallow):** 0
- **Live Head 0 + Blind Dual-Head generated tasks accepted in this run:** 1
