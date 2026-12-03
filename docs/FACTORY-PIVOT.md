# Factory Pivot — Scope (drafted 2026-12-03)

## Why
Innodata's Track 1 explainer (19 Nov 2026) says judges score **the factory, not the tasks** (07:06, 45:07). It must be **reusable across repositories** (07:06) and must **not hard-code** its output (26:17). Candidate-agent evaluation is never mentioned as a criterion.

ForgeBench's validator is strong (nop/oracle in Docker, 2434 P2P, mutants, novelty, integrity, reward-hack probes). Its generator is not:
- All 5 tasks are hand-checked blueprints (`backend/factory/blueprints.py`); the model never proposes a requirement.
- `generate --live` only re-synthesizes patch and tests for those same contracts. It almost certainly always falls back: `synthesizer.py:318`/`:367` use `max_tokens` 2200/1800, no `reasoning_effort` and a 10s cap. That is the setup that made every M3-family eval call fail.
- Everything is click-specific: `BASE_COMMIT`, `DIMENSION_MODULES`, `DEFAULT_CLICK_REPO`, `ENVIRONMENT_DOCKERFILE`, and the "pallets/click 8.5.1" prompt strings.

## Target pipeline
`repo profile → AST scan → Head 0 proposes contract → contract gates → Head A (patch, blind to tests) ‖ Head B (tests, blind to patch) → apply + validate → repair or reject → Harbor package + Docker seal → run ledger`

When two blind heads agree (nop 0.0, oracle 1.0) from `instruction.md` alone, that is evidence the requirement is unambiguous. Pitch it that way.

## Step 0 — Spike and go/no-go gate (deadline: end of 3 Dec)
1. Apply the eval fix to Heads A and B:
   - `reasoning_effort`
   - `max_tokens` ≥ 8000
   - CLI-only timeout of 180–300s (the HTTP route keeps the 10s rule)
   - full line-numbered target files
   - drop `pallets/click` from prompts in favour of profile values later
2. **Head A stops writing diffs.** It emits search/replace edit blocks. We apply them in the worktree and produce `feature.patch` with `git diff`. "Patch does not apply" was the dominant failure in all 3 eval runs. The factory controls its own format, so it does not need raw diffs. The repair signal becomes "search text not found / ambiguous".
3. Run `generate --live` on 2 curated contracts (hand-checked instructions = the easiest case). This needs `.env` in the main checkout and spends the user's MiniMax key: ask first.

| Outcome | Decision |
| :--- | :--- |
| **A.** Heads agree on ≥1 of 2 | Build Step 1 (proposer). |
| **B.** Patches apply, heads disagree | Ship the live re-synthesis loop + rejection ledger (Steps 2–3 without Head 0). Proposer only if time remains. |
| **C.** Nothing applies even with edit blocks | Stop the pivot. Keep the curated tasks with honest disclosure; spend the time on Step 4 + presentation. |

## Step 1 — Head 0 contract proposer (~3–4h)
- **Input:** AST summary of the dimension's modules, a description of the dimension's behaviour family, and the public API (`__init__`). Also give it every existing contract (the curated 5 + earlier proposals in this run) as a "do not repeat" list.
- **Output:** `FeatureContract` JSON, validated with Pydantic.
- **Gates (reject → resample, logged):**
  - Additive only: ≥1 new public symbol, 1–3 target files that exist.
  - `check_upstream_non_existence` on the base commit **and** `main`.
  - Dedupe against all existing contracts on symbols and instruction text. If curated contracts are used as few-shot examples, disclose it.
  - The instruction pins exact names, defaults and error messages (the H18 underspec lesson), and leaks no code.
  - Uses one of the 5 frozen `VariationDimension` values.

## Step 2 — Blind repair policy (~2–3h)

| Head | Feedback allowed |
| :--- | :--- |
| A | edit-block apply errors; import/syntax errors; P2P regressions (existing tests only) |
| B | collection/syntax errors; "these tests pass on the base commit" (nop ≠ 0) |

An oracle failure on F2P is ambiguous: we can't tell which head is wrong without leaking one side to the other. Resample once, then **reject and record**. Rejections are evidence, not waste.

