# ForgeBench Task-Types Plan: Bug Fix, Refactor, Business-Language Requirements (W8–W12)

**Owner:** Antigravity, starting after `docs/SCORE-PLAN.md` W7.
**Amended by `docs/ORCHESTRATION-PLAN.md` (FINAL, latest version), which wins wherever the two conflict:** a deterministic orchestrator drives these workers, with a Router (request mode), a Judge and a human review queue. It adds sections 8.10, 9.6–9.8, 12.x and Parts G (boundaries, visibility, governance) and H (scorecard, grounding, memory, interfaces). It splits the $12 into sub-caps, and it sets the **dated schedule, tiers and owners**, which **replace the cut order and "Done when" below**. Read its Executive summary before starting W8.
**Ordering:**
- Do W7's deck and video **prep** now. **Record the video at 6 Dec 12:00 IST whatever state W12 is in**, and finalise the README numbers after the 6 Dec 08:00 feature freeze (ORCHESTRATION-PLAN schedule).
- If time runs out, W7 ships as is and this plan is cut in the order given at the bottom.

**MiniMax budget:**
- This plan has its **own cap of $12**, separate from SCORE-PLAN's $15. **The owner must approve it in `docs/HANDOFF.md` before the first live run.**
- Offline work (W8 and the smoke packages) needs no approval.

