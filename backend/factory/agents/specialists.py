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
    cached_tokens: int = 0
    error: str | None = None
    model_used: str = ""
    retries: int = 0
    quota_exhausted: bool = False


def _format_feedback_for_heads(feedback: list[dict[str, Any]] | None) -> tuple[str, str]:
    """Build blind-safe names-only Head A feedback and grounding/coverage Head B feedback."""
    items = [fb for fb in (feedback or []) if isinstance(fb, dict)]
    ha_parts: list[str] = []
    hb_lines: list[str] = []
    ungrounded_tests: list[str] = []
    untested_reqs: list[str] = []
    for fb in items:
        target = str(fb.get("target") or "")
        crit = str(fb.get("criterion") or "")
        test_name = str(fb.get("test") or "").split("::")[-1].strip()
        quote = str(fb.get("quote") or "").strip()
        issue = str(fb.get("issue") or "").strip()
        if target == "headA":
            ha_parts.append(f"{crit} ({test_name})")
        elif target == "headB" or crit == "traceability":
            if test_name:
                ungrounded_tests.append(test_name)
            if quote and quote.upper().startswith(("AC", "REQ")):
                untested_reqs.append(quote)
            if issue:
                hb_lines.append(f"- {issue}")
    if ungrounded_tests:
        uniq_tests = sorted(set(ungrounded_tests))
        hb_lines.insert(
            0,
            "Ungrounded tests (drop any assertion not explicitly stated in the instruction): "
            + ", ".join(uniq_tests),
        )
    if untested_reqs:
        uniq_reqs = sorted(set(untested_reqs))
        hb_lines.append("Uncovered requirements to cover explicitly: " + ", ".join(uniq_reqs))
    return "; ".join(ha_parts), "\n".join(dict.fromkeys(hb_lines))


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
        if brief.get("model_override") is not None:
            self._last_model_override = brief.get("model_override")
        if brief.get("reasoning_effort") is not None:
            self._last_reasoning_effort = brief.get("reasoning_effort")
        contract: FeatureContract | None = brief.get("contract")
        prop_retries = 0
        prop_quota = False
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
                model_override=brief.get("model_override"),
                reasoning_effort=brief.get("reasoning_effort"),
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
                    cached_tokens=prop.cached_tokens,
                    error=prop.rejection_reason or "Head 0 failed",
                    model_used=prop.model_used,
                    retries=prop.retries,
                    quota_exhausted=prop.quota_exhausted,
                )
            contract = prop.contract
            prop_cost = prop.cost_usd
            prop_in = prop.prompt_tokens
            prop_out = prop.completion_tokens
            prop_cached = prop.cached_tokens
            prop_retries = prop.retries
            prop_quota = prop.quota_exhausted
        else:
            prop_cost = 0.0
            prop_in = 0
            prop_out = 0
            prop_cached = 0

        fb_names, head_b_fb = _format_feedback_for_heads(feedback)
        if brief.get("p2p_files") is not None:
            self._last_p2p_files = brief.get("p2p_files")
            self._last_p2p_checksums = brief.get("p2p_checksums")
        synth = self.synthesizer.synthesize_contract(
            contract,
            blueprint=brief.get("blueprint"),
            demo_mode=bool(brief.get("demo_mode", False)),
            peer_tasks=brief.get("peer_tasks"),
            model_override=brief.get("model_override"),
            reasoning_effort=brief.get("reasoning_effort"),
            p2p_files=brief.get("p2p_files"),
            p2p_checksums=brief.get("p2p_checksums"),
            judge_feedback_names=fb_names,
            head_b_feedback=head_b_fb,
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
            cached_tokens=prop_cached + synth.total_cached_tokens,
            error=synth.rejection_reason,
            model_used=synth.model_used,
            retries=prop_retries + synth.retries,
            quota_exhausted=prop_quota or synth.quota_exhausted,
        )

    def revise(self, candidate: Candidate, feedback_items: list[dict[str, Any]]) -> Candidate:
        if candidate.contract is None:
            return Candidate(task_type="feature", status="failed", error="No contract to revise")
        brief: dict[str, Any] = {"contract": candidate.contract}
        if getattr(self, "_last_p2p_files", None) is not None:
            brief["p2p_files"] = self._last_p2p_files
            brief["p2p_checksums"] = getattr(self, "_last_p2p_checksums", None)
        if getattr(self, "_last_model_override", None) is not None:
            brief["model_override"] = self._last_model_override
        if getattr(self, "_last_reasoning_effort", None) is not None:
            brief["reasoning_effort"] = self._last_reasoning_effort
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
    """W10 Procedural Bugfix specialist wrapping BugSmith, Head R reporter, and blind Head B tests."""

    task_type = "bugfix"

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
        from backend.factory.tasktypes.blackbox_gate import collect_public_package_exports  # noqa: PLC0415
        from backend.factory.tasktypes.bugsmith import BugCandidate, select_procedural_bug  # noqa: PLC0415
        from backend.factory.tasktypes.reporter import generate_bug_report  # noqa: PLC0415

        dim_map = self.profile.dimension_modules()
        dimension = brief.get("dimension") or next(iter(self.profile.dimensions.keys()))
        if not brief.get("dimension") and brief.get("targetModules") and dim_map:
            tmods = set(brief.get("targetModules") or [])
            dimension = max(dim_map.keys(), key=lambda d: len(tmods & set(dim_map[d])), default=dimension)

        bug: BugCandidate | None = brief.get("bug_candidate")
        if bug is None:
            bug = select_procedural_bug(
                self.synthesizer.verifier,
                self.profile,
                dimension,
                p2p_files=brief.get("p2p_files"),
                seen_sites=brief.get("seen_sites"),
                prefer_escaped=bool(brief.get("prefer_escaped", False)),
            )
        if bug is None:
            return Candidate(
                task_type="bugfix",
                status="failed",
                error=f"No procedural bug candidate found for {self.profile.name}/{dimension}",
            )

        pkg_dir = self.cartographer.repo_path / self.profile.src_root / self.profile.package
        pub_api = collect_public_package_exports(pkg_dir) if pkg_dir.is_dir() else set()
        rep = generate_bug_report(
            bug,
            profile=self.profile,
            dimension=dimension,
            existing_slugs=brief.get("existing_slugs"),
            public_api_exports=pub_api,
            timeout_seconds=self.synthesizer.timeout_seconds,
            client=brief.get("reporter_client"),
        )
        if not rep.passed or rep.contract is None:
            return Candidate(
                task_type="bugfix",
                status="failed",
                base_patch=bug.base_patch,
                cost_usd=rep.cost_usd,
                prompt_tokens=rep.prompt_tokens,
                completion_tokens=rep.completion_tokens,
                error=rep.rejection_reason or "Head R failed",
            )

        synth = self.synthesizer.synthesize_bugfix_tests(
            rep.contract,
            base_patch=bug.base_patch,
            fix_patch=bug.fix_patch,
            bug_notes=bug.bug_notes,
            p2p_files=brief.get("p2p_files"),
            p2p_checksums=brief.get("p2p_checksums"),
            client_override=brief.get("head_b_client"),
        )
        return Candidate(
            task_type="bugfix",
            status="built" if synth.accepted else "failed",
            contract=rep.contract,
            feature_patch=bug.fix_patch,
            test_feature_py=synth.test_feature_py,
            fail_to_pass=synth.fail_to_pass,
            base_patch=bug.base_patch,
            synthesis=synth,
            cost_usd=round(rep.cost_usd + synth.estimated_cost_usd, 6),
            prompt_tokens=rep.prompt_tokens + synth.total_prompt_tokens,
            completion_tokens=rep.completion_tokens + synth.total_completion_tokens,
            error=synth.rejection_reason,
        )

    def revise(self, candidate: Candidate, feedback_items: list[dict[str, Any]]) -> Candidate:
        return Candidate(
            task_type="bugfix",
            status="failed",
            error="Bugfix reference patch is fixed by BugSmith; manual/regenerate required",
        )

    def precondition(self, candidate: Candidate) -> ProbeResult:
        if not candidate.base_patch or not candidate.base_patch.strip():
            return ProbeResult(passed=False, reason="missing_base_patch")
        return ProbeResult(passed=True, reason="bugfix_base_patch_present")


