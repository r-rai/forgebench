"""G9 enforcement modes, G5 limits, and H7 provider budgets/locks."""

from __future__ import annotations

import copy
import hashlib
import json
import pathlib
from typing import Any

ROOT_DIR = pathlib.Path(__file__).resolve().parents[3]
DEFAULT_MODES_PATH = pathlib.Path(__file__).resolve().parent / "modes.json"
DEFAULT_CALIBRATION_PATH = ROOT_DIR / "seed" / "evidence" / "judge-calibration.json"

VALID_MODES: frozenset[str] = frozenset({"enforce", "advisory", "log_only"})
ALWAYS_ENFORCE_RULES: frozenset[str] = frozenset({"P1"})
ALWAYS_ENFORCE_GUARDS: frozenset[str] = frozenset({"G2", "G4_secrets", "G4_pii"})
AUTHOR_ROLES: frozenset[str] = frozenset({"head0", "headA_ref", "headB", "headR", "bugsmith"})
EXPECTED_RULES: tuple[str, ...] = tuple(f"P{i}" for i in range(1, 16))
TASK_TYPES: tuple[str, ...] = ("feature", "bugfix", "refactor")
JUDGE_PROVIDERS: tuple[str, ...] = ("minimax", "gemini", "groq")


def modes_sha256(cfg: dict[str, Any]) -> str:
    """Return deterministic SHA-256 hex digest of a modes configuration."""
    canonical = json.dumps(cfg, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _validate_author_provider(value: Any, role: str) -> None:
    if isinstance(value, str):
        if value != "minimax":
            raise ValueError(f"Author role {role!r} is locked to 'minimax', got {value!r}.")
        return
    if isinstance(value, dict):
        primary = value.get("primary")
        fallback = value.get("fallback") or []
        if primary != "minimax" or fallback:
            raise ValueError(
                f"Author role {role!r} is locked to 'minimax' with no fallback, got {value!r}."
            )
        return
    raise ValueError(f"Author role {role!r} must be 'minimax', got {value!r}.")


def validate_modes(cfg: dict[str, Any]) -> dict[str, Any]:
    """Validate G9 enforcement modes, G5 limits, and H7 budget/role locks.

    Raises ValueError if any always-enforce rule/guard is weakened or any author role is reassigned.
    """
    if not isinstance(cfg, dict):
        raise ValueError("modes config must be a JSON object")

    rules = cfg.get("rules")
    if not isinstance(rules, dict):
        raise ValueError("modes config must contain a 'rules' dict")

    for rule in EXPECTED_RULES:
        mode = rules.get(rule)
        if mode not in VALID_MODES:
            raise ValueError(f"Rule {rule!r} has invalid mode {mode!r}; expected one of {sorted(VALID_MODES)}")

    for rule in ALWAYS_ENFORCE_RULES:
        if rules.get(rule) != "enforce":
            raise ValueError(f"Rule {rule!r} is non-configurable and must always be 'enforce'")

    guards = cfg.get("guards")
    if not isinstance(guards, dict):
        raise ValueError("modes config must contain a 'guards' dict")

    for g_name, g_mode in guards.items():
        if g_mode not in VALID_MODES:
            raise ValueError(f"Guard {g_name!r} has invalid mode {g_mode!r}")

    for g_name in ALWAYS_ENFORCE_GUARDS:
        if guards.get(g_name) != "enforce":
            raise ValueError(f"Guard {g_name!r} is non-configurable and must always be 'enforce'")

    # Reject legacy/aggregate G4 override if someone tries to weaken G4 directly.
    if "G4" in guards and guards["G4"] != "enforce":
        raise ValueError("Guard 'G4' secret/PII checks are non-configurable and must always be 'enforce'")

    judge_modes = cfg.get("judgeModes") or {}
    if not isinstance(judge_modes, dict):
        raise ValueError("'judgeModes' must be a dict")
    for ttype in TASK_TYPES:
        per_prov = judge_modes.get(ttype)
        if not isinstance(per_prov, dict):
            raise ValueError(f"judgeModes missing task type {ttype!r}")
        for prov, pmode in per_prov.items():
            if pmode not in VALID_MODES:
                raise ValueError(f"judgeModes[{ttype!r}][{prov!r}] has invalid mode {pmode!r}")

    limits = cfg.get("limits")
    if not isinstance(limits, dict):
        raise ValueError("modes config must contain 'limits'")
    for key in ("maxCalls", "maxRevisionRounds", "maxReroutes", "maxCostUsd", "maxWallClockMinutes", "maxConcurrency"):
        val = limits.get(key)
        if not isinstance(val, (int, float)) or val <= 0:
            raise ValueError(f"limits[{key!r}] must be > 0, got {val!r}")

    budgets = cfg.get("budgets")
    if not isinstance(budgets, dict):
        raise ValueError("modes config must contain 'budgets'")
    mm = budgets.get("minimax") or {}
    sub_caps = mm.get("subCaps") or {}
    total_mm = float(mm.get("totalCapUsd", 0.0))
    if total_mm <= 0 or abs(sum(float(v) for v in sub_caps.values()) - total_mm) > 1e-6:
        raise ValueError("MiniMax subCaps must sum to totalCapUsd")

    gem = budgets.get("gemini") or {}
    if float(gem.get("totalCapUsd", 0.0)) <= 0:
        raise ValueError("Gemini totalCapUsd must be > 0")

    groq = budgets.get("groq") or {}
    if float(groq.get("totalCapUsd", -1)) != 0.0:
        raise ValueError("Groq free tier totalCapUsd must be 0.0")

    role_providers = cfg.get("roleProviders")
    if not isinstance(role_providers, dict):
        raise ValueError("modes config must contain 'roleProviders'")
    for role in AUTHOR_ROLES:
        if role not in role_providers:
            raise ValueError(f"roleProviders missing author role {role!r}")
        _validate_author_provider(role_providers[role], role)

    return cfg


def _extract_provider_type_metrics(cal_data: dict[str, Any], task_type: str, provider: str) -> tuple[float, float] | None:
    """Look up (recall, cleanAcceptRate) for (task_type, provider) in judge-calibration.json."""
    by_provider = cal_data.get("providers") or cal_data.get("byProvider") or {}
    prov_entry = by_provider.get(provider)
    if isinstance(prov_entry, dict):
        if isinstance(prov_entry.get(task_type), dict):
            m = prov_entry[task_type]
            recall = m.get("recall")
            clean = m.get("cleanAcceptRate")
            if isinstance(recall, (int, float)) and isinstance(clean, (int, float)):
                return float(recall), float(clean)
        by_type = prov_entry.get("byType") or prov_entry.get("byTaskType") or prov_entry.get("taskTypes") or {}
        if task_type in by_type and isinstance(by_type[task_type], dict):
            m = by_type[task_type]
            recall = m.get("recall")
            clean = m.get("cleanAcceptRate")
            if isinstance(recall, (int, float)) and isinstance(clean, (int, float)):
                return float(recall), float(clean)
        if prov_entry.get("taskType") == task_type or task_type == "feature":
            recall = prov_entry.get("recall")
            clean = prov_entry.get("cleanAcceptRate")
            if isinstance(recall, (int, float)) and isinstance(clean, (int, float)):
                return float(recall), float(clean)

    # Also support byType -> provider nesting
    by_type_top = cal_data.get("byType") or cal_data.get("taskTypes") or {}
    if task_type in by_type_top and isinstance(by_type_top[task_type], dict):
        t_entry = by_type_top[task_type]
        prov_sub = (t_entry.get("providers") or t_entry.get("byProvider") or {}).get(provider)
        if isinstance(prov_sub, dict):
            recall = prov_sub.get("recall")
            clean = prov_sub.get("cleanAcceptRate")
            if isinstance(recall, (int, float)) and isinstance(clean, (int, float)):
                return float(recall), float(clean)
    return None


def resolve_p9_modes(
    cfg: dict[str, Any],
    calibration_data: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Compute P9 advisory/enforce modes strictly from calibration targets (never hand-flipped)."""
    updated = copy.deepcopy(cfg)
    targets = updated.get("calibrationTargets") or {}
    min_recall = float(targets.get("minRecall", 0.75))
    min_clean = float(targets.get("minCleanAcceptRate", 0.75))

    judge_modes: dict[str, dict[str, str]] = {}
    any_enforced = False
    for ttype in TASK_TYPES:
        judge_modes[ttype] = {}
        for prov in JUDGE_PROVIDERS:
            metrics = (
                _extract_provider_type_metrics(calibration_data, ttype, prov)
                if calibration_data
                else None
            )
            if metrics is not None and metrics[0] >= min_recall and metrics[1] >= min_clean:
                judge_modes[ttype][prov] = "enforce"
                any_enforced = True
            else:
                judge_modes[ttype][prov] = "advisory"

    updated["judgeModes"] = judge_modes
    updated["rules"]["P9"] = "enforce" if any_enforced else "advisory"
    return updated


def load_modes(
    path: str | pathlib.Path | None = None,
    *,
    calibration_path: str | pathlib.Path | None = None,
) -> dict[str, Any]:
    """Load, validate, and apply calibration-driven P9 resolution to modes.json."""
    target = pathlib.Path(path) if path is not None else DEFAULT_MODES_PATH
    cfg = json.loads(target.read_text(encoding="utf-8"))
    validate_modes(cfg)

    cal_path = pathlib.Path(calibration_path) if calibration_path is not None else DEFAULT_CALIBRATION_PATH
    cal_data: dict[str, Any] | None = None
    if cal_path.is_file():
        try:
            cal_data = json.loads(cal_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            cal_data = None

    resolved = resolve_p9_modes(cfg, cal_data)
    return validate_modes(resolved)
