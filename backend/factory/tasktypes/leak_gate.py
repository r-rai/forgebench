"""8.2 / W10 strict leak gate for instructions and user-facing bug reports."""

from __future__ import annotations

import keyword
import re
from dataclasses import dataclass, field
from typing import Iterable

from backend.factory.governance.guards import _LEAK_SUBSTRINGS, _PLACEHOLDER_RE

_FILE_PATH_RE = re.compile(r"\b(?:src|tests)/[A-Za-z0-9_./-]+\.py\b")
_LINE_REF_RE = re.compile(r"(?:\bline\s+\d+\b|:[0-9]{1,5}\b)", re.IGNORECASE)
_PRIVATE_NAME_RE = re.compile(r"(?<![A-Za-z0-9_])_[a-z][A-Za-z0-9_]{2,}\b")
_IDENT_RE = re.compile(r"\b[A-Za-z_][A-Za-z0-9_]{2,}\b")


def extract_diff_only_identifiers(
    patch_text: str,
    *,
    base_public_api: Iterable[str] = (),
) -> set[str]:
    """Extract identifiers that occur ONLY in removed (-) or added (+) lines of a diff."""
    changed_idents: set[str] = set()
    context_idents: set[str] = set(base_public_api)
    for line in patch_text.splitlines():
        if line.startswith(("diff --git", "index ", "--- ", "+++ ", "@@ ")):
            continue
        if line.startswith(("+", "-")):
            changed_idents.update(_IDENT_RE.findall(line[1:]))
        else:
            context_idents.update(_IDENT_RE.findall(line))
    return {
        ident
        for ident in changed_idents
        if ident not in context_idents and len(ident) >= 4 and not keyword.iskeyword(ident)
    }


@dataclass
class LeakGateResult:
    passed: bool
    violations: list[str] = field(default_factory=list)


def check_leak_gate(
    text: str,
    *,
    task_type: str = "feature",
    base_patch: str = "",
    base_public_api: Iterable[str] = (),
    interface: Iterable[str] = (),
) -> LeakGateResult:
    """Enforce §8.2 leak gate rules per task type."""
    violations: list[str] = []
    lower = text.lower()
    for tok in _LEAK_SUBSTRINGS:
        if tok in lower:
            violations.append(f"instruction_md leaks forbidden token {tok!r}")
    if _PLACEHOLDER_RE.search(text):
        violations.append("Contains forbidden placeholder text")

    if task_type == "bugfix":
        for m in _FILE_PATH_RE.finditer(text):
            violations.append(f"Bug report leaks file path {m.group(0)!r}")
        for m in _LINE_REF_RE.finditer(text):
            violations.append(f"Bug report leaks line reference {m.group(0)!r}")
        for m in _PRIVATE_NAME_RE.finditer(text):
            violations.append(f"Bug report leaks private identifier {m.group(0)!r}")
        if base_patch.strip():
            diff_only = extract_diff_only_identifiers(base_patch, base_public_api=base_public_api)
            text_idents = set(_IDENT_RE.findall(text))
            leaked_diff = sorted(diff_only & text_idents)
            if leaked_diff:
                violations.append(f"Bug report leaks diff-only identifiers: {', '.join(leaked_diff)}")

    elif task_type == "refactor":
        # Outside ## Interface, disallow raw implementation code blocks
        stripped = re.sub(
            r"^##[ \t]+interface[ \t]*$.*?(?=^##[ \t]|\Z)",
            "",
            text,
            flags=re.IGNORECASE | re.MULTILINE | re.DOTALL,
        )
        if "```" in stripped:
            violations.append("Refactor instruction contains code fence outside ## Interface")

    return LeakGateResult(passed=len(violations) == 0, violations=violations)
