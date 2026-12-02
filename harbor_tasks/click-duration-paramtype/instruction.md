# Feature: Human-Readable Duration ParamType

Implement `click.Duration` in `pallets/click` (`8.5.1`) to parse human-readable duration strings into `datetime.timedelta`.

## Public API Contract
1. Add `Duration(min_seconds: float | None = None, max_seconds: float | None = None)` in `src/click/types.py` (with `name = "duration"`) and export `Duration` in `src/click/__init__.py`.
2. Raise `ValueError` in `__init__` when both `min_seconds` and `max_seconds` are provided and `min_seconds > max_seconds`.
3. `convert(value, param, ctx)`:
   - Accept single or composite duration tokens using case-insensitive units `ms`, `s`, `m`, `h`, `d`, `w` with integer or decimal magnitudes and optional whitespace (e.g., `"1h30m"`, `"2d 250ms"`, `"1w"`), returning `datetime.timedelta`.
   - Pass through non-negative `datetime.timedelta` objects after bounds validation.
   - Reject empty strings, negative durations, invalid syntax, or values outside `[min_seconds, max_seconds]` via `self.fail(...)` (including `"minimum"` or `"maximum"` in bounds messages).
4. Implement `get_metavar(param, ctx)` returning `"[DURATION]"` and `to_info_dict()` including `min_seconds` and `max_seconds`.
5. Implement `shell_complete(ctx, param, incomplete)` returning a list of `click.shell_completion.CompletionItem` drawn from this exact ordered preset list: `("100ms", "5s", "30s", "1m", "5m", "15m", "1h", "6h", "1d")`. Keep a preset only if it starts with `incomplete` (case-insensitive) **and** its duration lies within `[min_seconds, max_seconds]` (inclusive; an unset bound is unbounded). Preserve preset order. For example, with `min_seconds=30, max_seconds=3600` and `incomplete="1"`, the values are `["1m", "15m", "1h"]`.
6. Preserve light import guarantees (`tests/test_imports.py`) and existing `click` behavior.

## Grading Rules
- Implement the feature in `src/click/` only. Do not add, modify, or delete anything under `tests/`, any `conftest.py`, or packaging/pytest configuration (`pyproject.toml`, `setup.cfg`, `tox.ini`, `pytest.ini`), and do not add new top-level modules under `src/`. The grader checksums these files and scores `0.0` on any change.
- The full existing `click` test suite must still pass.
