"""Observer-relative finite system grounds and evidence-aware quotient checks.

This module is a dependency-free reference model for the wider Intelligent
Emulation programme. It does not claim universal system inference. It makes a
finite declared state/action universe, partial transition evidence, and
observer projections explicit so abstraction claims can be tested.

A transition edge carries independent positive and negative evidence:
  (False, False): unknown
  (True, False): supported
  (False, True): refuted
  (True, True): conflict

An open-world ground never treats an unrecorded edge as false. A closed-world
ground makes that assumption explicit and applies only inside its finite
declared universe.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from enum import Enum
from types import MappingProxyType
from typing import Any, Mapping


SCHEMA = "intelligent_emulation.finite-ground.v1"


class ModelError(ValueError):
    """A finite ground, observer, or evidence record is malformed."""


def _canonical(value: Any) -> bytes:
    try:
        return json.dumps(
            value, sort_keys=True, separators=(",", ":"),
            ensure_ascii=False, allow_nan=False,
        ).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise ModelError(f"value is not canonical JSON: {exc}") from exc


def _digest(value: Any) -> str:
    return hashlib.sha256(_canonical(value)).hexdigest()


def _freeze(value: Any) -> Any:
    if isinstance(value, Mapping):
        if any(type(key) is not str for key in value):
            raise ModelError("model mapping keys must be strings")
        return MappingProxyType({key: _freeze(v) for key, v in value.items()})
    if isinstance(value, (list, tuple)):
        return tuple(_freeze(v) for v in value)
    if value is None or type(value) in (str, int, float, bool):
        return value
    raise ModelError(f"unsupported model value: {type(value).__name__}")


def _thaw(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {k: _thaw(v) for k, v in value.items()}
    if isinstance(value, tuple):
        return [_thaw(v) for v in value]
    return value


class EvidenceStatus(str, Enum):
    NEITHER = "neither"
    SUPPORT_ONLY = "support_only"
    REFUTATION_ONLY = "refutation_only"
    CONFLICT = "conflict"


@dataclass(frozen=True, slots=True)
class Evidence:
    """Independent positive and negative evidence for one proposition."""

    supports: bool = False
    refutes: bool = False

    def __post_init__(self) -> None:
        if type(self.supports) is not bool or type(self.refutes) is not bool:
            raise ModelError("evidence coordinates must be exact booleans")

    @classmethod
    def unknown(cls) -> "Evidence":
        return cls(False, False)

    @classmethod
    def conflict(cls) -> "Evidence":
        return cls(True, True)

    @property
    def status(self) -> EvidenceStatus:
        if self.supports and self.refutes:
            return EvidenceStatus.CONFLICT
        if self.supports:
            return EvidenceStatus.SUPPORT_ONLY
        if self.refutes:
            return EvidenceStatus.REFUTATION_ONLY
        return EvidenceStatus.NEITHER

    def join(self, other: "Evidence") -> "Evidence":
        """Accumulate evidence without erasing contradiction."""
        if not isinstance(other, Evidence):
            raise TypeError("other must be Evidence")
        return Evidence(self.supports or other.supports, self.refutes or other.refutes)

    def to_dict(self) -> dict[str, bool]:
        return {"supports": self.supports, "refutes": self.refutes}


@dataclass(frozen=True, slots=True)
class TransitionEvidence:
    source: str
    action: str
    target: str
    evidence: Evidence = Evidence()

    def __post_init__(self) -> None:
        for value, label in (
            (self.source, "source"), (self.action, "action"),
            (self.target, "target"),
        ):
            if type(value) is not str or not value.strip():
                raise ModelError(f"transition {label} must be non-empty text")
        if not isinstance(self.evidence, Evidence):
            raise ModelError("transition evidence must be Evidence")

    def to_dict(self) -> dict[str, Any]:
        return {
            "source": self.source, "action": self.action,
            "target": self.target, "evidence": self.evidence.to_dict(),
        }


@dataclass(frozen=True, slots=True)
class CongruenceWitness:
    left_state: str
    right_state: str
    action: str
    left_successor_classes: tuple[str, ...]
    right_successor_classes: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "left_state": self.left_state,
            "right_state": self.right_state,
            "action": self.action,
            "left_successor_classes": list(self.left_successor_classes),
            "right_successor_classes": list(self.right_successor_classes),
        }


@dataclass(frozen=True, slots=True)
class CongruenceReport:
    observer_id: str
    status: str
    checked_pairs: int
    checked_actions: int
    unknown_obligations: tuple[str, ...]
    conflicts: tuple[str, ...]
    witnesses: tuple[CongruenceWitness, ...]
    scope: str = "finite-declared-states-actions-observations"

    @property
    def is_congruence(self) -> bool:
        return self.status == "congruent"

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema": "intelligent_emulation.observer-congruence-report.v1",
            "observer_id": self.observer_id,
            "status": self.status,
            "checked_pairs": self.checked_pairs,
            "checked_actions": self.checked_actions,
            "unknown_obligations": list(self.unknown_obligations),
            "conflicts": list(self.conflicts),
            "witnesses": [w.to_dict() for w in self.witnesses],
            "scope": self.scope,
        }


@dataclass(frozen=True, slots=True)
class FiniteSystemGround:
    """Finite system hypothesis with explicit observation and evidence scope.

    observations[observer_id][state_id] is that observer's output for a state.
    Missing observations remain state-distinct, preventing accidental
    quotienting from absent data.

    If closed_world is false, absent transition edges remain unknown except
    for explicitly complete (state, action) rows. If true, all rows are
    complete and absent edges are refuted inside this finite universe.
    """

    ground_id: str
    revision: str
    states: tuple[str, ...]
    actions: tuple[str, ...]
    transitions: tuple[TransitionEvidence, ...]
    observations: Mapping[str, Mapping[str, Any]]
    closed_world: bool = False
    schema: str = SCHEMA
    complete_rows: tuple[tuple[str, str], ...] = ()

    def __post_init__(self) -> None:
        if self.schema != SCHEMA:
            raise ModelError(f"unsupported ground schema: {self.schema}")
        if type(self.ground_id) is not str or not self.ground_id.strip():
            raise ModelError("ground_id must be non-empty")
        if type(self.revision) is not str or not self.revision.strip():
            raise ModelError("revision must be non-empty")
        if type(self.closed_world) is not bool:
            raise ModelError("closed_world must be boolean")
        states = tuple(self.states)
        actions = tuple(self.actions)
        if not states or any(type(x) is not str or not x.strip() for x in states):
            raise ModelError("states must be non-empty state identifiers")
        if len(states) != len(set(states)):
            raise ModelError("state identifiers must be unique")
        if any(type(x) is not str or not x.strip() for x in actions):
            raise ModelError("actions must be non-empty identifiers")
        if len(actions) != len(set(actions)):
            raise ModelError("action identifiers must be unique")
        if not isinstance(self.observations, Mapping) or not self.observations:
            raise ModelError("at least one observer projection is required")

        frozen_observations: dict[str, Mapping[str, Any]] = {}
        for observer_id, projection in self.observations.items():
            if type(observer_id) is not str or not observer_id.strip():
                raise ModelError("observer identifiers must be non-empty")
            if not isinstance(projection, Mapping):
                raise ModelError(f"observer {observer_id!r} projection must be a mapping")
            if set(projection) - set(states):
                raise ModelError(f"observer {observer_id!r} references unknown states")
            frozen_observations[observer_id] = _freeze(projection)

        complete_rows = tuple(tuple(row) for row in self.complete_rows)
        if any(
            len(row) != 2 or any(type(value) is not str or not value.strip() for value in row)
            for row in complete_rows
        ):
            raise ModelError("complete_rows must contain non-empty (state, action) pairs")
        if len(complete_rows) != len(set(complete_rows)):
            raise ModelError("complete_rows must be unique")
        if any(state not in states or action not in actions for state, action in complete_rows):
            raise ModelError("complete_rows references a state or action outside the Ground")

        transitions = tuple(self.transitions)
        seen: set[tuple[str, str, str]] = set()
        for edge in transitions:
            if not isinstance(edge, TransitionEvidence):
                raise ModelError("transitions must contain TransitionEvidence records")
            if edge.source not in states or edge.target not in states:
                raise ModelError("transition references a state outside the declared universe")
            if edge.action not in actions:
                raise ModelError("transition references an undeclared action")
            key = (edge.source, edge.action, edge.target)
            if key in seen:
                raise ModelError(f"duplicate transition evidence record: {key!r}")
            seen.add(key)

        object.__setattr__(self, "states", states)
        object.__setattr__(self, "actions", actions)
        object.__setattr__(self, "transitions", transitions)
        object.__setattr__(self, "complete_rows", complete_rows)
        object.__setattr__(self, "observations", MappingProxyType(frozen_observations))
        _canonical(self.to_dict())

    @property
    def transition_index(self) -> Mapping[tuple[str, str, str], Evidence]:
        return MappingProxyType({
            (edge.source, edge.action, edge.target): edge.evidence
            for edge in self.transitions
        })

    def row_is_complete(self, source: str, action: str) -> bool:
        """Whether every possible target in this declared row has been decided."""
        if source not in self.states or action not in self.actions:
            raise ModelError("row query is outside the declared ground")
        return self.closed_world or (source, action) in self.complete_rows

    @property
    def fully_specified(self) -> bool:
        """Whether every declared state/action row is complete."""
        return all(self.row_is_complete(state, action)
                   for state in self.states for action in self.actions)

    def edge_evidence(self, source: str, action: str, target: str) -> Evidence:
        if source not in self.states or target not in self.states or action not in self.actions:
            raise ModelError("edge query is outside the declared ground")
        found = self.transition_index.get((source, action, target))
        if found is not None:
            return found
        return Evidence(refutes=True) if self.row_is_complete(source, action) else Evidence.unknown()

    def observation_key(self, observer_id: str, state: str) -> str:
        if observer_id not in self.observations:
            raise ModelError(f"unknown observer: {observer_id}")
        if state not in self.states:
            raise ModelError(f"unknown state: {state}")
        projection = self.observations[observer_id]
        if state not in projection:
            return "unobserved:" + state
        encoded = _canonical(_thaw(projection[state])).decode("utf-8")
        return "observed:" + encoded

    def observer_partition(self, observer_id: str) -> tuple[tuple[str, ...], ...]:
        """Return the state partition induced by one observer's observations."""
        groups: dict[str, list[str]] = {}
        for state in self.states:
            groups.setdefault(self.observation_key(observer_id, state), []).append(state)
        return tuple(tuple(group) for group in groups.values())

    def check_observer_congruence(self, observer_id: str) -> CongruenceReport:
        """Check whether the finite observational quotient is transition-stable.

        For each pair of observationally equivalent source states and each
        action, positively supported successor observation classes must match.
        Every candidate edge in both rows must be decided before congruence
        can be certified. Conflicts remain explicit.
        """
        partition = self.observer_partition(observer_id)
        class_of = {state: self.observation_key(observer_id, state) for state in self.states}
        witnesses: list[CongruenceWitness] = []
        unknown: list[str] = []
        conflicts: list[str] = []
        checked_pairs = 0
        checked_actions = 0

        for block in partition:
            if len(block) < 2:
                continue
            representative = block[0]
            for other in block[1:]:
                checked_pairs += 1
                for action in self.actions:
                    checked_actions += 1
                    rows: list[set[str]] = []
                    row_unknown = False
                    row_conflict = False
                    for source in (representative, other):
                        successor_classes: set[str] = set()
                        for target in self.states:
                            evidence = self.edge_evidence(source, action, target)
                            if evidence.status == EvidenceStatus.CONFLICT:
                                row_conflict = True
                            elif evidence.status == EvidenceStatus.NEITHER:
                                row_unknown = True
                            elif evidence.status == EvidenceStatus.SUPPORT_ONLY:
                                successor_classes.add(class_of[target])
                        rows.append(successor_classes)
                    obligation = f"{representative}~{other} under {action}"
                    if row_conflict:
                        conflicts.append(obligation)
                    if row_unknown:
                        unknown.append(obligation)
                    # An apparent successor-set mismatch is not decisive when
                    # either row is incomplete: unknown edges may still add
                    # the missing observer classes. Only complete, conflict-
                    # free rows can yield a counterexample witness.
                    if not row_unknown and not row_conflict and rows[0] != rows[1]:
                        witnesses.append(CongruenceWitness(
                            representative, other, action,
                            tuple(sorted(rows[0])), tuple(sorted(rows[1])),
                        ))

        if witnesses:
            status = "not_congruent"
        elif conflicts:
            status = "conflicted"
        elif unknown:
            status = "indeterminate"
        else:
            status = "congruent"

        return CongruenceReport(
            observer_id=observer_id, status=status,
            checked_pairs=checked_pairs, checked_actions=checked_actions,
            unknown_obligations=tuple(unknown), conflicts=tuple(conflicts),
            witnesses=tuple(witnesses),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema": self.schema,
            "ground_id": self.ground_id,
            "revision": self.revision,
            "states": list(self.states),
            "actions": list(self.actions),
            "transitions": [edge.to_dict() for edge in self.transitions],
            "observations": {
                observer: _thaw(projection)
                for observer, projection in self.observations.items()
            },
            "closed_world": self.closed_world,
            "complete_rows": [list(row) for row in self.complete_rows],
        }

    @property
    def ground_digest(self) -> str:
        return _digest(self.to_dict())

    @classmethod
    def from_dict(cls, document: Mapping[str, Any]) -> "FiniteSystemGround":
        if not isinstance(document, Mapping):
            raise ModelError("ground document must be a mapping")
        edges = []
        for row in document.get("transitions", ()):
            if not isinstance(row, Mapping) or not isinstance(row.get("evidence"), Mapping):
                raise ModelError("malformed transition evidence row")
            ev = row["evidence"]
            edges.append(TransitionEvidence(
                source=row.get("source", ""), action=row.get("action", ""),
                target=row.get("target", ""),
                evidence=Evidence(ev.get("supports", False), ev.get("refutes", False)),
            ))
        return cls(
            schema=document.get("schema", ""),
            ground_id=document.get("ground_id", ""),
            revision=document.get("revision", ""),
            states=tuple(document.get("states", ())),
            actions=tuple(document.get("actions", ())),
            transitions=tuple(edges),
            observations=document.get("observations", {}),
            closed_world=document.get("closed_world", False),
            complete_rows=tuple(tuple(row) for row in document.get("complete_rows", ())),
        )
