# H5 Request: Hybrid repo memory for Head 0 (owner decision, 5 Dec)

Owner: Antigravity.
- Worker 1 (`backend/`): steps 2–4.
- Worker 3 (`scripts/`, `seed/memory/`, `tests/`, docs): steps 1, 5, 6.

Linked from `docs/HANDOFF.md` → Requests.

**Status:** in scope for submission as **S12 step 3** (owner, 5 Dec). Build steps 1–5 and 6.3–6.5 before the Flash mining run. Step 6.2 (the Studio card) and the A/B measurement move to finale backlog B2. Cut line: 19:00 IST on 5 Dec. If it isn't green by then, revert it and run without memory.
**Time box:** 3 hours. If the gates aren't green by then, revert everything and keep today's H5, which stays disclosed as it is.

## Why
- **The store exists, but the factory doesn't use it.** H5 (`backend/factory/memory.py`, `seed/memory/click.json`) holds 4 hand-seeded lessons.
  - Only the request-mode Router reads them (`backend/cli.py` `query_lessons(limit=10)`).
  - The mining path (`generate --propose`), which produced every accepted task, never reads memory.
  - Nothing writes lessons automatically.
- **Within a batch, Head 0 already learns.** Rejections are appended to `negative_feedback`.
  - Nothing carries over between batches.
  - The scorecard shows the cost: `repeatFailureRate = 0.6154` overall (`0.6047` for click). 62% of rejections repeat a (module, reason) pair an earlier batch already hit.
- **Goal:** turn the store into a hybrid memory and feed it to Head 0.
  - **Episodic:** lessons distilled from the ledgers.
  - **Procedural:** promoted rules.
  - **Hybrid retrieval:** deterministic scoring.

## Hard rules
1. **No live model calls,** from MiniMax, Gemini or anyone else. Everything is built from committed ledgers and checked with mock tests.
2. **Click only** for the committed memory file (`seed/memory/click.json`).
   - The code must stay profile-generic. A test with a fixture profile proves that.
   - Don't write `seed/memory/marshmallow.json`.
3. **Never edit a committed ledger** (G11).
   - No changes to `harbor_tasks/`.
   - No changes to any per-slug evidence row.
   - The 12 click tasks and their evidence must stay byte-identical.
4. **Blindness is unchanged.**
   - Only the Router and Head 0 may receive lessons.
   - Head A, Head B, the Judge, `grounding_check` and the candidate stay forbidden (the broker rules plus `audit_blindness.py`).
   - The audit must still show 0 violations.
5. **Memory is advisory.**
   - It goes into the Head 0 prompt only.
   - It never vetoes, never skips a dimension, and never changes P1–P15, a gate or a threshold.
6. **Offline replay is unchanged.**
   - `--simulate` must not read memory.
   - `pytest tests/test_orchestrator_replay.py -q` must still give `38 passed` (29/30 exact plus the 1 disclosed divergence).
7. **Every step ends with all of these:**
   - `VERIFY_SUBMIT=1 ./scripts/verify.sh`
   - `bash scripts/judge_run.sh --quick`
   - the replay test

## Step 1: Episodic distiller (Worker 3)
New script: `scripts/distill_memory.py [--profile click] [--check]`. It reads every schema-v2 ledger in `seed/evidence/` for the profile's repo and writes `seed/memory/<profile>.json`. Same style as the other generators: no LLM, and `--check` fails if the file is stale.
- **One lesson per terminal rejection or escalation.** Map:
  - P1 or a gate reject → `gate_failure_pattern`, or `rejected_proposal` if Head 0 failed;
  - Judge `revise`, P15 or P10 → `judge_critique`.
- **`module`:**
  - the item's first `targetModules` entry;
  - if there is none, the dimension's first profile module;
  - if there is neither, `"*"`.
- **`reason`:** one line built from recorded fields only: gate name, slug, and the numbers (for example `noveltyScore=0.54 < 0.55`, `F2P 5/8`, `ambiguity 1/3`). Copy no free text from model output.
  - Exception: for `judge_critique`, add the Judge's `ungroundedTests` names.
  - Never add test bodies, patch text or instruction text.
- **`evidence`:** `{runId, eventHash}` of the terminal event. `verify_evidence_reference` must pass for every lesson.
- **Deterministic:**
  - `lessonId = "les-" + sha256(runId + eventHash)[:10]`;
  - `createdAt` = the event's own timestamp, not the current time;
  - sort by (`createdAt`, `lessonId`).
- **Skip some failures entirely.** These are provider or infrastructure failures, not lessons about the repo:
  - MiniMax `429` / Token Plan or `529`;
  - timeouts;
  - Docker-down errors.
- **The 4 existing hand-seeded lessons:** keep any that the distiller reproduces (same `eventHash`). Drop the rest only if their evidence no longer verifies.

## Step 2: Procedural rules (Worker 1, `memory.py`)
- Add a `procedural_rule` kind to `LessonKind` / `VALID_LESSON_KINDS`.
- **Promotion:** a rule is created when the same (`module`, gate) pair appears in 2 or more distinct `runId`s.
- **Rule fields:**
  - `support` (the count);
  - `evidence`: a list of every supporting `{runId, eventHash}`, each one verified;
  - `reason`: a one-line pattern, for example `"src/click/types.py: novelty gate failed in 3 runs (ParamType variants; min 0.55)"`.
