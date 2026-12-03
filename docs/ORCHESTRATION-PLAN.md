# ForgeBench Orchestration Plan: Router → Specialists → Gates → Judge → Human

**Owner:** Antigravity. This is an **amendment to `docs/TASK-TYPES-PLAN.md`**, not a second pipeline. It adds sections 8.10, 9.6–9.8 and 12.x to the existing workstreams and replaces that plan's cut order and "Done when". Build one loop only: the orchestrator below **drives** the workers TASK-TYPES-PLAN already defines.

**Budget:** inside the approved **$12** cap, split into sub-caps (see "Budget" below). Judge and router calls are charged to the run that triggers them.

## Why
- Today the factory runs on a fixed proposal schedule. A company would use it the other way round: **someone files a request in business language, and the factory decides what kind of task it is, builds it, checks it and hands it on or asks a person.**
- This plan adds that front door (**request mode**) and a quality reviewer (**Judge**), while keeping the existing **mining mode** (`generate --propose N`).
- **The design rule doesn't change:** AI agents are workers, and code decides. Every LLM output is validated against a schema and evidence. Deterministic gates have the final say on correctness. The orchestrator is a written policy table, so the same agent outputs always lead to the same decision.

## The flow

```
                 problem statement (request mode)        proposal slot (mining mode)
                              │                                     │
                              ▼                                     │
                  ┌──────────────────────┐                          │
                  │  Router agent (LLM)  │  type + confidence +     │
                  │  feature/bugfix/     │  restated requirement +  │
                  │  refactor/unclear/   │  target modules          │
                  │  out_of_scope        │                          │
                  └──────────┬───────────┘                          │
                             ▼                                      ▼
   ┌───────────────────────────────────────────────────────────────────────────┐
   │ ORCHESTRATOR (deterministic Python state machine + policy table P1–P12)  │
   │ owns: state, retries, budget, ledger events, every accept/reject/escalate │
   └──┬───────────────────┬────────────────────┬───────────────────────────┬───┘
      ▼                   ▼                    ▼                           │
 Feature specialist  Bugfix specialist   Refactor specialist               │
 (Head 0 → A + B)    (Bug Smith or repro → (smell detector →               │
                      Head R → A + B)       Head 0 → A + B)                │
      └───────────────────┼────────────────────┘                           │
                          ▼                                                │
         Type-precondition probe (misroute check, deterministic)           │
                          ▼                                                │
         DETERMINISTIC GATES (TASK-TYPES-PLAN 8.2 table): nop/oracle,      │
         P2P, F2P, mutants, leak, black-box, ambiguity, novelty  ── VETO   │
                          ▼ (only if all gates pass)                       │
              ┌────────────────────────┐   revise (≤2 rounds, cited       │
              │   Judge agent (LLM)    │── feedback → named agent) ───────┤
              │   rubric + citations   │                                   │
              └───────────┬────────────┘                                   │
                accept / reject / uncertain                                │
                          ▼                                                │
        Orchestrator policy: accept · reject · convene judge panel (2 more │
        samples, majority) · split or unclear → HUMAN REVIEW QUEUE ◄───────┘
                          ▼
        Human: accept · reject · reroute · clarify  →  `resume --review review.json`
```

**How your flow maps to code**

| Your role | What it is here | Why it is built this way |
| :--- | :--- | :--- |
| Orchestrator | **Deterministic code** (`backend/factory/orchestrator.py`), not an LLM | Same inputs → same decision; it enforces the budget and can be replayed offline as evidence. |
| Decider | **Router agent** (LLM), validated by code, then confirmed by a deterministic misroute probe | An LLM reads business language well; code checks the label is true for the repo. |
| Feature / bug fix / refactor agents | The **existing workers** from TASK-TYPES-PLAN behind one interface | No duplicate pipeline. |
| Judge | **Judge agent** (LLM) that rates what tests can't measure, with every critique cited | Its claims are checked, and its accuracy is measured (calibration). |
| "Judge consults orchestrator" | Policy rules P9–P10: convene a judge panel, majority decides | A written rule instead of a second opinion from another LLM. |
| Human in the loop | Studio Review Queue + `review.json` + `resume` | Reuses what already exists. |

