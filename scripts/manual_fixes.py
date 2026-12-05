#!/usr/bin/env python3
"""Deterministic manual-fixes & package-history ledger for harbor_tasks/.

Maps every commit since contract freeze (`31d405b`) touching `harbor_tasks/`
to what changed, why, and how it was re-verified, producing `docs/MANUAL-FIXES.md`.

Usage: python3 scripts/manual_fixes.py [--check]
"""

from __future__ import annotations

import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT_PATH = ROOT / "docs" / "MANUAL-FIXES.md"
BASE_FREEZE_SHA = "31d405b"

# Structured annotation per commit touching harbor_tasks/ since BASE_FREEZE_SHA.
# Tuple: (category, what_changed, why, how_reverified)
COMMIT_ANNOTATIONS: dict[str, tuple[str, str, str, str]] = {
    "72bf993": (
        "Initial package emission",
        "Emitted the 4 remaining curated click baseline tasks (`click-command-lifecycle-hooks`, `click-duration-paramtype`, `click-grouped-help-sections`, `click-runner-transcript-json`) and aligned `click-mutex-option-groups` (`p2p_checksums.json`, `fail_to_pass.json`, `test.sh`, `test_feature.py`).",
        "Complete the 5-dimension curated click vertical slice with locked P2P SHA-256 verification.",
        "`harbor lint` 5/5 + Docker `nop=0.0`/`oracle=1.0` + `VERIFY_FAST=1 bash scripts/verify.sh`.",
    ),
    "ee126ae": (
        "Grader / harness upgrade + spec sync",
        "Replaced inline `test.sh` logic with hardened `tests/grade.py` + `tests/integrity.json` across all 5 curated tasks, and tightened `instruction.md` spec-to-test wording.",
        "Review P1 fix: isolate grading via `python3 -I`, enforce `integrity.json` anti-tamper checks, and close spec ambiguities.",
        "`harbor lint` + Docker `nop=0.0`/`oracle=1.0` + `scripts/probe_reward_hacks.sh` (`3/3` `0.0`).",
    ),
    "c874354": (
        "Initial package emission",
        "Emitted first 2 factory-generated click feature tasks (`click-command-exception-interceptor`, `click-testing-env-mutation-capture`) via `MiniMax-M3` (`--propose`).",
        "Prove end-to-end live Head 0 + blind dual-head synthesis into sealed Harbor packages.",
        "Worktree `3x` P2P + AST mutants + `harbor lint` + Docker `nop=0.0`/`oracle=1.0`.",
    ),
    "60a12a5": (
        "Manual / agent post-emission fix",
        "Normalized the `## Grading Rules` footer on Run 1's 2 generated click tasks (`click-command-exception-interceptor`, `click-testing-env-mutation-capture`), and wrote eval-derived `difficulty = \"hard\"` into `task.toml` for `click-command-lifecycle-hooks` and `click-grouped-help-sections`.",
        "Review P2 fix: standardize Grading Rules wording across generated `instruction.md` files and align `task.toml` difficulty with initial candidate evals.",
        "`harbor lint` 7/7 + Docker `nop=0.0`/`oracle=1.0` on all 4 edited tasks + `sync_frontend_seed.py`.",
    ),
    "1f85189": (
        "Grader / harness upgrade + tag fix",
        "Upgraded `tests/grade.py` + `tests/integrity.json` across all 7 click tasks and fixed `task.toml` tags on `click-testing-env-mutation-capture`.",
        "End-to-end review hardening of the Harbor grader and task metadata consistency.",
        "`harbor lint` + Docker `nop=0.0`/`oracle=1.0` + `scripts/probe_reward_hacks.sh`.",
    ),
    "68c996d": (
        "Initial package emission",
        "Emitted 2 factory-generated `marshmallow-code/marshmallow@4.4.0` feature tasks (`marshmallow-exact-type-validator`, `marshmallow-validation-error-json-pointer`).",
        "Demonstrate multi-repo reusability using `backend/factory/profiles/marshmallow.json`.",
        "Worktree `3x` P2P (`1192/1192`) + AST mutants + `harbor lint` + Docker `nop=0.0`/`oracle=1.0`.",
    ),
    "03a480f": (
        "Initial package emission",
        "Emitted 3 more factory-generated click feature tasks (`click-at-least-one-option-requirements`, `click-byte-size-param-type`, `click-ranked-help-ordering`).",
        "Expand the generated click suite across `constraints`, `param_types`, and `formatting`.",
        "Worktree `3x` P2P (`2434/2434`) + AST mutants + `harbor lint` + Docker `nop=0.0`/`oracle=1.0`.",
    ),
    "1909284": (
        "Manual / agent post-emission fix",
        "Updated `difficulty` in `task.toml` across all 12 committed feature tasks (`click` + `marshmallow`) from `v3-edit-blocks` candidate eval labels.",
        "Calibrate `task.toml` difficulty labels directly from empirical `MiniMax-M3.1-Flash` solve rates (`seed/evidence/difficulty.json`).",
        "`sync_frontend_seed.py` + `tests/test_difficulty.py` + `VERIFY_FAST=1 bash scripts/verify.sh`.",
    ),
    "f82d91e": (
        "Initial package emission",
        "Emitted 3 `business`-style feature tasks (`click-result-channel-aware-output-assertions`, `marshmallow-canonical-error-json`, `marshmallow-semver-validator`).",
        "Add W9 business-style tasks verified under ambiguity (`k=3`) and black-box AST gates.",
        "Worktree `3x` P2P + ambiguity + AST mutants + `harbor lint` + Docker `nop=0.0`/`oracle=1.0`.",
    ),
    "fd5a8f5": (
        "Initial package emission",
        "Emitted 4 procedural `bugfix` tasks (`2` click + `2` marshmallow) with history-scrubbed `environment/base.patch` (disclosed extension outside Track 1 scope).",
        "Validate W10 procedural AST defect injection and symptom-only leak gates.",
        "`scripts/probe_bugfix_leaks.sh` (`4/4` PASS) + `harbor lint` + Docker `nop=0.0`/`oracle=1.0`.",
    ),
    "9b47777": (
        "Manual / agent post-emission fix",
        "Synced `task.toml` difficulty and added `\"saturated\"` tags on the 6 eval-saturated feature tasks + `\"hard\"` on the 4 bugfix tasks; replaced `\"Implement the feature\"` with `\"Fix the bug\"` in the 4 bugfix `instruction.md` Grading Rules footers.",
        "Claude E2E review item R8: resolve `task.toml` vs `difficulty.json` mismatches and fix copy-pasted feature wording in bugfix footers.",
        "`sync_frontend_seed.py` + `scripts/repeatability.py` (`114/114` Docker `0.000` var) + `VERIFY_SUBMIT=1 bash scripts/verify.sh`.",
    ),
    "40c6375": (
        "Manual / agent post-emission fix",
        "Changed `category = \"feature-development\"` to `category = \"bug-fix\"` in `task.toml` across all 4 out-of-scope bug-fix packages (and updated `backend/factory/packager.py` `render_task_toml`).",
        "Sprint step S8: align `task.toml` category metadata with `task_type = \"bugfix\"`.",
        "`harbor lint` 4/4 + Docker `nop=0.0`/`oracle=1.0` on all 4 bugfix tasks + `scripts/repeatability.py` (`114/114` Docker `0.000` var) + `sync_frontend_seed.py`.",
    ),
    "460b816": (
        "Initial package emission",
        "Emitted 1 orchestrated `MiniMax-M4` `pallets/click@8.5.1` `lifecycle` feature task (`click-invocation-scopes`) from S11 run `factory-run-click-m4-3.json`.",
        "Execute S11 `MiniMax-M4` orchestrated click re-run (`P7` accept after Gemini `gemini-3.8-flash` Judge `5/5`, replacing `click-command-exception-interceptor` in the 5-feature showcase).",
        "Worktree `3x` P2P (`2434/2434`) + `12/12` AST mutants + `harbor lint` + Docker `nop=0.0`/`oracle=1.0` + `scripts/repeatability.py --only-missing` (`120/120` Docker `0.000` var) + `scripts/orthogonality.py --only-missing` (`0/958` off-diag).",
    ),
    "f30be56": (
        "Manual / agent post-emission fix",
        "Changed `difficulty = \"medium\"` to `difficulty = \"unknown\"` in `click-invocation-scopes/task.toml` (metadata only; no instruction, test, or solution change).",
        "Claude S11 review: the packager defaulted to `medium` but the task has no candidate eval yet (`difficulty.json` label `null`, Flash eval blocked by Token Plan `429`); Harbor `0.25.0` accepts `unknown`.",
        "Docker `nop=0.0`/`oracle=1.0` + `difficulty_from_eval.py`, `variation_matrix.py`, `sync_frontend_seed.py` regenerated + `VERIFY_SUBMIT=1 bash scripts/verify.sh`.",
    ),
    "f5ab37a": (
        "Manual / agent post-emission fix",
        "Changed `difficulty = \"unknown\"` to `difficulty = \"medium\"` in `click-invocation-scopes/task.toml` after `MiniMax-M3.1-Flash` candidate eval (`1/3` solved at `high`; metadata only).",
        "S12 Step 2: grade pending M4-authored task with `MiniMax-M3.1-Flash` (`low=0.0`, `medium=UNAVAILABLE`, `high=1.0` -> `medium`) so `20/20` packages are evaluated.",
        "`harbor lint` + Docker `nop=0.0`/`oracle=1.0` + `difficulty_from_eval.py`, `variation_matrix.py`, `validation_table.py`, `export_swebench.py`, `sync_frontend_seed.py` + `VERIFY_SUBMIT=1 bash scripts/verify.sh` + `judge_run.sh --quick`.",
    ),
}


