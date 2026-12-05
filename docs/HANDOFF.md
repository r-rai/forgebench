# Dual-Agent Handoff Log (Antigravity <-> Claude Code)

Keep this file under 80 lines. Overwrite resolved blocks so neither agent burns quota reading stale history.

## S12 Final Report (`MiniMax-M3.1-Flash` + H5 Hybrid Memory → Development Freeze, 5 Dec)
- **Batch (`seed/evidence/factory-run-click-flash-1.json`, `run-19ba5327c08b`):** `10` proposed → `0` accepted (`429=0`, `529=0`, `retries=0`). Spend: MiniMax `$0.2775`, Gemini `$0.4292`, total `$0.7067`; cumulative (`36` runs): `$17.3818` (`$15.1544` MiniMax + `$2.2274` Gemini ledgers; cumulative Gemini `$2.5398 / $10.00`).
- **Per-item & H5 lesson IDs fed (5/slot to Head 0 only; Head A/B/Judge blind):**
  - `prop-01` `click-requires-option-dependencies` (`P1` dual-head `2/8`, Judge `n/a`): `rule-29b01229be, les-c240c2cbe7, les-3d658f6c59, les-2fa62d1878, les-d696c3aa3b`
  - `prop-02` `click-hexadecimal-paramtype` (`P1` dual-head `3/8`, Judge `n/a`): `les-c1e3531c52, les-7c371b40df, les-97a940cb42, rule-172db49571, les-f3754f6a7a`
  - `prop-03` `click-group-help-section-order` (`P1` dual-head `7/8`, Judge `n/a`): `les-a8c912c68d, les-7c3f5764bd, les-47920fd3b4, les-2fa62d1878, les-459e8b03e6`
  - `prop-04` `click-command-callback-state-lifecycle` (`P1` dual-head `6/8` HeadB 10 tests, Judge `n/a`): `les-fe885ab710, les-c240c2cbe7, les-d696c3aa3b, rule-29b01229be, les-3d658f6c59`
  - `prop-05` `click-result-regex-assertions` (`P1` dual-head `4/8`, Judge `n/a`): `les-f3754f6a7a, les-5fe0198835, les-fe885ab710, les-7c3f5764bd, rule-172db49571`
  - `prop-06` `click-all-or-none-options` (`P1` `novelty=0.47<0.55; amb=0/3`, Judge `n/a`): `les-2fa62d1878, rule-29b01229be, les-c240c2cbe7, les-3d658f6c59, les-d696c3aa3b`
  - `prop-07` `click-version-param-type` (`P1` `amb=0/3`, Judge `n/a`): `les-c1e3531c52, les-7c371b40df, les-97a940cb42, rule-172db49571, les-2fa62d1878`
  - `prop-08` `click-context-aware-help-visibility` (`P1` dual-head `5/6`, Judge `n/a`): `les-a8c912c68d, les-7c3f5764bd, les-47920fd3b4, les-2fa62d1878, les-459e8b03e6`
  - `prop-09` `click-finally-invocation-cleanup-hooks` (`P1` dual-head `6/7`, Judge `n/a`): `les-fe885ab710, les-c240c2cbe7, les-2fa62d1878, les-d696c3aa3b, rule-29b01229be`
  - `prop-10` `click-result-exit-code-assertions` (`P10` `revise_unavailable_revise` post-Docker `0.0/1.0`, amb `3/3`, `P15`, Judge `accept` `minScore=2`): `les-f3754f6a7a, les-5fe0198835, les-fe885ab710, les-7c3f5764bd, les-2fa62d1878`
