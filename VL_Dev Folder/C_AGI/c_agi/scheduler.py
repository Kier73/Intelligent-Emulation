"""Task scoring and frontier selection."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping, Sequence

from .energy import efficiency_score, estimate_task_energy
from .frontier import dedupe_tasks
from .types import STATUS_RANK, TaskNode, evidence_gap


@dataclass(frozen=True)
class ScoredTask:
    """Task plus scheduler coordinates."""

    task: TaskNode
    score: float
    value: float
    novelty: float
    evidence_pressure: float
    energy_total: float

    def summary(self) -> dict[str, float | str]:
        # Math: these scalar coordinates explain score decomposition for replay.
        return {
            "task_id": str(self.task.task_id),
            "score": float(self.score),
            "value": float(self.value),
            "novelty": float(self.novelty),
            "evidence_pressure": float(self.evidence_pressure),
            "energy_total": float(self.energy_total),
        }


def task_novelty(task: TaskNode, seen_objectives: Sequence[str]) -> float:
    # Math: novelty is 1 - max Jaccard overlap between the task objective token
    # set and prior objective token sets.
    current = set(task.objective.lower().split())
    if not current or not seen_objectives:
        return 1.0
    best = 0.0
    for prior in seen_objectives:
        other = set(str(prior).lower().split())
        union = current | other
        if not union:
            continue
        best = max(best, len(current & other) / len(union))
    return float(1.0 - best)


def score_task(task: TaskNode, *, seen_objectives: Sequence[str] = ()) -> ScoredTask:
    # Math: raw value V = priority * (1+novelty) * (1+gap), then scheduler score
    # S = V / (1+energy) to prefer high-information low-cost next actions.
    novelty = task_novelty(task, seen_objectives)
    gap = evidence_gap(task.status, task.evidence_target)
    evidence_pressure = 1.0 + gap + float(STATUS_RANK[task.status] == STATUS_RANK["pending"])
    value = float(task.priority) * (1.0 + novelty) * evidence_pressure
    energy = estimate_task_energy(task.task_family, task.payload, task.objective)
    score = efficiency_score(value, energy)
    return ScoredTask(
        task=task,
        score=score,
        value=value,
        novelty=novelty,
        evidence_pressure=evidence_pressure,
        energy_total=energy.total,
    )


@dataclass
class Scheduler:
    """Deterministic low-energy frontier selector."""

    max_frontier: int = 4

    def rank(self, tasks: Sequence[TaskNode], *, completed: Sequence[Mapping[str, object]] = ()) -> tuple[ScoredTask, ...]:
        # Math: ranking is a stable sort by descending score and ascending task
        # id, producing deterministic tie-breaking.
        seen_objectives = [str(record.get("objective", "")) for record in completed]
        pending = list(dedupe_tasks([task for task in tasks if task.status == "pending"]))
        scored = [score_task(task, seen_objectives=seen_objectives) for task in pending]
        return tuple(sorted(scored, key=lambda item: (-item.score, str(item.task.task_id))))

    def select(self, tasks: Sequence[TaskNode], *, completed: Sequence[Mapping[str, object]] = ()) -> tuple[ScoredTask, ...]:
        # Math: the selected frontier is the top-k prefix of the ranked pending
        # task sequence under the score S.
        return self.rank(tasks, completed=completed)[: max(0, int(self.max_frontier))]