def _git_commits_touching_harbor() -> list[tuple[str, str, str, int, int]]:
    proc = subprocess.run(
        [
            "git",
            "log",
            "--reverse",
            "--format=%h%x09%ad%x09%s",
            "--date=short",
            f"{BASE_FREEZE_SHA}..HEAD",
            "--",
            "harbor_tasks/",
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    rows: list[tuple[str, str, str, int, int]] = []
    for line in proc.stdout.splitlines():
        if not line.strip():
            continue
        sha, date_str, subject = line.split("\t", 2)
        files_proc = subprocess.run(
            ["git", "show", "--pretty=format:", "--name-only", sha, "--", "harbor_tasks/"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=True,
        )
        paths = [p.strip() for p in files_proc.stdout.splitlines() if p.strip()]
        task_slugs = {
            pathlib.Path(p).parts[1]
            for p in paths
            if len(pathlib.Path(p).parts) >= 2 and pathlib.Path(p).parts[0] == "harbor_tasks"
        }
        rows.append((sha, date_str, subject, len(task_slugs), len(paths)))
    return rows


def render() -> str:
    commits = _git_commits_touching_harbor()
    missing = [sha for sha, *_ in commits if sha not in COMMIT_ANNOTATIONS]
    if missing:
        raise RuntimeError(
            f"Undocumented harbor_tasks/ commits in scripts/manual_fixes.py: {', '.join(missing)}"
        )

    manual_count = sum(
        1 for sha, *_ in commits if COMMIT_ANNOTATIONS[sha][0].startswith("Manual / agent")
    )

    lines: list[str] = [
        "# ForgeBench Manual Fixes & `harbor_tasks/` Change Ledger",
        "",
        f"Generated by [`scripts/manual_fixes.py`](../scripts/manual_fixes.py) from `git log {BASE_FREEZE_SHA}..HEAD -- harbor_tasks/` "
        "(`python3 scripts/manual_fixes.py --check`). Every commit that modified any file under `harbor_tasks/` since contract freeze "
        f"`{BASE_FREEZE_SHA}` is mapped below (`{len(commits)}` commits total; `{manual_count}` post-emission manual/agent fix commits).",
        "",
        "## Summary of Post-Emission Manual / Agent Fixes",
        "",
        "1. **Run 1 `## Grading Rules` footer normalization (`60a12a5`):** Standardized the `## Grading Rules` checksum/test-suite warning on the first 2 generated click tasks (`click-command-exception-interceptor`, `click-testing-env-mutation-capture`) so all tasks match the template footer; both were re-verified with `harbor lint` and Docker `nop=0.0`/`oracle=1.0`.",
        "2. **Eval-derived `difficulty` & `saturated` tag sync (`60a12a5`, `1909284`, `9b47777`):** Updated `task.toml` `difficulty` fields from empirical candidate evaluation results (`seed/evidence/difficulty.json`) and tagged the `6` saturated feature tasks (`reject` in `difficulty.json` -> `difficulty = \"easy\"` + `\"saturated\"` tag in Harbor `0.25.0` `task.toml`).",
        "3. **Bug-fix footer wording fix (`9b47777`):** Replaced `\"Implement the feature in ...\"` with `\"Fix the bug in ...\"` in `instruction.md` across the `4` out-of-scope bug-fix packages, refreshed seed/SHA hashes, and re-verified `114/114` Docker repeatability (`0.000` variance).",
        "4. **Bug-fix `task.toml` category label fix (`40c6375`):** Changed `category` from `\"feature-development\"` to `\"bug-fix\"` across all `4` out-of-scope bug-fix packages (and `backend/factory/packager.py`), re-verified `harbor lint`, Docker `nop=0.0`/`oracle=1.0`, and refreshed `114/114` repeatability (`0.000` variance).",
        "5. **Unevaluated `difficulty` label fix (`f30be56` → `f5ab37a`):** Temporarily set `click-invocation-scopes` `task.toml` from `\"medium\"` to `\"unknown\"` until its `MiniMax-M3.1-Flash` candidate eval ran (`f30be56`), then updated it to the eval-derived `\"medium\"` (`1/3` solved at `high`, `20/20` evaluated, `f5ab37a`); metadata only, Docker `nop=0.0`/`oracle=1.0` re-verified.",
        "",
        f"## Full `harbor_tasks/` Commit Ledger (`{BASE_FREEZE_SHA}..HEAD`)",
        "",
        "| Commit | Date | Category | Scope (`tasks / files`) | What Changed | Why | Re-Verification |",
        "| :--- | :--- | :--- | :--- | :--- | :--- | :--- |",
    ]

    for sha, date_str, subject, task_cnt, file_cnt in commits:
        cat, what, why, reverified = COMMIT_ANNOTATIONS[sha]
        lines.append(
            f"| `{sha}` | `{date_str}` | {cat} | `{task_cnt}` tasks / `{file_cnt}` files | "
            f"{what} | {why} | {reverified} |"
        )

    lines.append("")
    return "\n".join(lines)


def main() -> int:
    rendered = render()
    if "--check" in sys.argv:
        if not OUT_PATH.is_file() or OUT_PATH.read_text(encoding="utf-8") != rendered:
            print(
                f"{OUT_PATH.relative_to(ROOT)} is stale; run python3 scripts/manual_fixes.py",
                file=sys.stderr,
            )
            return 1
        return 0
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(rendered, encoding="utf-8")
    print(f"Wrote {OUT_PATH.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
