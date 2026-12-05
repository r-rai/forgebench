"""9.6 Judge agent: rubric-guided quality evaluation with citations, grounding map, and H2 contradiction check."""

from __future__ import annotations

import ast
import hashlib
import json
import pathlib
import re
from dataclasses import dataclass, field
from typing import Any, Callable

from backend.factory.governance.access import ContextBroker
from backend.factory.governance.modes import load_modes
from backend.factory.providers import ProviderCallResult, ProviderRegistry
from backend.factory.synthesizer import _extract_json_object

from .schemas import JudgeFeedbackItem, JudgeGroundingItem, JudgeOutput
from .trusted_facts import render_trusted_facts

RUBRIC_PATH = pathlib.Path(__file__).resolve().parent / "rubric.json"


def load_rubric(path: pathlib.Path | None = None) -> dict[str, Any]:
    target = path or RUBRIC_PATH
    return json.loads(target.read_text(encoding="utf-8"))


def rubric_sha256(path: pathlib.Path | None = None) -> str:
    rubric = load_rubric(path)
    canonical = json.dumps(rubric, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def extract_test_function_names(test_source: str) -> set[str]:
    """Extract top-level and class test_* function names from Python test source."""
    try:
        tree = ast.parse(test_source)
    except SyntaxError:
        return set(re.findall(r"def\s+(test_[A-Za-z0-9_]+)\s*\(", test_source))
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test_"):
            names.add(node.name)
    return names


def extract_requirements(instruction_md: str) -> list[str]:
    """Extract numbered acceptance criteria, spec lines, or reproduction steps from instruction_md."""
    reqs: list[str] = []
    in_section = False
    for raw in instruction_md.splitlines():
        line = raw.strip()
        if line.startswith("## "):
            hdr = line[3:].strip().lower()
            in_section = hdr in {
                "acceptance criteria",
                "steps to reproduce",
                "expected",
                "requirements",
                "specification",
            }
            continue
        if line.startswith("# "):
            continue
        m_ac = re.match(r"^(AC\d+)\b", line, re.IGNORECASE)
        if m_ac:
            reqs.append(m_ac.group(1).upper())
            continue
        m_num = re.match(r"^(\d+)\.\s+\S+", line)
        if m_num and (in_section or "## acceptance criteria" not in instruction_md.lower()):
            reqs.append(f"AC{m_num.group(1)}" if "acceptance" in instruction_md.lower() else f"REQ{m_num.group(1)}")
    return reqs


def verify_citations(
    feedback: list[JudgeFeedbackItem],
    instruction: str,
    tests: str,
    reference_patch: str,
) -> tuple[list[JudgeFeedbackItem], list[JudgeFeedbackItem]]:
    """9.6 deterministic citation check: keep items with valid exact quote or existing test name."""
    test_names = extract_test_function_names(tests)
    haystacks = (instruction, tests, reference_patch)
    valid: list[JudgeFeedbackItem] = []
    dropped: list[JudgeFeedbackItem] = []

    for item in feedback:
        quote_ok = bool(item.quote.strip()) and any(item.quote in h for h in haystacks)
        test_ok = bool(item.test.strip()) and (item.test.strip() in test_names or item.test.strip().split("::")[-1] in test_names)
        if quote_ok or test_ok:
            valid.append(item)
        else:
            dropped.append(item)
    return valid, dropped


_FAIL_CLAIM_RE = re.compile(
    r"\b(?:tests?\s+fail(?:s|ed|ing)?|f2p\s+fail(?:s|ed)?|oracle\s+fail(?:s|ed)?|"
    r"breaks?\s+existing\s+tests|p2p\s+(?:fails?|regression))\b",
    re.IGNORECASE,
)
_NO_TEST_CLAIM_RE = re.compile(
    r"\b(?:no\s+test\s+covers?|not\s+tested|missing\s+test\s+for)\s+([A-Za-z0-9_.-]+)",
    re.IGNORECASE,
)
_NO_MUTANTS_CLAIM_RE = re.compile(
    r"\b(?:0\s+mutants?\s+killed|no\s+mutants?\s+killed|all\s+mutants?\s+survived)\b",
    re.IGNORECASE,
)


def check_trusted_facts_contradictions(
    feedback: list[JudgeFeedbackItem],
    gate_report: dict[str, Any],
    grounding: list[JudgeGroundingItem],
) -> tuple[list[JudgeFeedbackItem], list[dict[str, Any]]]:
    """H2 contradiction check: drop feedback items asserting claims contradicted by gate_report or grounding."""
    oracle_ok = float(gate_report.get("oracleReward", 0.0) or 0.0) == 1.0
    p2p_total = int(gate_report.get("p2pTotal", 0) or 0)
    p2p_passed = int(gate_report.get("p2pPassed", 0) or 0)
    p2p_ok = p2p_total > 0 and p2p_passed == p2p_total
    mutants_killed = int(gate_report.get("mutantsKilled", 0) or 0)

    grounded_reqs = {
        g.requirement.strip().lower(): [t.split("::")[-1] for t in g.tests]
        for g in grounding
        if g.tests
    }

    kept: list[JudgeFeedbackItem] = []
    contradictions: list[dict[str, Any]] = []
    for item in feedback:
        issue = item.issue
        reason: str | None = None
        if oracle_ok and p2p_ok and _FAIL_CLAIM_RE.search(issue):
            reason = "contradicts_trusted_fact: gates proved oracle=1.0 and all P2P pass"
        elif mutants_killed > 0 and _NO_MUTANTS_CLAIM_RE.search(issue):
            reason = f"contradicts_trusted_fact: gates proved {mutants_killed} mutants killed"
        else:
            m = _NO_TEST_CLAIM_RE.search(issue)
            if m:
                claimed_req = m.group(1).strip().lower()
                if claimed_req in grounded_reqs:
                    reason = f"contradicts_trusted_fact: grounding links {claimed_req} to {grounded_reqs[claimed_req]}"

        if reason:
            contradictions.append({"item": item.model_dump(), "reason": reason})
        else:
            kept.append(item)

    return kept, contradictions


@dataclass
class GroundingCheckResult:
    valid_entries: list[JudgeGroundingItem] = field(default_factory=list)
    invalid_entries: list[JudgeGroundingItem] = field(default_factory=list)
    ungrounded_tests: list[str] = field(default_factory=list)
    untested_requirements: list[str] = field(default_factory=list)
    traceability_capped: bool = False


_QUOTE_CHAR_MAP = str.maketrans(
    {"`": None, "*": None, "‘": "'", "’": "'", "“": '"', "”": '"'}
)


def _normalize_quote_text(text: str) -> str:
    """Normalize markdown formatting for quote matching: drop backticks/emphasis, fold quotes, whitespace, case."""
    return " ".join(text.translate(_QUOTE_CHAR_MAP).split()).casefold()


def verify_grounding_map(
    grounding: list[JudgeGroundingItem],
    instruction: str,
    tests: str,
) -> GroundingCheckResult:
    """9.6 deterministic grounding map verifier: caps traceability <= 2 on ungrounded tests or untested reqs.

    Quotes must appear in the instruction after markdown normalization (backticks, `*` emphasis,
    curly quotes, whitespace and case), so a Judge that drops inline-code backticks is not
    treated as citing text that is absent.
    """
    test_names = extract_test_function_names(tests)
    requirements = extract_requirements(instruction)
    norm_instruction = _normalize_quote_text(instruction)

    valid_entries: list[JudgeGroundingItem] = []
    invalid_entries: list[JudgeGroundingItem] = []
    covered_tests: set[str] = set()
    covered_reqs: set[str] = set()

    for g in grounding:
        quote_ok = (not g.quote.strip()) or (_normalize_quote_text(g.quote) in norm_instruction)
        norm_tests = [t.split("::")[-1] for t in g.tests if t.strip()]
        tests_exist = bool(norm_tests) and all(t in test_names for t in norm_tests)
        if quote_ok and tests_exist:
            valid_entries.append(g)
            covered_tests.update(norm_tests)
            covered_reqs.add(g.requirement.strip().upper())
        else:
            invalid_entries.append(g)

    ungrounded = sorted(test_names - covered_tests) if test_names else []
    untested: list[str] = []
    if requirements:
        req_set = {r.upper() for r in requirements}
        # Match either exact AC1/REQ1 or numeric suffix match
        for req in requirements:
            ru = req.upper()
            num = re.sub(r"^[A-Z]+", "", ru)
            if ru not in covered_reqs and not any(c.endswith(num) and num for c in covered_reqs):
                untested.append(req)

    capped = bool(ungrounded or untested)
    return GroundingCheckResult(
        valid_entries=valid_entries,
        invalid_entries=invalid_entries,
        ungrounded_tests=ungrounded,
        untested_requirements=untested,
        traceability_capped=capped,
    )


def rewrite_feedback_blind_safe(feedback: list[JudgeFeedbackItem]) -> list[dict[str, str]]:
    """9.6 / G2: rewrite Head A feedback as names-only (criterion + test name), never leaking test code."""
    rewritten: list[dict[str, str]] = []
    for item in feedback:
        if item.target == "headA":
            test_name = item.test.split("::")[-1] if item.test else ""
            rewritten.append(
                {
                    "target": "headA",
                    "criterion": item.criterion,
                    "test": test_name,
                    "issue": (
                        f"Criterion '{item.criterion}' failed verification"
                        + (f" on test '{test_name}'" if test_name else "")
                        + "."
                    ),
                }
            )
        else:
            rewritten.append(item.model_dump())
    return rewritten


@dataclass
class JudgeEvalResult:
    ok: bool
    output: JudgeOutput | None
    citations_valid: bool
    grounding_check: GroundingCheckResult | None = None
    contradictions_dropped: list[dict[str, Any]] = field(default_factory=list)
    dropped_citations: list[dict[str, Any]] = field(default_factory=list)
    rubric_sha256: str = ""
    provider: str = ""
    model: str = ""
    calibrated: bool = False
    cost_usd: float = 0.0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    latency_ms: int = 0
    artifacts_shown: list[dict[str, str]] = field(default_factory=list)
    blindness_check: str = "pass"
    hops: list[dict[str, str]] = field(default_factory=list)
    error: str | None = None


class JudgeAgent:
    """Rubric-backed Judge agent with deterministic citation, contradiction, and grounding checks."""

    def __init__(
        self,
        registry: ProviderRegistry | None = None,
        modes: dict[str, Any] | None = None,
        cards_dir: pathlib.Path | None = None,
        rubric_path: pathlib.Path | None = None,
    ) -> None:
        self.modes = modes or load_modes()
        self.registry = registry or ProviderRegistry(modes=self.modes)
        self.cards_dir = cards_dir
        self.rubric_path = rubric_path

    def _format_rubric_block(self) -> tuple[str, str]:
        rubric = load_rubric(self.rubric_path)
        sha = rubric_sha256(self.rubric_path)
        lines = [f"Rubric note: {rubric['note']}", ""]
        for cname, cdata in rubric["criteria"].items():
            lines.append(f"### {cname}: {cdata['question']}")
            for score in ("1", "3", "5"):
                lines.append(f"- Score {score}: {cdata['definitions'][score]}")
            lines.append("")
        return "\n".join(lines), sha

    def evaluate(
        self,
        *,
        instruction: str,
        tests: str,
        reference_patch: str,
        gate_report: dict[str, Any],
        task_type: str = "feature",
        instruction_style: str = "technical",
        router_brief: str = "",
        sub_cap_bucket: str | None = None,
        temperature: float = 0.0,
        override_chain: list[str] | None = None,
        call_fn: Callable[[list[dict[str, str]], float], ProviderCallResult] | None = None,
    ) -> JudgeEvalResult:
        rubric_text, r_sha = self._format_rubric_block()
        trusted_facts = render_trusted_facts(
            {
                "task_type": task_type,
                "instruction_style": instruction_style,
                "gate_report": gate_report,
            }
        )

        artifacts: dict[str, str] = {
            "instruction": instruction,
            "tests": tests,
            "reference_patch": reference_patch,
            "gate_report": json.dumps(gate_report, sort_keys=True),
            "trusted_facts": trusted_facts,
        }
        if router_brief:
            artifacts["router_brief"] = router_brief

        req_ids = extract_requirements(instruction)
        test_fn_names = sorted(extract_test_function_names(tests))

        broker_ctx = ContextBroker.build("judge", artifacts, cards_dir=self.cards_dir)
        schema_json = json.dumps(JudgeOutput.model_json_schema(), indent=2)

        meta_blocks: list[str] = []
        if req_ids:
            meta_blocks.append(f"## Extracted Requirement IDs\n{', '.join(req_ids)}")
        if test_fn_names:
            meta_blocks.append(f"## Extracted Test Functions\n{', '.join(test_fn_names)}")
        meta_section = ("\n\n".join(meta_blocks) + "\n\n") if meta_blocks else ""

        messages: list[dict[str, str]] = [
            {
                "role": "system",
                "content": (
                    "You are the ForgeBench Quality Judge.\n"
                    f"{rubric_text}\n"
                    "Evaluation rules:\n"
                    "1. Citations: Every feedback item MUST include an exact substring `quote` from the instruction, tests, or patch, or an existing `test` function name.\n"
                    "2. Grounding: In `grounding[]`, map every genuinely backed requirement (using the exact requirement IDs listed in Extracted Requirement IDs when present, e.g. `REQ1`, `REQ2`, `AC1`, and exact `test_*` function names). Do NOT fabricate a mapping for a test whose assertion is missing from or only vaguely hinted at in the instruction — leave ungrounded tests unmapped.\n"
                    "3. Traceability: If any `test_*` asserts behavior, parameters, or error conditions missing from the instruction (or a stated requirement lacks any test), score `traceability <= 2` and set `verdict = \"revise\"`. For `task_type == \"refactor\"`, behavior-preservation criteria about the existing repository test suite passing unchanged are verified by the Trusted Facts P2P suite — do NOT penalize `traceability` or file feedback claiming `tests/test_feature.py` fails to re-test the baseline P2P suite.\n"
                    "4. Leakage: Compare `instruction` against `reference_patch` — flag `leakage <= 2` and `verdict = \"revise\"` ONLY for genuine solution leakage (pasted patch code lines, private internal helper names not part of the public API/contract, or step-by-step implementation recipes). Public API signatures, standard repository base classes/conventions (e.g. `click.ParamType`, `marshmallow.validate.Validator`), and explicit behavioral error contracts are NOT leakage.\n"
                    "5. Clarity: If `instruction` uses vague wording (e.g. \"appropriately\", \"as expected\", \"special cases\") for an edge case or error behavior specifically asserted in `tests`, score `clarity <= 2` and set `verdict = \"revise\"`.\n"
                    "6. Type fit: For `task_type == \"refactor\"`, extracting a single named helper function specified in `## Interface` and testing it directly while keeping all existing external caller behavior 100% unchanged IS expected and valid (`type_fit >= 4`). Score `type_fit = 1` and set `verdict = \"reject\"` ONLY if a refactor alters existing external behavior or adds an unrelated user-facing feature (e.g., new CLI flags/options/classes/field parameters), OR if a `feature`/`bugfix` task is actually a pure refactor.\n"
                    "7. Clean tasks: When all 6 criteria are genuinely strong (>= 4) and every requirement and test is grounded, return `verdict = \"accept\"` with all scores >= 4.\n"
                    f"Return ONLY valid JSON matching:\n{schema_json}"
                ),
            },
            {
                "role": "user",
                "content": (
                    f"{broker_ctx['trusted_facts']}\n\n"
                    + meta_section
                    + (f"## Router brief\n{broker_ctx['router_brief']}\n\n" if "router_brief" in broker_ctx else "")
                    + f"## Instruction\n{broker_ctx['instruction']}\n\n"
                    + f"## Tests (tests/test_feature.py)\n```python\n{broker_ctx['tests']}\n```\n\n"
                    + f"## Reference patch\n```diff\n{broker_ctx['reference_patch']}\n```"
                ),
            },
        ]

        total_cost = 0.0
        total_in = 0
        total_out = 0
        total_lat = 0
        last_provider = ""
        last_model = ""
        all_hops: list[dict[str, str]] = []
        last_err: str | None = None

        for attempt in range(2):
            if call_fn is not None:
                res = call_fn(messages, temperature)
            else:
                res = self.registry.call_role(
                    "judge",
                    messages,
                    task_type=task_type,
                    sub_cap_bucket=sub_cap_bucket,
                    temperature=temperature,
                    json_mode=True,
                    timeout_sec=240.0,
                    override_chain=override_chain,
                )
            total_cost = round(total_cost + res.cost_usd, 6)
            total_in += res.prompt_tokens
            total_out += res.completion_tokens
            total_lat += res.latency_ms
            last_provider = res.provider
            last_model = res.model
            all_hops.extend({"provider": h.provider, "model": h.model, "status": h.status, "reason": h.reason} for h in res.hops)

            if not res.ok:
                last_err = res.error or "Judge provider failed"
                break

            obj, json_err = _extract_json_object(res.content)
            if json_err or obj is None:
                last_err = json_err or "Invalid JSON"
            else:
                try:
                    parsed = JudgeOutput.model_validate(obj)
                except Exception as exc:
                    last_err = f"Schema validation error: {exc}"
                else:
                    # 1. Deterministic citation check
                    valid_fb, dropped_cit = verify_citations(parsed.feedback, instruction, tests, reference_patch)
                    citations_ok = not (parsed.verdict in ("revise", "reject") and parsed.feedback and not valid_fb)
                    if not citations_ok and attempt == 0:
                        last_err = "All feedback citations were invalid; provide exact quotes or test names."
                        messages = messages[:2] + [
                            {"role": "assistant", "content": res.content},
                            {"role": "user", "content": last_err + " Return corrected JSON only."},
                        ]
                        continue

                    # 2. H2 trusted-facts contradiction check
                    kept_fb, dropped_contra = check_trusted_facts_contradictions(
                        valid_fb, gate_report, parsed.grounding
                    )
                    verdict = parsed.verdict
                    if not citations_ok:
                        verdict = "uncertain"
                    elif valid_fb and len(dropped_contra) >= (len(valid_fb) / 2.0):
                        verdict = "uncertain"

                    # 3. 9.6 deterministic grounding map check -> caps traceability <= 2
                    gcheck = verify_grounding_map(parsed.grounding, instruction, tests)
                    scores = parsed.scores
                    if gcheck.traceability_capped and scores.traceability > 2:
                        scores = scores.model_copy(update={"traceability": 2})

                    final_out = parsed.model_copy(
                        update={"verdict": verdict, "scores": scores, "feedback": kept_fb}
                    )
                    calibrated = self.registry.is_provider_calibrated(last_provider, task_type) if last_provider else False
                    return JudgeEvalResult(
                        ok=True,
                        output=final_out,
                        citations_valid=citations_ok,
                        grounding_check=gcheck,
                        contradictions_dropped=dropped_contra,
                        dropped_citations=[d.model_dump() for d in dropped_cit],
                        rubric_sha256=r_sha,
                        provider=last_provider,
                        model=last_model,
                        calibrated=calibrated,
                        cost_usd=total_cost,
                        prompt_tokens=total_in,
                        completion_tokens=total_out,
                        latency_ms=total_lat,
                        artifacts_shown=broker_ctx.artifacts_shown,
                        blindness_check=broker_ctx.blindness_check,
                        hops=all_hops,
                    )

            if attempt == 0:
                messages = messages[:2] + [
                    {"role": "assistant", "content": res.content},
                    {"role": "user", "content": f"Validation error: {last_err}. Return corrected JSON only."},
                ]

        return JudgeEvalResult(
            ok=False,
            output=None,
            citations_valid=False,
            rubric_sha256=r_sha,
            provider=last_provider,
            model=last_model,
            cost_usd=total_cost,
            prompt_tokens=total_in,
            completion_tokens=total_out,
            latency_ms=total_lat,
            artifacts_shown=broker_ctx.artifacts_shown,
            blindness_check=broker_ctx.blindness_check,
            hops=all_hops,
            error=last_err,
        )

    def run_panel(
        self,
        *,
        instruction: str,
        tests: str,
        reference_patch: str,
        gate_report: dict[str, Any],
        task_type: str = "feature",
        instruction_style: str = "technical",
        router_brief: str = "",
        sub_cap_bucket: str | None = None,
    ) -> list[JudgeEvalResult]:
        """P10 panel: 2 extra opinions from non-primary families (or MiniMax 0.4/0.7 fallback)."""
        slot1_chain, slot2_chain = self.registry.panel_slot_chains(task_type)
        temps = (0.4, 0.7)
        results: list[JudgeEvalResult] = []
        for idx, chain in enumerate((slot1_chain, slot2_chain)):
            res = self.evaluate(
                instruction=instruction,
                tests=tests,
                reference_patch=reference_patch,
                gate_report=gate_report,
                task_type=task_type,
                instruction_style=instruction_style,
                router_brief=router_brief,
                sub_cap_bucket=sub_cap_bucket,
                temperature=temps[idx],
                override_chain=chain,
            )
            # H7: uncalibrated panel provider verdicts count as uncertain
            if res.ok and res.output is not None and not res.calibrated and res.provider != "minimax":
                res = JudgeEvalResult(
                    **{
                        **res.__dict__,
                        "output": res.output.model_copy(update={"verdict": "uncertain"}),
                    }
                )
            results.append(res)
        return results


def evaluate_with_judge(
    *,
    instruction_md: str,
    test_code: str,
    reference_patch: str,
    gate_report: dict[str, Any],
    task_type: str = "feature",
    instruction_style: str = "technical",
    provider: str = "gemini",
    registry: ProviderRegistry | None = None,
    modes: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Convenience entrypoint used by scripts/judge_calibration.py."""
    eff_modes = modes or load_modes()
    eff_registry = registry or ProviderRegistry(modes=eff_modes)
    judge = JudgeAgent(registry=eff_registry, modes=eff_modes)
    res = judge.evaluate(
        instruction=instruction_md,
        tests=test_code,
        reference_patch=reference_patch,
        gate_report=gate_report,
        task_type=task_type,
        instruction_style=instruction_style,
        sub_cap_bucket="calibration",
        override_chain=[provider],
    )
    out = res.output.model_dump() if res.output is not None else {"verdict": "uncertain", "scores": {}, "feedback": [], "grounding": []}
    return {
        **out,
        "ok": res.ok,
        "costUsd": res.cost_usd,
        "promptTokens": res.prompt_tokens,
        "completionTokens": res.completion_tokens,
        "latencyMs": res.latency_ms,
        "model": res.model,
        "provider": res.provider or provider,
        "hops": res.hops,
        "error": res.error,
    }
