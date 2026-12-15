"""Finite, evidence-aware correspondence between different Ground abstractions.

The checker verifies a declared relation between states and a declared mapping
between actions. It is intentionally relational: one state may correspond to
several states at the other abstraction level. A successful result is a finite
strong-bisimulation-style witness over the declared relation/action scope, not
a claim about unmodelled states, actions, or behaviours.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Any

from .model import EvidenceStatus, FiniteSystemGround, ModelError


SCHEMA = "intelligent_emulation.ground-correspondence.v1"


def _plain(value: Any) -> Any:
    if hasattr(value, "items"):
        return {key: _plain(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(item) for item in value]
    return value


def _canonical(value: Any) -> bytes:
    try:
        return json.dumps(
            _plain(value), sort_keys=True, separators=(",", ":"),
            ensure_ascii=False, allow_nan=False,
        ).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise ModelError(f"correspondence value is not canonical JSON: {exc}") from exc


def _digest(value: Any) -> str:
    return hashlib.sha256(_canonical(value)).hexdigest()


@dataclass(frozen=True, slots=True)
class GroundCorrespondence:
    """A candidate relation and action map between two finite Grounds.

    state_pairs is a relation, not necessarily a function. action_map maps
    each listed source action to one target action; several source actions may
    map to the same target action. Observers are optional, but when supplied
    their values must be present and exactly equal for every related pair.

    By default the claim is scoped to the listed state pairs and action pairs.
    Set require_total_coverage to require every state in both Grounds to occur
    in the relation. No unlisted action is silently considered equivalent.
    """

    source: FiniteSystemGround
    target: FiniteSystemGround
    state_pairs: tuple[tuple[str, str], ...]
    action_map: tuple[tuple[str, str], ...] = ()
    source_observer: str | None = None
    target_observer: str | None = None
    require_total_coverage: bool = False
    scoped_action_map: tuple[tuple[str, str, str, str], ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.source, FiniteSystemGround):
            raise ModelError("source must be a FiniteSystemGround")
        if not isinstance(self.target, FiniteSystemGround):
            raise ModelError("target must be a FiniteSystemGround")
        pairs = tuple(tuple(pair) for pair in self.state_pairs)
        actions = tuple(tuple(pair) for pair in self.action_map)
        if not pairs or any(
            len(pair) != 2 or any(type(x) is not str or not x for x in pair)
            for pair in pairs
        ):
            raise ModelError("state_pairs must contain non-empty source/target pairs")
        if len(pairs) != len(set(pairs)):
            raise ModelError("state correspondence pairs must be unique")
        if any(left not in self.source.states or right not in self.target.states
               for left, right in pairs):
            raise ModelError("state correspondence references a state outside its Ground")
        scoped = tuple(tuple(item) for item in self.scoped_action_map)
        if bool(actions) == bool(scoped):
            raise ModelError(
                "provide either a global action_map or a scoped_action_map, but not both"
            )
        if any(
            len(pair) != 2 or any(type(x) is not str or not x for x in pair)
            for pair in actions
        ):
            raise ModelError("action_map must contain non-empty source/target action pairs")
        if len({left for left, _ in actions}) != len(actions):
            raise ModelError("each source action may have only one mapped target action")
        if any(left not in self.source.actions or right not in self.target.actions
               for left, right in actions):
            raise ModelError("action map references an action outside its Ground")
        if any(
            len(item) != 4 or any(type(x) is not str or not x for x in item)
            for item in scoped
        ):
            raise ModelError(
                "scoped_action_map entries must contain state/state/action/action identifiers"
            )
        if len(scoped) != len(set(scoped)):
            raise ModelError("scoped action obligations must be unique")
        relation = set(pairs)
        if any((left_state, right_state) not in relation
               for left_state, right_state, _, _ in scoped):
            raise ModelError("scoped action map references an unrelated state pair")
        scoped_source_keys = [
            (left_state, right_state, left_action)
            for left_state, right_state, left_action, _ in scoped
        ]
        if len(scoped_source_keys) != len(set(scoped_source_keys)):
            raise ModelError("each source action may map only once per related state pair")
        if any(left not in self.source.actions or right not in self.target.actions
               for _, _, left, right in scoped):
            raise ModelError("scoped action map references an action outside its Ground")
        if type(self.require_total_coverage) is not bool:
            raise ModelError("require_total_coverage must be boolean")
        if (self.source_observer is None) != (self.target_observer is None):
            raise ModelError("source and target observers must be supplied together")
        if self.source_observer is not None:
            if self.source_observer not in self.source.observations:
                raise ModelError("unknown source observer")
            if self.target_observer not in self.target.observations:
                raise ModelError("unknown target observer")
        if self.require_total_coverage:
            covered_source = {left for left, _ in pairs}
            covered_target = {right for _, right in pairs}
            if covered_source != set(self.source.states) or covered_target != set(self.target.states):
                raise ModelError("total coverage requires every state in both Grounds")
        object.__setattr__(self, "state_pairs", pairs)
        object.__setattr__(self, "action_map", actions)
        object.__setattr__(self, "scoped_action_map", scoped)

    @property
    def relation(self) -> frozenset[tuple[str, str]]:
        return frozenset(self.state_pairs)

    def actions_for_pair(self, source_state: str, target_state: str) -> tuple[tuple[str, str], ...]:
        """Return the declared action obligations for one related state pair."""
        if self.scoped_action_map:
            return tuple(
                (source_action, target_action)
                for left, right, source_action, target_action in self.scoped_action_map
                if (left, right) == (source_state, target_state)
            )
        return self.action_map

    @property
    def correspondence_digest(self) -> str:
        return _digest({
            "schema": SCHEMA,
            "source_ground_digest": self.source.ground_digest,
            "target_ground_digest": self.target.ground_digest,
            "state_pairs": [list(pair) for pair in self.state_pairs],
            "action_map": [list(pair) for pair in self.action_map],
            "scoped_action_map": [list(item) for item in self.scoped_action_map],
            "source_observer": self.source_observer,
            "target_observer": self.target_observer,
            "require_total_coverage": self.require_total_coverage,
        })


@dataclass(frozen=True, slots=True)
class CorrespondenceWitness:
    kind: str
    source_state: str
    target_state: str
    source_action: str
    target_action: str
    source_successors: tuple[str, ...] = ()
    target_successors: tuple[str, ...] = ()
    unmatched_source_successors: tuple[str, ...] = ()
    unmatched_target_successors: tuple[str, ...] = ()
    detail: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "source_state": self.source_state,
            "target_state": self.target_state,
            "source_action": self.source_action,
            "target_action": self.target_action,
            "source_successors": list(self.source_successors),
            "target_successors": list(self.target_successors),
            "unmatched_source_successors": list(self.unmatched_source_successors),
            "unmatched_target_successors": list(self.unmatched_target_successors),
            "detail": self.detail,
        }


@dataclass(frozen=True, slots=True)
class CorrespondenceReport:
    status: str
    correspondence_digest: str
    source_ground_digest: str
    target_ground_digest: str
    checked_state_pairs: int
    checked_action_pairs: int
    unknown_obligations: tuple[str, ...]
    conflicts: tuple[str, ...]
    witnesses: tuple[CorrespondenceWitness, ...]
    scope: str = "finite-declared-ground-pairs-and-mapped-actions"

    @property
    def is_equivalent(self) -> bool:
        return self.status == "equivalent"

    def payload(self) -> dict[str, Any]:
        return {
            "schema": "intelligent_emulation.correspondence-report.v1",
            "status": self.status,
            "correspondence_digest": self.correspondence_digest,
            "source_ground_digest": self.source_ground_digest,
            "target_ground_digest": self.target_ground_digest,
            "checked_state_pairs": self.checked_state_pairs,
            "checked_action_pairs": self.checked_action_pairs,
            "unknown_obligations": list(self.unknown_obligations),
            "conflicts": list(self.conflicts),
            "witnesses": [w.to_dict() for w in self.witnesses],
            "scope": self.scope,
        }

    @property
    def report_digest(self) -> str:
        return _digest(self.payload())

    def verify_integrity(self, expected_digest: str) -> bool:
        """Verify this report against a separately retained report digest."""
        return type(expected_digest) is str and self.report_digest == expected_digest

    def to_dict(self) -> dict[str, Any]:
        result = self.payload()
        result["report_digest"] = self.report_digest
        return result


def _row(ground: FiniteSystemGround, state: str, action: str):
    supported: list[str] = []
    unknown: list[str] = []
    conflicts: list[str] = []
    for successor in ground.states:
        evidence = ground.edge_evidence(state, action, successor)
        if evidence.status is EvidenceStatus.SUPPORT_ONLY:
            supported.append(successor)
        elif evidence.status is EvidenceStatus.NEITHER:
            unknown.append(successor)
        elif evidence.status is EvidenceStatus.CONFLICT:
            conflicts.append(successor)
    return tuple(supported), tuple(unknown), tuple(conflicts)


def verify_correspondence(candidate: GroundCorrespondence) -> CorrespondenceReport:
    """Check observation preservation and two-way successor matching.

    For each related state pair and mapped action, every supported transition
    on either side must have a related supported transition on the other side.
    This is a finite strong-bisimulation-style condition. If either row has
    unknown edges, an apparent mismatch is not decisive. Conflicts are never
    treated as either support or refutation.
    """
    if not isinstance(candidate, GroundCorrespondence):
        raise TypeError("candidate must be a GroundCorrespondence")

    unknown: list[str] = []
    conflicts: list[str] = []
    witnesses: list[CorrespondenceWitness] = []
    relation = candidate.relation

    if candidate.source_observer is not None:
        for left, right in candidate.state_pairs:
            left_values = candidate.source.observations[candidate.source_observer]
            right_values = candidate.target.observations[candidate.target_observer]
            if left not in left_values or right not in right_values:
                unknown.append(f"observation:{left}~{right}")
            elif _canonical(left_values[left]) != _canonical(right_values[right]):
                witnesses.append(CorrespondenceWitness(
                    kind="observation_mismatch",
                    source_state=left, target_state=right,
                    source_action="", target_action="",
                    detail="related states have different declared observer values",
                ))

    checked_actions = 0
    for left, right in candidate.state_pairs:
        for source_action, target_action in candidate.actions_for_pair(left, right):
            checked_actions += 1
            obligation = f"{left}~{right} under {source_action}->{target_action}"
            left_supported, left_unknown, left_conflicts = _row(
                candidate.source, left, source_action
            )
            right_supported, right_unknown, right_conflicts = _row(
                candidate.target, right, target_action
            )
            if left_conflicts or right_conflicts:
                conflicts.append(obligation)
                continue
            if left_unknown or right_unknown:
                unknown.append(obligation)
                continue

            unmatched_left = tuple(
                successor for successor in left_supported
                if not any((successor, other) in relation for other in right_supported)
            )
            unmatched_right = tuple(
                successor for successor in right_supported
                if not any((other, successor) in relation for other in left_supported)
            )
            if unmatched_left or unmatched_right:
                witnesses.append(CorrespondenceWitness(
                    kind="transition_mismatch",
                    source_state=left, target_state=right,
                    source_action=source_action, target_action=target_action,
                    source_successors=left_supported,
                    target_successors=right_supported,
                    unmatched_source_successors=unmatched_left,
                    unmatched_target_successors=unmatched_right,
                    detail="a supported successor has no related supported match",
                ))

    if witnesses:
        status = "not_equivalent"
    elif conflicts:
        status = "conflicted"
    elif unknown:
        status = "indeterminate"
    else:
        status = "equivalent"

    return CorrespondenceReport(
        status=status,
        correspondence_digest=candidate.correspondence_digest,
        source_ground_digest=candidate.source.ground_digest,
        target_ground_digest=candidate.target.ground_digest,
        checked_state_pairs=len(candidate.state_pairs),
        checked_action_pairs=checked_actions,
        unknown_obligations=tuple(unknown),
        conflicts=tuple(conflicts),
        witnesses=tuple(witnesses),
        scope=(
            "finite-declared-ground-pairs-and-state-scoped-actions"
            if candidate.scoped_action_map
            else "finite-declared-ground-pairs-and-mapped-actions"
        ),
    )