**Why:**
- Today the factory only makes *additive feature* tasks, written as precise technical specs.
- Real software work also includes **bug fixes** and **refactors**. Requirements often arrive in **business language** (the brief's own example: "add discount codes to a shopping app").
- Adding these gives three axes of variation: task type × instruction style × subsystem, across 2 repos. That raises Meaningful Variation and Practical Impact.
- The new deterministic gates also raise Accuracy and Originality:
  - an ambiguity gate;
  - a black-box test gate;
  - a gate that proves the refactor's helper is really used;
  - a history scrub for bug-fix environments.
- **Target: rubric score ≥ 8.5/10.**

**Design rule (the pitch):** AI workers write the requirement, the solution and the tests. **Deterministic gates prove the task can be graded before it ships**: it's unambiguous, it can be solved from the text alone, its tests check behaviour rather than implementation details, and it doesn't leak the answer.

Reference functions **by name**, not by line number, because `synthesizer.py` and `cli.py` are changing fast.

---

## W8 — Shared framework (offline, $0, ~2–3h)

### 8.1 Schema (additive only; curated packages must stay byte-identical)
- Add 4 fields to `FeatureContract` (`backend/factory/blueprints.py`), all with defaults:
  - `task_type: Literal["feature","bugfix","refactor"] = "feature"`
  - `instruction_style: Literal["technical","business"] = "technical"`
  - `interface: list[str] = []`: the entry points the solver is allowed to rely on.
  - `acceptance_criteria: list[str] = []`
- Add `TaskContract = FeatureContract` as an alias. Don't rename the class.
- `VariationDimension` stays frozen. It is still the subsystem axis.
- Add matching optional fields to `TaskPackageSummary` / `TaskPackageDetail` in `backend/app/schemas.py`:
  - `taskType`
  - `instructionStyle`
  - `basePatch` (bug fix only)
  - `ambiguity` (k samples, passes)
- **`render_task_toml` (`packager.py`)** writes `task_type` and `instruction_style` under `[metadata]` **only when they differ from the defaults**. The byte-identity guard (non-live `generate --count 5` == committed curated tasks) must stay green.

### 8.2 Task-type registry: new package `backend/factory/tasktypes/`
- `__init__.py` defines `TaskTypeSpec`, with the per-type gate thresholds from the table below and the hooks each type needs.
- **Every gate consumer reads thresholds from the registry, not from literals.** Today these literals are hard-coded in several places:
  - `4 <= f2pTotal <= 8` and `mutantsKilled >= 3` in `backend/cli.py` (`_cmd_generate_propose`, `_cmd_validate`);
  - the same F2P range in `synthesizer.py` (`_synthesize_head_b`, `synthesize_contract`).

| Gate | `feature` (today) | `bugfix` | `refactor` |
| :--- | :--- | :--- | :--- |
| Base the agent sees | `base_commit` | `base_commit` + `base.patch` (bug injected, git history scrubbed) | `base_commit` |
| nop / oracle | 0.0 / 1.0 | 0.0 / 1.0 | 0.0 / 1.0 |
| P2P on the reference solution | all pass | all pass | all pass (behaviour preserved) |
| F2P count | 4–8 | 2–6 | 3–8 |
| Mutation gate | ≥3 patch mutants killed by F2P | none (the fix is 1–15 lines); record sibling-mutant kill rate as evidence | ≥3 mutants of the **new helper** killed by the **existing P2P suite** (proves the call sites really go through the helper) |
| Blind solver (Head A from the instruction only) | k=1 (technical), k=3 with ≥2 passing (business) | k=2, ≥1 passes | k=2, ≥1 passes (k=3 with ≥2 if business) |
| Leak gate | no code or diff markers | also no file paths, line numbers, private (`_x`) names, or identifiers that occur only in the removed or added lines | no code; interface names only |
| Black-box test gate (8.4) | business style only | always | always (structural tests go through `fb_structure`) |
| Novelty / dedupe | symbols + Jaccard < 0.45 | unique `(file, qualname)` of the bug site | unique `(file, set of qualnames)` |
| Upstream non-existence | symbols absent on base and `main` | n/a | helper name absent on base and `main` |

- **CLI:** add `--task-types feature,bugfix,refactor` and `--styles technical,business` to `generate`. The default for both is today's behaviour. Proposal slots cycle round-robin over type × style × the profile's dimensions, and the ledger records `taskType`, `instructionStyle` and `profile` for every proposal.

### 8.3 Contract gates branch by type
`validate_proposed_contract` (in `synthesizer.py`) calls `spec.validate_contract(...)`:

| Type | Gate |
| :--- | :--- |
| `feature` | Exactly today's logic, untouched. |
| `bugfix` | No proposed symbols, API contract or error contracts required. Requires a bug-report instruction (8.5 template) plus the leak gate in the table above. |
| `refactor` | Requires `interface` to name the helper with its signature and location, plus 2–4 call sites. Requires upstream non-existence for the helper only. `error_contracts` is optional. |

### 8.4 Black-box test gate (new `tasktypes/blackbox_gate.py`)
- **What it checks:** an AST scan of the test file Head B wrote.
- **Allowed imports:** stdlib, `pytest`, the package, and `fb_structure` (refactor only).
- **Allowed package names:** every `pkg.X` / `from pkg import X` must be in the **existing public API** at the base commit (`RepoCartographer` exports) or in `contract.interface`.
- **Rejected:** private attributes (`._x`) unless listed in `interface`, and `inspect.getsource` / source-text asserts.
- **Feedback:** violations go back to Head B as repair feedback, which is allowed under the blind policy because it never shows Head A's code.

### 8.5 Instruction templates (new `tasktypes/templates.py`; the Grading Rules footer always comes from `normalize_grading_rules`)

| Template | Sections |
| :--- | :--- |
| **Technical** | Today's format. |
| **Business** (feature or refactor) | `## Context` (who is asking and why) → `## User story` → `## Acceptance criteria` (3–8 numbered items, each observable) → `## Interface` (the only names the solver must use, with signatures) → `## Out of scope` → `## Grading Rules`. No code fences outside `## Interface`. |
| **Bug report** (bug fix) | `## Summary` → `## Environment` (repo and version) → `## Steps to reproduce` (public API or CLI usage only) → `## Expected` → `## Actual` → `## Impact` → `## Grading Rules`. |

### 8.6 Shared structural-assertion helper (refactor only)
- Add `backend/factory/templates/fb_structure.py`, a deterministic library we write ourselves, never an LLM. The packager copies it into the task's `tests/`. It provides:
  - `calls(module, qualname, callee) -> bool`
  - `max_statements(module, qualname) -> int`
  - `has_clone(module, qualname, fingerprint) -> bool`: compares AST shape with names normalised.
  - `signature_of(module, qualname)`
- Head B's structural tests must use only these helpers.

### 8.7 Verifier and packager plumbing (every consumer of a clean base)
- **`WorktreeVerifier`:** `_create_worktree(..., base_patch: str | None = None)` applies the base patch and commits it inside the worktree. Thread `base_patch` through:
  - `evaluate_patch_in_worktree`
  - `run_ast_mutation_check`
  - `verify_task_package`
  - `_apply_edit_blocks_in_worktree`
- **Every caller that needs `base_patch`:** each must read `environment/base.patch` when it exists, or bug-fix tasks score nop = 1.0 on a clean base and fail:
  - `_cmd_validate`
  - `--eval` / `run_candidate_eval`
  - `scripts/orthogonality.py` (pair only tasks of the same repo and type; report bug fix and refactor separately)
  - `scripts/repeatability.py` (SCORE-PLAN W5)
  - `scripts/export_swebench.py` (add a `base_patch` field for bug fixes and disclose it)
  - `scripts/sync_frontend_seed.py`
  - `backend/app/main.py`
  - the Studio `BeforeAfterInspector.tsx` ("Before" = the buggy source)
- **`HarborPackager.write_package`:** for bug fixes, write `environment/base.patch` and a Dockerfile that runs these steps:

  ```dockerfile
  COPY base.patch /tmp/base.patch
  RUN git clone <clone_url> /app && cd /app && git checkout <base_commit> \
      && git apply /tmp/base.patch && rm /tmp/base.patch \
      && rm -rf .git && git init -q && git add -A \
      && git -c user.name=ForgeBench -c user.email=forgebench@localhost commit -qm "Initial import" \
      && pip install --no-cache-dir -e . pytest==<ver> <extraTestDeps>
  ```

  `solution/feature.patch` stays the reference-solution filename (`solve.sh` and the grader use it). For a bug fix it is the reverse of `base.patch`.
- **Grader:** `tests/grade.py` does not change. Bug fix: on the buggy code P2P or F2P fails, so nop = 0; the oracle fix scores 1.0. Refactor: P2P passes on base but the structural F2P fails, so nop = 0.

### 8.8 Go/no-go smoke packages (before any LLM worker; do not commit them to `harbor_tasks/`)
- **Location:** build them by hand under `.cache/smoke/`.
  - One bug fix: a 1-line bug in click and 2 regression tests.
  - One refactor: extract a helper, with `fb_structure` tests.
- **Checks:**
  - Run `harbor lint`, then Docker `-a nop` (expect 0.0) and `-a oracle` (expect 1.0).
  - In the bug-fix agent container, `git log --all --oneline | wc -l` is `1`, and the original line is absent everywhere (`grep -r`).
  - In the refactor task, `import fb_structure` works under the grader's call: `pytest -c /dev/null --rootdir /tests`.
- **If any check fails, stop that type and log it in HANDOFF.**
- **Docker probe:** add `scripts/probe_bugfix_leaks.sh`, which repeats the history and leak checks on every bug-fix task.

### 8.9 Offline tests to add (fixtures only, no network or API)
- **Leak gate:** reject a report that contains a path, a line number, a private name or a removed-line identifier.
- **Black-box gate:** reject a test that uses a private attribute or a name outside the allowlist.
- **`fb_structure`:** each helper on a real click module.
- **Smell detector (W11):** finds at least 1 duplicate block in the click source.
- **Bug-fix Dockerfile:** renders the scrub steps.
- **`render_task_toml`:** byte-identical for defaults.
- **Thresholds:** loaded from the registry for each type.

---

## W9 — Business-language requirements and the ambiguity gate (first live type, ≤ $3)
1. **Head 0, `style=business`:** a new branch of `propose_contract` that uses the business template (8.5). It must fill `interface` (minimal) and `acceptance_criteria`.
2. **Head B prompt (business):** test only through `## Interface` and the existing public API. One test per acceptance criterion where possible. The black-box gate (8.4) is enforced.
3. **Ambiguity gate** (new `tasktypes/ambiguity.py`):
   - Run Head A k=3 times independently, using `_synthesize_head_a`, with temperatures 0.2, 0.5 and 0.8.
   - **Only count a sample if its edits applied and P2P passed.** Re-sample a format failure once, then drop it from the count. This keeps edit-block reliability from showing up as ambiguity.
   - **Accept** if at least 2 of the valid samples pass every F2P test.
   - **Refine once** if exactly 1 sample passes, or 0 of ≥2 valid samples pass:
     - Head 0 gets the *names of the failing acceptance criteria and the test names*, never code.
     - It rewrites the instruction. Then run the gate again.
   - If it still fails, reject with `underspecified` in the ledger.
   - Record `ambiguity: {k, valid, passed, refined}` in the ledger and the seed.
4. **Run:**
   ```bash
   generate --propose 6 --task-types feature --styles business --live --harbor --fetch-upstream \
     --ledger-out seed/evidence/factory-run-business.json
   ```
   Split the 6 proposals across click and marshmallow, using `--profile`.
5. **Acceptance:** at least 3 accepted business-style feature tasks, across both repos.

## W10 — Bug-fix tasks (≤ $4)
1. **Bug Smith** (new `tasktypes/bugsmith.py`) picks a public-facing function in the dimension's modules. It has two sources:
   - **(a) Procedural:** `AstMutationEngine.generate_mutants`, with `target_lines` set to the function body.
   - **(b) LLM rewrite:** Head X sees **that function's real source** and returns an edit block that adds one subtle, realistic bug (off-by-one, wrong default, a missed edge case, a wrong precedence). It also returns hidden `bug_notes`, which never reach Head A or Head B.
2. **Bug gates:**
   - The edit applies and the package imports.
   - It touches 1 function and at most 15 lines, outside `tests/`.
   - Classify it with the existing suite:
     - **`ci_red`:** it breaks 1–10 existing tests. Those stay visible in the agent's repo and act through the P2P gate.
     - **`escaped`:** it breaks 0 existing tests, so only the hidden regression tests catch it. This kind is harder and more realistic.
   - The run should yield at least 1 `escaped` bug.
   - Dedupe on `(file, qualname)`.
3. **Reporter, Head R** (new `tasktypes/reporter.py`):
   - Sees the bug diff, the `bug_notes` and the failing-test output.
   - Writes a bug report from a user's point of view (8.5 template).
   - The **leak gate** is strict and enforced: no paths, line numbers, private names, or identifiers that appear only in the diff.
4. **Head B** writes regression tests from the report and the public API only (blind; black-box gate enforced).
   - Gate: the tests **fail on the buggy code and pass on the fixed code**.
   - For `escaped` bugs, this is the only F2P evidence.
5. **Head A** fixes the bug blind, from the report and the buggy source: k=2, and at least 1 sample must pass all tests (proves the bug can be solved from the report).
   - The reference solution is always the reverse of `base.patch`.
   - Record Head A's solve rate as an early difficulty signal.
6. **Run:**
   ```bash
   generate --propose 7 --task-types bugfix --live --harbor --ledger-out seed/evidence/factory-run-bugfix.json
   ```
   - Do 4 on click and 3 on marshmallow (cut from 8 to 7 to fund Judge calls).
   - Use about half procedural bugs and half LLM rewrites, and record `bugSource` for each.
7. **Acceptance:**
   - At least 4 accepted bug-fix tasks, with at least 1 `escaped` and at least 1 per repo.
   - Each passes Docker nop 0.0 / oracle 1.0.
   - `probe_bugfix_leaks.sh` passes on all of them.

## W11 — Refactor tasks (≤ $3; cut first if late)
1. **Smell detector** (new `tasktypes/smells.py`, deterministic) finds three kinds of candidate in the profile's modules:
   - near-duplicate blocks of 5 or more statements across functions (AST hash with names normalised);
   - functions longer than 60 lines;
   - functions with more than 12 branches.

   It ranks them and attaches the real source excerpts.
2. **Head 0, `type=refactor`:** picks one candidate and writes a tech-debt ticket, technical or business style.
   - The `interface` pins the helper's name, signature and location.
   - It names 2–4 call sites that must call the helper.
   - Behaviour must not change.
3. **Head A** writes the refactor as edit blocks. **Head B** writes:
   - `fb_structure`-based structural tests: the helper exists with the right signature, each call site calls it, and the old duplicate is gone;
   - direct behaviour tests of the helper.
4. **Gates:**
   - All P2P tests pass on the refactored code. This is the behaviour-preservation proof.
   - F2P fails on base and passes on the reference.
   - **Helper-usage mutation gate:** `AstMutationEngine` on the helper's body, and at least 3 mutants must be killed by the **existing** suite.
   - Blind solver: k=2, at least 1 passes.
   - Record the change in lines of code and in branch count as evidence.
5. **Run:**
   ```bash
   generate --propose 6 --task-types refactor --live --harbor --ledger-out seed/evidence/factory-run-refactor.json
   ```
6. **Acceptance:** at least 2 accepted refactor tasks, each with Docker nop 0.0 / oracle 1.0 and the helper-mutation gate passing.

## W12 — Evidence, Studio, README, deck (~2h)
- **Candidate eval:**
  - Run SCORE-PLAN W4's v3 edit-block candidate eval (`low,medium`) on every new task.
  - In `difficulty.json`, group the difficulty spread **by task type**.
- **Variation matrix:** repo × task type × style × dimension, as an evidence card plus `seed/evidence/variation.json`.
- **Studio:**
  - Task-type and style badges, with filters.
  - Bug-fix tasks show **Before (buggy) vs. After (fixed)** with the report.
  - Refactor tasks show the line and branch deltas and the helper-mutation evidence.
  - Business tasks show the ambiguity result (`k/valid/passed/refined`).
  - The ledger shows every run, per type and repo.
- **README:**
  - Add a "Task types & instruction styles" section with the gate table from 8.2.
  - Update the headline numbers and the honest-disclosure section.
  - Then finish SCORE-PLAN W7: deck slide 4 shows the 3 types and the ambiguity gate, and the video adds 15 s on a bug-fix task.
- **Gates:**
  - `VERIFY_SUBMIT=1 ./scripts/verify.sh`
  - `validate --harbor` for each profile; every task, including bug-fix tasks via `base.patch`, gives nop 0.0 / oracle 1.0
  - the byte-identity guard stays green

---

## Cut order (first cut → last cut) — superseded by `docs/ORCHESTRATION-PLAN.md`
1. W11 refactor
2. W10 LLM-rewrite bug source (keep procedural bugs)
3. W9 refine-once loop (keep the ambiguity gate)
4. W12 Studio filters

**Never cut:** the W8 smoke go/no-go, the leak and black-box gates, `base.patch` support in `validate`, and the README disclosure.

## Guardrails (in addition to SCORE-PLAN's)
- **Disclosure:** never hand-edit generated patches, tests or reports. Disclose any normalization.
- **Blind policy:** Head A never sees tests, the diff or `bug_notes`. Head B never sees Head A's code or the bug diff. Only Head R sees the bug diff, and its output must pass the leak gate.
- **Live spend:** none until the owner approves the $12 cap in HANDOFF. Stop at the cap, using the ledger's `totalCostUsd`.
- **Per-workstream gates:**
  - `VERIFY_FAST=1 ./scripts/verify.sh`
  - `pytest -q tests/ backend/tests`
  - `validate --harbor --profile <p>` on the new tasks
  - `python3 scripts/sync_frontend_seed.py`
  - update HANDOFF (keep it under 80 lines)
- **Escalation:** after 2 failed strikes on the same bug, write the escalation in HANDOFF for Claude's `surgical-debugger`.

## Done when (task counts still apply; full list in `docs/ORCHESTRATION-PLAN.md`)
- [ ] W8: offline tests are green, both smoke packages pass Docker, the bug-fix leak probe passes, and the byte-identity guard is green.
- [ ] At least 3 business-style feature tasks, with `ambiguity` recorded.
- [ ] At least 4 bug-fix tasks (at least 1 `escaped`, at least 1 per repo).
- [ ] At least 2 refactor tasks (or W11 is cut and the cut is disclosed).
- [ ] Every new task gives Docker nop 0.0 / oracle 1.0 and has v3 eval difficulty, grouped by type.
- [ ] The Studio, README, deck and video show 3 task types × 2 styles × 2 repos, and `VERIFY_SUBMIT=1 verify.sh` passes.
