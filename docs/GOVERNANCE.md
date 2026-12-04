# ForgeBench Governance, Risk Register & Incident Runbook (G10)

## 1. Ownership and Accountability

- **Accountable role:** `ForgeBench maintainers` (role-based ownership; agent cards and governance records never bind accountability to a single personal name).
- **Deterministic boundary:** AI agents propose outputs as schema-validated text/JSON (`H3`) and have **no tools** (`G3`). Deterministic Python code (`policy.py`, `access.py`, `guards.py`, `verifier.py`) executes all file edits, Docker checks, spend reservations, and accept/reject/escalate transitions.
- **What humans MAY decide** (via Studio Review Queue / `review.json` + `python3 -m backend.cli resume`):
  - `accept` or `reject` escalated items, including mandatory pre-publish approval for request-mode bug fixes (`§9.8`) and overriding `advisory` Judge rejections (`P12`).
  - `reroute` misclassified requests to `feature`, `bugfix`, or `refactor`.
  - `clarify` ambiguous requests (`P3`) with a `<= 280`-character clarification fed back through `G4` `check_input` to the Router.
  - `quarantine` any published task found to be gameable, leaky, or invalid (`G11`).
  - Approve budget or checker-provider updates via `docs/HANDOFF.md`.
- **What humans MAY NOT decide (hard invariants enforced in code):**
  - **Accept or publish any task that failed a deterministic gate (`P1` gate veto):** `policy.py` and `resume` re-check the gate report and refuse human `accept` if any gate failed.
  - **Disable mandatory safety rules (`G9`):** `P1` (gate veto), `G2` (runtime blindness), and `G4` secret/PII checks are hard-locked to `enforce` in code and cannot be downgraded via `modes.json`.
  - **Reassign author roles (`H7`):** `head0`, `headA_ref`, `headB`, `headR`, and `bugsmith` are locked to `minimax` (`AUTHOR_ROLES`) in code.

---

## 2. Enforcement Modes (`G9`) and Ledger Integrity (`G11`)

- Every policy rule (`P1`–`P15`) and guard (`G2`, `G4`) runs in `enforce`, `advisory`, or `log_only` mode recorded in `backend/factory/governance/modes.json` and hashed (`modesSha256`) into every schema-v2 ledger header.
- **`P9` (Judge reject):** starts in `advisory` per `(taskType, provider)` so rejections escalate to humans until `scripts/judge_calibration.py` records `recall >= 0.75` and `cleanAcceptRate >= 0.75` in `seed/evidence/judge-calibration.json`. Promotion to `enforce` is code-driven only, never manual.
- **`G4` prompt-injection detector:** starts in `log_only` (logs `wouldHave` without blocking) before moving to `enforce` (`suspicious_input`).
- **Tamper-evident ledgers (`G11`):** Starting at `schemaVersion: 2`, every ledger event carries `prevHash` (genesis `"0" * 64`) and `hash = sha256(canonical_json_without_hash)`, with `headHash` recorded in the ledger header. Existing `v1` ledgers are preserved as historical records without rewriting history. Task lifecycle states follow `draft -> gated -> judged -> accepted -> published -> quarantined`; exports include `published` tasks only.
- **Disclosed historical replay divergence:** `25/26` schema-v2 ledgers under `seed/evidence/` replay identically under `backend.cli request --simulate`. `seed/evidence/factory-run-business-marshmallow.json` (`prop-01`, seq `12`) records `P13 panel` while current policy replays `P10 escalate` because `P13` was updated after that run to yield to `P10` once `panel_votes` are present; per `G11`, the recorded ledger is disclosed rather than rewritten.

---

## 3. Risk Register

