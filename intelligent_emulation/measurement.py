"""Task-sufficient observer composition and cost-aware measurement acquisition.

This adapts finite compositional measurement experiments from In-Formation-
Space and exact adaptive acquisition ideas from Navigable-Compute. Acquiring
an observer refines source information; composing already acquired values
creates a derived coordinate but does not create new distinctions. Task
sufficiency is checked separately from transition congruence.
"""
from __future__ import annotations

import hashlib
import itertools
import json
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, Mapping, Sequence

from .model import FiniteSystemGround, ModelError, CongruenceReport


MAX_OFFERED_OBSERVERS = 12


def _plain(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {key: _plain(item) for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return [_plain(item) for item in value]
    return value


def _canonical(value: Any) -> bytes:
    try:
        return json.dumps(
            _plain(value), sort_keys=True, separators=(",", ":"),
            ensure_ascii=False, allow_nan=False,
        ).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise ModelError(f"measurement value is not canonical JSON: {exc}") from exc


def _digest(value: Any) -> str:
    return hashlib.sha256(_canonical(value)).hexdigest()


def _observer_ids(source: FiniteSystemGround, values: Sequence[str]) -> tuple[str, ...]:
    if isinstance(values, (str, bytes)):
        raise ModelError("observer identifiers must be a sequence")
    selected = tuple(values)
    if any(type(value) is not str or not value.strip() for value in selected):
        raise ModelError("observer identifiers must be non-empty strings")
    if len(selected) != len(set(selected)):
        raise ModelError("observer identifiers must be unique")
    for observer_id in selected:
        if observer_id not in source.observations:
            raise ModelError(f"unknown observer: {observer_id}")
        if set(source.observations[observer_id]) != set(source.states):
            raise ModelError(f"observer {observer_id!r} must cover every Ground state")
    return selected


@dataclass(frozen=True, slots=True)
class ObserverComposition:
    source_ground_digest: str
    observer_id: str
    input_observers: tuple[str, ...]
    operator: str
    ground: FiniteSystemGround

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema": "intelligent_emulation.observer-composition.v1",
            "source_ground_digest": self.source_ground_digest,
            "observer_id": self.observer_id,
            "input_observers": list(self.input_observers),
            "operator": self.operator,
            "ground_digest": self.ground.ground_digest,
            "ground": self.ground.to_dict(),
        }

    def verify(self, source: FiniteSystemGround) -> bool:
        if not isinstance(source, FiniteSystemGround) or source.ground_digest != self.source_ground_digest:
            return False
        try:
            expected = compose_observer(
                source, self.input_observers, observer_id=self.observer_id,
                operator=self.operator,
            )
        except (ModelError, ValueError, TypeError):
            return False
        return expected.ground.ground_digest == self.ground.ground_digest


def compose_observer(
    source: FiniteSystemGround,
    input_observers: Sequence[str],
    *,
    observer_id: str,
    operator: str = "tuple",
) -> ObserverComposition:
    """Compose existing observer outputs into a tuple or binary XOR coordinate."""
    if not isinstance(source, FiniteSystemGround):
        raise TypeError("source must be a FiniteSystemGround")
    if type(observer_id) is not str or not observer_id.strip():
        raise ModelError("observer_id must be non-empty text")
    if observer_id in source.observations:
        raise ModelError("composite observer identifier already exists")
    selected = _observer_ids(source, input_observers)
    if operator not in ("tuple", "xor"):
        raise ModelError("operator must be 'tuple' or 'xor'")
    if operator == "xor" and not selected:
        raise ModelError("xor composition requires at least one input observer")

    composite: dict[str, Any] = {}
    for state in source.states:
        values = [source.observations[name][state] for name in selected]
        if operator == "tuple":
            composite[state] = tuple(values)
        else:
            bits: list[int] = []
            for value in values:
                if type(value) is bool:
                    bits.append(int(value))
                elif type(value) is int and value in (0, 1):
                    bits.append(value)
                else:
                    raise ModelError(
                        f"xor observer {selected!r} has a non-binary value at state {state!r}"
                    )
            composite[state] = sum(bits) & 1

    observations = {
        name: dict(projection) for name, projection in source.observations.items()
    }
    observations[observer_id] = composite
    revision = _digest({
        "source_ground_digest": source.ground_digest,
        "observer_id": observer_id,
        "input_observers": list(selected),
        "operator": operator,
        "composite": composite,
    })
    composed_ground = FiniteSystemGround(
        ground_id=f"{source.ground_id}:composed:{observer_id}",
        revision=revision,
        states=source.states,
        actions=source.actions,
        transitions=source.transitions,
        observations=observations,
        closed_world=source.closed_world,
        complete_rows=source.complete_rows,
    )
    return ObserverComposition(
        source_ground_digest=source.ground_digest,
        observer_id=observer_id,
        input_observers=selected,
        operator=operator,
        ground=composed_ground,
    )


@dataclass(frozen=True, slots=True)
class TaskSufficiencyWitness:
    left_state: str
    right_state: str
    shared_observation: Any
    left_required_result: Any
    right_required_result: Any

    def to_dict(self) -> dict[str, Any]:
        return {
            "left_state": self.left_state,
            "right_state": self.right_state,
            "shared_observation": _plain(self.shared_observation),
            "left_required_result": _plain(self.left_required_result),
            "right_required_result": _plain(self.right_required_result),
        }


@dataclass(frozen=True, slots=True)
class TaskSufficiencyReport:
    ground_digest: str
    task_id: str
    observer_ids: tuple[str, ...]
    sufficient: bool
    fiber_count: int
    witnesses: tuple[TaskSufficiencyWitness, ...]
    partition_digest: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema": "intelligent_emulation.task-sufficiency-report.v1",
            "ground_digest": self.ground_digest,
            "task_id": self.task_id,
            "observer_ids": list(self.observer_ids),
            "sufficient": self.sufficient,
            "fiber_count": self.fiber_count,
            "witnesses": [witness.to_dict() for witness in self.witnesses],
            "partition_digest": self.partition_digest,
        }

    def verify(
        self, source: FiniteSystemGround, task_outputs: Mapping[str, Any],
    ) -> bool:
        try:
            expected = check_task_sufficiency(
                source, self.observer_ids, task_id=self.task_id,
                task_outputs=task_outputs,
            )
        except (ModelError, TypeError, ValueError):
            return False
        return expected == self


