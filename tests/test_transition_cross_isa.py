from __future__ import annotations

import pytest
from dataclasses import replace

from intelligent_emulation.interchange import (
    ModelEnvelope, ObservationEnvelope, VerificationOutcome, VerificationRecord,
)
from intelligent_emulation.kernel import digest
from intelligent_emulation.observer_quorum import (
    InquirySelection, ObserverQuorumError, QuorumDecision, verify_cross_isa_quorum,
)
from intelligent_emulation.transition_evidence import TransitionEvidenceBundle


ISAS = ("x86_64_shani", "aarch64_qemu", "riscv64_qemu", "wasm32_wasmtime")


def _transition():
    initial = ObservationEnvelope(
        target_id="virtual-cpu", source_revision="rev-11",
        observer_id="reference-observer", observer_version="1",
        source_digest="1" * 64, source_locator={"kind": "fixture", "case": "initial"},
        value={"pc": 0x600, "a": 2},
    )
    observed = ObservationEnvelope(
        target_id="virtual-cpu", source_revision="rev-11",
        observer_id="reference-observer", observer_version="1",
        source_digest="2" * 64, source_locator={"kind": "fixture", "case": "observed"},
        value={"pc": 0x602, "a": 7},
        parent_observation_digests=(initial.observation_digest,),
    )
    model = ModelEnvelope(
        model_id="immediate-load", version="1", target_id="virtual-cpu",
        model_class="deterministic-transition",
        domain={"opcode": "LDA-immediate"},
        semantics={"a_next": "operand", "pc_delta": 2},
        fit_observation_digests=(initial.observation_digest,),
        validation_observation_digests=(observed.observation_digest,),
    )
    event_digest = digest({"cycle": 2, "kind": "read", "address": 0x601, "value": 7})
    bundle = TransitionEvidenceBundle(
        target_id="virtual-cpu", target_revision="rev-11",
        operation_id="execute-one-instruction",
        operation_inputs={"opcode": 0xA9, "operand": 7},
        initial_observation_digest=initial.observation_digest,
        model_digest=model.model_digest,
        predicted_output={"pc": 0x602, "a": 7},
        scope={"instruction": "LDA immediate", "cycles": 2},
        observed_observation_digest=observed.observation_digest,
        event_digests=(event_digest,),
    )
    witness_digest = digest({"transition_claim": bundle.claim_digest, "kind": "quorum"})
    placeholder = VerificationRecord(
        subject_digest=bundle.claim_digest,
        verifier_id="placeholder",
        verifier_version="1",
        method="placeholder",
        outcome=VerificationOutcome.SUPPORTED,
        scope={"claim": "quorum witness"},
        evidence_digests=(witness_digest,),
    )
    decision = QuorumDecision(
        status="ADMITTED",
        reason="independent observer quorum admitted",
        subject_digest=bundle.claim_digest,
        source_revision="rev-11",
        epoch=11,
        distinct_observers=4,
        h1_obstructions=0,
        inquiry=InquirySelection("NOT_INVOKED", "none", 0, 0, 0, 0),
        witness_digest=witness_digest,
        verification=placeholder,
    )
    context = (
        initial.observation_digest,
        observed.observation_digest,
        model.model_digest,
        event_digest,
    )
    return initial, observed, model, bundle, decision, context


def test_cross_isa_verification_binds_transition_context_for_bundle_validation():
    initial, observed, model, bundle, decision, context = _transition()
    verification = verify_cross_isa_quorum(
        decision, {name: decision.witness_digest for name in ISAS},
        context_evidence_digests=context,
    )
    bundle = replace(bundle, verification_record_digest=verification.record_digest)
    assert verification.outcome is VerificationOutcome.SUPPORTED
    assert verification.scope["context_evidence_authenticated_by_this_verifier"] is False
    assert set(context) <= set(verification.evidence_digests)
    assert bundle.validate_links((initial, observed), model, verification)


def test_cross_isa_parity_without_context_cannot_satisfy_transition_bundle_links():
    initial, observed, model, bundle, decision, context = _transition()
    verification = verify_cross_isa_quorum(
        decision, {name: decision.witness_digest for name in ISAS},
    )
    bundle = replace(bundle, verification_record_digest=verification.record_digest)
    with pytest.raises(ValueError, match="omits required evidence"):
        bundle.validate_links((initial, observed), model, verification)


def test_cross_isa_context_digests_are_validated_and_unique():
    initial, observed, model, bundle, decision, context = _transition()
    targets = {name: decision.witness_digest for name in ISAS}
    with pytest.raises(ObserverQuorumError, match="lowercase SHA-256"):
        verify_cross_isa_quorum(
            decision, targets, context_evidence_digests=("not-a-digest",),
        )
    with pytest.raises(ObserverQuorumError, match="unique"):
        verify_cross_isa_quorum(
            decision, targets, context_evidence_digests=(context[0], context[0]),
        )


def test_cross_isa_refutation_remains_refutation_when_context_is_linked():
    initial, observed, model, bundle, decision, context = _transition()
    targets = {name: decision.witness_digest for name in ISAS}
    targets["riscv64_qemu"] = digest("different native witness")
    verification = verify_cross_isa_quorum(
        decision, targets, context_evidence_digests=context,
    )
    bundle = replace(bundle, verification_record_digest=verification.record_digest)
    assert verification.outcome is VerificationOutcome.REFUTED
    assert bundle.validate_links((initial, observed), model, verification)
