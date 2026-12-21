from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "8bit Predict"))
sys.path.insert(0, str(ROOT / "VL_Continuity"))

from byte_daemon_predict import ByteDaemonPredictor


def _fibonacci_bytes(count: int) -> list[bytes]:
    values = [1, 2]
    while len(values) < count:
        values.append((values[-1] + values[-2]) & 0xFF)
    return [bytes((value,)) for value in values[:count]]


def test_byte_daemon_confidence_uses_disjoint_holdout() -> None:
    predictor = ByteDaemonPredictor()
    predictor.ingest(_fibonacci_bytes(20), holdout_fraction=0.25)
    lane = predictor.position_daemons[0]
    assert lane.daemon is not None
    assert lane.training_match_rate == 1.0
    assert lane.match_rate == 1.0
    assert lane.training_count == 15
    assert lane.holdout_count == 5


def test_training_fit_does_not_hide_a_holdout_escape() -> None:
    snapshots = _fibonacci_bytes(20)
    snapshots[-1] = bytes((snapshots[-1][0] ^ 0x80,))
    predictor = ByteDaemonPredictor()
    predictor.ingest(snapshots, holdout_fraction=0.25)
    lane = predictor.position_daemons[0]
    assert lane.daemon is not None
    assert lane.training_match_rate == 1.0
    assert lane.match_rate == 0.8


def test_short_trace_is_not_promoted_without_a_holdout() -> None:
    predictor = ByteDaemonPredictor()
    predictor.ingest(_fibonacci_bytes(4))
    lane = predictor.position_daemons[0]
    assert lane.daemon is None
    assert lane.holdout_count == 0
    assert lane.match_rate == 0.0
