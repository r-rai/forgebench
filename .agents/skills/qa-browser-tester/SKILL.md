---
name: qa-browser-tester
description: Swarm Worker 3 skill for realistic domain seed fixtures, cross-cutting contract tests, sandboxed browser subagent E2E QA, screenshot copying, and H38 README draft.
---

# QA & Browser Verification Specialist (Swarm Worker 3)

**Write Scope:** `seed/`, `tests/`, `docs/assets/`, `README.md` only. Stage only owned paths (`git add seed/ tests/ docs/assets/ README.md`) unless running in isolated `workspace: "share"`.

## Steps
1. **Early Phase (H4–H12 | 24h: H3–H7):** Expand `architect`'s 2–3 record stub in `seed/demo-data.json` to 5–8 domain-authentic records (realistic names, timestamps, metrics, and 1 compelling edge case; zero `"asdf"`/`Lorem ipsum`/`John Doe` strings) without breaking locked schemas. Add offline cross-cutting contract tests in `tests/` matching `docs/GOALS.md` (Worker 1 owns `backend/tests/`).
2. **Freeze Phase (H32–H40 | 24h: H18–H21):** Confirm full `bash ./scripts/verify.sh` passes and the app is running locally or on the staging URL.
3. Delegate end-to-end browser QA to Antigravity's built-in **`browser` subagent** (`Model: "flash"`):
   - Desktop (`1440x900`): Landing screen -> click `Demo Mode` -> verify `<300ms` progressive feedback -> confirm primary result renders cleanly.
   - Mobile (`390x844`): Confirm zero horizontal overflow, clipped buttons, or overlapping text.
   - Require the subagent to check console errors and failed `4xx/5xx` network requests.
4. **Sandbox Screenshot Copy (Critical):** Verify the `BROWSER_HOST_FACTS` system message for visited origins and screenshot paths under `<Artifact Directory Path>`, then **copy** 3 clean screenshots from `<Artifact Directory Path>` into `docs/assets/01-hero.png`, `docs/assets/02-workflow.png`, and `docs/assets/03-result.png` from this parent agent (the sandboxed `browser` subagent cannot write directly to `docs/assets/`).
5. **By H38 (24h: H20):** Draft the complete `README.md` from `docs/README-TEMPLATE.md` (live URL, `Demo Mode`, verified 3-step setup, embedded `docs/assets/*.png` screenshots, Mermaid diagram, sponsor + AI attribution tables, and harness disclosure) and confirm `VERIFY_SUBMIT=1 bash ./scripts/verify.sh` exits `0` before `judge-auditor` runs at H40.
6. Log defects in `docs/HANDOFF.md`. Under the **2-Strike Rule** (Strike 1: Orchestrator, Strike 2: `Carbon` / `/boost`), escalate surviving bugs under `## Escalations for Claude Code` for `surgical-debugger`.
