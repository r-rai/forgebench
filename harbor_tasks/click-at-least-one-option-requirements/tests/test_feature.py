import pytest


def _run(cmd, args=None, **kwargs):
    """Invoke a command without standalone mode so UsageError propagates."""
    return cmd.main(
        args=list(args or []), prog_name="cli", standalone_mode=False, **kwargs
    )


def _output(result):
    """Return the combined stdout/stderr text of a CliRunner result."""
    try:
        stderr = result.stderr
    except ValueError:  # pragma: no cover - only for older click versions
        stderr = ""
    return result.output + stderr


def test_at_least_one_of_rejects_empty_option_name_list():
    import click

    with pytest.raises(TypeError) as exc_info:
        click.at_least_one_of()
    assert str(exc_info.value) == "at_least_one_of() requires at least one option name"

    with pytest.raises(TypeError) as exc_info:
        click.OptionConstraint([])
    assert str(exc_info.value) == "OptionConstraint() requires at least one option name"

    constraint = click.OptionConstraint(["--beta", "--alpha"])
    assert constraint.option_names == ("--beta", "--alpha")
    assert constraint.message is None
    assert click.OptionConstraint(["--alpha"], message="custom").message == "custom"
    assert callable(click.Command.add_option_constraint)


def test_at_least_one_of_registers_constraint_on_commands():
    import click

    def callback(alpha=None, beta=None):
        return "done"

    decorator = click.at_least_one_of("--alpha", "--beta")
    assert decorator(callback) is callback

    # Constraint below the command decorator: transferred from the function.
    @click.command()
    @click.option("--alpha")
    @click.option("--beta")
    @click.at_least_one_of("--alpha", "--beta")
    def below(alpha, beta):
        return "done"

    # Constraint above the command decorator: applied to the Command itself.
    @click.at_least_one_of("--alpha", "--beta")
    @click.command()
    @click.option("--alpha")
    @click.option("--beta")
    def above(alpha, beta):
        return "done"

    assert isinstance(below, click.Command)
    assert isinstance(above, click.Command)
    assert len(below.option_constraints) == 1
    assert len(above.option_constraints) == 1
    assert below.option_constraints[0].option_names == ("--alpha", "--beta")
    assert above.option_constraints[0].option_names == ("--alpha", "--beta")

    # Applied to an existing Command instance.
    cmd = click.Command(
        "thing", params=[click.Option(["--alpha"]), click.Option(["--beta"])]
    )
    result = click.at_least_one_of("--alpha", "--beta")(cmd)
    assert result is cmd
    assert len(cmd.option_constraints) == 1

    # The public list is empty by default.
    assert click.Command("empty").option_constraints == []


def test_constraint_failure_reports_usage_error():
    import click

    @click.command()
    @click.option("--alpha")
    @click.option("--beta")
    @click.at_least_one_of("--alpha", "--beta")
    def cli(alpha, beta):
        return "done"

    with pytest.raises(click.UsageError) as exc_info:
        _run(cli)

    error = exc_info.value
    assert error.message.startswith(
        "At least one of the following options must be provided: --alpha, --beta"
    )
    assert "must be provided" in error.message
    assert error.exit_code == 2

    @click.command()
    @click.option("--alpha")
    @click.at_least_one_of("--alpha", message="Specify --alpha to continue.")
    def custom(alpha):
        return "done"

    with pytest.raises(click.UsageError) as exc_info:
        _run(custom)

    assert exc_info.value.message == "Specify --alpha to continue."
    assert exc_info.value.exit_code == 2


def test_constraint_referencing_unknown_option_fails():
    import click

    with pytest.raises(click.UsageError) as exc_info:

        @click.command()
        @click.option("--alpha")
        @click.at_least_one_of("--nope")
        def cli(alpha):
            return "done"

        _run(cli)

    error = exc_info.value
    assert "Unknown option '--nope' in option constraint" in error.message
    assert error.exit_code == 2


