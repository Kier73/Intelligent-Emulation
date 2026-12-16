from __future__ import annotations

import hashlib

import pytest

from intelligent_emulation.interchange import VerificationOutcome, VerificationRecord
from intelligent_emulation.structural_memory import (
    MemoryStatus,
    StructuralMemoryError,
    StructuralMemoryStore,
    WAL256_RECORD_BYTES,
    verify_wal256_bytes,
)


def subject(label: str) -> str:
    return hashlib.sha256(label.encode()).hexdigest()


def witness(
    digest: str,
    outcome: VerificationOutcome,
    verifier: str,
) -> VerificationRecord:
    return VerificationRecord(
        subject_digest=digest,
        verifier_id=verifier,
        verifier_version="1.0",
        method="test-independent-witness",
        outcome=outcome,
        scope={"claim": "structural-observation-consistent", "exact_subject": digest},
        evidence_digests=(digest,),
        assumptions=("test witness is bound to the exact subject digest",),
    )


def test_stage40_high_residual_is_blocked_without_authoritative_mutation() -> None:
    store = StructuralMemoryStore()
    result = store.record_observation(
        subject_digest=subject("high-residual"),
        residual_ppm=1_470_000,
        threshold_ppm=400_000,
    )
    assert result.status is MemoryStatus.HYPOTHESIS
    assert result.reason == "RESIDUAL_ABOVE_PROMOTION_THRESHOLD"
    assert result.authoritative_mutation is False
    assert store.stats["authoritative_mutations"] == 0
    assert store.stats["blocked_promotions"] == 1


def test_stage40_low_residual_without_witness_stays_hypothesis() -> None:
    store = StructuralMemoryStore()
    result = store.record_observation(
        subject_digest=subject("low-residual-no-witness"),
        residual_ppm=50_000,
        threshold_ppm=400_000,
    )
    assert result.status is MemoryStatus.HYPOTHESIS
    assert result.reason == "WITNESS_REQUIRED_FOR_PROMOTION"
    assert result.authoritative_mutation is False


def test_stage40_subject_bound_witness_promotes_low_residual() -> None:
    store = StructuralMemoryStore()
    digest = subject("witnessed-observation")
    result = store.record_observation(
        subject_digest=digest,
        residual_ppm=50_000,
        threshold_ppm=400_000,
        witnesses=(witness(digest, VerificationOutcome.SUPPORTED, "observer.alpha"),),
    )
    assert result.status is MemoryStatus.AUTHORITATIVE
    assert result.authoritative_mutation is True
    assert store.stats["authoritative_mutations"] == 1


def test_stage40_contradictory_witness_is_preserved_as_conflict() -> None:
    store = StructuralMemoryStore()
    digest = subject("contradictory-observation")
    support = witness(digest, VerificationOutcome.SUPPORTED, "observer.alpha")
    refute = witness(digest, VerificationOutcome.REFUTED, "observer.beta")
    first = store.record_observation(
        subject_digest=digest,
        residual_ppm=10_000,
        threshold_ppm=400_000,
        witnesses=(support,),
    )
    second = store.record_observation(
        subject_digest=digest,
        residual_ppm=10_000,
        threshold_ppm=400_000,
        witnesses=(refute,),
    )
    assert first.status is MemoryStatus.AUTHORITATIVE
    assert second.status is MemoryStatus.CONFLICT
    assert second.evidence.status.value == "conflict"
    fact = store.current_revision.facts[digest]
    assert fact.support_witness_digests == (support.record_digest,)
    assert fact.refute_witness_digests == (refute.record_digest,)
    assert len(fact.witness_digests) == 2
    assert store.stats["conflicts_preserved"] == 1


def test_stage40_raw_pixel_bytes_are_rejected_and_never_retained() -> None:
    store = StructuralMemoryStore()
    before = store.current_revision
    result = store.record_observation(
        subject_digest=subject("raw-pixel-attempt"),
        residual_ppm=0,
        threshold_ppm=400_000,
        raw_pixel_bytes=4096,
    )
    assert result.status is MemoryStatus.REJECTED
    assert result.retained_raw_pixel_bytes == 0
    assert store.current_revision is before
    assert store.stats["retained_raw_pixel_bytes"] == 0
    assert store.stats["raw_pixel_rejections"] == 1


