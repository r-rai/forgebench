# Feature: CliRunner JSON Invocation & Execution Transcript Helpers

Extend `click.testing.Result` and `click.testing.CliRunner` in `pallets/click` (`8.5.1`) with structured output inspection and invocation transcript tracking.

## Public API Contract
1. On `click.testing.Result` in `src/click/testing.py`:
   - Add `stdout_lines` and `stderr_lines` properties returning `self.stdout.splitlines()` and `self.stderr.splitlines()`.
   - Add `json(self)` parsing `self.stdout` as JSON (lazily importing `json` inside the method). If `self.stdout` is empty or whitespace-only, raise `ValueError` with exactly `"Cannot parse JSON from empty stdout."`; invalid JSON raises `ValueError` (a `json.JSONDecodeError` is acceptable).
   - Add `assert_ok(self)` returning `self` when `self.exit_code == 0`; otherwise raise `AssertionError` whose message starts with `f"Expected exit code 0, got {self.exit_code}."` followed by the captured `self.output`.
2. On `click.testing.CliRunner` in `src/click/testing.py`:
   - Initialize `self.history: list[dict[str, Any]] = []` in `__init__`. At the end of every `invoke()` call (after the command has run and `exit_code` is final), append `{"prog_name": ..., "args": ..., "exit_code": ...}` where `prog_name` is the **resolved** program name `invoke()` actually used (the `prog_name` keyword if given, else `self.get_default_prog_name(cli)`, e.g. the command's name) and `args` is a `list[str]` of the **resolved** arguments (a string `args` is `shlex.split` the same way `invoke()` already does, so `"--help"` is recorded as `["--help"]`; `None` is recorded as `[]`).
   - Add `invoke_json(self, cli, args=None, **extra)` invoking `cli`, calling `.assert_ok()`, and returning `.json()`.
   - Add `clear_history(self)` clearing `self.history`.

## Grading Rules
- Implement the feature in `src/click/` only. Do not add, modify, or delete anything under `tests/`, any `conftest.py`, or packaging/pytest configuration (`pyproject.toml`, `setup.cfg`, `tox.ini`, `pytest.ini`), and do not add new top-level modules under `src/`. The grader checksums these files and scores `0.0` on any change.
- The full existing `click` test suite must still pass.
