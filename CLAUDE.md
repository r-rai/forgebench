# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working in this repository.

## Repository State
(`architect`: replace this section at H1–H3 in event repos.)

This is a reusable hackathon harness (agents, skills, rules, lifecycle hooks, doc templates), documented in `HACKATHON-PLAYBOOK.md`. As shipped it has zero application code, package manifests, `README.md`, or git repo (MLH/Devpost compliant).

At kickoff: create a fresh folder after official start, copy this kit in, and run `bash scripts/kickoff.sh` (cleans metadata, sets `+x`, initializes git + `core.hooksPath .githooks`, materializes `SPEC.md`/`GOALS.md`/`README.md` from templates, and runs `bash scripts/test-gate.sh`), then make the harness-only first commit.

## Role in Dual-Agent Setup (20% Surgical Quota — Claude Pro 5h + Weekly Cap)
Google Antigravity (Gemini Ultra 5x; `GEMINI.md` + `.agents/`) owns ideation, H1 draft `SPEC.md` + 120s storyboard, H3–H4 walking skeleton + sponsor API ping, 3-worker parallel build (`/swarm`), UI/design polish, sponsor adapters, bug strikes 1–2, H24 mid-point self-audit, Chrome E2E QA, P0 fixes, and pitch pack.

Claude Code runs on **Claude Pro** (5-hour rolling windows **plus** a strict 7-day weekly cap). Enforce a strict **Opus vs. Sonnet split** — **`opus` for all critical decisions, architecture, and judging; `sonnet` for everything else**:
1. **H1–H3 `architect` (`opus` — 1-turn critical design & freeze)**: critique Antigravity's draft `docs/SPEC.md` & `docs/GOALS.md`, make decisive scope cuts, harden contracts, write the 2–3 record seed stub, and freeze (also use `opus` if a broken H3–H4 sponsor ping forces an architectural pivot).
2. **H40 `judge-auditor` (`opus`, read-only)**: independent rubric judgment & compliance audit before submission (skip H24 on Claude unless weekly `/usage` is `<25%`).
3. **H18 & H30 contract-diff gates (`sonnet`)**: read `git diff` of contract/schema files only against `docs/SPEC.md` §4; report drift; never edit.
4. **2-strike `surgical-debugger` (`sonnet`)**: minimal-diff root-cause fixes escalated in `docs/HANDOFF.md` after 2 failed Antigravity strikes.

Keep responses terse, run `/clear` between tasks, never read lockfiles or `docs/assets/`, and log every session in `docs/HANDOFF.md` -> `## Claude Usage Log`. Prefer `/goal` with a 5-attempt give-up clause over `/loop`. If the Stop hook fails on Antigravity's in-progress work, log it in `HANDOFF.md` and stop.

## Project Commands (Update at H1–H3)
- Kickoff bootstrap: `bash scripts/kickoff.sh`
- Dev server: `npm run dev` / `pnpm dev` (or `uv run uvicorn app.main:app --reload`)
- Fast / Full / Pre-submit gate: `VERIFY_FAST=1 ./scripts/verify.sh` | `./scripts/verify.sh` | `VERIFY_SUBMIT=1 ./scripts/verify.sh`
- Smoke test: `npm run test:smoke` (or `pytest -q`)

## Architecture & Swarm Locks
Two agents coordinate via files:
- **Antigravity**: `GEMINI.md` (always-on rules), `.agents/hooks.json` (0-token lifecycle hooks), `.agents/skills/` (7 role skills).
- **Claude Code**: `.claude/agents/` (`architect`, `surgical-debugger`, `judge-auditor`) and `.claude/settings.json` (deny rules + hooks).
- **3-Worker Swarm Write Locks** (prefer separate `frontend/` + `backend/` apps and Antigravity `workspace: "share"`):
  - Worker 1 (Backend): `backend/` (incl. backend manifest/lockfile), `api/`, `lib/`, `server/`, `app/api/`, root manifests/lockfile, `.env.example`.
  - Worker 2 (Frontend): `frontend/` (incl. `frontend/package.json` + lockfile), `src/`, `components/`, `app/` (except `app/api/`).
  - Worker 3 (QA & Docs): `seed/`, `tests/`, `docs/assets/`, `README.md`.

### Gate & Deterministic Hooks
- After editing `scripts/verify.sh`, `scripts/guard-check.py`, `scripts/secret-patterns.txt`, or any hook, run `bash scripts/test-gate.sh`.
- `scripts/guard-check.py` powers **both** `.claude/hooks/guard-secrets.sh` and `.agents/hooks/agy-pre-tool.sh`: blocks secret patterns across all tool inputs, direct or shell reads of `.env` files (while allowing `.env.example`), destructive git/rm commands, and `--no-verify` / `core.hooksPath` bypasses.
- `.claude/hooks/verify-stop.sh`, `.agents/hooks/agy-stop.sh`, and `.githooks/pre-commit` run `VERIFY_FAST=1 bash scripts/verify.sh` (secrets, placeholders, typecheck, smoke tests across `npm`/`pnpm`/`yarn`/`bun` and `python3`/`uv`).
- `VERIFY_SUBMIT=1 bash scripts/verify.sh` adds pre-submit checks for unreplaced `[bracket]` placeholders and missing `README.md` image assets.

## Source of Truth Files
- Spec, contracts & track archetype: `docs/SPEC.md` (from `docs/SPEC-TEMPLATE.md`)
- 3-tier machine-checkable gates: `docs/GOALS.md` (from `docs/GOALS-TEMPLATE.md`)
- Shared Antigravity <-> Claude baton (<80 lines): `docs/HANDOFF.md`

## Non-Negotiable Engineering Rules
1. **Zero placeholders**: Never use `"asdf"`, `"foo"`, `"test123"`, `Lorem ipsum`, `John Doe`, or `user@example.com`. Use `seed/demo-data.json`.
2. **Resilience + speed**: 10s external timeout, `<300ms` streaming/step-pill feedback, and seeded fallback (`fallbackUsed: true`).
3. **Zero-friction judging**: Prominent one-click `Demo Mode` on the landing view + visual "Before vs. After" proof.
4. **Compliance**: Never expose secrets; keep `.env.example` and `README.md` attributions current.
5. **Gate & handoff**: `./scripts/verify.sh` must exit `0`; update `docs/HANDOFF.md` before closing.