## Step 3 — Orchestration and ledger (~2–3h + run time)
- Add `generate --propose N --live`. It writes accepted tasks to `harbor_tasks/<slug>/`, marked `generated` in `task.toml` tags and `modelUsed`/`fallbackUsed: false`, so **no schema change** is needed.
- Seal accepted tasks with the existing gates: lint, nop 0.0, oracle 1.0, P2P all pass, mutants ≥3, 4–8 F2P, novelty. Then Docker `harbor run` nop/oracle.
- **Run ledger** (`docs/FACTORY-RUN.md` + JSON in the seed). Per proposal: contract, each gate result, rejection reason, repairs, tokens and cost.
  - Headline: "N proposed → K accepted".
  - Price it with M3's real rate: $0.30/$1.20 per 1M is the promo, $0.60/$2.40 is the full price. Estimate $0.12–0.24 per proposal, so a 15-proposal run costs ~$2–4.
- **5-task / 1-per-dimension assumptions to fix:**
  - `DIMENSIONS[: args.count]` in `_cmd_generate`
  - `assert gen_args.count == 5` in `backend/tests/test_smoke.py:325`
  - `_build_generate_response` replays the *first* seed task per dimension
  - the `VariationMatrix.tsx` "x/5 subsystems" copy

  `FORGEBENCH_REQUIRE_5_TASKS` is only an on/off switch; check that its assertions allow ≥5.
- Run `python3 scripts/sync_frontend_seed.py` after writing into `harbor_tasks/`.

## Step 4 — Repo profile (reusability, ~3–4h, only after Step 3 works)
- Add `backend/factory/profiles/click.json`: repo URL, base commit, src root, package name, test command, dimension → modules + behaviour descriptions, environment Dockerfile.
- Thread it through the cartographer, verifier, packager and prompts.
- **Byte-identity guard:** a test that non-live `generate` reproduces the committed curated `harbor_tasks/` exactly. Any drift forces a Docker re-verification of all 5 tasks.
- **Claim:** "profile-driven for Python repos; click is the only validated profile". Nothing more: the other allowed repos are TS and C++.

## Step 5 — Surfaces and docs (~3h)
- **Studio (Worker 2):** replay the recorded generation run, including the rejected proposals with reasons. The hosted Space stays an honestly labelled replay. Show live generation from the CLI in the video.
- **Docs:** update the README (factory flow, ledger, honest split between curated and generated tasks). The `docs/SPEC.md` amendment goes to `architect` (mutant wording, proposer, profile). Write the README eval section and choose the headline level **after** this step, not before.

## Add-ons (all 10 approved 3 Dec)
Rule for every add-on: **no change to `schemas.py` / `contracts.ts`**. New evidence lives in seed-only fields (the same pattern as `evalMatrix`) and reaches the Studio through `scripts/sync_frontend_seed.py`. `scripts/` and `.github/` have no lock owner; they are assigned to Worker 3 below.

