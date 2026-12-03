"""8.2 Task-type registry (`feature`, `bugfix`, `refactor`) and gate threshold source of truth."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

TaskTypeName = Literal["feature", "bugfix", "refactor"]
InstructionStyleName = Literal["technical", "business"]


@dataclass(frozen=True)
class TaskTypeSpec:
    name: TaskTypeName
    f2p_min: int
    f2p_max: int
    min_mutants_killed: int
    mutation_target: Literal["patch", "sibling", "helper_p2p"]
    blind_k_technical: int
    blind_min_pass_technical: int
    blind_k_business: int
    blind_min_pass_business: int
    blackbox_technical: bool
    blackbox_business: bool
    check_upstream_symbols: bool
    uses_base_patch: bool
    requires_fb_structure: bool

    def blind_solver_config(self, style: str = "technical") -> tuple[int, int]:
        if style == "business":
            return self.blind_k_business, self.blind_min_pass_business
        return self.blind_k_technical, self.blind_min_pass_technical

    def requires_blackbox_gate(self, style: str = "technical") -> bool:
        return self.blackbox_business if style == "business" else self.blackbox_technical


TASK_TYPE_SPECS: dict[TaskTypeName, TaskTypeSpec] = {
    "feature": TaskTypeSpec(
        name="feature",
        f2p_min=4,
        f2p_max=8,
        min_mutants_killed=3,
        mutation_target="patch",
        blind_k_technical=1,
        blind_min_pass_technical=1,
        blind_k_business=3,
        blind_min_pass_business=2,
        blackbox_technical=False,
        blackbox_business=True,
        check_upstream_symbols=True,
        uses_base_patch=False,
        requires_fb_structure=False,
    ),
    "bugfix": TaskTypeSpec(
        name="bugfix",
        f2p_min=2,
        f2p_max=6,
        min_mutants_killed=0,
        mutation_target="sibling",
        blind_k_technical=2,
        blind_min_pass_technical=1,
        blind_k_business=2,
        blind_min_pass_business=1,
        blackbox_technical=True,
        blackbox_business=True,
        check_upstream_symbols=False,
        uses_base_patch=True,
        requires_fb_structure=False,
    ),
    "refactor": TaskTypeSpec(
        name="refactor",
        f2p_min=3,
        f2p_max=8,
        min_mutants_killed=3,
        mutation_target="helper_p2p",
        blind_k_technical=2,
        blind_min_pass_technical=1,
        blind_k_business=3,
        blind_min_pass_business=2,
        blackbox_technical=True,
        blackbox_business=True,
        check_upstream_symbols=True,
        uses_base_patch=False,
        requires_fb_structure=True,
    ),
}


def get_task_type_spec(task_type: str | None = None) -> TaskTypeSpec:
    key = (task_type or "feature").strip().lower()
    if key not in TASK_TYPE_SPECS:
        raise ValueError(f"Unknown task_type {task_type!r}; expected one of {sorted(TASK_TYPE_SPECS)}")
    return TASK_TYPE_SPECS[key]  # type: ignore[index]
