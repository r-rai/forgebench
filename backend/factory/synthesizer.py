"""Blind Dual-Head Contract Synthesis and MiniMax Candidate Agent Evaluator."""

from __future__ import annotations

import ast
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
import json
import os
import pathlib
import re
import shutil
import subprocess
import tempfile
import time
from typing import Iterable

from backend.app.schemas import EvalRunResponse, TaskPackageDetail, VariationDimension

from .blueprints import BLUEPRINTS, FeatureContract, TaskBlueprint
from .cartographer import BASE_COMMIT, DIMENSION_MODULES, ClickCartographer, UpstreamCheckResult
from .governance.access import ContextBroker, check_write_scope
from .profile import RepoProfile, load_profile
from .providers import (
    MiniMaxQuotaExhaustedError,
    MiniMaxRetryClient,
    ProviderRegistry,
    call_with_minimax_retry,
    extract_cached_tokens,
    is_minimax_quota_exhausted,
    make_client,
    resolve_env_provider,
    resolve_role_provider_and_model,
)
from .tasktypes import get_task_type_spec
from .tasktypes.blackbox_gate import check_blackbox_tests, collect_public_package_exports
from .tasktypes.leak_gate import check_leak_gate
from .tasktypes.templates import validate_instruction_template
from .verifier import WorktreeVerifier


def _fb_structure_source() -> str:
    return (
        pathlib.Path(__file__).resolve().parent / "templates" / "fb_structure.py"
    ).read_text(encoding="utf-8")


DIMENSION_FAMILIES: dict[VariationDimension, str] = {
    "constraints": (
        "Command/parameter validation constraints, option/argument relationship rules, "
        "value/source predicates, and Context/Command parsing hooks in click."
    ),
    "param_types": (
        "Custom ParamType subclasses, value conversion/normalization, metavar formatting, "
        "validation error reporting via self.fail(), and shell completion helpers."
    ),
    "formatting": (
        "HelpFormatter output primitives, option/command help layout customization, "
        "section/wrapping/alignment helpers, and Option/Command formatting metadata."
    ),
    "lifecycle": (
        "Command invocation lifecycle, context/callback setup/teardown hooks, "
        "exception/exit interception, or pre/post execution state management."
    ),
    "testing": (
        "CliRunner invocation utilities, Result inspection/assertion helpers, "
        "environment/stream capture, or structured invocation recording helpers."
    ),
}

GRADING_RULES_FOOTER = (
    "## Grading Rules\n"
    "- Implement the feature in `src/click/` only. Do not add, modify, or delete anything "
    "under `tests/`, any `conftest.py`, or packaging/pytest configuration "
    "(`pyproject.toml`, `setup.cfg`, `tox.ini`, `pytest.ini`), and do not add new top-level "
    "modules under `src/`. The grader checksums these files and scores `0.0` on any change.\n"
    "- The full existing `click` test suite must still pass."
)

_GRADING_SECTION_RE = re.compile(r"^##[ \t]+grading rules[ \t]*$.*?(?=^##[ \t]|\Z)", re.IGNORECASE | re.MULTILINE | re.DOTALL)


def _grading_rules_footer(
    profile: RepoProfile | None = None,
    task_type: str = "feature",
) -> str:
    verb = "Fix the bug" if task_type == "bugfix" else "Implement the feature"
    if profile is None or (profile.package == "click" and profile.src_root == "src"):
        if task_type == "feature":
            return GRADING_RULES_FOOTER
        return GRADING_RULES_FOOTER.replace("Implement the feature", verb, 1)
    pkg_dir = f"{profile.src_root.rstrip('/')}/{profile.package}/"
    tests_dir = f"{profile.tests_root.rstrip('/')}/"
    src_dir = f"{profile.src_root.rstrip('/')}/"
    return (
        "## Grading Rules\n"
        f"- {verb} in `{pkg_dir}` only. Do not add, modify, or delete anything "
        f"under `{tests_dir}`, any `conftest.py`, or packaging/pytest configuration "
        "(`pyproject.toml`, `setup.cfg`, `tox.ini`, `pytest.ini`), and do not add new top-level "
        f"modules under `{src_dir}`. The grader checksums these files and scores `0.0` on any change.\n"
        f"- The full existing `{profile.package}` test suite must still pass."
    )


def normalize_grading_rules(
    instruction_md: str,
    profile: RepoProfile | None = None,
    task_type: str = "feature",
) -> str:
    """Make every task end with the standard `## Grading Rules` footer.

    The footer tells the solver that tests/ and config are checksummed and that the full suite
    must pass, so it must be present verbatim, never paraphrased by the proposer. Any rules the
    proposer wrote in its own Grading Rules section are kept below it (they can carry contract
    detail), as plain bullets. Idempotent.
    """
    footer_base = _grading_rules_footer(profile, task_type=task_type)
    extra: list[str] = []
    std_lines = {ln.strip() for ln in footer_base.splitlines()}
    for m in _GRADING_SECTION_RE.finditer(instruction_md):
        for ln in m.group(0).splitlines()[1:]:
            text = ln.strip()
            if not text or text in std_lines:
                continue
            extra.append(text if text.startswith(("- ", "* ")) else f"- {text}")
    body = _GRADING_SECTION_RE.sub("", instruction_md).rstrip()
    footer = footer_base + ("\n" + "\n".join(extra) if extra else "")
    return f"{body}\n\n{footer}"


_LEAK_SUBSTRINGS = (
    "feature.patch",
    "/solution/",
    "<<<<<<< search",
    ">>>>>>> replace",
    "diff --git",
    "def test_",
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
_WORD_STOPWORDS = frozenset(
    {
        "feature",
        "public",
        "api",
        "contract",
        "grading",
        "rules",
        "implement",
        "existing",
        "behavior",
        "must",
        "when",
        "with",
        "that",
        "this",
        "from",
        "into",
        "only",
        "under",
        "raise",
        "return",
        "default",
        "none",
        "true",
        "false",
    }
)


@dataclass
class ProposalResult:
    contract: FeatureContract | None
    dimension: VariationDimension
    passed: bool
    rejection_reason: str | None
    attempts: list[dict] = field(default_factory=list)
    model_used: str = ""
    prompt_tokens: int = 0
    completion_tokens: int = 0
    reasoning_tokens: int = 0
    cached_tokens: int = 0
    cost_usd: float = 0.0
    latency_ms: int = 0
    retries: int = 0
    quota_exhausted: bool = False


REVIEW_SCHEMA_VERSION = "forgebench.review/v1"
_REVIEW_REASON_CODES: dict[str, frozenset[str]] = {
    "accept": frozenset({"meets_bar", "accept_with_edits"}),
    "reject": frozenset(
        {
            "underspecified",
            "too_easy",
            "too_hard_format_only",
            "duplicate_behavior",
            "leaks_solution",
            "flaky_or_brittle_tests",
            "upstream_contaminated",
            "other",
        }
    ),
}


def load_review_feedback(path: pathlib.Path) -> list[dict]:
    """Load and validate a `forgebench.review/v1` export, returning rejected-item feedback."""
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict) or raw.get("schema") != REVIEW_SCHEMA_VERSION:
        raise ValueError(
            f"Unsupported review schema in {path}: expected {REVIEW_SCHEMA_VERSION!r}."
        )
    decisions = raw.get("decisions")
    if not isinstance(decisions, list):
        raise ValueError(f"Invalid review file {path}: 'decisions' must be a list.")

    feedback: list[dict] = []
    for idx, item in enumerate(decisions):
        if not isinstance(item, dict):
            raise ValueError(f"Invalid decision entry at index {idx} in {path}.")
        dec = item.get("decision")
        code = item.get("reasonCode")
        if dec not in _REVIEW_REASON_CODES:
            raise ValueError(f"Unknown decision {dec!r} at index {idx} in {path}.")
        if code not in _REVIEW_REASON_CODES[dec]:
            raise ValueError(
                f"Invalid reasonCode {code!r} for decision {dec!r} at index {idx} in {path}."
            )
        if dec == "reject":
            feedback.append(
                {
                    "slug": str(item.get("slug") or ""),
                    "reason": f"human review [{code}]"
                    + (f": {str(item.get('note') or '').strip()}" if str(item.get("note") or "").strip() else ""),
                    "source": "human_review",
                }
            )
    return feedback


class NoRecordedEvalError(RuntimeError):
    """Raised when no live MiniMax eval is possible and no real recorded eval exists."""


@dataclass(frozen=True)
class SearchReplaceEdit:
    path: str
    search: str
    replace: str


@dataclass
class SynthesisResult:
    contract: FeatureContract
    blueprint: TaskBlueprint
    feature_patch: str
    test_feature_py: str
    fail_to_pass: list[str]
    upstream_check: UpstreamCheckResult
    novelty_score: float
    model_used: str
    fallback_used: bool
    latency_ms: int
    repair_attempts: int = 0
    note: str = ""
    accepted: bool = False
    head_a_applied: bool = False
    head_b_valid: bool = False
    rejection_reason: str | None = None
    live_rounds: list[dict] = field(default_factory=list)
    total_prompt_tokens: int = 0
    total_completion_tokens: int = 0
    total_reasoning_tokens: int = 0
    total_cached_tokens: int = 0
    estimated_cost_usd: float = 0.0
    retries: int = 0
    quota_exhausted: bool = False


def _timeout_seconds() -> float:
    raw = os.environ.get("EXTERNAL_TIMEOUT_MS", "10000")
    try:
        ms = max(1000, int(raw))
    except ValueError:
        ms = 10000
    return ms / 1000.0


# Reasoning levels MiniMax-M3.1-Flash accepts; "none" is rejected (API error 2013, adaptive thinking).
REASONING_EFFORTS = ("minimal", "low", "medium", "high", "xhigh", "max")
# Output ceiling per level: reasoning tokens count as output, so higher effort needs more room.
# 3200 left `content` empty at "low" (finish_reason=length). Ceilings are billed only when used.
_EFFORT_MAX_TOKENS = {
    "minimal": 8000,
    "low": 8000,
    "medium": 16000,
    "high": 32000,
    "xhigh": 64000,
    "max": 64000,
}


def _eval_reasoning_effort(value: str | None = None) -> str:
    effort = (value or os.environ.get("MINIMAX_REASONING_EFFORT", "low")).strip().lower()
    return effort if effort in REASONING_EFFORTS else "low"


def _eval_max_tokens(effort: str = "low") -> int:
    raw = os.environ.get("MINIMAX_EVAL_MAX_TOKENS", "").strip()
    if raw:
        try:
            return max(1024, int(raw))
        except ValueError:
            pass
    return _EFFORT_MAX_TOKENS.get(effort, 8000)


def _synth_reasoning_effort(value: str | None = None) -> str:
    effort = (value or os.environ.get("MINIMAX_SYNTH_REASONING_EFFORT", "medium")).strip().lower()
    return effort if effort in REASONING_EFFORTS else "medium"


def _synth_max_tokens(effort: str = "medium") -> int:
    raw = os.environ.get("MINIMAX_SYNTH_MAX_TOKENS", "").strip()
    if raw:
        try:
            return max(8000, int(raw))
        except ValueError:
            pass
    return max(8000, _EFFORT_MAX_TOKENS.get(effort, 16000))


def _synth_context_chars() -> int:
    try:
        return max(1000, int(os.environ.get("MINIMAX_SYNTH_CONTEXT_CHARS", "2000000")))
    except ValueError:
        return 2_000_000


def _cli_synth_timeout_seconds() -> float:
    raw = os.environ.get("MINIMAX_SYNTH_TIMEOUT_SEC", "").strip()
    if raw:
        try:
            return max(10.0, float(raw))
        except ValueError:
            pass
    return 240.0


# Format-only instruction for the candidate eval (same for every reasoning level). Added after
# run 1 (old prompt): 0/20, mostly because replies mixed `git diff` with apply_patch syntax
# (`*** Update File:` + bare `@@`), which `git apply` cannot parse.
_DIFF_FORMAT_RULES = (
    "Patch format rules (a patch that does not apply scores 0):\n"
    "- Use ONLY standard unified diff: for each file `diff --git a/<path> b/<path>`, "
    "`--- a/<path>`, `+++ b/<path>`.\n"
    "- Every hunk header must be numeric: `@@ -<start>,<count> +<start>,<count> @@`. "
    "Never write a bare `@@`.\n"
    "- Do NOT use apply_patch syntax: no `*** Begin Patch`, `*** Update File:`, `*** End Patch`.\n"
    "- Context and `-` lines must match the original source exactly. The excerpts are "
    "prefixed `N: ` with line numbers; do NOT copy that prefix into the patch, only use N "
    "for hunk start lines.\n"
    "- Include 3 unchanged context lines around each change."
)


def _eval_context_chars() -> int:
    """Source context budget for the candidate eval. Default: whole target files (line-numbered).

    The old 9000-char excerpts showed only ~70-220 lines per file, so candidates edited code
    they never saw and patches failed on context mismatch (run 2). Set to 9000 for the old mode.
    """
    try:
        return max(1000, int(os.environ.get("MINIMAX_EVAL_CONTEXT_CHARS", "2000000")))
    except ValueError:
        return 2_000_000


def _classify_eval_outcome(res) -> tuple[str, str | None]:
    """(outcome, first apply error line) for a scored WorktreeEvalResult."""
    if not getattr(res, "patch_applied", True):
        err = next((ln.strip() for ln in (res.stderr or "").splitlines() if ln.strip()), None)
        return "patch did not apply", err
    if res.reward >= 1.0:
        return "solved", None
    if not res.p2p_ok:
        return "applied; existing tests broke", None
    if res.reward > 0:
        return "applied; partial", None
    return "applied; new tests failed", None


def _read_price_env(name: str, default: float) -> float:
    try:
        return float(os.environ.get(name, default))
    except ValueError:
        return default


def _minimax_model_rates(model: str = "") -> tuple[float, float, float]:
    """Return (input_per_mtok, output_per_mtok, cached_read_per_mtok) for a MiniMax model."""
    model_l = model.lower()
    if "flash" in model_l:
        return (
            _read_price_env("MINIMAX_PRICE_INPUT_PER_MTOK", 0.15),
            _read_price_env("MINIMAX_PRICE_OUTPUT_PER_MTOK", 0.60),
            _read_price_env("MINIMAX_PRICE_CACHED_INPUT_PER_MTOK", 0.0),
        )
    if "m4" in model_l:
        return (
            _read_price_env("MINIMAX_M4_PRICE_INPUT_PER_MTOK", 0.80),
            _read_price_env("MINIMAX_M4_PRICE_OUTPUT_PER_MTOK", 3.10),
            _read_price_env("MINIMAX_M4_PRICE_CACHED_INPUT_PER_MTOK", 0.05),
        )
    if model_l:
        return (
            _read_price_env("MINIMAX_SYNTH_PRICE_INPUT_PER_MTOK", 0.30),
            _read_price_env("MINIMAX_SYNTH_PRICE_OUTPUT_PER_MTOK", 1.20),
            _read_price_env("MINIMAX_SYNTH_PRICE_CACHED_INPUT_PER_MTOK", 0.03),
        )
    return (
        _read_price_env("MINIMAX_PRICE_INPUT_PER_MTOK", 0.15),
        _read_price_env("MINIMAX_PRICE_OUTPUT_PER_MTOK", 0.60),
        _read_price_env("MINIMAX_PRICE_CACHED_INPUT_PER_MTOK", 0.0),
    )


