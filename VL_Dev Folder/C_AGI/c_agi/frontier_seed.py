"""Idle-frontier seeding for C_AGI."""

from __future__ import annotations

from collections import Counter
from typing import Any, Mapping, Sequence

from .compression import compression_pressure
from .frontier import filter_new_tasks
from .types import TaskNode, stable_id


def _status_counts(actions: Sequence[Mapping[str, Any]]) -> dict[str, int]:
    # Math: action statuses form a categorical histogram over evidence tiers,
    # used as a compact state vector for idle seeding.
    counts = Counter(str(action.get("status", "unknown")) for action in actions)
    return dict(sorted((key, int(value)) for key, value in counts.items()))


def _last_action(actions: Sequence[Mapping[str, Any]]) -> Mapping[str, Any]:
    # Math: the latest action is the rightmost element of the append-only action
    # sequence, or the empty action if no sequence exists.
    return actions[-1] if actions else {}


def idle_seed_basis(
    tasks: Sequence[TaskNode],
    observations: Sequence[Mapping[str, Any]],
    actions: Sequence[Mapping[str, Any]],
    cycles: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    # Math: the seed basis B is a bounded projection of current evidence:
    # observation count, action histogram, latest action, compression pressure,
    # and cycle count.
    latest = _last_action(actions)
    return {
        "observation_count": len(observations),
        "action_count": len(actions),
        "cycle_count": len(cycles),
        "task_count": len(tasks),
        "status_counts": _status_counts(actions),
        "latest_action_kind": latest.get("kind", ""),
        "latest_action_status": latest.get("status", ""),
        "compression_pressure": compression_pressure(observations),
    }


def seed_idle_frontier(
    tasks: Sequence[TaskNode],
    observations: Sequence[Mapping[str, Any]],
    actions: Sequence[Mapping[str, Any]],
    cycles: Sequence[Mapping[str, Any]],
) -> tuple[TaskNode, ...]:
    """Create deterministic next tasks when no pending frontier remains."""
    # Math: if any task is pending, seeding is the zero vector so the scheduler
    # keeps consuming the existing frontier.
    if any(task.status == "pending" for task in tasks):
        return ()
    basis = idle_seed_basis(tasks, observations, actions, cycles)
    seed_id = stable_id("idle", basis, size=8)
    if observations:
        # Math: once a memory surface exists, idle seeding routes through the
        # present-attention index instead of immediately rereading workspace.
        generated = (
            TaskNode(
                objective="Index present operator state against shape laws for the next route",
                task_family="present_attention_index",
                priority=1.3,
                evidence_target="bounded",
                payload={"seed_id": seed_id, "reason": "idle_frontier_present_attention", "basis": basis},
            ),
        )
        return filter_new_tasks(generated, tasks)
    generated = (
        TaskNode(
            objective="Refresh workspace evidence after autonomous implementation cycle",
            task_family="workspace_map",
            priority=1.2,
            evidence_target="bounded",
            payload={"seed_id": seed_id, "reason": "idle_frontier_refresh", "max_files": 128, "basis": basis},
        ),
        TaskNode(
            objective="Compress post-implementation operator evidence into current context",
            task_family="context_compression",
            priority=1.1,
            evidence_target="heuristic",
            payload={"seed_id": seed_id, "reason": "idle_frontier_context", "basis": basis},
        ),
        TaskNode(
            objective="Build machine-consumable self-model of C_AGI capability state",
            task_family="self_model",
            priority=1.15,
            evidence_target="bounded",
            payload={
                "seed_id": seed_id,
                "reason": "idle_frontier_self_model",
                "needs": ["capability graph", "evidence residuals", "operator continuity"],
                "basis": basis,
            },
        ),
    )
    return filter_new_tasks(generated, tasks)
