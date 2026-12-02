"""Blind Dual-Head Contract Synthesis and MiniMax Candidate Agent Evaluator."""

from __future__ import annotations

import ast
import os
import pathlib
import re
import subprocess
import time
from dataclasses import dataclass

from backend.app.schemas import EvalRunResponse, TaskPackageDetail, VariationDimension

from .blueprints import BLUEPRINTS, FeatureContract, TaskBlueprint
from .cartographer import BASE_COMMIT, ClickCartographer, UpstreamCheckResult
from .verifier import WorktreeVerifier


class NoRecordedEvalError(RuntimeError):
    """Raised when no live MiniMax eval is possible and no real recorded eval exists."""


@dataclass
class SynthesisResult:
    contract: FeatureContract
    blueprint: TaskBlueprint
    feature_patch: str
    test_feature_py: str
    fail_to_pass: list[str]
    upstream_check: UpstreamCheckResult
    novelty_score: float
    model_used: str
    fallback_used: bool
    latency_ms: int
    repair_attempts: int = 0
    note: str = ""


def _timeout_seconds() -> float:
    raw = os.environ.get("EXTERNAL_TIMEOUT_MS", "10000")
    try:
        ms = max(1000, int(raw))
    except ValueError:
        ms = 10000
    return ms / 1000.0


# Reasoning levels MiniMax-M3.1-Flash accepts; "none" is rejected (API error 2013, adaptive thinking).
REASONING_EFFORTS = ("minimal", "low", "medium", "high", "xhigh", "max")
# Output ceiling per level: reasoning tokens count as output, so higher effort needs more room.
# 3200 left `content` empty at "low" (finish_reason=length). Ceilings are billed only when used.
_EFFORT_MAX_TOKENS = {
    "minimal": 8000,
    "low": 8000,
    "medium": 16000,
    "high": 32000,
    "xhigh": 64000,
    "max": 64000,
}


def _eval_reasoning_effort(value: str | None = None) -> str:
    effort = (value or os.environ.get("MINIMAX_REASONING_EFFORT", "low")).strip().lower()
    return effort if effort in REASONING_EFFORTS else "low"


def _eval_max_tokens(effort: str = "low") -> int:
    raw = os.environ.get("MINIMAX_EVAL_MAX_TOKENS", "").strip()
    if raw:
        try:
            return max(1024, int(raw))
        except ValueError:
            pass
    return _EFFORT_MAX_TOKENS.get(effort, 8000)


# Format-only instruction for the candidate eval (same for every reasoning level). Added after
# run 1 (old prompt): 0/20, mostly because replies mixed `git diff` with apply_patch syntax
# (`*** Update File:` + bare `@@`), which `git apply` cannot parse.
_DIFF_FORMAT_RULES = (
    "Patch format rules (a patch that does not apply scores 0):\n"
    "- Use ONLY standard unified diff: for each file `diff --git a/<path> b/<path>`, "
    "`--- a/<path>`, `+++ b/<path>`.\n"
    "- Every hunk header must be numeric: `@@ -<start>,<count> +<start>,<count> @@`. "
    "Never write a bare `@@`.\n"
    "- Do NOT use apply_patch syntax: no `*** Begin Patch`, `*** Update File:`, `*** End Patch`.\n"
    "- Context and `-` lines must match the original source exactly. The excerpts are "
    "prefixed `N: ` with line numbers; do NOT copy that prefix into the patch, only use N "
    "for hunk start lines.\n"
    "- Include 3 unchanged context lines around each change."
)


def _eval_context_chars() -> int:
    """Source context budget for the candidate eval. Default: whole target files (line-numbered).

    The old 9000-char excerpts showed only ~70-220 lines per file, so candidates edited code
    they never saw and patches failed on context mismatch (run 2). Set to 9000 for the old mode.
    """
    try:
        return max(1000, int(os.environ.get("MINIMAX_EVAL_CONTEXT_CHARS", "2000000")))
    except ValueError:
        return 2_000_000


