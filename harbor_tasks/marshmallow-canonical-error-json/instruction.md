## Context

`ValidationError` and `ErrorStore` both hold structured schema and field failures, but callers otherwise serialize `.messages` or `.errors` themselves. This produces inconsistent container shapes and whitespace. A shared formatter can provide deterministic, lossless JSON without changing either collector.

## User story

As an API producer, I want to render either error container as canonical JSON so that clients, logs, and persisted diagnostics receive the same structured data and predictable formatting.

## Acceptance criteria

1. `marshmallow.format_error_json` is importable from the top-level package and accepts `ValidationError` or `marshmallow.error_store.ErrorStore` instances, including subclasses.
2. Equivalent normalized mappings from the two source types produce identical JSON text while preserving schema keys, field names, nested mappings, list order, and duplicate list items.
3. `indent=None` emits compact JSON; an integer `indent` emits indented JSON with exactly one JSON document and no trailing newline.
4. `sort_keys=False` preserves mapping insertion order; `sort_keys=True` recursively sorts JSON object keys lexicographically.
5. Invalid arguments raise the documented `TypeError` or `ValueError` with the exact documented message.
6. Unsupported or ambiguous content raises the documented exception instead of a JSON encoder implementation error.

## Interface

```python
marshmallow.format_error_json(source: Union[ValidationError, ErrorStore], *, indent: Optional[int] = 2, sort_keys: bool = False) -> str
```

## Out of scope

This feature does not generate JSON Pointer, RFC 6901, dotted, or bracketed paths. It does not merge, flatten, deduplicate, truncate, rename, or otherwise reinterpret errors, and it does not change `ErrorStore.store_error`, `merge_errors`, `ValidationError` construction, or existing public defaults. Custom JSON encoders, localization, mutation of source objects, and returning a Python object rather than JSON text are also excluded.

## Grading Rules
- Implement the feature in `src/marshmallow/` only. Do not add, modify, or delete anything under `tests/`, any `conftest.py`, or packaging/pytest configuration (`pyproject.toml`, `setup.cfg`, `tox.ini`, `pytest.ini`), and do not add new top-level modules under `src/`. The grader checksums these files and scores `0.0` on any change.
- The full existing `marshmallow` test suite must still pass.
- For a `ValidationError`, obtain the normalized mapping from `source.messages_dict`; for an `ErrorStore`, obtain it from `source.errors`. The root must be a mapping. Preserve the hierarchy exactly, including the conventional `_schema` key, without adding path prefixes.
- Normalize the tree without mutating it. Nested mappings remain objects. Lists and tuples become arrays and retain order and duplicates. String, integer, boolean, `None`, and finite-float leaves retain their JSON values. Mapping keys may be strings or integers other than booleans; integer keys become their decimal string form. A key collision after that conversion raises `TypeError` with message `error message mapping keys collide after normalization`. Any other key type raises `TypeError` with message `error message mapping keys must be strings or integers`. Any other value type raises `TypeError` with message `error messages must contain only JSON-compatible values`. A non-finite float raises `ValueError` with message `error messages must not contain non-finite numbers`. A non-mapping root raises `TypeError` with message `error messages must be a mapping at the root`.
- Arguments are validated in this order: source, `indent`, then `sort_keys`. A source other than `ValidationError` or `ErrorStore` raises `TypeError` with message `source must be a ValidationError or ErrorStore`. `indent` must be `None` or an integer other than a boolean; otherwise `TypeError` uses message `indent must be an int or None`, and a negative integer raises `ValueError` with message `indent must be non-negative`. `sort_keys` must be a boolean; otherwise `TypeError` uses message `sort_keys must be a bool`.
- For compact output, use no whitespace outside JSON strings. For indented output, place each object member and array item on a new line, indent by the requested number of spaces per level, and use a colon followed by one space after object keys. Emit non-ASCII characters literally, escape strings as required by JSON, and do not append a newline.
