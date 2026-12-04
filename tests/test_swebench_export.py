"""Parity of exports/forgebench.swebench.jsonl with the on-disk harbor_tasks/ packages (add-on #3)."""

from __future__ import annotations

import importlib.util
import json
import pathlib
import tomllib

ROOT = pathlib.Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "export_swebench.py"
EXPORT = ROOT / "exports" / "forgebench.swebench.jsonl"


def _load_script():
    spec = importlib.util.spec_from_file_location("export_swebench", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


exp = _load_script()


def _rows() -> list[dict]:
    return [json.loads(line) for line in EXPORT.read_text(encoding="utf-8").splitlines()]


def test_export_is_fresh():
    """Fails when a task is added/edited under harbor_tasks/ until the export is re-run."""
    assert EXPORT.read_text(encoding="utf-8") == exp.render(), "re-run scripts/export_swebench.py"


def test_one_row_per_task_dir_with_exact_fields():
    rows = _rows()
    assert len(rows) == len(exp.task_dirs()) >= 1
    assert len({r["instance_id"] for r in rows}) == len(rows)
    by_slug = {exp.build_row(d)["instance_id"]: d for d in exp.task_dirs()}
    for r in rows:
        d = by_slug[r["instance_id"]]
        expected_fields = (*exp.FIELDS, "base_patch") if (d / "environment" / "base.patch").is_file() else exp.FIELDS
        assert tuple(r) == expected_fields


def test_rows_match_on_disk_package_bytes():
    by_slug = {}
    for d in exp.task_dirs():
        by_slug[exp.build_row(d)["instance_id"]] = d
    for r in _rows():
        d = by_slug[r["instance_id"]]
        meta = tomllib.loads((d / "task.toml").read_text(encoding="utf-8"))["metadata"]
        assert r["repo"] == exp.repo_slug(meta["repo"]) and "/" in r["repo"]
        assert r["base_commit"] == meta["base_commit"]
        assert r["patch"].encode() == (d / "solution" / "feature.patch").read_bytes()
        assert r["problem_statement"].encode() == (d / "instruction.md").read_bytes()
        if (d / "environment" / "base.patch").is_file():
            assert r["base_patch"].encode() == (d / "environment" / "base.patch").read_bytes()
        rebuilt = exp.file_from_new_file_diff(r["test_patch"])
        assert rebuilt.encode() == (d / "tests" / "test_feature.py").read_bytes()
        assert r["FAIL_TO_PASS"] == json.loads((d / "tests" / "fail_to_pass.json").read_text())
        assert r["PASS_TO_PASS"] == json.loads((d / "tests" / "pass_to_pass.json").read_text())
        assert all(n.startswith("tests/test_feature.py::") for n in r["FAIL_TO_PASS"])
        assert r["test_patch"].startswith("diff --git a/tests/test_feature.py b/tests/test_feature.py\n")


def test_new_file_diff_round_trips_without_trailing_newline():
    for content in ("a\nb\n", "a\nb", "single"):
        diff = exp.new_file_diff("tests/x.py", content)
        assert exp.file_from_new_file_diff(diff) == content
        assert f"+1,{len(content.splitlines())} @@" in diff
