# Per-command callback exception interception

Add the public instance method `Command.on_exception` to `src/click/core.py`.

## Public API

The exact signature is `Command.on_exception(self, func: typing.Callable[[Context, Exception], Exception | None]) -> typing.Callable[[Context, Exception], Exception | None]`.

`func` is required and has no default. The method validates that it is callable, appends it to an interceptor list owned by that specific `Command` instance, and returns the identical object supplied by the caller. It is intended to work as a method decorator, although ordinary direct registration is also supported. Registering the same callable more than once creates multiple registrations, each of which may run for one failure. A non-callable registration raises `TypeError` with the exact message `error handler must be callable`.

## Invocation semantics

The interception boundary covers only an exception raised while executing the callback of the `Command` on which the interceptor was registered. The interceptor receives two positional arguments: the command's `Context` and the original `Exception` instance. It runs while the command context is still open and before context-close callbacks execute. Under normal context-managed invocation, `get_current_context()` has the same identity inside the interceptor as it had inside the failing callback.

Only exceptions derived from built-in `Exception` are intercepted. This includes `ClickException`, `UsageError`, `Abort`, and `Exit`. `KeyboardInterrupt`, `SystemExit`, and other `BaseException`-only types are not intercepted.

Interceptors run in registration order. An interceptor returning `None` means that it does not replace the failure, and the next interceptor runs. If an interceptor returns an `Exception` instance, interception stops and that returned instance is raised with the original exception as its explicit cause. If all registered interceptors return `None`, the original exception instance is re-raised unchanged. Returning `None` never suppresses the failure. Returning a non-`Exception`, non-`None` value raises `TypeError` with the exact message `error handler must return an exception or None`.

If an interceptor itself raises, that new exception propagates unchanged, remaining interceptors are skipped, and the interceptor machinery does not recursively process the new exception. A replacement exception subsequently receives Click's normal `main` handling. For example, a returned `ClickException` is rendered normally in standalone mode, while an ordinary exception retains the existing traceback behavior.

## Scope and lifecycle boundaries

A `Group` interceptor handles an exception from the group's own callback only. An exception from a child command is handled by an interceptor registered on that child command and does not trigger the group's interceptor. Conversely, a group callback failure does not trigger a child interceptor.

Interceptors do not run for argument parsing failures, help or version processing, eager parameter callbacks, shell completion, or errors raised before the command callback is entered. They also do not run when the callback returns normally. Context teardown still occurs if an interceptor raises or returns a replacement exception.

The method adds no command parameters, options, environment variables, or help text. Existing help output and `Command.to_info_dict()` remain unchanged, including their default representations.

## Grading Rules
- Implement the feature in `src/click/` only. Do not add, modify, or delete anything under `tests/`, any `conftest.py`, or packaging/pytest configuration (`pyproject.toml`, `setup.cfg`, `tox.ini`, `pytest.ini`), and do not add new top-level modules under `src/`. The grader checksums these files and scores `0.0` on any change.
- The full existing `click` test suite must still pass.
- Only files under `src/click/` may be edited. Do not modify tests, documentation, packaging files, generated files, or external dependencies. The implementation must use only the Python standard library, preserve all existing command behavior when no interceptor is registered, and implement only the API and semantics specified here.
