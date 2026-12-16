from __future__ import annotations

import copy

import pytest

from intelligent_emulation.interchange import (
    InterchangeError,
    ModelEnvelope,
    ObservationEnvelope,
    VerificationOutcome,
    VerificationRecord,
)


SOURCE = "a" * 64
FIT = "b" * 64
EVIDENCE = "c" * 64


def observation() -> ObservationEnvelope:
    return ObservationEnvelope(
        target_id="fixture",
        source_revision="rev-7",
        observer_id="byte-window",
        observer_version="1.2",
        source_digest=SOURCE,
        source_locator={"kind": "byte-range", "offset": 16, "length": 4},
        value={"bytes": [1, 2, 3, 4], "features": {"zero_count": 0}},
        units="bytes",
        uncertainty={"kind": "exact-capture"},
        acquired_at="2026-12-16T03:00:00Z",
        authority_ref="fixture-capture",
    )


def model() -> ModelEnvelope:
    return ModelEnvelope(
        model_id="affine-byte-lane",
        version="1",
        target_id="fixture",
        model_class="modular-affine",
        domain={"modulus": 256, "lane": 0},
        semantics={"transition": "x_next = (a*x + b) mod 256"},
        assumptions=("fixed-width lane", "stable recurrence over declared window"),
        fit_observation_digests=(FIT,),
    )


def test_observation_round_trip_and_digest_are_stable() -> None:
    original = observation()
    restored = ObservationEnvelope.from_dict(original.to_dict())
    assert restored == original
    assert restored.observation_digest == original.observation_digest


def test_observation_nested_data_is_immutable() -> None:
    original = observation()
    with pytest.raises(TypeError):
        original.source_locator["offset"] = 99
    with pytest.raises(TypeError):
        original.value["features"]["zero_count"] = 3


def test_observation_rejects_invalid_source_digest_and_nonfinite_values() -> None:
    raw = observation().to_dict()
    raw["source_digest"] = "not-a-digest"
    with pytest.raises(InterchangeError, match="source_digest"):
        ObservationEnvelope.from_dict(raw)

    raw = observation().to_dict()
    raw["value"] = {"measurement": float("nan")}
    with pytest.raises(InterchangeError, match="canonical JSON"):
        ObservationEnvelope.from_dict(raw)


def test_observation_rejects_unknown_schema() -> None:
    raw = observation().to_dict()
    raw["schema"] = "intelligent_emulation.observation-envelope.v99"
    with pytest.raises(InterchangeError, match="unsupported observation schema"):
        ObservationEnvelope.from_dict(raw)


def test_model_is_a_hypothesis_and_round_trips() -> None:
    original = model()
    restored = ModelEnvelope.from_dict(original.to_dict())
    assert restored == original
    assert restored.model_digest == original.model_digest
    assert restored.status == "hypothesis"


def test_model_cannot_claim_verified_status() -> None:
    raw = model().to_dict()
    raw["status"] = "verified"
    with pytest.raises(InterchangeError, match="model status"):
        ModelEnvelope.from_dict(raw)


def test_verification_record_is_separate_and_scope_limited() -> None:
    candidate = model()
    record = VerificationRecord(
        subject_digest=candidate.model_digest,
        verifier_id="independent-reference",
        verifier_version="2",
        method="held-out-transition-comparison",
        outcome=VerificationOutcome.SUPPORTED,
        scope={"states": 16, "actions": ["step"], "claim": "finite-fixture-only"},
        evidence_digests=(EVIDENCE,),
        assumptions=("reference implementation is independent",),
    )
    restored = VerificationRecord.from_dict(record.to_dict())
    assert restored == record
    assert restored.record_digest == record.record_digest
    assert restored.subject_digest == candidate.model_digest
    assert restored.outcome is VerificationOutcome.SUPPORTED


def test_verification_tampering_changes_record_digest() -> None:
    record = VerificationRecord(
        subject_digest=FIT,
        verifier_id="checker",
        verifier_version="1",
        method="bounded-check",
        outcome=VerificationOutcome.INDETERMINATE,
        scope={"steps": 4},
        evidence_digests=(EVIDENCE,),
    )
    changed = copy.deepcopy(record.to_dict())
    changed["scope"]["steps"] = 5
    restored = VerificationRecord.from_dict(changed)
    assert restored.record_digest != record.record_digest


def test_verification_requires_evidence_and_explicit_scope() -> None:
    with pytest.raises(InterchangeError, match="scope"):
        VerificationRecord(
            subject_digest=FIT,
            verifier_id="checker",
            verifier_version="1",
            method="bounded-check",
            outcome=VerificationOutcome.INDETERMINATE,
            scope={},
            evidence_digests=(EVIDENCE,),
        )
    with pytest.raises(InterchangeError, match="unique"):
        VerificationRecord(
            subject_digest=FIT,
            verifier_id="checker",
            verifier_version="1",
            method="bounded-check",
            outcome=VerificationOutcome.SUPPORTED,
            scope={"steps": 1},
            evidence_digests=(EVIDENCE, EVIDENCE),
        )


def test_verification_rejects_empty_evidence_catalogue() -> None:
    with pytest.raises(InterchangeError, match="at least one evidence"):
        VerificationRecord(
            subject_digest=FIT,
            verifier_id="checker",
            verifier_version="1",
            method="bounded-check",
            outcome=VerificationOutcome.INDETERMINATE,
            scope={"steps": 1},
            evidence_digests=(),
        )


def test_model_keeps_fit_and_validation_observations_disjoint() -> None:
    raw = model().to_dict()
    raw["validation_observation_digests"] = [FIT]
    with pytest.raises(InterchangeError, match="must be disjoint"):
        ModelEnvelope.from_dict(raw)
