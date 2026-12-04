"""Tests for scripts/manual_fixes.py and docs/MANUAL-FIXES.md completeness."""

from __future__ import annotations

import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
DOC = ROOT / "docs" / "MANUAL-FIXES.md"


def test_manual_fixes_check() -> None:
    has_base = subprocess.run(
        ["git", "cat-file", "-e", "31d405b^{commit}"],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    if has_base.returncode != 0:
        assert DOC.is_file() and DOC.stat().st_size > 0
        return

    proc = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "manual_fixes.py"), "--check"],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stderr
    text = DOC.read_text(encoding="utf-8")
    assert "60a12a5" in text
    assert "9b47777" in text
