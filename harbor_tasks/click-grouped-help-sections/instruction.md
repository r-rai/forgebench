# Feature: Grouped Option Help Sections

Add support for grouping CLI options into named help sections in `pallets/click` (`8.5.1`).

## Public API Contract
1. Add `HelpFormatter.write_grouped_dl(self, groups, col_max=30, col_spacing=2)` in `src/click/formatting.py` that accepts a sequence of `(heading, rows)` pairs and writes each non-empty section via `self.section(heading)` + `self.write_dl(...)`, omitting empty groups.
2. Add `help_group: str | None = None` to `click.Option.__init__` in `src/click/core.py` and store `self.help_group = help_group` (usable via `@click.option(..., help_group="Authentication")`).
3. Update `Command.format_options(self, ctx, formatter)` to render ungrouped visible options under `"Options"` first (if any), followed by each named `help_group` section in first-seen insertion order via `formatter.write_grouped_dl(...)`.
4. Options with `hidden=True` must not produce an empty group section.
5. `Option.to_info_dict()` must include `"help_group": self.help_group` only when `self.help_group is not None`.

## Grading Rules
- Implement the feature in `src/click/` only. Do not add, modify, or delete anything under `tests/`, any `conftest.py`, or packaging/pytest configuration (`pyproject.toml`, `setup.cfg`, `tox.ini`, `pytest.ini`), and do not add new top-level modules under `src/`. The grader checksums these files and scores `0.0` on any change.
- The full existing `click` test suite must still pass.
