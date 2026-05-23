"""Passive-memory rehydration from metadata and codonic quine channels.

This module treats compressed metadata capsules and codonic quine packets as
structural memory. Rehydration does not require a live pending scheduler: it
opens passive artifacts, extracts the frontier implied by their coordinates,
and emits executable ``TaskNode`` values for the operator loop.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping, Sequence

from .codonic_quine import CODONIC_QUINE_MANIFEST
from .metadata_channel import METADATA_CHANNEL_MANIFEST, MetadataChannelPersister
from .types import EvidenceStatus, TaskNode, canonical_json, jsonable, stable_id, utc_now


SCHEMA = "c_agi.passive_memory_rehydration.v1"
PASSIVE_MEMORY_DIR = "passive_memory"
PASSIVE_REHYDRATION_MANIFEST = "passive_rehydration_manifest.jsonl"
_EVIDENCE_STATUSES = {"exact", "bounded", "heuristic", "failed", "pending"}


def _load_jsonl(path: Path) -> tuple[Mapping[str, Any], ...]:
    # Math: JSONL loading is the inverse map from an append-only byte sequence
    # into a finite ordered row sequence; malformed or blank rows contribute 0.
    if not path.exists():
        return ()
    rows: list[Mapping[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            raw = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(raw, Mapping):
            rows.append(raw)
    return tuple(rows)


def _latest_row(rows: Sequence[Mapping[str, Any]]) -> Mapping[str, Any]:
    # Math: passive manifests are append-only traces; max(created_at) selects
    # the rightmost known coordinate while remaining stable under replay.
    if not rows:
        return {}
    return max(rows, key=lambda row: str(row.get("created_at", "")))


def _read_json(path: Path) -> Mapping[str, Any]:
    # Math: one artifact file is a canonical finite packet; reading projects it
    # back into the JSON algebra used by stable ids and task synthesis.
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return raw if isinstance(raw, Mapping) else {}


def _status(value: Any, default: EvidenceStatus = "heuristic") -> EvidenceStatus:
    # Math: status projection clamps unknown evidence labels onto the operator
    # evidence lattice so recovered tasks stay schedulable.
    text = str(value)
    if text in _EVIDENCE_STATUSES:
        return text  # type: ignore[return-value]
    return default


def _as_tuple(value: Any) -> tuple[str, ...]:
    # Math: sequence projection turns lists, tuples, and scalars into the same
    # finite codon/task coordinate carrier.
    if isinstance(value, (list, tuple)):
        return tuple(str(item) for item in value if str(item))
    if value:
        return (str(value),)
    return ()


@dataclass(frozen=True)
class PassiveMemorySource:
    """One passive artifact used as a rehydration source."""

    kind: str
    source_id: str
    path: str
    digest: str
    status: EvidenceStatus = "bounded"
    summary_data: Mapping[str, Any] = field(default_factory=dict)

    def summary(self) -> dict[str, Any]:
        # Math: source summary is the finite support vector for the rehydration
        # artifact identity; digest carries content, path carries reopen route.
        return {
            "kind": self.kind,
            "source_id": self.source_id,
            "path": self.path,
            "digest": self.digest,
            "status": self.status,
            "summary_data": jsonable(self.summary_data),
        }


@dataclass(frozen=True)
class PassiveRehydrationArtifact:
    """Machine-readable frontier reconstructed from passive structural memory."""

    sources: tuple[PassiveMemorySource, ...]
    frontier_tasks: tuple[Mapping[str, Any], ...]
    recovered_tasks: tuple[Mapping[str, Any], ...]
    metrics: Mapping[str, Any]
    created_at: str = field(default_factory=utc_now)
    artifact_id: str | None = None

    def __post_init__(self) -> None:
        # Math: artifact id is H(sources, frontier, metrics), excluding the id
        # itself so the packet names its content rather than its filename.
        if self.artifact_id is None:
            object.__setattr__(self, "artifact_id", stable_id("rehydration", self.summary(include_id=False)))

    def summary(self, *, include_id: bool = True) -> dict[str, Any]:
        # Math: summary is the canonical passive-memory rehydration receipt:
        # support sources plus the executable task projection recovered from it.
        data = {
            "schema": SCHEMA,
            "sources": [source.summary() for source in self.sources],
            "frontier_tasks": list(jsonable(self.frontier_tasks)),
            "recovered_tasks": list(jsonable(self.recovered_tasks)),
            "metrics": jsonable(self.metrics),
            "created_at": self.created_at,
        }
        if include_id:
            data["artifact_id"] = self.artifact_id
        return data


class PassiveMemoryRehydrator:
    """Open passive memory packets and generate a runnable task frontier."""

    def __init__(self, state_root: str | Path) -> None:
        # Math: state_root is the coordinate origin for all passive manifests;
        # rehydration is a function only of these persisted artifact rows.
        self.state_root = Path(state_root).resolve()
        self.root = self.state_root / PASSIVE_MEMORY_DIR
        self.root.mkdir(parents=True, exist_ok=True)

    def _latest_metadata_packet(self) -> tuple[PassiveMemorySource | None, Mapping[str, Any]]:
        # Math: capsule rehydration inverts header||metadata||payload, yielding
        # the compressed dataset D whose ledger rows are enough to recover tasks.
        row = _latest_row(_load_jsonl(self.state_root / METADATA_CHANNEL_MANIFEST))
        if not row:
            return None, {}
        path = Path(str(row.get("path", "")))
        if not path.is_absolute():
            path = self.state_root / path
        if not path.exists():
            source = PassiveMemorySource(
                kind="metadata_capsule",
                source_id=str(row.get("capsule_id", "")),
                path=str(path),
                digest=str(row.get("dataset_digest", "")),
                status="failed",
                summary_data={"reason": "capsule path missing"},
            )
            return source, {}
        persister = MetadataChannelPersister(self.state_root)
        try:
            packet = persister.unpack_capsule(path.read_bytes())
        except Exception as exc:
            source = PassiveMemorySource(
                kind="metadata_capsule",
                source_id=str(row.get("capsule_id", "")),
                path=str(path),
                digest=str(row.get("dataset_digest", "")),
                status="failed",
                summary_data={"exception": repr(exc)},
            )
            return source, {}
        metadata = packet.get("metadata", {})
        dataset = packet.get("dataset", {})
        source = PassiveMemorySource(
            kind="metadata_capsule",
            source_id=str(metadata.get("capsule_id", row.get("capsule_id", ""))),
            path=str(path),
            digest=str(metadata.get("dataset_digest", row.get("dataset_digest", ""))),
            status="bounded",
            summary_data={
                "raw_size": packet.get("raw_size", 0),
                "compressed_size": packet.get("compressed_size", 0),
                "ledger_counts": dataset.get("ledger_counts", {}),
                "seed_basis": dataset.get("seed_basis", {}),
            },
        )
        return source, packet

    def _latest_quine_packet(self) -> tuple[tuple[PassiveMemorySource, ...], Mapping[str, Any]]:
        # Math: a codonic quine packet is passive structural memory because its
        # self_projection reconstructs the ground, codon basis, and transform
        # coordinates without attention over prior conversation state.
        row = _latest_row(_load_jsonl(self.state_root / CODONIC_QUINE_MANIFEST))
        if not row:
            return (), {}
        sources: list[PassiveMemorySource] = []
        path = Path(str(row.get("path", "")))
        if not path.is_absolute():
            path = self.state_root / path
        quine = _read_json(path)
        sources.append(
            PassiveMemorySource(
                kind="codonic_quine",
                source_id=str(row.get("quine_id", quine.get("quine_id", ""))),
                path=str(path),
                digest=str(row.get("quine_digest", quine.get("quine_digest", ""))),
                status="bounded" if path.exists() and quine else "failed",
                summary_data={
                    "ground_id": str(row.get("ground_id", "")),
                    "transform_count": int(row.get("transform_count", 0) or len(quine.get("transforms", ()))),
                    "entry_address": str(row.get("entry_address", "")),
                    "quine_valid": bool(quine.get("quine_valid", False)),
                },
            )
        )
        channel = row.get("channel", {})
        if isinstance(channel, Mapping):
            packet_path = Path(str(channel.get("packet_path", "")))
            if str(packet_path):
                if not packet_path.is_absolute():
                    packet_path = self.state_root / packet_path
                packet = _read_json(packet_path)
                sources.append(
                    PassiveMemorySource(
                        kind="channel_packet",
                        source_id=str(packet.get("packet_id", channel.get("packet_id", ""))),
                        path=str(packet_path),
                        digest=str(packet.get("signature", channel.get("packet_signature", ""))),
                        status="bounded" if packet_path.exists() and packet else "failed",
                        summary_data={
                            "layer_address": str(packet.get("metadata", {}).get("layer_address", "")),
                            "packet_schema": str(packet.get("schema", "")),
                        },
                    )
                )
        return tuple(sources), quine

    def _recover_pending_tasks(
        self,
        *,
        dataset: Mapping[str, Any],
        parent: TaskNode | None,
        limit: int,
    ) -> tuple[TaskNode, ...]:
        # Math: pending-task recovery computes R = {t in capsule.tasks:
        # status(t)=pending}; each t is remapped to a new child coordinate so
        # replay never overwrites the original ledger node.
        ledger = dataset.get("ledgers", {})
        rows = ledger.get("tasks", ()) if isinstance(ledger, Mapping) else ()
        if not isinstance(rows, Sequence):
            return ()
        recovered: list[TaskNode] = []
        parent_ids = (str(parent.task_id),) if parent is not None else ()
        for raw in rows:
            if not isinstance(raw, Mapping):
                continue
            if str(raw.get("status", "")) != "pending":
                continue
            payload = dict(raw.get("payload", {})) if isinstance(raw.get("payload", {}), Mapping) else {}
            payload["rehydrated_from"] = {
                "schema": SCHEMA,
                "source": "metadata_capsule_pending_task",
                "task_id": str(raw.get("task_id", "")),
                "created_at": str(raw.get("created_at", "")),
            }
            recovered.append(
                TaskNode(
                    objective=f"Rehydrate pending task: {raw.get('objective', 'passive task')}",
                    task_family=str(raw.get("task_family", "general")),
                    payload=payload,
                    priority=max(0.1, float(raw.get("priority", 1.0)) * 0.98),
                    evidence_target=_status(raw.get("evidence_target", "heuristic"), "heuristic"),
                    parent_ids=parent_ids,
                )
            )
            if len(recovered) >= max(0, int(limit)):
                break
        return tuple(recovered)

    def _frontier_from_quine(
        self,
        *,
        quine: Mapping[str, Any],
        parent: TaskNode | None,
        source_ids: Sequence[str],
    ) -> TaskNode | None:
        # Math: quine continuation advances max_depth by one bounded step. The
        # current quine state contains the history needed to skip replay and
        # resume at the next transform shell.
        if not quine:
            return None
        ground = quine.get("ground", {})
        if not isinstance(ground, Mapping):
            ground = {}
        transforms = quine.get("transforms", ())
        if not isinstance(transforms, Sequence):
            transforms = ()
        max_depth = 0
        codons: list[str] = []
        for raw in transforms:
            if not isinstance(raw, Mapping):
                continue
            max_depth = max(max_depth, int(raw.get("depth", 0)))
            symbol = str(raw.get("delta_codon", ""))
            if symbol and symbol not in codons:
                codons.append(symbol)
        next_depth = min(max_depth + 1, 4) if max_depth else 2
        payload = {
            "source": "passive_memory_rehydration",
            "source_ids": list(source_ids),
            "ground_result": ground.get("result", {}),
            "logical_operation": str(ground.get("logical_operation", "rehydrated_codonic_quine_navigation")),
            "intention": f"continue passive quine frontier from {quine.get('quine_id', 'unknown')}",
            "observer": str(ground.get("observer", "C_AGI")),
            "proof_status": str(ground.get("proof_status", "bounded")),
            "base_chain": _as_tuple(quine.get("base_chain", ())),
            "transform_codons": tuple(codons),
            "max_depth": int(next_depth),
            "iteration_count": int(max_depth + len(transforms)),
            "entry_time": int(max_depth + 1),
        }
        return TaskNode(
            objective="Continue codonic quine transform frontier from passive structural memory",
            task_family="codonic_quine_mapping",
            payload=payload,
            priority=1.18,
            evidence_target="bounded",
            parent_ids=(str(parent.task_id),) if parent is not None else (),
        )

    def _rule_frontier(
        self,
        *,
        capsule_packet: Mapping[str, Any],
        quine: Mapping[str, Any],
        parent: TaskNode | None,
        source_ids: Sequence[str],
    ) -> tuple[TaskNode, ...]:
        # Math: rule frontier maps passive source coordinates into three
        # operator continuations: attend to routes, advance quine coordinates,
        # and refresh compressed metadata after the next transition.
        parent_ids = (str(parent.task_id),) if parent is not None else ()
        tasks: list[TaskNode] = [
            TaskNode(
                objective="Index rehydrated passive memory against current operator routes",
                task_family="present_attention_index",
                priority=1.16,
                evidence_target="bounded",
                parent_ids=parent_ids,
                payload={
                    "source": "passive_memory_rehydration",
                    "source_ids": list(source_ids),
                    "basis": {
                        "metadata_capsule": bool(capsule_packet),
                        "codonic_quine": bool(quine),
                    },
                },
            )
        ]
        quine_task = self._frontier_from_quine(quine=quine, parent=parent, source_ids=source_ids)
        if quine_task is not None:
            tasks.append(quine_task)
        tasks.append(
            TaskNode(
                objective="Refresh metadata/header capsule after passive-memory rehydration",
                task_family="metadata_channel_persistence",
                priority=1.06,
                evidence_target="bounded",
                parent_ids=parent_ids,
                payload={
                    "source": "passive_memory_rehydration",
                    "source_ids": list(source_ids),
                    "max_tasks": 768,
                    "max_actions": 768,
                    "max_observations": 1536,
                },
            )
        )
        tasks.append(
            TaskNode(
                objective="Rebuild self-model from rehydrated passive memory frontier",
                task_family="self_model",
                priority=1.04,
                evidence_target="bounded",
                parent_ids=parent_ids,
                payload={"source": "passive_memory_rehydration", "source_ids": list(source_ids)},
            )
        )
        return tuple(tasks)

    def build(self, *, parent: TaskNode | None = None, max_frontier: int = 8) -> tuple[PassiveRehydrationArtifact, tuple[TaskNode, ...]]:
        # Math: build computes frontier F = recover_pending(D) U rules(Q,D)
        # from passive capsule dataset D and quine packet Q, then truncates F
        # to bounded size so rehydration has finite scheduler energy.
        metadata_source, capsule_packet = self._latest_metadata_packet()
        quine_sources, quine = self._latest_quine_packet()
        sources = tuple(source for source in ((metadata_source,) if metadata_source else ()) + quine_sources if source is not None)
        dataset = capsule_packet.get("dataset", {}) if isinstance(capsule_packet, Mapping) else {}
        recovered = self._recover_pending_tasks(
            dataset=dataset if isinstance(dataset, Mapping) else {},
            parent=parent,
            limit=max(0, int(max_frontier)) // 2,
        )
        source_ids = tuple(str(source.source_id) for source in sources if source.source_id)
        rule_tasks = self._rule_frontier(capsule_packet=capsule_packet, quine=quine, parent=parent, source_ids=source_ids)
        frontier = tuple((list(recovered) + list(rule_tasks))[: max(0, int(max_frontier))])
        capsule_dataset = capsule_packet.get("dataset", {}) if isinstance(capsule_packet, Mapping) else {}
        ledgers = capsule_dataset.get("ledgers", {}) if isinstance(capsule_dataset, Mapping) else {}
        metrics = {
            "source_count": len(sources),
            "bounded_source_count": sum(1 for source in sources if source.status in {"exact", "bounded"}),
            "recovered_task_count": len(recovered),
            "frontier_count": len(frontier),
            "capsule_task_count": len(ledgers.get("tasks", ())) if isinstance(ledgers, Mapping) else 0,
            "capsule_action_count": len(ledgers.get("actions", ())) if isinstance(ledgers, Mapping) else 0,
            "quine_transform_count": len(quine.get("transforms", ())) if isinstance(quine, Mapping) else 0,
        }
        artifact = PassiveRehydrationArtifact(
            sources=sources,
            frontier_tasks=tuple(task.summary() for task in frontier),
            recovered_tasks=tuple(task.summary() for task in recovered),
            metrics=metrics,
        )
        return artifact, frontier

    def write_artifact(self, artifact: PassiveRehydrationArtifact) -> Path:
        # Math: materialization maps the canonical rehydration receipt to one
        # path keyed by artifact id, making passive frontier reconstruction
        # reopenable without scheduler memory.
        path = self.root / f"{artifact.artifact_id}.passive_rehydration.json"
        path.write_text(canonical_json(artifact.summary()) + "\n", encoding="utf-8")
        return path

    def append_manifest_once(self, artifact: PassiveRehydrationArtifact, artifact_path: str | Path) -> Path:
        # Math: manifest append is idempotent by artifact id; repeated
        # rehydration of the same passive packet set preserves one coordinate.
        path = self.state_root / PASSIVE_REHYDRATION_MANIFEST
        existing = _load_jsonl(path)
        row = {
            "schema": SCHEMA,
            "artifact_id": artifact.artifact_id,
            "path": str(artifact_path),
            "frontier_count": len(artifact.frontier_tasks),
            "source_ids": [source.source_id for source in artifact.sources],
            "created_at": artifact.created_at,
        }
        if not any(str(item.get("artifact_id", "")) == str(artifact.artifact_id) for item in existing):
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("a", encoding="utf-8") as handle:
                handle.write(canonical_json(row) + "\n")
        return path

    def build_and_write(
        self,
        *,
        parent: TaskNode | None = None,
        max_frontier: int = 8,
    ) -> tuple[PassiveRehydrationArtifact, tuple[TaskNode, ...], Path, Path]:
        # Math: build_and_write composes passive-source open, frontier
        # projection, artifact materialization, and manifest indexing.
        artifact, frontier = self.build(parent=parent, max_frontier=max_frontier)
        artifact_path = self.write_artifact(artifact)
        manifest_path = self.append_manifest_once(artifact, artifact_path)
        return artifact, frontier, artifact_path, manifest_path


__all__ = [
    "PASSIVE_MEMORY_DIR",
    "PASSIVE_REHYDRATION_MANIFEST",
    "PassiveMemoryRehydrator",
    "PassiveMemorySource",
    "PassiveRehydrationArtifact",
]
