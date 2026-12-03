"""AST Extension-Point Cartographer and upstream non-existence verifier for pallets/click."""

from __future__ import annotations

import ast
import importlib
import pathlib
import re
import subprocess
from dataclasses import dataclass
from typing import Iterable

from pydantic import BaseModel, Field

from backend.app.schemas import VariationDimension

from .profile import RepoProfile, load_profile

ROOT_DIR = pathlib.Path(__file__).resolve().parents[2]
DEFAULT_CLICK_REPO = ROOT_DIR / ".cache" / "click"
BASE_COMMIT = "cf19179e8e2fd54c601378cec9e0d21bb12b6fb1"

DIMENSIONS: tuple[VariationDimension, ...] = (
    "constraints",
    "param_types",
    "formatting",
    "lifecycle",
    "testing",
)

DIMENSION_MODULES: dict[VariationDimension, list[str]] = {
    "constraints": ["src/click/core.py", "src/click/decorators.py", "src/click/__init__.py"],
    "param_types": ["src/click/types.py", "src/click/__init__.py"],
    "formatting": ["src/click/formatting.py", "src/click/core.py"],
    "lifecycle": ["src/click/core.py", "src/click/decorators.py", "src/click/__init__.py"],
    "testing": ["src/click/testing.py"],
}


class ModuleAstSummary(BaseModel):
    path: str
    classes: list[str] = Field(default_factory=list)
    functions: list[str] = Field(default_factory=list)
    astNodeCount: int = 0
    astBigrams: list[str] = Field(default_factory=list)
    tokenCount: int = 0


class UpstreamCheckResult(BaseModel):
    passed: bool
    checkedRef: str
    checkedPaths: list[str] = Field(default_factory=list)
    collidingSymbols: list[str] = Field(default_factory=list)
    details: str
    # Commit the ref resolved to (None when it did not resolve or no git clone is present).
    checkedSha: str | None = None
    checkedCommitDate: str | None = None


@dataclass(frozen=True)
class ExtensionPointProfile:
    dimension: VariationDimension
    target_modules: list[str]
    extension_anchors: list[str]
    module_summaries: dict[str, ModuleAstSummary]


_BOILERPLATE_IDENTIFIERS: frozenset[str] = frozenset(
    {
        "self",
        "cls",
        "def",
        "return",
        "None",
        "True",
        "False",
        "if",
        "else",
        "elif",
        "for",
        "in",
        "not",
        "and",
        "or",
        "is",
        "try",
        "except",
        "raise",
        "list",
        "dict",
        "tuple",
        "set",
        "str",
        "int",
        "bool",
        "float",
        "Any",
        "Callable",
        "Sequence",
        "Mapping",
        "Command",
        "Context",
        "Parameter",
        "FC",
        "ctx",
        "args",
        "kwargs",
        "type",
        "ignore",
        "attr",
        "defined",
        "isinstance",
        "getattr",
        "setattr",
        "hasattr",
        "append",
        "extend",
        "reversed",
        "len",
        "f",
        "t",
    }
)


def _extract_identifiers(source: str) -> set[str]:
    tokens = set(re.findall(r"[A-Za-z_][A-Za-z0-9_]{1,}", source))
    return {tok for tok in tokens if tok not in _BOILERPLATE_IDENTIFIERS}


def _ast_node_label(node: ast.AST) -> str:
    base = type(node).__name__
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        return f"{base}:{node.name}"
    if isinstance(node, ast.Attribute):
        return f"{base}:{node.attr}"
    if isinstance(node, ast.Name):
        return f"{base}:{node.id}"
    return base


def _extract_ast_bigrams(source: str) -> set[str]:
    """Extract semantic parent->child AST structural bigrams for code novelty scoring."""
    try:
        tree = ast.parse(source)
    except SyntaxError:
        # Fallback for partial diff hunks: extract indentation-stripped statements or tokens
        lines = [line.lstrip() for line in source.splitlines() if line.strip()]
        wrapped = "def _hunk():\n" + "\n".join(f"    {ln}" for ln in lines)
        try:
            tree = ast.parse(wrapped)
        except SyntaxError:
            return {f"TOK:{tok}" for tok in _extract_identifiers(source)}

    bigrams: set[str] = set()
    for parent in ast.walk(tree):
        p_name = _ast_node_label(parent)
        for child in ast.iter_child_nodes(parent):
            c_name = _ast_node_label(child)
            bigrams.add(f"{p_name}->{c_name}")
    return bigrams


