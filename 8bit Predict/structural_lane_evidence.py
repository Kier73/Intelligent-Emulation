"""Byte-snapshot lane analysis backed by the shared exact structural engine."""
from __future__ import annotations

from typing import Sequence

from structural_evidence import analyze_filtration, second_moment_report


def analyze_snapshot_lanes(snapshots: Sequence[bytes]) -> dict:
    if not isinstance(snapshots, (list, tuple)) or not snapshots:
        raise ValueError("at least one snapshot is required")
    if any(not isinstance(snapshot, bytes) for snapshot in snapshots):
        raise ValueError("snapshots must be bytes")
    width = len(snapshots[0])
    if width == 0 or any(len(snapshot) != width for snapshot in snapshots):
        raise ValueError("snapshots must have one shared, non-zero width")
    lanes = [[snapshot[position] for snapshot in snapshots] for position in range(width)]
    filtration = analyze_filtration(lanes)
    moments = second_moment_report(lanes)
    innovative = set(filtration.innovative_indices)
    return {
        "scope": "finite observed snapshot window only",
        "snapshot_count": len(snapshots),
        "lane_count": width,
        "exact_observed_lane_rank": filtration.prefix_ranks[-1],
        "innovative_lane_positions": list(filtration.innovative_indices),
        "redundant_lane_positions": [i for i in range(width) if i not in innovative],
        "rank_after_each_lane": list(filtration.prefix_ranks),
        "innovation_witnesses": [
            {"lane_position": index, "right_kernel_witness": [str(x) for x in vector]}
            for index, vector in filtration.innovation_witnesses
        ],
        "participation_ratio": moments.participation_ratio,
        "participation_ratio_interpretation": moments.interpretation,
    }
