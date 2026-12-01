# Machine-Checkable Hackathon Goals (copied to docs/GOALS.md at kickoff; frozen by `architect` at H1–H3)

Write verifiable end states backed by an executable command or host-verified browser artifact—never vague process prompts.

## Tier 1 — Code & Compliance Gate (0 Tokens, Enforced by Stop Hooks & Pre-Commit)
- [ ] `./scripts/verify.sh` exits `0` (zero leaked secrets, zero `"asdf"`/`Lorem ipsum`/`John Doe`, clean typecheck & production build).
- [ ] At H44 pre-submit: `VERIFY_SUBMIT=1 ./scripts/verify.sh` exits `0` (zero leftover `[bracket]` template tokens in `README.md` / `docs/DEVPOST-SUBMISSION.md`, and all local `docs/assets/*.png` images exist and are non-empty).

## Tier 2 — Contract, Sponsor Ping & Backend Gate (Worker 1)
- [ ] By H4 (24h: H3): Live Sponsor API Ping succeeds with real keys (or pivot recorded in `docs/HANDOFF.md`), and walking skeleton URL returns HTTP `200`.
- [ ] Primary endpoint `POST /api/[core-route]` returns HTTP `200` with schema-valid JSON in `<10s` and emits `<300ms` progressive stage/stream feedback.
- [ ] Missing external API key triggers deterministic seeded fallback without crashing (`fallbackUsed: true`).
- [ ] `npm run test:smoke` / `pnpm test:smoke` (or `pytest -q`) passes with 0 failures and 0 skipped tests in-process with **no running server, no network, and no API keys**.

## Tier 3 — Visual & Demo Gate (Workers 2 & 3 — Adapt to `SPEC.md` Track Archetype)
- [ ] *Web / Extension / Space:* Landing view renders above the fold at `1440x900` with realistic seeded data in `<3s` (*CLI / MCP:* interactive terminal demo or inspector workflow completes cleanly in `<3s`).
- [ ] Clicking `Demo Mode` completes the end-to-end happy path with `<300ms` initial UI feedback, visible "Before -> After" proof, 0 console errors, and 0 failed `4xx/5xx` requests.
- [ ] Mobile viewport (`390x844`) renders with 0 horizontal overflow (for web/mobile archetypes).
- [ ] 3 host-verified screenshots copied from `<Artifact Directory Path>` into `docs/assets/01-hero.png`, `02-workflow.png`, `03-result.png`.

## Bounded `/goal` Recipes
- **Antigravity (`/goal`)**: Use for multi-step build + browser QA slices on Gemini Ultra 5x (`./scripts/verify.sh` + `browser` subagent verification).
- **Claude Code (`/goal` — use sparingly on Claude Pro; never `/loop`)**:
  ```text
  /goal VERIFY_FAST=1 ./scripts/verify.sh and npm run test:smoke both exit 0 with 0 failures. If not met after 5 fix attempts, stop and write the blocker to docs/HANDOFF.md.
  ```
