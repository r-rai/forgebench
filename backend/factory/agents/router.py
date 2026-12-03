"""9.8 Router agent: classifies requests using ContextBroker, H2 trusted facts, and H3 RouterOutput."""

from __future__ import annotations

import json
import pathlib
from dataclasses import dataclass, field
from typing import Any, Callable

from backend.factory.governance.access import ContextBroker
from backend.factory.profile import RepoProfile, load_profile
from backend.factory.providers import ProviderCallResult, ProviderRegistry
from backend.factory.synthesizer import _extract_json_object

from .schemas import RouterOutput
from .trusted_facts import render_trusted_facts


@dataclass
class RouterResult:
    ok: bool
    output: RouterOutput | None
    valid: bool
    invalid_modules: list[str] = field(default_factory=list)
    resamples: int = 0
    provider: str = ""
    model: str = ""
    cost_usd: float = 0.0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    latency_ms: int = 0
    artifacts_shown: list[dict[str, str]] = field(default_factory=list)
    blindness_check: str = "pass"
    hops: list[dict[str, str]] = field(default_factory=list)
    error: str | None = None


class RouterAgent:
    """LLM Router validated against RouterOutput and H4 top-5 retrieval modules."""

    def __init__(
        self,
        profile: RepoProfile | None = None,
        registry: ProviderRegistry | None = None,
        cards_dir: pathlib.Path | None = None,
    ) -> None:
        self.profile = profile or load_profile("click")
        self.registry = registry or ProviderRegistry()
        self.cards_dir = cards_dir

    def _valid_profile_modules(self) -> set[str]:
        mods: set[str] = {self.profile.public_api_module}
        for dim_mods in self.profile.dimension_modules().values():
            mods.update(dim_mods)
        return mods

    def route(
        self,
        request_text: str,
        *,
        symbol_summary: str,
        retrieval_results: list[dict[str, Any]] | None = None,
        memory_lessons: list[dict[str, Any]] | None = None,
        sub_cap_bucket: str | None = "request_demo",
        call_fn: Callable[[list[dict[str, str]], float], ProviderCallResult] | None = None,
        known_modules: set[str] | None = None,
    ) -> RouterResult:
        top5 = list(retrieval_results or [])[:5]
        retrieval_lines = [
            f"{r['module']} (score={r['score']:.3f})" for r in top5 if isinstance(r, dict) and "module" in r
        ]
        trusted_block = render_trusted_facts(
            {
                "repo": self.profile.repo_slug,
                "base_commit": self.profile.base_commit[:12],
                "top_5_retrieved_modules": retrieval_lines or ["(none)"],
            }
        )

        artifacts: dict[str, str] = {
            "request_text": request_text,
            "symbol_summary": symbol_summary,
            "retrieval_scores": trusted_block,
        }
        if memory_lessons:
            lesson_lines = "\n".join(
                f"- [{ls.get('kind')}] {ls.get('module')}: {ls.get('reason')}"
                for ls in memory_lessons[:10]
            )
            artifacts["memory_lessons"] = lesson_lines

        broker_ctx = ContextBroker.build(
            "router",
            artifacts,
            cards_dir=self.cards_dir,
        )

        schema_json = json.dumps(RouterOutput.model_json_schema(), indent=2)
        allowed_top5 = {r["module"] for r in top5 if isinstance(r, dict) and "module" in r}
        profile_mods = known_modules or self._valid_profile_modules() | allowed_top5

        messages: list[dict[str, str]] = [
            {
                "role": "system",
                "content": (
                    f"You are the ForgeBench Router for {self.profile.repo_slug}.\n"
                    "Classify the incoming request into one of: feature, bugfix, refactor, unclear, out_of_scope.\n"
                    "Ranked list must be sorted descending by confidence and confidences must sum to <= 1.0.\n"
                    "When top type is 'unclear', provide concrete clarifyingQuestions.\n"
                    "Choose targetModules ONLY from the top-5 retrieved modules / known profile modules.\n"
                    f"Return ONLY valid JSON matching this schema:\n{schema_json}"
                ),
            },
            {
                "role": "user",
                "content": (
                    f"## Request\n{broker_ctx['request_text']}\n\n"
                    f"{broker_ctx['retrieval_scores']}\n\n"
                    f"## Public symbol summary\n{broker_ctx['symbol_summary']}"
                    + (
                        f"\n\n## Past lessons for {self.profile.name}\n{broker_ctx['memory_lessons']}"
                        if "memory_lessons" in broker_ctx
                        else ""
                    )
                ),
            },
        ]

        total_cost = 0.0
        total_in = 0
        total_out = 0
        total_lat = 0
        last_err: str | None = None
        last_provider = ""
        last_model = ""
        all_hops: list[dict[str, str]] = []
        invalid_mods: list[str] = []

        for attempt in range(2):
            if call_fn is not None:
                res = call_fn(messages, 0.0)
            else:
                res = self.registry.call_role(
                    "router",
                    messages,
                    sub_cap_bucket=sub_cap_bucket,
                    temperature=0.0,
                    json_mode=True,
                )
            total_cost = round(total_cost + res.cost_usd, 6)
            total_in += res.prompt_tokens
            total_out += res.completion_tokens
            total_lat += res.latency_ms
            last_provider = res.provider
            last_model = res.model
            all_hops.extend({"provider": h.provider, "model": h.model, "status": h.status, "reason": h.reason} for h in res.hops)

            if not res.ok:
                last_err = res.error or "Router provider call failed"
                break

            obj, json_err = _extract_json_object(res.content)
            if json_err or obj is None:
                last_err = json_err or "Invalid JSON"
            else:
                try:
                    parsed = RouterOutput.model_validate(obj)
                except Exception as exc:
                    last_err = f"Schema validation error: {exc}"
                else:
                    top_type = parsed.ranked[0].type
                    invalid_mods = [m for m in parsed.targetModules if m not in profile_mods]
                    if not invalid_mods and allowed_top5 and top_type not in ("unclear", "out_of_scope"):
                        invalid_mods = [m for m in parsed.targetModules if m not in allowed_top5]
                    if not invalid_mods:
                        return RouterResult(
                            ok=True,
                            output=parsed,
                            valid=True,
                            resamples=attempt,
                            provider=last_provider,
                            model=last_model,
                            cost_usd=total_cost,
                            prompt_tokens=total_in,
                            completion_tokens=total_out,
                            latency_ms=total_lat,
                            artifacts_shown=broker_ctx.artifacts_shown,
                            blindness_check=broker_ctx.blindness_check,
                            hops=all_hops,
                        )
                    last_err = f"targetModules outside allowed modules: {invalid_mods}"

            if attempt == 0:
                messages = messages[:2] + [
                    {"role": "assistant", "content": res.content},
                    {
                        "role": "user",
                        "content": (
                            f"Your Router JSON failed validation: {last_err}\n"
                            "Fix all issues and return ONLY the corrected JSON object."
                        ),
                    },
                ]

        return RouterResult(
            ok=False,
            output=None,
            valid=False,
            invalid_modules=invalid_mods,
            resamples=1,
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
