import click
import click.core as click_core
import pytest


def test_invocation_scope_defaults_read_only_properties_and_public_exports():
    assert click.InvocationScope is click_core.InvocationScope
    assert click.get_invocation_scope is click_core.get_invocation_scope

    scope = click.InvocationScope()

    assert scope.parent is None
    assert scope.closed is False
    assert scope.errors == ()
    assert click.get_invocation_scope() is None

    other_scope = click.InvocationScope()

    with pytest.raises(AttributeError):
        scope.parent = other_scope

    with pytest.raises(AttributeError):
        scope.closed = True

    with pytest.raises(AttributeError):
        scope.errors = ()


def test_call_on_close_registration_contract_and_duplicate_callbacks():
    scope = click.InvocationScope()
    release_count = []

    def release_resource():
        release_count.append(len(release_count) + 1)
        return {"released": "alpha_item"}

    assert scope.call_on_close(release_resource) is release_resource
    assert scope.call_on_close(release_resource) is release_resource

    with pytest.raises(TypeError) as exc_info:
        scope.call_on_close(object())

    assert str(exc_info.value) == "Invocation close callback must be callable."

    with scope:
        assert click.get_invocation_scope() is scope
        assert scope.call_on_close(release_resource) is release_resource

    assert release_count == [1, 2, 3]
    assert scope.closed is True

    with pytest.raises(RuntimeError) as exc_info:
        scope.call_on_close(release_resource)

    assert str(exc_info.value) == (
        "Cannot register a close callback on a closed invocation scope."
    )

    scope.close()
    assert release_count == [1, 2, 3]


def test_close_runs_every_finalizer_in_reverse_and_records_exceptions():
    class FinalizerBaseException(BaseException):
        pass

    scope = click.InvocationScope()
    execution_order = []
    registration_errors = []
    database_error = ValueError("release database connection")
    audit_error = FinalizerBaseException("stop audit worker")

    def database_finalizer():
        execution_order.append("database")
        assert scope.closed is True
        raise database_error

    def audit_finalizer():
        execution_order.append("audit")
        assert scope.closed is True
        raise audit_error

    def recursive_finalizer():
        execution_order.append("recursive")
        assert scope.closed is True
        scope.close()

    def registration_finalizer():
        execution_order.append("registration")
        assert scope.closed is True

        try:
            scope.call_on_close(database_finalizer)
        except RuntimeError as exc:
            registration_errors.append(str(exc))

    scope.call_on_close(database_finalizer)
    scope.call_on_close(audit_finalizer)
    scope.call_on_close(recursive_finalizer)
    scope.call_on_close(registration_finalizer)

    with pytest.raises(FinalizerBaseException) as exc_info:
        scope.close()

    assert exc_info.value is audit_error
    assert execution_order == ["registration", "recursive", "audit", "database"]
    assert registration_errors == [
        "Cannot register a close callback on a closed invocation scope."
    ]
    assert scope.closed is True
    assert scope.errors == (audit_error, database_error)

    scope.close()
    assert execution_order == ["registration", "recursive", "audit", "database"]
    assert scope.errors == (audit_error, database_error)


def test_manual_nested_scopes_capture_parents_and_restore_visibility():
    outer = click.InvocationScope()
    inner = click.InvocationScope()
    direct = click.InvocationScope()
    closed_scope = click.InvocationScope()
    visibility = []
    inner_error = RuntimeError("release pipeline resources")

    def outer_finalizer():
        visibility.append(("outer", click.get_invocation_scope()))

    def inner_finalizer():
        visibility.append(("inner", click.get_invocation_scope()))
        raise inner_error

    outer.call_on_close(outer_finalizer)
    inner.call_on_close(inner_finalizer)

    with outer:
        assert outer.parent is None
        assert click.get_invocation_scope() is outer
        assert inner.parent is None

        with pytest.raises(RuntimeError) as exc_info:
            with inner:
                assert inner.parent is outer
                assert click.get_invocation_scope() is inner

                with pytest.raises(RuntimeError) as reenter_info:
                    inner.__enter__()

                assert str(reenter_info.value) == (
                    "Invocation scopes cannot be re-entered."
                )

        assert exc_info.value is inner_error
        assert click.get_invocation_scope() is outer
        assert inner.closed is True
        assert inner.errors == (inner_error,)

    assert click.get_invocation_scope() is None
    assert visibility == [("inner", inner), ("outer", outer)]

    assert direct.__enter__() is direct
    assert direct.__exit__(None, None, None) is False
    assert direct.closed is True
    assert click.get_invocation_scope() is None

    closed_scope.close()
    with pytest.raises(RuntimeError) as exc_info:
        closed_scope.__enter__()

    assert str(exc_info.value) == "Invocation scopes cannot be re-entered."


