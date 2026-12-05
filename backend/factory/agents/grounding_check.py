"""S11.8 Advisory Gemini Decision 1 per-test grounding pre-check for P15 revise rounds."""

from __future__ import annotations

import ast
import os
import pathlib
import re
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Mapping

from backend.factory.governance.access import ContextBroker
from backend.factory.providers import ProviderRegistry, estimate_tokens

GEMINI_DECISION_PRICE_INPUT_PER_MTOK = 0.10
MAX_DECISION_QUESTIONS = 1000
MAX_QUESTION_KEY_LEN = 64
SAFETY_BLOCK_CODES: frozenset[str] = frozenset(
    {"safety", "prohibited_content", "blocklist", "content_blocked"}
)
_KEY_CLEAN_RE = re.compile(r"[^A-Za-z0-9_-]+")
_FALLBACK_TEST_RE = re.compile(
    r"(?:^|\n)((?:async\s+)?def\s+(test_[A-Za-z0-9_]+)\s*\([^\n]*\):.*?)(?=\n(?:async\s+)?def\s+test_|\Z)",
    re.DOTALL,
)


@dataclass
class GroundingPrecheckResult:
    ran: bool
    provider: str = "gemini"
    model: str = ""
    per_test: dict[str, float] = field(default_factory=dict)
    flagged: list[str] = field(default_factory=list)
    input_tokens: int = 0
    cost_usd: float = 0.0
    latency_ms: int = 0
    artifacts_shown: list[dict[str, str]] = field(default_factory=list)
    blindness_check: str = "pass"
    skipped_reason: str | None = None
    error: str | None = None


def sanitize_question_key(test_name: str, existing: set[str] | None = None) -> str:
    """Sanitize a test name to `[A-Za-z0-9_-]` (<= 64 chars) for Decisions API keys."""
    base = str(test_name or "").split("::")[-1].strip()
    cleaned = _KEY_CLEAN_RE.sub("_", base).strip("_") or "test_item"
    candidate = cleaned[:MAX_QUESTION_KEY_LEN]
    if existing is None:
        return candidate
    if candidate not in existing:
        existing.add(candidate)
        return candidate
    idx = 2
    while True:
        suffix = f"_{idx}"
        trimmed = candidate[: MAX_QUESTION_KEY_LEN - len(suffix)] + suffix
        if trimmed not in existing:
            existing.add(trimmed)
            return trimmed
        idx += 1


def extract_test_bodies_by_name(test_source: str) -> list[tuple[str, str]]:
    """Extract ordered `(test_name, source_block)` pairs from a pytest file."""
    lines = test_source.splitlines()
    try:
        tree = ast.parse(test_source)
    except SyntaxError:
        return [
            (m.group(2), m.group(1).strip())
            for m in _FALLBACK_TEST_RE.finditer(test_source)
            if m.group(2)
        ]

    extracted: list[tuple[str, str]] = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test_"):
            start = max(1, int(getattr(node, "lineno", 1)))
            end = max(start, int(getattr(node, "end_lineno", start)))
            body = "\n".join(lines[start - 1 : end]).strip()
            if body:
                extracted.append((node.name, body))
    return extracted


def estimate_decision_cost_usd(input_tokens: int) -> float:
    """Estimate `gemini-decision-1` cost ($0.10 / 1M input tokens, $0 output)."""
    return round(max(0, int(input_tokens or 0)) * GEMINI_DECISION_PRICE_INPUT_PER_MTOK / 1_000_000, 6)


def merge_ungrounded_tests(
    judge_ungrounded: list[str] | None,
    decision_flagged: list[str] | None,
) -> list[str]:
    """Return sorted, de-duplicated union of Judge and Decision 1 ungrounded test names."""
    return sorted(
        {
            str(name).split("::")[-1].strip()
            for name in [*(judge_ungrounded or []), *(decision_flagged or [])]
            if str(name).strip()
        }
    )


