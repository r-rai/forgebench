# ForgeBench Factory Run Ledger — marshmallow-code/marshmallow

Recorded 2026-12-03T23:51:28+00:00 | Repo: `marshmallow-code/marshmallow@a38b7f684204` | Headline: **3 proposed → 0 accepted** | Model: `MiniMax-M3` (`reasoning_effort=medium`) | Total est. cost: `$0.4249`

Each proposal passes through Head 0 contract gates (AST + upstream `a38b7f684204`/`dev` non-existence + dedupe + anti-leak), blind dual-head synthesis (`Head A` search/replace edit blocks blind to tests, `Head B` pytest suite blind to Head A, resample once on disagreement), local worktree gates (`harbor lint`, `nop=0.0`, `oracle=1.0`, `1192/1192` P2P SHA-256, `4-8` F2P, `>=3` AST mutants, `novelty >= 0.55`), and optional Docker `harbor run` seal.

## Proposals

| # | Dimension | Contract | Head 0 | Head A / B | nop / oracle | F2P | Mutants | Novelty | Docker | Tokens (in / out) | Cost | Outcome |
| ---: | :--- | :--- | :---: | :---: | :---: | :---: | :---: | ---: | :---: | ---: | ---: | :--- |
| 1 | `constraints` | `marshmallow-numeric-invariant-validators` | PASS | ✓ / ✓ | 0.0 / 1.0 | 8/8 | 10/12 | 0.59 | 0.0 / 1.0 | 144,767 / 91,698 | $0.1854 | REJECTED |
| 2 | `param_types` | `marshmallow-fraction-field` | PASS | ✗ / ✗ | — | — | — | — | — | 1,348 / 12,641 | $0.0156 | REJECTED |
| 3 | `lifecycle` | `marshmallow-lifecycle-completion-observers` | PASS | ✓ / ✓ | — | — | — | — | — | 250,420 / 124,008 | $0.2239 | REJECTED |

## Rejection Log

- **#1 `marshmallow-numeric-invariant-validators`**: Judge/Policy P13: panel (revision_loop)
- **#2 `marshmallow-fraction-field`**: APITimeoutError: Request timed out.
- **#3 `marshmallow-lifecycle-completion-observers`**: round 2: Head A failed: No search/replace edit blocks found. Emit 'FILE: <path>' followed by <<<<<<< SEARCH / ======= / >>>>>>> REPLACE blocks.

## Suite Composition

- **Curated baseline blueprints (marshmallow):** 0
- **Live Head 0 + Blind Dual-Head generated tasks accepted in this run:** 0

## Journey Lines

```
item=prop-01 route=feature(1.00) probe=n/a gates=fail judge=revise rule=P13 rounds=2 cost=$0.19 time=816s
```