def test_exit_preserves_body_errors_and_applies_close_errors_after_success():
    outer = click.InvocationScope()
    failing_scope = click.InvocationScope()
    body_error = RuntimeError("callback failed while syncing records")
    finalizer_error = ValueError("release database connection")
    execution_order = []

    def database_finalizer():
        execution_order.append("database")
        raise finalizer_error

    def audit_finalizer():
        execution_order.append("audit")

    failing_scope.call_on_close(database_finalizer)
    failing_scope.call_on_close(audit_finalizer)

    with outer:
        with pytest.raises(RuntimeError) as exc_info:
            with failing_scope:
                assert click.get_invocation_scope() is failing_scope
                raise body_error

        assert exc_info.value is body_error
        assert click.get_invocation_scope() is outer

    assert failing_scope.parent is outer
    assert failing_scope.closed is True
    assert failing_scope.errors == (finalizer_error,)
    assert execution_order == ["audit", "database"]
    assert click.get_invocation_scope() is None

    successful_scope = click.InvocationScope()
    first_error = ValueError("close report writer")
    second_error = ValueError("close audit archive")
    successful_order = []

    def first_finalizer():
        successful_order.append("report")
        raise first_error

    def second_finalizer():
        successful_order.append("audit")
        raise second_error

    successful_scope.call_on_close(first_finalizer)
    successful_scope.call_on_close(second_finalizer)

    with pytest.raises(ValueError) as exc_info:
        with successful_scope:
            pass

    assert exc_info.value is second_error
    assert successful_order == ["audit", "report"]
    assert successful_scope.errors == (second_error, first_error)
    assert successful_scope.closed is True


def test_command_invoke_uses_fresh_callback_scopes_and_preserves_results():
    callback_scopes = []
    finalizer_scopes = []
    results = []

    def scope_finalizer():
        finalizer_scopes.append(click.get_invocation_scope())

    def sync_callback(email):
        scope = click.get_invocation_scope()
        callback_scopes.append(scope)
        scope.call_on_close(scope_finalizer)
        return {"contact": email}

    sync_command = click.Command(
        "sync",
        params=[click.Option(["--email"], required=True)],
        callback=sync_callback,
    )

    for email in ("ada@marshmallow.test", "grace@compiler.test"):
        with sync_command.make_context("sync", ["--email", email]) as ctx:
            results.append(sync_command.invoke(ctx))

    assert results == [
        {"contact": "ada@marshmallow.test"},
        {"contact": "grace@compiler.test"},
    ]
    assert len(callback_scopes) == 2
    assert callback_scopes[0] is not callback_scopes[1]
    assert callback_scopes == finalizer_scopes
    assert all(scope.parent is None for scope in callback_scopes)
    assert all(scope.closed is True for scope in callback_scopes)
    assert all(scope.errors == () for scope in callback_scopes)
    assert click.get_invocation_scope() is None

    callback_error = RuntimeError("callback failed while publishing report")
    failing_scopes = []

    def failing_callback():
        scope = click.get_invocation_scope()
        failing_scopes.append(scope)
        scope.call_on_close(scope_finalizer)
        raise callback_error

    failing_command = click.Command("publish", callback=failing_callback)

    with pytest.raises(RuntimeError) as exc_info:
        with failing_command.make_context("publish", []) as ctx:
            failing_command.invoke(ctx)

    assert exc_info.value is callback_error
    assert len(failing_scopes) == 1
    assert failing_scopes[0].closed is True
    assert failing_scopes[0].errors == ()
    assert finalizer_scopes[-1] is failing_scopes[0]

    constructed_scopes = []
    original_init = click.InvocationScope.__init__

    def recording_init(scope):
        original_init(scope)
        constructed_scopes.append(scope)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(click.InvocationScope, "__init__", recording_init)
    try:
        callbackless_command = click.Command("inspect")
        with callbackless_command.make_context("inspect", []) as ctx:
            assert callbackless_command.invoke(ctx) is None
    finally:
        monkeypatch.undo()

    assert constructed_scopes == []