def _extract_error_code(exc: BaseException) -> str:
    direct = getattr(exc, "code", None)
    if direct:
        return str(direct).strip().lower()
    err_obj = getattr(exc, "error", None)
    if isinstance(err_obj, Mapping) and err_obj.get("code"):
        return str(err_obj["code"]).strip().lower()
    if err_obj is not None and getattr(err_obj, "code", None):
        return str(getattr(err_obj, "code")).strip().lower()
    body = getattr(exc, "body", None)
    if isinstance(body, Mapping):
        inner = body.get("error") if isinstance(body.get("error"), Mapping) else body
        if isinstance(inner, Mapping) and inner.get("code"):
            return str(inner["code"]).strip().lower()
    resp = getattr(exc, "response", None)
    if resp is not None and hasattr(resp, "json"):
        try:
            data = resp.json()
            if isinstance(data, Mapping):
                inner = data.get("error") if isinstance(data.get("error"), Mapping) else data
                if isinstance(inner, Mapping) and inner.get("code"):
                    return str(inner["code"]).strip().lower()
        except Exception:
            pass
    return ""


def is_decision_safety_block(exc: BaseException) -> bool:
    """Return True if an SDK exception represents a Decisions API safety-block 400."""
    code = _extract_error_code(exc)
    if code in SAFETY_BLOCK_CODES:
        return True
    msg = str(exc).lower()
    return any(tok in msg for tok in SAFETY_BLOCK_CODES)


def _default_decision_client(api_key: str) -> Any:
    from google import genai  # noqa: PLC0415

    return genai.Client(api_key=api_key, http_options={"api_version": "v1beta"})


def _extract_usage_input_tokens(usage: Any, fallback_tokens: int) -> int:
    if usage is None:
        return fallback_tokens
    for attr in ("total_input_tokens", "input_tokens", "initial_input_tokens", "total_tokens"):
        val = usage.get(attr) if isinstance(usage, Mapping) else getattr(usage, attr, None)
        if isinstance(val, (int, float)) and int(val) > 0:
            return int(val)
    return fallback_tokens


def _extract_noul_prob(answer: Any) -> float | None:
    if answer is None:
        return None
    val = answer.get("noul") if isinstance(answer, Mapping) else getattr(answer, "noul", None)
    if isinstance(val, (int, float)):
        return float(val)
    return None


