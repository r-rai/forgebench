#!/usr/bin/env python3
"""Deterministic multi-dimensional variation matrix builder (repo x taskType x style x dimension).

Reads `harbor_tasks/*/task.toml`, `harbor_tasks/*/instruction.md`, `seed/demo-data.json`,
and `seed/evidence/difficulty.json` (read-only) to produce `seed/evidence/variation.json`
and keep the 11-task click behaviour table in `README.md` synchronized.

Usage: python3 scripts/variation_matrix.py [--check]
"""

from __future__ import annotations

import json
import pathlib
import re
import sys
import tomllib
from collections import Counter

ROOT = pathlib.Path(__file__).resolve().parents[1]
HARBOR_TASKS_DIR = ROOT / "harbor_tasks"
SEED_PATH = ROOT / "seed" / "demo-data.json"
DIFFICULTY_PATH = ROOT / "seed" / "evidence" / "difficulty.json"
README_PATH = ROOT / "README.md"
OUT = ROOT / "seed" / "evidence" / "variation.json"

BEGIN_MARKER = "<!-- BEGIN:CLICK_BEHAVIOUR_TABLE -->"
END_MARKER = "<!-- END:CLICK_BEHAVIOUR_TABLE -->"

DIM_TAGS = {
    "constraints": "constraints",
    "param-types": "param_types",
    "param_types": "param_types",
    "formatting": "formatting",
    "lifecycle": "lifecycle",
    "testing": "testing",
}

