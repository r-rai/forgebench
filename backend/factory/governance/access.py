"""G1 access policy / ContextBroker, G2 runtime blindness check, and G3 write scope checks."""

from __future__ import annotations

import ast
import hashlib
import json
import pathlib
import re
from dataclasses import dataclass, field
from typing import Any, Iterable

CARDS_DIR = pathlib.Path(__file__).resolve().parents[1] / "agents" / "cards"

ARTIFACT_KINDS: frozenset[str] = frozenset(
    {
        # Request and repo
        "request_text",
        "symbol_summary",
        "source_excerpt",
        "buggy_source",
        # Task text
        "instruction",
        "interface",
        "acceptance_criteria",
        # Tests and solutions
        "tests",
        "reference_patch",
        "headA_output",
        # Bug material
        "bug_diff",
        "bug_notes",
        "failing_test_output",
        # Reports and feedback
        "gate_report",
        "router_brief",
        "judge_feedback_names",
        "judge_feedback_full",
        "failing_criteria_names",
        # Computed context (Part H)
        "trusted_facts",
        "retrieval_scores",
        "memory_lessons",
        # Authors
        "author_prompts",
    }
)

# Code-fixed forbids per canonical agent role (G1: forbid always wins over card permits).
FIXED_FORBIDS: dict[str, frozenset[str]] = {
    "router": frozenset(
        {
            "source_excerpt",
            "buggy_source",
            "tests",
            "reference_patch",
            "headA_output",
            "bug_diff",
            "bug_notes",
            "failing_test_output",
            "author_prompts",
        }
    ),
    "head0": frozenset(
        {
            "tests",
            "reference_patch",
            "bug_notes",
            "headA_output",
            "bug_diff",
            "author_prompts",
        }
    ),
    "headA": frozenset(
        {
            "tests",
            "reference_patch",
            "bug_diff",
            "bug_notes",
            "judge_feedback_full",
            "memory_lessons",
            "author_prompts",
        }
    ),
    "headB": frozenset(
        {
            "reference_patch",
            "headA_output",
            "bug_diff",
            "bug_notes",
            "memory_lessons",
            "author_prompts",
        }
    ),
    "headR": frozenset(
        {
            "tests",
            "reference_patch",
            "headA_output",
            "author_prompts",
        }
    ),
    "bugsmith": frozenset(
        {
            "tests",
            "reference_patch",
            "headA_output",
            "author_prompts",
        }
    ),
    "judge": frozenset(
        {
            "author_prompts",
            "memory_lessons",
        }
    ),
    "grounding_check": frozenset(
        {
            "author_prompts",
            "memory_lessons",
            "reference_patch",
            "headA_output",
            "bug_diff",
            "bug_notes",
        }
    ),
    "candidate": ARTIFACT_KINDS - frozenset({"instruction", "source_excerpt", "buggy_source"}),
}

_CANONICAL_ROLE_MAP: dict[str, str] = {
    "router": "router",
    "router-gemini": "router",
    "head0": "head0",
    "headA": "headA",
    "headA_ref": "headA",
    "solver-gemini": "headA",
    "headB": "headB",
    "headR": "headR",
    "bugsmith": "bugsmith",
    "judge": "judge",
    "judge-gemini": "judge",
    "judge-groq": "judge",
    "grounding_check": "grounding_check",
    "candidate": "candidate",
}

BLINDNESS_WINDOW_CHARS = 120
_INTERFACE_SECTION_RE = re.compile(
    r"^##[ \t]+interface[ \t]*$\n(.*?)(?=^##[ \t]|\Z)",
    re.IGNORECASE | re.MULTILINE | re.DOTALL,
)
_REPRO_SECTION_RE = re.compile(
    r"^##[ \t]+steps to reproduce[ \t]*$\n(.*?)(?=^##[ \t]|\Z)",
    re.IGNORECASE | re.MULTILINE | re.DOTALL,
)
_TEST_ASSERT_LINE_RE = re.compile(
    r"^\s*(?:def\s+test_|assert\b|pytest\.raises\b|with\s+pytest\.raises\b)"
)


class AccessDenied(PermissionError):
    """Raised on G1 policy violation or G2 runtime blindness violation."""


@dataclass(frozen=True)
class BrokerContext:
    agent: str
    artifacts: dict[str, str]
    artifacts_shown: list[dict[str, str]]
    blindness_check: str = "pass"

    def get(self, kind: str, default: str = "") -> str:
        return self.artifacts.get(kind, default)

    def __getitem__(self, kind: str) -> str:
        return self.artifacts[kind]

    def __contains__(self, kind: object) -> bool:
        return kind in self.artifacts


@dataclass
class ScopeCheckResult:
    allowed: bool
    violations: list[str] = field(default_factory=list)
    reason: str | None = None

    def __bool__(self) -> bool:
        return self.allowed


