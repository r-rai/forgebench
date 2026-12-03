import pytest
from marshmallow import Schema, ValidationError, fields, validates, validates_schema


def test_exact_type_public_api_and_constructor_signature():
    import inspect
    import marshmallow
    import marshmallow.validate
    from marshmallow.validate import ExactType, Validator

    assert issubclass(ExactType, Validator)
    assert marshmallow.validate.ExactType is ExactType
    assert not hasattr(marshmallow, "ExactType")
    assert not hasattr(ExactType, "schema")
    assert not hasattr(Schema(), "ExactType")

    signature = inspect.signature(ExactType.__init__)
    assert tuple(signature.parameters) == ("self", "expected", "error")
    assert (
        signature.parameters["expected"].kind
        is inspect.Parameter.POSITIONAL_OR_KEYWORD
    )
    assert signature.parameters["expected"].default is inspect.Parameter.empty
    assert signature.parameters["error"].kind is inspect.Parameter.KEYWORD_ONLY
    assert signature.parameters["error"].default is None


def test_exact_type_configuration_errors():
    from marshmallow.validate import ExactType

    for invalid_expected in ("str", 42, None, [str]):
        with pytest.raises(TypeError) as exc_info:
            ExactType(invalid_expected)
        assert str(exc_info.value) == "expected must be a type or a tuple of types"

    with pytest.raises(ValueError) as exc_info:
        ExactType(())
    assert str(exc_info.value) == "expected must contain at least one type"

    for invalid_tuple in ((str, "int"), (str, 42), (42, str)):
        with pytest.raises(TypeError) as exc_info:
            ExactType(invalid_tuple)
        assert str(exc_info.value) == "expected tuple entries must be types"

    with pytest.raises(TypeError) as exc_info:
        ExactType(str, error=42)
    assert str(exc_info.value) == "error must be a string or None"

    with pytest.raises(TypeError) as exc_info:
        ExactType("str", error=42)
    assert str(exc_info.value) == "expected must be a type or a tuple of types"


def test_exact_type_matches_only_exact_runtime_types_and_returns_original():
    from marshmallow.validate import ExactType

    class Text(str):
        pass

    class WholeNumber(int):
        pass

    text = Text("alpha_item")
    whole_number = WholeNumber(7)

    assert ExactType(Text)(text) is text
    assert ExactType(WholeNumber)(whole_number) is whole_number

    string_value = "alpha_item"
    integer_value = 7
    assert ExactType((str, int))(string_value) is string_value
    assert ExactType((str, int))(integer_value) is integer_value

    for value, expected_type in (
        (text, str),
        (whole_number, int),
        (True, int),
    ):
        with pytest.raises(ValidationError):
            ExactType(expected_type)(value)


def test_exact_type_default_messages_and_type_labels():
    from collections import OrderedDict
    from marshmallow.validate import ExactType

    class Text(str):
        pass

    def assert_mismatch(validator, value, detail):
        with pytest.raises(ValidationError) as exc_info:
            validator(value)
        assert exc_info.value.messages == {"type": [detail]}

    assert_mismatch(
        ExactType(str),
        42,
        "Invalid type: expected str, got int.",
    )
    assert_mismatch(
        ExactType(int),
        True,
        "Invalid type: expected int, got bool.",
    )
    assert_mismatch(
        ExactType(type(None)),
        "alpha_item",
        "Invalid type: expected NoneType, got str.",
    )
    assert_mismatch(
        ExactType(str),
        None,
        "Invalid type: expected str, got NoneType.",
    )
    assert_mismatch(
        ExactType(OrderedDict),
        {},
        "Invalid type: expected collections.OrderedDict, got dict.",
    )
    assert_mismatch(
        ExactType(dict),
        OrderedDict(),
        "Invalid type: expected dict, got collections.OrderedDict.",
    )
    assert_mismatch(
        ExactType((bool, str, bool, OrderedDict)),
        1,
        "Invalid type: expected (bool, str, collections.OrderedDict), got int.",
    )
    assert_mismatch(
        ExactType((str,)),
        1,
        "Invalid type: expected str, got int.",
    )

    text_type_label = f"{Text.__module__}.{Text.__qualname__}"
    assert_mismatch(
        ExactType(str),
        Text("alpha_item"),
        f"Invalid type: expected str, got {text_type_label}.",
    )


def test_exact_type_custom_error_is_used_verbatim():
    from marshmallow.validate import ExactType

    custom_error = "Expected an exact type: {expected}; received {actual}."
    with pytest.raises(ValidationError) as exc_info:
        ExactType(int, error=custom_error)(True)
    assert exc_info.value.messages == {"type": [custom_error]}

    with pytest.raises(ValidationError) as exc_info:
        ExactType(int, error="")("alpha_item")
    assert exc_info.value.messages == {"type": [""]}

    value = 7
    assert ExactType(int, error=custom_error)(value) is value


def test_exact_type_field_and_schema_integration():
    from marshmallow.validate import ExactType

    class ExactFieldSchema(Schema):
        count = fields.Integer(validate=ExactType(int))
        raw_count = fields.Raw(validate=ExactType(int))

    class PlainIntegerSchema(Schema):
        count = fields.Integer()

    class RequiredExactSchema(Schema):
        count = fields.Integer(required=True, validate=ExactType(int))

    class Marker:
        pass

    class MarkerSchema(Schema):
        marker = fields.Raw(validate=ExactType(Marker))

    class FieldHookSchema(Schema):
        count = fields.Raw()

        @validates("count")
        def check_count(self, value, **kwargs):
            ExactType(int)(value)

    class SchemaHookSchema(Schema):
        count = fields.Raw()

        @validates_schema
        def check_payload(self, data, **kwargs):
            ExactType(int)(data["count"])

    def contains_detail(messages, detail):
        if messages == detail:
            return True
        if isinstance(messages, dict):
            return any(contains_detail(value, detail) for value in messages.values())
        if isinstance(messages, (list, tuple)):
            return any(contains_detail(value, detail) for value in messages)
        return False

    schema = ExactFieldSchema()
    assert schema.load({"count": "42", "raw_count": 7}) == {
        "count": 42,
        "raw_count": 7,
    }
    assert schema.load({}) == {}

    with pytest.raises(ValidationError) as exact_error:
        schema.load({"count": "not-an-integer"})
    with pytest.raises(ValidationError) as plain_error:
        PlainIntegerSchema().load({"count": "not-an-integer"})
    assert exact_error.value.messages == plain_error.value.messages

    with pytest.raises(ValidationError) as exc_info:
        RequiredExactSchema().load({})
    assert exc_info.value.messages == {
        "count": ["Missing data for required field."],
    }

    marker = Marker()
    loaded = MarkerSchema().load({"marker": marker})
    assert loaded["marker"] is marker

    documented_field = fields.Integer(
        metadata={"help": "An exact integer."},
        validate=ExactType(int),
    )
    assert documented_field.metadata == {"help": "An exact integer."}

    detail = "Invalid type: expected int, got bool."
    with pytest.raises(ValidationError) as exc_info:
        schema.load({"count": 1, "raw_count": True})
    assert "count" not in exc_info.value.messages
    assert "raw_count" in exc_info.value.messages
    assert contains_detail(exc_info.value.messages["raw_count"], detail)

    with pytest.raises(ValidationError) as exc_info:
        FieldHookSchema().load({"count": True})
    assert "count" in exc_info.value.messages
    assert contains_detail(exc_info.value.messages["count"], detail)

    with pytest.raises(ValidationError) as exc_info:
        SchemaHookSchema().load({"count": True})
    assert exc_info.value.messages == {"type": [detail]}
