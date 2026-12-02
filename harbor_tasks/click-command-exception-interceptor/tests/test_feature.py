import inspect
import typing as t

import click
import pytest
from click.exceptions import Abort
from click.exceptions import ClickException
from click.exceptions import Exit
from click.exceptions import UsageError
from click.testing import CliRunner


def test_on_exception_public_registration_contract():
    command = click.Command("plain")
    signature = inspect.signature(click.Command.on_exception)

    assert tuple(signature.parameters) == ("self", "func")
    assert signature.parameters["func"].kind is inspect.Parameter.POSITIONAL_OR_KEYWORD
    assert signature.parameters["func"].default is inspect.Parameter.empty

    expected = t.Callable[[click.Context, Exception], Exception | None]
    hints = t.get_type_hints(click.Command.on_exception)
    assert hints == {"func": expected, "return": expected}

    with pytest.raises(TypeError):
        command.on_exception()

    with pytest.raises(TypeError) as error:
        command.on_exception(None)
    assert str(error.value) == "error handler must be callable"

    context = click.Context(command)
    before_params = list(command.get_params(context))
    before_info = command.to_info_dict(context)
    before_help = command.get_help(context)

    def handler(ctx, exc):
        return None

    assert command.on_exception(handler) is handler
    assert list(command.get_params(context)) == before_params
    assert command.to_info_dict(context) == before_info
    assert command.get_help(context) == before_help


def test_interceptors_run_in_order_and_none_re_raises_original():
    original = RuntimeError("original failure")
    calls = []

    def fail():
        raise original

    command = click.Command("failing", callback=fail)

    @command.on_exception
    def handler(ctx, exc, /):
        calls.append(("handler", exc))
        return None

    command.on_exception(handler)

    def other_handler(ctx, exc, /):
        calls.append(("other", exc))
        return None

    command.on_exception(other_handler)

    with pytest.raises(RuntimeError) as error:
        command.main(args=[], standalone_mode=False)

    assert error.value is original
    assert calls == [
        ("handler", original),
        ("handler", original),
        ("other", original),
    ]


def test_replacement_invalid_return_and_handler_failure():
    original = RuntimeError("original failure")
    replacement = RuntimeError("replacement failure")
    events = []

    def fail():
        context = click.get_current_context()
        context.call_on_close(lambda: events.append("close"))
        raise original

    def replacement_handler(ctx, exc, /):
        events.append("handler")
        assert exc is original
        return replacement

    def skipped_handler(ctx, exc, /):
        events.append("skipped")
        return None

    command = click.Command("replacement", callback=fail)
    command.on_exception(replacement_handler)
    command.on_exception(skipped_handler)

    with pytest.raises(RuntimeError) as error:
        command.main(args=[], standalone_mode=False)

    assert error.value is replacement
    assert error.value.__cause__ is original
    assert events == ["handler", "close"]

    invalid_original = RuntimeError("invalid return original")

    def invalid_command_callback():
        raise invalid_original

    invalid_command = click.Command("invalid", callback=invalid_command_callback)

    def invalid_handler(ctx, exc, /):
        return "not an exception"

    invalid_command.on_exception(invalid_handler)

    with pytest.raises(TypeError) as error:
        invalid_command.main(args=[], standalone_mode=False)

    assert str(error.value) == "error handler must return an exception or None"

    handler_original = RuntimeError("handler original")
    handler_failure = RuntimeError("handler failure")
    handler_events = []

    def fail_for_handler_error():
        context = click.get_current_context()
        context.call_on_close(lambda: handler_events.append("close"))
        raise handler_original

    def raising_handler(ctx, exc, /):
        handler_events.append("handler")
        raise handler_failure

    def never_called(ctx, exc, /):
        handler_events.append("never")
        return None

    handler_command = click.Command("handler-error", callback=fail_for_handler_error)
    handler_command.on_exception(raising_handler)
    handler_command.on_exception(never_called)

    with pytest.raises(RuntimeError) as error:
        handler_command.main(args=[], standalone_mode=False)

    assert error.value is handler_failure
    assert handler_events == ["handler", "close"]


def test_only_exception_subclasses_are_intercepted():
    exceptions = [
        RuntimeError("runtime"),
        ClickException("click"),
        UsageError("usage"),
        Abort(),
        Exit(3),
    ]

    for original in exceptions:
        callback_contexts = []
        handler_calls = []

        def callback():
            callback_contexts.append(click.get_current_context())
            raise original

        def handler(ctx, exc, /):
            handler_calls.append(
                (ctx, click.get_current_context(), exc)
            )
            return None

        command = click.Command("exception", callback=callback)
        command.on_exception(handler)
        context = command.make_context("exception", [])

        with pytest.raises(type(original)) as error:
            with context:
                command.invoke(context)

        assert error.value is original
        assert callback_contexts == [context]
        assert len(handler_calls) == 1
        handler_context, current_context, received = handler_calls[0]
        assert handler_context is context
        assert current_context is context
        assert received is original

    class CustomBaseException(BaseException):
        pass

    for original in [
        KeyboardInterrupt(),
        SystemExit(4),
        CustomBaseException(),
    ]:
        calls = []

        def callback():
            raise original

        def handler(ctx, exc, /):
            calls.append(exc)
            return None

        command = click.Command("base-exception", callback=callback)
        command.on_exception(handler)
        context = command.make_context("base-exception", [])

        with pytest.raises(type(original)) as error:
            with context:
                command.invoke(context)

        assert error.value is original
        assert calls == []


