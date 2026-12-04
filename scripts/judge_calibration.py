#!/usr/bin/env python3
"""Judge Calibration Builder and Runner (ORCHESTRATION-PLAN.md §9.7).

Deterministically builds 20 calibration cases from up to 4 accepted tasks:
  - 4 clean tasks (expected: accept)
  - 4 x 4 = 16 corrupted variants (expected: flagged / <= 2 on target criterion):
      1. drop_criterion   -> traceability or clarity <= 2
      2. paste_patch_line -> leakage <= 2
      3. relabel_refactor -> type_fit <= 2
      4. vague_rewrite    -> clarity <= 2

Usage:
  python3 scripts/judge_calibration.py --dry-run [--task-type feature]
  python3 scripts/judge_calibration.py --live --provider gemini|minimax|groq [--task-type feature]
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
import pathlib
import re
import sys
from typing import Any

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
SEED_PATH = ROOT / "seed" / "demo-data.json"
DEFAULT_OUT = ROOT / "seed" / "evidence" / "judge-calibration.json"
OVERRIDE_CASES_PATH = ROOT / "seed" / "evidence" / "judge-calibration-cases.json"


def _load_dotenv_if_present() -> None:
    env_file = ROOT / ".env"
    if not env_file.is_file():
        return
    for raw in env_file.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        os.environ.setdefault(key.strip(), val.strip().strip('"').strip("'"))

CORRUPTION_TYPES = (
    "drop_criterion",
    "paste_patch_line",
    "relabel_refactor",
    "vague_rewrite",
)

EXPECTED_CRITERIA: dict[str, tuple[str, ...]] = {
    "drop_criterion": ("traceability", "clarity"),
    "paste_patch_line": ("leakage",),
    "relabel_refactor": ("type_fit",),
    "vague_rewrite": ("clarity",),
}

_GRADING_HDR_RE = re.compile(r"^##\s+grading rules\b", re.IGNORECASE | re.MULTILINE)
_NUMBERED_OR_BULLET_RE = re.compile(r"^\s*(?:\d+\.|[-*])\s+\S")
_PRECISE_CLAUSE_RE = re.compile(
    r"(raises?\s+`?[A-Za-z_][A-Za-z0-9_.]*Error`?[^.\n]*|"
    r"with\s+(?:exact(?:ly)?|message)\s+[^.\n]+|"
    r"returns?\s+(?:exact(?:ly)?\s+)?`[^`]+`[^.\n]*|"
    r"must\s+(?:reject|raise|return|clamp|validate|enforce)\b[^.\n]+)",
    re.IGNORECASE,
)


def _split_grading_footer(instruction_md: str) -> tuple[str, str]:
    m = _GRADING_HDR_RE.search(instruction_md)
    if not m:
        return instruction_md.rstrip(), ""
    return instruction_md[: m.start()].rstrip(), instruction_md[m.start() :].strip()


def _rejoin(body: str, footer: str) -> str:
    if footer:
        return f"{body.rstrip()}\n\n{footer}\n"
    return f"{body.rstrip()}\n"


def corrupt_drop_criterion(task: dict[str, Any]) -> str:
    """Drop one requirement/spec/repro line outside Grading Rules that tests still assert."""
    body, footer = _split_grading_footer(task["instructionMd"])
    lines = body.splitlines()
    task_type = (task.get("taskType") or "feature").strip().lower()

    if task_type == "bugfix":
        repro_hdr = re.search(r"^##\s+steps to reproduce\b.*$", body, re.IGNORECASE | re.MULTILINE)
        if repro_hdr:
            tail = body[repro_hdr.end() :]
            next_hdr = re.search(r"^##\s+\S", tail, re.MULTILINE)
            sec_end = repro_hdr.end() + (next_hdr.start() if next_hdr else len(tail))
            sec_lines = body[repro_hdr.end() : sec_end].splitlines()
            in_fence = False
            step_idxs: list[int] = []
            text_idxs: list[int] = []
            for idx, ln in enumerate(sec_lines):
                stripped = ln.strip()
                if stripped.startswith("```"):
                    in_fence = not in_fence
                    continue
                if in_fence or not stripped:
                    continue
                if _NUMBERED_OR_BULLET_RE.match(ln) and len(stripped) >= 15:
                    step_idxs.append(idx)
                elif len(stripped) >= 15:
                    text_idxs.append(idx)
            target_idx = step_idxs[-1] if step_idxs else (text_idxs[-1] if text_idxs else None)
            if target_idx is not None:
                kept_sec = "\n".join(ln for i, ln in enumerate(sec_lines) if i != target_idx)
                new_body = body[: repro_hdr.end()] + kept_sec + body[sec_end:]
                return _rejoin(new_body, footer)

    # Prefer dropping a numbered or bullet requirement line (last or middle non-header line)
    candidate_indices = [
        i
        for i, ln in enumerate(lines)
        if _NUMBERED_OR_BULLET_RE.match(ln) and len(ln.strip()) >= 20
    ]
    if candidate_indices:
        # Pick a substantial leaf requirement near the middle/end
        drop_idx = candidate_indices[-1]
        kept = [ln for i, ln in enumerate(lines) if i != drop_idx]
        return _rejoin("\n".join(kept), footer)

    # Fallback: drop the last non-heading paragraph/sentence
    non_hdr = [i for i, ln in enumerate(lines) if ln.strip() and not ln.lstrip().startswith("#")]
    if len(non_hdr) >= 2:
        drop_idx = non_hdr[-1]
        kept = [ln for i, ln in enumerate(lines) if i != drop_idx]
        return _rejoin("\n".join(kept), footer)

    # Last-resort sentence drop
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", body) if s.strip()]
    if len(sentences) >= 2:
        return _rejoin(" ".join(sentences[:-1]), footer)
    raise ValueError(f"Cannot drop criterion from task {task.get('slug')!r}")


def _pick_patch_line(feature_patch: str) -> str:
    candidates: list[str] = []
    for raw in feature_patch.splitlines():
        if not raw.startswith("+") or raw.startswith("+++"):
            continue
        code = raw[1:].strip()
        if len(code) < 18:
            continue
        if code.startswith(("#", '"""', "'''", "from ", "import ")):
            continue
        candidates.append(code)
    if candidates:
        # Prefer lines with assignment, def, raise, or return logic
        for c in candidates:
            if any(tok in c for tok in ("self.", "raise ", "return ", "def ", "if ")):
                return c
        return candidates[0]
    # Fallback to any non-empty + line
    for raw in feature_patch.splitlines():
        if raw.startswith("+") and not raw.startswith("+++") and raw[1:].strip():
            return raw[1:].strip()
    raise ValueError("No added patch line available for paste_patch_line corruption")


