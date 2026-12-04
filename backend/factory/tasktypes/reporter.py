"""W10 Head R Bug Reporter: leak-free user-facing bug reports locked to MiniMax."""

from __future__ import annotations

import os
import pathlib
import re
import time
from dataclasses import dataclass
from typing import Iterable

from pydantic import ValidationError

from backend.factory.agents.schemas import ReporterOutput
from backend.factory.blueprints import FeatureContract
from backend.factory.cartographer import RepoCartographer
from backend.factory.governance.access import ContextBroker
from backend.factory.governance.guards import check_output
from backend.factory.profile import RepoProfile
from backend.factory.providers import (
    extract_cached_tokens,
    make_client,
    resolve_role_provider_and_model,
)
from backend.factory.synthesizer import (
    _cli_synth_timeout_seconds,
    _extract_json_object,
    _repo_slug_from_url,
    _synth_max_tokens,
    _synth_reasoning_effort,
    estimate_synth_cost_usd,
    normalize_grading_rules,
)
from backend.factory.tasktypes.blackbox_gate import collect_public_package_exports
from backend.factory.tasktypes.bugsmith import BugCandidate
from backend.factory.tasktypes.leak_gate import check_leak_gate, extract_diff_only_identifiers
from backend.factory.tasktypes.templates import validate_instruction_template


@dataclass
class ReporterResult:
    passed: bool
    contract: FeatureContract | None = None
    instruction_md: str = ""
    title: str = ""
    slug: str = ""
    attempts: int = 0
    rejection_reason: str | None = None
    model_used: str = ""
    cost_usd: float = 0.0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    cached_tokens: int = 0
    latency_ms: int = 0


def _slugify(pkg: str, title: str) -> str:
    tokens = re.findall(r"[a-z0-9]+", title.lower())
    filtered = [t for t in tokens if t != pkg.lower()][:6]
    if not filtered:
        filtered = ["regression", "fix"]
    slug = f"{pkg.lower()}-" + "-".join(filtered)
    return slug[:64].rstrip("-")


def _assemble_markdown(out: ReporterOutput, profile: RepoProfile) -> str:
    md = out.instructionMd.strip()
    if "## Summary" not in md or "## Steps to reproduce" not in md:
        steps_lines = "\n".join(f"{i}. {s.strip()}" for i, s in enumerate(out.stepsToReproduce, 1))
        md = (
            f"# Bug Report: {out.title.strip()}\n\n"
            f"## Summary\n{out.summary.strip()}\n\n"
            f"## Environment\n{out.environment.strip()}\n\n"
            f"## Steps to reproduce\n{steps_lines}\n\n"
            f"## Expected\n{out.expected.strip()}\n\n"
            f"## Actual\n{out.actual.strip()}\n\n"
            f"## Impact\n{out.impact.strip()}\n"
        )
    return normalize_grading_rules(md, profile=profile, task_type="bugfix")


