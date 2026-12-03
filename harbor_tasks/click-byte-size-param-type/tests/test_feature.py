import inspect

import click
import pytest


def test_byte_size_public_api_constructor_metadata_and_signatures():
    from click import types

    byte_size_type = click.ByteSize
    assert byte_size_type is types.ByteSize
    assert isinstance(byte_size_type, type)
    assert issubclass(byte_size_type, click.ParamType)
    assert byte_size_type.name == "byte_size"
    assert byte_size_type.is_composite is False

    def assert_signature(target, expected):
        parameters = list(inspect.signature(target).parameters.values())
        actual = [
            (parameter.name, parameter.kind, parameter.default)
            for parameter in parameters
        ]
        assert actual == expected

    positional = inspect.Parameter.POSITIONAL_OR_KEYWORD
    empty = inspect.Parameter.empty

    assert_signature(
        byte_size_type,
        [
            ("min_bytes", positional, None),
            ("max_bytes", positional, None),
        ],
    )
    assert_signature(
        byte_size_type.convert,
        [
            ("self", positional, empty),
            ("value", positional, empty),
            ("param", positional, None),
            ("ctx", positional, None),
        ],
    )
    assert_signature(
        byte_size_type.to_info_dict,
        [("self", positional, empty)],
    )
    assert_signature(
        byte_size_type.get_metavar,
        [
            ("self", positional, empty),
            ("param", positional, empty),
            ("ctx", positional, empty),
        ],
    )
    assert_signature(
        byte_size_type.shell_complete,
        [
            ("self", positional, empty),
            ("ctx", positional, empty),
            ("param", positional, empty),
            ("incomplete", positional, empty),
        ],
    )

    size_type = byte_size_type(min_bytes=0, max_bytes=4096)
    assert size_type.min_bytes == 0
    assert size_type.max_bytes == 4096
    assert list(size_type.to_info_dict().items()) == [
        ("type", "byte_size"),
        ("min", 0),
        ("max", 4096),
    ]

    command = click.Command("payload")
    param = click.Option(["--size"], type=size_type)
    ctx = click.Context(command)
    assert size_type.get_metavar(param, ctx) == "SIZE"
    assert byte_size_type().get_metavar(param, ctx) == "SIZE"


def test_byte_size_converts_valid_values_and_all_supported_units():
    size_type = click.ByteSize()

    assert size_type.convert(None) is None
    assert size_type.convert(0) == 0
    assert size_type.convert(123) == 123
    assert type(size_type.convert(123)) is int

    valid_cases = [
        ("0", 0),
        ("007", 7),
        (" \t00042\t ", 42),
        (" \t0012 \t KB \t", 12_000),
        ("1B", 1),
        ("1 KB", 1_000),
        ("1\tKiB", 1_024),
        ("2MB", 2_000_000),
        ("3MiB", 3 * 1_048_576),
        ("4GB", 4_000_000_000),
        ("5GiB", 5 * 1_073_741_824),
        ("6TB", 6_000_000_000_000),
        ("7TiB", 7 * 1_099_511_627_776),
    ]

    for raw_value, expected in valid_cases:
        converted = size_type.convert(raw_value)
        assert converted == expected
        assert type(converted) is int


def test_byte_size_rejects_invalid_values_with_the_exact_syntax_error():
    size_type = click.ByteSize()
    expected_message = (
        "invalid byte size; expected a non-negative integer optionally followed by "
        "B, KB, KiB, MB, MiB, GB, GiB, TB, or TiB"
    )

    invalid_values = [
        True,
        False,
        1.0,
        b"1KB",
        [],
        {},
        object(),
        -1,
        "",
        " ",
        "-1",
        "+1",
        "1.5",
        "1.5KB",
        "1e3",
        "1_000",
        "0x10",
        "KB",
        "1K",
        "1KB extra",
        "1\vKB",
        "1\fKB",
        "1\nKB",
        "1\rKB",
        "1\u00a0KB",
        "١KB",
        "1b",
        "1kb",
        "1kib",
        "1mb",
        "1mib",
        "1gb",
        "1gib",
        "1tb",
        "1tib",
    ]

    for invalid_value in invalid_values:
        with pytest.raises(click.BadParameter) as exc_info:
            size_type.convert(invalid_value)
        assert exc_info.value.message == expected_message

    bounded_type = click.ByteSize(min_bytes=100, max_bytes=200)
    with pytest.raises(click.BadParameter) as exc_info:
        bounded_type.convert("-1")
    assert exc_info.value.message == expected_message


