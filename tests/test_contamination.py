"""Contamination cache in seed/evidence/contamination.json (add-on #10).

These tests read committed JSON only (no .cache/click, no gh, no Docker). A task added to
harbor_tasks/ fails them until the evidence scripts are re-run.
"""

from __future__ import annotations

import importlib.util
import json
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "seed" / "evidence"
HARBOR_TASKS_DIR = ROOT / "harbor_tasks"


def _script(name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _slugs() -> list[str]:
    return sorted(
        p.name for p in HARBOR_TASKS_DIR.iterdir()
        if p.is_dir() and not p.name.startswith(".") and (p / "task.toml").is_file()
    )


def _load(name: str) -> dict:
    return json.loads((EVIDENCE / name).read_text(encoding="utf-8"))


def test_contamination_cache_covers_every_task():
    import tomllib

    data = _load("contamination.json")
    assert [t["slug"] for t in data["tasks"]] == _slugs(), "re-run scripts/contamination_search.py"
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}T.*", data["searchedAt"])
    for t in data["tasks"]:
        meta = tomllib.loads((HARBOR_TASKS_DIR / t["slug"] / "task.toml").read_text())["metadata"]
        task_repo = t.get("repo") or data["repo"]
        if str(meta.get("task_type") or "feature") != "bugfix":
            assert t["symbols"], f"no key symbols for {t['slug']}"
        assert {q["symbol"] for q in t["queries"]} == set(t["symbols"])
        for q in t["queries"]:
            assert q["query"].startswith(f'"{q["symbol"]}" repo:{task_repo}')
            assert isinstance(q["totalCount"], int) and q["totalCount"] >= 0
            assert len(q["hits"]) == min(q["totalCount"], data["maxHitsStored"])
            for h in q["hits"]:
                assert set(h) == {"number", "url", "kind", "state", "createdAt"}
                assert h["url"].startswith(f"https://github.com/{task_repo}/")
                assert h["kind"] in {"issue", "pr"}
        assert t["totalHits"] == sum(q["totalCount"] for q in t["queries"])


def test_contamination_symbols_partition_patch_candidates():
    """symbols + excluded == names the oracle patch adds (re-derived from the patch, no repo needed)."""
    mod = _script("contamination_search")
    data = _load("contamination.json")
    for t in data["tasks"]:
        patch = (HARBOR_TASKS_DIR / t["slug"] / "solution" / "feature.patch").read_text(encoding="utf-8")
        cands = mod.candidate_names(patch)
        assert t["candidates"] == cands
        parts = t["symbols"] + t["excludedAsExistingAtBase"] + t["excludedAsGeneric"]
        assert sorted(parts) == sorted(cands) and len(set(parts)) == len(parts)
        assert all(mod.is_generic(g) for g in t["excludedAsGeneric"])
        assert not any(mod.is_generic(s) for s in t["symbols"])


def test_candidate_names_extraction():
    mod = _script("contamination_search")
    patch = (
        "+++ b/src/pkg/mod.py\n"
        "+def new_helper(x):\n"
        "+    def _inner():\n"
        "+class NewThing(Base):\n"
        "+        self.extra_flag: bool = True\n"
        "+        if self.other == 1:\n"
        "+from .mod import NewThing as NewThing\n"
        " def existing():\n"
        "-def removed():\n"
    )
    assert mod.candidate_names(patch) == ["new_helper", "NewThing", "extra_flag"]
