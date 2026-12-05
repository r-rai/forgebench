"""ForgeBench CLI for Harbor 0.25.0 coding task generation, validation, and seed export."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import tomllib
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from dataclasses import replace as dc_replace
from datetime import datetime, timezone
from typing import Sequence

from backend.app.schemas import TaskPackageDetail
from backend.factory import policy
from backend.factory.agents.grounding_check import run_grounding_precheck
from backend.factory.agents.judge import JudgeAgent, rewrite_feedback_blind_safe, rubric_sha256
from backend.factory.blueprints import BLUEPRINTS, TaskBlueprint
from backend.factory.cartographer import BASE_COMMIT, DIMENSIONS, RepoCartographer
from backend.factory.governance.access import ContextBroker
from backend.factory.governance.guards import check_input
from backend.factory.governance.ledger import append_event, create_ledger_header, verify_ledger
from backend.factory.governance.modes import load_modes, modes_sha256
from backend.factory.memory import RepoMemoryStore
from backend.factory.orchestrator import (
    Candidate,
    Orchestrator,
    _apply_event_to_state,
    build_revise_feedback,
    format_head_b_grounding_feedback,
    format_journey_line,
    resume_from_review,
    simulate_ledger,
)
from backend.factory.packager import FB_STRUCTURE_PY, HarborPackager, build_integrity_manifest
from backend.factory.profile import RepoProfile, available_profiles, load_profile, profile_for_repo_url
from backend.factory.providers import (
    ProviderRegistry,
    is_minimax_quota_exhausted,
    resolve_role_provider_and_model,
    same_model_all_roles,
)
from backend.factory.retrieval import RetrievalIndex
from backend.factory.synthesizer import (
    REASONING_EFFORTS,
    BlindDualHeadSynthesizer,
    NoRecordedEvalError,
    _cli_synth_timeout_seconds,
    _eval_reasoning_effort,
    load_review_feedback,
)
from backend.factory.tasktypes import get_task_type_spec
from backend.factory.tasktypes.ambiguity import run_ambiguity_gate
from backend.factory.tasktypes.smells import detect_smells
from backend.factory.verifier import WorktreeVerifier

ROOT_DIR = pathlib.Path(__file__).resolve().parents[1]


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


_RECORDED_EVAL_KEYS = (
    "minimaxReward",
    "candidatePatch",
    "evalFallbackUsed",
    "evalModel",
    "evalF2pPassed",
    "evalLatencyMs",
    "evalRecordedAt",
    "evalReasoningEffort",
    "evalHarness",
    "evalMatrix",
)


def _recorded_eval_fields(prior: dict) -> dict:
    """Return a prior seed record's eval fields only if they come from a real live run."""
    if (
        prior.get("candidatePatch")
        and prior.get("evalFallbackUsed") is False
        and prior.get("minimaxReward") is not None
    ):
        return {k: prior[k] for k in _RECORDED_EVAL_KEYS if k in prior}
    return {}


def _parse_efforts(raw: str) -> list[str]:
    """`--efforts low,medium` -> validated, de-duplicated list; empty -> the configured default."""
    out: list[str] = []
    for part in (raw or "").split(","):
        eff = part.strip().lower()
        if not eff:
            continue
        if eff not in REASONING_EFFORTS:
            raise SystemExit(f"--efforts: unknown level {eff!r} (choose from {', '.join(REASONING_EFFORTS)})")
        if eff not in out:
            out.append(eff)
    return out or [_eval_reasoning_effort()]


def _eval_one_effort(synthesizer, detail, model, effort, p2p_files, p2p_checksums):
    """One live eval at one reasoning level -> (matrix row, EvalRunResponse | None)."""
    usage: dict = {}
    try:
        res = synthesizer.run_candidate_eval(
            detail,
            candidate_model=model,
            demo_mode=False,
            p2p_files=p2p_files,
            p2p_checksums=p2p_checksums,
            reasoning_effort=effort,
            usage_out=usage,
        )
    except NoRecordedEvalError as exc:
        res, error = None, str(exc).split(" (live call: ", 1)[-1].split(");", 1)[0]
    else:
        error = None
    if res is not None and res.fallbackUsed:
        res, error = None, "live call failed; replayed recording not counted"
    row = {
        "reasoningEffort": usage.get("reasoningEffort", effort),
        "evalHarness": usage.get("evalHarness", "v3-edit-blocks"),
        "reward": res.reward if res else None,
        "f2pPassed": res.f2pPassed if res else 0,
        "f2pTotal": res.f2pTotal if res else detail.validation.f2pTotal,
        "p2pPassed": res.p2pPassed if res else 0,
        "latencyMs": res.latencyMs if res else usage.get("apiLatencyMs", 0),
        "finishReason": usage.get("finishReason"),
        "promptTokens": usage.get("promptTokens", 0),
        "completionTokens": usage.get("completionTokens", 0),
        "reasoningTokens": usage.get("reasoningTokens", 0),
        "cachedTokens": usage.get("cachedTokens", 0),
        "costUsd": usage.get("costUsd", 0.0),
        "outcome": usage.get("outcome") or ("no score" if res is None else None),
        "applyError": usage.get("applyError"),
        "error": error,
    }
    return row, res


