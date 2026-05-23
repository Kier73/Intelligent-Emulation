"""Machine-consumable self-model artifacts for C_AGI.

The self-model is not a dashboard. It is a compact internal representation of
operator capability, evidence pressure, and gaps that another operator cycle can
consume without translation.
"""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping, Sequence

from .compression import compression_pressure
from .frontier import task_fingerprint
from .shape_reducer import SHAPE_LAW_MANIFEST
from .types import TaskNode, canonical_json, jsonable, stable_id, utc_now


STRONG_STATUSES = {"exact", "bounded"}


def _count_by(records: Sequence[Mapping[str, Any]], key: str, *, default: str = "unknown") -> dict[str, int]:
    # Math: count_by projects a record sequence onto one categorical coordinate
    # and returns the sorted histogram H[value] = cardinality({r | r[key]=value}).
    counts = Counter(str(record.get(key, default)) for record in records)
    return dict(sorted((name, int(count)) for name, count in counts.items()))


def _task_summary(task: TaskNode | Mapping[str, Any]) -> Mapping[str, Any]:
    # Math: task summary maps either a live TaskNode or persisted task row into
    # the same finite vector used by status and frontier calculations.
    if isinstance(task, TaskNode):
        return task.summary()
    return task


def _task_status(task: TaskNode | Mapping[str, Any]) -> str:
    # Math: task status is the evidence-tier coordinate of one task vector.
    return str(_task_summary(task).get("status", "unknown"))


def _task_semantic_id(task: TaskNode | Mapping[str, Any]) -> str:
    # Math: semantic task identity quotients out chronology when possible; for
    # raw rows it hashes the same stable task coordinates directly.
    if isinstance(task, TaskNode):
        return task_fingerprint(task)
    row = _task_summary(task)
    return stable_id(
        "taskfp",
        {
            "objective": row.get("objective", ""),
            "task_family": row.get("task_family", "general"),
            "evidence_target": row.get("evidence_target", "heuristic"),
            "payload": row.get("payload", {}),
        },
    )


def _cycle_width(cycle: Mapping[str, Any], key: str) -> int:
    # Math: cycle width is the length of one transition-coordinate list, with
    # missing or scalar values contributing zero.
    value = cycle.get(key, ())
    if isinstance(value, str):
        return 0
    if isinstance(value, Sequence):
        return len(value)
    return 0


def evidence_vector(
    tasks: Sequence[TaskNode | Mapping[str, Any]],
    observations: Sequence[Mapping[str, Any]],
    actions: Sequence[Mapping[str, Any]],
    cycles: Sequence[Mapping[str, Any]],
    capability_manifest: Sequence[Mapping[str, Any]] = (),
    shape_law_manifest: Sequence[Mapping[str, Any]] = (),
) -> dict[str, Any]:
    # Math: the evidence vector E is a low-dimensional projection over ledgers:
    # counts, histograms, ratios, semantic frontier size, manifest support, and
    # compression load.
    pending = [task for task in tasks if _task_status(task) == "pending"]
    strong_actions = [action for action in actions if str(action.get("status", "")) in STRONG_STATUSES]
    heuristic_actions = [action for action in actions if str(action.get("status", "")) == "heuristic"]
    failed_actions = [action for action in actions if str(action.get("status", "")) == "failed"]
    cycle_action_width = sum(_cycle_width(cycle, "action_ids") for cycle in cycles)
    action_denominator = max(len(actions), 1)
    cycle_denominator = max(len(cycles), 1)
    latest_shape_law = max(shape_law_manifest, key=lambda row: int(row.get("observation_count", 0)), default={})
    shape_law_coverage_ratio = min(max(float(latest_shape_law.get("coverage_ratio", 0.0)), 0.0), 1.0)
    return {
        "task_count": len(tasks),
        "pending_task_count": len(pending),
        "semantic_frontier_count": len({_task_semantic_id(task) for task in pending}),
        "observation_count": len(observations),
        "action_count": len(actions),
        "cycle_count": len(cycles),
        "task_status_counts": dict(sorted(Counter(_task_status(task) for task in tasks).items())),
        "action_status_counts": _count_by(actions, "status"),
        "action_kind_counts": _count_by(actions, "kind"),
        "bounded_action_ratio": float(len(strong_actions) / action_denominator),
        "heuristic_action_ratio": float(len(heuristic_actions) / action_denominator),
        "failed_action_ratio": float(len(failed_actions) / action_denominator),
        "mean_actions_per_cycle": float(cycle_action_width / cycle_denominator),
        "compression_pressure": float(compression_pressure(observations)),
        "capability_manifest_count": len(capability_manifest),
        "capability_manifest_modules": sorted(
            {str(row.get("module", "")) for row in capability_manifest if str(row.get("module", ""))}
        ),
        "shape_law_manifest_count": len(shape_law_manifest),
        "shape_law_covered_observation_count": int(latest_shape_law.get("observation_count", 0)),
        "shape_law_coverage_ratio": shape_law_coverage_ratio,
        "shape_law_residual_pressure": float(latest_shape_law.get("residual_pressure_estimate", 0.0)),
    }


