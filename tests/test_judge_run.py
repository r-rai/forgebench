"""Static and fast checks for scripts/judge_run.sh."""

from __future__ import annotations

import json
import os
import pathlib
import subprocess
import tomllib

ROOT = pathlib.Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "judge_run.sh"


def test_judge_run_script_contract() -> None:
    assert SCRIPT.is_file()
    assert os.access(SCRIPT, os.X_OK), "scripts/judge_run.sh must be executable"

    syntax = subprocess.run(["bash", "-n", str(SCRIPT)], capture_output=True, text=True)
    assert syntax.returncode == 0, syntax.stderr

    help_proc = subprocess.run(["bash", str(SCRIPT), "--help"], capture_output=True, text=True)
    assert help_proc.returncode == 0, help_proc.stderr
    assert "--quick" in help_proc.stdout

    text = SCRIPT.read_text(encoding="utf-8")
    assert "backend.cli generate --profile click --count 5" in text
    assert "backend.cli request --simulate --ledger" in text
    assert "harbor_ci_check.sh" in text

    # Verify the 11 click feature tasks exist on disk and match variation.json
    click_feature_slugs = sorted(
        p.name
        for p in (ROOT / "harbor_tasks").iterdir()
        if p.is_dir()
        and (p / "task.toml").is_file()
        and "pallets/click" in str(tomllib.loads((p / "task.toml").read_text(encoding="utf-8")).get("metadata", {}).get("repo", ""))
        and str(tomllib.loads((p / "task.toml").read_text(encoding="utf-8")).get("metadata", {}).get("task_type") or "feature") == "feature"
    )
    assert len(click_feature_slugs) == 12

    var = json.loads((ROOT / "seed" / "evidence" / "variation.json").read_text(encoding="utf-8"))
    assert var["byRepo"]["pallets/click"] == 14  # 12 feature + 2 bugfix
