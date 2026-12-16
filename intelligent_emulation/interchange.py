"""Portable interchange envelopes for observations, hypotheses, and verification.

The envelopes define a narrow, data-only seam between ecosystem repositories.
They bind provenance and semantics without making hashes into authentication,
authority, or proof. Predictions belong to ModelEnvelope; ObservationEnvelope
is reserved for observations actually acquired from a declared source.
"""
from __future__ import annotations

import copy
import re
from dataclasses import dataclass, field
from enum import Enum
from types import MappingProxyType
from typing import Any, Mapping, Sequence

from .kernel import EmulationFault, canonical_bytes, digest


OBSERVATION_SCHEMA = "intelligent_emulation.observation-envelope.v1"
MODEL_SCHEMA = "intelligent_emulation.model-envelope.v1"
VERIFICATION_SCHEMA = "intelligent_emulation.verification-record.v1"
_SHA256 = re.compile(r"^[0-9a-f]{64}$")


class InterchangeError(EmulationFault):
    """An interchange envelope is malformed or unsupported."""


class VerificationOutcome(str, Enum):
    SUPPORTED = "supported"
    REFUTED = "refuted"
    INDETERMINATE = "indeterminate"
    CONFLICTED = "conflicted"


def _freeze(value: Any, label: str) -> Any:
    if isinstance(value, Mapping):
        if any(type(key) is not str for key in value):
            raise InterchangeError(f"{label} mapping keys must be strings")
        return MappingProxyType({key: _freeze(item, label) for key, item in value.items()})
    if isinstance(value, (list, tuple)):
        return tuple(_freeze(item, label) for item in value)
    try:
        canonical_bytes(value)
    except EmulationFault as exc:
        raise InterchangeError(f"{label} must contain canonical JSON values: {exc}") from exc
    return copy.deepcopy(value)


def _thaw(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {key: _thaw(item) for key, item in value.items()}
    if isinstance(value, tuple):
        return [_thaw(item) for item in value]
    return copy.deepcopy(value)


def _text(value: Any, label: str) -> str:
    if type(value) is not str or not value.strip():
        raise InterchangeError(f"{label} must be non-empty text")
    return value


def _sha256(value: Any, label: str, *, optional: bool = False) -> str:
    if optional and value == "":
        return ""
    if type(value) is not str or not _SHA256.fullmatch(value):
        raise InterchangeError(f"{label} must be a lowercase SHA-256 hex digest")
    return value


def _digest_list(values: Sequence[str], label: str) -> tuple[str, ...]:
    result = tuple(values)
    for value in result:
        _sha256(value, label)
    if len(result) != len(set(result)):
        raise InterchangeError(f"{label} must be unique")
    return result


@dataclass(frozen=True, slots=True)
class ObservationEnvelope:
    """A source-linked observation; it cannot encode a model prediction."""

    target_id: str
    source_revision: str
    observer_id: str
    observer_version: str
    source_digest: str
    source_locator: Mapping[str, Any]
    value: Any
    units: str = ""
    uncertainty: Mapping[str, Any] = field(default_factory=dict)
    acquired_at: str = ""
    authority_ref: str = ""
    parent_observation_digests: tuple[str, ...] = ()
    schema: str = OBSERVATION_SCHEMA

    def __post_init__(self) -> None:
        if self.schema != OBSERVATION_SCHEMA:
            raise InterchangeError(f"unsupported observation schema: {self.schema}")
        for value, label in (
            (self.target_id, "target_id"),
            (self.source_revision, "source_revision"),
            (self.observer_id, "observer_id"),
            (self.observer_version, "observer_version"),
        ):
            _text(value, label)
        _sha256(self.source_digest, "source_digest")
        if not isinstance(self.source_locator, Mapping) or not self.source_locator:
            raise InterchangeError("source_locator must be a non-empty mapping")
        if not isinstance(self.uncertainty, Mapping):
            raise InterchangeError("uncertainty must be a mapping")
        if type(self.units) is not str or type(self.acquired_at) is not str or type(self.authority_ref) is not str:
            raise InterchangeError("units, acquired_at, and authority_ref must be text")
        object.__setattr__(self, "source_locator", _freeze(self.source_locator, "source_locator"))
        object.__setattr__(self, "uncertainty", _freeze(self.uncertainty, "uncertainty"))
        object.__setattr__(self, "value", _freeze(self.value, "value"))
        object.__setattr__(
            self, "parent_observation_digests",
            _digest_list(self.parent_observation_digests, "parent_observation_digests"),
        )
        # Ensure the complete envelope is representable before it can be hashed.
        canonical_bytes(self.to_dict())

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema": self.schema,
            "target_id": self.target_id,
            "source_revision": self.source_revision,
            "observer_id": self.observer_id,
            "observer_version": self.observer_version,
            "source_digest": self.source_digest,
            "source_locator": _thaw(self.source_locator),
            "value": _thaw(self.value),
            "units": self.units,
            "uncertainty": _thaw(self.uncertainty),
            "acquired_at": self.acquired_at,
            "authority_ref": self.authority_ref,
            "parent_observation_digests": list(self.parent_observation_digests),
        }

    @classmethod
    def from_dict(cls, document: Mapping[str, Any]) -> "ObservationEnvelope":
        if not isinstance(document, Mapping):
            raise InterchangeError("observation document must be a mapping")
        return cls(
            schema=document.get("schema", ""),
            target_id=document.get("target_id", ""),
            source_revision=document.get("source_revision", ""),
            observer_id=document.get("observer_id", ""),
            observer_version=document.get("observer_version", ""),
            source_digest=document.get("source_digest", ""),
            source_locator=document.get("source_locator", {}),
            value=document.get("value"),
            units=document.get("units", ""),
            uncertainty=document.get("uncertainty", {}),
            acquired_at=document.get("acquired_at", ""),
            authority_ref=document.get("authority_ref", ""),
            parent_observation_digests=tuple(document.get("parent_observation_digests", ())),
        )

    @property
    def observation_digest(self) -> str:
        return digest(self.to_dict())


