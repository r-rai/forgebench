"""ForgeBench FastAPI walking skeleton and API routes."""

from __future__ import annotations

import json
import os
import pathlib
import time
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from .schemas import (
    EvalRunRequest,
    EvalRunResponse,
    GenerateTaskRequest,
    GenerateTaskResponse,
    HealthResponse,
    TaskPackageDetail,
    TaskPackageSummary,
    TasksListResponse,
    VariationMetrics,
)

ROOT_DIR = pathlib.Path(__file__).resolve().parents[2]
SEED_PATH = ROOT_DIR / "seed" / "demo-data.json"


def _load_dotenv_if_present() -> None:
    env_file = ROOT_DIR / ".env"
    if not env_file.is_file():
        return
    for raw in env_file.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        os.environ.setdefault(key.strip(), val.strip().strip('"').strip("'"))


_load_dotenv_if_present()

app = FastAPI(title="ForgeBench API", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


def _load_seed() -> dict:
    return json.loads(SEED_PATH.read_text(encoding="utf-8"))


@app.get("/api/health", response_model=HealthResponse)
def health() -> HealthResponse:
    return HealthResponse(minimaxConfigured=bool(os.environ.get("MINIMAX_API_KEY")))


@app.get("/api/tasks", response_model=TasksListResponse)
def list_tasks() -> TasksListResponse:
    t0 = time.monotonic()
    data = _load_seed()
    raw_tasks = data.get("tasks", [])
    summaries = [
        TaskPackageSummary(
            taskId=t["taskId"],
            slug=t["slug"],
            title=t["title"],
            dimension=t["dimension"],
            targetModules=t["targetModules"],
            baseCommit=t["baseCommit"],
            nopReward=t["validation"]["nopReward"],
            oracleReward=t["validation"]["oracleReward"],
            mutantsKilled=t["validation"]["mutantsKilled"],
            mutantsTotal=t["validation"]["mutantsTotal"],
            noveltyScore=t["validation"]["noveltyScore"],
            minimaxReward=t.get("minimaxReward"),
        )
        for t in raw_tasks
    ]
    dims = sorted({t.dimension for t in summaries})
    n = max(len(summaries), 1)
    metrics = VariationMetrics(
        dimensionsCovered=dims,
        totalTasks=len(summaries),
        avgNoveltyScore=round(sum(t.noveltyScore for t in summaries) / n, 3),
        avgMutantKillRate=round(
            sum(t.mutantsKilled / max(t.mutantsTotal, 1) for t in summaries) / n, 3
        ),
        oraclePassRate=round(sum(t.oracleReward for t in summaries) / n, 3),
    )
    return TasksListResponse(
        tasks=summaries,
        variationMatrix=metrics,
        fallbackUsed=True,
        latencyMs=int((time.monotonic() - t0) * 1000),
    )


@app.post("/api/factory/generate", response_model=GenerateTaskResponse)
def generate_task(req: GenerateTaskRequest) -> GenerateTaskResponse:
    t0 = time.monotonic()
    data = _load_seed()
    match = next(
        (t for t in data.get("tasks", []) if t["dimension"] == req.dimension),
        data["tasks"][0],
    )
    detail = TaskPackageDetail(**{k: v for k, v in match.items() if k != "minimaxReward"})
    return GenerateTaskResponse(
        task=detail,
        validation=detail.validation,
        latencyMs=int((time.monotonic() - t0) * 1000),
        modelUsed=os.environ.get("MINIMAX_MODEL", "MiniMax-M3.1-Flash"),
        fallbackUsed=True,
    )


@app.post("/api/eval/run", response_model=EvalRunResponse)
def run_eval(req: EvalRunRequest) -> EvalRunResponse:
    t0 = time.monotonic()
    data = _load_seed()
    match = next((t for t in data.get("tasks", []) if t["taskId"] == req.taskId), None)
    if not match:
        raise HTTPException(status_code=404, detail=f"Unknown taskId: {req.taskId}")
    f2p_total = match["validation"]["f2pTotal"]
    reward = float(match.get("minimaxReward") or 0.67)
    f2p_passed = round(reward * f2p_total)
    return EvalRunResponse(
        taskId=match["taskId"],
        reward=reward,
        f2pPassed=f2p_passed,
        f2pTotal=f2p_total,
        p2pPassed=match["validation"]["p2pPassed"],
        p2pTotal=match["validation"]["p2pTotal"],
        patchDiff=match["featurePatch"],
        latencyMs=int((time.monotonic() - t0) * 1000),
        modelUsed=req.candidateModel,
        fallbackUsed=True,
    )
