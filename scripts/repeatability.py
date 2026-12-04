#!/usr/bin/env python3
"""Reliability and repeatability evidence for ForgeBench (W5).

Verifies two deterministic invariants across all Harbor task packages:
1. Grader repeatability: runs `harbor run -a nop` and `harbor run -a oracle`
   multiple trials per task in Docker and checks that every nop reward is 0.0,
   every oracle reward is 1.0, and reward variance is 0.0.
2. Packaging repeatability: runs non-live `generate --profile click --count 5`
   twice into separate temp directories, compares full directory-tree SHA-256
   hashes (including executable bits), and confirms parity with the committed
   curated `harbor_tasks/<slug>/` packages.

Usage: python3 scripts/repeatability.py [--trials 3] [--jobs 2] [--out seed/evidence/repeatability.json]
"""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import datetime as dt
import hashlib
import json
import math
import pathlib
import shutil
import subprocess
import sys
import tempfile
import time
import tomllib

ROOT = pathlib.Path(__file__).resolve().parents[1]
HARBOR_TASKS_DIR = ROOT / "harbor_tasks"
DEFAULT_OUT = ROOT / "seed" / "evidence" / "repeatability.json"
DEFAULT_SKIP_PARTS = {"__pycache__", ".pytest_cache", ".venv", "node_modules"}


def reward_variance(values: list[float | None]) -> float:
    """Population variance of numeric rewards; inf if empty or any None/non-finite."""
    if not values or any(v is None for v in values):
        return float("inf")
    nums = [float(v) for v in values if v is not None]
    if any(not math.isfinite(x) for x in nums):
        return float("inf")
    if all(x == nums[0] for x in nums):
        return 0.0
    mean = sum(nums) / len(nums)
    return sum((x - mean) ** 2 for x in nums) / len(nums)


def hash_directory_tree(
    root: pathlib.Path,
    skip_parts: set[str] | None = None,
) -> tuple[str, dict[str, str]]:
    """Hash every file's raw bytes and exec bit under `root` in sorted POSIX order."""
    skips = DEFAULT_SKIP_PARTS if skip_parts is None else skip_parts
    manifest: dict[str, str] = {}
    if not root.exists():
        return hashlib.sha256(b"").hexdigest(), manifest

    entries: list[tuple[str, pathlib.Path]] = []
    for item in root.rglob("*"):
        if not item.is_file():
            continue
        rel = item.relative_to(root)
        if any(part in skips for part in rel.parts) or item.name.endswith(".pyc"):
            continue
        entries.append((rel.as_posix(), item))

    entries.sort(key=lambda pair: pair[0])
    tree_hasher = hashlib.sha256()
    for rel_posix, item in entries:
        file_sha = hashlib.sha256(item.read_bytes()).hexdigest()
        exec_bit = "1" if (item.stat().st_mode & 0o111) else "0"
        sig = f"{exec_bit}:{file_sha}"
        manifest[rel_posix] = sig
        tree_hasher.update(f"{rel_posix}\0{sig}\n".encode("utf-8"))
    return tree_hasher.hexdigest(), manifest


def summarize_grader(task_rows: list[dict], trials: int) -> dict:
    """Aggregate Docker grader repeatability stats across tasks."""
    all_nop_zero = bool(task_rows) and all(
        len(r["nopRewards"]) == trials and all(v == 0.0 for v in r["nopRewards"])
        for r in task_rows
    )
    all_oracle_one = bool(task_rows) and all(
        len(r["oracleRewards"]) == trials and all(v == 1.0 for v in r["oracleRewards"])
        for r in task_rows
    )
    zero_var_tasks = sum(1 for r in task_rows if r.get("zeroVariance"))
    variances = [
        v
        for r in task_rows
        for v in (r.get("nopVariance"), r.get("oracleVariance"))
        if isinstance(v, (int, float))
    ]
    max_var = max(variances) if variances else float("inf")
    if math.isfinite(max_var):
        max_var = round(max_var, 8)
    return {
        "taskCount": len(task_rows),
        "trialsPerAgent": trials,
        "totalRuns": len(task_rows) * trials * 2,
        "allNopZero": all_nop_zero,
        "allOracleOne": all_oracle_one,
        "zeroVarianceTasks": zero_var_tasks,
        "maxVariance": max_var,
    }


