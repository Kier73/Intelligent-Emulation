"""Stage-40-inspired structural memory with hypothesis gates and a 256-byte hash WAL.

Only structural digests and witness metadata are retained. Raw pixel bytes are
rejected at the memory boundary. Revisions are copy-on-write snapshots; the
fixed-width WAL is an audit chain, not a replacement for an external snapshot.
"""
from __future__ import annotations

import hashlib
import os
import struct
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from types import MappingProxyType
from typing import Any, Mapping, Sequence

from .interchange import VerificationOutcome, VerificationRecord
from .kernel import canonical_bytes
from .model import Evidence, EvidenceStatus


WAL256_RECORD_BYTES = 256
_WAL256 = struct.Struct("<QBBHQQQ32s32s32s32s32s28s32s")
_ZERO32 = b"\x00" * 32
_ZERO28 = b"\x00" * 28

_EVENT_CODES = {
    "OBSERVE": 1,
    "PROMOTE": 2,
    "CONFLICT": 3,
    "REFUTE": 4,
    "REJECT_RAW": 5,
    "HYPOTHESIS": 6,
}
_STATUS_CODES = {
    "HYPOTHESIS": 1,
    "AUTHORITATIVE": 2,
    "CONFLICT": 3,
    "REFUTED": 4,
    "REJECTED": 5,
}
_EVENT_NAMES = {value: key for key, value in _EVENT_CODES.items()}
_STATUS_NAMES = {value: key for key, value in _STATUS_CODES.items()}

if _WAL256.size != WAL256_RECORD_BYTES:
    raise RuntimeError("structural memory WAL record layout must be exactly 256 bytes")


class StructuralMemoryError(ValueError):
    """Invalid structural memory input, witness, revision, or WAL record."""


class MemoryStatus(str, Enum):
    HYPOTHESIS = "HYPOTHESIS"
    AUTHORITATIVE = "AUTHORITATIVE"
    CONFLICT = "CONFLICT"
    REFUTED = "REFUTED"
    REJECTED = "REJECTED"


def _sha256_bytes(value: str, label: str) -> bytes:
    if type(value) is not str or len(value) != 64:
        raise StructuralMemoryError(f"{label} must be a 64-character SHA-256 digest")
    try:
        raw = bytes.fromhex(value)
    except ValueError as exc:
        raise StructuralMemoryError(f"{label} must be hexadecimal") from exc
    if len(raw) != 32 or value.lower() != value:
        raise StructuralMemoryError(f"{label} must be lowercase SHA-256 hex")
    return raw


def _safe_u64(value: Any, label: str) -> int:
    if type(value) is not int or not 0 <= value <= 0xFFFFFFFFFFFFFFFF:
        raise StructuralMemoryError(f"{label} must be an unsigned 64-bit integer")
    return value


def _canonical_digest(value: Any) -> str:
    return hashlib.sha256(canonical_bytes(value)).hexdigest()


@dataclass(frozen=True, slots=True)
class MemoryFact:
    subject_digest: str
    residual_ppm: int
    threshold_ppm: int
    status: MemoryStatus
    evidence: Evidence
    support_witness_digests: tuple[str, ...]
    refute_witness_digests: tuple[str, ...]
    witness_digests: tuple[str, ...]
    reason: str
    revision_number: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "subject_digest": self.subject_digest,
            "residual_ppm": self.residual_ppm,
            "threshold_ppm": self.threshold_ppm,
            "status": self.status.value,
            "evidence": self.evidence.to_dict(),
            "support_witness_digests": list(self.support_witness_digests),
            "refute_witness_digests": list(self.refute_witness_digests),
            "witness_digests": list(self.witness_digests),
            "reason": self.reason,
            "revision_number": self.revision_number,
        }


@dataclass(frozen=True, slots=True)
class StructuralMemoryRevision:
    revision_number: int
    parent_revision_digest: str
    facts: Mapping[str, MemoryFact]
    delta_subjects: tuple[str, ...]
    revision_digest: str

    def __post_init__(self) -> None:
        object.__setattr__(self, "facts", MappingProxyType(dict(self.facts)))

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema": "intelligent_emulation.structural_memory_revision.v1",
            "revision_number": self.revision_number,
            "parent_revision_digest": self.parent_revision_digest,
            "facts": {key: value.to_dict() for key, value in sorted(self.facts.items())},
            "delta_subjects": list(self.delta_subjects),
            "revision_digest": self.revision_digest,
        }


