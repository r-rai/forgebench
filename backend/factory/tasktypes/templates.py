"""8.5 Instruction templates and structural validators for technical, business, and bugfix tasks."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

BUSINESS_REQUIRED_SECTIONS: tuple[str, ...] = (
    "context",
    "user story",
    "acceptance criteria",
    "interface",
    "out of scope",
    "grading rules",
)

BUG_REPORT_REQUIRED_SECTIONS: tuple[str, ...] = (
    "summary",
    "environment",
    "steps to reproduce",
    "expected",
    "actual",
    "impact",
    "grading rules",
)

_HEADING_RE = re.compile(r"^##[ \t]+(.+?)[ \t]*$", re.MULTILINE)
_FENCE_BLOCK_RE = re.compile(r"```.*?```", re.DOTALL)


def _split_sections(md: str) -> dict[str, str]:
    matches = list(_HEADING_RE.finditer(md))
    sections: dict[str, str] = {}
    for idx, m in enumerate(matches):
        name = m.group(1).strip().lower()
        start = m.end()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(md)
        sections[name] = md[start:end].strip()
    return sections


@dataclass
class TemplateValidationResult:
    passed: bool
    errors: list[str] = field(default_factory=list)


def validate_instruction_template(
    instruction_md: str,
    *,
    task_type: str = "feature",
    instruction_style: str = "technical",
) -> TemplateValidationResult:
    """Validate section presence and style constraints per §8.5."""
    errors: list[str] = []
    sections = _split_sections(instruction_md)

    if task_type == "bugfix":
        for req in BUG_REPORT_REQUIRED_SECTIONS:
            if req not in sections or not sections[req].strip():
                errors.append(f"Bug report missing required section '## {req.title()}'")
        return TemplateValidationResult(passed=len(errors) == 0, errors=errors)

    if instruction_style == "business":
        for req in BUSINESS_REQUIRED_SECTIONS:
            if req not in sections or not sections[req].strip():
                errors.append(f"Business instruction missing required section '## {req.title()}'")

        # Check 3-8 numbered observable acceptance criteria
        ac_body = sections.get("acceptance criteria", "")
        numbered = [ln for ln in ac_body.splitlines() if re.match(r"^\s*\d+\.\s+\S+", ln)]
        if not (3 <= len(numbered) <= 8):
            errors.append(f"## Acceptance criteria must have 3-8 numbered items, found {len(numbered)}")

        # No code fences outside ## Interface
        for sec_name, sec_body in sections.items():
            if sec_name != "interface" and _FENCE_BLOCK_RE.search(sec_body):
                errors.append(f"Code fences are forbidden outside '## Interface' (found in '## {sec_name}')")

    return TemplateValidationResult(passed=len(errors) == 0, errors=errors)
