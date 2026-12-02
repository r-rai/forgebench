"""Repo profile (pivot Step 4): everything repo-specific the factory needs, as data.

`profiles/<name>.json` holds the repo URL, base commit, source root, package, test
command, dimension -> modules + behaviour-family descriptions, and the environment
Dockerfile template. This module only loads and validates it. It is NOT wired into the
cartographer, verifier, packager or prompts yet; `tests/test_profile.py` pins it to the
constants those modules use today so the later wiring is a no-op for click.
"""

from __future__ import annotations

import json
import pathlib
import string
import typing
from dataclasses import dataclass, field

from backend.app.schemas import VariationDimension

PROFILES_DIR = pathlib.Path(__file__).resolve().parent / "profiles"
_KNOWN_DIMENSIONS: frozenset[str] = frozenset(typing.get_args(VariationDimension))


@dataclass(frozen=True)
class DimensionProfile:
    subsystem: str
    modules: tuple[str, ...]
    behaviour: str


@dataclass(frozen=True)
class RepoProfile:
    name: str
    language: str
    repo_url: str
    clone_url: str
    release_tag: str
    base_commit: str
    src_root: str
    package: str
    public_api_module: str
    tests_root: str
    excluded_test_dirs: tuple[str, ...]
    test_command: tuple[str, ...]
    test_env: dict[str, str]
    python_version: str
    pytest_version: str
    environment_dockerfile_template: str
    dimensions: dict[str, DimensionProfile] = field(default_factory=dict)

    def dimension_modules(self) -> dict[str, list[str]]:
        return {dim: list(d.modules) for dim, d in self.dimensions.items()}

    def render_environment_dockerfile(self) -> str:
        return string.Template(self.environment_dockerfile_template).substitute(
            python_version=self.python_version,
            clone_url=self.clone_url,
            base_commit=self.base_commit,
            pytest_version=self.pytest_version,
        )

    def render_test_env(self, worktree: pathlib.Path) -> dict[str, str]:
        return {k: string.Template(v).substitute(worktree=str(worktree)) for k, v in self.test_env.items()}


class ProfileError(ValueError):
    pass


def _validate(raw: dict, source: pathlib.Path) -> None:
    def fail(msg: str) -> typing.NoReturn:
        raise ProfileError(f"{source.name}: {msg}")

    if raw.get("profileVersion") != 1:
        fail(f"unsupported profileVersion {raw.get('profileVersion')!r}")
    commit = raw.get("baseCommit", "")
    if len(commit) != 40 or any(c not in "0123456789abcdef" for c in commit):
        fail("baseCommit must be a full 40-char lowercase SHA")
    src_root = raw["srcRoot"].rstrip("/") + "/"
    if not raw["publicApiModule"].startswith(src_root):
        fail("publicApiModule must live under srcRoot")
    dims = raw.get("dimensions") or {}
    if not dims:
        fail("at least one dimension is required")
    unknown = set(dims) - _KNOWN_DIMENSIONS
    if unknown:
        fail(f"unknown dimensions {sorted(unknown)}; allowed {sorted(_KNOWN_DIMENSIONS)}")
    for dim, d in dims.items():
        if not d.get("modules"):
            fail(f"dimension {dim!r} has no modules")
        bad = [m for m in d["modules"] if not m.startswith(src_root)]
        if bad:
            fail(f"dimension {dim!r} modules outside srcRoot: {bad}")
        if not d.get("behaviour", "").strip():
            fail(f"dimension {dim!r} needs a behaviour description")


def load_profile(name: str = "click", profiles_dir: pathlib.Path = PROFILES_DIR) -> RepoProfile:
    source = profiles_dir / f"{name}.json"
    raw = json.loads(source.read_text(encoding="utf-8"))
    _validate(raw, source)
    dockerfile = raw["environmentDockerfile"]
    return RepoProfile(
        name=raw["name"],
        language=raw["language"],
        repo_url=raw["repoUrl"],
        clone_url=raw["cloneUrl"],
        release_tag=raw["releaseTag"],
        base_commit=raw["baseCommit"],
        src_root=raw["srcRoot"],
        package=raw["package"],
        public_api_module=raw["publicApiModule"],
        tests_root=raw["testsRoot"],
        excluded_test_dirs=tuple(raw.get("excludedTestDirs", [])),
        test_command=tuple(raw["testCommand"]),
        test_env=dict(raw.get("testEnv", {})),
        python_version=raw["pythonVersion"],
        pytest_version=raw["pytestVersion"],
        environment_dockerfile_template="\n".join(dockerfile) if isinstance(dockerfile, list) else dockerfile,
        dimensions={
            dim: DimensionProfile(subsystem=d["subsystem"], modules=tuple(d["modules"]), behaviour=d["behaviour"])
            for dim, d in raw["dimensions"].items()
        },
    )


def available_profiles(profiles_dir: pathlib.Path = PROFILES_DIR) -> list[str]:
    return sorted(p.stem for p in profiles_dir.glob("*.json"))
