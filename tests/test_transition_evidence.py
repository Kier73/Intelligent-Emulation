from __future__ import annotations

from dataclasses import replace

import pytest

from intelligent_emulation.interchange import (
    ModelEnvelope, ObservationEnvelope, VerificationOutcome, VerificationRecord,
)
from intelligent_emulation.kernel import digest
from intelligent_emulation.transition_evidence import TransitionEvidenceBundle


def _fixtures():
    source_digest = "1" * 64
    initial = ObservationEnvelope(
        target_id="cpu6502", source_revision="rev-7",
        observer_id="single-step-oracle", observer_version="1",
        source_digest=source_digest, source_locator={"kind": "fixture", "case": "a"},
        value={"pc": 0x600, "a": 2},
    )
    observed = ObservationEnvelope(
        target_id="cpu6502", source_revision="rev-7",
        observer_id="single-step-oracle", observer_version="1",
        source_digest="2" * 64, source_locator={"kind": "fixture", "case": "b"},
        value={"pc": 0x602, "a": 7},
        parent_observation_digests=(initial.observation_digest,),
    )
    model = ModelEnvelope(
        model_id="lda-immediate", version="1", target_id="cpu6502",
        model_class="deterministic-transition",
        domain={"opcode": "LDA-immediate", "pc_range": [0, 65535]},
        semantics={"a_next": "operand", "pc_delta": 2},
        fit_observation_digests=(initial.observation_digest,),
    )
    event_digest = digest({"cycle": 2, "kind": "read", "address": 0x601, "value": 7})
    bundle = TransitionEvidenceBundle(
        target_id="cpu6502", target_revision="rev-7",
        operation_id="execute-one-instruction",
        operation_inputs={"opcode": 0xA9, "operand": 7},
        initial_observation_digest=initial.observation_digest,
        model_digest=model.model_digest,
        predicted_output={"pc": 0x602, "a": 7},
        scope={"instruction_family": "LDA immediate", "cycles": 2},
        assumptions=("NMOS 6502 profile",),
        observed_observation_digest=observed.observation_digest,
        event_digests=(event_digest,),
    )
    verification = VerificationRecord(
        subject_digest=bundle.claim_digest,
        verifier_id="independent-vector-checker",
        verifier_version="1",
        method="exact-state-and-cycle-trace-comparison",
        outcome=VerificationOutcome.SUPPORTED,
        scope={"instruction_family": "LDA immediate", "cases": 1},
        evidence_digests=(
            initial.observation_digest, observed.observation_digest,
            model.model_digest, event_digest,
        ),
    )
    bundle = replace(bundle, verification_record_digest=verification.record_digest)
    return initial, observed, model, event_digest, bundle, verification


def test_transition_bundle_round_trip_and_digest_stability():
    initial, observed, model, event, bundle, verification = _fixtures()
    restored = TransitionEvidenceBundle.from_dict(bundle.to_dict())
    assert restored == bundle
    assert restored.claim_digest == bundle.claim_digest
    assert restored.bundle_digest == bundle.bundle_digest
    assert restored.validate_links((initial, observed), model, verification)


def test_transition_bundle_keeps_claim_digest_separate_from_later_evidence():
    initial, observed, model, event, bundle, verification = _fixtures()
    without_outcome = replace(bundle, observed_observation_digest="", event_digests=())
    assert without_outcome.claim_digest == bundle.claim_digest
    assert without_outcome.bundle_digest != bundle.bundle_digest


def test_transition_bundle_rejects_missing_observation_and_wrong_model():
    initial, observed, model, event, bundle, verification = _fixtures()
    with pytest.raises(ValueError, match="observed outcome is missing"):
        bundle.validate_links((initial,), model, verification)
    wrong_model = replace(model, version="2")
    with pytest.raises(ValueError, match="model digest"):
        bundle.validate_links((initial, observed), wrong_model, verification)


def test_transition_bundle_requires_verifier_to_bind_all_evidence():
    initial, observed, model, event, bundle, verification = _fixtures()
    incomplete = replace(verification, evidence_digests=(initial.observation_digest,))
    incomplete_bundle = replace(
        bundle, verification_record_digest=incomplete.record_digest
    )
    with pytest.raises(ValueError, match="omits required evidence"):
        incomplete_bundle.validate_links((initial, observed), model, incomplete)


def test_transition_bundle_rejects_wrong_verification_subject():
    initial, observed, model, event, bundle, verification = _fixtures()
    wrong = replace(verification, subject_digest="f" * 64)
    wrong_bundle = replace(bundle, verification_record_digest=wrong.record_digest)
    with pytest.raises(ValueError, match="subject"):
        wrong_bundle.validate_links((initial, observed), model, wrong)


def test_transition_bundle_data_is_immutable():
    initial, observed, model, event, bundle, verification = _fixtures()
    with pytest.raises(TypeError):
        bundle.operation_inputs["opcode"] = 0xEA
    with pytest.raises(TypeError):
        bundle.scope["cycles"] = 99
