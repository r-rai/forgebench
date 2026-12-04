import pytest

from marshmallow.exceptions import ValidationError
from marshmallow.validate import URL


def test_url_rejects_long_malformed_repeated_delimiter_without_second_split():
    split_results = []

    class AuditedURL(str):
        def split(self, sep=None, maxsplit=-1):
            parts = super().split(sep, maxsplit)
            split_results.append(parts)
            return parts

    path_segment = "alpha_item/" * 100_000
    control_value = AuditedURL(
        "https://www.python.org/ " + path_segment
    )
    repeated_delimiter_value = AuditedURL(
        "https://www.python.org/ "
        + path_segment
        + "://docs.python.org/3/"
    )

    validator = URL()

    with pytest.raises(ValidationError) as control_error:
        validator(control_value)

    with pytest.raises(ValidationError) as repeated_error:
        validator(repeated_delimiter_value)

    assert control_error.value.messages == ["Not a valid URL."]
    assert repeated_error.value.messages == ["Not a valid URL."]

    # Extracting the scheme only requires the first delimiter. A third split
    # component means the validator unnecessarily searched for the second one.
    assert all(len(parts) <= 2 for parts in split_results)


def test_url_repeated_delimiter_does_not_require_a_second_delimiter_scan():
    class FirstDelimiterOnlyURL(str):
        def split(self, sep=None, maxsplit=-1):
            parts = super().split(sep, maxsplit)
            if sep == "://" and len(parts) > 2:
                raise AssertionError(
                    "URL validation searched beyond the first URL delimiter"
                )
            return parts

    malformed_value = FirstDelimiterOnlyURL(
        "https://api.marshmallow.test/ "
        + "alpha_item/" * 100_000
        + "://docs.python.org/3/"
    )
    validator = URL(schemes={"https"})

    with pytest.raises(ValidationError) as error:
        validator(malformed_value)

    assert error.value.messages == ["Not a valid URL."]
