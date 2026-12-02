# Feature: Human-Readable Duration ParamType

Implement `click.Duration` in `pallets/click` (`8.5.1`) to parse human-readable duration strings into `datetime.timedelta`.

## Public API Contract
1. Add `Duration(min_seconds: float | None = None, max_seconds: float | None = None)` in `src/click/types.py` (with `name = "duration"`) and export `Duration` in `src/click/__init__.py`.
2. Raise `ValueError` in `__init__` when both `min_seconds` and `max_seconds` are provided and `min_seconds > max_seconds`.
3. `convert(value, param, ctx)`:
   - Accept single or composite duration tokens using case-insensitive units `ms`, `s`, `m`, `h`, `d`, `w` with integer or decimal magnitudes and optional whitespace (e.g., `"1h30m"`, `"2d 250ms"`, `"1w"`), returning `datetime.timedelta`.
   - Pass through non-negative `datetime.timedelta` objects after bounds validation.
   - Reject empty strings, negative durations, invalid syntax, or values outside `[min_seconds, max_seconds]` via `self.fail(...)` (including `"minimum"` or `"maximum"` in bounds messages).
4. Implement `get_metavar()` returning `"[DURATION]"`, `to_info_dict()` including `min_seconds` and `max_seconds`, and `shell_complete()` returning `CompletionItem` suggestions from the ordered presets `("100ms", "5s", "30s", "1m", "5m", "15m", "1h", "6h", "1d")` filtered by case-insensitive `incomplete` prefix and configured `[min_seconds, max_seconds]` bounds (preserving preset order).
5. Preserve light import guarantees (`tests/test_imports.py`) and existing `click` behavior.
