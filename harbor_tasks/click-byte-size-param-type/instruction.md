# ByteSize parameter type

## Public API

Add `ByteSize` to `click.types` and export that same class as `click.ByteSize`. It must subclass `ParamType[int]`, remain non-composite, and set its `name` class attribute to the string `byte_size`.

Use these exact signatures:

- `ByteSize(min_bytes: int | None = None, max_bytes: int | None = None) -> None`
- `convert(self, value: Any, param: Parameter | None = None, ctx: Context | None = None) -> int | None`
- `to_info_dict(self) -> dict[str, Any]`
- `get_metavar(self, param: Parameter, ctx: Context) -> str`
- `shell_complete(self, ctx: Context, param: Parameter, incomplete: str) -> list[CompletionItem]`

The public attributes `min_bytes` and `max_bytes` must retain the validated constructor values.

## Conversion rules

`None` converts to `None`. An integer that is not a `bool` and is non-negative is accepted unchanged and then range-checked. A `bool`, floating-point value, bytes object, or other non-string/non-integer value is invalid.

A string contains a non-negative ASCII integer and an optional unit. Leading and trailing spaces or tabs are ignored, and spaces or tabs may occur between the integer and unit. Leading zeroes are accepted. Signs, fractions, exponents, underscores, other whitespace, and case-insensitive units are not accepted.

A missing unit means bytes. Supported units and multipliers are: `B` = 1, `KB` = 1000, `KiB` = 1024, `MB` = 1000^2, `MiB` = 1024^2, `GB` = 1000^3, `GiB` = 1024^3, `TB` = 1000^4, and `TiB` = 1024^4. Unit matching is case-sensitive. The result must be an `int`; fractional units are not rounded or truncated.

Invalid syntax raises `BadParameter` with exactly `invalid byte size; expected a non-negative integer optionally followed by B, KB, KiB, MB, MiB, GB, GiB, TB, or TiB`. Syntax is validated before bounds.

## Bounds

Both bounds are optional, inclusive, and must be integers other than `bool`, with values of at least zero. Validate `min_bytes`, then `max_bytes`, then their relationship. The respective `ValueError` messages must be exactly `min_bytes must be a non-negative integer`, `max_bytes must be a non-negative integer`, and `min_bytes must be less than or equal to max_bytes`.

After conversion, a result below `min_bytes` raises `BadParameter` with exactly `byte size is below the minimum of {min_bytes} bytes`. A result above `max_bytes` raises `BadParameter` with exactly `byte size is above the maximum of {max_bytes} bytes`. Values equal to either bound are accepted.

## Metadata and metavar

`to_info_dict()` returns exactly three keys in this order: `type` with value `byte_size`, `min` with value `min_bytes`, and `max` with value `max_bytes`. No additional keys are added.

`get_metavar()` always returns `SIZE`; bounds are not appended to the metavar.

## Shell completion

Split `incomplete` into its longest leading run of ASCII digits and the remaining text. If there are no leading digits, use `0` as the display prefix. If the remaining text is a case-sensitive prefix of one or more supported suffixes, return one `CompletionItem` for every matching suffix in this order: B, KB, KiB, MB, MiB, GB, GiB, TB, TiB. Each item's value is the display prefix followed by the suffix.

The exact `CompletionItem.help` strings are: `bytes`; `decimal kilobytes (1000 bytes)`; `binary kibibytes (1024 bytes)`; `decimal megabytes (1000^2 bytes)`; `binary mebibytes (1024^2 bytes)`; `decimal gigabytes (1000^3 bytes)`; `binary gibibytes (1024^3 bytes)`; `decimal terabytes (1000^4 bytes)`; and `binary tebibytes (1024^4 bytes)`. If no suffix matches, return an empty list.

## Decorator and help interaction

`@click.option("--size", type=click.ByteSize())` uses the metavar `SIZE`, so usage renders `--size SIZE`. Existing explicit metavars retain precedence, help text is not modified, and bounds are not automatically inserted into help output. Missing required values continue to use Click's normal `MissingParameter` handling. Environment variables are passed to conversion as one unsplit string.

## Grading Rules
- Implement the feature in `src/click/` only. Do not add, modify, or delete anything under `tests/`, any `conftest.py`, or packaging/pytest configuration (`pyproject.toml`, `setup.cfg`, `tox.ini`, `pytest.ini`), and do not add new top-level modules under `src/`. The grader checksums these files and scores `0.0` on any change.
- The full existing `click` test suite must still pass.
- Restrict all edits to files under `src/click/`; do not edit tests, documentation, packaging, or files outside that directory.
- Implement only the additive `ByteSize` behavior and its top-level export described here, while preserving all existing Click behavior.
- Use no third-party dependencies; arithmetic and parsing must rely only on the Python standard library and existing Click internals.