def _classify_eval_outcome(res) -> tuple[str, str | None]:
    """(outcome, first apply error line) for a scored WorktreeEvalResult."""
    if not getattr(res, "patch_applied", True):
        err = next((ln.strip() for ln in (res.stderr or "").splitlines() if ln.strip()), None)
        return "patch did not apply", err
    if res.reward >= 1.0:
        return "solved", None
    if not res.p2p_ok:
        return "applied; existing tests broke", None
    if res.reward > 0:
        return "applied; partial", None
    return "applied; new tests failed", None

def estimate_cost_usd(prompt_tokens: int, completion_tokens: int) -> float:
    """List-price estimate; completion_tokens includes reasoning tokens (billed as output)."""

    def _price(name: str, default: float) -> float:
        try:
            return float(os.environ.get(name, default))
        except ValueError:
            return default

    per_in = _price("MINIMAX_PRICE_INPUT_PER_MTOK", 0.15)
    per_out = _price("MINIMAX_PRICE_OUTPUT_PER_MTOK", 0.60)
    return round((prompt_tokens * per_in + completion_tokens * per_out) / 1_000_000, 6)


def _strip_code_fence(text: str, lang_hint: str = "") -> str:
    cleaned = re.sub(r"<(?:mm:)?think>.*?</(?:mm:)?think>", "", text, flags=re.DOTALL)
    cleaned = re.sub(r"^.*?</(?:mm:)?think>", "", cleaned, flags=re.DOTALL)
    pattern = rf"```(?:{lang_hint}|diff|patch|python)?\s*\n(.*?)```"
    m = re.search(pattern, cleaned, re.DOTALL | re.IGNORECASE)
    body = m.group(1) if m else cleaned
    # Models sometimes wrap a git diff in apply_patch envelope lines, which corrupt `git apply`.
    body = re.sub(r"^\*\*\* (?:Begin|End) Patch[ \t]*\r?\n?", "", body, flags=re.MULTILINE)
    return body.strip("\r\n") + "\n"


def _extract_test_nodes(test_source: str) -> list[str]:
    try:
        tree = ast.parse(test_source)
    except SyntaxError:
        return []
    return [
        f"tests/test_feature.py::{node.name}"
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name.startswith("test_")
    ]


