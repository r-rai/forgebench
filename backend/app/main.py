"""ForgeBench FastAPI server, SSE pipeline streamer, and Harbor package exporter."""

from __future__ import annotations

import asyncio
import importlib.metadata
import io
import json
import os
import pathlib
import time
import zipfile
from typing import AsyncGenerator

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from backend.factory.blueprints import BLUEPRINTS
from backend.factory.cartographer import BASE_COMMIT, ClickCartographer
from backend.factory.packager import (
    ENVIRONMENT_DOCKERFILE,
    SOLVE_SH,
    TEST_SH,
    render_task_toml,
)
from backend.factory.synthesizer import BlindDualHeadSynthesizer, NoRecordedEvalError
from backend.factory.verifier import WorktreeVerifier

from .schemas import (
    EvalRunRequest,
    EvalRunResponse,
    GenerateTaskRequest,
    GenerateTaskResponse,
    HealthResponse,
    TaskPackageDetail,
    TaskPackageSummary,
    TasksListResponse,
    VariationDimension,
    VariationMetrics,
)

ROOT_DIR = pathlib.Path(__file__).resolve().parents[2]
SEED_PATH = ROOT_DIR / "seed" / "demo-data.json"
HARBOR_TASKS_DIR = ROOT_DIR / "harbor_tasks"
FRONTEND_DIST_DIR = ROOT_DIR / "frontend" / "dist"

# modelUsed label when a task comes from a curated blueprint rather than live MiniMax output.
CURATED_BLUEPRINT_LABEL = "curated-blueprint"

PIPELINE_STAGES: tuple[str, ...] = (
    "AST Cartography",
    "Contract & Novelty Lock",
    "Blind Dual-Head Synthesis",
    "Worktree + Mutation Score",
    "Harbor v0.25 Seal",
)

PIPELINE_STAGE_IDS: tuple[str, ...] = (
    "ast_cartography",
    "contract_novelty",
    "dual_head_synthesis",
    "worktree_mutant_proof",
    "harbor_seal",
)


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

