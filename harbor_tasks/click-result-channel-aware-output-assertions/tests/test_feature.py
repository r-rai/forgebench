import click
import pytest
from click.testing import CliRunner, Result


def test_assert_output_matches_each_selected_channel_without_mutating_result():
    invocation_count = 0

    @click.command()
    def build_command():
        nonlocal invocation_count
        invocation_count += 1
        click.echo("Build 27 completed successfully")
        click.echo("Warning: artifact upload failed", err=True)
        return {"build_number": 27}

    result = CliRunner().invoke(build_command)

    assert isinstance(result, Result)
    assert result.exit_code == 0
    assert result.stdout == "Build 27 completed successfully\n"
    assert result.stderr == "Warning: artifact upload failed\n"

    state = (
        result.exit_code,
        result.exception,
        result.return_value,
        result.stdout,
        result.stderr,
        result.output,
        result.stdout_bytes,
        result.stderr_bytes,
        result.output_bytes,
        result.exc_info,
    )

    assert (
        result.assert_output(
            expected_stdout="Build 27 completed successfully\n",
            expected_stderr=None,
        )
        is None
    )
    assert (
        result.assert_output(
            expected_stdout=None,
            expected_stderr="Warning: artifact upload failed\n",
        )
        is None
    )
    assert (
        result.assert_output(
            expected_stdout="Build 27 completed successfully\n",
            expected_stderr="Warning: artifact upload failed\n",
        )
        is None
    )

    assert invocation_count == 1
    assert state == (
        result.exit_code,
        result.exception,
        result.return_value,
        result.stdout,
        result.stderr,
        result.output,
        result.stdout_bytes,
        result.stderr_bytes,
        result.output_bytes,
        result.exc_info,
    )


def test_assert_output_contains_matches_substrings_and_accepts_empty_expectations():
    invocation_count = 0

    @click.command()
    def build_command():
        nonlocal invocation_count
        invocation_count += 1
        click.echo("Build 27 completed successfully")
        click.echo("Warning: artifact upload failed", err=True)
        return {"build_number": 27}

    result = CliRunner().invoke(build_command)

    state = (
        result.exit_code,
        result.exception,
        result.return_value,
        result.stdout,
        result.stderr,
        result.output,
        result.stdout_bytes,
        result.stderr_bytes,
        result.output_bytes,
        result.exc_info,
    )

    assert (
        result.assert_output_contains(
            expected_stdout="Build 27",
            expected_stderr=None,
        )
        is None
    )
    assert (
        result.assert_output_contains(
            expected_stdout=None,
            expected_stderr="artifact upload",
        )
        is None
    )
    assert (
        result.assert_output_contains(
            expected_stdout="Build 27",
            expected_stderr="artifact upload",
        )
        is None
    )
    assert result.assert_output_contains(expected_stdout="", expected_stderr="") is None

    assert invocation_count == 1
    assert state == (
        result.exit_code,
        result.exception,
        result.return_value,
        result.stdout,
        result.stderr,
        result.output,
        result.stdout_bytes,
        result.stderr_bytes,
        result.output_bytes,
        result.exc_info,
    )


def test_assert_output_empty_string_matches_only_an_empty_channel():
    @click.command()
    def stdout_command():
        click.echo("Build 27 completed successfully")

    stdout_result = CliRunner().invoke(stdout_command)

    with pytest.raises(AssertionError):
        stdout_result.assert_output(expected_stdout="", expected_stderr=None)

    assert stdout_result.assert_output(expected_stdout=None, expected_stderr="") is None

    @click.command()
    def silent_command():
        pass

    empty_result = CliRunner().invoke(silent_command)

    assert empty_result.stdout == ""
    assert empty_result.stderr == ""
    assert empty_result.assert_output(expected_stdout="", expected_stderr="") is None


def test_assert_output_helpers_require_at_least_one_expected_stream():
    @click.command()
    def build_command():
        click.echo("Build 27 completed successfully")
        click.echo("Warning: artifact upload failed", err=True)

    result = CliRunner().invoke(build_command)

    for method_name in ("assert_output", "assert_output_contains"):
        method = getattr(result, method_name)

        with pytest.raises(ValueError) as default_args_error:
            method()

        assert type(default_args_error.value) is ValueError
        assert str(default_args_error.value) == "at least one expected output stream is required"

        with pytest.raises(ValueError) as explicit_args_error:
            method(expected_stdout=None, expected_stderr=None)

        assert type(explicit_args_error.value) is ValueError
        assert (
            str(explicit_args_error.value)
            == "at least one expected output stream is required"
        )