@dataclass(frozen=True, slots=True)
class ModelEnvelope:
    """A candidate model description, never a self-certifying proof."""

    model_id: str
    version: str
    target_id: str
    model_class: str
    domain: Mapping[str, Any]
    semantics: Mapping[str, Any]
    assumptions: tuple[str, ...] = ()
    fit_observation_digests: tuple[str, ...] = ()
    validation_observation_digests: tuple[str, ...] = ()
    ground_digest: str = ""
    origin: Mapping[str, Any] = field(default_factory=dict)
    status: str = "hypothesis"
    schema: str = MODEL_SCHEMA

    def __post_init__(self) -> None:
        if self.schema != MODEL_SCHEMA:
            raise InterchangeError(f"unsupported model schema: {self.schema}")
        for value, label in (
            (self.model_id, "model_id"), (self.version, "version"),
            (self.target_id, "target_id"), (self.model_class, "model_class"),
        ):
            _text(value, label)
        if type(self.status) is not str or self.status not in {"hypothesis", "fitted", "contradicted", "superseded"}:
            raise InterchangeError("model status must be hypothesis, fitted, contradicted, or superseded")
        if not isinstance(self.domain, Mapping) or not isinstance(self.semantics, Mapping):
            raise InterchangeError("model domain and semantics must be mappings")
        _sha256(self.ground_digest, "ground_digest", optional=True)
        assumptions = tuple(self.assumptions)
        if any(type(item) is not str or not item.strip() for item in assumptions):
            raise InterchangeError("assumptions must be non-empty text entries")
        if len(assumptions) != len(set(assumptions)):
            raise InterchangeError("assumptions must be unique")
        object.__setattr__(self, "domain", _freeze(self.domain, "domain"))
        object.__setattr__(self, "semantics", _freeze(self.semantics, "semantics"))
        fit_digests = _digest_list(self.fit_observation_digests, "fit_observation_digests")
        validation_digests = _digest_list(
            self.validation_observation_digests, "validation_observation_digests"
        )
        if set(fit_digests) & set(validation_digests):
            raise InterchangeError("fit and validation observations must be disjoint")
        if not isinstance(self.origin, Mapping):
            raise InterchangeError("origin must be a mapping")
        object.__setattr__(self, "assumptions", assumptions)
        object.__setattr__(self, "fit_observation_digests", fit_digests)
        object.__setattr__(self, "validation_observation_digests", validation_digests)
        object.__setattr__(self, "origin", _freeze(self.origin, "origin"))
        canonical_bytes(self.to_dict())

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema": self.schema,
            "model_id": self.model_id,
            "version": self.version,
            "target_id": self.target_id,
            "model_class": self.model_class,
            "domain": _thaw(self.domain),
            "semantics": _thaw(self.semantics),
            "assumptions": list(self.assumptions),
            "fit_observation_digests": list(self.fit_observation_digests),
            "validation_observation_digests": list(self.validation_observation_digests),
            "ground_digest": self.ground_digest,
            "origin": _thaw(self.origin),
            "status": self.status,
        }

    @classmethod
    def from_dict(cls, document: Mapping[str, Any]) -> "ModelEnvelope":
        if not isinstance(document, Mapping):
            raise InterchangeError("model document must be a mapping")
        return cls(
            schema=document.get("schema", ""),
            model_id=document.get("model_id", ""),
            version=document.get("version", ""),
            target_id=document.get("target_id", ""),
            model_class=document.get("model_class", ""),
            domain=document.get("domain", {}),
            semantics=document.get("semantics", {}),
            assumptions=tuple(document.get("assumptions", ())),
            fit_observation_digests=tuple(document.get("fit_observation_digests", ())),
            validation_observation_digests=tuple(document.get("validation_observation_digests", ())),
            ground_digest=document.get("ground_digest", ""),
            origin=document.get("origin", {}),
            status=document.get("status", "hypothesis"),
        )

    @property
    def model_digest(self) -> str:
        return digest(self.to_dict())


