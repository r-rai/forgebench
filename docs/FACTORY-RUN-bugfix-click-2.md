# ForgeBench Factory Run Ledger — pallets/click

Recorded 2026-12-04T05:39:48+00:00 | Repo: `pallets/click@cf19179e8e2f` | Headline: **3 proposed → 1 accepted** | Model: `MiniMax-M3` (`reasoning_effort=medium`) | Total est. cost: `$0.1368`

Each proposal passes through Head 0 contract gates (AST + upstream `cf19179e8e2f`/`main` non-existence + dedupe + anti-leak), blind dual-head synthesis (`Head A` search/replace edit blocks blind to tests, `Head B` pytest suite blind to Head A, resample once on disagreement), local worktree gates (`harbor lint`, `nop=0.0`, `oracle=1.0`, `2434/2434` P2P SHA-256, `4-8` F2P, `>=3` AST mutants, `novelty >= 0.55`), and optional Docker `harbor run` seal.

## Proposals

| # | Dimension | Contract | Head 0 | Head A / B | nop / oracle | F2P | Mutants | Novelty | Docker | Tokens (in / out) | Cost | Outcome |
| ---: | :--- | :--- | :---: | :---: | :---: | :---: | :---: | ---: | :---: | ---: | ---: | :--- |
| 1 | `constraints` | `—` | FAIL | — | — | — | — | — | — | 6,096 / 19,943 | $0.0258 | REJECTED |
| 2 | `param_types` | `click-string-fails-to-decode-bytes-with` | PASS | ✓ / ✓ | 0.0 / 1.0 | 2/2 | 0/0 | 1.00 | 0.0 / 1.0 | 60,020 / 25,471 | $0.0676 | ACCEPTED |
| 3 | `formatting` | `click-paragraph-wrap-indentation` | PASS | ✓ / ✓ | 0.0 / 1.0 | 3/3 | 0/0 | 1.00 | 0.0 / 1.0 | 17,622 / 27,721 | $0.0435 | REJECTED |

## Rejection Log

- **#1 `constraints`**: Head R leak/template gate: Bug report leaks diff-only identifiers: pass
- **#3 `click-paragraph-wrap-indentation`**: Judge/Policy P15: revise (grounding_cap_revise)

## Suite Composition

- **Curated baseline blueprints (click):** 5
- **Live Head 0 + Blind Dual-Head generated tasks accepted in this run:** 1

## Journey Lines

```
item=prop-02 route=bugfix(1.00) probe=n/a gates=pass judge=accept rule=P7 rounds=1 cost=$0.07 time=456s
item=prop-03 route=bugfix(1.00) probe=n/a gates=fail judge=accept rule=P15 rounds=2 cost=$0.04 time=453s
```
