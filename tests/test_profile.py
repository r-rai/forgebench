"""The click repo profile equals the constants the factory hard-codes today (pivot Step 4).

Wiring the profile into cartographer/verifier/packager must then be a no-op for click.
If the pivot core changes one of these constants, update profiles/click.json with it.
"""

from __future__ import annotations

import json
import pathlib
import tomllib

import pytest

from backend.factory import cartographer, packager
from backend.factory.profile import ProfileError, available_profiles, load_profile

ROOT = pathlib.Path(__file__).resolve().parents[1]
HARBOR_TASKS_DIR = ROOT / "harbor_tasks"


@pytest.fixture(scope="module")
def click():
    return load_profile("click")


def test_profile_matches_base_commit_and_dimension_modules(click):
    assert click.base_commit == cartographer.BASE_COMMIT
    assert click.dimension_modules() == {k: list(v) for k, v in cartographer.DIMENSION_MODULES.items()}
    assert list(click.dimensions) == list(cartographer.DIMENSIONS)


def test_profile_renders_environment_dockerfile_byte_for_byte(click):
    assert click.render_environment_dockerfile() == packager.ENVIRONMENT_DOCKERFILE


def test_profile_matches_every_click_task_package(click):
    seed = json.loads((ROOT / "seed" / "demo-data.json").read_text(encoding="utf-8"))
    assert click.release_tag == seed["releaseTag"]
    for d in sorted(HARBOR_TASKS_DIR.iterdir()):
        if not (d / "task.toml").is_file():
            continue
        meta = tomllib.loads((d / "task.toml").read_text(encoding="utf-8"))["metadata"]
        if meta["repo"] != click.repo_url:
            continue
        assert meta["base_commit"] == click.base_commit, d.name
        assert (d / "environment" / "Dockerfile").read_text(encoding="utf-8") == click.render_environment_dockerfile(), d.name


def test_profile_paths_and_test_command(click, tmp_path):
    assert click.src_root == "src" and click.package == "click"
    assert click.public_api_module == f"{click.src_root}/{click.package}/__init__.py"
    assert click.test_command[-3:] == ("-m", "pytest", "-q")
    assert click.render_test_env(tmp_path) == {"PYTHONPATH": str(tmp_path / "src")}
    assert "tests/typing" in click.excluded_test_dirs
    assert "click" in available_profiles()


def test_profile_validation_rejects_bad_profiles(tmp_path):
    good = json.loads((ROOT / "backend" / "factory" / "profiles" / "click.json").read_text(encoding="utf-8"))
    cases = {
        "short_sha": {**good, "baseCommit": "cf19179"},
        "bad_dim": {**good, "dimensions": {**good["dimensions"], "networking": good["dimensions"]["testing"]}},
        "outside_src": {**good, "dimensions": {"testing": {**good["dimensions"]["testing"], "modules": ["lib/x.py"]}}},
        "no_behaviour": {**good, "dimensions": {"testing": {**good["dimensions"]["testing"], "behaviour": " "}}},
    }
    for name, raw in cases.items():
        (tmp_path / f"{name}.json").write_text(json.dumps(raw), encoding="utf-8")
        with pytest.raises(ProfileError):
            load_profile(name, profiles_dir=tmp_path)
