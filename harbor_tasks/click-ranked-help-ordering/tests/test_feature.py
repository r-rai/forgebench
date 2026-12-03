"""Behavioral tests for ranked help definition lists."""

import click
import pytest
from click.formatting import HelpFormatter
from click.testing import CliRunner


def _option_flags(help_text):
    """Return the option flags of a help page in the order they are listed."""
    flags = []

    for line in help_text.splitlines():
        stripped = line.strip()

        if stripped.startswith("--"):
            flags.append(stripped.split()[0])

    return flags


def _command_names(help_text):
    """Return the subcommand names of a group help page, in listed order."""
    lines = help_text.splitlines()
    names = []

    try:
        index = lines.index("Commands:")
    except ValueError:
        return names

    for line in lines[index + 1 :]:
        stripped = line.strip()

        if not stripped:
            continue

        if not line.startswith(" "):
            break

        names.append(stripped.split()[0])

    return names


def test_write_ranked_dl_sorts_rows_stably_and_matches_write_dl():
    rows = [
        ("--alpha", "Alpha option."),
        ("--bravo", "Bravo option."),
        ("--charlie", "Charlie option."),
        ("--delta", "Delta option."),
    ]
    priorities = [5, -3, 5, 0]

    formatter = HelpFormatter(width=78)
    assert formatter.write_ranked_dl(rows, priorities) is None

    rendered = formatter.getvalue()
    listed = [
        line.strip().split()[0]
        for line in rendered.splitlines()
        if line.strip().startswith("--")
    ]

    # Negative first, then zero, then positive. Equal ranks keep their
    # original relative order, so "--alpha" stays before "--charlie".
    assert listed == ["--bravo", "--delta", "--alpha", "--charlie"]

    # The sorted rows are rendered exactly like ``write_dl`` renders them.
    sorted_rows = [rows[1], rows[3], rows[0], rows[2]]
    reference = HelpFormatter(width=78)
    reference.write_dl(sorted_rows)
    assert rendered == reference.getvalue()

    # The method renders rows only, it does not add a section heading.
    assert "Options:" not in rendered


def test_write_ranked_dl_rejects_invalid_priorities_before_writing():
    rows = [
        ("--alpha", "Alpha option."),
        ("--bravo", "Bravo option."),
        ("--charlie", "Charlie option."),
    ]

    for invalid in ("high", True, 1.5):
        formatter = HelpFormatter(width=78)

        with pytest.raises(TypeError) as excinfo:
            formatter.write_ranked_dl(rows, [0, invalid, 0])

        assert str(excinfo.value) == "help_order values must be integers"
        # Nothing is written when the input is invalid.
        assert formatter.getvalue() == ""

    formatter = HelpFormatter(width=78)

    with pytest.raises(ValueError) as excinfo:
        formatter.write_ranked_dl(rows, [0, 0])

    assert str(excinfo.value) == "priority count must match row count"
    assert formatter.getvalue() == ""

    formatter = HelpFormatter(width=78)

    with pytest.raises(ValueError) as excinfo:
        formatter.write_ranked_dl(rows, [0, 0, 0, 0])

    assert str(excinfo.value) == "priority count must match row count"
    assert formatter.getvalue() == ""

    # Empty input produces no output at all.
    formatter = HelpFormatter(width=78)
    formatter.write_ranked_dl([], [])
    assert formatter.getvalue() == ""


def test_write_ranked_dl_column_options_are_keyword_only():
    rows = [
        ("--a-very-long-option-name", "Long option name."),
        ("--bravo", "Bravo option."),
    ]
    priorities = [1, 0]

    formatter = HelpFormatter(width=78)

    with pytest.raises(TypeError):
        formatter.write_ranked_dl(rows, priorities, 30, 2)

    formatter = HelpFormatter(width=78)
    formatter.write_ranked_dl(rows, priorities, col_max=10, col_spacing=4)

    reference = HelpFormatter(width=78)
    reference.write_dl([rows[1], rows[0]], col_max=10, col_spacing=4)

    assert formatter.getvalue() == reference.getvalue()


def test_option_and_command_help_order_validation_and_property():
    for invalid in (True, False, 1.5, "1"):
        with pytest.raises(TypeError) as excinfo:
            click.Option(["--alpha"], help_order=invalid)

        assert str(excinfo.value) == "help_order must be an integer"

        with pytest.raises(TypeError) as excinfo:
            click.Command("alpha", help_order=invalid)

        assert str(excinfo.value) == "help_order must be an integer"

        with pytest.raises(TypeError) as excinfo:
            click.Group("alpha", help_order=invalid)

        assert str(excinfo.value) == "help_order must be an integer"

        with pytest.raises(TypeError) as excinfo:
            click.CommandCollection("alpha", help_order=invalid)

        assert str(excinfo.value) == "help_order must be an integer"

    option = click.Option(["--alpha"], help_order=-3)
    assert option.help_order == -3
    assert click.Option(["--alpha"]).help_order == 0

    command = click.Command("alpha", help_order=7)
    assert command.help_order == 7
    assert click.Command("alpha").help_order == 0

    group = click.Group("alpha", help_order=2)
    assert group.help_order == 2

    collection = click.CommandCollection("alpha", help_order=4)
    assert collection.help_order == 4

    # The value is exposed through a read-only property.
    with pytest.raises(AttributeError):
        option.help_order = 5

    with pytest.raises(AttributeError):
        command.help_order = 5


