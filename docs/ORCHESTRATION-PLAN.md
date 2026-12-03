# ForgeBench Orchestration Plan: Router → Specialists → Gates → Judge → Human

**Status: FINAL v1.2 (4 Dec 2026).**
- **v1.1 (owner):** Groq stays on its free tier; H7 gains a provider registry.
- **v1.2 (owner, 4 Dec):** Gemini moves to the **paid tier** using the owner's API credits, with a **separate $10 cap**. It takes over the **checking** roles: the Judge (once calibrated), the ambiguity solvers and the Router. MiniMax stays the only author. Change this plan only through a request line in `docs/HANDOFF.md` that the owner approves. If any other doc contradicts this one, this one wins for W8–W12.

**Owner:** Antigravity, as the 3 swarm workers. This is an **amendment to `docs/TASK-TYPES-PLAN.md`**, not a second pipeline. It adds sections 8.10, 9.6–9.8, 12.x and Parts G and H to the existing workstreams, and it replaces that plan's cut order and "Done when". Build one loop only: the orchestrator below **drives** the workers TASK-TYPES-PLAN already defines.

**Budget:** inside the approved **$12** cap, split into sub-caps (see "Budget" below). Judge and router calls are charged to the run that triggers them. Groq (H7) stays on its free tier ($0). **Gemini (H7) is on the paid tier with a separate $10 cap** (v1.2), so MiniMax's $12 is unchanged.

## Executive summary (read this first)

**What we're building:** a business request (or a mining-mode slot) goes to a **Router**, then to a **specialist** (feature, bug fix or refactor). Its output has to pass the **deterministic gates**, which have the final say, then a calibrated **Judge**. A **pure policy table** decides what happens next: accept, revise, a panel of extra Judge opinions, or **human** review. Every agent works inside written **boundaries**: an agent card, a context broker, a blindness check and write scopes. Every step is **visible**: trace spans, a journey line, decision explanations and a scorecard. And it is **governed**: enforcement modes, `GOVERNANCE.md` and a hash-chained ledger.

**Protect what works:** the orchestrated path is **behind a `--orchestrated` flag**. Today's `generate --propose` path stays the default, and stays untouched, until one live orchestrated proposal has passed end to end and its ledger replays exactly. Only then switch the default. Keep the old path, as `--legacy`, until the feature freeze.

### Schedule (IST, fixed; each checkpoint is a go/no-go)

| When | Checkpoint | If it's missed |
| :--- | :--- | :--- |
| **4 Dec 12:00** | **CP1:** SCORE-PLAN W3–W6 done; W7 *prep* done (deck outline, storyboard, README skeleton); W0 owner: public GitHub repo pushed with CI green, and the official deck template downloaded. **The HF Space is optional** and never blocks this checkpoint. | Cut SCORE-PLAN items in their own cut order; start W8 anyway at 12:00 |
| 4 Dec 12:00 → 5 Dec 00:00 | Offline build, in parallel: W8 framework and the smoke go/no-go, plus the Tier 0 offline items below | — |
| **5 Dec 00:00** | **CP2:** Tier 0 offline items green (policy and replay tests, broker and blindness check, cards, Router/Judge schemas, scorecard skeleton). Smoke packages pass Docker. | Drop **all of Tier 2**. If the bug-fix smoke failed, drop W10 too. |
| 5 Dec 00:00 → 12:00 | Live: Judge calibration, Router route-only calibration, W9 business run, 1 request-mode feature run end to end (runs overnight) | — |
| **5 Dec 12:00** | **CP3:** Judge calibrated (enforce or advisory, recorded); ≥3 business tasks; 1 request-mode task sealed | Cut W11 and request-mode bug fix (Tier 2) if they aren't already cut. Keep W10 procedural bugs. |
| 5 Dec 12:00 → 6 Dec 06:00 | W10 bug-fix run; Tier 1 items; Studio panels; `GOVERNANCE.md`; W11 only if CP3 was met on time | — |
| **6 Dec 08:00** | **FEATURE FREEZE.** From here: only evidence regeneration, `sync_frontend_seed.py`, README numbers, deck. No new features. | Anything unfinished is cut and disclosed. |
| **6 Dec 12:00** | **Record the video, whatever state the work is in.** Use the `--simulate` replay or recorded runs. | Not optional; record with what exists. |
| 6 Dec 16:00 | `VERIFY_SUBMIT=1 ./scripts/verify.sh`; Claude `judge-auditor` pass (read-only); P0 fixes only | — |
| **6 Dec 20:00** | Submit (about 2h of buffer before 21:55) | — |

**Live runs are slow.** W2's MiniMax time per proposal was 4–21.5 min (median about 10 min), before Docker sealing. That means about 11h of live runs for W9–W11 and request mode. Run them overnight, with 2 items in parallel for model calls (H6), and never wait idle on a run: build offline items meanwhile.

### Tiers (these replace the old "never cut" list)

| Tier | Meaning | Items |
| :--- | :--- | :--- |
| **Tier 0** | Ship these, or the plan has failed | W8 smoke go/no-go; H7 provider registry with Gemini as checker and the MiniMax fallback (it saves live-run time, so build it first); 8.10 orchestrator, `policy.py`, replay test and journey line (behind `--orchestrated`); P1 gate veto and the human-accept re-check; Judge with citation check, rubric definitions and **feature** calibration (9.6, 9.7); G1 broker and G2 blindness check; G3 write scopes; G7 cards (at least the fields G1/G3 read); H3 output models for Router and Judge; Router, request set and route-only calibration (9.8); **1 request-mode feature task end to end**; W9 business run (≥3 tasks); H1 scorecard; G10 `GOVERNANCE.md`; README disclosure |
| **Tier 1** | Strongly wanted; cut only after a missed checkpoint | W10 procedural bug fixes (≥4); grounding map; H2 trusted facts and contradiction check; G9 modes; G11 hash chain, status and `quarantine`; G4 input guard; G5 limits; G8 explanations; H4 retrieval routing; H6 parallel calls; `review.json` escalations and `resume`; Studio "Needs decision" and agent timeline; `--simulate` and hosted Demo Mode |
| **Tier 2** | Cut first, in this order | H8 MCP server → G6 OTLP export → factory-level agent card → Studio Agents panel → W11 refactor → request-mode bug fix and refactor execution → W10 LLM-rewrite bugs → H5 memory → W9 refine loop → Studio filters |

