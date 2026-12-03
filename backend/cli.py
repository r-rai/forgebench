"""ForgeBench CLI for Harbor 0.25.0 coding task generation, validation, and seed export."""

from __future__ import annotations

import argparse
import json
import os
import pathlib
import shutil
import sys
import tempfile
import tomllib
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from typing import Sequence

from backend.app.schemas import TaskPackageDetail
from backend.factory.blueprints import BLUEPRINTS
from backend.factory.cartographer import BASE_COMMIT, DIMENSIONS, RepoCartographer
from backend.factory.governance.guards import check_input
from backend.factory.governance.ledger import append_event, verify_ledger
from backend.factory.governance.modes import load_modes
from backend.factory.memory import RepoMemoryStore
from backend.factory.orchestrator import Orchestrator, format_journey_line, resume_from_review, simulate_ledger
from backend.factory.packager import HarborPackager, build_integrity_manifest
from backend.factory.profile import RepoProfile, available_profiles, load_profile, profile_for_repo_url
from backend.factory.providers import ProviderRegistry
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
    per_in = os.environ.get("MINIMAX_PRICE_INPUT_PER_MTOK", "0.15")
    per_out = os.environ.get("MINIMAX_PRICE_OUTPUT_PER_MTOK", "0.60")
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
    lines += [
        "",
        f"Cost is an estimate at MiniMax list price ${per_in} / 1M input and ${per_out} / 1M output "
        "tokens (reasoning tokens bill as output); set `MINIMAX_PRICE_INPUT_PER_MTOK` / "
        "`MINIMAX_PRICE_OUTPUT_PER_MTOK` to re-price. Failed calls still count toward cost. "
        "Mean reward counts a failed call as `0.0`.",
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
        f"Model: `{model}` (`reasoning_effort={effort}`) | Total est. cost: `${cost:.4f}`",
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
    proposal_dims = [slot[2] for slot in proposal_slots]

    model_override = getattr(args, "model", "") or None
    effort_override = getattr(args, "reasoning_effort", "") or None
    curated_slugs = {bp.contract.slug for bp in BLUEPRINTS.values()} if profile.name == "click" else set()

    existing_contracts = [BLUEPRINTS[d].contract for d in DIMENSIONS] if profile.name == "click" else []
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
                or td.name in curated_slugs
                or not _task_matches_profile(td, profile)
            ):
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
    for idx, dim in enumerate(proposal_dims, 1):
        print(f"==> [{idx}/{propose_count}] Head 0 proposing novel '{dim}' contract...")
        prop = synthesizer.propose_contract(
            dim,
            existing_contracts=existing_contracts,
            model_override=model_override,
            reasoning_effort=effort_override,
            negative_feedback=negative_feedback,
        )
        if not prop.passed or prop.contract is None:
            print(
                f"    Head 0 REJECTED: {prop.rejection_reason} "
                f"(tok={prop.prompt_tokens:,}/{prop.completion_tokens:,}, cost=${prop.cost_usd:.4f})"
            )
            entries.append(
                {
                    "index": idx,
                    "dimension": dim,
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
                    "estimatedCostUsd": prop.cost_usd,
                    "latencyMs": prop.latency_ms,
                }
            )
            continue

        contract = prop.contract
        existing_contracts.append(contract)
        print(
            f"    Head 0 PASS: {contract.slug} ({contract.title}) | "
            f"modules={contract.target_modules} | symbols={contract.proposed_symbols} "
            f"(tok={prop.prompt_tokens:,}/{prop.completion_tokens:,}, cost=${prop.cost_usd:.4f})"
        )

        if contract.slug in curated_slugs:
            reason = f"Proposed slug {contract.slug!r} collides with curated blueprint."
            print(f"    REJECTED: {reason}")
            entries.append(
                {
                    "index": idx,
                    "dimension": dim,
                    "taskType": getattr(contract, "task_type", "feature"),
                    "instructionStyle": getattr(contract, "instruction_style", "technical"),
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

        tot_in = prop.prompt_tokens + synth.total_prompt_tokens
        tot_out = prop.completion_tokens + synth.total_completion_tokens
        tot_reason = prop.reasoning_tokens + synth.total_reasoning_tokens
        tot_cost = round(prop.cost_usd + synth.estimated_cost_usd, 6)
        tot_lat = prop.latency_ms + synth.latency_ms

        if synth.fallback_used or not synth.accepted:
            reason = synth.rejection_reason or synth.note
            negative_feedback.append(
                {"slug": contract.slug, "reason": reason, "source": "run_rejection"}
            )
            print(f"    REJECTED (dual-head): {reason}")
            entries.append(
                {
                    "index": idx,
                    "dimension": dim,
                    "taskType": getattr(contract, "task_type", "feature"),
                    "instructionStyle": getattr(contract, "instruction_style", "technical"),
                    "profile": profile.name,
                    "slug": contract.slug,
                    "title": contract.title,
                    "proposedSymbols": contract.proposed_symbols,
                    "targetModules": contract.target_modules,
                    "modelUsed": synth.model_used,
                    "contractGatePassed": True,
                    "proposalAttempts": prop.attempts,
                    "headAApplied": synth.head_a_applied,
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
            )
            continue

        with tempfile.TemporaryDirectory(prefix="forgebench-stage-", dir="/tmp") as tmp_dir:
            stage_root = pathlib.Path(tmp_dir)
            stage_task_dir = packager.write_package(
                output_dir=stage_root,
                blueprint=synth.blueprint,
                feature_patch=synth.feature_patch,
                test_feature_py=synth.test_feature_py,
                fail_to_pass=synth.fail_to_pass,
                p2p_files=p2p_files,
                p2p_checksums=p2p_checksums,
                integrity=integrity,
                extra_tags=["generated"],
                extra_metadata={
                    "task_id": contract.task_id,
                    "proposed_symbols": contract.proposed_symbols,
                    "model_used": synth.model_used,
                },
            )
            lint_ok, lint_out = packager.run_harbor_lint(stage_task_dir)
            ev, _, _ = verifier.verify_task_package(
                feature_patch=synth.feature_patch,
                test_feature_py=synth.test_feature_py,
                fail_to_pass_nodes=synth.fail_to_pass,
                novelty_score=synth.novelty_score,
                harbor_lint_passed=lint_ok,
                p2p_files=p2p_files,
                p2p_checksums=p2p_checksums,
                expected_p2p_passed=integrity.get("p2p_expected_passed"),
            )

            spec = get_task_type_spec(getattr(contract, "task_type", "feature"))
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
            if ev.noveltyScore < 0.55:
                gate_failures.append(f"noveltyScore={ev.noveltyScore} < 0.55")

            docker_summary: dict | None = None
            if not gate_failures and getattr(args, "harbor", False):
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

            accepted_task = len(gate_failures) == 0
            if accepted_task:
                dest_dir = output_dir / contract.slug
                if dest_dir.exists():
                    shutil.rmtree(dest_dir)
                shutil.copytree(stage_task_dir, dest_dir)
                peers.append(
                    {
                        "featurePatch": synth.feature_patch,
                        "targetModules": contract.target_modules,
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
                    {"slug": contract.slug, "reason": reason_str, "source": "seal_gate"}
                )
                print(f"    REJECTED (seal gate): {reason_str}")

            entries.append(
                {
                    "index": idx,
                    "dimension": dim,
                    "taskType": getattr(contract, "task_type", "feature"),
                    "instructionStyle": getattr(contract, "instruction_style", "technical"),
                    "profile": profile.name,
                    "slug": contract.slug,
                    "title": contract.title,
                    "proposedSymbols": contract.proposed_symbols,
                    "targetModules": contract.target_modules,
                    "modelUsed": synth.model_used,
                    "contractGatePassed": True,
                    "proposalAttempts": prop.attempts,
                    "headAApplied": synth.head_a_applied,
                    "headBValid": synth.head_b_valid,
                    "rounds": synth.live_rounds,
                    "validation": ev.model_dump(),
                    "docker": docker_summary,
                    "accepted": accepted_task,
                    "rejectionReason": None if accepted_task else "; ".join(gate_failures),
                    "promptTokens": tot_in,
                    "completionTokens": tot_out,
                    "reasoningTokens": tot_reason,
                    "estimatedCostUsd": tot_cost,
                    "latencyMs": tot_lat,
                }
            )

    accepted_cnt = sum(1 for e in entries if e["accepted"])
    total_cost = round(sum(e["estimatedCostUsd"] for e in entries), 6)
    effort_used = effort_override or os.environ.get("MINIMAX_SYNTH_REASONING_EFFORT", "medium")
    model_used = model_override or os.environ.get("MINIMAX_SYNTH_MODEL", "MiniMax-M3")
    payload = {
        "recordedAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "mode": "propose",
        "profile": profile.name,
        "repo": profile.repo_slug,
        "baseCommit": profile.base_commit,
        "releaseTag": profile.release_tag,
        "defaultBranch": profile.default_branch,
        "p2pExpectedPassed": integrity.get("p2p_expected_passed"),
        "modelUsed": model_used,
        "reasoningEffort": effort_used,
        "proposedCount": propose_count,
        "acceptedCount": accepted_cnt,
        "totalCostUsd": total_cost,
        "entries": entries,
    }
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

    report_out = getattr(args, "report_out", "").strip()
    if report_out:
        report_path = pathlib.Path(report_out).resolve()
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(_render_factory_run_report(payload), encoding="utf-8")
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
    req.add_argument("--route-only", action="store_true", help="Run Router + retrieval + probe only (no specialists)")
    req.add_argument("--simulate", action="store_true", help="Offline replay of --ledger without API keys or Docker")
    req.add_argument("--ledger", default="", help="With --simulate: path to recorded v2 ledger JSON")
    req.add_argument("--live", action="store_true", help="Execute live Orchestrator pipeline")
    req.add_argument("--harbor", action="store_true", help="Seal accepted tasks with Docker harbor run")
    req.add_argument("--ledger-out", default="", help="Write v2 hash-chained ledger or router calibration JSON")
    req.add_argument("--report-out", default="", help="Write Markdown journey summary report")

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

    profile = load_profile(getattr(args, "profile", "click"))
    modes = load_modes()
    orch = Orchestrator(profile=profile, modes=modes)
    ledger = orch.create_ledger(mode="route_only" if args.route_only else "orchestrated")

    items: list[dict] = []
    if args.text:
        items.append({"itemId": "req-cli-1", "text": args.text, "profile": profile.name})
    elif args.file:
        raw_items = json.loads(pathlib.Path(args.file).read_text(encoding="utf-8"))
        items = list(raw_items) if isinstance(raw_items, list) else list(raw_items.get("requests") or [])
    else:
        print("ERROR: request requires --text, --file, or --simulate --ledger", file=sys.stderr)
        return 1

    if args.route_only:
        index = RetrievalIndex.build_from_profile(profile)
        threshold = float((modes.get("retrieval") or {}).get("outOfScopeThreshold", 0.35))
        cart = RepoCartographer(profile=profile)
        codebase = cart.scan_codebase()
        sym_summary = "\n".join(
            f"{m}: classes={s.classes[:5]} funcs={s.functions[:8]}"
            for m, s in sorted(codebase.items())
        )
        route_results: list[dict] = []
        for idx_i, item in enumerate(items, 1):
            iid = str(item.get("id") or item.get("itemId") or f"req-{idx_i:02d}")
            txt = str(item.get("text") or "")
            g4 = check_input(txt, source="request", modes=modes)
            if not g4.allowed:
                route_results.append({"id": iid, "predicted": "escalate", "reason": g4.reason})
                continue
            hits = index.search(g4.sanitized_text, top_k=5)
            no_match = index.is_no_match(hits, threshold=threshold)
            r_res = orch.router.route(
                g4.sanitized_text,
                symbol_summary=sym_summary,
                retrieval_results=hits,
            )
            pred = r_res.output.ranked[0].type if r_res.output else "escalate"
            route_results.append(
                {
                    "id": iid,
                    "expected": item.get("expected"),
                    "predicted": pred,
                    "retrievalTop5": hits,
                    "retrievalNoMatch": no_match,
                    "hops": r_res.hops,
                }
            )
            append_event(
                ledger,
                {
                    "itemId": iid,
                    "agent": "router",
                    "round": 0,
                    "parsedOutput": r_res.output.model_dump() if r_res.output else {"valid": False},
                    "costUsd": r_res.cost_usd,
                },
            )
        if args.ledger_out:
            out_p = pathlib.Path(args.ledger_out)
            out_p.parent.mkdir(parents=True, exist_ok=True)
            out_p.write_text(json.dumps({"ledger": ledger, "results": route_results}, indent=2) + "\n", encoding="utf-8")
        print(f"==> Route-only completed for {len(route_results)} request(s)")
        return 0

    if not args.live:
        print("ERROR: live execution requires --live (or use --simulate --ledger / --route-only)", file=sys.stderr)
        return 1

    index = RetrievalIndex.build_from_profile(profile)
    threshold = float((modes.get("retrieval") or {}).get("outOfScopeThreshold", 0.35))
    cart = RepoCartographer(profile=profile)
    codebase = cart.scan_codebase()
    sym_summary = "\n".join(
        f"{m}: classes={s.classes[:5]} funcs={s.functions[:8]}"
        for m, s in sorted(codebase.items())
    )
    mem_store = RepoMemoryStore(profile.name)
    lessons = mem_store.query_lessons(limit=10)

    journey_lines: list[str] = []
    for idx_i, item in enumerate(items, 1):
        iid = str(item.get("id") or item.get("itemId") or f"req-{idx_i:02d}")
        txt = str(item.get("text") or "")
        hits = index.search(txt, top_k=5)
        no_match = index.is_no_match(hits, threshold=threshold)
        res_item = orch.run_item(
            {"itemId": iid, "text": txt, "profile": profile.name},
            ledger=ledger,
            symbol_summary=sym_summary,
            retrieval_results=hits,
            retrieval_no_match=no_match,
            memory_lessons=lessons,
        )
        journey_lines.append(res_item.journey_line)
        print(res_item.journey_line)

    if args.ledger_out:
        out_p = pathlib.Path(args.ledger_out)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(json.dumps(ledger, indent=2) + "\n", encoding="utf-8")
    if args.report_out:
        rep_p = pathlib.Path(args.report_out)
        rep_p.parent.mkdir(parents=True, exist_ok=True)
        rep_p.write_text("\n".join(journey_lines) + "\n", encoding="utf-8")
    return 0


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
