#!/usr/bin/env python3
"""Behavioral orthogonality matrix (add-on #1).

Runs every task's fail-to-pass (F2P) tests against every other task's oracle
`solution/feature.patch` (N x N), plus a control column with no patch at the base
commit. If tasks are behaviorally distinct, only the diagonal passes.

- Tasks come from the filesystem: every `harbor_tasks/<slug>/` that has a `task.toml`,
  so generated tasks added later are covered by a re-run.
- Each cell reuses `WorktreeVerifier.evaluate_patch_in_worktree` (isolated git worktree
  of the base commit, each F2P node run on its own). The pass-to-pass suite is skipped
  (`run_p2p=False`): the claim here is about F2P cross-passes only.
- The diagonal must fully pass; otherwise the harness is broken and the script exits 1
  without writing a misleading grid.

Usage: python3 scripts/orthogonality.py [--out seed/evidence/orthogonality.json]
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import pathlib
import sys
import time
import tomllib

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

HARBOR_TASKS_DIR = ROOT / "harbor_tasks"
DEFAULT_OUT = ROOT / "seed" / "evidence" / "orthogonality.json"


def task_dirs(harbor_dir: pathlib.Path = HARBOR_TASKS_DIR) -> list[pathlib.Path]:
    return sorted(
        p for p in harbor_dir.iterdir()
        if p.is_dir() and not p.name.startswith(".") and (p / "task.toml").is_file()
    )


def load_task(task_dir: pathlib.Path) -> dict:
    tests = task_dir / "tests"
    meta = tomllib.loads((task_dir / "task.toml").read_text(encoding="utf-8")).get("metadata", {})
    base_patch_file = task_dir / "environment" / "base.patch"
    fb_struct_file = tests / "fb_structure.py"
    return {
        "slug": task_dir.name,
        "repoUrl": str(meta.get("repo") or ""),
        "baseCommit": str(meta.get("base_commit") or ""),
        "taskType": str(meta.get("task_type") or "feature"),
        "basePatch": base_patch_file.read_text(encoding="utf-8") if base_patch_file.is_file() else None,
        "patch": (task_dir / "solution" / "feature.patch").read_text(encoding="utf-8"),
        "testFeaturePy": (tests / "test_feature.py").read_text(encoding="utf-8"),
        "failToPass": json.loads((tests / "fail_to_pass.json").read_text(encoding="utf-8")),
        "p2pChecksums": json.loads((tests / "p2p_checksums.json").read_text(encoding="utf-8")),
        "extraTestFiles": (
            {"fb_structure.py": fb_struct_file.read_text(encoding="utf-8")}
            if fb_struct_file.is_file()
            else None
        ),
    }


def _evaluate(verifier, patch: str | None, tests_task: dict, attempts: int = 3):
    """One cell. Retries because `.cache/click` worktree add/prune may race other agents."""
    last_exc: Exception | None = None
    for attempt in range(attempts):
        try:
            return verifier.evaluate_patch_in_worktree(
                feature_patch=patch,
                test_feature_py=tests_task["testFeaturePy"],
                fail_to_pass_nodes=tests_task["failToPass"],
                p2p_files=[],
                p2p_checksums=tests_task["p2pChecksums"],
                run_p2p=False,
                base_patch=tests_task.get("basePatch"),
                extra_test_files=tests_task.get("extraTestFiles"),
            )
        except RuntimeError as exc:  # git worktree add failed (lock contention)
            last_exc = exc
            time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"cell failed after {attempts} attempts: {last_exc}")


def summarize(slugs: list[str], cells: list[dict]) -> dict:
    diag = [c for c in cells if c["patchOf"] == c["testsOf"]]
    off = [c for c in cells if c["patchOf"] is not None and c["patchOf"] != c["testsOf"]]
    control = [c for c in cells if c["patchOf"] is None]
    off_passed = sum(c["f2pPassed"] for c in off)
    off_total = sum(c["f2pTotal"] for c in off)
    return {
        "taskCount": len(slugs),
        "diagonalFullPass": sum(1 for c in diag if c["f2pPassed"] == c["f2pTotal"] and c["f2pTotal"] > 0),
        "diagonalCells": len(diag),
        "offDiagonalCells": len(off),
        "offDiagonalCellsWithAnyPass": sum(1 for c in off if c["f2pPassed"] > 0),
        "offDiagonalTestsPassed": off_passed,
        "offDiagonalTestsTotal": off_total,
        "offDiagonalF2pPassRate": round(off_passed / off_total, 4) if off_total else 0.0,
        "controlTestsPassed": sum(c["f2pPassed"] for c in control),
        "controlTestsTotal": sum(c["f2pTotal"] for c in control),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=pathlib.Path, default=DEFAULT_OUT)
    parser.add_argument(
        "--only-missing",
        action="store_true",
        help="Reuse already-recorded cells from --out and evaluate only cells involving new tasks",
    )
    args = parser.parse_args()

    from backend.factory.profile import load_profile, profile_for_repo_url  # read-only reuse
    from backend.factory.verifier import WorktreeVerifier  # read-only reuse

    tasks = [load_task(d) for d in task_dirs()]
    if not tasks:
        print("no harbor_tasks/*/task.toml found", file=sys.stderr)
        return 1
    slugs = [t["slug"] for t in tasks]

    prior_cells: dict[tuple[str, str | None], dict] = {}
    prior_slugs: set[str] = set()
    if args.only_missing and args.out.is_file():
        try:
            prior = json.loads(args.out.read_text(encoding="utf-8"))
            prior_slugs = set(prior.get("tasks") or [])
            for c in prior.get("cells") or []:
                prior_cells[(str(c.get("testsOf")), c.get("patchOf"))] = c
        except Exception:
            prior_cells = {}
            prior_slugs = set()

    # Group tasks by (repo profile, taskType) so features, bugfixes, and refactors pair cleanly (+ base control).
    by_group: dict[tuple[str, str], tuple[object, list[dict]]] = {}
    repo_profiles: dict[str, object] = {}
    for t in tasks:
        prof = profile_for_repo_url(t["repoUrl"]) or load_profile("click")
        repo_profiles[prof.repo_slug] = prof
        by_group.setdefault((prof.repo_slug, t["taskType"]), (prof, []))[1].append(t)

    cells: list[dict] = []
    repos_meta: dict[str, dict] = {}
    repo_cells_map: dict[str, list[dict]] = {}
    repo_slugs_map: dict[str, list[str]] = {}
    started = time.monotonic()

    for (repo_slug, _task_type), (prof, group_tasks) in by_group.items():
        verifier: WorktreeVerifier | None = None
        for tests_task in group_tasks:
            for patch_task in [*group_tasks, None]:
                patch_of = patch_task["slug"] if patch_task else None
                key = (tests_task["slug"], patch_of)
                if (
                    args.only_missing
                    and key in prior_cells
                    and tests_task["slug"] in prior_slugs
                    and (patch_of is None or patch_of in prior_slugs)
                ):
                    cell = prior_cells[key]
                else:
                    if verifier is None:
                        verifier = WorktreeVerifier(profile=prof)
                    res = _evaluate(verifier, patch_task["patch"] if patch_task else None, tests_task)
                    cell = {
                        "testsOf": tests_task["slug"],
                        "patchOf": patch_of,
                        "repo": repo_slug,
                        "patchApplied": res.patch_applied,
                        "f2pPassed": res.f2p_passed,
                        "f2pTotal": res.f2p_total,
                        "f2pResults": res.f2p_results,
                    }
                    print(
                        f"[{repo_slug}] tests={tests_task['slug']:<34} patch={patch_of or '(none)':<34} "
                        f"{res.f2p_passed}/{res.f2p_total} applied={res.patch_applied}",
                        flush=True,
                    )
                cells.append(cell)
                repo_cells_map.setdefault(repo_slug, []).append(cell)
        repo_slugs_map.setdefault(repo_slug, []).extend(t["slug"] for t in group_tasks)

    for repo_slug, group_slugs in repo_slugs_map.items():
        prof = repo_profiles[repo_slug]
        repos_meta[repo_slug] = {
            "baseCommit": prof.base_commit,
            "tasks": group_slugs,
            "summary": summarize(group_slugs, repo_cells_map.get(repo_slug, [])),
        }

    summary = summarize(slugs, cells)
    if summary["diagonalFullPass"] != summary["diagonalCells"]:
        print(f"diagonal not fully passing ({summary['diagonalFullPass']}/{summary['diagonalCells']}); "
              "harness broken, not writing grid", file=sys.stderr)
        return 1

    click_prof = load_profile("click")
    payload = {
        "generatedBy": "scripts/orthogonality.py",
        "recordedAt": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat(),
        "baseCommit": click_prof.base_commit,
        "method": (
            "Within each repo, every task's F2P tests run against every same-repo task's oracle "
            "feature.patch applied to its base commit in an isolated git worktree "
            "(WorktreeVerifier.evaluate_patch_in_worktree, run_p2p=False). Column null = no patch (base commit control)."
        ),
        "durationSec": round(time.monotonic() - started, 1),
        "tasks": slugs,
        "repos": repos_meta,
        "summary": summary,
        "cells": cells,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))
    print(f"Wrote {args.out.relative_to(ROOT) if args.out.is_relative_to(ROOT) else args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
