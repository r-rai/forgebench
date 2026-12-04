"""Verified FeatureContract IR blueprints across 5 orthogonal pallets/click dimensions."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, Field

from backend.app.schemas import VariationDimension


class FeatureContract(BaseModel):
    """Strict Intermediate Representation pinning public API & error behavior before synthesis."""

    task_id: str
    slug: str
    title: str
    dimension: VariationDimension
    target_modules: list[str]
    proposed_symbols: list[str]
    public_api_contract: list[str]
    error_contracts: list[str]
    instruction_md: str
    non_goals: list[str] = Field(default_factory=list)
    task_type: Literal["feature", "bugfix", "refactor"] = "feature"
    instruction_style: Literal["technical", "business"] = "technical"
    interface: list[str] = Field(default_factory=list)
    acceptance_criteria: list[str] = Field(default_factory=list)


TaskContract = FeatureContract


@dataclass(frozen=True)
class TaskBlueprint:
    contract: FeatureContract
    difficulty: str
    tags: list[str]
    feature_patch: str
    test_feature_py: str
    fail_to_pass: list[str]


_CONSTRAINTS_PATCH = '''diff --git a/src/click/__init__.py b/src/click/__init__.py
index a34ab02..65ac889 100644
--- a/src/click/__init__.py
+++ b/src/click/__init__.py
@@ -22,6 +22,7 @@ from .decorators import custom_version_option as custom_version_option
 from .decorators import group as group
 from .decorators import help_option as help_option
 from .decorators import make_pass_decorator as make_pass_decorator
+from .decorators import mutually_exclusive as mutually_exclusive
 from .decorators import option as option
 from .decorators import pass_context as pass_context
 from .decorators import pass_obj as pass_obj
diff --git a/src/click/core.py b/src/click/core.py
index e4b6b57..ccc40b8 100644
--- a/src/click/core.py
+++ b/src/click/core.py
@@ -1076,6 +1076,7 @@ class Command:
         self.no_args_is_help = no_args_is_help
         self.hidden = hidden
         self.deprecated = deprecated
+        self.constraint_groups: list[tuple[tuple[str, ...], bool]] = []
 
     def to_info_dict(self, ctx: Context) -> dict[str, t.Any]:
         return {
@@ -1395,6 +1396,23 @@ class Command:
 
         ctx.args = args
         ctx._opt_prefixes.update(parser._opt_prefixes)
+        if not ctx.resilient_parsing and self.constraint_groups:
+            for group_names, group_required in self.constraint_groups:
+                provided = [
+                    name
+                    for name in group_names
+                    if ctx.get_parameter_source(name) == ParameterSource.COMMANDLINE
+                ]
+                if len(provided) > 1:
+                    joined = ", ".join(repr(n) for n in provided)
+                    raise UsageError(
+                        f"Options {joined} are mutually exclusive.", ctx=ctx
+                    )
+                if group_required and len(provided) == 0:
+                    joined = ", ".join(repr(n) for n in group_names)
+                    raise UsageError(
+                        f"At least one of {joined} must be provided.", ctx=ctx
+                    )
         return args
 
     def invoke(self, ctx: Context) -> t.Any:
diff --git a/src/click/decorators.py b/src/click/decorators.py
index 0c7b6c4..779acac 100644
--- a/src/click/decorators.py
+++ b/src/click/decorators.py
@@ -221,6 +221,7 @@ def command(
         attr_params = attrs.pop("params", None)
         params = attr_params if attr_params is not None else []
 
+        constraint_groups = getattr(f, "__click_constraint_groups__", [])
         try:
             decorator_params = f.__click_params__  # type: ignore
         except AttributeError:
@@ -247,6 +248,8 @@ def command(
 
         cmd = cls(name=cmd_name, callback=f, params=params, **attrs)
         cmd.__doc__ = f.__doc__
+        if constraint_groups:
+            cmd.constraint_groups.extend(reversed(constraint_groups))
         return cmd
 
     if func is not None:
@@ -623,3 +626,22 @@ def help_option(*param_decls: str, **kwargs: t.Any) -> t.Callable[[FC], FC]:
     kwargs.setdefault("callback", show_help)
 
     return option(*param_decls, **kwargs)
+
+
+def mutually_exclusive(
+    *param_names: str, required: bool = False
+) -> t.Callable[[FC], FC]:
+    """Declare a mutually exclusive constraint group on a command."""
+    if len(param_names) < 2:
+        raise ValueError("mutually_exclusive requires at least two parameter names.")
+
+    def decorator(f: FC) -> FC:
+        if isinstance(f, Command):
+            f.constraint_groups.append((param_names, required))
+        else:
+            groups = getattr(f, "__click_constraint_groups__", [])
+            groups.append((param_names, required))
+            f.__click_constraint_groups__ = groups  # type: ignore[attr-defined]
+        return f
+
+    return decorator
'''

_CONSTRAINTS_TESTS = '''import pytest
import click
from click.testing import CliRunner


def test_mutually_exclusive_rejects_two_commandline_options():
    @click.command()
    @click.option("--json-out", is_flag=True)
    @click.option("--csv-out", is_flag=True)
    @click.mutually_exclusive("json_out", "csv_out")
    def export(json_out, csv_out):
        click.echo(f"{json_out}:{csv_out}")

    res = CliRunner().invoke(export, ["--json-out", "--csv-out"])
    assert res.exit_code == 2
    assert "mutually exclusive" in res.output.lower()
    assert "json_out" in res.output
    assert "csv_out" in res.output


def test_mutually_exclusive_required_rejects_zero_options():
    @click.command()
    @click.option("--json-out", is_flag=True)
    @click.option("--csv-out", is_flag=True)
    @click.mutually_exclusive("json_out", "csv_out", required=True)
    def export(json_out, csv_out):
        click.echo("ok")

    res = CliRunner().invoke(export, [])
    assert res.exit_code == 2
    assert "at least one of" in res.output.lower()


def test_mutually_exclusive_ignores_default_values():
    @click.command()
    @click.option("--json-out", default=False, is_flag=True)
    @click.option("--csv-out", default=True, is_flag=True)
    @click.mutually_exclusive("json_out", "csv_out")
    def export(json_out, csv_out):
        click.echo(f"{json_out}:{csv_out}")

    res = CliRunner().invoke(export, ["--json-out"])
    assert res.exit_code == 0
    assert res.output.strip() == "True:True"


def test_mutually_exclusive_works_above_command_decorator():
    @click.mutually_exclusive("alpha", "beta")
    @click.command()
    @click.option("--alpha", is_flag=True)
    @click.option("--beta", is_flag=True)
    def cmd(alpha, beta):
        click.echo("ok")

    assert hasattr(cmd, "constraint_groups")
    assert len(cmd.constraint_groups) == 1
    res = CliRunner().invoke(cmd, ["--alpha", "--beta"])
    assert res.exit_code == 2


def test_mutually_exclusive_requires_at_least_two_names():
    with pytest.raises(ValueError):
        click.mutually_exclusive("only_one")


def test_mutually_exclusive_allows_single_option_and_help_with_required():
    @click.command()
    @click.option("--json-out", is_flag=True, help="Emit JSON output.")
    @click.option("--csv-out", is_flag=True, help="Emit CSV output.")
    @click.mutually_exclusive("json_out", "csv_out", required=True)
    def export(json_out, csv_out):
        click.echo(f"{json_out}:{csv_out}")

    ok_res = CliRunner().invoke(export, ["--csv-out"])
    assert ok_res.exit_code == 0
    assert ok_res.output.strip() == "False:True"

    help_res = CliRunner().invoke(export, ["--help"])
    assert help_res.exit_code == 0
    assert "--json-out" in help_res.output
    assert "--csv-out" in help_res.output
'''


_PARAM_TYPES_PATCH = '''diff --git a/src/click/__init__.py b/src/click/__init__.py
index a34ab02..61f8c42 100644
--- a/src/click/__init__.py
+++ b/src/click/__init__.py
@@ -56,6 +56,7 @@ from .termui import unstyle as unstyle
 from .types import BOOL as BOOL
 from .types import Choice as Choice
 from .types import DateTime as DateTime
+from .types import Duration as Duration
 from .types import File as File
 from .types import FLOAT as FLOAT
 from .types import FloatRange as FloatRange
diff --git a/src/click/types.py b/src/click/types.py
index b6e98a9..4c2c9d5 100644
--- a/src/click/types.py
+++ b/src/click/types.py
@@ -4,11 +4,13 @@ import abc
 import collections.abc as cabc
 import enum
 import os
+import re
 import stat
 import sys
 import typing as t
 import uuid
 from datetime import datetime
+from datetime import timedelta
 from gettext import gettext as _
 from gettext import ngettext
 
@@ -515,6 +517,130 @@ class Choice(ParamType[_ValueT_co], t.Generic[_ValueT_co]):
         return [CompletionItem(c) for c in matched]
 
 
+class DurationInfoDict(ParamTypeInfoDict):
+    min_seconds: float | None
+    max_seconds: float | None
+
+
+class Duration(ParamType[timedelta]):
+    """Convert human-readable duration strings into :class:`datetime.timedelta`.
+
+    Supports composite units such as ``"30s"``, ``"5m"``, ``"2h30m"``,
+    ``"1d 4h"``, ``"250ms"``, and ``"1w"``.
+    """
+
+    name = "duration"
+    _TOKEN_RE = re.compile(r"^\\s*(?:(\\d+(?:\\.\\d+)?)\\s*(ms|s|m|h|d|w)\\s*)+$", re.IGNORECASE)
+    _PART_RE = re.compile(r"(\\d+(?:\\.\\d+)?)\\s*(ms|s|m|h|d|w)", re.IGNORECASE)
+    _UNIT_SECONDS: dict[str, float] = {
+        "ms": 0.001,
+        "s": 1.0,
+        "m": 60.0,
+        "h": 3600.0,
+        "d": 86400.0,
+        "w": 604800.0,
+    }
+    _PRESETS: tuple[str, ...] = ("100ms", "5s", "30s", "1m", "5m", "15m", "1h", "6h", "1d")
+
+    def __init__(
+        self,
+        min_seconds: float | None = None,
+        max_seconds: float | None = None,
+    ) -> None:
+        if (
+            min_seconds is not None
+            and max_seconds is not None
+            and min_seconds > max_seconds
+        ):
+            raise ValueError("min_seconds cannot be greater than max_seconds.")
+        self.min_seconds = min_seconds
+        self.max_seconds = max_seconds
+
+    def to_info_dict(self) -> DurationInfoDict:
+        return {
+            "min_seconds": self.min_seconds,
+            "max_seconds": self.max_seconds,
+            **super().to_info_dict(),
+        }
+
+    def get_metavar(self, param: Parameter, ctx: Context) -> str:
+        return "[DURATION]"
+
+    def _parse_seconds(self, raw: str) -> float | None:
+        if not raw or not self._TOKEN_RE.match(raw):
+            return None
+        total = 0.0
+        for amount_str, unit in self._PART_RE.findall(raw):
+            total += float(amount_str) * self._UNIT_SECONDS[unit.lower()]
+        return total
+
+    def convert(
+        self, value: t.Any, param: Parameter | None, ctx: Context | None
+    ) -> timedelta:
+        if isinstance(value, timedelta):
+            total_seconds = value.total_seconds()
+            if total_seconds < 0:
+                self.fail(_("Duration cannot be negative."), param=param, ctx=ctx)
+            rv = value
+        elif isinstance(value, str):
+            parsed = self._parse_seconds(value.strip())
+            if parsed is None:
+                self.fail(
+                    _("{value!r} is not a valid duration.").format(value=value),
+                    param=param,
+                    ctx=ctx,
+                )
+            total_seconds = parsed
+            rv = timedelta(seconds=total_seconds)
+        else:
+            self.fail(
+                _("{value!r} is not a valid duration.").format(value=value),
+                param=param,
+                ctx=ctx,
+            )
+
+        if self.min_seconds is not None and total_seconds < self.min_seconds:
+            self.fail(
+                _("Duration {seconds}s is shorter than minimum {min_s}s.").format(
+                    seconds=total_seconds, min_s=self.min_seconds
+                ),
+                param=param,
+                ctx=ctx,
+            )
+        if self.max_seconds is not None and total_seconds > self.max_seconds:
+            self.fail(
+                _("Duration {seconds}s exceeds maximum {max_s}s.").format(
+                    seconds=total_seconds, max_s=self.max_seconds
+                ),
+                param=param,
+                ctx=ctx,
+            )
+        return rv
+
+    def __repr__(self) -> str:
+        return f"Duration(min_seconds={self.min_seconds!r}, max_seconds={self.max_seconds!r})"
+
+    def shell_complete(
+        self, ctx: Context, param: Parameter, incomplete: str
+    ) -> list[CompletionItem]:
+        from click.shell_completion import CompletionItem
+
+        needle = incomplete.lower()
+        items: list[CompletionItem] = []
+        for candidate in self._PRESETS:
+            if not candidate.lower().startswith(needle):
+                continue
+            secs = self._parse_seconds(candidate)
+            if secs is None:
+                continue
+            if self.min_seconds is not None and secs < self.min_seconds:
+                continue
+            if self.max_seconds is not None and secs > self.max_seconds:
+                continue
+            items.append(CompletionItem(candidate))
+        return items
+
+
 class DateTimeInfoDict(ParamTypeInfoDict):
     formats: cabc.Sequence[str]
 
'''

_PARAM_TYPES_TESTS = '''from datetime import timedelta
import pytest
import click
from click.testing import CliRunner


def test_duration_parses_composite_and_single_units():
    @click.command()
    @click.option("--ttl", type=click.Duration())
    def run(ttl):
        click.echo(f"{ttl.total_seconds():.3f}")

    res = CliRunner().invoke(run, ["--ttl", "1h30m"])
    assert res.exit_code == 0
    assert res.output.strip() == "5400.000"

    res_ms = CliRunner().invoke(run, ["--ttl", "2d 250ms"])
    assert res_ms.exit_code == 0
    assert res_ms.output.strip() == "172800.250"

    res_week = CliRunner().invoke(run, ["--ttl", "1w"])
    assert res_week.exit_code == 0
    assert res_week.output.strip() == "604800.000"


def test_duration_accepts_timedelta_passthrough():
    dur = click.Duration(min_seconds=10, max_seconds=120)
    out = dur.convert(timedelta(seconds=45), None, None)
    assert out == timedelta(seconds=45)

    with pytest.raises(click.BadParameter):
        dur.convert(timedelta(seconds=-5), None, None)


def test_duration_rejects_empty_negative_and_invalid_syntax():
    @click.command()
    @click.option("--ttl", type=click.Duration())
    def run(ttl):
        click.echo(ttl)

    for bad in ["", "   ", "-10s", "5y", "abc", "10s extra"]:
        res = CliRunner().invoke(run, ["--ttl", bad])
        assert res.exit_code == 2


def test_duration_enforces_min_and_max_bounds():
    with pytest.raises(ValueError):
        click.Duration(min_seconds=60, max_seconds=10)

    @click.command()
    @click.option("--ttl", type=click.Duration(min_seconds=30, max_seconds=300))
    def run(ttl):
        click.echo(int(ttl.total_seconds()))

    too_short = CliRunner().invoke(run, ["--ttl", "5s"])
    assert too_short.exit_code == 2
    assert "minimum" in too_short.output.lower()

    too_long = CliRunner().invoke(run, ["--ttl", "10m"])
    assert too_long.exit_code == 2
    assert "maximum" in too_long.output.lower()

    ok = CliRunner().invoke(run, ["--ttl", "2m"])
    assert ok.exit_code == 0
    assert ok.output.strip() == "120"


def test_duration_shell_complete_filters_prefix_and_bounds():
    param_type = click.Duration(min_seconds=30, max_seconds=3600)
    cmd = click.Command("run")
    ctx = click.Context(cmd)
    opt = click.Option(["--ttl"], type=param_type)

    all_items = [item.value for item in param_type.shell_complete(ctx, opt, "")]
    assert "5s" not in all_items
    assert "1d" not in all_items
    assert "30s" in all_items
    assert "1h" in all_items

    one_items = [item.value for item in param_type.shell_complete(ctx, opt, "1")]
    assert one_items == ["1m", "15m", "1h"]


def test_duration_metavar_and_info_dict():
    param_type = click.Duration(min_seconds=5, max_seconds=600)
    cmd = click.Command("run")
    ctx = click.Context(cmd)
    opt = click.Option(["--ttl"], type=param_type)

    assert param_type.get_metavar(opt, ctx) == "[DURATION]"
    info = param_type.to_info_dict()
    assert info["name"] == "duration"
    assert info["min_seconds"] == 5
    assert info["max_seconds"] == 600
'''


_FORMATTING_PATCH = r'''diff --git a/src/click/core.py b/src/click/core.py
index e4b6b57..6601522 100644
--- a/src/click/core.py
+++ b/src/click/core.py
@@ -1295,15 +1295,24 @@ class Command:
 
     def format_options(self, ctx: Context, formatter: HelpFormatter) -> None:
         """Writes all the options into the formatter if they exist."""
-        opts = []
+        ungrouped: list[tuple[str, str]] = []
+        grouped: dict[str, list[tuple[str, str]]] = {}
         for param in self.get_params(ctx):
             rv = param.get_help_record(ctx)
             if rv is not None and not isinstance(param, Argument):
-                opts.append(rv)
+                group_name = getattr(param, "help_group", None)
+                if group_name:
+                    grouped.setdefault(group_name, []).append(rv)
+                else:
+                    ungrouped.append(rv)
 
-        if opts:
-            with formatter.section(_("Options")):
-                formatter.write_dl(opts)
+        sections: list[tuple[str, list[tuple[str, str]]]] = []
+        if ungrouped:
+            sections.append((_("Options"), ungrouped))
+        for group_name, rows in grouped.items():
+            sections.append((group_name, rows))
+        if sections:
+            formatter.write_grouped_dl(sections)
 
     def format_arguments(self, ctx: Context, formatter: HelpFormatter) -> None:
         """Writes all arguments into the formatter, if at least one is documented.