class RefactorSpecialist(Specialist):
    """W11 Procedural Refactor specialist detecting structural smells, proposing public extraction contracts, and synthesizing blind Head A/B + fb_structure tests."""

    task_type = "refactor"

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
        from backend.factory.tasktypes.smells import detect_smells  # noqa: PLC0415

        if brief.get("model_override") is not None:
            self._last_model_override = brief.get("model_override")
        if brief.get("reasoning_effort") is not None:
            self._last_reasoning_effort = brief.get("reasoning_effort")
        contract: FeatureContract | None = brief.get("contract")
        prop_cost = 0.0
        prop_in = 0
        prop_out = 0
        prop_retries = 0
        prop_quota = False

        if contract is None:
            dimension = brief.get("dimension")
            if not dimension:
                target_mods = set(brief.get("targetModules") or [])
                dim_map = self.profile.dimension_modules()
                dimension = (
                    max(
                        dim_map.keys(),
                        key=lambda d: len(target_mods & set(dim_map[d])),
                        default=next(iter(self.profile.dimensions.keys())),
                    )
                    if target_mods and dim_map
                    else next(iter(self.profile.dimensions.keys()))
                )

            smell = brief.get("smell_candidate")
            if smell is None:
                smells = detect_smells(
                    self.cartographer,
                    self.profile,
                    dimension,
                    seen_sites=brief.get("seen_sites"),
                )
                if not smells:
                    return Candidate(
                        task_type="refactor",
                        status="failed",
                        error=f"No refactor smell candidates found for {self.profile.name}/{dimension}",
                    )
                smell = smells[0]

            prop = self.synthesizer.propose_contract(
                dimension,
                existing_contracts=brief.get("existing_contracts") or [],
                model_override=brief.get("model_override"),
                reasoning_effort=brief.get("reasoning_effort"),
                negative_feedback=feedback,
                instruction_style=brief.get("instructionStyle") or "technical",
                request_context=brief.get("router_brief") or brief.get("text") or None,
                task_type="refactor",
                smell_candidate=smell,
            )
            if not prop.passed or prop.contract is None:
                return Candidate(
                    task_type="refactor",
                    status="failed",
                    cost_usd=prop.cost_usd,
                    prompt_tokens=prop.prompt_tokens,
                    completion_tokens=prop.completion_tokens,
                    error=prop.rejection_reason or "Head 0 refactor proposal failed",
                    model_used=prop.model_used,
                    retries=prop.retries,
                    quota_exhausted=prop.quota_exhausted,
                )
            contract = prop.contract
            prop_cost = prop.cost_usd
            prop_in = prop.prompt_tokens
            prop_out = prop.completion_tokens
            prop_retries = prop.retries
            prop_quota = prop.quota_exhausted

        fb_names, head_b_fb = _format_feedback_for_heads(feedback)
        if brief.get("p2p_files") is not None:
            self._last_p2p_files = brief.get("p2p_files")
            self._last_p2p_checksums = brief.get("p2p_checksums")

        synth = self.synthesizer.synthesize_contract(
            contract,
            blueprint=brief.get("blueprint"),
            demo_mode=bool(brief.get("demo_mode", False)),
            peer_tasks=brief.get("peer_tasks"),
            model_override=brief.get("model_override"),
            reasoning_effort=brief.get("reasoning_effort"),
            p2p_files=brief.get("p2p_files"),
            p2p_checksums=brief.get("p2p_checksums"),
            judge_feedback_names=fb_names,
            head_b_feedback=head_b_fb,
        )
        ok = synth.accepted or (brief.get("demo_mode") and bool(synth.feature_patch))
        return Candidate(
            task_type="refactor",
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
            model_used=synth.model_used,
            retries=prop_retries + synth.retries,
            quota_exhausted=prop_quota or synth.quota_exhausted,
        )

    def revise(self, candidate: Candidate, feedback_items: list[dict[str, Any]]) -> Candidate:
        if candidate.contract is None:
            return Candidate(task_type="refactor", status="failed", error="No refactor contract to revise")
        brief: dict[str, Any] = {"contract": candidate.contract}
        if getattr(self, "_last_p2p_files", None) is not None:
            brief["p2p_files"] = self._last_p2p_files
            brief["p2p_checksums"] = getattr(self, "_last_p2p_checksums", None)
        if getattr(self, "_last_model_override", None) is not None:
            brief["model_override"] = self._last_model_override
        if getattr(self, "_last_reasoning_effort", None) is not None:
            brief["reasoning_effort"] = self._last_reasoning_effort
        return self.build(brief, feedback=feedback_items)

    def precondition(self, candidate: Candidate) -> ProbeResult:
        if candidate.contract is None:
            return ProbeResult(passed=False, reason="missing_contract")
        syms = [s for s in (candidate.contract.proposed_symbols or []) if s]
        if not syms or any(s.split(".")[-1].startswith("_") for s in syms):
            return ProbeResult(passed=False, reason="missing_or_private_proposed_symbols")
        iface = candidate.contract.interface
        has_iface = (
            any(str(x).strip() for x in iface)
            if isinstance(iface, list)
            else bool(str(iface or "").strip())
        )
        if not has_iface:
            return ProbeResult(passed=False, reason="missing_interface_section")
        for ref_name in (self.profile.base_commit, self.profile.default_branch):
            up = self.cartographer.check_upstream_non_existence(
                candidate.contract.target_modules,
                syms,
                ref=ref_name,
            )
            if not up.passed:
                return ProbeResult(
                    passed=False,
                    reason=f"symbol_collision:{ref_name}",
                    details={"collidingSymbols": up.collidingSymbols, "ref": ref_name},
                )
        return ProbeResult(passed=True, reason="refactor_contract_valid")
