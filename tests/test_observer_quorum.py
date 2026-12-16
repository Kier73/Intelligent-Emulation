from __future__ import annotations

import hashlib
from dataclasses import replace

import pytest

from intelligent_emulation.interchange import VerificationOutcome, VerificationRecord
from intelligent_emulation.model import Evidence
from intelligent_emulation.observer_quorum import (
    InquiryPolicy,
    ObserverQuorumError,
    ObserverReceipt,
    PreconditionWitness,
    VGIMorphismWitness,
    evaluate_multi_observer_quorum,
    verify_cross_isa_quorum,
)


REVISION = "source-revision-2026-12-16"


def digest(label: str) -> str:
    return hashlib.sha256(label.encode()).hexdigest()


def observer(
    observer_id: str,
    *,
    fault_domain: str | None = None,
    modality: str | None = None,
    cert: str | None = None,
    public_key: str | None = None,
    revision: str = REVISION,
    subject_digest: str | None = None,
    epoch: int = 101,
    precondition: PreconditionWitness | None = None,
    outcome: VerificationOutcome = VerificationOutcome.SUPPORTED,
) -> ObserverReceipt:
    subject = subject_digest or digest("shared-source")
    observation = digest(f"observation:{observer_id}")
    if precondition is None:
        precondition = PreconditionWitness.create(
            owner_observer_id=observer_id,
            subject_digest=subject,
            source_revision=revision,
            epoch=epoch,
            status="true",
        )
    witness = VerificationRecord(
        subject_digest=observation,
        verifier_id=f"verifier:{observer_id}",
        verifier_version="1.0",
        method="observer-output-check",
        outcome=outcome,
        scope={
            "observer_id": observer_id,
            "source_subject_digest": subject,
            "source_revision": revision,
            "epoch": epoch,
            "modality": modality or observer_id,
        },
        evidence_digests=(observation, subject),
        assumptions=("observer output is bound to the exact source revision",),
    )
    return ObserverReceipt(
        observer_id=observer_id,
        fault_domain=fault_domain or f"fault:{observer_id}",
        modality=modality or observer_id,
        tls_version="TLSv1.3",
        certificate_sha256=cert or digest(f"cert:{observer_id}"),
        ed25519_public_key=public_key or digest(f"pub:{observer_id}"),
        source_revision=revision,
        subject_digest=subject,
        observation_digest=observation,
        epoch=epoch,
        precondition=precondition,
        observation_witness=witness,
    )


def clean_fleet():
    subject = digest("shared-source")
    observers = (
        observer("ground_1_raw_bytes", modality="raw_bytes", subject_digest=subject),
        observer("ground_2_raster_struct", modality="raster_struct", subject_digest=subject),
        observer("ground_3_affordance_ctrl", modality="affordance_ctrl", subject_digest=subject),
    )
    morphisms = (
        VGIMorphismWitness.create(
            source_observer_id=observers[0].observer_id,
            target_observer_id=observers[1].observer_id,
            subject_digest=subject,
            source_revision=REVISION,
            epoch=101,
            source_observation_digest=observers[0].observation_digest,
            target_observation_digest=observers[1].observation_digest,
        ),
        VGIMorphismWitness.create(
            source_observer_id=observers[1].observer_id,
            target_observer_id=observers[2].observer_id,
            subject_digest=subject,
            source_revision=REVISION,
            epoch=101,
            source_observation_digest=observers[1].observation_digest,
            target_observation_digest=observers[2].observation_digest,
        ),
    )
    return subject, observers, morphisms


def evaluate(observers=None, morphisms=None, **kwargs):
    subject, clean_observers, clean_morphisms = clean_fleet()
    return evaluate_multi_observer_quorum(
        subject_digest=subject,
        expected_source_revision=REVISION,
        epoch=101,
        observers=clean_observers if observers is None else observers,
        morphisms=clean_morphisms if morphisms is None else morphisms,
        previous_high_water_epoch=100,
        current_high_water_epoch=101,
        **kwargs,
    )


def test_stage39_clean_three_observer_join_is_admitted_without_majority_vote() -> None:
    decision = evaluate()
    assert decision.status == "ADMITTED"
    assert decision.admitted is True
    assert decision.distinct_observers == 3
    assert decision.h1_obstructions == 0
    assert decision.verification.outcome is VerificationOutcome.SUPPORTED
    assert decision.verification.scope["majority_vote_forbidden"] is True
    assert decision.verification.scope["verifier_counted_as_observer"] is False


