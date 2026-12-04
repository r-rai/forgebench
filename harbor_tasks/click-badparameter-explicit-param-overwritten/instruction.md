# Bug Report: BadParameter replaces an explicitly supplied parameter

## Summary

In Click 8.5.1, an option callback that raises `click.BadParameter` with an explicit `param` loses that parameter and reports the option currently being processed instead. The exception's `param` attribute and formatted error therefore identify the wrong command-line option.

## Environment

- Repository: `pallets/click`
- Release: `8.5.1`

## Steps to reproduce

1. Create a command with `--country` and `--region` options. The `--country` callback raises a `BadParameter` for France and explicitly associates the error with the `--region` option.
2. Invoke the command without standalone exception handling so that the raised exception can be inspected.

```python
import click
from click.testing import CliRunner

def validate_country(ctx, param, value):
    if value == 'France':
        region = next(
            parameter for parameter in ctx.command.params
            if parameter.name == 'region'
        )
        raise click.BadParameter('region is required for France', param=region)

@click.command()
@click.option('--country', callback=validate_country)
@click.option('--region')
def demo(country, region):
    pass

result = CliRunner().invoke(
    demo, ['--country', 'France'], standalone_mode=False
)
print(result.exception.param.name)
print(result.exception.format_message())
```

3. Inspect the parameter name and formatted message returned by the raised `BadParameter`.

## Expected

The `BadParameter` retains the explicitly supplied `--region` option. The output is:

```text
region
Invalid value for '--region': region is required for France
```

## Actual

The `BadParameter` is incorrectly attributed to `--country`. The output is:

```text
country
Invalid value for '--country': region is required for France
```

## Impact

Users receive misleading validation errors that direct them to the wrong option. Applications inspecting `BadParameter.param` may also take incorrect action based on the wrong command-line argument.

## Grading Rules
- Implement the feature in `src/click/` only. Do not add, modify, or delete anything under `tests/`, any `conftest.py`, or packaging/pytest configuration (`pyproject.toml`, `setup.cfg`, `tox.ini`, `pytest.ini`), and do not add new top-level modules under `src/`. The grader checksums these files and scores `0.0` on any change.
- The full existing `click` test suite must still pass.
