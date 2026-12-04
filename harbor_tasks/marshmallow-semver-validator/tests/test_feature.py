"""Behavioral tests for the ``marshmallow.validate.SemVer`` validator."""

import marshmallow
import pytest
from marshmallow import fields, validate


def test_semver_accepts_stable_version_and_returns_none():
    validator = validate.SemVer()
    assert isinstance(validator, validate.Validator)
    assert validator("1.2.3") is None
    assert validator("0.0.0") is None
    assert validator("10.20.30") is None


def test_prerelease_is_rejected_by_default_and_allowed_when_enabled():
    validator = validate.SemVer()
    with pytest.raises(marshmallow.ValidationError):
        validator("1.2.3-alpha.1")

    permissive = validate.SemVer(allow_prerelease=True)
    assert permissive("1.2.3-alpha.1") is None
    assert permissive("1.2.3-0.3.7") is None
    assert permissive("1.2.3-x-y-z.--") is None

    # Invalid prerelease syntax stays invalid even when prerelease is allowed.
    with pytest.raises(marshmallow.ValidationError):
        permissive("1.2.3-")
    with pytest.raises(marshmallow.ValidationError):
        permissive("1.2.3-alpha..1")
    with pytest.raises(marshmallow.ValidationError):
        permissive("1.2.3-alpha_1")

    # Build metadata is controlled independently of prerelease metadata.
    with pytest.raises(marshmallow.ValidationError):
        permissive("1.2.3-rc.1+build.5")


def test_build_metadata_is_rejected_by_default_and_allowed_when_enabled():
    validator = validate.SemVer()
    with pytest.raises(marshmallow.ValidationError):
        validator("1.2.3+build.1")

    permissive = validate.SemVer(allow_build=True)
    assert permissive("1.2.3+build.1") is None
    assert permissive("1.2.3+exp.sha.5114f85") is None

    # Invalid build syntax stays invalid even when build metadata is allowed.
    with pytest.raises(marshmallow.ValidationError):
        permissive("1.2.3+")
    with pytest.raises(marshmallow.ValidationError):
        permissive("1.2.3+build..1")
    with pytest.raises(marshmallow.ValidationError):
        permissive("1.2.3+build_1")

    # Prerelease metadata is controlled independently of build metadata.
    with pytest.raises(marshmallow.ValidationError):
        permissive("1.2.3-rc.1+build.5")

    both = validate.SemVer(allow_prerelease=True, allow_build=True)
    assert both("1.2.3-rc.1+build.5") is None


def test_leading_zero_rules_for_core_prerelease_and_build():
    validator = validate.SemVer(allow_prerelease=True, allow_build=True)

    # Core numeric components may not carry leading zeroes.
    with pytest.raises(marshmallow.ValidationError):
        validator("01.2.3")
    with pytest.raises(marshmallow.ValidationError):
        validator("1.02.3")
    with pytest.raises(marshmallow.ValidationError):
        validator("1.2.03")

    # Purely numeric prerelease identifiers may not carry leading zeroes...
    with pytest.raises(marshmallow.ValidationError):
        validator("1.2.3-01")
    with pytest.raises(marshmallow.ValidationError):
        validator("1.2.3-01.alpha")
    # ...but alphanumeric prerelease identifiers may.
    assert validator("1.2.3-01a") is None
    assert validator("1.2.3-0") is None

    # Build identifiers are opaque and may carry leading zeroes.
    assert validator("1.2.3+01") is None
    assert validator("1.2.3+build.01") is None


def test_invalid_values_raise_single_item_validation_error():
    validator = validate.SemVer()

    with pytest.raises(marshmallow.ValidationError) as excinfo:
        validator("1.2")
    messages = excinfo.value.messages
    assert isinstance(messages, list)
    assert len(messages) == 1
    assert messages[0] == "Not a valid semantic version: 1.2"

    # Non-string values are never coerced to strings.
    with pytest.raises(marshmallow.ValidationError) as excinfo:
        validator(1.2)
    messages = excinfo.value.messages
    assert isinstance(messages, list)
    assert len(messages) == 1
    assert messages[0] == "Not a valid semantic version: 1.2"

    with pytest.raises(marshmallow.ValidationError) as excinfo:
        validator(None)
    messages = excinfo.value.messages
    assert isinstance(messages, list)
    assert len(messages) == 1
    assert messages[0] == "Not a valid semantic version: None"

    # The core must have exactly three components.
    with pytest.raises(marshmallow.ValidationError):
        validator("1.2.3.4")
    with pytest.raises(marshmallow.ValidationError):
        validator("1.2.3 ")
    with pytest.raises(marshmallow.ValidationError):
        validator("+1.2.3")


def test_custom_error_template_is_rendered_with_str_of_value():
    validator = validate.SemVer(error="Version {input} is invalid ({input}).")
    with pytest.raises(marshmallow.ValidationError) as excinfo:
        validator("1.2")
    messages = excinfo.value.messages
    assert isinstance(messages, list)
    assert len(messages) == 1
    # ``str`` of the value is used, not ``repr``.
    assert messages[0] == "Version 1.2 is invalid (1.2)."

    empty = validate.SemVer(error="")
    with pytest.raises(marshmallow.ValidationError) as excinfo:
        empty("1.2")
    messages = excinfo.value.messages
    assert isinstance(messages, list)
    assert len(messages) == 1
    assert messages[0] == ""


def test_constructor_option_errors():
    with pytest.raises(TypeError) as excinfo:
        validate.SemVer(allow_prerelease="yes")
    assert str(excinfo.value) == "allow_prerelease must be a bool"

    with pytest.raises(TypeError) as excinfo:
        validate.SemVer(allow_build=1)
    assert str(excinfo.value) == "allow_build must be a bool"

    with pytest.raises(TypeError) as excinfo:
        validate.SemVer(error=123)
    assert str(excinfo.value) == "error must be a string or None"

    with pytest.raises(ValueError) as excinfo:
        validate.SemVer(error="{other}")
    assert str(excinfo.value) == "error must be a valid template containing only {input}"

    with pytest.raises(ValueError):
        validate.SemVer(error="{input!r}")

    with pytest.raises(ValueError):
        validate.SemVer(error="{")


def test_semver_is_usable_as_a_string_field_validator():
    class VersionSchema(marshmallow.Schema):
        version = fields.String(validate=validate.SemVer())

    schema = VersionSchema()
    assert schema.load({"version": "1.2.3"}) == {"version": "1.2.3"}

    with pytest.raises(marshmallow.ValidationError) as excinfo:
        schema.load({"version": "1.2"})
    assert "Not a valid semantic version: 1.2" in str(excinfo.value.messages)
