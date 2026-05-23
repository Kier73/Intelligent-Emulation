"""Append-only ledgers for autonomous operator state."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Iterable, Mapping

from .types import ActionRecord, CycleRecord, ObservationRecord, TaskNode, canonical_json, jsonable, latest_by_id


class JsonlLedger:
    """Small append-only JSONL file."""

    def __init__(self, path: Path) -> None:
        # Math: one ledger is a finite ordered sequence R_0...R_n stored as
        # newline-delimited canonical JSON records.
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def append(self, record: Mapping[str, Any]) -> None:
        # Math: append implements L' = L || r, preserving all previous evidence
        # rather than overwriting uncertain state.
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(canonical_json(record) + "\n")

    def extend(self, records: Iterable[Mapping[str, Any]]) -> None:
        # Math: extension is repeated append over a finite record sequence.
        for record in records:
            self.append(record)

    def read_all(self) -> list[dict[str, Any]]:
        # Math: reading folds each line from canonical bytes back into a record;
        # malformed blank lines are ignored as zero contribution.
        if not self.path.exists():
            return []
        rows: list[dict[str, Any]] = []
        for line in self.path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            rows.append(json.loads(line))
        return rows


class LedgerStore:
    """Named ledgers for tasks, observations, actions, and cycles."""

    def __init__(self, root: str | Path) -> None:
        # Math: the store root is the state coordinate for one operator run
        # lineage; each ledger is one projection of that lineage.
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.tasks = JsonlLedger(self.root / "tasks.jsonl")
        self.observations = JsonlLedger(self.root / "observations.jsonl")
        self.actions = JsonlLedger(self.root / "actions.jsonl")
        self.cycles = JsonlLedger(self.root / "cycles.jsonl")

    def append_task(self, task: TaskNode) -> None:
        # Math: persist task node as its canonical summary vector.
        self.tasks.append(task.summary())

    def append_observation(self, observation: ObservationRecord) -> None:
        # Math: persist observation signature as one evidence row.
        self.observations.append(observation.summary())

    def append_action(self, action: ActionRecord) -> None:
        # Math: persist action receipt as one transition atom.
        self.actions.append(action.summary())

    def append_cycle(self, cycle: CycleRecord) -> None:
        # Math: persist cycle as the graph transition from selected tasks to
        # action receipts and generated tasks.
        self.cycles.append(cycle.summary())

    def load_tasks(self) -> list[TaskNode]:
        # Math: load latest task rows by id, then rehydrate them into TaskNode
        # values for scheduler use.
        rows = latest_by_id(self.tasks.read_all(), "task_id")
        return [
            TaskNode(
                objective=str(row["objective"]),
                task_family=str(row.get("task_family", "general")),
                payload=dict(row.get("payload", {})),
                priority=float(row.get("priority", 1.0)),
                evidence_target=row.get("evidence_target", "heuristic"),
                status=row.get("status", "pending"),
                parent_ids=tuple(str(item) for item in row.get("parent_ids", ())),
                created_at=str(row.get("created_at", "")),
                task_id=str(row.get("task_id")),
            )
            for row in rows.values()
        ]

    def load_observations(self) -> list[dict[str, Any]]:
        # Math: observation history is consumed as a finite sequence for novelty
        # and compression calculations.
        return self.observations.read_all()

    def load_actions(self) -> list[dict[str, Any]]:
        # Math: action history is consumed as empirical evidence for status and
        # route statistics.
        return self.actions.read_all()

    def load_cycles(self) -> list[dict[str, Any]]:
        # Math: cycle history is the ordered transition trace of the operator.
        return self.cycles.read_all()

    def write_status(self, status: Mapping[str, Any]) -> Path:
        # Math: status is a latest-state projection over append-only ledgers,
        # so it can be overwritten without losing canonical history.
        path = self.root / "operator_status.json"
        path.write_text(canonical_json(jsonable(status)) + "\n", encoding="utf-8")
        return path
