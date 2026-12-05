"""W9 / H6 / H7 ambiguity gate: runs k independent blind Head A samples, excluding format failures."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable

from backend.factory.blueprints import FeatureContract
from backend.factory.orchestrator import run_parallel_slots
from backend.factory.tasktypes import get_task_type_spec


@dataclass
class AmbiguityResult:
    k: int
    valid: int
    passed: int
    refined: bool
    passed_gate: bool
    sample_results: list[dict[str, Any]] = field(default_factory=list)

    def to_summary(self) -> dict[str, Any]:
        errors = [str(r.get("error"))[:140] for r in self.sample_results if r.get("error")][:3]
        failing = sorted(
            {
                str(t)
                for r in self.sample_results
                for t in (r.get("failingTests") or [])
                if str(t).strip()
            }
        )[:6]
        out: dict[str, Any] = {
            "k": self.k,
            "valid": self.valid,
            "passed": self.passed,
            "refined": self.refined,
            "passedGate": self.passed_gate,
        }
        if failing:
            out["failingTests"] = failing
        if errors:
            out["errors"] = errors
        return out


def run_ambiguity_gate(
    sample_fn: Callable[[int, float, FeatureContract], dict[str, Any]],
    contract: FeatureContract,
    *,
    k: int | None = None,
    min_pass: int | None = None,
    temperatures: tuple[float, ...] | None = None,
    max_concurrency: int = 3,
    refine_fn: Callable[[FeatureContract, list[str]], FeatureContract | None] | None = None,
) -> AmbiguityResult:
    """Run k blind solver samples in slot-ordered parallel, resampling format failures once.

    `sample_fn(slot_idx, temperature, contract)` returns a dict:
      {"formatError": bool, "p2pOk": bool, "f2pAllPassed": bool, "failingTests": list[str], ...}
    Format failures are resampled once; if still a format failure, they are excluded from `valid`.
    Only samples where edits applied and P2P passed count toward `valid`.
    """
    spec = get_task_type_spec(contract.task_type)
    default_k, default_min = spec.blind_solver_config(contract.instruction_style)
    eff_k = k if k is not None else default_k
    eff_min = min_pass if min_pass is not None else default_min
    default_temps = (0.2, 0.5, 0.8) if eff_k >= 3 else (0.2, 0.7)
    eff_temps = list((temperatures or default_temps)[:eff_k])
    while len(eff_temps) < eff_k:
        eff_temps.append(eff_temps[-1])

    def _run_pass(cur_contract: FeatureContract) -> tuple[int, int, list[dict[str, Any]], list[str]]:
        def _exec_slot(slot_idx: int, temp: float) -> dict[str, Any]:
            res = sample_fn(slot_idx, temp, cur_contract)
            if res.get("formatError") and not res.get("formatRepairUsed"):
                res = sample_fn(slot_idx, temp, cur_contract)
            return res

        slots = run_parallel_slots(eff_temps, _exec_slot, max_concurrency=max_concurrency)
        valid_cnt = 0
        passed_cnt = 0
        failing_names: list[str] = []
        records: list[dict[str, Any]] = []
        for s in slots:
            r = s["result"]
            records.append({"slotIndex": s["slotIndex"], "seq": s["seq"], **r})
            if r.get("formatError"):
                continue  # excluded from ambiguity denominator per W9
            if not r.get("applied", True) or not r.get("p2pOk", False):
                valid_cnt += 1
                failing_names.extend(r.get("failingTests") or [])
                continue
            valid_cnt += 1
            if r.get("f2pAllPassed"):
                passed_cnt += 1
            else:
                failing_names.extend(r.get("failingTests") or [])
        return valid_cnt, passed_cnt, records, sorted(set(failing_names))

    valid, passed, records, failing = _run_pass(contract)
    passed_gate = valid >= eff_min and passed >= eff_min
    refined = False

    # W9 refine once if exactly 1 passed (when min>=2) or 0 of >=2 valid samples passed
    should_refine = (not passed_gate) and refine_fn is not None and (passed == 1 or (valid >= 2 and passed == 0))
    if should_refine and refine_fn is not None:
        new_contract = refine_fn(contract, failing)
        if new_contract is not None:
            refined = True
            valid, passed, records, _ = _run_pass(new_contract)
            passed_gate = valid >= eff_min and passed >= eff_min

    return AmbiguityResult(
        k=eff_k,
        valid=valid,
        passed=passed,
        refined=refined,
        passed_gate=passed_gate,
        sample_results=records,
    )
