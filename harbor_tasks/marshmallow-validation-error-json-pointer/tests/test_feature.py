import contextlib
import inspect
import io

import marshmallow
import pytest


def test_public_export_signature_and_help_are_correct():
    from marshmallow import error_store
    from marshmallow import format_validation_error_path as imported_function

    function = marshmallow.format_validation_error_path

    assert function is imported_function
    assert function is error_store.format_validation_error_path
    assert inspect.isfunction(function)
    assert function.__name__ == "format_validation_error_path"

    signature = inspect.signature(function)
    assert tuple(signature.parameters) == ("path",)
    path_parameter = signature.parameters["path"]
    assert path_parameter.kind is inspect.Parameter.POSITIONAL_OR_KEYWORD
    assert path_parameter.default is inspect.Parameter.empty

    assert function(("email",)) == "/email"
    assert function(path=("email",)) == "/email"

    documentation = inspect.getdoc(function)
    assert documentation is not None
    normalized_documentation = documentation.lower()
    assert "rfc 6901" in normalized_documentation
    assert "json pointer" in normalized_documentation
    assert "path" in normalized_documentation

    store = error_store.ErrorStore()
    store.store_error(["existing error"], "email")
    errors_before_help = store.errors

    output = io.StringIO()
    with contextlib.redirect_stdout(output):
        help(marshmallow.format_validation_error_path)

    rendered_help = output.getvalue().lower()
    assert "rfc 6901" in rendered_help
    assert "json pointer" in rendered_help
    assert "path" in rendered_help
    assert store.errors is errors_before_help
    assert store.errors == {"email": ["existing error"]}


def test_formats_json_pointer_tokens_without_normalization_or_encoding():
    function = marshmallow.format_validation_error_path

    cases = [
        ((), ""),
        (("email",), "/email"),
        (("users", 0, "email"), "/users/0/email"),
        (("a/b", "~x", ""), "/a~1b/~0x/"),
        (("~/",), "/~0~1"),
        ((".", ".."), "/./.."),
        (("-1",), "/-1"),
        (("a b", "é", "e\u0301", "+", "%2F"), "/a b/é/e\u0301/+/%2F"),
        (("items[0]", "#"), "/items[0]/#"),
    ]

    for path, expected in cases:
        result = function(path)
        assert isinstance(result, str)
        assert result == expected


def test_accepts_type_subclasses_and_formats_integer_components_canonically():
    function = marshmallow.format_validation_error_path

    class StringComponent(str):
        pass

    class IntegerComponent(int):
        pass

    string_component = StringComponent("a/b")
    integer_component = IntegerComponent(12)
    string_component.mutation_marker = False
    integer_component.mutation_marker = False

    assert function((string_component, integer_component)) == "/a~1b/12"
    assert string_component.mutation_marker is False
    assert integer_component.mutation_marker is False

    large_integer = 10**100
    assert function((0, 7, 10, large_integer)) == (
        f"/0/7/10/{large_integer}"
    )

    with pytest.raises(TypeError) as exc_info:
        function((True,))
    assert str(exc_info.value) == (
        "validation error path components must be str or int"
    )

    with pytest.raises(ValueError) as exc_info:
        function((-1,))
    assert str(exc_info.value) == (
        "validation error path integer components must be non-negative"
    )


def test_rejects_scalar_paths_and_unsupported_components_with_exact_messages():
    function = marshmallow.format_validation_error_path

    class StringPath(str):
        pass

    class BytesPath(bytes):
        pass

    scalar_paths = [
        None,
        123,
        object(),
        "abc",
        b"abc",
        StringPath("abc"),
        BytesPath(b"abc"),
    ]

    for path in scalar_paths:
        with pytest.raises(TypeError) as exc_info:
            function(path)
        assert str(exc_info.value) == (
            "validation error path must be an iterable of components, not a scalar"
        )

    unsupported_components = [None, 1.5, object(), b"bytes", ["nested"]]
    for component in unsupported_components:
        with pytest.raises(TypeError) as exc_info:
            function((component,))
        assert str(exc_info.value) == (
            "validation error path components must be str or int"
        )


def test_consumes_iterables_once_and_propagates_iteration_exceptions_unchanged():
    function = marshmallow.format_validation_error_path

    class OneShotIterable:
        def __init__(self):
            self.iter_calls = 0

        def __iter__(self):
            self.iter_calls += 1
            if self.iter_calls > 1:
                raise AssertionError("path iterable was consumed more than once")
            yield "z"
            yield 3
            yield "a"

    one_shot_path = OneShotIterable()
    assert function(one_shot_path) == "/z/3/a"
    assert one_shot_path.iter_calls == 1

    def generator_path():
        yield "generated"
        yield 4

    assert function(generator_path()) == "/generated/4"

    class IterationFailure(Exception):
        pass

    failures = [IterationFailure("custom failure"), TypeError("iteration failure")]
    for failure in failures:
        def failing_generator(failure=failure):
            yield "before failure"
            raise failure

        with pytest.raises(type(failure)) as exc_info:
            function(failing_generator())
        assert exc_info.value is failure

    mutable_path = ["b", 2, "a"]
    assert function(mutable_path) == "/b/2/a"
    assert mutable_path == ["b", 2, "a"]


def test_existing_error_contracts_remain_unchanged_and_paths_are_not_traversed():
    from copy import deepcopy

    from marshmallow import error_store
    from marshmallow import ValidationError
    from marshmallow.exceptions import SCHEMA

    function = marshmallow.format_validation_error_path

    validation_error = ValidationError(
        {"email": ["required"], "age": ["invalid"]}
    )
    assert validation_error.messages == {
        "email": ["required"],
        "age": ["invalid"],
    }

    validation_signature = inspect.signature(ValidationError)
    assert validation_signature.parameters["field_name"].default == SCHEMA
    assert validation_signature.parameters["data"].default is None
    assert validation_signature.parameters["valid_data"].default is None

    store = error_store.ErrorStore()
    store.store_error(["required"], "email", index=0)
    assert store.errors == {0: {"email": ["required"]}}

    store_signature = inspect.signature(error_store.ErrorStore.store_error)
    assert store_signature.parameters["field_name"].default == SCHEMA
    assert store_signature.parameters["index"].default is None

    assert error_store.merge_errors(
        {"email": ["first"]}, {"email": ["second"]}
    ) == {"email": ["first", "second"]}

    errors_before = deepcopy(store.errors)
    messages_before = deepcopy(validation_error.messages)

    assert function(("users", 0, "email")) == "/users/0/email"
    assert store.errors == errors_before
    assert validation_error.messages == messages_before

    assert function(validation_error.messages) == "/email/age"
    assert function({"outer": {"inner": ["bad"]}}) == "/outer"

    for non_path in (validation_error, store):
        with pytest.raises(TypeError) as exc_info:
            function(non_path)
        assert str(exc_info.value) == (
            "validation error path must be an iterable of components, not a scalar"
        )
