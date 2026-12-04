"""W10 Procedural Bug Smith: single-function AST mutations with leak-probe uniqueness checks."""

from __future__ import annotations

import ast
import pathlib
import subprocess
from dataclasses import dataclass, field
from typing import Any, Iterable, Literal

from backend.factory.governance.access import check_write_scope
from backend.factory.profile import RepoProfile


@dataclass
class BugCandidate:
    target_file: str
    target_qualname: str
    target_span: tuple[int, int]
    base_patch: str
    fix_patch: str
    bug_notes: str
    bug_category: str
    bug_source: Literal["procedural", "llm"] = "procedural"
    bug_class: Literal["ci_red", "escaped"] = "ci_red"
    failing_p2p_nodes: list[str] = field(default_factory=list)
    failing_p2p_output: str = ""
    changed_lines: int = 0


def _line_byte_to_char_map(source: str) -> tuple[list[int], list[list[int]]]:
    """Build prefix offsets so UTF-8 AST (lineno, col_offset) map to exact str indices."""
    lines = source.splitlines(keepends=True)
    line_starts: list[int] = [0]
    byte_maps: list[list[int]] = [[]]
    pos = 0
    for line in lines:
        line_starts.append(pos)
        b_to_c: list[int] = []
        c_idx = 0
        for ch in line:
            b_len = len(ch.encode("utf-8"))
            b_to_c.extend([c_idx] * b_len)
            c_idx += 1
        b_to_c.append(c_idx)
        byte_maps.append(b_to_c)
        pos += len(line)
    return line_starts, byte_maps


def _span_to_char_range(
    source_len: int,
    line_starts: list[int],
    byte_maps: list[list[int]],
    lineno: int,
    col_offset: int,
    end_lineno: int,
    end_col_offset: int,
) -> tuple[int, int] | None:
    if lineno <= 0 or end_lineno <= 0 or lineno >= len(line_starts) or end_lineno >= len(line_starts):
        return None
    start_map = byte_maps[lineno]
    end_map = byte_maps[end_lineno]
    if col_offset < 0 or end_col_offset < 0 or col_offset >= len(start_map) or end_col_offset >= len(end_map):
        return None
    s = line_starts[lineno] + start_map[col_offset]
    e = line_starts[end_lineno] + end_map[end_col_offset]
    if not (0 <= s <= e <= source_len):
        return None
    return s, e


def _splice(source: str, start: int, end: int, replacement: str) -> str:
    return source[:start] + replacement + source[end:]


def _is_type_checking_if(node: ast.If) -> bool:
    test = node.test
    if isinstance(test, ast.Name) and test.id == "TYPE_CHECKING":
        return True
    if isinstance(test, ast.Attribute) and test.attr == "TYPE_CHECKING":
        return True
    return False


def _is_docstring_expr(stmt: ast.stmt) -> bool:
    return (
        isinstance(stmt, ast.Expr)
        and isinstance(stmt.value, ast.Constant)
        and isinstance(stmt.value.value, str)
    )


def _iter_public_function_spans(tree: ast.AST) -> list[tuple[str, ast.FunctionDef | ast.AsyncFunctionDef]]:
    """Collect public module functions and public methods on public classes."""
    out: list[tuple[str, ast.FunctionDef | ast.AsyncFunctionDef]] = []
    if not isinstance(tree, ast.Module):
        return out
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if not node.name.startswith("_"):
                out.append((node.name, node))
        elif isinstance(node, ast.ClassDef) and not node.name.startswith("_"):
            for item in node.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    if not item.name.startswith("_") or item.name in ("__init__", "__call__"):
                        out.append((f"{node.name}.{item.name}", item))
    return out


