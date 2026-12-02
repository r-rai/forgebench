# Feature: Mutually Exclusive Option Constraint Groups

Implement support for mutually exclusive CLI option constraint groups in `pallets/click` (`8.5.1`).

## Public API Contract
1. Add `click.mutually_exclusive(*param_names: str, required: bool = False)` in `src/click/decorators.py` and export `mutually_exclusive` in `src/click/__init__.py`.
2. Add `constraint_groups: list[tuple[tuple[str, ...], bool]]` attribute on `click.Command` in `src/click/core.py` (defaulting to an empty list `[]`).
3. When a `click.Command` is invoked via `Command.make_context()` / `parse_args()`:
   - Determine which parameter names in each group were **explicitly provided** on the command line (using `ctx.get_parameter_source(name) == click.core.ParameterSource.COMMANDLINE`). Default values must **not** count as provided.
   - If **2 or more** parameters in a group are provided on the command line, raise `click.UsageError` with a message containing `"mutually exclusive"` and the conflicting option names (e.g. `"Options 'json_out' and 'csv_out' are mutually exclusive."`).
   - If `required=True` and **0** parameters in the group are provided on the command line, raise `click.UsageError` with a message containing `"At least one of"` and the parameter names.
   - If `mutually_exclusive` is called with fewer than 2 parameter names, raise `ValueError`.
4. Existing `click` behavior and `--help` output must remain unchanged.
