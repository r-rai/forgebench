"""Eval-derived difficulty labels in seed/evidence/difficulty.json (add-on #4).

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


def test_difficulty_evidence_is_fresh_and_covers_every_task():
    mod = _script("difficulty_from_eval")
    assert (EVIDENCE / "difficulty.json").read_text(encoding="utf-8") == mod.render(), \
        "re-run scripts/difficulty_from_eval.py"
    data = _load("difficulty.json")
    assert data["caveat"] == "indicative, n=1 per level"
    assert [r["slug"] for r in data["tasks"]] == _slugs()


def test_difficulty_rule():
    mod = _script("difficulty_from_eval")
    assert mod.label_for(4, 4, 1.0) == ("reject", None)
    assert mod.label_for(0, 4, 1.0) == ("hard", None)
    assert mod.label_for(0, 4, 0.5)[0] is None
    assert mod.label_for(1, 4, 1.0) == ("medium", None)
    assert mod.label_for(2, 4, 1.0) == ("medium", None)
    assert mod.label_for(3, 4, 1.0) == ("easy", None)
    assert mod.label_for(0, 0, 1.0)[0] is None