def test_assert_output_helpers_validate_types_in_the_specified_order():
    @click.command()
    def build_command():
        click.echo("Build 27 completed successfully")
        click.echo("Warning: artifact upload failed", err=True)

    result = CliRunner().invoke(build_command)

    class ExpectedText(str):
        pass

    for method_name in ("assert_output", "assert_output_contains"):
        method = getattr(result, method_name)

        with pytest.raises(TypeError) as stdout_type_error:
            method(expected_stdout=42, expected_stderr=object())

        assert type(stdout_type_error.value) is TypeError
        assert str(stdout_type_error.value) == "expected_stdout must be a str or None"

        with pytest.raises(TypeError) as stderr_type_error:
            method(
                expected_stdout="Build 26 completed successfully\n",
                expected_stderr=object(),
            )

        assert type(stderr_type_error.value) is TypeError
        assert str(stderr_type_error.value) == "expected_stderr must be a str or None"

        with pytest.raises(TypeError) as stderr_before_required_error:
            method(expected_stdout=None, expected_stderr=object())

        assert type(stderr_before_required_error.value) is TypeError
        assert (
            str(stderr_before_required_error.value)
            == "expected_stderr must be a str or None"
        )

        if method_name == "assert_output":
            stdout_expectation = ExpectedText("Build 27 completed successfully\n")
            stderr_expectation = ExpectedText("Warning: artifact upload failed\n")
        else:
            stdout_expectation = ExpectedText("Build 27")
            stderr_expectation = ExpectedText("artifact upload")

        assert (
            method(
                expected_stdout=stdout_expectation,
                expected_stderr=stderr_expectation,
            )
            is None
        )


def test_assert_output_failure_messages_and_stdout_comparison_precedence():
    @click.command()
    def build_command():
        click.echo("Build 27 completed successfully")
        click.echo("Warning: artifact upload failed", err=True)

    result = CliRunner().invoke(build_command)

    with pytest.raises(AssertionError) as stdout_error:
        result.assert_output(
            expected_stdout="build 27",
            expected_stderr="Warning: artifact upload failed\n",
        )

    assert type(stdout_error.value) is AssertionError
    assert str(stdout_error.value) == (
        "stdout output mismatch: expected 'build 27', "
        "got 'Build 27 completed successfully\\n'"
    )

    with pytest.raises(AssertionError) as stderr_error:
        result.assert_output(
            expected_stdout="Build 27 completed successfully\n",
            expected_stderr="Warning: artifact upload",
        )

    assert type(stderr_error.value) is AssertionError
    assert str(stderr_error.value) == (
        "stderr output mismatch: expected 'Warning: artifact upload', "
        "got 'Warning: artifact upload failed\\n'"
    )

    with pytest.raises(AssertionError) as precedence_error:
        result.assert_output(
            expected_stdout="build 27",
            expected_stderr="Warning: artifact upload",
        )

    assert type(precedence_error.value) is AssertionError
    assert str(precedence_error.value) == (
        "stdout output mismatch: expected 'build 27', "
        "got 'Build 27 completed successfully\\n'"
    )


def test_assert_output_contains_failure_messages_and_stdout_comparison_precedence():
    @click.command()
    def build_command():
        click.echo("Build 27 completed successfully")
        click.echo("Warning: artifact upload failed", err=True)

    result = CliRunner().invoke(build_command)

    with pytest.raises(AssertionError) as stdout_error:
        result.assert_output_contains(
            expected_stdout="build 27",
            expected_stderr="Warning: artifact upload failed",
        )

    assert type(stdout_error.value) is AssertionError
    assert str(stdout_error.value) == (
        "stdout output does not contain 'build 27': "
        "got 'Build 27 completed successfully\\n'"
    )

    with pytest.raises(AssertionError) as stderr_error:
        result.assert_output_contains(
            expected_stdout="Build 27",
            expected_stderr="registry unavailable",
        )

    assert type(stderr_error.value) is AssertionError
    assert str(stderr_error.value) == (
        "stderr output does not contain 'registry unavailable': "
        "got 'Warning: artifact upload failed\\n'"
    )

    with pytest.raises(AssertionError) as precedence_error:
        result.assert_output_contains(
            expected_stdout="build 27",
            expected_stderr="registry unavailable",
        )

    assert type(precedence_error.value) is AssertionError
    assert str(precedence_error.value) == (
        "stdout output does not contain 'build 27': "
        "got 'Build 27 completed successfully\\n'"
    )