@dataclass(frozen=True, slots=True)
class StructuralMemoryDecision:
    status: MemoryStatus
    reason: str
    subject_digest: str
    residual_ppm: int
    threshold_ppm: int
    evidence: Evidence
    witness_digests: tuple[str, ...]
    revision_digest: str
    revision_number: int
    authoritative_mutation: bool
    retained_raw_pixel_bytes: int
    wal_record_digest: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status.value,
            "reason": self.reason,
            "subject_digest": self.subject_digest,
            "residual_ppm": self.residual_ppm,
            "threshold_ppm": self.threshold_ppm,
            "evidence": self.evidence.to_dict(),
            "witness_digests": list(self.witness_digests),
            "revision_digest": self.revision_digest,
            "revision_number": self.revision_number,
            "authoritative_mutation": self.authoritative_mutation,
            "retained_raw_pixel_bytes": self.retained_raw_pixel_bytes,
            "wal_record_digest": self.wal_record_digest,
        }


@dataclass(frozen=True, slots=True)
class WAL256Entry:
    sequence: int
    event: str
    status: str
    residual_ppm: int
    threshold_ppm: int
    raw_pixel_bytes: int
    subject_digest: str
    support_witness_digest: str
    refute_witness_digest: str
    previous_record_digest: str
    metadata_digest: str
    record_digest: str


def encode_wal256_record(
    *,
    sequence: int,
    event: str,
    status: str,
    residual_ppm: int,
    threshold_ppm: int,
    raw_pixel_bytes: int,
    subject_digest: str,
    support_witness_digest: str = "",
    refute_witness_digest: str = "",
    previous_record_digest: str = "",
    metadata_digest: str,
) -> bytes:
    """Encode one 256-byte fixed-width record with a SHA-256 hash chain."""
    sequence = _safe_u64(sequence, "sequence")
    residual_ppm = _safe_u64(residual_ppm, "residual_ppm")
    threshold_ppm = _safe_u64(threshold_ppm, "threshold_ppm")
    raw_pixel_bytes = _safe_u64(raw_pixel_bytes, "raw_pixel_bytes")
    if event not in _EVENT_CODES or status not in _STATUS_CODES:
        raise StructuralMemoryError("unknown WAL event or status code")
    subject = _sha256_bytes(subject_digest, "subject_digest")
    support = _ZERO32 if not support_witness_digest else _sha256_bytes(support_witness_digest, "support_witness_digest")
    refute = _ZERO32 if not refute_witness_digest else _sha256_bytes(refute_witness_digest, "refute_witness_digest")
    previous = _ZERO32 if not previous_record_digest else _sha256_bytes(previous_record_digest, "previous_record_digest")
    metadata = _sha256_bytes(metadata_digest, "metadata_digest")
    prefix = _WAL256.pack(
        sequence,
        _EVENT_CODES[event],
        _STATUS_CODES[status],
        0,
        residual_ppm,
        threshold_ppm,
        raw_pixel_bytes,
        subject,
        support,
        refute,
        previous,
        metadata,
        _ZERO28,
        _ZERO32,
    )[:224]
    record_digest = hashlib.sha256(prefix).digest()
    record = prefix + record_digest
    if len(record) != WAL256_RECORD_BYTES:
        raise StructuralMemoryError("internal WAL record length mismatch")
    return record


