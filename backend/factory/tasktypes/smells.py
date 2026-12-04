"""W11 deterministic AST smell detector & code complexity metrics for procedural refactor tasks."""

from __future__ import annotations

import ast
from dataclasses import dataclass, field
from typing import Any

from backend.factory.templates.fb_structure import _count_statements, ast_fingerprint

_SKIP_FILENAMES = frozenset({"__init__.py", "_compat.py", "_winconsole.py", "_termui_impl.py"})


@dataclass
class SmellCandidate:
    """Single deterministic refactoring candidate extracted from target module ASTs."""

    kind: str  # "duplicate_block" | "high_branch" | "long_function"
    target_file: str
    dimension: str
    qualnames: list[str] = field(default_factory=list)
    line_counts: dict[str, int] = field(default_factory=dict)
    stmt_counts: dict[str, int] = field(default_factory=dict)
    branch_counts: dict[str, int] = field(default_factory=dict)
    clone_fingerprint: str | None = None
    clone_stmt_count: int = 0
    source_excerpt: str = ""
    summary: str = ""

    @property
    def primary_qualname(self) -> str:
        return self.qualnames[0] if self.qualnames else ""


def count_branches(node: ast.AST) -> int:
    """Count AST decision branches inside `node`."""
    total = 0
    for sub in ast.walk(node):
        if isinstance(
            sub,
            (
                ast.If,
                ast.For,
                ast.AsyncFor,
                ast.While,
                ast.ExceptHandler,
                ast.With,
                ast.AsyncWith,
                ast.Assert,
                ast.IfExp,
                ast.comprehension,
            ),
        ):
            total += 1
        elif isinstance(sub, ast.BoolOp):
            total += max(0, len(sub.values) - 1)
    return total


def compute_code_metrics(source: str) -> dict[str, int]:
    """Compute non-empty/non-comment LOC and total AST branches for Python source."""
    lines = sum(
        1
        for raw in source.splitlines()
        if raw.strip() and not raw.lstrip().startswith("#")
    )
    try:
        tree = ast.parse(source)
        branches = count_branches(tree)
    except SyntaxError:
        branches = 0
    return {"lines": lines, "branches": branches}


def _iter_functions(tree: ast.Module) -> list[tuple[str, ast.FunctionDef | ast.AsyncFunctionDef]]:
    """Collect concrete top-level functions and class methods (skipping @overload stubs)."""
    out: list[tuple[str, ast.FunctionDef | ast.AsyncFunctionDef]] = []
    seen_last: dict[str, ast.FunctionDef | ast.AsyncFunctionDef] = {}
    order: list[str] = []

    def _visit_body(stmts: list[ast.stmt], prefix: str = "") -> None:
        for stmt in stmts:
            if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
                qn = f"{prefix}{stmt.name}"
                # Check overload decorator
                is_overload = any(
                    (isinstance(d, ast.Name) and d.id == "overload")
                    or (isinstance(d, ast.Attribute) and d.attr == "overload")
                    for d in stmt.decorator_list
                )
                if is_overload:
                    continue
                if qn not in seen_last:
                    order.append(qn)
                seen_last[qn] = stmt
            elif isinstance(stmt, ast.ClassDef):
                _visit_body(stmt.body, prefix=f"{prefix}{stmt.name}.")

    _visit_body(tree.body)
    for qn in order:
        out.append((qn, seen_last[qn]))
    return out


def _is_skipped_function(qualname: str, node: ast.FunctionDef | ast.AsyncFunctionDef, src_lines: list[str]) -> bool:
    short = qualname.split(".")[-1]
    if short.startswith("__") and short.endswith("__") and short not in {"__call__"}:
        return True
    for dec in node.decorator_list:
        dec_txt = ast.unparse(dec).lower()
        if "deprecated" in dec_txt:
            return True
    start = max(0, node.lineno - 1)
    end = min(len(src_lines), getattr(node, "end_lineno", node.lineno))
    snippet = "\n".join(src_lines[start:end])
    if "sys.platform" in snippet and "win32" in snippet:
        return True
    return False


