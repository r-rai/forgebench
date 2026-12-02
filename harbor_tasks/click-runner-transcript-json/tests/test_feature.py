import json
import pytest
import click
from click.testing import CliRunner


def test_result_json_parses_valid_stdout():
    @click.command()
    @click.option("--name", default="forge")
    def status(name):
        click.echo(json.dumps({"service": name, "healthy": True}))

    res = CliRunner().invoke(status, ["--name", "click"])
    assert res.json() == {"service": "click", "healthy": True}


def test_result_json_raises_value_error_on_empty_or_invalid():
    @click.command()
    @click.option("--mode", default="empty")
    def emit(mode):
        if mode == "bad":
            click.echo("not-json")

    runner = CliRunner()
    empty_res = runner.invoke(emit, ["--mode", "empty"])
    with pytest.raises(ValueError, match="empty stdout"):
        empty_res.json()

    bad_res = runner.invoke(emit, ["--mode", "bad"])
    with pytest.raises(ValueError):
        bad_res.json()


def test_result_stdout_and_stderr_lines():
    @click.command()
    def logs():
        click.echo("line-1")
        click.echo("line-2")
        click.echo("err-1", err=True)

    res = CliRunner().invoke(logs, [])
    assert res.stdout_lines == ["line-1", "line-2"]
    assert res.stderr_lines == ["err-1"]


def test_result_assert_ok_passes_and_fails_with_context():
    @click.command()
    @click.option("--fail", is_flag=True)
    def run(fail):
        if fail:
            raise click.UsageError("bad flag combo")
        click.echo("ready")

    runner = CliRunner()
    ok_res = runner.invoke(run, []).assert_ok()
    assert ok_res.stdout.strip() == "ready"

    err_res = runner.invoke(run, ["--fail"])
    with pytest.raises(AssertionError, match="Expected exit code 0, got 2"):
        err_res.assert_ok()


def test_clirunner_invoke_json_returns_payload_or_raises():
    @click.command()
    @click.option("--count", type=int, default=3)
    @click.option("--fail", is_flag=True)
    def stats(count, fail):
        if fail:
            raise click.ClickException("stats failed")
        click.echo(json.dumps({"count": count}))

    runner = CliRunner()
    payload = runner.invoke_json(stats, ["--count", "7"])
    assert payload == {"count": 7}

    with pytest.raises(AssertionError, match="Expected exit code 0, got 1"):
        runner.invoke_json(stats, ["--fail"])


def test_clirunner_history_records_and_clears():
    @click.command("demo-cli")
    @click.argument("item")
    def demo(item):
        click.echo(item)

    runner = CliRunner()
    assert runner.history == []
    runner.invoke(demo, ["alpha"])
    runner.invoke(demo, "--help")
    assert runner.history == [
        {"prog_name": "demo-cli", "args": ["alpha"], "exit_code": 0},
        {"prog_name": "demo-cli", "args": ["--help"], "exit_code": 0},
    ]
    runner.clear_history()
    assert runner.history == []
