## Context

Extend the existing click.testing.Result class with post-invocation, channel-specific output assertions. The test harness already captures stdout and stderr as strings, but callers must otherwise compare those properties manually. These helpers use only the Python standard library and do not change invocation, output decoding, or captured result data. The feature introduces no command or option decorator and has no help-rendering interaction. Calling either helper neither invokes a command nor mutates the result's exit code, exception, return value, stdout, stderr, or combined output.

## User story

As a test author, I want to state exact or contains expectations for either captured channel so that a failed CLI contract identifies the channel, expected text, and actual text without custom comparison code.

## Acceptance criteria

1. Result.assert_output compares each supplied expectation for full, case-sensitive equality with the corresponding Result.stdout or Result.stderr value and returns None when all selected comparisons pass.
2. Result.assert_output_contains compares each supplied expectation as a case-sensitive substring of the corresponding Result.stdout or Result.stderr value and returns None when all selected comparisons pass; an empty expected substring always succeeds.
3. Passing None for one expectation skips only that channel, while passing None for both raises ValueError with the exact message "at least one expected output stream is required".
4. A non-string stdout expectation raises TypeError with the exact message "expected_stdout must be a str or None"; a non-string stderr expectation raises TypeError with the exact message "expected_stderr must be a str or None". String subclasses are accepted.
5. An exact-match failure raises AssertionError. Its stdout message is "stdout output mismatch: expected {expected_stdout!r}, got {actual_stdout!r}"; its stderr message is "stderr output mismatch: expected {expected_stderr!r}, got {actual_stderr!r}". The braces denote Python repr formatting, with actual values taken from Result.stdout and Result.stderr.
6. A containment failure raises AssertionError. Its stdout message is "stdout output does not contain {expected_stdout!r}: got {actual_stdout!r}"; its stderr message is "stderr output does not contain {expected_stderr!r}: got {actual_stderr!r}". The braces again denote Python repr formatting.

Both methods follow this order: validate expected_stdout's type, validate expected_stderr's type, require at least one non-None expectation, compare stdout, then compare stderr. Consequently, a stdout failure prevents evaluation of stderr. Comparisons use the current public Result.stdout and Result.stderr string values without additional newline conversion, whitespace stripping, case folding, or use of combined Result.output. An empty expectation is an ordinary string: exact mode matches only an empty channel, while contains mode always succeeds.

## Interface

```python
Result.assert_output(self, expected_stdout: str | None = None, expected_stderr: str | None = None) -> None
Result.assert_output_contains(self, expected_stdout: str | None = None, expected_stderr: str | None = None) -> None
```

## Out of scope

The helpers do not alter CliRunner.invoke, isolation, environment handling, command execution, decorators, or help output. They do not provide regex, fuzzy, ordered-line, JSON, transcript, environment-diff, exception, or exit-code assertions. They do not add a top-level click export.

## Grading Rules
- Implement the feature in `src/click/` only. Do not add, modify, or delete anything under `tests/`, any `conftest.py`, or packaging/pytest configuration (`pyproject.toml`, `setup.cfg`, `tox.ini`, `pytest.ini`), and do not add new top-level modules under `src/`. The grader checksums these files and scores `0.0` on any change.
- The full existing `click` test suite must still pass.
- Verification must exercise real Result objects produced by CliRunner invocations and observe successful and failing exact and containment checks on each channel. Checks must cover omitted channels, empty strings, invalid argument types, validation and comparison precedence, exact exception types, and complete message text. Success calls must return None and leave all existing Result behavior unchanged.
