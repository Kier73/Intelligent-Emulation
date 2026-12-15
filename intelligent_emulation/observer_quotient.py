"""Exact observer-relative minimization for complete finite deterministic Grounds.

This is a dependency-free adaptation of Structural Vision's finite future-
observation quotient idea. It admits only complete deterministic transition
rows, refines present-observation classes by successor classes, and rechecks
the resulting many-to-one state relation with the Ground correspondence
verifier. Partial and nondeterministic Grounds are refused, not flattened.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, Mapping

from .correspondence import CorrespondenceReport, GroundCorrespondence, verify_correspondence
from .model import EvidenceStatus, FiniteSystemGround, ModelError, TransitionEvidence, Evidence


class ObserverGroundQuotientRefused(ValueError):
    """The requested Ground does not satisfy exact quotient preconditions."""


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
        raise ModelError(f"observer quotient input is not canonical JSON: {exc}") from exc


def _digest(value: Any) -> str:
    return hashlib.sha256(_canonical(value)).hexdigest()


@dataclass(frozen=True, slots=True)
class ObserverGroundQuotient:
    """A minimized Ground and its replayable source-state relation."""

    source_ground_digest: str
    observer_id: str
    ground: FiniteSystemGround
    state_to_class: Mapping[str, str]
    representatives: Mapping[str, str]
    refinement_rounds: int
    correspondence: CorrespondenceReport

    def __post_init__(self) -> None:
        object.__setattr__(self, "state_to_class", MappingProxyType(dict(self.state_to_class)))
        object.__setattr__(self, "representatives", MappingProxyType(dict(self.representatives)))

    @property
    def state_count(self) -> int:
        return len(self.ground.states)

    @property
    def reduction(self) -> int:
        return len(self.state_to_class) - self.state_count

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema": "intelligent_emulation.observer-ground-quotient.v1",
            "source_ground_digest": self.source_ground_digest,
            "observer_id": self.observer_id,
            "quotient_ground": self.ground.to_dict(),
            "quotient_ground_digest": self.ground.ground_digest,
            "state_to_class": dict(self.state_to_class),
            "representatives": dict(self.representatives),
            "refinement_rounds": self.refinement_rounds,
            "correspondence": self.correspondence.to_dict(),
        }

    def verify(self, source: FiniteSystemGround) -> bool:
        """Rebuild the quotient and independently replay its correspondence."""
        if not isinstance(source, FiniteSystemGround):
            return False
        if source.ground_digest != self.source_ground_digest:
            return False
        try:
            expected = minimize_observer_ground(source, observer_id=self.observer_id)
        except (ModelError, ObserverGroundQuotientRefused, RuntimeError, ValueError):
            return False
        return (
            expected.ground.ground_digest == self.ground.ground_digest
            and dict(expected.state_to_class) == dict(self.state_to_class)
            and dict(expected.representatives) == dict(self.representatives)
            and expected.refinement_rounds == self.refinement_rounds
            and expected.correspondence.report_digest == self.correspondence.report_digest
        )


def minimize_observer_ground(
    source: FiniteSystemGround,
    *,
    observer_id: str,
) -> ObserverGroundQuotient:
    """Construct the coarsest exact future-observation quotient for one observer.

    The source must have a total deterministic successor for every declared
    state/action pair, and every selected observer value must be present.
    """
    if not isinstance(source, FiniteSystemGround):
        raise TypeError("source must be a FiniteSystemGround")
    if type(observer_id) is not str or not observer_id.strip():
        raise ModelError("observer_id must be non-empty text")
    if observer_id not in source.observations:
        raise ModelError(f"unknown observer: {observer_id}")
    if not source.actions:
        raise ObserverGroundQuotientRefused("exact quotient requires at least one declared action")
    projection = source.observations[observer_id]
    if set(projection) != set(source.states):
        raise ObserverGroundQuotientRefused(
            "exact quotient requires an observation value for every source state"
        )

    successors: dict[tuple[str, str], str] = {}
    for state in source.states:
        for action in source.actions:
            if not source.row_is_complete(state, action):
                raise ObserverGroundQuotientRefused(
                    f"state/action row {state!r}/{action!r} is incomplete"
                )
            supported: list[str] = []
            for target in source.states:
                status = source.edge_evidence(state, action, target).status
                if status is EvidenceStatus.SUPPORT_ONLY:
                    supported.append(target)
                elif status is EvidenceStatus.CONFLICT:
                    raise ObserverGroundQuotientRefused(
                        f"state/action row {state!r}/{action!r} contains conflicting evidence"
                    )
                elif status is EvidenceStatus.NEITHER:
                    raise ObserverGroundQuotientRefused(
                        f"state/action row {state!r}/{action!r} contains an unknown edge"
                    )
            if len(supported) != 1:
                raise ObserverGroundQuotientRefused(
                    f"state/action row {state!r}/{action!r} must have exactly one supported successor"
                )
            successors[(state, action)] = supported[0]

    observation_keys = {state: _canonical(projection[state]) for state in source.states}
    labels_by_observation: dict[bytes, int] = {}
    labels: dict[str, int] = {}
    for state in source.states:
        key = observation_keys[state]
        if key not in labels_by_observation:
            labels_by_observation[key] = len(labels_by_observation)
        labels[state] = labels_by_observation[key]

    refinement_rounds = 0
    while True:
        signature_labels: dict[tuple[bytes, tuple[int, ...]], int] = {}
        refined: dict[str, int] = {}
        for state in source.states:
            signature = (
                observation_keys[state],
                tuple(labels[successors[(state, action)]] for action in source.actions),
            )
            if signature not in signature_labels:
                signature_labels[signature] = len(signature_labels)
            refined[state] = signature_labels[signature]
        refinement_rounds += 1
        if refined == labels:
            break
        labels = refined

    class_count = len(set(labels.values()))
    class_ids = {index: f"q{index}" for index in range(class_count)}
    state_to_class = {state: class_ids[labels[state]] for state in source.states}
    representatives: dict[str, str] = {}
    for state in source.states:
        representatives.setdefault(state_to_class[state], state)

    quotient_states = tuple(class_ids[index] for index in range(class_count))
    quotient_transitions: list[TransitionEvidence] = []
    quotient_observations: dict[str, Any] = {}
    for class_id in quotient_states:
        representative = representatives[class_id]
        quotient_observations[class_id] = _plain(projection[representative])
        for action in source.actions:
            target_class = state_to_class[successors[(representative, action)]]
            quotient_transitions.append(
                TransitionEvidence(
                    source=class_id, action=action, target=target_class,
                    evidence=Evidence(supports=True),
                )
            )

    quotient_revision = _digest({
        "source_ground_digest": source.ground_digest,
        "observer_id": observer_id,
        "state_to_class": state_to_class,
        "representatives": representatives,
        "refinement_rounds": refinement_rounds,
    })
    quotient_ground = FiniteSystemGround(
        ground_id=f"{source.ground_id}:observer-quotient:{observer_id}",
        revision=quotient_revision,
        states=quotient_states,
        actions=source.actions,
        transitions=tuple(quotient_transitions),
        observations={observer_id: quotient_observations},
        closed_world=True,
    )

    candidate = GroundCorrespondence(
        source=source,
        target=quotient_ground,
        state_pairs=tuple((state, state_to_class[state]) for state in source.states),
        action_map=tuple((action, action) for action in source.actions),
        source_observer=observer_id,
        target_observer=observer_id,
        require_total_coverage=True,
    )
    correspondence = verify_correspondence(candidate)
    if correspondence.status != "equivalent":
        raise RuntimeError(
            "constructed observer quotient failed its source correspondence check: "
            f"{correspondence.status}"
        )

    return ObserverGroundQuotient(
        source_ground_digest=source.ground_digest,
        observer_id=observer_id,
        ground=quotient_ground,
        state_to_class=state_to_class,
        representatives=representatives,
        refinement_rounds=refinement_rounds,
        correspondence=correspondence,
    )
