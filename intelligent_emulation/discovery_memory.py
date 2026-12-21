"""Promotion-gated bridge from cross-lane discoveries to structural memory.

Candidate laws are recorded as hypotheses by default. Only subject-bound
VerificationRecord witnesses can promote a low-residual relation. Conflicting
witnesses are delegated to StructuralMemoryStore and remain explicit.
"""
from __future__ import annotations

from typing import Mapping, Sequence

from .cross_lane import CrossLaneDiscoveryReport, MultiLaneDiscoveryReport
from .interchange import InterchangeError, VerificationRecord
from .structural_memory import (
    StructuralMemoryDecision, StructuralMemoryStore,
)


class DiscoveryMemoryError(InterchangeError):
    """Invalid discovery report, witness mapping, or memory adapter input."""


def record_cross_lane_discoveries(
    store: StructuralMemoryStore,
    report: CrossLaneDiscoveryReport,
    *,
    witnesses_by_relation: Mapping[str, Sequence[VerificationRecord]] | None = None,
    threshold_ppm: int = 0,
) -> tuple[StructuralMemoryDecision, ...]:
    """Persist each relation as a hypothesis unless exact-subject witnesses admit it.

    Residual is computed from the independent validation and holdout suffixes.
    Training fit is not counted as evidence of generalization. The default
    zero threshold requires no validation/holdout mismatches for promotion.
    """
    if not isinstance(store, StructuralMemoryStore):
        raise DiscoveryMemoryError("store must be a StructuralMemoryStore")
    if not isinstance(report, (CrossLaneDiscoveryReport, MultiLaneDiscoveryReport)):
        raise DiscoveryMemoryError("report must be a cross-lane or multi-lane discovery report")
    if type(threshold_ppm) is not int or not 0 <= threshold_ppm <= 1_000_000:
        raise DiscoveryMemoryError("threshold_ppm must be an integer in [0, 1000000]")

    relation_digests = tuple(item.relation_digest for item in report.relations)
    if len(relation_digests) != len(set(relation_digests)):
        raise DiscoveryMemoryError("report contains duplicate relation digests")
    witness_map = witnesses_by_relation or {}
    if not isinstance(witness_map, Mapping):
        raise DiscoveryMemoryError("witnesses_by_relation must be a mapping")
    if any(type(key) is not str for key in witness_map):
        raise DiscoveryMemoryError("witness mapping keys must be relation digests")
    unknown = set(witness_map) - set(relation_digests)
    if unknown:
        raise DiscoveryMemoryError(
            "witness mapping references unknown relations: " + ", ".join(sorted(unknown))
        )
    # Validate the complete witness map before mutating the append-only store.
    for relation_digest, witnesses in witness_map.items():
        if not isinstance(witnesses, Sequence) or isinstance(witnesses, (str, bytes)):
            raise DiscoveryMemoryError("relation witnesses must be a sequence")
        for witness in witnesses:
            if not isinstance(witness, VerificationRecord):
                raise DiscoveryMemoryError("relation witnesses must be VerificationRecord values")
            if witness.subject_digest != relation_digest:
                raise DiscoveryMemoryError("witness subject digest must match its exact relation")

    decisions = []
    for relation in report.relations:
        denominator = relation.validation_count + relation.holdout_count
        mismatches = relation.validation_mismatches + relation.holdout_mismatches
        residual_ppm = (mismatches * 1_000_000) // denominator
        witnesses = witness_map.get(relation.relation_digest, ())
        decisions.append(store.record_observation(
            subject_digest=relation.relation_digest,
            residual_ppm=residual_ppm,
            threshold_ppm=threshold_ppm,
            witnesses=tuple(witnesses),
        ))
    return tuple(decisions)


__all__ = ["DiscoveryMemoryError", "record_cross_lane_discoveries"]
