"""H4 retrieval-grounded routing: stdlib BM25 index per RepoProfile, cached by base_commit."""

from __future__ import annotations

import ast
import json
import math
import pathlib
import re
from dataclasses import dataclass, field
from typing import Any

from backend.factory.cartographer import ROOT_DIR, RepoCartographer
from backend.factory.profile import RepoProfile, load_profile

DEFAULT_INDEX_DIR = ROOT_DIR / ".cache" / "index"
_TOKEN_RE = re.compile(r"[a-z0-9]+")


def _tokenize(text: str) -> list[str]:
    # Split camelCase / snake_case identifiers into lowercase sub-tokens + full words
    expanded = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", text).replace("_", " ")
    return _TOKEN_RE.findall(expanded.lower())


def _extract_module_doc(source: str, rel_path: str) -> tuple[str, list[dict[str, Any]]]:
    """Extract public names, signatures, docstrings, and function metadata from a module."""
    tokens_parts: list[str] = [rel_path]
    funcs_meta: list[dict[str, Any]] = []
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return source[:4000], funcs_meta

    mod_doc = ast.get_docstring(tree) or ""
    if mod_doc:
        tokens_parts.append(mod_doc)

    for node in tree.body:
        if isinstance(node, ast.ClassDef) and not node.name.startswith("_"):
            tokens_parts.append(node.name)
            cdoc = ast.get_docstring(node) or ""
            if cdoc:
                tokens_parts.append(cdoc)
            for item in node.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)) and (
                    not item.name.startswith("_") or item.name == "__init__"
                ):
                    sig = f"{node.name}.{item.name}({', '.join(a.arg for a in item.args.args)})"
                    idoc = ast.get_docstring(item) or ""
                    tokens_parts.append(f"{sig} {idoc}")
                    funcs_meta.append(
                        {
                            "qualname": f"{node.name}.{item.name}",
                            "lineno": item.lineno,
                            "endLineno": getattr(item, "end_lineno", item.lineno),
                            "text": f"{sig} {idoc}",
                        }
                    )
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and not node.name.startswith("_"):
            sig = f"{node.name}({', '.join(a.arg for a in node.args.args)})"
            fdoc = ast.get_docstring(node) or ""
            tokens_parts.append(f"{sig} {fdoc}")
            funcs_meta.append(
                {
                    "qualname": node.name,
                    "lineno": node.lineno,
                    "endLineno": getattr(node, "end_lineno", item.lineno if False else node.lineno),
                    "text": f"{sig} {fdoc}",
                }
            )
    return "\n".join(tokens_parts), funcs_meta


def _collect_test_docs(cartographer: RepoCartographer, profile: RepoProfile) -> dict[str, list[str]]:
    """Collect test function names and docstrings associated with package modules."""
    test_docs_by_mod: dict[str, list[str]] = {}
    repo_root = cartographer.repo_path
    tests_dir = repo_root / profile.tests_root
    if not tests_dir.is_dir():
        return test_docs_by_mod

    for tf in sorted(tests_dir.rglob("test_*.py")):
        try:
            src = tf.read_text(encoding="utf-8")
            tree = ast.parse(src)
        except Exception:
            continue
        stem = tf.stem.removeprefix("test_")
        snippets: list[str] = [tf.stem]
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test_"):
                doc = ast.get_docstring(node) or ""
                snippets.append(f"{node.name} {doc}")
        test_docs_by_mod.setdefault(stem, []).extend(snippets)
    return test_docs_by_mod


@dataclass
class RetrievalDocument:
    module: str
    tokens: list[str]
    functions: list[dict[str, Any]] = field(default_factory=list)