def test_provided_option_sources_are_detected(monkeypatch):
    import click
    from click.testing import CliRunner

    # A value given on the command line counts as provided.
    @click.command()
    @click.option("--alpha")
    @click.option("--beta")
    @click.at_least_one_of("--alpha", "--beta")
    def from_command_line(alpha, beta):
        return "done"

    assert _run(from_command_line, ["--alpha", "value"]) == "done"

    # A value taken from the environment counts as provided.
    @click.command()
    @click.option("--alpha", envvar="MARS_ALPHA")
    @click.at_least_one_of("--alpha")
    def from_environment(alpha):
        return "done"

    monkeypatch.setenv("MARS_ALPHA", "from-env")
    assert _run(from_environment) == "done"

    # A default value does not count as provided.
    @click.command()
    @click.option("--alpha", default="fallback")
    @click.at_least_one_of("--alpha")
    def from_default(alpha):
        return "done"

    with pytest.raises(click.UsageError) as exc_info:
        _run(from_default)
    assert "must be provided" in exc_info.value.message

    # A default_map value does not count as provided.
    @click.command()
    @click.option("--alpha")
    @click.at_least_one_of("--alpha")
    def from_default_map(alpha):
        return "done"

    with pytest.raises(click.UsageError) as exc_info:
        _run(from_default_map, default_map={"alpha": "mapped"})
    assert "must be provided" in exc_info.value.message

    # A prompted value does not count as provided.
    @click.command()
    @click.option("--alpha", prompt="Alpha")
    @click.at_least_one_of("--alpha")
    def from_prompt(alpha):
        return "done"

    runner = CliRunner()
    result = runner.invoke(from_prompt, [], input="typed\n")
    assert result.exit_code == 2
    assert "must be provided" in _output(result)

    # A boolean flag counts as provided when it is given on the command line.
    @click.command()
    @click.option("--cache/--no-cache", default=True)
    @click.at_least_one_of("--no-cache")
    def from_flag(cache):
        return "done"

    assert _run(from_flag, ["--no-cache"]) == "done"


def test_constraint_error_prints_usage_and_help_hint():
    import click
    from click.testing import CliRunner

    @click.command()
    @click.option("--alpha")
    @click.option("--beta")
    @click.at_least_one_of("--alpha", "--beta")
    def cli(alpha, beta):
        return "done"

    runner = CliRunner()
    result = runner.invoke(cli, [])
    assert result.exit_code == 2

    output = _output(result)
    assert "Error:" in output
    assert "must be provided" in output
    assert "Usage:" in output
    assert "--help" in output


def test_constraint_validation_order_and_resilient_parsing():
    import click

    # A missing required parameter is reported before a broken constraint.
    @click.command()
    @click.option("--required", required=True)
    @click.option("--alpha")
    @click.option("--beta")
    @click.at_least_one_of("--alpha", "--beta")
    def missing_param(required, alpha, beta):
        return "done"

    with pytest.raises(click.MissingParameter) as exc_info:
        _run(missing_param)

    message = exc_info.value.format_message()
    assert "--required" in message
    assert "must be provided" not in message

    # A broken constraint is reported before unexpected extra arguments.
    @click.command()
    @click.option("--alpha")
    @click.option("--beta")
    @click.at_least_one_of("--alpha", "--beta")
    def extra_args(alpha, beta):
        return "done"

    with pytest.raises(click.UsageError) as exc_info:
        _run(extra_args, ["unexpected"])

    assert "must be provided" in exc_info.value.message
    assert "unexpected extra argument" not in exc_info.value.message

    # Resilient parsing never triggers constraint errors.
    ctx = missing_param.make_context("cli", [], resilient_parsing=True)
    assert ctx.resilient_parsing is True


def test_group_subcommand_and_stacked_constraints():
    import click
    from click.testing import CliRunner

    @click.group()
    def cli():
        return "group"

    @cli.command()
    @click.option("--alpha")
    @click.option("--beta")
    @click.at_least_one_of("--alpha", "--beta")
    def sub(alpha, beta):
        return "sub"

    runner = CliRunner()
    result = runner.invoke(cli, ["sub"])
    assert result.exit_code == 2
    assert "must be provided" in _output(result)

    result = runner.invoke(cli, ["sub", "--alpha", "value"])
    assert result.exit_code == 0

    # Stacked decorators register several independent constraints.
    @click.command()
    @click.option("--alpha")
    @click.option("--beta")
    @click.option("--gamma")
    @click.at_least_one_of("--alpha", "--beta")
    @click.at_least_one_of("--beta", "--gamma")
    def stacked(alpha, beta, gamma):
        return "done"

    assert len(stacked.option_constraints) == 2
    assert _run(stacked, ["--beta", "value"]) == "done"

    with pytest.raises(click.UsageError) as exc_info:
        _run(stacked, ["--alpha", "value"])
    assert exc_info.value.message.startswith(
        "At least one of the following options must be provided: --beta, --gamma"
    )

    # Constraints are validated in registration order.
    ordered = click.Command(
        "ordered", params=[click.Option(["--alpha"]), click.Option(["--beta"])]
    )
    first = click.OptionConstraint(["--alpha", "--beta"])
    second = click.OptionConstraint(["--beta"])
    ordered.add_option_constraint(first)
    ordered.add_option_constraint(second)
    assert ordered.option_constraints == [first, second]

    with pytest.raises(click.UsageError) as exc_info:
        _run(ordered)
    assert exc_info.value.message.startswith(
        "At least one of the following options must be provided: --alpha, --beta"
    )