def test_stage39_correlated_certificates_public_keys_or_fault_domains_are_rejected() -> None:
    subject, observers, morphisms = clean_fleet()
    duplicate_cert = replace(observers[1], certificate_sha256=observers[0].certificate_sha256)
    assert evaluate((observers[0], duplicate_cert, observers[2]), morphisms).status == "REJECTED_CORRELATED_OBSERVERS"
    duplicate_key = replace(observers[1], ed25519_public_key=observers[0].ed25519_public_key)
    assert evaluate((observers[0], duplicate_key, observers[2]), morphisms).status == "REJECTED_CORRELATED_OBSERVERS"
    duplicate_fault = replace(observers[1], fault_domain=observers[0].fault_domain)
    assert evaluate((observers[0], duplicate_fault, observers[2]), morphisms).status == "REJECTED_CORRELATED_OBSERVERS"


def test_stage39_tampered_or_omitted_vgi_morphism_is_rejected() -> None:
    subject, observers, morphisms = clean_fleet()
    tampered = replace(morphisms[0], witness_digest="0" * 64)
    assert evaluate(observers, (tampered, morphisms[1])).status == "REJECTED_UNWITNESSED_MORPHISM"
    assert evaluate(observers, (morphisms[0],)).status == "REJECTED_UNWITNESSED_MORPHISM"


def test_stage39_vgi_morphisms_must_form_a_directed_connected_path() -> None:
    subject, observers, morphisms = clean_fleet()
    reversed_edges = (
        VGIMorphismWitness.create(
            source_observer_id=observers[1].observer_id,
            target_observer_id=observers[0].observer_id,
            subject_digest=subject,
            source_revision=REVISION,
            epoch=101,
            source_observation_digest=observers[1].observation_digest,
            target_observation_digest=observers[0].observation_digest,
        ),
        morphisms[1],
    )
    assert evaluate(observers, reversed_edges).status == "REJECTED_UNWITNESSED_MORPHISM"


def test_stage39_ecpu_high_water_regression_is_rejected() -> None:
    subject, observers, morphisms = clean_fleet()
    result = evaluate_multi_observer_quorum(
        subject_digest=subject,
        expected_source_revision=REVISION,
        epoch=101,
        observers=observers,
        morphisms=morphisms,
        previous_high_water_epoch=102,
        current_high_water_epoch=101,
    )
    assert result.status == "REJECTED_HIGH_WATER_REGRESSION"


def test_stage39_precondition_borrowing_unknown_and_false_are_rejected() -> None:
    subject, observers, morphisms = clean_fleet()
    borrowed = replace(observers[1], precondition=observers[0].precondition)
    assert evaluate((observers[0], borrowed, observers[2]), morphisms).status == "REJECTED_PRECONDITION_BORROWING"

    unknown = PreconditionWitness.create(
        owner_observer_id=observers[1].observer_id,
        subject_digest=subject,
        source_revision=REVISION,
        epoch=101,
        status="unknown",
    )
    borrowed_unknown = replace(observers[1], precondition=unknown)
    assert evaluate((observers[0], borrowed_unknown, observers[2]), morphisms).status == "REJECTED_PRECONDITION_BORROWING"


def test_stage39_stale_source_revision_and_insufficient_observation_are_rejected() -> None:
    subject, observers, morphisms = clean_fleet()
    stale = replace(observers[1], source_revision="older-revision")
    assert evaluate((observers[0], stale, observers[2]), morphisms).status == "REFUSED_STALE_PIN"

    weak = observer(
        observers[1].observer_id,
        modality=observers[1].modality,
        subject_digest=subject,
        outcome=VerificationOutcome.INDETERMINATE,
    )
    assert evaluate((observers[0], weak, observers[2]), morphisms).status == "REFUSED_INSUFFICIENT"


def test_stage39_h1_conflict_is_preserved_and_inquiry_uses_lowest_admissible_cost() -> None:
    subject, observers, morphisms = clean_fleet()
    support = VerificationRecord(
        subject_digest=subject,
        verifier_id="sheaf.support",
        verifier_version="1",
        method="local-section-support",
        outcome=VerificationOutcome.SUPPORTED,
        scope={"claim": "section-compatible"},
        evidence_digests=(subject,),
        assumptions=(),
    )
    refute = VerificationRecord(
        subject_digest=subject,
        verifier_id="sheaf.refute",
        verifier_version="1",
        method="local-section-refutation",
        outcome=VerificationOutcome.REFUTED,
        scope={"claim": "section-compatible"},
        evidence_digests=(subject,),
        assumptions=(),
    )
    policies = (
        InquiryPolicy("reveal", 99070, 10, 1, True),
        InquiryPolicy("step_full", 435157, 20, 1, True),
        InquiryPolicy("step_roi", 68783, 20, 1, True),
        InquiryPolicy("blocked", 50000, 10, 1, False),
    )
    decision = evaluate(
        observers,
        morphisms,
        obstruction_evidence=Evidence.conflict(),
        obstruction_witnesses=(support, refute),
        inquiry_policies=policies,
    )
    assert decision.status == "CONFLICT_PRESERVED"
    assert decision.h1_obstructions == 1
    assert decision.inquiry.status == "SELECTED"
    assert decision.inquiry.probe_id == "step_roi"
    assert decision.inquiry.observation_cost_ns == 68783
    assert decision.inquiry.blocked_count == 1
    assert decision.verification.outcome is VerificationOutcome.CONFLICTED