def _repo_slug(repo_url: str) -> str:
    parts = repo_url.rstrip("/").removesuffix(".git").split("/")
    return f"{parts[-2]}/{parts[-1]}" if len(parts) >= 2 else repo_url


def _task_dirs(harbor_dir: pathlib.Path = HARBOR_TASKS_DIR) -> list[pathlib.Path]:
    return sorted(
        p for p in harbor_dir.iterdir()
        if p.is_dir() and not p.name.startswith(".") and (p / "task.toml").is_file()
    )


def _find_harbor_bin() -> str:
    found = shutil.which("harbor")
    if found:
        return found
    venv_bin = ROOT / ".venv" / "bin" / "harbor"
    if venv_bin.is_file():
        return str(venv_bin)
    raise RuntimeError("harbor binary not found on PATH or in .venv/bin/harbor")


def _run_harbor_trial(
    harbor_bin: str,
    task_dir: pathlib.Path,
    agent: str,
    trial_idx: int,
) -> float | None:
    """Execute one Docker `harbor run` trial and clean up its output directory immediately."""
    tmp_dir = pathlib.Path(
        tempfile.mkdtemp(prefix=f"fb-rep-{task_dir.name}-{agent}-{trial_idx}-")
    )
    try:
        proc = subprocess.run(
            [
                harbor_bin,
                "run",
                "-p",
                str(task_dir),
                "-a",
                agent,
                "-k",
                "1",
                "-o",
                str(tmp_dir),
                "-y",
            ],
            capture_output=True,
            text=True,
            timeout=600,
        )
        reward_file = next(tmp_dir.rglob("reward.txt"), None)
        if reward_file is None:
            if proc.returncode != 0:
                print(
                    f"[warn] {task_dir.name} -a {agent} trial {trial_idx + 1} rc={proc.returncode}: "
                    f"{(proc.stderr or proc.stdout)[-240:]}",
                    file=sys.stderr,
                    flush=True,
                )
            return None
        try:
            return float(reward_file.read_text(encoding="utf-8").strip())
        except ValueError:
            return None
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


def run_grader_repeatability(
    tasks: list[pathlib.Path],
    trials: int,
    jobs: int,
) -> tuple[dict, list[dict]]:
    harbor_bin = _find_harbor_bin()
    results: dict[tuple[str, str, int], float | None] = {}
    work_items = [
        (td, agent, idx)
        for td in tasks
        for agent in ("nop", "oracle")
        for idx in range(trials)
    ]

    if jobs <= 1:
        for td, agent, idx in work_items:
            val = _run_harbor_trial(harbor_bin, td, agent, idx)
            if val is None:
                val = _run_harbor_trial(harbor_bin, td, agent, idx)
            results[(td.name, agent, idx)] = val
            print(f"[grader] {td.name:<42} {agent:<6} #{idx + 1}/{trials} -> {val}", flush=True)
    else:
        failed_items: list[tuple[pathlib.Path, str, int]] = []
        with ThreadPoolExecutor(max_workers=jobs) as pool:
            fut_map = {
                pool.submit(_run_harbor_trial, harbor_bin, td, agent, idx): (td, agent, idx)
                for td, agent, idx in work_items
            }
            for fut in as_completed(fut_map):
                td, agent, idx = fut_map[fut]
                try:
                    val = fut.result()
                except Exception as exc:
                    print(f"[warn] {td.name} {agent} #{idx + 1} raised: {exc}", file=sys.stderr, flush=True)
                    val = None
                results[(td.name, agent, idx)] = val
                if val is None:
                    failed_items.append((td, agent, idx))
                else:
                    print(f"[grader] {td.name:<42} {agent:<6} #{idx + 1}/{trials} -> {val}", flush=True)

        # Retry any transient parallel failures sequentially.
        for td, agent, idx in failed_items:
            val = _run_harbor_trial(harbor_bin, td, agent, idx)
            results[(td.name, agent, idx)] = val
            print(f"[grader-retry] {td.name:<36} {agent:<6} #{idx + 1}/{trials} -> {val}", flush=True)

    task_rows: list[dict] = []
    for td in tasks:
        meta = tomllib.loads((td / "task.toml").read_text(encoding="utf-8")).get("metadata", {})
        repo = _repo_slug(str(meta.get("repo") or ""))
        nop_rewards = [results[(td.name, "nop", i)] for i in range(trials)]
        oracle_rewards = [results[(td.name, "oracle", i)] for i in range(trials)]
        nop_var = reward_variance(nop_rewards)
        oracle_var = reward_variance(oracle_rewards)
        zero_var = (
            len(nop_rewards) == trials
            and len(oracle_rewards) == trials
            and all(v == 0.0 for v in nop_rewards)
            and all(v == 1.0 for v in oracle_rewards)
            and nop_var == 0.0
            and oracle_var == 0.0
        )
        task_rows.append({
            "slug": td.name,
            "repo": repo,
            "nopRewards": nop_rewards,
            "oracleRewards": oracle_rewards,
            "nopVariance": nop_var if math.isfinite(nop_var) else None,
            "oracleVariance": oracle_var if math.isfinite(oracle_var) else None,
            "zeroVariance": zero_var,
        })

    return summarize_grader(task_rows, trials), task_rows


