"""Bounded cross-lane byte-law discovery with untouched evaluation suffixes.

This module searches for simple pairwise relations between byte lanes. It is
intentionally narrower than general symbolic discovery: each candidate is
fitted on a training prefix only, then scored on disjoint validation and holdout
suffixes. The holdout is never used to select a relation.
"""
from __future__ import annotations

from dataclasses import dataclass
from itertools import combinations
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

    def predict_value(self, source_value: int) -> int:
        if type(source_value) is not int or not 0 <= source_value <= 255:
            raise CrossLaneError("source_value must be a byte")
        if self.kind == "affine_mod256":
            multiplier, offset = self.parameters
            return (multiplier * source_value + offset) & 0xFF
        return source_value ^ self.parameters[0]

    def evaluate(self, snapshot: bytes | bytearray | memoryview) -> int:
        data = bytes(snapshot)
        if self.source_lane >= len(data):
            raise CrossLaneError("snapshot is narrower than relation source lane")
        return self.predict_value(data[self.source_lane])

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


@dataclass(frozen=True, slots=True)
class CrossLaneProbePlan:
    """A deterministic input choice that separates candidate byte relations."""

    source_lane: int
    target_lane: int
    source_value: int
    candidate_relation_digests: tuple[str, ...]
    candidate_predictions: tuple[tuple[str, int], ...]
    partitions: tuple[tuple[int, tuple[str, ...]], ...]
    distinguished_pairs: int
    status: str
    schema: str = "intelligent_emulation.cross-lane-probe-plan.v1"

    @property
    def plan_digest(self) -> str:
        return digest(self.to_dict(include_digest=False))

    def to_dict(self, *, include_digest: bool = True) -> dict[str, object]:
        payload = {
            "schema": self.schema,
            "source_lane": self.source_lane,
            "target_lane": self.target_lane,
            "source_value": self.source_value,
            "candidate_relation_digests": list(self.candidate_relation_digests),
            "candidate_predictions": [
                {"relation_digest": relation_digest, "predicted_value": value}
                for relation_digest, value in self.candidate_predictions
            ],
            "partitions": [
                {"predicted_value": value, "relation_digests": list(digests)}
                for value, digests in self.partitions
            ],
            "distinguished_pairs": self.distinguished_pairs,
            "candidate_count": len(self.candidate_relation_digests),
            "status": self.status,
            "execution_status": "not-executed",
        }
        if include_digest:
            payload["plan_digest"] = digest(payload)
        return payload


def plan_cross_lane_probe(
    relations: Sequence[CrossLaneRelation],
    *,
    source_lane: int,
    target_lane: int,
    candidate_values: Sequence[int] = tuple(range(256)),
    max_relations: int = 32,
) -> CrossLaneProbePlan:
    """Choose a byte input that maximally separates candidate lane relations.

    The plan contains predictions only. It does not execute a probe, observe a
    target, eliminate a hypothesis, or promote a relation into memory.
    """
    if isinstance(relations, (str, bytes)):
        raise CrossLaneError("relations must be a sequence of candidate models")
    candidates = tuple(relations)
    if type(max_relations) is not int or max_relations < 2:
        raise CrossLaneError("max_relations must be at least two")
    if not 2 <= len(candidates) <= max_relations:
        raise CrossLaneError("probe planning requires 2..max_relations candidates")
    if any(not isinstance(item, CrossLaneRelation) for item in candidates):
        raise CrossLaneError("relations must contain CrossLaneRelation values")
    if type(source_lane) is not int or type(target_lane) is not int or source_lane == target_lane:
        raise CrossLaneError("source_lane and target_lane must be distinct integer lanes")
    if any(
        item.source_lane != source_lane or item.target_lane != target_lane
        for item in candidates
    ):
        raise CrossLaneError("all candidates must describe the requested lane pair")
    digests = tuple(item.relation_digest for item in candidates)
    if len(digests) != len(set(digests)):
        raise CrossLaneError("candidate relation digests must be unique")
    if isinstance(candidate_values, (str, bytes)):
        raise CrossLaneError("candidate_values must be a sequence of byte values")
    values = tuple(candidate_values)
    if not values or any(type(value) is not int or not 0 <= value <= 255 for value in values):
        raise CrossLaneError("candidate_values must contain bytes")
    if len(values) != len(set(values)):
        raise CrossLaneError("candidate_values must be unique")

    best = None
    for source_value in values:
        predictions = tuple(
            (relation_digest, relation.predict_value(source_value))
            for relation_digest, relation in zip(digests, candidates)
        )
        groups: dict[int, list[str]] = {}
        for relation_digest, predicted in predictions:
            groups.setdefault(predicted, []).append(relation_digest)
        distinguished = (len(candidates) * (len(candidates) - 1) // 2) - sum(
            len(group) * (len(group) - 1) // 2 for group in groups.values()
        )
        largest_group = max(len(group) for group in groups.values())
        score = (distinguished, -largest_group, -source_value)
        if best is None or score > best[0]:
            best = (score, source_value, predictions, groups, distinguished)

    assert best is not None
    _, source_value, predictions, groups, distinguished = best
    partitions = tuple(
        (value, tuple(sorted(group)))
        for value, group in sorted(groups.items())
    )
    return CrossLaneProbePlan(
        source_lane=source_lane,
        target_lane=target_lane,
        source_value=source_value,
        candidate_relation_digests=tuple(sorted(digests)),
        candidate_predictions=tuple(sorted(predictions)),
        partitions=partitions,
        distinguished_pairs=distinguished,
        status=(
            "discriminating-input-found" if distinguished > 0
            else "no-discriminating-input-in-candidate-domain"
        ),
    )


