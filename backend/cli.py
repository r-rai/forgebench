"""ForgeBench CLI for Harbor 0.25.0 coding task generation, validation, and seed export."""

from __future__ import annotations

import argparse
import json
import os
import pathlib
import sys
from datetime import datetime, timezone

from backend.app.schemas import TaskPackageDetail
from backend.factory.blueprints import BLUEPRINTS
from backend.factory.cartographer import BASE_COMMIT, DIMENSIONS, ClickCartographer
from backend.factory.packager import HarborPackager, build_integrity_manifest
from backend.factory.synthesizer import BlindDualHeadSynthesizer, NoRecordedEvalError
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


def _cmd_generate(args: argparse.Namespace) -> int:
    output_dir = pathlib.Path(args.output_dir).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)

    cartographer = ClickCartographer()
    verifier = WorktreeVerifier()
    synthesizer = BlindDualHeadSynthesizer(cartographer=cartographer, verifier=verifier)
    packager = HarborPackager()

    print("==> [1/4] Scanning pallets/click@8.5.1 AST & filtering 3x baseline P2P tests...")
    codebase = cartographer.scan_codebase()
    print(f"    Parsed {len(codebase)} click modules at {BASE_COMMIT[:12]}.")
    p2p_files, p2p_checksums, p2p_count = verifier.filter_stable_p2p_3x(runs=3)
    print(f"    3x stable P2P: {len(p2p_files)} files ({p2p_count} test cases), SHA-256 locked.")
    integrity = build_integrity_manifest(verifier.repo_path, BASE_COMMIT, p2p_count)

    selected_dims = list(DIMENSIONS[: args.count])
    peers: list[dict] = []
    failures = 0

    for idx, dim in enumerate(selected_dims, 1):
        print(f"==> [{idx}/{len(selected_dims)}] Synthesizing dimension '{dim}'...")
        synth = synthesizer.synthesize(dim, demo_mode=not args.live, peer_tasks=peers)
        bp = synth.blueprint
        up = synth.upstream_check
        print(
            f"    Contract: {bp.contract.slug} | upstream({up.checkedRef})={'PASS' if up.passed else 'FAIL'} "
            f"| novelty={synth.novelty_score} | fallback={synth.fallback_used}"
        )
        if not up.passed:
            print(f"    ERROR: Upstream collision: {up.collidingSymbols}", file=sys.stderr)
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
        if not ok:
            failures += 1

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
            try:
                eval_res = synthesizer.run_candidate_eval(
                    detail,
                    candidate_model=os.environ.get("MINIMAX_MODEL", "MiniMax-M3.1-Flash"),
                    demo_mode=False,
                    p2p_files=p2p_files,
                    p2p_checksums=p2p_checksums,
                )
            except NoRecordedEvalError as exc:
                eval_res = None
                print(f"    MiniMax Eval [{task_dir.name}]: UNAVAILABLE ({exc})", file=sys.stderr)
            if eval_res is not None and not eval_res.fallbackUsed:
                recorded_eval = {
                    "minimaxReward": eval_res.reward,
                    "candidatePatch": eval_res.patchDiff,
                    "evalFallbackUsed": False,
                    "evalModel": eval_res.modelUsed,
                    "evalF2pPassed": eval_res.f2pPassed,
                    "evalLatencyMs": eval_res.latencyMs,
                    "evalRecordedAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                }
                print(
                    f"    MiniMax Eval [{task_dir.name}]: reward={eval_res.reward} "
                    f"({eval_res.f2pPassed}/{eval_res.f2pTotal}) | model={eval_res.modelUsed} "
                    f"| {eval_res.latencyMs}ms"
                )
            elif eval_res is not None:
                print(
                    f"    MiniMax Eval [{task_dir.name}]: live call failed; "
                    f"{'kept prior recorded run' if recorded_eval else 'no score recorded'}",
                    file=sys.stderr,
                )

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
        "--output-dir", default="harbor_tasks", help="Target directory for Harbor packages"
    )
    gen.add_argument(
        "--live",
        action="store_true",
        help="Attempt live MiniMax-M3 Blind Dual-Head synthesis (falls back if offline/timeout)",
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