@dataclass(frozen=True)
class CapabilityNode:
    """One action-kind capability estimated from receipts."""

    name: str
    action_count: int
    status_counts: Mapping[str, int]
    bounded_ratio: float
    latest_status: str
    latest_action_id: str

    def summary(self) -> dict[str, Any]:
        # Math: a capability node summarizes one action kind as count,
        # evidence-tier histogram, bounded fraction, and latest evidence point.
        return {
            "name": self.name,
            "action_count": int(self.action_count),
            "status_counts": jsonable(self.status_counts),
            "bounded_ratio": float(self.bounded_ratio),
            "latest_status": self.latest_status,
            "latest_action_id": self.latest_action_id,
        }


def capability_nodes(actions: Sequence[Mapping[str, Any]]) -> tuple[CapabilityNode, ...]:
    # Math: capability extraction groups action receipts by kind k, then maps
    # each group to a bounded-ratio estimate sum(strong_k) / count_k.
    grouped: dict[str, list[Mapping[str, Any]]] = defaultdict(list)
    for action in actions:
        grouped[str(action.get("kind", "unknown"))].append(action)
    nodes: list[CapabilityNode] = []
    for name, rows in sorted(grouped.items()):
        status_counts = _count_by(rows, "status")
        strong = sum(1 for row in rows if str(row.get("status", "")) in STRONG_STATUSES)
        latest = rows[-1] if rows else {}
        nodes.append(
            CapabilityNode(
                name=name,
                action_count=len(rows),
                status_counts=status_counts,
                bounded_ratio=float(strong / max(len(rows), 1)),
                latest_status=str(latest.get("status", "")),
                latest_action_id=str(latest.get("action_id", "")),
            )
        )
    return tuple(nodes)


def self_understanding_gaps(
    tasks: Sequence[TaskNode | Mapping[str, Any]],
    observations: Sequence[Mapping[str, Any]],
    actions: Sequence[Mapping[str, Any]],
    cycles: Sequence[Mapping[str, Any]],
    vector: Mapping[str, Any],
    capabilities: Sequence[CapabilityNode],
    capability_manifest: Sequence[Mapping[str, Any]] = (),
    shape_law_manifest: Sequence[Mapping[str, Any]] = (),
) -> tuple[Mapping[str, Any], ...]:
    # Math: gaps are residuals between desired operator invariants and measured
    # evidence coordinates; each residual names a machine-actionable next route.
    del cycles
    gaps: list[Mapping[str, Any]] = []
    manifest_modules = {str(row.get("module", "")) for row in capability_manifest}
    shape_law_coverage = max(
        (int(row.get("observation_count", 0)) for row in shape_law_manifest),
        default=0,
    )
    status_counts = dict(vector.get("action_status_counts", {}))
    heuristic_count = int(status_counts.get("heuristic", 0))
    bounded_count = int(status_counts.get("bounded", 0)) + int(status_counts.get("exact", 0))
    if heuristic_count > bounded_count:
        gaps.append(
            {
                "gap": "evidence_promotion_pressure",
                "pressure": heuristic_count - bounded_count,
                "next_task_family": "gap_task_planner",
                "priority": 1.12,
                "machine_instruction": "promote repeated heuristic routes into bounded proofs",
            }
        )
    zero_operation_patch_jobs = [
        action
        for action in actions
        if str(action.get("kind", "")) == "patch_job" and int(action.get("metrics", {}).get("operation_count", -1)) == 0
    ]
    if zero_operation_patch_jobs:
        if "operation_planner" not in manifest_modules:
            gaps.append(
                {
                    "gap": "operation_planner_underspecified",
                    "count": len(zero_operation_patch_jobs),
                    "next_task_family": "code_synthesis",
                    "priority": 1.08,
                    "machine_instruction": "derive explicit patch operations before patch execution",
                }
            )
    active_pressure = float(vector.get("compression_pressure", 0.0))
    if shape_law_coverage >= len(observations):
        active_pressure = float(vector.get("shape_law_residual_pressure", 0.0))
    if active_pressure > 250_000.0:
        gaps.append(
            {
                "gap": "shape_pressure_high",
                "pressure": active_pressure,
                "next_task_family": "shape_pressure_reduction",
                "priority": 1.04,
                "machine_instruction": "compress repeated observed shapes into reusable internal laws",
            }
        )
    if observations and not any(capability.name == "metadata_channel_persistence" for capability in capabilities):
        gaps.append(
            {
                "gap": "metadata_channel_unseeded",
                "next_task_family": "metadata_channel_persistence",
                "priority": 1.02,
                "machine_instruction": "persist compressed operator datasets through metadata, headers, and VL seed coordinates",
            }
        )
    if not any(capability.name == "self_model" for capability in capabilities):
        gaps.append(
            {
                "gap": "recursive_self_model_bootstrap",
                "next_task_family": "self_model",
                "priority": 1.0,
                "machine_instruction": "record self-model capability evidence on the next cycle",
            }
        )
    if not any(_task_status(task) == "pending" for task in tasks):
        gaps.append(
            {
                "gap": "frontier_exhaustion",
                "next_task_family": "self_model",
                "priority": 1.0,
                "machine_instruction": "seed from self-model gaps when no pending frontier remains",
            }
        )
    return tuple(gaps)


