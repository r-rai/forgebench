"""H7 shared OpenAI-compatible ProviderRegistry for MiniMax, Gemini ($10 cap), and Groq ($0 free tier)."""

from __future__ import annotations

import copy
import os
import pathlib
import re
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Mapping

from backend.factory.governance.modes import AUTHOR_ROLES as _MODES_AUTHOR_ROLES
from backend.factory.governance.modes import DEFAULT_CALIBRATION_PATH, load_modes, validate_modes

AUTHOR_ROLES: frozenset[str] = _MODES_AUTHOR_ROLES

GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai/"
GROQ_BASE_URL = "https://api.groq.com/openai/v1"
DEFAULT_MINIMAX_BASE_URL = "https://api.minimax.io/v1"
DEFAULT_GROQ_MODEL_ID = "openai/gpt-oss-120b"


@dataclass
class ProviderHop:
    provider: str
    model: str
    status: str  # ok | provider_skip | provider_cap | provider_error | provider_misconfigured
    reason: str = ""


@dataclass
class ProviderCallResult:
    ok: bool
    provider: str
    model: str
    content: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    reasoning_tokens: int = 0
    cached_tokens: int = 0
    cost_usd: float = 0.0
    latency_ms: int = 0
    reasoning_effort: str | None = None
    hops: list[ProviderHop] = field(default_factory=list)
    error: str | None = None


def extract_cached_tokens(usage: Any) -> int:
    """Extract cached input token count from `usage.prompt_tokens_details.cached_tokens`."""
    if usage is None:
        return 0
    details = (
        usage.get("prompt_tokens_details")
        if isinstance(usage, Mapping)
        else getattr(usage, "prompt_tokens_details", None)
    )
    if details is None:
        raw_top = (
            usage.get("cache_read_input_tokens")
            if isinstance(usage, Mapping)
            else getattr(usage, "cache_read_input_tokens", None)
        )
        return max(0, int(raw_top or 0))
    raw = (
        details.get("cached_tokens")
        if isinstance(details, Mapping)
        else getattr(details, "cached_tokens", None)
    )
    return max(0, int(raw or 0))


