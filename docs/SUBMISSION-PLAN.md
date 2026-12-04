# ForgeBench Submission Plan (4–6 Dec 2026)

**Owner:** Antigravity, working as the 3 workers. Claude steps in only under the 2-strike rule (`docs/HANDOFF.md`).
**Why:** the 4 Dec judge review scored `main` about **7.9 / 10**. These steps target **8.6–8.8**.
**Hard deadline:** 6 Dec 2026, 11:59 PM IST (internal target 9:55 PM IST). Video recording: **6 Dec 12:00 IST**, whatever state this plan is in.
**Budget left:** MiniMax v2 about `$4.74` of `$12.00` · Gemini `$8.35` of `$10.00`. Only S10 may spend; everything else is `$0`.

## Scope decision (owner, 4 Dec; do not reopen)
- **Submission suite:** the `11` `pallets/click@8.5.1` feature tasks (`6` generated + `5` curated). The Participant Guide requires exactly one of click, zod or jsoncpp, feature tasks only, from an unmodified commit.
- **marshmallow:** a **reusability proof** only (same pipeline, second profile). It answers the explainer's "reusable pipeline that can switch repositories". It is never called a second foundation repo.
- **Bug-fix tasks:** a disclosed extension, **outside Track 1 scope**. They are not counted in the submission suite.
- Don't move or delete any `harbor_tasks/` package. It's too risky this close to the deadline.

## Rules for every step
- **Frozen contracts:** `backend/app/schemas.py` and `frontend/src/lib/contracts.ts` don't change.
- **After any edit under `harbor_tasks/`:** run `python3 scripts/sync_frontend_seed.py`.
- **Every number** in a doc must come from a script or from a `seed/evidence/*.json` file. Never type one in by hand. Prefer small generator scripts in `scripts/`, so the evidence is reproducible ("no hard-coding").
- **Before every commit:** `VERIFY_FAST=1 bash scripts/verify.sh`. Before the last commit: `VERIFY_SUBMIT=1 bash scripts/verify.sh`.
- **Commits:** one commit per step, with the step ID in the message (`S1: …`).

## Steps (in order)

### S0 — Publish (owner, about 30 min, do first)
1. Create the public repo `github.com/r-rai/forgebench`, add it as `origin`, and push `main`.
2. Move the existing `freeze` tag (now on `d0c2320`) to the current `main`, and push the tag.
3. Check that `.github/workflows/verify.yml` and `harbor.yml` go green. Add a CI badge to the top of the README.
4. Check that the README clone URL works from a fresh terminal.

### S1 — Verifier interpreter fallback (Worker 1, about 20 min) **[P1: judges run in a standard Docker env]**
- **The problem:** `backend/factory/verifier.py` (`WorktreeVerifier.__init__`) uses `<repo>/.venv/bin/python` and falls back to bare `python3`. In any env without a repo-root `.venv` (conda, uv, a plain Docker image), `python3` may lack `pytest`. Six backend tests then fail: `test_smoke.py` ×3, `test_w10_bugfix.py` ×2 and `test_w11_refactor.py` ×1. Claude reproduced this on a fresh clone.
- **Fix:** fall back to `sys.executable`, not `"python3"`. Do the same for the Harbor lookup in `backend/factory/packager.py` (`venv_harbor`): use `.venv/bin/harbor`, else `shutil.which("harbor")`.
- **Done when:**
  - `backend/` pytest passes 68/68 in a clean clone with no `.venv`, run as `/path/to/other/python -m pytest -q` from an interpreter that has the requirements installed.
  - A unit test asserts the fallback is `sys.executable`.

### S2 — One-command judge run (Worker 3, about 1.5 h)
- **Create `scripts/judge_run.sh`.** By default it uses no API keys. It:
  1. regenerates the 5 curated click tasks offline (`python -m backend.cli generate --profile click --count 5 --output-dir <tmp>`) and runs `diff -rq -x __pycache__` against `harbor_tasks/`;
  2. replays one recorded live run offline: `python -m backend.cli request --simulate --ledger seed/evidence/factory-run-request-feature-1.json` (or whichever ledger sealed a task);
  3. runs `bash scripts/harbor_ci_check.sh` with nop 0.0 and oracle 1.0 on **each of the 11 click feature tasks**. `--quick` skips this Docker step;
  4. prints one pass/fail matrix and exits non-zero on any failure.
- **Wire it in:** add it as the first command under Quickstart in `README.md`.
- **Done when:** a full run passes locally, and its wall-clock time is noted in the README.

### S3 — Per-task validation table (Worker 3, about 1 h)
- **Create `scripts/validation_table.py`.** It reads `seed/demo-data.json` (`validation`, `failToPass`, `passToPassCount`, and the `mutantsKilled` / `mutantsTotal` / `mutants[]` survivors) and the `seed/evidence/` repeatability data. It writes `docs/VALIDATION-EVIDENCE.md`.
  - **Section 1:** the 11 click feature tasks, one row each: slug, nop, oracle, F2P count, P2P `passed/total`, mutants killed/total, survivor IDs, repeat runs, and a source path.
  - **Section 2:** the marshmallow reusability-proof tasks.
- **Add a `--check` mode**, like `variation_matrix.py --check`, and a test that fails if the doc is stale.
- **Done when:** the doc is generated, `--check` passes, and the README links to it.

