"""Orthogonality grid in seed/evidence/orthogonality.json covers exactly harbor_tasks/ (add-on #1).

These tests read committed JSON only (no .cache/click, no gh, no Docker). A task added to
harbor_tasks/ fails them until the evidence scripts are re-run.
"""

from __future__ import annotations

import importlib.util
import json
import pathlib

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


def test_orthogonality_grid_covers_every_task_pair_plus_control():
    import tomllib

    data = _load("orthogonality.json")
    slugs = _slugs()
    assert data["tasks"] == slugs, "re-run scripts/orthogonality.py"
    by_repo: dict[str, list[str]] = {}
    for s in slugs:
        repo = str(tomllib.loads((HARBOR_TASKS_DIR / s / "task.toml").read_text())["metadata"]["repo"])
        by_repo.setdefault(repo, []).append(s)
    expected = set()
    for group in by_repo.values():
        for t in group:
            for p in [*group, None]:
                expected.add((t, p))
    pairs = {(c["testsOf"], c["patchOf"]) for c in data["cells"]}
    assert pairs == expected and len(data["cells"]) == len(expected)


def test_orthogonality_cells_are_consistent_with_packages():
    data = _load("orthogonality.json")
    for c in data["cells"]:
        f2p = json.loads((HARBOR_TASKS_DIR / c["testsOf"] / "tests" / "fail_to_pass.json").read_text())
        assert sorted(c["f2pResults"]) == sorted(f2p)
        assert c["f2pTotal"] == len(f2p)
        assert c["f2pPassed"] == sum(c["f2pResults"].values())
        assert c["patchApplied"] is True
        if c["patchOf"] == c["testsOf"]:
            assert c["f2pPassed"] == c["f2pTotal"], f"diagonal must fully pass: {c['testsOf']}"
        if c["patchOf"] is None:
            assert c["f2pPassed"] == 0, f"F2P passes on the base commit: {c['testsOf']}"


def test_orthogonality_summary_recomputes_from_cells():
    data = _load("orthogonality.json")
    mod = _script("orthogonality")
    assert data["summary"] == mod.summarize(data["tasks"], data["cells"])
