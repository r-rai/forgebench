# Feature: Command Pre/Post Invocation Lifecycle Hooks

Implement composable pre- and post-invocation lifecycle hooks for `click.Command` in `pallets/click` (`8.5.1`).

## Public API Contract
1. Add `before_invoke_hooks` and `after_invoke_hooks` attributes (defaulting to `[]`) and `.before_invoke(func)` / `.after_invoke(func)` decorator methods on `click.Command` in `src/click/core.py`.
2. Add `@click.before_invoke(hook)` and `@click.after_invoke(hook)` decorators in `src/click/decorators.py` and export both from `src/click/__init__.py`. They must work whether stacked above or below `@click.command()`, preserving top-to-bottom FIFO execution order.
3. In `Command.invoke(ctx)`:
   - Call each hook in `before_invoke_hooks` with `(ctx)` before calling `self.callback`.
   - If a `before_invoke` hook raises an exception, stop immediately without calling `self.callback` or `after_invoke_hooks`.
   - Execute `self.callback`: on success pass `(ctx, result, None)` to each hook in `after_invoke_hooks` and return `result`; on exception `exc`, pass `(ctx, None, exc)` to each hook in `after_invoke_hooks` and re-raise `exc`.

## Grading Rules
- Implement the feature in `src/click/` only. Do not add, modify, or delete anything under `tests/`, any `conftest.py`, or packaging/pytest configuration (`pyproject.toml`, `setup.cfg`, `tox.ini`, `pytest.ini`), and do not add new top-level modules under `src/`. The grader checksums these files and scores `0.0` on any change.
- The full existing `click` test suite must still pass.