def test_stage39_conflict_without_opposing_witnesses_is_not_promoted_to_conflict() -> None:
    subject, observers, morphisms = clean_fleet()
    support = VerificationRecord(
        subject_digest=subject,
        verifier_id="sheaf.support.only",
        verifier_version="1",
        method="local-section-support",
        outcome=VerificationOutcome.SUPPORTED,
        scope={"claim": "sheaf-obstruction"},
        evidence_digests=(subject,),
        assumptions=(),
    )
    decision = evaluate(
        observers,
        morphisms,
        obstruction_evidence=Evidence.conflict(),
        obstruction_witnesses=(support,),
    )
    assert decision.status == "REFUSED_INSUFFICIENT"


def test_stage39_no_complete_inquiry_policy_preserves_conflict_without_selecting_probe() -> None:
    subject, observers, morphisms = clean_fleet()
    support = VerificationRecord(
        subject_digest=subject, verifier_id="support", verifier_version="1",
        method="support", outcome=VerificationOutcome.SUPPORTED,
        scope={"claim": "sheaf-obstruction"}, evidence_digests=(subject,), assumptions=(),
    )
    refute = VerificationRecord(
        subject_digest=subject, verifier_id="refute", verifier_version="1",
        method="refute", outcome=VerificationOutcome.REFUTED,
        scope={"claim": "sheaf-obstruction"}, evidence_digests=(subject,), assumptions=(),
    )
    policies = (
        InquiryPolicy("reveal", 100, 10, 1, False),
        InquiryPolicy("step_roi", 200, 20, 1, False),
        InquiryPolicy("step_full", 300, 30, 1, False),
    )
    decision = evaluate(
        observers, morphisms,
        obstruction_evidence=Evidence.conflict(),
        obstruction_witnesses=(support, refute),
        inquiry_policies=policies,
    )
    assert decision.status == "CONFLICT_PRESERVED"
    assert decision.inquiry.status == "NO_COMPLETE_POLICY"
    assert decision.inquiry.blocked_count == 3


def test_stage39_cross_isa_decision_digest_is_bit_exact() -> None:
    decision = evaluate()
    targets = {
        "x86_64_shani": decision.witness_digest,
        "x86_64_portable": decision.witness_digest,
        "aarch64_qemu": decision.witness_digest,
        "riscv64_qemu": decision.witness_digest,
        "wasm32_wasmtime": decision.witness_digest,
    }
    result = verify_cross_isa_quorum(decision, targets, require_portable=True)
    assert result.outcome is VerificationOutcome.SUPPORTED
    changed = dict(targets)
    changed["riscv64_qemu"] = digest("different-native-result")
    result = verify_cross_isa_quorum(decision, changed, require_portable=True)
    assert result.outcome is VerificationOutcome.REFUTED
    with pytest.raises(ObserverQuorumError, match="missing ISA"):
        verify_cross_isa_quorum(decision, {"x86_64_shani": decision.witness_digest})


def test_quorum_rejects_verifier_being_counted_as_observer() -> None:
    subject, observers, morphisms = clean_fleet()
    result = evaluate_multi_observer_quorum(
        subject_digest=subject,
        expected_source_revision=REVISION,
        epoch=101,
        observers=observers,
        morphisms=morphisms,
        previous_high_water_epoch=100,
        current_high_water_epoch=101,
        verifier_id=observers[0].observer_id,
    )
    assert result.status == "REJECTED_CORRELATED_OBSERVERS"


def test_stage39_malformed_morphism_fields_fail_closed_without_type_errors() -> None:
    subject, observers, morphisms = clean_fleet()
    malformed = replace(morphisms[0], source_observer_id=[])
    decision = evaluate(observers, (malformed, morphisms[1]))
    assert decision.status == "REJECTED_UNWITNESSED_MORPHISM"
