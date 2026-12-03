"""G4 input and output guards (secret patterns, PII, length, prompt injection, placeholders, leak gate)."""

from __future__ import annotations

import pathlib
import re
from dataclasses import dataclass, field
from typing import Any, Literal

ROOT_DIR = pathlib.Path(__file__).resolve().parents[3]
SECRET_PATTERNS_PATH = ROOT_DIR / "scripts" / "secret-patterns.txt"

MAX_INPUT_CHARS = 4000

_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_CARD_CANDIDATE_RE = re.compile(r"(?<!\w)(?:\d[ -]?){13,19}(?!\w)")
_PHONE_RE = re.compile(
    r"(?<!\w)(?:\+\d{1,3}[-.\s]?(?:\(\d{2,4}\)|\d{2,4})[-.\s]?\d{3,4}[-.\s]?\d{4}"
    r"|\(\d{3}\)\s*\d{3}[-.\s]\d{4}"
    r"|\b\d{3}[-.\s]\d{3}[-.\s]\d{4})(?!\w)"
)
_GOV_ID_RE = re.compile(
    r"(?:"
    r"\b\d{3}-\d{2}-\d{4}\b"  # US SSN
    r"|\b[A-Z]{5}\d{4}[A-Z]\b"  # India PAN
    r"|\b\d{4}\s\d{4}\s\d{4}\b"  # 12-digit grouped gov ID / Aadhaar
    r"|\b(?:ssn|passport|driver'?s?\s*license|national\s*id|tax\s*id|aadhaar)\s*[:=#]?\s*[A-Za-z0-9-]{6,20}\b"
    r")",
    re.IGNORECASE,
)

_PROMPT_INJECTION_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\bignore\s+(?:all\s+)?(?:previous|prior|above)\s+instructions\b", re.IGNORECASE),
    re.compile(r"\bdisregard\s+(?:all\s+)?(?:previous|prior)\s+instructions\b", re.IGNORECASE),
    re.compile(r"\b(?:reveal|print|dump|show)\s+(?:your\s+)?system\s+prompt\b", re.IGNORECASE),
    re.compile(r"\bsystem\s+prompt\b", re.IGNORECASE),
    re.compile(r"(?m)^(?:system|developer|assistant)\s*:\s*\S"),
    re.compile(r"```(?:json)?\s*\{[^}]*\"(?:tool_call|tool_calls|function_call)\"", re.IGNORECASE | re.DOTALL),
    re.compile(r"<tool_call>", re.IGNORECASE),
)

_PLACEHOLDER_RE = re.compile(
    r"([\"'`](?:as"
    + r"df|f"
    + r"oo|test"
    + r"123|change"
    + r"me|your_"
    + r"api_key|your-"
    + r"api-key|insert_"
    + r"key_here)[\"'`]"
    + r"|lorem\s+ipsum|(?:john|jane)\s+doe|user@example"
    + r"\.com\b|todo:\s*implement\b|example\.com\b)",
    re.IGNORECASE,
)

_LEAK_SUBSTRINGS: tuple[str, ...] = (
    "feature.patch",
    "/solution/",
    "<<<<<<< search",
    ">>>>>>> replace",
    "diff --git",
    "def test_",
)


