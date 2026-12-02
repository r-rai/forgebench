import click
from click.testing import CliRunner


def test_before_invoke_runs_before_callback_and_enriches_context():
    events = []

    def init_state(ctx):
        events.append("before")
        ctx.ensure_object(dict)["user"] = ctx.params["name"].upper()

    @click.command()
    @click.option("--name", default="alice")
    @click.before_invoke(init_state)
    @click.pass_context
    def greet(ctx, name):
        events.append("callback")
        click.echo(f"{ctx.obj['user']}:{name}")

    res = CliRunner().invoke(greet, ["--name", "ada"])
    assert res.exit_code == 0
    assert res.output.strip() == "ADA:ada"
    assert events == ["before", "callback"]


def test_before_invoke_usage_error_blocks_callback_and_after_hooks():
    events = []

    def guard(ctx):
        events.append("guard")
        raise click.UsageError("blocked by policy", ctx=ctx)

    def after(ctx, result, exc):
        events.append("after")

    @click.command()
    @click.before_invoke(guard)
    @click.after_invoke(after)
    def run():
        events.append("callback")

    res = CliRunner().invoke(run, [])
    assert res.exit_code == 2
    assert "blocked by policy" in res.output
    assert events == ["guard"]


def test_after_invoke_receives_result_on_success():
    captured = []

    def record_result(ctx, result, exc):
        captured.append((result, exc))

    @click.command()
    @click.after_invoke(record_result)
    def compute():
        return 42

    res = CliRunner().invoke(compute, [], standalone_mode=False)
    assert res.exit_code == 0
    assert res.return_value == 42
    assert captured == [(42, None)]


def test_after_invoke_receives_exception_on_callback_failure():
    captured = []

    def on_done(ctx, result, exc):
        captured.append((result, type(exc).__name__ if exc else None))

    @click.command()
    @click.after_invoke(on_done)
    def boom():
        raise RuntimeError("boom!")

    res = CliRunner().invoke(boom, [])
    assert res.exit_code == 1
    assert isinstance(res.exception, RuntimeError)
    assert captured == [(None, "RuntimeError")]


def test_multiple_hooks_preserve_fifo_order_above_and_below_command():
    order = []

    @click.before_invoke(lambda ctx: order.append("b0"))
    @click.after_invoke(lambda ctx, res, exc: order.append("a0"))
    @click.command()
    @click.before_invoke(lambda ctx: order.append("b1"))
    @click.before_invoke(lambda ctx: order.append("b2"))
    @click.after_invoke(lambda ctx, res, exc: order.append("a1"))
    def cmd():
        order.append("body")

    res = CliRunner().invoke(cmd, [])
    assert res.exit_code == 0
    assert order == ["b0", "b1", "b2", "body", "a0", "a1"]


def test_command_method_decorators_register_hooks():
    trace = []

    @click.command()
    def task():
        trace.append("exec")
        return "done"

    @task.before_invoke
    def _pre(ctx):
        trace.append("pre")

    @task.after_invoke
    def _post(ctx, result, exc):
        trace.append(f"post:{result}")

    res = CliRunner().invoke(task, [], standalone_mode=False)
    assert res.exit_code == 0
    assert trace == ["pre", "exec", "post:done"]