def verify_wal256_bytes(data: bytes) -> tuple[WAL256Entry, ...]:
    """Verify every fixed-size record, sequence number, padding and hash-chain link."""
    if type(data) is not bytes:
        raise StructuralMemoryError("WAL data must be immutable bytes")
    if len(data) % WAL256_RECORD_BYTES:
        raise StructuralMemoryError("WAL byte length is not a multiple of 256")
    entries: list[WAL256Entry] = []
    previous_digest = _ZERO32
    for index in range(len(data) // WAL256_RECORD_BYTES):
        record = data[index * 256:(index + 1) * 256]
        (
            sequence, event_code, status_code, reserved,
            residual_ppm, threshold_ppm, raw_pixel_bytes,
            subject, support, refute, previous, metadata, padding, record_digest,
        ) = _WAL256.unpack(record)
        if sequence != index + 1:
            raise StructuralMemoryError("WAL sequence is not contiguous")
        if event_code not in _EVENT_NAMES or status_code not in _STATUS_NAMES:
            raise StructuralMemoryError("WAL contains an unknown event or status")
        if reserved != 0 or padding != _ZERO28:
            raise StructuralMemoryError("WAL reserved bytes are non-zero")
        if previous != previous_digest:
            raise StructuralMemoryError("WAL previous-record hash mismatch")
        if hashlib.sha256(record[:224]).digest() != record_digest:
            raise StructuralMemoryError("WAL record hash mismatch")
        event = _EVENT_NAMES[event_code]
        status = _STATUS_NAMES[status_code]
        expected_status = {
            "OBSERVE": "HYPOTHESIS",
            "PROMOTE": "AUTHORITATIVE",
            "CONFLICT": "CONFLICT",
            "REFUTE": "REFUTED",
            "REJECT_RAW": "REJECTED",
            "HYPOTHESIS": "HYPOTHESIS",
        }[event]
        if status != expected_status:
            raise StructuralMemoryError("WAL event/status combination is inconsistent")
        if raw_pixel_bytes and event != "REJECT_RAW":
            raise StructuralMemoryError("raw pixel byte count appears outside a rejection record")
        if event == "REJECT_RAW" and (status != "REJECTED" or raw_pixel_bytes == 0):
            raise StructuralMemoryError("raw pixel rejection event has invalid status or byte count")
        entries.append(WAL256Entry(
            sequence=sequence,
            event=event,
            status=status,
            residual_ppm=residual_ppm,
            threshold_ppm=threshold_ppm,
            raw_pixel_bytes=raw_pixel_bytes,
            subject_digest=subject.hex(),
            support_witness_digest="" if support == _ZERO32 else support.hex(),
            refute_witness_digest="" if refute == _ZERO32 else refute.hex(),
            previous_record_digest="" if previous == _ZERO32 else previous.hex(),
            metadata_digest=metadata.hex(),
            record_digest=record_digest.hex(),
        ))
        previous_digest = record_digest
    return tuple(entries)


class StructuralMemoryStore:
    """Copy-on-write structural memory with witness-gated promotion and a hash WAL."""

    def __init__(self, wal_path: str | Path | None = None) -> None:
        self._wal_path = Path(wal_path) if wal_path is not None else None
        self._wal = bytearray()
        if self._wal_path is not None and self._wal_path.exists():
            existing = self._wal_path.read_bytes()
            entries = verify_wal256_bytes(existing)
            self._wal.extend(existing)
            self._sequence = len(entries)
            self._previous_record_digest = entries[-1].record_digest if entries else ""
        else:
            self._sequence = 0
            self._previous_record_digest = ""
        empty_body = {
            "schema": "intelligent_emulation.structural_memory_revision.v1",
            "revision_number": 0,
            "parent_revision_digest": "",
            "facts": {},
            "delta_subjects": [],
        }
        empty_digest = _canonical_digest(empty_body)
        self._current = StructuralMemoryRevision(
            revision_number=0,
            parent_revision_digest="",
            facts={},
            delta_subjects=(),
            revision_digest=empty_digest,
        )
        self._authoritative_mutations = 0
        self._blocked_promotions = 0
        self._conflicts_preserved = 0
        self._raw_pixel_rejections = 0

    @property
    def current_revision(self) -> StructuralMemoryRevision:
        return self._current

    @property
    def wal_bytes(self) -> bytes:
        return bytes(self._wal)

    @property
    def stats(self) -> Mapping[str, int]:
        return MappingProxyType({
            "authoritative_mutations": self._authoritative_mutations,
            "blocked_promotions": self._blocked_promotions,
            "conflicts_preserved": self._conflicts_preserved,
            "raw_pixel_rejections": self._raw_pixel_rejections,
            "retained_raw_pixel_bytes": 0,
            "wal_record_count": self._sequence,
            "wal_bytes": len(self._wal),
        })

    def _append_wal(
        self,
        *,
        event: str,
        status: MemoryStatus,
        subject_digest: str,
        residual_ppm: int,
        threshold_ppm: int,
        raw_pixel_bytes: int,
        support_digests: tuple[str, ...],
        refute_digests: tuple[str, ...],
        metadata: Mapping[str, Any],
    ) -> str:
        metadata_digest = _canonical_digest(metadata)
        record = encode_wal256_record(
            sequence=self._sequence + 1,
            event=event,
            status=status.value,
            residual_ppm=residual_ppm,
            threshold_ppm=threshold_ppm,
            raw_pixel_bytes=raw_pixel_bytes,
            subject_digest=subject_digest,
            support_witness_digest=support_digests[0] if support_digests else "",
            refute_witness_digest=refute_digests[0] if refute_digests else "",
            previous_record_digest=self._previous_record_digest,
            metadata_digest=metadata_digest,
        )
        if self._wal_path is not None:
            self._wal_path.parent.mkdir(parents=True, exist_ok=True)
            if self._wal_path.exists():
                persisted = self._wal_path.read_bytes()
                verify_wal256_bytes(persisted)
                if persisted != bytes(self._wal):
                    raise StructuralMemoryError("persisted WAL differs from the active in-memory WAL")
            with self._wal_path.open("ab") as stream:
                stream.write(record)
                stream.flush()
                os.fsync(stream.fileno())
        self._wal.extend(record)
        entry = verify_wal256_bytes(bytes(self._wal))[-1]
        self._sequence += 1
        self._previous_record_digest = entry.record_digest
        return entry.record_digest

    @staticmethod
    def _evidence_from_witnesses(witnesses: Sequence[VerificationRecord]) -> tuple[Evidence, tuple[str, ...], tuple[str, ...], tuple[str, ...]]:
        evidence = Evidence.unknown()
        support: set[str] = set()
        refute: set[str] = set()
        all_witnesses: set[str] = set()
        for witness in witnesses:
            if not isinstance(witness, VerificationRecord):
                raise StructuralMemoryError("witnesses must contain VerificationRecord objects")
            all_witnesses.add(witness.record_digest)
            if witness.outcome is VerificationOutcome.SUPPORTED:
                evidence = evidence.join(Evidence(supports=True))
                support.add(witness.record_digest)
            elif witness.outcome is VerificationOutcome.REFUTED:
                evidence = evidence.join(Evidence(refutes=True))
                refute.add(witness.record_digest)
            elif witness.outcome is VerificationOutcome.CONFLICTED:
                evidence = evidence.join(Evidence.conflict())
                support.add(witness.record_digest)
                refute.add(witness.record_digest)
        return (
            evidence,
            tuple(sorted(support)),
            tuple(sorted(refute)),
            tuple(sorted(all_witnesses)),
        )

    def record_observation(
        self,
        *,
        subject_digest: str,
        residual_ppm: int,
        threshold_ppm: int,
        witnesses: Sequence[VerificationRecord] = (),
        raw_pixel_bytes: int = 0,
    ) -> StructuralMemoryDecision:
        """Record a structural hypothesis and promote only with low residual + support witness."""
        _sha256_bytes(subject_digest, "subject_digest")
        residual_ppm = _safe_u64(residual_ppm, "residual_ppm")
        threshold_ppm = _safe_u64(threshold_ppm, "threshold_ppm")
        raw_pixel_bytes = _safe_u64(raw_pixel_bytes, "raw_pixel_bytes")
        if not isinstance(witnesses, Sequence) or isinstance(witnesses, (str, bytes)):
            raise StructuralMemoryError("witnesses must be a sequence of VerificationRecord objects")
        for witness in witnesses:
            if not isinstance(witness, VerificationRecord):
                raise StructuralMemoryError("witnesses must contain VerificationRecord objects")
            if witness.subject_digest != subject_digest:
                raise StructuralMemoryError("witness subject digest does not match observation; precondition borrowing is forbidden")

        previous = self._current.facts.get(subject_digest)
        prior_evidence = previous.evidence if previous is not None else Evidence.unknown()
        incoming, incoming_support, incoming_refute, incoming_all = self._evidence_from_witnesses(witnesses)
        evidence = prior_evidence.join(incoming)
        support_digests = set(previous.support_witness_digests if previous else ()) | set(incoming_support)
        refute_digests = set(previous.refute_witness_digests if previous else ()) | set(incoming_refute)
        witness_digests = set(previous.witness_digests if previous else ()) | set(incoming_all)
        support_tuple = tuple(sorted(support_digests))
        refute_tuple = tuple(sorted(refute_digests))
        witness_tuple = tuple(sorted(witness_digests))

        if raw_pixel_bytes:
            status = MemoryStatus.REJECTED
            reason = "RAW_PIXEL_BYTES_REJECTED"
            event = "REJECT_RAW"
            fact = None
            revision = self._current
            authoritative_mutation = False
        else:
            if evidence.status is EvidenceStatus.CONFLICT:
                status = MemoryStatus.CONFLICT
                reason = "CONTRADICTORY_WITNESSES_PRESERVED"
                event = "CONFLICT"
            elif evidence.refutes:
                status = MemoryStatus.REFUTED
                reason = "WITNESS_REFUTES_SUBJECT"
                event = "REFUTE"
            elif residual_ppm > threshold_ppm:
                status = MemoryStatus.HYPOTHESIS
                reason = "RESIDUAL_ABOVE_PROMOTION_THRESHOLD"
                event = "HYPOTHESIS"
            elif evidence.supports:
                status = MemoryStatus.AUTHORITATIVE
                reason = "LOW_RESIDUAL_WITH_SUBJECT_BOUND_WITNESS"
                event = "PROMOTE"
            else:
                status = MemoryStatus.HYPOTHESIS
                reason = "WITNESS_REQUIRED_FOR_PROMOTION"
                event = "OBSERVE"

            next_revision_number = self._current.revision_number + 1
            fact = MemoryFact(
                subject_digest=subject_digest,
                residual_ppm=residual_ppm,
                threshold_ppm=threshold_ppm,
                status=status,
                evidence=evidence,
                support_witness_digests=support_tuple,
                refute_witness_digests=refute_tuple,
                witness_digests=witness_tuple,
                reason=reason,
                revision_number=next_revision_number,
            )
            next_facts = dict(self._current.facts)
            next_facts[subject_digest] = fact
            revision_body = {
                "schema": "intelligent_emulation.structural_memory_revision.v1",
                "revision_number": next_revision_number,
                "parent_revision_digest": self._current.revision_digest,
                "facts": {key: value.to_dict() for key, value in sorted(next_facts.items())},
                "delta_subjects": [subject_digest],
            }
            revision_digest = _canonical_digest(revision_body)
            revision = StructuralMemoryRevision(
                revision_number=next_revision_number,
                parent_revision_digest=self._current.revision_digest,
                facts=next_facts,
                delta_subjects=(subject_digest,),
                revision_digest=revision_digest,
            )
            authoritative_mutation = (
                status is MemoryStatus.AUTHORITATIVE
                and (previous is None or previous.status is not MemoryStatus.AUTHORITATIVE)
            )
        metadata = {
            "reason": reason,
            "status": status.value,
            "witness_digests": list(witness_tuple),
            "support_witness_digests": list(support_tuple),
            "refute_witness_digests": list(refute_tuple),
            "parent_revision_digest": self._current.parent_revision_digest,
            "revision_digest": revision.revision_digest,
        }
        wal_event_digest = self._append_wal(
            event=event,
            status=status,
            subject_digest=subject_digest,
            residual_ppm=residual_ppm,
            threshold_ppm=threshold_ppm,
            raw_pixel_bytes=raw_pixel_bytes,
            support_digests=support_tuple,
            refute_digests=refute_tuple,
            metadata=metadata,
        )
        if raw_pixel_bytes:
            self._raw_pixel_rejections += 1
            self._blocked_promotions += 1
        else:
            self._current = revision
            if authoritative_mutation:
                self._authoritative_mutations += 1
            if status in {MemoryStatus.HYPOTHESIS, MemoryStatus.REFUTED}:
                self._blocked_promotions += 1
            if status is MemoryStatus.CONFLICT:
                self._conflicts_preserved += 1
        return StructuralMemoryDecision(
            status=status,
            reason=reason,
            subject_digest=subject_digest,
            residual_ppm=residual_ppm,
            threshold_ppm=threshold_ppm,
            evidence=evidence,
            witness_digests=witness_tuple,
            revision_digest=revision.revision_digest,
            revision_number=revision.revision_number,
            authoritative_mutation=authoritative_mutation,
            retained_raw_pixel_bytes=0,
            wal_record_digest=wal_event_digest,
        )

    def verify_wal(self) -> tuple[WAL256Entry, ...]:
        """Verify the current in-memory and, when configured, persisted WAL chain."""
        if self._wal_path is not None and self._wal_path.exists():
            persisted = self._wal_path.read_bytes()
            if persisted != bytes(self._wal):
                raise StructuralMemoryError("persisted WAL differs from the active in-memory WAL")
        return verify_wal256_bytes(bytes(self._wal))


__all__ = [
    "WAL256_RECORD_BYTES",
    "StructuralMemoryError",
    "MemoryStatus",
    "MemoryFact",
    "StructuralMemoryRevision",
    "StructuralMemoryDecision",
    "WAL256Entry",
    "encode_wal256_record",
    "verify_wal256_bytes",
    "StructuralMemoryStore",
]
