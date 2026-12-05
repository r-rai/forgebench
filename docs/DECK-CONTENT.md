# ForgeBench: Deck Content for the Official Innodata Template

Paste-ready text for the 11 slides of the official template (`Innodata | IDEA SUBMISSION`, view-only, so work in a copy: File → Make a copy).
Every number comes from `main` after the S11 M4 run (`6a6e629` + Claude review fixes). The source of each number is listed at the end.

**Framing (owner, 4 Dec):** the submission suite is the 12 `pallets/click@8.5.1` feature tasks. marshmallow is a reusability proof, not a second foundation repo. Bug-fix tasks are an extension outside Track 1 scope and stay out of the deck's headline numbers.
**Judging criteria used** (from the Participant Guide, which gives no weights): Implementation & Repeatability · Validity & Validation Evidence · Task Quality & Novelty.

Replace all of the template's sample text. It mentions synthetic images, multimodal APIs and the Claude Code API, none of which ForgeBench uses at runtime.

---

## Slide 1: Title
- **Team Name:** *(owner fills in)*
- **Team Leader Name:** *(owner fills in)*
- **Problem Statement:** Track 1: Coding Task Factory
- Subtitle (optional, small): **ForgeBench: a reusable factory that turns a real repository into verified Harbor coding tasks**

## Slide 2: Brief about the Idea
ForgeBench is a **factory, not a hand-made task set**. It reads `pallets/click@8.5.1` and writes complete Harbor `v0.25.0` feature tasks, each with a requirement (`instruction.md`), reference code (`solution/feature.patch`) and tests (`tests/`).
- A model (MiniMax-M4 for the submission run; earlier runs used MiniMax-M3) proposes a new feature contract. Two **blind** model heads then write the patch and the tests, and neither sees the other's work.
- Deterministic gates keep a task only when it is provably gradable: `nop = 0.0`, `oracle = 1.0`, all 2,434 regression tests pass, and at least 3 mutants of the patch are killed. These gates always veto.
- Every proposal, accepted or rejected, is recorded in a replayable ledger.
- **Result:** 12 click feature tasks across 5 behaviour dimensions, all passing the validation matrix in Docker. The same code, given only a second profile file, also built 4 marshmallow tasks.

## Slide 3: Opportunity
**How is it different from other ideas?**
- Most task sets are written by hand or mined from merged PRs, so models may already have seen them. ForgeBench writes features **forward**: each one is checked to be absent from the base commit and from upstream `main`. A GitHub search finds **0** issues or PRs mentioning the new symbols of any generated click task.
- The patch author never sees the tests, and the test author never sees the patch. This stops tests from simply copying the implementation.

**How does it solve the problem?**
- Every task must pass the guide's validation matrix in Docker: `nop = 0.0` and `oracle = 1.0`, with the full regression suite passing.
- Mutation testing then proves the tests catch broken implementations: 131 of 139 mutants killed across the click suite.
- A task that fails any gate is rejected, and the ledger records why: 109 proposals → 15 accepted over 35 runs.

**USP**
- **Reusable:** switching repositories means writing one profile file (`backend/factory/profiles/*.json`). No factory code changes.
- **Repeatable:** 120 of 120 repeated Docker runs gave identical rewards, and `bash scripts/judge_run.sh` re-checks everything with one command and no API keys.
- **Honest:** every rejection, manual fix and cut is published (`docs/FAILURE-GALLERY.md`, `docs/MANUAL-FIXES.md`, `docs/DISCLOSURES.md`).

## Slide 4: List of Features (the 5 headline capabilities)
Keep the template's tip about visuals: put one small icon or number per row.

| # | Feature | Proof | Judging criterion |
| :--- | :--- | :--- | :--- |
| 1 | **Switches repo with one profile file.** Repo-specific settings live in a profile; the factory code is shared. | Same code built 12 click tasks and 4 marshmallow tasks (`P2P 1192/1192`, `44/46` mutants killed) | Implementation & Repeatability |
| 2 | **Contract-first blind synthesis.** Head 0 proposes a `FeatureContract`; contract gates check that it is additive, absent upstream, de-duplicated and leak-free; blind Head A writes the patch and blind Head B writes the tests. | `0` blindness violations in `53` checks; `0` contamination hits on all `9` generated click tasks | Task Quality & Novelty |
| 3 | **Validation matrix plus mutation proof.** Docker `nop`/`oracle`, the regression suite run 3× to drop flaky tests, SHA-256-locked regression tests, AST mutation testing and a tamper-resistant grader. | `12/12` `nop 0.0` / `oracle 1.0`; `2434/2434` P2P; `131/139` mutants killed (94.2%); `3/3` reward-hack probes score `0.0` | Validity & Validation Evidence |
| 4 | **Repeatable and replayable.** One command re-runs the judge checks. Curated tasks regenerate byte for byte. Recorded runs replay offline. | `120/120` Docker repeats, `0.000` reward variance; `bash scripts/judge_run.sh` (about 25 min full, under 6 min `--quick`) | Implementation & Repeatability |
| 5 | **Meaningful variation, proven.** 5 behaviour dimensions mapped to different click modules, a novelty gate, and a cross-task check that one task's solution can't pass another task's tests. | `5` dimensions; `0/958` off-diagonal F2P passes; each task labelled *new rule*, *new surface* or *new interaction* | Task Quality & Novelty |

