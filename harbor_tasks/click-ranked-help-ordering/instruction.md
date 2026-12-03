# Ranked Help Definition Lists

## Public API

Add `HelpFormatter.write_ranked_dl(self, rows: collections.abc.Sequence[tuple[str, str]], priorities: collections.abc.Sequence[int], *, col_max: int = 30, col_spacing: int = 2) -> None` to `src/click/formatting.py`.

The method requires `priorities` to contain exactly one integer for every row. It stably sorts row/priority pairs by ascending integer value, with equal priorities retaining their original relative order, and then renders the sorted rows with the same definition-list, wrapping, column-width, and column-spacing behavior as `write_dl`. It returns `None` and does not create or remove a section heading. The `col_max` default remains 30 and the `col_spacing` default remains 2.

Add a keyword-only `help_order: int = 0` parameter to the built-in `Option.__init__` and `Command.__init__` signatures. Expose the validated value through read-only `Option.help_order` and `Command.help_order` properties. `Group` and `CommandCollection` inherit the command behavior. Existing `click.option`, `click.command`, and `click.group` calls may pass `help_order` through their existing attribute mechanisms; no new top-level export or decorator is required.

## Ordering Semantics

The built-in command help renderer must collect visible option help records and pass their associated priorities to `write_ranked_dl` in the Options section. A group's command renderer must do the same for visible subcommands in the Commands section. Visibility is evaluated before ranking: hidden options and hidden commands remain omitted and are never revealed by a rank.

For options, the unsorted baseline is the order returned by `Command.get_params(ctx)`. For subcommands, the unsorted baseline is the order returned by `Group.list_commands(ctx)`. These baselines are retained for equal ranks, including custom group listing order. The Options and Commands sections remain separate, retain their existing headings and relative section order, and are never merged or regrouped.

An option without an explicit rank has rank 0. This includes automatically generated help options and version options. Consequently, an explicitly positive-ranked option follows zero-ranked options, while the automatically generated `--help` option retains its normal rank of 0. A parent group applies each child command's own rank. A group's rank affects how that group appears under its parent but never changes the ordering of the group's children.

## Validation and Edge Cases

Constructor ranks and formatter priorities must be actual integers; `bool` is rejected even though it subclasses `int`. Invalid constructor input raises `TypeError` with exact message `help_order must be an integer`. Invalid formatter priority input raises `TypeError` with exact message `help_order values must be integers`. A row/priority length mismatch raises `ValueError` with exact message `priority count must match row count`.

`write_ranked_dl` validates the complete input before writing any definition-list content. Empty rows with empty priorities produce no output. Duplicate display names are permitted. Negative, zero, and positive priorities have no range restriction. The method does not alter text wrapping, escaping, indentation, or the existing `write_dl` behavior.

## Existing API Interactions

With all ranks left at their default of 0, help output must be byte-for-byte identical to the current output, including option and command order and the placement of `--help`. Ranking affects only help rendering; it must not change parsing, parameter processing, command invocation, shell completion, default values, visibility, or decorator application order. The existing `write_dl` API remains unchanged and available.

## Grading Rules
- Implement the feature in `src/click/` only. Do not add, modify, or delete anything under `tests/`, any `conftest.py`, or packaging/pytest configuration (`pyproject.toml`, `setup.cfg`, `tox.ini`, `pytest.ini`), and do not add new top-level modules under `src/`. The grader checksums these files and scores `0.0` on any change.
- The full existing `click` test suite must still pass.
- Only files under `src/click/` may be edited. Do not modify tests, documentation, packaging metadata, or files outside `src/click/`; preserve all existing public defaults and unrelated help output.
