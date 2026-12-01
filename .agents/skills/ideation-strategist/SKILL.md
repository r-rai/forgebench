---
name: ideation-strategist
description: Analyzes the hackathon theme, Devpost/MLH judging rubric, and sponsor prize list to generate 3 expected-value-ranked concepts, run rapid scope alignment, and draft docs/SPEC.md + 120s storyboard.
---

# Hackathon Ideation & Prize-Stacking Strategist

Run this skill at **Hour 0–1** on `Gemini 4 Carbon` before writing any application code.

## Steps
1. Read the hackathon theme, judging criteria + weights, time limit (24h vs 48h), and full sponsor prize list provided by the user.
2. Select the **Track Archetype** (`Web App | AI Agent / MCP / CLI | Browser Extension | HF Space / Mobile`), **1 Primary Track**, and at most **2 high-fit, lower-competition Sponsor APIs** that fit naturally into one core loop.
3. Propose **3 concrete project concepts**, scoring each 1–5 on:
   - **First-10-Second Visual Hook**: Does screen 1 show an immediate "Before vs. After" transformation, interactive canvas, or measurable delta (not a plain chat box)?
   - **Anti-Wrapper Technical Depth**: Does it combine at least 2 verifiable mechanisms (multi-step tool loop, deterministic verifier, retrieval pipeline, live accuracy/latency telemetry)?
   - **48h/24h Feasibility**: Can a deployed vertical slice ship by Hour 18 (or Hour 10 for 24h)?
   - **Sponsor Stack Expected Value**: Do the 1–2 sponsor APIs power the hero path rather than bolted-on side features?
4. Output a compact comparison table and recommend the #1 winner with explicit **Non-Goals** (features cut upfront).
5. Once the user picks a concept (use `/grill-me` if 2–3 product trade-offs need quick alignment), write the **initial draft** of `docs/SPEC.md` (including the 4-beat **120-Second Demo Storyboard**), `docs/GOALS.md`, and `docs/HANDOFF.md` so Claude Code's `architect` (`opus`) can make final architectural cuts and freeze them in a single focused pass.
