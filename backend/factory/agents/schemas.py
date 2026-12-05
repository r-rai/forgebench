"""H3 structured Pydantic output models for all ForgeBench agents."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, model_validator

from backend.app.schemas import VariationDimension


class RouterRankedType(BaseModel):
    type: Literal["feature", "bugfix", "refactor", "unclear", "out_of_scope"]
    confidence: float = Field(ge=0.0, le=1.0)


class RouterOutput(BaseModel):
    ranked: list[RouterRankedType] = Field(min_length=1)
    restatedRequirement: str = Field(min_length=1)
    targetModules: list[str] = Field(default_factory=list)
    rationale: str = Field(min_length=1)
    clarifyingQuestions: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _validate_router_invariants(self) -> "RouterOutput":
        confs = [r.confidence for r in self.ranked]
        if confs != sorted(confs, reverse=True):
            raise ValueError("ranked must be sorted descending by confidence")
        if sum(confs) > 1.0 + 1e-6:
            raise ValueError(f"ranked confidences sum to {sum(confs):.4f} > 1.0")
        if self.ranked[0].type == "unclear" and not self.clarifyingQuestions:
            raise ValueError("clarifyingQuestions must be non-empty when top type is 'unclear'")
        return self


class JudgeScores(BaseModel):
    realism: int = Field(ge=1, le=5)
    clarity: int = Field(ge=1, le=5)
    traceability: int = Field(ge=1, le=5)
    scope: int = Field(ge=1, le=5)
    type_fit: int = Field(ge=1, le=5)
    leakage: int = Field(ge=1, le=5)


class JudgeFeedbackItem(BaseModel):
    target: Literal["head0", "headA", "headB", "headR", "router"]
    criterion: Literal["realism", "clarity", "traceability", "scope", "type_fit", "leakage"]
    issue: str = Field(min_length=1)
    quote: str = ""
    test: str = ""


class JudgeGroundingItem(BaseModel):
    requirement: str = Field(min_length=1)
    quote: str = ""
    tests: list[str] = Field(default_factory=list)


class JudgeOutput(BaseModel):
    verdict: Literal["accept", "revise", "reject", "uncertain"]
    scores: JudgeScores
    feedback: list[JudgeFeedbackItem] = Field(default_factory=list)
    grounding: list[JudgeGroundingItem] = Field(default_factory=list)


class Head0Contract(BaseModel):
    """H3 Pydantic schema for Head 0 contract proposals across feature, bugfix, and refactor."""

    task_id: str
    slug: str
    title: str
    dimension: VariationDimension
    target_modules: list[str]
    proposed_symbols: list[str] = Field(default_factory=list)
    public_api_contract: list[str] = Field(default_factory=list)
    error_contracts: list[str] = Field(default_factory=list)
    instruction_md: str
    non_goals: list[str] = Field(default_factory=list)
    task_type: Literal["feature", "bugfix", "refactor"] = "feature"
    instruction_style: Literal["technical", "business"] = "technical"
    interface: list[str] = Field(default_factory=list)
    acceptance_criteria: list[str] = Field(default_factory=list)


class ReporterOutput(BaseModel):
    """H3 Pydantic schema for Head R user-facing bug report output."""

    title: str = Field(min_length=1)
    summary: str = Field(min_length=1)
    environment: str = Field(min_length=1)
    stepsToReproduce: list[str] = Field(min_length=1)
    expected: str = Field(min_length=1)
    actual: str = Field(min_length=1)
    impact: str = Field(min_length=1)
    instructionMd: str = Field(min_length=1)


class BugSmithEdit(BaseModel):
    path: str = Field(min_length=1)
    search: str = Field(min_length=1)
    replace: str


class BugSmithOutput(BaseModel):
    """H3 Pydantic schema for Bug Smith single-function bug injection."""

    targetFile: str = Field(min_length=1)
    targetQualname: str = Field(min_length=1)
    edits: list[BugSmithEdit] = Field(min_length=1)
    bugNotes: str = Field(min_length=1)
    bugCategory: str = Field(min_length=1)


class GroundingCheckOutput(BaseModel):
    """H3 Pydantic schema for advisory Gemini Decision 1 per-test grounding pre-check."""

    perTest: dict[str, float] = Field(default_factory=dict)
    flagged: list[str] = Field(default_factory=list)
