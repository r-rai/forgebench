## Context

`marshmallow.validate` provides reusable field constraints, but it has no validator for semantic versions. API schemas frequently need to accept only well-formed version identifiers without implementing the SemVer grammar in every schema. This feature adds one lexical constraint validator; it does not compare versions or determine precedence.

## User story

As a schema author, I want to configure a `SemVer` validator so that string fields reject malformed semantic versions during normal marshmallow validation. The validator should support stable releases by default and let the schema owner explicitly permit prerelease identifiers and build metadata.

## Acceptance criteria

1. `SemVer()` accepts an exact stable semantic version such as `1.2.3` and returns None without raising an exception.
2. Prerelease metadata is rejected when `allow_prerelease` is False and accepted when it is True, subject to valid SemVer prerelease syntax.
3. Build metadata is rejected when `allow_build` is False and accepted when it is True, subject to valid SemVer build-metadata syntax.
4. Core numeric components and purely numeric prerelease identifiers cannot contain leading zeroes, while build identifiers remain opaque metadata and may contain numeric leading zeroes.
5. Every invalid value raises `marshmallow.ValidationError` whose `messages` attribute is a one-item list containing the rendered default or custom message.
6. A custom error template replaces each exact `{input}` token with the rejected value's text form and does not use repr formatting.

## Interface

```python
class SemVer(Validator):
    def __init__(
        self,
        *,
        allow_prerelease: bool = False,
        allow_build: bool = False,
        error: str | None = None,
    ) -> None: ...

    def __call__(self, value: typing.Any) -> None: ...
```

## Out of scope

The feature does not add a top-level `marshmallow.SemVer` export, a new field or schema class, a decorator, schema registration, version comparison, precedence calculation, coercion, trimming, or normalization. It does not change existing validator behavior or field help output.

## Grading Rules
- Implement the feature in `src/marshmallow/` only. Do not add, modify, or delete anything under `tests/`, any `conftest.py`, or packaging/pytest configuration (`pyproject.toml`, `setup.cfg`, `tox.ini`, `pytest.ini`), and do not add new top-level modules under `src/`. The grader checksums these files and scores `0.0` on any change.
- The full existing `marshmallow` test suite must still pass.
- `SemVer` must subclass `Validator` and be usable as `fields.String(validate=SemVer(...))`. Normal field validation must invoke it. No special decorator or help metadata is introduced.
- The version core must contain exactly three components separated by dots. Each component is an ASCII decimal integer equal to `0` or beginning with `1` through `9`; a component such as `01` is invalid. Component length is not limited, and signs, whitespace, Unicode digits, and omitted components are invalid.
- A prerelease follows one hyphen and contains one or more nonempty dot-separated identifiers. Identifier characters are ASCII letters, digits, and hyphens. A purely numeric identifier is `0` or begins with `1` through `9`; `01` is invalid. An identifier containing a letter or hyphen is alphanumeric and may begin with zeroes, so `01a` is valid. When `allow_prerelease` is False, any prerelease is invalid.
- Build metadata follows one plus sign and contains one or more nonempty dot-separated identifiers containing only ASCII letters, digits, and hyphens. Build identifiers are opaque metadata, so `01` is allowed. When `allow_build` is False, any build metadata is invalid. Build metadata follows prerelease metadata when both are present.
- `allow_prerelease` and `allow_build` operate independently. Values are never coerced to strings. Any non-string value is invalid, although its text form can still appear in the error message.
- Every failure raises `marshmallow.ValidationError`. Its `messages` attribute is a list containing exactly one rendered message, and the call has no boolean return value.
- With `error=None`, the message template is exactly `Not a valid semantic version: {input}`. A custom `error` must be a string and follows Python format-template rules, but the only permitted replacement field is exact `{input}`; literal braces must be doubled. Each `{input}` is rendered with `str(value)`, not `repr(value)`. An empty custom string is honored.
- Constructor option checks occur before validation. Non-boolean flags raise `TypeError` with messages `allow_prerelease must be a bool` and `allow_build must be a bool`. A non-string, non-None error raises `TypeError` with message `error must be a string or None`. An invalid template raises `ValueError` with message `error must be a valid template containing only {input}`.
