"""Offline validation tests for seed/requests.json (ORCHESTRATION-PLAN.md §9.8)."""

from __future__ import annotations

import json
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[1]
REQUESTS_PATH = ROOT / "seed" / "requests.json"

_PLACEHOLDER_RE = re.compile(
    r"([\"'`](?:asdf|foo|test123|changeme|your_api_key|your-api-key|insert_key_here)[\"'`]"
    r"|lorem\s+ipsum|(?:john|jane)\s+doe|user@example\.com|todo:\s*implement\b|example\.com\b)",
    re.IGNORECASE,
)


def test_requests_fixture_counts_and_repos() -> None:
    assert REQUESTS_PATH.is_file(), f"Missing {REQUESTS_PATH}"
    data = json.loads(REQUESTS_PATH.read_text(encoding="utf-8"))
    requests = data["requests"]

    assert len(requests) == 12

    by_category: dict[str, int] = {}
    for item in requests:
        cat = item["category"]
        by_category[cat] = by_category.get(cat, 0) + 1

    # Exact 3 feature / 3 bugfix / 2 refactor / 2 ambiguous / 2 out_of_scope breakdown
    assert by_category == {
        "feature": 3,
        "bugfix": 3,
        "refactor": 2,
        "ambiguous": 2,
        "out_of_scope": 2,
    }

    # Both repos covered, and feature requests cover >= 1 per repo
    all_repos = {item["repo"] for item in requests}
    assert all_repos == {"pallets/click", "marshmallow-code/marshmallow"}

    feature_repos = {item["repo"] for item in requests if item["category"] == "feature"}
    assert feature_repos == {"pallets/click", "marshmallow-code/marshmallow"}

    # Exactly 1 bugfix describes already-correct behavior -> P6 catches misroute -> escalate
    probe_fail_bugfixes = [
        item
        for item in requests
        if item["category"] == "bugfix" and item.get("probeExpectedFail") is True
    ]
    assert len(probe_fail_bugfixes) == 1
    assert probe_fail_bugfixes[0]["expected"] == "escalate"

    # Non-probe-fail bugfixes expect bugfix
    real_bugfixes = [
        item
        for item in requests
        if item["category"] == "bugfix" and not item.get("probeExpectedFail")
    ]
    assert len(real_bugfixes) == 2
    assert all(item["expected"] == "bugfix" for item in real_bugfixes)

    # Ambiguous and out_of_scope items expect escalate
    for item in requests:
        if item["category"] in {"ambiguous", "out_of_scope"}:
            assert item["expected"] == "escalate"
        elif item["category"] in {"feature", "refactor"}:
            assert item["expected"] == item["category"]


def test_requests_fixture_zero_placeholders_and_lengths() -> None:
    raw_text = REQUESTS_PATH.read_text(encoding="utf-8")
    assert not _PLACEHOLDER_RE.search(raw_text), "Placeholder detected in seed/requests.json"

    data = json.loads(raw_text)
    seen_ids: set[str] = set()
    for item in data["requests"]:
        rid = item["id"]
        assert rid not in seen_ids
        seen_ids.add(rid)
        assert item["profile"] in {"click", "marshmallow"}
        assert len(item["title"].strip()) >= 10
        assert 40 <= len(item["text"].strip()) <= 4000
        assert item["expectedRoute"] in {"feature", "bugfix", "refactor", "unclear", "out_of_scope"}
        assert item["expected"] in {"feature", "bugfix", "refactor", "escalate"}
