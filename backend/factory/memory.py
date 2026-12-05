"""H5 repo-bound factory memory store (`seed/memory/<profile>.json`).

Bound strictly to the configured profile; no cross-repo read API exists.
Every lesson must reference verifiable v2 eventHash or v1 {runFile, entryIndex} evidence.
"""

from __future__ import annotations

import hashlib
import json
import math
import pathlib
import uuid
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import Any, Literal

from backend.factory.cartographer import ROOT_DIR
from backend.factory.retrieval import _tokenize

DEFAULT_MEMORY_DIR = ROOT_DIR / "seed" / "memory"
DEFAULT_EVIDENCE_DIR = ROOT_DIR / "seed" / "evidence"

LessonKind = Literal[
    "procedural_rule",
    "rejected_proposal",
    "judge_critique",
    "gate_failure_pattern",
    "human_override",
    "misroute",
]
VALID_LESSON_KINDS: frozenset[str] = frozenset(
    {
        "procedural_rule",
        "rejected_proposal",
        "judge_critique",
        "gate_failure_pattern",
        "human_override",
        "misroute",
    }
)
KIND_WEIGHTS: dict[str, float] = {
    "procedural_rule": 1.0,
    "judge_critique": 0.8,
    "gate_failure_pattern": 0.6,
    "rejected_proposal": 0.4,
}


@dataclass(frozen=True)
class MemoryLesson:
    lessonId: str
    kind: LessonKind
    module: str
    reason: str
    evidence: dict[str, Any] | list[dict[str, Any]]
    createdAt: str


def verify_evidence_reference(
    evidence: dict[str, Any] | list[dict[str, Any]],
    *,
    ledger: dict[str, Any] | None = None,
    evidence_dir: pathlib.Path | None = None,
) -> bool:
    """Verify that a memory lesson's evidence points to real v2 eventHash or v1 ledger entries."""
    if isinstance(evidence, list):
        return bool(evidence) and all(
            isinstance(item, dict)
            and verify_evidence_reference(item, ledger=ledger, evidence_dir=evidence_dir)
            for item in evidence
        )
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


