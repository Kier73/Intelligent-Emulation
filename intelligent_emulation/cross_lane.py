"""Bounded cross-lane byte-law discovery with untouched evaluation suffixes.

This module searches for simple pairwise relations between byte lanes. It is
intentionally narrower than general symbolic discovery: each candidate is
fitted on a training prefix only, then scored on disjoint validation and holdout
suffixes. The holdout is never used to select a relation.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

from .kernel import digest


SCHEMA = "intelligent_emulation.cross-lane-discovery.v1"
MAX_AUTOMATIC_WIDTH = 64
DEFAULT_MAX_PAIRS = 4096


class CrossLaneError(ValueError):
    """Invalid byte traces, lane selections, or discovery resource limits."""


@dataclass(frozen=True, slots=True)
class CrossLaneRelation:
    """A candidate relation from one observed source lane to a target lane."""

    source_lane: int
    target_lane: int
    kind: str
    parameters: tuple[int, ...]
    training_count: int
    validation_count: int
    holdout_count: int
    validation_mismatches: int
    holdout_mismatches: int

    def __post_init__(self) -> None:
        if type(self.source_lane) is not int or self.source_lane < 0:
            raise CrossLaneError("source_lane must be a non-negative integer")
        if type(self.target_lane) is not int or self.target_lane < 0:
            raise CrossLaneError("target_lane must be a non-negative integer")
        if self.source_lane == self.target_lane:
            raise CrossLaneError("source and target lanes must differ")
        if self.kind == "affine_mod256":
            if len(self.parameters) != 2 or any(
                type(value) is not int or not 0 <= value <= 255
                for value in self.parameters
            ):
                raise CrossLaneError("affine parameters must be (multiplier, offset) bytes")
        elif self.kind == "xor_mask":
            if len(self.parameters) != 1 or type(self.parameters[0]) is not int or not 0 <= self.parameters[0] <= 255:
                raise CrossLaneError("xor_mask requires one byte parameter")
        else:
            raise CrossLaneError(f"unsupported relation kind: {self.kind}")
        for value, label in (
            (self.training_count, "training_count"),
            (self.validation_count, "validation_count"),
            (self.holdout_count, "holdout_count"),
        ):
            if type(value) is not int or value < 1:
                raise CrossLaneError(f"{label} must be positive")
        if not 0 <= self.validation_mismatches <= self.validation_count:
            raise CrossLaneError("validation mismatch count is outside its split")
        if not 0 <= self.holdout_mismatches <= self.holdout_count:
            raise CrossLaneError("holdout mismatch count is outside its split")

    def evaluate(self, snapshot: bytes | bytearray | memoryview) -> int:
        data = bytes(snapshot)
        if self.source_lane >= len(data):
            raise CrossLaneError("snapshot is narrower than relation source lane")
        source = data[self.source_lane]
        if self.kind == "affine_mod256":
            multiplier, offset = self.parameters
            return (multiplier * source + offset) & 0xFF
        return source ^ self.parameters[0]

    @property
    def validation_exact(self) -> bool:
        return self.validation_mismatches == 0

    @property
    def holdout_exact(self) -> bool:
        return self.holdout_mismatches == 0

    @property
    def relation_digest(self) -> str:
        return digest(self.to_dict())

    def to_dict(self) -> dict[str, object]:
        return {
            "source_lane": self.source_lane,
            "target_lane": self.target_lane,
            "kind": self.kind,
            "parameters": list(self.parameters),
            "training_count": self.training_count,
            "validation_count": self.validation_count,
            "holdout_count": self.holdout_count,
            "validation_mismatches": self.validation_mismatches,
            "holdout_mismatches": self.holdout_mismatches,
            "validation_exact": self.validation_exact,
            "holdout_exact": self.holdout_exact,
            "relation_digest": digest({
                "source_lane": self.source_lane,
                "target_lane": self.target_lane,
                "kind": self.kind,
                "parameters": list(self.parameters),
                "training_count": self.training_count,
                "validation_count": self.validation_count,
                "holdout_count": self.holdout_count,
                "validation_mismatches": self.validation_mismatches,
                "holdout_mismatches": self.holdout_mismatches,
            }),
        }


@dataclass(frozen=True, slots=True)
class CrossLaneDiscoveryReport:
    """Immutable result with explicit split and search-budget accounting."""

    snapshot_count: int
    width: int
    training_count: int
    validation_count: int
    holdout_count: int
    candidate_pairs_examined: int
    relations: tuple[CrossLaneRelation, ...]
    schema: str = SCHEMA

    @property
    def validated_relations(self) -> tuple[CrossLaneRelation, ...]:
        """Relations exact on validation; holdout remains a separate evaluation."""
        return tuple(item for item in self.relations if item.validation_exact)

    @property
    def holdout_exact_relations(self) -> tuple[CrossLaneRelation, ...]:
        return tuple(item for item in self.relations if item.holdout_exact)

    def to_dict(self) -> dict[str, object]:
        payload = {
            "schema": self.schema,
            "snapshot_count": self.snapshot_count,
            "width": self.width,
            "training_count": self.training_count,
            "validation_count": self.validation_count,
            "holdout_count": self.holdout_count,
            "candidate_pairs_examined": self.candidate_pairs_examined,
            "relations": [item.to_dict() for item in self.relations],
            "scope": "pairwise-byte-relations-fitted-on-training-prefix-only",
            "holdout_policy": "evaluation-only-never-used-for-candidate-selection",
        }
        return {**payload, "report_digest": digest(payload)}


def _lane_selection(
    selected: Sequence[int] | None, width: int, label: str
) -> tuple[int, ...]:
    if selected is None:
        return tuple(range(width))
    if isinstance(selected, (str, bytes)):
        raise CrossLaneError(f"{label} must be a sequence of lane indices")
    result = tuple(selected)
    if not result:
        raise CrossLaneError(f"{label} must not be empty")
    if any(type(index) is not int or not 0 <= index < width for index in result):
        raise CrossLaneError(f"{label} contains an index outside trace width")
    if len(result) != len(set(result)):
        raise CrossLaneError(f"{label} must contain unique indices")
    return result


def _best_affine(
    source: Sequence[int], target: Sequence[int]
) -> tuple[int, int] | None:
    """Find the least-complex exact y = a*x+b (mod 256) training relation."""
    x0, y0 = source[0], target[0]
    candidates: list[tuple[tuple[int, ...], tuple[int, int]]] = []
    for multiplier in range(256):
        offset = (y0 - multiplier * x0) & 0xFF
        if all(
            ((multiplier * x + offset) & 0xFF) == y
            for x, y in zip(source, target)
        ):
            # Prefer identity/copy, then low-complexity byte coefficients.
            rank = (
                0 if (multiplier, offset) == (1, 0) else 1,
                multiplier.bit_count() + offset.bit_count(),
                multiplier.bit_count(),
                multiplier,
                offset,
            )
            candidates.append((rank, (multiplier, offset)))
    return min(candidates, key=lambda item: item[0])[1] if candidates else None


def discover_cross_lane_relations(
    snapshots: Sequence[bytes | bytearray | memoryview],
    *,
    source_lanes: Sequence[int] | None = None,
    target_lanes: Sequence[int] | None = None,
    validation: int = 2,
    holdout: int = 2,
    max_pairs: int = DEFAULT_MAX_PAIRS,
) -> CrossLaneDiscoveryReport:
    """Discover pairwise affine-mod-256 and XOR byte-lane relations.

    The chronological trace is split into training, validation and holdout.
    Candidate coefficients are selected using training only. Validation and
    holdout mismatch counts are reported separately and never feed selection.
    For wide snapshots, callers must explicitly choose both lane sets.
    """
    if isinstance(snapshots, (str, bytes, bytearray, memoryview)):
        raise CrossLaneError("snapshots must be a sequence of fixed-width byte frames")
    frames = tuple(bytes(frame) for frame in snapshots)
    if len(frames) < 5:
        raise CrossLaneError("at least five snapshots are required")
    widths = {len(frame) for frame in frames}
    if len(widths) != 1 or not next(iter(widths)):
        raise CrossLaneError("snapshots must have one common non-zero width")
    width = next(iter(widths))
    if type(validation) is not int or validation < 1:
        raise CrossLaneError("validation must be a positive integer")
    if type(holdout) is not int or holdout < 1:
        raise CrossLaneError("holdout must be a positive integer")
    training_count = len(frames) - validation - holdout
    if training_count < 2:
        raise CrossLaneError("at least two training snapshots are required")
    if type(max_pairs) is not int or max_pairs < 1:
        raise CrossLaneError("max_pairs must be a positive integer")
    if width > MAX_AUTOMATIC_WIDTH and (
        source_lanes is None or target_lanes is None
    ):
        raise CrossLaneError(
            "wide traces require explicit source_lanes and target_lanes"
        )

    sources = _lane_selection(source_lanes, width, "source_lanes")
    targets = _lane_selection(target_lanes, width, "target_lanes")
    pairs = tuple(
        (source, target)
        for target in targets
        for source in sources
        if source != target
    )
    if len(pairs) > max_pairs:
        raise CrossLaneError(
            f"candidate pair count {len(pairs)} exceeds max_pairs={max_pairs}"
        )

    training = frames[:training_count]
    validation_frames = frames[training_count:training_count + validation]
    holdout_frames = frames[training_count + validation:]
    relations: list[CrossLaneRelation] = []

    for source_lane, target_lane in pairs:
        x_train = tuple(frame[source_lane] for frame in training)
        y_train = tuple(frame[target_lane] for frame in training)
        if len(set(x_train)) < 2 or len(set(y_train)) < 2:
            continue

        affine = _best_affine(x_train, y_train)
        candidates: list[tuple[str, tuple[int, ...]]] = []
        if affine is not None:
            candidates.append(("affine_mod256", affine))
        xor_mask = x_train[0] ^ y_train[0]
        if all((x ^ xor_mask) == y for x, y in zip(x_train, y_train)):
            candidates.append(("xor_mask", (xor_mask,)))

        for kind, parameters in candidates:
            def predict(frame: bytes) -> int:
                source = frame[source_lane]
                if kind == "affine_mod256":
                    multiplier, offset = parameters
                    return (multiplier * source + offset) & 0xFF
                return source ^ parameters[0]

            validation_mismatches = sum(
                predict(frame) != frame[target_lane]
                for frame in validation_frames
            )
            holdout_mismatches = sum(
                predict(frame) != frame[target_lane]
                for frame in holdout_frames
            )
            relations.append(CrossLaneRelation(
                source_lane=source_lane,
                target_lane=target_lane,
                kind=kind,
                parameters=parameters,
                training_count=training_count,
                validation_count=validation,
                holdout_count=holdout,
                validation_mismatches=validation_mismatches,
                holdout_mismatches=holdout_mismatches,
            ))

    relations.sort(key=lambda item: (
        item.target_lane, item.source_lane,
        0 if item.kind == "affine_mod256" else 1,
        item.parameters,
    ))
    return CrossLaneDiscoveryReport(
        snapshot_count=len(frames),
        width=width,
        training_count=training_count,
        validation_count=validation,
        holdout_count=holdout,
        candidate_pairs_examined=len(pairs),
        relations=tuple(relations),
    )