@dataclass(frozen=True, slots=True)
class MultiLaneRelation:
    """A two-source byte relation with an explicit modular/Boolean family."""

    source_lanes: tuple[int, int]
    target_lane: int
    kind: str
    parameters: tuple[int, ...]
    training_count: int
    validation_count: int
    holdout_count: int
    validation_mismatches: int
    holdout_mismatches: int

    def __post_init__(self) -> None:
        sources = tuple(self.source_lanes)
        if len(sources) != 2 or any(type(value) is not int or value < 0 for value in sources):
            raise CrossLaneError("multi-lane relations require two non-negative source lanes")
        if sources[0] == sources[1]:
            raise CrossLaneError("multi-lane source lanes must be distinct")
        if type(self.target_lane) is not int or self.target_lane < 0 or self.target_lane in sources:
            raise CrossLaneError("target_lane must be distinct from both source lanes")
        if self.kind not in {"add_pair_mod256", "sub_pair_mod256", "xor_pair"}:
            raise CrossLaneError(f"unsupported multi-lane relation kind: {self.kind}")
        if len(self.parameters) != 1 or type(self.parameters[0]) is not int or not 0 <= self.parameters[0] <= 255:
            raise CrossLaneError("multi-lane relation requires one byte parameter")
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
        object.__setattr__(self, "source_lanes", sources)
        object.__setattr__(self, "parameters", tuple(self.parameters))

    def predict_values(self, source_values: Sequence[int]) -> int:
        values = tuple(source_values)
        if len(values) != 2 or any(type(value) is not int or not 0 <= value <= 255 for value in values):
            raise CrossLaneError("multi-lane prediction requires two byte values")
        left, right = values
        parameter = self.parameters[0]
        if self.kind == "add_pair_mod256":
            return (left + right + parameter) & 0xFF
        if self.kind == "sub_pair_mod256":
            return (left - right + parameter) & 0xFF
        return left ^ right ^ parameter

    def evaluate(self, snapshot: bytes | bytearray | memoryview) -> int:
        data = bytes(snapshot)
        if max((*self.source_lanes, self.target_lane)) >= len(data):
            raise CrossLaneError("snapshot is narrower than multi-lane relation")
        return self.predict_values(tuple(data[index] for index in self.source_lanes))

    @property
    def validation_exact(self) -> bool:
        return self.validation_mismatches == 0

    @property
    def holdout_exact(self) -> bool:
        return self.holdout_mismatches == 0

    def to_dict(self) -> dict[str, object]:
        payload = {
            "source_lanes": list(self.source_lanes),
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
        }
        return {**payload, "relation_digest": digest(payload)}

    @property
    def relation_digest(self) -> str:
        return digest(self.to_dict())


@dataclass(frozen=True, slots=True)
class MultiLaneDiscoveryReport:
    snapshot_count: int
    width: int
    training_count: int
    validation_count: int
    holdout_count: int
    candidate_triples_examined: int
    relations: tuple[MultiLaneRelation, ...]
    schema: str = "intelligent_emulation.multi-lane-discovery.v1"

    @property
    def validated_relations(self) -> tuple[MultiLaneRelation, ...]:
        return tuple(item for item in self.relations if item.validation_exact)

    @property
    def holdout_exact_relations(self) -> tuple[MultiLaneRelation, ...]:
        return tuple(item for item in self.relations if item.holdout_exact)

    def to_dict(self) -> dict[str, object]:
        payload = {
            "schema": self.schema,
            "snapshot_count": self.snapshot_count,
            "width": self.width,
            "training_count": self.training_count,
            "validation_count": self.validation_count,
            "holdout_count": self.holdout_count,
            "candidate_triples_examined": self.candidate_triples_examined,
            "relations": [item.to_dict() for item in self.relations],
            "scope": "two-source-byte-relations-fitted-on-training-prefix-only",
            "holdout_policy": "evaluation-only-never-used-for-candidate-selection",
        }
        return {**payload, "report_digest": digest(payload)}


