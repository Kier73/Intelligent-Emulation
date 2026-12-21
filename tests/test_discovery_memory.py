from __future__ import annotations

import hashlib

import pytest

from intelligent_emulation.cross_lane import (
    discover_cross_lane_relations, discover_multi_lane_relations,
)
from intelligent_emulation.discovery_memory import (
    DiscoveryMemoryError, record_cross_lane_discoveries,
)
from intelligent_emulation.interchange import VerificationOutcome, VerificationRecord
from intelligent_emulation.structural_memory import (
    MemoryStatus, StructuralMemoryStore,
)


def _report(*, break_holdout=False):
    frames = [
        bytes((x, (3 * x + 5) & 0xFF))
        for x in ((index * 7) & 0xFF for index in range(10))
    ]
    if break_holdout:
        x = frames[-1][0]
        frames[-1] = bytes((x, (3 * x + 6) & 0xFF))
    return discover_cross_lane_relations(
        frames, source_lanes=(0,), target_lanes=(1,),
        validation=2, holdout=2,
    )


def _witness(subject_digest, outcome, verifier):
    return VerificationRecord(
        subject_digest=subject_digest,
        verifier_id=verifier,
        verifier_version="1",
        method="independent-cross-lane-vector-check",
        outcome=outcome,
        scope={"claim": "cross-lane relation", "exact_subject": subject_digest},
        evidence_digests=(subject_digest,),
        assumptions=("witness is bound to the exact relation digest",),
    )


def test_discoveries_enter_memory_as_hypotheses_without_witnesses():
    report = _report()
    store = StructuralMemoryStore()
    decisions = record_cross_lane_discoveries(store, report)
    assert len(decisions) == 1
    assert decisions[0].status is MemoryStatus.HYPOTHESIS
    assert decisions[0].reason == "WITNESS_REQUIRED_FOR_PROMOTION"
    assert store.current_revision.facts[decisions[0].subject_digest].status is MemoryStatus.HYPOTHESIS
    assert len(store.verify_wal()) == 1


def test_subject_bound_independent_witness_promotes_exact_relation():
    report = _report()
    relation = report.relations[0]
    store = StructuralMemoryStore()
    witness = _witness(
        relation.relation_digest, VerificationOutcome.SUPPORTED, "observer.alpha",
    )
    decision, = record_cross_lane_discoveries(
        store, report,
        witnesses_by_relation={relation.relation_digest: (witness,)},
    )
    assert decision.status is MemoryStatus.AUTHORITATIVE
    assert decision.authoritative_mutation is True


def test_holdout_residual_blocks_promotion_even_with_support_witness():
    report = _report(break_holdout=True)
    relation = report.relations[0]
    store = StructuralMemoryStore()
    witness = _witness(
        relation.relation_digest, VerificationOutcome.SUPPORTED, "observer.alpha",
    )
    decision, = record_cross_lane_discoveries(
        store, report,
        witnesses_by_relation={relation.relation_digest: (witness,)},
    )
    assert decision.status is MemoryStatus.HYPOTHESIS
    assert decision.residual_ppm == 250000
    assert decision.reason == "RESIDUAL_ABOVE_PROMOTION_THRESHOLD"


def test_conflicting_subject_bound_witnesses_remain_conflict():
    report = _report()
    relation = report.relations[0]
    store = StructuralMemoryStore()
    witnesses = (
        _witness(relation.relation_digest, VerificationOutcome.SUPPORTED, "observer.alpha"),
        _witness(relation.relation_digest, VerificationOutcome.REFUTED, "observer.beta"),
    )
    decision, = record_cross_lane_discoveries(
        store, report,
        witnesses_by_relation={relation.relation_digest: witnesses},
    )
    assert decision.status is MemoryStatus.CONFLICT
    assert decision.evidence.status.value == "conflict"


def test_memory_adapter_rejects_witness_borrowing_and_unknown_relation():
    report = _report()
    relation = report.relations[0]
    store = StructuralMemoryStore()
    wrong = _witness("f" * 64, VerificationOutcome.SUPPORTED, "observer.other")
    with pytest.raises(DiscoveryMemoryError, match="exact relation"):
        record_cross_lane_discoveries(
            store, report,
            witnesses_by_relation={relation.relation_digest: (wrong,)},
        )
    assert store.current_revision.revision_number == 0
    with pytest.raises(DiscoveryMemoryError, match="unknown relations"):
        record_cross_lane_discoveries(store, report, witnesses_by_relation={"e" * 64: ()})


def test_memory_adapter_rejects_invalid_residual_threshold():
    with pytest.raises(DiscoveryMemoryError, match="threshold_ppm"):
        record_cross_lane_discoveries(StructuralMemoryStore(), _report(), threshold_ppm=-1)



def test_multi_lane_discovery_enters_structural_memory_as_hypothesis():
    frames = []
    for index in range(12):
        left = (index * 7) & 0xFF
        right = (index * 13) & 0xFF
        frames.append(bytes((left, right, (left + right + 9) & 0xFF)))
    report = discover_multi_lane_relations(
        frames, source_lanes=(0, 1), target_lanes=(2,),
        validation=3, holdout=3,
    )
    store = StructuralMemoryStore()
    decision, = record_cross_lane_discoveries(store, report)
    assert decision.status is MemoryStatus.HYPOTHESIS
    assert decision.residual_ppm == 0