def check_task_sufficiency(
    source: FiniteSystemGround,
    observer_ids: Sequence[str],
    *,
    task_id: str,
    task_outputs: Mapping[str, Any],
) -> TaskSufficiencyReport:
    """Check whether the selected observation fibers determine one task result."""
    if not isinstance(source, FiniteSystemGround):
        raise TypeError("source must be a FiniteSystemGround")
    if type(task_id) is not str or not task_id.strip():
        raise ModelError("task_id must be non-empty text")
    selected = _observer_ids(source, observer_ids)
    if not isinstance(task_outputs, Mapping) or set(task_outputs) != set(source.states):
        raise ModelError("task_outputs must define exactly one result for every Ground state")
    output_keys = {state: _canonical(task_outputs[state]) for state in source.states}

    fibers: dict[bytes, list[str]] = {}
    fiber_values: dict[bytes, Any] = {}
    for state in source.states:
        observation = [_plain(source.observations[name][state]) for name in selected]
        key = _canonical(observation)
        fibers.setdefault(key, []).append(state)
        fiber_values[key] = observation

    witnesses: list[TaskSufficiencyWitness] = []
    for key, states in fibers.items():
        left: str | None = None
        right: str | None = None
        for first_index, first in enumerate(states):
            for second in states[first_index + 1:]:
                if output_keys[first] != output_keys[second]:
                    left, right = first, second
                    break
            if left is not None:
                break
        if left is not None and right is not None:
            witnesses.append(TaskSufficiencyWitness(
                left_state=left,
                right_state=right,
                shared_observation=fiber_values[key],
                left_required_result=_plain(task_outputs[left]),
                right_required_result=_plain(task_outputs[right]),
            ))

    partition_payload = [
        {"observation": fiber_values[key], "states": states}
        for key, states in fibers.items()
    ]
    return TaskSufficiencyReport(
        ground_digest=source.ground_digest,
        task_id=task_id,
        observer_ids=selected,
        sufficient=not witnesses,
        fiber_count=len(fibers),
        witnesses=tuple(witnesses),
        partition_digest=_digest(partition_payload),
    )


