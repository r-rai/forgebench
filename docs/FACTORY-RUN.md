# ForgeBench Factory Run Ledger

Recorded 2026-12-02T20:37:09+00:00 | Headline: **5 proposed → 2 accepted** | Model: `MiniMax-M3` (`reasoning_effort=medium`) | Total est. cost: `$0.8392`

Each proposal passes through Head 0 contract gates (AST + upstream `BASE_COMMIT`/`main` non-existence + dedupe + anti-leak), blind dual-head synthesis (`Head A` search/replace edit blocks blind to tests, `Head B` pytest suite blind to Head A, resample once on disagreement), local worktree gates (`harbor lint`, `nop=0.0`, `oracle=1.0`, `2434/2434` P2P SHA-256, `4-8` F2P, `>=3` AST mutants, `novelty >= 0.55`), and optional Docker `harbor run` seal.

## Proposals

| # | Dimension | Contract | Head 0 | Head A / B | nop / oracle | F2P | Mutants | Novelty | Docker | Tokens (in / out) | Cost | Outcome |
| ---: | :--- | :--- | :---: | :---: | :---: | :---: | :---: | ---: | :---: | ---: | ---: | :--- |
| 1 | `constraints` | `click-active-source-parameter-requirements` | PASS | ✓ / ✓ | — | — | — | — | — | 513,184 / 117,184 | $0.2946 | REJECTED |
| 2 | `param_types` | `click-enum-param-type` | PASS | ✗ / ✓ | — | — | — | — | — | 171,050 / 69,357 | $0.1345 | REJECTED |
| 3 | `formatting` | `click-helpformatter-configurable-bullets` | PASS | ✓ / ✓ | — | — | — | — | — | 116,378 / 90,687 | $0.1437 | REJECTED |
| 4 | `lifecycle` | `click-command-exception-interceptor` | PASS | ✓ / ✓ | 0.0 / 1.0 | 6/6 | 11/12 | 0.74 | 0.0 / 1.0 | 222,338 / 51,670 | $0.1287 | ACCEPTED |
| 5 | `testing` | `click-testing-env-mutation-capture` | PASS | ✓ / ✓ | 0.0 / 1.0 | 6/6 | 12/12 | 0.71 | 0.0 / 1.0 | 111,230 / 86,907 | $0.1377 | ACCEPTED |

## Rejection Log

- **#1 `click-active-source-parameter-requirements`**: round 2: Head A failed: Block #2 (src/click/core.py): search text not found. First non-empty search line matches near line(s): 1321. Copy exact unmodified lines (with indentation, without 'N: ' prefixes).
- **#2 `click-enum-param-type`**: round 1: Head A failed: Block #1 (src/click/types.py): search text not found. First non-empty search line matches near line(s): 45. Copy exact unmodified lines (with indentation, without 'N: ' prefixes).
- **#3 `click-helpformatter-configurable-bullets`**: round 2 heads disagreed (nop=0.0, oracle=0.6667, F2P=4/6, p2p_ok=True)

## Suite Composition

- **Curated baseline blueprints:** 5 (`harbor_tasks/` original 5 click tasks)
- **Live Head 0 + Blind Dual-Head generated tasks accepted in this run:** 2