app = FastAPI(title="ForgeBench API", version="0.2.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


def _live_http_enabled() -> bool:
    """Live model calls over HTTP are opt-in.

    A non-demo request with a key set would otherwise spend the owner's MiniMax budget and run
    the 2434-test P2P suite inside the request, for anyone who can reach a public deployment.
    Off by default; the CLI (`generate --live`, `validate --eval`) is the live path.
    """
    return os.environ.get("FORGEBENCH_ALLOW_LIVE_HTTP", "").strip().lower() in ("1", "true", "yes")


def _harbor_version() -> str:
    try:
        return importlib.metadata.version("harbor")
    except importlib.metadata.PackageNotFoundError:
        return "0.25.0"


def _load_seed() -> dict:
    if not SEED_PATH.is_file():
        return {"repo": "pallets/click", "baseCommit": BASE_COMMIT, "tasks": []}
    return json.loads(SEED_PATH.read_text(encoding="utf-8"))


def _to_task_detail(raw: dict) -> TaskPackageDetail:
    allowed = set(TaskPackageDetail.model_fields.keys())
    return TaskPackageDetail(**{k: v for k, v in raw.items() if k in allowed})


def _find_task_record(task_id: str) -> dict | None:
    data = _load_seed()
    for t in data.get("tasks", []):
        if t.get("taskId") == task_id or t.get("slug") == task_id:
            return t
    return None


def _is_generated_record(task: dict) -> bool:
    """A seed task that Head 0 + the blind dual heads produced (not a curated blueprint)."""
    return task.get("fallbackUsed") is False and task.get("modelUsed") not in (
        None,
        CURATED_BLUEPRINT_LABEL,
    )


def _pick_replay_task(raw_tasks: list[dict], dimension: VariationDimension) -> dict | None:
    """Replay the factory's own output when it has one for this dimension, else the curated task."""
    in_dim = [t for t in raw_tasks if t.get("dimension") == dimension]
    return (
        next((t for t in in_dim if _is_generated_record(t)), None)
        or (in_dim[0] if in_dim else None)
        or (raw_tasks[0] if raw_tasks else None)
    )


def _build_generate_response(
    dimension: VariationDimension, demo_mode: bool
) -> tuple[GenerateTaskResponse, dict[str, str]]:
    t0 = time.monotonic()
    data = _load_seed()
    raw_tasks = data.get("tasks", [])
    seed_match = _pick_replay_task(raw_tasks, dimension)

    cartographer = ClickCartographer()

    if demo_mode or not os.environ.get("MINIMAX_API_KEY") or not _live_http_enabled():
        if seed_match is None:
            raise HTTPException(status_code=404, detail="No seeded tasks available.")
        detail = _to_task_detail(seed_match)
        symbols = seed_match.get("proposedSymbols") or BLUEPRINTS[detail.dimension].contract.proposed_symbols
        upstream = cartographer.check_upstream_non_existence(
            detail.targetModules,
            symbols,
            ref="main",
        )
        notes = {
            "stage1": f"Parsed {len(detail.targetModules)} click target module(s) at {BASE_COMMIT[:8]}",
            "stage2": (
                f"Upstream main guard {'PASS' if upstream.passed else 'FAIL'} "
                f"({upstream.checkedRef}, {len(symbols)} symbols); "
                f"novelty={detail.validation.noveltyScore}"
            ),
            "stage3": (
                f"Replayed recorded Head 0 + blind dual-head output ({seed_match.get('modelUsed')}, "
                f"{detail.slug}) from the CLI-verified seed"
                if _is_generated_record(seed_match)
                else f"Replayed {CURATED_BLUEPRINT_LABEL} package ({detail.slug}) from the CLI-verified seed"
            ),
            "stage4": (
                f"nop={detail.validation.nopReward}, oracle={detail.validation.oracleReward}, "
                f"mutants={detail.validation.mutantsKilled}/{detail.validation.mutantsTotal} killed"
            ),
            "stage5": (
                f"Harbor v{_harbor_version()} lint={'PASS' if detail.validation.harborLintPassed else 'FAIL'}, "
                f"SHA-256={'OK' if detail.validation.p2pSha256Verified else 'FAIL'}"
            ),
        }
        resp = GenerateTaskResponse(
            task=detail,
            validation=detail.validation,
            latencyMs=max(1, int((time.monotonic() - t0) * 1000)),
            modelUsed=str(seed_match.get("modelUsed") or CURATED_BLUEPRINT_LABEL),
            fallbackUsed=True,
        )
        return resp, notes

    # Live path: attempt real Blind Dual-Head synthesis + worktree verification with 10s fallback
    verifier = WorktreeVerifier()
    synthesizer = BlindDualHeadSynthesizer(cartographer=cartographer, verifier=verifier)
    peers = [
        {
            "featurePatch": t.get("featurePatch", ""),
            "targetModules": t.get("targetModules", []),
            "dimension": t.get("dimension", ""),
        }
        for t in raw_tasks
        if t.get("dimension") != dimension
    ]
    synth = synthesizer.synthesize(dimension, demo_mode=False, peer_tasks=peers)

    if not synth.fallback_used and (verifier.repo_path / ".git").exists():
        ev, _, _ = verifier.verify_task_package(
            feature_patch=synth.feature_patch,
            test_feature_py=synth.test_feature_py,
            fail_to_pass_nodes=synth.fail_to_pass,
            novelty_score=synth.novelty_score,
            harbor_lint_passed=True,
        )
        detail = TaskPackageDetail(
            taskId=synth.contract.task_id,
            slug=synth.contract.slug,
            title=synth.contract.title,
            dimension=dimension,
            targetModules=synth.contract.target_modules,
            baseCommit=BASE_COMMIT,
            instructionMd=synth.contract.instruction_md,
            taskToml=render_task_toml(synth.blueprint.difficulty, synth.blueprint.tags),
            dockerfile=ENVIRONMENT_DOCKERFILE,
            featurePatch=synth.feature_patch,
            solveSh=SOLVE_SH,
            testFeaturePy=synth.test_feature_py,
            testSh=TEST_SH,
            failToPass=synth.fail_to_pass,
            passToPassCount=ev.p2pTotal,
            validation=ev,
        )
        fallback_used = False
    elif seed_match is not None:
        detail = _to_task_detail(seed_match)
        fallback_used = True
    else:
        raise HTTPException(status_code=500, detail="Synthesis fallback failed without seed.")

    notes = {
        "stage1": f"Parsed {len(detail.targetModules)} click target module(s) at {BASE_COMMIT[:8]}",
        "stage2": f"Upstream main guard {'PASS' if synth.upstream_check.passed else 'FAIL'}; novelty={detail.validation.noveltyScore}",
        "stage3": synth.note or f"Synthesized with {synth.model_used}",
        "stage4": (
            f"nop={detail.validation.nopReward}, oracle={detail.validation.oracleReward}, "
            f"mutants={detail.validation.mutantsKilled}/{detail.validation.mutantsTotal} killed"
        ),
        "stage5": (
            f"Harbor v{_harbor_version()} lint={'PASS' if detail.validation.harborLintPassed else 'FAIL'}, "
            f"SHA-256={'OK' if detail.validation.p2pSha256Verified else 'FAIL'}"
        ),
    }
    resp = GenerateTaskResponse(
        task=detail,
        validation=detail.validation,
        latencyMs=max(1, int((time.monotonic() - t0) * 1000)),
        # Credit MiniMax only when its live synthesis was actually accepted.
        modelUsed=synth.model_used if not synth.fallback_used else CURATED_BLUEPRINT_LABEL,
        fallbackUsed=fallback_used,
    )
    return resp, notes


def _add_task_dir_to_zip(zf: zipfile.ZipFile, task_dir: pathlib.Path, arc_prefix: str) -> None:
    skip_parts = {"__pycache__", ".pytest_cache", ".venv", "node_modules"}
    for item in sorted(task_dir.rglob("*")):
        if not item.is_file():
            continue
        rel = item.relative_to(task_dir)
        if any(part in skip_parts for part in rel.parts) or item.name.endswith(".pyc"):
            continue
        zf.write(item, arcname=str(pathlib.PurePosixPath(arc_prefix) / rel.as_posix()))


def _missing_package_error(what: str) -> HTTPException:
    # Never synthesize a package from seed metadata: tests/test.sh needs grade.py,
    # integrity.json, p2p_checksums.json and pass_to_pass.json exactly as verified on disk.
    return HTTPException(
        status_code=409,
        detail=(
            f"Harbor package {what} is not on disk; regenerate it with "
            "`python -m backend.cli validate` before exporting."
        ),
    )


@app.get("/api/health", response_model=HealthResponse)
def health() -> HealthResponse:
    return HealthResponse(
        minimaxConfigured=bool(os.environ.get("MINIMAX_API_KEY")),
        harborVersion=_harbor_version(),
    )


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
        latencyMs=max(1, int((time.monotonic() - t0) * 1000)),
    )