def run_packaging_repeatability() -> dict:
    cmd_template = [
        sys.executable, "-m", "backend.cli",
        "generate", "--profile", "click", "--count", "5", "--output-dir",
    ]
    with tempfile.TemporaryDirectory(prefix="forgebench-repeat-") as tmp_str:
        tmp = pathlib.Path(tmp_str)
        dir1 = tmp / "run1"
        dir2 = tmp / "run2"
        for out_dir in (dir1, dir2):
            proc = subprocess.run(
                [*cmd_template, str(out_dir)],
                cwd=ROOT,
                capture_output=True,
                text=True,
                timeout=600,
            )
            if proc.returncode != 0:
                raise RuntimeError(
                    f"non-live generate failed ({proc.returncode}): {proc.stderr or proc.stdout}"
                )

        run1_sha, run1_manifest = hash_directory_tree(dir1)
        run2_sha, _ = hash_directory_tree(dir2)
        pkg_dirs = sorted(
            p.name for p in dir1.iterdir()
            if p.is_dir() and (p / "task.toml").is_file()
        )
        pkg_rows = []
        all_match_committed = bool(pkg_dirs)
        for slug in pkg_dirs:
            h1, _ = hash_directory_tree(dir1 / slug)
            h2, _ = hash_directory_tree(dir2 / slug)
            committed_dir = HARBOR_TASKS_DIR / slug
            committed_sha = hash_directory_tree(committed_dir)[0] if committed_dir.is_dir() else None
            matches_committed = committed_sha == h1
            if not matches_committed:
                all_match_committed = False
            pkg_rows.append({
                "slug": slug,
                "run1Sha256": h1,
                "run2Sha256": h2,
                "committedSha256": committed_sha,
                "identical": h1 == h2,
                "matchesCommitted": matches_committed,
            })

    return {
        "command": "python -m backend.cli generate --profile click --count 5 --output-dir <dir>",
        "profile": "click",
        "packageCount": len(pkg_dirs),
        "fileCount": len(run1_manifest),
        "packages": pkg_rows,
        "run1Sha256": run1_sha,
        "run2Sha256": run2_sha,
        "treesIdentical": run1_sha == run2_sha,
        "matchesCommittedCurated": all_match_committed,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--trials", type=int, default=3, help="Docker trials per agent per task")
    parser.add_argument("--jobs", type=int, default=2, help="Concurrent Docker harbor runs")
    parser.add_argument("--out", type=pathlib.Path, default=DEFAULT_OUT)
    parser.add_argument(
        "--skip-docker",
        action="store_true",
        help="Skip Docker grader trials (packaging repeatability only; exits non-zero)",
    )
    parser.add_argument(
        "--only-missing",
        action="store_true",
        help="Reuse already-verified zero-variance tasks from --out and only run Docker trials for new tasks",
    )
    args = parser.parse_args()

    tasks = _task_dirs()
    if not tasks:
        print("no harbor_tasks/*/task.toml found", file=sys.stderr)
        return 1

    started = time.monotonic()
    prior_payload: dict = {}
    if args.only_missing and args.out.is_file():
        try:
            prior_payload = json.loads(args.out.read_text(encoding="utf-8"))
        except Exception:
            prior_payload = {}

    prior_pkg = prior_payload.get("packaging") or {}
    pkg_reused = False
    if (
        args.only_missing
        and prior_pkg.get("treesIdentical") is True
        and prior_pkg.get("matchesCommittedCurated") is True
        and prior_pkg.get("packages")
    ):
        cur_ok = True
        for row in prior_pkg["packages"]:
            slug = str(row.get("slug") or "")
            cdir = HARBOR_TASKS_DIR / slug
            if not cdir.is_dir() or hash_directory_tree(cdir)[0] != row.get("run1Sha256"):
                cur_ok = False
                break
        if cur_ok:
            packaging = prior_pkg
            pkg_reused = True
    if not pkg_reused:
        packaging = run_packaging_repeatability()
    print(
        f"[packaging] count={packaging['packageCount']} files={packaging['fileCount']} "
        f"identical={packaging['treesIdentical']} committed={packaging['matchesCommittedCurated']} "
        f"sha={packaging['run1Sha256'][:12]}" + (" (reused)" if pkg_reused else ""),
        flush=True,
    )

    if args.skip_docker:
        print("--skip-docker set; refusing to write incomplete repeatability.json", file=sys.stderr)
        return 1

    prior_by_slug: dict[str, dict] = {}
    if args.only_missing and prior_payload:
        for row in (prior_payload.get("grader") or {}).get("tasks") or []:
            slug = str(row.get("slug") or "")
            nop_r = row.get("nopRewards") or []
            ora_r = row.get("oracleRewards") or []
            if (
                slug
                and row.get("zeroVariance") is True
                and row.get("nopVariance") == 0.0
                and row.get("oracleVariance") == 0.0
                and len(nop_r) >= args.trials
                and len(ora_r) >= args.trials
                and all(v == 0.0 for v in nop_r[: args.trials])
                and all(v == 1.0 for v in ora_r[: args.trials])
            ):
                prior_by_slug[slug] = {
                    **row,
                    "nopRewards": nop_r[: args.trials],
                    "oracleRewards": ora_r[: args.trials],
                }

    missing_tasks = [t for t in tasks if t.name not in prior_by_slug]
    if missing_tasks:
        print(f"[grader] running Docker trials for {len(missing_tasks)} missing task(s) (reusing {len(prior_by_slug)}).", flush=True)
        _, new_rows = run_grader_repeatability(missing_tasks, trials=args.trials, jobs=args.jobs)
        new_by_slug = {r["slug"]: r for r in new_rows}
    else:
        print(f"[grader] all {len(tasks)} tasks already verified in {args.out}; reusing.", flush=True)
        new_by_slug = {}

    grader_tasks = [new_by_slug.get(t.name) or prior_by_slug[t.name] for t in tasks]
    grader_summary = summarize_grader(grader_tasks, args.trials)
    grader_ok = (
        grader_summary["allNopZero"]
        and grader_summary["allOracleOne"]
        and grader_summary["maxVariance"] == 0.0
    )
    packaging_ok = packaging["treesIdentical"] and packaging["matchesCommittedCurated"]

    if not grader_ok or not packaging_ok:
        print(
            f"repeatability check failed (grader_ok={grader_ok}, packaging_ok={packaging_ok}); "
            "not writing output",
            file=sys.stderr,
        )
        print(json.dumps({"grader": grader_summary, "packaging": packaging}, indent=2), file=sys.stderr)
        return 1

    payload = {
        "generatedBy": "scripts/repeatability.py",
        "recordedAt": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat(),
        "durationSec": round(time.monotonic() - started, 1),
        "summary": {
            "taskCount": grader_summary["taskCount"],
            "trialsPerAgent": args.trials,
            "graderZeroVariance": grader_ok,
            "packagingIdentical": packaging["treesIdentical"],
            "matchesCommittedCurated": packaging["matchesCommittedCurated"],
        },
        "grader": {
            "summary": grader_summary,
            "tasks": grader_tasks,
        },
        "packaging": packaging,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(payload["summary"], indent=2))
    print(f"Wrote {args.out.relative_to(ROOT) if args.out.is_relative_to(ROOT) else args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
