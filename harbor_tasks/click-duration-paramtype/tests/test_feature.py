from datetime import timedelta
import pytest
import click
from click.testing import CliRunner


def test_duration_parses_composite_and_single_units():
    @click.command()
    @click.option("--ttl", type=click.Duration())
    def run(ttl):
        click.echo(f"{ttl.total_seconds():.3f}")

    res = CliRunner().invoke(run, ["--ttl", "1h30m"])
    assert res.exit_code == 0
    assert res.output.strip() == "5400.000"

    res_ms = CliRunner().invoke(run, ["--ttl", "2d 250ms"])
    assert res_ms.exit_code == 0
    assert res_ms.output.strip() == "172800.250"

    res_week = CliRunner().invoke(run, ["--ttl", "1w"])
    assert res_week.exit_code == 0
    assert res_week.output.strip() == "604800.000"


def test_duration_accepts_timedelta_passthrough():
    dur = click.Duration(min_seconds=10, max_seconds=120)
    out = dur.convert(timedelta(seconds=45), None, None)
    assert out == timedelta(seconds=45)

    with pytest.raises(click.BadParameter):
        dur.convert(timedelta(seconds=-5), None, None)


def test_duration_rejects_empty_negative_and_invalid_syntax():
    @click.command()
    @click.option("--ttl", type=click.Duration())
    def run(ttl):
        click.echo(ttl)

    for bad in ["", "   ", "-10s", "5y", "abc", "10s extra"]:
        res = CliRunner().invoke(run, ["--ttl", bad])
        assert res.exit_code == 2


def test_duration_enforces_min_and_max_bounds():
    with pytest.raises(ValueError):
        click.Duration(min_seconds=60, max_seconds=10)

    @click.command()
    @click.option("--ttl", type=click.Duration(min_seconds=30, max_seconds=300))
    def run(ttl):
        click.echo(int(ttl.total_seconds()))

    too_short = CliRunner().invoke(run, ["--ttl", "5s"])
    assert too_short.exit_code == 2
    assert "minimum" in too_short.output.lower()

    too_long = CliRunner().invoke(run, ["--ttl", "10m"])
    assert too_long.exit_code == 2
    assert "maximum" in too_long.output.lower()

    ok = CliRunner().invoke(run, ["--ttl", "2m"])
    assert ok.exit_code == 0
    assert ok.output.strip() == "120"


def test_duration_shell_complete_filters_prefix_and_bounds():
    param_type = click.Duration(min_seconds=30, max_seconds=3600)
    cmd = click.Command("run")
    ctx = click.Context(cmd)
    opt = click.Option(["--ttl"], type=param_type)

    all_items = [item.value for item in param_type.shell_complete(ctx, opt, "")]
    assert "5s" not in all_items
    assert "1d" not in all_items
    assert "30s" in all_items
    assert "1h" in all_items

    one_items = [item.value for item in param_type.shell_complete(ctx, opt, "1")]
    assert one_items == ["1m", "15m", "1h"]


def test_duration_metavar_and_info_dict():
    param_type = click.Duration(min_seconds=5, max_seconds=600)
    cmd = click.Command("run")
    ctx = click.Context(cmd)
    opt = click.Option(["--ttl"], type=param_type)

    assert param_type.get_metavar(opt, ctx) == "[DURATION]"
    info = param_type.to_info_dict()
    assert info["name"] == "duration"
    assert info["min_seconds"] == 5
    assert info["max_seconds"] == 600
