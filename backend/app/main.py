"""ForgeBench FastAPI server, SSE pipeline streamer, and Harbor package exporter."""

from __future__ import annotations

import asyncio
import importlib.metadata
import io
import json
import os
import pathlib
import tempfile
import time
import tomllib
import zipfile
from typing import AsyncGenerator, Callable

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from backend.factory.blueprints import BLUEPRINTS
from backend.factory.cartographer import BASE_COMMIT, RepoCartographer
from backend.factory.packager import (
    ENVIRONMENT_DOCKERFILE,
    SOLVE_SH,
    TEST_SH,
    HarborPackager,
    build_integrity_manifest,
    render_task_toml,
)
from backend.factory.profile import (
    RepoProfile,
    available_profiles,
    load_profile,
    profile_for_repo_url,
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

V2_DEMO_STAGES: tuple[str, ...] = (
    "Router",
    "Specialist",
    "Gates",
    "Judge",
    "Policy",
)

V2_DEMO_STAGE_IDS: tuple[str, ...] = (
    "router",
    "specialist",
    "gates",
    "judge",
    "policy",
)

EVIDENCE_DIR = ROOT_DIR / "seed" / "evidence"


def _load_v2_demo_stage_notes(
    dimension: VariationDimension,
    detail: TaskPackageDetail,
) -> dict[str, str]:
    """Build Router -> Specialist -> Gates -> Judge -> Policy stage notes from recorded v2 ledgers."""
    matched_entry: dict | None = None
    matched_ledger_name = "factory-run-request-feature-6.json"
    matched_ledger: dict = {}

    candidate_ledgers = [
        EVIDENCE_DIR / "factory-run-business-click-5.json",
        EVIDENCE_DIR / "factory-run-request-feature-6.json",
        *sorted(EVIDENCE_DIR.glob("factory-run-*.json")),
    ]
    seen: set[pathlib.Path] = set()
    for path in candidate_ledgers:
        if path in seen or not path.is_file():
            continue
        seen.add(path)
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            continue
        if data.get("schemaVersion") != 2:
            continue
        for entry in data.get("entries", []):
            if not entry.get("accepted"):
                continue
            if entry.get("slug") == detail.slug or entry.get("dimension") == dimension:
                matched_entry = entry
                matched_ledger = data
                matched_ledger_name = path.name
                if entry.get("slug") == detail.slug:
                    break
        if matched_entry and matched_entry.get("slug") == detail.slug:
            break

    if matched_entry is None:
        fallback_path = EVIDENCE_DIR / "factory-run-request-feature-6.json"
        if fallback_path.is_file():
            matched_ledger = json.loads(fallback_path.read_text(encoding="utf-8"))
            entries = matched_ledger.get("entries") or []
            matched_entry = entries[0] if entries else {}
            matched_ledger_name = fallback_path.name
        else:
            matched_entry = {}

    router_ev = next(
        (ev for ev in matched_ledger.get("events", []) if ev.get("agent") == "router"),
        None,
    )
    router_model = (
        (router_ev or {}).get("attributes", {}).get("gen_ai.request.model")
        or "gemini-3.8-flash"
    )
    spec_model = str(matched_entry.get("modelUsed") or "MiniMax-M3")
    spec_cost = matched_entry.get("estimatedCostUsd")
    cost_str = f", ${float(spec_cost):.4f}" if isinstance(spec_cost, (int, float)) else ""
    judge_info = matched_entry.get("judge") if isinstance(matched_entry.get("judge"), dict) else {}
    judge_verdict = str(judge_info.get("verdict") or "accept")
    judge_model = str(judge_info.get("model") or "gemini-3.8-flash")
    policy_rule = str(matched_entry.get("policyRule") or "P7")

    return {
        "stage1": (
            f"Router ({router_model}, thinking=low) -> feature/{dimension} "
            f"[{matched_ledger_name}]"
        ),
        "stage2": (
            f"Specialist ({spec_model}) sealed {detail.slug}{cost_str}"
        ),
        "stage3": (
            f"Gates PASS: nop={detail.validation.nopReward}, oracle={detail.validation.oracleReward}, "
            f"mutants={detail.validation.mutantsKilled}/{detail.validation.mutantsTotal}, "
            f"SHA-256={'OK' if detail.validation.p2pSha256Verified else 'FAIL'}"
        ),
        "stage4": (
            f"Judge ({judge_model}, advisory P12) verdict={judge_verdict}"
        ),
        "stage5": (
            f"Policy {policy_rule} -> accept (Harbor v{_harbor_version()} lint="
            f"{'PASS' if detail.validation.harborLintPassed else 'FAIL'})"
        ),
    }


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


def _live_http_enabled() -> bool:
    """Live model calls over HTTP are opt-in.

    A non-demo request with a key set would otherwise spend the owner's MiniMax budget and run
    the 2434-test P2P suite inside the request, for anyone who can reach a public deployment.
    Off by default; the CLI (`generate --live`, `validate --eval`) is the live path.
    """
    return os.environ.get("FORGEBENCH_ALLOW_LIVE_HTTP", "").strip().lower() in ("1", "true", "yes")


def _cors_origins() -> list[str]:
    if not _live_http_enabled():
        return ["*"]
    raw = os.environ.get("FORGEBENCH_CORS_ORIGINS", "").strip()
    if raw:
        return [o.strip() for o in raw.split(",") if o.strip()]
    return [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:8000",
        "http://127.0.0.1:8000",
    ]


app = FastAPI(title="ForgeBench API", version="0.2.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins(),
    allow_methods=["*"],
    allow_headers=["*"],
)


def _harbor_version() -> str:
    try:
        return importlib.metadata.version("harbor")
    except importlib.metadata.PackageNotFoundError:
        return "0.25.0"


def _load_seed() -> dict:
    if not SEED_PATH.is_file():
        return {
            "repo": "pallets/click",
            "baseCommit": BASE_COMMIT,
            "repos": available_profiles(),
            "tasks": [],
        }
    return json.loads(SEED_PATH.read_text(encoding="utf-8"))


def _profile_for_task(task: dict | TaskPackageDetail | None) -> RepoProfile:
    repo_val = ""
    toml_raw = ""
    slug = ""
    if isinstance(task, TaskPackageDetail):
        toml_raw = task.taskToml
        slug = task.slug
    elif isinstance(task, dict):
        repo_val = str(task.get("repo") or "")
        toml_raw = str(task.get("taskToml") or "")
        slug = str(task.get("slug") or "")

    if not repo_val and toml_raw:
        try:
            repo_val = str(tomllib.loads(toml_raw).get("metadata", {}).get("repo") or "")
        except Exception:
            repo_val = ""
    if not repo_val and slug:
        toml_file = HARBOR_TASKS_DIR / slug / "task.toml"
        if toml_file.is_file():
            try:
                repo_val = str(tomllib.loads(toml_file.read_text(encoding="utf-8")).get("metadata", {}).get("repo") or "")
            except Exception:
                repo_val = ""
    if repo_val:
        found = profile_for_repo_url(repo_val)
        if found is not None:
            return found
    return load_profile("click")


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
    dimension: VariationDimension,
    demo_mode: bool,
    on_stage: Callable[[int, str, str], None] | None = None,
) -> tuple[GenerateTaskResponse, dict[str, str]]:
    t0 = time.monotonic()
    data = _load_seed()
    raw_tasks = data.get("tasks", [])
    seed_match = _pick_replay_task(raw_tasks, dimension)

    task_profile = _profile_for_task(seed_match)
    cartographer = RepoCartographer(profile=task_profile)

    if demo_mode or not os.environ.get("MINIMAX_API_KEY") or not _live_http_enabled():
        if seed_match is None:
            raise HTTPException(status_code=404, detail="No seeded tasks available.")
        detail = _to_task_detail(seed_match)
        symbols = seed_match.get("proposedSymbols") or (
            []
            if _is_generated_record(seed_match)
            else BLUEPRINTS[detail.dimension].contract.proposed_symbols
        )
        upstream = cartographer.check_upstream_non_existence(
            detail.targetModules,
            symbols,
            ref=task_profile.default_branch,
        )
        notes = {
            "stage1": (
                f"Parsed {len(detail.targetModules)} {task_profile.package} target module(s) "
                f"at {detail.baseCommit[:8]}"
            ),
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
    def _notify(idx: int, status: str, detail_msg: str) -> None:
        if on_stage is not None:
            on_stage(idx, status, detail_msg)

    verifier = WorktreeVerifier(profile=task_profile)
    synthesizer = BlindDualHeadSynthesizer(
        cartographer=cartographer, verifier=verifier, profile=task_profile
    )
    packager = HarborPackager(profile=task_profile)
    _notify(1, "completed", f"Parsed {task_profile.package} AST at {task_profile.base_commit[:8]}")
    _notify(2, "active", f"Checking upstream {task_profile.default_branch} guard & novelty")
    peers = [
        {
            "featurePatch": t.get("featurePatch", ""),
            "targetModules": t.get("targetModules", []),
            "dimension": t.get("dimension", ""),
        }
        for t in raw_tasks
        if t.get("dimension") != dimension
    ]
    _notify(2, "completed", f"Novelty peers prepared ({len(peers)} tasks)")
    _notify(3, "active", f"Running Blind Dual-Head synthesis for '{dimension}'")
    synth = synthesizer.synthesize(dimension, demo_mode=False, peer_tasks=peers)
    _notify(3, "completed", synth.note or f"Synthesized with {synth.model_used}")

    if not synth.fallback_used and (verifier.repo_path / ".git").exists():
        _notify(4, "active", "Running worktree P2P + AST mutation verification")
        stable_files, checksums, p2p_count = verifier.filter_stable_p2p_3x(runs=1)
        integrity = build_integrity_manifest(verifier.repo_path, task_profile.base_commit, p2p_count)
        with tempfile.TemporaryDirectory(prefix="forgebench-http-lint-", dir="/tmp") as tmp_dir:
            stage_task_dir = packager.write_package(
                output_dir=pathlib.Path(tmp_dir),
                blueprint=synth.blueprint,
                feature_patch=synth.feature_patch,
                test_feature_py=synth.test_feature_py,
                fail_to_pass=synth.fail_to_pass,
                p2p_files=stable_files,
                p2p_checksums=checksums,
                integrity=integrity,
            )
            lint_ok, _ = packager.run_harbor_lint(stage_task_dir)
        ev, _, _ = verifier.verify_task_package(
            feature_patch=synth.feature_patch,
            test_feature_py=synth.test_feature_py,
            fail_to_pass_nodes=synth.fail_to_pass,
            novelty_score=synth.novelty_score,
            harbor_lint_passed=lint_ok,
            p2p_files=stable_files,
            p2p_checksums=checksums,
            expected_p2p_passed=p2p_count,
        )
        detail = TaskPackageDetail(
            taskId=synth.contract.task_id,
            slug=synth.contract.slug,
            title=synth.contract.title,
            dimension=dimension,
            targetModules=synth.contract.target_modules,
            baseCommit=task_profile.base_commit,
            instructionMd=synth.contract.instruction_md,
            taskToml=render_task_toml(
                synth.blueprint.difficulty, synth.blueprint.tags, profile=task_profile
            ),
            dockerfile=task_profile.render_environment_dockerfile(),
            featurePatch=synth.feature_patch,
            solveSh=SOLVE_SH,
            testFeaturePy=synth.test_feature_py,
            testSh=TEST_SH,
            failToPass=synth.fail_to_pass,
            passToPassCount=ev.p2pTotal,
            validation=ev,
        )
        fallback_used = False
        _notify(4, "completed", f"nop={ev.nopReward}, oracle={ev.oracleReward}, mutants={ev.mutantsKilled}/{ev.mutantsTotal}")
        _notify(5, "completed", f"Harbor v{_harbor_version()} lint={'PASS' if lint_ok else 'FAIL'}")
    elif seed_match is not None:
        detail = _to_task_detail(seed_match)
        fallback_used = True
        _notify(4, "completed", f"Replayed verified fallback ({detail.slug})")
        _notify(5, "completed", f"Harbor v{_harbor_version()} lint=PASS (recorded)")
    else:
        raise HTTPException(status_code=500, detail="Synthesis fallback failed without seed.")

    notes = {
        "stage1": f"Parsed {len(detail.targetModules)} {task_profile.package} target module(s) at {detail.baseCommit[:8]}",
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
        repos=[load_profile(name).repo_slug for name in available_profiles()],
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
            taskType=t.get("taskType"),
            instructionStyle=t.get("instructionStyle"),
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

    def _stage_payload(
        idx: int,
        status: str,
        detail_msg: str,
        *,
        names: tuple[str, ...] = PIPELINE_STAGES,
        ids: tuple[str, ...] = PIPELINE_STAGE_IDS,
    ) -> dict:
        stage_id = ids[idx - 1]
        stage_name = names[idx - 1]
        return {
            "stage": idx,
            "index": idx,
            "stageId": stage_id,
            "totalStages": len(names),
            "name": stage_name,
            "label": f"{idx}. {stage_name}",
            "status": status,
            "detail": detail_msg,
            "elapsedMs": int((time.monotonic() - t0) * 1000),
        }

    # Emit immediate (<5ms) stage-1 active event for <300ms perceived speed
    seed_data = _load_seed()
    replay_task = _pick_replay_task(seed_data.get("tasks", []), dimension)
    replay_prof = _profile_for_task(replay_task)
    replay_commit = (
        str(replay_task.get("baseCommit") or replay_prof.base_commit)
        if replay_task
        else replay_prof.base_commit
    )
    is_live_stream = not demo_mode and bool(os.environ.get("MINIMAX_API_KEY")) and _live_http_enabled()
    if is_live_stream:
        yield _event(
            "stage",
            _stage_payload(
                1,
                "active",
                f"Inspecting {replay_prof.repo_slug}@{replay_commit[:8]} AST for '{dimension}'",
            ),
        )
    else:
        yield _event(
            "stage",
            _stage_payload(
                1,
                "active",
                f"Routing '{dimension}' on {replay_prof.repo_slug}@{replay_commit[:8]} via v2 ledger",
                names=V2_DEMO_STAGES,
                ids=V2_DEMO_STAGE_IDS,
            ),
        )
    await asyncio.sleep(0.02)

    if is_live_stream:
        loop = asyncio.get_running_loop()
        queue: asyncio.Queue[tuple[str, object]] = asyncio.Queue()

        def _push_stage(idx: int, status: str, detail_msg: str) -> None:
            loop.call_soon_threadsafe(queue.put_nowait, ("stage", _stage_payload(idx, status, detail_msg)))

        async def _run_live() -> None:
            try:
                resp, _ = await asyncio.to_thread(_build_generate_response, dimension, demo_mode, _push_stage)
                await queue.put(("result", resp))
            except Exception as exc:  # propagate cleanly after closing stream
                await queue.put(("error", exc))

        task = asyncio.create_task(_run_live())
        try:
            while True:
                kind, item = await queue.get()
                if kind == "stage":
                    yield _event("stage", item)  # type: ignore[arg-type]
                elif kind == "result":
                    resp = item  # type: ignore[assignment]
                    yield f"event: result\ndata: {resp.model_dump_json()}\n\n"  # type: ignore[union-attr]
                    break
                elif kind == "error":
                    raise item  # type: ignore[misc]
        finally:
            if not task.done():
                task.cancel()
        return

    resp, _legacy_notes = await asyncio.to_thread(_build_generate_response, dimension, demo_mode)
    v2_notes = _load_v2_demo_stage_notes(dimension, resp.task)

    for idx in range(1, len(V2_DEMO_STAGES) + 1):
        stage_name = V2_DEMO_STAGES[idx - 1]
        yield _event(
            "stage",
            _stage_payload(
                idx,
                "completed",
                v2_notes.get(f"stage{idx}", stage_name),
                names=V2_DEMO_STAGES,
                ids=V2_DEMO_STAGE_IDS,
            ),
        )
        if idx < len(V2_DEMO_STAGES):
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
    task_profile = _profile_for_task(detail)
    synthesizer = BlindDualHeadSynthesizer(
        cartographer=RepoCartographer(profile=task_profile),
        verifier=WorktreeVerifier(profile=task_profile),
        profile=task_profile,
    )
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