class RetrievalIndex:
    """Stdlib BM25 index over a RepoProfile's package modules."""

    def __init__(
        self,
        profile_name: str,
        base_commit: str,
        documents: list[RetrievalDocument],
        *,
        k1: float = 1.5,
        b: float = 0.75,
    ) -> None:
        self.profile_name = profile_name
        self.base_commit = base_commit
        self.documents = documents
        self.k1 = k1
        self.b = b
        self._n = len(documents)
        self._avgdl = sum(len(d.tokens) for d in documents) / max(1, self._n)
        self._df: dict[str, int] = {}
        self._tf: list[dict[str, int]] = []
        for doc in documents:
            counts: dict[str, int] = {}
            for tok in doc.tokens:
                counts[tok] = counts.get(tok, 0) + 1
            self._tf.append(counts)
            for tok in counts:
                self._df[tok] = self._df.get(tok, 0) + 1

    def to_dict(self) -> dict[str, Any]:
        return {
            "profile": self.profile_name,
            "baseCommit": self.base_commit,
            "documents": [
                {"module": d.module, "tokens": d.tokens, "functions": d.functions}
                for d in self.documents
            ],
        }

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "RetrievalIndex":
        docs = [
            RetrievalDocument(
                module=d["module"],
                tokens=list(d.get("tokens") or []),
                functions=list(d.get("functions") or []),
            )
            for d in raw.get("documents") or []
        ]
        return cls(
            profile_name=str(raw.get("profile") or "click"),
            base_commit=str(raw.get("baseCommit") or ""),
            documents=docs,
        )

    @classmethod
    def build_from_profile(
        cls,
        profile: RepoProfile | None = None,
        *,
        cartographer: RepoCartographer | None = None,
        cache_dir: pathlib.Path | None = None,
        use_cache: bool = True,
    ) -> "RetrievalIndex":
        prof = profile or load_profile("click")
        c_dir = cache_dir or DEFAULT_INDEX_DIR
        cache_file = c_dir / f"{prof.name}.json"

        if use_cache and cache_file.is_file():
            try:
                cached = json.loads(cache_file.read_text(encoding="utf-8"))
                if cached.get("baseCommit") == prof.base_commit and cached.get("documents"):
                    return cls.from_dict(cached)
            except Exception:
                pass

        cart = cartographer or RepoCartographer(profile=prof)
        codebase = cart.scan_codebase()
        test_docs = _collect_test_docs(cart, prof)

        docs: list[RetrievalDocument] = []
        for rel_path in sorted(codebase):
            src = cart._read_repo_file(rel_path, ref=prof.base_commit) or ""
            doc_text, funcs_meta = _extract_module_doc(src, rel_path)
            mod_stem = pathlib.Path(rel_path).stem
            extra_tests = test_docs.get(mod_stem) or []
            full_text = doc_text + ("\n" + "\n".join(extra_tests) if extra_tests else "")
            docs.append(
                RetrievalDocument(
                    module=rel_path,
                    tokens=_tokenize(full_text),
                    functions=funcs_meta,
                )
            )

        index = cls(prof.name, prof.base_commit, docs)
        if use_cache:
            try:
                c_dir.mkdir(parents=True, exist_ok=True)
                cache_file.write_text(json.dumps(index.to_dict(), indent=2) + "\n", encoding="utf-8")
            except OSError:
                pass
        return index

    def search(self, query: str, *, top_k: int = 5) -> list[dict[str, Any]]:
        q_tokens = _tokenize(query)
        if not q_tokens or not self.documents:
            return []

        scored: list[tuple[float, RetrievalDocument]] = []
        for idx, doc in enumerate(self.documents):
            tf_map = self._tf[idx]
            dl = len(doc.tokens)
            score = 0.0
            for qt in q_tokens:
                tf = tf_map.get(qt, 0)
                if tf == 0:
                    continue
                df = self._df.get(qt, 0)
                idf = math.log(1.0 + (self._n - df + 0.5) / (df + 0.5))
                denom = tf + self.k1 * (1.0 - self.b + self.b * (dl / max(1.0, self._avgdl)))
                score += idf * ((tf * (self.k1 + 1.0)) / max(1e-9, denom))
            if score > 0:
                scored.append((score, doc))

        scored.sort(key=lambda pair: (-pair[0], pair[1].module))
        results: list[dict[str, Any]] = []
        q_set = set(q_tokens)
        for score, doc in scored[:top_k]:
            ranked_funcs = []
            for fn in doc.functions:
                ftoks = set(_tokenize(fn.get("text", "")))
                overlap = len(q_set & ftoks)
                ranked_funcs.append((overlap, fn["qualname"]))
            ranked_funcs.sort(key=lambda pair: (-pair[0], pair[1]))
            results.append(
                {
                    "module": doc.module,
                    "score": round(score, 4),
                    "topFunctions": [q for _, q in ranked_funcs[:5]],
                }
            )
        return results

    @staticmethod
    def is_no_match(results: list[dict[str, Any]], threshold: float = 0.35) -> bool:
        if not results:
            return True
        return float(results[0].get("score", 0.0)) < float(threshold)
