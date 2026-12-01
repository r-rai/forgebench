---
name: backend-engineer
description: Swarm Worker 1 skill for walking skeleton + early sponsor ping, typed backend APIs, <300ms streaming/step feedback, 10s timeout fallbacks, and offline smoke tests.
---

# Backend & AI Core Engineer (Swarm Worker 1)

**Write Scope:** `backend/` (including backend manifest/lockfile), `api/`, `lib/`, `server/`, Next.js `app/api/`, root manifests + lockfile, `.env.example`. Never edit `frontend/` UI components while Worker 2 is active. Stage only owned paths (`git add backend/ ...`) unless running in isolated `workspace: "share"`.

## Steps
1. Read `docs/SPEC.md`, `docs/GOALS.md`, and `docs/HANDOFF.md`.
2. **By H4 (24h: H3) — Walking Skeleton + Live Sponsor Ping** (runs before the 3-worker swarm splits):
   - Deploy a minimal hello-world frontend shell + one live health/API route to the hosting target in `docs/SPEC.md` §4 and record the live URL in `docs/HANDOFF.md`.
   - Run a **15-minute live Sponsor API Ping** against every chosen sponsor SDK/endpoint using real keys in `.env` to confirm auth scopes, payload shape, and latency. If a sponsor sandbox is broken or gated, flag an immediate pivot in `docs/HANDOFF.md` before H4!
3. Implement the core vertical slice endpoint(s) with strict schema validation (Zod / Pydantic) and the **anti-wrapper technical depth** defined in `docs/SPEC.md` §3.
4. Enforce **demo-proof resilience + `<300ms` perceived speed** on every external call:
   - Emit immediate `<300ms` progress (SSE token/stage events or structured pipeline step metadata) so the UI never sits on a silent multi-second spinner.
   - Enforce an explicit `10000ms` hard timeout per external call.
   - Return a deterministic fallback powered by `seed/demo-data.json` (`fallbackUsed: true`) whenever keys are missing or an API rate-limits during judging.
5. Add a fast offline `test:smoke` suite under `backend/tests/` (root `tests/` belongs to Worker 3) using an in-process client (`supertest` / FastAPI `TestClient`) with **no running server, no network, and no API keys** (verifying HTTP 200, schema validity, and fallback mode in `<10s`).
6. Run `VERIFY_FAST=1 bash ./scripts/verify.sh` and update `docs/HANDOFF.md` with verified routes and sample payloads for Worker 2.
