"""G6 OTel GenAI trace spans and G11 tamper-evident hash-chained ledger."""

from __future__ import annotations

import copy
import hashlib
import json
import uuid
from datetime import datetime, timezone
from typing import Any

GENESIS_HASH = "0" * 64
VALID_STATUSES: tuple[str, ...] = (
    "draft",
    "gated",
    "judged",
    "accepted",
    "published",
    "quarantined",
)
_ALLOWED_TRANSITIONS: dict[str, frozenset[str]] = {
    "draft": frozenset({"gated", "quarantined"}),
    "gated": frozenset({"judged", "accepted", "quarantined"}),
    "judged": frozenset({"accepted", "gated", "quarantined"}),
    "accepted": frozenset({"published", "quarantined"}),
    "published": frozenset({"quarantined"}),
    "quarantined": frozenset({"quarantined"}),
}


def canonical_json(obj: Any) -> str:
    """Serialize obj deterministically for hashing."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"))


def compute_event_hash(event: dict[str, Any]) -> str:
    """Compute SHA-256 of canonical JSON of event without the 'hash' key."""
    payload = {k: v for k, v in event.items() if k != "hash"}
    return hashlib.sha256(canonical_json(payload).encode("utf-8")).hexdigest()


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def make_trace_span(
    *,
    trace_id: str,
    span_id: str | None = None,
    parent_span_id: str | None = None,
    name: str,
    start_time: str | None = None,
    end_time: str | None = None,
    model: str | None = None,
    input_tokens: int = 0,
    output_tokens: int = 0,
    policy_rule: str | None = None,
    cost_usd: float = 0.0,
    mode: str | None = None,
    extra_attributes: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build an OTel GenAI-compatible trace span dictionary (no external tracing SDK)."""
    now = _utc_now_iso()
    attrs: dict[str, Any] = {
        "gen_ai.request.model": model or "",
        "gen_ai.usage.input_tokens": int(input_tokens),
        "gen_ai.usage.output_tokens": int(output_tokens),
        "forgebench.policy_rule": policy_rule or "",
        "forgebench.cost_usd": round(float(cost_usd), 6),
        "forgebench.mode": mode or "enforce",
    }
    if extra_attributes:
        attrs.update(extra_attributes)
    return {
        "traceId": trace_id,
        "spanId": span_id or uuid.uuid4().hex[:16],
        "parentSpanId": parent_span_id,
        "name": name,
        "startTime": start_time or now,
        "endTime": end_time or now,
        "attributes": attrs,
    }


def create_ledger_header(
    *,
    run_id: str | None = None,
    profile: str = "click",
    repo: str = "pallets/click",
    base_commit: str = "",
    mode: str = "orchestrated",
    modes: dict[str, Any] | None = None,
    modes_sha256_hex: str | None = None,
    rubric_sha256: str | None = None,
    trace_id: str | None = None,
) -> dict[str, Any]:
    """Create a schemaVersion=2 ledger header with empty hash-chained events."""
    rid = run_id or f"run-{uuid.uuid4().hex[:12]}"
    tid = trace_id or uuid.uuid4().hex
    resolved_modes = copy.deepcopy(modes) if modes is not None else {}
    if modes_sha256_hex is None and resolved_modes:
        modes_sha256_hex = hashlib.sha256(canonical_json(resolved_modes).encode("utf-8")).hexdigest()

    return {
        "schemaVersion": 2,
        "runId": rid,
        "traceId": tid,
        "recordedAt": _utc_now_iso(),
        "mode": mode,
        "profile": profile,
        "repo": repo,
        "baseCommit": base_commit,
        "modes": resolved_modes.get("rules", {}) if "rules" in resolved_modes else resolved_modes,
        "guards": resolved_modes.get("guards", {}),
        "judgeModes": resolved_modes.get("judgeModes", {}),
        "modesSha256": modes_sha256_hex or "",
        "limits": resolved_modes.get("limits", {}),
        "roleProviders": resolved_modes.get("roleProviders", {}),
        "rubricSha256": rubric_sha256 or "",
        "minimaxCostUsd": 0.0,
        "geminiCostUsd": 0.0,
        "groqCostUsd": 0.0,
        "totalCostUsd": 0.0,
        "headHash": GENESIS_HASH,
        "entries": [],
        "events": [],
    }


