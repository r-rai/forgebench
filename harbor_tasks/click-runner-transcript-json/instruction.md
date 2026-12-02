# Feature: CliRunner JSON Invocation & Execution Transcript Helpers

Extend `click.testing.Result` and `click.testing.CliRunner` in `pallets/click` (`8.5.1`) with structured output inspection and invocation transcript tracking.

## Public API Contract
1. On `click.testing.Result` in `src/click/testing.py`:
   - Add `stdout_lines` and `stderr_lines` properties returning `self.stdout.splitlines()` and `self.stderr.splitlines()`.
   - Add `json(self)` parsing `self.stdout` as JSON (lazily importing `json`); raise `ValueError` if stdout is empty or invalid JSON (including `"empty stdout"` in the message when stdout is empty or whitespace-only).
   - Add `assert_ok(self)` raising `AssertionError` with message including `"Expected exit code 0, got {self.exit_code}"` and captured output context when `self.exit_code != 0`, and returning `self` otherwise.
2. On `click.testing.CliRunner` in `src/click/testing.py`:
   - Initialize `self.history: list[dict[str, Any]] = []` in `__init__` and append `{"prog_name": prog_name, "args": list(args or ()), "exit_code": exit_code}` on every `invoke()` call.
   - Add `invoke_json(self, cli, args=None, **extra)` invoking `cli`, calling `.assert_ok()`, and returning `.json()`.
   - Add `clear_history(self)` clearing `self.history`.
