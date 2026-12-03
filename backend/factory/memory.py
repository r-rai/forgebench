"""H5 repo-bound factory memory store (`seed/memory/<profile>.json`).

Bound strictly to the configured profile; no cross-repo read API exists.
Every lesson must reference verifiable v2 eventHash or v1 {runFile, entryIndex} evidence.
"""

from __future__ import annotations

import json
import pathlib
import uuid
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import Any, Literal

from backend.factory.cartographer import ROOT_DIR

DEFAULT_MEMORY_DIR = ROOT_DIR / "seed" / "memory"
DEFAULT_EVIDENCE_DIR = ROOT_DIR / "seed" / "evidence"

LessonKind = Literal[
    "rejected_proposal",
    "judge_critique",
    "gate_failure_pattern",
    "human_override",
    "misroute",
]
VALID_LESSON_KINDS: frozenset[str] = frozenset(
    {"rejected_proposal", "judge_critique", "gate_failure_pattern", "human_override", "misroute"}
)


@dataclass(frozen=True)
class MemoryLesson:
    lessonId: str
    kind: LessonKind
    module: str
    reason: str
    evidence: dict[str, Any]
    createdAt: str


def verify_evidence_reference(
    evidence: dict[str, Any],
    *,
    ledger: dict[str, Any] | None = None,
    evidence_dir: pathlib.Path | None = None,
) -> bool:
    """Verify that a memory lesson's evidence points to a real v2 event hash or v1 ledger entry."""
    if not isinstance(evidence, dict):
        return False

    # v2 ledger event hash
    if "eventHash" in evidence and "runId" in evidence:
        ev_hash = str(evidence.get("eventHash") or "")
        run_id = str(evidence.get("runId") or "")
        if not ev_hash or not run_id:
            return False
        if ledger is not None:
            if ledger.get("runId") == run_id and any(
                e.get("hash") == ev_hash for e in (ledger.get("events") or [])
            ):
                return True
        edir = evidence_dir or DEFAULT_EVIDENCE_DIR
        if edir.is_dir():
            for lf in sorted(edir.rglob("*.json")):
                try:
                    data = json.loads(lf.read_text(encoding="utf-8"))
                except Exception:
                    continue
                if isinstance(data, dict) and data.get("runId") == run_id:
                    if any(e.get("hash") == ev_hash for e in (data.get("events") or [])):
                        return True
        return False

    # v1 ledger {runFile, entryIndex}
    if "runFile" in evidence and "entryIndex" in evidence:
        run_file = str(evidence.get("runFile") or "")
        idx = evidence.get("entryIndex")
        if not isinstance(idx, int) or idx < 0:
            return False
        candidate = pathlib.Path(run_file)
        if not candidate.is_absolute():
            candidate = ROOT_DIR / run_file
        if not candidate.is_file():
            return False
        try:
            data = json.loads(candidate.read_text(encoding="utf-8"))
        except Exception:
            return False
        entries = data.get("entries") if isinstance(data, dict) else None
        return isinstance(entries, list) and 0 <= idx < len(entries)

    return False


class RepoMemoryStore:
    """Repo-bound H5 memory store isolated to a single configured RepoProfile."""

    def __init__(
        self,
        profile_name: str,
        *,
        store_dir: pathlib.Path | None = None,
        evidence_dir: pathlib.Path | None = None,
    ) -> None:
        safe_name = pathlib.PurePosixPath(profile_name).name
        if not safe_name or safe_name != profile_name or "/" in profile_name or "\\" in profile_name:
            raise ValueError(f"Invalid profile name for memory store: {profile_name!r}")
        self._profile = safe_name
        self._store_dir = store_dir or DEFAULT_MEMORY_DIR
        self._evidence_dir = evidence_dir or DEFAULT_EVIDENCE_DIR
        self._path = self._store_dir / f"{self._profile}.json"

    @property
    def profile(self) -> str:
        return self._profile

    @property
    def path(self) -> pathlib.Path:
        return self._path

    def load_lessons(self) -> list[dict[str, Any]]:
        if not self._path.is_file():
            return []
        raw = json.loads(self._path.read_text(encoding="utf-8"))
        if raw.get("profile") != self._profile:
            raise ValueError(
                f"Memory file {self._path} profile {raw.get('profile')!r} != configured {self._profile!r}"
            )
        return list(raw.get("lessons") or [])

    def add_lesson(
        self,
        *,
        kind: LessonKind,
        module: str,
        reason: str,
        evidence: dict[str, Any],
        ledger: dict[str, Any] | None = None,
        verify_evidence: bool = True,
    ) -> MemoryLesson:
        if kind not in VALID_LESSON_KINDS:
            raise ValueError(f"Unknown lesson kind {kind!r}; expected one of {sorted(VALID_LESSON_KINDS)}")
        if verify_evidence and not verify_evidence_reference(
            evidence, ledger=ledger, evidence_dir=self._evidence_dir
        ):
            raise ValueError(f"Memory lesson evidence {evidence!r} does not point to a verified ledger event.")

        lesson = MemoryLesson(
            lessonId=f"les-{uuid.uuid4().hex[:10]}",
            kind=kind,
            module=module,
            reason=reason,
            evidence=dict(evidence),
            createdAt=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        )
        lessons = self.load_lessons()
        lessons.append(asdict(lesson))
        self._store_dir.mkdir(parents=True, exist_ok=True)
        payload = {"schemaVersion": 1, "profile": self._profile, "lessons": lessons}
        self._path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        return lesson

    def query_lessons(
        self,
        *,
        modules: list[str] | None = None,
        limit: int = 10,
    ) -> list[dict[str, Any]]:
        """Return up to `limit` lessons for this repo only, prioritizing matching modules."""
        lessons = self.load_lessons()
        mod_set = set(modules or [])
        if mod_set:
            lessons.sort(
                key=lambda ls: (
                    0 if ls.get("module") in mod_set else 1,
                    str(ls.get("createdAt") or ""),
                )
            )
        return lessons[:limit]
