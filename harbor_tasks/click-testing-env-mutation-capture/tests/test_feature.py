"""Behavioral tests for CLI runner environment mutation capture."""

import dataclasses
import inspect
import os

import pytest

import click


def test_env_change_dataclass_contract():
    import click.testing as testing

    EnvChange = testing.EnvChange

    # Frozen dataclass with exactly three positional-or-keyword fields.
    assert dataclasses.is_dataclass(EnvChange)
    fields = dataclasses.fields(EnvChange)
    assert [f.name for f in fields] == ["name", "before", "after"]
    assert all(f.default is dataclasses.MISSING for f in fields)
    assert all(f.default_factory is dataclasses.MISSING for f in fields)

    positional = EnvChange("A", None, "x")
    keyword = EnvChange(name="A", before=None, after="x")
    assert positional == keyword
    assert positional != EnvChange("A", None, "y")
    assert positional != EnvChange("A", "b", "x")
    assert positional != EnvChange("B", None, "x")

    # Generated __hash__ makes instances hashable.
    assert hash(positional) == hash(keyword)
    assert len({positional, keyword}) == 1

    # Only three arguments are accepted.
    with pytest.raises(TypeError):
        EnvChange("A", None, "x", "extra")  # type: ignore[call-arg]

    # Instances are immutable.
    with pytest.raises(dataclasses.FrozenInstanceError) as exc_info:
        positional.name = "B"  # type: ignore[misc]
    assert "cannot assign to field" in str(exc_info.value)
    assert issubclass(dataclasses.FrozenInstanceError, AttributeError)

    # The feature is not exported from the top-level namespace.
    assert not hasattr(click, "EnvChange")
    assert not hasattr(click, "diff_environment")


def test_env_change_kind_property():
    import click.testing as testing

    EnvChange = testing.EnvChange

    assert EnvChange("X", None, "v").kind == "added"
    assert EnvChange("X", "v", None).kind == "removed"
    assert EnvChange("X", "a", "b").kind == "changed"
    assert EnvChange("X", "a", "a").kind == "unchanged"
    assert EnvChange("X", None, None).kind == "unchanged"

    change = EnvChange("X", None, "v")
    assert isinstance(change.kind, str)

    descriptor = inspect.getattr_static(type(change), "kind")
    assert isinstance(descriptor, property)

    # The property is read-only.
    with pytest.raises(AttributeError):
        change.kind = "changed"  # type: ignore[misc]


def test_diff_environment_reports_changes():
    import click.testing as testing

    diff = testing.diff_environment

    signature = inspect.signature(diff)
    params = list(signature.parameters.values())
    assert [p.name for p in params] == ["before", "after"]
    assert all(p.kind is inspect.Parameter.POSITIONAL_OR_KEYWORD for p in params)
    assert all(p.default is inspect.Parameter.empty for p in params)

    # Equivalent mappings produce an empty tuple.
    assert diff({}, {}) == ()
    assert diff({"A": "1"}, {"A": "1"}) == ()
    assert isinstance(diff({}, {}), tuple)

    added = diff({}, {"B": "2"})
    assert added == (testing.EnvChange("B", None, "2"),)
    assert added[0].kind == "added"

    removed = diff({"A": "1"}, {})
    assert removed == (testing.EnvChange("A", "1", None),)
    assert removed[0].kind == "removed"

    changed = diff({"A": "1"}, {"A": "2"})
    assert changed == (testing.EnvChange("A", "1", "2"),)
    assert changed[0].kind == "changed"

    # Equal values are not reported.
    assert diff({"A": "1", "B": "2"}, {"A": "1", "B": "3"}) == (
        testing.EnvChange("B", "2", "3"),
    )

    # Ordering is by name ascending using default (case-sensitive) ordering.
    names = [
        change.name
        for change in diff(
            {"b": "1", "A": "1", "C": "1"}, {"b": "2", "A": "2", "D": "2"}
        )
    ]
    assert names == ["A", "C", "D", "b"]


def test_diff_environment_type_errors():
    import click.testing as testing

    diff = testing.diff_environment

    with pytest.raises(TypeError) as exc_info:
        diff({"A": "1"}, ["not", "a", "mapping"])
    assert "diff_environment() requires mappings of environment variables" in str(
        exc_info.value
    )

    with pytest.raises(TypeError) as exc_info:
        diff(None, {})
    assert "diff_environment() requires mappings of environment variables" in str(
        exc_info.value
    )

    with pytest.raises(TypeError) as exc_info:
        diff({1: "x"}, {})
    assert "environment variable names and values must be strings" in str(exc_info.value)

    with pytest.raises(TypeError) as exc_info:
        diff({}, {"A": 1})
    assert "environment variable names and values must be strings" in str(exc_info.value)

    with pytest.raises(TypeError) as exc_info:
        diff({}, {"A": None})
    assert "environment variable names and values must be strings" in str(exc_info.value)