**Safety rules inside a feature that ships are never cut** (if the feature ships, these ship with it):
- H5: memory bound to the repo in code;
- H6: slot-ordered results;
- G9: modes that can't be configured;
- request-mode bug fixes: human approval before publishing.

### Owners (by the CLAUDE.md swarm write locks)

| Worker | Owns |
| :--- | :--- |
| **Worker 1, backend** | `backend/` (orchestrator, `policy.py`, `agents/`, `governance/`, `retrieval.py`, `memory.py`, `mcp_server.py`, the `cli.py` subcommands, synthesizer/verifier/packager plumbing, `backend/tests/`), `.env.example` |
| **Worker 2, frontend** | `frontend/` (Needs decision, agent timeline, Why card, scorecard and evidence cards, Agents panel, Demo Mode `--simulate` replay view) |
| **Worker 3, QA and docs** | `tests/` (fixture ledgers, replay, blindness, guards, cards, ledger integrity, scorecard), `seed/` (`requests.json`, `memory/`, evidence), `scripts/` that write evidence (`judge_calibration.py`, `audit_blindness.py`, `factory_scorecard.py`, `render_agent_cards.py`, `export_traces.py`), `docs/GOVERNANCE.md`, `docs/AGENT-CARDS.md`, `README.md` |

Shared files (`docs/HANDOFF.md`, `docs/FACTORY-RUN*.md`) are edited by whoever ran the step. Request any edit across these locks in HANDOFF.

## Why
- Today the factory runs on a fixed proposal schedule. A company would use it the other way round: **someone files a request in business language, and the factory decides what kind of task it is, builds it, checks it and hands it on or asks a person.**
- This plan adds that front door (**request mode**) and a quality reviewer (**Judge**), while keeping the existing **mining mode** (`generate --propose N`).
- **Part H** adds a factory scorecard, trusted facts, one output model per agent, retrieval-grounded routing, memory bound to each repo, parallel calls, a Judge from a second model family (Groq) and an optional MCP server.
- **Part G** gives every agent clear boundaries (what it may see and change), makes every step visible (trace spans, agent cards, decision explanations), and adds governance (enforcement modes, a risk register, an incident runbook and a tamper-evident ledger). It's modelled on the scaler multi-agent governance material.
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
   │ ORCHESTRATOR (deterministic Python state machine + policy table P1–P15)  │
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
| "Judge consults orchestrator" | Policy rules P10 and P15: convene a judge panel, majority decides | A written rule instead of a second opinion from another LLM. |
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
- `generate --propose N --orchestrated` feeds proposal slots to the orchestrator with the type already set, so the Router is skipped. The Judge runs on every gate-passing candidate.
- **Default stays legacy:** without `--orchestrated`, today's path runs unchanged. Flip the default only after one live orchestrated proposal has passed end to end and its ledger replays exactly. Record the flip in HANDOFF. Keep `--legacy` until the feature freeze.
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

### Journey line and simulate mode (from the scaler CrewAI `JOURNEY` line and `step0_simulate_flow.py`)
- After each item, the CLI prints one line, which is also appended to the run's `docs/FACTORY-RUN*.md` report:
  `item=req-04 route=bugfix(0.82) probe=pass gates=pass judge=accept(4.2) rule=P7 rounds=0 cost=$0.21 time=94s`
- `request --simulate --ledger <ledger.json>` replays a recorded run through the real orchestrator and `policy.py`. It uses the recorded agent outputs and gate results, so it needs no API key and no Docker. It prints the same journey lines and must reach the same decisions; the replay test runs the same code. The Studio's Demo Mode uses this to show the full flow at no cost: locally, and on the HF Space if the optional deploy happened.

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
| P12 | The Judge's enforcement mode (G9) **for this task type** is `advisory`. Every type starts there and only moves to `enforce` once calibration (9.7) for that type meets its targets. | P9 rejects go to **human** instead of auto-reject. Disclose the mode for each type in the README. |
| P13 | Round-2 Judge feedback repeats a round-1 item (same `criterion` and same `quote` or `test`) | stop revising and go straight to the **panel** (P10); log `revision_loop` |
| P14 | H4 retrieval and the Router disagree about scope (see H4) | both say out of scope → **reject**; they disagree → **human** (`retrieval_disagrees`) |
| P15 | The Judge's verdict contradicts its own scores after code checks: `accept` with any criterion ≤ 2 (including a `traceability` cap from the grounding map), or `reject` with every criterion ≥ 3 | If the cap came from the grounding map and revision rounds remain, treat it as `revise` with code-written feedback: ungrounded test → Head B, untested requirement → Head B (add the test) or Head 0 (drop it). Otherwise resample once; still inconsistent → **panel** (P10). |

**Evaluation order (first match wins; `decide()` checks the rules in exactly this order):**

```
P11/G5 limits → P2 → P14 → P4 → P3 → P5 → P6 → P1 → P13 → P15 → P7 → P8 → P9 (modified by P12) → P10
```

There is a test for each adjacent pair in this order.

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

**Models:**
- **Primary Judge:** Gemini (H7) for each task type once its calibration passes for that type; until then MiniMax-M3 at `reasoning_effort=medium`. Temperature 0 either way.
- **Panel (P10):** the two families that are **not** the primary Judge's (H7 role table).
- **If a panel provider is unavailable:** follow H7's fallback chain (the other non-primary provider, then `MiniMax-M3.1-Flash`, then M3 at temperature 0.7). If only MiniMax is left, use two M3 samples at temperatures 0.4 and 0.7.

The panel actually used is recorded in each event.

**Rubric (1–5 per criterion):** it only covers what tests can't measure.

| Criterion | Question |
| :--- | :--- |
| `realism` | Would a maintainer of this repo plausibly file this request? |
| `clarity` | Can a competent engineer solve it from the instruction alone? |
| `traceability` | Does every test map to a stated requirement, acceptance criterion or reproduction step, and is each requirement tested? |
| `scope` | Is it one coherent task, about 1–4 human hours? |
| `type_fit` | Is it really a feature, bug fix or refactor as labelled (e.g. a "refactor" that changes behaviour fails here)? |
| `leakage` | Does the text give away the solution in ways the regex leak gate misses? |

**Written score definitions (from the scaler `travel_quality_metric.json` rating scale):**
- `backend/factory/agents/rubric.json` defines what scores 1, 3 and 5 mean for **each** criterion, in one sentence each. For example, `clarity` 1 = "two competent engineers would build different behaviour"; 3 = "solvable, but one edge case needs a guess"; 5 = "every tested behaviour is stated".
- The prompt includes the definitions verbatim. Every Judge event records `rubricSha256`, so a rubric change shows up in the trace and the calibration is rerun.

