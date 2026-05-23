"""Stable record types for the C_AGI operator.

Every persisted object exposes a canonical JSON projection and a stable hash.
That gives future operator runs a shared coordinate system over work already
performed.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal, Mapping, Sequence


EvidenceStatus = Literal["exact", "bounded", "heuristic", "failed", "pending"]


STATUS_RANK: dict[EvidenceStatus, int] = {
    "exact": 0,
    "bounded": 1,
    "heuristic": 2,
    "failed": 3,
    "pending": 4,
}


def utc_now() -> str:
    # Math: UTC timestamps provide a total ordering coordinate external to the
    # content hash; hash identity handles equality, time handles chronology.
    return datetime.now(UTC).isoformat(timespec="seconds")


def jsonable(value: Any) -> Any:
    # Math: this projection maps Python objects onto a deterministic JSON
    # algebra made of scalars, lists, and sorted-key dictionaries.
    if hasattr(value, "summary") and callable(value.summary):
        return jsonable(value.summary())
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, Mapping):
        return {str(key): jsonable(val) for key, val in sorted(value.items(), key=lambda item: str(item[0]))}
    if isinstance(value, tuple):
        return [jsonable(item) for item in value]
    if isinstance(value, list):
        return [jsonable(item) for item in value]
    if isinstance(value, set):
        return [jsonable(item) for item in sorted(value, key=repr)]
    if isinstance(value, bytes):
        return value.hex()
    return value


def canonical_json(value: Any) -> str:
    # Math: canonical JSON is the byte-level normal form used before hashing,
    # so equivalent finite records receive the same address.
    return json.dumps(jsonable(value), sort_keys=True, separators=(",", ":"), ensure_ascii=True, default=repr)


def stable_id(prefix: str, value: Any, *, size: int = 16) -> str:
    # Math: id = prefix || BLAKE2b(canonical(value)); the digest is a compact
    # coordinate over the full evidence packet.
    digest = hashlib.blake2b(canonical_json(value).encode("utf-8"), digest_size=size).hexdigest()
    return f"{prefix}_{digest}"


def observation_fingerprint(row: Mapping[str, Any]) -> str:
    # Math: observation identity is the stable present-key of what was observed:
    # source, kind, signature, metrics, and preview, excluding wall-clock time.
    return stable_id(
        "obs",
        {
            "source": row.get("source", ""),
            "kind": row.get("kind", ""),
            "signature": row.get("signature", {}),
            "metrics": row.get("metrics", {}),
            "preview": row.get("preview", ""),
        },
    )


def evidence_gap(status: EvidenceStatus, target: EvidenceStatus) -> float:
    # Math: positive gap = max(rank(status)-rank(target), 0); lower rank means
    # stronger evidence, so exact has no gap against weaker targets.
    return float(max(STATUS_RANK[status] - STATUS_RANK[target], 0))


@dataclass(frozen=True)
class TaskNode:
    """One node in the autonomous task graph."""

    objective: str
    task_family: str = "general"
    payload: Mapping[str, Any] = field(default_factory=dict)
    priority: float = 1.0
    evidence_target: EvidenceStatus = "heuristic"
    status: EvidenceStatus = "pending"
    parent_ids: tuple[str, ...] = ()
    created_at: str = field(default_factory=utc_now)
    task_id: str | None = None

    def __post_init__(self) -> None:
        # Math: if no id is supplied, derive it from the task contract without
        # the mutable status field so status updates remain linked to one task.
        if self.task_id is None:
            payload = self.summary(include_id=False)
            object.__setattr__(self, "task_id", stable_id("task", payload))

    def with_status(self, status: EvidenceStatus, payload_patch: Mapping[str, Any] | None = None) -> "TaskNode":
        # Math: status update preserves the task coordinate and merges payload
        # evidence as one monotone map from T to T'.
        merged = dict(self.payload)
        if payload_patch:
            merged.update(jsonable(payload_patch))
        return TaskNode(
            objective=self.objective,
            task_family=self.task_family,
            payload=merged,
            priority=self.priority,
            evidence_target=self.evidence_target,
            status=status,
            parent_ids=self.parent_ids,
            created_at=self.created_at,
            task_id=self.task_id,
        )

    def summary(self, *, include_id: bool = True) -> dict[str, Any]:
        # Math: the task summary is the finite vector used by scoring, memory,
        # and stable addressing.
        data = {
            "objective": self.objective,
            "task_family": self.task_family,
            "payload": jsonable(self.payload),
            "priority": float(self.priority),
            "evidence_target": self.evidence_target,
            "status": self.status,
            "parent_ids": list(self.parent_ids),
            "created_at": self.created_at,
        }
        if include_id:
            data["task_id"] = self.task_id
        return data


@dataclass(frozen=True)
class ObservationRecord:
    """One observed source and its compressed shape signature."""

    source: str
    kind: str
    signature: Mapping[str, Any]
    metrics: Mapping[str, Any]
    preview: str = ""
    created_at: str = field(default_factory=utc_now)
    observation_id: str | None = None

    def __post_init__(self) -> None:
        # Math: observation identity hashes source, kind, signature, and metrics
        # while excluding wall-clock chronology.
        if self.observation_id is None:
            object.__setattr__(self, "observation_id", observation_fingerprint(self.summary(include_id=False)))

    def summary(self, *, include_id: bool = True) -> dict[str, Any]:
        # Math: this projection is the observation vector stored in JSONL.
        data = {
            "source": self.source,
            "kind": self.kind,
            "signature": jsonable(self.signature),
            "metrics": jsonable(self.metrics),
            "preview": self.preview,
            "created_at": self.created_at,
        }
        if include_id:
            data["observation_id"] = self.observation_id
        return data


@dataclass(frozen=True)
class ActionRecord:
    """One operator action receipt."""

    task_id: str
    kind: str
    status: EvidenceStatus
    command: str
    output: Mapping[str, Any] = field(default_factory=dict)
    metrics: Mapping[str, Any] = field(default_factory=dict)
    created_at: str = field(default_factory=utc_now)
    action_id: str | None = None

    def __post_init__(self) -> None:
        # Math: action identity is the canonical task/action/result tuple; if
        # the same action is replayed with the same result, the address matches.
        if self.action_id is None:
            payload = self.summary(include_id=False)
            object.__setattr__(self, "action_id", stable_id("act", payload))

    def summary(self, *, include_id: bool = True) -> dict[str, Any]:
        # Math: action summaries are finite receipts consumed by cycle records
        # and future route statistics.
        data = {
            "task_id": self.task_id,
            "kind": self.kind,
            "status": self.status,
            "command": self.command,
            "output": jsonable(self.output),
            "metrics": jsonable(self.metrics),
            "created_at": self.created_at,
        }
        if include_id:
            data["action_id"] = self.action_id
        return data


@dataclass(frozen=True)
class CycleRecord:
    """One autonomous observe-score-act-refine cycle."""

    selected_task_ids: tuple[str, ...]
    action_ids: tuple[str, ...]
    new_task_ids: tuple[str, ...]
    metrics: Mapping[str, Any] = field(default_factory=dict)
    created_at: str = field(default_factory=utc_now)
    cycle_id: str | None = None

    def __post_init__(self) -> None:
        # Math: cycle identity hashes the finite transition frontier from
        # selected tasks to action receipts and generated follow-up tasks.
        if self.cycle_id is None:
            payload = self.summary(include_id=False)
            object.__setattr__(self, "cycle_id", stable_id("cycle", payload))

    def summary(self, *, include_id: bool = True) -> dict[str, Any]:
        # Math: the cycle summary is the transition row for the operator's
        # Markov-like task graph evolution.
        data = {
            "selected_task_ids": list(self.selected_task_ids),
            "action_ids": list(self.action_ids),
            "new_task_ids": list(self.new_task_ids),
            "metrics": jsonable(self.metrics),
            "created_at": self.created_at,
        }
        if include_id:
            data["cycle_id"] = self.cycle_id
        return data


def latest_by_id(records: Sequence[Mapping[str, Any]], id_key: str) -> dict[str, Mapping[str, Any]]:
    # Math: replaying an append-only ledger into latest state is the right-biased
    # fold L[id] = record over chronological rows.
    latest: dict[str, Mapping[str, Any]] = {}
    for record in records:
        key = str(record.get(id_key, ""))
        if key:
            latest[key] = record
    return latest