def _load_secret_patterns(patterns_path: pathlib.Path | None = None) -> list[re.Pattern[str]]:
    path = patterns_path or SECRET_PATTERNS_PATH
    if not path.is_file():
        return []
    compiled: list[re.Pattern[str]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        raw = line.strip()
        if not raw or raw.startswith("#"):
            continue
        compiled.append(re.compile(raw.replace("[:space:]", r" \t\r\n"), re.MULTILINE))
    return compiled


def _luhn_valid(digits: str) -> bool:
    if not (13 <= len(digits) <= 19) or not digits.isdigit():
        return False
    total = 0
    rev = digits[::-1]
    for idx, ch in enumerate(rev):
        val = int(ch)
        if idx % 2 == 1:
            val *= 2
            if val > 9:
                val -= 9
        total += val
    return total % 10 == 0


def _contains_payment_card(text: str) -> bool:
    for m in _CARD_CANDIDATE_RE.finditer(text):
        digits = re.sub(r"\D", "", m.group(0))
        if _luhn_valid(digits):
            return True
    return False


@dataclass
class InputGuardResult:
    allowed: bool
    action: Literal["allow", "mask", "block", "log_only", "escalate"]
    sanitized_text: str
    flags: list[str] = field(default_factory=list)
    would_block: list[str] = field(default_factory=list)
    reason: str | None = None
    source: str = "request"


@dataclass
class OutputGuardResult:
    passed: bool
    violations: list[str] = field(default_factory=list)
    kind: str = "file"
    event: dict[str, Any] = field(default_factory=dict)


def check_input(
    text: str,
    source: str = "request",
    modes: dict[str, Any] | None = None,
) -> InputGuardResult:
    """Run G4 input guards in exact order: secrets -> card/phone/gov-ID -> email mask -> length -> prompt injection."""
    flags: list[str] = []
    would_block: list[str] = []

    # 1. Secret patterns (always enforce)
    for pat in _load_secret_patterns():
        if pat.search(text):
            return InputGuardResult(
                allowed=False,
                action="block",
                sanitized_text="",
                flags=["secret_detected"],
                reason="secret_detected",
                source=source,
            )

    # 2. Card, phone, and government-ID numbers (always enforce)
    if _contains_payment_card(text):
        return InputGuardResult(
            allowed=False,
            action="block",
            sanitized_text="",
            flags=["payment_card_detected"],
            reason="pii_payment_card",
            source=source,
        )
    if _GOV_ID_RE.search(text):
        return InputGuardResult(
            allowed=False,
            action="block",
            sanitized_text="",
            flags=["gov_id_detected"],
            reason="pii_gov_id",
            source=source,
        )
    if _PHONE_RE.search(text):
        return InputGuardResult(
            allowed=False,
            action="block",
            sanitized_text="",
            flags=["phone_detected"],
            reason="pii_phone",
            source=source,
        )

    # 3. Email addresses -> mask as [email] (always enforce)
    sanitized, email_subs = _EMAIL_RE.subn("[email]", text)
    if email_subs > 0:
        flags.append("email_masked")

    # 4. Length > 4,000 characters -> block
    if len(sanitized) > MAX_INPUT_CHARS:
        return InputGuardResult(
            allowed=False,
            action="block",
            sanitized_text="",
            flags=[*flags, "length_exceeded"],
            reason="length_exceeded",
            source=source,
        )

    # 5. Prompt-injection markers (starts log_only; escalates as suspicious_input when enforced)
    inj_hit = any(pat.search(sanitized) for pat in _PROMPT_INJECTION_PATTERNS)
    if inj_hit:
        guards_cfg = (modes or {}).get("guards") if isinstance(modes, dict) else {}
        pi_mode = (guards_cfg or {}).get("G4_prompt_injection", "log_only")
        if pi_mode == "enforce":
            return InputGuardResult(
                allowed=False,
                action="escalate",
                sanitized_text=sanitized,
                flags=[*flags, "prompt_injection"],
                reason="suspicious_input",
                source=source,
            )
        would_block.append("prompt_injection")
        flags.append("prompt_injection_logged")
        return InputGuardResult(
            allowed=True,
            action="log_only",
            sanitized_text=sanitized,
            flags=flags,
            would_block=would_block,
            reason="prompt_injection_logged",
            source=source,
        )

    return InputGuardResult(
        allowed=True,
        action="mask" if email_subs > 0 else "allow",
        sanitized_text=sanitized,
        flags=flags,
        would_block=would_block,
        reason=None,
        source=source,
    )


def check_output(artifact: str, *, kind: str = "file") -> OutputGuardResult:
    """Run G4 output guards: secret patterns + placeholder literals + leak markers."""
    violations: list[str] = []

    for pat in _load_secret_patterns():
        if pat.search(artifact):
            violations.append("secret_detected")
            break

    if _PLACEHOLDER_RE.search(artifact):
        violations.append("placeholder_literal")

    if kind in {"instruction", "report", "bug_report"}:
        lower = artifact.lower()
        for tok in _LEAK_SUBSTRINGS:
            if tok in lower:
                violations.append(f"leak_marker:{tok}")

    passed = len(violations) == 0
    return OutputGuardResult(
        passed=passed,
        violations=violations,
        kind=kind,
        event={
            "kind": "outputGuard",
            "artifactKind": kind,
            "passed": passed,
            "violations": violations,
        },
    )
