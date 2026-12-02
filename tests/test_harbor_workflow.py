""".github/workflows/harbor.yml builds its matrix from harbor_tasks/ and gates nop=0.0 / oracle=1.0 (add-on #2)."""

from __future__ import annotations

import json
import pathlib
import re
import subprocess
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github" / "workflows" / "harbor.yml"
CHECK = ROOT / "scripts" / "harbor_ci_check.sh"


def _task_slugs() -> list[str]:
    return sorted(p.name for p in (ROOT / "harbor_tasks").iterdir() if (p / "task.toml").is_file())


def test_workflow_parses_and_has_dynamic_matrix():
    yaml = pytest.importorskip("yaml")
    wf = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    on = wf.get(True, wf.get("on"))  # PyYAML reads a bare `on:` key as True
    assert {"push", "pull_request"} <= set(on)
    harbor = wf["jobs"]["harbor"]
    assert harbor["needs"] == "list-tasks"
    assert harbor["strategy"]["fail-fast"] is False
    assert "fromJSON(needs.list-tasks.outputs.tasks)" in harbor["strategy"]["matrix"]["task"]
    runs = "\n".join(s.get("run", "") for s in harbor["steps"])
    assert 'harbor lint "harbor_tasks/${{ matrix.task }}"' in runs
    assert 'harbor_ci_check.sh "harbor_tasks/${{ matrix.task }}" nop 0.0' in runs
    assert 'harbor_ci_check.sh "harbor_tasks/${{ matrix.task }}" oracle 1.0' in runs
    assert '"harbor==0.25.0"' in runs


def test_matrix_listing_snippet_lists_every_task_dir():
    text = WORKFLOW.read_text(encoding="utf-8")
    snippet = re.search(r"python3 -c '(.*?)'\)", text).group(1)
    out = subprocess.run([sys.executable, "-c", snippet], cwd=ROOT, capture_output=True, text=True, check=True)
    assert json.loads(out.stdout) == _task_slugs()


def test_check_script_is_executable_and_compares_numerically():
    assert CHECK.stat().st_mode & 0o111
    body = CHECK.read_text(encoding="utf-8")
    assert "float(sys.argv[1]) == float(sys.argv[2])" in body
    assert "reward.txt" in body
