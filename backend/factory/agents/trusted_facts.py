"""H2 Trusted-facts formatter: deterministic facts computed by code."""

from __future__ import annotations

from typing import Any


def render_trusted_facts(facts: dict[str, Any], title: str = "Trusted facts (computed by code; do not re-derive or dispute)") -> str:
    """Render code-computed facts in the canonical H2 Markdown block."""
    lines = [f"## {title}"]
    for key, val in facts.items():
        if isinstance(val, list):
            lines.append(f"- **{key}**:")
            for item in val:
                lines.append(f"  - {item}")
        elif isinstance(val, dict):
            summary = ", ".join(f"{k}={v}" for k, v in val.items())
            lines.append(f"- **{key}**: {summary}")
        else:
            lines.append(f"- **{key}**: {val}")
    return "\n".join(lines)