def _numbered_excerpt(src_lines: list[str], nodes: list[tuple[str, ast.FunctionDef | ast.AsyncFunctionDef]], max_chars: int = 6000) -> str:
    blocks: list[str] = []
    remaining = max_chars
    for qn, fn in nodes:
        start = max(1, fn.lineno)
        end = min(len(src_lines), getattr(fn, "end_lineno", fn.lineno))
        lines = [f"{ln_no:>4}: {src_lines[ln_no - 1]}" for ln_no in range(start, end + 1)]
        block = f"### {qn} (lines {start}-{end})\n" + "\n".join(lines)
        if len(block) > remaining and blocks:
            break
        blocks.append(block[:remaining])
        remaining -= len(block[:remaining])
        if remaining < 200:
            break
    return "\n\n".join(blocks)


def _find_duplicate_blocks(
    rel: str,
    dimension: str,
    src_lines: list[str],
    fns: list[tuple[str, ast.FunctionDef | ast.AsyncFunctionDef]],
    min_stmts: int = 5,
) -> list[SmellCandidate]:
    """Find contiguous >= min_stmts statement clones across >= 2 functions in one module."""
    fn_map = dict(fns)
    # fp -> list of (qualname, stmt_len)
    fp_hits: dict[str, list[tuple[str, int]]] = {}

    def _scan_stmts(qn: str, stmts: list[ast.stmt]) -> None:
        n = len(stmts)
        if n >= min_stmts:
            for length in range(min(n, 14), min_stmts - 1, -1):
                for i in range(n - length + 1):
                    window = stmts[i : i + length]
                    stmt_total = _count_statements(window)
                    if stmt_total < min_stmts:
                        continue
                    # Skip trivial single-return or docstring-only slices
                    if len(window) < min_stmts:
                        continue
                    fp = ast_fingerprint(window)
                    fp_hits.setdefault(fp, []).append((qn, stmt_total))
        for s in stmts:
            for attr in ("body", "orelse", "finalbody"):
                sub = getattr(s, attr, None)
                if isinstance(sub, list) and sub:
                    _scan_stmts(qn, sub)
            for h in getattr(s, "handlers", None) or []:
                body = getattr(h, "body", [])
                if body:
                    _scan_stmts(qn, body)

    for qn, fn in fns:
        body = list(fn.body)
        if (
            body
            and isinstance(body[0], ast.Expr)
            and isinstance(body[0].value, ast.Constant)
            and isinstance(body[0].value.value, str)
        ):
            body = body[1:]
        _scan_stmts(qn, body)

    candidates: list[SmellCandidate] = []
    seen_qn_groups: set[tuple[str, ...]] = set()
    # Prefer longest clone statement count with 2..4 distinct functions
    ranked_fps = sorted(
        fp_hits.items(),
        key=lambda kv: (
            len({qn for qn, _ in kv[1]}),
            max(sc for _, sc in kv[1]),
        ),
        reverse=True,
    )
    for fp, hits in ranked_fps:
        distinct_qns: list[str] = []
        max_sc = 0
        for qn, sc in hits:
            max_sc = max(max_sc, sc)
            if qn not in distinct_qns:
                distinct_qns.append(qn)
        if not (2 <= len(distinct_qns) <= 4):
            continue
        group_key = tuple(sorted(distinct_qns))
        if group_key in seen_qn_groups:
            continue
        seen_qn_groups.add(group_key)
        nodes = [(qn, fn_map[qn]) for qn in distinct_qns]
        line_counts = {
            qn: max(1, (getattr(fn, "end_lineno", fn.lineno) - fn.lineno + 1))
            for qn, fn in nodes
        }
        stmt_counts = {qn: _count_statements(fn.body) for qn, fn in nodes}
        branch_counts = {qn: count_branches(fn) for qn, fn in nodes}
        candidates.append(
            SmellCandidate(
                kind="duplicate_block",
                target_file=rel,
                dimension=dimension,
                qualnames=distinct_qns,
                line_counts=line_counts,
                stmt_counts=stmt_counts,
                branch_counts=branch_counts,
                clone_fingerprint=fp,
                clone_stmt_count=max_sc,
                source_excerpt=_numbered_excerpt(src_lines, nodes),
                summary=(
                    f"Duplicate AST block ({max_sc} statements, fp={fp}) across "
                    f"{len(distinct_qns)} functions in {rel}: {', '.join(distinct_qns)}"
                ),
            )
        )
    return candidates