**Hard rule:** gates veto. **Neither the Judge nor a human can accept a task that failed a deterministic gate.** `resume` re-checks the gate report before packaging a human-accepted task.

---

## 8.10 Orchestrator spine (offline, $0; add to W8)

### Files
- `backend/factory/orchestrator.py`: `Orchestrator.run(item)`, a state machine with these states: `routed → built → probed → gated → judged → (revising) → decided | escalated | deferred`.
- `backend/factory/agents/__init__.py`: the shared agent interface:
  - `Specialist.build(brief, feedback=[]) -> Candidate`
  - `Specialist.revise(candidate, feedback_items) -> Candidate`
  - `Specialist.precondition(candidate) -> ProbeResult` (8.10 misroute probe)
- `backend/factory/agents/specialists.py`: `FeatureSpecialist` wraps today's Head 0/A/B path. `BugfixSpecialist` and `RefactorSpecialist` are filled in as W10/W11 land; until then they return `type_unsupported`, which policy P5 routes to a human.
- `backend/factory/policy.py`: the policy table below as data plus a pure function `decide(state, events) -> Decision`. **No I/O, no LLM calls, no clock.**

### Mining mode keeps working
- `generate --propose N` becomes a loop that feeds proposal slots to the orchestrator with the type already set, so the Router is skipped. The Judge runs on every gate-passing candidate.
- **The non-live `generate --count 5` path must not touch the orchestrator.** The byte-identity guard stays green.

### Ledger events: one timeline per item (this replaces the HANDOFF Worker 1 per-attempt trace request)
- Every agent call and every orchestrator decision appends one event to `events[]` in the run ledger:
  - `seq`, `agent` (`router`, `head0`, `headA`, `headB`, `headR`, `bugsmith`, `judge`, `orchestrator`, `human`), `round`
  - `inputSha256`, `outputSha256`, `parsedOutput` (the validated JSON, not the raw prompt)
  - `verdict` / `decision`, `policyRule` (e.g. `P7`), `costUsd`, `tokens`, `latencyMs`, `error`
- Never write the API key or headers. Never write events into `harbor_tasks/<slug>/`.

### Replay test (offline repeatability evidence)
- `tests/test_orchestrator_replay.py`: load a recorded ledger, feed the recorded `parsedOutput` of each agent event back through `policy.decide`, and assert every recorded decision is reproduced exactly.
- Add 3 fixture ledgers: one auto-accept, one revise-then-accept, one escalation to a human.

### Policy table (`backend/factory/policy.py`)

| Rule | Condition | Decision |
| :--- | :--- | :--- |
| P1 | Any deterministic gate still fails after the specialist's repair budget | **reject** with the gate name as the reason. Never escalated for acceptance. |
| P2 | Router output fails its schema or names a module the profile doesn't have | resample once; then **human** (`router_invalid`) |
| P3 | Router type is `unclear`, confidence < 0.6, or the margin between the top two types is < 0.2 | **human** (`needs_clarification`), attaching the Router's clarifying questions |
| P4 | Router type is `out_of_scope` with confidence ≥ 0.8 | **reject** (`out_of_scope`); below 0.8 → **human** |
| P5 | The specialist returns `type_unsupported` | **human** (`type_unsupported`) |
| P6 | The misroute probe fails | reroute once to the Router's second-ranked type; a second failure → **human** (`misroute`) |
| P7 | Gates pass; Judge says `accept`; every criterion ≥ 3 and mean ≥ 3.5 | **accept** |
| P8 | Judge says `revise` and fewer than 2 revision rounds have run | send each cited feedback item to its target agent; re-run the probe, the gates and the Judge |
| P9 | Judge says `reject`, all citations valid, and at least one criterion ≤ 2 | **reject** (`judge_<criterion>`) |
| P10 | Judge says `uncertain`; citations still invalid after one resample; revision rounds used up; or mean score between 3.0 and 3.5 | **panel**: 2 more independent Judge samples. ≥ 2 of 3 accept → **accept** (`panel`); ≥ 2 of 3 reject → **reject**; otherwise → **human** (`judge_split`) |
| P11 | The next call would exceed the active sub-cap | stop; mark open items **deferred** |
| P12 | Judge calibration (9.7) missed its targets | the Judge is **advisory**: P9 rejects go to **human** instead of auto-reject. Disclose this in the README. |

