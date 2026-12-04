#!/usr/bin/env python3
"""Deterministic multi-dimensional variation matrix builder (repo x taskType x style x dimension).

Reads `harbor_tasks/*/task.toml` and `seed/demo-data.json` (read-only) to produce
`seed/evidence/variation.json`.

Usage: python3 scripts/variation_matrix.py [--check]
"""

from __future__ import annotations

import json
import pathlib
import sys
import tomllib
from collections import Counter

ROOT = pathlib.Path(__file__).resolve().parents[1]
HARBOR_TASKS_DIR = ROOT / "harbor_tasks"
SEED_PATH = ROOT / "seed" / "demo-data.json"
OUT = ROOT / "seed" / "evidence" / "variation.json"

DIM_TAGS = {
    "constraints": "constraints",
    "param-types": "param_types",
    "param_types": "param_types",
    "formatting": "formatting",
    "lifecycle": "lifecycle",
    "testing": "testing",
}


def _repo_slug(raw_url: str, fallback_slug: str) -> str:
    clean = raw_url.strip().rstrip("/").removesuffix(".git")
    if "github.com/" in clean:
        return clean.split("github.com/", 1)[1]
    if "marshmallow" in fallback_slug:
        return "marshmallow-code/marshmallow"
    return "pallets/click"


def _infer_dimension(tags: list[str], fallback: str | None) -> str:
    for tag in tags:
        key = str(tag).strip().lower()
        if key in DIM_TAGS:
            return DIM_TAGS[key]
    return fallback or "constraints"


def build(harbor_dir: pathlib.Path = HARBOR_TASKS_DIR, seed: dict | None = None) -> dict:
    seed_by_slug = {t["slug"]: t for t in (seed or {}).get("tasks", [])}
    dirs = sorted(
        p for p in harbor_dir.iterdir()
        if p.is_dir() and not p.name.startswith(".") and (p / "task.toml").is_file()
    )

    by_repo: Counter[str] = Counter()
    by_type: Counter[str] = Counter()
    by_style: Counter[str] = Counter()
    by_dim: Counter[str] = Counter()
    cells_map: dict[tuple[str, str, str, str], list[str]] = {}

    for d in dirs:
        slug = d.name
        meta = tomllib.loads((d / "task.toml").read_text(encoding="utf-8")).get("metadata", {})
        s = seed_by_slug.get(slug) or {}
        repo = str(s.get("repo") or _repo_slug(str(meta.get("repo") or ""), slug))
        task_type = str(meta.get("task_type") or s.get("taskType") or "feature")
        style = str(meta.get("instruction_style") or s.get("instructionStyle") or "technical")
        dim = _infer_dimension(list(meta.get("tags") or []), s.get("dimension"))

        by_repo[repo] += 1
        by_type[task_type] += 1
        by_style[style] += 1
        by_dim[dim] += 1
        cells_map.setdefault((repo, task_type, style, dim), []).append(slug)

    cells = [
        {
            "repo": repo,
            "taskType": tt,
            "instructionStyle": style,
            "dimension": dim,
            "count": len(slugs),
            "slugs": sorted(slugs),
        }
        for (repo, tt, style, dim), slugs in sorted(cells_map.items())
    ]

    return {
        "generatedBy": "scripts/variation_matrix.py",
        "totalTasks": len(dirs),
        "repos": sorted(by_repo.keys()),
        "byRepo": dict(sorted(by_repo.items())),
        "byTaskType": dict(sorted(by_type.items())),
        "byStyle": dict(sorted(by_style.items())),
        "byDimension": dict(sorted(by_dim.items())),
        "cells": cells,
    }


def render() -> str:
    seed = json.loads(SEED_PATH.read_text(encoding="utf-8")) if SEED_PATH.is_file() else {}
    return json.dumps(build(HARBOR_TASKS_DIR, seed), indent=2) + "\n"


def main() -> int:
    text = render()
    if "--check" in sys.argv:
        if not OUT.is_file() or OUT.read_text(encoding="utf-8") != text:
            print(f"{OUT.relative_to(ROOT)} is stale; run scripts/variation_matrix.py", file=sys.stderr)
            return 1
        return 0
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(text, encoding="utf-8")
    data = json.loads(text)
    print(
        f"Wrote {OUT.relative_to(ROOT)}: totalTasks={data['totalTasks']} "
        f"byRepo={data['byRepo']} byTaskType={data['byTaskType']} byStyle={data['byStyle']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
