"""Evidence-linked transition bundles for cross-realizer validation.

A bundle joins an observed starting point, a candidate model, a prediction,
an optional observed outcome, event receipts, and an independent verification
record. It preserves the distinction between observations and predictions:
the bundle can link them, but cannot turn a prediction into an observation or
make a digest authenticate its producer.
"""
from __future__ import annotations

import copy
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, Mapping, Sequence

from .interchange import (
    InterchangeError, ModelEnvelope, ObservationEnvelope, VerificationRecord,
)
from .kernel import canonical_bytes, digest


SCHEMA = "intelligent_emulation.transition-evidence-bundle.v1"
_SHA256_LENGTH = 64


def _text(value: Any, label: str) -> str:
    if type(value) is not str or not value.strip():
        raise InterchangeError(f"{label} must be non-empty text")
    return value


def _sha256(value: Any, label: str, *, optional: bool = False) -> str:
    if optional and value == "":
        return ""
    if (
        type(value) is not str
        or len(value) != _SHA256_LENGTH
        or any(char not in "0123456789abcdef" for char in value)
    ):
        raise InterchangeError(f"{label} must be a lowercase SHA-256 digest")
    return value


def _freeze(value: Any, label: str) -> Any:
    if isinstance(value, Mapping):
        if any(type(key) is not str for key in value):
            raise InterchangeError(f"{label} mapping keys must be strings")
        return MappingProxyType({
            key: _freeze(item, label) for key, item in value.items()
        })
    if isinstance(value, (list, tuple)):
        return tuple(_freeze(item, label) for item in value)
    try:
        canonical_bytes(value)
    except (TypeError, ValueError) as exc:
        raise InterchangeError(
            f"{label} must contain canonical JSON values: {exc}"
        ) from exc
    return copy.deepcopy(value)