@dataclass(frozen=True, slots=True)
class MeasurementCandidate:
    selected_observers: tuple[str, ...]
    declared_cost: int
    sufficient: bool
    fiber_count: int
    witness_count: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "selected_observers": list(self.selected_observers),
            "declared_cost": self.declared_cost,
            "sufficient": self.sufficient,
            "fiber_count": self.fiber_count,
            "witness_count": self.witness_count,
        }


@dataclass(frozen=True, slots=True)
class ObserverMeasurementPlan:
    ground_digest: str
    task_id: str
    base_observers: tuple[str, ...]
    offered_observers: tuple[str, ...]
    costs: tuple[tuple[str, int], ...]
    max_total_cost: int | None
    status: str
    selected_observers: tuple[str, ...] | None
    total_cost: int | None
    candidates: tuple[MeasurementCandidate, ...]
    sufficiency: TaskSufficiencyReport

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema": "intelligent_emulation.observer-measurement-plan.v1",
            "ground_digest": self.ground_digest,
            "task_id": self.task_id,
            "base_observers": list(self.base_observers),
            "offered_observers": list(self.offered_observers),
            "costs": {name: cost for name, cost in self.costs},
            "max_total_cost": self.max_total_cost,
            "status": self.status,
            "selected_observers": (
                None if self.selected_observers is None else list(self.selected_observers)
            ),
            "total_cost": self.total_cost,
            "candidates": [candidate.to_dict() for candidate in self.candidates],
            "sufficiency": self.sufficiency.to_dict(),
        }

    def verify(
        self, source: FiniteSystemGround, task_outputs: Mapping[str, Any],
    ) -> bool:
        try:
            expected = plan_observer_acquisition(
                source, self.base_observers, self.offered_observers,
                task_id=self.task_id, task_outputs=task_outputs,
                costs=dict(self.costs), max_total_cost=self.max_total_cost,
            )
        except (ModelError, TypeError, ValueError):
            return False
        return expected == self


