from __future__ import annotations

from pathlib import Path

from rai.chaotic_boundary_curriculum import (
    BOUNDARY_OP_INDEX,
    write_chaotic_cpu_boundary_curriculum,
)
from rai.coordinate_memory import load_coordinate_index, verify_coordinate_memory_index


def test_chaotic_cpu_boundary_curriculum_preserves_fallback_status(tmp_path: Path) -> None:
    # Math: the curriculum certifies observed fallback transitions while the
    # Chaotic CPU coordinate remains explicitly not forward-proven.
    manifest = write_chaotic_cpu_boundary_curriculum(
        tmp_path,
        rounds=10,
        timestamp=4,
    )

    assert manifest["passed"] is True
    assert manifest["fallback_lane_count"] > 0
    assert manifest["row_count"] > 0
    assert manifest["op_indices"]["chaotic_fallback_boundary"] == BOUNDARY_OP_INDEX
    assert manifest["proof"]["coordinate_verified"] is True
    assert manifest["proof"]["coordinate_forward_proven"] is False
    assert manifest["proof"]["proven"] is True
    assert manifest["certification"]["exact_match_rate"] == 1.0
    assert manifest["certification"]["context_conflicts"] == 0
    assert Path(manifest["row_path"]).exists()
    assert Path(manifest["model_path"]).exists()

    index = load_coordinate_index(tmp_path)
    assert index["counts_by_schema"]["rai.chaotic_cpu_coordinate.v1"] == 1
    assert index["counts_by_schema"]["rai.chaotic_cpu_boundary_curriculum.v1"] == 1
    assert verify_coordinate_memory_index(tmp_path)["verified"] is True
