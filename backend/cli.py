"""ForgeBench CLI for Harbor 0.25.0 coding task generation, validation, and seed export."""

from __future__ import annotations

import argparse
import json
import os
import pathlib
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

from backend.app.schemas import TaskPackageDetail
from backend.factory.blueprints import BLUEPRINTS
from backend.factory.cartographer import BASE_COMMIT, DIMENSIONS, ClickCartographer
from backend.factory.packager import HarborPackager, build_integrity_manifest
from backend.factory.synthesizer import (
    REASONING_EFFORTS,
    BlindDualHeadSynthesizer,
    NoRecordedEvalError,
    _cli_synth_timeout_seconds,
    _eval_reasoning_effort,
)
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


def _render_eval_report(records: list[dict]) -> str:
    """Markdown task x reasoning-effort matrix with tokens and estimated cost."""
    matrices = {r["slug"]: r.get("evalMatrix") or [] for r in records}
    efforts = [e for e in REASONING_EFFORTS if any(row["reasoningEffort"] == e for m in matrices.values() for row in m)]
    model = next((r.get("evalModel") for r in records if r.get("evalModel")), "MiniMax-M3.1-Flash")
    model = model.split(" (reasoning:")[0]
    recorded = next((r.get("evalRecordedAt") for r in records if r.get("evalRecordedAt")), "")
    per_in = os.environ.get("MINIMAX_PRICE_INPUT_PER_MTOK", "0.15")
    per_out = os.environ.get("MINIMAX_PRICE_OUTPUT_PER_MTOK", "0.60")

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
        "on the 5 verified `pallets/click@cf19179` Harbor tasks. Reward = `0.0` if any of the 2434 "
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
        "Method note: the candidate sees the full line-numbered source of every target module and "
        "a prompt with format-only patch rules (standard unified diff, numeric hunk headers, no "
        "apply_patch syntax), identical for every level. Two harness revisions were made, each "
        "once, before this run. (1) Format rules were added after run 1 scored 0/20, mostly because "
        "replies mixed `git diff` with apply_patch syntax that `git apply` cannot parse. (2) Full "
        "files replaced 9,000-char excerpts after run 2 (`low` only): patches then parsed but "
        "failed on context mismatch, because the model saw only ~70-220 lines per file. The "
        "model's patches are never edited; only `*** Begin/End Patch` envelope lines are stripped.",
        "",
    ]
    return "\n".join(lines)


def _parse_dimensions(raw: str, count: int) -> list:
    if not (raw or "").strip():
        return list(DIMENSIONS[:count])
    selected = []
    for part in raw.split(","):
        dim = part.strip()
        if not dim:
            continue
        if dim not in DIMENSIONS:
            raise SystemExit(
                f"--dimensions: unknown dimension {dim!r} (choose from {', '.join(DIMENSIONS)})"
            )
        if dim not in selected:
            selected.append(dim)
    return selected