| Risk | Controls | Evidence |
| :--- | :--- | :--- |
| **Reward hacking** | `grade.py` integrity/checksum verification, `scripts/probe_reward_hacks.sh` | `probe_reward_hacks.sh` Docker results |
| **Answer leaks** | Leak gate (no paths/line numbers/private names/diff identifiers), Judge `leakage` criterion, `G2` runtime 120-char normalized blindness check, `scripts/probe_bugfix_leaks.sh` | `seed/evidence/blindness-audit.json`, `tests/test_blindness.py` |
| **Ambiguous tasks** | Blind-solver ambiguity gate (`k=3`, `>=2` passing), `H2` grounding map (`quote` + F2P coverage check) | Ambiguity counts in run ledgers & `seed/demo-data.json` |
| **Contamination** | `scripts/contamination_search.py`, upstream `main` non-existence check for proposed/helper symbols | `seed/evidence/contamination.json` |
| **Judge bias or invented critiques** | Deterministic citation check (exact quote or existing test name), `rubric.json` score definitions, `H2` contradiction check, `P10` 3-family panel, `§9.7` calibration | `seed/evidence/judge-calibration.json`, `tests/test_judge_calibration_builder.py` |
| **Misrouting** | Deterministic type-precondition probe (`P6`), `H4` BM25 retrieval cross-check (`P14`), `§9.8` 12-request benchmark | `seed/evidence/router-calibration.json`, `tests/test_requests_fixture.py` |
| **Secret exposure** | `scripts/guard-check.py`, `scripts/secret-patterns.txt`, `G4` `check_input` & `check_output`, `verify.sh` step 1 | `tests/test_guards.py` |
| **Prompt injection through requests** | `G4` input guard (`log_only` -> `enforce` -> `suspicious_input`), `G3` action boundary (no agent tools, write-scope enforcement) | `tests/test_guards.py` |
| **Budget overrun** | `P11` hard stop, `G5` per-item caps (`30` calls, `2` revision rounds, `1` reroute, `$0.60`, `60` min), MiniMax `$12.00` sub-caps | Ledger headers & `seed/evidence/factory-scorecard.json` |
| **Tampered evidence** | `G11` canonical JSON SHA-256 hash chain (`prevHash`, `hash`, `headHash`) | `tests/test_ledger_integrity.py` |
| **Third-party provider data terms (Gemini paid tier & Groq free tier)** | Gemini paid tier and Groq free tier carry distinct provider terms; send only public open-source repo code and generated task text; run `G4` `check_input` on all request text first; never read, print, or transmit `.env`, secrets, or personal data | `tests/test_guards.py`, `backend/tests/` provider tests |
| **Gemini overspend** | Separate `$10.00` cap outside MiniMax's `$12.00` cap; thread-safe cost reservation before each call using pricing entered in `modes.json` (never guessed); automatic fallback to MiniMax on cap (`provider_cap`) | Ledger headers & `seed/evidence/factory-scorecard.json` (`spendBreakdown`) |
| **Unauthorised spend through hosted API** | Live model HTTP endpoints are gated behind opt-in `FORGEBENCH_ALLOW_LIVE_HTTP` (disabled on hosted HF Space); MCP `build_task` requires `--allow-live` | Space config & API refusal tests |
| **Real-bug request whose "bug" is intended behaviour** | Assertion-only reproduction probe (`P6`, must fail on `base_commit`), `Expected`-section grounding check, mandatory human `accept` before `published` | Request-mode ledgers & `seed/requests.json` (`probeExpectedFail`) |

---

## 4. Incident Runbook (`quarantine`)

When a published task is discovered to be gameable, leaky, contaminated, or misgraded:

| Step | Action |
| :--- | :--- |
| **1. Contain** | Run `python3 -m backend.cli quarantine <slug> --reason "<concise reason>"` to transition the task status to `quarantined`. SWE-bench exports, ZIP downloads, and the default Studio task list immediately exclude quarantined tasks. |
| **2. Investigate** | Inspect the task's `G6` OTel GenAI trace spans, `artifactsShown`, and `G8` decision `inputsUsed` / `explanation` in its run ledger. |
| **3. Fix** | Strengthen the deterministic gate, precondition probe, `G2` blindness check, or `G4` guard rule, and add a regression test under `tests/`. |
| **4. Communicate** | Add an explicit disclosure line in `README.md` documenting the quarantine and root cause. |
| **5. Learn** | Add the exploit pattern to `scripts/probe_reward_hacks.sh`, `scripts/probe_bugfix_leaks.sh`, or `seed/evidence/judge-calibration-cases.json`, and run `scripts/sync_frontend_seed.py`. |

---

## 5. Override-to-Calibration Rule

- Whenever a human decision in `review.json` (processed by `resume`) contradicts the Judge's verdict (`accept` vs `reject`), the item is appended to `seed/evidence/judge-calibration-cases.json`.
- Subsequent runs of `scripts/judge_calibration.py` automatically include those override cases alongside the 20 deterministic clean/corrupted cases, feeding directly into `humanOverrideRate` and `judgeHumanAgreement` in `seed/evidence/factory-scorecard.json`.

---

## 6. Agent Card Review Policy (`G7`)

- `backend/factory/agents/cards/<agent>.json` is the single source of truth for permitted/forbidden `G1` inputs, `G3` write scopes, `H3` Pydantic `outputSchema`, and `G5`/`H7` model limits.
- Any change to an agent's prompt, model, temperature, reasoning effort, threshold, or schema **must** update the corresponding card(s), bump `lastReviewed`, and regenerate `docs/AGENT-CARDS.md` via `python3 scripts/render_agent_cards.py` in the same commit (`--check` fails on drift).