## Slide 5: Process Flow Diagram
Insert `docs/deck/flow.png`.
Caption: *A repo profile and AST map feed Head 0. The contract is gated, then two blind heads write the patch and the tests. The deterministic validation matrix vetoes anything that fails. The Judge and the policy table only curate tasks that already passed. Accepted tasks are sealed as Harbor packages, and every proposal is written to the ledger.*

## Slide 6: Wireframes / Mock Diagrams (optional)
Use the 3 verified Studio screenshots from `docs/assets/` (`01-hero.png`, `02-workflow.png`, `03-result.png`), with one line each:
1. **Studio landing:** zero login, KPI strip, Factory Run Ledger, one-click **Run Demo Factory**.
2. **Before vs. After inspector:** `instruction.md`, `feature.patch`, `test_feature.py` and the gate evidence.
3. **Evidence card:** repeatability, variation matrix and the orthogonality grid.

Note: `02-workflow.png` currently shows a bug-fix task. If there's time, recapture it on a click feature task (for example `click-byte-size-param-type`) so the deck stays in scope.

## Slide 7: Architecture Diagram
Insert `docs/deck/architecture.png` (source: `docs/deck/architecture.html`).
It is a swim-lane diagram with one lane per decision-maker:
- **MiniMax-M4 (authors):** Head 0, Head A and Head B. A dashed "blind" wall separates Head A and Head B.
- **Code (decides, veto):** AST Cartographer, contract gates, verifier + Docker seal, and Policy P1–P15.
- **Gemini (checks):** Router, blind ambiguity solvers and the advisory Judge.
- **Stores and surfaces:** run ledger, human review queue, `harbor_tasks/`, and CLI / API / Studio.

Every arrow is labelled with what crosses it (`spec + source only`, `feature.patch`, `gate-passed only`, `verdict`, `accept`, `uncertain / split`).

## Slide 8 (new): Governed Multi-Agent Orchestration, the Differentiator
Patterns from the scaler multi-agent course, all on `main`:
- **Specialist agents with contracts:** Router, Head 0, Head A, Head B, the blind solvers and the Judge each have an agent card listing allowed inputs, tools and budget (`backend/factory/agents/cards/`, 13 cards, including the advisory Gemini Decision 1 grounding check).
- **Default-deny context broker:** Head A never sees the tests, and Head B never sees the patch. An audit found 0 violations in 53 checks over 33 runs (`seed/evidence/blindness-audit.json`).
- **Code decides, models advise:** a 15-rule policy table (`backend/factory/policy.py`) routes every verdict. The Judge and humans can't override a failed gate. Uncertain or split verdicts go to the human review queue.
- **Trust is earned:** the Judge was calibrated on labelled items (feature recall 0.94) and stays advisory until it meets its target. The Router scored 12/12 on labelled requests (`judge-calibration.json`, `router-calibration.json`).
- **A second model family checks the author:** MiniMax writes, Gemini checks, and Groq's free tier is the fallback.
- **Glass box:** every agent step is a hash-chained ledger event. 29 of 30 recorded runs replay exactly offline (the 1 divergence is a disclosed policy change). The scorecard covers 35 runs: 109 proposed, 15 accepted.

Speaker note (honesty): 2 of the 12 click tasks went through this full orchestrated pipeline: `click-result-channel-aware-output-assertions` and the MiniMax-M4 task `click-invocation-scopes` (S11: 6 proposals → 1 accepted, Judge 5/5, `P7` accept). The other generated click tasks came from the earlier non-orchestrated MiniMax-M3 runs, which used the same blind heads and deterministic gates.

Later slides each move down by one: Technologies is 9, Cost is 10, Deliverables is 11, the 5 showcase tasks are 12, and Thank you is 13.

## Slide 9: Technologies Used
- **Pipeline:** Python 3.12, FastAPI, Pydantic v2, Python `ast`, git worktrees, pytest.
- **Task format and grading:** Harbor `0.25.0` (`harbor lint`, `harbor run -a nop` / `-a oracle`) and Docker.
- **Models (declared as the guide requires):**
  - `MiniMax-M4` is the factory author for the submission run (Head 0, Head A, Head B); earlier runs used `MiniMax-M3`.
  - `MiniMax-M3.1-Flash` and `MiniMax-M4` are candidate agents for the difficulty evals.
  - `gemini-3.8-flash` does the checking: Router, blind ambiguity solvers and the advisory Judge.
  - `gemini-decision-1` is an optional, advisory per-test grounding pre-check before a revise round. It never vetoes, and it didn't fire in the S11 runs.
  - Groq's free tier is a Judge-panel fallback.
- **Studio:** React 19, Vite, Tailwind CSS v4.
- **Build tools (not runtime):** Google Antigravity and Claude Code, used as coding agents.