def _canonical_role(agent: str) -> str:
    return _CANONICAL_ROLE_MAP.get(agent, agent)


def _load_card(agent: str, cards_dir: pathlib.Path | None = None) -> dict[str, Any]:
    root = cards_dir or CARDS_DIR
    card_path = root / f"{agent}.json"
    if not card_path.is_file():
        canon = _canonical_role(agent)
        fallback = root / f"{canon}.json"
        if not fallback.is_file():
            raise AccessDenied(f"No agent card found for {agent!r} in {root}")
        card_path = fallback
    return json.loads(card_path.read_text(encoding="utf-8"))


def _normalize_ws(text: str) -> str:
    return " ".join(text.split())


def _extract_test_bodies(test_source: str) -> list[str]:
    """Extract function bodies of test_* functions from a Python test module."""
    try:
        tree = ast.parse(test_source)
    except SyntaxError:
        return [test_source] if test_source.strip() else []

    lines = test_source.splitlines()
    bodies: list[str] = []
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test_"):
            if not node.body:
                continue
            start_ln = node.body[0].lineno
            end_ln = getattr(node, "end_lineno", start_ln)
            body_text = "\n".join(lines[start_ln - 1 : end_ln])
            if body_text.strip():
                bodies.append(body_text)
    if not bodies and test_source.strip():
        bodies.append(test_source)
    return bodies


def _extract_added_lines(diff_text: str) -> str:
    added: list[str] = []
    saw_diff_header = False
    for line in diff_text.splitlines():
        if line.startswith(("+++ ", "--- ", "diff --git ")):
            saw_diff_header = True
            continue
        if line.startswith("+"):
            added.append(line[1:])
    if added:
        return "\n".join(added)
    return "" if saw_diff_header else diff_text


def _windows_set(norm_text: str, width: int = BLINDNESS_WINDOW_CHARS) -> set[str]:
    if len(norm_text) < width:
        return set()
    return {norm_text[i : i + width] for i in range(len(norm_text) - width + 1)}


def _extract_secret_chunks(
    secrets: dict[str, str] | Iterable[str] | str | None,
    forbidden: frozenset[str],
    permitted: frozenset[str],
) -> list[str]:
    if not secrets:
        return []
    chunks: list[str] = []
    if isinstance(secrets, str):
        return [secrets] if secrets.strip() else []
    if isinstance(secrets, dict):
        for kind, content in secrets.items():
            if not content or not isinstance(content, str):
                continue
            # Skip secret material that this agent is explicitly permitted to see (e.g. Judge sees tests/patch).
            if kind in permitted and kind not in forbidden:
                continue
            if kind == "tests":
                chunks.extend(_extract_test_bodies(content))
            elif kind in {"reference_patch", "bug_diff", "headA_output"}:
                extracted = _extract_added_lines(content)
                if extracted.strip():
                    chunks.append(extracted)
            else:
                chunks.append(content)
        return chunks
    for item in secrets:
        if isinstance(item, str) and item.strip():
            chunks.append(item)
    return chunks


class ContextBroker:
    """G1 default-deny context assembler with G2 runtime blindness verification."""

    @staticmethod
    def build(
        agent: str,
        artifacts: dict[str, str],
        *,
        secrets: dict[str, str] | Iterable[str] | str | None = None,
        base_source: str = "",
        cards_dir: pathlib.Path | None = None,
    ) -> BrokerContext:
        if not isinstance(artifacts, dict):
            raise AccessDenied("artifacts must be a dict mapping kind -> content")

        card = _load_card(agent, cards_dir=cards_dir)
        canon = _canonical_role(agent)
        permitted = frozenset(card.get("inputs") or [])
        card_forbids = frozenset(card.get("forbiddenInputs") or [])
        code_forbids = FIXED_FORBIDS.get(canon, frozenset())
        forbidden = card_forbids | code_forbids

        # 1. G1: default-deny, forbid wins
        clean_artifacts: dict[str, str] = {}
        shown: list[dict[str, str]] = []
        for kind, raw_val in artifacts.items():
            if kind not in ARTIFACT_KINDS:
                raise AccessDenied(f"Unknown artifact kind {kind!r} for agent {agent!r}")
            if kind in forbidden:
                raise AccessDenied(f"Forbidden artifact kind {kind!r} for agent {agent!r} (forbid wins)")
            if kind not in permitted:
                raise AccessDenied(f"Artifact kind {kind!r} not permitted for agent {agent!r}")
            text_val = "" if raw_val is None else str(raw_val)
            clean_artifacts[kind] = text_val
            shown.append(
                {
                    "kind": kind,
                    "sha256": hashlib.sha256(text_val.encode("utf-8")).hexdigest(),
                }
            )

        # 2. G2: runtime blindness check (120-char normalized window against forbidden secrets)
        secret_chunks = _extract_secret_chunks(secrets, forbidden=forbidden, permitted=permitted)
        if secret_chunks:
            exempt_sources: list[str] = []
            if base_source:
                exempt_sources.append(base_source)
            if clean_artifacts.get("interface"):
                exempt_sources.append(clean_artifacts["interface"])
            instr_text = clean_artifacts.get("instruction", "")
            if instr_text:
                for m in _INTERFACE_SECTION_RE.finditer(instr_text):
                    exempt_sources.append(m.group(1))
                for m in _REPRO_SECTION_RE.finditer(instr_text):
                    safe_repro = "\n".join(
                        ln for ln in m.group(1).splitlines() if not _TEST_ASSERT_LINE_RE.match(ln)
                    )
                    if safe_repro.strip():
                        exempt_sources.append(safe_repro)

            exempt_windows: set[str] = set()
            for ex in exempt_sources:
                exempt_windows.update(_windows_set(_normalize_ws(ex)))

            # Check each artifact individually and concatenated prompt text
            prompt_blobs = [*clean_artifacts.values()]
            if len(clean_artifacts) > 1:
                prompt_blobs.append("\n".join(clean_artifacts.values()))
            prompt_windows: set[str] = set()
            for blob in prompt_blobs:
                prompt_windows.update(_windows_set(_normalize_ws(blob)))
            check_windows = prompt_windows - exempt_windows

            if check_windows:
                for sec in secret_chunks:
                    sec_windows = _windows_set(_normalize_ws(sec))
                    if sec_windows & check_windows:
                        raise AccessDenied(
                            f"blindness_violation: {agent!r} context shares >= {BLINDNESS_WINDOW_CHARS} "
                            "normalized chars with forbidden secret material"
                        )

        return BrokerContext(
            agent=agent,
            artifacts=clean_artifacts,
            artifacts_shown=shown,
            blindness_check="pass",
        )