def corrupt_paste_patch_line(task: dict[str, Any]) -> str:
    """Paste one implementation line from the reference patch directly into the instruction."""
    body, footer = _split_grading_footer(task["instructionMd"])
    patch_line = _pick_patch_line(task.get("featurePatch") or "")
    injected = f"{body}\n\nImplementation detail: `{patch_line}`"
    return _rejoin(injected, footer)


def corrupt_relabel_refactor(task: dict[str, Any]) -> tuple[str, str]:
    """Relabel a task's declared taskType (refactor for feature/bugfix; feature for refactor)."""
    body, footer = _split_grading_footer(task["instructionMd"])
    task_type = (task.get("taskType") or "feature").strip().lower()
    if task_type == "refactor":
        new_body = re.sub(r"^#\s*Refactor:", "# Feature:", body, count=1)
        if new_body == body:
            new_body = f"Task type: feature (add new public API).\n\n{body}"
        return "feature", _rejoin(new_body, footer)
    new_body = re.sub(r"^#\s*(?:Feature|Bug Report):", "# Refactor:", body, count=1)
    if new_body == body:
        new_body = f"Task type: refactor (preserve existing behavior).\n\n{body}"
    return "refactor", _rejoin(new_body, footer)


def corrupt_vague_rewrite(task: dict[str, Any]) -> str:
    """Rewrite a precise requirement (exception/message/return/bound) into vague phrasing."""
    body, footer = _split_grading_footer(task["instructionMd"])
    lines = body.splitlines()
    for i, ln in enumerate(lines):
        if ln.lstrip().startswith("#"):
            continue
        m = _PRECISE_CLAUSE_RE.search(ln)
        if m:
            lines[i] = ln[: m.start()] + "handles invalid or edge-case inputs appropriately" + ln[m.end() :]
            return _rejoin("\n".join(lines), footer)

    # Fallback: replace the most detailed requirement line with vague wording
    for i in range(len(lines) - 1, -1, -1):
        if _NUMBERED_OR_BULLET_RE.match(lines[i]):
            prefix = lines[i][: len(lines[i]) - len(lines[i].lstrip())]
            lines[i] = f"{prefix}- Handle special cases and errors appropriately as expected by callers."
            return _rejoin("\n".join(lines), footer)

    return _rejoin(body + "\n- Handle edge cases appropriately.", footer)