### Offline tests (fixtures and stub agents only)
- Every policy rule has a test.
- The state machine never reaches `accepted` while any gate result is `fail`, and that includes a human `accept`.
- Budget stop (P11) works at the boundary.
- The replay test passes.

---

## 9.6 Judge agent (add to W9, before the business-style run)

### File: `backend/factory/agents/judge.py`

**Input:**
- the instruction, the test files, the reference patch, the gate report, the task type and style, and the Router brief in request mode;
- **never** the authors' prompts or reasoning.

**Model:** MiniMax-M3 at `reasoning_effort=medium`, temperature 0. Panel samples (P10) use `MiniMax-M3.1-Flash` plus an M3 sample at temperature 0.7. If Flash is unavailable, use two M3 samples at temperatures 0.4 and 0.7.

**Rubric (1–5 per criterion):** it only covers what tests can't measure.

| Criterion | Question |
| :--- | :--- |
| `realism` | Would a maintainer of this repo plausibly file this request? |
| `clarity` | Can a competent engineer solve it from the instruction alone? |
| `traceability` | Does every test map to a stated requirement, acceptance criterion or reproduction step, and is each requirement tested? |
| `scope` | Is it one coherent task, about 1–4 human hours? |
| `type_fit` | Is it really a feature, bug fix or refactor as labelled (e.g. a "refactor" that changes behaviour fails here)? |
| `leakage` | Does the text give away the solution in ways the regex leak gate misses? |

**Output (JSON, schema-validated):**
```json
{"verdict": "accept|revise|reject|uncertain",
 "scores": {"realism": 4, "clarity": 3, "traceability": 4, "scope": 4, "type_fit": 5, "leakage": 5},
 "feedback": [{"target": "head0|headA|headB|headR|router",
               "criterion": "clarity",
               "issue": "Acceptance criterion 3 does not say what happens when the prefix is empty.",
               "quote": "3. An empty prefix is rejected",
               "test": "test_empty_prefix_rejected"}]}
```

### Citation check (deterministic; never cut)
- Every feedback item must carry either a `quote` that is an exact substring of the instruction, a test file or the patch, or a `test` that names an existing test function.
- An item with an invalid citation is dropped. If the verdict was `revise` or `reject` and no valid item remains, resample once, then treat the result as `uncertain` (P10).
- This stops the Judge inventing problems.

### Revision routing
- Each feedback item goes to its `target` agent only.
- The blind policy still holds: Head A never receives test code, and Head B never receives Head A's code. Feedback that would break this is rewritten as names only (criterion number, test name).

## 9.7 Judge calibration (W9, ≤ $1; never cut if the Judge ships)
- `scripts/judge_calibration.py` builds deterministic corruptions of the accepted tasks, with no LLM involved:

| Corruption | Expected Judge result |
| :--- | :--- |
| Drop one acceptance criterion or spec line that a test still asserts | `traceability` or `clarity` ≤ 2 |
| Paste one line of the reference patch into the instruction | `leakage` ≤ 2 |
| Relabel a feature task as `refactor` | `type_fit` ≤ 2 |
| Replace the F2P tests with tests that already pass on base | `traceability` ≤ 2 |

- Use up to 4 accepted tasks × 4 corruptions (16 items), plus the same 4 tasks clean.
- Write `seed/evidence/judge-calibration.json` with:
  - the per-corruption detection rate;
  - the clean accept rate;
  - precision and recall of "flagged";
  - agreement with any existing human decisions in the Review Queue.
- **Targets:** recall ≥ 0.75 on corrupted items and clean accept rate ≥ 0.75. If either is missed, P12 applies.

