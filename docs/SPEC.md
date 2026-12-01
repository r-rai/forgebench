# Hackathon Specification (copied to docs/SPEC.md at kickoff; Antigravity drafts at H1 -> Claude `architect` freezes at H1–H3)

## 1. Event, Track Archetype & Judging Alignment
- **Hackathon Name & Deadline:** [Event Name] — [Date/Time + Timezone] (internal submit target: deadline − 2h)
- **Track Archetype:** `[Web App | AI Agent / MCP / CLI | Browser Extension | HF Space / Mobile]`
- **Format & Demo:** [24h / 48h] · [Online / In-person] · [Video length limit] · [Live demo length, Q&A?]
- **Rules that constrain us:** [AI-tool policy / disclosure] · [Pre-existing code policy] · [Open-source `LICENSE` required?] · [Team size]
- **Primary Track:** [Main Prize Track]
- **Stacked Sponsor Tracks (Max 2 — ping live at H3–H4):**
  1. [Sponsor API #1 — core integration point — key obtained? Y/N — H3 live ping PASS?]
  2. [Sponsor API #2 — core integration point — key obtained? Y/N — H3 live ping PASS?]
- **Judging Criteria (copy exact event wording & weights; `judge-auditor` scores against these):**
  - [Criterion 1 (weight)]: [How we score 5/5]
  - [Criterion 2 (weight)]: [How we score 5/5]
  - [Criterion 3 (weight)]: [How we score 5/5]

## 2. Core Problem & 120-Second Demo Storyboard (Demo-Driven Scope)
*Rule: If a screen or control is not shown in these 4 beats, move it to §5 Non-Goals.*
- **Target User & Pain Point:** [Specific persona — 1-sentence hair-on-fire pain]
- **`0:00–0:10` Visual Hook:** [Exact "Before -> After" visual transformation shown via one-click `Demo Mode`]
- **`0:10–0:50` Happy Path:** [User click -> `<300ms` progressive stage feedback -> primary verified result]
- **`0:50–1:25` Depth & Sponsor Proof:** [10s architecture flash + visible Sponsor API badge/telemetry]
- **`1:25–2:00` Resilience & Impact:** [Deterministic check / fallback proof + measurable metric delta]

## 3. Anti-Wrapper Technical Depth & Perceived Speed
- **Mechanism 1:** [e.g., Multi-step tool loop / deterministic verifier / AST or schema check]
- **Mechanism 2:** [e.g., Domain retrieval / structured scoring / real external action]
- **`<300ms` Feedback Strategy:** [e.g., SSE token/stage stream | optimistic pipeline status pills]

## 4. Architecture, Contracts & Swarm Boundaries
- **Tech Stack:** [Frontend] + [Backend] + [DB/Storage] (`npm`/`pnpm`/`bun` · `python3`/`uv`)
- **Layout:** [Preferred: separate `frontend/` + `backend/` apps | Full-stack Next.js with `app/api/` owned by Worker 1]
- **Deployment Target & Live URL:** [Vercel / Render / Fly / HF Spaces] — walking skeleton + sponsor ping by **H4 (24h: H3)**.
- **Contract files (frozen; changes require a `docs/HANDOFF.md` note):** [e.g., `backend/app/schemas.py`, `frontend/src/lib/contracts.ts`]
- **Worker 1 (`backend/`, `api/`, `lib/`, `server/`, `app/api/`, backend + root manifests, `.env.example`):** `POST /api/...` -> Request `{ ... }` -> Response `{ ..., latencyMs, fallbackUsed }`
- **Worker 2 (`frontend/` incl. `frontend/package.json` + lockfile, `src/`, `components/`, `app/` except `app/api/`):** Hero + One-Click `Demo Mode` + Visual Proof View
- **Worker 3 (`seed/`, `tests/`, `docs/assets/`, `README.md`):** 5–8 realistic domain records + cross-cutting tests + Browser E2E + README draft
- **Seed stub:** `architect` writes 2–3 realistic records to `seed/demo-data.json` at H3 so Worker 2 starts immediately.
- **Secret patterns:** append any custom sponsor key regexes (POSIX ERE) to `scripts/secret-patterns.txt`.

## 5. Explicit Non-Goals (Cut Before Building)
- [ ] No custom auth/OAuth wall unless explicitly required by a sponsor track
- [ ] No admin dashboards, billing pages, or settings views outside §2 Storyboard
