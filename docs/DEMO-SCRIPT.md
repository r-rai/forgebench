# ForgeBench 120-Second Demo Video Script

> **Target runtime:** `120 seconds` (`262 spoken words`, ~131 WPM with clean visual pauses)
> **Format:** Zero title slides, zero login walls — opens directly on the live ForgeBench Studio (`1440×900`) and closes on one-command offline judge verification.
> **State:** Synchronized to `main` (S12 development freeze — `12` `pallets/click@8.5.1` submission feature tasks + `4` `marshmallow@4.4.0` reusability proof tasks, `120/120` Docker repeats, `0/958` off-diagonal orthogonality).

---

## Pre-Recording 60-Second Setup Checklist

1. **Start ForgeBench Studio (zero API keys required):**
   ```bash
   docker build -t forgebench . && docker run --rm -p 8000:7860 forgebench
   # or locally: .venv/bin/uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
   ```
2. **Browser Window (`1440×900`, 100% zoom, bookmarks bar hidden, clean dark chrome):**
   - **Tab 1:** `http://127.0.0.1:8000` (scrolled to the very top so the ForgeBench header, **`Run Demo Factory`** button, KPI strip, and Factory Run Ledger are framed cleanly).
   - **Tab 2:** Open `docs/deck/architecture.png` zoomed cleanly to fit (`1880×860` 4-lane swim-lane diagram) for a 6-second flash at `1:08`.
3. **Terminal Window (`16pt` monospace font, dark background, pre-staged next to/ready to alt-tab):**
   - Run `bash scripts/judge_run.sh --quick` *before* recording (or keep the final green PASS matrix visible in Terminal Tab 2 for `1:42`), and have this instant replay command staged in Terminal Tab 1:
     ```bash
     .venv/bin/python -m backend.cli request --simulate --ledger seed/evidence/factory-run-click-m4-3.json
     ```
     *(Alternate single-request ledger: `seed/evidence/factory-run-request-feature-1.json`.)*
4. **Audio check:** Record a 5-second voice check at 100% mic gain with zero room echo before rolling.

---

## Shot-by-Shot 120-Second Timeline & Script

| Time | Screen Action (Exact Clicks & Scrolls) | Spoken Voiceover (Read Naturally) | Words |
| :--- | :--- | :--- | :---: |
| **`0:00–0:12`**<br>**Hook & Live Studio** | **Tab 1 (`1440×900`):** Hold on top of ForgeBench Studio. Slowly sweep cursor across header (`pallets/click@8.5.1 · marshmallow-code/marshmallow@4.4.0`), KPI strip (`20 Verified Tasks`, `NOP 0.0`, `ORACLE 1.0`), and the `36`-run Factory Run Ledger (`119 → 15`, `$1.16 / accepted task`). | "Frontier coding benchmarks saturate quickly when models memorize GitHub PRs or tests copy the patch. This is ForgeBench: a reusable coding-task factory that builds verified Harbor benchmarks for pinned Python repositories." | 31 |
| **`0:12–0:42`**<br>**Demo Mode, Blind Wall & `click-invocation-scopes`** | Click **`Run Demo Factory` (`DEMO MODE`)** — let the `<300ms` pipeline stages stream across the screen. Then select **`click-invocation-scopes`** (`lifecycle · feature · technical`), click **`feature.patch`** tab, and scroll slightly so **5-Gate Validation & AST Mutation Evidence** (`harbor lint PASS`, `NOP 0.0`, `ORACLE 1.0`, `2,434/2,434 P2P`, `12/12` AST mutants, `0.63` novelty) is visible alongside the diff. | "Watch it run in one click with zero login. Head Zero proposes a feature absent from upstream main. A default-deny broker isolates two blind MiniMax heads: Head A writes the patch, Head B writes the tests—zero leaks in sixty-six checks. Inspect `click-invocation-scopes`, authored by MiniMax-M4: Harbor lint passes, `nop` scores zero, `oracle` scores one, all 2,434 regression tests pass, and twelve of twelve AST mutants die." | 66 |
| **`0:42–1:08`**<br>**Evidence, `0/958` Orthogonality & Reusability** | Scroll down to **Evidence Card** + **Behavioral Orthogonality (`14×14`)** showing `120/120 Docker` (`0.000` variance), `0` contamination hits, and `0/958` off-diagonal F2P passes. At `0:58`, click the **`marshmallow (6×6)`** tab to prove cross-repo switching (`4` feature tasks, `1,192/1,192` P2P). | "Across our twelve-task Click submission suite, ninety-four percent of code mutants are killed, three reward-hack probes score zero, and one hundred twenty Docker trials show zero variance. Our fourteen-by-fourteen orthogonality matrix proves zero off-diagonal passes across 958 checks. Better yet, plugging in `marshmallow` via a single JSON profile built four more verified tasks—zero factory code changes." | 56 |
| **`1:08–1:38`**<br>**Architecture, Policy Veto & Radical Honesty** | **At `1:08`:** Switch to **Tab 2** (`docs/deck/architecture.png`, hold ~6s tracing the 4 swim-lanes). **At `1:14`:** Switch to **Terminal Tab 1** and run `request --simulate --ledger seed/evidence/factory-run-click-m4-3.json` (showing `prop-01..03,05` vetoed at `rule=P1` and `prop-04` `judge=accept(5.0) rule=P7`). **At `1:26`:** Alt-tab back to Studio scrolling briefly over the **Human Review Queue**. | "Under the hood, four swim-lanes enforce one rule: code decides, models advise. MiniMax authors, Gemini checks, and deterministic Policy P1 through P15 always vetoes—neither the Judge nor a human can pass a failed gate. Every proposal is hash-chained in a replayable ledger: thirty-six runs, 119 proposals, fifteen accepted. We even publish failed runs honestly, like our Flash memory test and a backtick grounding bug we caught and fixed." | 68 |
| **`1:38–2:00`**<br>**Export, Judge Script & Punchline** | Scroll to top of Studio and click **`Export Suite (.zip)`** (browser downloads `forgebench-click-8.5.1-harbor-suite.zip`). **At `1:44`:** Flash **Terminal Tab 2** showing the green `bash scripts/judge_run.sh --quick` PASS matrix. Hold cleanly on the final line. | "One click exports the full Harbor zip bundle. And judges can re-verify everything offline for zero dollars and zero API keys using `scripts/judge_run.sh`. At roughly a dollar sixteen per accepted task, ForgeBench isn't a static benchmark—it's the factory, not the tasks." | 41 |

