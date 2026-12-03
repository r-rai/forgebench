# ExactType validator

## Purpose

Add `marshmallow.validate.ExactType`, a public `Validator` subclass that checks an exact runtime type after field deserialization or during manual/schema validation. It is intended for invariants that require an exact class rather than an instance of a subclass.

## Public API

- Define `ExactType.__init__(self, expected: type | tuple[type, ...], *, error: str | None = None) -> None`.
- The public constructor call is `ExactType(expected, *, error=None)`; `error` is keyword-only and defaults to `None`.
- `expected` accepts either one class or a nonempty tuple of classes. Repeated tuple entries are ignored after their first occurrence, while the order of distinct entries is retained.
- Define `ExactType.__call__(self, value: Any) -> Any`. It returns the original value object unchanged on success.
- Matching uses exact runtime identity: `type(value)` must be one of the configured classes. It must not use `isinstance`, so subclasses do not match. For example, `bool` does not satisfy an expectation of `int`, and a `str` subclass does not satisfy an expectation of `str`.
- Expose the class from `marshmallow.validate`. Do not add a top-level `marshmallow.ExactType` export.

## Failure messages

A type-label function renders a class as its `__qualname__` when its module is `builtins`, and otherwise as `<module>.<qualname>`. Thus built-ins render as `str`, `int`, `bool`, and `NoneType`, while other classes include their module.

The expected label is the single type label when there is one distinct expected type. With multiple distinct expected types, it is their labels in configured order, comma-space separated and enclosed in parentheses. The actual label always describes `type(value)` using the same rules.

The default detail is exactly `Invalid type: expected <expected-label>, got <actual-label>.`. A non-`None` `error` replaces only the detail text verbatim; no interpolation or formatting is performed on it. An empty custom error string is valid and produces an empty detail list.

Every mismatch raises `marshmallow.ValidationError` whose `.messages` value is exactly `{"type": [detail]}`. The validator does not assign a field name itself; normal Marshmallow field-name or schema-level wrapping applies when the validator is used through the framework.

## Configuration errors

Validate configuration before constructing the validator. A non-class, non-tuple `expected` raises `TypeError` with message `expected must be a type or a tuple of types`. An empty tuple raises `ValueError` with message `expected must contain at least one type`. A tuple containing a non-class raises `TypeError` with message `expected tuple entries must be types`. After `expected` is validated, a non-string, non-`None` `error` raises `TypeError` with message `error must be a string or None`.

## Field and schema integration

`ExactType` follows the normal callable validator protocol and may be supplied through a field's `validate` argument. It observes the value after that field's normal deserialization, does not coerce values, and does not alter the field's built-in type behavior. Missing-value and required handling remain exactly as provided by Marshmallow; this validator does not make a field required.

The class may also be called from a `@validates` or `@validates_schema` handler. It does not register a schema decorator, does not create schema-level methods, and does not modify field help metadata or generated schema documentation.

## Grading Rules
- Implement the feature in `src/marshmallow/` only. Do not add, modify, or delete anything under `tests/`, any `conftest.py`, or packaging/pytest configuration (`pyproject.toml`, `setup.cfg`, `tox.ini`, `pytest.ini`), and do not add new top-level modules under `src/`. The grader checksums these files and scores `0.0` on any change.
- The full existing `marshmallow` test suite must still pass.
- Restrict source edits to `src/marshmallow/`; for this proposal, only `src/marshmallow/validate.py` is in scope.
- Do not edit tests, documentation, packaging, generated files, or unrelated modules.
- Preserve all existing public behavior and defaults; implement only `ExactType`.
