from __future__ import annotations

from pathlib import Path

import pytest

from rai.checkpoints import run_checkpoint_suite
from rai.vl_ground_operations import run_vl_ground_operations_suite


def test_vl_ground_operations_suite_shape(tmp_path: Path) -> None:
    r = run_vl_ground_operations_suite(state_root=tmp_path / "g")
    assert r["schema"] == "rai.vl_ground_operations.v1"
    if r.get("status") == "skipped":
        pytest.skip("A_Infra not in workspace")
    assert r["status"] in ("ok", "partial", "error")
    pg = r.get("post_ground") or {}
    assert set(pg.keys()) == {"repeated_add_mod", "affine_mod", "lcg"}
    if r["status"] == "ok":
        assert r["all_post_ground_proven"] is True
        for _k, v in pg.items():
            assert v.get("proven") is True


def test_cp3_bridge_embeds_vl_suite(tmp_path: Path) -> None:
    suite = run_checkpoint_suite(tmp_path / "st", samples_per_op=60, seed=1, honest_datacenter=False)
    cp3 = suite["cp3_post_ground_navigation"]
    if cp3.get("status") == "skipped":
        pytest.skip("A_Infra not in workspace")
    vlo = cp3.get("vl_ground_operations")
    assert isinstance(vlo, dict)
    assert vlo.get("schema") == "rai.vl_ground_operations.v1"
    if vlo.get("status") not in ("skipped", "error"):
        assert "universal_frontier" in vlo
