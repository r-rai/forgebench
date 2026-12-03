"""8.6 Deterministic structural AST assertion library for refactor F2P tests.

Standalone stdlib module copied into refactor task `tests/fb_structure.py` so grader
tests can import `fb_structure` under `pytest -c /dev/null --rootdir /tests`.
"""

from __future__ import annotations

import ast
import hashlib
import importlib
import importlib.util
import inspect
import pathlib
from typing import Any


def _resolve_module_source(module: str) -> tuple[str, pathlib.Path | None]:
    """Resolve a dotted module name (e.g. 'click.core') or file path to its Python source."""
    candidate = pathlib.Path(module)
    if candidate.is_file():
        return candidate.read_text(encoding="utf-8"), candidate

    # Search relative to CWD or /app/src
    for root in (pathlib.Path.cwd(), pathlib.Path("/app"), pathlib.Path.cwd() / "src", pathlib.Path("/app/src")):
        p = root / module
        if p.is_file():
            return p.read_text(encoding="utf-8"), p
        if "." in module and not module.endswith(".py"):
            rel = module.replace(".", "/") + ".py"
            p_mod = root / rel
            if p_mod.is_file():
                return p_mod.read_text(encoding="utf-8"), p_mod
            p_init = root / module.replace(".", "/") / "__init__.py"
            if p_init.is_file():
                return p_init.read_text(encoding="utf-8"), p_init

    mod = importlib.import_module(module)
    src_file = inspect.getsourcefile(mod)
    if src_file:
        p_src = pathlib.Path(src_file)
        if p_src.is_file():
            return p_src.read_text(encoding="utf-8"), p_src
    return inspect.getsource(mod), None


def _find_qualname_node(
    tree: ast.AST, qualname: str
) -> ast.FunctionDef | ast.AsyncFunctionDef:
    parts = [p for p in qualname.split(".") if p]
    if not parts:
        raise ValueError("qualname must be non-empty")

    current: ast.AST = tree
    for idx, part in enumerate(parts):
        body = getattr(current, "body", [])
        # Pick the last matching definition so @typing.overload stubs do not shadow the implementation.
        match = None
        for node in body:
            if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == part:
                match = node
        if match is None:
            raise LookupError(f"Could not find {qualname!r} (missing {part!r})")
        if idx < len(parts) - 1:
            current = match
        else:
            if not isinstance(match, (ast.FunctionDef, ast.AsyncFunctionDef)):
                raise LookupError(f"{qualname!r} is not a function or method")
            return match
    raise LookupError(f"Could not find {qualname!r}")


def _call_names(call_node: ast.Call) -> set[str]:
    names: set[str] = set()
    func = call_node.func
    if isinstance(func, ast.Name):
        names.add(func.id)
    elif isinstance(func, ast.Attribute):
        names.add(func.attr)
        parts: list[str] = [func.attr]
        cur = func.value
        while isinstance(cur, ast.Attribute):
            parts.append(cur.attr)
            cur = cur.value
        if isinstance(cur, ast.Name):
            parts.append(cur.id)
        names.add(".".join(reversed(parts)))
    return names


def calls(module: str, qualname: str, callee: str) -> bool:
    """Return True if function/method `qualname` in `module` calls `callee`."""
    source, _ = _resolve_module_source(module)
    tree = ast.parse(source)
    fn_node = _find_qualname_node(tree, qualname)
    short_callee = callee.split(".")[-1]
    for node in ast.walk(fn_node):
        if isinstance(node, ast.Call):
            c_names = _call_names(node)
            if callee in c_names or short_callee in c_names:
                return True
    return False


def _count_statements(stmts: list[ast.stmt]) -> int:
    total = 0
    for stmt in stmts:
        total += 1
        for child_list_name in ("body", "orelse", "finalbody"):
            sub = getattr(stmt, child_list_name, None)
            if isinstance(sub, list):
                total += _count_statements(sub)
        handlers = getattr(stmt, "handlers", None)
        if isinstance(handlers, list):
            for h in handlers:
                total += _count_statements(getattr(h, "body", []))
    return total


def max_statements(module: str, qualname: str) -> int:
    """Return total AST statement count inside `qualname` in `module`."""
    source, _ = _resolve_module_source(module)
    tree = ast.parse(source)
    fn_node = _find_qualname_node(tree, qualname)
    return _count_statements(fn_node.body)


