"""8.10 Specialist agent interface and implementations."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Literal

from backend.factory.blueprints import FeatureContract
from backend.factory.cartographer import RepoCartographer
from backend.factory.profile import RepoProfile, load_profile
from backend.factory.synthesizer import BlindDualHeadSynthesizer, SynthesisResult


@dataclass
class ProbeResult:
    passed: bool
    reason: str = ""
    details: dict[str, Any] = field(default_factory=dict)


@dataclass
class Candidate:
    task_type: Literal["feature", "bugfix", "refactor"]
    status: Literal["built", "type_unsupported", "failed"] = "built"
    contract: FeatureContract | None = None
    feature_patch: str = ""
    test_feature_py: str = ""
    fail_to_pass: list[str] = field(default_factory=list)
    base_patch: str | None = None
    synthesis: SynthesisResult | None = None
    cost_usd: float = 0.0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    error: str | None = None


class Specialist(ABC):
    """8.10 shared interface for Feature, Bugfix, and Refactor specialists."""

    task_type: Literal["feature", "bugfix", "refactor"]

    @abstractmethod
    def build(self, brief: dict[str, Any], feedback: list[dict[str, Any]] | None = None) -> Candidate:
        raise NotImplementedError

    @abstractmethod
    def revise(self, candidate: Candidate, feedback_items: list[dict[str, Any]]) -> Candidate:
        raise NotImplementedError

    @abstractmethod
    def precondition(self, candidate: Candidate) -> ProbeResult:
        raise NotImplementedError


class FeatureSpecialist(Specialist):
    """Wraps Head 0 + Blind Dual-Head synthesis (Head A + Head B) for feature tasks."""

    task_type = "feature"

    def __init__(
        self,
        profile: RepoProfile | None = None,
        synthesizer: BlindDualHeadSynthesizer | None = None,
        cartographer: RepoCartographer | None = None,
    ) -> None:
        self.profile = profile or load_profile("click")
        self.cartographer = cartographer or RepoCartographer(profile=self.profile)
        self.synthesizer = synthesizer or BlindDualHeadSynthesizer(
            cartographer=self.cartographer, profile=self.profile
        )

    def build(self, brief: dict[str, Any], feedback: list[dict[str, Any]] | None = None) -> Candidate:
        contract: FeatureContract | None = brief.get("contract")
        if contract is None:
            dimension = brief.get("dimension")
            if not dimension:
                target_mods = set(brief.get("targetModules") or [])
                dim_map = self.profile.dimension_modules()
                dimension = max(
                    dim_map.keys(),
                    key=lambda d: len(target_mods & set(dim_map[d])),
                    default=next(iter(self.profile.dimensions.keys())),
                ) if target_mods and dim_map else next(iter(self.profile.dimensions.keys()))
            instr_style = brief.get("instructionStyle") or (
                "business" if (brief.get("router_brief") or brief.get("text")) else "technical"
            )
            req_ctx = brief.get("router_brief") or brief.get("text") or None
            prop = self.synthesizer.propose_contract(
                dimension,
                existing_contracts=brief.get("existing_contracts") or [],
                negative_feedback=feedback,
                instruction_style=instr_style,
                request_context=req_ctx,
            )
            if not prop.passed or prop.contract is None:
                return Candidate(
                    task_type="feature",
                    status="failed",
                    cost_usd=prop.cost_usd,
                    prompt_tokens=prop.prompt_tokens,
                    completion_tokens=prop.completion_tokens,
                    error=prop.rejection_reason or "Head 0 failed",
                )
            contract = prop.contract
            prop_cost = prop.cost_usd
            prop_in = prop.prompt_tokens
            prop_out = prop.completion_tokens
        else:
            prop_cost = 0.0
            prop_in = 0
            prop_out = 0

        fb_names = "; ".join(
            f"{fb.get('criterion', '')} ({fb.get('test', '')})"
            for fb in (feedback or [])
            if isinstance(fb, dict) and fb.get("target") == "headA"
        )
        if brief.get("p2p_files") is not None:
            self._last_p2p_files = brief.get("p2p_files")
            self._last_p2p_checksums = brief.get("p2p_checksums")
        synth = self.synthesizer.synthesize_contract(
            contract,
            blueprint=brief.get("blueprint"),
            demo_mode=bool(brief.get("demo_mode", False)),
            peer_tasks=brief.get("peer_tasks"),
            p2p_files=brief.get("p2p_files"),
            p2p_checksums=brief.get("p2p_checksums"),
            judge_feedback_names=fb_names,
        )
        ok = synth.accepted or (brief.get("demo_mode") and bool(synth.feature_patch))
        return Candidate(
            task_type="feature",
            status="built" if ok else "failed",
            contract=synth.contract,
            feature_patch=synth.feature_patch,
            test_feature_py=synth.test_feature_py,
            fail_to_pass=synth.fail_to_pass,
            synthesis=synth,
            cost_usd=round(prop_cost + synth.estimated_cost_usd, 6),
            prompt_tokens=prop_in + synth.total_prompt_tokens,
            completion_tokens=prop_out + synth.total_completion_tokens,
            error=synth.rejection_reason,
        )

    def revise(self, candidate: Candidate, feedback_items: list[dict[str, Any]]) -> Candidate:
        if candidate.contract is None:
            return Candidate(task_type="feature", status="failed", error="No contract to revise")
        brief: dict[str, Any] = {"contract": candidate.contract}
        if getattr(self, "_last_p2p_files", None) is not None:
            brief["p2p_files"] = self._last_p2p_files
            brief["p2p_checksums"] = getattr(self, "_last_p2p_checksums", None)
        return self.build(brief, feedback=feedback_items)

    def precondition(self, candidate: Candidate) -> ProbeResult:
        if candidate.contract is None:
            return ProbeResult(passed=True, reason="skipped_no_contract")
        syms = candidate.contract.proposed_symbols
        mods = candidate.contract.target_modules
        for ref_name in (self.profile.base_commit, self.profile.default_branch):
            up = self.cartographer.check_upstream_non_existence(mods, syms, ref=ref_name)
            if not up.passed:
                return ProbeResult(
                    passed=False,
                    reason=f"symbol_collision:{ref_name}",
                    details={"collidingSymbols": up.collidingSymbols, "ref": ref_name},
                )
        return ProbeResult(passed=True, reason="symbols_absent")


class BugfixSpecialist(Specialist):
    """Placeholder Bugfix specialist returning type_unsupported until W10 lands."""

    task_type = "bugfix"

    def build(self, brief: dict[str, Any], feedback: list[dict[str, Any]] | None = None) -> Candidate:
        return Candidate(task_type="bugfix", status="type_unsupported", error="W10 bugfix specialist not yet active")

    def revise(self, candidate: Candidate, feedback_items: list[dict[str, Any]]) -> Candidate:
        return Candidate(task_type="bugfix", status="type_unsupported", error="W10 bugfix specialist not yet active")

    def precondition(self, candidate: Candidate) -> ProbeResult:
        return ProbeResult(passed=False, reason="type_unsupported")


class RefactorSpecialist(Specialist):
    """Placeholder Refactor specialist returning type_unsupported until W11 lands."""

    task_type = "refactor"

    def build(self, brief: dict[str, Any], feedback: list[dict[str, Any]] | None = None) -> Candidate:
        return Candidate(task_type="refactor", status="type_unsupported", error="W11 refactor specialist not yet active")

    def revise(self, candidate: Candidate, feedback_items: list[dict[str, Any]]) -> Candidate:
        return Candidate(task_type="refactor", status="type_unsupported", error="W11 refactor specialist not yet active")

    def precondition(self, candidate: Candidate) -> ProbeResult:
        return ProbeResult(passed=False, reason="type_unsupported")