def check_write_scope(
    agent: str,
    paths: Iterable[str] | str,
    *,
    package: str = "click",
    target_span: dict[str, Any] | tuple[str, int, int] | None = None,
    cards_dir: pathlib.Path | None = None,
) -> ScopeCheckResult:
    """G3 action boundary: validate proposed edit paths against the agent card's writeScope."""
    path_list = [paths] if isinstance(paths, str) else list(paths)
    card = _load_card(agent, cards_dir=cards_dir)
    canon = _canonical_role(agent)
    write_scope = card.get("writeScope") or []
    violations: list[str] = []

    if canon in {"router", "head0", "headR", "judge", "grounding_check", "candidate"} or not write_scope:
        if path_list:
            violations.append(f"Agent {agent!r} is read-only and may not modify files: {path_list}")
        return ScopeCheckResult(
            allowed=len(violations) == 0,
            violations=violations,
            reason="scope_violation" if violations else None,
        )

    pkg_prefix = f"src/{package}/"
    for raw_p in path_list:
        rel = str(raw_p).strip()
        for prefix in ("a/", "b/", "./"):
            if rel.startswith(prefix):
                rel = rel[len(prefix) :]
        pure = pathlib.PurePosixPath(rel)
        if not rel or pure.is_absolute() or ".." in pure.parts:
            violations.append(f"Invalid path {raw_p!r} for {agent!r}")
            continue

        if canon == "headA":
            if rel == "tests" or rel.startswith("tests/"):
                violations.append(f"headA forbidden from modifying tests path {rel!r}")
            elif not rel.startswith(pkg_prefix):
                violations.append(f"headA path {rel!r} outside {pkg_prefix}**")
        elif canon == "headB":
            if rel != "tests/test_feature.py":
                violations.append(f"headB may only write 'tests/test_feature.py', got {rel!r}")
        elif canon == "bugsmith":
            if rel == "tests" or rel.startswith("tests/") or not rel.startswith(pkg_prefix):
                violations.append(f"bugsmith path {rel!r} outside {pkg_prefix}**")
            elif target_span is not None:
                if isinstance(target_span, tuple):
                    span_path, span_start, span_end = target_span
                    edited_lines: Iterable[int] = ()
                else:
                    span_path = str(target_span.get("path") or target_span.get("file") or "")
                    span_start = int(target_span.get("start_line") or target_span.get("startLine") or 0)
                    span_end = int(target_span.get("end_line") or target_span.get("endLine") or 0)
                    edited_lines = target_span.get("edited_lines") or target_span.get("editedLines") or ()
                if span_path and rel != span_path:
                    violations.append(f"bugsmith edited {rel!r}, expected target file {span_path!r}")
                elif span_start > 0 and span_end >= span_start:
                    out_of_span = [ln for ln in edited_lines if not (span_start <= int(ln) <= span_end)]
                    if out_of_span:
                        violations.append(
                            f"bugsmith edited lines {out_of_span} outside target span {span_start}-{span_end}"
                        )

    return ScopeCheckResult(
        allowed=len(violations) == 0,
        violations=violations,
        reason="scope_violation" if violations else None,
    )