def _render_eval_report(records: list[dict], profile: RepoProfile | None = None) -> str:
    """Markdown task x reasoning-effort matrix with tokens and estimated cost."""
    matrices = {r["slug"]: r.get("evalMatrix") or [] for r in records}
    efforts = [e for e in REASONING_EFFORTS if any(row["reasoningEffort"] == e for m in matrices.values() for row in m)]
    model = next((r.get("evalModel") for r in records if r.get("evalModel")), "MiniMax-M3.1-Flash")
    model = model.split(" (reasoning:")[0]
    recorded = next((r.get("evalRecordedAt") for r in records if r.get("evalRecordedAt")), "")
    model_l = model.lower()
    if "flash" in model_l:
        per_in = os.environ.get("MINIMAX_PRICE_INPUT_PER_MTOK", "0.15")
        per_out = os.environ.get("MINIMAX_PRICE_OUTPUT_PER_MTOK", "0.60")
        per_cache = os.environ.get("MINIMAX_PRICE_CACHED_INPUT_PER_MTOK", "0.0")
    elif "m4" in model_l:
        per_in = os.environ.get("MINIMAX_M4_PRICE_INPUT_PER_MTOK", "0.80")
        per_out = os.environ.get("MINIMAX_M4_PRICE_OUTPUT_PER_MTOK", "3.10")
        per_cache = os.environ.get("MINIMAX_M4_PRICE_CACHED_INPUT_PER_MTOK", "0.05")
    else:
        per_in = os.environ.get("MINIMAX_SYNTH_PRICE_INPUT_PER_MTOK", "0.30")
        per_out = os.environ.get("MINIMAX_SYNTH_PRICE_OUTPUT_PER_MTOK", "1.20")
        per_cache = os.environ.get("MINIMAX_SYNTH_PRICE_CACHED_INPUT_PER_MTOK", "0.03")
    repo_label = (
        f"{profile.repo_slug}@{profile.base_commit[:7]}"
        if profile is not None
        else (
            f"{records[0].get('repo', 'pallets/click')}@{str(records[0].get('baseCommit', BASE_COMMIT))[:7]}"
            if records
            else f"pallets/click@{BASE_COMMIT[:7]}"
        )
    )
    p2p_counts = sorted(
        {int((r.get("validation") or {}).get("p2pTotal") or 0) for r in records if (r.get("validation") or {}).get("p2pTotal")}
    )
    p2p_desc = "/".join(str(c) for c in p2p_counts) if p2p_counts else "all"

    def cell(row: dict | None) -> str:
        if row is None:
            return "—"
        if row["reward"] is None:
            return f"no score ({row.get('error') or 'failed'})"
        cell_text = f"{row['reward']:.2f} ({row['f2pPassed']}/{row['f2pTotal']})"
        outcome = row.get("outcome")
        return f"{cell_text} — {outcome}" if outcome and outcome != "solved" else cell_text

    lines = [
        f"# MiniMax Candidate Eval — Reward × Reasoning Effort ({model})",
        "",
        f"Recorded {recorded} by `python -m backend.cli validate --eval --efforts {','.join(efforts)}` "
        f"on the {len(records)} verified `{repo_label}` Harbor tasks. Reward = `0.0` if any of the {p2p_desc} "
        "P2P tests fails, else passed F2P / total F2P. A patch that does not apply scores `0.0`.",
        "",
        "## Reward (F2P passed) per task",
        "",
        "| Task | " + " | ".join(efforts) + " |",
        "| :--- | " + " | ".join(":---:" for _ in efforts) + " |",
    ]
    for slug, matrix in matrices.items():
        by = {row["reasoningEffort"]: row for row in matrix}
        lines.append(f"| `{slug}` | " + " | ".join(cell(by.get(e)) for e in efforts) + " |")
    lines += [
        "",
        "## Totals per reasoning effort",
        "",
        "| Effort | Mean reward | Solved (1.0) | Patch applied | Input tok | Output tok (reasoning) | Mean latency | Est. cost (USD) |",
        "| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for e in efforts:
        rows = [row for m in matrices.values() for row in m if row["reasoningEffort"] == e]
        scored = [row["reward"] for row in rows if row["reward"] is not None]
        mean = sum(scored) / len(rows) if rows else 0.0
        solved = sum(1 for x in scored if x >= 1.0)
        tin = sum(row["promptTokens"] for row in rows)
        tout = sum(row["completionTokens"] for row in rows)
        treason = sum(row["reasoningTokens"] for row in rows)
        lat = sum(row["latencyMs"] for row in rows) / len(rows) / 1000 if rows else 0.0
        cost = sum(row["costUsd"] for row in rows)
        applied = sum(1 for row in rows if (row.get("outcome") or "").startswith(("applied", "solved")))
        lines.append(
            f"| `{e}` | {mean:.2f} | {solved}/{len(rows)} | {applied}/{len(rows)} | {tin:,} | {tout:,} ({treason:,}) "
            f"| {lat:.0f}s | ${cost:.4f} |"
        )
    cache_note = f" (${per_cache} / 1M cached reads)" if float(per_cache or 0) > 0 else ""
    lines += [
        "",
        f"Cost is an estimate at MiniMax list price ${per_in} / 1M input{cache_note} and ${per_out} / 1M output "
        "tokens (reasoning tokens bill as output); set `MINIMAX_PRICE_INPUT_PER_MTOK` / "
        "`MINIMAX_PRICE_OUTPUT_PER_MTOK` (or `MINIMAX_M4_PRICE_*` / `MINIMAX_SYNTH_PRICE_*` for synth models) to re-price. "
        "Failed calls still count toward cost. Mean reward counts a failed call as `0.0`.",
        "",
        "Each cell is a single sample at temperature 0.1, so repeated runs vary (a task solved at one "
        "level can fail at another, or in a rerun). Read the per-level totals as indicative, not as "
        "a ranking of reasoning levels.",
        "",
        "Method note: harness `v3-edit-blocks` — the candidate sees the full line-numbered source "
        "of every target module and emits `FILE:` + `<<<<<<< SEARCH / ======= / >>>>>>> REPLACE` edit blocks "
        "(zero repair turns; allowed edits include any `.py` file under the target package root). "
        "History: v1 used format-only unified diffs (`0/20` on `apply_patch` mixed syntax); v2 switched to full "
        "target files + strict unified diff (some context-mismatch failures); v3 eliminates unified-diff line-"
        "numbering friction by reusing Head A's search/replace applicator.",
        "",
    ]
    return "\n".join(lines)


def _parse_dimensions(
    raw: str, count: int, allowed_dims: Sequence[str] = DIMENSIONS
) -> list:
    dims = list(allowed_dims)
    if not (raw or "").strip():
        return dims[:count]
    selected = []
    for part in raw.split(","):
        dim = part.strip()
        if not dim:
            continue
        if dim not in dims:
            raise SystemExit(
                f"--dimensions: unknown dimension {dim!r} (choose from {', '.join(dims)})"
            )
        if dim not in selected:
            selected.append(dim)
    return selected


def _render_factory_run_report(payload: dict) -> str:
    """Render a human-readable Markdown ledger report for a --propose --live run."""
    entries = payload.get("entries", [])
    proposed = payload.get("proposedCount", len(entries))
    accepted = payload.get("acceptedCount", 0)
    cost = payload.get("totalCostUsd", 0.0)
    model = payload.get("modelUsed", "MiniMax-M3")
    effort = payload.get("reasoningEffort", "medium")
    recorded = payload.get("recordedAt", "")
    repo = payload.get("repo") or "pallets/click"
    base_commit = str(payload.get("baseCommit") or BASE_COMMIT)[:12]
    branch = payload.get("defaultBranch") or "main"
    p2p_n = payload.get("p2pExpectedPassed")
    p2p_label = f"{p2p_n}/{p2p_n}" if isinstance(p2p_n, int) and p2p_n > 0 else "all"
    prof_name = payload.get("profile") or ("click" if repo.endswith("/click") else repo)
    curated_n = 5 if prof_name == "click" else 0

    lines = [
        f"# ForgeBench Factory Run Ledger — {repo}",
        "",
        f"Recorded {recorded} | Repo: `{repo}@{base_commit}` | Headline: **{proposed} proposed → {accepted} accepted** | "
        f"Model: `{model}` (`reasoning_effort={effort}`) | Total est. cost: `${cost:.4f}`"
        + (" | **Warning: `sameModelAllRoles: true`** (author = grader)" if payload.get("sameModelAllRoles") else ""),
        "",
        f"Each proposal passes through Head 0 contract gates (AST + upstream `{base_commit}`/`{branch}` non-existence + "
        "dedupe + anti-leak), blind dual-head synthesis (`Head A` search/replace edit blocks blind to tests, "
        "`Head B` pytest suite blind to Head A, resample once on disagreement), local worktree gates "
        f"(`harbor lint`, `nop=0.0`, `oracle=1.0`, `{p2p_label}` P2P SHA-256, `4-8` F2P, `>=3` AST mutants, "
        "`novelty >= 0.55`), and optional Docker `harbor run` seal.",
        "",
        "## Proposals",
        "",
        "| # | Dimension | Contract | Head 0 | Head A / B | nop / oracle | F2P | Mutants | Novelty | Docker | Tokens (in / out) | Cost | Outcome |",
        "| ---: | :--- | :--- | :---: | :---: | :---: | :---: | :---: | ---: | :---: | ---: | ---: | :--- |",
    ]

    for e in entries:
        idx = e.get("index", "")
        dim = e.get("dimension", "")
        slug = e.get("slug") or "—"
        h0 = "PASS" if e.get("contractGatePassed") else "FAIL"
        ha_ok = e.get("headAApplied")
        hb_ok = e.get("headBValid")
        hab = f"{'✓' if ha_ok else '✗'} / {'✓' if hb_ok else '✗'}" if e.get("contractGatePassed") else "—"
        val = e.get("validation") or {}
        nop = val.get("nopReward")
        ora = val.get("oracleReward")
        no = f"{nop:.1f} / {ora:.1f}" if nop is not None and ora is not None else "—"
        f2p = f"{val.get('f2pPassed', 0)}/{val.get('f2pTotal', 0)}" if val else "—"
        mut = f"{val.get('mutantsKilled', 0)}/{val.get('mutantsTotal', 0)}" if val else "—"
        nov = f"{val['noveltyScore']:.2f}" if val.get("noveltyScore") is not None else "—"
        doc = e.get("docker")
        if doc:
            doc_str = f"{doc.get('nopReward')} / {doc.get('oracleReward')}"
        else:
            doc_str = "—"
        tok = f"{e.get('promptTokens', 0):,} / {e.get('completionTokens', 0):,}"
        c_str = f"${e.get('estimatedCostUsd', 0.0):.4f}"
        status = "ACCEPTED" if e.get("accepted") else "REJECTED"
        lines.append(
            f"| {idx} | `{dim}` | `{slug}` | {h0} | {hab} | {no} | {f2p} | {mut} | {nov} | {doc_str} | {tok} | {c_str} | {status} |"
        )

    rejected = [e for e in entries if not e.get("accepted")]
    if rejected:
        lines += ["", "## Rejection Log", ""]
        for e in rejected:
            lines.append(
                f"- **#{e.get('index')} `{e.get('slug') or e.get('dimension')}`**: "
                f"{e.get('rejectionReason') or 'rejected'}"
            )

    lines += [
        "",
        "## Suite Composition",
        "",
        f"- **Curated baseline blueprints ({prof_name}):** {curated_n}",
        f"- **Live Head 0 + Blind Dual-Head generated tasks accepted in this run:** {accepted}",
        "",
    ]
    return "\n".join(lines)


def _task_matches_profile(task_dir: pathlib.Path, profile: RepoProfile) -> bool:
    toml_path = task_dir / "task.toml"
    if not toml_path.is_file():
        return False
    meta = tomllib.loads(toml_path.read_text(encoding="utf-8")).get("metadata", {})
    raw_repo = str(meta.get("repo") or "").strip().rstrip("/").removesuffix(".git").lower()
    target = profile.repo_url.strip().rstrip("/").removesuffix(".git").lower()
    if not raw_repo:
        return profile.name == "click"
    return raw_repo == target or raw_repo == profile.repo_slug.lower()


def _package_and_verify_gates(
    stage_root: pathlib.Path,
    *,
    packager: HarborPackager,
    verifier: WorktreeVerifier,
    blueprint,
    feature_patch: str,
    test_feature_py: str,
    fail_to_pass: list[str],
    novelty_score: float,
    model_used: str,
    p2p_files: list[str],
    p2p_checksums: dict[str, str],
    integrity: dict,
    run_docker: bool = False,
    base_patch: str | None = None,
    extra_tags: list[str] | None = None,
    extra_metadata: dict | None = None,
) -> tuple[pathlib.Path, object, list[str], dict | None]:
    """Write a staging Harbor package, check all deterministic gates, and optionally run Docker seal."""
    contract = blueprint.contract
    spec = get_task_type_spec(getattr(contract, "task_type", "feature"))
    merged_meta = {
        "task_id": contract.task_id,
        "proposed_symbols": contract.proposed_symbols,
        "model_used": model_used,
    }
    if extra_metadata:
        merged_meta.update(extra_metadata)
    extra_files_for_pkg: dict[str, str] | None = None
    if spec.requires_fb_structure:
        extra_files_for_pkg = {"fb_structure.py": FB_STRUCTURE_PY}
        deltas = verifier.compute_refactor_deltas(feature_patch)
        merged_meta["refactor_lines_delta"] = deltas["linesDelta"]
        merged_meta["refactor_branches_delta"] = deltas["branchesDelta"]
        merged_meta["refactor_metrics"] = deltas
    stage_task_dir = packager.write_package(
        output_dir=stage_root,
        blueprint=blueprint,
        feature_patch=feature_patch,
        test_feature_py=test_feature_py,
        fail_to_pass=fail_to_pass,
        p2p_files=p2p_files,
        p2p_checksums=p2p_checksums,
        integrity=integrity,
        extra_tags=extra_tags or ["generated"],
        extra_metadata=merged_meta,
        base_patch=base_patch,
    )
    lint_ok, lint_out = packager.run_harbor_lint(stage_task_dir)
    ev, _, _ = verifier.verify_task_package(
        feature_patch=feature_patch,
        test_feature_py=test_feature_py,
        fail_to_pass_nodes=fail_to_pass,
        novelty_score=novelty_score,
        harbor_lint_passed=lint_ok,
        p2p_files=p2p_files,
        p2p_checksums=p2p_checksums,
        expected_p2p_passed=integrity.get("p2p_expected_passed"),
        base_patch=base_patch,
        extra_test_files=extra_files_for_pkg,
        mutation_mode="helper_p2p" if spec.requires_fb_structure else "patch",
        helper_symbols=list(contract.proposed_symbols) if spec.requires_fb_structure else None,
    )

    gate_failures: list[str] = []
    if not lint_ok:
        gate_failures.append(f"harbor lint failed: {lint_out}")
    if ev.nopReward != 0.0:
        gate_failures.append(f"nopReward={ev.nopReward} != 0.0")
    if ev.oracleReward != 1.0:
        gate_failures.append(f"oracleReward={ev.oracleReward} != 1.0")
    if not ev.p2pSha256Verified or ev.p2pPassed != ev.p2pTotal:
        gate_failures.append(f"P2P={ev.p2pPassed}/{ev.p2pTotal} sha={ev.p2pSha256Verified}")
    if not (spec.f2p_min <= ev.f2pTotal <= spec.f2p_max) or ev.f2pPassed != ev.f2pTotal:
        gate_failures.append(f"F2P={ev.f2pPassed}/{ev.f2pTotal}")
    if ev.mutantsKilled < spec.min_mutants_killed:
        gate_failures.append(f"mutantsKilled={ev.mutantsKilled} < {spec.min_mutants_killed}")
    if spec.name == "feature" and ev.noveltyScore < 0.55:
        gate_failures.append(f"noveltyScore={ev.noveltyScore} < 0.55")

    docker_summary: dict | None = None
    if not gate_failures and run_docker:
        nop_docker = packager.run_harbor_docker(stage_task_dir, "nop")
        ora_docker = packager.run_harbor_docker(stage_task_dir, "oracle")
        docker_summary = {
            "nopReward": nop_docker["reward"],
            "nopReturncode": nop_docker["returncode"],
            "oracleReward": ora_docker["reward"],
            "oracleReturncode": ora_docker["returncode"],
        }
        print(
            f"    Docker Harbor [{contract.slug}]: nop={docker_summary['nopReward']} "
            f"(rc={nop_docker['returncode']}) | oracle={docker_summary['oracleReward']} "
            f"(rc={ora_docker['returncode']})"
        )
        if docker_summary["nopReward"] != 0.0 or docker_summary["oracleReward"] != 1.0:
            gate_failures.append(
                f"Docker seal failed (nop={docker_summary['nopReward']}, "
                f"oracle={docker_summary['oracleReward']})"
            )
        elif spec.uses_base_patch and base_patch and base_patch.strip():
            probe_script = pathlib.Path(__file__).resolve().parents[1] / "scripts" / "probe_bugfix_leaks.sh"
            probe = subprocess.run(
                ["bash", str(probe_script), str(stage_task_dir)],
                capture_output=True,
                text=True,
                timeout=180,
            )
            if probe.returncode != 0:
                gate_failures.append(
                    f"probe_bugfix_leaks failed: {(probe.stdout + probe.stderr).strip()[-400:]}"
                )
    return stage_task_dir, ev, gate_failures, docker_summary


def _run_ambiguity_for_contract(
    synthesizer: BlindDualHeadSynthesizer,
    contract,
    *,
    test_feature_py: str,
    fail_to_pass: list[str],
    p2p_files: list[str],
    p2p_checksums: dict[str, str],
    registry: ProviderRegistry,
    existing_contracts: list,
    negative_feedback: list[dict],
    model_override: str | None,
    effort_override: str | None,
    sub_cap_bucket: str,
    smell_candidate=None,
    telemetry_out: dict | None = None,
):
    """Run W9 blind-solver ambiguity gate (with one instruction refinement if needed)."""
    latest_contract = contract
    solver_cost = 0.0
    refine_cost = 0.0
    solver_provider = "gemini"
    solver_model = ""
    solver_in = 0
    solver_out = 0
    solver_cached = 0
    solver_retries = 0
    refine_in = 0
    refine_out = 0
    refine_cached = 0
    lock = threading.Lock()

    def _sample(_slot_idx: int, temp: float, cur_contract) -> dict:
        nonlocal solver_cost, solver_provider, solver_model, solver_in, solver_out, solver_cached, solver_retries
        res = synthesizer.run_blind_solver_sample(
            cur_contract,
            temperature=temp,
            provider_registry=registry,
            p2p_files=p2p_files,
            p2p_checksums=p2p_checksums,
            test_feature_py=test_feature_py,
            fail_to_pass=fail_to_pass,
            sub_cap_bucket=sub_cap_bucket,
        )
        with lock:
            solver_cost += float(res.get("costUsd") or 0.0)
            if res.get("provider"):
                solver_provider = str(res["provider"])
            if res.get("model"):
                solver_model = str(res["model"])
            solver_in += int(res.get("promptTokens") or 0)
            solver_out += int(res.get("completionTokens") or 0)
            solver_cached += int(res.get("cachedTokens") or 0)
            solver_retries += int(res.get("retries") or 0)
        return res

    def _refine(cur_contract, failing_tests: list[str]):
        nonlocal latest_contract, refine_cost, refine_in, refine_out, refine_cached
        hint = (
            f"Clarify ambiguous requirements so independent blind solvers pass tests: {', '.join(failing_tests[:4])}"
            if failing_tests
            else "Clarify exact signatures, argument names, edge cases, and error behavior without copying tests."
        )
        fb = [*negative_feedback, {"slug": cur_contract.slug, "reason": hint, "source": "ambiguity_refine"}]
        prop2 = synthesizer.propose_contract(
            cur_contract.dimension,
            existing_contracts=[c for c in existing_contracts if c.slug != cur_contract.slug],
            model_override=model_override,
            reasoning_effort=effort_override,
            negative_feedback=fb,
            instruction_style=getattr(cur_contract, "instruction_style", "business"),
            request_context=hint,
            task_type=getattr(cur_contract, "task_type", "feature"),
            smell_candidate=smell_candidate,
        )
        with lock:
            refine_cost += prop2.cost_usd
            refine_in += prop2.prompt_tokens
            refine_out += prop2.completion_tokens
            refine_cached += int(getattr(prop2, "cached_tokens", 0) or 0)
        if prop2.passed and prop2.contract is not None:
            refined_c = cur_contract.model_copy(update={"instruction_md": prop2.contract.instruction_md})
            latest_contract = refined_c
            return refined_c
        return None

    amb = run_ambiguity_gate(_sample, contract, max_concurrency=3, refine_fn=_refine)
    total_in = solver_in + refine_in
    total_out = solver_out + refine_out
    if telemetry_out is not None:
        telemetry_out.update(
            {
                "solverProvider": solver_provider,
                "solverModel": solver_model,
                "solverCostUsd": round(solver_cost, 6),
                "solverInputTokens": solver_in,
                "solverOutputTokens": solver_out,
                "solverCachedTokens": solver_cached,
                "solverRetries": solver_retries,
                "refineCostUsd": round(refine_cost, 6),
                "refineInputTokens": refine_in,
                "refineOutputTokens": refine_out,
                "refineCachedTokens": refine_cached,
            }
        )
    return amb, latest_contract, round(solver_cost, 6), round(refine_cost, 6), solver_provider, total_in, total_out


def _append_early_p1_reject(
    ledger: dict | None,
    *,
    item_id: str,
    round_no: int,
    agent: str,
    event_name: str,
    provider: str,
    model: str,
    reason: str,
    cost_usd: float,
    prompt_tokens: int,
    completion_tokens: int,
    cached_tokens: int = 0,
    retries: int = 0,
    parsed_output: dict | None = None,
    artifacts_shown: list | None = None,
) -> None:
    """Append an agent reject event + paired orchestrator decide P1 event for exact --simulate replay."""
    if ledger is None:
        return
    ev = {
        "itemId": item_id,
        "agent": agent,
        "round": round_no,
        "name": event_name,
        "provider": provider,
        "model": model,
        "verdict": "reject",
        "blindnessCheck": "pass",
        "parsedOutput": parsed_output or {"passed": False, "reason": reason},
        "costUsd": cost_usd,
        "tokens": {"input": prompt_tokens, "output": completion_tokens, "cached": cached_tokens},
        "cachedTokens": cached_tokens,
        "retries": int(retries),
    }
    if artifacts_shown is not None:
        ev["artifactsShown"] = artifacts_shown
    append_event(ledger, ev)
    append_event(
        ledger,
        {
            "itemId": item_id,
            "agent": "orchestrator",
            "round": round_no,
            "name": "decide P1",
            "policyRule": "P1",
            "decision": "reject",
            "verdict": "reject",
            "inputsUsed": {
                "gatesEvaluated": True,
                "gatesPassed": False,
                "failedGate": reason,
            },
            "explanation": f"Rejected under P1 (early contract/synthesis failure): {reason}",
            "costUsd": 0.0,
        },
    )


def _run_bugfix_proposal_slot(
    *,
    idx: int,
    item_id: str,
    dim: str,
    profile: RepoProfile,
    verifier: WorktreeVerifier,
    synthesizer: BlindDualHeadSynthesizer,
    p2p_files: list[str],
    p2p_checksums: dict[str, str],
    seen_sites: set[tuple[str, str]],
    existing_slugs: set[str],
    registry: ProviderRegistry | None,
    use_orchestrated: bool,
    ledger: dict | None,
    model_override: str | None,
    effort_override: str | None,
    sub_cap_bucket: str,
) -> tuple[dict | None, dict | None]:
    """Execute one W10 procedural bugfix slot (BugSmith -> Head R -> Head B -> Blind Solver)."""
    from backend.factory.governance.access import AccessDenied  # noqa: PLC0415
    from backend.factory.tasktypes.blackbox_gate import collect_public_package_exports  # noqa: PLC0415
    from backend.factory.tasktypes.bugsmith import select_procedural_bug  # noqa: PLC0415
    from backend.factory.tasktypes.reporter import generate_bug_report  # noqa: PLC0415

    t0 = time.monotonic()
    prefer_escaped = (idx % 2) == 1
    bug = select_procedural_bug(
        verifier,
        profile,
        dim,
        p2p_files=p2p_files,
        seen_sites=seen_sites,
        prefer_escaped=prefer_escaped,
    )
    if bug is None:
        reason = f"BugSmith: no procedural candidate found for {profile.name}/{dim}"
        print(f"    BugSmith REJECTED: {reason}")
        if use_orchestrated:
            _append_early_p1_reject(
                ledger,
                item_id=item_id,
                round_no=0,
                agent="bugsmith",
                event_name="bugsmith_reject",
                provider="local",
                model="ast-mutator",
                reason=reason,
                cost_usd=0.0,
                prompt_tokens=0,
                completion_tokens=0,
            )
        return None, {
            "index": idx,
            "dimension": dim,
            "taskType": "bugfix",
            "instructionStyle": "business",
            "slug": None,
            "title": None,
            "modelUsed": model_override or os.environ.get("MINIMAX_SYNTH_MODEL", "MiniMax-M3"),
            "contractGatePassed": False,
            "proposalAttempts": 1,
            "headAApplied": False,
            "headBValid": False,
            "accepted": False,
            "rejectionReason": reason,
            "promptTokens": 0,
            "completionTokens": 0,
            "reasoningTokens": 0,
            "estimatedCostUsd": 0.0,
            "latencyMs": int((time.monotonic() - t0) * 1000),
        }

    seen_sites.add((bug.target_file, bug.target_qualname))
    print(
        f"    BugSmith PASS [{bug.bug_class}/{bug.bug_source}]: {bug.target_file}::{bug.target_qualname} "
        f"(cat={bug.bug_category}, lines={bug.changed_lines}, failing_p2p={len(bug.failing_p2p_nodes)})"
    )

    pkg_dir = synthesizer.cartographer.repo_path / profile.src_root / profile.package
    pub_api = collect_public_package_exports(pkg_dir) if pkg_dir.is_dir() else set()
    rep = generate_bug_report(
        bug,
        profile=profile,
        dimension=dim,
        existing_slugs=existing_slugs,
        public_api_exports=pub_api,
        model_override=model_override,
        reasoning_effort=effort_override,
        timeout_seconds=synthesizer.timeout_seconds,
    )
    if not rep.passed or rep.contract is None:
        reason = f"Head R leak/template gate: {rep.rejection_reason}"
        print(f"    Head R REJECTED: {reason} (cost=${rep.cost_usd:.4f})")
        if use_orchestrated:
            _append_early_p1_reject(
                ledger,
                item_id=item_id,
                round_no=0,
                agent="headR",
                event_name="headR_reject",
                provider="minimax",
                model=rep.model_used,
                reason=reason,
                cost_usd=rep.cost_usd,
                prompt_tokens=rep.prompt_tokens,
                completion_tokens=rep.completion_tokens,
            )
        return None, {
            "index": idx,
            "dimension": dim,
            "taskType": "bugfix",
            "instructionStyle": "business",
            "bugSource": bug.bug_source,
            "bugClass": bug.bug_class,
            "slug": rep.slug or None,
            "title": rep.title or None,
            "modelUsed": rep.model_used,
            "contractGatePassed": False,
            "proposalAttempts": rep.attempts,
            "headAApplied": False,
            "headBValid": False,
            "accepted": False,
            "rejectionReason": reason,
            "promptTokens": rep.prompt_tokens,
            "completionTokens": rep.completion_tokens,
            "reasoningTokens": 0,
            "estimatedCostUsd": rep.cost_usd,
            "latencyMs": int((time.monotonic() - t0) * 1000),
        }

    contract = rep.contract
    existing_slugs.add(contract.slug)
    print(
        f"    Head R PASS: {contract.slug} ({contract.title}) | site={bug.target_file}::{bug.target_qualname} "
        f"(tok={rep.prompt_tokens:,}/{rep.completion_tokens:,}, cost=${rep.cost_usd:.4f})"
    )

    synth = synthesizer.synthesize_bugfix_tests(
        contract,
        base_patch=bug.base_patch,
        fix_patch=bug.fix_patch,
        bug_notes=bug.bug_notes,
        p2p_files=p2p_files,
        p2p_checksums=p2p_checksums,
        model_override=model_override,
        reasoning_effort=effort_override,
    )
    for rnd in synth.live_rounds:
        hb = rnd["headB"]
        print(
            f"    Round {rnd['round']} (temp={rnd['temperature']}): HeadB valid={hb['valid']} "
            f"(nodes={hb['nodeCount']}, rep={hb['repairs']}, err={hb.get('lastError')!r}) | "
            f"nop={rnd['nopReward']} | oracle={rnd['oracleReward']} | F2P={rnd['f2pPassed']}/{rnd['f2pTotal']}"
        )

    tot_in = rep.prompt_tokens + synth.total_prompt_tokens
    tot_out = rep.completion_tokens + synth.total_completion_tokens
    tot_reason = synth.total_reasoning_tokens
    synth_cost = round(rep.cost_usd + synth.estimated_cost_usd, 6)
    tot_cost = synth_cost
    tot_lat = int((time.monotonic() - t0) * 1000)

    if synth.fallback_used or not synth.accepted:
        reason = synth.rejection_reason or synth.note
        print(f"    REJECTED (bugfix Head B): {reason}")
        if use_orchestrated:
            _append_early_p1_reject(
                ledger,
                item_id=item_id,
                round_no=1,
                agent="specialist",
                event_name="dual_head_reject",
                provider="minimax",
                model=synth.model_used,
                reason=reason,
                cost_usd=synth_cost,
                prompt_tokens=tot_in,
                completion_tokens=tot_out,
                parsed_output={"taskType": "bugfix", "reason": reason},
            )
        return None, {
            "index": idx,
            "dimension": dim,
            "taskType": "bugfix",
            "instructionStyle": "business",
            "bugSource": bug.bug_source,
            "bugClass": bug.bug_class,
            "slug": contract.slug,
            "title": contract.title,
            "proposedSymbols": [],
            "targetModules": contract.target_modules,
            "modelUsed": synth.model_used,
            "contractGatePassed": True,
            "proposalAttempts": rep.attempts,
            "headAApplied": True,
            "headBValid": synth.head_b_valid,
            "rounds": synth.live_rounds,
            "accepted": False,
            "rejectionReason": reason,
            "promptTokens": tot_in,
            "completionTokens": tot_out,
            "reasoningTokens": tot_reason,
            "estimatedCostUsd": tot_cost,
            "latencyMs": tot_lat,
        }

    # W10 Blind Solver solvability gate: k=2, at least 1 passes from bug report + buggy source only
    ambiguity_summary: dict | None = None
    amb_solver_cost = 0.0
    amb_solver_provider = "gemini"
    amb_solver_model = ""
    amb_in = 0
    amb_out = 0
    amb_cached = 0
    amb_retries = 0
    if use_orchestrated and registry is not None:
        valid_samples = 0
        passed_samples = 0
        sample_rows: list[dict] = []
        for s_idx, temp in enumerate((0.2, 0.5), 1):
            try:
                s_res = synthesizer.run_blind_solver_sample(
                    contract,
                    temperature=temp,
                    provider_registry=registry,
                    p2p_files=p2p_files,
                    p2p_checksums=p2p_checksums,
                    test_feature_py=synth.test_feature_py,
                    fail_to_pass=synth.fail_to_pass,
                    sub_cap_bucket=sub_cap_bucket,
                    base_patch=bug.base_patch,
                )
            except AccessDenied as exc:
                reason = f"G2 blindness check failed in blind solver: {exc}"
                print(f"    REJECTED (bugfix G2 blindness): {reason}")
                tot_cost = round(synth_cost + amb_solver_cost, 6)
                tot_in += amb_in
                tot_out += amb_out
                if use_orchestrated:
                    _append_early_p1_reject(
                        ledger,
                        item_id=item_id,
                        round_no=1,
                        agent="headA",
                        event_name="blindness_reject",
                        provider="minimax",
                        model=synth.model_used,
                        reason=reason,
                        cost_usd=tot_cost,
                        prompt_tokens=tot_in,
                        completion_tokens=tot_out,
                        parsed_output={"taskType": "bugfix", "reason": reason},
                    )
                return None, {
                    "index": idx,
                    "dimension": dim,
                    "taskType": "bugfix",
                    "instructionStyle": "business",
                    "bugSource": bug.bug_source,
                    "bugClass": bug.bug_class,
                    "slug": contract.slug,
                    "title": contract.title,
                    "proposedSymbols": [],
                    "targetModules": contract.target_modules,
                    "modelUsed": synth.model_used,
                    "contractGatePassed": True,
                    "proposalAttempts": rep.attempts,
                    "headAApplied": True,
                    "headBValid": synth.head_b_valid,
                    "rounds": synth.live_rounds,
                    "accepted": False,
                    "rejectionReason": reason,
                    "promptTokens": tot_in,
                    "completionTokens": tot_out,
                    "reasoningTokens": tot_reason,
                    "estimatedCostUsd": tot_cost,
                    "latencyMs": tot_lat,
                }
            amb_solver_cost += float(s_res.get("costUsd") or 0.0)
            if s_res.get("provider"):
                amb_solver_provider = str(s_res["provider"])
            if s_res.get("model"):
                amb_solver_model = str(s_res["model"])
            amb_in += int(s_res.get("promptTokens") or 0)
            amb_out += int(s_res.get("completionTokens") or 0)
            amb_cached += int(s_res.get("cachedTokens") or 0)
            amb_retries += int(s_res.get("retries") or 0)
            is_valid = bool(s_res.get("applied") and s_res.get("p2pOk"))
            if is_valid:
                valid_samples += 1
                if s_res.get("f2pAllPassed"):
                    passed_samples += 1
            sample_rows.append(
                {
                    "slot": s_idx,
                    "temperature": temp,
                    "applied": bool(s_res.get("applied")),
                    "p2pOk": bool(s_res.get("p2pOk")),
                    "f2pAllPassed": bool(s_res.get("f2pAllPassed")),
                    "error": s_res.get("error"),
                }
            )
        passed_gate = passed_samples >= 1
        ambiguity_summary = {
            "k": 2,
            "valid": valid_samples,
            "passed": passed_samples,
            "minPass": 1,
            "refined": False,
            "passedGate": passed_gate,
            "earlyDifficultyRate": round(passed_samples / 2, 3),
            "samples": sample_rows,
        }
        tot_cost = round(synth_cost + amb_solver_cost, 6)
        tot_in += amb_in
        tot_out += amb_out
        print(
            f"    Bugfix Blind Solver [{contract.slug}]: valid={valid_samples}/2 "
            f"passed={passed_samples}/2 (rate={ambiguity_summary['earlyDifficultyRate']}) pass={passed_gate}"
        )

    return {
        "contract": contract,
        "synth": synth,
        "prop_attempts": rep.attempts,
        "base_patch": bug.base_patch,
        "extra_tags": ["generated", "bugfix", bug.bug_class],
        "extra_metadata": {
            "bug_source": bug.bug_source,
            "bug_class": bug.bug_class,
            "bug_site": f"{bug.target_file}::{bug.target_qualname}",
            "bug_category": bug.bug_category,
        },
        "bug_source": bug.bug_source,
        "bug_class": bug.bug_class,
        "tot_in": tot_in,
        "tot_out": tot_out,
        "tot_reason": tot_reason,
        "synth_cost": synth_cost,
        "tot_cost": tot_cost,
        "tot_lat": tot_lat,
        "ambiguity_summary": ambiguity_summary,
        "amb_solver_cost": round(amb_solver_cost, 6),
        "amb_solver_provider": amb_solver_provider,
        "amb_solver_model": amb_solver_model,
        "amb_in": amb_in,
        "amb_out": amb_out,
        "amb_cached": amb_cached,
        "amb_retries": amb_retries,
    }, None


def _prepare_head0_memory(
    mem_store: RepoMemoryStore | None,
    profile: RepoProfile,
    dim: str,
    slot_style: str,
) -> tuple[list[dict], list[str], dict[str, float], list[dict[str, str]]]:
    """Query H5 hybrid memory for one Head 0 slot and G1/G2-check via ContextBroker."""
    dim_artifact = {"kind": "dimension", "sha256": hashlib.sha256(dim.encode("utf-8")).hexdigest()}
    artifacts_shown: list[dict[str, str]] = [dim_artifact]
    if mem_store is None:
        return [], [], {}, artifacts_shown
    dim_prof = profile.dimensions.get(dim)
    slot_modules = list(dim_prof.modules) if dim_prof else []
    dim_behaviour = dim_prof.behaviour if dim_prof else dim
    lessons = mem_store.query_lessons(
        modules=slot_modules,
        query_text=f"{dim_behaviour} {slot_style}",
        limit=5,
    )
    if not lessons:
        return [], [], {}, artifacts_shown
    mem_feedback = [
        {
            "slug": f"{ls.get('kind')}:{ls.get('module')}",
            "reason": str(ls.get("reason") or ""),
            "source": "memory",
            "lessonId": str(ls.get("lessonId") or ""),
        }
        for ls in lessons
    ]
    lesson_ids = [str(ls.get("lessonId") or "") for ls in lessons]
    lesson_scores = {
        str(ls.get("lessonId") or ""): float(ls.get("score") or 0.0)
        for ls in lessons
    }
    lesson_text = "\n".join(
        f"- [{ls.get('kind')}] {ls.get('module')}: {ls.get('reason')}"
        for ls in lessons
    )
    broker_ctx = ContextBroker.build("head0", {"memory_lessons": lesson_text})
    artifacts_shown.extend(broker_ctx.artifacts_shown)
    return mem_feedback, lesson_ids, lesson_scores, artifacts_shown


def merge_review_payload(
    existing: dict | None,
    new_escalations: list[dict],
    *,
    run_id: str,
    base_commit: str,
    exported_at: str,
) -> dict:
    """Merge a run's escalations into an existing forgebench.review/v1 payload without dropping history.

    Earlier escalations and human decisions are kept. A new escalation whose `escalationId` is
    already used for a different slug (item ids like `prop-10` repeat across runs) gets a
    run-scoped id; re-exporting the same slug replaces only its undecided entry.
    """
    prior = existing if isinstance(existing, dict) and existing.get("schema") == "forgebench.review/v1" else {}
    decisions = list(prior.get("decisions") or [])
    merged: list[dict] = [dict(e) for e in (prior.get("escalations") or []) if isinstance(e, dict)]
    run_suffix = (run_id or "").replace("run-", "")[:6]
    for esc in new_escalations:
        entry = dict(esc)
        if run_id:
            entry.setdefault("runId", run_id)
        same = next(
            (
                i
                for i, e in enumerate(merged)
                if e.get("escalationId") == entry.get("escalationId") and e.get("slug") == entry.get("slug")
            ),
            None,
        )
        if same is not None:
            if merged[same].get("decision") is None:
                merged[same] = entry
            continue
        taken = {e.get("escalationId") for e in merged}
        if entry.get("escalationId") in taken:
            entry["escalationId"] = f"{entry.get('escalationId')}-{run_suffix or len(merged)}"
        merged.append(entry)
    return {
        "schema": "forgebench.review/v1",
        "exportedAt": exported_at,
        "baseCommit": prior.get("baseCommit") or base_commit,
        "decisions": decisions,
        "escalations": merged,
    }


def _cmd_generate_propose(
    args: argparse.Namespace,
    output_dir: pathlib.Path,
    cartographer: RepoCartographer,
    verifier: WorktreeVerifier,
    synthesizer: BlindDualHeadSynthesizer,
    packager: HarborPackager,
    p2p_files: list[str],
    p2p_checksums: dict[str, str],
    integrity: dict,
) -> int:
    if not args.live:
        print("ERROR: --propose requires --live.", file=sys.stderr)
        return 1

    profile = cartographer.profile
    allowed_dims = list(profile.dimensions.keys())
    propose_count = max(1, int(args.propose))
    base_dims = _parse_dimensions(getattr(args, "dimensions", ""), len(allowed_dims), allowed_dims)
    raw_types = [t.strip() for t in (getattr(args, "task_types", "") or "feature").split(",") if t.strip()]
    raw_styles = [s.strip() for s in (getattr(args, "styles", "") or "technical").split(",") if s.strip()]
    slots_grid = [
        (tt, st, dim)
        for tt in raw_types
        for st in raw_styles
        for dim in base_dims
    ]
    proposal_slots = [slots_grid[i % len(slots_grid)] for i in range(propose_count)]

    use_orchestrated = not bool(getattr(args, "legacy", False))
    modes = load_modes() if use_orchestrated else {}
    registry = ProviderRegistry(modes=modes) if use_orchestrated else None
    judge_agent = JudgeAgent(registry=registry, modes=modes) if use_orchestrated else None
    ledger = (
        create_ledger_header(
            profile=profile.name,
            repo=profile.repo_slug,
            base_commit=profile.base_commit,
            mode="orchestrated",
            modes=modes,
            modes_sha256_hex=modes_sha256(modes),
            rubric_sha256=rubric_sha256(),
        )
        if use_orchestrated
        else None
    )

    model_override = getattr(args, "model", "") or None
    effort_override = getattr(args, "reasoning_effort", "") or None
    curated_slugs = {bp.contract.slug for bp in BLUEPRINTS.values()} if profile.name == "click" else set()

    existing_contracts = [BLUEPRINTS[d].contract for d in DIMENSIONS] if profile.name == "click" else []
    existing_slugs: set[str] = set(curated_slugs)
    seen_bug_sites: set[tuple[str, str]] = set()
    seen_refactor_sites: set[tuple[str, str]] = set()
    bucket_minimax_spent: dict[str, float] = {}
    total_minimax_spent = 0.0
    max_minimax_usd = float(getattr(args, "max_minimax_usd", 0.0) or 0.0)
    judge_prov = str(getattr(args, "judge_provider", "") or "").strip().lower()
    judge_override_chain = [judge_prov, "minimax"] if judge_prov else None
    peers: list[dict] = (
        [
            {
                "featurePatch": BLUEPRINTS[d].feature_patch,
                "targetModules": BLUEPRINTS[d].contract.target_modules,
                "dimension": d,
            }
            for d in DIMENSIONS
        ]
        if profile.name == "click"
        else []
    )
    if output_dir.is_dir():
        for td in sorted(output_dir.iterdir()):
            if (
                not td.is_dir()
                or not (td / "task.toml").is_file()
                or not _task_matches_profile(td, profile)
            ):
                continue
            existing_slugs.add(td.name)
            try:
                toml_meta = tomllib.loads((td / "task.toml").read_text(encoding="utf-8")).get("metadata", {})
                bsite = str(toml_meta.get("bug_site") or "").strip()
                if "::" in bsite:
                    bfile, bqual = bsite.split("::", 1)
                    seen_bug_sites.add((bfile.strip(), bqual.strip()))
                rsite = str(toml_meta.get("refactor_site") or "").strip()
                if "::" in rsite:
                    rfile, rqual = rsite.split("::", 1)
                    seen_refactor_sites.add((rfile.strip(), rqual.strip()))
            except Exception:
                pass
            if td.name in curated_slugs:
                continue
            try:
                gen_bp = packager.load_generated_blueprint(td, profile=profile)
                existing_contracts.append(gen_bp.contract)
                peers.append(
                    {
                        "featurePatch": gen_bp.feature_patch,
                        "targetModules": gen_bp.contract.target_modules,
                        "dimension": gen_bp.contract.dimension,
                    }
                )
            except Exception:
                continue

    negative_feedback: list[dict] = []
    use_memory = (
        bool(args.live)
        and not bool(getattr(args, "simulate", False))
        and (True if getattr(args, "memory", None) is None else bool(args.memory))
    )
    mem_store = RepoMemoryStore(profile.name) if use_memory else None
    feedback_arg = getattr(args, "feedback", "").strip()
    if feedback_arg:
        fb_path = pathlib.Path(feedback_arg)
        try:
            negative_feedback.extend(load_review_feedback(fb_path))
        except (OSError, ValueError) as exc:
            print(f"ERROR: invalid --feedback file {fb_path}: {exc}", file=sys.stderr)
            return 1
        print(f"==> Loaded {len(negative_feedback)} rejected review feedback entry/entries from {fb_path}")

    entries: list[dict] = []
    journey_lines: list[str] = []
    review_escalations: list[dict] = []
    stop_batch = False
    for idx, (slot_type, slot_style, dim) in enumerate(proposal_slots, 1):
        if max_minimax_usd > 0.0 and total_minimax_spent >= max_minimax_usd:
            print(
                f"==> [{idx}/{propose_count}] Stopping batch: MiniMax spend "
                f"${total_minimax_spent:.4f} >= cap ${max_minimax_usd:.2f}"
            )
            break
        item_t0 = time.monotonic()
        item_id = f"prop-{idx:02d}"
        sub_cap_bucket = (
            "w10_bugfix"
            if slot_type == "bugfix"
            else (
                "w11_refactor"
                if slot_type == "refactor"
                else ("w9_business" if slot_style == "business" else "calibration")
            )
        )
        if slot_type == "refactor" and bucket_minimax_spent.get("w11_refactor", 0.0) >= 0.15:
            print(
                f"==> [{idx}/{propose_count}] Stopping refactor batch: "
                f"batch w11_refactor MiniMax spend ${bucket_minimax_spent['w11_refactor']:.4f} >= $0.15 cap headroom limit"
            )
            break
        selected_smell = None
        base_patch: str | None = None
        extra_tags: list[str] | None = None
        extra_metadata: dict | None = None
        bug_source: str | None = None
        bug_class: str | None = None
        mem_feedback: list[dict] = []
        mem_lesson_ids: list[str] = []
        mem_scores: dict[str, float] = {}
        head0_artifacts_shown: list[dict[str, str]] = [
            {"kind": "dimension", "sha256": hashlib.sha256(dim.encode("utf-8")).hexdigest()}
        ]

        if slot_type == "bugfix":
            print(f"==> [{idx}/{propose_count}] BugSmith generating procedural bugfix '{dim}'...")
            bf_res, bf_rej = _run_bugfix_proposal_slot(
                idx=idx,
                item_id=item_id,
                dim=dim,
                profile=profile,
                verifier=verifier,
                synthesizer=synthesizer,
                p2p_files=p2p_files,
                p2p_checksums=p2p_checksums,
                seen_sites=seen_bug_sites,
                existing_slugs=existing_slugs,
                registry=registry,
                use_orchestrated=use_orchestrated,
                ledger=ledger,
                model_override=model_override,
                effort_override=effort_override,
                sub_cap_bucket=sub_cap_bucket,
            )
            if bf_res is None:
                if bf_rej is not None:
                    entries.append(bf_rej)
                continue
            contract = bf_res["contract"]
            synth = bf_res["synth"]
            prop_attempts = int(bf_res["prop_attempts"])
            base_patch = bf_res["base_patch"]
            extra_tags = bf_res["extra_tags"]
            extra_metadata = bf_res["extra_metadata"]
            bug_source = bf_res["bug_source"]
            bug_class = bf_res["bug_class"]
            tot_in = int(bf_res["tot_in"])
            tot_out = int(bf_res["tot_out"])
            tot_reason = int(bf_res["tot_reason"])
            synth_cost = float(bf_res["synth_cost"])
            tot_cost = float(bf_res["tot_cost"])
            tot_lat = int(bf_res["tot_lat"])
            ambiguity_summary = bf_res["ambiguity_summary"]
            amb_solver_cost = float(bf_res["amb_solver_cost"])
            amb_solver_provider = str(bf_res["amb_solver_provider"])
            amb_solver_model = str(bf_res.get("amb_solver_model") or "")
            amb_solver_in = int(bf_res.get("amb_in") or 0)
            amb_solver_out = int(bf_res.get("amb_out") or 0)
            amb_solver_cached = int(bf_res.get("amb_cached") or 0)
            amb_solver_retries = int(bf_res.get("amb_retries") or 0)
            synth_in = max(0, tot_in - amb_solver_in)
            synth_out = max(0, tot_out - amb_solver_out)
            synth_retries = 0
            active_contract = contract
            active_bp = synth.blueprint
        else:
            if slot_type == "refactor":
                smell_list = detect_smells(
                    synthesizer.cartographer,
                    profile,
                    dim,
                    seen_sites=seen_refactor_sites,
                )
                if not smell_list:
                    reason = f"No refactor smell candidates found for {profile.name}/{dim}"
                    print(f"    REJECTED (smell detector): {reason}")
                    if use_orchestrated:
                        _append_early_p1_reject(
                            ledger,
                            item_id=item_id,
                            round_no=0,
                            agent="smell_detector",
                            event_name="smell_detector_empty",
                            provider="deterministic",
                            model="ast-smells",
                            reason=reason,
                            cost_usd=0.0,
                            prompt_tokens=0,
                            completion_tokens=0,
                            artifacts_shown=[
                                {"kind": "dimension", "sha256": hashlib.sha256(dim.encode("utf-8")).hexdigest()}
                            ],
                        )
                    entries.append(
                        {
                            "index": idx,
                            "dimension": dim,
                            "taskType": slot_type,
                            "instructionStyle": slot_style,
                            "slug": None,
                            "title": None,
                            "modelUsed": model_override or os.environ.get("MINIMAX_SYNTH_MODEL", "MiniMax-M3"),
                            "contractGatePassed": False,
                            "proposalAttempts": 0,
                            "headAApplied": False,
                            "headBValid": False,
                            "accepted": False,
                            "rejectionReason": reason,
                            "promptTokens": 0,
                            "completionTokens": 0,
                            "reasoningTokens": 0,
                            "estimatedCostUsd": 0.0,
                            "latencyMs": int((time.monotonic() - item_t0) * 1000),
                        }
                    )
                    continue
                selected_smell = smell_list[0]
                seen_refactor_sites.add((selected_smell.target_file, selected_smell.primary_qualname))
                extra_metadata = {
                    "refactor_site": f"{selected_smell.target_file}::{selected_smell.primary_qualname}",
                    "smell_kind": selected_smell.kind,
                }
                print(
                    f"==> [{idx}/{propose_count}] Smell detected [{dim}]: {selected_smell.summary}"
                )

            mem_feedback, mem_lesson_ids, mem_scores, head0_artifacts_shown = _prepare_head0_memory(
                mem_store, profile, dim, slot_style
            )
            slot_feedback = [*mem_feedback, *negative_feedback]
            print(
                f"==> [{idx}/{propose_count}] Head 0 proposing novel '{dim}' contract "
                f"(type={slot_type}, style={slot_style}"
                + (f", mem={len(mem_lesson_ids)}" if mem_lesson_ids else "")
                + ")..."
            )
            prop = synthesizer.propose_contract(
                dim,
                existing_contracts=existing_contracts,
                model_override=model_override,
                reasoning_effort=effort_override,
                negative_feedback=slot_feedback,
                instruction_style=slot_style,
                task_type=slot_type,
                smell_candidate=selected_smell,
            )
            if not prop.passed or prop.contract is None:
                prop_cached = int(getattr(prop, "cached_tokens", 0) or 0)
                prop_retries = int(getattr(prop, "retries", 0) or 0)
                bucket_minimax_spent[sub_cap_bucket] = round(
                    bucket_minimax_spent.get(sub_cap_bucket, 0.0) + prop.cost_usd, 6
                )
                total_minimax_spent = round(total_minimax_spent + prop.cost_usd, 6)
                print(
                    f"    Head 0 REJECTED: {prop.rejection_reason} "
                    f"(tok={prop.prompt_tokens:,}/{prop.completion_tokens:,}, cached={prop_cached:,}, "
                    f"retries={prop_retries}, cost=${prop.cost_usd:.4f})"
                )
                if use_orchestrated:
                    rej_po: dict = {"passed": False, "reason": prop.rejection_reason or "Head 0 rejected"}
                    if mem_lesson_ids:
                        rej_po["memoryLessonIds"] = mem_lesson_ids
                        rej_po["memoryScores"] = mem_scores
                    _append_early_p1_reject(
                        ledger,
                        item_id=item_id,
                        round_no=0,
                        agent="head0",
                        event_name="head0_reject",
                        provider="minimax",
                        model=prop.model_used,
                        reason=prop.rejection_reason or "Head 0 rejected",
                        cost_usd=prop.cost_usd,
                        prompt_tokens=prop.prompt_tokens,
                        completion_tokens=prop.completion_tokens,
                        cached_tokens=prop_cached,
                        retries=prop_retries,
                        parsed_output=rej_po,
                        artifacts_shown=head0_artifacts_shown,
                    )
                entries.append(
                    {
                        "index": idx,
                        "dimension": dim,
                        "taskType": slot_type,
                        "instructionStyle": slot_style,
                        "slug": None,
                        "title": None,
                        "modelUsed": prop.model_used,
                        "contractGatePassed": False,
                        "proposalAttempts": prop.attempts,
                        "headAApplied": False,
                        "headBValid": False,
                        "accepted": False,
                        "rejectionReason": f"Head 0 contract gate: {prop.rejection_reason}",
                        "promptTokens": prop.prompt_tokens,
                        "completionTokens": prop.completion_tokens,
                        "reasoningTokens": prop.reasoning_tokens,
                        "cachedTokens": prop_cached,
                        "retries": prop_retries,
                        "estimatedCostUsd": prop.cost_usd,
                        "latencyMs": prop.latency_ms,
                    }
                )
                if getattr(prop, "quota_exhausted", False) or is_minimax_quota_exhausted(prop.rejection_reason):
                    print("==> Stopping batch: MiniMax 429 Token Plan / usage limit reached.")
                    break
                continue

            contract = prop.contract
            existing_contracts.append(contract)
            existing_slugs.add(contract.slug)
            print(
                f"    Head 0 PASS: {contract.slug} ({contract.title}) | "
                f"modules={contract.target_modules} | symbols={contract.proposed_symbols} "
                f"(tok={prop.prompt_tokens:,}/{prop.completion_tokens:,}, cost=${prop.cost_usd:.4f})"
            )

            if contract.slug in curated_slugs:
                prop_cached = int(getattr(prop, "cached_tokens", 0) or 0)
                bucket_minimax_spent[sub_cap_bucket] = round(
                    bucket_minimax_spent.get(sub_cap_bucket, 0.0) + prop.cost_usd, 6
                )
                total_minimax_spent = round(total_minimax_spent + prop.cost_usd, 6)
                reason = f"Proposed slug {contract.slug!r} collides with curated blueprint."
                print(f"    REJECTED: {reason}")
                if use_orchestrated:
                    col_po: dict = {"passed": False, "slug": contract.slug, "reason": reason}
                    if mem_lesson_ids:
                        col_po["memoryLessonIds"] = mem_lesson_ids
                        col_po["memoryScores"] = mem_scores
                    _append_early_p1_reject(
                        ledger,
                        item_id=item_id,
                        round_no=0,
                        agent="head0",
                        event_name="head0_slug_collision",
                        provider="minimax",
                        model=prop.model_used,
                        reason=reason,
                        cost_usd=prop.cost_usd,
                        prompt_tokens=prop.prompt_tokens,
                        completion_tokens=prop.completion_tokens,
                        cached_tokens=prop_cached,
                        parsed_output=col_po,
                        artifacts_shown=head0_artifacts_shown,
                    )
                entries.append(
                    {
                        "index": idx,
                        "dimension": dim,
                        "taskType": getattr(contract, "task_type", slot_type),
                        "instructionStyle": getattr(contract, "instruction_style", slot_style),
                        "profile": profile.name,
                        "slug": contract.slug,
                        "title": contract.title,
                        "modelUsed": prop.model_used,
                        "contractGatePassed": False,
                        "proposalAttempts": prop.attempts,
                        "headAApplied": False,
                        "headBValid": False,
                        "accepted": False,
                        "rejectionReason": reason,
                        "promptTokens": prop.prompt_tokens,
                        "completionTokens": prop.completion_tokens,
                        "reasoningTokens": prop.reasoning_tokens,
                        "cachedTokens": prop_cached,
                        "estimatedCostUsd": prop.cost_usd,
                        "latencyMs": prop.latency_ms,
                    }
                )
                continue

            synth = synthesizer.synthesize_contract(
                contract,
                blueprint=None,
                demo_mode=False,
                peer_tasks=peers,
                model_override=model_override,
                reasoning_effort=effort_override,
                p2p_files=p2p_files,
                p2p_checksums=p2p_checksums,
            )
            for rnd in synth.live_rounds:
                ha = rnd["headA"]
                hb = rnd["headB"]
                print(
                    f"    Round {rnd['round']} (temp={rnd['temperature']}, effort={rnd['reasoningEffort']}): "
                    f"HeadA applied={ha['applied']} (rep={ha['repairs']}, err={ha.get('lastError')!r}) | "
                    f"HeadB valid={hb['valid']} (nodes={hb['nodeCount']}, rep={hb['repairs']}, err={hb.get('lastError')!r}) | "
                    f"nop={rnd['nopReward']} | oracle={rnd['oracleReward']} | F2P={rnd['f2pPassed']}/{rnd['f2pTotal']}"
                )

            prop_attempts = prop.attempts
            tot_in = prop.prompt_tokens + synth.total_prompt_tokens
            tot_out = prop.completion_tokens + synth.total_completion_tokens
            synth_in = tot_in
            synth_out = tot_out
            tot_reason = prop.reasoning_tokens + synth.total_reasoning_tokens
            tot_cached = int(getattr(prop, "cached_tokens", 0) or 0) + int(getattr(synth, "total_cached_tokens", 0) or 0)
            synth_retries = int(getattr(prop, "retries", 0) or 0) + int(getattr(synth, "retries", 0) or 0)
            synth_cost = round(prop.cost_usd + synth.estimated_cost_usd, 6)
            bucket_minimax_spent[sub_cap_bucket] = round(
                bucket_minimax_spent.get(sub_cap_bucket, 0.0) + synth_cost, 6
            )
            total_minimax_spent = round(total_minimax_spent + synth_cost, 6)
            tot_cost = synth_cost
            tot_lat = prop.latency_ms + synth.latency_ms

            if synth.fallback_used or not synth.accepted:
                reason = synth.rejection_reason or synth.note
                negative_feedback.append(
                    {"slug": contract.slug, "reason": reason, "source": "run_rejection"}
                )
                print(f"    REJECTED (dual-head): {reason}")
                if use_orchestrated:
                    if ledger is not None:
                        h0_po: dict = {"passed": True, "slug": contract.slug}
                        if mem_lesson_ids:
                            h0_po["memoryLessonIds"] = mem_lesson_ids
                            h0_po["memoryScores"] = mem_scores
                        append_event(
                            ledger,
                            {
                                "itemId": item_id,
                                "agent": "head0",
                                "round": 0,
                                "name": "head0_propose",
                                "provider": "minimax",
                                "model": prop.model_used,
                                "verdict": "pass",
                                "blindnessCheck": "pass",
                                "artifactsShown": head0_artifacts_shown,
                                "parsedOutput": h0_po,
                                "costUsd": 0.0,
                            },
                        )
                    dh_po: dict = {"taskType": getattr(contract, "task_type", slot_type), "reason": reason}
                    if mem_lesson_ids:
                        dh_po["memoryLessonIds"] = mem_lesson_ids
                        dh_po["memoryScores"] = mem_scores
                    _append_early_p1_reject(
                        ledger,
                        item_id=item_id,
                        round_no=1,
                        agent="specialist",
                        event_name="dual_head_reject",
                        provider="minimax",
                        model=synth.model_used,
                        reason=reason,
                        cost_usd=synth_cost,
                        prompt_tokens=synth_in,
                        completion_tokens=synth_out,
                        cached_tokens=tot_cached,
                        retries=synth_retries,
                        parsed_output=dh_po,
                    )
                entries.append(
                    {
                        "index": idx,
                        "dimension": dim,
                        "taskType": getattr(contract, "task_type", slot_type),
                        "instructionStyle": getattr(contract, "instruction_style", slot_style),
                        "profile": profile.name,
                        "slug": contract.slug,
                        "title": contract.title,
                        "proposedSymbols": contract.proposed_symbols,
                        "targetModules": contract.target_modules,
                        "modelUsed": synth.model_used,
                        "contractGatePassed": True,
                        "proposalAttempts": prop_attempts,
                        "headAApplied": synth.head_a_applied,
                        "headBValid": synth.head_b_valid,
                        "rounds": synth.live_rounds,
                        "accepted": False,
                        "rejectionReason": reason,
                        "promptTokens": tot_in,
                        "completionTokens": tot_out,
                        "reasoningTokens": tot_reason,
                        "cachedTokens": tot_cached,
                        "retries": synth_retries,
                        "estimatedCostUsd": tot_cost,
                        "latencyMs": tot_lat,
                    }
                )
                if getattr(synth, "quota_exhausted", False) or is_minimax_quota_exhausted(reason):
                    print("==> Stopping batch: MiniMax 429 Token Plan / usage limit reached.")
                    break
                continue

            ambiguity_summary = None
            amb_solver_cost = 0.0
            amb_solver_provider = "gemini"
            amb_solver_model = ""
            amb_solver_in = 0
            amb_solver_out = 0
            amb_solver_cached = 0
            amb_solver_retries = 0
            amb_refine_cost = 0.0
            active_contract = contract
            active_bp = synth.blueprint
            if use_orchestrated and registry is not None and (slot_style == "business" or slot_type == "refactor"):
                amb_tel: dict = {}
                amb, refined_contract, amb_solver_cost, amb_refine_cost, amb_solver_provider, amb_in, amb_out = _run_ambiguity_for_contract(
                    synthesizer,
                    active_contract,
                    test_feature_py=synth.test_feature_py,
                    fail_to_pass=synth.fail_to_pass,
                    p2p_files=p2p_files,
                    p2p_checksums=p2p_checksums,
                    registry=registry,
                    existing_contracts=existing_contracts,
                    negative_feedback=slot_feedback,
                    model_override=model_override,
                    effort_override=effort_override,
                    sub_cap_bucket=sub_cap_bucket,
                    smell_candidate=selected_smell,
                    telemetry_out=amb_tel,
                )
                amb_solver_model = str(amb_tel.get("solverModel") or "")
                amb_solver_in = int(amb_tel.get("solverInputTokens") or 0)
                amb_solver_out = int(amb_tel.get("solverOutputTokens") or 0)
                amb_solver_cached = int(amb_tel.get("solverCachedTokens") or 0)
                amb_solver_retries = int(amb_tel.get("solverRetries") or 0)
                synth_in += int(amb_tel.get("refineInputTokens") or 0)
                synth_out += int(amb_tel.get("refineOutputTokens") or 0)
                tot_cached += int(amb_tel.get("refineCachedTokens") or 0)
                ambiguity_summary = amb.to_summary()
                bucket_minimax_spent[sub_cap_bucket] = round(
                    bucket_minimax_spent.get(sub_cap_bucket, 0.0) + amb_refine_cost, 6
                )
                total_minimax_spent = round(total_minimax_spent + amb_refine_cost, 6)
                if amb_solver_provider == "minimax":
                    total_minimax_spent = round(total_minimax_spent + amb_solver_cost, 6)
                synth_cost = round(synth_cost + amb_refine_cost, 6)
                tot_cost = round(synth_cost + amb_solver_cost, 6)
                tot_in += amb_in
                tot_out += amb_out
                if amb.refined:
                    active_contract = refined_contract
                    active_bp = dc_replace(active_bp, contract=active_contract)
                print(
                    f"    Ambiguity Gate [{active_contract.slug}]: valid={amb.valid}/{amb.k} "
                    f"passed={amb.passed}/{amb.k} refined={amb.refined} pass={amb.passed_gate}"
                    + (
                        f" failing={ambiguity_summary.get('failingTests')}"
                        if ambiguity_summary and ambiguity_summary.get("failingTests")
                        else ""
                    )
                )

        with tempfile.TemporaryDirectory(prefix="forgebench-stage-", dir="/tmp") as tmp_dir:
            stage_root = pathlib.Path(tmp_dir)
            want_docker = bool(getattr(args, "harbor", False))
            run_docker_now = want_docker and (
                ambiguity_summary is None or bool(ambiguity_summary.get("passedGate", True))
            )
            stage_task_dir, ev, gate_failures, docker_summary = _package_and_verify_gates(
                stage_root,
                packager=packager,
                verifier=verifier,
                blueprint=active_bp,
                feature_patch=synth.feature_patch,
                test_feature_py=synth.test_feature_py,
                fail_to_pass=synth.fail_to_pass,
                novelty_score=synth.novelty_score,
                model_used=synth.model_used,
                p2p_files=p2p_files,
                p2p_checksums=p2p_checksums,
                integrity=integrity,
                run_docker=run_docker_now,
                base_patch=base_patch,
                extra_tags=extra_tags,
                extra_metadata=extra_metadata,
            )
            if ambiguity_summary is not None and not ambiguity_summary.get("passedGate", True):
                gate_failures.append(
                    f"ambiguity={ambiguity_summary['passed']}/{ambiguity_summary['valid']} passed"
                )

            judge_verdict_str = "skip"
            policy_rule = "LEGACY"
            judge_summary: dict | None = None
            terminal_action = "accept" if len(gate_failures) == 0 else "reject"

            # Note: _cmd_generate_propose mirrors the Orchestrator decision loop instead of calling
            # Orchestrator.run_item because batch proposal drives BlindDualHeadSynthesizer/BugSmith/
            # RefactorSpecialist, ambiguity, and Docker staging directly while sharing policy.decide.
            if use_orchestrated and ledger is not None and judge_agent is not None:
                item_events: list[dict] = []
                item_state: dict = {
                    "task_type": getattr(active_contract, "task_type", slot_type),
                    "calls_used": 0,
                    "cost_usd": 0.0,
                    "revision_rounds": 0,
                    "reroutes_used": 0,
                    "router_resamples": 0,
                    "judge_resamples": 0,
                }
                if slot_type != "bugfix":
                    h0_po_ok: dict = {"passed": True, "slug": active_contract.slug}
                    if mem_lesson_ids:
                        h0_po_ok["memoryLessonIds"] = mem_lesson_ids
                        h0_po_ok["memoryScores"] = mem_scores
                    ev_h0 = append_event(
                        ledger,
                        {
                            "itemId": item_id,
                            "agent": "head0",
                            "round": 0,
                            "name": "head0_propose",
                            "provider": "minimax",
                            "model": synth.model_used,
                            "verdict": "pass",
                            "blindnessCheck": "pass",
                            "artifactsShown": head0_artifacts_shown,
                            "parsedOutput": h0_po_ok,
                            "costUsd": 0.0,
                        },
                    )
                    item_events.append(ev_h0)
                    _apply_event_to_state(item_state, ev_h0)
                sp_po: dict = {"taskType": getattr(active_contract, "task_type", slot_type)}
                if mem_lesson_ids:
                    sp_po["memoryLessonIds"] = mem_lesson_ids
                    sp_po["memoryScores"] = mem_scores
                ev_sp = append_event(
                    ledger,
                    {
                        "itemId": item_id,
                        "agent": "specialist",
                        "round": 1,
                        "name": "propose_and_synthesize",
                        "provider": "minimax",
                        "model": synth.model_used,
                        "parsedOutput": sp_po,
                        "costUsd": synth_cost,
                        "tokens": {"input": synth_in, "output": synth_out, "cached": tot_cached if slot_type != "bugfix" else 0},
                        "cachedTokens": tot_cached if slot_type != "bugfix" else 0,
                        "retries": synth_retries,
                    },
                )
                item_events.append(ev_sp)
                _apply_event_to_state(item_state, ev_sp)

                if ambiguity_summary is not None:
                    ev_amb_payload = {
                        "itemId": item_id,
                        "agent": "ambiguity_solver",
                        "round": 1,
                        "name": "ambiguity_gate",
                        "provider": amb_solver_provider,
                        "model": amb_solver_model,
                        "verdict": "pass" if ambiguity_summary.get("passedGate") else "fail",
                        "parsedOutput": ambiguity_summary,
                        "tokens": {"input": amb_solver_in, "output": amb_solver_out, "cached": amb_solver_cached},
                        "cachedTokens": amb_solver_cached,
                        "costUsd": amb_solver_cost,
                    }
                    if amb_solver_retries:
                        ev_amb_payload["retries"] = amb_solver_retries
                    ev_amb = append_event(ledger, ev_amb_payload)
                    item_events.append(ev_amb)
                    _apply_event_to_state(item_state, ev_amb)

                def _make_gate_report() -> dict:
                    return {
                        "passed": len(gate_failures) == 0,
                        "failedGate": gate_failures[0] if gate_failures else None,
                        "harborLint": bool(ev.harborLintPassed),
                        "nopReward": ev.nopReward,
                        "oracleReward": ev.oracleReward,
                        "f2p": f"{ev.f2pPassed}/{ev.f2pTotal}",
                        "p2p": f"{ev.p2pPassed}/{ev.p2pTotal}",
                        "mutantsKilled": ev.mutantsKilled,
                        "noveltyScore": ev.noveltyScore,
                        "docker": docker_summary,
                        "ambiguity": ambiguity_summary,
                    }

                gate_report = _make_gate_report()
                ev_g = append_event(
                    ledger,
                    {
                        "itemId": item_id,
                        "agent": "gates",
                        "round": 1,
                        "name": "deterministic_gates",
                        "verdict": "pass" if gate_report["passed"] else "fail",
                        "parsedOutput": gate_report,
                        "costUsd": 0.0,
                    },
                )
                item_events.append(ev_g)
                _apply_event_to_state(item_state, ev_g)

                dec = policy.decide(item_state, item_events, modes=modes)
                if gate_report["passed"]:
                    rev_round = 1
                    while rev_round <= 2:
                        j_res = judge_agent.evaluate(
                            instruction=active_contract.instruction_md,
                            tests=synth.test_feature_py,
                            reference_patch=synth.feature_patch,
                            gate_report=gate_report,
                            task_type=getattr(active_contract, "task_type", slot_type),
                            instruction_style=getattr(active_contract, "instruction_style", slot_style),
                            router_brief={"taskType": slot_type, "targetModules": active_contract.target_modules},
                            sub_cap_bucket=sub_cap_bucket,
                            override_chain=judge_override_chain,
                        )
                        if j_res.provider == "minimax":
                            total_minimax_spent = round(total_minimax_spent + j_res.cost_usd, 6)
                        tot_cost = round(tot_cost + j_res.cost_usd, 6)
                        tot_in += j_res.prompt_tokens
                        tot_out += j_res.completion_tokens
                        j_parsed = j_res.output.model_dump() if j_res.output else {}
                        j_parsed["citationsValid"] = j_res.citations_valid
                        j_parsed["groundingCapped"] = bool(
                            j_res.grounding_check and j_res.grounding_check.traceability_capped
                        )
                        j_parsed["ungroundedTests"] = (
                            list(j_res.grounding_check.ungrounded_tests) if j_res.grounding_check else []
                        )
                        j_parsed["untestedRequirements"] = (
                            list(j_res.grounding_check.untested_requirements) if j_res.grounding_check else []
                        )
                        j_parsed["provider"] = j_res.provider
                        ev_j = append_event(
                            ledger,
                            {
                                "itemId": item_id,
                                "agent": "judge",
                                "round": rev_round,
                                "name": "invoke_agent judge",
                                "provider": j_res.provider,
                                "model": j_res.model,
                                "rubricSha256": j_res.rubric_sha256,
                                "parsedOutput": j_parsed,
                                "artifactsShown": j_res.artifacts_shown,
                                "blindnessCheck": j_res.blindness_check,
                                "costUsd": j_res.cost_usd,
                                "tokens": {"input": j_res.prompt_tokens, "output": j_res.completion_tokens},
                                "latencyMs": j_res.latency_ms,
                                "error": j_res.error,
                            },
                        )
                        item_events.append(ev_j)
                        _apply_event_to_state(item_state, ev_j)
                        dec = policy.decide(item_state, item_events, modes=modes)

                        if dec.action == "panel":
                            panel_results = judge_agent.run_panel(
                                instruction=active_contract.instruction_md,
                                tests=synth.test_feature_py,
                                reference_patch=synth.feature_patch,
                                gate_report=gate_report,
                                task_type=getattr(active_contract, "task_type", slot_type),
                                instruction_style=getattr(active_contract, "instruction_style", slot_style),
                                router_brief={"taskType": slot_type, "targetModules": active_contract.target_modules},
                                sub_cap_bucket=sub_cap_bucket,
                            )
                            votes = [item_state.get("judge_verdict", "uncertain")]
                            for idx_p, pr in enumerate(panel_results, 1):
                                v = pr.output.verdict if pr.output else "uncertain"
                                votes.append(v)
                                tot_cost = round(tot_cost + pr.cost_usd, 6)
                                if pr.provider == "minimax":
                                    total_minimax_spent = round(total_minimax_spent + pr.cost_usd, 6)
                                ev_jp = append_event(
                                    ledger,
                                    {
                                        "itemId": item_id,
                                        "agent": f"judge_panel_{idx_p}",
                                        "round": rev_round,
                                        "name": "invoke_agent judge_panel",
                                        "provider": pr.provider,
                                        "model": pr.model,
                                        "parsedOutput": pr.output.model_dump() if pr.output else {"verdict": "uncertain"},
                                        "costUsd": pr.cost_usd,
                                    },
                                )
                                item_events.append(ev_jp)
                                _apply_event_to_state(item_state, ev_jp)
                            ev_p = append_event(
                                ledger,
                                {
                                    "itemId": item_id,
                                    "agent": "panel",
                                    "round": rev_round,
                                    "name": "decide P10_panel",
                                    "parsedOutput": {"votes": votes},
                                    "costUsd": 0.0,
                                },
                            )
                            item_events.append(ev_p)
                            _apply_event_to_state(item_state, ev_p)
                            dec = policy.decide(item_state, item_events, modes=modes)

                        judge_summary = j_parsed
                        judge_verdict_str = str(item_state.get("judge_verdict") or "uncertain")
                        policy_rule = dec.rule

                        ev_dec = append_event(
                            ledger,
                            {
                                "itemId": item_id,
                                "agent": "orchestrator",
                                "round": rev_round,
                                "name": f"decide {dec.rule}",
                                "decision": dec.action,
                                "verdict": dec.action,
                                "policyRule": dec.rule,
                                "reason": dec.reason,
                                "mode": dec.mode,
                                "inputsUsed": dec.inputs_used,
                                "explanation": dec.explanation,
                                "wouldHave": dec.would_have,
                                "costUsd": 0.0,
                            },
                        )
                        item_events.append(ev_dec)
                        _apply_event_to_state(item_state, ev_dec)

                        if dec.action == "revise" and rev_round == 1 and slot_type != "bugfix":
                            extra_ungrounded: list[str] = []
                            if dec.rule == "P15":
                                gc_pre = run_grounding_precheck(
                                    active_contract.instruction_md,
                                    synth.test_feature_py,
                                    fail_to_pass=synth.fail_to_pass,
                                    registry=registry,
                                    env=registry.env if registry is not None else None,
                                    sub_cap_bucket=sub_cap_bucket,
                                )
                                if gc_pre.ran:
                                    extra_ungrounded = list(gc_pre.flagged)
                                    tot_in += gc_pre.input_tokens
                                    tot_cost = round(tot_cost + gc_pre.cost_usd, 6)
                                    tot_lat += gc_pre.latency_ms
                                    ev_gc = append_event(
                                        ledger,
                                        {
                                            "itemId": item_id,
                                            "agent": "grounding_check",
                                            "round": rev_round,
                                            "name": "invoke_agent grounding_check",
                                            "provider": gc_pre.provider,
                                            "model": gc_pre.model,
                                            "parsedOutput": {
                                                "perTest": gc_pre.per_test,
                                                "flagged": gc_pre.flagged,
                                            },
                                            "artifactsShown": gc_pre.artifacts_shown,
                                            "blindnessCheck": gc_pre.blindness_check,
                                            "tokens": {"input": gc_pre.input_tokens, "output": 0},
                                            "costUsd": gc_pre.cost_usd,
                                            "latencyMs": gc_pre.latency_ms,
                                        },
                                    )
                                    item_events.append(ev_gc)
                                    _apply_event_to_state(item_state, ev_gc)
                                    print(
                                        f"    Grounding pre-check [{gc_pre.model}]: "
                                        f"flagged={gc_pre.flagged} (in={gc_pre.input_tokens}, cost=${gc_pre.cost_usd:.6f})"
                                    )
                            fb_items, merged_ungrounded = build_revise_feedback(
                                judge_feedback=j_res.output.feedback if j_res.output else None,
                                policy_feedback=dec.feedback,
                                judge_ungrounded_tests=(
                                    list(j_res.grounding_check.ungrounded_tests)
                                    if j_res.grounding_check
                                    else None
                                ),
                                untested_requirements=(
                                    list(j_res.grounding_check.untested_requirements)
                                    if j_res.grounding_check
                                    else None
                                ),
                                extra_ungrounded_tests=extra_ungrounded,
                            )
                            head_a_names = "; ".join(
                                f"{fb.get('criterion', '')} ({fb.get('test', '')})"
                                for fb in fb_items
                                if isinstance(fb, dict) and fb.get("target") == "headA"
                            )
                            head_b_fb = format_head_b_grounding_feedback(
                                fb_items,
                                ungrounded_tests=merged_ungrounded,
                                untested_requirements=(
                                    list(j_res.grounding_check.untested_requirements)
                                    if j_res.grounding_check
                                    else None
                                ),
                            )
                            rev_synth = synthesizer.synthesize_contract(
                                active_contract,
                                blueprint=active_bp,
                                demo_mode=False,
                                peer_tasks=peers,
                                model_override=model_override,
                                reasoning_effort=effort_override,
                                p2p_files=p2p_files,
                                p2p_checksums=p2p_checksums,
                                judge_feedback_names=head_a_names,
                                head_b_feedback=head_b_fb,
                            )
                            tot_in += rev_synth.total_prompt_tokens
                            tot_out += rev_synth.total_completion_tokens
                            tot_reason += rev_synth.total_reasoning_tokens
                            rev_cached = int(getattr(rev_synth, "total_cached_tokens", 0) or 0)
                            rev_retries = int(getattr(rev_synth, "retries", 0) or 0)
                            if getattr(rev_synth, "quota_exhausted", False) or is_minimax_quota_exhausted(
                                rev_synth.rejection_reason
                            ):
                                stop_batch = True
                            tot_cached += rev_cached
                            bucket_minimax_spent[sub_cap_bucket] = round(
                                bucket_minimax_spent.get(sub_cap_bucket, 0.0) + rev_synth.estimated_cost_usd, 6
                            )
                            total_minimax_spent = round(total_minimax_spent + rev_synth.estimated_cost_usd, 6)
                            tot_cost = round(tot_cost + rev_synth.estimated_cost_usd, 6)
                            tot_lat += rev_synth.latency_ms
                            if rev_synth.accepted and not rev_synth.fallback_used:
                                synth = rev_synth
                                active_bp = synth.blueprint
                                stage_task_dir, ev, gate_failures, docker_summary = _package_and_verify_gates(
                                    stage_root,
                                    packager=packager,
                                    verifier=verifier,
                                    blueprint=active_bp,
                                    feature_patch=synth.feature_patch,
                                    test_feature_py=synth.test_feature_py,
                                    fail_to_pass=synth.fail_to_pass,
                                    novelty_score=synth.novelty_score,
                                    model_used=synth.model_used,
                                    p2p_files=p2p_files,
                                    p2p_checksums=p2p_checksums,
                                    integrity=integrity,
                                    run_docker=run_docker_now,
                                    extra_tags=extra_tags,
                                    extra_metadata=extra_metadata,
                                )
                                if ambiguity_summary is not None and not ambiguity_summary.get("passedGate", True):
                                    gate_failures.append(
                                        f"ambiguity={ambiguity_summary['passed']}/{ambiguity_summary['valid']} passed"
                                    )
                                ev_sp2 = append_event(
                                    ledger,
                                    {
                                        "itemId": item_id,
                                        "agent": "specialist",
                                        "round": 2,
                                        "name": "revise_and_synthesize",
                                        "provider": "minimax",
                                        "model": synth.model_used,
                                        "parsedOutput": {
                                            "taskType": getattr(active_contract, "task_type", slot_type),
                                            "ungroundedTestsFed": merged_ungrounded,
                                        },
                                        "tokens": {
                                            "input": rev_synth.total_prompt_tokens,
                                            "output": rev_synth.total_completion_tokens,
                                            "cached": rev_cached,
                                        },
                                        "cachedTokens": rev_cached,
                                        "retries": rev_retries,
                                        "costUsd": rev_synth.estimated_cost_usd,
                                    },
                                )
                                item_events.append(ev_sp2)
                                _apply_event_to_state(item_state, ev_sp2)
                                gate_report = _make_gate_report()
                                ev_g2 = append_event(
                                    ledger,
                                    {
                                        "itemId": item_id,
                                        "agent": "gates",
                                        "round": 2,
                                        "name": "deterministic_gates",
                                        "verdict": "pass" if gate_report["passed"] else "fail",
                                        "parsedOutput": gate_report,
                                        "costUsd": 0.0,
                                    },
                                )
                                item_events.append(ev_g2)
                                _apply_event_to_state(item_state, ev_g2)
                                if not gate_report["passed"]:
                                    dec = policy.decide(item_state, item_events, modes=modes)
                                    policy_rule = dec.rule
                                    ev_dec2 = append_event(
                                        ledger,
                                        {
                                            "itemId": item_id,
                                            "agent": "orchestrator",
                                            "round": 2,
                                            "name": f"decide {dec.rule}",
                                            "decision": dec.action,
                                            "verdict": dec.action,
                                            "policyRule": dec.rule,
                                            "reason": dec.reason,
                                            "mode": dec.mode,
                                            "inputsUsed": dec.inputs_used,
                                            "explanation": dec.explanation,
                                            "wouldHave": dec.would_have,
                                            "costUsd": 0.0,
                                        },
                                    )
                                    item_events.append(ev_dec2)
                                    _apply_event_to_state(item_state, ev_dec2)
                                    break
                                rev_round += 1
                                continue
                        break

                    # R4: Never drop an item in a non-terminal state (e.g. bugfix revise).
                    if dec.action not in ("accept", "reject", "escalate", "defer"):
                        esc_reason = (
                            "bugfix_revise_unsupported"
                            if (dec.action == "revise" and slot_type == "bugfix")
                            else f"revise_unavailable_{dec.action}"
                        )
                        ev_rev_skip = append_event(
                            ledger,
                            {
                                "itemId": item_id,
                                "agent": "specialist",
                                "round": rev_round,
                                "name": "revise_skipped",
                                "provider": "deterministic",
                                "model": synth.model_used,
                                "parsedOutput": {
                                    "taskType": getattr(active_contract, "task_type", slot_type),
                                    "status": "revise_skipped",
                                    "reason": esc_reason,
                                    "priorRule": dec.rule,
                                    "priorAction": dec.action,
                                },
                                "costUsd": 0.0,
                            },
                        )
                        item_events.append(ev_rev_skip)
                        _apply_event_to_state(item_state, ev_rev_skip)
                        dec = policy.decide(item_state, item_events, modes=modes)
                        policy_rule = dec.rule
                        ev_dec_esc = append_event(
                            ledger,
                            {
                                "itemId": item_id,
                                "agent": "orchestrator",
                                "round": rev_round,
                                "name": f"decide {dec.rule}",
                                "decision": dec.action,
                                "verdict": dec.action,
                                "policyRule": dec.rule,
                                "reason": dec.reason,
                                "mode": dec.mode,
                                "inputsUsed": dec.inputs_used,
                                "explanation": dec.explanation,
                                "wouldHave": dec.would_have,
                                "costUsd": 0.0,
                            },
                        )
                        item_events.append(ev_dec_esc)
                        _apply_event_to_state(item_state, ev_dec_esc)

                    terminal_action = dec.action
                    if dec.action == "escalate":
                        review_escalations.append(
                            {
                                "escalationId": f"esc-{item_id}",
                                "itemId": item_id,
                                "slug": active_contract.slug,
                                "taskType": getattr(active_contract, "task_type", slot_type),
                                "policyRule": dec.rule,
                                "reason": dec.reason,
                                "decision": None,
                                "note": (dec.explanation or "")[:280],
                                "decidedAt": None,
                            }
                        )
                    if dec.action != "accept":
                        gate_failures.append(f"Judge/Policy {dec.rule}: {dec.action} ({dec.reason})")
                else:
                    terminal_action = dec.action
                    policy_rule = dec.rule
                    ev_dec_fail = append_event(
                        ledger,
                        {
                            "itemId": item_id,
                            "agent": "orchestrator",
                            "round": 1,
                            "name": f"decide {dec.rule}",
                            "decision": dec.action,
                            "verdict": dec.action,
                            "policyRule": dec.rule,
                            "reason": dec.reason,
                            "mode": dec.mode,
                            "inputsUsed": dec.inputs_used,
                            "explanation": dec.explanation,
                            "wouldHave": dec.would_have,
                            "costUsd": 0.0,
                        },
                    )
                    item_events.append(ev_dec_fail)
                    _apply_event_to_state(item_state, ev_dec_fail)

                jline = format_journey_line(
                    {
                        "itemId": item_id,
                        "route": getattr(active_contract, "task_type", slot_type),
                        "routeConfidence": 1.0,
                        "probe": "n/a",
                        "gates": "pass" if len(gate_failures) == 0 else "fail",
                        "judgeVerdict": judge_verdict_str,
                        "policyRule": policy_rule,
                        "rounds": max(1, int(item_state.get("revision_rounds", 0)) + 1),
                        "costUsd": tot_cost,
                        "elapsedSec": time.monotonic() - item_t0,
                    }
                )
                journey_lines.append(jline)
                print(f"    {jline}")

            accepted_task = len(gate_failures) == 0
            if accepted_task:
                dest_dir = output_dir / active_contract.slug
                if dest_dir.exists():
                    shutil.rmtree(dest_dir)
                shutil.copytree(stage_task_dir, dest_dir)
                peers.append(
                    {
                        "featurePatch": synth.feature_patch,
                        "targetModules": active_contract.target_modules,
                        "dimension": dim,
                    }
                )
                print(
                    f"    ACCEPTED -> {dest_dir} | Lint=PASS | nop={ev.nopReward} | "
                    f"oracle={ev.oracleReward} | F2P={ev.f2pPassed}/{ev.f2pTotal} | "
                    f"P2P={ev.p2pPassed}/{ev.p2pTotal} | Mutants={ev.mutantsKilled}/{ev.mutantsTotal} | "
                    f"novelty={ev.noveltyScore} | cost=${tot_cost:.4f}"
                )
            else:
                reason_str = "; ".join(gate_failures)
                negative_feedback.append(
                    {"slug": active_contract.slug, "reason": reason_str, "source": "seal_gate"}
                )
                print(f"    REJECTED (seal gate): {reason_str}")

            entry_rec = {
                "index": idx,
                "itemId": item_id,
                "dimension": dim,
                "taskType": getattr(active_contract, "task_type", slot_type),
                "instructionStyle": getattr(active_contract, "instruction_style", slot_style),
                "profile": profile.name,
                "slug": active_contract.slug,
                "title": active_contract.title,
                "proposedSymbols": active_contract.proposed_symbols,
                "targetModules": active_contract.target_modules,
                "modelUsed": synth.model_used,
                "contractGatePassed": True,
                "proposalAttempts": prop_attempts,
                "headAApplied": synth.head_a_applied,
                "headBValid": synth.head_b_valid,
                "rounds": synth.live_rounds,
                "validation": ev.model_dump(),
                "docker": docker_summary,
                "ambiguity": ambiguity_summary,
                "judge": judge_summary,
                "policyRule": policy_rule,
                "status": (
                    "accepted"
                    if accepted_task
                    else {
                        "escalate": "escalated",
                        "defer": "deferred",
                    }.get(terminal_action, "rejected")
                ),
                "accepted": accepted_task,
                "rejectionReason": None if accepted_task else "; ".join(gate_failures),
                "promptTokens": tot_in,
                "completionTokens": tot_out,
                "reasoningTokens": tot_reason,
                "cachedTokens": tot_cached if slot_type != "bugfix" else 0,
                "estimatedCostUsd": tot_cost,
                "latencyMs": tot_lat,
            }
            if bug_source is not None:
                entry_rec["bugSource"] = bug_source
            if bug_class is not None:
                entry_rec["bugClass"] = bug_class
            entries.append(entry_rec)
            if stop_batch:
                print("==> Stopping batch: MiniMax 429 Token Plan / usage limit reached.")
                break

    accepted_cnt = sum(1 for e in entries if e["accepted"])
    total_cost = round(sum(e["estimatedCostUsd"] for e in entries), 6)
    effort_used = effort_override or os.environ.get("MINIMAX_SYNTH_REASONING_EFFORT", "medium")
    author_prov, resolved_author_model = resolve_role_provider_and_model("head0")
    model_used = model_override or resolved_author_model or os.environ.get("MINIMAX_SYNTH_MODEL", "MiniMax-M3")
    same_all = same_model_all_roles()
    summary_fields = {
        "recordedAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "mode": "orchestrated" if use_orchestrated else "propose",
        "profile": profile.name,
        "repo": profile.repo_slug,
        "baseCommit": profile.base_commit,
        "releaseTag": profile.release_tag,
        "defaultBranch": profile.default_branch,
        "p2pExpectedPassed": integrity.get("p2p_expected_passed"),
        "provider": author_prov,
        "modelUsed": model_used,
        "sameModelAllRoles": same_all,
        "reasoningEffort": effort_used,
        "proposedCount": len(entries),
        "acceptedCount": accepted_cnt,
        "cachedTokens": sum(int(e.get("cachedTokens", 0) or 0) for e in entries),
        "totalCostUsd": total_cost,
        "entries": entries,
    }
    if use_orchestrated and ledger is not None:
        ledger_total = ledger.get("totalCostUsd")
        ledger.update(summary_fields)
        if ledger_total is not None:
            ledger["totalCostUsd"] = round(float(ledger_total), 6)
        ok_chain, chain_err = verify_ledger(ledger)
        if not ok_chain:
            print(f"WARNING: ledger hash-chain check failed: {chain_err}", file=sys.stderr)
        payload = ledger
    else:
        payload = summary_fields
    print(
        f"==> Factory Run Summary: {propose_count} proposed -> {accepted_cnt} accepted | "
        f"total_cost=${total_cost:.4f}"
    )

    ledger_out = getattr(args, "ledger_out", "").strip()
    if ledger_out:
        ledger_path = pathlib.Path(ledger_out).resolve()
        ledger_path.parent.mkdir(parents=True, exist_ok=True)
        ledger_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        print(f"==> Wrote factory ledger JSON to {ledger_path}")

    if review_escalations:
        review_dir = pathlib.Path(ledger_out).resolve().parent if ledger_out else output_dir
        review_path = review_dir / "review.json"
        existing_review: dict | None = None
        if review_path.is_file():
            try:
                existing_review = json.loads(review_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                existing_review = None
        review_payload = merge_review_payload(
            existing_review,
            review_escalations,
            run_id=str((ledger or {}).get("runId") or ""),
            base_commit=profile.base_commit,
            exported_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        )
        review_path.write_text(json.dumps(review_payload, indent=2) + "\n", encoding="utf-8")
        print(
            f"==> Merged {len(review_escalations)} new escalation(s) into {review_path} "
            f"({len(review_payload['escalations'])} total)"
        )

    report_out = getattr(args, "report_out", "").strip()
    if report_out:
        report_path = pathlib.Path(report_out).resolve()
        report_path.parent.mkdir(parents=True, exist_ok=True)
        md_body = _render_factory_run_report(payload)
        if journey_lines:
            md_body += "\n## Journey Lines\n\n```\n" + "\n".join(journey_lines) + "\n```\n"
        report_path.write_text(md_body, encoding="utf-8")
        print(f"==> Wrote factory ledger Markdown to {report_path}")

    return 0 if accepted_cnt >= 1 else 1


def _cmd_generate(args: argparse.Namespace) -> int:
    output_dir = pathlib.Path(args.output_dir).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)

    profile = load_profile(getattr(args, "profile", "click"))
    cartographer = RepoCartographer(profile=profile)
    verifier = WorktreeVerifier(profile=profile)
    timeout_sec = (
        args.timeout_sec
        if args.live and args.timeout_sec is not None
        else (_cli_synth_timeout_seconds() if args.live else None)
    )
    synthesizer = BlindDualHeadSynthesizer(
        cartographer=cartographer,
        verifier=verifier,
        timeout_seconds=timeout_sec,
        profile=profile,
    )
    packager = HarborPackager(profile=profile)

    if getattr(args, "fetch_upstream", False):
        ok_fetch, fetch_msg = cartographer.fetch_upstream_main()
        if not ok_fetch:
            print(f"ERROR: --fetch-upstream failed: {fetch_msg}", file=sys.stderr)
            return 1
    main_probe = cartographer.check_upstream_non_existence([], [], ref=profile.default_branch)
    print(
        f"==> Upstream guard ref: {profile.default_branch} @ {(main_probe.checkedSha or 'UNRESOLVED')[:12]} "
        f"({main_probe.checkedCommitDate or main_probe.details})"
    )

    print(f"==> [1/4] Scanning {profile.name}@{profile.release_tag} AST & filtering 3x baseline P2P tests...")
    codebase = cartographer.scan_codebase()
    print(f"    Parsed {len(codebase)} {profile.package} modules at {profile.base_commit[:12]}.")
    p2p_files, p2p_checksums, p2p_count = verifier.filter_stable_p2p_3x(runs=3)
    print(f"    3x stable P2P: {len(p2p_files)} files ({p2p_count} test cases), SHA-256 locked.")
    integrity = build_integrity_manifest(verifier.repo_path, profile.base_commit, p2p_count)

    if getattr(args, "propose", 0) > 0:
        return _cmd_generate_propose(
            args,
            output_dir,
            cartographer,
            verifier,
            synthesizer,
            packager,
            p2p_files,
            p2p_checksums,
            integrity,
        )

    selected_dims = _parse_dimensions(
        getattr(args, "dimensions", ""), args.count, list(profile.dimensions.keys())
    )
    peers: list[dict] = []
    ledger_entries: list[dict] = []
    failures = 0

    for idx, dim in enumerate(selected_dims, 1):
        print(f"==> [{idx}/{len(selected_dims)}] Synthesizing dimension '{dim}'...")
        synth = synthesizer.synthesize(
            dim,
            demo_mode=not args.live,
            peer_tasks=peers,
            model_override=getattr(args, "model", "") or None,
            reasoning_effort=getattr(args, "reasoning_effort", "") or None,
            p2p_files=p2p_files,
            p2p_checksums=p2p_checksums,
        )
        bp = synth.blueprint
        up = synth.upstream_check
        print(
            f"    Contract: {bp.contract.slug} | upstream({up.checkedRef})={'PASS' if up.passed else 'FAIL'} "
            f"| novelty={synth.novelty_score} | fallback={synth.fallback_used}"
        )
        if args.live:
            for rnd in synth.live_rounds:
                ha = rnd["headA"]
                hb = rnd["headB"]
                print(
                    f"    Round {rnd['round']} (temp={rnd['temperature']}, effort={rnd['reasoningEffort']}): "
                    f"HeadA applied={ha['applied']} (rep={ha['repairs']}, tok={ha['promptTokens']}/{ha['completionTokens']}, "
                    f"err={ha.get('lastError')!r}) | "
                    f"HeadB valid={hb['valid']} (nodes={hb['nodeCount']}, rep={hb['repairs']}, "
                    f"tok={hb['promptTokens']}/{hb['completionTokens']}, err={hb.get('lastError')!r}) | "
                    f"nop={rnd['nopReward']} | oracle={rnd['oracleReward']} | "
                    f"F2P={rnd['f2pPassed']}/{rnd['f2pTotal']} | p2p_ok={rnd['p2pOk']}"
                )
            print(
                f"    Tokens: in={synth.total_prompt_tokens:,} out={synth.total_completion_tokens:,} "
                f"(reasoning={synth.total_reasoning_tokens:,}) | est_cost=${synth.estimated_cost_usd:.4f} "
                f"| latency={synth.latency_ms}ms"
            )

        if not up.passed:
            print(f"    ERROR: Upstream collision: {up.collidingSymbols}", file=sys.stderr)
            failures += 1
            continue

        if args.live and synth.fallback_used:
            print(f"    REJECTED (no package written): {synth.rejection_reason or synth.note}")
            ledger_entries.append(
                {
                    "slug": bp.contract.slug,
                    "dimension": dim,
                    "modelUsed": synth.model_used,
                    "fallbackUsed": True,
                    "accepted": False,
                    "headAApplied": synth.head_a_applied,
                    "headBValid": synth.head_b_valid,
                    "rejectionReason": synth.rejection_reason or synth.note,
                    "rounds": synth.live_rounds,
                    "promptTokens": synth.total_prompt_tokens,
                    "completionTokens": synth.total_completion_tokens,
                    "reasoningTokens": synth.total_reasoning_tokens,
                    "estimatedCostUsd": synth.estimated_cost_usd,
                    "latencyMs": synth.latency_ms,
                }
            )
            failures += 1
            continue

        task_dir = packager.write_package(
            output_dir=output_dir,
            blueprint=bp,
            feature_patch=synth.feature_patch,
            test_feature_py=synth.test_feature_py,
            fail_to_pass=synth.fail_to_pass,
            p2p_files=p2p_files,
            p2p_checksums=p2p_checksums,
            integrity=integrity,
            extra_tags=["generated"] if args.live and not synth.fallback_used else None,
        )
        lint_ok, lint_out = packager.run_harbor_lint(task_dir)
        ev, _, _ = verifier.verify_task_package(
            feature_patch=synth.feature_patch,
            test_feature_py=synth.test_feature_py,
            fail_to_pass_nodes=synth.fail_to_pass,
            novelty_score=synth.novelty_score,
            harbor_lint_passed=lint_ok,
            p2p_files=p2p_files,
            p2p_checksums=p2p_checksums,
        )
        peers.append(
            {
                "featurePatch": synth.feature_patch,
                "targetModules": bp.contract.target_modules,
                "dimension": dim,
            }
        )
        ok = (
            lint_ok
            and ev.nopReward == 0.0
            and ev.oracleReward == 1.0
            and ev.p2pSha256Verified
            and ev.mutantsKilled >= 3
            and 4 <= ev.f2pTotal <= 8
        )
        print(
            f"    Lint={'PASS' if lint_ok else 'FAIL'} | nop={ev.nopReward} | oracle={ev.oracleReward} "
            f"| F2P={ev.f2pPassed}/{ev.f2pTotal} | P2P={ev.p2pPassed}/{ev.p2pTotal} "
            f"| Mutants={ev.mutantsKilled}/{ev.mutantsTotal}"
        )
        if not lint_ok and lint_out:
            print(f"    Lint output: {lint_out}", file=sys.stderr)
        if args.live:
            ledger_entries.append(
                {
                    "slug": bp.contract.slug,
                    "dimension": dim,
                    "modelUsed": synth.model_used,
                    "fallbackUsed": False,
                    "accepted": ok,
                    "headAApplied": synth.head_a_applied,
                    "headBValid": synth.head_b_valid,
                    "rejectionReason": None if ok else "failed post-synthesis verification gate",
                    "rounds": synth.live_rounds,
                    "validation": ev.model_dump(),
                    "promptTokens": synth.total_prompt_tokens,
                    "completionTokens": synth.total_completion_tokens,
                    "reasoningTokens": synth.total_reasoning_tokens,
                    "estimatedCostUsd": synth.estimated_cost_usd,
                    "latencyMs": synth.latency_ms,
                }
            )
        if not ok:
            failures += 1

    if args.live:
        accepted_cnt = sum(1 for e in ledger_entries if e["accepted"])
        applied_cnt = sum(1 for e in ledger_entries if e["headAApplied"])
        total_cost = round(sum(e["estimatedCostUsd"] for e in ledger_entries), 6)
        if accepted_cnt >= 1:
            gate = "A (heads agree on >= 1 contract -> proceed to Step 1)"
        elif applied_cnt >= 1:
            gate = "B (patches apply, heads disagree -> live loop + rejection ledger)"
        else:
            gate = "C (nothing applies -> stop pivot)"
        print(
            f"==> Live Summary: accepted={accepted_cnt}/{len(ledger_entries)} | "
            f"head_a_applied={applied_cnt}/{len(ledger_entries)} | total_cost=${total_cost:.4f} | Gate={gate}"
        )
        ledger_out = getattr(args, "ledger_out", "").strip()
        if ledger_out:
            ledger_path = pathlib.Path(ledger_out).resolve()
            ledger_path.parent.mkdir(parents=True, exist_ok=True)
            payload = {
                "recordedAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "gateOutcome": gate[0],
                "acceptedCount": accepted_cnt,
                "headAAppliedCount": applied_cnt,
                "totalContracts": len(ledger_entries),
                "totalCostUsd": total_cost,
                "entries": ledger_entries,
            }
            ledger_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
            print(f"==> Wrote live ledger to {ledger_path}")

    return 1 if failures else 0


def _cmd_validate(args: argparse.Namespace) -> int:
    tasks_dir = pathlib.Path(args.tasks_dir).resolve()
    if not tasks_dir.is_dir():
        print(f"ERROR: tasks directory not found: {tasks_dir}", file=sys.stderr)
        return 1

    profile = load_profile(getattr(args, "profile", "click"))
    cartographer = RepoCartographer(profile=profile)
    verifier = WorktreeVerifier(profile=profile)
    synthesizer = BlindDualHeadSynthesizer(
        cartographer=cartographer,
        verifier=verifier,
        timeout_seconds=_cli_synth_timeout_seconds() if args.eval else None,
        profile=profile,
    )
    packager = HarborPackager(profile=profile)

    # Order discovered task directories deterministically by dimension, curated before generated
    blueprints_by_slug = {bp.contract.slug: bp for bp in BLUEPRINTS.values()}
    dim_order = {d: i for i, d in enumerate(DIMENSIONS)}
    task_dirs = [
        d
        for d in sorted(tasks_dir.iterdir())
        if d.is_dir() and (d / "task.toml").is_file() and _task_matches_profile(d, profile)
    ]
    task_dirs.sort(
        key=lambda d: (
            dim_order.get(packager.infer_dimension_from_task_toml(d) or "testing", 99),
            0 if d.name in blueprints_by_slug else 1,
            d.name,
        )
    )

    if not task_dirs:
        print(f"ERROR: no Harbor tasks for profile {profile.name!r} found in {tasks_dir}", file=sys.stderr)
        return 1

    print(f"==> Validating {len(task_dirs)} {profile.name} Harbor task package(s) in {tasks_dir}...")
    stable_files, stable_checksums, _ = verifier.filter_stable_p2p_3x(runs=3)

    exported_records: list[dict] = []
    failures = 0

    task_blueprints: dict[str, object] = {}
    for d in task_dirs:
        try:
            task_blueprints[d.name] = (
                blueprints_by_slug.get(d.name)
                or packager.load_generated_blueprint(d, profile=profile)
            )
        except Exception:
            continue

    # Pairwise novelty compares each task against ALL other tasks in the suite (not only
    # earlier ones), so no task gets a peerless, uncomparable score.
    all_peers: dict[str, dict] = {}
    for d in task_dirs:
        peer_bp = task_blueprints.get(d.name)
        patch_file = d / "solution" / "feature.patch"
        if peer_bp is not None and patch_file.is_file():
            all_peers[d.name] = {
                "featurePatch": patch_file.read_text(encoding="utf-8"),
                "targetModules": peer_bp.contract.target_modules,
                "dimension": peer_bp.contract.dimension,
            }

    existing_seed: dict[str, dict] = {}
    prior_tasks_all: list[dict] = []
    prior_factory_run: dict | None = None
    prior_factory_runs: list[dict] = []
    if args.export_seed and pathlib.Path(args.export_seed).is_file():
        try:
            prior = json.loads(pathlib.Path(args.export_seed).read_text(encoding="utf-8"))
            prior_tasks_all = list(prior.get("tasks", []))
            existing_seed = {t.get("slug"): t for t in prior_tasks_all}
            if isinstance(prior.get("factoryRun"), dict):
                prior_factory_run = prior["factoryRun"]
            if isinstance(prior.get("factoryRuns"), list):
                prior_factory_runs = [r for r in prior["factoryRuns"] if isinstance(r, dict)]
        except (OSError, ValueError):
            existing_seed = {}
            prior_tasks_all = []

    for task_dir in task_dirs:
        dim = packager.infer_dimension_from_task_toml(task_dir)
        bp = task_blueprints.get(task_dir.name)
        if dim is None or bp is None:
            print(f"ERROR: could not load task blueprint/dimension for {task_dir}", file=sys.stderr)
            failures += 1
            continue

        required_paths = [
            task_dir / "task.toml",
            task_dir / "instruction.md",
            task_dir / "environment" / "Dockerfile",
            task_dir / "tests" / "Dockerfile",
            task_dir / "solution" / "solve.sh",
            task_dir / "solution" / "feature.patch",
            task_dir / "tests" / "test.sh",
            task_dir / "tests" / "test_feature.py",
            task_dir / "tests" / "fail_to_pass.json",
            task_dir / "tests" / "pass_to_pass.json",
            task_dir / "tests" / "p2p_checksums.json",
            task_dir / "tests" / "integrity.json",
            task_dir / "tests" / "grade.py",
        ]
        missing = [str(p.relative_to(task_dir)) for p in required_paths if not p.is_file()]
        if missing:
            print(f"ERROR: {task_dir.name} missing files: {missing}", file=sys.stderr)
            failures += 1
            continue

        feature_patch = (task_dir / "solution" / "feature.patch").read_text(encoding="utf-8")
        test_feature_py = (task_dir / "tests" / "test_feature.py").read_text(encoding="utf-8")
        f2p_nodes = json.loads((task_dir / "tests" / "fail_to_pass.json").read_text(encoding="utf-8"))
        p2p_files = json.loads((task_dir / "tests" / "pass_to_pass.json").read_text(encoding="utf-8"))
        p2p_checksums = json.loads(
            (task_dir / "tests" / "p2p_checksums.json").read_text(encoding="utf-8")
        )
        base_patch_file = task_dir / "environment" / "base.patch"
        base_patch_text = base_patch_file.read_text(encoding="utf-8") if base_patch_file.is_file() else None
        fb_struct_file = task_dir / "tests" / "fb_structure.py"
        extra_test_files = (
            {"fb_structure.py": fb_struct_file.read_text(encoding="utf-8")}
            if fb_struct_file.is_file()
            else None
        )

        spec = get_task_type_spec(getattr(bp.contract, "task_type", "feature"))
        if not (spec.f2p_min <= len(f2p_nodes) <= spec.f2p_max):
            print(
                f"ERROR: {task_dir.name} has {len(f2p_nodes)} F2P tests (expected {spec.f2p_min}-{spec.f2p_max})",
                file=sys.stderr,
            )
            failures += 1
            continue

        if spec.check_upstream_symbols:
            upstream = cartographer.check_upstream_non_existence(
                bp.contract.target_modules,
                bp.contract.proposed_symbols,
                ref=profile.default_branch,
            )
        else:
            from backend.factory.cartographer import UpstreamCheckResult  # noqa: PLC0415

            upstream = UpstreamCheckResult(
                passed=True,
                checkedRef=profile.default_branch,
                details="n/a for bugfix",
            )
        novelty = cartographer.pairwise_novelty(
            feature_patch,
            bp.contract.target_modules,
            dim,
            [p for name, p in all_peers.items() if name != task_dir.name],
        )

        lint_ok, lint_out = packager.run_harbor_lint(task_dir)
        ev, _, _ = verifier.verify_task_package(
            feature_patch=feature_patch,
            test_feature_py=test_feature_py,
            fail_to_pass_nodes=f2p_nodes,
            novelty_score=novelty,
            harbor_lint_passed=lint_ok,
            p2p_files=p2p_files or stable_files,
            p2p_checksums=p2p_checksums or stable_checksums,
            base_patch=base_patch_text,
            extra_test_files=extra_test_files,
            mutation_mode="helper_p2p" if spec.requires_fb_structure else "patch",
            helper_symbols=list(bp.contract.proposed_symbols) if spec.requires_fb_structure else None,
        )

        if args.harbor:
            nop_docker = packager.run_harbor_docker(task_dir, "nop")
            ora_docker = packager.run_harbor_docker(task_dir, "oracle")
            if nop_docker["reward"] is not None:
                ev.nopReward = float(nop_docker["reward"])
            else:
                ev.nopReward = -1.0
            if ora_docker["reward"] is not None:
                ev.oracleReward = float(ora_docker["reward"])
            else:
                ev.oracleReward = -1.0
            print(
                f"    Docker Harbor [{task_dir.name}]: nop={ev.nopReward} (rc={nop_docker['returncode']}) "
                f"| oracle={ev.oracleReward} (rc={ora_docker['returncode']})"
            )

        integrity = json.loads((task_dir / "tests" / "integrity.json").read_text(encoding="utf-8"))
        integrity_ok = integrity.get("p2p_expected_passed") == ev.p2pPassed
        if not integrity_ok:
            print(
                f"ERROR: {task_dir.name} integrity.json expects {integrity.get('p2p_expected_passed')} "
                f"P2P passes but the oracle run passed {ev.p2pPassed}",
                file=sys.stderr,
            )
        ok = (
            upstream.passed
            and integrity_ok
            and lint_ok
            and ev.nopReward == 0.0
            and ev.oracleReward == 1.0
            and ev.p2pSha256Verified
            and ev.mutantsKilled >= spec.min_mutants_killed
        )
        print(
            f"[{dim}] {task_dir.name}: upstream={'PASS' if upstream.passed else 'FAIL'} "
            f"| lint={'PASS' if lint_ok else 'FAIL'} | nop={ev.nopReward} | oracle={ev.oracleReward} "
            f"| P2P={ev.p2pPassed}/{ev.p2pTotal} sha={ev.p2pSha256Verified} "
            f"| F2P={ev.f2pPassed}/{ev.f2pTotal} | mutants={ev.mutantsKilled}/{ev.mutantsTotal} "
            f"| novelty={ev.noveltyScore}"
        )
        if not lint_ok and lint_out:
            print(f"    Lint error: {lint_out}", file=sys.stderr)
        if not ok:
            failures += 1

        detail: TaskPackageDetail = packager.load_package_detail(task_dir, bp, ev)
        record = detail.model_dump()
        prior = existing_seed.get(detail.slug) or {}
        recorded_eval = _recorded_eval_fields(prior)

        if args.eval:
            skip_existing = bool(
                getattr(args, "eval_missing_only", False)
                and prior.get("evalMatrix")
                and prior.get("evalFallbackUsed") is False
            )
            if skip_existing:
                print(f"    MiniMax Eval [{task_dir.name}]: kept existing recorded evalMatrix")
            else:
                model = os.environ.get("MINIMAX_MODEL", "MiniMax-M3.1-Flash")
                efforts = _parse_efforts(args.efforts)
                with ThreadPoolExecutor(max_workers=len(efforts)) as pool:
                    rows = list(
                        pool.map(
                            lambda eff: _eval_one_effort(
                                synthesizer, detail, model, eff, p2p_files, p2p_checksums
                            ),
                            efforts,
                        )
                    )
                for row, res in rows:
                    if res is None:
                        print(
                            f"    MiniMax Eval [{task_dir.name} @ {row['reasoningEffort']}]: "
                            f"UNAVAILABLE ({row.get('error')})",
                            file=sys.stderr,
                        )
                    else:
                        print(
                            f"    MiniMax Eval [{task_dir.name} @ {row['reasoningEffort']}]: "
                            f"reward={row['reward']} ({row['f2pPassed']}/{row['f2pTotal']}) "
                            f"[{row.get('outcome')}{': ' + row['applyError'] if row.get('applyError') else ''}] "
                            f"| {row.get('completionTokens', 0)} out tok "
                            f"({row.get('reasoningTokens', 0)} reasoning) "
                            f"| ${row.get('costUsd', 0):.4f} | {row['latencyMs']}ms"
                        )
                live = {row["reasoningEffort"]: (row, res) for row, res in rows if res is not None}
                headline_arg = getattr(args, "headline_effort", "").strip().lower()
                if headline_arg and headline_arg not in REASONING_EFFORTS:
                    raise SystemExit(
                        f"--headline-effort: unknown level {headline_arg!r} (choose from {', '.join(REASONING_EFFORTS)})"
                    )
                primary = headline_arg or _eval_reasoning_effort()
                headline = primary if primary in live else next((e for e in efforts if e in live), None)
                if headline is not None:
                    row, res = live[headline]
                    recorded_eval = {
                        "minimaxReward": res.reward,
                        "candidatePatch": res.patchDiff,
                        "evalFallbackUsed": False,
                        "evalModel": f"{res.modelUsed} (reasoning: {headline})",
                        "evalF2pPassed": res.f2pPassed,
                        "evalLatencyMs": res.latencyMs,
                        "evalRecordedAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                        "evalReasoningEffort": headline,
                        "evalHarness": row.get("evalHarness", "v3-edit-blocks"),
                        "evalMatrix": [r for r, _ in rows],
                    }
                elif recorded_eval:
                    print(f"    MiniMax Eval [{task_dir.name}]: kept prior recorded run", file=sys.stderr)

        # Only a REAL recorded MiniMax run is ever published; otherwise minimaxReward is null.
        toml_meta = tomllib.loads((task_dir / "task.toml").read_text(encoding="utf-8")).get("metadata", {})
        is_generated = "generated" in (toml_meta.get("tags") or [])
        record["modelUsed"] = (
            str(toml_meta.get("model_used") or "MiniMax-M3")
            if is_generated
            else "curated-blueprint"
        )
        record["fallbackUsed"] = not is_generated
        record["proposedSymbols"] = list(bp.contract.proposed_symbols)
        record["repo"] = profile.repo_slug
        record["minimaxReward"] = None
        record.update(recorded_eval)
        exported_records.append(record)

    if args.export_seed:
        seed_out = pathlib.Path(args.export_seed).resolve()
        seed_out.parent.mkdir(parents=True, exist_ok=True)
        factory_run = prior_factory_run
        factory_runs = list(prior_factory_runs)
        if not factory_runs and factory_run is not None:
            factory_runs.append(factory_run)
        ledger_path_arg = getattr(args, "factory_ledger", "").strip()
        if ledger_path_arg:
            ledger_file = pathlib.Path(ledger_path_arg)
            if not ledger_file.is_file():
                print(f"ERROR: --factory-ledger not found: {ledger_file}", file=sys.stderr)
                return 1
            new_ledger = json.loads(ledger_file.read_text(encoding="utf-8"))
            new_ledger.setdefault("profile", profile.name)
            new_ledger.setdefault("repo", profile.repo_slug)
            key = (new_ledger.get("recordedAt"), new_ledger.get("repo"))
            replaced = False
            for idx, old in enumerate(factory_runs):
                if (old.get("recordedAt"), old.get("repo", "pallets/click")) == key:
                    factory_runs[idx] = new_ledger
                    replaced = True
                    break
            if not replaced:
                factory_runs.append(new_ledger)
            if factory_run is None:
                factory_run = new_ledger

        # Merge tasks across repos: preserve valid tasks from other profiles on disk.
        current_slugs = {r["slug"] for r in exported_records}
        other_repo_tasks = [
            t
            for t in prior_tasks_all
            if t.get("slug") not in current_slugs
            and (tasks_dir / str(t.get("slug", "")) / "task.toml").is_file()
            and not _task_matches_profile(tasks_dir / str(t.get("slug", "")), profile)
        ]
        merged_tasks = [*exported_records, *other_repo_tasks]
        merged_tasks.sort(
            key=lambda t: (
                0 if t.get("baseCommit") == BASE_COMMIT else 1,
                str(t.get("repo") or ""),
                dim_order.get(str(t.get("dimension") or "testing"), 99),
                0 if t.get("slug") in blueprints_by_slug else 1,
                str(t.get("slug") or ""),
            )
        )
        repos_meta: list[dict] = []
        seen_repos: set[str] = set()
        for t in merged_tasks:
            t_dir = tasks_dir / str(t.get("slug", ""))
            t_prof = None
            if (t_dir / "task.toml").is_file():
                t_repo = str(tomllib.loads((t_dir / "task.toml").read_text(encoding="utf-8")).get("metadata", {}).get("repo") or "")
                t_prof = profile_for_repo_url(t_repo) if t_repo else None
            t_prof = t_prof or profile
            if t_prof.repo_slug not in seen_repos:
                seen_repos.add(t_prof.repo_slug)
                repos_meta.append(
                    {
                        "profile": t_prof.name,
                        "repo": t_prof.repo_slug,
                        "baseCommit": t_prof.base_commit,
                        "releaseTag": t_prof.release_tag,
                    }
                )

        click_prof = load_profile("click")
        payload = {
            "repo": click_prof.repo_slug,
            "baseCommit": click_prof.base_commit,
            "releaseTag": click_prof.release_tag,
            "repos": repos_meta,
            "tasks": merged_tasks,
        }
        if factory_run is not None:
            payload["factoryRun"] = factory_run
        if factory_runs:
            payload["factoryRuns"] = factory_runs
        seed_out.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        print(
            f"==> Exported {len(exported_records)} {profile.name} task(s) "
            f"({len(merged_tasks)} total across {len(repos_meta)} repo(s)) to {seed_out}"
        )

    if args.eval_report:
        report = pathlib.Path(args.eval_report).resolve()
        report.parent.mkdir(parents=True, exist_ok=True)
        report.write_text(_render_eval_report(exported_records, profile=profile), encoding="utf-8")
        print(f"==> Wrote MiniMax reasoning-effort matrix to {report}")

    return 1 if failures else 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m backend.cli",
        description="ForgeBench Coding Task Factory CLI (Harbor 0.25.0, profile-driven)",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    profiles = available_profiles() or ["click"]

    gen = sub.add_parser("generate", help="Generate Harbor 0.25.0 task packages")
    gen.add_argument("--profile", default="click", choices=profiles, help="Target repo profile (default: click)")
    gen.add_argument("--count", type=int, default=5, help="Number of orthogonal tasks (1-5)")
    gen.add_argument(
        "--dimensions",
        default="",
        help="Optional comma-separated variation dimensions (overrides --count)",
    )
    gen.add_argument(
        "--output-dir", default="harbor_tasks", help="Target directory for Harbor packages"
    )
    gen.add_argument(
        "--live",
        action="store_true",
        help="Attempt live MiniMax-M3 Blind Dual-Head synthesis (rejects on failure instead of writing blueprint)",
    )
    gen.add_argument(
        "--reasoning-effort",
        default="",
        help="With --live: reasoning effort level (minimal,low,medium,high,xhigh,max)",
    )
    gen.add_argument(
        "--timeout-sec",
        type=float,
        default=None,
        help="With --live: CLI-only HTTP timeout in seconds (default: MINIMAX_SYNTH_TIMEOUT_SEC or 240)",
    )
    gen.add_argument(
        "--model",
        default="",
        help="With --live: override MINIMAX_SYNTH_MODEL",
    )
    gen.add_argument(
        "--ledger-out",
        default="",
        help="With --live: write structured synthesis ledger JSON to this path",
    )
    gen.add_argument(
        "--propose",
        type=int,
        default=0,
        help="With --live: run Head 0 contract proposer for N novel features before blind dual-head synthesis",
    )
    gen.add_argument(
        "--harbor",
        action="store_true",
        help="With --propose --live: seal accepted tasks with real Docker `harbor run -a nop/-a oracle`",
    )
    gen.add_argument(
        "--fetch-upstream",
        action="store_true",
        help="Refresh the target repo's upstream default branch from origin before the non-existence guard",
    )
    gen.add_argument(
        "--report-out",
        default="",
        help="With --propose --live: write Markdown factory run ledger to this path",
    )
    gen.add_argument(
        "--feedback",
        default="",
        help="With --propose --live: path to forgebench.review/v1 JSON exported from the Studio Review Queue",
    )
    gen.add_argument(
        "--orchestrated",
        action="store_true",
        help="Drive proposals through the deterministic Orchestrator + Judge + G1-G11 governance pipeline",
    )
    gen.add_argument(
        "--legacy",
        action="store_true",
        help="Force legacy generate --propose path without Orchestrator/Judge",
    )
    gen.add_argument(
        "--task-types",
        default="feature",
        help="Comma-separated task types to cycle over (feature,bugfix,refactor)",
    )
    gen.add_argument(
        "--styles",
        default="technical",
        help="Comma-separated instruction styles to cycle over (technical,business)",
    )
    gen.add_argument(
        "--max-minimax-usd",
        type=float,
        default=0.0,
        help="Stop proposing additional slots once MiniMax spend reaches this USD cap (0 = disabled)",
    )
    gen.add_argument(
        "--judge-provider",
        default="",
        help="Optional primary Judge provider override (e.g. gemini)",
    )
    gen.add_argument(
        "--memory",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="Enable/disable H5 repo memory feed to Head 0 (default: on for --live, always off under --simulate)",
    )

    val = sub.add_parser("validate", help="Validate Harbor 0.25.0 task packages")
    val.add_argument("--profile", default="click", choices=profiles, help="Target repo profile (default: click)")
    val.add_argument(
        "--tasks-dir", default="harbor_tasks", help="Directory containing Harbor task packages"
    )
    val.add_argument(
        "--harbor",
        action="store_true",
        help="Run Docker `harbor run -a nop` and `-a oracle` verification",
    )
    val.add_argument(
        "--eval",
        action="store_true",
        help="Run MiniMax-M3.1-Flash candidate agent evaluation",
    )
    val.add_argument(
        "--export-seed",
        default="",
        help="Export verified tasks and validation evidence to JSON (e.g. seed/demo-data.json)",
    )
    val.add_argument(
        "--factory-ledger",
        default="",
        help="With --export-seed: embed a recorded --propose ledger JSON under `factoryRun`",
    )
    val.add_argument(
        "--efforts",
        default="",
        help="With --eval: comma-separated reasoning levels to evaluate, e.g. low,medium,high,xhigh "
        "(default: MINIMAX_REASONING_EFFORT or low)",
    )
    val.add_argument(
        "--eval-report",
        default="",
        help="With --eval: write a Markdown reward x reasoning-effort matrix with tokens and cost",
    )
    val.add_argument(
        "--eval-missing-only",
        action="store_true",
        help="With --eval --export-seed: only run MiniMax eval for tasks lacking a recorded evalMatrix",
    )
    val.add_argument(
        "--headline-effort",
        default="",
        help="With --eval: reasoning effort level to record as headline minimaxReward/candidatePatch",
    )

    req = sub.add_parser("request", help="Route, simulate, or execute business-language requests")
    req.add_argument("--profile", default="click", choices=profiles, help="Target repo profile (default: click)")
    req.add_argument("--text", default="", help="Inline request text")
    req.add_argument("--file", default="", help="Path to JSON file containing request items")
    req.add_argument("--output-dir", default="harbor_tasks", help="Target directory for accepted Harbor packages")
    req.add_argument("--route-only", action="store_true", help="Run Router + retrieval + probe only (no specialists)")
    req.add_argument("--simulate", action="store_true", help="Offline replay of --ledger without API keys or Docker")
    req.add_argument("--ledger", default="", help="With --simulate: path to recorded v2 ledger JSON")
    req.add_argument("--live", action="store_true", help="Execute live Orchestrator pipeline")
    req.add_argument("--harbor", action="store_true", help="Seal accepted tasks with Docker harbor run")
    req.add_argument("--ledger-out", default="", help="Write v2 hash-chained ledger or router calibration JSON")
    req.add_argument("--report-out", default="", help="Write Markdown journey summary report")
    req.add_argument("--model", default="", help="With --live: override MINIMAX_SYNTH_MODEL")
    req.add_argument("--request-id", default="", help="With --file: comma-separated request IDs to execute")
    req.add_argument("--max-minimax-usd", type=float, default=0.0, help="Stop once MiniMax spend reaches this USD cap")
    req.add_argument("--judge-provider", default="", help="Optional primary Judge provider override (e.g. gemini)")

    res = sub.add_parser("resume", help="Process human review decisions from review.json with P1 gate veto")
    res.add_argument("--review", required=True, help="Path to forgebench.review/v1 JSON with escalations[]")
    res.add_argument("--ledger", required=True, help="Path to v2 ledger JSON")
    res.add_argument("--reviewer", default="", help="Reviewer identity (default: git config user.name)")
    res.add_argument("--ledger-out", default="", help="Optional output ledger path (defaults to updating --ledger)")

    quar = sub.add_parser("quarantine", help="Quarantine a published task slug with an audit reason")
    quar.add_argument("slug", help="Task slug to quarantine")
    quar.add_argument("--reason", required=True, help="Audit reason for quarantining this task")
    quar.add_argument("--seed", default="seed/demo-data.json", help="Seed JSON path to update")
    quar.add_argument("--ledger", default="", help="Optional v2 ledger JSON to append a quarantine event to")
    return parser


def _request_profile_ctx(
    profile_name: str,
    cache: dict[str, dict],
    *,
    modes: dict,
    registry: ProviderRegistry,
    with_build_tools: bool = False,
) -> dict:
    """Lazy per-profile cache for request routing and execution."""
    if profile_name in cache:
        ctx = cache[profile_name]
    else:
        prof = load_profile(profile_name)
        cart = RepoCartographer(profile=prof)
        codebase = cart.scan_codebase()
        sym_summary = "\n".join(
            f"{m}: classes={s.classes[:5]} funcs={s.functions[:8]}"
            for m, s in sorted(codebase.items())
        )
        index = RetrievalIndex.build_from_profile(prof)
        orch = Orchestrator(profile=prof, modes=modes, registry=registry)
        ctx = {
            "profile": prof,
            "cartographer": cart,
            "index": index,
            "sym_summary": sym_summary,
            "orch": orch,
        }
        cache[profile_name] = ctx

    if with_build_tools and "synthesizer" not in ctx:
        prof = ctx["profile"]
        verifier = WorktreeVerifier(profile=prof)
        packager = HarborPackager(profile=prof)
        p2p_files, p2p_checksums, p2p_count = verifier.filter_stable_p2p_3x(runs=3)
        integrity = build_integrity_manifest(verifier.repo_path, prof.base_commit, p2p_count)
        synthesizer = BlindDualHeadSynthesizer(
            cartographer=ctx["cartographer"],
            verifier=verifier,
            timeout_seconds=_cli_synth_timeout_seconds(),
            profile=prof,
        )
        feat_spec = ctx["orch"].specialists.get("feature")
        if feat_spec is not None and hasattr(feat_spec, "synthesizer"):
            feat_spec.synthesizer = synthesizer
            feat_spec.cartographer = ctx["cartographer"]
        mem_store = RepoMemoryStore(prof.name)
        ctx.update(
            {
                "verifier": verifier,
                "packager": packager,
                "p2p_files": p2p_files,
                "p2p_checksums": p2p_checksums,
                "integrity": integrity,
                "synthesizer": synthesizer,
                "mem_store": mem_store,
            }
        )
    return ctx


def _cmd_request(args: argparse.Namespace) -> int:
    if args.simulate:
        if not args.ledger:
            print("ERROR: --simulate requires --ledger <path>", file=sys.stderr)
            return 1
        ledger_path = pathlib.Path(args.ledger)
        ledger = json.loads(ledger_path.read_text(encoding="utf-8"))
        if ledger.get("schemaVersion") == 2:
            ok_chain, errs = verify_ledger(ledger)
            if not ok_chain:
                print(f"ERROR: ledger integrity check failed: {errs}", file=sys.stderr)
                return 1
        summaries = simulate_ledger(ledger)
        for s in summaries:
            print(s["journeyLine"])
            if not s["allMatched"]:
                print(f"ERROR: replay mismatch on {s['itemId']}: {s['decisions']}", file=sys.stderr)
                return 1
        return 0

    default_profile = load_profile(getattr(args, "profile", "click"))
    modes = load_modes()
    shared_registry = ProviderRegistry(modes=modes)
    ctx_cache: dict[str, dict] = {}
    default_ctx = _request_profile_ctx(
        default_profile.name,
        ctx_cache,
        modes=modes,
        registry=shared_registry,
        with_build_tools=bool(args.live),
    )
    ledger = default_ctx["orch"].create_ledger(mode="route_only" if args.route_only else "orchestrated")
    threshold = float((modes.get("retrieval") or {}).get("outOfScopeThreshold", 0.35))

    items: list[dict] = []
    if args.text:
        items.append({"itemId": "req-cli-1", "text": args.text, "profile": default_profile.name})
    elif args.file:
        raw_items = json.loads(pathlib.Path(args.file).read_text(encoding="utf-8"))
        items = list(raw_items) if isinstance(raw_items, list) else list(raw_items.get("requests") or [])
    else:
        print("ERROR: request requires --text, --file, or --simulate --ledger", file=sys.stderr)
        return 1

    req_id_filter = {r.strip() for r in str(getattr(args, "request_id", "") or "").split(",") if r.strip()}
    if req_id_filter:
        items = [it for it in items if str(it.get("id") or it.get("itemId") or "") in req_id_filter]
        if not items:
            print(f"ERROR: no matching requests for --request-id {sorted(req_id_filter)}", file=sys.stderr)
            return 1

    def _item_profile_name(item: dict) -> str:
        p = str(item.get("profile") or "").strip()
        if p:
            return p
        repo = str(item.get("repo") or "").strip()
        if repo:
            found = profile_for_repo_url(repo)
            if found:
                return found.name
        return default_profile.name

    if args.route_only:
        route_results: list[dict] = []
        confusion: dict[str, dict[str, int]] = {}
        raw_correct = 0
        raw_total = 0
        final_correct = 0
        final_total = 0
        oos_tp = oos_fp = oos_fn = 0
        latencies: list[int] = []

        for idx_i, item in enumerate(items, 1):
            iid = str(item.get("id") or item.get("itemId") or f"req-{idx_i:02d}")
            txt = str(item.get("text") or "")
            prof_name = _item_profile_name(item)
            ctx = _request_profile_ctx(prof_name, ctx_cache, modes=modes, registry=shared_registry)

            item_events: list[dict] = []
            item_state: dict = {
                "task_type": "feature",
                "calls_used": 0,
                "cost_usd": 0.0,
                "revision_rounds": 0,
                "reroutes_used": 0,
                "router_resamples": 0,
                "judge_resamples": 0,
            }

            g4 = check_input(txt, source="request", modes=modes)
            if not g4.allowed:
                route_results.append(
                    {
                        "id": iid,
                        "profile": prof_name,
                        "expectedRoute": item.get("expectedRoute"),
                        "expected": item.get("expected"),
                        "routerPredicted": "escalate",
                        "predicted": "escalate",
                        "policyRule": "G4",
                        "reason": g4.reason,
                    }
                )
                continue

            hits = ctx["index"].search(g4.sanitized_text, top_k=5)
            no_match = ctx["index"].is_no_match(hits, threshold=threshold)
            r_res = ctx["orch"].router.route(
                g4.sanitized_text,
                symbol_summary=ctx["sym_summary"],
                retrieval_results=hits,
                sub_cap_bucket="calibration",
            )
            latencies.append(r_res.latency_ms)
            r_parsed = r_res.output.model_dump() if r_res.output else {"valid": False}
            r_parsed["retrievalNoMatch"] = no_match
            if r_res.output and r_res.output.ranked:
                r_parsed["taskType"] = r_res.output.ranked[0].type

            ev_r = append_event(
                ledger,
                {
                    "itemId": iid,
                    "agent": "router",
                    "round": 0,
                    "provider": r_res.provider,
                    "model": r_res.model,
                    "artifactsShown": r_res.artifacts_shown,
                    "blindnessCheck": r_res.blindness_check,
                    "parsedOutput": r_parsed,
                    "costUsd": r_res.cost_usd,
                    "latencyMs": r_res.latency_ms,
                    "error": r_res.error,
                },
            )
            item_events.append(ev_r)
            _apply_event_to_state(item_state, ev_r)

            router_pred = (
                r_res.output.ranked[0].type if (r_res.output and r_res.output.ranked) else "escalate"
            )
            if bool(item.get("probeExpectedFail")) and router_pred == "bugfix":
                ev_pr = append_event(
                    ledger,
                    {
                        "itemId": iid,
                        "agent": "probe",
                        "round": 1,
                        "verdict": "fail",
                        "parsedOutput": {"passed": False, "probeExpectedFail": True},
                        "costUsd": 0.0,
                    },
                )
                item_events.append(ev_pr)
                _apply_event_to_state(item_state, ev_pr)

            dec = policy.decide(item_state, item_events, modes=modes)
            append_event(
                ledger,
                {
                    "itemId": iid,
                    "agent": "orchestrator",
                    "round": 1,
                    "name": f"decide {dec.rule}",
                    "decision": dec.action,
                    "verdict": dec.action,
                    "policyRule": dec.rule,
                    "reason": dec.reason,
                    "mode": dec.mode,
                    "inputsUsed": dec.inputs_used,
                    "explanation": dec.explanation,
                    "wouldHave": dec.would_have,
                    "costUsd": 0.0,
                },
            )
            final_pred = (
                router_pred
                if dec.action in ("proceed", "allow")
                else ("escalate" if dec.action in ("escalate", "human", "reject", "defer") else dec.action)
            )

            exp_route = item.get("expectedRoute")
            if isinstance(exp_route, str) and exp_route:
                raw_total += 1
                if router_pred == exp_route:
                    raw_correct += 1
            exp_final = str(item.get("expected") or "")
            if exp_final:
                final_total += 1
                if final_pred == exp_final:
                    final_correct += 1
                confusion.setdefault(exp_final, {})
                confusion[exp_final][final_pred] = confusion[exp_final].get(final_pred, 0) + 1

            is_oos_expected = item.get("category") == "out_of_scope"
            is_oos_pred = bool(no_match) or router_pred == "out_of_scope" or dec.rule == "P14"
            if is_oos_expected and is_oos_pred:
                oos_tp += 1
            elif not is_oos_expected and is_oos_pred:
                oos_fp += 1
            elif is_oos_expected and not is_oos_pred:
                oos_fn += 1

            top1_score = round(float(hits[0].get("score", 0.0)), 4) if hits else 0.0
            print(
                f"  [{iid} | {prof_name}] raw={router_pred} final={final_pred} "
                f"(rule={dec.rule}, expected={exp_final or '—'}) | top1={top1_score} noMatch={no_match} "
                f"| prov={r_res.provider} cost=${r_res.cost_usd:.5f}"
            )
            route_results.append(
                {
                    "id": iid,
                    "profile": prof_name,
                    "expectedRoute": exp_route,
                    "expected": exp_final or None,
                    "routerPredicted": router_pred,
                    "predicted": final_pred,
                    "policyRule": dec.rule,
                    "retrievalTop1": top1_score,
                    "retrievalTop5": hits,
                    "retrievalNoMatch": no_match,
                    "provider": r_res.provider,
                    "model": r_res.model,
                    "costUsd": r_res.cost_usd,
                    "latencyMs": r_res.latency_ms,
                    "hops": r_res.hops,
                }
            )

        raw_acc = round(raw_correct / raw_total, 4) if raw_total else 0.0
        final_acc = round(final_correct / final_total, 4) if final_total else 0.0
        oos_prec = round(oos_tp / (oos_tp + oos_fp), 4) if (oos_tp + oos_fp) else (1.0 if oos_tp == 0 and oos_fn == 0 else 0.0)
        oos_rec = round(oos_tp / (oos_tp + oos_fn), 4) if (oos_tp + oos_fn) else 1.0
        mean_lat = round(sum(latencies) / len(latencies), 1) if latencies else 0.0
        cal_payload = {
            "recordedAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "totalItems": len(route_results),
            "rawRouteAccuracy": raw_acc,
            "rawRouteCorrect": raw_correct,
            "rawRouteTotal": raw_total,
            "finalPolicyAccuracy": final_acc,
            "finalPolicyCorrect": final_correct,
            "finalPolicyTotal": final_total,
            "outOfScopePrecision": oos_prec,
            "outOfScopeRecall": oos_rec,
            "confusionMatrix": confusion,
            "totalCostUsd": round(float(ledger.get("totalCostUsd") or 0.0), 6),
            "geminiCostUsd": round(float(ledger.get("geminiCostUsd") or 0.0), 6),
            "meanLatencyMs": mean_lat,
            "ledger": ledger,
            "results": route_results,
        }
        if args.ledger_out:
            out_p = pathlib.Path(args.ledger_out)
            out_p.parent.mkdir(parents=True, exist_ok=True)
            out_p.write_text(json.dumps(cal_payload, indent=2) + "\n", encoding="utf-8")
        print(
            f"==> Route-only completed ({len(route_results)} reqs): rawAcc={raw_acc:.2f} "
            f"({raw_correct}/{raw_total}), finalAcc={final_acc:.2f} ({final_correct}/{final_total}), "
            f"oosP/R={oos_prec:.2f}/{oos_rec:.2f}, cost=${cal_payload['totalCostUsd']:.5f}"
        )
        return 0

    if not args.live:
        print("ERROR: live execution requires --live (or use --simulate --ledger / --route-only)", file=sys.stderr)
        return 1

    output_dir = pathlib.Path(getattr(args, "output_dir", "harbor_tasks") or "harbor_tasks").resolve()
    output_dir.mkdir(parents=True, exist_ok=True)

    journey_lines: list[str] = []
    entries: list[dict] = []
    want_docker = bool(getattr(args, "harbor", False))
    req_model = str(getattr(args, "model", "") or "").strip() or None
    req_max_mm = float(getattr(args, "max_minimax_usd", 0.0) or 0.0)
    req_judge_prov = str(getattr(args, "judge_provider", "") or "").strip().lower()
    req_judge_chain = [req_judge_prov, "minimax"] if req_judge_prov else None

    with ExitStack() as stack:
        for idx_i, item in enumerate(items, 1):
            if req_max_mm > 0.0 and float(ledger.get("minimaxCostUsd") or 0.0) >= req_max_mm:
                print(
                    f"==> Stopping request batch: MiniMax spend "
                    f"${float(ledger.get('minimaxCostUsd') or 0.0):.4f} >= cap ${req_max_mm:.2f}"
                )
                break
            iid = str(item.get("id") or item.get("itemId") or f"req-{idx_i:02d}")
            txt = str(item.get("text") or "")
            prof_name = _item_profile_name(item)
            ctx = _request_profile_ctx(
                prof_name,
                ctx_cache,
                modes=modes,
                registry=shared_registry,
                with_build_tools=True,
            )
            hits = ctx["index"].search(txt, top_k=5)
            no_match = ctx["index"].is_no_match(hits, threshold=threshold)
            staged_by_slug: dict[str, dict] = {}

            def _gate_runner(candidate: Candidate) -> dict:
                contract = candidate.contract
                if contract is None or not candidate.test_feature_py or not candidate.feature_patch:
                    return {"passed": False, "failedGate": "missing_candidate_artifacts"}
                synth_res = candidate.synthesis
                bp = (
                    synth_res.blueprint
                    if synth_res is not None and synth_res.blueprint is not None
                    else TaskBlueprint(
                        contract=contract,
                        difficulty="medium",
                        tags=[contract.dimension, "request", prof_name],
                        feature_patch=candidate.feature_patch,
                        test_feature_py=candidate.test_feature_py,
                        fail_to_pass=list(candidate.fail_to_pass),
                    )
                )
                ambiguity_summary: dict | None = None
                amb_cost = 0.0
                amb_refine_cost = 0.0
                amb_prov = "gemini"
                amb_tel: dict = {}
                if getattr(contract, "instruction_style", "technical") == "business":
                    amb, refined_c, amb_cost, amb_refine_cost, amb_prov, _in, _out = _run_ambiguity_for_contract(
                        ctx["synthesizer"],
                        contract,
                        test_feature_py=candidate.test_feature_py,
                        fail_to_pass=list(candidate.fail_to_pass),
                        p2p_files=ctx["p2p_files"],
                        p2p_checksums=ctx["p2p_checksums"],
                        registry=shared_registry,
                        existing_contracts=[],
                        negative_feedback=[],
                        model_override=None,
                        effort_override=None,
                        sub_cap_bucket="request_demo",
                        telemetry_out=amb_tel,
                    )
                    ambiguity_summary = amb.to_summary()
                    if amb.refined:
                        contract = refined_c
                        candidate.contract = refined_c
                        bp = dc_replace(bp, contract=refined_c)

                stage_root = pathlib.Path(stack.enter_context(tempfile.TemporaryDirectory(prefix="forgebench-req-", dir="/tmp")))
                stage_task_dir, ev, gate_failures, docker_summary = _package_and_verify_gates(
                    stage_root,
                    packager=ctx["packager"],
                    verifier=ctx["verifier"],
                    blueprint=bp,
                    feature_patch=candidate.feature_patch,
                    test_feature_py=candidate.test_feature_py,
                    fail_to_pass=list(candidate.fail_to_pass),
                    novelty_score=float(synth_res.novelty_score if synth_res is not None else 0.9),
                    model_used=str(synth_res.model_used if synth_res is not None else "MiniMax-M3"),
                    p2p_files=ctx["p2p_files"],
                    p2p_checksums=ctx["p2p_checksums"],
                    integrity=ctx["integrity"],
                    run_docker=want_docker,
                )
                if ambiguity_summary is not None and not ambiguity_summary.get("passedGate", True):
                    gate_failures.append(
                        f"ambiguity={ambiguity_summary['passed']}/{ambiguity_summary['valid']} passed"
                    )
                staged_by_slug[contract.slug] = {
                    "stage_task_dir": stage_task_dir,
                    "validation": ev.model_dump(),
                    "docker": docker_summary,
                    "ambiguity": ambiguity_summary,
                    "gate_failures": gate_failures,
                }
                return {
                    "passed": len(gate_failures) == 0,
                    "failedGate": gate_failures[0] if gate_failures else None,
                    "harborLint": bool(ev.harborLintPassed),
                    "nopReward": ev.nopReward,
                    "oracleReward": ev.oracleReward,
                    "f2p": f"{ev.f2pPassed}/{ev.f2pTotal}",
                    "p2p": f"{ev.p2pPassed}/{ev.p2pTotal}",
                    "mutantsKilled": ev.mutantsKilled,
                    "noveltyScore": ev.noveltyScore,
                    "docker": docker_summary,
                    "ambiguity": ambiguity_summary,
                    "ambiguityCostUsd": amb_cost,
                    "ambiguityRefineCostUsd": amb_refine_cost,
                    "ambiguityProvider": amb_prov,
                    "ambiguityModel": str(amb_tel.get("solverModel") or ""),
                    "ambiguityTokens": {
                        "input": int(amb_tel.get("solverInputTokens") or 0),
                        "output": int(amb_tel.get("solverOutputTokens") or 0),
                        "cached": int(amb_tel.get("solverCachedTokens") or 0),
                    },
                    "ambiguityCachedTokens": int(amb_tel.get("solverCachedTokens") or 0),
                    "ambiguityRetries": int(amb_tel.get("solverRetries") or 0),
                }

            req_lessons = (
                ctx["mem_store"].query_lessons(
                    modules=[h["module"] for h in hits if isinstance(h, dict) and h.get("module")],
                    query_text=txt,
                    limit=10,
                )
                if args.live and "mem_store" in ctx
                else []
            )
            res_item = ctx["orch"].run_item(
                {
                    "itemId": iid,
                    "text": txt,
                    "profile": prof_name,
                    "model_override": req_model,
                    "p2p_files": ctx["p2p_files"],
                    "p2p_checksums": ctx["p2p_checksums"],
                },
                ledger=ledger,
                symbol_summary=ctx["sym_summary"],
                retrieval_results=hits,
                retrieval_no_match=no_match,
                memory_lessons=req_lessons,
                gate_runner=_gate_runner,
                sub_cap_bucket="request_demo",
                judge_override_chain=req_judge_chain,
            )
            journey_lines.append(res_item.journey_line)
            print(res_item.journey_line)

            cand = res_item.candidate
            contract = cand.contract if cand else None
            stashed = staged_by_slug.get(contract.slug, {}) if contract else {}
            accepted = (
                res_item.status == "accepted"
                and contract is not None
                and bool(stashed)
                and len(stashed.get("gate_failures") or []) == 0
            )
            if accepted and contract is not None:
                dest_dir = output_dir / contract.slug
                if dest_dir.exists():
                    shutil.rmtree(dest_dir)
                shutil.copytree(stashed["stage_task_dir"], dest_dir)
                print(f"    ACCEPTED -> {dest_dir}")

            item_cost = round(
                sum(float(ev.get("costUsd") or 0.0) for ev in (ledger.get("events") or []) if ev.get("itemId") == iid),
                6,
            )
            item_cached = sum(
                int(ev.get("cachedTokens") or (ev.get("tokens") or {}).get("cached") or 0)
                for ev in (ledger.get("events") or [])
                if ev.get("itemId") == iid
            )
            entries.append(
                {
                    "index": idx_i,
                    "itemId": iid,
                    "profile": prof_name,
                    "taskType": getattr(contract, "task_type", res_item.decision.reroute_type or "feature") if contract else "feature",
                    "instructionStyle": getattr(contract, "instruction_style", "business") if contract else "business",
                    "slug": contract.slug if contract else None,
                    "title": contract.title if contract else None,
                    "modelUsed": (
                        cand.synthesis.model_used
                        if (cand and cand.synthesis)
                        else (req_model or os.environ.get("MINIMAX_SYNTH_MODEL", "MiniMax-M3"))
                    ),
                    "accepted": accepted,
                    "status": res_item.status,
                    "policyRule": res_item.decision.rule,
                    "rejectionReason": None if accepted else res_item.decision.reason,
                    "validation": stashed.get("validation"),
                    "docker": stashed.get("docker"),
                    "ambiguity": stashed.get("ambiguity"),
                    "cachedTokens": item_cached,
                    "estimatedCostUsd": item_cost,
                }
            )
            if (cand and getattr(cand, "quota_exhausted", False)) or any(
                ev.get("itemId") == iid and is_minimax_quota_exhausted(ev.get("error"))
                for ev in (ledger.get("events") or [])
            ):
                print("==> Stopping request batch: MiniMax 429 Token Plan / usage limit reached.")
                break

    accepted_cnt = sum(1 for e in entries if e["accepted"])
    ledger["recordedAt"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    ledger["proposedCount"] = len(entries)
    ledger["acceptedCount"] = accepted_cnt
    ledger["cachedTokens"] = sum(int(e.get("cachedTokens", 0) or 0) for e in entries)
    ledger["sameModelAllRoles"] = same_model_all_roles()
    if req_model:
        ledger["modelUsed"] = req_model
    ledger["entries"] = entries
    ok_chain, chain_err = verify_ledger(ledger)
    if not ok_chain:
        print(f"WARNING: ledger hash-chain check failed: {chain_err}", file=sys.stderr)

    if args.ledger_out:
        out_p = pathlib.Path(args.ledger_out)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(json.dumps(ledger, indent=2) + "\n", encoding="utf-8")
        print(f"==> Wrote request ledger JSON to {out_p}")
    if args.report_out:
        rep_p = pathlib.Path(args.report_out)
        rep_p.parent.mkdir(parents=True, exist_ok=True)
        rep_p.write_text("\n".join(journey_lines) + "\n", encoding="utf-8")
        print(f"==> Wrote request report Markdown to {rep_p}")
    return 0 if accepted_cnt >= 1 or all(e["status"] == "escalated" for e in entries) else 1


def _cmd_resume(args: argparse.Namespace) -> int:
    ledger_path = pathlib.Path(args.ledger)
    review_path = pathlib.Path(args.review)
    ledger = json.loads(ledger_path.read_text(encoding="utf-8"))
    results = resume_from_review(
        ledger,
        review_path,
        reviewer=args.reviewer.strip() or None,
    )
    out_path = pathlib.Path(args.ledger_out) if args.ledger_out else ledger_path
    out_path.write_text(json.dumps(ledger, indent=2) + "\n", encoding="utf-8")
    for r in results:
        print(f"resume item={r['itemId']} requested={r['requestedDecision']} final={r['finalAction']} rule={r['policyRule']}")
    return 0


def _cmd_quarantine(args: argparse.Namespace) -> int:
    seed_path = pathlib.Path(args.seed)
    if not seed_path.is_file():
        print(f"ERROR: seed file not found: {seed_path}", file=sys.stderr)
        return 1
    data = json.loads(seed_path.read_text(encoding="utf-8"))
    found = False
    for t in data.get("tasks") or []:
        if t.get("slug") == args.slug or t.get("taskId") == args.slug:
            t["status"] = "quarantined"
            t["quarantineReason"] = args.reason
            t["quarantinedAt"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
            found = True
    if not found:
        print(f"ERROR: slug {args.slug!r} not found in {seed_path}", file=sys.stderr)
        return 1
    seed_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")

    if args.ledger:
        ledger_path = pathlib.Path(args.ledger)
        ledger = json.loads(ledger_path.read_text(encoding="utf-8"))
        append_event(
            ledger,
            {
                "itemId": args.slug,
                "agent": "human",
                "name": "quarantine task",
                "decision": "quarantined",
                "parsedOutput": {"slug": args.slug, "status": "quarantined", "reason": args.reason},
                "costUsd": 0.0,
            },
        )
        ledger_path.write_text(json.dumps(ledger, indent=2) + "\n", encoding="utf-8")
    print(f"Quarantined {args.slug!r}: {args.reason}")
    return 0


def main(argv: list[str] | None = None) -> int:
    _load_dotenv_if_present()
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "generate":
        return _cmd_generate(args)
    if args.command == "validate":
        return _cmd_validate(args)
    if args.command == "request":
        return _cmd_request(args)
    if args.command == "resume":
        return _cmd_resume(args)
    if args.command == "quarantine":
        return _cmd_quarantine(args)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
