# Bug Report: Long malformed URLs are rejected more slowly by URL validation

## Summary

Passing a long malformed value with two literal `://` sequences to the public `URL` validator causes an additional search across the entire gap before the URL format check runs. Both values are still rejected, but the repeated-delimiter value takes longer to reject, so the cost grows with user-controlled input size.

## Environment

- Repository: `marshmallow-code/marshmallow`
- Release: `4.4.0`

## Steps to reproduce

Use the public `URL` validator with two large malformed values:

```python
from time import perf_counter

from marshmallow.exceptions import ValidationError
from marshmallow.validate import URL

validator = URL()
validator("https://www.python.org/")

control_value = "https://www.python.org/ " + ("a" * 10_000_000)
test_value = control_value + "://docs.python.org/3/"


def elapsed(value):
    started = perf_counter()
    try:
        validator(value)
    except ValidationError:
        return perf_counter() - started
    return None


print(elapsed(control_value))
print(elapsed(test_value))
```

Run each measurement in a fresh process after the warm-up call. Both values raise `ValidationError` because of the space immediately after the valid prefix, but the value containing the second `://` sequence takes longer to reject.

## Expected

The repeated-delimiter value should not incur an additional search through the 10 MB gap. Its rejection time should remain comparable to the control value because both values encounter the same invalid space at the same position.

## Actual

The `URL` validator searches for another `://` sequence throughout the 10 MB gap before performing the format check. Consequently, `test_value` takes longer to reject than `control_value`, and enlarging the gap increases the difference, although the validation result is unchanged.

## Impact

Applications validating large, user-controlled URL strings can incur avoidable CPU consumption and higher rejection latency. Repeated or concurrent submissions can amplify the cost; valid URL acceptance and the final validation results are unaffected.

## Grading Rules
- Implement the feature in `src/marshmallow/` only. Do not add, modify, or delete anything under `tests/`, any `conftest.py`, or packaging/pytest configuration (`pyproject.toml`, `setup.cfg`, `tox.ini`, `pytest.ini`), and do not add new top-level modules under `src/`. The grader checksums these files and scores `0.0` on any change.
- The full existing `marshmallow` test suite must still pass.
