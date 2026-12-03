# ForgeBench Factory Run Ledger — marshmallow-code/marshmallow

Recorded 2026-12-03T14:21:00+00:00 | Repo: `marshmallow-code/marshmallow@a38b7f684204` | Headline: **4 proposed → 0 kept** (1 sealed, disqualified post-seal by repo placeholder gate) | Model: `MiniMax-M3` (`reasoning_effort=medium`) | Total est. cost: `$0.2644`

Each proposal passes through Head 0 contract gates (AST + upstream `a38b7f684204`/`dev` non-existence + dedupe + anti-leak), blind dual-head synthesis (`Head A` search/replace edit blocks blind to tests, `Head B` pytest suite blind to Head A, resample once on disagreement), local worktree gates (`harbor lint`, `nop=0.0`, `oracle=1.0`, `1192/1192` P2P SHA-256, `4-8` F2P, `>=3` AST mutants, `novelty >= 0.55`), and optional Docker `harbor run` seal.

## Proposals

| # | Dimension | Contract | Head 0 | Head A / B | nop / oracle | F2P | Mutants | Novelty | Docker | Tokens (in / out) | Cost | Outcome |
| ---: | :--- | :--- | :---: | :---: | :---: | :---: | :---: | ---: | :---: | ---: | ---: | :--- |
| 1 | `constraints` | `marshmallow-unique-by-validator` | PASS | ✓ / ✓ | — | — | — | — | — | 137,289 / 82,072 | $0.1397 | REJECTED |
| 2 | `param_types` | `—` | FAIL | — | — | — | — | — | — | 0 / 0 | $0.0000 | REJECTED |
| 3 | `lifecycle` | `marshmallow-lifecycle-hook-priority` | PASS | ✓ / ✓ | 0.0 / 1.0 | 6/6 | 12/12 | 0.92 | 0.0 / 1.0 | 104,435 / 65,136 | $0.1095 | DISQUALIFIED |
| 4 | `constraints` | `marshmallow-multiple-of-validator` | PASS | ✗ / ✗ | — | — | — | — | — | 1,044 / 12,467 | $0.0153 | REJECTED |

## Rejection Log

- **#1 `marshmallow-unique-by-validator`**: round 2 heads disagreed (nop=0.0, oracle=0.6667, F2P=4/6, p2p_ok=True)
- **#2 `param_types`**: Head 0 contract gate: APITimeoutError: Request timed out.
- **#3 `marshmallow-lifecycle-hook-priority`**: post-seal repo placeholder gate: generated `tests/test_feature.py` used an example Email test address matching the repo's placeholder ban (`scripts/verify.sh`); disqualified rather than hand-edited.
- **#4 `marshmallow-multiple-of-validator`**: APITimeoutError: Request timed out.

## Suite Composition

- **Curated baseline blueprints (marshmallow):** 0
- **Live Head 0 + Blind Dual-Head generated tasks accepted in this run:** 0 (after placeholder-gate disqualification)
