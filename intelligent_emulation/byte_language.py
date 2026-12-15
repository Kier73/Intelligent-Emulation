"""Conservative byte-trace law discovery.

A model is promoted only when it fits a training prefix and predicts a held-out
suffix exactly. This is evidence about the observed trace, not a proof that an
unknown system will obey the same law forever.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Sequence


@dataclass(frozen=True)
class LaneModel:
    position: int
    kind: str
    parameters: tuple[int, ...]
    seed: tuple[int, ...]
    training_count: int
    holdout_count: int
    heldout_exact: bool

    def evaluate(self, index: int) -> int:
        if index < 0:
            raise ValueError("index must be non-negative")
        if self.kind == "constant":
            return self.seed[0]
        if self.kind == "affine":
            start, delta = self.parameters
            return (start + delta * index) & 0xFF
        if self.kind == "periodic":
            return self.seed[index % len(self.seed)]
        if self.kind == "recurrence2":
            c1, c2 = self.parameters
            if index == 0:
                return self.seed[0]
            if index == 1:
                return self.seed[1]
            power = _matrix_power((c1, c2, 1, 0), index - 1)
            return (power[0] * self.seed[1] + power[1] * self.seed[0]) & 0xFF
        raise ValueError(f"unsupported model kind: {self.kind}")


@dataclass(frozen=True)
class ByteTraceModel:
    schema: str
    snapshot_count: int
    width: int
    training_count: int
    holdout_count: int
    max_recurrence_lanes: int
    lanes: tuple[LaneModel | None, ...]

    @property
    def modeled_lanes(self) -> int:
        return sum(lane is not None for lane in self.lanes)

    @property
    def coverage(self) -> float:
        return self.modeled_lanes / self.width if self.width else 1.0

    def predict(self, target_index: int) -> dict[str, object]:
        if target_index < 0:
            raise ValueError("target_index must be non-negative")
        values: list[int | None] = [
            lane.evaluate(target_index) if lane is not None else None
            for lane in self.lanes
        ]
        complete = all(value is not None for value in values)
        return {
            "target_index": target_index,
            "complete": complete,
            "coverage": self.coverage,
            "modeled_lanes": self.modeled_lanes,
            "width": self.width,
            "bytes": bytes(int(value) for value in values).hex() if complete else None,
            "lane_values": values,
            "claim": "held_out_trace_match" if complete else "partial_structural_model",
        }


def _matrix_multiply(a: tuple[int, int, int, int],
                     b: tuple[int, int, int, int]) -> tuple[int, int, int, int]:
    return (
        (a[0] * b[0] + a[1] * b[2]) & 0xFF,
        (a[0] * b[1] + a[1] * b[3]) & 0xFF,
        (a[2] * b[0] + a[3] * b[2]) & 0xFF,
        (a[2] * b[1] + a[3] * b[3]) & 0xFF,
    )


def _matrix_power(matrix: tuple[int, int, int, int], exponent: int
                  ) -> tuple[int, int, int, int]:
    result = (1, 0, 0, 1)
    base = matrix
    while exponent:
        if exponent & 1:
            result = _matrix_multiply(result, base)
        base = _matrix_multiply(base, base)
        exponent >>= 1
    return result


def _fits(values: Sequence[int], c1: int, c2: int) -> bool:
    return all(
        values[i] == ((c1 * values[i - 1] + c2 * values[i - 2]) & 0xFF)
        for i in range(2, len(values))
    )


def _infer_lane(values: Sequence[int], position: int, holdout: int,
                max_period: int, allow_recurrence: bool) -> LaneModel | None:
    if len(values) <= holdout:
        return None
    split = len(values) - holdout
    train, test = tuple(values[:split]), tuple(values[split:])

    def promote(kind: str, params: tuple[int, ...], seed: tuple[int, ...],
                predictor) -> LaneModel | None:
        exact = all(predictor(split + i) == test[i] for i in range(len(test)))
        if not exact:
            return None
        return LaneModel(position, kind, params, seed, split, holdout, True)

    if len(set(train)) == 1:
        model = promote("constant", (), (train[0],), lambda n: train[0])
        if model:
            return model

    if len(train) >= 2:
        delta = (train[1] - train[0]) & 0xFF
        if all(train[i] == ((train[0] + delta * i) & 0xFF)
               for i in range(len(train))):
            model = promote("affine", (train[0], delta), (), 
                            lambda n: (train[0] + delta * n) & 0xFF)
            if model:
                return model

    for period in range(2, min(max_period, len(train) // 2) + 1):
        if all(train[i] == train[i % period] for i in range(len(train))):
            seed = train[:period]
            model = promote("periodic", (), seed, lambda n: seed[n % period])
            if model:
                return model

    if allow_recurrence and len(train) >= 4:
        candidates: list[tuple[int, int]] = []
        for c1 in range(256):
            for c2 in range(256):
                if _fits(train, c1, c2):
                    candidates.append((c1, c2))
        verified = [
            pair for pair in candidates
            if all(
                (pair[0] * (train + test)[i - 1]
                 + pair[1] * (train + test)[i - 2]) & 0xFF
                == (train + test)[i]
                for i in range(2, len(train) + len(test))
            )
        ]
        if len(verified) == 1:
            c1, c2 = verified[0]
            model = promote(
                "recurrence2", (c1, c2), (train[0], train[1]),
                lambda n: _recurrence_value(train[0], train[1], c1, c2, n),
            )
            if model:
                return model
    return None


def _recurrence_value(a0: int, a1: int, c1: int, c2: int, index: int) -> int:
    if index == 0:
        return a0
    if index == 1:
        return a1
    power = _matrix_power((c1, c2, 1, 0), index - 1)
    return (power[0] * a1 + power[1] * a0) & 0xFF


def infer_byte_trace(
    snapshots: Iterable[bytes],
    *,
    holdout: int = 2,
    max_period: int = 8,
    max_recurrence_lanes: int = 128,
) -> ByteTraceModel:
    """Infer independent lane laws from equal-width byte snapshots."""
    data = tuple(bytes(item) for item in snapshots)
    if not data:
        raise ValueError("at least one snapshot is required")
    width = len(data[0])
    if width == 0:
        raise ValueError("snapshots must not be empty")
    if any(len(item) != width for item in data):
        raise ValueError("all snapshots must have identical widths")
    if holdout < 1 or holdout >= len(data):
        raise ValueError("holdout must be >= 1 and smaller than snapshot count")
    if max_period < 1:
        raise ValueError("max_period must be positive")
    if max_recurrence_lanes < 0:
        raise ValueError("max_recurrence_lanes cannot be negative")

    lanes: list[LaneModel | None] = []
    for position in range(width):
        values = [snapshot[position] for snapshot in data]
        lanes.append(_infer_lane(
            values, position, holdout, max_period,
            allow_recurrence=position < max_recurrence_lanes,
        ))
    return ByteTraceModel(
        schema="intelligent_emulation.byte_trace_model.v1",
        snapshot_count=len(data),
        width=width,
        training_count=len(data) - holdout,
        holdout_count=holdout,
        max_recurrence_lanes=max_recurrence_lanes,
        lanes=tuple(lanes),
    )
