import pytest
import click
from click.testing import CliRunner


def test_mutually_exclusive_rejects_two_commandline_options():
    @click.command()
    @click.option("--json-out", is_flag=True)
    @click.option("--csv-out", is_flag=True)
    @click.mutually_exclusive("json_out", "csv_out")
    def export(json_out, csv_out):
        click.echo(f"{json_out}:{csv_out}")

    res = CliRunner().invoke(export, ["--json-out", "--csv-out"])
    assert res.exit_code == 2
    assert "mutually exclusive" in res.output.lower()
    assert "json_out" in res.output
    assert "csv_out" in res.output


def test_mutually_exclusive_required_rejects_zero_options():
    @click.command()
    @click.option("--json-out", is_flag=True)
    @click.option("--csv-out", is_flag=True)
    @click.mutually_exclusive("json_out", "csv_out", required=True)
    def export(json_out, csv_out):
        click.echo("ok")

    res = CliRunner().invoke(export, [])
    assert res.exit_code == 2
    assert "at least one of" in res.output.lower()


def test_mutually_exclusive_ignores_default_values():
    @click.command()
    @click.option("--json-out", default=False, is_flag=True)
    @click.option("--csv-out", default=True, is_flag=True)
    @click.mutually_exclusive("json_out", "csv_out")
    def export(json_out, csv_out):
        click.echo(f"{json_out}:{csv_out}")

    res = CliRunner().invoke(export, ["--json-out"])
    assert res.exit_code == 0
    assert res.output.strip() == "True:True"


def test_mutually_exclusive_works_above_command_decorator():
    @click.mutually_exclusive("alpha", "beta")
    @click.command()
    @click.option("--alpha", is_flag=True)
    @click.option("--beta", is_flag=True)
    def cmd(alpha, beta):
        click.echo("ok")

    assert hasattr(cmd, "constraint_groups")
    assert len(cmd.constraint_groups) == 1
    res = CliRunner().invoke(cmd, ["--alpha", "--beta"])
    assert res.exit_code == 2


def test_mutually_exclusive_requires_at_least_two_names():
    with pytest.raises(ValueError):
        click.mutually_exclusive("only_one")


def test_mutually_exclusive_allows_single_option_and_help_with_required():
    @click.command()
    @click.option("--json-out", is_flag=True, help="Emit JSON output.")
    @click.option("--csv-out", is_flag=True, help="Emit CSV output.")
    @click.mutually_exclusive("json_out", "csv_out", required=True)
    def export(json_out, csv_out):
        click.echo(f"{json_out}:{csv_out}")

    ok_res = CliRunner().invoke(export, ["--csv-out"])
    assert ok_res.exit_code == 0
    assert ok_res.output.strip() == "False:True"

    help_res = CliRunner().invoke(export, ["--help"])
    assert help_res.exit_code == 0
    assert "--json-out" in help_res.output
    assert "--csv-out" in help_res.output