@dataclass(frozen=True)
class SelfModelArtifact:
    """A replayable internal model of operator state."""

    evidence_vector: Mapping[str, Any]
    capabilities: tuple[CapabilityNode, ...]
    gaps: tuple[Mapping[str, Any], ...]
    metrics: Mapping[str, Any]
    created_at: str = field(default_factory=utc_now)
    model_id: str | None = None

    def __post_init__(self) -> None:
        # Math: model identity hashes the evidence vector, capability graph, and
        # gaps while excluding the assigned id itself.
        if self.model_id is None:
            object.__setattr__(self, "model_id", stable_id("selfmodel", self.summary(include_id=False)))

    def summary(self, *, include_id: bool = True) -> dict[str, Any]:
        # Math: the artifact summary is the finite state vector written to disk
        # for future autonomous cycles.
        data = {
            "evidence_vector": jsonable(self.evidence_vector),
            "capabilities": [capability.summary() for capability in self.capabilities],
            "gaps": jsonable(self.gaps),
            "metrics": jsonable(self.metrics),
            "created_at": self.created_at,
        }
        if include_id:
            data["model_id"] = self.model_id
        return data


class SelfModelEngine:
    """Build and persist self-model artifacts from operator ledgers."""

    def __init__(self, state_root: str | Path) -> None:
        # Math: state_root fixes the ledger coordinate; self_model/ is the
        # materialized projection space for recursive operator understanding.
        self.state_root = Path(state_root).resolve()
        self.root = self.state_root / "self_model"
        self.root.mkdir(parents=True, exist_ok=True)

    def load_capability_manifest(self) -> tuple[Mapping[str, Any], ...]:
        # Math: the capability manifest is an append-only JSONL support set;
        # malformed or absent rows contribute the empty set.
        path = self.state_root / "capability_manifest.jsonl"
        if not path.exists():
            return ()
        rows: list[Mapping[str, Any]] = []
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(row, Mapping):
                rows.append(row)
        return tuple(rows)

    def load_shape_law_manifest(self) -> tuple[Mapping[str, Any], ...]:
        # Math: shape-law manifest rows form a coverage set over observation
        # counts and residual pressure estimates; absent rows give no coverage.
        path = self.state_root / SHAPE_LAW_MANIFEST
        if not path.exists():
            return ()
        rows: list[Mapping[str, Any]] = []
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(row, Mapping):
                rows.append(row)
        return tuple(rows)

    def build(
        self,
        *,
        tasks: Sequence[TaskNode | Mapping[str, Any]],
        observations: Sequence[Mapping[str, Any]],
        actions: Sequence[Mapping[str, Any]],
        cycles: Sequence[Mapping[str, Any]],
        capability_manifest: Sequence[Mapping[str, Any]] | None = None,
        shape_law_manifest: Sequence[Mapping[str, Any]] | None = None,
    ) -> SelfModelArtifact:
        # Math: build composes vectorization, capability grouping, and residual
        # gap detection into one artifact A = G(C(E(ledgers))).
        manifest = tuple(capability_manifest) if capability_manifest is not None else self.load_capability_manifest()
        shape_manifest = tuple(shape_law_manifest) if shape_law_manifest is not None else self.load_shape_law_manifest()
        vector = evidence_vector(tasks, observations, actions, cycles, manifest, shape_manifest)
        capabilities = capability_nodes(actions)
        gaps = self_understanding_gaps(tasks, observations, actions, cycles, vector, capabilities, manifest, shape_manifest)
        metrics = {
            "capability_count": len(capabilities),
            "gap_count": len(gaps),
            "bounded_action_ratio": vector["bounded_action_ratio"],
            "semantic_frontier_count": vector["semantic_frontier_count"],
            "capability_manifest_count": len(manifest),
            "shape_law_manifest_count": len(shape_manifest),
        }
        return SelfModelArtifact(
            evidence_vector=vector,
            capabilities=capabilities,
            gaps=gaps,
            metrics=metrics,
        )

    def write_artifact(self, artifact: SelfModelArtifact) -> Path:
        # Math: writing stores the artifact at f(model_id), giving future cycles
        # O(1) access by id while preserving canonical JSON content.
        path = self.root / f"{artifact.model_id}.self_model.json"
        path.write_text(canonical_json(artifact.summary()) + "\n", encoding="utf-8")
        return path