def _collect_func_mutations(
    rel_path: str,
    source: str,
    qualname: str,
    fn_node: ast.FunctionDef | ast.AsyncFunctionDef,
) -> list[dict[str, Any]]:
    """Generate surgical single-line/single-expression AST mutations within one function."""
    line_starts, byte_maps = _line_byte_to_char_map(source)
    fn_start = int(fn_node.lineno)
    fn_end = int(getattr(fn_node, "end_lineno", fn_start) or fn_start)
    results: list[dict[str, Any]] = []
    seen_sources: set[str] = {source}

    def _add(category: str, start: int, end: int, repl: str, note: str) -> None:
        mutated = _splice(source, start, end, repl)
        if mutated in seen_sources:
            return
        try:
            ast.parse(mutated)
        except SyntaxError:
            return
        seen_sources.add(mutated)
        results.append(
            {
                "rel_path": rel_path,
                "qualname": qualname,
                "span": (fn_start, fn_end),
                "category": category,
                "mutated_source": mutated,
                "note": note,
            }
        )

    def _walk_executable(stmts: list[ast.stmt]) -> None:
        for idx, stmt in enumerate(stmts):
            if idx == 0 and _is_docstring_expr(stmt):
                continue
            if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                continue
            if isinstance(stmt, ast.If) and _is_type_checking_if(stmt):
                continue

            # Statement-level mutations
            if isinstance(stmt, ast.Raise) and stmt.exc is not None:
                sp = _span_to_char_range(
                    len(source),
                    line_starts,
                    byte_maps,
                    stmt.lineno,
                    stmt.col_offset,
                    int(stmt.end_lineno or stmt.lineno),
                    int(stmt.end_col_offset or stmt.col_offset),
                )
                if sp is not None:
                    orig = source[sp[0] : sp[1]]
                    if "\n" not in orig:
                        _add(
                            "raise_drop",
                            sp[0],
                            sp[1],
                            "pass",
                            f"Dropped `{orig.strip()}` validation/error raise in `{qualname}`.",
                        )
            elif isinstance(stmt, ast.Return) and stmt.value is not None:
                val = stmt.value
                sp_v = _span_to_char_range(
                    len(source),
                    line_starts,
                    byte_maps,
                    val.lineno,
                    val.col_offset,
                    int(val.end_lineno or val.lineno),
                    int(val.end_col_offset or val.col_offset),
                )
                if sp_v is not None:
                    orig_v = source[sp_v[0] : sp_v[1]]
                    if isinstance(val, ast.Constant) and isinstance(val.value, bool):
                        _add(
                            "default_flip",
                            sp_v[0],
                            sp_v[1],
                            repr(not val.value),
                            f"Flipped boolean return `{orig_v}` -> `{not val.value}` in `{qualname}`.",
                        )
                    elif "\n" not in orig_v and orig_v.strip() != "None":
                        _add(
                            "return_empty",
                            sp_v[0],
                            sp_v[1],
                            "None",
                            f"Replaced return value `{orig_v.strip()}` with `None` in `{qualname}`.",
                        )

            # Expression-level mutations within this statement (skipping nested blocks already walked)
            _scan_exprs(stmt)

            if isinstance(stmt, (ast.If, ast.For, ast.AsyncFor, ast.While, ast.With, ast.AsyncWith)):
                _walk_executable(stmt.body)
                orelse = getattr(stmt, "orelse", None) or []
                if orelse:
                    _walk_executable(orelse)
            elif isinstance(stmt, ast.Try):
                _walk_executable(stmt.body)
                for h in stmt.handlers:
                    _walk_executable(h.body)
                _walk_executable(stmt.orelse)
                _walk_executable(stmt.finalbody)

    def _scan_exprs(root: ast.AST) -> None:
        stack: list[ast.AST] = [root]
        comp_map = {
            ast.Eq: "!=",
            ast.NotEq: "==",
            ast.Lt: "<=",
            ast.LtE: "<",
            ast.Gt: ">=",
            ast.GtE: ">",
            ast.Is: "is not",
            ast.IsNot: "is",
            ast.In: "not in",
            ast.NotIn: "in",
        }
        while stack:
            cur = stack.pop()
            if isinstance(cur, ast.Compare) and len(cur.ops) == 1 and len(cur.comparators) == 1:
                op = cur.ops[0]
                new_op = comp_map.get(type(op))
                left = cur.left
                right = cur.comparators[0]
                if new_op is not None and left.end_lineno == right.lineno:
                    sp_l = _span_to_char_range(
                        len(source),
                        line_starts,
                        byte_maps,
                        left.lineno,
                        left.col_offset,
                        int(left.end_lineno or left.lineno),
                        int(left.end_col_offset or left.col_offset),
                    )
                    sp_r = _span_to_char_range(
                        len(source),
                        line_starts,
                        byte_maps,
                        right.lineno,
                        right.col_offset,
                        int(right.end_lineno or right.lineno),
                        int(right.end_col_offset or right.col_offset),
                    )
                    if sp_l is not None and sp_r is not None and sp_l[1] < sp_r[0]:
                        between = source[sp_l[1] : sp_r[0]]
                        # Preserve spacing cleanly while swapping the comparison operator
                        m_ws_l = len(between) - len(between.lstrip(" "))
                        m_ws_r = len(between) - len(between.rstrip(" "))
                        orig_op = between.strip()
                        if orig_op and "\n" not in between:
                            repl = (" " * max(1, m_ws_l)) + new_op + (" " * max(1, m_ws_r))
                            _add(
                                "comparison_flip",
                                sp_l[1],
                                sp_r[0],
                                repl,
                                f"Flipped comparison `{orig_op}` -> `{new_op}` in `{qualname}`.",
                            )
            elif isinstance(cur, ast.BoolOp) and len(cur.values) >= 2:
                v0, v1 = cur.values[0], cur.values[1]
                if v0.end_lineno == v1.lineno:
                    sp0 = _span_to_char_range(
                        len(source),
                        line_starts,
                        byte_maps,
                        v0.lineno,
                        v0.col_offset,
                        int(v0.end_lineno or v0.lineno),
                        int(v0.end_col_offset or v0.col_offset),
                    )
                    sp1 = _span_to_char_range(
                        len(source),
                        line_starts,
                        byte_maps,
                        v1.lineno,
                        v1.col_offset,
                        int(v1.end_lineno or v1.lineno),
                        int(v1.end_col_offset or v1.col_offset),
                    )
                    if sp0 is not None and sp1 is not None and sp0[1] < sp1[0]:
                        between = source[sp0[1] : sp1[0]]
                        new_word = "or" if isinstance(cur.op, ast.And) else "and"
                        old_word = "and" if isinstance(cur.op, ast.And) else "or"
                        if old_word in between and "\n" not in between:
                            repl = between.replace(old_word, new_word, 1)
                            _add(
                                "bool_negate",
                                sp0[1],
                                sp1[0],
                                repl,
                                f"Flipped boolean operator `{old_word}` -> `{new_word}` in `{qualname}`.",
                            )
            elif isinstance(cur, ast.UnaryOp) and isinstance(cur.op, ast.Not):
                sp_u = _span_to_char_range(
                    len(source),
                    line_starts,
                    byte_maps,
                    cur.lineno,
                    cur.col_offset,
                    int(cur.end_lineno or cur.lineno),
                    int(cur.end_col_offset or cur.col_offset),
                )
                sp_o = _span_to_char_range(
                    len(source),
                    line_starts,
                    byte_maps,
                    cur.operand.lineno,
                    cur.operand.col_offset,
                    int(cur.operand.end_lineno or cur.operand.lineno),
                    int(cur.operand.end_col_offset or cur.operand.col_offset),
                )
                if sp_u is not None and sp_o is not None:
                    inner = source[sp_o[0] : sp_o[1]]
                    if "\n" not in inner:
                        _add(
                            "bool_negate",
                            sp_u[0],
                            sp_u[1],
                            f"({inner})" if " " in inner else inner,
                            f"Removed negation `not` on `{inner}` in `{qualname}`.",
                        )
            elif isinstance(cur, ast.Constant) and isinstance(cur.value, int) and not isinstance(cur.value, bool):
                if 1 <= cur.value <= 100:
                    sp_c = _span_to_char_range(
                        len(source),
                        line_starts,
                        byte_maps,
                        cur.lineno,
                        cur.col_offset,
                        int(cur.end_lineno or cur.lineno),
                        int(cur.end_col_offset or cur.col_offset),
                    )
                    if sp_c is not None and source[sp_c[0] : sp_c[1]].isdigit():
                        new_val = cur.value + 1 if cur.value == 1 else cur.value - 1
                        _add(
                            "boundary_shift",
                            sp_c[0],
                            sp_c[1],
                            str(new_val),
                            f"Shifted integer boundary `{cur.value}` -> `{new_val}` in `{qualname}`.",
                        )

            for child in ast.iter_child_nodes(cur):
                if isinstance(child, (ast.stmt, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    continue
                stack.append(child)

    _walk_executable(fn_node.body)
    return results


def _count_diff_changed_lines(patch_text: str) -> int:
    minus_cnt = 0
    plus_cnt = 0
    for line in patch_text.splitlines():
        if line.startswith(("+++", "---", "diff --git", "index ", "@@ ")):
            continue
        if line.startswith("-"):
            minus_cnt += 1
        elif line.startswith("+"):
            plus_cnt += 1
    return max(minus_cnt, plus_cnt)


def passes_removed_line_uniqueness(repo_root: pathlib.Path, base_patch: str) -> bool:
    """Ensure every >=12-char removed line in base_patch is absent across the mutated repo tree.

    Matches `scripts/probe_bugfix_leaks.sh` lines 48-105 so every accepted bugfix passes it cleanly.
    """
    added: set[str] = set()
    removed: list[str] = []
    for raw in base_patch.splitlines():
        if raw.startswith(("+++", "---")):
            continue
        if raw.startswith("+"):
            added.add(raw[1:].strip())
        elif raw.startswith("-"):
            line = raw[1:].strip()
            if len(line) >= 12 and not line.startswith("#"):
                removed.append(line)
    needles = [ln for ln in dict.fromkeys(removed) if ln not in added]
    if not needles:
        return True
    for py_path in repo_root.rglob("*.py"):
        if ".git" in py_path.parts:
            continue
        text = py_path.read_text(encoding="utf-8", errors="ignore")
        for n in needles:
            if n in text:
                return False
    return True


def _parse_failed_p2p_nodes(stdout: str, stderr: str) -> list[str]:
    nodes: list[str] = []
    for line in (stdout + "\n" + stderr).splitlines():
        s = line.strip()
        if s.startswith("FAILED "):
            node = s[len("FAILED ") :].split(" - ", 1)[0].strip()
            if node and node not in nodes:
                nodes.append(node)
    return nodes


def _git_diff_between(wt_dir: pathlib.Path, *, reverse: bool = False) -> str:
    cmd = ["git", "diff", "--no-color"]
    if reverse:
        cmd.append("-R")
    proc = subprocess.run(cmd, cwd=wt_dir, capture_output=True, text=True, timeout=20)
    return proc.stdout if proc.returncode == 0 else ""


def generate_procedural_candidates(
    repo_root: pathlib.Path,
    profile: RepoProfile,
    dimension: str,
    *,
    seen_sites: set[tuple[str, str]] | None = None,
    max_candidates: int = 36,
) -> list[dict[str, Any]]:
    """Build deterministic surgical mutation candidates across a dimension's modules."""
    dim_spec = profile.dimensions.get(dimension)
    modules = list(dim_spec.modules) if dim_spec else []
    if not modules:
        modules = [
            str(p.relative_to(repo_root))
            for p in sorted((repo_root / profile.src_root / profile.package).rglob("*.py"))
            if p.name != "__init__.py"
        ][:4]

    seen = seen_sites or set()
    by_category: dict[str, list[dict[str, Any]]] = {}
    for rel_path in modules:
        if pathlib.Path(rel_path).name == "__init__.py":
            continue
        full = repo_root / rel_path
        if not full.is_file():
            continue
        source = full.read_text(encoding="utf-8")
        try:
            tree = ast.parse(source)
        except SyntaxError:
            continue
        for qualname, fn_node in _iter_public_function_spans(tree):
            if (rel_path, qualname) in seen:
                continue
            fn_muts = _collect_func_mutations(rel_path, source, qualname, fn_node)
            # Keep at most 2 per category per function so we sweep diverse sites
            per_cat: dict[str, int] = {}
            for m in fn_muts:
                cat = str(m["category"])
                if per_cat.get(cat, 0) >= 2:
                    continue
                per_cat[cat] = per_cat.get(cat, 0) + 1
                by_category.setdefault(cat, []).append(m)

    ordered: list[dict[str, Any]] = []
    # Interleave categories and functions so candidates explore varied behaviors early
    priority_cats = ("comparison_flip", "bool_negate", "boundary_shift", "raise_drop", "default_flip", "return_empty")
    buckets = [by_category[c] for c in priority_cats if c in by_category]
    idx = 0
    while len(ordered) < max_candidates and buckets:
        progressed = False
        for bucket in buckets:
            if idx < len(bucket):
                ordered.append(bucket[idx])
                progressed = True
                if len(ordered) >= max_candidates:
                    break
        if not progressed:
            break
        idx += 1
    return ordered


def select_procedural_bug(
    verifier,
    profile: RepoProfile,
    dimension: str,
    *,
    p2p_files: list[str] | None = None,
    seen_sites: set[tuple[str, str]] | None = None,
    prefer_escaped: bool = False,
    max_probe_runs: int = 10,
) -> BugCandidate | None:
    """W10 Procedural Bug Smith: pick and classify one verified ci_red/escaped bug candidate."""
    wt_dir: pathlib.Path | None = None
    try:
        wt_dir = verifier._create_worktree(prefix="forgebench-wt-bugsmith-")
        stable_files = p2p_files if p2p_files is not None else verifier._discover_p2p_files(wt_dir)
        candidates = generate_procedural_candidates(
            wt_dir,
            profile,
            dimension,
            seen_sites=seen_sites,
            max_candidates=max(max_probe_runs * 3, 24),
        )
        if not candidates:
            return None

        best_ci_red: BugCandidate | None = None
        probed = 0
        for cand in candidates:
            if probed >= max_probe_runs:
                break
            rel_path = str(cand["rel_path"])
            qualname = str(cand["qualname"])
            span = tuple(cand["span"])
            target_file = wt_dir / rel_path
            orig_source = target_file.read_text(encoding="utf-8")

            try:
                target_file.write_text(cand["mutated_source"], encoding="utf-8")
                base_patch = _git_diff_between(wt_dir, reverse=False)
                fix_patch = _git_diff_between(wt_dir, reverse=True)
                changed = _count_diff_changed_lines(base_patch)
                if not base_patch.strip() or not fix_patch.strip() or changed == 0 or changed > 15:
                    continue

                # Compute exact edited line numbers from base_patch hunks for G3 scope check
                edited_lines: list[int] = []
                cur_line = 0
                for raw in base_patch.splitlines():
                    if raw.startswith("@@ "):
                        try:
                            old_hunk = raw.split(" -", 1)[1].split(" ", 1)[0]
                            cur_line = int(old_hunk.split(",", 1)[0])
                        except Exception:
                            cur_line = span[0]
                    elif raw.startswith("-") and not raw.startswith("---"):
                        edited_lines.append(cur_line)
                        cur_line += 1
                    elif raw.startswith("+") and not raw.startswith("+++"):
                        edited_lines.append(max(span[0], cur_line))
                    elif raw.startswith(" "):
                        cur_line += 1

                scope_res = check_write_scope(
                    "bugsmith",
                    [rel_path],
                    package=profile.package,
                    target_span={
                        "path": rel_path,
                        "start_line": int(span[0]),
                        "end_line": int(span[1]),
                        "edited_lines": edited_lines or [int(span[0])],
                    },
                )
                if not scope_res.allowed:
                    continue

                if not passes_removed_line_uniqueness(wt_dir, base_patch):
                    continue

                # Ensure mutated package still imports cleanly
                imp = subprocess.run(
                    [verifier.python_executable, "-c", f"import {profile.package}"],
                    cwd=wt_dir,
                    env=verifier._pytest_env(wt_dir),
                    capture_output=True,
                    text=True,
                    timeout=15,
                )
                if imp.returncode != 0:
                    continue

                probed += 1
                p2p_proc = verifier._run_pytest(wt_dir, stable_files, timeout=120)
                if p2p_proc.returncode == 0:
                    bug = BugCandidate(
                        target_file=rel_path,
                        target_qualname=qualname,
                        target_span=(int(span[0]), int(span[1])),
                        base_patch=base_patch,
                        fix_patch=fix_patch,
                        bug_notes=str(cand["note"]),
                        bug_category=str(cand["category"]),
                        bug_source="procedural",
                        bug_class="escaped",
                        failing_p2p_nodes=[],
                        failing_p2p_output="",
                        changed_lines=changed,
                    )
                    return bug

                failed_nodes = _parse_failed_p2p_nodes(p2p_proc.stdout, p2p_proc.stderr)
                if 1 <= len(failed_nodes) <= 10:
                    tail = (p2p_proc.stdout + "\n" + p2p_proc.stderr).strip()
                    if len(tail) > 2500:
                        tail = tail[-2500:]
                    bug = BugCandidate(
                        target_file=rel_path,
                        target_qualname=qualname,
                        target_span=(int(span[0]), int(span[1])),
                        base_patch=base_patch,
                        fix_patch=fix_patch,
                        bug_notes=str(cand["note"]),
                        bug_category=str(cand["category"]),
                        bug_source="procedural",
                        bug_class="ci_red",
                        failing_p2p_nodes=failed_nodes,
                        failing_p2p_output=tail,
                        changed_lines=changed,
                    )
                    if not prefer_escaped:
                        return bug
                    if best_ci_red is None:
                        best_ci_red = bug
            finally:
                target_file.write_text(orig_source, encoding="utf-8")

        return best_ci_red
    finally:
        verifier._cleanup_worktree(wt_dir)
