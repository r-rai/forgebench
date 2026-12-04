import locale
import sys

import click


def test_string_convert_decodes_bytes_using_filesystem_encoding(monkeypatch):
    monkeypatch.setattr(sys, "getfilesystemencoding", lambda: "ISO-8859-1")
    monkeypatch.setattr(
        locale, "getpreferredencoding", lambda *args, **kwargs: "utf-8"
    )

    if hasattr(locale, "getencoding"):
        monkeypatch.setattr(locale, "getencoding", lambda: "utf-8")

    assert click.STRING.convert(b"caf\xe9", None, None) == "café"


def test_string_option_default_decodes_bytes_using_filesystem_encoding(monkeypatch):
    from click.testing import CliRunner

    monkeypatch.setattr(sys, "getfilesystemencoding", lambda: "ISO-8859-1")
    monkeypatch.setattr(
        locale, "getpreferredencoding", lambda *args, **kwargs: "utf-8"
    )

    if hasattr(locale, "getencoding"):
        monkeypatch.setattr(locale, "getencoding", lambda: "utf-8")

    converted_values = []

    @click.command()
    @click.option("--display-name", type=click.STRING, default=b"caf\xe9")
    def command(display_name):
        converted_values.append(display_name)

    result = CliRunner().invoke(command, [])

    assert result.exit_code == 0, result.output
    assert result.exception is None
    assert converted_values == ["café"]