def _thaw(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {key: _thaw(item) for key, item in value.items()}
    if isinstance(value, tuple):
        return [_thaw(item) for item in value]
    return copy.deepcopy(value)


def _digest_tuple(values: Sequence[str], label: str) -> tuple[str, ...]:
    result = tuple(values)
    for value in result:
        _sha256(value, label)
    if len(result) != len(set(result)):
        raise InterchangeError(f"{label} must be unique")
    return result


@dataclass(frozen=True, slots=True)
class TransitionEvidenceBundle:
    """A portable, digest-linked record of one predicted transition.

    `claim_digest` identifies the prediction claim independently of its
    eventual observation and verification. `bundle_digest` identifies the
    complete evidence bundle, including any later observation and verifier
    record. This avoids circular verification references.
    """

    target_id: str
    target_revision: str
    operation_id: str
    operation_inputs: Mapping[str, Any]
    initial_observation_digest: str
    model_digest: str
    predicted_output: Any
    scope: Mapping[str, Any]
    assumptions: tuple[str, ...] = ()
    observed_observation_digest: str = ""
    event_digests: tuple[str, ...] = ()
    verification_record_digest: str = ""
    schema: str = SCHEMA

    def __post_init__(self) -> None:
        if self.schema != SCHEMA:
            raise InterchangeError(f"unsupported transition bundle schema: {self.schema}")
        for value, label in (
            (self.target_id, "target_id"),
            (self.target_revision, "target_revision"),
            (self.operation_id, "operation_id"),
        ):
            _text(value, label)
        _sha256(self.initial_observation_digest, "initial_observation_digest")
        _sha256(self.model_digest, "model_digest")
        _sha256(
            self.observed_observation_digest, "observed_observation_digest",
            optional=True,
        )
        _sha256(
            self.verification_record_digest, "verification_record_digest",
            optional=True,
        )
        if not isinstance(self.operation_inputs, Mapping):
            raise InterchangeError("operation_inputs must be a mapping")
        if not isinstance(self.scope, Mapping) or not self.scope:
            raise InterchangeError("scope must be a non-empty mapping")
        assumptions = tuple(self.assumptions)
        if any(type(item) is not str or not item.strip() for item in assumptions):
            raise InterchangeError("assumptions must be non-empty text entries")
        if len(assumptions) != len(set(assumptions)):
            raise InterchangeError("assumptions must be unique")
        events = _digest_tuple(self.event_digests, "event_digests")
        object.__setattr__(
            self, "operation_inputs", _freeze(self.operation_inputs, "operation_inputs")
        )
        object.__setattr__(self, "predicted_output", _freeze(self.predicted_output, "predicted_output"))
        object.__setattr__(self, "scope", _freeze(self.scope, "scope"))
        object.__setattr__(self, "assumptions", assumptions)
        object.__setattr__(self, "event_digests", events)
        canonical_bytes(self.to_dict())

    @property
    def predicted_output_digest(self) -> str:
        return digest(_thaw(self.predicted_output))

    def claim_payload(self) -> dict[str, Any]:
        """Return the immutable claim payload a verifier is asked to assess."""
        return {
            "schema": self.schema,
            "target_id": self.target_id,
            "target_revision": self.target_revision,
            "operation_id": self.operation_id,
            "operation_inputs": _thaw(self.operation_inputs),
            "initial_observation_digest": self.initial_observation_digest,
            "model_digest": self.model_digest,
            "predicted_output_digest": self.predicted_output_digest,
            "scope": _thaw(self.scope),
            "assumptions": list(self.assumptions),
        }

    @property
    def claim_digest(self) -> str:
        return digest(self.claim_payload())

    def to_dict(self) -> dict[str, Any]:
        return {
            **self.claim_payload(),
            "predicted_output": _thaw(self.predicted_output),
            "observed_observation_digest": self.observed_observation_digest,
            "event_digests": list(self.event_digests),
            "verification_record_digest": self.verification_record_digest,
        }

    @classmethod
    def from_dict(cls, document: Mapping[str, Any]) -> "TransitionEvidenceBundle":
        if not isinstance(document, Mapping):
            raise InterchangeError("transition bundle document must be a mapping")
        return cls(
            schema=document.get("schema", ""),
            target_id=document.get("target_id", ""),
            target_revision=document.get("target_revision", ""),
            operation_id=document.get("operation_id", ""),
            operation_inputs=document.get("operation_inputs", {}),
            initial_observation_digest=document.get("initial_observation_digest", ""),
            model_digest=document.get("model_digest", ""),
            predicted_output=document.get("predicted_output"),
            scope=document.get("scope", {}),
            assumptions=tuple(document.get("assumptions", ())),
            observed_observation_digest=document.get("observed_observation_digest", ""),
            event_digests=tuple(document.get("event_digests", ())),
            verification_record_digest=document.get("verification_record_digest", ""),
        )

    @property
    def bundle_digest(self) -> str:
        return digest(self.to_dict())

    def validate_links(
        self,
        observations: Sequence[ObservationEnvelope],
        model: ModelEnvelope,
        verification: VerificationRecord | None = None,
    ) -> bool:
        """Validate referenced envelopes and the independent verifier's evidence.

        The caller supplies the actual envelopes. A successful return means
        their identities and digest links are internally consistent; it does
        not authenticate their issuers or prove that the verifier is honest.
        """
        if not isinstance(model, ModelEnvelope):
            raise InterchangeError("model must be a ModelEnvelope")
        if model.model_digest != self.model_digest:
            raise InterchangeError("model digest does not match transition bundle")
        if model.target_id != self.target_id:
            raise InterchangeError("model target does not match transition bundle")

        by_digest: dict[str, ObservationEnvelope] = {}
        for observation in observations:
            if not isinstance(observation, ObservationEnvelope):
                raise InterchangeError("observations must contain ObservationEnvelope values")
            by_digest[observation.observation_digest] = observation

        initial = by_digest.get(self.initial_observation_digest)
        if initial is None:
            raise InterchangeError("initial observation is missing from supplied evidence")
        if initial.target_id != self.target_id:
            raise InterchangeError("initial observation target does not match transition bundle")

        required_evidence = {
            self.initial_observation_digest,
            self.model_digest,
            *self.event_digests,
        }
        if self.observed_observation_digest:
            observed = by_digest.get(self.observed_observation_digest)
            if observed is None:
                raise InterchangeError("observed outcome is missing from supplied evidence")
            if observed.target_id != self.target_id:
                raise InterchangeError("observed outcome target does not match transition bundle")
            required_evidence.add(self.observed_observation_digest)

        if verification is None:
            if self.verification_record_digest:
                raise InterchangeError("verification record is required by bundle")
            return True
        if not isinstance(verification, VerificationRecord):
            raise InterchangeError("verification must be a VerificationRecord")
        if not self.verification_record_digest:
            raise InterchangeError("bundle does not reference the supplied verification record")
        if verification.record_digest != self.verification_record_digest:
            raise InterchangeError("verification record digest does not match transition bundle")
        if verification.subject_digest != self.claim_digest:
            raise InterchangeError("verification subject does not match transition claim")
        missing = required_evidence - set(verification.evidence_digests)
        if missing:
            raise InterchangeError(
                "verification record omits required evidence digests: "
                + ", ".join(sorted(missing))
            )
        return True