@dataclass(frozen=True, slots=True)
class VerificationRecord:
    """Independent, scope-limited assessment of a model or execution artifact."""

    subject_digest: str
    verifier_id: str
    verifier_version: str
    method: str
    outcome: VerificationOutcome
    scope: Mapping[str, Any]
    evidence_digests: tuple[str, ...]
    assumptions: tuple[str, ...] = ()
    schema: str = VERIFICATION_SCHEMA

    def __post_init__(self) -> None:
        if self.schema != VERIFICATION_SCHEMA:
            raise InterchangeError(f"unsupported verification schema: {self.schema}")
        _sha256(self.subject_digest, "subject_digest")
        for value, label in (
            (self.verifier_id, "verifier_id"),
            (self.verifier_version, "verifier_version"),
            (self.method, "method"),
        ):
            _text(value, label)
        if not isinstance(self.outcome, VerificationOutcome):
            raise InterchangeError("outcome must be a VerificationOutcome")
        if not isinstance(self.scope, Mapping) or not self.scope:
            raise InterchangeError("verification scope must be a non-empty mapping")
        assumptions = tuple(self.assumptions)
        if any(type(item) is not str or not item.strip() for item in assumptions):
            raise InterchangeError("verification assumptions must be non-empty text entries")
        evidence_digests = _digest_list(self.evidence_digests, "evidence_digests")
        if not evidence_digests:
            raise InterchangeError("verification requires at least one evidence digest")
        object.__setattr__(self, "scope", _freeze(self.scope, "scope"))
        object.__setattr__(self, "evidence_digests", evidence_digests)
        object.__setattr__(self, "assumptions", assumptions)
        canonical_bytes(self.to_dict())

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema": self.schema,
            "subject_digest": self.subject_digest,
            "verifier_id": self.verifier_id,
            "verifier_version": self.verifier_version,
            "method": self.method,
            "outcome": self.outcome.value,
            "scope": _thaw(self.scope),
            "evidence_digests": list(self.evidence_digests),
            "assumptions": list(self.assumptions),
        }

    @classmethod
    def from_dict(cls, document: Mapping[str, Any]) -> "VerificationRecord":
        if not isinstance(document, Mapping):
            raise InterchangeError("verification document must be a mapping")
        try:
            outcome = VerificationOutcome(document.get("outcome"))
        except ValueError as exc:
            raise InterchangeError("unknown verification outcome") from exc
        return cls(
            schema=document.get("schema", ""),
            subject_digest=document.get("subject_digest", ""),
            verifier_id=document.get("verifier_id", ""),
            verifier_version=document.get("verifier_version", ""),
            method=document.get("method", ""),
            outcome=outcome,
            scope=document.get("scope", {}),
            evidence_digests=tuple(document.get("evidence_digests", ())),
            assumptions=tuple(document.get("assumptions", ())),
        )

    @property
    def record_digest(self) -> str:
        return digest(self.to_dict())