def test_invoke_captures_environment_mutations():
    import click.testing as testing

    added = "CLICK_TEST_ENV_ADDED"
    changed = "CLICK_TEST_ENV_CHANGED"
    removed = "CLICK_TEST_ENV_REMOVED"
    same = "CLICK_TEST_ENV_SAME"
    empty = "CLICK_TEST_ENV_EMPTY"
    empty_popped = "CLICK_TEST_ENV_EMPTYPOP"
    missing = "CLICK_TEST_ENV_MISSING"

    tracked = (added, changed, removed, same, empty, empty_popped, missing)
    original = {name: os.environ.get(name) for name in tracked}

    @click.command()
    def cli():
        os.environ[added] = "new"
        os.environ[changed] = "new"
        os.environ.pop(removed, None)
        os.environ[same] = "same"
        os.environ[empty] = ""
        os.environ.pop(empty_popped, None)
        os.environ.pop(missing, None)

    runner = testing.CliRunner(
        env={
            added: None,
            changed: "old",
            removed: "old",
            same: "same",
            empty: None,
            empty_popped: "",
            missing: None,
        }
    )
    result = runner.invoke(cli)
    assert result.exit_code == 0, result.output

    changes = result.env_changes
    assert isinstance(changes, tuple)
    by_name = {change.name: change for change in changes}

    # Overrides are not reported; only command mutations are.
    assert set(by_name) == {added, changed, removed, empty, empty_popped}

    assert by_name[added] == testing.EnvChange(added, None, "new")
    assert by_name[added].kind == "added"
    assert by_name[changed] == testing.EnvChange(changed, "old", "new")
    assert by_name[changed].kind == "changed"
    assert by_name[removed] == testing.EnvChange(removed, "old", None)
    assert by_name[removed].kind == "removed"
    # An empty string is a value, not absence.
    assert by_name[empty] == testing.EnvChange(empty, None, "")
    assert by_name[empty].kind == "added"
    assert by_name[empty_popped] == testing.EnvChange(empty_popped, "", None)
    assert by_name[empty_popped].kind == "removed"

    # Re-assigning the same value and popping a missing variable are ignored.
    assert same not in by_name
    assert missing not in by_name

    # Sorted by name ascending.
    assert [change.name for change in changes] == sorted(
        change.name for change in changes
    )

    # The runner restores the environment afterwards.
    for name, value in original.items():
        assert os.environ.get(name) == value

    # An invocation that changes nothing reports nothing, not even overrides.
    @click.command()
    def noop():
        pass

    override_only = runner.invoke(noop, env={"CLICK_TEST_ENV_OVERRIDE": "value"})
    assert override_only.exit_code == 0
    assert override_only.env_changes == ()


def test_env_changes_are_independent_and_survive_exceptions():
    import click.testing as testing

    # A result created outside of CliRunner.invoke() has no changes.
    runner = testing.CliRunner()
    manual = testing.Result(runner, b"", b"", b"", None, 0, None)
    assert manual.env_changes == ()
    assert isinstance(manual.env_changes, tuple)

    first = "CLICK_TEST_ENV_FIRST"
    second = "CLICK_TEST_ENV_SECOND"

    @click.command()
    def cmd_first():
        os.environ[first] = "1"

    @click.command()
    def cmd_second():
        os.environ[second] = "2"

    shared_runner = testing.CliRunner(env={first: None, second: None})
    result_first = shared_runner.invoke(cmd_first)
    result_second = shared_runner.invoke(cmd_second)

    # Successive invocations never share data.
    assert [c.name for c in result_first.env_changes] == [first]
    assert [c.name for c in result_second.env_changes] == [second]
    assert result_first.env_changes[0] == testing.EnvChange(first, None, "1")
    assert result_second.env_changes[0] == testing.EnvChange(second, None, "2")

    boom = "CLICK_TEST_ENV_BOOM"

    @click.command()
    def cmd_boom():
        os.environ[boom] = "boom"
        raise ValueError("boom")

    # A caught exception still reports the mutations performed before it.
    caught = testing.CliRunner(env={boom: None}).invoke(cmd_boom)
    assert caught.exit_code == 1
    assert isinstance(caught.exception, ValueError)
    assert caught.env_changes == (testing.EnvChange(boom, None, "boom"),)

    # With catch_exceptions=False the exception is re-raised and no result exists.
    strict = testing.CliRunner(env={boom: None}, catch_exceptions=False)
    with pytest.raises(ValueError):
        strict.invoke(cmd_boom)