def plan_observer_acquisition(
    source: FiniteSystemGround,
    base_observers: Sequence[str],
    offered_observers: Sequence[str],
    *,
    task_id: str,
    task_outputs: Mapping[str, Any],
    costs: Mapping[str, int] | None = None,
    max_total_cost: int | None = None,
) -> ObserverMeasurementPlan:
    """Find the minimum-cost offered observer subset sufficient for one task.

    Exact subset enumeration is capped at 12 offers. Objective order is
    declared acquisition cost, number of new observers, then lexical IDs.
    This plans over supplied finite projections; it does not itself acquire
    observations from an external source.
    """
    if not isinstance(source, FiniteSystemGround):
        raise TypeError("source must be a FiniteSystemGround")
    base = _observer_ids(source, base_observers)
    offered = _observer_ids(source, offered_observers)
    if set(base) & set(offered):
        raise ModelError("base and offered observer sets must be disjoint")
    offered = tuple(sorted(offered))
    if len(offered) > MAX_OFFERED_OBSERVERS:
        raise ModelError(f"exact acquisition planning supports at most {MAX_OFFERED_OBSERVERS} offers")
    if max_total_cost is not None and (
        isinstance(max_total_cost, bool) or not isinstance(max_total_cost, int)
        or max_total_cost < 0
    ):
        raise ModelError("max_total_cost must be a non-negative integer or None")
    if costs is None:
        cost_map = {name: 1 for name in offered}
    else:
        if not isinstance(costs, Mapping) or set(costs) != set(offered):
            raise ModelError("costs must define exactly one cost for each offered observer")
        cost_map = {}
        for name, cost in costs.items():
            if isinstance(cost, bool) or not isinstance(cost, int) or cost < 0:
                raise ModelError(f"cost for observer {name!r} must be a non-negative integer")
            cost_map[name] = cost

    candidates: list[MeasurementCandidate] = []
    feasible: list[tuple[tuple[Any, ...], tuple[str, ...], int, TaskSufficiencyReport]] = []
    for size in range(len(offered) + 1):
        for selected in itertools.combinations(offered, size):
            report = check_task_sufficiency(
                source, base + selected, task_id=task_id, task_outputs=task_outputs,
            )
            cost = sum(cost_map[name] for name in selected)
            candidates.append(MeasurementCandidate(
                selected_observers=selected,
                declared_cost=cost,
                sufficient=report.sufficient,
                fiber_count=report.fiber_count,
                witness_count=len(report.witnesses),
            ))
            if report.sufficient and (
                max_total_cost is None or cost <= max_total_cost
            ):
                feasible.append(((cost, len(selected), selected), selected, cost, report))

    full_report = check_task_sufficiency(
        source, base + offered, task_id=task_id, task_outputs=task_outputs,
    )
    if feasible:
        _, selected, cost, chosen_report = min(feasible, key=lambda item: item[0])
        status = "sufficient"
    else:
        selected = None
        cost = None
        chosen_report = full_report
        status = "budget_exhausted" if full_report.sufficient else "insufficient"

    return ObserverMeasurementPlan(
        ground_digest=source.ground_digest,
        task_id=task_id,
        base_observers=base,
        offered_observers=offered,
        costs=tuple(sorted(cost_map.items())),
        max_total_cost=max_total_cost,
        status=status,
        selected_observers=selected,
        total_cost=cost,
        candidates=tuple(candidates),
        sufficiency=chosen_report,
    )


@dataclass(frozen=True, slots=True)
class TaskObserverAssessment:
    composition: ObserverComposition
    sufficiency: TaskSufficiencyReport
    transition_congruence: CongruenceReport

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema": "intelligent_emulation.task-observer-assessment.v1",
            "composition": self.composition.to_dict(),
            "sufficiency": self.sufficiency.to_dict(),
            "transition_congruence": self.transition_congruence.to_dict(),
            "reusable_state": self.transition_congruence.status == "congruent",
        }

    def verify(
        self, source: FiniteSystemGround, task_outputs: Mapping[str, Any],
    ) -> bool:
        try:
            expected = assess_composed_observer(
                source, self.composition.input_observers,
                observer_id=self.composition.observer_id,
                operator=self.composition.operator,
                task_id=self.sufficiency.task_id,
                task_outputs=task_outputs,
            )
        except (ModelError, TypeError, ValueError):
            return False
        return expected == self


def assess_composed_observer(
    source: FiniteSystemGround,
    input_observers: Sequence[str],
    *,
    observer_id: str,
    operator: str,
    task_id: str,
    task_outputs: Mapping[str, Any],
) -> TaskObserverAssessment:
    """Separate task-result sufficiency from reusable transition congruence."""
    composition = compose_observer(
        source, input_observers, observer_id=observer_id, operator=operator,
    )
    sufficiency = check_task_sufficiency(
        composition.ground, (observer_id,), task_id=task_id,
        task_outputs=task_outputs,
    )
    congruence = composition.ground.check_observer_congruence(observer_id)
    return TaskObserverAssessment(composition, sufficiency, congruence)