def _extract_added_code_from_patch(patch_text: str) -> str:
    added_lines: list[str] = []
    for line in patch_text.splitlines():
        if line.startswith("+++") or line.startswith("---"):
            continue
        if line.startswith("+"):
            added_lines.append(line[1:])
    return "\n".join(added_lines)


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a and not b:
        return 0.0
    union = a | b
    if not union:
        return 0.0
    return len(a & b) / len(union)


class RepoCartographer:
    """Parses target repo AST across dimensions and enforces upstream + novelty guards."""

    def __init__(
        self,
        repo_path: pathlib.Path | None = None,
        base_commit: str | None = None,
        profile: RepoProfile | None = None,
    ) -> None:
        self.profile = profile or load_profile("click")
        self.repo_path = repo_path or self.profile.local_clone_path(ROOT_DIR)
        self.base_commit = base_commit or self.profile.base_commit
        self.dimension_modules = self.profile.dimension_modules()
        self._ast_cache: dict[str, ModuleAstSummary] = {}

    def _pkg_prefix(self) -> str:
        return f"{self.profile.src_root.rstrip('/')}/{self.profile.package}"

    def _read_repo_file(self, rel_path: str, ref: str | None = None) -> str | None:
        if ref is None:
            local_file = self.repo_path / rel_path
            if local_file.is_file():
                return local_file.read_text(encoding="utf-8")

        if (self.repo_path / ".git").exists():
            git_ref = ref or self.base_commit
            proc = subprocess.run(
                ["git", "-C", str(self.repo_path), "show", f"{git_ref}:{rel_path}"],
                capture_output=True,
                text=True,
                timeout=5,
            )
            if proc.returncode == 0:
                return proc.stdout

        # Fallback to editable/installed package if local mirror is unavailable
        if ref is None or ref == self.base_commit:
            try:
                pkg_mod = importlib.import_module(self.profile.package)
                pkg_file = getattr(pkg_mod, "__file__", None)
                if not pkg_file:
                    return None
                pkg_dir = pathlib.Path(pkg_file).resolve().parent
                pkg_root = pathlib.Path(pkg_file).resolve().parents[2]
                candidate = pkg_root / rel_path
                if candidate.is_file():
                    return candidate.read_text(encoding="utf-8")
                short_name = rel_path.removeprefix(self._pkg_prefix() + "/")
                if (pkg_dir / short_name).is_file():
                    return (pkg_dir / short_name).read_text(encoding="utf-8")
            except Exception:
                return None
        return None

    def summarize_module(self, rel_path: str) -> ModuleAstSummary:
        if rel_path in self._ast_cache:
            return self._ast_cache[rel_path]

        source = self._read_repo_file(rel_path)
        if source is None:
            summary = ModuleAstSummary(path=rel_path)
            self._ast_cache[rel_path] = summary
            return summary

        tree = ast.parse(source)
        classes: list[str] = []
        functions: list[str] = []
        for node in tree.body:
            if isinstance(node, ast.ClassDef):
                classes.append(node.name)
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if node.name not in functions:
                    functions.append(node.name)

        bigrams = sorted(_extract_ast_bigrams(source))
        summary = ModuleAstSummary(
            path=rel_path,
            classes=classes,
            functions=functions,
            astNodeCount=sum(1 for _ in ast.walk(tree)),
            astBigrams=bigrams,
            tokenCount=len(_extract_identifiers(source)),
        )
        self._ast_cache[rel_path] = summary
        return summary

    def scan_codebase(self) -> dict[str, ModuleAstSummary]:
        target_files: list[str] = []
        pkg_prefix = self._pkg_prefix()
        pkg_dir = self.repo_path / self.profile.src_root / self.profile.package
        if pkg_dir.is_dir():
            target_files = sorted(
                f"{pkg_prefix}/{p.name}" for p in pkg_dir.glob("*.py")
            )
        else:
            seen: set[str] = set()
            for mods in self.dimension_modules.values():
                for mod in mods:
                    if mod not in seen:
                        seen.add(mod)
                        target_files.append(mod)
        return {rel: self.summarize_module(rel) for rel in target_files}

    def get_dimension_profile(self, dimension: VariationDimension) -> ExtensionPointProfile:
        modules = self.dimension_modules[dimension]
        summaries = {m: self.summarize_module(m) for m in modules}
        anchors: list[str] = []
        for m, summ in summaries.items():
            for c in summ.classes[:4]:
                anchors.append(f"{m}:{c}")
            for fn in summ.functions[:4]:
                anchors.append(f"{m}:{fn}")
        return ExtensionPointProfile(
            dimension=dimension,
            target_modules=modules,
            extension_anchors=anchors,
            module_summaries=summaries,
        )

    @staticmethod
    def _extract_ast_symbols(content: str) -> set[str]:
        defined_names: set[str] = set()
        try:
            tree = ast.parse(content)
            for node in ast.walk(tree):
                if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                    defined_names.add(node.name)
                elif isinstance(node, ast.Assign):
                    for tgt in node.targets:
                        if isinstance(tgt, ast.Name):
                            defined_names.add(tgt.id)
                elif isinstance(node, ast.AnnAssign):
                    if isinstance(node.target, ast.Name):
                        defined_names.add(node.target.id)
                elif isinstance(node, ast.Attribute):
                    defined_names.add(node.attr)
                elif isinstance(node, ast.Name):
                    defined_names.add(node.id)
                elif isinstance(node, ast.alias):
                    defined_names.add(node.asname or node.name)
        except SyntaxError:
            defined_names = _extract_identifiers(content)
        return defined_names

    def check_upstream_non_existence(
        self,
        target_paths: Iterable[str],
        proposed_symbols: Iterable[str],
        ref: str | None = None,
    ) -> UpstreamCheckResult:
        """Verify via git show <ref>:<path> that proposed symbols do not exist upstream."""
        ref = ref or self.profile.default_branch
        symbols = [s.strip() for s in proposed_symbols if s.strip()]
        paths_set = set(target_paths) | {self.profile.public_api_module}

        if not (self.repo_path / ".git").exists():
            # Inspect installed package files as fallback when git repo is absent
            pkg_dir = self.repo_path / self.profile.src_root / self.profile.package
            if pkg_dir.is_dir():
                for p in pkg_dir.rglob("*.py"):
                    paths_set.add(p.relative_to(self.repo_path).as_posix())
            paths_to_check = sorted(paths_set)
            collisions: list[str] = []
            for rel in paths_to_check:
                src = self._read_repo_file(rel, ref=None) or ""
                ast_syms = self._extract_ast_symbols(src)
                for sym in symbols:
                    if sym in ast_syms and sym not in collisions:
                        collisions.append(sym)
            return UpstreamCheckResult(
                passed=len(collisions) == 0,
                checkedRef="installed_fallback",
                checkedPaths=paths_to_check,
                collidingSymbols=collisions,
                details=(
                    "No upstream symbol collisions in fallback inspection."
                    if not collisions
                    else f"Colliding symbols found: {', '.join(collisions)}"
                ),
            )

        # The ref must resolve: silently checking base_commit instead would report a
        # "not on main" pass that never looked at main.
        ref_check = subprocess.run(
            ["git", "-C", str(self.repo_path), "rev-parse", "--verify", f"{ref}^{{commit}}"],
            capture_output=True,
            text=True,
            timeout=5,
        )
        if ref_check.returncode != 0:
            return UpstreamCheckResult(
                passed=False,
                checkedRef=ref,
                checkedPaths=[],
                collidingSymbols=[],
                details=(
                    f"Upstream ref {ref!r} does not resolve in {self.repo_path}; cannot verify "
                    f"non-existence. Fetch it: git -C {self.repo_path} fetch origin {ref}:{ref}"
                ),
            )
        effective_ref = ref
        checked_sha = ref_check.stdout.strip()
        date_proc = subprocess.run(
            ["git", "-C", str(self.repo_path), "show", "-s", "--format=%cI", checked_sha],
            capture_output=True,
            text=True,
            timeout=5,
        )
        checked_date = date_proc.stdout.strip() or None

        ls_proc = subprocess.run(
            ["git", "-C", str(self.repo_path), "ls-tree", "-r", "--name-only", effective_ref, "--", self._pkg_prefix()],
            capture_output=True,
            text=True,
            timeout=5,
        )
        if ls_proc.returncode == 0:
            for rel_line in ls_proc.stdout.splitlines():
                if rel_line.endswith(".py"):
                    paths_set.add(rel_line)
        paths_to_check = sorted(paths_set)

        collisions = []
        checked: list[str] = []
        for rel in paths_to_check:
            proc = subprocess.run(
                ["git", "-C", str(self.repo_path), "show", f"{effective_ref}:{rel}"],
                capture_output=True,
                text=True,
                timeout=5,
            )
            if proc.returncode != 0:
                continue
            checked.append(rel)
            defined_names = self._extract_ast_symbols(proc.stdout)
            for sym in symbols:
                if sym in defined_names and sym not in collisions:
                    collisions.append(sym)

        return UpstreamCheckResult(
            passed=len(collisions) == 0,
            checkedRef=effective_ref,
            checkedPaths=checked,
            collidingSymbols=collisions,
            details=(
                f"Verified 0 symbol collisions on {effective_ref} ({checked_sha[:12]}, "
                f"{checked_date or 'date unknown'}) across {len(checked)} module(s)."
                if not collisions
                else f"Upstream collision on {effective_ref} ({checked_sha[:12]}): {', '.join(collisions)}"
            ),
            checkedSha=checked_sha,
            checkedCommitDate=checked_date,
        )

    def fetch_upstream_main(self) -> tuple[bool, str]:
        """Refresh the local upstream default branch from origin so the guard sees current upstream."""
        if not (self.repo_path / ".git").exists():
            return False, f"no git clone at {self.repo_path}"
        branch = self.profile.default_branch
        proc = subprocess.run(
            ["git", "-C", str(self.repo_path), "fetch", "--quiet", "--update-head-ok", "origin", f"+{branch}:{branch}"],
            capture_output=True,
            text=True,
            timeout=120,
        )
        return proc.returncode == 0, (proc.stderr or proc.stdout).strip()

    def pairwise_novelty(
        self,
        candidate_patch: str,
        candidate_modules: list[str],
        candidate_dimension: str,
        peer_tasks: list[dict],
    ) -> float:
        """Compute novelty score (0.0-1.0) via AST bigram Jaccard, token Jaccard & module overlap."""
        added_code = _extract_added_code_from_patch(candidate_patch) or candidate_patch
        cand_ast = _extract_ast_bigrams(added_code)
        cand_tokens = _extract_identifiers(added_code)
        cand_mods = set(candidate_modules)

        if not peer_tasks:
            # Compare against existing target modules in click so standalone task has grounded score
            baseline_ast: set[str] = set()
            baseline_tokens: set[str] = set()
            for mod in candidate_modules:
                src = self._read_repo_file(mod) or ""
                baseline_ast |= _extract_ast_bigrams(src)
                baseline_tokens |= _extract_identifiers(src)
            sim = 0.55 * _jaccard(cand_ast, baseline_ast) + 0.45 * _jaccard(
                cand_tokens, baseline_tokens
            )
            return round(max(0.0, min(1.0, 1.0 - sim)), 2)

        max_sim = 0.0
        for peer in peer_tasks:
            peer_patch = peer.get("featurePatch") or peer.get("feature_patch") or ""
            peer_added = _extract_added_code_from_patch(peer_patch) or peer_patch
            peer_ast = _extract_ast_bigrams(peer_added)
            peer_tokens = _extract_identifiers(peer_added)
            peer_mods = set(peer.get("targetModules") or peer.get("target_modules") or [])
            peer_dim = peer.get("dimension", "")

            ast_sim = _jaccard(cand_ast, peer_ast)
            tok_sim = _jaccard(cand_tokens, peer_tokens)
            mod_sim = _jaccard(cand_mods, peer_mods)
            dim_penalty = 0.15 if peer_dim == candidate_dimension else 0.0

            combined = (0.45 * ast_sim) + (0.35 * tok_sim) + (0.10 * mod_sim) + dim_penalty
            if combined > max_sim:
                max_sim = combined

        novelty = max(0.0, min(1.0, 1.0 - max_sim))
        return round(novelty, 2)


ClickCartographer = RepoCartographer
