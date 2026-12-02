# Dual-Agent Handoff Log (Antigravity <-> Claude Code)

Keep this file under 80 lines. Overwrite resolved blocks so neither agent burns quota reading stale history.

## Current Milestone & Live Links
- **Phase:** H3-H4 Walking Skeleton + Live MiniMax API Ping PASS -> Ready for 3-Worker Swarm (`workspace: "share"`)
- **Last Gate (`./scripts/verify.sh`):** PASS (`VERIFY_FAST=1` + in-process `pytest`) · **Tag:** none
- **Staging / Live URL (by H4):** Local walking skeleton (`backend/app/main.py` on port `7860` / `8000`; HF Spaces Docker pending)
- **Sponsor / Model API Ping (by H4):** PASS (`MiniMax-M3.1-Flash` at `https://api.minimax.io/v1` -> HTTP `200` in `987ms`)
- **Take-1 Backup Video URL (by H36):** [TBD]

## Active 3-Worker Swarm Locks (Prefer Antigravity `/swarm` with `workspace: "share"`)
- **Worker 1 (`backend/`, `api/`, `lib/`, `server/`, `app/api/`, backend + root manifests/Dockerfile, `.env.example`, plus CLI-generated `seed/demo-data.json` export):** Priority 1: Validate 1 reference Harbor `0.25.0` task (`harbor lint`, `-a nop`, `-a oracle`), then build `pallets/click@8.5.1` AST cartographer, `main`-branch upstream check, 3x P2P stability filter, MiniMax (`MiniMax-M3` synthesis + repair loop; `MiniMax-M3.1-Flash` precomputed eval), 3x AST mutant verifier, `backend/cli.py`, and `seed/demo-data.json` generator from real runs
- **Worker 2 (`frontend/` incl. `frontend/package.json` + lockfile, `src/`, `components/`, `app/` except `app/api/`):** Build Vite+React 19 Studio as a clean viewer/replay layer on top of CLI-verified packages (Hero + One-Click `Demo Mode`, `"Recorded Run"` badge when replaying precomputed runs, `<300ms` SSE replay, Before/After diffs, 3x Mutant Proof, Precomputed Eval Arena, 5-Dimension Variation Matrix, 1-click Suite `.zip` download)
- **Worker 3 (`tests/`, `docs/assets/`, `README.md` — reads `seed/demo-data.json` after Worker 1's CLI exports it):** Add cross-cutting contract & Harbor schema tests, run `1440x900` & `390x844` browser E2E, save screenshots to `docs/assets/`, draft `README.md` with model/tool disclosures + solution deck/video checklist

## Requests (Cross-Lock Edits — Owner Applies & Deletes Line)
- None. Format: `[from Worker N] -> [Owner]: add env var / route field / README attribution ...`

## Escalations for Claude Code (`surgical-debugger` — 2-Strike Rule Only)
- None currently. Format (keep compact; every line costs Claude Pro weekly quota):
  - **Command:** exact failing command
  - **Trace:** ~10 lines
  - **Suspect paths:** 1–3 files
  - **Strike 1 (Orchestrator) tried:** 1 line
  - **Strike 2 (Carbon / `/boost`) tried:** 1 line

## Claude Usage Log (Claude Pro 5h + Weekly Cap — Opus: Architecture/Judging | Sonnet: Everything Else)
| Hour | Window | Model | Task | Size (S/M/L) |
| :--- | :--- | :--- | :--- | :--- |
| H0 | W1 | `sonnet` | Kickoff check (`/hooks`, `/usage`) | S |

## Recent Decisions & Changed Files
- [H0 Baseline] Set `git user.name=r-rai`, `user.email=r-rai@users.noreply.github.com`; committed clean harness (`44e311c`).
- [H1 `/grill-me` Lock] Completed 6-branch design alignment from official Participant Guide (`1dk_C057AJFQsL5UzmNZ1YoQB7AWSml7go0NUrX-UrCM`):
  1. **Repo:** `pallets/click` @ release `8.5.1` (`cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`), new forward features only.
  2. **Surface:** Dual-surface (`python -m backend.cli` for Docker grading + FastAPI/React Interactive Studio on HF Spaces Docker).
  3. **Verifier:** Two-tier (fast git-worktree + 3x AST mutant kill check for inner loop + `harbor==0.25.0` `shared` mode with SHA-256 P2P checksums for `-a nop` = `0.0` & `-a oracle` = `1.0`).
  4. **Variation & Synthesis:** AST Cartographer + 5 orthogonal behavioral dimensions + Blind Dual-Head Contract Synthesis.
  5. **Model API:** Global MiniMax (`https://api.minimax.io/v1`) powering both Task Synthesis and Live Candidate Coding-Agent Eval Arena.
- [H1-H3 Harbor Ref] Installed `harbor==0.25.0` and Docker-sealed 1st reference task (`harbor_tasks/click-mutex-option-groups/`): `harbor lint` PASS (exit 0), Docker `harbor run -a nop` -> `P2P=PASS | F2P=0/5 | reward=0.0`, Docker `harbor run -a oracle` -> `P2P=PASS | F2P=5/5 | reward=1.0`, 3/3 mutants killed (`0.6`, `0.8`, `0.8`). Confirmed Harbor `0.25.0` rules: `schema_version="1.4"`, `artifacts=["/app"]` (mounted at `/logs/artifacts/app`), `environment_mode="separate"` + `tests/Dockerfile` (with `less` + `flit-core==3.12.0` + `pytest==8.4.1`), `network_mode="no-network"`, and `details.json` (never put non-numeric keys in `reward.json`).
