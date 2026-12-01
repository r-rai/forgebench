---
name: presentation-producer
description: Two-phase producer: locks the 120s demo script at H32 Feature Freeze (for Take-1 backup video) and produces the final Devpost copy, pitch deck outline, and README polish at H43-H46.
---

# Presentation, Pitch & Devpost Submission Producer

Run this skill in **two focused passes** so video recording never waits until the final hour:
- **Pass 1 — H32 Feature Freeze (24h: H18):** Lock `docs/DEMO-SCRIPT.md` immediately so the team records **Take-1 Backup Video at H34 (24h: H19)** and uploads an unlisted YouTube backup link.
- **Pass 2 — H43–H46 Post-Audit Finalize (24h: H22–H23):** After Claude Code's `judge-auditor` P0s are resolved, produce `docs/PITCH-DECK-OUTLINE.md`, `docs/DEVPOST-SUBMISSION.md`, polish `README.md`, record Take-2 if needed, and run the pre-submit gate.

## Steps
1. Read `docs/SPEC.md` (including the §2 storyboard & §1 rubric weights), `docs/GOALS.md`, `README.md`, and `docs/HANDOFF.md`.
2. Reset demo state cleanly to `seed/demo-data.json`.
3. **Pass 1 (`docs/DEMO-SCRIPT.md` — strictly timed to 120 seconds / ~280 spoken words):**
   - `0:00–0:10`: Working app live on screen solving the pain via `Demo Mode` (zero title slides, zero login screens).
   - `0:10–0:50`: Live end-to-end happy path highlighting `<300ms` progressive stages and "Before -> After" visual proof.
   - `0:50–1:25`: 10-second architecture flash + anti-wrapper technical depth + visible native sponsor API execution.
   - `1:25–1:45`: Edge-case resilience / deterministic verification metric.
   - `1:45–2:00`: Measurable impact, live URL, and public repo callout.
4. **Pass 2 (`docs/PITCH-DECK-OUTLINE.md` & `docs/DEVPOST-SUBMISSION.md`):**
   - Generate a 5-slide live Q&A deck outline (`Problem & Hook`, `Live Demo`, `Architecture & Anti-Wrapper Depth`, `Sponsor Integration & Telemetry`, `Impact & Next Steps`).
   - Generate `docs/DEVPOST-SUBMISSION.md` mirroring every exact judging criterion from `docs/SPEC.md` §1 in scannable 2–3 sentence blocks, with **Live URL + One-Click Demo Mode + Video URL** on line 1.
5. Finalize `README.md` (optionally generating a crisp social/banner graphic via `image-generator` if time permits) and run `VERIFY_SUBMIT=1 bash ./scripts/verify.sh` (must exit `0` with zero leftover `[bracket]` tokens or missing images).