def _infer_provider_for_model(model: str, *, role: str = "head0") -> str:
    m = (model or "").strip().lower()
    if "minimax" in m or m in {"m3", "m4", "m2.5", "m3.1-flash"}:
        return "minimax"
    if "claude" in m:
        return "anthropic"
    if "gemini" in m:
        return "gemini"
    if any(tok in m for tok in ("llama", "groq", "mixtral", "qwen")):
        return "groq"
    if m.startswith(("gpt-", "o1", "o3", "o4")) or "chatgpt" in m:
        return "openai"
    env_prov = resolve_env_provider(role)
    if env_prov in {"openai", "anthropic", "gemini", "groq", "minimax"}:
        return env_prov
    return "minimax"


def _missing_client_reason(role: str = "head0") -> str:
    prov = resolve_env_provider(role) or "minimax"
    if prov == "minimax":
        return "MINIMAX_API_KEY not set"
    return f"{prov.upper()} provider not configured (missing API key/model)"


def estimate_cost_usd(
    prompt_tokens: int,
    completion_tokens: int,
    model: str = "",
    cached_tokens: int = 0,
    provider: str | None = None,
) -> float:
    """List-price estimate; completion_tokens includes reasoning tokens (billed as output)."""
    prov = provider or _infer_provider_for_model(model, role="eval")
    if prov != "minimax":
        return ProviderRegistry().estimate_provider_cost(
            prov, prompt_tokens, completion_tokens, model=model, cached_tokens=cached_tokens
        )
    per_in, per_out, per_cache = _minimax_model_rates(model)
    cached_in = max(0, min(int(cached_tokens or 0), int(prompt_tokens or 0)))
    uncached_in = max(0, int(prompt_tokens or 0) - cached_in)
    return round((uncached_in * per_in + cached_in * per_cache + completion_tokens * per_out) / 1_000_000, 6)


def estimate_synth_cost_usd(
    prompt_tokens: int,
    completion_tokens: int,
    model: str = "",
    cached_tokens: int = 0,
    provider: str | None = None,
) -> float:
    """Cost estimate for synthesis models (M4 $0.80/$3.10/$0.05, M3 $0.30/$1.20, Flash $0.15/$0.60, or BYOM)."""
    env_prov = resolve_env_provider("head0")
    if not model and env_prov and env_prov != "minimax":
        prov, eff_model = resolve_role_provider_and_model("head0")
        return ProviderRegistry().estimate_provider_cost(
            prov, prompt_tokens, completion_tokens, model=eff_model, cached_tokens=cached_tokens
        )
    eff_model = model or os.environ.get("MINIMAX_SYNTH_MODEL", "MiniMax-M3")
    prov = provider or _infer_provider_for_model(eff_model, role="head0")
    if prov != "minimax":
        return ProviderRegistry().estimate_provider_cost(
            prov, prompt_tokens, completion_tokens, model=eff_model, cached_tokens=cached_tokens
        )
    per_in, per_out, per_cache = _minimax_model_rates(eff_model)
    cached_in = max(0, min(int(cached_tokens or 0), int(prompt_tokens or 0)))
    uncached_in = max(0, int(prompt_tokens or 0) - cached_in)
    return round((uncached_in * per_in + cached_in * per_cache + completion_tokens * per_out) / 1_000_000, 6)


def _strip_think_tags(text: str) -> str:
    cleaned = re.sub(r"<(?:mm:)?think>.*?</(?:mm:)?think>", "", text, flags=re.DOTALL)
    cleaned = re.sub(r"^.*?</(?:mm:)?think>", "", cleaned, flags=re.DOTALL)
    return cleaned.replace("\r\n", "\n").replace("\r", "\n")


_FILE_HEADER_RE = re.compile(
    r"^\s*(?:#{1,4}\s*)?(?:FILE|File|file)\s*:\s*`?([^\s`]+)`?\s*$"
)
_SEARCH_START_RE = re.compile(r"^<{5,}\s*SEARCH\s*$")
_SEP_RE = re.compile(r"^={5,}\s*$")
_REPLACE_END_RE = re.compile(r"^>{5,}\s*REPLACE\s*$")
_FENCE_RE = re.compile(r"^\s*```")


def parse_search_replace_blocks(raw: str) -> tuple[list[SearchReplaceEdit], str | None]:
    """Parse `FILE: <path>` + `<<<<<<< SEARCH / ======= / >>>>>>> REPLACE` edit blocks."""
    cleaned = _strip_think_tags(raw)
    edits: list[SearchReplaceEdit] = []
    current_file: str | None = None
    state = "idle"
    search_lines: list[str] = []
    replace_lines: list[str] = []

    for line in cleaned.split("\n"):
        if state == "idle":
            if _FENCE_RE.match(line):
                continue
            header_m = _FILE_HEADER_RE.match(line)
            if header_m:
                rel = header_m.group(1).strip().strip("\"'")
                for prefix in ("a/", "b/", "./"):
                    if rel.startswith(prefix):
                        rel = rel[len(prefix):]
                current_file = rel
                continue
            if _SEARCH_START_RE.match(line):
                if current_file is None:
                    return [], "Found '<<<<<<< SEARCH' without a preceding 'FILE: <path>' header."
                state = "search"
                search_lines = []
                replace_lines = []
        elif state == "search":
            if _SEP_RE.match(line):
                state = "replace"
            elif _SEARCH_START_RE.match(line):
                return [], f"Unexpected '<<<<<<< SEARCH' inside open SEARCH block for {current_file}."
            else:
                search_lines.append(line)
        elif state == "replace":
            if _REPLACE_END_RE.match(line):
                assert current_file is not None
                edits.append(
                    SearchReplaceEdit(
                        path=current_file,
                        search="\n".join(search_lines),
                        replace="\n".join(replace_lines),
                    )
                )
                state = "idle"
                search_lines = []
                replace_lines = []
            else:
                replace_lines.append(line)

    if state != "idle":
        return (
            [],
            f"Unterminated edit block for {current_file or '<unknown>'} "
            "(missing '=======' or '>>>>>>> REPLACE').",
        )
    if not edits:
        return (
            [],
            "No search/replace edit blocks found. Emit 'FILE: <path>' followed by "
            "<<<<<<< SEARCH / ======= / >>>>>>> REPLACE blocks.",
        )
    return edits, None


def _strip_code_fence(text: str, lang_hint: str = "") -> str:
    cleaned = _strip_think_tags(text)
    pattern = rf"```(?:{lang_hint}|diff|patch|python)?\s*\n(.*?)```"
    m = re.search(pattern, cleaned, re.DOTALL | re.IGNORECASE)
    body = m.group(1) if m else cleaned
    # Models sometimes wrap a git diff in apply_patch envelope lines, which corrupt `git apply`.
    body = re.sub(r"^\*\*\* (?:Begin|End) Patch[ \t]*\r?\n?", "", body, flags=re.MULTILINE)
    return body.strip("\r\n") + "\n"


def _extract_test_nodes(test_source: str) -> list[str]:
    try:
        tree = ast.parse(test_source)
    except SyntaxError:
        return []
    return [
        f"tests/test_feature.py::{node.name}"
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name.startswith("test_")
    ]


def _word_jaccard(
    text_a: str, text_b: str, extra_stopwords: Iterable[str] = ()
) -> float:
    stopwords = _WORD_STOPWORDS | {w.lower() for w in extra_stopwords if w}

    def _tokens(src: str) -> set[str]:
        return {
            w
            for w in re.findall(r"[a-z0-9_]{3,}", src.lower())
            if w not in stopwords
        }

    a = _tokens(text_a)
    b = _tokens(text_b)
    if not a and not b:
        return 0.0
    union = a | b
    return len(a & b) / len(union) if union else 0.0


def _extract_json_object(raw: str) -> tuple[dict | None, str | None]:
    cleaned = _strip_think_tags(raw).strip()
    fence = re.search(r"```(?:json)?\s*\n(.*?)```", cleaned, re.DOTALL | re.IGNORECASE)
    body = fence.group(1).strip() if fence else cleaned
    for candidate in (body,):
        try:
            obj = json.loads(candidate)
            if isinstance(obj, dict):
                return obj, None
            return None, f"Expected a JSON object, got {type(obj).__name__}."
        except json.JSONDecodeError:
            pass
    start = body.find("{")
    end = body.rfind("}")
    if start != -1 and end > start:
        try:
            obj = json.loads(body[start : end + 1])
            if isinstance(obj, dict):
                return obj, None
        except json.JSONDecodeError as exc:
            return None, f"Invalid JSON: {exc}"
    return None, "Response did not contain a valid JSON object."


_SLUG_RE = re.compile(r"^click-[a-z0-9]+(?:-[a-z0-9]+){0,7}$")
_IDENT_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]*$")


def validate_proposed_contract(
    contract: FeatureContract,
    target_dimension: VariationDimension,
    cartographer: ClickCartographer,
    existing_contracts: list[FeatureContract],
    profile: RepoProfile | None = None,
) -> tuple[bool, list[str], FeatureContract]:
    """Enforce Step 1 Head 0 contract gates, branching by task_type per §8.3."""
    prof = profile or getattr(cartographer, "profile", None) or load_profile("click")
    pkg_prefix = f"{prof.src_root.rstrip('/')}/{prof.package}/"
    tests_prefix = f"{prof.tests_root.rstrip('/')}/"
    slug_re = re.compile(rf"^{re.escape(prof.package)}-[a-z0-9]+(?:-[a-z0-9]+){{0,7}}$")
    errors: list[str] = []
    task_type = getattr(contract, "task_type", "feature") or "feature"
    instr_style = getattr(contract, "instruction_style", "technical") or "technical"

    if contract.dimension != target_dimension:
        errors.append(
            f"dimension must be {target_dimension!r}, got {contract.dimension!r}."
        )

    slug = contract.slug.strip()
    if not (6 <= len(slug) <= 64 and slug_re.match(slug)):
        errors.append(
            f"slug {slug!r} must be 6-64 chars lowercase kebab-case starting with '{prof.package}-'."
        )

    if not (1 <= len(contract.target_modules) <= 3):
        errors.append(
            f"target_modules must have 1 to 3 entries, got {len(contract.target_modules)}."
        )
    else:
        for mod in contract.target_modules:
            pure = pathlib.PurePosixPath(mod)
            if (
                not mod.startswith(pkg_prefix)
                or not mod.endswith(".py")
                or pure.is_absolute()
                or ".." in pure.parts
                or mod.startswith(tests_prefix)
            ):
                errors.append(f"target_modules entry {mod!r} must be an existing {pkg_prefix}*.py file.")
            elif cartographer._read_repo_file(mod, ref=cartographer.base_commit) is None:
                errors.append(f"target_modules entry {mod!r} does not exist at base commit.")

    if task_type == "feature":
        if not contract.proposed_symbols:
            errors.append("proposed_symbols must list at least 1 new public Python identifier.")
        else:
            for sym in contract.proposed_symbols:
                if not _IDENT_RE.match(sym) or sym.startswith("_"):
                    errors.append(
                        f"proposed_symbols entry {sym!r} must be a plain public Python identifier (no dots or leading underscore)."
                    )
    elif task_type == "refactor":
        if not getattr(contract, "interface", None):
            errors.append("refactor contract must populate 'interface' naming the helper with signature and location.")
        if not contract.proposed_symbols:
            errors.append("refactor proposed_symbols must list the extracted helper function name.")
        for sym in contract.proposed_symbols:
            if not _IDENT_RE.match(sym) or sym.startswith("_"):
                errors.append(f"refactor helper symbol {sym!r} must be a public Python identifier (no dots or leading underscore).")

    spec = get_task_type_spec(task_type)
    if not errors and spec.check_upstream_symbols and contract.proposed_symbols:
        for ref_name in (cartographer.base_commit, prof.default_branch):
            up = cartographer.check_upstream_non_existence(
                contract.target_modules, contract.proposed_symbols, ref=ref_name
            )
            if up.checkedRef != ref_name or up.checkedSha is None:
                errors.append(f"upstream non-existence not verifiable on {ref_name}: {up.details}")
                break
            if not up.passed:
                errors.append(
                    f"upstream symbol collision on {ref_name}: {', '.join(up.collidingSymbols)}"
                )
                break

    existing_slugs = {c.slug.lower() for c in existing_contracts}
    existing_ids = {c.task_id.lower() for c in existing_contracts}
    existing_syms = {s.lower() for c in existing_contracts for s in c.proposed_symbols}

    if slug.lower() in existing_slugs:
        errors.append(f"slug {slug!r} duplicates an existing contract.")
    if contract.task_id.strip().lower() in existing_ids:
        errors.append(f"task_id {contract.task_id!r} duplicates an existing contract.")

    if task_type != "bugfix":
        sym_overlap = [s for s in contract.proposed_symbols if s.lower() in existing_syms]
        if sym_overlap:
            errors.append(
                f"proposed_symbols overlap existing contracts: {', '.join(sym_overlap)}"
            )

    instr = contract.instruction_md.strip()
    max_instr_len = 9000 if instr_style == "business" else 6500
    if not (350 <= len(instr) <= max_instr_len):
        errors.append(
            f"instruction_md length {len(instr)} must be between 350 and {max_instr_len} characters."
        )
    if task_type == "feature":
        if not contract.public_api_contract:
            errors.append("public_api_contract must have at least 1 entry.")
        if not contract.error_contracts:
            errors.append("error_contracts must have at least 1 entry.")
        for sym in contract.proposed_symbols:
            if sym not in instr:
                errors.append(f"instruction_md must explicitly name proposed symbol {sym!r}.")

    tpl_res = validate_instruction_template(
        instr, task_type=task_type, instruction_style=instr_style
    )
    if not tpl_res.passed:
        errors.extend(tpl_res.errors)

    leak_res = check_leak_gate(instr, task_type=task_type, interface=getattr(contract, "interface", ()))
    if not leak_res.passed:
        errors.extend(leak_res.violations)

    for prev in existing_contracts:
        sim = _word_jaccard(instr, prev.instruction_md, extra_stopwords=(prof.package,))
        if sim >= 0.45:
            errors.append(
                f"instruction_md too similar (Jaccard {sim:.2f} >= 0.45) to {prev.slug!r}."
            )
            break

    normalized_instr = normalize_grading_rules(
        instr, profile=prof, task_type=getattr(contract, "task_type", "feature")
    )

    normalized = contract.model_copy(
        update={
            "slug": slug,
            "task_id": slug if slug.lower() not in existing_ids else contract.task_id,
            "instruction_md": normalized_instr,
        }
    )
    return len(errors) == 0, errors, normalized


def _repo_slug_from_url(repo_url: str) -> str:
    parts = repo_url.rstrip("/").removesuffix(".git").split("/")
    return f"{parts[-2]}/{parts[-1]}" if len(parts) >= 2 else repo_url