def discover_multi_lane_relations(
    snapshots: Sequence[bytes | bytearray | memoryview],
    *,
    source_lanes: Sequence[int],
    target_lanes: Sequence[int],
    validation: int = 2,
    holdout: int = 2,
    max_candidates: int = 4096,
) -> MultiLaneDiscoveryReport:
    """Discover two-source addition, subtraction and XOR byte relations.

    Candidate families are fitted on the training prefix only. Validation and
    holdout suffixes are evaluated independently and never choose parameters.
    Explicit lane selections and a candidate budget are mandatory.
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
    if type(max_candidates) is not int or max_candidates < 1:
        raise CrossLaneError("max_candidates must be a positive integer")

    sources = _lane_selection(source_lanes, width, "source_lanes")
    targets = _lane_selection(target_lanes, width, "target_lanes")
    if len(sources) < 2:
        raise CrossLaneError("multi-source discovery requires at least two source lanes")
    triples = tuple(
        (pair, target)
        for pair in combinations(sources, 2)
        for target in targets
        if target not in pair
    )
    if not triples:
        raise CrossLaneError("lane selections produce no source-pair/target candidates")
    if len(triples) > max_candidates:
        raise CrossLaneError(
            f"candidate triple count {len(triples)} exceeds max_candidates={max_candidates}"
        )

    training = frames[:training_count]
    validation_frames = frames[training_count:training_count + validation]
    holdout_frames = frames[training_count + validation:]
    relations: list[MultiLaneRelation] = []

    for source_pair, target_lane in triples:
        left = tuple(frame[source_pair[0]] for frame in training)
        right = tuple(frame[source_pair[1]] for frame in training)
        target = tuple(frame[target_lane] for frame in training)
        if len(set(left)) < 2 or len(set(right)) < 2 or len(set(target)) < 2:
            continue

        candidates: list[tuple[str, int]] = []
        add_offset = (target[0] - left[0] - right[0]) & 0xFF
        if all(((x + y + add_offset) & 0xFF) == z for x, y, z in zip(left, right, target)):
            candidates.append(("add_pair_mod256", add_offset))
        sub_offset = (target[0] - left[0] + right[0]) & 0xFF
        if all(((x - y + sub_offset) & 0xFF) == z for x, y, z in zip(left, right, target)):
            candidates.append(("sub_pair_mod256", sub_offset))
        xor_mask = target[0] ^ left[0] ^ right[0]
        if all((x ^ y ^ xor_mask) == z for x, y, z in zip(left, right, target)):
            candidates.append(("xor_pair", xor_mask))

        for kind, parameter in candidates:
            relation = MultiLaneRelation(
                source_lanes=source_pair, target_lane=target_lane,
                kind=kind, parameters=(parameter,),
                training_count=training_count,
                validation_count=validation, holdout_count=holdout,
                validation_mismatches=0, holdout_mismatches=0,
            )
            validation_mismatches = sum(
                relation.evaluate(frame) != frame[target_lane]
                for frame in validation_frames
            )
            holdout_mismatches = sum(
                relation.evaluate(frame) != frame[target_lane]
                for frame in holdout_frames
            )
            relations.append(MultiLaneRelation(
                source_lanes=source_pair, target_lane=target_lane,
                kind=kind, parameters=(parameter,),
                training_count=training_count,
                validation_count=validation, holdout_count=holdout,
                validation_mismatches=validation_mismatches,
                holdout_mismatches=holdout_mismatches,
            ))

    relations.sort(key=lambda item: (
        item.target_lane, item.source_lanes, item.kind, item.parameters,
    ))
    return MultiLaneDiscoveryReport(
        snapshot_count=len(frames), width=width,
        training_count=training_count, validation_count=validation,
        holdout_count=holdout, candidate_triples_examined=len(triples),
        relations=tuple(relations),
    )


@dataclass(frozen=True, slots=True)
class MultiLaneProbePlan:
    """A bounded source-byte pair that separates competing two-source laws."""

    source_lanes: tuple[int, int]
    target_lane: int
    source_values: tuple[int, int]
    candidate_relation_digests: tuple[str, ...]
    candidate_predictions: tuple[tuple[str, int], ...]
    partitions: tuple[tuple[int, tuple[str, ...]], ...]
    distinguished_pairs: int
    status: str
    schema: str = "intelligent_emulation.multi-lane-probe-plan.v1"

    def to_dict(self, *, include_digest: bool = True) -> dict[str, object]:
        payload = {
            "schema": self.schema,
            "source_lanes": list(self.source_lanes),
            "target_lane": self.target_lane,
            "source_values": list(self.source_values),
            "candidate_relation_digests": list(self.candidate_relation_digests),
            "candidate_predictions": [
                {"relation_digest": relation_digest, "predicted_value": value}
                for relation_digest, value in self.candidate_predictions
            ],
            "partitions": [
                {"predicted_value": value, "relation_digests": list(digests)}
                for value, digests in self.partitions
            ],
            "distinguished_pairs": self.distinguished_pairs,
            "candidate_count": len(self.candidate_relation_digests),
            "status": self.status,
            "execution_status": "not-executed",
        }
        if include_digest:
            payload["plan_digest"] = digest(payload)
        return payload

    @property
    def plan_digest(self) -> str:
        return digest(self.to_dict(include_digest=False))


def plan_multi_lane_probe(
    relations: Sequence[MultiLaneRelation],
    *,
    source_lanes: Sequence[int],
    target_lane: int,
    source_value_pairs: Sequence[tuple[int, int]],
    max_relations: int = 32,
    max_probes: int = 4096,
) -> MultiLaneProbePlan:
    """Choose a bounded two-byte input that separates multi-lane candidates."""
    if isinstance(relations, (str, bytes)):
        raise CrossLaneError("relations must be a sequence of multi-lane candidates")
    candidates = tuple(relations)
    if type(max_relations) is not int or max_relations < 2:
        raise CrossLaneError("max_relations must be at least two")
    if not 2 <= len(candidates) <= max_relations:
        raise CrossLaneError("multi-lane probe requires 2..max_relations candidates")
    if any(not isinstance(item, MultiLaneRelation) for item in candidates):
        raise CrossLaneError("relations must contain MultiLaneRelation values")
    sources = tuple(source_lanes)
    if len(sources) != 2 or any(type(value) is not int or value < 0 for value in sources):
        raise CrossLaneError("source_lanes must contain two non-negative lane indexes")
    if sources[0] == sources[1]:
        raise CrossLaneError("source_lanes must be distinct and ordered")
    if type(target_lane) is not int or target_lane < 0 or target_lane in sources:
        raise CrossLaneError("target_lane must be distinct from both source lanes")
    if any(item.source_lanes != sources or item.target_lane != target_lane for item in candidates):
        raise CrossLaneError("all candidates must describe the requested ordered lane pair")
    digests = tuple(item.relation_digest for item in candidates)
    if len(digests) != len(set(digests)):
        raise CrossLaneError("candidate relation digests must be unique")
    if type(max_probes) is not int or max_probes < 1:
        raise CrossLaneError("max_probes must be a positive integer")
    if isinstance(source_value_pairs, (str, bytes)):
        raise CrossLaneError("source_value_pairs must be a sequence of byte pairs")
    pairs = tuple(tuple(pair) for pair in source_value_pairs)
    if not pairs or len(pairs) > max_probes:
        raise CrossLaneError("source-value pair count is empty or exceeds max_probes")
    if any(
        len(pair) != 2
        or any(type(value) is not int or not 0 <= value <= 255 for value in pair)
        for pair in pairs
    ):
        raise CrossLaneError("source_value_pairs must contain pairs of byte values")
    if len(pairs) != len(set(pairs)):
        raise CrossLaneError("source_value_pairs must be unique")

    best = None
    for source_values in pairs:
        predictions = tuple(
            (relation_digest, relation.predict_values(source_values))
            for relation_digest, relation in zip(digests, candidates)
        )
        groups: dict[int, list[str]] = {}
        for relation_digest, predicted in predictions:
            groups.setdefault(predicted, []).append(relation_digest)
        distinguished = (len(candidates) * (len(candidates) - 1) // 2) - sum(
            len(group) * (len(group) - 1) // 2 for group in groups.values()
        )
        largest_group = max(len(group) for group in groups.values())
        score = (distinguished, -largest_group, -source_values[0], -source_values[1])
        if best is None or score > best[0]:
            best = (score, source_values, predictions, groups, distinguished)

    assert best is not None
    _, source_values, predictions, groups, distinguished = best
    partitions = tuple(
        (value, tuple(sorted(group)))
        for value, group in sorted(groups.items())
    )
    return MultiLaneProbePlan(
        source_lanes=sources,
        target_lane=target_lane,
        source_values=source_values,
        candidate_relation_digests=tuple(sorted(digests)),
        candidate_predictions=tuple(sorted(predictions)),
        partitions=partitions,
        distinguished_pairs=distinguished,
        status=(
            "discriminating-input-found" if distinguished > 0
            else "no-discriminating-input-in-candidate-domain"
        ),
    )
