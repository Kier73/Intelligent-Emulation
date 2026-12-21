from __future__ import annotations

from dataclasses import replace

import pytest

from intelligent_emulation.composition import (
    CompositionError, compose_transition_bundles,
)
from intelligent_emulation.interchange import (
    ModelEnvelope, ObservationEnvelope, VerificationOutcome, VerificationRecord,
)
from intelligent_emulation.kernel import digest
from intelligent_emulation.transition_evidence import TransitionEvidenceBundle


def _chain(*, refuted_step=None):
    observations = [
        ObservationEnvelope(
            target_id="virtual-system", source_revision="revision-4",
            observer_id="independent-observer", observer_version="1",
            source_digest=f"{index + 1:064x}",
            source_locator={"kind": "fixture", "step": index},
            value={"counter": index},
            parent_observation_digests=(
                (f"{index:064x}",) if index else ()
            ),
        )
        for index in range(4)
    ]
    bundles = []
    evidence = {}
    for index in range(3):
        model = ModelEnvelope(
            model_id=f"increment-{index}", version="1",
            target_id="virtual-system", model_class="deterministic-transition",
            domain={"step": index}, semantics={"counter_delta": 1},
            fit_observation_digests=(observations[index].observation_digest,),
            validation_observation_digests=(observations[index + 1].observation_digest,),
        )
        event_digest = digest({"step": index, "event": "counter-increment"})
        bundle = TransitionEvidenceBundle(
            target_id="virtual-system", target_revision="revision-4",
            operation_id=f"increment-{index}",
            operation_inputs={"amount": 1},
            initial_observation_digest=observations[index].observation_digest,
            model_digest=model.model_digest,
            predicted_output=observations[index + 1].value,
            scope={"step": index, "counter": "finite-fixture"},
            observed_observation_digest=observations[index + 1].observation_digest,
            event_digests=(event_digest,),
        )
        outcome = (
            VerificationOutcome.REFUTED
            if index == refuted_step else VerificationOutcome.SUPPORTED
        )
        verification = VerificationRecord(
            subject_digest=bundle.claim_digest,
            verifier_id=f"independent-verifier-{index}",
            verifier_version="1",
            method="exact-observation-transition-comparison",
            outcome=outcome,
            scope={"step": index, "finite_fixture": True},
            evidence_digests=(
                observations[index].observation_digest,
                observations[index + 1].observation_digest,
                model.model_digest,
                event_digest,
            ),
        )
        bundle = replace(bundle, verification_record_digest=verification.record_digest)
        bundles.append(bundle)
        evidence[bundle.bundle_digest] = (
            (observations[index], observations[index + 1]),
            model,
            verification,
        )
    return tuple(bundles), evidence


def test_composes_contiguous_transition_evidence_and_preserves_order():
    bundles, evidence = _chain()
    composed = compose_transition_bundles(bundles)
    assert composed.initial_observation_digest == bundles[0].initial_observation_digest
    assert composed.final_observation_digest == bundles[-1].observed_observation_digest
    assert composed.operation_ids == ("increment-0", "increment-1", "increment-2")
    assert len(composed.event_digests) == 3
    assert composed.to_dict()["step_count"] == 3
    assert composed.composition_digest == composed.to_dict()["composition_digest"]
    assert composed.validate_evidence(evidence, require_supported=True)


def test_composition_rejects_gaps_and_target_revision_changes():
    bundles, _ = _chain()
    gap = replace(bundles[1], initial_observation_digest="f" * 64)
    with pytest.raises(CompositionError, match="discontinuous"):
        compose_transition_bundles((bundles[0], gap))
    other_target = replace(bundles[1], target_id="different-system")
    with pytest.raises(CompositionError, match="target identity"):
        compose_transition_bundles((bundles[0], other_target))
    other_revision = replace(bundles[1], target_revision="revision-5")
    with pytest.raises(CompositionError, match="target revision"):
        compose_transition_bundles((bundles[0], other_revision))


def test_composition_requires_observed_outcomes_and_two_steps():
    bundles, _ = _chain()
    missing_outcome = replace(bundles[0], observed_observation_digest="")
    with pytest.raises(CompositionError, match="no observed outcome"):
        compose_transition_bundles((missing_outcome, bundles[1]))
    with pytest.raises(CompositionError, match="at least two"):
        compose_transition_bundles((bundles[0],))


def test_composed_evidence_requires_supported_verification_only_when_requested():
    bundles, evidence = _chain(refuted_step=1)
    composed = compose_transition_bundles(bundles)
    assert composed.validate_evidence(evidence, require_supported=False)
    with pytest.raises(CompositionError, match="supported verification"):
        composed.validate_evidence(evidence, require_supported=True)


def test_composed_evidence_rejects_missing_and_unrelated_evidence_entries():
    bundles, evidence = _chain()
    composed = compose_transition_bundles(bundles)
    incomplete = dict(evidence)
    incomplete.pop(bundles[1].bundle_digest)
    with pytest.raises(CompositionError, match="missing"):
        composed.validate_evidence(incomplete)
    unrelated = dict(evidence)
    unrelated["f" * 64] = next(iter(evidence.values()))
    with pytest.raises(CompositionError, match="unknown"):
        composed.validate_evidence(unrelated)