def promote_procedural_rules(episodic_lessons: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Deterministically promote (module, gate) pairs seen in >=2 distinct runIds into procedural_rule lessons."""
    grouped: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for ls in episodic_lessons:
        if ls.get("kind") == "procedural_rule":
            continue
        module = str(ls.get("module") or "").strip()
        gate = str(ls.get("gate") or "").strip()
        ev = ls.get("evidence")
        if not module or not gate or not isinstance(ev, dict):
            continue
        run_id = str(ev.get("runId") or "").strip()
        ev_hash = str(ev.get("eventHash") or "").strip()
        if not run_id or not ev_hash:
            continue
        grouped.setdefault((module, gate), []).append(ls)

    rules: list[dict[str, Any]] = []
    for (module, gate), items in grouped.items():
        distinct_runs = {str(it["evidence"]["runId"]) for it in items}
        if len(distinct_runs) < 2:
            continue
        ev_pairs = sorted(
            {(str(it["evidence"]["runId"]), str(it["evidence"]["eventHash"])) for it in items}
        )
        evidence_list = [{"runId": rid, "eventHash": eh} for rid, eh in ev_pairs]
        created_at = max(str(it.get("createdAt") or "") for it in items)
        rule_id = "rule-" + hashlib.sha256(f"{module}{gate}".encode("utf-8")).hexdigest()[:10]
        support = len(distinct_runs)
        rules.append(
            {
                "lessonId": rule_id,
                "kind": "procedural_rule",
                "module": module,
                "gate": gate,
                "support": support,
                "reason": f"{module}: {gate} gate failed in {support} runs ({len(items)} items)",
                "evidence": evidence_list,
                "createdAt": created_at,
            }
        )

    rules.sort(key=lambda r: (-int(r.get("support") or 0), str(r.get("lessonId") or "")))
    return rules


def _lesson_run_ids(lesson: dict[str, Any]) -> list[str]:
    ev = lesson.get("evidence")
    if isinstance(ev, dict):
        rid = str(ev.get("runId") or "").strip()
        return [rid] if rid else []
    if isinstance(ev, list):
        rids = [str(item.get("runId") or "").strip() for item in ev if isinstance(item, dict)]
        return [r for r in rids if r]
    return []


def _pkg_dir(module: str) -> str:
    if not module or module == "*":
        return ""
    parent = pathlib.PurePosixPath(module).parent.as_posix()
    return "" if parent in ("", ".") else parent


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
        query_text: str = "",
        limit: int = 10,
    ) -> list[dict[str, Any]]:
        """Return up to `limit` lessons for this repo scored by moduleMatch, BM25, batch recency, and kind."""
        lessons = self.load_lessons()
        if not lessons or limit <= 0:
            return []

        mod_list = [str(m).strip() for m in (modules or []) if str(m).strip()]
        mod_set = set(mod_list)
        mod_pkgs = {d for d in (_pkg_dir(m) for m in mod_list) if d}

        # Deterministic batch-rank recency from ledger run timestamps (never wall-clock).
        batch_ts: dict[str, str] = {}
        for idx, ls in enumerate(lessons):
            ts = str(ls.get("createdAt") or "")
            rids = _lesson_run_ids(ls)
            if not rids:
                key = f"__lesson_{idx}_{ls.get('lessonId') or idx}"
                batch_ts[key] = ts
            else:
                for rid in rids:
                    if rid not in batch_ts or (ts and (not batch_ts[rid] or ts < batch_ts[rid])):
                        batch_ts[rid] = ts
        ordered_batches = sorted(batch_ts.items(), key=lambda pair: (pair[1], pair[0]))
        batch_rank = {rid: i for i, (rid, _) in enumerate(ordered_batches)}
        num_batches = len(ordered_batches)

        # Okapi BM25 over lesson reason strings using retrieval._tokenize
        doc_tokens = [_tokenize(str(ls.get("reason") or "")) for ls in lessons]
        q_tokens = _tokenize(query_text) if query_text else []
        n_docs = len(lessons)
        avgdl = sum(len(toks) for toks in doc_tokens) / max(1, n_docs)
        df: dict[str, int] = {}
        tf_maps: list[dict[str, int]] = []
        for toks in doc_tokens:
            counts: dict[str, int] = {}
            for tok in toks:
                counts[tok] = counts.get(tok, 0) + 1
            tf_maps.append(counts)
            for tok in counts:
                df[tok] = df.get(tok, 0) + 1

        k1 = 1.5
        b = 0.75
        raw_bm25: list[float] = []
        if q_tokens:
            for idx, toks in enumerate(doc_tokens):
                dl = len(toks)
                tf_map = tf_maps[idx]
                bm = 0.0
                for qt in q_tokens:
                    tf = tf_map.get(qt, 0)
                    if tf == 0:
                        continue
                    doc_freq = df.get(qt, 0)
                    idf = math.log(1.0 + (n_docs - doc_freq + 0.5) / (doc_freq + 0.5))
                    denom = tf + k1 * (1.0 - b + b * (dl / max(1.0, avgdl)))
                    bm += idf * ((tf * (k1 + 1.0)) / max(1e-9, denom))
                raw_bm25.append(bm)
        else:
            raw_bm25 = [0.0] * n_docs
        max_bm25 = max(raw_bm25) if raw_bm25 else 0.0

        scored: list[tuple[float, str, dict[str, Any]]] = []
        for idx, ls in enumerate(lessons):
            ls_mod = str(ls.get("module") or "").strip()
            if mod_set and ls_mod in mod_set:
                mod_match = 1.0
            elif mod_pkgs and ls_mod != "*" and _pkg_dir(ls_mod) in mod_pkgs:
                mod_match = 0.5
            else:
                mod_match = 0.0

            lexical = (raw_bm25[idx] / max_bm25) if max_bm25 > 0.0 else 0.0

            rids = _lesson_run_ids(ls)
            if not rids:
                key = f"__lesson_{idx}_{ls.get('lessonId') or idx}"
                rk = batch_rank.get(key, 0)
            else:
                rk = max(batch_rank.get(rid, 0) for rid in rids)
            recency = (rk / (num_batches - 1)) if num_batches > 1 else 1.0

            kind_w = KIND_WEIGHTS.get(str(ls.get("kind") or ""), 0.2)
            score = 0.45 * mod_match + 0.35 * lexical + 0.10 * recency + 0.10 * kind_w

            enriched = dict(ls)
            enriched["score"] = round(score, 6)
            enriched["scoreParts"] = {
                "moduleMatch": round(mod_match, 6),
                "lexical": round(lexical, 6),
                "recency": round(recency, 6),
                "kindWeight": round(kind_w, 6),
            }
            scored.append((score, str(ls.get("lessonId") or ""), enriched))

        scored.sort(key=lambda item: (-item[0], item[1]))
        return [item[2] for item in scored[:limit]]
