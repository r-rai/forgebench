"""Unit tests for interpreter and harbor binary fallbacks outside a repo .venv."""

from __future__ import annotations

import pathlib
import sys

from backend.factory import packager, verifier


def test_worktree_verifier_falls_back_to_sys_executable(tmp_path: pathlib.Path, monkeypatch) -> None:
    """When <repo>/.venv/bin/python is absent, WorktreeVerifier uses sys.executable."""
    fake_file = tmp_path / "backend" / "factory" / "verifier.py"
    fake_file.parent.mkdir(parents=True)
    fake_file.write_text("", encoding="utf-8")
    monkeypatch.setattr(verifier, "__file__", str(fake_file))

    wv = verifier.WorktreeVerifier()
    assert wv.python_executable == sys.executable


def test_find_harbor_bin_falls_back_to_shutil_which(tmp_path: pathlib.Path, monkeypatch) -> None:
    """When neither .venv/bin/harbor nor sys.executable sibling exists, use shutil.which."""
    fake_root = tmp_path / "repo"
    fake_py = tmp_path / "other" / "bin" / "python"
    fake_py.parent.mkdir(parents=True)
    fake_py.write_text("", encoding="utf-8")

    monkeypatch.setattr(packager, "ROOT_DIR", fake_root)
    monkeypatch.setattr(packager.sys, "executable", str(fake_py))
    monkeypatch.setattr(packager.shutil, "which", lambda name: "/custom/bin/harbor" if name == "harbor" else None)

    assert packager._find_harbor_bin() == "/custom/bin/harbor"