**Grounding map (the "hallucination grader" idea, made checkable by code):**
- The Judge also returns `grounding: [{"requirement": "AC3", "quote": "...", "tests": ["test_empty_prefix_rejected"]}]`, linking each numbered acceptance criterion, spec line or reproduction step to the tests that check it.
- Code then checks the map, with no LLM involved:
  - every quote is an exact substring of the instruction;
  - every named test exists;
  - every requirement appears at least once, and every test function in the F2P file appears at least once.
- A test that maps to no requirement is an **ungrounded test** (the test checks something the instruction never asked for). A requirement with no test is an **untested requirement**. Either one caps `traceability` at 2, whatever score the Judge gave.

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
| Rewrite one precise requirement as vague wording (e.g. "raises `UsageError` naming the option" → "handles it appropriately") | `clarity` ≤ 2 |

- **Use up to 4 accepted tasks × 4 corruptions (16 items), plus the same 4 tasks clean.** Every corruption must be detectable from the text alone, never something only the gates can see. The Judge is given the original gate report as trusted facts (H2).
- **Calibration is per task type:**
  - Feature calibration runs first, in W9.
  - Bug-fix and refactor calibration run after W10 and W11, once ≥ 2 tasks of that type are accepted. Use the same corruptions; for bug fixes, "drop a step" means a reproduction step. The cost (≤ $0.30 each) comes from that run's sub-cap.
  - A type that is never calibrated stays `advisory` (P12).
- Write `seed/evidence/judge-calibration.json` with:
  - the per-corruption detection rate;
  - the clean accept rate;
  - precision and recall of "flagged";
  - agreement with any existing human decisions in the Review Queue.
- **Targets:** recall ≥ 0.75 on corrupted items and clean accept rate ≥ 0.75, per type. If either is missed, P12 keeps that type `advisory`. With 20 items the sample is small; say so next to the numbers.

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
  2. The probe runs: they must fail on base **with an assertion failure** (`AssertionError` or `pytest.raises` not raised). An `ImportError`, `TypeError`, `AttributeError` or a collection error means Head B misused the API. That goes back to Head B as repair feedback, and doesn't count as proof of a bug.
  3. Each failing assertion's expected value must be stated in the report's **Expected** section (checked with the grounding map).
  4. Head A writes the fix blind.
  5. The usual gates run.
  6. **Even if the Judge accepts, a request-mode bug fix stops at `judged` and needs a human `accept` before it is `published`.** Code can't fully prove that the reported behaviour really is a bug and not intended. This rule is never cut while request-mode bug fixes ship.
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

## Part G — Boundaries, visibility and governance (offline, $0)

**Principle (from the scaler governance notebooks):** guardrails control what an agent *says*; policy controls what it *does*. Policy runs in code outside the model, so no prompt can talk its way past it. We copy the *behaviour* of Cedar, guardrails and tracing (default-deny, forbid wins, log-only before enforce, standard trace spans) in plain Python with tests. **We do not add Cedar, AgentCore, Bedrock, Langfuse or Datadog:** judges must be able to run everything locally.

**New package:** `backend/factory/governance/`, holding `access.py`, `guards.py`, `modes.py`, `ledger.py`.

**Where each item lands:**

| Workstream | Items |
| :--- | :--- |
| W8 (with the orchestrator spine) | G1, G2, G3, G5, G6, G7, G8, G9, G11 |
| W9 (with request mode) | G4 |
| W12 | G10, plus the Studio parts of G6–G8 |

### Boundaries: what each agent may see and do

#### G1. Access policy and context broker (default-deny; forbid wins)
- `access.py` names every **artifact kind** an agent could be shown:

  | Group | Kinds |
  | :--- | :--- |
  | Request and repo | `request_text`, `symbol_summary`, `source_excerpt`, `buggy_source` |
  | Task text | `instruction`, `interface`, `acceptance_criteria` |
  | Tests and solutions | `tests`, `reference_patch`, `headA_output` |
  | Bug material | `bug_diff`, `bug_notes`, `failing_test_output` |
  | Reports and feedback | `gate_report`, `router_brief`, `judge_feedback_names`, `judge_feedback_full`, `failing_criteria_names` |
  | Computed context (Part H) | `trusted_facts` (H2), `retrieval_scores` (H4), `memory_lessons` (H5) |
  | Authors | `author_prompts` |

- **`ContextBroker.build(agent, artifacts)`** is the **only** way a prompt context is assembled. A kind the agent's card (G7) doesn't permit raises `AccessDenied`, and a kind on its forbid list always does. Every existing prompt builder must go through it:
  - `_build_head0_context`;
  - the Head A and Head B prompt builders;
  - the repair loops;
  - `run_candidate_eval`.

  The non-live byte-identity guard is unaffected.
- **Policy (permits come from the agent cards; forbids are fixed in code):**

  | Agent | Permitted | Forbidden (forbid wins) |
  | :--- | :--- | :--- |
  | Router | `request_text`, `symbol_summary`, `retrieval_scores`, `memory_lessons` | all source, tests and patches |
  | Head 0 | `symbol_summary`, `source_excerpt`, `router_brief`, `retrieval_scores`, `memory_lessons`, `failing_criteria_names`, `judge_feedback_full` addressed to Head 0 | `tests`, `reference_patch`, `bug_notes` |
  | Head A (solver) | `instruction`, `interface`, `source_excerpt`, `buggy_source`, `judge_feedback_names` | `tests`, `reference_patch`, `bug_diff`, `bug_notes`, `judge_feedback_full`, `memory_lessons` |
  | Head B (tests) | `instruction`, `interface`, `acceptance_criteria`, `symbol_summary`, `judge_feedback_full` addressed to Head B | `reference_patch`, `headA_output`, `bug_diff`, `bug_notes`, `memory_lessons` |
  | Head R (reporter) | `bug_diff`, `bug_notes`, `failing_test_output`, `trusted_facts` | `tests`, `reference_patch` |
  | Bug Smith | `source_excerpt` of the target function | `tests` |
  | Judge | `instruction`, `tests`, `reference_patch`, `gate_report`, `trusted_facts`, `router_brief` | `author_prompts`, `memory_lessons` |
  | Candidate (eval) | `instruction`, `source_excerpt`, `buggy_source` (bug fixes) | everything else |

- Each agent event records `artifactsShown: [{kind, sha256}]`.

