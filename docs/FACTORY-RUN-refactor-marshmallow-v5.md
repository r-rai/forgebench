# ForgeBench Factory Run Ledger — marshmallow-code/marshmallow

Recorded 2026-12-04T09:24:45+00:00 | Repo: `marshmallow-code/marshmallow@a38b7f684204` | Headline: **1 proposed → 0 accepted** | Model: `MiniMax-M3` (`reasoning_effort=medium`) | Total est. cost: `$0.1171`

Each proposal passes through Head 0 contract gates (AST + upstream `a38b7f684204`/`dev` non-existence + dedupe + anti-leak), blind dual-head synthesis (`Head A` search/replace edit blocks blind to tests, `Head B` pytest suite blind to Head A, resample once on disagreement), local worktree gates (`harbor lint`, `nop=0.0`, `oracle=1.0`, `1192/1192` P2P SHA-256, `4-8` F2P, `>=3` AST mutants, `novelty >= 0.55`), and optional Docker `harbor run` seal.

## Proposals

| # | Dimension | Contract | Head 0 | Head A / B | nop / oracle | F2P | Mutants | Novelty | Docker | Tokens (in / out) | Cost | Outcome |
| ---: | :--- | :--- | :---: | :---: | :---: | :---: | :---: | ---: | :---: | ---: | ---: | :--- |
| 1 | `constraints` | `marshmallow-refactor-extract-url-hostname-pattern` | PASS | ✓ / ✓ | — | — | — | — | — | 122,709 / 66,926 | $0.1171 | REJECTED |

## Rejection Log

- **#1 `marshmallow-refactor-extract-url-hostname-pattern`**: round 2 heads disagreed (nop=0.0, oracle=0.75, F2P=3/4, p2p_ok=True)

## Suite Composition

- **Curated baseline blueprints (marshmallow):** 0
- **Live Head 0 + Blind Dual-Head generated tasks accepted in this run:** 0