def generate_bug_report(
    bug: BugCandidate,
    *,
    profile: RepoProfile,
    dimension: str,
    existing_slugs: set[str] | None = None,
    public_api_exports: Iterable[str] | None = None,
    model_override: str | None = None,
    reasoning_effort: str | None = None,
    timeout_seconds: float | None = None,
    client=None,
) -> ReporterResult:
    """Generate and strictly validate a leak-free user bug report via Head R (via unified client factory)."""
    t0 = time.monotonic()
    _, resolved_model = resolve_role_provider_and_model("headR")
    model = (
        model_override
        or resolved_model
        or os.environ.get("MINIMAX_SYNTH_MODEL")
        or os.environ.get("MINIMAX_MODEL_ID")
        or "MiniMax-M3"
    ).strip()
    effort = _synth_reasoning_effort(reasoning_effort)
    repo_name = _repo_slug_from_url(profile.repo_url)
    pkg = profile.package

    if client is None:
        timeout = timeout_seconds if timeout_seconds is not None else _cli_synth_timeout_seconds()
        client = make_client("headR", timeout_sec=timeout)
        if client is None:
            return ReporterResult(passed=False, rejection_reason="Head R provider not configured", model_used=model)

    if public_api_exports is None:
        cart = RepoCartographer(profile=profile)
        pkg_dir = pathlib.Path(cart.repo_path) / profile.src_root / profile.package
        pub_api = collect_public_package_exports(pkg_dir) if pkg_dir.is_dir() else set()
    else:
        pub_api = set(public_api_exports)

    diff_only = sorted(extract_diff_only_identifiers(bug.base_patch, base_public_api=pub_api))
    trusted_facts = (
        f"Repository: {repo_name} ({profile.release_tag})\n"
        f"Package: {pkg}\n"
        f"Dimension: {dimension}\n"
        f"Bug classification: {bug.bug_class}\n"
        f"Forbidden diff-only identifiers (NEVER mention): {', '.join(diff_only[:25]) or '(none)'}\n"
        f"Public API exports allowed (partial): {', '.join(sorted(pub_api)[:40])}"
    )
    ctx_r = ContextBroker.build(
        "headR",
        {
            "bug_diff": bug.base_patch,
            "bug_notes": bug.bug_notes,
            "failing_test_output": bug.failing_p2p_output
            or "(none — escaped bug: 0 existing regression tests failed on buggy code)",
            "trusted_facts": trusted_facts,
        },
        secrets={"reference_patch": bug.fix_patch},
        base_source=bug.base_patch,
    )

    sys_prompt = (
        f"You are Head R, a QA bug reporter filing an external user-facing issue against "
        f"{repo_name} ({profile.release_tag}). Do NOT call tools or leak internals.\n\n"
        "Strict non-leak rules:\n"
        "- Describe ONLY externally observable behavior using public API names.\n"
        "- NEVER include file paths (`src/...`, `tests/...`, `.py`), line numbers (`line N`), or colon-digits tokens like `:12`, `3:12`, or `v3:1` (write `Python 3.12`, NEVER `python:3.12`).\n"
        "- NEVER include private identifiers starting with `_` (`_helper`, `_value`, etc.).\n"
        "- NEVER copy internal variable names or removed/added diff identifiers unless they are already part of the public API.\n"
        "- Write realistic concrete values (NEVER generic placeholder strings or example.com).\n\n"
        "Return ONLY valid JSON matching this schema:\n"
        "{\n"
        '  "title": "<short clear bug title>",\n'
        '  "slug": "<package-kebab-slug>",\n'
        '  "summary": "<2-3 sentence observable symptom summary>",\n'
        '  "environment": "<repo name and release version>",\n'
        '  "stepsToReproduce": ["<step 1>", "<step 2>"],\n'
        '  "expected": "<observable expected behavior>",\n'
        '  "actual": "<observable buggy behavior>",\n'
        '  "impact": "<who/what is affected>",\n'
        '  "instructionMd": "<full markdown bug report containing # Bug Report: <title> and sections ## Summary, ## Environment, ## Steps to reproduce, ## Expected, ## Actual, ## Impact>"\n'
        "}"
    )
    user_prompt = (
        f"{ctx_r['trusted_facts']}\n\n"
        f"Injected bug diff (for understanding the defect ONLY — do NOT quote paths, lines, or private names):\n"
        f"{ctx_r['bug_diff']}\n\n"
        f"Bug notes:\n{ctx_r['bug_notes']}\n\n"
        f"Failing baseline test output:\n{ctx_r['failing_test_output']}\n\n"
        "Return ONLY valid JSON matching the schema above."
    )
    messages: list[dict[str, str]] = [
        {"role": "system", "content": sys_prompt},
        {"role": "user", "content": user_prompt},
    ]

    total_in = 0
    total_out = 0
    total_cached = 0
    total_cost = 0.0
    used_slugs = set(existing_slugs or ())
    last_err = "Head R failed"

    for attempt in range(1, 4):
        try:
            resp = client.chat.completions.create(
                model=model,
                messages=messages,
                temperature=0.2,
                max_tokens=_synth_max_tokens(effort),
                reasoning_effort=effort,
            )
        except Exception as exc:  # pragma: no cover - network error path
            last_err = f"{type(exc).__name__}: {exc}"
            if attempt == 1 and "Timeout" in type(exc).__name__:
                continue
            break

        usage = getattr(resp, "usage", None)
        served_model = str(getattr(resp, "model", None) or model)
        pin = int(getattr(usage, "prompt_tokens", 0) or 0)
        pout = int(getattr(usage, "completion_tokens", 0) or 0)
        pcached = extract_cached_tokens(usage)
        total_in += pin
        total_out += pout
        total_cached += pcached
        total_cost = round(
            total_cost + estimate_synth_cost_usd(pin, pout, served_model, cached_tokens=pcached), 6
        )
        model = served_model

        raw = resp.choices[0].message.content or ""
        obj, parse_err = _extract_json_object(raw)
        violations: list[str] = []
        if parse_err or obj is None:
            violations.append(parse_err or "Invalid JSON object")
        else:
            try:
                out = ReporterOutput.model_validate(obj)
            except ValidationError as exc:
                violations.append(f"ReporterOutput schema mismatch: {exc.errors()[0].get('msg', exc)}")
                out = None
            if out is not None:
                instr_md = _assemble_markdown(out, profile)
                tpl_res = validate_instruction_template(
                    instr_md, task_type="bugfix", instruction_style="business"
                )
                if not tpl_res.passed:
                    violations.extend(tpl_res.errors)
                leak_res = check_leak_gate(
                    instr_md,
                    task_type="bugfix",
                    base_patch=bug.base_patch,
                    base_public_api=pub_api,
                )
                if not leak_res.passed:
                    violations.extend(leak_res.violations)
                g4_res = check_output(instr_md, kind="bug_report")
                if not g4_res.passed:
                    violations.extend(g4_res.violations)

                if not violations:
                    raw_slug = str(obj.get("slug") or "").strip().lower()
                    if not re.fullmatch(rf"{re.escape(pkg.lower())}-[a-z0-9]+(?:-[a-z0-9]+){{1,7}}", raw_slug):
                        raw_slug = _slugify(pkg, out.title)
                    slug = raw_slug
                    suffix = 2
                    while slug in used_slugs:
                        slug = f"{raw_slug[:58]}-{suffix}"
                        suffix += 1
                    used_slugs.add(slug)

                    pub_sorted = sorted(n for n in pub_api if n in instr_md)[:12]
                    contract = FeatureContract(
                        task_id=slug,
                        slug=slug,
                        title=out.title.strip(),
                        dimension=dimension,  # type: ignore[arg-type]
                        target_modules=[bug.target_file],
                        proposed_symbols=[],
                        public_api_contract=pub_sorted,
                        error_contracts=[],
                        instruction_md=instr_md,
                        task_type="bugfix",
                        instruction_style="business",
                        interface=pub_sorted,
                        acceptance_criteria=[s.strip() for s in out.stepsToReproduce[:6]],
                    )
                    return ReporterResult(
                        passed=True,
                        contract=contract,
                        instruction_md=instr_md,
                        title=out.title.strip(),
                        slug=slug,
                        attempts=attempt,
                        model_used=model,
                        cost_usd=total_cost,
                        prompt_tokens=total_in,
                        completion_tokens=total_out,
                        cached_tokens=total_cached,
                        latency_ms=int((time.monotonic() - t0) * 1000),
                    )

        last_err = "; ".join(violations) if violations else "Unknown validation failure"
        if attempt >= 3:
            break
        messages = messages[:2] + [
            {"role": "assistant", "content": raw[:8000]},
            {
                "role": "user",
                "content": (
                    "Your bug report failed strict validation:\n"
                    + "\n".join(f"- {v}" for v in violations)
                    + "\n\nFix EVERY violation above (remove paths, `:digits`, `_private` names, "
                    "diff-only identifiers, or missing headings) and return valid JSON only."
                ),
            },
        ]

    return ReporterResult(
        passed=False,
        attempts=attempt,
        rejection_reason=last_err,
        model_used=model,
        cost_usd=total_cost,
        prompt_tokens=total_in,
        completion_tokens=total_out,
        cached_tokens=total_cached,
        latency_ms=int((time.monotonic() - t0) * 1000),
    )
