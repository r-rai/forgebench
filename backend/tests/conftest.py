"""Pytest session setup for ForgeBench backend tests (R1: on-demand .cache repo clones)."""

from __future__ import annotations

import os
import pathlib
import shutil
import subprocess

import pytest

ROOT_DIR = pathlib.Path(__file__).resolve().parents[2]
CACHE_DIR = ROOT_DIR / ".cache"

PINNED_TARGET_REPOS: dict[str, tuple[str, str]] = {
    "click": (
        "https://github.com/pallets/click.git",
        "cf19179e8e2fd54c601378cec9e0d21bb12b6fb1",
    ),
    "marshmallow": (
        "https://github.com/marshmallow-code/marshmallow.git",
        "a38b7f6842042e65fd1a485ed152ca99f87880c0",
    ),
}

_UNAVAILABLE_REPOS: dict[str, str] = {}
_CACHE_INITIALIZED = False

_CLICK_CACHE_TESTS = {
    "test_cartographer_ast_and_upstream_guard",
    "test_sha256_p2p_integrity_and_packager_output",
    "test_head_0_contract_gates_and_dedupe",
    "test_concurrent_worktree_verifier_creation",
    "test_v3_edit_block_candidate_eval_apply_and_errors",
    "test_fb_structure_helpers_on_real_click_module",
    "test_detect_smells_click_and_marshmallow_and_seen_sites",
    "test_compute_code_metrics_and_refactor_deltas_and_helper_p2p_mutations",
    "test_refactor_contract_gate_specialist_precondition_and_packager_roundtrip",
}

_MARSHMALLOW_CACHE_TESTS = {
    "test_detect_smells_click_and_marshmallow_and_seen_sites",
    "test_read_module_excerpts_with_base_patch_shows_buggy_not_clean_and_g2_blocks_reference",
    "test_bugfix_specialist_orchestrator_offline_and_replay_and_downstream_scripts",
}


def _clean_git_env() -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env["GIT_TERMINAL_PROMPT"] = "0"
    return env


def _ensure_repo_clone(name: str, url: str, sha: str) -> bool:
    target = CACHE_DIR / name
    if (target / ".git").exists():
        return True
    if target.exists():
        shutil.rmtree(target, ignore_errors=True)
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    env = _clean_git_env()
    try:
        subprocess.run(
            ["git", "clone", "--quiet", url, str(target)],
            check=True,
            capture_output=True,
            text=True,
            timeout=120,
            env=env,
        )
        subprocess.run(
            ["git", "-C", str(target), "checkout", "--quiet", sha],
            check=True,
            capture_output=True,
            text=True,
            timeout=60,
            env=env,
        )
        return True
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired, OSError) as exc:
        shutil.rmtree(target, ignore_errors=True)
        detail = ""
        if isinstance(exc, subprocess.CalledProcessError):
            detail = (exc.stderr or exc.stdout or "").strip()
        _UNAVAILABLE_REPOS[name] = detail or str(exc)
        return False


def ensure_cached_target_repos() -> None:
    global _CACHE_INITIALIZED
    if _CACHE_INITIALIZED:
        return
    _CACHE_INITIALIZED = True
    for name, (url, sha) in PINNED_TARGET_REPOS.items():
        _ensure_repo_clone(name, url, sha)


@pytest.fixture(scope="session", autouse=True)
def _ensure_cached_target_repos_fixture() -> None:
    ensure_cached_target_repos()


def pytest_runtest_setup(item: pytest.Item) -> None:
    ensure_cached_target_repos()
    if not _UNAVAILABLE_REPOS:
        return
    test_name = item.originalname or item.name
    if "click" in _UNAVAILABLE_REPOS and test_name in _CLICK_CACHE_TESTS:
        pytest.skip(f"network unavailable to clone .cache/click: {_UNAVAILABLE_REPOS['click']}")
    if "marshmallow" in _UNAVAILABLE_REPOS and test_name in _MARSHMALLOW_CACHE_TESTS:
        pytest.skip(
            f"network unavailable to clone .cache/marshmallow: {_UNAVAILABLE_REPOS['marshmallow']}"
        )