def test_help_order_ranks_options_in_help_output():
    runner = CliRunner()

    @click.command("cli")
    @click.version_option("1.0")
    @click.option("--zulu", help="Zulu option.", help_order=10)
    @click.option("--alpha", help="Alpha option.")
    @click.option("--negative", help="Negative option.", help_order=-5)
    @click.option("--secret", help="Secret option.", hidden=True, help_order=-100)
    def cli(zulu, alpha, negative, secret):
        """Command summary."""

    result = runner.invoke(cli, ["--help"])
    assert result.exit_code == 0

    # Negative rank first, then the zero ranked options in their original
    # order (version, alpha, --help), then the positively ranked option.
    assert _option_flags(result.output) == [
        "--negative",
        "--version",
        "--alpha",
        "--help",
        "--zulu",
    ]

    # A hidden option is never revealed by a rank.
    assert "--secret" not in result.output


def test_help_order_ranks_subcommands_in_help_output():
    runner = CliRunner()

    @click.group("cli")
    def cli():
        """Group summary."""

    @cli.command("zulu")
    def zulu():
        """Zulu command."""

    @cli.command("alpha", help_order=10)
    def alpha():
        """Alpha command."""

    @cli.command("negative", help_order=-5)
    def negative():
        """Negative command."""

    @cli.command("secret", hidden=True, help_order=-100)
    def secret():
        """Secret command."""

    result = runner.invoke(cli, ["--help"])
    assert result.exit_code == 0

    assert _command_names(result.output) == ["negative", "zulu", "alpha"]

    # A hidden command is never revealed by a rank.
    assert "secret" not in result.output


def test_group_help_order_does_not_change_child_ordering():
    runner = CliRunner()

    parent = click.Group("parent")

    @parent.group("late", help_order=5)
    def late():
        """Late group."""

    @parent.group("early")
    def early():
        """Early group."""

    @late.command("zeta")
    def zeta():
        """Zeta command."""

    @late.command("alpha")
    def alpha():
        """Alpha command."""

    # The group's own rank decides where the group shows up under its parent.
    parent_result = runner.invoke(parent, ["--help"])
    assert parent_result.exit_code == 0
    assert _command_names(parent_result.output) == ["early", "late"]

    # The rank of the group does not reorder the group's own children.
    child_result = runner.invoke(late, ["--help"])
    assert child_result.exit_code == 0
    assert _command_names(child_result.output) == ["alpha", "zeta"]

    class OrderedGroup(click.Group):
        def list_commands(self, ctx):
            return ["zulu", "alpha"]

    ordered = OrderedGroup("ordered")

    @ordered.command("alpha")
    def ordered_alpha():
        """Alpha command."""

    @ordered.command("zulu")
    def ordered_zulu():
        """Zulu command."""

    ordered_result = runner.invoke(ordered, ["--help"])
    assert ordered_result.exit_code == 0
    # A custom listing order is the baseline and is kept for equal ranks.
    assert _command_names(ordered_result.output) == ["zulu", "alpha"]


def test_default_help_order_preserves_help_output_and_parsing():
    runner = CliRunner()

    @click.command("cli")
    @click.option("--alpha", help="Alpha option.", default="a")
    @click.option("--bravo", help="Bravo option.", default="b")
    def default_cli(alpha, bravo):
        """Command summary."""
        click.echo(f"{alpha}:{bravo}")

    @click.command("cli")
    @click.option("--alpha", help="Alpha option.", default="a", help_order=0)
    @click.option("--bravo", help="Bravo option.", default="b", help_order=0)
    def zero_cli(alpha, bravo):
        """Command summary."""
        click.echo(f"{alpha}:{bravo}")

    default_result = runner.invoke(default_cli, ["--help"])
    zero_result = runner.invoke(zero_cli, ["--help"])

    assert default_result.exit_code == 0
    assert zero_result.exit_code == 0

    # Explicit zero ranks render byte-for-byte the same help page.
    assert zero_result.output == default_result.output
    assert _option_flags(default_result.output) == ["--alpha", "--bravo", "--help"]

    # Ranking does not change parsing or default values.
    parsed = runner.invoke(zero_cli, ["--alpha", "one", "--bravo", "two"])
    assert parsed.exit_code == 0
    assert parsed.output == "one:two\n"

    defaulted = runner.invoke(zero_cli, [])
    assert defaulted.exit_code == 0
    assert defaulted.output == "a:b\n"
