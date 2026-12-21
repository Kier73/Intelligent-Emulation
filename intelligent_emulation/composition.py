"""Composition of observed transition bundles without losing evidence boundaries.

This module composes already-described transitions by digest continuity. It
does not execute operations or infer that a linked chain is semantically
correct. Optional evidence validation checks every step independently.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping, Sequence

from .interchange import InterchangeError, VerificationOutcome, VerificationRecord
from .kernel import digest
from .transition_evidence import TransitionEvidenceBundle


SCHEMA = "intelligent_emulation.composed-transition-bundle.v1"


class CompositionError(InterchangeError):
    """Discontinuous, incompatible, or insufficiently evidenced composition."""


@dataclass(frozen=True, slots=True)
class ComposedTransitionBundle:
    transitions: tuple[TransitionEvidenceBundle, ...]
    schema: str = SCHEMA

    def __post_init__(self) -> None:
        if self.schema != SCHEMA:
            raise CompositionError("unsupported composed transition schema")
        transitions = tuple(self.transitions)
        if len(transitions) < 2:
            raise CompositionError("composition requires at least two transitions")
        if any(not isinstance(item, TransitionEvidenceBundle) for item in transitions):
            raise CompositionError("composition requires TransitionEvidenceBundle values")
        target_id = transitions[0].target_id
        target_revision = transitions[0].target_revision
        for index, item in enumerate(transitions):
            if item.target_id != target_id:
                raise CompositionError(f"target identity changes at transition {index}")
            if item.target_revision != target_revision:
                raise CompositionError(f"target revision changes at transition {index}")
            if not item.observed_observation_digest:
                raise CompositionError(f"transition {index} has no observed outcome")
            if index and transitions[index - 1].observed_observation_digest != item.initial_observation_digest:
                raise CompositionError(
                    f"observation chain is discontinuous between transitions {index - 1} and {index}"
                )
        object.__setattr__(self, "transitions", transitions)

    @property
    def target_id(self) -> str:
        return self.transitions[0].target_id

    @property
    def target_revision(self) -> str:
        return self.transitions[0].target_revision

    @property
    def initial_observation_digest(self) -> str:
        return self.transitions[0].initial_observation_digest

    @property
    def final_observation_digest(self) -> str:
        return self.transitions[-1].observed_observation_digest

    @property
    def transition_bundle_digests(self) -> tuple[str, ...]:
        return tuple(item.bundle_digest for item in self.transitions)

    @property
    def claim_digests(self) -> tuple[str, ...]:
        return tuple(item.claim_digest for item in self.transitions)

    @property
    def operation_ids(self) -> tuple[str, ...]:
        return tuple(item.operation_id for item in self.transitions)

    @property
    def event_digests(self) -> tuple[str, ...]:
        return tuple(
            event_digest
            for item in self.transitions
            for event_digest in item.event_digests
        )

    def _body(self) -> dict[str, Any]:
        return {
            "schema": self.schema,
            "target_id": self.target_id,
            "target_revision": self.target_revision,
            "initial_observation_digest": self.initial_observation_digest,
            "final_observation_digest": self.final_observation_digest,
            "transition_bundle_digests": list(self.transition_bundle_digests),
            "claim_digests": list(self.claim_digests),
            "operation_ids": list(self.operation_ids),
            "event_digests": list(self.event_digests),
            "step_count": len(self.transitions),
            "composition_status": "linked-prediction-chain",
        }

    @property
    def composition_digest(self) -> str:
        return digest(self._body())

    def to_dict(self) -> dict[str, Any]:
        return {**self._body(), "composition_digest": self.composition_digest}

    def validate_evidence(
        self,
        evidence_by_bundle_digest: Mapping[
            str, tuple[Sequence[Any], Any, VerificationRecord | None]
        ],
        *,
        require_supported: bool = False,
    ) -> bool:
        """Validate every step's links; optionally require supported outcomes."""
        if not isinstance(evidence_by_bundle_digest, Mapping):
            raise CompositionError("evidence_by_bundle_digest must be a mapping")
        if type(require_supported) is not bool:
            raise CompositionError("require_supported must be a strict boolean")
        expected = set(self.transition_bundle_digests)
        supplied = set(evidence_by_bundle_digest)
        unknown = supplied - expected
        missing = expected - supplied
        if unknown:
            raise CompositionError("evidence supplied for unknown transition bundles")
        if missing:
            raise CompositionError("evidence missing for one or more transition bundles")

        for transition in self.transitions:
            entry = evidence_by_bundle_digest[transition.bundle_digest]
            if not isinstance(entry, Sequence) or isinstance(entry, (str, bytes)) or len(entry) != 3:
                raise CompositionError("each evidence entry must be (observations, model, verification)")
            observations, model, verification = entry
            transition.validate_links(observations, model, verification)
            if require_supported and (
                not isinstance(verification, VerificationRecord)
                or verification.outcome is not VerificationOutcome.SUPPORTED
            ):
                raise CompositionError(
                    "every composed transition requires a supported verification record"
                )
        return True


def compose_transition_bundles(
    transitions: Sequence[TransitionEvidenceBundle],
) -> ComposedTransitionBundle:
    """Compose a contiguous sequence of observed transition bundles."""
    if isinstance(transitions, (str, bytes)):
        raise CompositionError("transitions must be a sequence of transition bundles")
    return ComposedTransitionBundle(tuple(transitions))


__all__ = [
    "CompositionError",
    "ComposedTransitionBundle",
    "compose_transition_bundles",
]
