#!/usr/bin/env python3
"""Eval-derived difficulty labels (add-on #4). Indicative only: n=1 sample per reasoning level.

Reads `seed/demo-data.json` (read-only) and labels each task under `harbor_tasks/` from its
recorded `evalMatrix` (one MiniMax candidate per reasoning level). Writes
`seed/evidence/difficulty.json`. It does NOT write `task.toml`; that happens at merge
time, followed by `harbor lint` and a Docker re-verify.

Rule (solved = reward 1.0, solve rate = solved levels / evaluated levels):
- every evaluated level solved          -> "reject" (too easy for the factory to keep)
- 0 solved, oracle reward 1.0           -> "hard"
- solve rate <= 0.5                     -> "medium"
- solve rate  > 0.5                     -> "easy"
Tasks with no seed entry or no evalMatrix get `label: null` plus a reason, so tasks added
to harbor_tasks/ later are listed until they are evaluated.

`formatLimited` is true when every unsolved level failed with "patch did not apply": the
label then reflects diff-format failures, not failed reasoning.

Usage: python3 scripts/difficulty_from_eval.py [--check]
"""

from __future__ import annotations

import json
import pathlib
import sys
import tomllib
from collections import Counter

ROOT = pathlib.Path(__file__).resolve().parents[1]
SEED = ROOT / "seed" / "demo-data.json"
HARBOR_TASKS_DIR = ROOT / "harbor_tasks"
OUT = ROOT / "seed" / "evidence" / "difficulty.json"
PATCH_FAIL = "patch did not apply"

RULE = {
    "solved": "reward == 1.0",
    "reject": "solved at every evaluated level (too easy)",
    "hard": "solved at 0 levels while oracle reward == 1.0",
    "medium": "0 < solve rate <= 0.5",
    "easy": "0.5 < solve rate < 1.0",
}


def task_dirs(harbor_dir: pathlib.Path = HARBOR_TASKS_DIR) -> list[pathlib.Path]:
    return sorted(
        p for p in harbor_dir.iterdir()
        if p.is_dir() and not p.name.startswith(".") and (p / "task.toml").is_file()
    )


def label_for(solved: int, levels: int, oracle_reward: float | None) -> tuple[str | None, str | None]:
    if levels == 0:
        return None, "no evalMatrix recorded"
    if solved == levels:
        return "reject", None
    if solved == 0:
        if oracle_reward == 1.0:
            return "hard", None
        return None, f"never solved and oracle reward is {oracle_reward}, not 1.0"
    return ("medium" if solved / levels <= 0.5 else "easy"), None


def build(seed: dict, dirs: list[pathlib.Path]) -> dict:
    seed_tasks = {t["slug"]: t for t in seed.get("tasks", [])}
    rows = []
    by_task_type: dict[str, dict] = {}
    for d in dirs:
        slug = d.name
        meta = tomllib.loads((d / "task.toml").read_text(encoding="utf-8")).get("metadata", {})
        current = meta.get("difficulty")
        t = seed_tasks.get(slug)
        task_type = str(meta.get("task_type") or (t or {}).get("taskType") or "feature")
        instr_style = str(meta.get("instruction_style") or (t or {}).get("instructionStyle") or "technical")
        matrix = (t or {}).get("evalMatrix") or []
        oracle = ((t or {}).get("validation") or {}).get("oracleReward")
        solved_at = [m["reasoningEffort"] for m in matrix if m.get("reward") == 1.0]
        outcomes = Counter(m.get("outcome") or "unknown" for m in matrix)
        unsolved = [m for m in matrix if m.get("reward") != 1.0]
        label, reason = label_for(len(solved_at), len(matrix), oracle)
        if t is None:
            reason = "no seed entry"
        rows.append({
            "slug": slug,
            "taskType": task_type,
            "instructionStyle": instr_style,
            "label": label,
            "reason": reason,
            "currentTaskTomlDifficulty": current,
            "levelsEvaluated": [m["reasoningEffort"] for m in matrix],
            "solvedAt": solved_at,
            "solveRate": round(len(solved_at) / len(matrix), 4) if matrix else None,
            "meanReward": round(sum(m.get("reward") or 0.0 for m in matrix) / len(matrix), 4) if matrix else None,
            "oracleReward": oracle,
            "outcomes": dict(sorted(outcomes.items())),
            "formatLimited": bool(unsolved) and all(m.get("outcome") == PATCH_FAIL for m in unsolved),
            "evalModel": ((t or {}).get("evalModel") or "").split(" (")[0] or None,
            "evalHarness": (t or {}).get("evalHarness") or next((m.get("evalHarness") for m in matrix if m.get("evalHarness")), None),
            "evalRecordedAt": (t or {}).get("evalRecordedAt"),
        })
        grp = by_task_type.setdefault(
            task_type,
            {
                "total": 0,
                "evaluated": 0,
                "counts": {"reject": 0, "easy": 0, "medium": 0, "hard": 0, "unlabeled": 0},
                "formatLimited": 0,
            },
        )
        grp["total"] += 1
        if matrix:
            grp["evaluated"] += 1
        lbl_key = label or "unlabeled"
        grp["counts"][lbl_key] = grp["counts"].get(lbl_key, 0) + 1
        if rows[-1]["formatLimited"]:
            grp["formatLimited"] += 1
    return {
        "generatedBy": "scripts/difficulty_from_eval.py",
        "source": "seed/demo-data.json tasks[].evalMatrix",
        "caveat": "indicative, n=1 per level",
        "rule": RULE,
        "byTaskType": dict(sorted(by_task_type.items())),
        "tasks": rows,
    }


def render() -> str:
    seed = json.loads(SEED.read_text(encoding="utf-8"))
    return json.dumps(build(seed, task_dirs()), indent=2) + "\n"


def main() -> int:
    text = render()
    if "--check" in sys.argv:
        if not OUT.is_file() or OUT.read_text(encoding="utf-8") != text:
            print(f"{OUT.relative_to(ROOT)} is stale; run scripts/difficulty_from_eval.py", file=sys.stderr)
            return 1
        return 0
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(text, encoding="utf-8")
    for row in json.loads(text)["tasks"]:
        print(f"{row['slug']:<34} {row['label'] or '-':<7} solved={row['solvedAt']} formatLimited={row['formatLimited']}")
    print(f"Wrote {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