#### G2. Blindness check (proof that the solver never saw the tests)
- **At runtime:** before a prompt is sent, the broker compares it with the **secret text** the agent is forbidden to see:
  - the **function bodies** in the test files;
  - the **added (`+`) lines** of the reference patch, the bug diff and Head A's output;
  - `bug_notes`.

  It normalises whitespace and looks for any shared 120-character window.
- **Exemptions, to avoid false alarms:** a window doesn't count if it also appears in an artifact the agent *may* see (e.g. an Interface signature quoted in both the instruction and a test), or anywhere in the base source at `base_commit` (unchanged context lines are public code).
- A remaining match raises `AccessDenied` (`blindness_violation`) and the call is not made. This catches leaks through feedback text, not only through artifact kinds. Each event records `blindnessCheck: pass`.
- **An extra fixture:** an instruction and a test that legitimately share an Interface example must **pass**.
- **Evidence:** `scripts/audit_blindness.py` reads every committed ledger and writes `seed/evidence/blindness-audit.json`, with checks, violations and agents covered for each run.
- **Tests:** `tests/test_blindness.py`, with fixtures for:
  - a Head A prompt that contains a test body (must be refused);
  - Judge feedback that quotes test code being sent to Head A (must be rewritten as names only, as 9.6 "Revision routing" says);
  - a clean prompt (must pass).

#### G3. Action boundary: agents propose, the orchestrator acts
- **No agent has tools.** Every agent returns text or JSON only. Every side effect is done by orchestrator code after the policy check: writing files, applying edits, running pytest or Docker, spending money, packaging.
- **Write scopes, from the agent cards and enforced in `_apply_edit_blocks_in_worktree` and the packager:**

  | Agent | May change |
  | :--- | :--- |
  | Head A | `src/<package>/**`, excluding tests |
  | Head B | only the new `tests/test_feature.py` |
  | Bug Smith | only lines inside the target function's span |
  | Router, Head 0, Head R, Judge | nothing; their output is data |

- A violation records a `scope_violation` event and counts as a format failure for that head's repair loop. It is never applied.

#### G4. Input and output guards (exact rules in code, judgement in the model)
- `guards.py` `check_input(text, source)` runs on **all human text that can reach a prompt**: request text, `clarify` text and review notes. In order:

  | Check | Action |
  | :--- | :--- |
  | Secret patterns (reuse `scripts/secret-patterns.txt` through the `guard-check.py` matcher) | block |
  | Card, phone and government-ID numbers | block |
  | Email addresses | mask as `[email]` |
  | Length over 4,000 characters | block |
  | Prompt-injection markers ("ignore previous instructions", "system prompt", role-play headers, fenced tool-call JSON) | starts **log-only** (G9) and records a would-block. When enforced, it escalates as `suspicious_input`. |

- `check_output(artifact)` runs on every generated file before packaging: the secret scan, `_PLACEHOLDER_RE` and the leak gate. Today these are scattered; this centralises them and records one `outputGuard` event per package.
- `tests/test_guards.py` has one fixture per rule, plus a clean business request that must pass unchanged.

#### G5. Limits per item (from the swarm's `max_handoffs` and timeouts)
- Every item has these limits, set in `modes.json` and recorded in the ledger header:
  - at most 30 agent calls;
  - at most 2 revision rounds and 1 reroute;
  - at most $0.60;
  - at most **60 minutes** of wall-clock time, excluding Docker sealing. W2's model time per proposal was 4–21.5 min (median about 10), and request mode adds ambiguity samples, the Judge and the panel;
  - the existing timeout on each model call.
- After the first orchestrated run, set the wall-clock limit to twice the observed p90 of the measured timings and record that in HANDOFF.
- Hitting any limit marks the item `deferred` with the name of the limit; this extends P11. Revision loops are caught by P13.

### Visibility: "show me everything the factory did for task X"

#### G6. Standard trace spans
- The 8.10 ledger events become trace spans, still written as JSON in the ledger with no tracing library added. Each event gains:
  - `traceId` (the run ID), `spanId`, `parentSpanId`;
  - `name`, using the OpenTelemetry GenAI naming style: `invoke_agent router`, `chat MiniMax-M3`, `gate p2p`, `execute_tool harbor_run`, `decide P7`;
  - `startTime` and `endTime`;
  - `attributes`: `gen_ai.request.model`, `gen_ai.usage.input_tokens`, `gen_ai.usage.output_tokens`, `forgebench.policy_rule`, `forgebench.cost_usd`, `forgebench.mode`.
- `scripts/export_traces.py --otlp-json <ledger>` writes the standard trace-export JSON format (OTLP), so a run can be loaded into Jaeger if anyone wants. It's optional and cuttable.
- The Studio agent timeline (12.x) is drawn from these spans: each item shows a waterfall of its steps, with cost and the rule that fired.

#### G7. Agent cards are the single source of truth (from A2A agent cards and the governance checklist)
- `backend/factory/agents/cards/<agent>.json` holds one card per agent: Router, Head 0, Head A, Head B, Head R, Bug Smith, Judge, Candidate. Fields:
  - `name`, `version`, `purpose`, `outOfScope`
  - `model`, `temperature`, `reasoningEffort`
  - `inputs` (permitted artifact kinds), `forbiddenInputs`
  - `outputSchema`, `writeScope`, `limits`, `guards`
  - `evaluation`: `{evidenceFile, metric, value, threshold, mode}`
  - `knownLimits`, `owner` (the role "ForgeBench maintainers", never a personal name), `lastReviewed`
- **G1 and G3 load their permits and write scopes from the cards**, so the documentation can't drift from what's enforced.
- `tests/test_agent_cards.py` checks four things:
  - every card validates against the schema;
  - every agent the orchestrator calls has a card;
  - the card's `forbiddenInputs` include the forbids fixed in code;
  - `evaluation.value` matches the evidence file it names.
- `scripts/render_agent_cards.py` writes `docs/AGENT-CARDS.md`, and a test checks it is up to date, the same way the seed sync is checked. Also add `GET /api/agents` and a Studio **Agents** panel.
- Optional and cuttable: serve a factory-level `/.well-known/agent-card.json` listing the skills `route_request`, `build_task` and `validate_task`, so other agents can discover the factory.

#### G8. Every decision explains itself
- Each orchestrator decision event records:
  - `policyRule` and `mode`;
  - `inputsUsed`, the exact values that triggered it, e.g. `{"judgeMean": 3.2, "gates": "all_pass", "panel": ["accept", "reject", "uncertain"]}`;
  - a one-sentence `explanation` generated from a template, never by an LLM.