- **H5 & Audits:** `47` lessons (`33` `gate_failure_pattern`, `3` `rejected_proposal`, `5` `judge_critique`, `6` `procedural_rule`); top 3 rules: `rule-172db49571` (`types.py`/`dual_head_f2p`, `4` runs/`4` items), `rule-0df6cf25bf` (`core.py`/`dual_head_f2p`, `3` runs/`8` items), `rule-29b01229be` (`core.py`/`headA_apply`, `3` runs/`3` items). Batch `repeatFailureRate = 0.7778` (`7/9`) vs `0.6154` baseline (`click 0.6047`; cumulative `0.6300` / `0.6346`). Blindness: `34` runs / `66` checks / `0` violations.
- **12-Slug Parity vs `ebf8bea`:** 11/12 byte-identical; `repeatability`/`contamination`/`orthogonality` 12-slug rows byte-identical (`difficulty.json`: only `click-invocation-scopes` evaluated). Exact `git diff ebf8bea -- harbor_tasks/<12 click>`:
  ```diff
  --- a/harbor_tasks/click-invocation-scopes/task.toml
  +++ b/harbor_tasks/click-invocation-scopes/task.toml
  -difficulty = "unknown"
  +difficulty = "medium"
  ```
- **Final 5 Showcase Tasks:** `click-at-least-one-option-requirements` (`MiniMax-M3`, orchestrated: `no`), `click-byte-size-param-type` (`MiniMax-M3`, orchestrated: `no`), `click-ranked-help-ordering` (`MiniMax-M3`, orchestrated: `no`), `click-invocation-scopes` (`MiniMax-M4`, orchestrated: `yes`), `click-testing-env-mutation-capture` (`MiniMax-M3`, orchestrated: `no`).
- **Claude, next (slides only):** on slides 2 and 9, list only authors with accepted tasks (`MiniMax-M3` W1–W4, `MiniMax-M4` S11); add H5 + Flash `10→0` note to slides 3–4; refresh slide 3, 4, 10, 12 numbers.

## S11 Summary (verified by Claude review, 5 Dec)
- `m4-2` + `m4-3`: `6 → 1` accepted (`click-invocation-scopes`, Docker `0.0/1.0`, `12/12` mutants, Judge `5/5`, `P7`, replaced `click-command-exception-interceptor`; Flash eval `medium` in `f5ab37a`, `20/20` evaluated). Spend `$1.37` (`$16.68` over `35` runs).

## Finale Backlog (only if selected for finale)
- **B1 Judge score spread:** an anchored 1–5 rubric with at least 10 clean calibration items; `P9` moves to `enforce` once `cleanAcceptRate >= 0.75`.
- **B2 H5 improvements:** a controlled memory-on vs memory-off A/B on `repeatFailureRate` and yield; the Studio Memory card; lessons fed to the revise rounds.

## Escalations for Claude Code (`surgical-debugger` — 2-Strike Rule Only)
- None currently.

## Claude Usage Log (Opus: Architecture/Judging | Sonnet: Everything Else)
| Phase | Model | Task | Size |
| :--- | :--- | :--- | :--- |
| H0–H18 | `sonnet` | Kickoff check, H18 contract-diff + leak/underspec review | S×2 |
| Slice+ | `opus` | Gate fix, P0/P1 fixes, ZIP parity, branch integration, eval matrix, `FACTORY-PIVOT` | L×2, M×4, S |
| Pivot | `opus` | Add-ons A1–A8, `main` review/P0–P2 fixes, rubric audit (`7.6/10`) + `SCORE-PLAN` | L, M×2, S |
| Pivot | `opus` | `TASK-TYPES-PLAN`, `ORCHESTRATION-PLAN` v1.0 → v1.2 | M×4, S×2 |
| Freeze | `opus` | E2E review of `d0c2320` (R1–R8) + judge audit of `dcf63bb` | M×2 |
| Submit | `opus` | 13-slide deck, diagrams, 5 showcase features, `SUBMISSION-RUN-REQUEST` | M |
| Submit | `opus` | S10 review `501b5e6` + `S11-RERUN-REQUEST`; MiniMax quota-drain audit | M, S |
| Submit | `opus` | S11 review of `6a6e629` (gates/Docker/parity green) + 3 fixes + deck refresh | M |
| Submit | `opus` | H5 hybrid-memory spec + S12 Flash final-run plan | S |

DEVELOPMENT FROZEN — only deck, video and P0 fixes from here.