# Committed behaviour-variation classification for the 11 click submission tasks.
CLICK_VARIATION_TYPES: dict[str, str] = {
    "click-at-least-one-option-requirements": "new rule",
    "click-byte-size-param-type": "new surface",
    "click-command-exception-interceptor": "new interaction",
    "click-command-lifecycle-hooks": "new interaction",
    "click-duration-paramtype": "new surface",
    "click-grouped-help-sections": "new surface",
    "click-invocation-scopes": "new interaction",
    "click-mutex-option-groups": "new rule",
    "click-ranked-help-ordering": "new rule",
    "click-result-channel-aware-output-assertions": "new interaction",
    "click-runner-transcript-json": "new surface",
    "click-testing-env-mutation-capture": "new interaction",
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


def _extract_behaviour_summary(task_dir: pathlib.Path, seed_row: dict, symbols: list[str]) -> str:
    inst_lines = (task_dir / "instruction.md").read_text(encoding="utf-8").splitlines()
    heading = ""
    first_prose = ""
    for line in inst_lines:
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.startswith("#"):
            cleaned = stripped.lstrip("#").strip()
            if cleaned.startswith("Feature:"):
                cleaned = cleaned.removeprefix("Feature:").strip()
            if not heading and cleaned.lower() not in {
                "context",
                "user story",
                "acceptance criteria",
                "interface",
                "out of scope",
                "grading rules",
            }:
                heading = cleaned
            continue
        if not first_prose:
            first_prose = stripped.split(". ", 1)[0].rstrip(".")

    headline = heading or first_prose or str(seed_row.get("title") or task_dir.name)
    # Business-style tasks whose heading is "## Context" start with "Extend the existing ... with <behaviour>."
    if not heading and first_prose.lower().startswith("extend the existing "):
        m = re.match(r"^Extend the existing .+?\bwith\s+(.+)$", first_prose, re.IGNORECASE)
        if m:
            phrase = m.group(1).strip()
            headline = phrase[0].upper() + phrase[1:]

    syms_str = ", ".join(f"`{sym}`" for sym in symbols[:4])
    if syms_str:
        return f"{headline} ({syms_str})"
    return headline


def _build_click_submission_suite(
    harbor_dir: pathlib.Path,
    seed: dict,
    difficulty_data: dict,
) -> list[dict]:
    seed_by_slug = {t["slug"]: t for t in seed.get("tasks", [])}
    diff_by_slug = {t["slug"]: t for t in difficulty_data.get("tasks", [])}

    rows: list[dict] = []
    dirs = sorted(
        p for p in harbor_dir.iterdir()
        if p.is_dir() and not p.name.startswith(".") and (p / "task.toml").is_file()
    )
    for d in dirs:
        slug = d.name
        meta = tomllib.loads((d / "task.toml").read_text(encoding="utf-8")).get("metadata", {})
        s = seed_by_slug.get(slug) or {}
        repo = str(s.get("repo") or _repo_slug(str(meta.get("repo") or ""), slug))
        task_type = str(meta.get("task_type") or s.get("taskType") or "feature")
        if repo != "pallets/click" or task_type != "feature":
            continue

        tags = [str(t) for t in (meta.get("tags") or [])]
        dim = _infer_dimension(tags, s.get("dimension"))
        symbols = [str(x) for x in (meta.get("proposed_symbols") or s.get("proposedSymbols") or []) if str(x).strip()]
        target_modules = [str(m) for m in (s.get("targetModules") or [])]
        raw_diff = str((diff_by_slug.get(slug) or {}).get("label") or meta.get("difficulty") or "unknown")
        diff_display = "easy (saturated)" if raw_diff == "reject" else raw_diff
        source = "generated" if "generated" in tags else "curated"
        var_type = CLICK_VARIATION_TYPES.get(slug)
        if not var_type:
            raise RuntimeError(f"Missing CLICK_VARIATION_TYPES entry for click feature task: {slug}")

        rows.append(
            {
                "slug": slug,
                "newBehaviour": _extract_behaviour_summary(d, s, symbols),
                "proposedSymbols": symbols,
                "targetModules": target_modules,
                "dimension": dim,
                "variationType": var_type,
                "difficulty": diff_display,
                "source": source,
            }
        )

    rows.sort(key=lambda r: (r["dimension"], r["slug"]))
    return rows


def build(
    harbor_dir: pathlib.Path = HARBOR_TASKS_DIR,
    seed: dict | None = None,
    difficulty_data: dict | None = None,
) -> dict:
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

    click_suite = _build_click_submission_suite(
        harbor_dir,
        seed or {},
        difficulty_data or {},
    )
    var_type_counts = dict(sorted(Counter(r["variationType"] for r in click_suite).items()))

    return {
        "generatedBy": "scripts/variation_matrix.py",
        "totalTasks": len(dirs),
        "repos": sorted(by_repo.keys()),
        "byRepo": dict(sorted(by_repo.items())),
        "byTaskType": dict(sorted(by_type.items())),
        "byStyle": dict(sorted(by_style.items())),
        "byDimension": dict(sorted(by_dim.items())),
        "clickVariationTypes": CLICK_VARIATION_TYPES,
        "clickVariationTypeCounts": var_type_counts,
        "clickSubmissionSuite": click_suite,
        "cells": cells,
    }


def render_click_behaviour_table(data: dict) -> str:
    rows = data.get("clickSubmissionSuite", [])
    lines = [
        "| Slug | New Behaviour | Target Module(s) | Dimension | Variation Type | Difficulty | Source |",
        "| :--- | :--- | :--- | :--- | :--- | :--- | :--- |",
    ]
    for r in rows:
        mods = ", ".join(f"`{m}`" for m in r["targetModules"])
        lines.append(
            f"| [`{r['slug']}`](harbor_tasks/{r['slug']}/) | {r['newBehaviour']} | {mods} | "
            f"`{r['dimension']}` | `{r['variationType']}` | `{r['difficulty']}` | `{r['source']}` |"
        )
    return "\n".join(lines)


def _sync_readme_table(readme_text: str, table_md: str) -> str:
    if BEGIN_MARKER not in readme_text or END_MARKER not in readme_text:
        raise RuntimeError(
            f"README.md missing {BEGIN_MARKER} / {END_MARKER} markers"
        )
    pattern = re.compile(
        re.escape(BEGIN_MARKER) + r".*?" + re.escape(END_MARKER),
        re.DOTALL,
    )
    replacement = f"{BEGIN_MARKER}\n{table_md}\n{END_MARKER}"
    return pattern.sub(replacement, readme_text, count=1)


def render() -> str:
    seed = json.loads(SEED_PATH.read_text(encoding="utf-8")) if SEED_PATH.is_file() else {}
    diff = json.loads(DIFFICULTY_PATH.read_text(encoding="utf-8")) if DIFFICULTY_PATH.is_file() else {}
    return json.dumps(build(HARBOR_TASKS_DIR, seed, diff), indent=2) + "\n"


def main() -> int:
    text = render()
    data = json.loads(text)
    table_md = render_click_behaviour_table(data)
    readme_text = README_PATH.read_text(encoding="utf-8")
    expected_readme = _sync_readme_table(readme_text, table_md)

    if "--check" in sys.argv:
        if not OUT.is_file() or OUT.read_text(encoding="utf-8") != text:
            print(f"{OUT.relative_to(ROOT)} is stale; run scripts/variation_matrix.py", file=sys.stderr)
            return 1
        if readme_text != expected_readme:
            print("README.md click behaviour table is stale; run scripts/variation_matrix.py", file=sys.stderr)
            return 1
        return 0

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(text, encoding="utf-8")
    if readme_text != expected_readme:
        README_PATH.write_text(expected_readme, encoding="utf-8")
    print(
        f"Wrote {OUT.relative_to(ROOT)}: totalTasks={data['totalTasks']} "
        f"clickSuite={len(data['clickSubmissionSuite'])} byRepo={data['byRepo']} "
        f"byTaskType={data['byTaskType']} byStyle={data['byStyle']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
