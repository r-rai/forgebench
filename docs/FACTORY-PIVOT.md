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

## Timeline (internal submit 6 Dec, 21:55 IST)
- **3 Dec:** Step 0 → gate.
- **3–4 Dec:** Steps 1–3 + one recorded ledger run.
- **5 Dec:** Step 4, Studio replay, README/SPEC, GitHub push, HF deploy.
- **6 Dec:** deck on the **official Innodata template** (mandatory, from the submission tab), 120s video, `judge-auditor`, submit.

## Ownership (decided 3 Dec)
- **Antigravity implements.**
  - Worker 1: Steps 0–4.
  - Worker 2: Step 5 Studio.
  - Worker 3: README.
- **Claude, on request only:**
  - contract-diff gate on the pivot diff
  - `architect` SPEC amendment
  - `surgical-debugger` after 2 failed strikes
- The user approves MiniMax spend before Step 0 (~$0.10–0.50) and before the Step 3 ledger run (~$2–4).