| # | Add-on | Criterion | Owner | Est. | Depends on | Done when |
| :--- | :--- | :--- | :--- | ---: | :--- | :--- |
| 1 | **Behavioral orthogonality matrix.** Run every task's F2P tests against every other task's oracle patch (N×N). | Variation | W3 (`scripts/orthogonality.py`) + W2 (grid) | 2h | none | Grid in the seed + Studio. Off-diagonal F2P pass rate reported (expect ≈ 0). Deterministic; reuses `evaluate_patch_in_worktree`. |
| 2 | **Harbor CI.** GitHub Actions matrix runs `harbor run -a nop` and `-a oracle` on every task on push; README badge. | Working Impl + Validation | W3 (`.github/workflows/harbor.yml`) | 2h | public GitHub repo | Green run on `main`. Badge shows `N/N nop=0.0 · oracle=1.0`. |
| 3 | **SWE-bench JSONL export.** `instance_id, repo, base_commit, patch, test_patch, problem_statement, FAIL_TO_PASS, PASS_TO_PASS`. | Impact | W3 (`scripts/export_swebench.py`) + W1 (optional `GET /api/tasks/export-swebench`) | 1–2h | none | `exports/forgebench.swebench.jsonl` for all tasks. A test checks field parity with `harbor_tasks/`. |
| 4 | **Eval-derived difficulty.** Set `task.toml` `difficulty` from the solve rate across the 4 reasoning levels. Solved at all levels → reject as too easy. Never solved but oracle 1.0 → `hard`. | Originality + Impact | W3 (script) | 1h | none (data exists) | Labels written and marked "indicative (n=1 per level)". `sync_frontend_seed.py` + `harbor lint` re-run. Today no task is solved at all 4 levels, so none is rejected. |
| 5 | **Test cross-check against multiple implementations.** Head A writes 2–3 independent implementations (different temperatures). Keep an F2P test only if ≥2 valid implementations pass it and the mutants fail it. | Validation + Originality | W1 (inside Step 2) | 3h | Step 0 outcome A/B | Ledger shows per-test keep/drop and drops over-specified tests. Roughly doubles Head A cost. |
| 6 | **Variation operators.** From one accepted contract, derive rule-changing variants (e.g. mutex → at-least-one → all-or-none → conditional-required). Each variant re-runs every gate. Taxonomy: rule / interaction / new surface. | Variation | W1 | 3h | Step 1 (outcome A) | ≥1 operator family accepted end-to-end. Taxonomy tag per task in the seed. |
| 7 | **Feedback from rejections.** Ledger rejection reasons go into the proposer as negative examples. | Originality | W1 (Step 3) | 1–1.5h | Step 3 | Two batches recorded; acceptance rate batch 1 vs batch 2 in the ledger (report it honestly even if flat). |
| 8 | **Human review queue (Innodata's business).** Studio reviewer view: evidence card + accept/reject with a reason code. Decisions go to `localStorage` + downloadable `review.json`. `generate --feedback review.json` feeds the proposer. | Impact | W2 (UI) + W1 (`--feedback`) | 4h | UI: none (start on the curated tasks). Feedback: Step 1 | Works on the hosted replay (no server writes). CLI consumes `review.json`. |
| 9 | **Unit economics.** $ and minutes per accepted task, from the ledger. | Impact | W3 (README + deck) | 0.5h | Step 3 ledger | One line in the README + one deck slide, from real ledger numbers only. |
| 10 | **Contamination evidence.** `gh search` over `pallets/click` issues + PRs for each task's key symbols; result recorded in the evidence card. | Validation + Originality | W1 (CLI, cached into the seed) | 1h | none | `0 matches` (or the real hits) per task, with the query + date stored. Runs in the CLI only, never in task tests. |

## Execution plan: Claude `/goal`, sequential milestones (internal submit 6 Dec, 21:55 IST)
The hour estimates in the add-on table are human estimates. An agent writes the code in minutes. Wall-clock time is set by compute:
- the P2P suite (2434 tests) per candidate
- Docker `harbor run` (minutes per task)
- MiniMax-M3 reasoning latency (30–120 s per call)

Each milestone ends with the gates green and a commit on the branch.

| M | Scope | Wall-clock (mostly compute) | Exit check |
| :--- | :--- | ---: | :--- |
| **M0** | Setup: worktree symlinks (`.venv`, `.cache/click`, `frontend/node_modules`, `.env` → main checkout, never read), baseline gates | 5 min | `test-gate` 96/0, submit verify PASS |
| **M1** | No-model add-ons: #1 orthogonality, #3 SWE-bench export, #4 difficulty, #10 contamination search, with tests | 20–30 min | 5×5 grid + JSONL + labels + search results in the seed; gates green |
| **M2** | **Step 0 spike → gate A/B/C:** Heads A/B fix, Head A edit blocks → `git diff`, `generate --live` on 2 curated contracts | 30–45 min | Outcome + real numbers logged in HANDOFF |
| **M3** | Steps 1–3 + #5 cross-check + #7 feedback + #8 `--feedback` (outcome A; on B skip Head 0) | 1–2 h | `generate --propose N --live` runs end-to-end on 1 proposal |
| **M4** | #6 variation operators (outcome A only) | 30–60 min | ≥1 operator variant evaluated |
| **M5** | Recorded ledger run (2 batches) + Docker seal of accepted tasks + seed sync | 1–2 h | `docs/FACTORY-RUN.md` with N proposed → K accepted, $ and minutes per accepted task |
| **M6** | Step 4 repo profile + byte-identity guard | 30–45 min | Non-live `generate` reproduces the committed `harbor_tasks/` byte for byte |
| **M7** | Studio: Step 5 replay incl. rejections, #8 review UI, cards for #1/#4/#10 | 45–90 min | Frontend build + smoke tests green; a local Studio check shows the new panels |
| **M8** | #2 `harbor.yml` CI (file only; activates once the repo exists), README (factory flow, ledger, #9, eval matrix), HANDOFF | 20–30 min | Submit verify PASS |
| **M9** | Final: Docker nop/oracle on every task, all gates, fast-forward `main` | 30–60 min | All green, `main` updated |

**Left for the user / other agents:** GitHub repo + push, HF deploy, screenshots, official-template deck, video, `judge-auditor`.

**If Step 0 = C:** skip M3–M5 and #5/#6/#7. Run #8 on the curated tasks only. Everything else stands. Disclose the curated tasks plainly.

**Cut order if behind** (cut first → last): #6 → Step 4 → #7 → #8 `--feedback` → #5.

**Never cut:** Steps 0–3, #1, #2, #3, the official deck template.

## Ownership: two parallel tracks (revised 3 Dec)
Antigravity was already partway through Step 0 in the main checkout (uncommitted edits to `cli.py`, `synthesizer.py`, `packager.py`, `test_smoke.py`, `.env.example`). The work is therefore split **by file**, so the two branches merge without conflicts.

| Track | Who / where | Scope | Files it owns |
| :--- | :--- | :--- | :--- |
| **Pivot core** | Antigravity, main checkout | M2–M5: Step 0 gate, Steps 1–3, #5, #6, #7, #8 `--feedback`, ledger run | `backend/cli.py`, `backend/factory/synthesizer.py`, `backend/factory/packager.py`, `backend/factory/blueprints.py`, `backend/tests/test_smoke.py`, `.env.example`, `seed/demo-data.json`, `frontend/src/lib/seedSnapshot.ts`, new `harbor_tasks/<generated>/` |
| **Add-ons** | Claude `/goal`, branch `claude/factory-addons` | #1, #2, #3, #4, #10, #8 review UI, Step 4 profile *module* (not wired in), evidence cards | New `scripts/*.py`, `seed/evidence/*.json`, `.github/workflows/harbor.yml`, new `tests/test_*.py`, new `backend/factory/profile*.py` + `profiles/`, new `frontend/src/components/*`, generated `frontend/src/lib/evidenceSnapshot.ts`, a small mount in `App.tsx` |

**Rules for the add-ons track:**
- Never edit a file the pivot core owns. Import `verifier.py` / `cartographer.py` read-only; do not modify them.
- Evidence goes to `seed/evidence/*.json`, never `demo-data.json`. `scripts/sync_frontend_seed.py` gets one extra output, `evidenceSnapshot.ts`.
- #4 difficulty labels are computed into `seed/evidence/difficulty.json` and written into `task.toml` only at merge time, with Docker re-verify then.
- Every script also reads any generated tasks under `harbor_tasks/`, so after the merge one re-run covers them.

**Merge (after the M5 ledger run lands on main):**
1. Rebase `claude/factory-addons` onto `main`.
2. Re-run the add-on scripts over all tasks.
3. Apply #4 to `task.toml`, run the seed sync, Docker nop/oracle, both gates.
4. `--ff-only` `main`.
5. Then wire in Step 4 (it touches files the pivot core owns, so it waits) → M6–M9.

The user approved MiniMax use for testing; the add-ons track needs almost none (cap $2).
- The user approves MiniMax spend before Step 0 (~$0.10–0.50) and before the Step 3 ledger run (~$4–8 with #5 cross-check, full M3 price).
