<!-- Copied to README.md at kickoff. Worker 3 drafts it by H38 (before judge-auditor); /presentation-producer finalizes it. Replace every [bracket] and delete this comment line so VERIFY_SUBMIT=1 passes. -->
# [Project Name]

[One-sentence elevator pitch: who it helps and the measurable outcome.]

**Live Demo:** [URL] · **One-Click Demo Mode:** on the landing page (no sign-up) · **Demo Video (2 min):** [YouTube URL]
<!-- If login is unavoidable for a sponsor track, place test credentials right here at the top. -->

![Hero screenshot](docs/assets/01-hero.png)

## The Problem
[1–2 sentences on the pain, the persona, and why existing workflows fail.]

## What It Does
1. **Instant Demo Hook:** [What the judge sees in seconds 0–10]
2. **Core Pipeline:** [Live workflow with `<300ms` progressive stage feedback]
3. **Verified Outcome:** ["Before vs. After" visual proof + measurable delta]

## How It Works
```mermaid
flowchart LR
  UI["Frontend (Demo Mode)"] --> API["Backend Pipeline"]
  API --> CORE["Core Verifier / Engine"]
  API --> S1["Sponsor API"]
  API --> FB[("Seed Fallback (10s Guard)")]
```
**Anti-wrapper technical depth:** [Mechanism 1 and Mechanism 2 from `docs/SPEC.md` §3, citing exact file paths.]

**Demo resilience:** Every external call enforces `<300ms` progressive stage feedback, a `10s` hard timeout, and a deterministic `seed/demo-data.json` fallback so live judging never hangs.

## Run It Locally (3 Steps)
```bash
git clone [repo URL] && cd [repo]
cp .env.example .env   # optional: add keys for live calls; runs in seeded fallback mode without them
[install + run command, e.g. pnpm install && pnpm dev]
```

## Sponsor Technologies & Attributions
| Sponsor | Capability in Core Flow | Implementation Path |
| :--- | :--- | :--- |
| [Sponsor] | [How it powers the primary journey] | [`lib/sponsors/...`] |

## AI Tools, Models, Sponsor APIs & Libraries Used
| Name | Category | Role |
| :--- | :--- | :--- |
| [Model used at runtime] | Runtime AI model | [Core inference / verification] |
| Google Antigravity (Gemini) | AI coding agent | Ideation, 3-worker build, UI/design, browser QA, pitch pack |
| Claude Code (Claude Opus & Sonnet) | AI coding agent | Architecture/contract freeze & rubric audit (Opus); 2-strike debugging (Sonnet) |
| [Framework / library] | Open-source library | [Purpose] |

**Process disclosure:** Built from scratch during the hackathon window using a zero-product-code agent harness (rules, deterministic hooks, doc templates) committed at kickoff; see commit history.

## Team
[Names and roles]

## License
[MIT / Apache-2.0 — include a root `LICENSE` file when open source is required]