def test_group_and_child_interceptor_scopes_are_independent():
    group_calls = []
    child_calls = []

    def group_callback():
        group_calls.append("group")

    def child_callback():
        child_calls.append("child")
        raise RuntimeError("child failure")

    group = click.Group(
        "root",
        callback=group_callback,
        invoke_without_command=True,
    )
    child = click.Command("child", callback=child_callback)
    group.add_command(child)

    def group_handler(ctx, exc, /):
        group_calls.append("group-handler")
        return None

    def child_handler(ctx, exc, /):
        child_calls.append("child-handler")
        return None

    group.on_exception(group_handler)
    child.on_exception(child_handler)

    with pytest.raises(RuntimeError):
        group.main(args=["child"], standalone_mode=False)

    assert group_calls == ["group"]
    assert child_calls == ["child", "child-handler"]

    group_failure_calls = []
    child_failure_calls = []

    def failing_group_callback():
        group_failure_calls.append("group")
        raise RuntimeError("group failure")

    def child_that_must_not_run():
        child_failure_calls.append("child")

    failing_group = click.Group(
        "root",
        callback=failing_group_callback,
        invoke_without_command=True,
    )
    failing_child = click.Command("child", callback=child_that_must_not_run)
    failing_group.add_command(failing_child)

    def failing_group_handler(ctx, exc, /):
        group_failure_calls.append("group-handler")
        return None

    def failing_child_handler(ctx, exc, /):
        child_failure_calls.append("child-handler")
        return None

    failing_group.on_exception(failing_group_handler)
    failing_child.on_exception(failing_child_handler)

    with pytest.raises(RuntimeError):
        failing_group.main(args=["child"], standalone_mode=False)

    assert group_failure_calls == ["group", "group-handler"]
    assert child_failure_calls == []


def test_non_callback_boundaries_and_standalone_replacement():
    calls = []

    def handler(ctx, exc, /):
        calls.append(exc)
        return None

    normal = click.Command("normal", callback=lambda: None)
    normal.on_exception(handler)
    assert normal.main(args=[], standalone_mode=False) is None
    assert calls == []

    parsing = click.Command(
        "parsing",
        params=[click.Argument(["value"])],
        callback=lambda: None,
    )
    parsing.on_exception(handler)
    with pytest.raises(UsageError):
        parsing.main(args=[], standalone_mode=False)
    assert calls == []

    help_command = click.Command("help", callback=lambda: None)
    help_command.on_exception(handler)
    with pytest.raises(Exit):
        help_command.make_context("help", ["--help"])
    assert calls == []

    @click.command()
    @click.version_option("1.2")
    def version_command():
        pass

    version_command.on_exception(handler)
    with pytest.raises(Exit):
        version_command.make_context("version", ["--version"])
    assert calls == []

    def eager_callback(ctx, param, value):
        raise RuntimeError("eager failure")

    eager = click.Command(
        "eager",
        params=[
            click.Option(
                ["--eager"],
                is_flag=True,
                is_eager=True,
                callback=eager_callback,
            )
        ],
        callback=lambda: None,
    )
    eager.on_exception(handler)
    with pytest.raises(RuntimeError):
        eager.make_context("eager", ["--eager"])
    assert calls == []

    completion = click.Command("completion", callback=lambda: None)
    completion.on_exception(handler)
    completion_context = click.Context(completion)
    assert completion.shell_complete(completion_context, "") == []
    assert calls == []

    class BrokenBeforeCallback(click.Command):
        def invoke(self, ctx):
            raise RuntimeError("before callback")

    broken = BrokenBeforeCallback("broken", callback=lambda: None)
    broken.on_exception(handler)
    with pytest.raises(RuntimeError):
        broken.main(args=[], standalone_mode=False)
    assert calls == []

    original = RuntimeError("original failure")
    replacement = ClickException("replacement message")

    def standalone_callback():
        raise original

    standalone_command = click.Command("standalone", callback=standalone_callback)

    def replacement_handler(ctx, exc, /):
        assert exc is original
        return replacement

    standalone_command.on_exception(replacement_handler)
    result = CliRunner().invoke(standalone_command, [])

    assert result.exit_code == 1
    rendered = result.output
    if hasattr(result, "stderr"):
        rendered += result.stderr
    assert "Error: replacement message" in rendered