def test_byte_size_validates_constructor_bounds_and_checks_inclusive_limits():
    invalid_bound_message = "{bound} must be a non-negative integer"

    for invalid_bound in (True, False, -1, 1.0, "10", object()):
        with pytest.raises(ValueError) as exc_info:
            click.ByteSize(min_bytes=invalid_bound)
        assert str(exc_info.value) == invalid_bound_message.format(
            bound="min_bytes"
        )

        with pytest.raises(ValueError) as exc_info:
            click.ByteSize(max_bytes=invalid_bound)
        assert str(exc_info.value) == invalid_bound_message.format(
            bound="max_bytes"
        )

    with pytest.raises(ValueError) as exc_info:
        click.ByteSize(min_bytes=True, max_bytes=False)
    assert str(exc_info.value) == "min_bytes must be a non-negative integer"

    with pytest.raises(ValueError) as exc_info:
        click.ByteSize(min_bytes=2, max_bytes=True)
    assert str(exc_info.value) == "max_bytes must be a non-negative integer"

    with pytest.raises(ValueError) as exc_info:
        click.ByteSize(min_bytes=200, max_bytes=100)
    assert str(exc_info.value) == "min_bytes must be less than or equal to max_bytes"

    unbounded = click.ByteSize()
    assert unbounded.min_bytes is None
    assert unbounded.max_bytes is None

    bounded = click.ByteSize(min_bytes=100, max_bytes=200)
    assert bounded.min_bytes == 100
    assert bounded.max_bytes == 200
    assert bounded.convert(100) == 100
    assert bounded.convert(200) == 200
    assert bounded.convert(None) is None

    with pytest.raises(click.BadParameter) as exc_info:
        bounded.convert(99)
    assert exc_info.value.message == "byte size is below the minimum of 100 bytes"

    with pytest.raises(click.BadParameter) as exc_info:
        bounded.convert(201)
    assert exc_info.value.message == "byte size is above the maximum of 200 bytes"

    assert click.ByteSize(min_bytes=0, max_bytes=0).convert(0) == 0
    assert click.ByteSize(min_bytes=100).convert(100) == 100
    assert click.ByteSize(max_bytes=200).convert(200) == 200

    with pytest.raises(click.BadParameter) as exc_info:
        click.ByteSize(min_bytes=1001).convert("1KB")
    assert exc_info.value.message == "byte size is below the minimum of 1001 bytes"

    with pytest.raises(click.BadParameter) as exc_info:
        click.ByteSize(max_bytes=999).convert("1KB")
    assert exc_info.value.message == "byte size is above the maximum of 999 bytes"


def test_byte_size_shell_completion_matches_suffixes_in_the_required_order():
    from click.shell_completion import CompletionItem

    size_type = click.ByteSize()
    param = click.Option(["--size"], type=size_type)
    ctx = click.Context(click.Command("archive"))

    items = size_type.shell_complete(ctx, param, "12")
    assert all(isinstance(item, CompletionItem) for item in items)
    assert [(item.value, item.help) for item in items] == [
        ("12B", "bytes"),
        ("12KB", "decimal kilobytes (1000 bytes)"),
        ("12KiB", "binary kibibytes (1024 bytes)"),
        ("12MB", "decimal megabytes (1000^2 bytes)"),
        ("12MiB", "binary mebibytes (1024^2 bytes)"),
        ("12GB", "decimal gigabytes (1000^3 bytes)"),
        ("12GiB", "binary gibibytes (1024^3 bytes)"),
        ("12TB", "decimal terabytes (1000^4 bytes)"),
        ("12TiB", "binary tebibytes (1024^4 bytes)"),
    ]

    items = size_type.shell_complete(ctx, param, "12K")
    assert [item.value for item in items] == ["12KB", "12KiB"]

    items = size_type.shell_complete(ctx, param, "0012K")
    assert [item.value for item in items] == ["0012KB", "0012KiB"]

    items = size_type.shell_complete(ctx, param, "K")
    assert [item.value for item in items] == ["0KB", "0KiB"]

    items = size_type.shell_complete(ctx, param, "123KB")
    assert [item.value for item in items] == ["123KB"]

    assert size_type.shell_complete(ctx, param, "12Q") == []
    assert size_type.shell_complete(ctx, param, "12k") == []
    assert size_type.shell_complete(ctx, param, "١K") == []


def test_byte_size_option_usage_help_environment_and_required_value_behavior(
    monkeypatch,
):
    from click.testing import CliRunner

    runner = CliRunner()

    @click.command("payload")
    @click.option(
        "--size",
        type=click.ByteSize(min_bytes=1000, max_bytes=2000),
        help="Payload size.",
    )
    def payload(size):
        click.echo(str(size))

    help_result = runner.invoke(payload, ["--help"], color=False)
    assert help_result.exit_code == 0
    assert "Usage: payload [OPTIONS]" in help_result.output
    assert "--size SIZE" in help_result.output
    assert "Payload size." in help_result.output
    assert "1000" not in help_result.output
    assert "2000" not in help_result.output
    assert "minimum" not in help_result.output.lower()
    assert "maximum" not in help_result.output.lower()

    value_result = runner.invoke(payload, ["--size", "2KB"], color=False)
    assert value_result.exit_code == 0
    assert value_result.output == "2000\n"

    @click.command("custom_payload")
    @click.option("--size", type=click.ByteSize(), metavar="VOLUME")
    def custom_payload(size):
        click.echo(str(size))

    custom_help = runner.invoke(custom_payload, ["--help"], color=False)
    assert custom_help.exit_code == 0
    assert "--size VOLUME" in custom_help.output
    assert "--size SIZE" not in custom_help.output

    @click.command("environment_payload")
    @click.option(
        "--size", type=click.ByteSize(), envvar="CLICK_BYTE_SIZE_TEST"
    )
    def environment_payload(size):
        click.echo(str(size))

    monkeypatch.setenv("CLICK_BYTE_SIZE_TEST", "2 KB")
    environment_result = runner.invoke(environment_payload, [], color=False)
    assert environment_result.exit_code == 0
    assert environment_result.output == "2000\n"

    @click.command("required_payload")
    @click.option("--size", type=click.ByteSize(), required=True)
    def required_payload(size):
        click.echo(str(size))

    missing_result = runner.invoke(required_payload, [], standalone_mode=False)
    assert isinstance(missing_result.exception, click.MissingParameter)
    assert missing_result.exception.param.name == "size"

    shown_missing_result = runner.invoke(required_payload, [], color=False)
    assert shown_missing_result.exit_code == 2
    assert "Missing option '--size'." in shown_missing_result.output