class _AstNormalizer(ast.NodeTransformer):
    """Normalize local names/attributes/constants into canonical structural placeholders."""

    def __init__(self) -> None:
        self._name_map: dict[str, str] = {}

    def _slot(self, key: str) -> str:
        if key not in self._name_map:
            self._name_map[key] = f"V{len(self._name_map)}"
        return self._name_map[key]

    def visit_Name(self, node: ast.Name) -> ast.AST:
        return ast.copy_location(ast.Name(id=self._slot(node.id), ctx=node.ctx), node)

    def visit_arg(self, node: ast.arg) -> ast.AST:
        return ast.copy_location(ast.arg(arg=self._slot(node.arg), annotation=None), node)

    def visit_Attribute(self, node: ast.Attribute) -> ast.AST:
        node.value = self.visit(node.value)
        return ast.copy_location(ast.Attribute(value=node.value, attr="ATTR", ctx=node.ctx), node)


def ast_fingerprint(stmts: list[ast.stmt]) -> str:
    """Return a deterministic normalized-AST SHA-256 fingerprint for a sequence of statements."""
    mod = ast.Module(body=[ast.fix_missing_locations(s) for s in stmts], type_ignores=[])
    norm = _AstNormalizer().visit(ast.parse(ast.unparse(mod)))
    dumped = ast.dump(norm, annotate_fields=True, include_attributes=False)
    return hashlib.sha256(dumped.encode("utf-8")).hexdigest()[:16]


def has_clone(module: str, qualname: str, fingerprint: str, min_stmts: int = 3) -> bool:
    """Return True if any contiguous statement slice (>= min_stmts) in `qualname` matches `fingerprint`."""
    source, _ = _resolve_module_source(module)
    tree = ast.parse(source)
    fn_node = _find_qualname_node(tree, qualname)

    def _walk_blocks(stmts: list[ast.stmt]) -> bool:
        n = len(stmts)
        for i in range(n):
            for j in range(i + min_stmts, n + 1):
                if ast_fingerprint(stmts[i:j]) == fingerprint:
                    return True
        for s in stmts:
            for attr in ("body", "orelse", "finalbody"):
                sub = getattr(s, attr, None)
                if isinstance(sub, list) and _walk_blocks(sub):
                    return True
            for h in getattr(s, "handlers", None) or []:
                if _walk_blocks(getattr(h, "body", [])):
                    return True
        return False

    return _walk_blocks(fn_node.body)


def signature_of(module: str, qualname: str) -> dict[str, Any]:
    """Return normalized signature metadata (parameter names, kinds, defaults) for `qualname`."""
    source, _ = _resolve_module_source(module)
    tree = ast.parse(source)
    fn_node = _find_qualname_node(tree, qualname)
    args = fn_node.args

    params: list[dict[str, Any]] = []
    pos_args = list(args.posonlyargs) + list(args.args)
    n_pos = len(pos_args)
    n_def = len(args.defaults)
    default_offset = n_pos - n_def

    for idx, a in enumerate(pos_args):
        kind = "POSITIONAL_ONLY" if idx < len(args.posonlyargs) else "POSITIONAL_OR_KEYWORD"
        has_def = idx >= default_offset
        def_repr = ast.unparse(args.defaults[idx - default_offset]) if has_def else None
        params.append({"name": a.arg, "kind": kind, "hasDefault": has_def, "default": def_repr})

    if args.vararg:
        params.append({"name": args.vararg.arg, "kind": "VAR_POSITIONAL", "hasDefault": False, "default": None})

    for idx, a in enumerate(args.kwonlyargs):
        kw_def = args.kw_defaults[idx]
        has_def = kw_def is not None
        params.append(
            {
                "name": a.arg,
                "kind": "KEYWORD_ONLY",
                "hasDefault": has_def,
                "default": ast.unparse(kw_def) if kw_def is not None else None,
            }
        )

    if args.kwarg:
        params.append({"name": args.kwarg.arg, "kind": "VAR_KEYWORD", "hasDefault": False, "default": None})

    return {
        "name": fn_node.name,
        "params": params,
        "paramNames": [p["name"] for p in params],
    }
