#!/usr/bin/env python3
"""Contamination evidence (add-on #10): search upstream issues + PRs for each task's key symbols.

For every `harbor_tasks/<slug>/` (any dir with a `task.toml`, so generated tasks are
covered on re-run):
1. Candidate names = public names the oracle `solution/feature.patch` adds: `def`/`class`
   names, `self.<attr>` assignments and `from ... import X as X` re-exports.
2. Key symbols = candidates that occur nowhere (as a whole word) under `src/` at the base
   commit of the local mirror `.cache/click` (overrides such as `convert` drop out), minus
   single all-lowercase words such as `json` (too generic to search; recorded as excluded).
3. Each symbol is searched with `gh api --method GET search/issues`, once with `is:issue`
   and once with `is:pr`, as an exact phrase scoped to the upstream repo.

The result is cached in `seed/evidence/contamination.json` with the query string, search
date and hit count. Only number, url, kind, state and creation date of each hit are stored
(no titles or bodies). Tests read the cache only; this script never runs in task tests.

A hit means prior public discussion of that name upstream, not proof of training-data
leakage; a 0 means GitHub search found no issue or PR containing the phrase.

Search API budget: 30 requests/min. The script reads `rate_limit` first, waits for the
reset when the budget is short, sleeps between queries and backs off on 403/429.

Usage: python3 scripts/contamination_search.py [--repo pallets/click] [--sleep 2.5]
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import pathlib
import re
import subprocess
import sys
import time
import tomllib

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

HARBOR_TASKS_DIR = ROOT / "harbor_tasks"
MIRROR = ROOT / ".cache" / "click"
OUT = ROOT / "seed" / "evidence" / "contamination.json"
MAX_HITS_STORED = 10

_DEF_RE = re.compile(r"^\+\s*(?:async\s+)?(?:def|class)\s+([A-Za-z_][A-Za-z0-9_]*)")
_ATTR_RE = re.compile(r"^\+\s*self\.([A-Za-z_][A-Za-z0-9_]*)\s*(?::[^=]+)?=(?!=)")
_EXPORT_RE = re.compile(r"^\+\s*from\s+\S+\s+import\s+([A-Za-z_][A-Za-z0-9_]*)\s+as\s+\1\b")


def task_dirs(harbor_dir: pathlib.Path = HARBOR_TASKS_DIR) -> list[pathlib.Path]:
    return sorted(
        p for p in harbor_dir.iterdir()
        if p.is_dir() and not p.name.startswith(".") and (p / "task.toml").is_file()
    )


def candidate_names(patch: str) -> list[str]:
    """Public names introduced on `+` lines of a unified diff (first-seen order, unique)."""
    seen: dict[str, None] = {}
    for line in patch.splitlines():
        if line.startswith("+++"):
            continue
        for rx in (_DEF_RE, _ATTR_RE, _EXPORT_RE):
            m = rx.match(line)
            if m and not m.group(1).startswith("_"):
                seen.setdefault(m.group(1), None)
    return list(seen)


def is_generic(name: str) -> bool:
    """A single lowercase word (`json`, `history`) matches unrelated discussion."""
    return name.islower() and "_" not in name


def exists_at_base(
    name: str, base_commit: str, mirror: pathlib.Path = MIRROR, src_root: str = "src/"
) -> bool:
    src_arg = src_root.rstrip("/") + "/"
    proc = subprocess.run(
        ["git", "-C", str(mirror), "grep", "-q", "-w", "-e", name, base_commit, "--", src_arg],
        capture_output=True, text=True, timeout=30,
    )
    if proc.returncode not in (0, 1):
        raise RuntimeError(f"git grep failed for {name!r}: {proc.stderr.strip()}")
    return proc.returncode == 0


def _gh_json(args: list[str]) -> dict:
    proc = subprocess.run(["gh", "api", *args], capture_output=True, text=True, timeout=60)
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip() or proc.stdout.strip())
    return json.loads(proc.stdout)


def _wait_for_budget(needed: int) -> None:
    core = _gh_json(["rate_limit"])["resources"]["search"]
    if core["remaining"] < needed:
        wait = max(0, core["reset"] - int(time.time())) + 2
        print(f"search budget {core['remaining']} < {needed}; waiting {wait}s for reset", flush=True)
        time.sleep(wait)


def search(query: str, attempts: int = 4) -> dict:
    for attempt in range(attempts):
        try:
            return _gh_json([
                "--method", "GET", "search/issues",
                "-f", f"q={query}", "-f", f"per_page={MAX_HITS_STORED}",
            ])
        except RuntimeError as exc:
            msg = str(exc).lower()
            if attempt + 1 < attempts and ("rate limit" in msg or "403" in msg or "429" in msg):
                time.sleep(30 * (attempt + 1))
                continue
            raise
    raise AssertionError("unreachable")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--repo", default="", help="Optional fallback owner/name if task.toml has no repo")
    parser.add_argument("--sleep", type=float, default=2.5, help="seconds between search calls")
    parser.add_argument("--refresh", action="store_true", help="Re-query all tasks instead of reusing cached results")
    args = parser.parse_args()

    from backend.factory.profile import load_profile, profile_for_repo_url

    cached_by_slug: dict[str, dict] = {}
    if not args.refresh and OUT.is_file():
        try:
            prev = json.loads(OUT.read_text(encoding="utf-8"))
            prev_repo = prev.get("repo")
            for item in prev.get("tasks", []):
                cached_by_slug[item["slug"]] = {**item, "repo": item.get("repo") or prev_repo}
        except Exception:
            cached_by_slug = {}

    plan = []
    repos_seen: list[str] = []
    for d in task_dirs():
        meta = tomllib.loads((d / "task.toml").read_text(encoding="utf-8"))["metadata"]
        base = meta["base_commit"]
        prof = profile_for_repo_url(str(meta.get("repo") or "")) or load_profile("click")
        task_repo = args.repo or prof.repo_slug
        if task_repo not in repos_seen:
            repos_seen.append(task_repo)
        mirror = prof.local_clone_path(ROOT)
        cands = candidate_names((d / "solution" / "feature.patch").read_text(encoding="utf-8"))
        existing = [c for c in cands if exists_at_base(c, base, mirror=mirror, src_root=prof.src_root)]
        generic = [c for c in cands if c not in existing and is_generic(c)]
        symbols = [c for c in cands if c not in existing and c not in generic]
        cached = cached_by_slug.get(d.name)
        use_cache = (
            cached is not None
            and cached.get("repo") == task_repo
            and cached.get("candidates") == cands
            and cached.get("symbols") == symbols
        )
        plan.append((d.name, task_repo, cands, symbols, existing, generic, cached if use_cache else None))

    total_queries = sum(len(p[3]) * 2 for p in plan if p[6] is None)
    print(f"{len(plan)} tasks across {repos_seen}, {total_queries} live queries ({len(plan) - sum(1 for p in plan if p[6] is None)} cached)", flush=True)
    tasks_out = []
    done = 0
    for slug, task_repo, cands, symbols, existing, generic, cached in plan:
        if cached is not None:
            tasks_out.append({**cached, "repo": task_repo})
            continue
        queries = []
        for sym in symbols:
            for kind, qualifier in (("issue", "is:issue"), ("pr", "is:pr")):
                if done % 25 == 0:
                    _wait_for_budget(min(25, total_queries - done))
                q = f'"{sym}" repo:{task_repo} {qualifier}'
                res = search(q)
                done += 1
                hits = [{
                    "number": it["number"],
                    "url": it["html_url"],
                    "kind": "pr" if "pull_request" in it else "issue",
                    "state": it["state"],
                    "createdAt": it["created_at"],
                } for it in res.get("items", [])[:MAX_HITS_STORED]]
                queries.append({
                    "symbol": sym,
                    "kind": kind,
                    "query": q,
                    "totalCount": res["total_count"],
                    "incompleteResults": res["incomplete_results"],
                    "hits": hits,
                })
                print(f"{slug:<34} {q:<70} {res['total_count']}", flush=True)
                time.sleep(args.sleep)
        tasks_out.append({
            "slug": slug,
            "repo": task_repo,
            "candidates": cands,
            "excludedAsExistingAtBase": existing,
            "excludedAsGeneric": generic,
            "symbols": symbols,
            "queries": queries,
            "totalHits": sum(q["totalCount"] for q in queries),
        })

    payload = {
        "generatedBy": "scripts/contamination_search.py",
        "searchedAt": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat(),
        "repo": repos_seen[0] if repos_seen else (args.repo or "pallets/click"),
        "repos": repos_seen,
        "endpoint": "GET /search/issues (gh api), exact-phrase query, is:issue and is:pr",
        "maxHitsStored": MAX_HITS_STORED,
        "interpretation": "hits = prior public upstream discussion of the name, not proof of training-data leakage",
        "tasks": tasks_out,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    for t in tasks_out:
        print(f"{t['slug']:<34} symbols={len(t['symbols'])} hits={t['totalHits']}")
    print(f"Wrote {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
