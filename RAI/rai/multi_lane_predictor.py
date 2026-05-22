"""Stacked predictor lanes: table, n-gram, optional external; reference wins."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol

from rai.byte_codec import LANE
from rai.context_table import ContextTable
from rai.ngram_model import ByteNGram


class PredictorLane(Protocol):
    name: str

    def predict(self, prefix: bytes, output_len: int) -> bytes | None: ...


@dataclass
class TableLane:
    table: ContextTable
    name: str = "context_table"

    def predict(self, prefix: bytes, output_len: int) -> bytes | None:
        out = self.table.greedy_extend(prefix, output_len)
        return out if len(out) == output_len else None


@dataclass
class NgramLane:
    model: ByteNGram
    name: str = "ngram"

    def predict(self, prefix: bytes, output_len: int) -> bytes | None:
        out = self.model.greedy_extend(prefix, output_len)
        return out if len(out) == output_len else None


@dataclass
class MultiLaneRouter:
    """Try lanes in order; abstain returns None."""

    lanes: list[PredictorLane] = field(default_factory=list)

    def add(self, lane: PredictorLane) -> None:
        self.lanes.append(lane)

    def route(self, prefix: bytes, output_len: int = LANE) -> tuple[str | None, bytes | None]:
        for lane in self.lanes:
            pred = lane.predict(prefix, output_len)
            if pred is not None and len(pred) == output_len:
                return lane.name, pred
        return None, None


def build_default_stack(*, table: ContextTable | None, ngram: ByteNGram | None) -> MultiLaneRouter:
    r = MultiLaneRouter()
    if table is not None:
        r.add(TableLane(table))
    if ngram is not None:
        r.add(NgramLane(ngram))
    return r


def lane_consensus_report(
    router: MultiLaneRouter,
    pairs: list[tuple[bytes, bytes]],
) -> dict[str, float | int]:
    """Each pair is (prefix_bytes, expected_output_lane)."""
    hits = 0
    n = 0
    lane_wins: dict[str, int] = {}
    for pref, exp in pairs:
        name, pred = router.route(pref, LANE)
        n += 1
        if pred == exp and name:
            hits += 1
            lane_wins[name] = lane_wins.get(name, 0) + 1
    return {
        "prefix_count": n,
        "exact_match_rate": hits / max(1, n),
        "lane_win_counts": lane_wins,
    }