@app.get("/api/tasks/export-suite")
def export_suite() -> StreamingResponse:
    task_dirs = (
        sorted(
            d
            for d in HARBOR_TASKS_DIR.iterdir()
            if d.is_dir() and (d / "task.toml").is_file()
        )
        if HARBOR_TASKS_DIR.is_dir()
        else []
    )
    if not task_dirs:
        raise _missing_package_error("directories under harbor_tasks/")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for td in task_dirs:
            _add_task_dir_to_zip(zf, td, td.name)
    buf.seek(0)
    return StreamingResponse(
        buf,
        media_type="application/zip",
        headers={
            "Content-Disposition": 'attachment; filename="forgebench-harbor-suite.zip"'
        },
    )


@app.get("/api/tasks/{taskId}", response_model=TaskPackageDetail)
def get_task(taskId: str) -> TaskPackageDetail:
    match = _find_task_record(taskId)
    if not match:
        raise HTTPException(status_code=404, detail=f"Unknown taskId: {taskId}")
    return _to_task_detail(match)


@app.get("/api/tasks/{taskId}/export")
def export_task(taskId: str) -> StreamingResponse:
    match = _find_task_record(taskId)
    if not match:
        raise HTTPException(status_code=404, detail=f"Unknown taskId: {taskId}")
    detail = _to_task_detail(match)
    disk_dir = HARBOR_TASKS_DIR / detail.slug
    if not (disk_dir / "task.toml").is_file():
        raise _missing_package_error(f"harbor_tasks/{detail.slug}/")

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        _add_task_dir_to_zip(zf, disk_dir, detail.slug)
    buf.seek(0)
    return StreamingResponse(
        buf,
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="{detail.slug}.zip"'
        },
    )


@app.post("/api/factory/generate", response_model=GenerateTaskResponse)
def generate_task(req: GenerateTaskRequest) -> GenerateTaskResponse:
    resp, _ = _build_generate_response(req.dimension, req.demoMode)
    return resp