- The Studio shows a **"Why accepted / why escalated"** card per task.

### Governance

#### G9. Enforcement modes: log-only, then advisory, then enforce
- `backend/factory/governance/modes.json` gives every policy rule (P1–P15) and every guard (G2, G4) one of three modes:

  | Mode | Effect |
  | :--- | :--- |
  | `enforce` | the rule acts |
  | `advisory` | the action becomes a human escalation instead |
  | `log_only` | records `wouldHave: <decision>` and doesn't act |

- **P1 (the gate veto), G2 (blindness) and the G4 secret and PII rules are always `enforce`.** A test asserts they can't be configured otherwise.
- The Judge's P9 starts `advisory`. It becomes `enforce` **only when code reads `judge-calibration.json` and finds the targets met**; nobody flips it by hand. The G4 prompt-injection rule starts `log_only`.
- The ledger header records the mode of every rule, and `modesSha256`.

#### G10. `docs/GOVERNANCE.md` (the human layer; write it in W12, never cut)
- **Ownership and accountability:** the accountable role, what humans may decide (anything within the gate veto) and what they may not (accepting a task that failed a gate).
- **Risk register:** each risk, its control, and the evidence file that proves the control works.

  | Risk | Controls | Evidence |
  | :--- | :--- | :--- |
  | Reward hacking | `grade.py` integrity checks, `probe_reward_hacks.sh` | probe results |
  | Answer leaks | leak gate, Judge `leakage`, G2 | `blindness-audit.json` |
  | Ambiguous tasks | ambiguity gate, grounding map | ambiguity results in the ledgers |
  | Contamination | `contamination_search.py`, upstream non-existence check | `contamination.json` |
  | Judge bias or invented critiques | citation check, rubric definitions, panel, calibration | `judge-calibration.json` |
  | Misrouting | probe P6 | `router-calibration.json` |
  | Secret exposure | `guard-check.py`, G4 | `test_guards` results |
  | Prompt injection through requests | G4, plus G3 (agents have no tools) | `test_guards` results |
  | Budget overrun | P11, G5 | ledger totals |
  | Tampered evidence | G11 hash chain | `test_ledger_integrity` |
  | Task content sent to third-party model providers (Gemini paid tier, Groq free tier; their data terms differ) | only public repo code and generated task text; G4 guard on request text; never `.env`, secrets or personal data | `test_guards` results, the provider tests |
| Gemini overspend | separate $10 cap, cost reserved per call, prices entered from the pricing page (never guessed), fallback to MiniMax at the cap | ledger headers, scorecard spend lines |
  | Unauthorised spend through the hosted API (the scaler checklist: no unauthenticated endpoint outside a demo) | Live model calls are opt-in through `FORGEBENCH_ALLOW_LIVE_HTTP`, off on the HF Space; the MCP `build_task` needs `--allow-live` | Space config, plus a test that live endpoints refuse without the opt-in |
  | A real-bug request whose "bug" is intended behaviour | assertion-only probe, the Expected-section check, human approval before publishing | the request-mode ledger |

- **Incident runbook**, for the worst case: a published task turns out to be gameable or leaks its answer.

  | Step | Action |
  | :--- | :--- |
  | Contain | `python3 -m backend.cli quarantine <slug> --reason <text>` sets the status to `quarantined`. Exports and the default Studio list exclude it. |
  | Investigate | Read its trace (G6). |
  | Fix | Add a gate, probe or guard rule, with a test. |
  | Communicate | Add a README disclosure line. |
  | Learn | Add the case to `probe_reward_hacks.sh` or to the Judge calibration cases. |

- **Every override becomes a test case:** any human decision that contradicts the Judge is appended to `seed/evidence/judge-calibration-cases.json` and included in the next calibration run.
- **Agent card review:** cards are updated in the same commit as any prompt, model or threshold change. `lastReviewed` is bumped.

#### G11. Tamper-evident ledger and task lifecycle
- **Hash chain:**
  - Ledger `schemaVersion: 2` adds `prevHash` and `hash` to every event, where `hash = sha256(canonical JSON of the event without hash)`; the header records the head hash.
  - `governance/ledger.py` provides `append` and `verify`. `tests/test_ledger_integrity.py` verifies every committed v2 ledger in `seed/evidence/`, so any hand edit fails the check.
  - Existing v1 ledgers are left as they are; don't rewrite history. The README says hashing starts at v2.
- **Task lifecycle:**
  - Each task in the seed and in the API summary gets a `status`: `draft → gated → judged → accepted → published → quarantined`.
    - The orchestrator sets `accepted` (P7, the panel, or a human `accept` through `resume`).
    - **`published` is set automatically** once the package is written to `harbor_tasks/<slug>/`, Docker-sealed (nop 0.0 / oracle 1.0) and synced with `sync_frontend_seed.py`.
    - `quarantine` is the only way out of `published`.
  - Exports (SWE-bench JSONL, ZIPs) include `published` tasks only. All existing tasks migrate to `published` with one migration event.
  - **Update the existing count tests** (`tests/test_swebench_export.py`, `tests/test_harbor_packages.py`, the orthogonality and contamination coverage tests) to count published tasks instead of task folders, in the same commit.
- **Human decisions** record `reviewer` (from `--reviewer`, default `git config user.name`) and `decidedAt`, and are appended to the chain like any other event.

---

## Part H — Evaluation, grounding, memory and interfaces (from the rest of the scaler course)

**Where each item lands:**

| Workstream | Items |
| :--- | :--- |
| W8 | H3, H5 (the store), H6 |
| W9 | H2, H4, H5 (used by Head 0), H7 (provider registry; Gemini paid with a $10 cap, Groq free). **Build H7 before the W9 live runs**, so the ambiguity solvers, the Router and the Judge use Gemini from the start. |
| W12 | H1, H8 (stretch) |

All of Part H is $0 except H7's Gemini use, which is paid from the owner's credits under a separate $10 cap (v1.2). Groq stays free.