### S4 — Failure gallery (Worker 3, about 45 min)
- **Create `scripts/failure_gallery.py`.** It pulls **5 rejected click proposals** from the `seed/evidence/factory-run*.json` ledgers, each caught by a **different** gate (for example novelty/dedupe, the upstream-exists guard, the leak gate, too few mutants killed, nop ≠ 0.0, or Judge revise/reject). It writes `docs/FAILURE-GALLERY.md`.
  - **Per entry:** the proposal title, the gate, the recorded reason (verbatim from the ledger), and the run file.
- **Done when:** the doc is generated, and it's linked from the README and from `docs/VALIDATION-EVIDENCE.md`.

### S5 — Behaviour variation table (Worker 3, about 45 min)
- **The point:** the explainer's test for weak variation is a banner whose text and colour change. Show at a glance that each click task adds different behaviour.
- **Extend `scripts/variation_matrix.py`** (or add a script) to write a README table: slug, the one-line new behaviour (from the contract / `task.toml` `proposed_symbols` + the instruction title), target module(s), dimension, variation type (`new rule` / `new interaction` / `new surface`, from a small mapping committed in `seed/evidence/variation.json`), difficulty, and generated vs. curated.
- **Done when:** the table covers all 11 click tasks, sits in the README under "Submission Suite", and its `--check` passes.

### S6 — Manual-fixes ledger (Worker 3, about 30 min)
- **Create `docs/MANUAL-FIXES.md`.** The guide asks for "documented manual fixes". List every human or agent change made to a generated package after the factory emitted it: what changed, why, the commit, and how it was re-verified. Known examples:
  - the `## Grading Rules` footer normalization on Run 1's 2 click tasks;
  - the R8 `task.toml` difficulty and `saturated` tag sync;
  - the bug-fix "Fix the bug" footers.

  Build the list from `git log -- harbor_tasks/`.
- **Done when:** every commit since `31d405b` that touches `harbor_tasks/` maps to a row, and the README links the doc.

### S7 — README and GOALS clarity (Worker 3, about 45 min)
- **Stats paragraph:** turn the dense "All `19` committed tasks" paragraph into a small table.
- **Disclosures:** move the long "How the Committed Tasks Were Made (Honest Disclosure)" section into `docs/DISCLOSURES.md`, leaving a 3-line summary and a link.
- **`docs/GOALS.md`:** refresh it. It still says "7 today". Use the click-suite framing.
- **Keep** the "How ForgeBench Answers the Track 1 Brief" table and the "Bring Your Own Repo" section as they are.
- **Done when:** `VERIFY_SUBMIT=1` passes, and the README top screen shows the pitch, the scope table, the quickstart and the judge command.

### S8 — Bug-fix task category label (Worker 1, optional, about 1 h with re-verification)
- **The problem:** all 4 bug-fix `task.toml` files say `category = "feature-development"`.
- **Fix:** change them to `"bug-fix"` in the packager and in the 4 packages.
- **Then:** rerun `sync_frontend_seed.py`, `scripts/repeatability.py` (the packaging SHA changes), and Docker nop/oracle on those 4.
- **Skip this** if S1–S7 aren't done by 5 Dec 18:00 IST. In that case, disclose it in `docs/MANUAL-FIXES.md` instead.

### S9 — Demo stream replays a real v2 ledger (Workers 1 + 2, optional, about 2 h)
- **The problem:** `/api/factory/generate/stream` still emits the 5 old `PIPELINE_STAGES` (`backend/app/main.py`).
- **Fix:** with `demoMode`, replay Router → Specialist → Gates → Judge → Policy from a recorded v2 ledger (finale backlog B2). The SSE payload shape is frozen, so change only the stage names and details.
- **Skip this** if it isn't done by 6 Dec 09:00 IST. The video will use the terminal (S2) instead.

### S10 — One harder click run (Worker 1, optional, ≤ `$3.00` MiniMax)
- **When:** only if S1–S6 are merged by 5 Dec 12:00 IST.
- **What:** one live `generate --profile click --propose 6 --live --harbor` aimed at the `lifecycle` and `constraints` dimensions, to add 1–2 harder feature tasks. The acceptance gates are unchanged.
- **Afterwards:** sync the seed and rerun `variation_matrix.py`, `factory_scorecard.py`, `repeatability.py` and S3–S5. Then update the README, HANDOFF and the 11 → N counts everywhere.
- Stop at the `$3.00` cap.

## Not doing (finale backlog only)
- Moving the marshmallow or bug-fix packages out of `harbor_tasks/`.
- Sealing refactor tasks, the Judge rubric rework (B1), or an MCP server.

## Schedule
| When (IST) | Steps |
| :--- | :--- |
| 4 Dec evening | S0 (owner), S1 |
| 5 Dec morning | S2, S3, S4 |
| 5 Dec afternoon | S5, S6, S7, then S10 if eligible |
| 5 Dec evening | S8 if eligible. **Then hand back to Claude for the deck + video script** |
| 6 Dec 09:00 | S9 cut-off, `VERIFY_SUBMIT=1` |
| 6 Dec 12:00 | Record the video |
| 6 Dec 21:55 | Submit: repo link + deck (official template) + video |

## Hand-back to Claude (presentation chat)
When S1–S7 are done, update `docs/HANDOFF.md` with:
- the final click-suite numbers, and where each one comes from;
- the `judge_run.sh` output and wall-clock time;
- the paths to `VALIDATION-EVIDENCE.md`, `FAILURE-GALLERY.md`, `MANUAL-FIXES.md` and the behaviour table;
- any steps cut, and why.

Claude then builds the deck on the official template (`Resources` → submission deck link) and the 120s video script, using the explainer's points: factory, not tasks · reusable across repos · task anatomy · validation matrix · meaningful variation · guards.
