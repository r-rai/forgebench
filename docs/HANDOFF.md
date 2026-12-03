# Dual-Agent Handoff Log (Antigravity <-> Claude Code)

Keep this file under 80 lines. Overwrite resolved blocks so neither agent burns quota reading stale history.

## Current Milestone & Live Links
- **Phase:** **CP2 Met (H7 + W8 + Tier 0 offline build & smoke DONE, `$0` W8 spend)** → Next: **CP2 → CP3 Live Runs**
- **Last Gate (`./scripts/verify.sh`):** PASS (`VERIFY_FAST=1`, `57` root + `56` backend = `113` pytest, `20` Node, `12` agent cards fresh, `3/3` fixture ledgers replay exact, `72/72` Docker repeatability `0.0` var)
- **Budgets:** Score-Plan `$4.4838 / $15.00` · **W8–W12 MiniMax:** `$0.0000 / $12.00` (sub-caps in `modes.json`) · **Gemini:** `$0.0000 / $10.00` · **Groq:** `$0`
- **Staging / Live URL:** Unified FastAPI + Vite Studio (`http://127.0.0.1:8000`; HF Spaces `Dockerfile` ready, optional deploy)
- **Sponsor / Model API Ping:** PASS (`MiniMax-M3` across `click` + `marshmallow`; `MiniMax-M3.1-Flash` v3 evals recorded; H7 Gemini/Groq ready)
- **Screenshots (`docs/assets/`):** `01-hero.png`, `02-workflow.png`, `03-result.png` verified at `1440x900` in W6 (`browser`, 0 console/HTTP errors, 0 mobile overflow)

## Active Locks (Next Owner Action)
- **CP1 (`b4d5141`) + CP2 (`/swarm` 3-worker merge on `main`) landed:**
  - **H7 (`backend/factory/providers.py`, `.env.example`):** Multi-provider OpenAI-compatible registry (`minimax`, `gemini` paid `$0.75/$3.75` per 1M + `$10` cap, `groq` free `<=1/60s` + `<=25/day` + 7000-tok trim). `AUTHOR_ROLES` strictly locked to `minimax`.
  - **Governance (`backend/factory/governance/`):** `modes.json`/`modes.py` (non-configurable `P1`/`G2`/`G4_secrets`/`G4_pii`, calibration-driven `P9`, G5 limits), `access.py` (G1 `ContextBroker` + G2 120-char blindness check + G3 write scopes), `guards.py` (G4), `ledger.py` (G6 OTel spans + G11 SHA-256 chain).
  - **Orchestrator & Agents (`policy.py`, `orchestrator.py`, `agents/`):** `P1–P15` in exact `RULE_ORDER`, P1 gate veto (incl. human accept), `RouterAgent`, `JudgeAgent` (rubric, citation check, grounding map, H2 contradiction check, panel), H3 Pydantic schemas, 12 G7 cards (`docs/AGENT-CARDS.md`), H6 slot-ordered parallelism, `--orchestrated` flag (`generate --propose` remains legacy default until 1 live proposal passes & replays).
  - **W8 Framework & Docker Smoke:** `tasktypes/` (`blackbox_gate`, `leak_gate`, `ambiguity`, `templates`), `templates/fb_structure.py`, `retrieval.py` (H4 BM25), `memory.py` (H5 repo-bound), `base_patch` + history-scrubbed bugfix Dockerfile. W8.8 Docker smoke (`click-smoke-bugfix`, `click-smoke-refactor`) passed `harbor lint`, `nop=0.0`, `oracle=1.0`, history scrub, and `fb_structure`.
  - **Studio, QA & Docs:** `AgentTimeline`, `ScorecardPanel`, `ReviewQueue` "Needs decision" (`escalations[]`), `seed/requests.json` (12 items), 3 v2 fixture ledgers, `scripts/{factory_scorecard,judge_calibration,audit_blindness,render_agent_cards}.py`, `scripts/probe_bugfix_leaks.sh`, `docs/GOVERNANCE.md`.
- **Remaining external step (owner):** Create `r-rai/forgebench` remote & push `main` + download official Innodata deck template (HF Space optional).
- **NEXT (CP2 → CP3 Live Runs, before 5 Dec 12:00 IST):**
  1. Gemini feature Judge calibration (`scripts/judge_calibration.py --live --provider gemini`, plus Groq/MiniMax if helpful; check recall/clean >= 0.75).
  2. Router `--route-only` calibration on `seed/requests.json` (`seed/evidence/router-calibration.json`).
  3. W9 business-style feature run (`>= 3` tasks across `click` + `marshmallow`, `ambiguity` gate recorded).
  4. 1 request-mode feature task end-to-end (`--orchestrated`), verify exact `simulate_ledger` replay, then flip `--orchestrated` default (keeping `--legacy`).

## Requests (Cross-Lock Edits — Owner Applies & Deletes Line)
- None currently.

## Escalations for Claude Code (`surgical-debugger` — 2-Strike Rule Only)
- None currently.

## Claude Usage Log (Claude Pro 5h + Weekly Cap — Opus: Architecture/Judging | Sonnet: Everything Else)
| Hour | Window | Model | Task | Size (S/M/L) |
| :--- | :--- | :--- | :--- | :--- |
| H0–H18 | W1 | `sonnet` | Kickoff check, H18 contract-diff + leak/underspec review | S×2 |
| Slice+ | — | `opus` | Gate fix, P0/P1 fixes, ZIP parity, branch integration, eval matrix, `FACTORY-PIVOT` | L×2, M×4, S |
| Pivot | — | `opus` | Add-ons A1–A8, merged `main` review/P0–P2 fixes, rubric audit (`7.6/10`) + `SCORE-PLAN` | L, M×2, S |
| Pivot | — | `opus` | `TASK-TYPES-PLAN`, `ORCHESTRATION-PLAN` v1.0 (Parts G/H) → v1.1 → v1.2 (Gemini `$10` cap) | M×4, S×2 |

## Recent Decisions & Verified Outcomes
- **[12-Task Multi-Repo Suite (`5` Curated Click + `5` Gen Click + `2` Gen Marshmallow)]:** `12/12` diagonal, `0/588` off-diagonal F2P (`92` pairs), `0` contamination hits on all `7` generated tasks, `12` SWE-bench rows.
- **[Live Factory Runs (`MiniMax-M3`)]:** `29 proposed → 7 accepted` (`$5.0431`, `$0.72/task`): Click (`5→2` `$0.84`, `8→3` `$1.96`), Marshmallow (`8→1` `$1.43`, `4→0` `$0.26`, `4→1` `$0.55`).
- **[Repeatability & Hardening]:** `3/3` Docker hack probes `0.0`; `v3-edit-blocks` eval (`63.9%` solve); `72/72` Docker repeatability (`0.0` variance) + identical packaging tree hash (`d1a76e21cf09`).
