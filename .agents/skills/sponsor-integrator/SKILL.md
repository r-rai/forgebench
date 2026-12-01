---
name: sponsor-integrator
description: Integrates 1-2 hackathon sponsor APIs natively into the core workflow with isolated adapters, 10s timeouts, seeded fallbacks, visible UI telemetry, and README attribution.
---

# Sponsor Track Integrator

Run this skill during **Hours 18–26** (24h: **Hours 10–14**) while Worker 1 is idle, building on the H3–H4 Sponsor API Ping.

## Steps
1. Read target sponsor prize requirements and schemas from `docs/SPEC.md` §1 & §4.
2. Build an isolated adapter module (`lib/sponsors/<sponsor-name>.*` or `backend/app/sponsors/<sponsor_name>.py`) wrapping all sponsor SDK/API calls.
3. Enforce mandatory demo-resilience guardrails inside every adapter:
   - Explicit `10000ms` timeout on every request.
   - Structured error/latency telemetry (`{ latencyMs, sponsorUsed, fallbackUsed }`, zero silent `catch` blocks).
   - Deterministic fallback powered by `seed/demo-data.json` if rate-limited or offline during live judging.
4. Surface the sponsor capability visibly in the UI (e.g., live step pill + "Verified via [Sponsor] · 420ms" badge; add a `## Requests` note in `docs/HANDOFF.md` if Worker 2 owns the UI component) so judges immediately see real usage in the 2-minute video.
5. Add required variable names (never secret values) to `.env.example`, and add any custom key prefix regex to `scripts/secret-patterns.txt`.
6. Update `README.md` under `## Sponsor Technologies & Attributions` (or request Worker 3 via `docs/HANDOFF.md`) with exact file paths proving deep integration.
7. Run `./scripts/verify.sh` and verify the live flow via the `browser` subagent (`Model: "flash"`).