def _cmd_generate(args: argparse.Namespace) -> int:
    output_dir = pathlib.Path(args.output_dir).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)

    cartographer = ClickCartographer()
    verifier = WorktreeVerifier()
    timeout_sec = (
        args.timeout_sec
        if args.live and args.timeout_sec is not None
        else (_cli_synth_timeout_seconds() if args.live else None)
    )
    synthesizer = BlindDualHeadSynthesizer(
        cartographer=cartographer,
        verifier=verifier,
        timeout_seconds=timeout_sec,
    )
    packager = HarborPackager()

    print("==> [1/4] Scanning pallets/click@8.5.1 AST & filtering 3x baseline P2P tests...")
    codebase = cartographer.scan_codebase()
    print(f"    Parsed {len(codebase)} click modules at {BASE_COMMIT[:12]}.")
    p2p_files, p2p_checksums, p2p_count = verifier.filter_stable_p2p_3x(runs=3)
    print(f"    3x stable P2P: {len(p2p_files)} files ({p2p_count} test cases), SHA-256 locked.")
    integrity = build_integrity_manifest(verifier.repo_path, BASE_COMMIT, p2p_count)

    selected_dims = _parse_dimensions(getattr(args, "dimensions", ""), args.count)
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

    cartographer = ClickCartographer()
    verifier = WorktreeVerifier()
    synthesizer = BlindDualHeadSynthesizer(cartographer=cartographer, verifier=verifier)
    packager = HarborPackager()

    # Order discovered task directories deterministically by dimension
    dim_order = {d: i for i, d in enumerate(DIMENSIONS)}
    task_dirs = [
        d for d in sorted(tasks_dir.iterdir()) if d.is_dir() and (d / "task.toml").is_file()
    ]
    task_dirs.sort(
        key=lambda d: dim_order.get(packager.infer_dimension_from_task_toml(d) or "testing", 99)
    )

    if not task_dirs:
        print(f"ERROR: no Harbor tasks found in {tasks_dir}", file=sys.stderr)
        return 1

    print(f"==> Validating {len(task_dirs)} Harbor task package(s) in {tasks_dir}...")
    stable_files, stable_checksums, _ = verifier.filter_stable_p2p_3x(runs=3)

    exported_records: list[dict] = []
    failures = 0

    # Pairwise novelty compares each task against ALL other tasks in the suite (not only
    # earlier ones), so no task gets a peerless, uncomparable score.
    all_peers: dict[str, dict] = {}
    for d in task_dirs:
        peer_dim = packager.infer_dimension_from_task_toml(d)
        patch_file = d / "solution" / "feature.patch"
        if peer_dim in BLUEPRINTS and patch_file.is_file():
            all_peers[d.name] = {
                "featurePatch": patch_file.read_text(encoding="utf-8"),
                "targetModules": BLUEPRINTS[peer_dim].contract.target_modules,
                "dimension": peer_dim,
            }

    existing_seed: dict[str, dict] = {}
    if args.export_seed and pathlib.Path(args.export_seed).is_file():
        try:
            prior = json.loads(pathlib.Path(args.export_seed).read_text(encoding="utf-8"))
            existing_seed = {t.get("slug"): t for t in prior.get("tasks", [])}
        except (OSError, ValueError):
            existing_seed = {}

    for task_dir in task_dirs:
        dim = packager.infer_dimension_from_task_toml(task_dir)
        if dim is None or dim not in BLUEPRINTS:
            print(f"ERROR: could not infer dimension for {task_dir}", file=sys.stderr)
            failures += 1
            continue
        bp = BLUEPRINTS[dim]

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

        if not (4 <= len(f2p_nodes) <= 8):
            print(
                f"ERROR: {task_dir.name} has {len(f2p_nodes)} F2P tests (expected 4-8)",
                file=sys.stderr,
            )
            failures += 1
            continue

        upstream = cartographer.check_upstream_non_existence(
            bp.contract.target_modules, bp.contract.proposed_symbols, ref="main"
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
            and ev.mutantsKilled >= 3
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
            primary = _eval_reasoning_effort()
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
                    "evalMatrix": [r for r, _ in rows],
                }
            elif recorded_eval:
                print(f"    MiniMax Eval [{task_dir.name}]: kept prior recorded run", file=sys.stderr)

        # Only a REAL recorded MiniMax run is ever published; otherwise minimaxReward is null.
        record["minimaxReward"] = None
        record.update(recorded_eval)
        exported_records.append(record)

    if args.export_seed:
        seed_out = pathlib.Path(args.export_seed).resolve()
        seed_out.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "repo": "pallets/click",
            "baseCommit": BASE_COMMIT,
            "releaseTag": "8.5.1",
            "tasks": exported_records,
        }
        seed_out.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        print(f"==> Exported {len(exported_records)} verified task(s) to {seed_out}")

    if args.eval_report:
        report = pathlib.Path(args.eval_report).resolve()
        report.parent.mkdir(parents=True, exist_ok=True)
        report.write_text(_render_eval_report(exported_records), encoding="utf-8")
        print(f"==> Wrote MiniMax reasoning-effort matrix to {report}")

    return 1 if failures else 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m backend.cli",
        description="ForgeBench Coding Task Factory CLI (Harbor 0.25.0 + pallets/click@8.5.1)",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    gen = sub.add_parser("generate", help="Generate Harbor 0.25.0 task packages")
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

    val = sub.add_parser("validate", help="Validate Harbor 0.25.0 task packages")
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
    return parser


def main(argv: list[str] | None = None) -> int:
    _load_dotenv_if_present()
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "generate":
        return _cmd_generate(args)
    if args.command == "validate":
        return _cmd_validate(args)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