def append_event(ledger: dict[str, Any], event: dict[str, Any]) -> dict[str, Any]:
    """Append an event to a schemaVersion=2 ledger, updating its SHA-256 hash chain."""
    if ledger.get("schemaVersion") != 2:
        raise ValueError(f"Expected schemaVersion=2 ledger, got {ledger.get('schemaVersion')!r}")

    events = ledger.setdefault("events", [])
    seq = len(events) + 1
    ev = copy.deepcopy(event)
    ev.setdefault("seq", seq)
    ev.setdefault("traceId", ledger.get("traceId") or ledger.get("runId") or "")
    ev.setdefault("spanId", f"{seq:016x}")
    ev.setdefault("parentSpanId", None)
    now = _utc_now_iso()
    ev.setdefault("startTime", now)
    ev.setdefault("endTime", ev["startTime"])

    if "attributes" not in ev or not isinstance(ev["attributes"], dict):
        ev["attributes"] = {
            "gen_ai.request.model": ev.get("model") or "",
            "gen_ai.usage.input_tokens": int((ev.get("tokens") or {}).get("input", 0) if isinstance(ev.get("tokens"), dict) else 0),
            "gen_ai.usage.output_tokens": int((ev.get("tokens") or {}).get("output", 0) if isinstance(ev.get("tokens"), dict) else 0),
            "forgebench.policy_rule": ev.get("policyRule") or "",
            "forgebench.cost_usd": round(float(ev.get("costUsd") or 0.0), 6),
            "forgebench.mode": ev.get("mode") or "enforce",
        }
    if "name" not in ev:
        agent = ev.get("agent") or "orchestrator"
        rule = ev.get("policyRule")
        ev["name"] = f"decide {rule}" if agent == "orchestrator" and rule else f"invoke_agent {agent}"

    prev_hash = ledger.get("headHash") or (events[-1]["hash"] if events else GENESIS_HASH)
    ev["prevHash"] = prev_hash
    ev.pop("hash", None)
    ev_hash = compute_event_hash(ev)
    ev["hash"] = ev_hash

    events.append(ev)
    ledger["headHash"] = ev_hash

    # Accumulate provider-specific costs when present on the event
    cost = float(ev.get("costUsd") or 0.0)
    if cost > 0:
        provider = str(ev.get("provider") or "").lower()
        if provider == "gemini":
            ledger["geminiCostUsd"] = round(float(ledger.get("geminiCostUsd") or 0.0) + cost, 6)
        elif provider == "groq":
            ledger["groqCostUsd"] = round(float(ledger.get("groqCostUsd") or 0.0) + cost, 6)
        elif provider == "minimax":
            ledger["minimaxCostUsd"] = round(float(ledger.get("minimaxCostUsd") or 0.0) + cost, 6)
        elif provider in ("openai", "anthropic"):
            key = f"{provider}CostUsd"
            ledger[key] = round(float(ledger.get(key) or 0.0) + cost, 6)
        ledger["totalCostUsd"] = round(float(ledger.get("totalCostUsd") or 0.0) + cost, 6)

    return ev


def verify_ledger(ledger: dict[str, Any]) -> tuple[bool, list[str]]:
    """Verify schemaVersion=2 hash chain and headHash integrity."""
    errors: list[str] = []
    if not isinstance(ledger, dict):
        return False, ["ledger must be a dict"]
    if ledger.get("schemaVersion") != 2:
        errors.append(f"unsupported schemaVersion {ledger.get('schemaVersion')!r} (expected 2)")
        return False, errors

    events = ledger.get("events")
    if not isinstance(events, list):
        errors.append("ledger 'events' must be a list")
        return False, errors

    if not events:
        head = ledger.get("headHash")
        if head not in (None, "", GENESIS_HASH):
            errors.append(f"empty ledger has unexpected headHash {head!r}")
        return len(errors) == 0, errors

    expected_prev = ledger.get("initialPrevHash")
    for idx, ev in enumerate(events):
        if not isinstance(ev, dict):
            errors.append(f"event[{idx}] is not a dict")
            continue
        prev_h = ev.get("prevHash")
        actual_h = ev.get("hash")
        if not isinstance(prev_h, str):
            errors.append(f"event[{idx}] missing string prevHash")
        if not isinstance(actual_h, str) or len(actual_h) != 64:
            errors.append(f"event[{idx}] missing 64-char sha256 hash")
        if idx == 0:
            if expected_prev is not None and prev_h != expected_prev:
                errors.append(f"event[0] prevHash {prev_h!r} != expected {expected_prev!r}")
            elif expected_prev is None and prev_h not in (GENESIS_HASH, "", "GENESIS"):
                errors.append(f"event[0] invalid genesis prevHash {prev_h!r}")
        else:
            prev_event_hash = events[idx - 1].get("hash")
            if prev_h != prev_event_hash:
                errors.append(
                    f"event[{idx}] prevHash {prev_h!r} != event[{idx - 1}].hash {prev_event_hash!r}"
                )

        computed = compute_event_hash(ev)
        if actual_h != computed:
            errors.append(f"event[{idx}] hash mismatch: stored {actual_h!r} != computed {computed!r}")

    last_hash = events[-1].get("hash") if isinstance(events[-1], dict) else None
    if ledger.get("headHash") != last_hash:
        errors.append(
            f"ledger headHash {ledger.get('headHash')!r} != last event hash {last_hash!r}"
        )

    return len(errors) == 0, errors


def can_transition_status(current: str, target: str) -> bool:
    """Return True if lifecycle transition current -> target is valid per G11."""
    if current not in VALID_STATUSES or target not in VALID_STATUSES:
        return False
    return target in _ALLOWED_TRANSITIONS.get(current, frozenset())
