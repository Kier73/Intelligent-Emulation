from __future__ import annotations

from pathlib import Path

from rai.north_star import run_north_star
from rai.vl_fabric_runtime import adaptive_fabric_profile, try_build_gpu_fabric_field


def test_fabric_probe_shape() -> None:
    r = try_build_gpu_fabric_field(profile="smoke")
    assert r["schema"] == "rai.vl_fabric_runtime.v1"
    assert r["status"] in {"ok", "error", "skipped"}


def test_adaptive_profile_is_valid_string() -> None:
    p = adaptive_fabric_profile()
    assert p in {"smoke", "proof"}


def test_north_star_smoke(tmp_path: Path) -> None:
    rep = run_north_star(tmp_path / "ns", samples_per_op=80, seed=1)
    assert rep["schema"] == "rai.north_star_report.v1"
    assert "si_shaped_index" in rep
    assert rep["rai_training"]["certification"]["aggregate_passed"] is True
    assert "predict_substrate_dirs_present" in rep