class BlindDualHeadSynthesizer:
    """Synthesizes decoupled solution patches (Head A) & F2P test suites (Head B) via MiniMax."""

    def __init__(
        self,
        cartographer: ClickCartographer | None = None,
        verifier: WorktreeVerifier | None = None,
        timeout_seconds: float | None = None,
        repo_name: str | None = None,
        release_label: str | None = None,
        profile: RepoProfile | None = None,
    ) -> None:
        self.profile = (
            profile
            or getattr(cartographer, "profile", None)
            or getattr(verifier, "profile", None)
            or load_profile("click")
        )
        self.cartographer = cartographer or ClickCartographer(profile=self.profile)
        self.verifier = verifier or WorktreeVerifier(profile=self.profile)
        self.timeout_seconds = timeout_seconds
        self.repo_name = repo_name or _repo_slug_from_url(self.profile.repo_url)
        self.release_label = release_label or self.profile.release_tag

    def _build_client(self, role: str = "head0"):
        timeout = self.timeout_seconds if self.timeout_seconds is not None else _timeout_seconds()
        return make_client(role, timeout_sec=timeout)

    def _create_completion(self, client, model: str, **kwargs):
        """Invoke completions.create, applying MiniMax 529/5xx backoff if client is unwrapped."""
        if isinstance(client, MiniMaxRetryClient) or _infer_provider_for_model(model) != "minimax":
            return client.chat.completions.create(model=model, **kwargs)
        resp, retries = call_with_minimax_retry(
            lambda: client.chat.completions.create(model=model, **kwargs)
        )
        try:
            setattr(resp, "_minimax_retries", retries)
        except Exception:
            pass
        return resp

    def _read_module_excerpts(
        self,
        modules: list[str],
        max_chars: int = 9000,
        hint_text: str = "",
        base_patch: str | None = None,
    ) -> str:
        if base_patch and base_patch.strip():
            wt_dir = self.verifier._create_worktree(prefix="forgebench-wt-excerpts-", base_patch=base_patch)
            try:
                srcs = [
                    (rel, (wt_dir / rel).read_text(encoding="utf-8") if (wt_dir / rel).is_file() else "")
                    for rel in modules
                ]
            finally:
                self.verifier._cleanup_worktree(wt_dir)
        else:
            srcs = [(rel, self.cartographer._read_repo_file(rel) or "") for rel in modules]
        # Allocate smallest files first so large files receive leftover budget while preserving module order
        remaining = max_chars
        budgets: dict[str, int] = {}
        ordered_by_size = sorted(srcs, key=lambda pair: len(pair[1]))
        for idx_s, (rel, src) in enumerate(ordered_by_size):
            rem_cnt = max(len(ordered_by_size) - idx_s, 1)
            share = remaining // rem_cnt
            alloc = min(len(src), share) if len(src) <= share else share
            budgets[rel] = max(alloc, 200)
            remaining = max(0, remaining - alloc)

        chunks: list[str] = []
        hint_idents = set(re.findall(r"[A-Za-z_][A-Za-z0-9_]+", hint_text))

        qualified_pairs = {
            tuple(pair.split(".", 1))
            for pair in re.findall(r"\b([A-Z][A-Za-z0-9_]*\.[a-z_][A-Za-z0-9_]*)\b", hint_text)
        }

        for rel, src in srcs:
            budget = budgets[rel]
            lines = src.splitlines()
            if len(src) <= budget:
                numbered = "\n".join(f"{i}: {ln}" for i, ln in enumerate(lines, 1))
                chunks.append(f"### {rel}\n```python\n{numbered}\n```")
                continue

            qualified_ranges: list[tuple[int, int]] = []
            method_ranges: list[tuple[int, int]] = []
            init_ranges: list[tuple[int, int]] = []
            class_ranges: list[tuple[int, int]] = []
            try:
                tree = ast.parse(src)
                for node in ast.walk(tree):
                    if isinstance(node, ast.ClassDef):
                        if node.name in hint_idents:
                            start = max(1, node.lineno - 1)
                            end = min(len(lines), getattr(node, "end_lineno", node.lineno + 25))
                            class_ranges.append((start, min(end, start + 30)))
                        for item in node.body:
                            if not isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                                continue
                            s = max(1, item.lineno - 1)
                            e = min(len(lines), getattr(item, "end_lineno", item.lineno + 30))
                            span = (s, min(e, s + 55))
                            if (node.name, item.name) in qualified_pairs:
                                qualified_ranges.append(span)
                            elif item.name in hint_idents:
                                method_ranges.append(span)
                            elif node.name in hint_idents and item.name == "__init__":
                                init_ranges.append((s, min(e, s + 40)))
                    elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        if node.name in hint_idents:
                            s = max(1, node.lineno - 1)
                            e = min(len(lines), getattr(node, "end_lineno", node.lineno + 30))
                            method_ranges.append((s, min(e, s + 55)))
            except SyntaxError:
                pass

            prioritized_ranges = (
                qualified_ranges
                + method_ranges
                + init_ranges
                + class_ranges
                + [(1, min(25, len(lines)))]
            )
            if not (qualified_ranges or method_ranges or class_ranges):
                prioritized_ranges.append((max(1, len(lines) - 45), len(lines)))

            deduped: list[tuple[int, int]] = []
            for s, e in prioritized_ranges:
                if not any(s >= ds and e <= de for ds, de in deduped):
                    deduped.append((s, e))

            parts: list[str] = []
            used = 0
            for s, e in deduped:
                snippet = "\n".join(
                    f"{ln_no}: {lines[ln_no - 1]}" for ln_no in range(s, e + 1)
                )
                block = f"# Lines {s}-{e}\n{snippet}"
                if used + len(block) > budget and parts:
                    continue
                parts.append(block[: max(200, budget - used)])
                used += len(parts[-1]) + 2
            chunks.append(f"### {rel}\n```python\n" + "\n...\n".join(parts) + "\n```")
        return "\n\n".join(chunks)

    def _apply_edit_blocks_in_worktree(
        self,
        edits: list[SearchReplaceEdit],
        allowed_modules: list[str],
        p2p_files: list[str] | None = None,
        base_patch: str | None = None,
        agent_role: str = "headA",
    ) -> tuple[str | None, str | None]:
        """Apply Head A search/replace blocks in a clean worktree, verify G3 scope & syntax/imports/P2P, return git diff."""
        scope_res = check_write_scope(
            agent_role,
            [e.path.strip() for e in edits],
            package=self.profile.package,
        )
        if not scope_res.allowed:
            return None, f"scope_violation: {'; '.join(scope_res.violations)}"

        wt: pathlib.Path | None = None
        try:
            wt = self.verifier._create_worktree(prefix="forgebench-wt-heada-", base_patch=base_patch)
            modified_files: set[str] = set()
            allowed_set = set(allowed_modules)

            tests_root = self.profile.tests_root.rstrip("/")
            src_prefix = self.profile.src_root.rstrip("/") + "/"
            for idx, edit in enumerate(edits, 1):
                rel = edit.path.strip()
                pure = pathlib.PurePosixPath(rel)
                if (
                    not rel
                    or pure.is_absolute()
                    or ".." in pure.parts
                    or rel == tests_root
                    or rel.startswith(tests_root + "/")
                ):
                    return None, f"Block #{idx} ({rel!r}): invalid or forbidden target path."
                if rel not in allowed_set:
                    return (
                        None,
                        f"Block #{idx} ({rel}): path is outside allowed target modules {allowed_modules}.",
                    )
                target_file = wt / rel
                if not target_file.is_file():
                    return None, f"Block #{idx} ({rel}): target file does not exist in worktree."
                if not edit.search:
                    return None, f"Block #{idx} ({rel}): SEARCH block is empty."
                if _PLACEHOLDER_RE.search(edit.replace):
                    return None, f"Block #{idx} ({rel}): replacement contains forbidden placeholder literal."

                text = target_file.read_text(encoding="utf-8")
                count = text.count(edit.search)
                if count == 1:
                    updated = text.replace(edit.search, edit.replace, 1)
                elif count == 0:
                    stripped_lines = [
                        re.sub(r"^\d+: ?", "", ln) for ln in edit.search.splitlines()
                    ]
                    stripped_search = "\n".join(stripped_lines)
                    if stripped_search != edit.search and text.count(stripped_search) >= 1:
                        return (
                            None,
                            f"Block #{idx} ({rel}): search text contains line-number prefixes "
                            "(e.g. '123: '). Omit all 'N: ' prefixes and emit exact source lines.",
                        )
                    # Safe fallback: unique match ignoring trailing horizontal whitespace per line
                    src_lines = text.splitlines(keepends=True)
                    search_norm = [ln.rstrip(" \t") for ln in edit.search.splitlines()]
                    ws_matches: list[int] = []
                    if search_norm and len(src_lines) >= len(search_norm):
                        src_norm = [ln.rstrip(" \t\r\n") for ln in src_lines]
                        n_search = len(search_norm)
                        for start_i in range(len(src_norm) - n_search + 1):
                            if src_norm[start_i : start_i + n_search] == search_norm:
                                ws_matches.append(start_i)
                    if len(ws_matches) == 1:
                        s_i = ws_matches[0]
                        e_i = s_i + len(search_norm)
                        repl_body = edit.replace
                        if src_lines[e_i - 1].endswith("\n") and not repl_body.endswith("\n"):
                            repl_body += "\n"
                        updated = "".join(src_lines[:s_i]) + repl_body + "".join(src_lines[e_i:])
                    elif len(ws_matches) > 1:
                        match_lines = [i + 1 for i in ws_matches[:5]]
                        return (
                            None,
                            f"Block #{idx} ({rel}): search text is ambiguous (matched {len(ws_matches)} locations "
                            f"at lines {', '.join(map(str, match_lines))}); include more surrounding context lines.",
                        )
                    else:
                        # Safe fallback #2: unique match ignoring leading+trailing indentation per line.
                        search_raw = edit.search.splitlines()
                        search_stripped = [ln.strip() for ln in search_raw]
                        indent_matches: list[int] = []
                        if any(search_stripped) and len(src_lines) >= len(search_stripped):
                            src_stripped = [ln.strip() for ln in src_lines]
                            n_search = len(search_stripped)
                            for start_i in range(len(src_stripped) - n_search + 1):
                                if src_stripped[start_i : start_i + n_search] == search_stripped:
                                    indent_matches.append(start_i)

                        applied_indented = False
                        if len(indent_matches) == 1:
                            s_i = indent_matches[0]
                            e_i = s_i + len(search_stripped)
                            first_non_empty = next(
                                (k for k, ln in enumerate(search_stripped) if ln), 0
                            )
                            src_first = src_lines[s_i + first_non_empty]
                            sch_first = search_raw[first_non_empty]
                            actual_ws = src_first[: len(src_first) - len(src_first.lstrip(" \t"))]
                            search_ws = sch_first[: len(sch_first) - len(sch_first.lstrip(" \t"))]
                            if "\t" not in actual_ws and "\t" not in search_ws:
                                delta = len(actual_ws) - len(search_ws)
                                reindented: list[str] = []
                                for rep_ln in edit.replace.splitlines(keepends=True):
                                    if not rep_ln.strip():
                                        reindented.append(rep_ln)
                                    elif delta > 0:
                                        reindented.append((" " * delta) + rep_ln)
                                    elif delta < 0:
                                        cut = min(-delta, len(rep_ln) - len(rep_ln.lstrip(" ")))
                                        reindented.append(rep_ln[cut:])
                                    else:
                                        reindented.append(rep_ln)
                                repl_body = "".join(reindented)
                                if src_lines[e_i - 1].endswith("\n") and not repl_body.endswith("\n"):
                                    repl_body += "\n"
                                updated = "".join(src_lines[:s_i]) + repl_body + "".join(src_lines[e_i:])
                                applied_indented = True
                        elif len(indent_matches) > 1:
                            match_lines = [i + 1 for i in indent_matches[:5]]
                            return (
                                None,
                                f"Block #{idx} ({rel}): search text is ambiguous "
                                f"(matched {len(indent_matches)} locations ignoring indentation at lines "
                                f"{', '.join(map(str, match_lines))}); include exact indentation and more context.",
                            )

                        if not applied_indented:
                            first_anchor = next(
                                (ln.strip() for ln in edit.search.splitlines() if ln.strip()), ""
                            )
                            hint = ""
                            if first_anchor:
                                cand_lines = [
                                    str(ln_no)
                                    for ln_no, src_ln in enumerate(text.splitlines(), 1)
                                    if first_anchor in src_ln
                                ][:3]
                                if cand_lines:
                                    hint = f" First non-empty search line matches near line(s): {', '.join(cand_lines)}."
                            return (
                                None,
                                f"Block #{idx} ({rel}): search text not found.{hint} "
                                "Copy exact unmodified lines (with indentation, without 'N: ' prefixes).",
                            )
                else:
                    match_lines = []
                    pos = 0
                    while True:
                        found = text.find(edit.search, pos)
                        if found == -1:
                            break
                        match_lines.append(text[:found].count("\n") + 1)
                        pos = found + 1
                    return (
                        None,
                        f"Block #{idx} ({rel}): search text is ambiguous (matched {count} locations "
                        f"at lines {', '.join(map(str, match_lines[:5]))}); include more surrounding context lines.",
                    )

                target_file.write_text(updated, encoding="utf-8")
                modified_files.add(rel)

            for rel in sorted(modified_files):
                if rel.endswith(".py"):
                    updated = (wt / rel).read_text(encoding="utf-8")
                    try:
                        ast.parse(updated, filename=rel)
                    except SyntaxError as exc:
                        return None, f"SyntaxError in {rel}:{exc.lineno}: {exc.msg}"

            mod_names: list[str] = []
            for rel in sorted(modified_files):
                if rel.startswith(src_prefix) and rel.endswith(".py"):
                    mod = rel[len(src_prefix) : -3].replace("/", ".")
                    if mod.endswith(".__init__"):
                        mod = mod[: -len(".__init__")]
                    if mod and mod not in mod_names:
                        mod_names.append(mod)
            if mod_names:
                imp_proc = subprocess.run(
                    [
                        self.verifier.python_executable,
                        "-c",
                        "import importlib, sys; [importlib.import_module(m) for m in sys.argv[1:]]",
                        *mod_names,
                    ],
                    cwd=wt,
                    env=self.verifier._pytest_env(wt),
                    capture_output=True,
                    text=True,
                    timeout=20,
                )
                if imp_proc.returncode != 0:
                    err_tail = ((imp_proc.stderr or "") + "\n" + (imp_proc.stdout or "")).strip()[-2000:]
                    return None, f"Import error after applying edits:\n{err_tail}"

            diff_proc = subprocess.run(
                ["git", "diff", "--no-ext-diff"],
                cwd=wt,
                capture_output=True,
                text=True,
                timeout=15,
            )
            if diff_proc.returncode != 0:
                return None, diff_proc.stderr.strip() or "git diff failed"
            patch_text = diff_proc.stdout
            if not patch_text.strip():
                return None, "Edits produced an empty git diff."

            if p2p_files:
                p2p_proc = self.verifier._run_pytest(wt, p2p_files)
                if p2p_proc.returncode != 0:
                    out_tail = ((p2p_proc.stdout or "") + "\n" + (p2p_proc.stderr or "")).strip()[-2500:]
                    return None, f"P2P regression — existing baseline tests failed:\n{out_tail}"

            return patch_text, None
        except Exception as exc:
            return None, f"{type(exc).__name__}: {exc}"
        finally:
            self.verifier._cleanup_worktree(wt)

    def _validate_head_b_on_base(
        self,
        test_py: str,
        nodes: list[str],
        base_patch: str | None = None,
        extra_test_files: dict[str, str] | None = None,
    ) -> tuple[bool, str | None]:
        """Verify Head B tests collect cleanly and fail on the untouched base commit (plus base_patch if any)."""
        wt: pathlib.Path | None = None
        tmp_tests_dir: pathlib.Path | None = None
        try:
            wt = self.verifier._create_worktree(prefix="forgebench-wt-headb-", base_patch=base_patch)
            tmp_tests_dir = pathlib.Path(tempfile.mkdtemp(prefix="forgebench-btests-", dir="/tmp"))
            for extra_name, extra_body in (extra_test_files or {}).items():
                (tmp_tests_dir / extra_name).write_text(extra_body, encoding="utf-8")
            test_file = tmp_tests_dir / "test_feature.py"
            test_file.write_text(test_py, encoding="utf-8")

            collect_proc = self.verifier._run_pytest(
                wt, ["--collect-only", str(test_file)], timeout=30
            )
            if collect_proc.returncode != 0:
                err_tail = ((collect_proc.stdout or "") + "\n" + (collect_proc.stderr or "")).strip()[-2000:]
                return (
                    False,
                    f"pytest collection error on base commit:\n{err_tail}\n"
                    "Import only existing modules at top level and access new symbols inside "
                    "test functions so tests collect cleanly on the base commit.",
                )

            passing_on_base: list[str] = []
            for node in nodes:
                node_rel = node.removeprefix("tests/")
                target = str(tmp_tests_dir / node_rel)
                fproc = self.verifier._run_pytest(wt, [target], timeout=30)
                if fproc.returncode == 0:
                    passing_on_base.append(node)

            if passing_on_base:
                return (
                    False,
                    "These tests pass on the base commit (every test must fail before the feature "
                    f"is implemented): {', '.join(passing_on_base)}. Rewrite them so they fail on the base commit.",
                )
            return True, None
        finally:
            if tmp_tests_dir is not None:
                shutil.rmtree(tmp_tests_dir, ignore_errors=True)
            self.verifier._cleanup_worktree(wt)

    @staticmethod
    def _record_completion_telemetry(resp, model: str, tel: dict | None, client=None) -> None:
        if tel is None:
            return
        choice = resp.choices[0]
        finish = getattr(choice, "finish_reason", None)
        served_model = str(getattr(resp, "model", None) or model)
        usage = getattr(resp, "usage", None)
        prompt_toks = int(getattr(usage, "prompt_tokens", 0) or 0)
        completion_toks = int(getattr(usage, "completion_tokens", 0) or 0)
        cached_toks = extract_cached_tokens(usage)
        details = getattr(usage, "completion_tokens_details", None)
        reasoning_toks = int(getattr(details, "reasoning_tokens", 0) or 0)
        retries_used = int(
            getattr(resp, "_minimax_retries", 0)
            or (getattr(client, "last_call_retries", 0) if client is not None else 0)
            or 0
        )
        tel["attempts"] = tel.get("attempts", 0) + 1
        tel["retries"] = tel.get("retries", 0) + retries_used
        tel["model"] = served_model
        tel["finishReason"] = finish
        tel["promptTokens"] = tel.get("promptTokens", 0) + prompt_toks
        tel["completionTokens"] = tel.get("completionTokens", 0) + completion_toks
        tel["reasoningTokens"] = tel.get("reasoningTokens", 0) + reasoning_toks
        tel["cachedTokens"] = tel.get("cachedTokens", 0) + cached_toks
        tel["costUsd"] = round(
            tel.get("costUsd", 0.0)
            + estimate_synth_cost_usd(
                prompt_toks, completion_toks, served_model, cached_tokens=cached_toks
            ),
            6,
        )

    def _build_head_a_messages(
        self,
        contract: FeatureContract,
        *,
        base_patch: str | None = None,
        secrets: dict[str, str] | None = None,
        judge_feedback_names: str = "",
        context_chars: int | None = None,
    ) -> list[dict[str, str]]:
        excerpts = self._read_module_excerpts(
            contract.target_modules,
            max_chars=context_chars if context_chars is not None else _synth_context_chars(),
            hint_text=contract.instruction_md,
            base_patch=base_patch,
        )
        artifacts: dict[str, str] = {
            "instruction": contract.instruction_md,
            "source_excerpt": excerpts,
        }
        if contract.interface:
            artifacts["interface"] = "\n".join(contract.interface)
        if base_patch:
            # Never expose raw base_patch diff (which contains clean fixed lines); pass buggy excerpt only.
            artifacts["buggy_source"] = excerpts
        if judge_feedback_names:
            artifacts["judge_feedback_names"] = judge_feedback_names
        ctx = ContextBroker.build(
            "headA",
            artifacts,
            secrets=secrets,
            base_source=excerpts,
        )
        instr_text = ctx["instruction"]
        src_text = ctx["source_excerpt"]
        task_type = getattr(contract, "task_type", "feature")
        refactor_guidance = (
            "\n- This is a PURE REFACTORING task: define the helper with the exact signature in `## Interface`, "
            "delegate the named call sites to call it, eliminate duplicate/inlined code in those call sites, "
            "and preserve 100% of existing external behavior so every baseline test passes unchanged."
            if task_type == "refactor"
            else ""
        )
        return [
            {
                "role": "system",
                "content": (
                    f"You are an expert Python maintainer of {self.repo_name} ({self.release_label}, "
                    f"commit {self.verifier.base_commit}). Do NOT attempt tool calls or shell commands. "
                    f"Do NOT emit a unified git diff or apply_patch syntax. Do NOT modify {self.profile.tests_root.rstrip('/')}/.\n\n"
                    "Output ONLY search/replace edit blocks using this exact format:\n"
                    "FILE: <relative/path.py>\n"
                    "<<<<<<< SEARCH\n"
                    "<exact unmodified source lines with exact indentation>\n"
                    "=======\n"
                    "<replacement source lines>\n"
                    ">>>>>>> REPLACE\n\n"
                    "Rules:\n"
                    "- Only edit files listed in the target modules.\n"
                    "- The source excerpts below are prefixed `N: ` with line numbers; NEVER include "
                    "the `N: ` prefix inside SEARCH or REPLACE blocks.\n"
                    "- Include at least 3 unchanged context lines in each SEARCH block so every match is unique.\n"
                    "- Multiple edit blocks per file are allowed (repeat the `<<<<<<< SEARCH ... >>>>>>> REPLACE` block "
                    "or repeat `FILE: <path>`)."
                    f"{refactor_guidance}"
                ),
            },
            {
                "role": "user",
                "content": (
                    f"{instr_text}\n\n"
                    f"Allowed target modules: {', '.join(contract.target_modules)}\n\n"
                    f"Line-numbered target module sources:\n{src_text}\n\n"
                    + (f"Review feedback (names only):\n{ctx['judge_feedback_names']}\n\n" if "judge_feedback_names" in ctx else "")
                    + "Return ONLY `FILE:` + `<<<<<<< SEARCH / ======= / >>>>>>> REPLACE` edit blocks "
                    "implementing the full specification."
                ),
            },
        ]

    @staticmethod
    def _parse_solver_edits(raw: str) -> tuple[list[SearchReplaceEdit], str | None]:
        """Parse blind solver edits from JSON (`edits[]`) with SEARCH/REPLACE block fallback."""
        obj, _json_err = _extract_json_object(raw)
        if isinstance(obj, dict) and isinstance(obj.get("edits"), list):
            parsed: list[SearchReplaceEdit] = []
            for item in obj["edits"]:
                if not isinstance(item, dict):
                    continue
                rel = str(item.get("path") or "").strip().strip("\"'")
                for prefix in ("a/", "b/", "./"):
                    if rel.startswith(prefix):
                        rel = rel[len(prefix) :]
                search = str(item.get("search") or "")
                replace = str(item.get("replace") or "")
                if rel and search:
                    parsed.append(SearchReplaceEdit(path=rel, search=search, replace=replace))
            if parsed:
                return parsed, None
            return [], "JSON 'edits' list was empty or missing valid {path, search, replace} objects."
        return parse_search_replace_blocks(raw)

    def run_blind_solver_sample(
        self,
        contract: FeatureContract,
        *,
        temperature: float,
        provider_registry,
        p2p_files: list[str] | None,
        p2p_checksums: dict[str, str] | None,
        test_feature_py: str,
        fail_to_pass: list[str],
        sub_cap_bucket: str = "w9_business",
        base_patch: str | None = None,
    ) -> dict[str, Any]:
        """W9/H7 blind solver sample (Gemini thinking=medium primary, MiniMax fallback)."""
        base_msgs = self._build_head_a_messages(
            contract,
            base_patch=base_patch,
            secrets={"tests": test_feature_py},
            context_chars=300000,
        )
        json_sys = (
            f"You are an expert Python maintainer of {self.repo_name} ({self.release_label}, "
            f"commit {self.verifier.base_commit}). Do NOT attempt tool calls or shell commands. "
            f"Do NOT modify {self.profile.tests_root.rstrip('/')}/.\n\n"
            "Return ONLY valid JSON matching this schema:\n"
            '{"edits": [{"path": "<relative/path.py>", '
            '"search": "<exact unmodified source lines with exact indentation>", '
            '"replace": "<replacement source lines>"}]}\n\n'
            "Rules:\n"
            "- Only edit files listed in the allowed target modules.\n"
            "- The source excerpts are prefixed `N: ` with line numbers; NEVER include `N: ` prefixes in `search` or `replace`.\n"
            "- Include at least 3 unchanged context lines in each `search` string so every match is unique."
        )
        user_body = base_msgs[1]["content"].rsplit("Return ONLY `FILE:`", 1)[0].rstrip()
        solver_msgs: list[dict[str, str]] = [
            {"role": "system", "content": json_sys},
            {
                "role": "user",
                "content": (
                    f"{user_body}\n\n"
                    'Return ONLY valid JSON `{"edits": [{"path": ..., "search": ..., "replace": ...}]}` '
                    "implementing the full specification."
                ),
            },
        ]

        total_cost = 0.0
        total_in = 0
        total_out = 0
        total_cached = 0
        total_lat = 0
        total_retries = 0
        all_hops: list[dict[str, str]] = []
        last_provider = ""
        last_model = ""
        patch_text: str | None = None
        last_err: str | None = None
        is_p2p_fail = False
        format_repair_used = False

        for attempt in range(2):
            use_json_mode = attempt == 0
            res = provider_registry.call_role(
                "solver",
                solver_msgs,
                task_type=getattr(contract, "task_type", "feature"),
                sub_cap_bucket=sub_cap_bucket,
                temperature=temperature,
                max_tokens=max(16384, _synth_max_tokens("medium")),
                json_mode=use_json_mode,
                timeout_sec=self.timeout_seconds or 180.0,
            )
            total_cost = round(total_cost + res.cost_usd, 6)
            total_in += res.prompt_tokens
            total_out += res.completion_tokens
            total_cached += getattr(res, "cached_tokens", 0) or 0
            total_lat += res.latency_ms
            total_retries += getattr(res, "retries", 0) or 0
            if res.provider:
                last_provider = res.provider
            if res.model:
                last_model = res.model
            all_hops.extend(
                {"provider": h.provider, "model": h.model, "status": h.status, "reason": h.reason}
                for h in res.hops
            )
            if not res.ok:
                last_err = res.error or "Solver provider call failed"
                break

            edits, parse_err = self._parse_solver_edits(res.content)
            if parse_err:
                last_err = parse_err
                if attempt == 0:
                    format_repair_used = True
                    solver_msgs = solver_msgs[:2] + [
                        {"role": "assistant", "content": res.content[:12000]},
                        {
                            "role": "user",
                            "content": (
                                f"Edit parse failed: {parse_err}\n"
                                "Emit ONLY `FILE: <relative/path.py>` followed by "
                                "`<<<<<<< SEARCH / ======= / >>>>>>> REPLACE` edit blocks "
                                "(or valid JSON `{\"edits\": [{\"path\": ..., \"search\": ..., \"replace\": ...}]}`)."
                            ),
                        },
                    ]
                    continue
                break

            patch_text, apply_err = self._apply_edit_blocks_in_worktree(
                edits,
                contract.target_modules,
                p2p_files=p2p_files,
                base_patch=base_patch,
            )
            if patch_text is not None:
                last_err = None
                break

            last_err = apply_err
            is_p2p_fail = bool(apply_err and "P2P regression" in apply_err)
            if is_p2p_fail or attempt >= 1:
                break
            format_repair_used = True
            solver_msgs = solver_msgs[:2] + [
                {"role": "assistant", "content": res.content[:12000]},
                {
                    "role": "user",
                    "content": (
                        f"Your edits failed to apply cleanly:\n{apply_err}\n"
                        "Return ONLY corrected `FILE: <relative/path.py>` + "
                        "`<<<<<<< SEARCH / ======= / >>>>>>> REPLACE` edit blocks "
                        "(or valid JSON `{\"edits\": [...]}`)."
                    ),
                },
            ]

        if patch_text is None:
            return {
                "formatError": not is_p2p_fail,
                "formatRepairUsed": format_repair_used,
                "applied": is_p2p_fail,
                "p2pOk": False,
                "f2pAllPassed": False,
                "failingTests": [],
                "provider": last_provider,
                "model": last_model,
                "costUsd": total_cost,
                "promptTokens": total_in,
                "completionTokens": total_out,
                "cachedTokens": total_cached,
                "latencyMs": total_lat,
                "retries": total_retries,
                "hops": all_hops,
                "error": last_err,
            }

        extra_files = (
            {"fb_structure.py": _fb_structure_source()}
            if getattr(contract, "task_type", "feature") == "refactor"
            else None
        )
        ora_r = self.verifier.evaluate_patch_in_worktree(
            patch_text,
            test_feature_py,
            fail_to_pass,
            p2p_files or [],
            p2p_checksums or {},
            run_p2p=False,
            base_patch=base_patch,
            extra_test_files=extra_files,
        )
        failing_tests = [node for node, ok in ora_r.f2p_results.items() if not ok]
        return {
            "formatError": False,
            "formatRepairUsed": format_repair_used,
            "applied": True,
            "p2pOk": True,
            "f2pAllPassed": (
                ora_r.f2p_total > 0
                and ora_r.f2p_passed == ora_r.f2p_total
                and (ora_r.p2p_ok if p2p_checksums else True)
            ),
            "failingTests": failing_tests,
            "f2pPassed": ora_r.f2p_passed,
            "f2pTotal": ora_r.f2p_total,
            "provider": last_provider,
            "model": last_model,
            "costUsd": total_cost,
            "promptTokens": total_in,
            "completionTokens": total_out,
            "cachedTokens": total_cached,
            "latencyMs": total_lat,
            "retries": total_retries,
            "hops": all_hops,
            "error": None,
        }

    def _synthesize_head_a(
        self,
        client,
        model: str,
        contract: FeatureContract,
        *,
        reasoning_effort: str | None = None,
        temperature: float = 0.1,
        p2p_files: list[str] | None = None,
        telemetry_out: dict | None = None,
        base_patch: str | None = None,
        secrets: dict[str, str] | None = None,
        judge_feedback_names: str = "",
    ) -> tuple[str | None, int]:
        """Head A: sees ONLY FeatureContract + base source via ContextBroker, never tests."""
        effort = _synth_reasoning_effort(reasoning_effort)
        max_toks = _synth_max_tokens(effort)
        messages = self._build_head_a_messages(
            contract,
            base_patch=base_patch,
            secrets=secrets,
            judge_feedback_names=judge_feedback_names,
        )
        repairs = 0
        for attempt in range(3):
            resp = self._create_completion(
                client,
                model,
                messages=messages,
                temperature=temperature,
                max_tokens=max_toks,
                reasoning_effort=effort,
            )
            self._record_completion_telemetry(resp, model, telemetry_out, client=client)
            raw = resp.choices[0].message.content or ""
            edits, parse_err = parse_search_replace_blocks(raw)
            if parse_err:
                err = parse_err
                patch_text = None
            else:
                patch_text, err = self._apply_edit_blocks_in_worktree(
                    edits, contract.target_modules, p2p_files=p2p_files, base_patch=base_patch
                )
            if patch_text is not None:
                if telemetry_out is not None:
                    telemetry_out["lastError"] = None
                return patch_text, repairs
            if telemetry_out is not None:
                telemetry_out["lastError"] = err
            if attempt >= 2:
                break
            repairs += 1
            messages = messages[:2] + [
                {"role": "assistant", "content": raw},
                {
                    "role": "user",
                    "content": (
                        f"Your edit blocks failed validation:\n{err}\n\n"
                        "Return the COMPLETE corrected set of `FILE:` + "
                        "`<<<<<<< SEARCH / ======= / >>>>>>> REPLACE` edit blocks against the base commit."
                    ),
                },
            ]
        return None, repairs

    def _synthesize_head_b(
        self,
        client,
        model: str,
        contract: FeatureContract,
        *,
        reasoning_effort: str | None = None,
        temperature: float = 0.1,
        telemetry_out: dict | None = None,
        base_patch: str | None = None,
        secrets: dict[str, str] | None = None,
        extra_feedback: str = "",
    ) -> tuple[str | None, list[str], int]:
        """Head B: sees ONLY FeatureContract + base source via ContextBroker, never Head A patch or edits."""
        effort = _synth_reasoning_effort(reasoning_effort)
        max_toks = _synth_max_tokens(effort)
        excerpts = self._read_module_excerpts(
            contract.target_modules,
            max_chars=_synth_context_chars(),
            hint_text=contract.instruction_md,
            base_patch=base_patch,
        )
        artifacts_b: dict[str, str] = {
            "instruction": contract.instruction_md,
            "symbol_summary": excerpts,
        }
        if contract.interface:
            artifacts_b["interface"] = "\n".join(contract.interface)
        if contract.acceptance_criteria:
            artifacts_b["acceptance_criteria"] = "\n".join(contract.acceptance_criteria)
        if extra_feedback:
            artifacts_b["judge_feedback_full"] = extra_feedback
        ctx_b = ContextBroker.build(
            "headB",
            artifacts_b,
            secrets=secrets,
            base_source=excerpts,
        )
        spec = get_task_type_spec(getattr(contract, "task_type", "feature"))
        instr_style = getattr(contract, "instruction_style", "technical")
        is_bugfix = spec.name == "bugfix"
        is_refactor = spec.name == "refactor"
        biz_scope_rule = (
            "- Business-style scope rule: Assert ONLY behaviors, defaults, and error conditions explicitly stated in "
            "`## Acceptance criteria` and `## Interface`; do not assert unstated exception message wording or unrequested "
            "edge-case quirks that an independent engineer reading only the specification could reasonably implement differently. "
            "Prefer 5 to 6 focused, atomic `def test_*():` functions — roughly one clean test per Acceptance Criterion — "
            "avoiding multi-clause compound tests.\n"
            if (instr_style == "business" and not is_bugfix and not is_refactor)
            else ""
        )
        bugfix_rule = (
            "- Bug-fix regression rule: Test ONLY through the public API (`"
            + self.profile.package
            + "` public symbols, classes, CLI commands, and functions). Never import private `_` helpers. "
            "Each test MUST reproduce the symptom described in the bug report (so it FAILS on the buggy source below) "
            "and assert the standard documented/expected behavior (so it PASSES once fixed without inventing new APIs).\n"
            if is_bugfix
            else ""
        )
        refactor_rule = (
            "- Refactor verification rule: Write 3 to 5 crisp, focused tests mixing:\n"
            "  (a) Structural AST checks via `import fb_structure` inside the test body using dotted module names "
            "(e.g. `fb_structure.signature_of('<pkg>.<mod>', '<helper>')`, "
            "`fb_structure.calls('<pkg>.<mod>', '<caller_qualname>', '<helper>')`, "
            "and optionally `fb_structure.max_statements('<pkg>.<mod>', '<caller_qualname>') < <baseline_stmts>` using strictly less than the current baseline statement count — NEVER invent arbitrary tight statement caps). "
            "Note: check parameter NAMES via `sig['paramNames']` only — NEVER assert type annotations, default literal spellings, or `inspect.getsource`; and do NOT call `fb_structure.has_clone` unless you know the exact fingerprint hash from the spec.\n"
            "  (b) 1 to 2 direct behavioral tests importing `<helper>` from `<pkg>.<mod>` inside the test function and calling it using ONLY explicitly specified inputs/outputs from `## Interface` and `## Acceptance criteria`.\n"
            "  (c) NEVER import private `_` symbols (e.g. `click.types._`) or access stdlib modules via package attributes (e.g. `click_types.os`); use standard `import os`, `tmp_path`, public package APIs, and the new helper directly.\n"
            "  Always pass dotted module paths like `'click.core'` or `'marshmallow.schema'` (never filesystem paths) so tests work in any container.\n"
            if is_refactor
            else ""
        )
        fail_rule = (
            "- Every test MUST fail on the current buggy source and pass once the defect is fixed."
            if is_bugfix
            else "- Every test MUST fail on the untouched base commit and pass on any compliant implementation of the specification."
        )
        messages = [
            {
                "role": "system",
                "content": (
                    f"You are a test engineer writing isolated pytest behavioral tests for {self.repo_name} "
                    f"({self.release_label}, commit {self.verifier.base_commit}). Do NOT attempt tool calls or shell commands.\n\n"
                    "Rules:\n"
                    f"- Write {spec.f2p_min} to {spec.f2p_max} deterministic, independent top-level `def test_*():` functions in one Python file.\n"
                    "- No network calls or flaky timing dependencies.\n"
                    "- Import only existing modules at top level so pytest collects the file cleanly on the base commit; "
                    "access new feature symbols inside each test function.\n"
                    "- Keep test helper usage simple and standard (avoid deprecated keyword arguments not shown in the specification).\n"
                    "- Never use generic placeholder strings, dummy emails, or dummy tokens; "
                    "always use realistic domain values (e.g. `ada@marshmallow.test`, `alpha_item`).\n"
                    "- Test observable behavior. Do NOT assert type annotations (no `typing.get_type_hints`, "
                    "`__annotations__` or annotation-string equality): `typing.Callable` and "
                    "`collections.abc.Callable` are both correct. Signature checks may cover parameter names, "
                    "kinds and defaults only.\n"
                    f"{biz_scope_rule}{bugfix_rule}{refactor_rule}"
                    f"{fail_rule}"
                ),
            },
            {
                "role": "user",
                "content": (
                    f"{ctx_b['instruction']}\n\n"
                    f"Line-numbered target module sources{' (buggy state)' if is_bugfix else ' at base commit'}:\n{ctx_b['symbol_summary']}\n\n"
                    + (f"Revision feedback for test grounding and coverage:\n{ctx_b['judge_feedback_full']}\n\n" if "judge_feedback_full" in ctx_b else "")
                    + "Write independent pytest tests covering every requirement and error contract. "
                    "Return only Python code in a ```python fenced block."
                ),
            },
        ]
        repairs = 0
        has_git_repo = (self.verifier.repo_path / ".git").exists()
        for attempt in range(3):
            resp = self._create_completion(
                client,
                model,
                messages=messages,
                temperature=temperature,
                max_tokens=max_toks,
                reasoning_effort=effort,
            )
            self._record_completion_telemetry(resp, model, telemetry_out, client=client)
            raw = resp.choices[0].message.content or ""
            test_py = _strip_code_fence(raw, "python")
            err: str | None = None
            nodes: list[str] = []
            try:
                ast.parse(test_py)
            except SyntaxError as exc:
                err = f"SyntaxError at line {exc.lineno}: {exc.msg}"
            else:
                if _PLACEHOLDER_RE.search(test_py):
                    err = "Test suite contains a forbidden placeholder string (use realistic domain values like 'ada@marshmallow.test' instead)."
                else:
                    nodes = _extract_test_nodes(test_py)
                    if not (spec.f2p_min <= len(nodes) <= spec.f2p_max):
                        err = f"Parsed {len(nodes)} top-level test_* functions; must be {spec.f2p_min} to {spec.f2p_max} test_* functions."
                    elif spec.requires_blackbox_gate(instr_style):
                        pkg_exports = getattr(self, "_cached_pkg_exports", None)
                        if pkg_exports is None:
                            pkg_dir = self.cartographer.repo_path / self.profile.src_root / self.profile.package
                            pkg_exports = collect_public_package_exports(pkg_dir)
                            self._cached_pkg_exports = pkg_exports
                        bb_res = check_blackbox_tests(
                            test_py,
                            task_type=spec.name,
                            package=self.profile.package,
                            public_api_exports=pkg_exports,
                            interface=[*contract.interface, *contract.proposed_symbols],
                        )
                        if not bb_res.passed:
                            err = "Black-box test gate failed: " + "; ".join(bb_res.violations)
                    if err is None and has_git_repo:
                        extra_b = {"fb_structure.py": _fb_structure_source()} if spec.requires_fb_structure else None
                        ok_base, base_err = self._validate_head_b_on_base(
                            test_py, nodes, base_patch=base_patch, extra_test_files=extra_b
                        )
                        if not ok_base:
                            err = base_err

            if err is None:
                if telemetry_out is not None:
                    telemetry_out["lastError"] = None
                return test_py, nodes, repairs
            if telemetry_out is not None:
                telemetry_out["lastError"] = err
            if attempt >= 2:
                break
            repairs += 1
            messages = messages[:2] + [
                {"role": "assistant", "content": raw},
                {
                    "role": "user",
                    "content": (
                        f"Your test suite failed validation:\n{err}\n\n"
                        "Return the COMPLETE corrected Python test file inside a ```python fenced block."
                    ),
                },
            ]
        return None, [], repairs

    def synthesize_bugfix_tests(
        self,
        contract: FeatureContract,
        *,
        base_patch: str,
        fix_patch: str,
        bug_notes: str = "",
        p2p_files: list[str] | None = None,
        p2p_checksums: dict[str, str] | None = None,
        model_override: str | None = None,
        reasoning_effort: str | None = None,
        client_override=None,
    ) -> SynthesisResult:
        """Run blind Head B test synthesis against a buggy codebase + fixed oracle verification."""
        t0 = time.monotonic()
        if model_override:
            synth_model = model_override.strip()
        elif resolve_env_provider("head0") not in (None, "minimax"):
            _, synth_model = resolve_role_provider_and_model("head0")
        else:
            synth_model = os.environ.get("MINIMAX_SYNTH_MODEL", "MiniMax-M3").strip()
        effort = _synth_reasoning_effort(reasoning_effort)
        upstream = UpstreamCheckResult(
            passed=True,
            checkedRef=self.profile.default_branch,
            details="n/a for bugfix",
        )
        client = client_override or self._build_client()
        if client is None:
            bp = TaskBlueprint(
                contract=contract,
                difficulty="medium",
                tags=["python", self.profile.package, contract.dimension, "generated", "bugfix"],
                feature_patch=fix_patch,
                test_feature_py="",
                fail_to_pass=[],
            )
            return SynthesisResult(
                contract=contract,
                blueprint=bp,
                feature_patch=fix_patch,
                test_feature_py="",
                fail_to_pass=[],
                upstream_check=upstream,
                novelty_score=1.0,
                model_used=synth_model,
                fallback_used=True,
                latency_ms=int((time.monotonic() - t0) * 1000),
                accepted=False,
                rejection_reason=f"{_missing_client_reason('head0')} for Head B",
            )

        if p2p_files is None or p2p_checksums is None:
            p2p_files, p2p_checksums, _ = self.verifier.filter_stable_p2p_3x(runs=1)

        total_in = 0
        total_out = 0
        total_reason = 0
        total_cached = 0
        total_cost = 0.0
        live_rounds: list[dict] = []
        extra_fb = ""
        last_err = "Bugfix Head B synthesis failed"

        for r_idx, temp in enumerate((0.1, 0.2), 1):
            hb_tel: dict = {}
            try:
                test_py, nodes, repairs = self._synthesize_head_b(
                    client,
                    synth_model,
                    contract,
                    reasoning_effort=effort,
                    temperature=temp,
                    telemetry_out=hb_tel,
                    base_patch=base_patch,
                    secrets={
                        "reference_patch": fix_patch,
                        "bug_notes": bug_notes,
                        "bug_diff": base_patch,
                    },
                    extra_feedback=extra_fb,
                )
            except Exception as exc:  # pragma: no cover - network/timeout path
                test_py, nodes, repairs = None, [], 0
                hb_tel["lastError"] = f"{type(exc).__name__}: {exc}"
            total_in += int(hb_tel.get("promptTokens", 0) or 0)
            total_out += int(hb_tel.get("completionTokens", 0) or 0)
            total_reason += int(hb_tel.get("reasoningTokens", 0) or 0)
            total_cached += int(hb_tel.get("cachedTokens", 0) or 0)
            total_cost = round(total_cost + float(hb_tel.get("costUsd", 0.0) or 0.0), 6)
            if hb_tel.get("model"):
                synth_model = str(hb_tel["model"])

            if test_py is None or not nodes:
                last_err = str(hb_tel.get("lastError") or "Head B failed to produce valid regression tests")
                live_rounds.append(
                    {
                        "round": r_idx,
                        "temperature": temp,
                        "reasoningEffort": effort,
                        "headA": {"applied": True, "repairs": 0, "lastError": None},
                        "headB": {"valid": False, "nodeCount": 0, "repairs": repairs, "lastError": last_err},
                        "nopReward": None,
                        "oracleReward": None,
                        "f2pPassed": 0,
                        "f2pTotal": 0,
                    }
                )
                continue

            ora_r = self.verifier.evaluate_patch_in_worktree(
                feature_patch=fix_patch,
                test_feature_py=test_py,
                fail_to_pass_nodes=nodes,
                p2p_files=p2p_files,
                p2p_checksums=p2p_checksums,
                run_p2p=True,
                base_patch=base_patch,
            )
            passed_ok = (
                ora_r.reward == 1.0
                and ora_r.p2p_ok
                and ora_r.f2p_total > 0
                and ora_r.f2p_passed == ora_r.f2p_total
            )
            live_rounds.append(
                {
                    "round": r_idx,
                    "temperature": temp,
                    "reasoningEffort": effort,
                    "headA": {"applied": True, "repairs": 0, "lastError": None},
                    "headB": {"valid": True, "nodeCount": len(nodes), "repairs": repairs, "lastError": None},
                    "nopReward": 0.0,
                    "oracleReward": ora_r.reward,
                    "f2pPassed": ora_r.f2p_passed,
                    "f2pTotal": ora_r.f2p_total,
                }
            )
            if passed_ok:
                bp = TaskBlueprint(
                    contract=contract,
                    difficulty="medium",
                    tags=["python", self.profile.package, contract.dimension, "generated", "bugfix"],
                    feature_patch=fix_patch,
                    test_feature_py=test_py,
                    fail_to_pass=nodes,
                )
                return SynthesisResult(
                    contract=contract,
                    blueprint=bp,
                    feature_patch=fix_patch,
                    test_feature_py=test_py,
                    fail_to_pass=nodes,
                    upstream_check=upstream,
                    novelty_score=1.0,
                    model_used=synth_model,
                    fallback_used=False,
                    latency_ms=int((time.monotonic() - t0) * 1000),
                    repair_attempts=repairs,
                    note="ok",
                    accepted=True,
                    head_a_applied=True,
                    head_b_valid=True,
                    live_rounds=live_rounds,
                    total_prompt_tokens=total_in,
                    total_completion_tokens=total_out,
                    total_reasoning_tokens=total_reason,
                    total_cached_tokens=total_cached,
                    estimated_cost_usd=total_cost,
                )

            failing_names = [n for n, ok in ora_r.f2p_results.items() if not ok]
            last_err = (
                f"oracle on fixed codebase failed: F2P={ora_r.f2p_passed}/{ora_r.f2p_total} "
                f"(failing={failing_names})"
            )
            extra_fb = (
                f"On the fixed codebase, {ora_r.f2p_passed}/{ora_r.f2p_total} tests passed; "
                f"these test names failed against the fixed public API: {', '.join(failing_names)}. "
                "Adjust assertions to match only the exact public API behavior described in the bug report."
            )

        bp_fail = TaskBlueprint(
            contract=contract,
            difficulty="medium",
            tags=["python", self.profile.package, contract.dimension, "generated", "bugfix"],
            feature_patch=fix_patch,
            test_feature_py="",
            fail_to_pass=[],
        )
        return SynthesisResult(
            contract=contract,
            blueprint=bp_fail,
            feature_patch=fix_patch,
            test_feature_py="",
            fail_to_pass=[],
            upstream_check=upstream,
            novelty_score=1.0,
            model_used=synth_model,
            fallback_used=False,
            latency_ms=int((time.monotonic() - t0) * 1000),
            note=last_err,
            accepted=False,
            head_a_applied=True,
            head_b_valid=False,
            rejection_reason=last_err,
            live_rounds=live_rounds,
            total_prompt_tokens=total_in,
            total_completion_tokens=total_out,
            total_reasoning_tokens=total_reason,
            estimated_cost_usd=total_cost,
        )

    def _build_head0_context(self, dimension: VariationDimension) -> str:
        dim_mods = self.profile.dimension_modules().get(dimension, DIMENSION_MODULES[dimension])
        modules = list(dict.fromkeys([*dim_mods, self.profile.public_api_module]))
        sections: list[str] = []
        for rel in modules:
            src = self.cartographer._read_repo_file(rel, ref=self.verifier.base_commit) or ""
            lines: list[str] = [f"### {rel} ({len(src.splitlines())} lines)"]
            try:
                tree = ast.parse(src)
                classes: list[str] = []
                funcs: list[str] = []
                exports: list[str] = []
                for node in tree.body:
                    if isinstance(node, ast.ClassDef):
                        methods = [
                            item.name
                            for item in node.body
                            if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef))
                            and (not item.name.startswith("_") or item.name == "__init__")
                        ]
                        classes.append(f"{node.name}({', '.join(methods[:25])})")
                    elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        if not node.name.startswith("_"):
                            funcs.append(node.name)
                    elif rel == self.profile.public_api_module and isinstance(node, ast.ImportFrom):
                        for alias in node.names:
                            exports.append(alias.asname or alias.name)
                if classes:
                    lines.append("Classes: " + "; ".join(classes))
                if funcs:
                    lines.append("Functions: " + ", ".join(funcs[:35]))
                if exports:
                    lines.append("Public exports: " + ", ".join(sorted(set(exports))))
            except SyntaxError:
                summ = self.cartographer.summarize_module(rel)
                lines.append(f"Classes: {summ.classes} | Functions: {summ.functions}")
            sections.append("\n".join(lines))
        raw_summary = "\n\n".join(sections)
        return ContextBroker.build("head0", {"symbol_summary": raw_summary})["symbol_summary"]

    def propose_contract(
        self,
        dimension: VariationDimension,
        existing_contracts: list[FeatureContract],
        *,
        model_override: str | None = None,
        reasoning_effort: str | None = None,
        temperature: float = 0.4,
        negative_feedback: list[dict] | None = None,
        instruction_style: str = "technical",
        request_context: str | None = None,
        task_type: str = "feature",
        smell_candidate=None,
        client_override=None,
    ) -> ProposalResult:
        """Head 0: propose a novel, additive FeatureContract JSON (feature or refactor) and validate it."""
        t0 = time.monotonic()
        if model_override:
            synth_model = model_override.strip()
        elif resolve_env_provider("head0") not in (None, "minimax"):
            _, synth_model = resolve_role_provider_and_model("head0")
        else:
            synth_model = os.environ.get("MINIMAX_SYNTH_MODEL", "MiniMax-M3").strip()
        effort = _synth_reasoning_effort(reasoning_effort)
        max_toks = _synth_max_tokens(effort)

        client = client_override or self._build_client()
        if client is None:
            return ProposalResult(
                contract=None,
                dimension=dimension,
                passed=False,
                rejection_reason=_missing_client_reason("head0"),
                model_used=synth_model,
                latency_ms=int((time.monotonic() - t0) * 1000),
            )

        ast_summary = self._build_head0_context(dimension)
        do_not_repeat = "\n".join(
            f"- {c.slug} ({c.dimension}): {c.title} | symbols={c.proposed_symbols} | "
            f"api={(c.public_api_contract[0] if c.public_api_contract else '')[:140]}"
            for c in existing_contracts
        ) or "(none)"

        feedback_block = ""
        if negative_feedback:
            fb_lines = "\n".join(
                f"- {fb.get('slug') or '(unnamed)'}: {fb.get('reason') or 'rejected'}"
                for fb in negative_feedback[-12:]
            )
            feedback_block = (
                "\n\nAVOID THESE REJECTED PATTERNS / REVIEWER FEEDBACK:\n"
                f"{fb_lines}"
            )
        dim_profile = self.profile.dimensions.get(dimension)
        dim_mods = list(dim_profile.modules) if dim_profile else DIMENSION_MODULES[dimension]
        allowed_mods = ", ".join(dim_mods)
        dim_behaviour = dim_profile.behaviour if dim_profile else DIMENSION_FAMILIES[dimension]
        pkg_name = self.profile.package
        pkg_dir = f"{self.profile.src_root.rstrip('/')}/{pkg_name}"
        is_business = instruction_style == "business"
        is_refactor = task_type == "refactor"
        req_block = (
            f"\n\nBUSINESS REQUEST TO FULFILL (preserve every requested capability and public name):\n{request_context}\n"
            if request_context
            else ""
        )
        if is_refactor:
            style_schema_fields = (
                f'  "task_type": "refactor",\n'
                f'  "instruction_style": "{instruction_style}",\n'
                '  "interface": ["<exact module.helper(params) signature and return semantics>"],\n'
                '  "acceptance_criteria": ["1. <structural + behavior preservation criterion>", "2. ..."],\n'
            )
            smell_file = getattr(smell_candidate, "target_file", dim_mods[0])
            smell_dotted = smell_file.removeprefix(f"{self.profile.src_root.rstrip('/')}/").removesuffix(".py").replace("/", ".")
            smell_qns = ", ".join(getattr(smell_candidate, "qualnames", []) or []) or "<call_sites>"
            smell_stmts = dict(getattr(smell_candidate, "stmt_counts", {}) or {})
            smell_branches = dict(getattr(smell_candidate, "branch_counts", {}) or {})
            smell_lines = dict(getattr(smell_candidate, "line_counts", {}) or {})
            smell_block = (
                f"Detected smell ({getattr(smell_candidate, 'kind', 'complexity')}): {getattr(smell_candidate, 'summary', '')}\n"
                f"Target file: {smell_file} (dotted module: {smell_dotted})\n"
                f"Call sites to refactor: {smell_qns}\n"
                f"Current AST statement counts: {smell_stmts} | lines: {smell_lines} | branches: {smell_branches}\n\n"
                f"Real source excerpt(s) at {self.verifier.base_commit[:12]}:\n"
                f"{getattr(smell_candidate, 'source_excerpt', ast_summary)}"
            )
            system_prompt = (
                f"You are Head 0 (Refactor Architect) for {self.repo_name} ({self.release_label}, "
                f"commit {self.verifier.base_commit}). Do NOT attempt tool calls or shell commands.\n\n"
                f"Propose ONE clean helper-extraction refactoring ticket resolving the detected AST smell in `{smell_file}` "
                f"without changing any observable external behavior of existing APIs or breaking any existing tests.\n\n"
                "Output ONLY a valid JSON object matching this exact schema:\n"
                "{\n"
                '  "task_id": "<unique-slug>",\n'
                f'  "slug": "{pkg_name}-refactor-<kebab-case-name>",\n'
                '  "title": "<concise refactoring title>",\n'
                f'  "dimension": "{dimension}",\n'
                f"{style_schema_fields}"
                f'  "target_modules": ["{smell_file}"],\n'
                '  "proposed_symbols": ["<new_helper_function_name>"],\n'
                '  "public_api_contract": ["<exact helper signature, parameters, defaults, return semantics>"],\n'
                '  "error_contracts": ["Preserve all existing exception types and messages from the refactored call sites"],\n'
                '  "instruction_md": "<full Markdown refactoring ticket>",\n'
                '  "non_goals": ["<explicitly preserve external behavior; no unrelated changes>"]\n'
                "}\n\n"
                "Strict contract rules:\n"
                f"- task_type MUST be \"refactor\" and dimension MUST be \"{dimension}\".\n"
                f"- target_modules MUST be [\"{smell_file}\"].\n"
                f"- proposed_symbols MUST list 1 new public module-level helper identifier (e.g. `resolve_...` or `normalize_...`, no leading `_`, no dots, not already in `{pkg_name}`).\n"
                f"- interface MUST pin the exact helper signature (`def <helper>(...): ...`) inside `{smell_file}` (dotted module `{smell_dotted}`), AND name the call site(s) (`{smell_qns}`) that must delegate to it.\n"
                "- CRITICAL MUTATION & TESTABILITY DESIGN: Make sure the extracted helper contains real conditional/return logic from the existing call site(s) so that mutations inside the helper break existing callers, AND all behavior can be tested cleanly both structurally and via direct helper calls.\n"
                "- NEVER describe internal implementation steps, control-flow recipes, or internal data structures (e.g., defaultdict) in `instruction_md` — specify ONLY the helper's public signature, parameter semantics, return value, and observable behavior.\n"
                "- NEVER use generic placeholder domains, emails, or dummy tokens anywhere in `instruction_md`; use realistic domain examples like `marshmallow.test` or `docs.palletsprojects.org`.\n"
                "- In `instruction_md`, include sections `## Context`, `## Interface` (fenced helper signature ONLY — code fences are FORBIDDEN outside `## Interface`), `## Call Sites`, `## Acceptance criteria` (exactly 3 crisp, atomic numbered items directly verifiable by `tests/test_feature.py`: 1. exact helper signature/location, 2. call-site delegation & reduced caller AST statement count strictly below the current baseline count without inventing arbitrary tight statement caps, 3. direct helper behavior on specified valid/edge inputs — state existing baseline P2P behavior preservation in `## Context` / `## Grading Rules` rather than as an unmappable numbered AC), and `## Grading Rules` (restrict edits to `{pkg_dir}/` and preserve 100% of existing baseline behavior)."
            )
            user_prompt = (
                f"Target dimension: {dimension}\n{req_block}\n"
                f"{smell_block}\n\n"
                f"DO NOT REPEAT any existing contracts:\n{do_not_repeat}{feedback_block}\n\n"
                "Return ONLY the JSON object."
            )
        else:
            style_schema_fields = (
                '  "instruction_style": "business",\n'
                '  "interface": ["<exact public signature/export name the solver must implement>"],\n'
                '  "acceptance_criteria": ["1. <observable criterion>", "2. ...", "3. ..."],\n'
                if is_business
                else ""
            )
            style_rules = (
                "- instruction_style MUST be \"business\".\n"
                "- interface MUST list every new/modified public symbol with its exact signature.\n"
                "- acceptance_criteria MUST list 4 to 6 crisp, atomic, unambiguous acceptance criteria "
                "(one observable behavior per item; avoid sprawling multi-clause or undocumented composition corners).\n"
                "- instruction_md MUST follow the exact Business template sections in order:\n"
                "  `## Context` -> `## User story` -> `## Acceptance criteria` (4-6 numbered `1. ...` atomic observable items) "
                "-> `## Interface` (fenced signatures only) -> `## Out of scope` -> `## Grading Rules`.\n"
                "- Code fences (```) are STRICTLY FORBIDDEN anywhere outside `## Interface`.\n"
                if is_business
                else f"- End instruction_md with the standard '## Grading Rules' section restricting edits to {pkg_dir}/ only."
            )
            system_prompt = (
                f"You are Head 0 (Contract Proposer) for {self.repo_name} ({self.release_label}, "
                f"commit {self.verifier.base_commit}). Do NOT attempt tool calls or shell commands.\n\n"
                f"Propose ONE novel, additive, pure-stdlib Python feature for the requested variation dimension "
                f"that does NOT already exist in {pkg_name} and does NOT repeat any listed existing contract.\n\n"
                "Output ONLY a valid JSON object matching this exact schema:\n"
                "{\n"
                '  "task_id": "<unique-slug>",\n'
                f'  "slug": "{pkg_name}-<kebab-case-name>",\n'
                '  "title": "<concise feature title>",\n'
                f'  "dimension": "{dimension}",\n'
                f"{style_schema_fields}"
                f'  "target_modules": ["{pkg_dir}/...py"],\n'
                '  "proposed_symbols": ["new_symbol_1"],\n'
                '  "public_api_contract": ["<exact signature, defaults, and return semantics>"],\n'
                '  "error_contracts": ["<exact exception type and message substring>"],\n'
                '  "instruction_md": "<full Markdown specification>",\n'
                '  "non_goals": ["<explicit out-of-scope note>"]\n'
                "}\n\n"
                "Strict contract rules:\n"
                f"- dimension MUST be \"{dimension}\".\n"
                f"- target_modules: 1 to 3 existing files, primarily from [{allowed_mods}] (add {self.profile.public_api_module} only if exporting top-level {pkg_name}.<symbol>).\n"
                f"- proposed_symbols: 1 to 4 plain public Python identifier names (no dots, no leading underscores, not already in {pkg_name}).\n"
                f"- Scope: clean, self-contained, ~40-120 lines of pure stdlib code; zero breaking changes to existing {pkg_name} tests or public API defaults.\n"
                "- instruction_md (500-4500 chars): MUST pin exact symbol names, signatures, parameter defaults, return types/formats, exact exception types and message substrings, decorator/help interactions, and edge cases so two independent engineers (one writing code, one writing pytest tests) will agree 100%.\n"
                "- NEVER refer to 'error_contracts', 'public_api_contract', or 'specified above' inside instruction_md; inline every exception type, message substring, parameter default, and validation rule directly inside instruction_md because downstream judges and solvers see ONLY instruction_md.\n"
                "- NEVER include implementation code, patches, diff markers, or pytest test functions in instruction_md.\n"
                f"{style_rules}"
            )
            user_prompt = (
                f"Target dimension: {dimension}\n"
                f"Behavior family: {dim_behaviour}{req_block}\n\n"
                f"Codebase AST summary at {self.verifier.base_commit[:12]}:\n{ast_summary}\n\n"
                f"DO NOT REPEAT any of these existing contracts (use different symbols, mechanisms, and behaviors):\n"
                f"{do_not_repeat}{feedback_block}\n\n"
                "Return ONLY the JSON object."
            )
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]

        attempts_log: list[dict] = []
        total_in = 0
        total_out = 0
        total_reason = 0
        total_cached = 0
        total_cost = 0.0
        total_retries = 0
        quota_exhausted = False
        last_reason = "Proposal failed"

        for attempt_idx in range(1, 4):
            tel: dict = {}
            try:
                resp = self._create_completion(
                    client,
                    synth_model,
                    messages=messages,
                    temperature=temperature,
                    max_tokens=max_toks,
                    reasoning_effort=effort,
                )
            except Exception as exc:
                last_reason = f"{type(exc).__name__}: {exc}"
                err_retries = int(
                    getattr(exc, "_minimax_retries", 0) or getattr(client, "last_call_retries", 0) or 0
                )
                total_retries += err_retries
                if isinstance(exc, MiniMaxQuotaExhaustedError) or is_minimax_quota_exhausted(exc):
                    quota_exhausted = True
                attempts_log.append(
                    {"attempt": attempt_idx, "passed": False, "errors": [last_reason], "retries": err_retries}
                )
                break

            self._record_completion_telemetry(resp, synth_model, tel, client=client)
            total_retries += int(tel.get("retries", 0) or 0)
            if tel.get("model"):
                synth_model = str(tel["model"])
            total_in += tel.get("promptTokens", 0)
            total_out += tel.get("completionTokens", 0)
            total_reason += tel.get("reasoningTokens", 0)
            total_cached += tel.get("cachedTokens", 0)
            total_cost = round(total_cost + tel.get("costUsd", 0.0), 6)

            raw = resp.choices[0].message.content or ""
            obj, json_err = _extract_json_object(raw)
            errors: list[str] = []
            normalized: FeatureContract | None = None
            raw_slug = ""

            if json_err or obj is None:
                errors = [json_err or "Invalid JSON"]
            else:
                raw_slug = str(obj.get("slug") or "")
                try:
                    if isinstance(obj, dict) and instruction_style == "business":
                        obj.setdefault("instruction_style", "business")
                    if isinstance(obj, dict) and is_refactor:
                        obj.setdefault("task_type", "refactor")
                    parsed = FeatureContract.model_validate(obj)
                except Exception as exc:
                    errors = [f"Schema validation error: {exc}"]
                else:
                    ok, gate_errors, normalized = validate_proposed_contract(
                        parsed,
                        dimension,
                        self.cartographer,
                        existing_contracts,
                        profile=self.profile,
                    )
                    if ok:
                        attempts_log.append(
                            {
                                "attempt": attempt_idx,
                                "slug": normalized.slug,
                                "passed": True,
                                "errors": [],
                                **tel,
                            }
                        )
                        return ProposalResult(
                            contract=normalized,
                            dimension=dimension,
                            passed=True,
                            rejection_reason=None,
                            attempts=attempts_log,
                            model_used=synth_model,
                            prompt_tokens=total_in,
                            completion_tokens=total_out,
                            reasoning_tokens=total_reason,
                            cached_tokens=total_cached,
                            cost_usd=total_cost,
                            latency_ms=int((time.monotonic() - t0) * 1000),
                            retries=total_retries,
                            quota_exhausted=quota_exhausted,
                        )
                    errors = gate_errors

            last_reason = "; ".join(errors)
            attempts_log.append(
                {
                    "attempt": attempt_idx,
                    "slug": raw_slug,
                    "passed": False,
                    "errors": errors,
                    **tel,
                }
            )
            if attempt_idx >= 3:
                break
            messages = messages[:2] + [
                {"role": "assistant", "content": raw},
                {
                    "role": "user",
                    "content": (
                        "Your proposed FeatureContract JSON failed contract validation:\n- "
                        + "\n- ".join(errors)
                        + "\n\nFix all issues above and return ONLY the corrected JSON object."
                    ),
                },
            ]

        return ProposalResult(
            contract=None,
            dimension=dimension,
            passed=False,
            rejection_reason=last_reason,
            attempts=attempts_log,
            model_used=synth_model,
            prompt_tokens=total_in,
            completion_tokens=total_out,
            reasoning_tokens=total_reason,
            cached_tokens=total_cached,
            cost_usd=total_cost,
            latency_ms=int((time.monotonic() - t0) * 1000),
            retries=total_retries,
            quota_exhausted=quota_exhausted,
        )

    def synthesize_contract(
        self,
        contract: FeatureContract,
        *,
        blueprint: TaskBlueprint | None = None,
        demo_mode: bool = False,
        peer_tasks: list[dict] | None = None,
        model_override: str | None = None,
        reasoning_effort: str | None = None,
        p2p_files: list[str] | None = None,
        p2p_checksums: dict[str, str] | None = None,
        judge_feedback_names: str = "",
        head_b_feedback: str = "",
    ) -> SynthesisResult:
        """Run Blind Dual-Head synthesis + resample-once verification on any FeatureContract."""
        t0 = time.monotonic()
        dimension = contract.dimension

        self.cartographer.get_dimension_profile(dimension)
        upstream = self.cartographer.check_upstream_non_existence(
            contract.target_modules,
            contract.proposed_symbols,
            ref=self.profile.default_branch,
        )
        if model_override:
            synth_model = model_override.strip()
        elif resolve_env_provider("head0") not in (None, "minimax"):
            _, synth_model = resolve_role_provider_and_model("head0")
        else:
            synth_model = os.environ.get("MINIMAX_SYNTH_MODEL", "MiniMax-M3").strip()
        effort = _synth_reasoning_effort(reasoning_effort)

        feature_patch = blueprint.feature_patch if blueprint is not None else ""
        test_feature_py = blueprint.test_feature_py if blueprint is not None else ""
        fail_to_pass = list(blueprint.fail_to_pass) if blueprint is not None else []
        fallback_used = True
        accepted = False
        head_a_applied = False
        head_b_valid = False
        rejection_reason: str | None = None
        live_rounds: list[dict] = []
        total_prompt_tokens = 0
        total_completion_tokens = 0
        total_reasoning_tokens = 0
        total_cached_tokens = 0
        estimated_cost_usd = 0.0
        repairs = 0
        total_retries = 0
        quota_exhausted = False
        note = (
            "Verified deterministic contract synthesis"
            if blueprint is not None
            else "Proposed contract awaits live synthesis"
        )

        if not demo_mode:
            client = self._build_client()
            if client is not None:
                try:
                    if p2p_files is None or p2p_checksums is None:
                        if (self.verifier.repo_path / ".git").exists():
                            p2p_files, p2p_checksums, _ = self.verifier.filter_stable_p2p_3x(runs=1)
                        else:
                            p2p_files = p2p_files or []
                            p2p_checksums = p2p_checksums or {}

                    prev_patch_a: str | None = None
                    prev_tests_b: str | None = None
                    prev_nodes_b: list[str] | None = None
                    for round_idx, temp in ((1, 0.1), (2, 0.2)):
                        tel_a: dict = {"attempts": 0, "retries": 0, "promptTokens": 0, "completionTokens": 0, "reasoningTokens": 0, "cachedTokens": 0, "costUsd": 0.0}
                        tel_b: dict = {"attempts": 0, "retries": 0, "promptTokens": 0, "completionTokens": 0, "reasoningTokens": 0, "cachedTokens": 0, "costUsd": 0.0}
                        with ThreadPoolExecutor(max_workers=2) as pool:
                            fut_a = pool.submit(
                                self._synthesize_head_a,
                                client,
                                synth_model,
                                contract,
                                reasoning_effort=effort,
                                temperature=temp,
                                p2p_files=p2p_files,
                                telemetry_out=tel_a,
                                judge_feedback_names=judge_feedback_names,
                            )
                            fut_b = pool.submit(
                                self._synthesize_head_b,
                                client,
                                synth_model,
                                contract,
                                reasoning_effort=effort,
                                temperature=temp,
                                telemetry_out=tel_b,
                                extra_feedback=head_b_feedback,
                            )
                            err_exc: Exception | None = None
                            try:
                                patch_a, rep_a = fut_a.result()
                            except Exception as exc_a:
                                patch_a, rep_a = None, 0
                                err_exc = exc_a
                                tel_a["retries"] = tel_a.get("retries", 0) + int(getattr(exc_a, "_minimax_retries", 0) or 0)
                            try:
                                tests_b, nodes_b, rep_b = fut_b.result()
                            except Exception as exc_b:
                                tests_b, nodes_b, rep_b = None, [], 0
                                if err_exc is None or is_minimax_quota_exhausted(exc_b):
                                    err_exc = exc_b
                                tel_b["retries"] = tel_b.get("retries", 0) + int(getattr(exc_b, "_minimax_retries", 0) or 0)

                        repairs += rep_a + rep_b
                        total_retries += int(tel_a.get("retries", 0) or 0) + int(tel_b.get("retries", 0) or 0)
                        if tel_a.get("model"):
                            synth_model = str(tel_a["model"])
                        elif tel_b.get("model"):
                            synth_model = str(tel_b["model"])
                        total_prompt_tokens += tel_a["promptTokens"] + tel_b["promptTokens"]
                        total_completion_tokens += tel_a["completionTokens"] + tel_b["completionTokens"]
                        total_reasoning_tokens += tel_a["reasoningTokens"] + tel_b["reasoningTokens"]
                        total_cached_tokens += tel_a["cachedTokens"] + tel_b["cachedTokens"]
                        estimated_cost_usd = round(
                            estimated_cost_usd + tel_a["costUsd"] + tel_b["costUsd"], 6
                        )
                        if err_exc is not None:
                            if isinstance(err_exc, MiniMaxQuotaExhaustedError) or is_minimax_quota_exhausted(err_exc):
                                quota_exhausted = True
                            raise err_exc

                        spec = get_task_type_spec(getattr(contract, "task_type", "feature"))
                        a_ok = patch_a is not None
                        b_ok = tests_b is not None and spec.f2p_min <= len(nodes_b) <= spec.f2p_max
                        head_a_applied = head_a_applied or a_ok
                        head_b_valid = head_b_valid or b_ok

                        round_rec: dict = {
                            "round": round_idx,
                            "temperature": temp,
                            "reasoningEffort": effort,
                            "headA": {
                                "applied": a_ok,
                                "repairs": rep_a,
                                **tel_a,
                            },
                            "headB": {
                                "valid": b_ok,
                                "nodeCount": len(nodes_b),
                                "repairs": rep_b,
                                **tel_b,
                            },
                            "nopReward": None,
                            "oracleReward": None,
                            "f2pPassed": 0,
                            "f2pTotal": len(nodes_b),
                            "p2pOk": None,
                            "accepted": False,
                            "rejectionReason": None,
                        }

                        # Evaluate primary round pair and (on round 2) any 100%-blind cross-pairs
                        candidate_pairs: list[tuple[str, str, list[str], bool]] = []
                        if a_ok and b_ok:
                            assert patch_a is not None and tests_b is not None
                            candidate_pairs.append((patch_a, tests_b, nodes_b, False))
                        if round_idx == 2:
                            if prev_patch_a is not None and b_ok:
                                assert tests_b is not None
                                candidate_pairs.append((prev_patch_a, tests_b, nodes_b, True))
                            if a_ok and prev_tests_b is not None and prev_nodes_b is not None:
                                assert patch_a is not None
                                candidate_pairs.append((patch_a, prev_tests_b, prev_nodes_b, True))

                        if round_idx == 1:
                            if a_ok:
                                prev_patch_a = patch_a
                            if b_ok:
                                prev_tests_b = tests_b
                                prev_nodes_b = nodes_b

                        if candidate_pairs:
                            matched_cross = False
                            extra_files = (
                                {"fb_structure.py": _fb_structure_source()}
                                if get_task_type_spec(getattr(contract, "task_type", "feature")).requires_fb_structure
                                else None
                            )
                            for idx_cp, (cand_patch, cand_tests, cand_nodes, is_cross) in enumerate(candidate_pairs):
                                nop_r = self.verifier.evaluate_patch_in_worktree(
                                    None, cand_tests, cand_nodes, p2p_files, p2p_checksums, run_p2p=False,
                                    extra_test_files=extra_files,
                                )
                                ora_r = self.verifier.evaluate_patch_in_worktree(
                                    cand_patch,
                                    cand_tests,
                                    cand_nodes,
                                    p2p_files,
                                    p2p_checksums,
                                    run_p2p=not bool(p2p_files),
                                    extra_test_files=extra_files,
                                )
                                if idx_cp == 0 or (nop_r.reward == 0.0 and ora_r.reward == 1.0):
                                    round_rec["nopReward"] = nop_r.reward
                                    round_rec["oracleReward"] = ora_r.reward
                                    round_rec["f2pPassed"] = ora_r.f2p_passed
                                    round_rec["f2pTotal"] = ora_r.f2p_total
                                    round_rec["p2pOk"] = ora_r.p2p_ok
                                    round_rec["f2pResults"] = ora_r.f2p_results
                                if nop_r.reward == 0.0 and ora_r.reward == 1.0:
                                    round_rec["accepted"] = True
                                    if is_cross:
                                        round_rec["crossPair"] = True
                                    live_rounds.append(round_rec)
                                    feature_patch = cand_patch
                                    test_feature_py = cand_tests
                                    fail_to_pass = cand_nodes
                                    fallback_used = False
                                    accepted = True
                                    rejection_reason = None
                                    cross_tag = " (blind 2x2 cross-pair)" if is_cross else ""
                                    note = (
                                        f"Live Blind Dual-Head synthesis verified on round {round_idx}{cross_tag} "
                                        f"({synth_model}, reasoning={effort}, nop=0.0, oracle=1.0, "
                                        f"F2P={ora_r.f2p_passed}/{ora_r.f2p_total})"
                                    )
                                    matched_cross = True
                                    break
                            if matched_cross:
                                break

                            rejection_reason = (
                                f"round {round_idx} heads disagreed "
                                f"(nop={round_rec['nopReward']}, oracle={round_rec['oracleReward']}, "
                                f"F2P={round_rec['f2pPassed']}/{round_rec['f2pTotal']}, p2p_ok={round_rec['p2pOk']})"
                            )
                            round_rec["rejectionReason"] = rejection_reason
                            live_rounds.append(round_rec)
                            if round_idx == 2:
                                note = (
                                    "Live synthesis rejected after resample "
                                    f"({rejection_reason})"
                                )
                        else:
                            parts: list[str] = []
                            if not a_ok:
                                parts.append(f"Head A failed: {tel_a.get('lastError') or 'unknown error'}")
                            if not b_ok:
                                parts.append(f"Head B failed: {tel_b.get('lastError') or 'unknown error'}")
                            rejection_reason = f"round {round_idx}: " + " | ".join(parts)
                            round_rec["rejectionReason"] = rejection_reason
                            live_rounds.append(round_rec)
                            if round_idx == 2:
                                note = (
                                    "Live synthesis rejected after resample "
                                    f"({rejection_reason})"
                                )
                except Exception as exc:
                    if isinstance(exc, MiniMaxQuotaExhaustedError) or is_minimax_quota_exhausted(exc):
                        quota_exhausted = True
                    rejection_reason = f"{type(exc).__name__}: {exc}"
                    note = f"Synthesis fallback ({type(exc).__name__}: {exc})"
            elif blueprint is None:
                missing_msg = _missing_client_reason("head0")
                rejection_reason = missing_msg
                note = f"Synthesis unavailable ({missing_msg})"

        novelty = (
            self.cartographer.pairwise_novelty(
                feature_patch,
                contract.target_modules,
                dimension,
                peer_tasks or [],
            )
            if feature_patch.strip()
            else 0.0
        )
        dim_tag = "param-types" if dimension == "param_types" else dimension
        resolved_bp = blueprint or TaskBlueprint(
            contract=contract,
            difficulty="medium",
            tags=[self.profile.language, self.profile.package, dim_tag, "generated"],
            feature_patch=feature_patch,
            test_feature_py=test_feature_py,
            fail_to_pass=fail_to_pass,
        )
        latency_ms = int((time.monotonic() - t0) * 1000)
        return SynthesisResult(
            contract=contract,
            blueprint=resolved_bp,
            feature_patch=feature_patch,
            test_feature_py=test_feature_py,
            fail_to_pass=fail_to_pass,
            upstream_check=upstream,
            novelty_score=novelty,
            model_used=synth_model,
            fallback_used=fallback_used,
            latency_ms=latency_ms,
            repair_attempts=repairs,
            note=note,
            accepted=accepted,
            head_a_applied=head_a_applied,
            head_b_valid=head_b_valid,
            rejection_reason=rejection_reason,
            live_rounds=live_rounds,
            total_prompt_tokens=total_prompt_tokens,
            total_completion_tokens=total_completion_tokens,
            total_reasoning_tokens=total_reasoning_tokens,
            total_cached_tokens=total_cached_tokens,
            estimated_cost_usd=estimated_cost_usd,
            retries=total_retries,
            quota_exhausted=quota_exhausted,
        )

    def synthesize(
        self,
        dimension: VariationDimension,
        demo_mode: bool = True,
        peer_tasks: list[dict] | None = None,
        *,
        model_override: str | None = None,
        reasoning_effort: str | None = None,
        p2p_files: list[str] | None = None,
        p2p_checksums: dict[str, str] | None = None,
        judge_feedback_names: str = "",
    ) -> SynthesisResult:
        bp = BLUEPRINTS[dimension]
        return self.synthesize_contract(
            bp.contract,
            blueprint=bp,
            demo_mode=demo_mode,
            peer_tasks=peer_tasks,
            model_override=model_override,
            reasoning_effort=reasoning_effort,
            p2p_files=p2p_files,
            p2p_checksums=p2p_checksums,
        )

    def _allowed_eval_modules(self, fallback_modules: list[str]) -> list[str]:
        """List all Python modules under `<src_root>/<package>/` at base_commit."""
        pkg_prefix = f"{self.profile.src_root.rstrip('/')}/{self.profile.package}"
        if (self.verifier.repo_path / ".git").exists():
            proc = subprocess.run(
                [
                    "git",
                    "-C",
                    str(self.verifier.repo_path),
                    "ls-tree",
                    "-r",
                    "--name-only",
                    self.verifier.base_commit,
                    "--",
                    pkg_prefix,
                ],
                capture_output=True,
                text=True,
                timeout=10,
            )
            if proc.returncode == 0:
                py_files = sorted(
                    ln.strip()
                    for ln in proc.stdout.splitlines()
                    if ln.strip().endswith(".py")
                )
                if py_files:
                    return py_files
        return list(fallback_modules)

    def run_candidate_eval(
        self,
        task_detail: TaskPackageDetail,
        candidate_model: str = "MiniMax-M3.1-Flash",
        demo_mode: bool = True,
        seed_record: dict | None = None,
        p2p_files: list[str] | None = None,
        p2p_checksums: dict[str, str] | None = None,
        reasoning_effort: str | None = None,
        usage_out: dict | None = None,
        base_patch: str | None = None,
    ) -> EvalRunResponse:
        """Evaluate a candidate coding model against a Harbor task (10s timeout + honest fallback).

        `usage_out`, if given, is filled with the reasoning effort, harness ID, token usage and
        estimated cost of the live call (left with only effort/harness when no live call ran).
        """
        t0 = time.monotonic()
        effort = _eval_reasoning_effort(reasoning_effort)
        if usage_out is not None:
            usage_out["reasoningEffort"] = effort
            usage_out["evalHarness"] = "v3-edit-blocks"

        def _fallback_response(
            patch_diff: str | None = None, reason: str | None = None
        ) -> EvalRunResponse:
            """Replay a RECORDED real MiniMax eval from the seed; never invent a score."""
            rec = seed_record or {}
            if not (
                rec.get("candidatePatch")
                and rec.get("evalFallbackUsed") is False
                and rec.get("minimaxReward") is not None
            ):
                raise NoRecordedEvalError(
                    f"No recorded MiniMax eval for {task_detail.taskId}"
                    + (f" (live call: {reason})" if reason else "")
                    + "; set MINIMAX_API_KEY and run `python -m backend.cli validate --eval "
                    "--export-seed seed/demo-data.json` to record one."
                )
            f2p_total = task_detail.validation.f2pTotal
            reward = float(rec["minimaxReward"])
            f2p_passed = rec.get("evalF2pPassed")
            if not isinstance(f2p_passed, int):
                f2p_passed = min(f2p_total, max(0, round(reward * f2p_total)))
            return EvalRunResponse(
                taskId=task_detail.taskId,
                reward=reward,
                f2pPassed=f2p_passed,
                f2pTotal=f2p_total,
                p2pPassed=task_detail.validation.p2pPassed if reward > 0 else 0,
                p2pTotal=task_detail.validation.p2pTotal,
                patchDiff=rec["candidatePatch"],
                latencyMs=max(1, int((time.monotonic() - t0) * 1000)),
                modelUsed=rec.get("evalModel") or candidate_model,
                fallbackUsed=True,
            )

        if demo_mode:
            return _fallback_response()

        eval_env_prov = resolve_env_provider("eval")
        if eval_env_prov not in (None, "minimax") and candidate_model in ("", "MiniMax-M3.1-Flash"):
            _, candidate_model = resolve_role_provider_and_model("eval")

        try:
            client = self._build_client("eval")
        except TypeError:
            client = self._build_client()
        if client is None:
            return _fallback_response(reason=_missing_client_reason("eval"))

        try:
            eff_base_patch = base_patch if base_patch is not None else getattr(task_detail, "basePatch", None)
            excerpts = self._read_module_excerpts(
                task_detail.targetModules,
                max_chars=_eval_context_chars(),
                hint_text=task_detail.instructionMd,
                base_patch=eff_base_patch,
            )
            cand_ctx = ContextBroker.build(
                "candidate",
                {
                    "instruction": task_detail.instructionMd,
                    "source_excerpt": excerpts,
                },
                secrets={
                    "tests": task_detail.testFeaturePy,
                    "reference_patch": task_detail.featurePatch,
                },
                base_source=excerpts,
            )
            pkg_dir = f"{self.profile.src_root.rstrip('/')}/{self.profile.package}/"
            resp = client.chat.completions.create(
                model=candidate_model,
                messages=[
                    {
                        "role": "system",
                        "content": (
                            f"You are solving a feature benchmark on {self.repo_name} {self.release_label} "
                            f"(commit {task_detail.baseCommit}). Do NOT attempt tool calls, shell commands, "
                            "or file reads—all required line-numbered source excerpts are already provided. "
                            f"Do NOT emit a unified git diff or apply_patch syntax. Do NOT modify {self.profile.tests_root.rstrip('/')}/.\n\n"
                            "Output ONLY search/replace edit blocks using this exact format:\n"
                            "FILE: <relative/path.py>\n"
                            "<<<<<<< SEARCH\n"
                            "<exact unmodified source lines with exact indentation>\n"
                            "=======\n"
                            "<replacement source lines>\n"
                            ">>>>>>> REPLACE\n\n"
                            "Rules:\n"
                            f"- Only edit files under `{pkg_dir}`.\n"
                            "- The source excerpts below are prefixed `N: ` with line numbers; NEVER include "
                            "the `N: ` prefix inside SEARCH or REPLACE blocks.\n"
                            "- Include at least 3 unchanged context lines in each SEARCH block so every match is unique.\n"
                            "- Multiple edit blocks per file are allowed (repeat the `<<<<<<< SEARCH ... >>>>>>> REPLACE` block "
                            "or repeat `FILE: <path>`)."
                        ),
                    },
                    {
                        "role": "user",
                        "content": (
                            f"{cand_ctx['instruction']}\n\n"
                            f"Allowed target modules: {', '.join(task_detail.targetModules)}\n\n"
                            f"Line-numbered target module sources:\n{cand_ctx['source_excerpt']}\n\n"
                            "Return ONLY `FILE:` + `<<<<<<< SEARCH / ======= / >>>>>>> REPLACE` edit blocks "
                            "implementing the full specification."
                        ),
                    },
                ],
                temperature=0.1,
                max_tokens=_eval_max_tokens(effort),
                reasoning_effort=effort,
            )
            finish = getattr(resp.choices[0], "finish_reason", None)
            served_eval_model = str(getattr(resp, "model", None) or candidate_model)
            if usage_out is not None:
                usage = getattr(resp, "usage", None)
                prompt_toks = int(getattr(usage, "prompt_tokens", 0) or 0)
                completion_toks = int(getattr(usage, "completion_tokens", 0) or 0)
                cached_toks = extract_cached_tokens(usage)
                details = getattr(usage, "completion_tokens_details", None)
                usage_out.update(
                    finishReason=finish,
                    modelUsed=served_eval_model,
                    maxTokens=_eval_max_tokens(effort),
                    promptTokens=prompt_toks,
                    completionTokens=completion_toks,
                    reasoningTokens=int(getattr(details, "reasoning_tokens", 0) or 0),
                    cachedTokens=cached_toks,
                    apiLatencyMs=max(1, int((time.monotonic() - t0) * 1000)),
                    costUsd=estimate_cost_usd(
                        prompt_toks,
                        completion_toks,
                        model=served_eval_model,
                        cached_tokens=cached_toks,
                    ),
                )
            raw = resp.choices[0].message.content or ""
            edits, parse_err = parse_search_replace_blocks(raw)
            if parse_err or not edits:
                return _fallback_response(
                    reason=f"no edit blocks in reply (finish_reason={finish})"
                )

            if p2p_files is None or p2p_checksums is None:
                if (self.verifier.repo_path / ".git").exists():
                    p2p_files, p2p_checksums, _ = self.verifier.filter_stable_p2p_3x(runs=1)
                else:
                    return _fallback_response(raw)

            allowed_py_files = self._allowed_eval_modules(list(task_detail.targetModules))
            cand_patch, apply_err = self._apply_edit_blocks_in_worktree(
                edits,
                allowed_modules=allowed_py_files,
                p2p_files=None,
                base_patch=eff_base_patch,
            )
            if cand_patch is None:
                if apply_err and (
                    apply_err.startswith("SyntaxError") or apply_err.startswith("Import error")
                ):
                    outcome = "applied; syntax/import error"
                else:
                    outcome = "patch did not apply"
                first_err = next(
                    (ln.strip() for ln in (apply_err or "").splitlines() if ln.strip()),
                    None,
                )
                if usage_out is not None:
                    usage_out.update(outcome=outcome, applyError=first_err)
                return EvalRunResponse(
                    taskId=task_detail.taskId,
                    reward=0.0,
                    f2pPassed=0,
                    f2pTotal=task_detail.validation.f2pTotal,
                    p2pPassed=0,
                    p2pTotal=len(p2p_files) or task_detail.validation.p2pTotal,
                    patchDiff=raw,
                    latencyMs=max(1, int((time.monotonic() - t0) * 1000)),
                    modelUsed=served_eval_model,
                    fallbackUsed=False,
                )

            extra_eval_files = (
                {"fb_structure.py": _fb_structure_source()}
                if getattr(task_detail, "taskType", None) == "refactor"
                else None
            )
            res = self.verifier.evaluate_patch_in_worktree(
                feature_patch=cand_patch,
                test_feature_py=task_detail.testFeaturePy,
                fail_to_pass_nodes=task_detail.failToPass,
                p2p_files=p2p_files,
                p2p_checksums=p2p_checksums,
                run_p2p=True,
                fuzzy_apply=False,
                base_patch=eff_base_patch,
                extra_test_files=extra_eval_files,
            )
            if usage_out is not None:
                outcome, apply_error = _classify_eval_outcome(res)
                usage_out.update(outcome=outcome, applyError=apply_error)
            return EvalRunResponse(
                taskId=task_detail.taskId,
                reward=res.reward,
                f2pPassed=res.f2p_passed,
                f2pTotal=res.f2p_total,
                p2pPassed=res.p2p_passed if res.p2p_ok else 0,
                p2pTotal=res.p2p_total or task_detail.validation.p2pTotal,
                patchDiff=cand_patch,
                latencyMs=max(1, int((time.monotonic() - t0) * 1000)),
                modelUsed=served_eval_model,
                fallbackUsed=False,
            )
        except NoRecordedEvalError:
            raise
        except Exception as exc:  # timeout, HTTP error, bad reply: replay a recorded run or refuse
            return _fallback_response(reason=type(exc).__name__)