async def _sse_factory_stream(
    dimension: VariationDimension, demo_mode: bool
) -> AsyncGenerator[str, None]:
    t0 = time.monotonic()

    def _event(name: str, payload: dict) -> str:
        return f"event: {name}\ndata: {json.dumps(payload)}\n\n"

    # Emit immediate (<5ms) stage-1 active event for <300ms perceived speed
    yield _event(
        "stage",
        {
            "stage": 1,
            "index": 1,
            "stageId": PIPELINE_STAGE_IDS[0],
            "totalStages": len(PIPELINE_STAGES),
            "name": PIPELINE_STAGES[0],
            "label": f"1. {PIPELINE_STAGES[0]}",
            "status": "active",
            "detail": f"Inspecting pallets/click@{BASE_COMMIT[:8]} AST for '{dimension}'",
            "elapsedMs": int((time.monotonic() - t0) * 1000),
        },
    )
    await asyncio.sleep(0.02)

    resp, notes = await asyncio.to_thread(_build_generate_response, dimension, demo_mode)

    for idx, (stage_id, stage_name) in enumerate(
        zip(PIPELINE_STAGE_IDS, PIPELINE_STAGES, strict=True), 1
    ):
        yield _event(
            "stage",
            {
                "stage": idx,
                "index": idx,
                "stageId": stage_id,
                "totalStages": len(PIPELINE_STAGES),
                "name": stage_name,
                "label": f"{idx}. {stage_name}",
                "status": "completed",
                "detail": notes.get(f"stage{idx}", stage_name),
                "elapsedMs": int((time.monotonic() - t0) * 1000),
            },
        )
        if idx < len(PIPELINE_STAGES):
            await asyncio.sleep(0.025)

    yield f"event: result\ndata: {resp.model_dump_json()}\n\n"


@app.get("/api/factory/generate/stream")
async def generate_task_stream_get(
    dimension: VariationDimension = Query(default="constraints"),
    demoMode: bool = Query(default=True),
) -> StreamingResponse:
    return StreamingResponse(
        _sse_factory_stream(dimension, demoMode),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.post("/api/factory/generate/stream")
async def generate_task_stream_post(req: GenerateTaskRequest) -> StreamingResponse:
    return StreamingResponse(
        _sse_factory_stream(req.dimension, req.demoMode),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.post("/api/eval/run", response_model=EvalRunResponse)
def run_eval(req: EvalRunRequest) -> EvalRunResponse:
    match = _find_task_record(req.taskId)
    if not match:
        raise HTTPException(status_code=404, detail=f"Unknown taskId: {req.taskId}")
    detail = _to_task_detail(match)
    synthesizer = BlindDualHeadSynthesizer()
    disk_tests = HARBOR_TASKS_DIR / detail.slug / "tests"
    p2p_files = None
    p2p_checksums = None
    if (disk_tests / "pass_to_pass.json").is_file() and (
        disk_tests / "p2p_checksums.json"
    ).is_file():
        p2p_files = json.loads((disk_tests / "pass_to_pass.json").read_text(encoding="utf-8"))
        p2p_checksums = json.loads(
            (disk_tests / "p2p_checksums.json").read_text(encoding="utf-8")
        )
    try:
        return synthesizer.run_candidate_eval(
            task_detail=detail,
            candidate_model=req.candidateModel,
            demo_mode=req.demoMode or not _live_http_enabled(),
            seed_record=match,
            p2p_files=p2p_files,
            p2p_checksums=p2p_checksums,
        )
    except NoRecordedEvalError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


# Single-container Studio UI static serving (Hugging Face Spaces / Docker port 7860)
if (FRONTEND_DIST_DIR / "index.html").is_file():
    assets_dir = FRONTEND_DIST_DIR / "assets"
    if assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="frontend-assets")

    @app.get("/", include_in_schema=False)
    def serve_frontend_root() -> FileResponse:
        return FileResponse(FRONTEND_DIST_DIR / "index.html")

    @app.get("/{full_path:path}", include_in_schema=False)
    def serve_frontend_spa(full_path: str) -> FileResponse:
        if full_path.startswith("api/") or full_path == "api":
            raise HTTPException(status_code=404, detail="API endpoint not found")
        candidate = (FRONTEND_DIST_DIR / full_path).resolve()
        try:
            candidate.relative_to(FRONTEND_DIST_DIR.resolve())
        except ValueError as exc:
            raise HTTPException(status_code=404, detail="Invalid path") from exc
        if candidate.is_file():
            return FileResponse(candidate)
        return FileResponse(FRONTEND_DIST_DIR / "index.html")
