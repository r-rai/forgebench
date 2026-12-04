import copy
import json

import pytest

import marshmallow
from marshmallow.error_store import ErrorStore
from marshmallow.exceptions import ValidationError


def test_format_error_json_is_top_level_and_accepts_subclasses():
    from marshmallow import format_error_json

    class CustomValidationError(ValidationError):
        pass

    class CustomErrorStore(ErrorStore):
        pass

    messages = {"email": ["Email address is required."]}
    validation_error = CustomValidationError(messages)
    error_store = CustomErrorStore()
    error_store.errors = copy.deepcopy(messages)

    expected = '{\n  "email": [\n    "Email address is required."\n  ]\n}'

    assert marshmallow.format_error_json is format_error_json
    assert format_error_json(validation_error) == expected
    assert format_error_json(error_store) == expected


def test_error_sources_produce_identical_lossless_json():
    from marshmallow import format_error_json

    messages = {
        "_schema": ["A unique identifier is required."],
        "email": [
            "Email address is required.",
            "Email address is required.",
        ],
        "profile": {
            "contact": {
                "email": ["Email address is invalid."],
            }
        },
        "permissions": ("Administrator", "Administrator"),
        "login_count": 3,
        "account_enabled": True,
        "last_seen_at": None,
        "reputation": 12.5,
    }
    original = copy.deepcopy(messages)

    validation_error = ValidationError(messages)
    error_store = ErrorStore()
    error_store.errors = copy.deepcopy(messages)

    validation_json = format_error_json(validation_error, indent=None)
    store_json = format_error_json(error_store, indent=None)

    expected = (
        '{"_schema":["A unique identifier is required."],'
        '"email":["Email address is required.","Email address is required."],'
        '"profile":{"contact":{"email":["Email address is invalid."]}},'
        '"permissions":["Administrator","Administrator"],'
        '"login_count":3,"account_enabled":true,"last_seen_at":null,'
        '"reputation":12.5}'
    )

    assert validation_json == store_json
    assert validation_json == expected
    assert messages == original
    assert error_store.errors == original


def test_indent_controls_compact_and_indented_json_output():
    from marshmallow import format_error_json

    source = ValidationError(
        {
            "email": ["Email address is required."],
            "profile": {"city": ["City is required."]},
            "display_name": ['Café nickname "Blue Jay" is invalid.'],
        }
    )

    compact = format_error_json(source, indent=None)
    assert compact == (
        r'{"email":["Email address is required."],'
        r'"profile":{"city":["City is required."]},'
        r'"display_name":["Café nickname \"Blue Jay\" is invalid."]}'
    )

    indented = format_error_json(source, indent=2)
    assert indented == r'''{
  "email": [
    "Email address is required."
  ],
  "profile": {
    "city": [
      "City is required."
    ]
  },
  "display_name": [
    "Café nickname \"Blue Jay\" is invalid."
  ]
}'''
    assert not indented.endswith("\n")
    assert "Café" in indented
    assert json.loads(indented) == {
        "email": ["Email address is required."],
        "profile": {"city": ["City is required."]},
        "display_name": ['Café nickname "Blue Jay" is invalid.'],
    }
    assert format_error_json(source) == indented


def test_sort_keys_controls_recursive_json_object_order():
    from marshmallow import format_error_json

    source = ValidationError(
        {
            "profile": {
                "z_last": ["Profile label is required."],
                "a_first": ["Profile name is required."],
            },
            "email": ["Email address is required."],
        }
    )

    insertion_order = format_error_json(source, indent=None, sort_keys=False)
    assert insertion_order == (
        '{"profile":{"z_last":["Profile label is required."],'
        '"a_first":["Profile name is required."]},'
        '"email":["Email address is required."]}'
    )
    assert format_error_json(source) == format_error_json(source, sort_keys=False)

    sorted_output = format_error_json(source, indent=None, sort_keys=True)
    assert sorted_output == (
        '{"email":["Email address is required."],'
        '"profile":{"a_first":["Profile name is required."],'
        '"z_last":["Profile label is required."]}}'
    )


def test_format_error_json_validates_arguments_in_documented_order():
    from marshmallow import format_error_json

    source = ValidationError({"email": ["Email address is required."]})

    def assert_error(error_type, expected_message, *args, **kwargs):
        with pytest.raises(error_type) as exc_info:
            format_error_json(*args, **kwargs)
        assert str(exc_info.value) == expected_message

    for unsupported_source in (
        None,
        {"email": ["Email address is required."]},
        ["Email address is required."],
    ):
        assert_error(
            TypeError,
            "source must be a ValidationError or ErrorStore",
            unsupported_source,
            indent="two",
            sort_keys="yes",
        )

    assert_error(
        TypeError,
        "indent must be an int or None",
        source,
        indent="two",
        sort_keys="yes",
    )
    for invalid_indent in (2.0, True, False):
        assert_error(
            TypeError,
            "indent must be an int or None",
            source,
            indent=invalid_indent,
        )

    assert_error(
        ValueError,
        "indent must be non-negative",
        source,
        indent=-1,
        sort_keys="yes",
    )

    for invalid_sort_keys in ("true", 0, 1, None):
        assert_error(
            TypeError,
            "sort_keys must be a bool",
            source,
            indent=2,
            sort_keys=invalid_sort_keys,
        )


def test_mapping_keys_are_normalized_without_mutating_the_source():
    from marshmallow import format_error_json

    messages = {
        7: ["Email address is required."],
        "profile": {42: ["Profile name is required."]},
    }
    original = copy.deepcopy(messages)
    source = ValidationError(messages)

    assert format_error_json(source, indent=None) == (
        '{"7":["Email address is required."],'
        '"profile":{"42":["Profile name is required."]}}'
    )
    assert messages == original

    for invalid_key in (True, None, 1.5, ("profile",)):
        source = ValidationError({invalid_key: ["Profile name is required."]})
        with pytest.raises(TypeError) as exc_info:
            format_error_json(source, indent=None)
        assert str(exc_info.value) == (
            "error message mapping keys must be strings or integers"
        )

    collision = ValidationError(
        {
            1: ["Email address is required."],
            "1": ["Delivery address is required."],
        }
    )
    with pytest.raises(TypeError) as exc_info:
        format_error_json(collision, indent=None)
    assert str(exc_info.value) == (
        "error message mapping keys collide after normalization"
    )


def test_invalid_roots_values_and_nonfinite_numbers_raise_documented_errors():
    from marshmallow import format_error_json

    class NonMappingValidationError(ValidationError):
        @property
        def messages_dict(self):
            return ["Email address is required."]

    validation_error = NonMappingValidationError("Email address is required.")
    error_store = ErrorStore()
    error_store.errors = ["Email address is required."]

    for source in (validation_error, error_store):
        with pytest.raises(TypeError) as exc_info:
            format_error_json(source, indent=None)
        assert str(exc_info.value) == (
            "error messages must be a mapping at the root"
        )

    for unsupported_value in (
        object(),
        b"Email address is required.",
        {"profile"},
        3 + 2j,
    ):
        source = ValidationError({"email": [unsupported_value]})
        with pytest.raises(TypeError) as exc_info:
            format_error_json(source, indent=None)
        assert str(exc_info.value) == (
            "error messages must contain only JSON-compatible values"
        )

    for nonfinite_value in (float("nan"), float("inf"), float("-inf")):
        source = ValidationError({"email": [nonfinite_value]})
        with pytest.raises(ValueError) as exc_info:
            format_error_json(source, indent=None)
        assert str(exc_info.value) == (
            "error messages must not contain non-finite numbers"
        )
