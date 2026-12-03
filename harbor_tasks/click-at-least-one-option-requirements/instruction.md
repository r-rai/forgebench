## Feature: At-Least-One Option Requirement Groups

### Public API

#### `click.at_least_one_of(*option_names: str, message: str | None = None) -> Callable[[FC], FC]`
Defined in `src/click/decorators.py`, exported from `src/click/__init__.py`.

- `option_names`: one or more option declarations such as `"--username"`, `"-u"`, `"--no-cache"`. Each name is matched exactly against the `opts` and `secondary_opts` of the command's `Option` parameters.
- `message`: optional complete error message that replaces the default message.
- `at_least_one_of()` with no names raises `TypeError("at_least_one_of() requires at least one option name")` immediately.
- The decorator returns the decorated object unchanged (identity preserved). Applied to a plain callback function the constraint is attached to that function and transferred to the `Command`/`Group` created by `@click.command()` / `@click.group()`; the transfer works whether the constraint decorator sits above or below the command decorator. Applied to an existing `click.Command` instance the constraint is registered on that command right away.
- Stacking several `at_least_one_of` decorators registers several independent constraints; all of them are validated.

#### `click.OptionConstraint`
Class in `src/click/core.py`, exported from `src/click/__init__.py`.

- `OptionConstraint(option_names: Sequence[str], message: str | None = None)` raises `TypeError("OptionConstraint() requires at least one option name")` when `option_names` is empty.
- Public attributes: `option_names: tuple[str, ...]` (declaration order preserved) and `message: str | None`.
- `validate(self, ctx: Context, command: Command) -> None` implements the rule, returns `None` when the rule holds and raises `click.UsageError` when it is broken. Subclasses may override `validate` to express custom cross-parameter rules.

#### `click.Command.add_option_constraint(self, constraint: OptionConstraint) -> None`
Registers the constraint in the public list attribute `Command.option_constraints` (a list, empty by default; constraints are validated in registration order).

### Rule semantics

- An option counts as *provided* when `ctx.get_parameter_source(param.name)` is `ParameterSource.COMMANDLINE` or `ParameterSource.ENVIRONMENT`. Defaults, `default_map` values and prompted values do not count. A boolean flag supplied as `--no-cache` counts as provided because its source is `COMMANDLINE`.
- If none of the referenced options is provided, `validate` raises `click.UsageError` with the message `At least one of the following options must be provided: --a, --b` (referenced names in declaration order, joined by `", "`). If the constraint was created with an explicit `message`, that exact string is used instead.
- A referenced name matching no option of the command raises `click.UsageError` with the message `Unknown option '--nope' in option constraint.`
- The error is raised through `ctx.fail(...)`, so `UsageError.exit_code` is `2` and the usage line plus the `--help` hint are printed.

### Validation point

`Command.parse_args` runs the constraints after the parameters have been processed and before the "unexpected extra arguments" check, and only when `ctx.resilient_parsing` is false. Therefore:

- a missing required parameter (`MissingParameter`) is reported before a broken constraint;
- a broken constraint is reported before unexpected extra arguments;
- shell completion (`resilient_parsing=True`) never triggers constraint errors;
- for groups, a subcommand's constraints are validated when that subcommand is parsed.

### Error summary

- `click.UsageError` (exit code 2), default message contains `must be provided`.
- `click.UsageError` (exit code 2), message contains `Unknown option`.
- `TypeError` for an empty option-name list.

## Grading Rules
- Implement the feature in `src/click/` only. Do not add, modify, or delete anything under `tests/`, any `conftest.py`, or packaging/pytest configuration (`pyproject.toml`, `setup.cfg`, `tox.ini`, `pytest.ini`), and do not add new top-level modules under `src/`. The grader checksums these files and scores `0.0` on any change.
- The full existing `click` test suite must still pass.
- Only files under `src/click/` may be modified (`src/click/core.py`, `src/click/decorators.py`, `src/click/__init__.py`). Do not edit tests, docs, packaging metadata or any other file.
- The behaviour is opt-in: existing commands, help output, usage strings, defaults and exit codes must remain unchanged.
- Standard library only; no new third-party dependencies; no changes to existing public signatures.
- Public names must be importable as `click.at_least_one_of`, `click.OptionConstraint` and `click.Command.add_option_constraint`.
- Any deviation from the exact names, signatures, messages, ordering and provided-detection rules specified above is a failure.