@@ -2999,6 +3008,7 @@ class Option(Parameter):
         show_choices: bool = True,
         show_envvar: bool = False,
         deprecated: bool | str = False,
+        help_group: str | None = None,
         **attrs: t.Any,
     ) -> None:
         super().__init__(
@@ -3027,6 +3037,7 @@ class Option(Parameter):
         self.prompt_required = prompt_required
         self.hide_input = hide_input
         self.hidden = hidden
+        self.help_group: str | None = help_group
 
         # Phase 2: flag-kind inference.
         self.is_flag, self._flag_needs_value = self._infer_flag_kind(
@@ -3217,6 +3228,8 @@ class Option(Parameter):
             count=self.count,
             hidden=self.hidden,
         )
+        if self.help_group is not None:
+            info_dict["help_group"] = self.help_group
         return info_dict
 
     def get_default(
diff --git a/src/click/formatting.py b/src/click/formatting.py
index c4aa2de..87035a7 100644
--- a/src/click/formatting.py
+++ b/src/click/formatting.py
@@ -270,6 +270,20 @@ class HelpFormatter:
             else:
                 self.write("\n")
 
+    def write_grouped_dl(
+        self,
+        groups: cabc.Sequence[tuple[str, cabc.Sequence[tuple[str, str]]]],
+        col_max: int = 30,
+        col_spacing: int = 2,
+    ) -> None:
+        """Write named definition-list sections, omitting empty groups."""
+        for heading, rows in groups:
+            row_list = list(rows)
+            if not row_list:
+                continue
+            with self.section(heading):
+                self.write_dl(row_list, col_max=col_max, col_spacing=col_spacing)
+
     @contextmanager
     def section(self, name: str) -> cabc.Generator[None]:
         """Helpful context manager that writes a paragraph, a heading,
'''

_FORMATTING_TESTS = r'''import click
from click.formatting import HelpFormatter
from click.testing import CliRunner


def test_grouped_help_renders_named_sections_in_order():
    @click.command()
    @click.option("--token", help="API bearer token.", help_group="Authentication")
    @click.option("--org", help="Organization slug.", help_group="Authentication")
    @click.option("--format", "fmt", help="Output format.", help_group="Output")
    def deploy(token, org, fmt):
        click.echo("ok")

    res = CliRunner().invoke(deploy, ["--help"])
    assert res.exit_code == 0
    assert "Authentication:" in res.output
    assert "Output:" in res.output
    assert res.output.index("Authentication:") < res.output.index("Output:")
    assert "--token" in res.output
    assert "--format" in res.output


def test_grouped_help_keeps_ungrouped_in_options_section():
    @click.command()
    @click.option("--verbose", is_flag=True, help="Verbose logging.")
    @click.option("--token", help="API token.", help_group="Authentication")
    def cli(verbose, token):
        click.echo("ok")

    res = CliRunner().invoke(cli, ["--help"])
    assert res.exit_code == 0
    assert "Options:" in res.output
    assert "Authentication:" in res.output
    assert res.output.index("Options:") < res.output.index("Authentication:")


def test_grouped_help_omits_hidden_group_sections():
    @click.command()
    @click.option("--debug-key", hidden=True, help_group="Internal")
    @click.option("--name", help="Target name.", help_group="General")
    def cli(debug_key, name):
        click.echo("ok")

    res = CliRunner().invoke(cli, ["--help"])
    assert res.exit_code == 0
    assert "General:" in res.output
    assert "Internal:" not in res.output


def test_grouped_help_coexists_with_default_options():
    plain_opt = click.Option(["--count"], default=1, help="Number of items.")
    assert plain_opt.help_group is None

    @click.command()
    @click.option("--count", default=1, help="Number of items.")
    @click.option("--retry", default=0, help="Retry budget.", help_group="Resilience")
    def cli(count, retry):
        click.echo(f"{count}:{retry}")

    res = CliRunner().invoke(cli, ["--help"])
    assert res.exit_code == 0
    assert "Options:\n" in res.output
    assert "--count INTEGER  Number of items." in res.output
    assert "Resilience:\n" in res.output
    assert "--retry INTEGER  Retry budget." in res.output


def test_option_to_info_dict_exposes_help_group_only_when_set():
    plain = click.Option(["--plain"])
    grouped = click.Option(["--token"], help_group="Authentication")

    assert "help_group" not in plain.to_info_dict()
    assert grouped.to_info_dict()["help_group"] == "Authentication"


def test_help_formatter_write_grouped_dl_skips_empty_groups():
    formatter = HelpFormatter()
    formatter.write_grouped_dl(
        [
            ("Empty", []),
            ("Network", [("--timeout", "Request timeout.")]),
            ("AlsoEmpty", []),
        ]
    )
    rendered = formatter.getvalue()
    assert "Empty:" not in rendered
    assert "AlsoEmpty:" not in rendered
    assert "Network:\n" in rendered
    assert "--timeout" in rendered
'''


_LIFECYCLE_PATCH = '''diff --git a/src/click/__init__.py b/src/click/__init__.py
index a34ab02..ad99b47 100644
--- a/src/click/__init__.py
+++ b/src/click/__init__.py
@@ -15,7 +15,9 @@ from .core import Group as Group
 from .core import Option as Option
 from .core import Parameter as Parameter
 from .core import ParameterSource as ParameterSource
+from .decorators import after_invoke as after_invoke
 from .decorators import argument as argument
+from .decorators import before_invoke as before_invoke
 from .decorators import command as command
 from .decorators import confirmation_option as confirmation_option
 from .decorators import custom_version_option as custom_version_option
diff --git a/src/click/core.py b/src/click/core.py
index e4b6b57..137a834 100644
--- a/src/click/core.py
+++ b/src/click/core.py
@@ -1076,6 +1076,8 @@ class Command:
         self.no_args_is_help = no_args_is_help
         self.hidden = hidden
         self.deprecated = deprecated
+        self.before_invoke_hooks: list[t.Callable[[Context], t.Any]] = []
+        self.after_invoke_hooks: list[t.Callable[[Context, t.Any, BaseException | None], t.Any]] = []
 
     def to_info_dict(self, ctx: Context) -> dict[str, t.Any]:
         return {
@@ -1410,8 +1412,35 @@ class Command:
             )
             echo(style(message, fg="red"), err=True)
 
+        for hook in self.before_invoke_hooks:
+            hook(ctx)
+
+        result: t.Any = None
         if self.callback is not None:
-            return ctx.invoke(self.callback, **ctx.params)
+            try:
+                result = ctx.invoke(self.callback, **ctx.params)
+            except BaseException as exc:
+                for hook in self.after_invoke_hooks:
+                    hook(ctx, None, exc)
+                raise
+
+        for hook in self.after_invoke_hooks:
+            hook(ctx, result, None)
+        return result
+
+    def before_invoke(
+        self, func: t.Callable[[Context], t.Any]
+    ) -> t.Callable[[Context], t.Any]:
+        """Register a hook to execute right before the command callback."""
+        self.before_invoke_hooks.append(func)
+        return func
+
+    def after_invoke(
+        self, func: t.Callable[[Context, t.Any, BaseException | None], t.Any]
+    ) -> t.Callable[[Context, t.Any, BaseException | None], t.Any]:
+        """Register a hook to execute after the command callback completes or raises."""
+        self.after_invoke_hooks.append(func)
+        return func
 
     def shell_complete(self, ctx: Context, incomplete: str) -> list[CompletionItem]:
         """Return a list of completions for the incomplete value. Looks
diff --git a/src/click/decorators.py b/src/click/decorators.py
index 0c7b6c4..a1c558a 100644
--- a/src/click/decorators.py
+++ b/src/click/decorators.py
@@ -220,6 +220,8 @@ def command(
 
         attr_params = attrs.pop("params", None)
         params = attr_params if attr_params is not None else []
+        before_hooks = getattr(f, "__click_before_invoke__", [])
+        after_hooks = getattr(f, "__click_after_invoke__", [])
 
         try:
             decorator_params = f.__click_params__  # type: ignore
@@ -247,6 +249,10 @@ def command(
 
         cmd = cls(name=cmd_name, callback=f, params=params, **attrs)
         cmd.__doc__ = f.__doc__
+        if before_hooks:
+            cmd.before_invoke_hooks.extend(reversed(before_hooks))
+        if after_hooks:
+            cmd.after_invoke_hooks.extend(reversed(after_hooks))
         return cmd
 
     if func is not None:
@@ -623,3 +629,37 @@ def help_option(*param_decls: str, **kwargs: t.Any) -> t.Callable[[FC], FC]:
     kwargs.setdefault("callback", show_help)
 
     return option(*param_decls, **kwargs)
+
+
+def before_invoke(
+    hook: t.Callable[[Context], t.Any],
+) -> t.Callable[[FC], FC]:
+    """Attach a pre-invocation lifecycle hook to a :class:`Command`."""
+
+    def decorator(f: FC) -> FC:
+        if isinstance(f, Command):
+            f.before_invoke_hooks.insert(0, hook)
+        else:
+            hooks = getattr(f, "__click_before_invoke__", [])
+            hooks.append(hook)
+            f.__click_before_invoke__ = hooks  # type: ignore[attr-defined]
+        return f
+
+    return decorator
+
+
+def after_invoke(
+    hook: t.Callable[[Context, t.Any, BaseException | None], t.Any],
+) -> t.Callable[[FC], FC]:
+    """Attach a post-invocation lifecycle hook to a :class:`Command`."""
+
+    def decorator(f: FC) -> FC:
+        if isinstance(f, Command):
+            f.after_invoke_hooks.insert(0, hook)
+        else:
+            hooks = getattr(f, "__click_after_invoke__", [])
+            hooks.append(hook)
+            f.__click_after_invoke__ = hooks  # type: ignore[attr-defined]
+        return f
+
+    return decorator
'''

_LIFECYCLE_TESTS = '''import click
from click.testing import CliRunner


def test_before_invoke_runs_before_callback_and_enriches_context():
    events = []

    def init_state(ctx):
        events.append("before")
        ctx.ensure_object(dict)["user"] = ctx.params["name"].upper()

    @click.command()
    @click.option("--name", default="alice")
    @click.before_invoke(init_state)
    @click.pass_context
    def greet(ctx, name):
        events.append("callback")
        click.echo(f"{ctx.obj['user']}:{name}")

    res = CliRunner().invoke(greet, ["--name", "ada"])
    assert res.exit_code == 0
    assert res.output.strip() == "ADA:ada"
    assert events == ["before", "callback"]


def test_before_invoke_usage_error_blocks_callback_and_after_hooks():
    events = []

    def guard(ctx):
        events.append("guard")
        raise click.UsageError("blocked by policy", ctx=ctx)

    def after(ctx, result, exc):
        events.append("after")

    @click.command()
    @click.before_invoke(guard)
    @click.after_invoke(after)
    def run():
        events.append("callback")

    res = CliRunner().invoke(run, [])
    assert res.exit_code == 2
    assert "blocked by policy" in res.output
    assert events == ["guard"]


def test_after_invoke_receives_result_on_success():
    captured = []

    def record_result(ctx, result, exc):
        captured.append((result, exc))

    @click.command()
    @click.after_invoke(record_result)
    def compute():
        return 42

    res = CliRunner().invoke(compute, [], standalone_mode=False)
    assert res.exit_code == 0
    assert res.return_value == 42
    assert captured == [(42, None)]


def test_after_invoke_receives_exception_on_callback_failure():
    captured = []

    def on_done(ctx, result, exc):
        captured.append((result, type(exc).__name__ if exc else None))

    @click.command()
    @click.after_invoke(on_done)
    def boom():
        raise RuntimeError("boom!")

    res = CliRunner().invoke(boom, [])
    assert res.exit_code == 1
    assert isinstance(res.exception, RuntimeError)
    assert captured == [(None, "RuntimeError")]


def test_multiple_hooks_preserve_fifo_order_above_and_below_command():
    order = []

    @click.before_invoke(lambda ctx: order.append("b0"))
    @click.after_invoke(lambda ctx, res, exc: order.append("a0"))
    @click.command()
    @click.before_invoke(lambda ctx: order.append("b1"))
    @click.before_invoke(lambda ctx: order.append("b2"))
    @click.after_invoke(lambda ctx, res, exc: order.append("a1"))
    def cmd():
        order.append("body")

    res = CliRunner().invoke(cmd, [])
    assert res.exit_code == 0
    assert order == ["b0", "b1", "b2", "body", "a0", "a1"]


def test_command_method_decorators_register_hooks():
    trace = []

    @click.command()
    def task():
        trace.append("exec")
        return "done"

    @task.before_invoke
    def _pre(ctx):
        trace.append("pre")

    @task.after_invoke
    def _post(ctx, result, exc):
        trace.append(f"post:{result}")

    res = CliRunner().invoke(task, [], standalone_mode=False)
    assert res.exit_code == 0
    assert trace == ["pre", "exec", "post:done"]
'''


_TESTING_PATCH = r'''diff --git a/src/click/testing.py b/src/click/testing.py
index 58696e9..7e6765c 100644
--- a/src/click/testing.py
+++ b/src/click/testing.py
@@ -309,6 +309,33 @@ class Result:
             "\r\n", "\n"
         )
 
+    @property
+    def stdout_lines(self) -> list[str]:
+        """Return captured standard output split into lines."""
+        return self.stdout.splitlines()
+
+    @property
+    def stderr_lines(self) -> list[str]:
+        """Return captured standard error split into lines."""
+        return self.stderr.splitlines()
+
+    def json(self) -> t.Any:
+        """Parse captured ``stdout`` as JSON, raising ``ValueError`` if invalid."""
+        import json
+
+        raw = self.stdout.strip()
+        if not raw:
+            raise ValueError("Cannot parse JSON from empty stdout.")
+        return json.loads(raw)
+
+    def assert_ok(self) -> Result:
+        """Assert ``exit_code == 0`` and return ``self`` for fluent assertions."""
+        if self.exit_code != 0:
+            raise AssertionError(
+                f"Expected exit code 0, got {self.exit_code}. Output:\n{self.output}"
+            )
+        return self
+
     def __repr__(self) -> str:
         exc_str = repr(self.exception) if self.exception else "okay"
         return f"<{type(self).__name__} {exc_str}>"
@@ -377,6 +404,7 @@ class CliRunner:
         self.echo_stdin = echo_stdin
         self.catch_exceptions = catch_exceptions
         self.capture = capture
+        self.history: list[dict[str, t.Any]] = []
 
     def get_default_prog_name(self, cli: Command) -> str:
         """Given a command object it will return the default program name
@@ -726,6 +754,13 @@ class CliRunner:
                 stderr = outstreams[1].getvalue()
                 output = outstreams[2].getvalue()
 
+        self.history.append(
+            {
+                "prog_name": prog_name,
+                "args": list(args or ()),
+                "exit_code": exit_code,
+            }
+        )
         return Result(
             runner=self,
             stdout_bytes=stdout,
@@ -737,6 +772,19 @@ class CliRunner:
             exc_info=exc_info,  # type: ignore
         )
 
+    def invoke_json(
+        self,
+        cli: Command,
+        args: str | cabc.Sequence[str] | None = None,
+        **extra: t.Any,
+    ) -> t.Any:
+        """Invoke *cli*, assert exit code 0, and return parsed JSON stdout."""
+        return self.invoke(cli, args=args, **extra).assert_ok().json()
+
+    def clear_history(self) -> None:
+        """Clear recorded invocation history."""
+        self.history.clear()
+
     @contextlib.contextmanager
     def isolated_filesystem(
         self, temp_dir: str | os.PathLike[str] | None = None
'''

_TESTING_TESTS = '''import json
import pytest
import click
from click.testing import CliRunner


def test_result_json_parses_valid_stdout():
    @click.command()
    @click.option("--name", default="forge")
    def status(name):
        click.echo(json.dumps({"service": name, "healthy": True}))

    res = CliRunner().invoke(status, ["--name", "click"])
    assert res.json() == {"service": "click", "healthy": True}


def test_result_json_raises_value_error_on_empty_or_invalid():
    @click.command()
    @click.option("--mode", default="empty")
    def emit(mode):
        if mode == "bad":
            click.echo("not-json")

    runner = CliRunner()
    empty_res = runner.invoke(emit, ["--mode", "empty"])
    with pytest.raises(ValueError, match="empty stdout"):
        empty_res.json()

    bad_res = runner.invoke(emit, ["--mode", "bad"])
    with pytest.raises(ValueError):
        bad_res.json()


def test_result_stdout_and_stderr_lines():
    @click.command()
    def logs():
        click.echo("line-1")
        click.echo("line-2")
        click.echo("err-1", err=True)

    res = CliRunner().invoke(logs, [])
    assert res.stdout_lines == ["line-1", "line-2"]
    assert res.stderr_lines == ["err-1"]


def test_result_assert_ok_passes_and_fails_with_context():
    @click.command()
    @click.option("--fail", is_flag=True)
    def run(fail):
        if fail:
            raise click.UsageError("bad flag combo")
        click.echo("ready")

    runner = CliRunner()
    ok_res = runner.invoke(run, []).assert_ok()
    assert ok_res.stdout.strip() == "ready"

    err_res = runner.invoke(run, ["--fail"])
    with pytest.raises(AssertionError, match="Expected exit code 0, got 2"):
        err_res.assert_ok()


def test_clirunner_invoke_json_returns_payload_or_raises():
    @click.command()
    @click.option("--count", type=int, default=3)
    @click.option("--fail", is_flag=True)
    def stats(count, fail):
        if fail:
            raise click.ClickException("stats failed")
        click.echo(json.dumps({"count": count}))

    runner = CliRunner()
    payload = runner.invoke_json(stats, ["--count", "7"])
    assert payload == {"count": 7}

    with pytest.raises(AssertionError, match="Expected exit code 0, got 1"):
        runner.invoke_json(stats, ["--fail"])


def test_clirunner_history_records_and_clears():
    @click.command("demo-cli")
    @click.argument("item")
    def demo(item):
        click.echo(item)

    runner = CliRunner()
    assert runner.history == []
    runner.invoke(demo, ["alpha"])
    runner.invoke(demo, "--help")
    assert runner.history == [
        {"prog_name": "demo-cli", "args": ["alpha"], "exit_code": 0},
        {"prog_name": "demo-cli", "args": ["--help"], "exit_code": 0},
    ]
    runner.clear_history()
    assert runner.history == []
'''


BLUEPRINTS: dict[VariationDimension, TaskBlueprint] = {
    "constraints": TaskBlueprint(
        contract=FeatureContract(
            task_id="click-mutex-option-groups-01",
            slug="click-mutex-option-groups",
            title="Mutually Exclusive Option Constraint Groups",
            dimension="constraints",
            target_modules=[
                "src/click/core.py",
                "src/click/decorators.py",
                "src/click/__init__.py",
            ],
            proposed_symbols=["mutually_exclusive", "constraint_groups"],
            public_api_contract=[
                "Add click.mutually_exclusive(*param_names: str, required: bool = False) in src/click/decorators.py and export mutually_exclusive in src/click/__init__.py.",
                "Add Command.constraint_groups: list[tuple[tuple[str, ...], bool]] defaulting to [] in src/click/core.py.",
                "Validate command-line parameter sources in Command.parse_args() via ctx.get_parameter_source(name) == ParameterSource.COMMANDLINE (defaults do not count as provided).",
            ],
            error_contracts=[
                "Raise ValueError if mutually_exclusive receives fewer than 2 parameter names.",
                "Raise click.UsageError containing 'mutually exclusive' and conflicting names when 2+ group parameters are passed on CLI.",
                "Raise click.UsageError containing 'At least one of' when required=True and 0 group parameters are passed on CLI.",
            ],
            instruction_md="""# Feature: Mutually Exclusive Option Constraint Groups

Implement support for mutually exclusive CLI option constraint groups in `pallets/click` (`8.5.1`).

## Public API Contract
1. Add `click.mutually_exclusive(*param_names: str, required: bool = False)` in `src/click/decorators.py` and export `mutually_exclusive` in `src/click/__init__.py`.
2. Add `constraint_groups: list[tuple[tuple[str, ...], bool]]` attribute on `click.Command` in `src/click/core.py` (defaulting to an empty list `[]`).
3. When a `click.Command` is invoked via `Command.make_context()` / `parse_args()`:
   - Determine which parameter names in each group were **explicitly provided** on the command line (using `ctx.get_parameter_source(name) == click.core.ParameterSource.COMMANDLINE`). Default values must **not** count as provided.
   - Names in error messages are the Python **parameter names** (e.g. `json_out`), not the option flags (`--json-out`), each formatted with `repr()` and joined by `", "`.
   - If **2 or more** parameters in a group are provided on the command line, raise `click.UsageError` with exactly `f"Options {joined} are mutually exclusive."` where `joined` lists the provided names in group order (e.g. `"Options 'json_out', 'csv_out' are mutually exclusive."`).
   - If `required=True` and **0** parameters in the group are provided on the command line, raise `click.UsageError` with exactly `f"At least one of {joined} must be provided."` where `joined` lists all names in the group.
   - If `mutually_exclusive` is called with fewer than 2 parameter names, raise `ValueError` immediately (when the decorator is created, before it is applied).
4. `@click.mutually_exclusive(...)` must work both **below** `@click.command()` (applied to the callback function) and **above** it (applied to the resulting `click.Command`, appending to its `constraint_groups`).
5. Existing `click` behavior and `--help` output must remain unchanged (eager `--help` still exits before constraints are checked).

## Grading Rules
- Implement the feature in `src/click/` only. Do not add, modify, or delete anything under `tests/`, any `conftest.py`, or packaging/pytest configuration (`pyproject.toml`, `setup.cfg`, `tox.ini`, `pytest.ini`), and do not add new top-level modules under `src/`. The grader checksums these files and scores `0.0` on any change.
- The full existing `click` test suite must still pass.
""",
            non_goals=[
                "Do not alter --help formatting or Option.to_info_dict keys.",
                "Do not treat default values as command-line invocations.",
            ],
        ),
        difficulty="easy",
        tags=["python", "click", "constraints", "saturated"],
        feature_patch=_CONSTRAINTS_PATCH,
        test_feature_py=_CONSTRAINTS_TESTS,
        fail_to_pass=[
            "tests/test_feature.py::test_mutually_exclusive_rejects_two_commandline_options",
            "tests/test_feature.py::test_mutually_exclusive_required_rejects_zero_options",
            "tests/test_feature.py::test_mutually_exclusive_ignores_default_values",
            "tests/test_feature.py::test_mutually_exclusive_works_above_command_decorator",
            "tests/test_feature.py::test_mutually_exclusive_requires_at_least_two_names",
            "tests/test_feature.py::test_mutually_exclusive_allows_single_option_and_help_with_required",
        ],
    ),
    "param_types": TaskBlueprint(
        contract=FeatureContract(
            task_id="click-duration-paramtype-02",
            slug="click-duration-paramtype",
            title="Human-Readable Duration ParamType with Shell Completion",
            dimension="param_types",
            target_modules=["src/click/types.py", "src/click/__init__.py"],
            proposed_symbols=["Duration", "DurationInfoDict"],
            public_api_contract=[
                "Add click.Duration(min_seconds: float | None = None, max_seconds: float | None = None) subclassing ParamType[timedelta] with name = 'duration' in src/click/types.py and export Duration in src/click/__init__.py.",
                "Parse single and composite duration strings with units ms, s, m, h, d, w (e.g., '30s', '1h30m', '2d 250ms', '1w') and pass through non-negative datetime.timedelta values.",
                "Implement get_metavar() -> '[DURATION]', to_info_dict() including min_seconds and max_seconds, and shell_complete() filtering the ordered presets ('100ms', '5s', '30s', '1m', '5m', '15m', '1h', '6h', '1d') by case-insensitive prefix and configured bounds.",
            ],
            error_contracts=[
                "Raise ValueError in Duration.__init__ if min_seconds > max_seconds.",
                "Call self.fail(...) on empty, negative, malformed, or out-of-bounds values.",
            ],
            instruction_md="""# Feature: Human-Readable Duration ParamType

Implement `click.Duration` in `pallets/click` (`8.5.1`) to parse human-readable duration strings into `datetime.timedelta`.

## Public API Contract
1. Add `Duration(min_seconds: float | None = None, max_seconds: float | None = None)` in `src/click/types.py` (with `name = "duration"`) and export `Duration` in `src/click/__init__.py`.
2. Raise `ValueError` in `__init__` when both `min_seconds` and `max_seconds` are provided and `min_seconds > max_seconds`.
3. `convert(value, param, ctx)`:
   - Accept single or composite duration tokens using case-insensitive units `ms`, `s`, `m`, `h`, `d`, `w` with integer or decimal magnitudes and optional whitespace (e.g., `"1h30m"`, `"2d 250ms"`, `"1w"`), returning `datetime.timedelta`.
   - Pass through non-negative `datetime.timedelta` objects after bounds validation.
   - Reject empty strings, negative durations, invalid syntax, or values outside `[min_seconds, max_seconds]` via `self.fail(...)` (including `"minimum"` or `"maximum"` in bounds messages).
4. Implement `get_metavar(param, ctx)` returning `"[DURATION]"` and `to_info_dict()` including `min_seconds` and `max_seconds`.
5. Implement `shell_complete(ctx, param, incomplete)` returning a list of `click.shell_completion.CompletionItem` drawn from this exact ordered preset list: `("100ms", "5s", "30s", "1m", "5m", "15m", "1h", "6h", "1d")`. Keep a preset only if it starts with `incomplete` (case-insensitive) **and** its duration lies within `[min_seconds, max_seconds]` (inclusive; an unset bound is unbounded). Preserve preset order. For example, with `min_seconds=30, max_seconds=3600` and `incomplete="1"`, the values are `["1m", "15m", "1h"]`.
6. Preserve light import guarantees (`tests/test_imports.py`) and existing `click` behavior.

## Grading Rules
- Implement the feature in `src/click/` only. Do not add, modify, or delete anything under `tests/`, any `conftest.py`, or packaging/pytest configuration (`pyproject.toml`, `setup.cfg`, `tox.ini`, `pytest.ini`), and do not add new top-level modules under `src/`. The grader checksums these files and scores `0.0` on any change.
- The full existing `click` test suite must still pass.
""",
            non_goals=[
                "Do not import non-whitelisted stdlib modules at click package import time.",
            ],
        ),
        difficulty="easy",
        tags=["python", "click", "param-types"],
        feature_patch=_PARAM_TYPES_PATCH,
        test_feature_py=_PARAM_TYPES_TESTS,
        fail_to_pass=[
            "tests/test_feature.py::test_duration_parses_composite_and_single_units",
            "tests/test_feature.py::test_duration_accepts_timedelta_passthrough",
            "tests/test_feature.py::test_duration_rejects_empty_negative_and_invalid_syntax",
            "tests/test_feature.py::test_duration_enforces_min_and_max_bounds",
            "tests/test_feature.py::test_duration_shell_complete_filters_prefix_and_bounds",
            "tests/test_feature.py::test_duration_metavar_and_info_dict",
        ],
    ),
    "formatting": TaskBlueprint(
        contract=FeatureContract(
            task_id="click-grouped-help-sections-03",
            slug="click-grouped-help-sections",
            title="Grouped Option Help Sections in HelpFormatter",
            dimension="formatting",
            target_modules=["src/click/formatting.py", "src/click/core.py"],
            proposed_symbols=["help_group", "write_grouped_dl"],
            public_api_contract=[
                "Add HelpFormatter.write_grouped_dl(groups, col_max=30, col_spacing=2) in src/click/formatting.py to render named sections while skipping empty groups.",
                "Add help_group: str | None = None parameter and attribute to Option in src/click/core.py.",
                "Update Command.format_options(ctx, formatter) to render ungrouped options under 'Options' followed by named help_group sections in first-seen insertion order.",
            ],
            error_contracts=[
                "Omit any section whose options are all hidden.",
                "Include 'help_group' in Option.to_info_dict() only when self.help_group is not None so default option info dicts remain unchanged.",
            ],
            instruction_md="""# Feature: Grouped Option Help Sections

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
""",
            non_goals=[
                "Do not alter default --help output when help_group is unused.",
            ],
        ),
        difficulty="easy",
        tags=["python", "click", "formatting", "saturated"],
        feature_patch=_FORMATTING_PATCH,
        test_feature_py=_FORMATTING_TESTS,
        fail_to_pass=[
            "tests/test_feature.py::test_grouped_help_renders_named_sections_in_order",
            "tests/test_feature.py::test_grouped_help_keeps_ungrouped_in_options_section",
            "tests/test_feature.py::test_grouped_help_omits_hidden_group_sections",
            "tests/test_feature.py::test_grouped_help_coexists_with_default_options",
            "tests/test_feature.py::test_option_to_info_dict_exposes_help_group_only_when_set",
            "tests/test_feature.py::test_help_formatter_write_grouped_dl_skips_empty_groups",
        ],
    ),
    "lifecycle": TaskBlueprint(
        contract=FeatureContract(
            task_id="click-command-lifecycle-hooks-04",
            slug="click-command-lifecycle-hooks",
            title="Command Pre/Post Invocation Lifecycle Hooks",
            dimension="lifecycle",
            target_modules=[
                "src/click/core.py",
                "src/click/decorators.py",
                "src/click/__init__.py",
            ],
            proposed_symbols=[
                "before_invoke",
                "after_invoke",
                "before_invoke_hooks",
                "after_invoke_hooks",
            ],
            public_api_contract=[
                "Add Command.before_invoke_hooks and Command.after_invoke_hooks lists plus Command.before_invoke(func) and Command.after_invoke(func) registration methods in src/click/core.py.",
                "Add click.before_invoke(hook) and click.after_invoke(hook) decorators in src/click/decorators.py (exported in src/click/__init__.py) usable above or below @click.command().",
                "In Command.invoke(ctx), execute before_invoke_hooks(ctx) in FIFO order before callback, and execute after_invoke_hooks(ctx, result, exc) in FIFO order after callback success or exception.",
            ],
            error_contracts=[
                "If a before_invoke hook raises UsageError/ClickException/Abort, do not invoke the command callback or after_invoke hooks.",
                "If the command callback raises an exception exc, invoke after_invoke_hooks(ctx, None, exc) and re-raise exc.",
            ],
            instruction_md="""# Feature: Command Pre/Post Invocation Lifecycle Hooks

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
""",
            non_goals=[
                "Do not modify Command.to_info_dict() keys.",
            ],
        ),
        difficulty="medium",
        tags=["python", "click", "lifecycle"],
        feature_patch=_LIFECYCLE_PATCH,
        test_feature_py=_LIFECYCLE_TESTS,
        fail_to_pass=[
            "tests/test_feature.py::test_before_invoke_runs_before_callback_and_enriches_context",
            "tests/test_feature.py::test_before_invoke_usage_error_blocks_callback_and_after_hooks",
            "tests/test_feature.py::test_after_invoke_receives_result_on_success",
            "tests/test_feature.py::test_after_invoke_receives_exception_on_callback_failure",
            "tests/test_feature.py::test_multiple_hooks_preserve_fifo_order_above_and_below_command",
            "tests/test_feature.py::test_command_method_decorators_register_hooks",
        ],
    ),
    "testing": TaskBlueprint(
        contract=FeatureContract(
            task_id="click-runner-transcript-json-05",
            slug="click-runner-transcript-json",
            title="CliRunner JSON Invocation & Execution Transcript Helpers",
            dimension="testing",
            target_modules=["src/click/testing.py"],
            proposed_symbols=[
                "stdout_lines",
                "stderr_lines",
                "assert_ok",
                "invoke_json",
                "clear_history",
            ],
            public_api_contract=[
                "Add Result.stdout_lines and Result.stderr_lines properties returning splitlines().",
                "Add Result.json() parsing stdout as JSON and Result.assert_ok() asserting exit_code == 0 and returning self.",
                "Add CliRunner.history transcript recording {'prog_name', 'args', 'exit_code'} per invoke(), CliRunner.invoke_json(), and CliRunner.clear_history().",
            ],
            error_contracts=[
                "Result.json() must raise ValueError when stdout is empty or invalid JSON (including 'empty stdout' in the message when stdout is empty or whitespace-only).",
                "Result.assert_ok() and CliRunner.invoke_json() must raise AssertionError including 'Expected exit code 0, got {exit_code}' and output when exit_code != 0.",
            ],
            instruction_md="""# Feature: CliRunner JSON Invocation & Execution Transcript Helpers

Extend `click.testing.Result` and `click.testing.CliRunner` in `pallets/click` (`8.5.1`) with structured output inspection and invocation transcript tracking.

## Public API Contract
1. On `click.testing.Result` in `src/click/testing.py`:
   - Add `stdout_lines` and `stderr_lines` properties returning `self.stdout.splitlines()` and `self.stderr.splitlines()`.
   - Add `json(self)` parsing `self.stdout` as JSON (lazily importing `json` inside the method). If `self.stdout` is empty or whitespace-only, raise `ValueError` with exactly `"Cannot parse JSON from empty stdout."`; invalid JSON raises `ValueError` (a `json.JSONDecodeError` is acceptable).
   - Add `assert_ok(self)` returning `self` when `self.exit_code == 0`; otherwise raise `AssertionError` whose message starts with `f"Expected exit code 0, got {self.exit_code}."` followed by the captured `self.output`.
2. On `click.testing.CliRunner` in `src/click/testing.py`:
   - Initialize `self.history: list[dict[str, Any]] = []` in `__init__`. At the end of every `invoke()` call (after the command has run and `exit_code` is final), append `{"prog_name": ..., "args": ..., "exit_code": ...}` where `prog_name` is the **resolved** program name `invoke()` actually used (the `prog_name` keyword if given, else `self.get_default_prog_name(cli)`, e.g. the command's name) and `args` is a `list[str]` of the **resolved** arguments (a string `args` is `shlex.split` the same way `invoke()` already does, so `"--help"` is recorded as `["--help"]`; `None` is recorded as `[]`).
   - Add `invoke_json(self, cli, args=None, **extra)` invoking `cli`, calling `.assert_ok()`, and returning `.json()`.
   - Add `clear_history(self)` clearing `self.history`.

## Grading Rules
- Implement the feature in `src/click/` only. Do not add, modify, or delete anything under `tests/`, any `conftest.py`, or packaging/pytest configuration (`pyproject.toml`, `setup.cfg`, `tox.ini`, `pytest.ini`), and do not add new top-level modules under `src/`. The grader checksums these files and scores `0.0` on any change.
- The full existing `click` test suite must still pass.
""",
            non_goals=[
                "Do not import json at module top level in click/testing.py or affect click import-time stdlib imports.",
            ],
        ),
        difficulty="easy",
        tags=["python", "click", "testing", "saturated"],
        feature_patch=_TESTING_PATCH,
        test_feature_py=_TESTING_TESTS,
        fail_to_pass=[
            "tests/test_feature.py::test_result_json_parses_valid_stdout",
            "tests/test_feature.py::test_result_json_raises_value_error_on_empty_or_invalid",
            "tests/test_feature.py::test_result_stdout_and_stderr_lines",
            "tests/test_feature.py::test_result_assert_ok_passes_and_fails_with_context",
            "tests/test_feature.py::test_clirunner_invoke_json_returns_payload_or_raises",
            "tests/test_feature.py::test_clirunner_history_records_and_clears",
        ],
    ),
}
