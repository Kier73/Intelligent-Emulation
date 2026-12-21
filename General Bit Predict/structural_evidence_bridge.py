"""Structural diversity adapter for byte-lane prediction.

The shared exact algebra lives in Kier73/In-Formation-Space. This adapter
keeps predictor-specific concerns local and deliberately separates:
(1) finite-window lane rank, (2) descriptive second-moment redundancy, and
(3) daemon in-sample fit coverage. None implies future-state correctness.
"""
from __future__ import annotations

from typing import Sequence

from structural_evidence import analyze_filtration, second_moment_report


class LaneEvidenceError(ValueError):
    """Snapshot input violates the lane-observation contract."""


def analyze_snapshot_lanes(snapshots: Sequence[bytes]) -> dict:
    """Analyze byte-position time series as rows over the observed time window."""
    if not isinstance(snapshots, (list, tuple)) or not snapshots:
        raise LaneEvidenceError("at least one snapshot is required")
    if any(not isinstance(snapshot, bytes) for snapshot in snapshots):
        raise LaneEvidenceError("snapshots must be bytes")
    width = len(snapshots[0])
    if width == 0 or any(len(snapshot) != width for snapshot in snapshots):
        raise LaneEvidenceError("snapshots must have one shared, non-zero width")

    lanes = [
        [snapshot[position] for snapshot in snapshots]
        for position in range(width)
    ]
    filtration = analyze_filtration(lanes)
    moments = second_moment_report(lanes)
    return {
        "scope": "finite observed snapshot window only",
        "snapshot_count": len(snapshots),
        "lane_count": width,
        "exact_observed_lane_rank": filtration.prefix_ranks[-1],
        "innovative_lane_positions": list(filtration.innovative_indices),
        "redundant_lane_positions": [
            index for index in range(width)
            if index not in set(filtration.innovative_indices)
        ],
        "rank_after_each_lane": list(filtration.prefix_ranks),
        "innovation_witnesses": [
            {
                "lane_position": index,
                "right_kernel_witness": [str(value) for value in vector],
            }
            for index, vector in filtration.innovation_witnesses
        ],
        "participation_ratio": moments.participation_ratio,
        "participation_ratio_interpretation": moments.interpretation,
    }


def summarize_daemon_fit(position_daemons: Sequence[object]) -> dict:
    """Summarize known-window daemon fit without conflating it with validation."""
    rows = list(position_daemons)
    if any(not hasattr(row, "match_rate") or not hasattr(row, "daemon") for row in rows):
        raise LaneEvidenceError("each daemon lane must expose daemon and match_rate")
    modeled = [row for row in rows if row.daemon is not None]
    rates = [float(row.match_rate) for row in modeled]
    if any(not 0.0 <= rate <= 1.0 for rate in rates):
        raise LaneEvidenceError("daemon match_rate must lie in [0, 1]")
    return {
        "scope": "fit on the predictor's supplied observation window; not held-out validation",
        "lane_count": len(rows),
        "modeled_lane_count": len(modeled),
        "unmodeled_lane_count": len(rows) - len(modeled),
        "mean_in_sample_match_rate": sum(rates) / len(rates) if rates else 0.0,
        "high_fit_lane_count": sum(rate > 0.8 for rate in rates),
    }
