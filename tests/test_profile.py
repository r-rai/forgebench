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
    from backend.factory.packager import render_bugfix_environment_dockerfile

    seed = json.loads((ROOT / "seed" / "demo-data.json").read_text(encoding="utf-8"))
    assert click.release_tag == seed["releaseTag"]
    for d in sorted(HARBOR_TASKS_DIR.iterdir()):
        if not (d / "task.toml").is_file():
            continue
        meta = tomllib.loads((d / "task.toml").read_text(encoding="utf-8"))["metadata"]
        if meta["repo"] != click.repo_url:
            continue
        assert meta["base_commit"] == click.base_commit, d.name
        expected_dockerfile = (
            render_bugfix_environment_dockerfile(click)
            if (d / "environment" / "base.patch").is_file()
            else click.render_environment_dockerfile()
        )
        assert (d / "environment" / "Dockerfile").read_text(encoding="utf-8") == expected_dockerfile, d.name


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


def test_profile_packager_byte_identical_for_curated_tasks(click, tmp_path):
    from backend.factory.blueprints import BLUEPRINTS

    pk = packager.HarborPackager(profile=click)
    for bp in BLUEPRINTS.values():
        task_dir = HARBOR_TASKS_DIR / bp.contract.slug
        assert task_dir.is_dir(), f"Missing curated task dir {task_dir}"
        p2p_files = json.loads((task_dir / "tests" / "pass_to_pass.json").read_text(encoding="utf-8"))
        p2p_checksums = json.loads((task_dir / "tests" / "p2p_checksums.json").read_text(encoding="utf-8"))
        integrity = json.loads((task_dir / "tests" / "integrity.json").read_text(encoding="utf-8"))
        out_dir = pk.write_package(
            output_dir=tmp_path,
            blueprint=bp,
            feature_patch=bp.feature_patch,
            test_feature_py=bp.test_feature_py,
            fail_to_pass=bp.fail_to_pass,
            p2p_files=p2p_files,
            p2p_checksums=p2p_checksums,
            integrity=integrity,
        )
        for item in sorted(task_dir.rglob("*")):
            if not item.is_file() or "__pycache__" in item.parts:
                continue
            rel = item.relative_to(task_dir)
            repro = out_dir / rel
            assert repro.is_file(), f"Missing reproduced file {bp.contract.slug}/{rel}"
            assert repro.read_bytes() == item.read_bytes(), f"Byte drift in {bp.contract.slug}/{rel}"


def test_all_profiles_load_cleanly(tmp_path):
    names = available_profiles()
    assert "click" in names
    for name in names:
        prof = load_profile(name)
        assert prof.name == name
        assert len(prof.base_commit) == 40
        assert prof.default_branch
        assert prof.local_clone_path(tmp_path).is_relative_to(tmp_path)
        env_df = prof.render_environment_dockerfile()
        assert prof.clone_url in env_df and prof.base_commit in env_df
        for dep in prof.extra_test_deps:
            assert dep in env_df
        tests_df = prof.render_tests_dockerfile(packager.TESTS_DOCKERFILE)
        for dep in prof.extra_test_deps:
            assert dep in tests_df
        if not prof.extra_test_deps:
            assert tests_df == packager.TESTS_DOCKERFILE
