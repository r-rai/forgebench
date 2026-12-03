# ForgeBench Factory Run Ledger — marshmallow-code/marshmallow

Recorded 2026-12-03T15:20:38+00:00 | Repo: `marshmallow-code/marshmallow@a38b7f684204` | Headline: **4 proposed → 1 accepted** | Model: `MiniMax-M3` (`reasoning_effort=medium`) | Total est. cost: `$0.5507`

Each proposal passes through Head 0 contract gates (AST + upstream `a38b7f684204`/`dev` non-existence + dedupe + anti-leak), blind dual-head synthesis (`Head A` search/replace edit blocks blind to tests, `Head B` pytest suite blind to Head A, resample once on disagreement), local worktree gates (`harbor lint`, `nop=0.0`, `oracle=1.0`, `1192/1192` P2P SHA-256, `4-8` F2P, `>=3` AST mutants, `novelty >= 0.55`), and optional Docker `harbor run` seal.

## Proposals

| # | Dimension | Contract | Head 0 | Head A / B | nop / oracle | F2P | Mutants | Novelty | Docker | Tokens (in / out) | Cost | Outcome |
| ---: | :--- | :--- | :---: | :---: | :---: | :---: | :---: | ---: | :---: | ---: | ---: | :--- |
| 1 | `constraints` | `marshmallow-exact-type-validator` | PASS | ✓ / ✓ | 0.0 / 1.0 | 6/6 | 12/12 | 0.97 | 0.0 / 1.0 | 43,684 / 38,951 | $0.0598 | ACCEPTED |
| 2 | `param_types` | `marshmallow-byte-size-field` | PASS | ✓ / ✓ | — | — | — | — | — | 261,071 / 105,068 | $0.2044 | REJECTED |
| 3 | `lifecycle` | `marshmallow-unified-lifecycle-observer` | PASS | ✗ / ✓ | — | — | — | — | — | 292,047 / 150,225 | $0.2679 | REJECTED |
| 4 | `constraints` | `marshmallow-multiple-of-validator` | PASS | ✗ / ✗ | — | — | — | — | — | 1,203 / 15,157 | $0.0185 | REJECTED |

## Rejection Log

- **#2 `marshmallow-byte-size-field`**: round 2 heads disagreed (nop=0.0, oracle=0.6667, F2P=4/6, p2p_ok=True)
- **#3 `marshmallow-unified-lifecycle-observer`**: round 2: Head A failed: Block #6 (src/marshmallow/schema.py): search text not found. First non-empty search line matches near line(s): 213. Copy exact unmodified lines (with indentation, without 'N: ' prefixes).
- **#4 `marshmallow-multiple-of-validator`**: APITimeoutError: Request timed out.

## Suite Composition

- **Curated baseline blueprints (marshmallow):** 0
- **Live Head 0 + Blind Dual-Head generated tasks accepted in this run:** 1
