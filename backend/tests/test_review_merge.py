"""Regression: a new factory run must merge into review.json, not overwrite earlier escalations (S12 lost esc-prop-05)."""

from __future__ import annotations

from backend.cli import merge_review_payload

BASE = "cf19179e8e2fd54c601378cec9e0d21bb12b6fb1"


def _esc(item: str, slug: str, decision: str | None = None) -> dict:
    return {
        "escalationId": f"esc-{item}",
        "itemId": item,
        "slug": slug,
        "taskType": "feature",
        "policyRule": "P10",
        "reason": "revise_unavailable_revise",
        "decision": decision,
        "note": "escalated",
        "decidedAt": None,
    }


def _existing(*escalations: dict, decisions: list | None = None) -> dict:
    return {
        "schema": "forgebench.review/v1",
        "exportedAt": "2026-12-04T21:00:44+00:00",
        "baseCommit": BASE,
        "decisions": decisions or [],
        "escalations": list(escalations),
    }


def test_new_run_keeps_prior_escalations_and_decisions() -> None:
    prior = _existing(
        _esc("prop-05", "click-result-exit-exception-assertions"),
        decisions=[{"itemId": "prop-02", "decision": "reject"}],
    )
    out = merge_review_payload(
        prior,
        [_esc("prop-10", "click-result-exit-code-assertions")],
        run_id="run-19ba5327c08b",
        base_commit=BASE,
        exported_at="2026-12-05T15:15:43+00:00",
    )
    assert [e["escalationId"] for e in out["escalations"]] == ["esc-prop-05", "esc-prop-10"]
    assert out["decisions"] == [{"itemId": "prop-02", "decision": "reject"}]
    assert out["escalations"][1]["runId"] == "run-19ba5327c08b"


def test_colliding_item_id_from_another_run_gets_run_scoped_id() -> None:
    prior = _existing(_esc("prop-10", "click-result-exit-code-assertions"))
    out = merge_review_payload(
        prior,
        [_esc("prop-10", "click-some-other-feature")],
        run_id="run-abcdef123456",
        base_commit=BASE,
        exported_at="2026-12-06T00:00:00+00:00",
    )
    ids = [e["escalationId"] for e in out["escalations"]]
    assert ids == ["esc-prop-10", "esc-prop-10-abcdef"]
    assert len(set(ids)) == 2


def test_same_slug_reexport_replaces_only_undecided_entry() -> None:
    undecided = merge_review_payload(
        _existing(_esc("prop-10", "click-result-exit-code-assertions")),
        [{**_esc("prop-10", "click-result-exit-code-assertions"), "note": "re-exported"}],
        run_id="run-19ba5327c08b",
        base_commit=BASE,
        exported_at="t",
    )
    assert len(undecided["escalations"]) == 1
    assert undecided["escalations"][0]["note"] == "re-exported"

    decided = merge_review_payload(
        _existing(_esc("prop-10", "click-result-exit-code-assertions", decision="accept")),
        [{**_esc("prop-10", "click-result-exit-code-assertions"), "note": "re-exported"}],
        run_id="run-19ba5327c08b",
        base_commit=BASE,
        exported_at="t",
    )
    assert decided["escalations"][0]["decision"] == "accept"
    assert decided["escalations"][0]["note"] == "escalated"


def test_missing_or_foreign_file_starts_fresh() -> None:
    out = merge_review_payload(
        {"schema": "something-else", "escalations": [_esc("prop-01", "x")]},
        [_esc("prop-10", "click-result-exit-code-assertions")],
        run_id="",
        base_commit=BASE,
        exported_at="t",
    )
    assert [e["escalationId"] for e in out["escalations"]] == ["esc-prop-10"]
    assert out["baseCommit"] == BASE
