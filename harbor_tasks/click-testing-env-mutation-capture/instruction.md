# CLI Runner Environment Mutation Capture

## Motivation
Commands under test frequently mutate `os.environ` (exporting a credential, extending `PATH`, ...). `CliRunner.invoke()` restores the runner-managed environment afterwards and offers no way to observe what the command itself changed. This feature adds a public, standard-library-only way to inspect those mutations.

## New public symbols (all in `src/click/testing.py`, i.e. `click.testing`)

### 1. `EnvChange`
- `EnvChange` is a frozen dataclass (`dataclasses.dataclass(frozen=True)`) with exactly three positional-or-keyword fields, in this order, and no defaults:
  - `name: str` - environment variable name, exactly as stored in `os.environ`.
  - `before: str | None` - value observed before the command body ran; `None` means the variable did not exist.
  - `after: str | None` - value observed after the command body finished; `None` means the variable no longer exists.
- Generated `__eq__` compares only those three fields; `__hash__` is generated, so instances are hashable.
- Instances are immutable: assigning to any attribute raises `dataclasses.FrozenInstanceError` (a subclass of `AttributeError`) whose message contains `cannot assign to field`.
- `EnvChange.kind` is a read-only property returning `str`:
  - `"added"` - `before is None` and `after is not None`
  - `"removed"` - `before is not None` and `after is None`
  - `"changed"` - both are not `None` and the values differ
  - `"unchanged"` - both are `None`, or both are not `None` and equal

### 2. `diff_environment`
- Exact signature: `diff_environment(before: Mapping[str, str], after: Mapping[str, str]) -> tuple[EnvChange, ...]`. Two required positional-or-keyword parameters, no defaults, no keyword-only parameters.
- Returns a tuple of `EnvChange` describing the difference from `before` to `after`:
  - key only in `after` -> `EnvChange(key, None, after[key])` (kind `"added"`)
  - key only in `before` -> `EnvChange(key, before[key], None)` (kind `"removed"`)
  - key in both with different values -> `EnvChange(key, before[key], after[key])` (kind `"changed"`)
  - key in both with equal values -> not reported
- The tuple is ordered by `name` ascending, using Python's default (case-sensitive) string ordering.
- Returns `()` when the two mappings are equivalent.
- Errors: if either argument is not a `collections.abc.Mapping`, raise `TypeError` whose message contains `diff_environment() requires mappings of environment variables`; if any key or value is not a `str`, raise `TypeError` whose message contains `environment variable names and values must be strings`.

### 3. `Result.env_changes`
- `Result` exposes a new read-only attribute/property `env_changes` of type `tuple[EnvChange, ...]`. It is always a tuple, never `None`.
- It is populated by `CliRunner.invoke()` only; a `Result` created outside `CliRunner.invoke()` has `env_changes == ()`.
- The tuple contains exactly the environment mutations performed by the command body during that invocation, sorted by `name` ascending (same rule as `diff_environment`).
- Overrides supplied through `CliRunner(env=...)` or `CliRunner.invoke(..., env=...)` are NOT reported: the baseline snapshot is taken after those overrides are applied, so only changes made by the command itself appear.
- Captured entry semantics:
  - variable created by the command -> `EnvChange(name, None, value)`, kind `"added"`
  - variable deleted by the command (`os.environ.pop` / `del os.environ[...]`) -> `EnvChange(name, old_value, None)`, kind `"removed"`
  - variable whose value changed -> kind `"changed"`
  - assigning the same value again -> not reported
  - popping a variable that does not exist -> not reported
  - an empty string is a value, not absence: `EnvChange("X", None, "")` is `"added"` and `EnvChange("X", "", None)` is `"removed"`
- If the command raises and `catch_exceptions=False`, `invoke()` re-raises and no `Result` is produced; captured data is discarded.
- If the command raises and the exception is caught, the `Result` still reports the mutations performed before the exception.
- Successive invocations never share data: each `Result.env_changes` describes only its own invocation.
- The data may be attached to `Result` through a new trailing keyword-only parameter `env_changes: Sequence[EnvChange] = ()` on `Result.__init__` (the default must keep `()` and existing positional call sites must keep working), or an equivalent private mechanism.

## Behaviour that must not change
- `CliRunner.invoke`, `CliRunner.isolation`, `CliRunner.make_env`, `make_input_stream` and all existing `Result` attributes (`output`, `stdout`, `stderr`, `exit_code`, `exception`, and any others) keep their current signatures and semantics.
- No decorator, option, argument, group, command, prompt or help-formatter behaviour changes; `--help` output stays byte-for-byte identical.
- `EnvChange`, `diff_environment` and `Result.env_changes` are NOT exported from the top-level `click` namespace; `src/click/__init__.py` stays unchanged. They are reachable only as `click.testing.<name>`.
- Standard library only (`dataclasses`, `collections.abc`, `os`); no new dependencies.

## Grading Rules
- Implement the feature in `src/click/` only. Do not add, modify, or delete anything under `tests/`, any `conftest.py`, or packaging/pytest configuration (`pyproject.toml`, `setup.cfg`, `tox.ini`, `pytest.ini`), and do not add new top-level modules under `src/`. The grader checksums these files and scores `0.0` on any change.
- The full existing `click` test suite must still pass.
- Only files under `src/click/` may be created or modified; in practice this means `src/click/testing.py` only. Do not add or edit files under `tests/`, `docs/`, `examples/`, or any repository-root configuration file.
- Existing click behaviour and existing tests must keep passing unchanged; the feature must be strictly additive.
- Implementations must match the names, signatures, defaults, ordering, error types and message substrings specified above; no extra public symbols are required.
- The implementation must be pure standard-library Python and roughly 40-120 lines of new code in `src/click/testing.py`.
