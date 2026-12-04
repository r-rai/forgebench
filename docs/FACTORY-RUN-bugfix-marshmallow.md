# ForgeBench Factory Run Ledger — marshmallow-code/marshmallow

Recorded 2026-12-04T03:59:40+00:00 | Repo: `marshmallow-code/marshmallow@a38b7f684204` | Headline: **3 proposed → 0 accepted** | Model: `MiniMax-M3` (`reasoning_effort=medium`) | Total est. cost: `$0.1654`

Each proposal passes through Head 0 contract gates (AST + upstream `a38b7f684204`/`dev` non-existence + dedupe + anti-leak), blind dual-head synthesis (`Head A` search/replace edit blocks blind to tests, `Head B` pytest suite blind to Head A, resample once on disagreement), local worktree gates (`harbor lint`, `nop=0.0`, `oracle=1.0`, `1192/1192` P2P SHA-256, `4-8` F2P, `>=3` AST mutants, `novelty >= 0.55`), and optional Docker `harbor run` seal.

## Proposals

| # | Dimension | Contract | Head 0 | Head A / B | nop / oracle | F2P | Mutants | Novelty | Docker | Tokens (in / out) | Cost | Outcome |
| ---: | :--- | :--- | :---: | :---: | :---: | :---: | :---: | ---: | :---: | ---: | ---: | :--- |
| 1 | `constraints` | `marshmallow-url-validator-string-subclass` | PASS | ✓ / ✓ | 0.0 / 1.0 | 3/3 | 0/0 | 1.00 | 0.0 / 1.0 | 30,587 / 13,465 | $0.0356 | REJECTED |
| 2 | `param_types` | `marshmallow-decimal-places-rounding` | PASS | ✓ / ✓ | 0.0 / 1.0 | 6/6 | 0/0 | 1.00 | 0.0 / 1.0 | 87,036 / 22,422 | $0.0815 | REJECTED |
| 3 | `lifecycle` | `marshmallow-meta-register-false-schemas-are-incorrectly` | PASS | ✓ / ✓ | 0.0 / 1.0 | 2/2 | 0/0 | 1.00 | 0.0 / 1.0 | 52,698 / 12,536 | $0.0483 | REJECTED |

## Rejection Log

- **#1 `marshmallow-url-validator-string-subclass`**: probe_bugfix_leaks failed: FAIL  marshmallow-url-validator-string-subclass -> removed base.patch line still present in /app
Traceback (most recent call last):
  File "<stdin>", line 1, in <module>
NameError: name 'value' is not defined. Did you mean: 'False'?
- **#2 `marshmallow-decimal-places-rounding`**: probe_bugfix_leaks failed: FAIL  marshmallow-decimal-places-rounding -> removed base.patch line still present in /app
Traceback (most recent call last):
  File "<stdin>", line 1, in <module>
NameError: name 'places' is not defined
- **#3 `marshmallow-meta-register-false-schemas-are-incorrectly`**: probe_bugfix_leaks failed: FAIL  marshmallow-meta-register-false-schemas-are-incorrectly -> removed base.patch line still present in /app
  File "<stdin>", line 1
    if name and cls.opts.register:
IndentationError: expected an indented block after 'if' statement on line 1

## Suite Composition

- **Curated baseline blueprints (marshmallow):** 0
- **Live Head 0 + Blind Dual-Head generated tasks accepted in this run:** 0

## Journey Lines

```
item=prop-01 route=bugfix(1.00) probe=n/a gates=fail judge=skip rule=P1 rounds=1 cost=$0.04 time=285s
item=prop-02 route=bugfix(1.00) probe=n/a gates=fail judge=skip rule=P1 rounds=1 cost=$0.08 time=390s
item=prop-03 route=bugfix(1.00) probe=n/a gates=fail judge=skip rule=P1 rounds=1 cost=$0.05 time=269s
```
