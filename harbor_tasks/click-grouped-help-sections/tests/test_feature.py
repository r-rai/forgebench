import click
from click.formatting import HelpFormatter
from click.testing import CliRunner


def test_grouped_help_renders_named_sections_in_order():
    @click.command()
    @click.option("--token", help="API bearer token.", help_group="Authentication")
    @click.option("--org", help="Organization slug.", help_group="Authentication")
    @click.option("--format", "fmt", help="Output format.", help_group="Output")
    def deploy(token, org, fmt):
        click.echo("ok")

    res = CliRunner().invoke(deploy, ["--help"])
    assert res.exit_code == 0
    assert "Authentication:" in res.output
    assert "Output:" in res.output
    assert res.output.index("Authentication:") < res.output.index("Output:")
    assert "--token" in res.output
    assert "--format" in res.output


def test_grouped_help_keeps_ungrouped_in_options_section():
    @click.command()
    @click.option("--verbose", is_flag=True, help="Verbose logging.")
    @click.option("--token", help="API token.", help_group="Authentication")
    def cli(verbose, token):
        click.echo("ok")

    res = CliRunner().invoke(cli, ["--help"])
    assert res.exit_code == 0
    assert "Options:" in res.output
    assert "Authentication:" in res.output
    assert res.output.index("Options:") < res.output.index("Authentication:")


def test_grouped_help_omits_hidden_group_sections():
    @click.command()
    @click.option("--debug-key", hidden=True, help_group="Internal")
    @click.option("--name", help="Target name.", help_group="General")
    def cli(debug_key, name):
        click.echo("ok")

    res = CliRunner().invoke(cli, ["--help"])
    assert res.exit_code == 0
    assert "General:" in res.output
    assert "Internal:" not in res.output


def test_grouped_help_coexists_with_default_options():
    plain_opt = click.Option(["--count"], default=1, help="Number of items.")
    assert plain_opt.help_group is None

    @click.command()
    @click.option("--count", default=1, help="Number of items.")
    @click.option("--retry", default=0, help="Retry budget.", help_group="Resilience")
    def cli(count, retry):
        click.echo(f"{count}:{retry}")

    res = CliRunner().invoke(cli, ["--help"])
    assert res.exit_code == 0
    assert "Options:\n" in res.output
    assert "--count INTEGER  Number of items." in res.output
    assert "Resilience:\n" in res.output
    assert "--retry INTEGER  Retry budget." in res.output


def test_option_to_info_dict_exposes_help_group_only_when_set():
    plain = click.Option(["--plain"])
    grouped = click.Option(["--token"], help_group="Authentication")

    assert "help_group" not in plain.to_info_dict()
    assert grouped.to_info_dict()["help_group"] == "Authentication"


def test_help_formatter_write_grouped_dl_skips_empty_groups():
    formatter = HelpFormatter()
    formatter.write_grouped_dl(
        [
            ("Empty", []),
            ("Network", [("--timeout", "Request timeout.")]),
            ("AlsoEmpty", []),
        ]
    )
    rendered = formatter.getvalue()
    assert "Empty:" not in rendered
    assert "AlsoEmpty:" not in rendered
    assert "Network:\n" in rendered
    assert "--timeout" in rendered
