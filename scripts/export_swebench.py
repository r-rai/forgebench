#!/usr/bin/env python3
"""Export every Harbor task as a SWE-bench-style JSONL row (add-on #3).

Reads the on-disk packages under `harbor_tasks/<slug>/` (any dir with a `task.toml`,
so generated tasks are included on re-run) and writes `exports/forgebench.swebench.jsonl`,
one row per task, sorted by `instance_id`:

- `instance_id`       `<owner>__<repo>-<slug without a leading "<repo>-">`
- `repo`              `owner/name`, parsed from `task.toml` `[metadata].repo`
- `base_commit`       `task.toml` `[metadata].base_commit`
- `patch`             `solution/feature.patch` (the oracle), verbatim
- `test_patch`        a new-file git diff that adds `tests/test_feature.py`
- `problem_statement` `instruction.md`, verbatim
- `FAIL_TO_PASS`      `tests/fail_to_pass.json` (pytest node ids)
- `PASS_TO_PASS`      `tests/pass_to_pass.json` (pytest *file* targets, not node ids: the
                      graders run whole upstream test files; exported as-is)

Lists are emitted as JSON arrays, not JSON-encoded strings.

Usage: python3 scripts/export_swebench.py [--check]
"""

from __future__ import annotations

import json
import pathlib
import sys
import tomllib

ROOT = pathlib.Path(__file__).resolve().parents[1]
HARBOR_TASKS_DIR = ROOT / "harbor_tasks"
OUT = ROOT / "exports" / "forgebench.swebench.jsonl"
TEST_FILE = "tests/test_feature.py"
FIELDS = (
    "instance_id", "repo", "base_commit", "patch", "test_patch",
    "problem_statement", "FAIL_TO_PASS", "PASS_TO_PASS",
)


def task_dirs(harbor_dir: pathlib.Path = HARBOR_TASKS_DIR) -> list[pathlib.Path]:
    return sorted(
        p for p in harbor_dir.iterdir()
        if p.is_dir() and not p.name.startswith(".") and (p / "task.toml").is_file()
    )


def new_file_diff(rel_path: str, content: str) -> str:
    """A `git apply`-able diff that creates `rel_path` with exactly `content`."""
    lines = content.splitlines(keepends=True)
    out = [
        f"diff --git a/{rel_path} b/{rel_path}\n",
        "new file mode 100644\n",
        "--- /dev/null\n",
        f"+++ b/{rel_path}\n",
        f"@@ -0,0 +1,{len(lines)} @@\n",
    ]
    for line in lines:
        if line.endswith("\n"):
            out.append("+" + line)
        else:
            out.append("+" + line + "\n\\ No newline at end of file\n")
    return "".join(out)


def file_from_new_file_diff(diff: str) -> str:
    """Inverse of `new_file_diff` (used by the parity test)."""
    body = diff.split("@@\n", 1)[1]
    text = ""
    for line in body.splitlines(keepends=True):
        if line.startswith("\\ No newline at end of file"):
            text = text[:-1]
        elif line.startswith("+"):
            text += line[1:]
    return text


def repo_slug(repo_url: str) -> str:
    parts = repo_url.rstrip("/").removesuffix(".git").split("/")
    return f"{parts[-2]}/{parts[-1]}"


def build_row(task_dir: pathlib.Path) -> dict:
    meta = tomllib.loads((task_dir / "task.toml").read_text(encoding="utf-8"))["metadata"]
    repo = repo_slug(meta["repo"])
    owner, name = repo.split("/")
    read = lambda rel: (task_dir / rel).read_bytes().decode("utf-8")  # noqa: E731 exact bytes
    row = {
        "instance_id": f"{owner}__{name}-{task_dir.name.removeprefix(name + '-')}",
        "repo": repo,
        "base_commit": meta["base_commit"],
        "patch": read("solution/feature.patch"),
        "test_patch": new_file_diff(TEST_FILE, read(TEST_FILE)),
        "problem_statement": read("instruction.md"),
        "FAIL_TO_PASS": json.loads(read("tests/fail_to_pass.json")),
        "PASS_TO_PASS": json.loads(read("tests/pass_to_pass.json")),
    }
    base_patch_file = task_dir / "environment" / "base.patch"
    if base_patch_file.is_file():
        row["base_patch"] = read("environment/base.patch")
    return row


def render(harbor_dir: pathlib.Path = HARBOR_TASKS_DIR) -> str:
    rows = sorted((build_row(d) for d in task_dirs(harbor_dir)), key=lambda r: r["instance_id"])
    all_fields = (*FIELDS, "base_patch")
    return "".join(json.dumps({k: r[k] for k in all_fields if k in r}, ensure_ascii=False) + "\n" for r in rows)


def main() -> int:
    text = render()
    if "--check" in sys.argv:
        if not OUT.is_file() or OUT.read_text(encoding="utf-8") != text:
            print(f"{OUT.relative_to(ROOT)} is stale; run scripts/export_swebench.py", file=sys.stderr)
            return 1
        return 0
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(text, encoding="utf-8")
    print(f"Wrote {OUT.relative_to(ROOT)} ({text.count(chr(10))} rows)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
