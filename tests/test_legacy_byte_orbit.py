from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "VL_Continuity"))

from BLM_D import ByteDaemon, ByteOrbitEstimator


def test_odd_determinant_recovers_exact_law() -> None:
    assert ByteOrbitEstimator().estimate(7, 11, 68, 3) == (3, 5)


def test_singular_constant_window_is_rejected_as_ambiguous() -> None:
    assert ByteOrbitEstimator().estimate(1, 1, 1, 1) is None


def test_singular_inconsistent_window_is_rejected() -> None:
    assert ByteOrbitEstimator().estimate(0, 0, 1, 0) is None


def test_byte_daemon_rejects_negative_indices_and_lengths() -> None:
    daemon = ByteDaemon(c1=3, c2=5, a0=7, a1=11)
    for call in (lambda: daemon.eval(-1), lambda: daemon.generate(-1)):
        try:
            call()
        except ValueError:
            pass
        else:
            raise AssertionError("negative coordinate should be rejected")