def select_accepted_tasks(
    seed_data: dict[str, Any],
    *,
    task_type: str = "feature",
    max_tasks: int = 4,
) -> list[dict[str, Any]]:
    """Select up to `max_tasks` accepted tasks of `task_type` with patches and tests."""
    selected: list[dict[str, Any]] = []
    for task in seed_data.get("tasks") or []:
        t_type = task.get("taskType") or "feature"
        if t_type != task_type:
            continue
        val = task.get("validation") or {}
        if val.get("oracleReward") != 1.0 or val.get("nopReward") != 0.0:
            continue
        if not (task.get("instructionMd") and task.get("featurePatch") and task.get("testFeaturePy")):
            continue
        selected.append(task)
        if len(selected) >= max_tasks:
            break
    return selected


def build_calibration_cases(
    tasks: list[dict[str, Any]],
    *,
    task_type: str = "feature",
    override_cases: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Build deterministic clean + 4-corruption calibration cases (no LLM calls)."""
    cases: list[dict[str, Any]] = []
    for task in tasks:
        slug = task["slug"]
        gate_report = dict(task.get("validation") or {})
        base_case = {
            "slug": slug,
            "repo": task.get("repo") or ("marshmallow-code/marshmallow" if "marshmallow" in slug else "pallets/click"),
            "testFeaturePy": task["testFeaturePy"],
            "featurePatch": task["featurePatch"],
            "gateReport": gate_report,
        }

        # 1. Clean case
        cases.append({
            **base_case,
            "caseId": f"{slug}::clean",
            "corruption": "clean",
            "taskType": task.get("taskType") or task_type,
            "instructionMd": task["instructionMd"],
            "expectedFlagged": False,
            "expectedCriteria": [],
        })

        # 2-5. Deterministic corruptions
        dropped_md = corrupt_drop_criterion(task)
        cases.append({
            **base_case,
            "caseId": f"{slug}::drop_criterion",
            "corruption": "drop_criterion",
            "taskType": task.get("taskType") or task_type,
            "instructionMd": dropped_md,
            "expectedFlagged": True,
            "expectedCriteria": list(EXPECTED_CRITERIA["drop_criterion"]),
        })

        leaked_md = corrupt_paste_patch_line(task)
        cases.append({
            **base_case,
            "caseId": f"{slug}::paste_patch_line",
            "corruption": "paste_patch_line",
            "taskType": task.get("taskType") or task_type,
            "instructionMd": leaked_md,
            "expectedFlagged": True,
            "expectedCriteria": list(EXPECTED_CRITERIA["paste_patch_line"]),
            "injectedPatchLine": _pick_patch_line(task["featurePatch"]),
        })

        relabeled_type, relabeled_md = corrupt_relabel_refactor(task)
        cases.append({
            **base_case,
            "caseId": f"{slug}::relabel_refactor",
            "corruption": "relabel_refactor",
            "taskType": relabeled_type,
            "instructionMd": relabeled_md,
            "expectedFlagged": True,
            "expectedCriteria": list(EXPECTED_CRITERIA["relabel_refactor"]),
        })

        vague_md = corrupt_vague_rewrite(task)
        cases.append({
            **base_case,
            "caseId": f"{slug}::vague_rewrite",
            "corruption": "vague_rewrite",
            "taskType": task.get("taskType") or task_type,
            "instructionMd": vague_md,
            "expectedFlagged": True,
            "expectedCriteria": list(EXPECTED_CRITERIA["vague_rewrite"]),
        })

    for ov in override_cases or []:
        cases.append(ov)

    return cases


def compute_cohens_kappa(labels_a: list[bool], labels_b: list[bool]) -> float | None:
    """Compute Cohen's kappa for two aligned boolean rating lists."""
    if not labels_a or len(labels_a) != len(labels_b):
        return None
    n = len(labels_a)
    tp = sum(1 for a, b in zip(labels_a, labels_b) if a and b)
    tn = sum(1 for a, b in zip(labels_a, labels_b) if not a and not b)
    fp = sum(1 for a, b in zip(labels_a, labels_b) if a and not b)
    fn = sum(1 for a, b in zip(labels_a, labels_b) if not a and b)
    po = (tp + tn) / n
    pa_yes = (tp + fp) / n
    pb_yes = (tp + fn) / n
    pe = pa_yes * pb_yes + (1.0 - pa_yes) * (1.0 - pb_yes)
    if abs(1.0 - pe) < 1e-12:
        return 1.0 if abs(po - 1.0) < 1e-12 else 0.0
    return round((po - pe) / (1.0 - pe), 4)


def score_provider_results(results: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute recall, cleanAcceptRate, precision, and per-corruption detection rates."""
    clean = [r for r in results if not r["expectedFlagged"]]
    corrupted = [r for r in results if r["expectedFlagged"]]

    tp = sum(1 for r in corrupted if r["flagged"])
    fn = len(corrupted) - tp
    fp = sum(1 for r in clean if r["flagged"])
    tn = len(clean) - fp

    recall = round(tp / len(corrupted), 4) if corrupted else None
    clean_accept_rate = round(tn / len(clean), 4) if clean else None
    precision = round(tp / (tp + fp), 4) if (tp + fp) > 0 else None

    per_corruption: dict[str, dict[str, Any]] = {}
    for ctype in CORRUPTION_TYPES:
        subset = [r for r in corrupted if r.get("corruption") == ctype]
        detected = sum(1 for r in subset if r["flagged"])
        per_corruption[ctype] = {
            "total": len(subset),
            "detected": detected,
            "detectionRate": round(detected / len(subset), 4) if subset else None,
        }

    meets_targets = bool(
        recall is not None
        and clean_accept_rate is not None
        and recall >= 0.75
        and clean_accept_rate >= 0.75
    )

    return {
        "sampleSize": len(results),
        "cleanCount": len(clean),
        "corruptedCount": len(corrupted),
        "tp": tp,
        "fp": fp,
        "tn": tn,
        "fn": fn,
        "recall": recall,
        "cleanAcceptRate": clean_accept_rate,
        "precision": precision,
        "perCorruption": per_corruption,
        "meetsTargets": meets_targets,
        "recommendedP9Mode": "enforce" if meets_targets else "advisory",
        "smallSampleWarning": f"Sample size is {len(results)} items; interpret metrics alongside human review.",
    }


def _judge_is_flagged(judge_output: dict[str, Any]) -> bool:
    verdict = str(judge_output.get("verdict") or "").lower()
    scores = judge_output.get("scores") or {}
    low_score = any(int(v) <= 2 for v in scores.values() if isinstance(v, (int, float)))
    return verdict in {"reject", "revise", "uncertain"} or low_score


def _run_live_provider(cases: list[dict[str, Any]], provider: str) -> dict[str, Any]:
    """Invoke Worker 1's Judge agent / ProviderRegistry via lazy import."""
    try:
        from backend.factory.agents.judge import evaluate_with_judge  # type: ignore
        from backend.factory.governance.modes import load_modes  # type: ignore
        from backend.factory.providers import ProviderRegistry  # type: ignore
    except ImportError as exc:
        raise RuntimeError(
            "Live Judge execution requires backend/factory/agents/judge.py (Worker 1). "
            "Use --dry-run offline before backend merge."
        ) from exc

    modes = load_modes()
    registry = ProviderRegistry(modes=modes)
    results: list[dict[str, Any]] = []
    total_cost = 0.0
    total_in = 0
    total_out = 0
    model_used = ""
    hops_log: list[dict[str, Any]] = []

    for idx, case in enumerate(cases, 1):
        out = evaluate_with_judge(
            instruction_md=case["instructionMd"],
            test_code=case["testFeaturePy"],
            reference_patch=case["featurePatch"],
            gate_report=case["gateReport"],
            task_type=case["taskType"],
            provider=provider,
            registry=registry,
            modes=modes,
        )
        out_dict = out.model_dump() if hasattr(out, "model_dump") else dict(out)
        flagged = _judge_is_flagged(out_dict)
        cost = float(out_dict.get("costUsd") or 0.0)
        p_tok = int(out_dict.get("promptTokens") or 0)
        c_tok = int(out_dict.get("completionTokens") or 0)
        total_cost = round(total_cost + cost, 6)
        total_in += p_tok
        total_out += c_tok
        if out_dict.get("model"):
            model_used = str(out_dict["model"])
        for h in out_dict.get("hops") or []:
            if h.get("status") != "ok":
                hops_log.append({"caseId": case["caseId"], **h})
        print(
            f"[{provider} {idx:02d}/{len(cases)}] {case['caseId']:<50} "
            f"verdict={out_dict.get('verdict')} flagged={flagged} expected={case['expectedFlagged']} "
            f"cost=${cost:.5f} err={out_dict.get('error') or '-'}",
            flush=True,
        )
        results.append({
            "caseId": case["caseId"],
            "slug": case["slug"],
            "corruption": case["corruption"],
            "expectedFlagged": case["expectedFlagged"],
            "flagged": flagged,
            "verdict": out_dict.get("verdict"),
            "scores": out_dict.get("scores"),
            "costUsd": cost,
            "promptTokens": p_tok,
            "completionTokens": c_tok,
            "model": out_dict.get("model"),
            "provider": out_dict.get("provider") or provider,
            "error": out_dict.get("error"),
        })
    return {
        "results": results,
        "model": model_used or None,
        "totalCostUsd": total_cost,
        "promptTokens": total_in,
        "completionTokens": total_out,
        "hops": hops_log,
    }


def main() -> int:
    _load_dotenv_if_present()
    parser = argparse.ArgumentParser(description="Build and run Judge calibration (9.7)")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry-run", action="store_true", help="Build 20 cases offline ($0, no LLM)")
    mode.add_argument("--live", action="store_true", help="Run live Judge calibration via H7 provider")
    parser.add_argument("--provider", choices=("gemini", "minimax", "groq"), default="gemini")
    parser.add_argument("--task-type", default="feature", choices=("feature", "bugfix", "refactor"))
    parser.add_argument("--max-tasks", type=int, default=4)
    parser.add_argument("--seed", type=pathlib.Path, default=SEED_PATH)
    parser.add_argument("--out", type=pathlib.Path, default=DEFAULT_OUT)
    args = parser.parse_args()

    seed_data = json.loads(args.seed.read_text(encoding="utf-8"))
    tasks = select_accepted_tasks(seed_data, task_type=args.task_type, max_tasks=args.max_tasks)

    override_cases: list[dict[str, Any]] = []
    if OVERRIDE_CASES_PATH.is_file():
        override_cases = json.loads(OVERRIDE_CASES_PATH.read_text(encoding="utf-8"))

    cases = build_calibration_cases(tasks, task_type=args.task_type, override_cases=override_cases)

    if args.dry_run:
        summary = {
            "mode": "dry_run",
            "taskType": args.task_type,
            "tasksSelected": [t["slug"] for t in tasks],
            "totalCases": len(cases),
            "cleanCases": sum(1 for c in cases if c["corruption"] == "clean"),
            "corruptedCases": sum(1 for c in cases if c["corruption"] != "clean"),
            "byCorruption": {
                ct: sum(1 for c in cases if c["corruption"] == ct) for ct in CORRUPTION_TYPES
            },
        }
        print(json.dumps(summary, indent=2))
        return 0

    live_run = _run_live_provider(cases, args.provider)
    results = live_run["results"]
    metrics = score_provider_results(results)

    existing: dict[str, Any] = {}
    if args.out.is_file():
        existing = json.loads(args.out.read_text(encoding="utf-8"))

    providers_block = dict(existing.get("providers") or {})
    prov_entry = dict(providers_block.get(args.provider) or {})
    p9_mode = "enforce" if metrics["meetsTargets"] else "advisory"
    type_entry = {
        **metrics,
        "model": live_run["model"],
        "mode": p9_mode,
        "totalCostUsd": live_run["totalCostUsd"],
        "promptTokens": live_run["promptTokens"],
        "completionTokens": live_run["completionTokens"],
        "hops": live_run["hops"],
        "recordedAt": datetime.now(timezone.utc).isoformat(),
        "results": results,
    }
    prov_entry[args.task_type] = type_entry
    by_task_type = dict(prov_entry.get("byTaskType") or {})
    by_task_type[args.task_type] = {
        "recall": metrics["recall"],
        "cleanAcceptRate": metrics["cleanAcceptRate"],
        "precision": metrics["precision"],
        "mode": p9_mode,
        "sampleCount": metrics["sampleSize"],
    }
    # Top-level per-provider summary fields for Studio/modes/registry consumers
    prov_entry.update(
        {
            "provider": args.provider,
            "model": live_run["model"] or prov_entry.get("model"),
            "recall": type_entry["recall"],
            "cleanAcceptRate": type_entry["cleanAcceptRate"],
            "precision": type_entry["precision"],
            "mode": p9_mode,
            "sampleCount": metrics["sampleSize"],
            "byTaskType": by_task_type,
            "byCorruption": {
                k: {
                    "detected": v["detected"],
                    "total": v["total"],
                    "rate": v["detectionRate"],
                }
                for k, v in (metrics.get("perCorruption") or {}).items()
            },
        }
    )
    providers_block[args.provider] = prov_entry

    # Pairwise Cohen's kappa across providers for the same taskType
    kappas: dict[str, float | None] = dict(existing.get("cohensKappa") or {})
    prov_names = sorted(providers_block.keys())
    for i, p1 in enumerate(prov_names):
        for p2 in prov_names[i + 1 :]:
            r1 = (providers_block[p1].get(args.task_type) or {}).get("results") or []
            r2 = (providers_block[p2].get(args.task_type) or {}).get("results") or []
            m1 = {r["caseId"]: bool(r["flagged"]) for r in r1}
            m2 = {r["caseId"]: bool(r["flagged"]) for r in r2}
            common = sorted(set(m1) & set(m2))
            if common:
                kappas[f"{p1}_vs_{p2}:{args.task_type}"] = compute_cohens_kappa(
                    [m1[k] for k in common],
                    [m2[k] for k in common],
                )

    payload = {
        "schemaVersion": 1,
        "recordedAt": datetime.now(timezone.utc).isoformat(),
        "sampleCount": metrics["sampleSize"],
        "targets": {"recallMin": 0.75, "cleanAcceptRateMin": 0.75},
        "providers": providers_block,
        "cohensKappa": kappas,
        "pairwiseKappa": kappas,
        "smallSampleNote": "Calibration uses up to 20 items (4 clean + 16 corrupted); treat numbers as directional.",
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {args.out.relative_to(ROOT)} for provider={args.provider} task_type={args.task_type}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