def run_grounding_precheck(
    instruction: str,
    test_source: str,
    *,
    fail_to_pass: list[str] | None = None,
    registry: ProviderRegistry | None = None,
    env: Mapping[str, str] | None = None,
    client_override: Any | None = None,
    client_factory: Callable[[str], Any] | None = None,
    sub_cap_bucket: str | None = None,
    threshold: float = 0.5,
    cards_dir: pathlib.Path | None = None,
) -> GroundingPrecheckResult:
    """Advisory Gemini Decision 1 pre-check on F2P tests vs instruction text.

    Off when `GEMINI_DECISION_MODEL_ID` is unset. Safety-block 400 or any error skips cleanly.
    """
    src_env = os.environ if env is None else env
    model_id = str(src_env.get("GEMINI_DECISION_MODEL_ID", "")).strip()
    if not model_id:
        return GroundingPrecheckResult(ran=False, skipped_reason="disabled_unset")

    api_key = str(src_env.get("GEMINI_API_KEY", "")).strip()
    if client_override is None and not api_key:
        return GroundingPrecheckResult(
            ran=False,
            model=model_id,
            skipped_reason="missing_gemini_api_key",
        )

    broker = ContextBroker.build(
        "grounding_check",
        {"instruction": instruction, "tests": test_source},
        cards_dir=cards_dir,
    )
    all_tests = extract_test_bodies_by_name(broker["tests"])
    if fail_to_pass:
        f2p_set = {str(n).split("::")[-1].strip() for n in fail_to_pass if str(n).strip()}
        selected_tests = [(name, body) for name, body in all_tests if name in f2p_set] or all_tests
    else:
        selected_tests = all_tests
    selected_tests = selected_tests[:MAX_DECISION_QUESTIONS]
    if not selected_tests:
        return GroundingPrecheckResult(
            ran=False,
            model=model_id,
            artifacts_shown=broker.artifacts_shown,
            blindness_check=broker.blindness_check,
            skipped_reason="no_tests_extracted",
        )

    bodies_block = "\n\n".join(body for _, body in selected_tests)
    shared_input = f"## Instruction\n{broker['instruction']}\n\n## F2P Tests\n```python\n{bodies_block}\n```"

    used_keys: set[str] = set()
    key_to_name: list[tuple[str, str]] = []
    questions: dict[str, dict[str, str]] = {}
    for orig_name, _ in selected_tests:
        q_key = sanitize_question_key(orig_name, used_keys)
        key_to_name.append((q_key, orig_name))
        questions[q_key] = {
            "type": "noul",
            "instructions": (
                f"For test `{orig_name}`: Does the instruction explicitly state the behaviour "
                "this test asserts? Answer only from the instruction text."
            ),
        }

    est_in_toks = estimate_tokens(shared_input) + sum(
        estimate_tokens(q["instructions"]) for q in questions.values()
    )
    est_cost = estimate_decision_cost_usd(est_in_toks)
    reserved = False
    if registry is not None:
        ok_res, hop_st, hop_reason = registry.reserve_call(
            "gemini",
            est_cost,
            sub_cap_bucket=sub_cap_bucket,
            allow_wait_rate_limit=True,
        )
        if not ok_res:
            return GroundingPrecheckResult(
                ran=False,
                model=model_id,
                artifacts_shown=broker.artifacts_shown,
                blindness_check=broker.blindness_check,
                skipped_reason=f"{hop_st}:{hop_reason}",
            )
        reserved = True

    t0 = time.monotonic()
    try:
        client = (
            client_override
            if client_override is not None
            else (client_factory(api_key) if client_factory is not None else _default_decision_client(api_key))
        )
        resp = client.decisions.create(
            model=model_id,
            input=shared_input,
            questions=questions,
        )
    except Exception as exc:
        if reserved and registry is not None:
            registry.reconcile_call("gemini", est_cost, 0.0, sub_cap_bucket=sub_cap_bucket)
        reason = "safety_blocked" if is_decision_safety_block(exc) else f"error:{type(exc).__name__}"
        return GroundingPrecheckResult(
            ran=False,
            model=model_id,
            latency_ms=max(1, int((time.monotonic() - t0) * 1000)),
            artifacts_shown=broker.artifacts_shown,
            blindness_check=broker.blindness_check,
            skipped_reason=reason,
            error=f"{type(exc).__name__}: {str(exc)[:200]}",
        )

    latency_ms = max(1, int((time.monotonic() - t0) * 1000))
    answers = resp.get("answers") if isinstance(resp, Mapping) else getattr(resp, "answers", None)
    prompt_fb = (
        resp.get("prompt_feedback") if isinstance(resp, Mapping) else getattr(resp, "prompt_feedback", None)
    )
    block_reason = (
        prompt_fb.get("block_reason")
        if isinstance(prompt_fb, Mapping)
        else getattr(prompt_fb, "block_reason", None)
    )
    if block_reason and not answers:
        if reserved and registry is not None:
            registry.reconcile_call("gemini", est_cost, 0.0, sub_cap_bucket=sub_cap_bucket)
        return GroundingPrecheckResult(
            ran=False,
            model=model_id,
            latency_ms=latency_ms,
            artifacts_shown=broker.artifacts_shown,
            blindness_check=broker.blindness_check,
            skipped_reason=f"safety_blocked:{block_reason}",
        )

    usage = resp.get("usage") if isinstance(resp, Mapping) else getattr(resp, "usage", None)
    in_toks = _extract_usage_input_tokens(usage, est_in_toks)
    actual_cost = estimate_decision_cost_usd(in_toks)
    if reserved and registry is not None:
        registry.reconcile_call("gemini", est_cost, actual_cost, sub_cap_bucket=sub_cap_bucket)

    per_test: dict[str, float] = {}
    flagged: list[str] = []
    ans_map = answers if isinstance(answers, Mapping) else {}
    for q_key, orig_name in key_to_name:
        prob = _extract_noul_prob(ans_map.get(q_key))
        if prob is None:
            continue
        rounded = round(prob, 6)
        per_test[orig_name] = rounded
        if rounded < threshold:
            flagged.append(orig_name)

    return GroundingPrecheckResult(
        ran=True,
        provider="gemini",
        model=model_id,
        per_test=per_test,
        flagged=sorted(set(flagged)),
        input_tokens=in_toks,
        cost_usd=actual_cost,
        latency_ms=latency_ms,
        artifacts_shown=broker.artifacts_shown,
        blindness_check=broker.blindness_check,
    )