class BlindDualHeadSynthesizer:
    """Synthesizes decoupled solution patches (Head A) & F2P test suites (Head B) via MiniMax."""

    def __init__(
        self,
        cartographer: ClickCartographer | None = None,
        verifier: WorktreeVerifier | None = None,
    ) -> None:
        self.cartographer = cartographer or ClickCartographer()
        self.verifier = verifier or WorktreeVerifier()

    def _build_client(self):
        from openai import OpenAI  # noqa: PLC0415

        api_key = os.environ.get("MINIMAX_API_KEY", "").strip()
        if not api_key:
            return None
        base_url = os.environ.get("MINIMAX_BASE_URL", "https://api.minimax.io/v1").strip()
        return OpenAI(
            api_key=api_key,
            base_url=base_url,
            timeout=_timeout_seconds(),
            max_retries=0,
        )

    def _read_module_excerpts(
        self, modules: list[str], max_chars: int = 9000, hint_text: str = ""
    ) -> str:
        chunks: list[str] = []
        budget = max_chars // max(len(modules), 1)
        hint_idents = set(re.findall(r"[A-Za-z_][A-Za-z0-9_]+", hint_text))

        qualified_pairs = {
            tuple(pair.split(".", 1))
            for pair in re.findall(r"\b([A-Z][A-Za-z0-9_]*\.[a-z_][A-Za-z0-9_]*)\b", hint_text)
        }

        for rel in modules:
            src = self.cartographer._read_repo_file(rel) or ""
            lines = src.splitlines()
            if len(src) <= budget:
                numbered = "\n".join(f"{i}: {ln}" for i, ln in enumerate(lines, 1))
                chunks.append(f"### {rel}\n```python\n{numbered}\n```")
                continue

            qualified_ranges: list[tuple[int, int]] = []
            method_ranges: list[tuple[int, int]] = []
            init_ranges: list[tuple[int, int]] = []
            class_ranges: list[tuple[int, int]] = []
            try:
                tree = ast.parse(src)
                for node in ast.walk(tree):
                    if isinstance(node, ast.ClassDef):
                        if node.name in hint_idents:
                            start = max(1, node.lineno - 1)
                            end = min(len(lines), getattr(node, "end_lineno", node.lineno + 25))
                            class_ranges.append((start, min(end, start + 30)))
                        for item in node.body:
                            if not isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                                continue
                            s = max(1, item.lineno - 1)
                            e = min(len(lines), getattr(item, "end_lineno", item.lineno + 30))
                            span = (s, min(e, s + 55))
                            if (node.name, item.name) in qualified_pairs:
                                qualified_ranges.append(span)
                            elif item.name in hint_idents:
                                method_ranges.append(span)
                            elif node.name in hint_idents and item.name == "__init__":
                                init_ranges.append((s, min(e, s + 40)))
                    elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        if node.name in hint_idents:
                            s = max(1, node.lineno - 1)
                            e = min(len(lines), getattr(node, "end_lineno", node.lineno + 30))
                            method_ranges.append((s, min(e, s + 55)))
            except SyntaxError:
                pass

            prioritized_ranges = (
                qualified_ranges
                + method_ranges
                + init_ranges
                + class_ranges
                + [(1, min(25, len(lines)))]
            )
            if not (qualified_ranges or method_ranges or class_ranges):
                prioritized_ranges.append((max(1, len(lines) - 45), len(lines)))

            deduped: list[tuple[int, int]] = []
            for s, e in prioritized_ranges:
                if not any(s >= ds and e <= de for ds, de in deduped):
                    deduped.append((s, e))

            parts: list[str] = []
            used = 0
            for s, e in deduped:
                snippet = "\n".join(
                    f"{ln_no}: {lines[ln_no - 1]}" for ln_no in range(s, e + 1)
                )
                block = f"# Lines {s}-{e}\n{snippet}"
                if used + len(block) > budget and parts:
                    continue
                parts.append(block[: max(200, budget - used)])
                used += len(parts[-1]) + 2
            chunks.append(f"### {rel}\n```python\n" + "\n...\n".join(parts) + "\n```")
        return "\n\n".join(chunks)

    def _check_patch_applies(self, patch_text: str) -> tuple[bool, str]:
        if not patch_text.strip() or "diff --git" not in patch_text:
            return False, "Missing unified git diff header."
        wt = None
        try:
            wt = self.verifier._create_worktree(prefix="forgebench-wt-chk-")
            proc = subprocess.run(
                ["git", "apply", "--check", "--whitespace=nowarn", "-"],
                cwd=wt,
                input=patch_text,
                capture_output=True,
                text=True,
                timeout=15,
            )
            if proc.returncode != 0:
                return False, proc.stderr.strip() or "git apply --check failed"
            return True, "ok"
        except Exception as exc:
            return False, str(exc)
        finally:
            self.verifier._cleanup_worktree(wt)

    def _synthesize_head_a(
        self, client, model: str, contract: FeatureContract
    ) -> tuple[str | None, int]:
        """Head A: sees ONLY FeatureContract + base source, never tests."""
        excerpts = self._read_module_excerpts(
            contract.target_modules,
            max_chars=9000,
            hint_text=contract.instruction_md,
        )
        messages = [
            {
                "role": "system",
                "content": (
                    "You are an expert Python maintainer of pallets/click 8.5.1. "
                    "Do NOT attempt tool calls or shell commands. Output ONLY a valid unified "
                    f"`git diff` patch applicable to commit {BASE_COMMIT}. Do not modify tests/."
                ),
            },
            {
                "role": "user",
                "content": (
                    f"{contract.instruction_md}\n\n"
                    f"Target modules:\n{excerpts}\n\n"
                    "Return only the unified git diff inside a ```diff fenced block."
                ),
            },
        ]
        repairs = 0
        for attempt in range(3):
            resp = client.chat.completions.create(
                model=model,
                messages=messages,
                temperature=0.1,
                max_tokens=2200,
            )
            raw = resp.choices[0].message.content or ""
            candidate_patch = _strip_code_fence(raw, "diff")
            ok, err = self._check_patch_applies(candidate_patch)
            if ok:
                return candidate_patch, repairs
            repairs += 1
            messages.append({"role": "assistant", "content": raw})
            messages.append(
                {
                    "role": "user",
                    "content": (
                        f"Your patch failed `git apply --check`: {err}\n"
                        "Repair line offsets and context lines so it applies cleanly."
                    ),
                }
            )
            if attempt >= 2:
                break
        return None, repairs

    def _synthesize_head_b(
        self, client, model: str, contract: FeatureContract
    ) -> tuple[str | None, list[str], int]:
        """Head B: sees ONLY FeatureContract + instruction_md, never Head A patch."""
        messages = [
            {
                "role": "system",
                "content": (
                    "You are a test engineer writing isolated pytest behavioral tests for pallets/click 8.5.1. "
                    "Write 4 to 8 deterministic pytest test functions in one file without network calls."
                ),
            },
            {
                "role": "user",
                "content": (
                    f"{contract.instruction_md}\n\n"
                    "Write 5 to 6 independent pytest tests covering every requirement and error contract. "
                    "Return only Python code in a ```python fenced block."
                ),
            },
        ]
        repairs = 0
        for attempt in range(3):
            resp = client.chat.completions.create(
                model=model,
                messages=messages,
                temperature=0.1,
                max_tokens=1800,
            )
            raw = resp.choices[0].message.content or ""
            test_py = _strip_code_fence(raw, "python")
            nodes = _extract_test_nodes(test_py)
            if 4 <= len(nodes) <= 8:
                return test_py, nodes, repairs
            repairs += 1
            messages.append({"role": "assistant", "content": raw})
            messages.append(
                {
                    "role": "user",
                    "content": (
                        f"Parsed {len(nodes)} test_* functions; must be valid Python with 4 to 8 test_* functions. Repair."
                    ),
                }
            )
            if attempt >= 2:
                break
        return None, [], repairs

    def synthesize(
        self,
        dimension: VariationDimension,
        demo_mode: bool = True,
        peer_tasks: list[dict] | None = None,
    ) -> SynthesisResult:
        t0 = time.monotonic()
        bp = BLUEPRINTS[dimension]
        contract = bp.contract

        # Cartographer AST & main-branch upstream non-existence verification
        self.cartographer.get_dimension_profile(dimension)
        upstream = self.cartographer.check_upstream_non_existence(
            contract.target_modules, contract.proposed_symbols, ref="main"
        )
        synth_model = os.environ.get("MINIMAX_SYNTH_MODEL", "MiniMax-M3")

        feature_patch = bp.feature_patch
        test_feature_py = bp.test_feature_py
        fail_to_pass = list(bp.fail_to_pass)
        fallback_used = True
        repairs = 0
        note = "Verified deterministic contract synthesis"

        if not demo_mode:
            client = self._build_client()
            if client is not None:
                try:
                    patch_a, rep_a = self._synthesize_head_a(client, synth_model, contract)
                    tests_b, nodes_b, rep_b = self._synthesize_head_b(client, synth_model, contract)
                    repairs = rep_a + rep_b
                    if patch_a and tests_b and 4 <= len(nodes_b) <= 8:
                        # Quick nop/oracle check before accepting live synthesis
                        p2p_files, p2p_checksums, _ = self.verifier.filter_stable_p2p_3x(runs=1)
                        nop_r = self.verifier.evaluate_patch_in_worktree(
                            None, tests_b, nodes_b, p2p_files, p2p_checksums, run_p2p=False
                        )
                        ora_r = self.verifier.evaluate_patch_in_worktree(
                            patch_a, tests_b, nodes_b, p2p_files, p2p_checksums, run_p2p=True
                        )
                        if nop_r.reward == 0.0 and ora_r.reward == 1.0:
                            feature_patch = patch_a
                            test_feature_py = tests_b
                            fail_to_pass = nodes_b
                            fallback_used = False
                            note = "Live Blind Dual-Head MiniMax-M3 synthesis verified"
                        else:
                            note = (
                                f"Live dual-head convergence fell back to verified blueprint "
                                f"(nop={nop_r.reward}, oracle={ora_r.reward})"
                            )
                    else:
                        note = "Live dual-head repair budget exceeded; using verified blueprint"
                except Exception as exc:
                    note = f"MiniMax synthesis fallback ({type(exc).__name__}: {exc})"

        novelty = self.cartographer.pairwise_novelty(
            feature_patch,
            contract.target_modules,
            dimension,
            peer_tasks or [],
        )
        latency_ms = int((time.monotonic() - t0) * 1000)
        return SynthesisResult(
            contract=contract,
            blueprint=bp,
            feature_patch=feature_patch,
            test_feature_py=test_feature_py,
            fail_to_pass=fail_to_pass,
            upstream_check=upstream,
            novelty_score=novelty,
            model_used=synth_model,
            fallback_used=fallback_used,
            latency_ms=latency_ms,
            repair_attempts=repairs,
            note=note,
        )

    def run_candidate_eval(
        self,
        task_detail: TaskPackageDetail,
        candidate_model: str = "MiniMax-M3.1-Flash",
        demo_mode: bool = True,
        seed_record: dict | None = None,
        p2p_files: list[str] | None = None,
        p2p_checksums: dict[str, str] | None = None,
        reasoning_effort: str | None = None,
        usage_out: dict | None = None,
    ) -> EvalRunResponse:
        """Evaluate a candidate coding model against a Harbor task (10s timeout + honest fallback).

        `usage_out`, if given, is filled with the reasoning effort, token usage and estimated
        cost of the live call (left with only the effort when no live call was made).
        """
        t0 = time.monotonic()
        effort = _eval_reasoning_effort(reasoning_effort)
        if usage_out is not None:
            usage_out["reasoningEffort"] = effort

        def _fallback_response(
            patch_diff: str | None = None, reason: str | None = None
        ) -> EvalRunResponse:
            """Replay a RECORDED real MiniMax eval from the seed; never invent a score."""
            rec = seed_record or {}
            if not (
                rec.get("candidatePatch")
                and rec.get("evalFallbackUsed") is False
                and rec.get("minimaxReward") is not None
            ):
                raise NoRecordedEvalError(
                    f"No recorded MiniMax eval for {task_detail.taskId}"
                    + (f" (live call: {reason})" if reason else "")
                    + "; set MINIMAX_API_KEY and run `python -m backend.cli validate --eval "
                    "--export-seed seed/demo-data.json` to record one."
                )
            f2p_total = task_detail.validation.f2pTotal
            reward = float(rec["minimaxReward"])
            f2p_passed = rec.get("evalF2pPassed")
            if not isinstance(f2p_passed, int):
                f2p_passed = min(f2p_total, max(0, round(reward * f2p_total)))
            return EvalRunResponse(
                taskId=task_detail.taskId,
                reward=reward,
                f2pPassed=f2p_passed,
                f2pTotal=f2p_total,
                p2pPassed=task_detail.validation.p2pPassed if reward > 0 else 0,
                p2pTotal=task_detail.validation.p2pTotal,
                patchDiff=rec["candidatePatch"],
                latencyMs=max(1, int((time.monotonic() - t0) * 1000)),
                modelUsed=rec.get("evalModel") or candidate_model,
                fallbackUsed=True,
            )

        if demo_mode:
            return _fallback_response()

        client = self._build_client()
        if client is None:
            return _fallback_response(reason="MINIMAX_API_KEY not set")

        try:
            excerpts = self._read_module_excerpts(
                task_detail.targetModules,
                max_chars=_eval_context_chars(),
                hint_text=task_detail.instructionMd,
            )
            resp = client.chat.completions.create(
                model=candidate_model,
                messages=[
                    {
                        "role": "system",
                        "content": (
                            "You are solving a feature benchmark on pallets/click 8.5.1 "
                            f"(commit {task_detail.baseCommit}). Do NOT attempt tool calls, shell commands, "
                            "or file reads—all required line-numbered source excerpts are already provided. "
                            "Output ONLY a valid unified `git diff` implementing the specification. "
                            "Do not edit test files.\n\n" + _DIFF_FORMAT_RULES
                        ),
                    },
                    {
                        "role": "user",
                        "content": (
                            f"{task_detail.instructionMd}\n\n"
                            f"Line-numbered target module sources:\n{excerpts}\n\n"
                            "Return ONLY the unified `git diff` inside a ```diff fenced block, "
                            "following the patch format rules."
                        ),
                    },
                ],
                temperature=0.1,
                max_tokens=_eval_max_tokens(effort),
                reasoning_effort=effort,
            )
            finish = getattr(resp.choices[0], "finish_reason", None)
            if usage_out is not None:
                usage = getattr(resp, "usage", None)
                prompt_toks = int(getattr(usage, "prompt_tokens", 0) or 0)
                completion_toks = int(getattr(usage, "completion_tokens", 0) or 0)
                details = getattr(usage, "completion_tokens_details", None)
                usage_out.update(
                    finishReason=finish,
                    maxTokens=_eval_max_tokens(effort),
                    promptTokens=prompt_toks,
                    completionTokens=completion_toks,
                    reasoningTokens=int(getattr(details, "reasoning_tokens", 0) or 0),
                    apiLatencyMs=max(1, int((time.monotonic() - t0) * 1000)),
                    costUsd=estimate_cost_usd(prompt_toks, completion_toks),
                )
            raw = resp.choices[0].message.content or ""
            cand_patch = _strip_code_fence(raw, "diff")
            if "diff --git" not in cand_patch and not (
                "--- " in cand_patch and "+++ " in cand_patch
            ):
                return _fallback_response(reason=f"no diff in reply (finish_reason={finish})")

            if p2p_files is None or p2p_checksums is None:
                if (self.verifier.repo_path / ".git").exists():
                    p2p_files, p2p_checksums, _ = self.verifier.filter_stable_p2p_3x(runs=1)
                else:
                    return _fallback_response(cand_patch)

            res = self.verifier.evaluate_patch_in_worktree(
                feature_patch=cand_patch,
                test_feature_py=task_detail.testFeaturePy,
                fail_to_pass_nodes=task_detail.failToPass,
                p2p_files=p2p_files,
                p2p_checksums=p2p_checksums,
                run_p2p=True,
                fuzzy_apply=True,
            )
            if usage_out is not None:
                outcome, apply_error = _classify_eval_outcome(res)
                usage_out.update(outcome=outcome, applyError=apply_error)
            return EvalRunResponse(
                taskId=task_detail.taskId,
                reward=res.reward,
                f2pPassed=res.f2p_passed,
                f2pTotal=res.f2p_total,
                p2pPassed=res.p2p_passed if res.p2p_ok else 0,
                p2pTotal=res.p2p_total or task_detail.validation.p2pTotal,
                patchDiff=cand_patch,
                latencyMs=max(1, int((time.monotonic() - t0) * 1000)),
                modelUsed=candidate_model,
                fallbackUsed=False,
            )
        except NoRecordedEvalError:
            raise
        except Exception as exc:  # timeout, HTTP error, bad reply: replay a recorded run or refuse
            return _fallback_response(reason=type(exc).__name__)