def detect_smells(
    cartographer: Any,
    profile: Any,
    dimension: str,
    *,
    seen_sites: set[tuple[str, str]] | None = None,
    max_candidates: int = 8,
) -> list[SmellCandidate]:
    """Scan dimension target modules deterministically and rank refactoring smell candidates."""
    dim_map = profile.dimension_modules() if hasattr(profile, "dimension_modules") else {}
    modules = list(dim_map.get(dimension) or [])
    if not modules:
        # Fallback to union of all configured modules if dimension unknown
        seen_m: set[str] = set()
        for mods in dim_map.values():
            for m in mods:
                if m not in seen_m:
                    seen_m.add(m)
                    modules.append(m)

    blocked = seen_sites or set()
    dupes: list[SmellCandidate] = []
    branched: list[tuple[int, SmellCandidate]] = []
    long_fns: list[tuple[int, SmellCandidate]] = []

    for rel in modules:
        name = rel.rsplit("/", 1)[-1]
        if name in _SKIP_FILENAMES or not rel.endswith(".py"):
            continue
        source = cartographer._read_repo_file(rel, ref=getattr(cartographer, "base_commit", None))
        if not source:
            continue
        try:
            tree = ast.parse(source)
        except SyntaxError:
            continue
        src_lines = source.splitlines()
        fns = [
            (qn, fn)
            for qn, fn in _iter_functions(tree)
            if not _is_skipped_function(qn, fn, src_lines)
        ]

        for d in _find_duplicate_blocks(rel, dimension, src_lines, fns):
            if (rel, d.primary_qualname) in blocked or any((rel, q) in blocked for q in d.qualnames):
                continue
            dupes.append(d)

        for qn, fn in fns:
            if (rel, qn) in blocked:
                continue
            loc = max(1, getattr(fn, "end_lineno", fn.lineno) - fn.lineno + 1)
            branches = count_branches(fn)
            stmts = _count_statements(fn.body)
            if branches > 12:
                # Prefer extractable 25..150 line functions before monolithic 300-line loops
                score = branches + (20 if 25 <= loc <= 150 else 0)
                branched.append(
                    (
                        score,
                        SmellCandidate(
                            kind="high_branch",
                            target_file=rel,
                            dimension=dimension,
                            qualnames=[qn],
                            line_counts={qn: loc},
                            stmt_counts={qn: stmts},
                            branch_counts={qn: branches},
                            source_excerpt=_numbered_excerpt(src_lines, [(qn, fn)]),
                            summary=(
                                f"High branch complexity in {rel}::{qn} "
                                f"({branches} branches, {stmts} statements, {loc} lines)"
                            ),
                        ),
                    )
                )
            elif loc > 60:
                score = 200 - abs(loc - 90)
                long_fns.append(
                    (
                        score,
                        SmellCandidate(
                            kind="long_function",
                            target_file=rel,
                            dimension=dimension,
                            qualnames=[qn],
                            line_counts={qn: loc},
                            stmt_counts={qn: stmts},
                            branch_counts={qn: branches},
                            source_excerpt=_numbered_excerpt(src_lines, [(qn, fn)]),
                            summary=(
                                f"Long function in {rel}::{qn} "
                                f"({loc} lines, {stmts} statements, {branches} branches)"
                            ),
                        ),
                    )
                )

    branched.sort(key=lambda pair: pair[0], reverse=True)
    long_fns.sort(key=lambda pair: pair[0], reverse=True)
    combined: list[SmellCandidate] = []
    seen_primary: set[tuple[str, str]] = set()
    for cand in [*dupes, *(c for _, c in branched), *(c for _, c in long_fns)]:
        key = (cand.target_file, cand.primary_qualname)
        if key in seen_primary:
            continue
        seen_primary.add(key)
        combined.append(cand)
        if len(combined) >= max_candidates:
            break
    return combined