def test_precondition_borrowing_from_another_subject_is_rejected() -> None:
    store = StructuralMemoryStore()
    with pytest.raises(StructuralMemoryError, match="precondition borrowing"):
        store.record_observation(
            subject_digest=subject("subject-a"),
            residual_ppm=0,
            threshold_ppm=400_000,
            witnesses=(witness(subject("subject-b"), VerificationOutcome.SUPPORTED, "observer.beta"),),
        )


def test_copy_on_write_revisions_leave_prior_snapshots_unchanged() -> None:
    store = StructuralMemoryStore()
    first_digest = subject("first")
    second_digest = subject("second")
    first = store.record_observation(
        subject_digest=first_digest,
        residual_ppm=50_000,
        threshold_ppm=400_000,
    )
    revision_one = store.current_revision
    second = store.record_observation(
        subject_digest=second_digest,
        residual_ppm=60_000,
        threshold_ppm=400_000,
    )
    revision_two = store.current_revision
    assert first.revision_number == 1
    assert second.revision_number == 2
    assert first_digest in revision_one.facts
    assert second_digest not in revision_one.facts
    assert first_digest in revision_two.facts and second_digest in revision_two.facts
    assert revision_two.parent_revision_digest == revision_one.revision_digest
    assert revision_one.revision_digest != revision_two.revision_digest


def test_wal256_has_fixed_records_and_valid_hash_chain() -> None:
    store = StructuralMemoryStore()
    store.record_observation(
        subject_digest=subject("wal-one"),
        residual_ppm=50_000,
        threshold_ppm=400_000,
    )
    store.record_observation(
        subject_digest=subject("wal-two"),
        residual_ppm=1_470_000,
        threshold_ppm=400_000,
    )
    store.record_observation(
        subject_digest=subject("wal-raw"),
        residual_ppm=0,
        threshold_ppm=400_000,
        raw_pixel_bytes=128,
    )
    raw = store.wal_bytes
    assert len(raw) == 3 * WAL256_RECORD_BYTES
    entries = verify_wal256_bytes(raw)
    assert [entry.sequence for entry in entries] == [1, 2, 3]
    assert entries[2].event == "REJECT_RAW"
    assert entries[2].raw_pixel_bytes == 128
    assert store.verify_wal() == entries


def test_wal256_detects_record_tampering_and_partial_records() -> None:
    store = StructuralMemoryStore()
    store.record_observation(
        subject_digest=subject("wal-tamper"),
        residual_ppm=50_000,
        threshold_ppm=400_000,
    )
    raw = bytearray(store.wal_bytes)
    raw[80] ^= 1
    with pytest.raises(StructuralMemoryError, match="record hash mismatch"):
        verify_wal256_bytes(bytes(raw))
    with pytest.raises(StructuralMemoryError, match="multiple of 256"):
        verify_wal256_bytes(store.wal_bytes + b"x")


def test_wal256_persisted_file_is_verified_before_append(tmp_path) -> None:
    path = tmp_path / "structural-memory.wal256"
    store = StructuralMemoryStore(path)
    store.record_observation(
        subject_digest=subject("persisted-one"),
        residual_ppm=50_000,
        threshold_ppm=400_000,
    )
    store.record_observation(
        subject_digest=subject("persisted-two"),
        residual_ppm=0,
        threshold_ppm=400_000,
        raw_pixel_bytes=64,
    )
    assert path.stat().st_size == 2 * WAL256_RECORD_BYTES
    assert len(verify_wal256_bytes(path.read_bytes())) == 2
    path.write_bytes(path.read_bytes()[:-1] + b"x")
    with pytest.raises(StructuralMemoryError):
        store.record_observation(
            subject_digest=subject("persisted-three"),
            residual_ppm=0,
            threshold_ppm=400_000,
        )
