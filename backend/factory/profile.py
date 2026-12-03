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
    local_clone: str | None = None
    default_branch: str = "main"
    extra_test_deps: tuple[str, ...] = ()

    @property
    def repo_slug(self) -> str:
        parts = self.repo_url.rstrip("/").removesuffix(".git").split("/")
        return f"{parts[-2]}/{parts[-1]}" if len(parts) >= 2 else self.name

    def local_clone_path(self, root_dir: pathlib.Path) -> pathlib.Path:
        if self.local_clone:
            return root_dir / self.local_clone
        return root_dir / ".cache" / self.name

    def dimension_modules(self) -> dict[str, list[str]]:
        return {dim: list(d.modules) for dim, d in self.dimensions.items()}

    def render_environment_dockerfile(self) -> str:
        extra = (" " + " ".join(self.extra_test_deps)) if self.extra_test_deps else ""
        if "${extra_test_deps}" in self.environment_dockerfile_template:
            return string.Template(self.environment_dockerfile_template).substitute(
                python_version=self.python_version,
                clone_url=self.clone_url,
                base_commit=self.base_commit,
                pytest_version=self.pytest_version,
                extra_test_deps=extra.strip(),
            )
        rendered = string.Template(self.environment_dockerfile_template).substitute(
            python_version=self.python_version,
            clone_url=self.clone_url,
            base_commit=self.base_commit,
            pytest_version=self.pytest_version,
        )
        if not extra:
            return rendered
        lines = rendered.splitlines(keepends=True)
        out: list[str] = []
        injected = False
        for ln in lines:
            if not injected and "pip install" in ln and "pytest==" in ln:
                stripped = ln.rstrip("\r\n")
                ending = ln[len(stripped):]
                out.append(f"{stripped}{extra}{ending}")
                injected = True
            else:
                out.append(ln)
        return "".join(out)

    def render_tests_dockerfile(self, base_template: str) -> str:
        if not self.extra_test_deps:
            return base_template
        dep_names = {
            d.split("==", 1)[0].split(">=", 1)[0].split("<=", 1)[0].strip().lower(): d
            for d in self.extra_test_deps
        }
        lines = base_template.splitlines(keepends=True)
        out: list[str] = []
        injected = False
        for ln in lines:
            if not injected and "pip install" in ln and "pytest==" in ln:
                stripped = ln.rstrip("\r\n")
                ending = ln[len(stripped):]
                leading = stripped[: len(stripped) - len(stripped.lstrip())]
                tokens = stripped.split()
                replaced: list[str] = []
                used: set[str] = set()
                for tok in tokens:
                    pkg_key = tok.split("==", 1)[0].split(">=", 1)[0].split("<=", 1)[0].strip().lower()
                    if pkg_key in dep_names:
                        replaced.append(dep_names[pkg_key])
                        used.add(pkg_key)
                    else:
                        replaced.append(tok)
                for dep in self.extra_test_deps:
                    pkg_key = dep.split("==", 1)[0].split(">=", 1)[0].split("<=", 1)[0].strip().lower()
                    if pkg_key not in used:
                        replaced.append(dep)
                out.append(leading + " ".join(replaced) + ending)
                injected = True
            else:
                out.append(ln)
        return "".join(out)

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
        local_clone=raw.get("localClone"),
        default_branch=raw.get("defaultBranch") or "main",
        extra_test_deps=tuple(raw.get("extraTestDeps") or ()),
    )


def available_profiles(profiles_dir: pathlib.Path = PROFILES_DIR) -> list[str]:
    return sorted(p.stem for p in profiles_dir.glob("*.json"))


def _norm_repo_url(url: str) -> str:
    return url.strip().rstrip("/").removesuffix(".git").lower()


def profile_for_repo_url(
    repo_url: str, profiles_dir: pathlib.Path = PROFILES_DIR
) -> RepoProfile | None:
    target = _norm_repo_url(repo_url)
    for name in available_profiles(profiles_dir):
        prof = load_profile(name, profiles_dir=profiles_dir)
        if _norm_repo_url(prof.repo_url) == target or prof.repo_slug.lower() == target:
            return prof
    return None
