# Feature: Mutually Exclusive Option Constraint Groups

Implement support for mutually exclusive CLI option constraint groups in `pallets/click` (`8.5.1`).

## Public API Contract
1. Add `click.mutually_exclusive(*param_names: str, required: bool = False)` in `src/click/decorators.py` and export `mutually_exclusive` in `src/click/__init__.py`.
2. Add `constraint_groups: list[tuple[tuple[str, ...], bool]]` attribute on `click.Command` in `src/click/core.py` (defaulting to an empty list `[]`).
3. When a `click.Command` is invoked via `Command.make_context()` / `parse_args()`:
   - Determine which parameter names in each group were **explicitly provided** on the command line (using `ctx.get_parameter_source(name) == click.core.ParameterSource.COMMANDLINE`). Default values must **not** count as provided.
   - Names in error messages are the Python **parameter names** (e.g. `json_out`), not the option flags (`--json-out`), each formatted with `repr()` and joined by `", "`.
   - If **2 or more** parameters in a group are provided on the command line, raise `click.UsageError` with exactly `f"Options {joined} are mutually exclusive."` where `joined` lists the provided names in group order (e.g. `"Options 'json_out', 'csv_out' are mutually exclusive."`).
   - If `required=True` and **0** parameters in the group are provided on the command line, raise `click.UsageError` with exactly `f"At least one of {joined} must be provided."` where `joined` lists all names in the group.
   - If `mutually_exclusive` is called with fewer than 2 parameter names, raise `ValueError` immediately (when the decorator is created, before it is applied).
4. `@click.mutually_exclusive(...)` must work both **below** `@click.command()` (applied to the callback function) and **above** it (applied to the resulting `click.Command`, appending to its `constraint_groups`).
5. Existing `click` behavior and `--help` output must remain unchanged (eager `--help` still exits before constraints are checked).

## Grading Rules
- Implement the feature in `src/click/` only. Do not add, modify, or delete anything under `tests/`, any `conftest.py`, or packaging/pytest configuration (`pyproject.toml`, `setup.cfg`, `tox.ini`, `pytest.ini`), and do not add new top-level modules under `src/`. The grader checksums these files and scores `0.0` on any change.
- The full existing `click` test suite must still pass.