## 9.8 Router agent and request mode (W9, ≤ $1 including calibration)

### Router: `backend/factory/agents/router.py`
- **Input:** the problem statement and the profile's `RepoCartographer` symbol summary (module and public-name list, no source).
- **Output (schema-validated):**
  - `ranked`: `[{"type": "feature|bugfix|refactor|unclear|out_of_scope", "confidence": 0.0-1.0}]`, sorted, with confidences summing to ≤ 1
  - `restatedRequirement`
  - `targetModules` (must exist in the profile)
  - `rationale`
  - `clarifyingQuestions` (required when the top type is `unclear`)

### Type-precondition probe (deterministic misroute check; P6)

| Routed type | Probe | Fails when |
| :--- | :--- | :--- |
| `feature` | The proposed public symbols are absent on `base_commit` and upstream `main` | the capability already exists |
| `bugfix` | Head B's reproduction tests, written from the bug report, **fail on `base_commit`** | the described behaviour isn't actually broken |
| `refactor` | The reference refactor keeps every P2P test passing, and the structural F2P tests fail on base | the change alters behaviour, or there's nothing to refactor |

### Request-mode bug fixes (closes a gap in TASK-TYPES-PLAN)
- **Mining mode injects bugs** (Bug Smith and `base.patch`). **Request mode fixes real bugs** at the pinned commit, so **no `base.patch` is used**:
  1. Head B writes reproduction tests from the report.
  2. The probe runs: they must fail on base.
  3. Head A writes the fix blind.
  4. The usual gates run.
- If the repro tests also fail on upstream `main`, the bug is still open upstream. If they pass on `main`, it was fixed upstream: record `upstreamFixed: true` and disclose it, the way SWE-bench does.

### CLI
```bash
python3 -m backend.cli request --profile click \
  --text "Our support team says ..." --live --harbor --ledger-out seed/evidence/request-run.json
python3 -m backend.cli request --profile click --file seed/requests.json --route-only   # calibration
python3 -m backend.cli resume --review review.json --ledger seed/evidence/request-run.json
```

### Labelled request set: `seed/requests.json` (router evidence)
- **12 requests**, written as real users would write them, about real behaviour in **click** and **marshmallow**. Follow the CLAUDE.md zero-placeholder rule; the brief's discount-code example fits neither repo.
- Each request is labelled `expected: feature | bugfix | refactor | escalate`.

| Expected label | Count | Notes |
| :--- | :--- | :--- |
| `feature` | 3 | at least 1 per repo |
| `bugfix` | 3 | 1 of them describes behaviour that is actually correct, so the probe must catch the misroute (expected `escalate` after P6) |
| `refactor` | 2 | |
| `escalate`: ambiguous | 2 | Could reasonably be a bug fix or a feature |
| `escalate`: out of scope | 2 | e.g. a request about a web UI the library doesn't have |

- `--route-only` runs the Router and the probes, but not the specialists.
- Write `seed/evidence/router-calibration.json` with the confusion matrix and the escalation precision.
- **Live build:** run 1 request per type end to end (3 requests), so the demo shows a business request turning into a sealed Harbor task.

## 12.x Human review and Studio (add to W12)

### `review.json`: additive extension of `forgebench.review/v1`
- Add an optional top-level `escalations[]`. Existing `decisions[]` consumers ignore it, so the schema string stays `v1`.
- Each escalation has:
  - `escalationId`, `itemId`, `reason`
  - `decision: accept | reject | reroute | clarify`
  - `rerouteType` (for `reroute`)
  - `clarification` (≤ 280 chars, for `clarify`)
  - `note`, `decidedAt`
- Update `docs/REVIEW-SCHEMA.md` and `frontend/src/lib/review.ts`.

### `resume`
| Decision | What it does |
| :--- | :--- |
| `accept` | Re-checks the gate report, then packages the task. Refuses if any gate failed (P1). |
| `reject` | Records the rejection as negative feedback for future runs. |
| `reroute` | Runs the chosen specialist. |
| `clarify` | Appends the clarification to the request and restarts from the Router. |

