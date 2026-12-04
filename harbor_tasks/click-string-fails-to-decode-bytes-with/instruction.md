# Bug Report: click.STRING fails to decode bytes with the filesystem encoding

## Summary

When click.STRING converts a bytes value on a system using a non-UTF-8 filesystem encoding, bytes valid in that encoding are replaced instead of decoded correctly. For example, in an ISO-8859-1 environment, the bytes for "café" are returned as "caf�".

## Environment

- Repository: pallets/click
- Release: 8.5.1
- Operating environment: POSIX with an ISO-8859-1 locale and filesystem encoding

## Steps to reproduce

1. Start Python with an ISO-8859-1 locale and confirm that `sys.getfilesystemencoding()` returns `ISO-8859-1`.
2. Evaluate `click.STRING.convert(b"caf\xe9", None, None)` and inspect the returned string.

## Expected

`click.STRING.convert` returns `"café"` by decoding the bytes with the configured filesystem encoding.

## Actual

`click.STRING.convert` returns `"caf�"`. The E9 byte is replaced with the Unicode replacement character instead of producing `"é"`.

## Impact

Applications using the public string conversion for byte values can receive corrupted text on non-UTF-8 systems. This affects custom parameter handling and byte-valued configuration data that relies on click.STRING to produce text.

## Grading Rules
- Implement the feature in `src/click/` only. Do not add, modify, or delete anything under `tests/`, any `conftest.py`, or packaging/pytest configuration (`pyproject.toml`, `setup.cfg`, `tox.ini`, `pytest.ini`), and do not add new top-level modules under `src/`. The grader checksums these files and scores `0.0` on any change.
- The full existing `click` test suite must still pass.