---

## Clean Teleprompter Read-Aloud Script (`262` Words)

> **[0:00]** Frontier coding benchmarks saturate quickly when models memorize GitHub PRs or tests copy the patch. This is ForgeBench: a reusable coding-task factory that builds verified Harbor benchmarks for pinned Python repositories.
>
> **[0:12]** Watch it run in one click with zero login. Head Zero proposes a feature absent from upstream main. A default-deny broker isolates two blind MiniMax heads: Head A writes the patch, Head B writes the tests—zero leaks in sixty-six checks. Inspect `click-invocation-scopes`, authored by MiniMax-M4: Harbor lint passes, `nop` scores zero, `oracle` scores one, all 2,434 regression tests pass, and twelve of twelve AST mutants die.
>
> **[0:42]** Across our twelve-task Click submission suite, ninety-four percent of code mutants are killed, three reward-hack probes score zero, and one hundred twenty Docker trials show zero variance. Our fourteen-by-fourteen orthogonality matrix proves zero off-diagonal passes across 958 checks. Better yet, plugging in `marshmallow` via a single JSON profile built four more verified tasks—zero factory code changes.
>
> **[1:08]** Under the hood, four swim-lanes enforce one rule: code decides, models advise. MiniMax authors, Gemini checks, and deterministic Policy P1 through P15 always vetoes—neither the Judge nor a human can pass a failed gate. Every proposal is hash-chained in a replayable ledger: thirty-six runs, 119 proposals, fifteen accepted. We even publish failed runs honestly, like our Flash memory test and a backtick grounding bug we caught and fixed.
>
> **[1:38]** One click exports the full Harbor zip bundle. And judges can re-verify everything offline for zero dollars and zero API keys using `scripts/judge_run.sh`. At roughly a dollar sixteen per accepted task, ForgeBench isn't a static benchmark—it's the factory, not the tasks.

---

## Pacing & Post-Recording Checklist

- **If running ~5 seconds long during practice:** Drop `"three reward-hack probes score zero"` in Beat 3 or `"roughly a dollar sixteen per accepted task,"` in Beat 5 — keep the closing punchline (`"it's the factory, not the tasks"`) crisp and unclipped.
- **After recording:**
  1. Upload unlisted to YouTube/Loom (`1080p` / `1440×900` crisp, no blurring on code diffs).
  2. Paste the video URL into **Slide 11** (`Walkthrough demo`) and **Slide 13** (`Video: ...`) of the Google Slides deck, and optionally into [README.md](README.md) Quickstart.