#### H1. Factory scorecard (section 7: session-level goal success plus per-step metrics on a fixed test set; never cut)
- `scripts/factory_scorecard.py` reads every ledger and the human decisions, and writes `seed/evidence/factory-scorecard.json`. It breaks down by run × task type × repo × instruction style, and also gives an overall total.

  | Metric | Definition |
  | :--- | :--- |
  | `yield` | accepted / proposed (requests count as proposals) |
  | `costPerAccepted`, `minutesPerAccepted` | from the ledger totals |
  | `firstPassRate` | accepted with 0 revision rounds / accepted |
  | `gateRejectRate` by gate | which gates do the most work |
  | `escalationRate` by reason | `needs_clarification`, `misroute`, `judge_split`, … |
  | `humanOverrideRate` | human decisions that contradict the Judge / human decisions |
  | `revisionSuccessRate` | items the Judge sent back for revision that then passed the gates again and were accepted / items sent back |
  | `judgeCalibration` | recall and clean accept rate per type, copied from `judge-calibration.json` |
  | `judgeHumanAgreement` | Judge verdict vs. human decision on the same item |
  | `routerAccuracy` | from `router-calibration.json` |
  | `repeatFailureRate` | the share of rejections whose (module, reason) already appeared in an earlier batch of the same repo (H5's learning signal) |

- **Tests and Studio:** `tests/test_factory_scorecard.py` recomputes every metric from fixture ledgers. The Studio KPI strip and a "Factory scorecard" evidence card read the file, and the README headline numbers come from it, never typed by hand.

#### H2. Trusted facts: compute first, then decide (day 3, lesson 07)
- **Trusted-facts block:** every prompt that carries results computed by code wraps them in a `## Trusted facts (computed by code; do not re-derive or dispute)` block, rendered by one helper:

  | Agent | Facts it receives |
  | :--- | :--- |
  | Judge | the gate report: nop/oracle, P2P counts, F2P counts, mutants killed, novelty, ambiguity |
  | Head R | the failing-test output |
  | Router | H4 retrieval scores |
  | Head 0 refine | names of failing acceptance criteria |

- **Rubric line:** the Judge rubric says correctness is decided by the gates and is not a Judge criterion.
- **Contradiction check (extends the 9.6 citation check):** a feedback item whose `issue` asserts something about test results, coverage counts or mutation results that contradicts the facts is dropped and logged as `contradicts_trusted_fact`. Examples are "the tests fail", "no test covers X" when the grounding map links X to a test, or "the patch breaks existing tests". It is matched with a small list of patterns and checked against the facts' values. If too many items are dropped (half or more), the result counts as `uncertain` (P10).

#### H3. One output model per agent (day 1, `04_agent_with_structured_output`)
- `backend/factory/agents/schemas.py` defines one Pydantic model per agent output: `RouterOutput`, `JudgeOutput`, `Head0Contract` (wrapping today's contract parsing), `ReporterOutput`, `BugSmithOutput`.
- The same model is used three ways:
  1. its JSON Schema goes into the prompt;
  2. replies are validated with `Model.model_validate_json`;
  3. the G7 card's `outputSchema` is generated from it (`render_agent_cards.py`).
- A test asserts that each card's schema equals `Model.model_json_schema()`. Validation errors go back as repair feedback, the same way edit-block errors do now.

#### H4. Retrieval-grounded routing (the RAG project's `NOT_FOUND_IN_DOCUMENT` fallback and day-3 retrieval)
- **Index:** `backend/factory/retrieval.py` is a stdlib BM25 index, built per profile (about 80 lines, no new dependencies). Documents are each module's public names, signatures, docstrings, and the names and docstrings of its existing tests. It's cached in `.cache/index/<profile>.json`, keyed by `base_commit`.
- **Router input:** the Router gets the top 5 modules with their scores as trusted facts (H2). **`targetModules` must come from that top 5** (schema-checked), or P2 resamples.
- **Code-based out-of-scope signal:** if the top score is below `outOfScopeThreshold` (set from `seed/requests.json`), that is a deterministic `no_match`. It combines with the Router's label:

  | Router says | Retrieval says | Decision |
  | :--- | :--- | :--- |
  | `out_of_scope` | `no_match` | **reject** (both agree) |
  | in scope | `no_match` | **human** (`retrieval_disagrees`) |
  | `out_of_scope` | strong match | **human** (`retrieval_disagrees`) |

  These are added as **P14** in the policy table and the `modes.json` (G9).
- **Head 0 context:** in request mode, Head 0's `source_excerpt` is the top-ranked functions of the target modules (G1 still applies), instead of whole-module summaries.
- **Evidence:** `router-calibration.json` gains retrieval recall@5 (the expected module is in the top 5) and the out-of-scope precision of the combined signal.
- **Honesty:** the threshold is tuned on the same 12 requests it is reported on, so mark it as **in-sample** in the README.

#### H5. Factory memory bound to the repo in code (section 3: memory bound to one user in code)
- **Store:** `backend/factory/memory.py`, one file per repo at `seed/memory/<profile>.json`. Each lesson is `{lessonId, kind, module, reason, evidence: {runId, eventHash}, createdAt}`. The kinds are:
  - `rejected_proposal`
  - `judge_critique` (accepted after revision)
  - `gate_failure_pattern` (e.g. edit blocks failing to apply in one module)
  - `human_override`
  - `misroute`
- **Merges existing mechanisms:** today's "do not repeat" list and `--feedback review.json` negative feedback feed the same store. Keep both CLI flags working.
- **Binding:**
  - The orchestrator opens the store with the **run's `profile` from configuration**, never from model output or request text. There is no API to read another repo's memory.
  - G1 treats memory as an artifact kind (`memory_lessons`). It is permitted only for Head 0 and the Router (the top 10 by module match), and forbidden for Head A, Head B and the Judge, so the solver isn't steered and the Judge stays independent.
  - Every lesson must point at real evidence, so lessons can't be made up. A test checks this.
    - For v2 ledgers, that's an event hash (G11).
    - For v1 ledgers (W1–W3 and earlier), it's `{runFile, entryIndex}`, which must exist.
  - **The only reader across repos is the read-only H1 scorecard** (the course's "explicit cross-user admin tool").
- **Evidence:** H1's `repeatFailureRate` per batch. The README reports the trend and discloses that it isn't a controlled experiment.

#### H6. Run independent calls in parallel (section 2, notebook 3: async tools)
- **What runs in parallel:** the orchestrator runs independent model calls with a thread pool. These are the ambiguity gate's k=3 Head A samples, the 2 extra Judge opinions (P10), the effort levels in `--eval`, and `--route-only` calibration.
- **Limits:**
  - `maxConcurrency` (default 3) is set in `modes.json`.
  - A per-provider limit on requests per minute.
  - Disk work in git worktrees stays behind the existing `_WORKTREE_LOCK` in `verifier.py`.
- **Ordering stays deterministic:** each parallel call gets its `spanId` and `seq` from its **planned slot index** before it starts. Results are written in slot order, not in the order they finish, so replay (8.10) and the hash chain (G11) are unaffected. A test runs stub agents with random delays and checks the ledger is identical every time.
- **Budget:** P11 and G5 reserve each call's estimated cost before it starts, so parallel calls can't overshoot a sub-cap.

#### H7. Second-family checkers: Gemini (paid, $10 cap) and Groq (free tier) (the course's Groq and Ollama editions; **approved, v1.2**)
- **Why:** the authors are MiniMax. **Checks from other model families** are more independent and, on Gemini's paid tier, much faster. They cut the live-run time of the ambiguity gate, the Judge and the Router (estimated 2–3h across W9–W11 and request mode).
- **Owner decisions:**
  - **v1.1:** Groq stays on its free tier.
  - **v1.2 (4 Dec):** Gemini uses the owner's API credits on the **paid tier, capped at $10**, separate from MiniMax's $12.

**Provider registry:** `backend/factory/providers.py`, one small client per provider. All three use the same OpenAI-compatible chat interface, so the code is shared.

| Provider | Endpoint | Key and model (from the environment only) | Status |
| :--- | :--- | :--- | :--- |
| `minimax` | existing client | existing | always on; **the only author** |
| `gemini` | Google's OpenAI-compatible endpoint, `https://generativelanguage.googleapis.com/v1beta/openai/` | `GEMINI_API_KEY` (the owner added an AI Studio key on 4 Dec), `GEMINI_MODEL_ID` (**no default**; the owner sets the newest stable `gemini-X.Y-flash` listed for the key) | **on, paid tier, $10 cap.** If either variable is missing, log `provider_misconfigured` and use the fallbacks. |
| `groq` | `https://api.groq.com/openai/v1` | `GROQ_API_KEY`, `GROQ_MODEL_ID` (default `openai/gpt-oss-120b`) | **on, free tier, $0** |

- **Keys:** code reads keys from the environment only, and never prints or logs them. **No agent reads or probes `.env` directly.**
- **`.env.example`:** add `GROQ_API_KEY=`, `GROQ_MODEL_ID=openai/gpt-oss-120b`, `GEMINI_API_KEY=` and `GEMINI_MODEL_ID=`, each with a one-line comment.
- **README:** add Groq and Gemini to the attributions.

**Which provider does which job** (`roleProviders` in `modes.json`, recorded in the ledger header):

| Role | Provider | Fallback, in order | Configurable? |
| :--- | :--- | :--- | :--- |
| Head 0, Head A **reference** solution, Head B, Head R, Bug Smith (the **authors**) | **MiniMax** | none | **No.** MiniMax is the sponsor model, so every task, test and reference solution comes from it. A test asserts this can't be changed (same rule as G9's always-`enforce` list). |
| **Router** (9.8) | **Gemini** | MiniMax-M3 | by the owner, through HANDOFF |
| **Ambiguity blind solvers** (W9, k=3; also the k=2 blind solver for bug fixes and refactors) | **Gemini** | MiniMax-M3 | by the owner, through HANDOFF |
| **Primary Judge** (9.6) | **Gemini**, once its calibration (9.7) passes for that task type. **Until then MiniMax-M3 is primary and Gemini sits on the panel.** | MiniMax-M3 | automatic, by calibration result (P12) |
| **Panel (P10)**, 2 extra opinions, from families that differ from the primary Judge | Primary Gemini → **Groq + MiniMax-M3**. Primary MiniMax → **Groq + Gemini**. | for each slot: the other non-primary provider, then MiniMax-M3.1-Flash | automatic |
| Candidate eval (`--eval`) | MiniMax-M3.1-Flash | — | no change in this plan |

- **Head A's prompt is the same** whichever provider runs the ambiguity samples. They use the same edit-block format and the same G1 context, and format failures are still excluded from the count (W9).
- **The ledger records the provider and model of every sample.**
- **Every fallback hop is logged** (`provider_skip`, `provider_cap`, `provider_error`, `provider_misconfigured`), and the README says which providers actually did each role.

**Tests:**
- no extra keys → MiniMax only;
- Gemini only;
- Groq only;
- both;
- Gemini's $10 cap reached → MiniMax takes over;
- Groq's daily cap reached → the next provider takes over;
- a misconfigured Gemini (only one of its two variables) → Gemini stays off;
- author roles can't be reassigned.

**Budget and rate limits (per provider, from `modes.json`, enforced by P11 and the H6 limiter):**
- **Gemini, paid tier, $10 cap:**
  - Cost of each call = the response's `usage` token counts × the per-token prices the **owner enters in `modes.json` from Google's pricing page** for the chosen model. **Never guess the prices.** If the price fields are empty, Gemini stays off (`provider_misconfigured`).
  - Each call reserves its estimated cost before it starts, so parallel calls can't overshoot.
  - Rate limits default to 30 calls a minute. The owner may raise this from the limits AI Studio shows for the project.
  - Stop at $10: the roles fall back to MiniMax and log `provider_cap`. The ledger header carries the Gemini spend alongside the MiniMax spend.
  - Expected use: a few hundred checking calls of about 8.5K tokens each, which should cost a few dollars at Flash prices; the $10 is a ceiling, not a target.
- **Groq, free tier, $0** (limits documented in the scaler course: about 8,000 tokens per minute and about 200,000 tokens per day per model, with gpt-oss reasoning tokens counting):
  - **at most 1 call every 60 seconds and 25 calls a day**;
  - JSON-object mode, `reasoning_effort: "low"`, a 60s timeout and 1 retry on rate limiting;
  - Judge input over 7,000 tokens is trimmed (patch context lines first, then test docstrings); if it's still too large, the slot falls back.
- **If Groq ever bills, or if Gemini would go past $10, stop and ask the owner.**

**Data boundary:**
- Only public open-source repo content and generated task text are sent to Gemini or Groq. Request text passes the G4 input guard first. Never send secrets, personal data or anything from `.env`.
- Gemini's paid tier and Groq's free tier have different data terms, so the G10 risk-register row lists both.

**Calibration and modes:**
- Run calibration (9.7) for **every provider that judges**. Do **Gemini first**, because it decides who is the primary Judge. `judge-calibration.json` reports each provider separately, plus Cohen's κ (an agreement score that corrects for chance) for each pair that both ran.
- P12 modes are kept **per task type and per provider**. A provider that hasn't been calibrated may sit on the panel, but its verdict counts as `uncertain` until it is calibrated, and it can't be the primary Judge.
- Groq's calibration pass is 20 calls, which fits one day's cap; run it the day before the panel needs Groq.
- There is one agent card (G7) per provider-role pair actually in use, e.g. `judge-gemini`, `judge-groq`, `router-gemini`, `solver-gemini`.

#### H8. ForgeBench as an MCP server (section 5 MCP basics and the section 6 gateway; stretch, cut first)
- **File:** `backend/mcp_server.py`, using the official `mcp` Python SDK as an **optional** dependency (`pip install .[mcp]`). The core runtime doesn't need it.
- **Tools:**

  | Tool | Behaviour | Default |
  | :--- | :--- | :--- |
  | `list_tasks`, `get_task` | read-only | allowed |
  | `validate_task` | offline gates, no spend | allowed |
  | `simulate_request` | replays a recorded flow (`--simulate`) | allowed |
  | `route_request` | the Router only; small spend, counted against the request-mode sub-cap | allowed |
  | `build_task` | the full live pipeline | **denied** unless the server starts with `--allow-live`; P11 still applies |

- **Resources and prompts:** `harbor_tasks/<slug>/…` files are exposed as resources, and the business-request template as a prompt.
- **The tool table works like the Cedar policies in the course:** default deny, a `forbid` rule wins, and the rules live in `modes.json`. The table goes in the factory agent card (G7).
- **Tests and demo:** `tests/test_mcp_server.py` uses the SDK's in-memory client and stubs; it is skipped if `mcp` isn't installed. For the demo, show a coding agent (e.g. Claude Code) calling `route_request` and `simulate_request` on a ticket.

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
| Groq checker (H7): free tier, under the H7 rate limits | $0.00 |
| **Gemini checkers (H7): paid tier, separate cap from the owner's credits, not part of the $12** | **$10.00** |
| **Total** | **$12.00** |

The orchestrator enforces each sub-cap (P11) from the ledger's `totalCostUsd`. Part G and Part H are $0, apart from the H4 Router context, which is counted in the calibration and demo lines above. Gemini (H7) is tracked against its own $10 cap; MiniMax and Gemini spend are shown separately in every ledger header and in the scorecard (H1). Groq stays free; if it ever bills, stop and ask the owner.

## Build order, cut order and must-ship items
These are defined **once**, in the Executive summary: the **Schedule** (build order and checkpoints) and the **Tiers** (what is cut first and what must ship). Neither TASK-TYPES-PLAN's cut order nor SCORE-PLAN's applies to W8–W12.

## Done when (replaces TASK-TYPES-PLAN's, which still applies for task counts)
**Every Tier 0 box must be ticked.** A Tier 1 or Tier 2 box is either ticked or listed as cut in the README disclosure.

- [ ] Policy tests and the replay test are green; nothing reaches `accepted` with a failed gate.
- [ ] Every candidate in the W9–W11 runs has Judge events; `judge-calibration.json` exists, and P12 is disclosed if the targets were missed.
- [ ] `router-calibration.json` has the 12-request confusion matrix; at least 1 request shows `needs_clarification` and 1 shows `misroute`.
- [ ] At least 1 business request went end to end to a Docker-verified task (nop 0.0 / oracle 1.0).
- [ ] `resume --review` handles all 4 human decisions in tests, and a human `accept` on a gate-failed item is refused.
- [ ] TASK-TYPES-PLAN task counts are met (or the cuts are disclosed), and the Studio, README, deck and video show the flow diagram and the agent timeline.
- [ ] Every agent has a card; `docs/AGENT-CARDS.md` is generated and fresh; G1 and G3 load from the cards; `test_agent_cards.py` is green.
- [ ] `blindness-audit.json` shows 0 violations across all v2 runs; the G2 fixtures refuse a test-bearing Head A prompt.
- [ ] Every v2 ledger passes `test_ledger_integrity.py`; exports contain only `published` tasks; a `quarantine` round trip is tested.
- [ ] `modes.json` is recorded in each ledger header; P1, G2 and the secret and PII guards are proven non-configurable; the Judge's mode matches its calibration.
- [ ] `docs/GOVERNANCE.md` exists, and every evidence file its risk register names exists.
- [ ] Every item prints a journey line, and `request --simulate` reproduces a recorded run's decisions without an API key.
- [ ] `factory-scorecard.json` exists, is recomputed by its test, and drives the README headline numbers and the Studio KPI strip (H1).
- [ ] Judge prompts carry a trusted-facts block, and the contradiction-check fixtures pass (H2). Every card's `outputSchema` equals its Pydantic model's schema (H3).
- [ ] `router-calibration.json` reports retrieval recall@5 and the P14 out-of-scope precision, marked in-sample (H4).
- [ ] Memory lessons are per repo, every one points at a real ledger event, a test proves click lessons never reach a marshmallow prompt, and `repeatFailureRate` is reported (H5).
- [ ] The parallel-call ledger is identical across 5 runs with random stub delays (H6).
- [ ] H7: the provider registry and the fallback chain pass all 8 tests; author roles are proven fixed to MiniMax; Gemini spend stayed ≤ $10 and is reported separately; Gemini's calibration decided the primary Judge for each type; calibration and κ are reported for each provider that judged; `.env.example` lists the Groq and Gemini variables. H8: either `test_mcp_server.py` passes, or the cut is disclosed.
- [ ] `--orchestrated` passed one live proposal end to end with an exact replay before it became the default; `--legacy` still worked until the freeze.
- [ ] Checks for the fixes in this final version: P15 and the rule evaluation order are tested; the G2 shared-Interface fixture passes; the Judge mode is recorded per type; request-mode bug fixes wait for a human `accept`; the count tests use `published`.
- [ ] `VERIFY_SUBMIT=1 ./scripts/verify.sh` passes, and the byte-identity guard is green.

## Guardrails (in addition to TASK-TYPES-PLAN's)
- **LLMs never make the final call on correctness.** Every LLM output is schema-validated before the orchestrator reads it, and malformed output becomes a resample or an escalation, never a pass.
- **Policy stays pure:** `policy.py` stays free of I/O so the replay stays exact. Any threshold change is a code change with a test.
- **Disclosure:** never hand-edit a Judge verdict, a Router label or a human decision in a ledger. From v2 on, the hash chain makes any edit fail the check.
- **No new runtime dependencies for Parts G and H:** stdlib plus what the backend already uses (FastAPI already brings in Pydantic). No Cedar, OpenTelemetry SDK, vector database, embedding model or vendor SDK. The one exception is H8's optional `mcp` extra, which the core never imports.