## Slide 10: Estimated Implementation Cost
- **All 35 recorded factory runs:** `$16.68` of model API spend (`$14.88` MiniMax + `$1.80` Gemini + `$0.00` Groq), plus `$0.31` of Judge/Router calibration.
- **Per accepted task:** about **`$1.11`** and about **55 minutes** of wall-clock time.
- **Grading:** `$0`. It is local Docker and needs no API key; the judge script runs offline.
- **Running cost to add a repository:** one hand-written profile file plus a factory run. No code changes.
- **Submission-run author price (`MiniMax-M4`, owner-confirmed 5 Dec):** `$0.80` / 1M uncached input, `$3.10` / 1M output, `$0.05` / 1M cached input reads.

## Slides 11–12: As per the Hackathon Requirements
**The guide's 5 deliverables:**

| Deliverable | Where |
| :--- | :--- |
| Runnable source code | `github.com/r-rai/forgebench`: Docker one-liner, 3-command local setup, `scripts/judge_run.sh` |
| Sample outputs | `harbor_tasks/`: 12 click feature tasks, each with `base_commit = cf19179e8e2fd54c601378cec9e0d21bb12b6fb1` |
| Validation evidence (incl. mutation testing, failures, manual fixes) | `docs/VALIDATION-EVIDENCE.md`, `docs/FAILURE-GALLERY.md`, `docs/MANUAL-FIXES.md` |
| Technical explanation | `README.md`, `docs/ARCHITECTURE-DETAILS.md`, `docs/DISCLOSURES.md`, `docs/GOVERNANCE.md` |
| Walkthrough demo | 120 s video (link) |

**5 tasks shown in depth** (all factory-generated, one per dimension; the suite has 12):

| Task | Dimension | New behaviour | Evidence |
| :--- | :--- | :--- | :--- |
| `click-at-least-one-option-requirements` | constraints | *new rule:* at least one of a group of options is required (`at_least_one_of`) | 8 F2P · 12/12 mutants killed |
| `click-byte-size-param-type` | param_types | *new surface:* `ByteSize` parameter type | 6 F2P · 12/12 mutants killed · **hard** (0% solve rate) |
| `click-ranked-help-ordering` | formatting | *new rule:* ranked help ordering (`help_order`, `write_ranked_dl`) | 8 F2P · 10/12 mutants killed · **hard** (0% solve rate) |
| `click-invocation-scopes` | lifecycle | *new interaction:* callback-local invocation scopes with ordered finalizers (`InvocationScope`, `get_invocation_scope`) | 8 F2P · 12/12 mutants killed · MiniMax-M4, orchestrated, Judge 5/5 · difficulty eval pending |
| `click-testing-env-mutation-capture` | testing | *new interaction:* `CliRunner` captures environment changes (`env_changes`) | 6 F2P · 12/12 mutants killed |

All 5 score `nop 0.0` / `oracle 1.0` with `P2P 2434/2434` and 3 + 3 Docker repeats at `0.000` variance.
Disclosure line: *The last task had its standard Grading Rules footer added after generation. The patch and tests are unchanged, and it was re-verified in Docker (`docs/MANUAL-FIXES.md`). `click-invocation-scopes` has no candidate-model difficulty eval yet (`task.toml` says `unknown`), because the MiniMax Token Plan limit was reached right after it was accepted.*

If slide 10 is too full, duplicate it with **Slide → Duplicate slide** so the template styling carries over, and put the deliverables and the task table on separate slides.

## Slide 13: Closing
- **ForgeBench: it's the factory, not the tasks.**
- Repo: `github.com/r-rai/forgebench` · Video: *(link)* · Verify: `bash scripts/judge_run.sh`

---

## Number Sources (all on `main`)
| Number | Source |
| :--- | :--- |
| 12 click tasks, 79 F2P, 131/139 mutants, 12/12 nop/oracle, 2434/2434 P2P, per-task F2P and mutants | `docs/VALIDATION-EVIDENCE.md` (`scripts/validation_table.py`) |
| 4 marshmallow tasks, 1192/1192, 44/46 | `docs/VALIDATION-EVIDENCE.md` §2 |
| 120/120 repeats, 0.000 variance, curated SHA `bdd630ca9cb6` | `seed/evidence/repeatability.json` |
| 35 runs, 109 → 15, $16.68, $1.11 and ~55 min per accepted task | `seed/evidence/factory-scorecard.json` |
| 0/958 off-diagonal | `seed/evidence/orthogonality.json` |
| 0 contamination hits on the 9 generated click tasks (marshmallow `SemVer` has 5 hits on the generic name) | `seed/evidence/contamination.json` |
| 0 violations in 53 checks over 33 runs | `seed/evidence/blindness-audit.json` |
| hard labels / solve rate 0.0 | `seed/evidence/difficulty.json` |
| 3/3 reward-hack probes | `scripts/probe_reward_hacks.sh` |
| judge_run timings (24m 57s / 5m 38s) | `README.md` Quickstart |
| manual footer fix | `docs/MANUAL-FIXES.md` (`60a12a5`) |
