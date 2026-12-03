# RFC 6901 Validation Error Path Formatting

## Scope and public API

Add exactly one new public function, `format_validation_error_path`, to `src/marshmallow/error_store.py`, and re-export that same function from `src/marshmallow/__init__.py` so both `from marshmallow import format_validation_error_path` and `marshmallow.format_validation_error_path` work.

The canonical public signature is `format_validation_error_path(path: Iterable[str | int]) -> str`. The `path` argument is required and has no default. It accepts an ordered iterable of path components and returns a new `str` containing an RFC 6901 JSON Pointer. The defining-module spelling `marshmallow.error_store.format_validation_error_path` must also be available and must be the same function object as the top-level export.

## Input rules

The iterable is consumed exactly once, in iteration order. Generators and other one-shot iterables are accepted. A `str` or `bytes` object supplied as the entire `path` is rejected rather than being interpreted as an iterable of characters or integers. Every yielded component must be a string or an integer. Subclasses of those types are accepted. `bool` is explicitly rejected even though it is an `int` subclass. Arbitrarily large non-negative integers are accepted.

If iteration of the supplied iterable raises an exception, that exception propagates unchanged; the function must not wrap it. No argument or component is mutated.

## Pointer format

The result is a JSON Pointer only, without a URI-fragment `#` prefix. An empty iterable represents the document root and returns the empty string. Every component contributes one slash-prefixed token. String tokens are escaped by replacing every `~` with `~0` and then every `/` with `~1`; all other characters, including spaces, Unicode characters, dots, and plus signs, remain unchanged. Integer tokens use canonical base-10 notation without a sign or leading zeroes.

An empty string component is a valid empty token. Consequently, `()` returns `''`, `('email',)` returns `/email`, `('users', 0, 'email')` returns `/users/0/email`, `('a/b', '~x', '')` returns `/a~1b/~0x/`, and `('.', '..')` returns `/./..`. The tokens `.` and `..` have no special meaning in JSON Pointer and are not normalized. A negative integer is invalid, but the string `'-1'` is valid and produces `/-1`.

The function performs no percent-encoding, URL encoding, dot-path conversion, JSONPath conversion, or Unicode normalization. The returned string always uses the `/` token separator.

## Errors and interactions

A non-iterable `path`, or a `path` that is itself `str` or `bytes`, raises `TypeError` with the exact message `validation error path must be an iterable of components, not a scalar`. An unsupported component, including `bool`, raises `TypeError` with the exact message `validation error path components must be str or int`. A negative integer component raises `ValueError` with the exact message `validation error path integer components must be non-negative`.

This is a plain module-level function, not a decorator. No decorator may alter its signature, arguments, return value, or exceptions. `inspect.signature` must expose one required parameter named `path` and a `str` return annotation. `help(marshmallow.format_validation_error_path)` must identify the function as RFC 6901 JSON Pointer formatting and document the required `path` parameter. Inspecting or displaying help must have no error-store side effects.

## Compatibility and non-goals

Do not change `ValidationError`, `ErrorStore`, `merge_errors`, existing validation-error message shapes, or their public defaults. The function does not automatically inspect or traverse `ValidationError.messages` or an `ErrorStore`, and it does not flatten, merge, nest, or group errors. It only formats an explicitly supplied path.

## Grading Rules
- Implement the feature in `src/marshmallow/` only. Do not add, modify, or delete anything under `tests/`, any `conftest.py`, or packaging/pytest configuration (`pyproject.toml`, `setup.cfg`, `tox.ini`, `pytest.ini`), and do not add new top-level modules under `src/`. The grader checksums these files and scores `0.0` on any change.
- The full existing `marshmallow` test suite must still pass.
- Only modify files under `src/marshmallow/`; for this feature, changes should be limited to `src/marshmallow/error_store.py` and `src/marshmallow/__init__.py`.
- Do not modify or add tests, documentation, packaging metadata, CI configuration, or files outside `src/marshmallow/`.
- Preserve every existing public API, default, exception, and error-message behavior.
