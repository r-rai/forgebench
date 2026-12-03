# `review.json` schema (`forgebench.review/v1`)

The Studio's **Human Review Queue** (add-on #8) records one accept/reject decision per task.
Decisions are stored only in the reviewer's browser (`localStorage` key `forgebench.review.v1`),
so the hosted replay needs no server writes. The **review.json** button downloads them in the
format below. The planned `generate --feedback review.json` CLI flag (pivot core) consumes this
file. The reference implementation is `frontend/src/lib/review.ts`.

## Top level

| Field | Type | Meaning |
| :--- | :--- | :--- |
| `schema` | `"forgebench.review/v1"` | Format version. Consumers must reject other values. |
| `exportedAt` | ISO-8601 UTC string | When the file was downloaded. |
| `baseCommit` | string (40-hex SHA) | Upstream base commit the reviewed tasks target. |
| `decisions` | `Decision[]` | One entry per reviewed task, sorted by `slug`. Unreviewed tasks are absent. |
| `escalations` | `EscalationDecision[]` (optional) | Additive queue of human decisions on orchestrated escalations (`forgebench.review/v1`). Existing `decisions[]` consumers ignore it. |

## `Decision`

| Field | Type | Meaning |
| :--- | :--- | :--- |
| `slug` | string | `harbor_tasks/<slug>/` directory name. Unique within the file. |
| `taskId` | string | Studio task id (`TaskPackageSummary.taskId`). |
| `decision` | `"accept"` \| `"reject"` | Reviewer verdict. |
| `reasonCode` | string enum, see below | Must belong to the list for that `decision`. |
| `note` | string (≤ 280 chars, trimmed, may be empty) | Free-text rationale. |
| `decidedAt` | ISO-8601 UTC string | When the decision was saved. |

## Reason codes

| `decision` | `reasonCode` | Meaning |
| :--- | :--- | :--- |
| accept | `meets_bar` | Ship as is. |
| accept | `accept_with_edits` | Ship after small instruction or test edits. |
| reject | `underspecified` | The instruction does not pin a behaviour the tests assert. |
| reject | `too_easy` | Solved trivially (for example at every reasoning level). |
| reject | `too_hard_format_only` | Unsolved only because candidate patches do not apply. |
| reject | `duplicate_behavior` | Overlaps another task's behaviour (see the orthogonality grid). |
| reject | `leaks_solution` | The instruction reveals implementation details. |
| reject | `flaky_or_brittle_tests` | Tests are non-deterministic or over-specified. |
| reject | `upstream_contaminated` | The feature is already discussed or implemented upstream (see contamination hits). |
| reject | `other` | Anything else. Explain in `note`. |

## `EscalationDecision` (additive `escalations[]` for `resume`)

Consumed by `python3 -m backend.cli resume --review review.json --ledger <ledger.json>` (`ORCHESTRATION-PLAN.md` §12.x). Every `resume` action appends a hash-chained ledger event with `agent: "human"`.

| Field | Type | Meaning |
| :--- | :--- | :--- |
| `escalationId` | string | Unique escalation identifier within `escalations[]`. |
| `itemId` | string | Request or ledger item identifier (`req-09`, task slug, etc.). |
| `reason` | string | Escalation trigger (`needs_clarification`, `misroute`, `judge_split`, `advisory_reject`, `type_unsupported`, `retrieval_disagrees`, `human_approval_required`). |
| `decision` | `"accept"` \| `"reject"` \| `"reroute"` \| `"clarify"` | Human action. |
| `rerouteType` | `"feature"` \| `"bugfix"` \| `"refactor"` (optional) | Required when `decision` is `"reroute"`. |
| `clarification` | string (`<= 280` chars, optional) | Required when `decision` is `"clarify"`; runs through `G4` `check_input` before restarting from the Router. |
| `note` | string (`<= 280` chars, trimmed, may be empty) | Free-text rationale. |
| `decidedAt` | ISO-8601 UTC string | When the escalation decision was recorded. |

**`resume` enforcement rules:**
- `accept`: re-checks the deterministic gate report first and **refuses** if any gate failed (`P1` gate veto); otherwise packages the task.
- `reject`: records negative feedback into repo-scoped memory (`seed/memory/<profile>.json`).
- `reroute`: dispatches the specialist matching `rerouteType`.
- `clarify`: validates `clarification` via `check_input`, appends it to the request, and restarts from the Router.

## Example

```json
{
  "schema": "forgebench.review/v1",
  "exportedAt": "2026-12-03T11:00:00.000Z",
  "baseCommit": "cf19179e8e2fd54c601378cec9e0d21bb12b6fb1",
  "decisions": [
    {
      "slug": "click-grouped-help-sections",
      "taskId": "click-grouped-help-sections-03",
      "decision": "reject",
      "reasonCode": "too_hard_format_only",
      "note": "0/4 levels, every failure was a malformed patch",
      "decidedAt": "2026-12-03T10:58:12.000Z"
    },
    {
      "slug": "click-mutex-option-groups",
      "taskId": "click-mutex-option-groups-01",
      "decision": "accept",
      "reasonCode": "meets_bar",
      "note": "",
      "decidedAt": "2026-12-03T10:57:40.000Z"
    }
  ],
  "escalations": [
    {
      "escalationId": "esc-req-09-01",
      "itemId": "req-09",
      "reason": "needs_clarification",
      "decision": "clarify",
      "clarification": "Treat mistyped flags as a feature: add a Command.suggest_commands boolean flag defaulting to True.",
      "note": "Confirmed with product owner in triage.",
      "decidedAt": "2026-12-04T00:35:00.000Z"
    }
  ]
}
```

Loading is strict: entries in `localStorage` with an unknown `decision` or a `reasonCode` that does not belong to it are dropped.