- **Determinism:** rules are recomputed by the distiller on every run and are never edited by hand. `lessonId = "rule-" + sha256(module + gate)[:10]`.

## Step 3: Hybrid retrieval (Worker 1, `memory.py`)
Extend the method to `query_lessons(*, modules=None, query_text="", limit=10)` and keep the current call working.

`score = 0.45·moduleMatch + 0.35·lexical + 0.10·recency + 0.10·kindWeight`
- **`moduleMatch`:**
  - 1 if the lesson's module is in `modules`;
  - 0.5 if it shares the package directory;
  - otherwise 0.
- **`lexical`:**
  - BM25 of the lesson's `reason` against `query_text`;
  - use `retrieval._tokenize`, so camelCase and snake_case are split;
  - normalise to 0–1 within the candidate set.
- **`recency`:** the batch rank in the ledger order, from 0 (oldest) to 1 (newest). Don't use the clock.
- **`kindWeight`:**
  - `procedural_rule` 1.0;
  - `judge_critique` 0.8;
  - `gate_failure_pattern` 0.6;
  - `rejected_proposal` 0.4;
  - others 0.2.
- **Ordering:** ties break on `lessonId`. Return each lesson's `score` and its parts, for the ledger.
- No embeddings and no new dependency. Fewer than 100 lessons don't need them, and this keeps everything deterministic.

## Step 4: Feed memory to Head 0 in mining mode (Worker 1, `cli.py`)
- In `_cmd_generate_propose`, query once per slot:
  - `modules`: the slot dimension's profile modules;
  - `query_text`: the dimension behaviour plus the instruction style;
  - `limit`: 5.
- **Map each lesson into `negative_feedback`** as `{"slug": "<kind>:<module>", "reason": <reason>, "source": "memory", "lessonId": ...}`.
  - Put memory items **before** the in-batch items.
  - `propose_contract` keeps the last 12, so recent in-batch feedback wins if the list overflows.
- **Flags:** `--memory` / `--no-memory`.
  - Default on for `--live` mining.
  - Always off under `--simulate`, and in non-live demo mode.
- **Ledger:** record it on the Head 0 / specialist event:
  - `parsedOutput.memoryLessonIds`;
  - `parsedOutput.memoryScores`;
  - `artifactsShown` gets a `memory_lessons` kind entry, so `audit_blindness.py` sees it and checks that Head 0 is allowed it.
- **Router:** request mode switches to the same hybrid query, with `query_text` = the request text.

## Step 5: Tests (mock only)
- **Distiller:**
  - `--check` freshness, like `test_difficulty.py`;
  - running it twice gives identical bytes;
  - every lesson's evidence verifies;
  - provider-failure events are skipped;
  - no test body or patch text appears in any `reason`.
- **Rules:**
  - 2 runs with the same (module, gate) give 1 rule with `support=2`;
  - 1 run gives none.
- **Retrieval:**
  - module match outranks a lexical-only match;
  - a rule outranks an episodic lesson at equal module match;
  - order is deterministic on ties;
  - the old `query_lessons(limit=10)` call still works.
- **Head 0 wiring:**
  - memory items reach the Head 0 prompt;
  - they are not in the Head A or Head B messages;
  - none are passed under `--simulate` or `--no-memory`;
  - `memoryLessonIds` is in the ledger event.
- **Profile isolation:** a fixture profile only reads its own file.
- **Blindness:** `audit_blindness.py` on a fixture ledger with a `memory_lessons` artifact on Head 0 passes. The same artifact on Head A fails.

## Step 6: Evidence and docs (Worker 3)
1. Run `distill_memory.py`, `sync_frontend_seed.py` and `audit_blindness.py`. Commit the new `seed/memory/click.json`.
2. Add a Memory card to the Studio "Agents & Policy" panel if there's time. It's read-only and shows:
   - the count of lessons by kind;
   - the top 3 rules with `support`;
   - the current `repeatFailureRate`.

   Cut this first if time runs out.
3. **`docs/DISCLOSURES.md`:** move H5 from "delivered" to "delivered as hybrid memory". One line covering:
   - distilled from ledgers;
   - rules promoted at 2 or more runs;
   - hybrid deterministic retrieval;
   - fed to Head 0 and Router only;
   - **"no live before/after measurement yet; baseline `repeatFailureRate = 0.6154` (click `0.6047`)"**.
4. **README:** one row in the governance/agents section. Don't claim a yield improvement.
5. **`docs/AGENT-CARDS.md` and the `head0` card:** list `memory_lessons` as an allowed input. The plan already allows it (`ORCHESTRATION-PLAN.md`); the card should match.

## Step 7: Report in HANDOFF (keep it under 80 lines)
- Lesson counts by kind, and the rule count with the top 3 rules.
- Blindness audit result, replay result, the three gates.
- Confirmation of no changes to `harbor_tasks/`, any ledger, or any per-slug evidence row.
- Whether the Studio card shipped or was cut.

## Later (finale only, needs MiniMax quota)
Run one click mining batch with `--memory` and one with `--no-memory`, with the same seed slots and budget, then compare `repeatFailureRate` and yield. Only then can the deck claim memory improves the factory.