def estimate_tokens(text: str) -> int:
    """Fast deterministic token approximation (~4 chars per token)."""
    if not text:
        return 0
    return max(1, (len(text) + 3) // 4)


def _trim_patch_context(text: str) -> str:
    """Trim unchanged context lines inside unified diffs while keeping +/- and headers."""
    out: list[str] = []
    in_diff = False
    for line in text.splitlines():
        if line.startswith("diff --git "):
            in_diff = True
            out.append(line)
            continue
        if in_diff and line.startswith(" ") and not line.startswith(("+++ ", "--- ")):
            continue
        out.append(line)
    return "\n".join(out)


def _trim_test_docstrings(text: str) -> str:
    """Strip triple-quoted docstrings in test snippets."""
    return re.sub(r'^[ \t]*(?:"""|\'\'\').*?(?:"""|\'\'\')[ \t]*\n?', "", text, flags=re.DOTALL | re.MULTILINE)


def trim_groq_messages(
    messages: list[dict[str, str]],
    max_input_tokens: int = 7000,
) -> tuple[list[dict[str, str]], bool]:
    """Trim patch context lines first, then test docstrings, to stay under Groq's 7000-token limit."""
    total_toks = sum(estimate_tokens(m.get("content", "")) for m in messages)
    if total_toks <= max_input_tokens:
        return messages, True

    trimmed = copy.deepcopy(messages)
    for m in trimmed:
        m["content"] = _trim_patch_context(m.get("content", ""))
    total_toks = sum(estimate_tokens(m.get("content", "")) for m in trimmed)
    if total_toks <= max_input_tokens:
        return trimmed, True

    for m in trimmed:
        m["content"] = _trim_test_docstrings(m.get("content", ""))
    total_toks = sum(estimate_tokens(m.get("content", "")) for m in trimmed)
    return trimmed, total_toks <= max_input_tokens


class ProviderRegistry:
    """Shared OpenAI-compatible client, role router, budget reservation, and rate limiter."""

    def __init__(
        self,
        modes: dict[str, Any] | None = None,
        *,
        env: Mapping[str, str] | None = None,
        calibration: dict[str, Any] | None = None,
        clock: Callable[[], float] = time.monotonic,
        sleep_fn: Callable[[float], None] = time.sleep,
        client_factory: Callable[[str, str, str, float], Any] | None = None,
    ) -> None:
        self.modes = validate_modes(copy.deepcopy(modes)) if modes is not None else load_modes()
        self.env = os.environ if env is None else env
        self.calibration = calibration
        if self.calibration is None and DEFAULT_CALIBRATION_PATH.is_file():
            try:
                import json

                self.calibration = json.loads(DEFAULT_CALIBRATION_PATH.read_text(encoding="utf-8"))
            except Exception:
                self.calibration = None
        self._clock = clock
        self._sleep = sleep_fn
        self._client_factory = client_factory
        self._lock = threading.Lock()

        # Spent + currently reserved USD per provider and per MiniMax sub-cap bucket
        self._spent: dict[str, float] = {"minimax": 0.0, "gemini": 0.0, "groq": 0.0}
        self._reserved: dict[str, float] = {"minimax": 0.0, "gemini": 0.0, "groq": 0.0}
        self._minimax_bucket_spent: dict[str, float] = {}
        self._minimax_bucket_reserved: dict[str, float] = {}

        # Rate-limit tracking
        self._call_timestamps: dict[str, list[float]] = {"minimax": [], "gemini": [], "groq": []}
        self._groq_daily_calls: int = 0

    def _provider_budget(self, provider: str) -> dict[str, Any]:
        return (self.modes.get("budgets") or {}).get(provider) or {}

    def get_spend(self, provider: str) -> float:
        with self._lock:
            return round(self._spent.get(provider, 0.0), 6)

    def get_reserved_plus_spent(self, provider: str) -> float:
        with self._lock:
            return round(self._spent.get(provider, 0.0) + self._reserved.get(provider, 0.0), 6)

    def _check_provider_config(self, provider: str) -> tuple[bool, str | None, str]:
        """Return (configured, error_status_reason, model_id)."""
        if provider == "minimax" or provider == "minimax-flash":
            key = str(self.env.get("MINIMAX_API_KEY", "")).strip()
            if not key:
                return False, "provider_misconfigured: MINIMAX_API_KEY missing", ""
            model = (
                str(self.env.get("MINIMAX_MODEL", "MiniMax-M3.1-Flash")).strip() or "MiniMax-M3.1-Flash"
                if provider == "minimax-flash"
                else str(self.env.get("MINIMAX_SYNTH_MODEL", "MiniMax-M3")).strip() or "MiniMax-M3"
            )
            return True, None, model

        if provider == "gemini":
            key = str(self.env.get("GEMINI_API_KEY", "")).strip()
            model_id = str(self.env.get("GEMINI_MODEL_ID", "")).strip()
            budget = self._provider_budget("gemini")
            in_price = budget.get("inputPricePerMtok")
            out_price = budget.get("outputPricePerMtok")
            if not key or not model_id:
                return False, "provider_misconfigured: GEMINI_API_KEY or GEMINI_MODEL_ID missing", model_id
            if not isinstance(in_price, (int, float)) or not isinstance(out_price, (int, float)) or in_price <= 0 or out_price <= 0:
                return False, "provider_misconfigured: Gemini prices missing in modes.json", model_id
            return True, None, model_id

        if provider == "groq":
            key = str(self.env.get("GROQ_API_KEY", "")).strip()
            model_id = str(self.env.get("GROQ_MODEL_ID", "")).strip() or DEFAULT_GROQ_MODEL_ID
            if not key:
                return False, "provider_misconfigured: GROQ_API_KEY missing", model_id
            return True, None, model_id

        return False, f"provider_misconfigured: unknown provider {provider!r}", ""

    def _is_gemini_calibrated(self, task_type: str) -> bool:
        judge_modes = (self.modes.get("judgeModes") or {}).get(task_type) or {}
        if judge_modes.get("gemini") == "enforce":
            return True
        if not self.calibration:
            return False
        targets = self.modes.get("calibrationTargets") or {}
        min_recall = float(targets.get("minRecall", 0.75))
        min_clean = float(targets.get("minCleanAcceptRate", 0.75))
        by_prov = self.calibration.get("providers") or self.calibration.get("byProvider") or {}
        gem = by_prov.get("gemini") or {}
        by_type = gem.get("byType") or gem.get("byTaskType") or gem.get("taskTypes") or {}
        entry = (
            gem.get(task_type)
            if isinstance(gem.get(task_type), dict)
            else (by_type.get(task_type) or (gem if task_type == "feature" else None))
        )
        if not isinstance(entry, dict):
            return False
        rec = entry.get("recall")
        clean = entry.get("cleanAcceptRate")
        return isinstance(rec, (int, float)) and isinstance(clean, (int, float)) and rec >= min_recall and clean >= min_clean

    def is_provider_calibrated(self, provider: str, task_type: str) -> bool:
        if provider == "minimax":
            # MiniMax is always permitted as primary fallback, and its P9 mode is tracked separately.
            judge_modes = (self.modes.get("judgeModes") or {}).get(task_type) or {}
            return judge_modes.get("minimax") == "enforce"
        if provider == "gemini":
            return self._is_gemini_calibrated(task_type)
        if provider == "groq":
            judge_modes = (self.modes.get("judgeModes") or {}).get(task_type) or {}
            if judge_modes.get("groq") == "enforce":
                return True
            if not self.calibration:
                return False
            by_prov = self.calibration.get("providers") or self.calibration.get("byProvider") or {}
            g = by_prov.get("groq") or {}
            by_type = g.get("byType") or g.get("byTaskType") or g.get("taskTypes") or {}
            entry = (
                g.get(task_type)
                if isinstance(g.get(task_type), dict)
                else (by_type.get(task_type) or (g if task_type == "feature" else None))
            )
            if not isinstance(entry, dict):
                return False
            targets = self.modes.get("calibrationTargets") or {}
            return (
                float(entry.get("recall") or 0.0) >= float(targets.get("minRecall", 0.75))
                and float(entry.get("cleanAcceptRate") or 0.0) >= float(targets.get("minCleanAcceptRate", 0.75))
            )
        return False

    def primary_judge_provider(self, task_type: str = "feature") -> str:
        """Select Gemini once calibrated for task_type (and configured), else MiniMax."""
        if self._is_gemini_calibrated(task_type):
            ok, _, _ = self._check_provider_config("gemini")
            if ok:
                return "gemini"
        return "minimax"

    def resolve_role_chain(self, role: str, *, task_type: str = "feature") -> list[str]:
        """Resolve ordered provider chain for role, enforcing H7 author locks."""
        role_providers = self.modes.get("roleProviders") or {}
        if role in AUTHOR_ROLES:
            configured = role_providers.get(role)
            if configured not in (None, "minimax"):
                raise ValueError(f"Author role {role!r} is locked to minimax, got {configured!r}")
            return ["minimax"]

        if role == "router":
            cfg = role_providers.get("router") or {"primary": "gemini", "fallback": ["minimax"]}
            return [cfg["primary"], *cfg.get("fallback", [])]

        if role in ("solver", "ambiguity_solver"):
            cfg = role_providers.get("solver") or {"primary": "gemini", "fallback": ["minimax"]}
            return [cfg["primary"], *cfg.get("fallback", [])]

        if role == "judge":
            primary = self.primary_judge_provider(task_type)
            return ["gemini", "minimax"] if primary == "gemini" else ["minimax", "gemini"]

        if role == "panel":
            primary = self.primary_judge_provider(task_type)
            panel_cfg = role_providers.get("panel") or {}
            if primary == "gemini":
                base = list(panel_cfg.get("primaryGemini") or ["groq", "minimax"])
            else:
                base = list(panel_cfg.get("primaryMinimax") or ["groq", "gemini"])
            for fb in panel_cfg.get("fallback") or ["minimax-flash", "minimax"]:
                if fb not in base:
                    base.append(fb)
            return base

        if role == "eval":
            return ["minimax-flash"]

        return ["minimax"]

    def panel_slot_chains(self, task_type: str = "feature") -> tuple[list[str], list[str]]:
        """Return the two independent panel slot fallback chains per H7 / §9.6."""
        primary = self.primary_judge_provider(task_type)
        if primary == "gemini":
            # Slot 1 prefers Groq, Slot 2 prefers MiniMax-M3
            return (
                ["groq", "minimax-flash", "minimax"],
                ["minimax", "minimax-flash"],
            )
        # Primary is MiniMax -> Panel slots are Groq + Gemini
        return (
            ["groq", "gemini", "minimax-flash", "minimax"],
            ["gemini", "groq", "minimax-flash", "minimax"],
        )

    def estimate_provider_cost(
        self,
        provider: str,
        prompt_tokens: int,
        completion_tokens: int,
        model: str = "",
        cached_tokens: int = 0,
    ) -> float:
        base_prov = "minimax" if provider == "minimax-flash" else provider
        cached_in = max(0, min(int(cached_tokens or 0), int(prompt_tokens or 0)))
        uncached_in = max(0, int(prompt_tokens or 0) - cached_in)
        if base_prov == "groq":
            return 0.0
        if base_prov == "gemini":
            budget = self._provider_budget("gemini")
            in_p = float(budget.get("inputPricePerMtok") or 0.0)
            out_p = float(budget.get("outputPricePerMtok") or 0.0)
            cache_p = float(budget.get("cachedInputPricePerMtok") or 0.0)
            return round((uncached_in * in_p + cached_in * cache_p + completion_tokens * out_p) / 1_000_000, 6)

        # MiniMax
        model_l = model.lower()
        if "flash" in model_l or provider == "minimax-flash":
            in_p = float(self.env.get("MINIMAX_PRICE_INPUT_PER_MTOK", 0.15))
            out_p = float(self.env.get("MINIMAX_PRICE_OUTPUT_PER_MTOK", 0.60))
            cache_p = float(self.env.get("MINIMAX_PRICE_CACHED_INPUT_PER_MTOK", 0.0))
        elif "m4" in model_l:
            in_p = float(self.env.get("MINIMAX_SYNTH_PRICE_INPUT_PER_MTOK", 0.80))
            out_p = float(self.env.get("MINIMAX_SYNTH_PRICE_OUTPUT_PER_MTOK", 3.10))
            cache_p = float(self.env.get("MINIMAX_SYNTH_PRICE_CACHED_INPUT_PER_MTOK", 0.05))
        else:
            in_p = float(self.env.get("MINIMAX_SYNTH_PRICE_INPUT_PER_MTOK", 0.30))
            out_p = float(self.env.get("MINIMAX_SYNTH_PRICE_OUTPUT_PER_MTOK", 1.20))
            cache_p = float(self.env.get("MINIMAX_SYNTH_PRICE_CACHED_INPUT_PER_MTOK", 0.03))
        return round((uncached_in * in_p + cached_in * cache_p + completion_tokens * out_p) / 1_000_000, 6)

    def reserve_call(
        self,
        provider: str,
        estimated_cost_usd: float,
        *,
        sub_cap_bucket: str | None = None,
        allow_wait_rate_limit: bool = False,
    ) -> tuple[bool, str | None, str | None]:
        """Thread-safely check caps & rate limits and reserve estimated_cost_usd.

        Returns (ok, hop_status, reason).
        """
        base_prov = "minimax" if provider == "minimax-flash" else provider
        est = max(0.0, float(estimated_cost_usd))

        wait_seconds = 0.0
        with self._lock:
            now = self._clock()
            if base_prov == "gemini":
                cap = float(self._provider_budget("gemini").get("totalCapUsd", 10.0))
                used = self._spent["gemini"] + self._reserved["gemini"]
                if used + est > cap + 1e-9:
                    return False, "provider_cap", f"Gemini ${cap:.2f} cap reached (${used:.4f} used/reserved)"
                rpm = int(self._provider_budget("gemini").get("rpmLimit", 30))
                recent = [ts for ts in self._call_timestamps["gemini"] if now - ts < 60.0]
                self._call_timestamps["gemini"] = recent
                if len(recent) >= rpm:
                    if not allow_wait_rate_limit:
                        return False, "provider_skip", f"Gemini rpmLimit {rpm} reached"
                    wait_seconds = max(0.0, 60.0 - (now - recent[0]) + 0.05)

            elif base_prov == "groq":
                budget = self._provider_budget("groq")
                daily_limit = int(budget.get("dailyCallLimit", 25))
                if self._groq_daily_calls >= daily_limit:
                    return False, "provider_cap", f"Groq dailyCallLimit {daily_limit} reached"
                recent = [ts for ts in self._call_timestamps["groq"] if now - ts < 60.0]
                self._call_timestamps["groq"] = recent
                if recent:
                    if not allow_wait_rate_limit:
                        return False, "provider_skip", "Groq 1/60s rate limit active"
                    wait_seconds = max(0.0, 60.0 - (now - recent[0]) + 0.05)

            elif base_prov == "minimax":
                mm_budget = self._provider_budget("minimax")
                total_cap = float(mm_budget.get("totalCapUsd", 12.0))
                used_total = self._spent["minimax"] + self._reserved["minimax"]
                if used_total + est > total_cap + 1e-9:
                    return False, "provider_cap", f"MiniMax ${total_cap:.2f} cap reached"
                if sub_cap_bucket:
                    sub_caps = mm_budget.get("subCaps") or {}
                    if sub_cap_bucket in sub_caps:
                        bucket_cap = float(sub_caps[sub_cap_bucket])
                        bucket_used = self._minimax_bucket_spent.get(sub_cap_bucket, 0.0) + self._minimax_bucket_reserved.get(sub_cap_bucket, 0.0)
                        if bucket_used + est > bucket_cap + 1e-9:
                            return False, "provider_cap", f"MiniMax sub-cap {sub_cap_bucket!r} (${bucket_cap:.2f}) reached"

            # Commit reservation before releasing lock
            self._reserved[base_prov] = round(self._reserved[base_prov] + est, 6)
            if base_prov == "minimax" and sub_cap_bucket:
                self._minimax_bucket_reserved[sub_cap_bucket] = round(
                    self._minimax_bucket_reserved.get(sub_cap_bucket, 0.0) + est, 6
                )
            if base_prov == "groq":
                self._groq_daily_calls += 1
            self._call_timestamps[base_prov].append(now + wait_seconds)

        if wait_seconds > 0:
            self._sleep(wait_seconds)
        return True, None, None

    def reconcile_call(
        self,
        provider: str,
        reserved_cost_usd: float,
        actual_cost_usd: float,
        *,
        sub_cap_bucket: str | None = None,
        count_groq_call: bool = True,
    ) -> None:
        base_prov = "minimax" if provider == "minimax-flash" else provider
        res = max(0.0, float(reserved_cost_usd))
        act = max(0.0, float(actual_cost_usd))
        with self._lock:
            self._reserved[base_prov] = max(0.0, round(self._reserved[base_prov] - res, 6))
            self._spent[base_prov] = round(self._spent[base_prov] + act, 6)
            if base_prov == "minimax" and sub_cap_bucket:
                self._minimax_bucket_reserved[sub_cap_bucket] = max(
                    0.0, round(self._minimax_bucket_reserved.get(sub_cap_bucket, 0.0) - res, 6)
                )
                self._minimax_bucket_spent[sub_cap_bucket] = round(
                    self._minimax_bucket_spent.get(sub_cap_bucket, 0.0) + act, 6
                )
            if base_prov == "groq" and not count_groq_call:
                self._groq_daily_calls = max(0, self._groq_daily_calls - 1)

    def _build_client(self, provider: str, timeout_sec: float) -> Any:
        base_prov = "minimax" if provider == "minimax-flash" else provider
        if base_prov == "gemini":
            key = str(self.env.get("GEMINI_API_KEY", "")).strip()
            base_url = GEMINI_BASE_URL
        elif base_prov == "groq":
            key = str(self.env.get("GROQ_API_KEY", "")).strip()
            base_url = GROQ_BASE_URL
        else:
            key = str(self.env.get("MINIMAX_API_KEY", "")).strip()
            base_url = str(self.env.get("MINIMAX_BASE_URL", DEFAULT_MINIMAX_BASE_URL)).strip()

        if self._client_factory is not None:
            return self._client_factory(base_prov, key, base_url, timeout_sec)

        from openai import OpenAI  # noqa: PLC0415

        return OpenAI(api_key=key, base_url=base_url, timeout=timeout_sec, max_retries=0)

    def _reasoning_effort_for(self, provider: str, role: str) -> str | None:
        base_prov = "minimax" if provider == "minimax-flash" else provider
        if base_prov == "gemini":
            thinking = (self._provider_budget("gemini").get("thinking") or {})
            if role in ("router",):
                return str(thinking.get("router", "low"))
            if role in ("judge", "panel"):
                return str(thinking.get("judge", "medium"))
            if role in ("solver", "ambiguity_solver"):
                return str(thinking.get("solver", "medium"))
            return "medium"
        if base_prov == "groq":
            return str(self._provider_budget("groq").get("reasoningEffort", "low"))
        if role in ("eval",):
            return "low"
        return "medium"

    def call_role(
        self,
        role: str,
        messages: list[dict[str, str]],
        *,
        task_type: str = "feature",
        sub_cap_bucket: str | None = None,
        temperature: float = 0.0,
        max_tokens: int = 4096,
        json_mode: bool = False,
        estimated_cost_usd: float = 0.02,
        timeout_sec: float | None = None,
        allow_wait_rate_limit: bool = False,
        override_chain: list[str] | None = None,
    ) -> ProviderCallResult:
        """Execute a role completion across its H7 fallback chain with budget & rate enforcement."""
        chain = override_chain if override_chain is not None else self.resolve_role_chain(role, task_type=task_type)
        if role in AUTHOR_ROLES and any(p not in ("minimax", "minimax-flash") for p in chain):
            raise ValueError(f"Author role {role!r} cannot use non-minimax providers: {chain}")

        hops: list[ProviderHop] = []
        for prov in chain:
            configured, cfg_err, model_id = self._check_provider_config(prov)
            if not configured:
                hops.append(ProviderHop(provider=prov, model=model_id, status="provider_misconfigured", reason=cfg_err or ""))
                continue

            call_messages = messages
            base_prov = "minimax" if prov == "minimax-flash" else prov
            if base_prov == "groq":
                max_in = int(self._provider_budget("groq").get("maxInputTokens", 7000))
                call_messages, fits = trim_groq_messages(messages, max_input_tokens=max_in)
                if not fits:
                    hops.append(
                        ProviderHop(
                            provider=prov,
                            model=model_id,
                            status="provider_skip",
                            reason=f"Input exceeds Groq {max_in}-token limit after trimming",
                        )
                    )
                    continue

            res_est = 0.0 if base_prov == "groq" else estimated_cost_usd
            ok_res, hop_status, hop_reason = self.reserve_call(
                prov,
                res_est,
                sub_cap_bucket=sub_cap_bucket,
                allow_wait_rate_limit=allow_wait_rate_limit,
            )
            if not ok_res:
                hops.append(
                    ProviderHop(
                        provider=prov,
                        model=model_id,
                        status=hop_status or "provider_cap",
                        reason=hop_reason or "",
                    )
                )
                continue

            effort = self._reasoning_effort_for(prov, role)
            eff_timeout = timeout_sec
            if eff_timeout is None:
                if base_prov == "groq":
                    eff_timeout = float(self._provider_budget("groq").get("timeoutSeconds", 60))
                else:
                    eff_timeout = 120.0

            t0 = self._clock()
            max_attempts = 2 if base_prov == "groq" else 1
            last_exc: Exception | None = None
            resp = None
            for attempt in range(max_attempts):
                try:
                    client = self._build_client(prov, eff_timeout)
                    kwargs: dict[str, Any] = {
                        "model": model_id,
                        "messages": call_messages,
                        "temperature": temperature,
                        "max_tokens": max_tokens,
                    }
                    if effort:
                        kwargs["reasoning_effort"] = effort
                    if json_mode:
                        kwargs["response_format"] = {"type": "json_object"}
                    resp = client.chat.completions.create(**kwargs)
                    last_exc = None
                    break
                except Exception as exc:
                    last_exc = exc
                    msg = str(exc).lower()
                    if base_prov == "groq" and attempt == 0 and ("429" in msg or "rate" in msg):
                        if allow_wait_rate_limit:
                            self._sleep(1.0)
                        continue
                    break

            if last_exc is not None or resp is None:
                self.reconcile_call(
                    prov,
                    res_est,
                    0.0,
                    sub_cap_bucket=sub_cap_bucket,
                    count_groq_call=(base_prov == "groq"),
                )
                err_name = type(last_exc).__name__ if last_exc else "EmptyResponse"
                hops.append(
                    ProviderHop(
                        provider=prov,
                        model=model_id,
                        status="provider_error",
                        reason=f"{err_name}: {str(last_exc)[:200]}" if last_exc else "Empty response",
                    )
                )
                continue

            usage = getattr(resp, "usage", None)
            p_toks = int(getattr(usage, "prompt_tokens", 0) or 0)
            c_toks = int(getattr(usage, "completion_tokens", 0) or 0)
            cached_toks = extract_cached_tokens(usage)
            details = getattr(usage, "completion_tokens_details", None)
            r_toks = int(getattr(details, "reasoning_tokens", 0) or 0)
            actual_cost = self.estimate_provider_cost(
                prov, p_toks, c_toks, model=model_id, cached_tokens=cached_toks
            )
            self.reconcile_call(prov, res_est, actual_cost, sub_cap_bucket=sub_cap_bucket)

            content = (resp.choices[0].message.content or "") if getattr(resp, "choices", None) else ""
            latency_ms = max(1, int((self._clock() - t0) * 1000))
            hops.append(ProviderHop(provider=prov, model=model_id, status="ok", reason=""))
            return ProviderCallResult(
                ok=True,
                provider=base_prov,
                model=model_id,
                content=content,
                prompt_tokens=p_toks,
                completion_tokens=c_toks,
                reasoning_tokens=r_toks,
                cached_tokens=cached_toks,
                cost_usd=actual_cost,
                latency_ms=latency_ms,
                reasoning_effort=effort,
                hops=hops,
            )

        return ProviderCallResult(
            ok=False,
            provider="",
            model="",
            content="",
            hops=hops,
            error="; ".join(f"{h.provider}:{h.status}({h.reason})" for h in hops) or "No provider available",
        )