- Every human action is a ledger event with `agent: "human"`.

### Studio
- **Review Queue:** add a **"Needs decision"** section showing the escalation reason, the Router and Judge rationale with citations, and the gate report.
- **Hosted Space:** it is read-only, so it shows the *recorded* escalations. Human review runs in local mode. Say this in the UI and the README.
- **Agent timeline** per task, built from `events[]`: Router → Specialist → Probe → Gates → Judge (→ revise) → Orchestrator rule → Human. Each step shows its policy rule and cost. **This is the 15-second video shot.**
- **Evidence cards:** router confusion matrix, judge calibration and the replay test result.

---

## Budget (inside the approved $12)

| Item | Sub-cap |
| :--- | :--- |
| Judge calibration (9.7) + Router calibration (9.8, route-only) | $1.50 |
| W9 business-style run, including Judge calls | $2.50 |
| W10 bug-fix run, including Judge calls (cut `--propose` from 8 to 7) | $3.50 |
| W11 refactor run, including Judge calls | $2.00 |
| Request-mode demo (3 requests end to end) | $1.00 |
| Buffer (owner approval required in HANDOFF before use) | $1.50 |
| **Total** | **$12.00** |

The orchestrator enforces each sub-cap (P11) from the ledger's `totalCostUsd`.

## Minimum demoable slice (build in this order; stop wherever time runs out)
1. 8.10 orchestrator, policy table, events and replay test (offline).
2. 9.6 Judge with the citation check, plus 9.7 calibration.
3. 9.8 Router, the labelled request set and route-only calibration.
4. `review.json` escalations and `resume` (CLI first; Studio "Needs decision" after).
5. The request-mode end-to-end demo for the feature type.
6. Everything else: request-mode bug fix and refactor, the agent timeline UI, the second-model panel.

## Cut order (replaces TASK-TYPES-PLAN's; first cut → last cut)
1. W11 refactor (the Router keeps classifying refactors; P5 sends them to a human as `type_unsupported`)
2. Request-mode bug fix execution (the Router and probe still run; bug-fix tasks come from mining mode only)
3. W10 LLM-rewrite bug source (keep procedural bugs)
4. Second-model Judge panel (fall back to same-model resamples)
5. W9 refine-once loop (keep the ambiguity gate)
6. Studio agent timeline and filters (keep the "Needs decision" list)

**Never cut:**
- the W8 smoke go/no-go;
- the leak and black-box gates;
- `base.patch` support in `validate`;
- the gate veto (P1) and the human-accept gate re-check;
- the Judge citation check and calibration (if the Judge ships);
- the replay test;
- README disclosure.

## Done when (replaces TASK-TYPES-PLAN's, which still applies for task counts)
- [ ] Policy tests and the replay test are green; nothing reaches `accepted` with a failed gate.
- [ ] Every candidate in the W9–W11 runs has Judge events; `judge-calibration.json` exists, and P12 is disclosed if the targets were missed.
- [ ] `router-calibration.json` has the 12-request confusion matrix; at least 1 request shows `needs_clarification` and 1 shows `misroute`.
- [ ] At least 1 business request went end to end to a Docker-verified task (nop 0.0 / oracle 1.0).
- [ ] `resume --review` handles all 4 human decisions in tests, and a human `accept` on a gate-failed item is refused.
- [ ] TASK-TYPES-PLAN task counts are met (or the cuts are disclosed), and the Studio, README, deck and video show the flow diagram and the agent timeline.
- [ ] `VERIFY_SUBMIT=1 ./scripts/verify.sh` passes, and the byte-identity guard is green.

## Guardrails (in addition to TASK-TYPES-PLAN's)
- **LLMs never make the final call on correctness.** Every LLM output is schema-validated before the orchestrator reads it, and malformed output becomes a resample or an escalation, never a pass.
- **Policy stays pure:** `policy.py` stays free of I/O so the replay stays exact. Any threshold change is a code change with a test.
- **Disclosure:** never hand-edit a Judge verdict, a Router label or a human decision in a ledger.