def test_nested_command_scope_and_click_invoked_subcommand_root_scope():
    nested_scopes = []
    parent_state = {}

    def process_callback(item):
        scope = click.get_invocation_scope()
        nested_scopes.append(scope)
        return f"processed {item}"

    process_command = click.Command(
        "process",
        params=[click.Argument(["item"])],
        callback=process_callback,
    )

    @click.pass_context
    def pipeline_callback(ctx):
        parent_scope = click.get_invocation_scope()
        parent_state["before"] = parent_scope

        process_ctx = process_command.make_context(
            "process", ["alpha_item"], parent=ctx
        )
        with process_ctx:
            result = process_command.invoke(process_ctx)

        parent_state["after"] = click.get_invocation_scope()
        return result

    pipeline_command = click.Command("pipeline", callback=pipeline_callback)

    with pipeline_command.make_context("pipeline", []) as ctx:
        result = pipeline_command.invoke(ctx)

    assert result == "processed alpha_item"
    assert parent_state["before"].parent is None
    assert parent_state["after"] is parent_state["before"]
    assert len(nested_scopes) == 1
    assert nested_scopes[0].parent is parent_state["before"]
    assert nested_scopes[0].closed is True

    group_scopes = []
    subcommand_scopes = []
    group_closed_during_subcommand = []

    def release_callback():
        group_scopes.append(click.get_invocation_scope())

    def publish_callback():
        subcommand_scopes.append(click.get_invocation_scope())
        group_closed_during_subcommand.append(group_scopes[-1].closed)
        return "published alpha_item"

    release_group = click.Group("release", callback=release_callback)
    release_group.add_command(click.Command("publish", callback=publish_callback))

    assert (
        release_group.main(["publish"], standalone_mode=False)
        == "published alpha_item"
    )
    assert len(group_scopes) == 1
    assert len(subcommand_scopes) == 1
    assert group_scopes[0].parent is None
    assert subcommand_scopes[0].parent is None
    assert subcommand_scopes[0] is not group_scopes[0]
    assert group_closed_during_subcommand == [True]
    assert group_scopes[0].closed is True
    assert subcommand_scopes[0].closed is True
    assert click.get_invocation_scope() is None


def test_context_close_callbacks_remain_context_scoped():
    events = []
    callback_state = {}

    def scope_finalizer():
        events.append(("scope", click.get_invocation_scope()))

    def context_finalizer():
        events.append(("context", click.get_invocation_scope()))

    @click.pass_context
    def sync_callback(ctx):
        scope = click.get_invocation_scope()
        callback_state["scope"] = scope
        assert scope.call_on_close(scope_finalizer) is scope_finalizer
        ctx.call_on_close(context_finalizer)
        return "synced alpha_item"

    sync_command = click.Command("sync", callback=sync_callback)

    with sync_command.make_context("sync", []) as ctx:
        assert sync_command.invoke(ctx) == "synced alpha_item"
        assert events == [("scope", callback_state["scope"])]
        assert callback_state["scope"].closed is True

    assert events == [
        ("scope", callback_state["scope"]),
        ("context", None),
    ]
    assert click.get_invocation_scope() is None
