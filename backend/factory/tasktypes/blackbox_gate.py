"""8.4 AST black-box test gate: forbids private attributes, source inspection, and non-allowlisted imports."""

from __future__ import annotations

import ast
import pathlib
import sys
from dataclasses import dataclass, field
from typing import Iterable


@dataclass
class BlackboxGateResult:
    passed: bool
    violations: list[str] = field(default_factory=list)


def collect_public_package_exports(pkg_dir: pathlib.Path) -> set[str]:
    """Collect non-private top-level symbols and submodule names under `src/<pkg>/` via AST."""
    exports: set[str] = set()
    if not pkg_dir.is_dir():
        return exports
    for py_file in sorted(pkg_dir.rglob("*.py")):
        if not py_file.stem.startswith("_"):
            exports.add(py_file.stem)
        try:
            tree = ast.parse(py_file.read_text(encoding="utf-8", errors="ignore"))
        except SyntaxError:
            continue
        for node in tree.body:
            if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                if not node.name.startswith("_"):
                    exports.add(node.name)
            elif isinstance(node, ast.ImportFrom):
                for alias in node.names:
                    name = alias.asname or alias.name
                    if name != "*" and not name.startswith("_"):
                        exports.add(name)
            elif isinstance(node, ast.Assign):
                for tgt in node.targets:
                    if isinstance(tgt, ast.Name):
                        if tgt.id == "__all__" and isinstance(node.value, (ast.List, ast.Tuple, ast.Set)):
                            for elt in node.value.elts:
                                if isinstance(elt, ast.Constant) and isinstance(elt.value, str) and not elt.value.startswith("_"):
                                    exports.add(elt.value)
                        elif not tgt.id.startswith("_"):
                            exports.add(tgt.id)
            elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
                if not node.target.id.startswith("_"):
                    exports.add(node.target.id)
    return exports


def _extract_interface_names(interface: Iterable[str]) -> set[str]:
    names: set[str] = set()
    for item in interface:
        text = str(item).strip()
        if not text:
            continue
        # Handle "click.core.helper(a, b)" or "helper"
        head = text.split("(", 1)[0].strip()
        for part in head.split("."):
            clean = part.strip()
            if clean:
                names.add(clean)
    return names


def check_blackbox_tests(
    test_source: str,
    *,
    task_type: str = "feature",
    package: str = "click",
    public_api_exports: Iterable[str] = (),
    interface: Iterable[str] = (),
) -> BlackboxGateResult:
    """Validate Head B tests against the 8.4 black-box AST allowlist."""
    violations: list[str] = []
    try:
        tree = ast.parse(test_source)
    except SyntaxError as exc:
        return BlackboxGateResult(passed=False, violations=[f"SyntaxError at line {exc.lineno}: {exc.msg}"])

    allowed_stdlib = getattr(sys, "stdlib_module_names", frozenset())
    allowed_top_modules = set(allowed_stdlib) | {"pytest", package}
    if task_type == "refactor":
        allowed_top_modules.add("fb_structure")

    iface_names = _extract_interface_names(interface)
    allowed_pkg_names = set(public_api_exports) | iface_names

    # Also allow submodule names of package (e.g. click.testing, click.core)
    pkg_aliases: set[str] = set()

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                top = alias.name.split(".", 1)[0]
                if top not in allowed_top_modules:
                    violations.append(f"Disallowed import {alias.name!r} (only stdlib, pytest, {package}" + (", fb_structure" if task_type == "refactor" else "") + " allowed)")
                if top == package:
                    pkg_aliases.add(alias.asname or top)
        elif isinstance(node, ast.ImportFrom):
            mod = node.module or ""
            top = mod.split(".", 1)[0] if mod else ""
            if top not in allowed_top_modules:
                violations.append(f"Disallowed import from {mod!r}")
                continue
            if top == package:
                for alias in node.names:
                    imported = alias.name
                    if imported == "*":
                        violations.append(f"Wildcard import from {mod!r} is disallowed")
                    elif imported.startswith("_") and imported not in iface_names:
                        violations.append(f"Private import {mod}.{imported} not listed in interface")
                    elif allowed_pkg_names and imported not in allowed_pkg_names:
                        # Allow direct submodule import like `from click import testing`
                        if mod == package and imported in {"core", "decorators", "exceptions", "formatting", "parser", "termui", "testing", "types", "utils", "fields", "schema", "validate", "error_store"}:
                            pkg_aliases.add(alias.asname or imported)
                        else:
                            violations.append(f"Imported name {mod}.{imported} is not in public API or interface")

        elif isinstance(node, ast.Attribute):
            # Reject private attribute access ._x unless listed in interface
            if node.attr.startswith("_") and not (node.attr.startswith("__") and node.attr.endswith("__")):
                if node.attr not in iface_names:
                    violations.append(f"Private attribute access '.{node.attr}' not allowed unless listed in interface")

            # Reject inspect.getsource / getsourcelines / getfile
            if node.attr in {"getsource", "getsourcelines", "getsourcefile", "getfile"}:
                violations.append(f"Source inspection call '.{node.attr}' is forbidden in black-box tests")

            # Check pkg.X against public API / interface when pkg is an alias of target package
            if isinstance(node.value, ast.Name) and node.value.id in pkg_aliases:
                is_dunder = node.attr.startswith("__") and node.attr.endswith("__")
                if allowed_pkg_names and not is_dunder and node.attr not in allowed_pkg_names and node.attr not in {"testing", "core", "decorators", "exceptions", "formatting", "types", "fields", "schema", "validate"}:
                    violations.append(f"Package attribute '{node.value.id}.{node.attr}' is not in public API or interface")

        elif isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name) and node.func.id == "open":
                for arg in node.args[:1]:
                    if isinstance(arg, ast.Constant) and isinstance(arg.value, str) and "src/" in arg.value:
                        violations.append(f"Direct source file read {arg.value!r} is forbidden in black-box tests")

    return BlackboxGateResult(passed=len(violations) == 0, violations=violations)
