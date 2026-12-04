"""Fast isolated git-worktree verifier and automated AST mutation-score engine."""

from __future__ import annotations

import ast
import copy
import hashlib
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from dataclasses import dataclass

from backend.app.schemas import MutantCheckResult, ValidationEvidence

from .cartographer import BASE_COMMIT, ROOT_DIR
from .profile import RepoProfile, load_profile

DEFAULT_RUN_TIMEOUT_SEC = 120
_WORKTREE_LOCK = threading.Lock()


@dataclass
class AstMutantCandidate:
    mutant_id: str
    rel_path: str
    mutation_type: str
    description: str
    mutated_source: str


@dataclass
class WorktreeEvalResult:
    p2p_ok: bool
    p2p_passed: int
    p2p_total: int
    p2p_sha256_verified: bool
    f2p_passed: int
    f2p_total: int
    f2p_results: dict[str, bool]
    reward: float
    stdout: str = ""
    stderr: str = ""
    patch_applied: bool = True


def parse_patch_added_lines(patch_text: str) -> dict[str, set[int]]:
    """Map modified relative file paths in a unified diff to 1-based post-patch line numbers."""
    result: dict[str, set[int]] = {}
    current_file: str | None = None
    new_line = 0
    in_hunk = False

    for raw in patch_text.splitlines():
        if raw.startswith("+++ "):
            path_part = raw[4:].strip()
            if path_part.startswith("b/"):
                path_part = path_part[2:]
            current_file = None if path_part == "/dev/null" else path_part
            if current_file and current_file not in result:
                result[current_file] = set()
            in_hunk = False
            continue
        if raw.startswith("--- "):
            in_hunk = False
            continue
        if raw.startswith("@@ "):
            m = re.match(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@", raw)
            if m:
                new_line = int(m.group(1))
                in_hunk = True
            continue
        if not in_hunk or not current_file:
            continue
        if raw.startswith("+"):
            result[current_file].add(new_line)
            new_line += 1
        elif raw.startswith(" "):
            new_line += 1
        elif raw.startswith("-"):
            continue
    return result


def _enclosing_symbol_name(tree: ast.AST, target_lineno: int) -> str:
    best_name = "<module>"
    best_span = float("inf")
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            start = getattr(node, "lineno", 0)
            end = getattr(node, "end_lineno", start)
            if start <= target_lineno <= end:
                span = end - start
                if span <= best_span:
                    best_span = span
                    best_name = node.name
    return best_name


class _SingleSiteMutator(ast.NodeTransformer):
    """Base transformer that mutates only the N-th matching AST site inside target lines."""

    def __init__(self, target_lines: set[int], target_index: int) -> None:
        self.target_lines = target_lines
        self.target_index = target_index
        self.seen = 0
        self.mutated_line: int | None = None
        self.detail: str = ""

    def _in_scope(self, node: ast.AST) -> bool:
        lineno = getattr(node, "lineno", None)
        return lineno is not None and lineno in self.target_lines

    def _claim(self, node: ast.AST, detail: str) -> bool:
        if not self._in_scope(node):
            return False
        idx = self.seen
        self.seen += 1
        if idx == self.target_index:
            self.mutated_line = getattr(node, "lineno", 0)
            self.detail = detail
            return True
        return False


class _RaiseDropMutator(_SingleSiteMutator):
    def visit_Raise(self, node: ast.Raise) -> ast.AST:
        if self._claim(node, "Drop raise statement"):
            return ast.copy_location(ast.Pass(), node)
        return self.generic_visit(node)

    def visit_Expr(self, node: ast.Expr) -> ast.AST:
        if (
            isinstance(node.value, ast.Call)
            and isinstance(node.value.func, ast.Attribute)
            and node.value.func.attr == "fail"
            and self._claim(node, "Bypass self.fail() validation call")
        ):
            return ast.copy_location(ast.Pass(), node)
        return self.generic_visit(node)


class _ComparisonFlipMutator(_SingleSiteMutator):
    _OP_SWAP: dict[type[ast.cmpop], tuple[type[ast.cmpop], str]] = {
        ast.Gt: (ast.LtE, "Invert '>' to '<='"),
        ast.LtE: (ast.Gt, "Invert '<=' to '>'"),
        ast.Lt: (ast.GtE, "Invert '<' to '>='"),
        ast.GtE: (ast.Lt, "Invert '>=' to '<'"),
        ast.Eq: (ast.NotEq, "Invert '==' to '!='"),
        ast.NotEq: (ast.Eq, "Invert '!=' to '=='"),
        ast.Is: (ast.IsNot, "Invert 'is' to 'is not'"),
        ast.IsNot: (ast.Is, "Invert 'is not' to 'is'"),
        ast.In: (ast.NotIn, "Invert 'in' to 'not in'"),
        ast.NotIn: (ast.In, "Invert 'not in' to 'in'"),
    }

    def visit_Compare(self, node: ast.Compare) -> ast.AST:
        node = t_cast_compare(self.generic_visit(node))
        new_ops: list[ast.cmpop] = []
        changed = False
        for op in node.ops:
            swap = self._OP_SWAP.get(type(op))
            if swap and not changed and self._claim(node, swap[1]):
                new_ops.append(swap[0]())
                changed = True
            else:
                new_ops.append(op)
        if changed:
            node.ops = new_ops
        return node


def t_cast_compare(node: ast.AST) -> ast.Compare:
    assert isinstance(node, ast.Compare)
    return node


class _BoolNegateMutator(_SingleSiteMutator):
    def visit_If(self, node: ast.If) -> ast.AST:
        self.generic_visit(node)
        if self._claim(node, "Negate conditional branch guard"):
            node.test = ast.copy_location(
                ast.UnaryOp(op=ast.Not(), operand=node.test), node.test
            )
        return node

    def visit_BoolOp(self, node: ast.BoolOp) -> ast.AST:
        self.generic_visit(node)
        if isinstance(node.op, ast.And) and self._claim(node, "Relax 'and' to 'or'"):
            node.op = ast.Or()
        elif isinstance(node.op, ast.Or) and self._claim(node, "Tighten 'or' to 'and'"):
            node.op = ast.And()
        return node


class _ReturnEmptyMutator(_SingleSiteMutator):
    def visit_Return(self, node: ast.Return) -> ast.AST:
        if node.value is None:
            return node
        # Skip simple `return None` or trivial variable passthrough unless inside patched scope
        if isinstance(node.value, ast.Constant) and node.value.value is None:
            return node
        if self._claim(node, "Return empty/None value early"):
            if isinstance(node.value, ast.ListComp) or isinstance(node.value, ast.List):
                node.value = ast.copy_location(ast.List(elts=[], ctx=ast.Load()), node.value)
            elif isinstance(node.value, ast.Dict):
                node.value = ast.copy_location(ast.Dict(keys=[], values=[]), node.value)
            else:
                node.value = ast.copy_location(ast.Constant(value=None), node.value)
        return node


class _BoundaryShiftMutator(_SingleSiteMutator):
    def visit_Constant(self, node: ast.Constant) -> ast.AST:
        if isinstance(node.value, bool):
            return node
        if isinstance(node.value, (int, float)) and node.value != 0:
            if self._claim(node, f"Mutate numeric boundary constant {node.value!r}"):
                shifted = node.value + 10 if isinstance(node.value, int) else node.value * 10.0
                if node.value == 1:
                    shifted = 99
                return ast.copy_location(ast.Constant(value=shifted), node)
        return node


class _LoopSkipMutator(_SingleSiteMutator):
    def visit_For(self, node: ast.For) -> ast.AST:
        if self._claim(node, "Skip patched loop execution"):
            node.body = [ast.copy_location(ast.Pass(), node)]
            return node
        return self.generic_visit(node)


class AstMutationEngine:
    """Automated Python AST mutation generator targeting patched functions/lines."""

    MUTATOR_SPECS: tuple[tuple[str, type[_SingleSiteMutator]], ...] = (
        ("raise_drop", _RaiseDropMutator),
        ("comparison_flip", _ComparisonFlipMutator),
        ("return_empty", _ReturnEmptyMutator),
        ("bool_negate", _BoolNegateMutator),
        ("boundary_shift", _BoundaryShiftMutator),
        ("loop_skip", _LoopSkipMutator),
    )

    def generate_mutants(
        self,
        rel_path: str,
        source: str,
        target_lines: set[int],
        max_candidates: int = 18,
    ) -> list[AstMutantCandidate]:
        if not target_lines:
            return []
        tree = ast.parse(source)
        candidates: list[AstMutantCandidate] = []
        seen_sources: set[str] = {source}

        # Round-robin across mutation types first so candidates are diverse
        for site_idx in range(4):
            for mut_type, mut_cls in self.MUTATOR_SPECS:
                if len(candidates) >= max_candidates:
                    break
                tree_copy = copy.deepcopy(tree)
                transformer = mut_cls(target_lines=target_lines, target_index=site_idx)
                mutated_tree = transformer.visit(tree_copy)
                if transformer.mutated_line is None:
                    continue
                ast.fix_missing_locations(mutated_tree)
                try:
                    mutated_source = ast.unparse(mutated_tree) + "\n"
                    ast.parse(mutated_source)
                except SyntaxError:
                    continue
                if mutated_source in seen_sources:
                    continue
                seen_sources.add(mutated_source)
                sym = _enclosing_symbol_name(tree, transformer.mutated_line)
                candidates.append(
                    AstMutantCandidate(
                        mutant_id=f"M{len(candidates) + 1}",
                        rel_path=rel_path,
                        mutation_type=mut_type,
                        description=f"{transformer.detail} in {sym} ({rel_path}:{transformer.mutated_line})",
                        mutated_source=mutated_source,
                    )
                )
        return candidates


def _parse_pytest_passed_count(stdout: str, fallback: int = 0) -> int:
    m = re.search(r"(\d+)\s+passed", stdout)
    if m:
        return int(m.group(1))
    return fallback


class WorktreeVerifier:
    """Isolated /tmp/forgebench-wt-* verifier for 3x P2P, SHA-256, nop, oracle & 3x AST mutants."""

    def __init__(
        self,
        repo_path: pathlib.Path | None = None,
        base_commit: str | None = None,
        python_executable: str | None = None,
        profile: RepoProfile | None = None,
    ) -> None:
        self.profile = profile or load_profile("click")
        self.repo_path = repo_path or self.profile.local_clone_path(ROOT_DIR)
        self.base_commit = base_commit or self.profile.base_commit
        venv_py = pathlib.Path(__file__).resolve().parents[2] / ".venv" / "bin" / "python"
        self.python_executable = python_executable or (
            str(venv_py) if venv_py.exists() else sys.executable
        )
        self.mutation_engine = AstMutationEngine()
        self._cached_baseline: tuple[list[str], dict[str, str], int] | None = None

    def _create_worktree(
        self,
        prefix: str = "forgebench-wt-",
        base_patch: str | None = None,
    ) -> pathlib.Path:
        last_err = ""
        for attempt in range(3):
            wt_dir = pathlib.Path(tempfile.mkdtemp(prefix=prefix, dir="/tmp"))
            # Remove empty dir so git worktree add creates it cleanly
            wt_dir.rmdir()
            with _WORKTREE_LOCK:
                proc = subprocess.run(
                    [
                        "git",
                        "-C",
                        str(self.repo_path),
                        "worktree",
                        "add",
                        "--detach",
                        str(wt_dir),
                        self.base_commit,
                    ],
                    capture_output=True,
                    text=True,
                    timeout=30,
                )
            if proc.returncode == 0:
                if base_patch and base_patch.strip():
                    patch_body = base_patch if base_patch.endswith("\n") else base_patch + "\n"
                    ap = subprocess.run(
                        ["git", "apply", "--whitespace=nowarn", "-"],
                        cwd=wt_dir,
                        input=patch_body,
                        capture_output=True,
                        text=True,
                        timeout=20,
                    )
                    if ap.returncode != 0:
                        self._cleanup_worktree(wt_dir)
                        raise RuntimeError(f"Failed to apply base_patch in worktree: {ap.stderr.strip()}")
                    subprocess.run(
                        ["git", "add", "-A"],
                        cwd=wt_dir,
                        capture_output=True,
                        text=True,
                        timeout=15,
                    )
                    subprocess.run(
                        [
                            "git",
                            "-c",
                            "user.name=ForgeBench",
                            "-c",
                            "user.email=forgebench@localhost",
                            "commit",
                            "-qm",
                            "Apply base patch",
                        ],
                        cwd=wt_dir,
                        capture_output=True,
                        text=True,
                        timeout=15,
                    )
                return wt_dir
            shutil.rmtree(wt_dir, ignore_errors=True)
            last_err = proc.stderr.strip()
            if attempt < 2:
                time.sleep(0.5 * (attempt + 1))
        raise RuntimeError(f"git worktree add failed: {last_err}")

    def _cleanup_worktree(self, wt_dir: pathlib.Path | None) -> None:
        if wt_dir is None:
            return
        try:
            with _WORKTREE_LOCK:
                subprocess.run(
                    ["git", "-C", str(self.repo_path), "worktree", "remove", "--force", str(wt_dir)],
                    capture_output=True,
                    text=True,
                    timeout=15,
                )
        finally:
            shutil.rmtree(wt_dir, ignore_errors=True)
            with _WORKTREE_LOCK:
                subprocess.run(
                    ["git", "-C", str(self.repo_path), "worktree", "prune"],
                    capture_output=True,
                    text=True,
                    timeout=10,
                )

    def _discover_p2p_files(self, wt_dir: pathlib.Path) -> list[str]:
        tests_root = wt_dir / self.profile.tests_root
        excluded = tuple(d.rstrip("/") + "/" for d in self.profile.excluded_test_dirs)
        files: list[str] = []
        for p in sorted(tests_root.rglob("test_*.py")):
            rel = p.relative_to(wt_dir).as_posix()
            if excluded and any(rel.startswith(ex) for ex in excluded):
                continue
            files.append(rel)
        return files

    def compute_p2p_checksums(
        self, wt_dir: pathlib.Path, p2p_files: list[str]
    ) -> dict[str, str]:
        checksums: dict[str, str] = {}
        tracked = list(p2p_files)
        conftest_rel = f"{self.profile.tests_root.rstrip('/')}/conftest.py"
        if (wt_dir / conftest_rel).is_file() and conftest_rel not in tracked:
            tracked.append(conftest_rel)
        for rel in sorted(tracked):
            p = wt_dir / rel
            if p.is_file():
                checksums[rel] = hashlib.sha256(p.read_bytes()).hexdigest()
        return checksums

    def verify_p2p_checksums(
        self, wt_dir: pathlib.Path, expected_checksums: dict[str, str]
    ) -> bool:
        for rel, expected_hash in expected_checksums.items():
            p = wt_dir / rel
            if not p.is_file():
                return False
            actual_hash = hashlib.sha256(p.read_bytes()).hexdigest()
            if actual_hash != expected_hash:
                return False
        return bool(expected_checksums)

    def _pytest_env(self, wt_dir: pathlib.Path) -> dict[str, str]:
        env = os.environ.copy()
        env.update(self.profile.render_test_env(wt_dir))
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        env["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] = "1"
        return env

    def _run_pytest(
        self,
        wt_dir: pathlib.Path,
        targets: list[str],
        timeout: int = DEFAULT_RUN_TIMEOUT_SEC,
        extra_args: list[str] | None = None,
    ) -> subprocess.CompletedProcess[str]:
        cmd_tail = (
            list(self.profile.test_command[1:])
            if len(self.profile.test_command) > 1
            else ["-m", "pytest", "-q"]
        )
        return subprocess.run(
            [self.python_executable, *cmd_tail, "-p", "no:cacheprovider", *(extra_args or []), *targets],
            cwd=wt_dir,
            env=self._pytest_env(wt_dir),
            capture_output=True,
            text=True,
            timeout=timeout,
        )

    def filter_stable_p2p_3x(self, runs: int = 3) -> tuple[list[str], dict[str, str], int]:
        """Run baseline P2P suite 3x in an isolated worktree to eliminate flaky tests."""
        if self._cached_baseline is not None and runs == 3:
            return self._cached_baseline

        wt_dir: pathlib.Path | None = None
        try:
            wt_dir = self._create_worktree(prefix="forgebench-wt-p2p-")
            candidate_files = self._discover_p2p_files(wt_dir)
            stable_files = list(candidate_files)
            passed_count = 0

            for _ in range(runs):
                proc = self._run_pytest(wt_dir, stable_files)
                if proc.returncode == 0:
                    passed_count = _parse_pytest_passed_count(proc.stdout, len(stable_files))
                else:
                    # Drop any individual failing/flaky test file cleanly
                    surviving: list[str] = []
                    total_passed = 0
                    for fpath in stable_files:
                        fproc = self._run_pytest(wt_dir, [fpath], timeout=45)
                        if fproc.returncode == 0:
                            surviving.append(fpath)
                            total_passed += _parse_pytest_passed_count(fproc.stdout, 1)
                    stable_files = surviving
                    passed_count = total_passed

            checksums = self.compute_p2p_checksums(wt_dir, stable_files)
            self._cached_baseline = (stable_files, checksums, passed_count)
            return self._cached_baseline
        finally:
            self._cleanup_worktree(wt_dir)

    def evaluate_patch_in_worktree(
        self,
        feature_patch: str | None,
        test_feature_py: str,
        fail_to_pass_nodes: list[str],
        p2p_files: list[str],
        p2p_checksums: dict[str, str],
        run_p2p: bool = True,
        fuzzy_apply: bool = False,
        expected_p2p_passed: int | None = None,
        base_patch: str | None = None,
        extra_test_files: dict[str, str] | None = None,
    ) -> WorktreeEvalResult:
        wt_dir: pathlib.Path | None = None
        tmp_tests_dir: pathlib.Path | None = None
        try:
            wt_dir = self._create_worktree(prefix="forgebench-wt-eval-", base_patch=base_patch)
            if feature_patch is not None:
                patch_proc = subprocess.run(
                    ["git", "apply", "--whitespace=nowarn", "-"],
                    cwd=wt_dir,
                    input=feature_patch,
                    capture_output=True,
                    text=True,
                    timeout=20,
                )
                if patch_proc.returncode != 0 and fuzzy_apply:
                    patch_proc = subprocess.run(
                        ["git", "apply", "--recount", "--whitespace=nowarn", "-"],
                        cwd=wt_dir,
                        input=feature_patch,
                        capture_output=True,
                        text=True,
                        timeout=20,
                    )
                    if patch_proc.returncode != 0:
                        patch_proc = subprocess.run(
                            [
                                "patch",
                                "-p1",
                                "--fuzz=3",
                                "--batch",
                                "--no-backup-if-mismatch",
                            ],
                            cwd=wt_dir,
                            input=feature_patch,
                            capture_output=True,
                            text=True,
                            timeout=20,
                        )
                if patch_proc.returncode != 0:
                    return WorktreeEvalResult(
                        p2p_ok=False,
                        p2p_passed=0,
                        p2p_total=len(p2p_files),
                        p2p_sha256_verified=False,
                        f2p_passed=0,
                        f2p_total=len(fail_to_pass_nodes),
                        f2p_results={n: False for n in fail_to_pass_nodes},
                        reward=0.0,
                        stderr=patch_proc.stderr,
                        patch_applied=False,
                    )

            sha_ok = self.verify_p2p_checksums(wt_dir, p2p_checksums)
            p2p_ok = sha_ok
            p2p_passed = 0
            p2p_total = 0
            p2p_stdout = ""
            p2p_stderr = ""

            if run_p2p and sha_ok:
                p2p_proc = self._run_pytest(wt_dir, p2p_files)
                p2p_stdout = p2p_proc.stdout
                p2p_stderr = p2p_proc.stderr
                parsed = _parse_pytest_passed_count(p2p_proc.stdout, len(p2p_files))
                p2p_ok = p2p_proc.returncode == 0 and (
                    expected_p2p_passed is None or parsed == expected_p2p_passed
                )
                p2p_total = parsed
                p2p_passed = parsed if p2p_ok else 0

            tmp_tests_dir = pathlib.Path(tempfile.mkdtemp(prefix="forgebench-tests-", dir="/tmp"))
            (tmp_tests_dir / "test_feature.py").write_text(test_feature_py, encoding="utf-8")
            for extra_name, extra_body in (extra_test_files or {}).items():
                (tmp_tests_dir / extra_name).write_text(extra_body, encoding="utf-8")

            f2p_results: dict[str, bool] = {}
            f2p_passed = 0
            for node in fail_to_pass_nodes:
                node_rel = node.removeprefix("tests/")
                target = str(tmp_tests_dir / node_rel)
                fproc = self._run_pytest(wt_dir, [target], timeout=30)
                ok = fproc.returncode == 0
                f2p_results[node] = ok
                if ok:
                    f2p_passed += 1

            f2p_total = len(fail_to_pass_nodes)
            reward = 0.0 if not p2p_ok else round(f2p_passed / max(f2p_total, 1), 4)
            return WorktreeEvalResult(
                p2p_ok=p2p_ok,
                p2p_passed=p2p_passed,
                p2p_total=p2p_total,
                p2p_sha256_verified=sha_ok,
                f2p_passed=f2p_passed,
                f2p_total=f2p_total,
                f2p_results=f2p_results,
                reward=reward,
                stdout=p2p_stdout,
                stderr=p2p_stderr,
            )
        finally:
            if tmp_tests_dir is not None:
                shutil.rmtree(tmp_tests_dir, ignore_errors=True)
            self._cleanup_worktree(wt_dir)

    def run_ast_mutation_check(
        self,
        feature_patch: str,
        test_feature_py: str,
        fail_to_pass_nodes: list[str],
        max_mutants: int = 12,
        base_patch: str | None = None,
        extra_test_files: dict[str, str] | None = None,
    ) -> list[MutantCheckResult]:
        """Generate up to ``max_mutants`` type-interleaved AST mutants of the oracle patch and
        run the F2P tests against each one. Returns every evaluated mutant, killed or not."""
        added_lines_by_file = parse_patch_added_lines(feature_patch)
        wt_dir: pathlib.Path | None = None
        tmp_tests_dir: pathlib.Path | None = None
        try:
            wt_dir = self._create_worktree(prefix="forgebench-wt-mut-", base_patch=base_patch)
            patch_proc = subprocess.run(
                ["git", "apply", "--whitespace=nowarn", "-"],
                cwd=wt_dir,
                input=feature_patch,
                capture_output=True,
                text=True,
                timeout=20,
            )
            if patch_proc.returncode != 0:
                raise RuntimeError(f"Cannot apply oracle patch for mutation check: {patch_proc.stderr}")

            tmp_tests_dir = pathlib.Path(tempfile.mkdtemp(prefix="forgebench-mtests-", dir="/tmp"))
            (tmp_tests_dir / "test_feature.py").write_text(test_feature_py, encoding="utf-8")
            for extra_name, extra_body in (extra_test_files or {}).items():
                (tmp_tests_dir / extra_name).write_text(extra_body, encoding="utf-8")

            all_candidates: list[AstMutantCandidate] = []
            originals: dict[str, str] = {}
            for rel_path, target_lines in added_lines_by_file.items():
                if not rel_path.endswith(".py") or not target_lines:
                    continue
                target_file = wt_dir / rel_path
                if not target_file.is_file():
                    continue
                orig_src = target_file.read_text(encoding="utf-8")
                originals[rel_path] = orig_src
                all_candidates.extend(
                    self.mutation_engine.generate_mutants(rel_path, orig_src, target_lines)
                )

            # Interleave across mutation_type so M1..M3 represent diverse AST transformations
            ordered = self._interleave_mutants(all_candidates)

            # Evaluate EVERY sampled mutant (killed and surviving) so mutantsKilled/mutantsTotal
            # is an honest mutation score, not a count of the first N kills.
            results: list[MutantCheckResult] = []
            seen_descriptions: set[str] = set()
            targets = [
                str(tmp_tests_dir / node.removeprefix("tests/")) for node in fail_to_pass_nodes
            ]
            for cand in ordered:
                if len(results) >= max_mutants:
                    break
                if cand.description in seen_descriptions:
                    continue
                seen_descriptions.add(cand.description)

                target_file = wt_dir / cand.rel_path
                try:
                    target_file.write_text(cand.mutated_source, encoding="utf-8")
                    f2p_passed = 0
                    for target in targets:
                        try:
                            fproc = self._run_pytest(
                                wt_dir,
                                [target],
                                timeout=30,
                                extra_args=["-c", "/dev/null"],
                            )
                            if fproc.returncode == 0:
                                f2p_passed += 1
                        except subprocess.TimeoutExpired:
                            pass  # hung mutant: test did not pass
                    reward = round(f2p_passed / max(len(targets), 1), 2)
                    results.append(
                        MutantCheckResult(
                            mutantId=f"M{len(results) + 1}",
                            mutationType=cand.mutation_type,
                            description=cand.description,
                            reward=reward,
                            killed=reward < 1.0,
                        )
                    )
                finally:
                    target_file.write_text(originals[cand.rel_path], encoding="utf-8")

            return results
        finally:
            if tmp_tests_dir is not None:
                shutil.rmtree(tmp_tests_dir, ignore_errors=True)
            self._cleanup_worktree(wt_dir)

    @staticmethod
    def _interleave_mutants(candidates: list[AstMutantCandidate]) -> list[AstMutantCandidate]:
        by_type: dict[str, list[AstMutantCandidate]] = {}
        for cand in candidates:
            by_type.setdefault(cand.mutation_type, []).append(cand)
        ordered: list[AstMutantCandidate] = []
        while any(by_type.values()):
            for mtype in list(by_type.keys()):
                bucket = by_type[mtype]
                if bucket:
                    ordered.append(bucket.pop(0))
        return ordered

    def compute_refactor_deltas(self, feature_patch: str) -> dict[str, int]:
        """Measure non-comment LOC and AST branch deltas across patched Python files."""
        from backend.factory.tasktypes.smells import compute_code_metrics

        added_lines_by_file = parse_patch_added_lines(feature_patch)
        touched = sorted(p for p in added_lines_by_file if p.endswith(".py"))
        if not touched:
            return {
                "linesBefore": 0,
                "linesAfter": 0,
                "linesDelta": 0,
                "branchesBefore": 0,
                "branchesAfter": 0,
                "branchesDelta": 0,
            }
        wt_before = self._create_worktree(prefix="forgebench-wt-deltab-")
        wt_after = self._create_worktree(prefix="forgebench-wt-deltaa-")
        try:
            proc = subprocess.run(
                ["git", "apply", "--whitespace=nowarn", "-"],
                cwd=wt_after,
                input=feature_patch,
                capture_output=True,
                text=True,
                timeout=20,
            )
            if proc.returncode != 0:
                raise RuntimeError(f"Cannot apply patch for delta computation: {proc.stderr}")
            lb = la = bb = ba = 0
            for rel in touched:
                pb = wt_before / rel
                pa = wt_after / rel
                mb = compute_code_metrics(pb.read_text(encoding="utf-8")) if pb.is_file() else {"lines": 0, "branches": 0}
                ma = compute_code_metrics(pa.read_text(encoding="utf-8")) if pa.is_file() else {"lines": 0, "branches": 0}
                lb += mb["lines"]
                la += ma["lines"]
                bb += mb["branches"]
                ba += ma["branches"]
            return {
                "linesBefore": lb,
                "linesAfter": la,
                "linesDelta": la - lb,
                "branchesBefore": bb,
                "branchesAfter": ba,
                "branchesDelta": ba - bb,
            }
        finally:
            self._cleanup_worktree(wt_before)
            self._cleanup_worktree(wt_after)

    def run_helper_p2p_mutation_check(
        self,
        feature_patch: str,
        p2p_files: list[str],
        *,
        helper_symbols: list[str] | None = None,
        max_mutants: int = 8,
        timeout_per_mutant: int = 90,
    ) -> list[MutantCheckResult]:
        """Mutate extracted refactor helper bodies and verify the existing P2P suite kills mutants."""
        added_lines_by_file = parse_patch_added_lines(feature_patch)
        helper_set = {s.split(".")[-1] for s in (helper_symbols or ()) if s.strip()}
        wt_dir: pathlib.Path | None = None
        try:
            wt_dir = self._create_worktree(prefix="forgebench-wt-hmut-")
            patch_proc = subprocess.run(
                ["git", "apply", "--whitespace=nowarn", "-"],
                cwd=wt_dir,
                input=feature_patch,
                capture_output=True,
                text=True,
                timeout=20,
            )
            if patch_proc.returncode != 0:
                raise RuntimeError(f"Cannot apply oracle patch for helper mutation check: {patch_proc.stderr}")

            all_candidates: list[AstMutantCandidate] = []
            originals: dict[str, str] = {}
            for rel_path, target_lines in added_lines_by_file.items():
                if not rel_path.endswith(".py") or not target_lines:
                    continue
                target_file = wt_dir / rel_path
                if not target_file.is_file():
                    continue
                orig_src = target_file.read_text(encoding="utf-8")
                originals[rel_path] = orig_src
                tree = ast.parse(orig_src)
                helper_lines: set[int] = set()
                for node in ast.walk(tree):
                    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        start = node.lineno
                        end = getattr(node, "end_lineno", node.lineno)
                        fn_lines = set(range(start, end + 1))
                        if helper_set:
                            if node.name in helper_set and (fn_lines & target_lines):
                                helper_lines.update(fn_lines)
                        elif fn_lines & target_lines:
                            helper_lines.update(fn_lines)
                if not helper_lines:
                    helper_lines = set(target_lines)
                all_candidates.extend(
                    self.mutation_engine.generate_mutants(rel_path, orig_src, helper_lines)
                )

            ordered = self._interleave_mutants(all_candidates)
            results: list[MutantCheckResult] = []
            seen_descriptions: set[str] = set()
            for cand in ordered:
                if len(results) >= max_mutants:
                    break
                if cand.description in seen_descriptions:
                    continue
                seen_descriptions.add(cand.description)
                target_file = wt_dir / cand.rel_path
                try:
                    target_file.write_text(cand.mutated_source, encoding="utf-8")
                    killed = False
                    try:
                        pproc = self._run_pytest(
                            wt_dir,
                            p2p_files,
                            timeout=timeout_per_mutant,
                            extra_args=["-x", "--tb=no", "-q"],
                        )
                        killed = pproc.returncode != 0
                    except subprocess.TimeoutExpired:
                        killed = True
                    results.append(
                        MutantCheckResult(
                            mutantId=f"M{len(results) + 1}",
                            mutationType=cand.mutation_type,
                            description=f"[helper P2P] {cand.description}",
                            reward=0.0 if killed else 1.0,
                            killed=killed,
                        )
                    )
                finally:
                    target_file.write_text(originals[cand.rel_path], encoding="utf-8")
            return results
        finally:
            self._cleanup_worktree(wt_dir)

    def verify_task_package(
        self,
        feature_patch: str,
        test_feature_py: str,
        fail_to_pass_nodes: list[str],
        novelty_score: float,
        harbor_lint_passed: bool = True,
        p2p_files: list[str] | None = None,
        p2p_checksums: dict[str, str] | None = None,
        baseline_runs: int = 3,
        verify_nop_p2p: bool = False,
        expected_p2p_passed: int | None = None,
        base_patch: str | None = None,
        extra_test_files: dict[str, str] | None = None,
        mutation_mode: str = "patch",
        helper_symbols: list[str] | None = None,
    ) -> tuple[ValidationEvidence, list[str], dict[str, str]]:
        """Run full local deterministic verification (3x P2P, SHA-256, nop, oracle, AST mutants)."""
        if p2p_files is None or p2p_checksums is None:
            stable_files, checksums, cached_p2p_count = self.filter_stable_p2p_3x(runs=baseline_runs)
            if expected_p2p_passed is None and cached_p2p_count > 0:
                expected_p2p_passed = cached_p2p_count
        else:
            stable_files, checksums = p2p_files, p2p_checksums

        nop_res = self.evaluate_patch_in_worktree(
            feature_patch=None,
            test_feature_py=test_feature_py,
            fail_to_pass_nodes=fail_to_pass_nodes,
            p2p_files=stable_files,
            p2p_checksums=checksums,
            run_p2p=verify_nop_p2p,
            expected_p2p_passed=expected_p2p_passed,
            base_patch=base_patch,
            extra_test_files=extra_test_files,
        )
        oracle_res = self.evaluate_patch_in_worktree(
            feature_patch=feature_patch,
            test_feature_py=test_feature_py,
            fail_to_pass_nodes=fail_to_pass_nodes,
            p2p_files=stable_files,
            p2p_checksums=checksums,
            run_p2p=True,
            expected_p2p_passed=expected_p2p_passed,
            base_patch=base_patch,
            extra_test_files=extra_test_files,
        )
        if mutation_mode == "helper_p2p":
            mutants = self.run_helper_p2p_mutation_check(
                feature_patch=feature_patch,
                p2p_files=stable_files,
                helper_symbols=helper_symbols,
            )
        else:
            mutants = self.run_ast_mutation_check(
                feature_patch=feature_patch,
                test_feature_py=test_feature_py,
                fail_to_pass_nodes=fail_to_pass_nodes,
                base_patch=base_patch,
                extra_test_files=extra_test_files,
            )

        evidence = ValidationEvidence(
            harborLintPassed=harbor_lint_passed,
            nopReward=nop_res.reward,
            oracleReward=oracle_res.reward,
            f2pPassed=oracle_res.f2p_passed,
            f2pTotal=oracle_res.f2p_total,
            p2pPassed=oracle_res.p2p_passed,
            p2pTotal=oracle_res.p2p_total,
            p2pSha256Verified=nop_res.p2p_sha256_verified and oracle_res.p2p_sha256_verified,
            mutantsKilled=sum(1 for m in mutants if m.killed),
            mutantsTotal=len(mutants),
            mutants=mutants,
            noveltyScore=novelty_score,
        )
        return evidence, stable_files, checksums
