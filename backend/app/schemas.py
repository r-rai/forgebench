"""Frozen API and Harbor task package schemas for ForgeBench."""

from __future__ import annotations

from typing import Literal
from pydantic import BaseModel, Field

VariationDimension = Literal[
    "constraints",
    "param_types",
    "formatting",
    "lifecycle",
    "testing",
]


class HealthResponse(BaseModel):
    status: Literal["ok"] = "ok"
    repo: str = "pallets/click"
    baseCommit: str = "cf19179e8e2fd54c601378cec9e0d21bb12b6fb1"
    minimaxConfigured: bool = False
    harborVersion: str = "0.25.0"
    repos: list[str] = Field(default_factory=list)


class MutantCheckResult(BaseModel):
    mutantId: str
    mutationType: str
    description: str
    reward: float
    killed: bool


class ValidationEvidence(BaseModel):
    harborLintPassed: bool
    nopReward: float
    oracleReward: float
    f2pPassed: int
    f2pTotal: int
    p2pPassed: int
    p2pTotal: int
    p2pSha256Verified: bool
    mutantsKilled: int
    mutantsTotal: int
    mutants: list[MutantCheckResult] = Field(default_factory=list)
    noveltyScore: float = Field(ge=0.0, le=1.0)


class TaskPackageSummary(BaseModel):
    taskId: str
    slug: str
    title: str
    dimension: VariationDimension
    targetModules: list[str]
    baseCommit: str
    nopReward: float
    oracleReward: float
    mutantsKilled: int
    mutantsTotal: int
    noveltyScore: float
    minimaxReward: float | None = None
    taskType: str | None = None
    instructionStyle: str | None = None


class TaskPackageDetail(BaseModel):
    taskId: str
    slug: str
    title: str
    dimension: VariationDimension
    targetModules: list[str]
    baseCommit: str
    instructionMd: str
    taskToml: str
    dockerfile: str
    featurePatch: str
    solveSh: str
    testFeaturePy: str
    testSh: str
    failToPass: list[str]
    passToPassCount: int
    validation: ValidationEvidence
    taskType: str | None = None
    instructionStyle: str | None = None
    basePatch: str | None = None
    bugSource: str | None = None
    bugClass: str | None = None
    refactorMetrics: dict[str, int] | None = None


class VariationMetrics(BaseModel):
    dimensionsCovered: list[VariationDimension]
    totalTasks: int
    avgNoveltyScore: float
    avgMutantKillRate: float
    oraclePassRate: float


class TasksListResponse(BaseModel):
    tasks: list[TaskPackageSummary]
    variationMatrix: VariationMetrics
    fallbackUsed: bool = False
    latencyMs: int


class GenerateTaskRequest(BaseModel):
    dimension: VariationDimension
    demoMode: bool = True


class GenerateTaskResponse(BaseModel):
    task: TaskPackageDetail
    validation: ValidationEvidence
    latencyMs: int
    modelUsed: str
    fallbackUsed: bool = False


class EvalRunRequest(BaseModel):
    taskId: str
    candidateModel: str = "MiniMax-M3.1-Flash"
    demoMode: bool = True


class EvalRunResponse(BaseModel):
    taskId: str
    reward: float = Field(ge=0.0, le=1.0)
    f2pPassed: int
    f2pTotal: int
    p2pPassed: int
    p2pTotal: int
    patchDiff: str
    latencyMs: int
    modelUsed: str
    fallbackUsed: bool = False
