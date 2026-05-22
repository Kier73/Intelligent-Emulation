from __future__ import annotations

from pathlib import Path

from rai.byte_channel_bridge import run_byte_channel_lfsr_coordinate_probe
from rai.coordinate_memory import load_coordinate_index, verify_coordinate_memory_index
from rai.vl_curriculum import (
    ANTIPODAL_OP_INDEX,
    FORWARD_OP_INDEX,
    write_gf2_coordinate_curriculum,
)


def test_vl_curriculum_generates_forward_and_antipodal_rows(tmp_path: Path) -> None:
    # Math: a verified Byte Channel law A generates row pairs for A^d and the
    # conjugate C A^d C^-1, where C(s)=s XOR mask is the antipodal map.
    root = tmp_path / "state"
    probe = run_byte_channel_lfsr_coordinate_probe(
        root,
        width=8,
        seed=0x5A,
        timestamp=9,
        target_timestamp=128,
    )
    manifest = write_gf2_coordinate_curriculum(
        root,
        coordinate_path=Path(probe["coordinate_path"]),
        samples=16,
        max_delta=4,
        include_antipodal=True,
    )

    assert manifest["passed"] is True
    assert manifest["row_count"] == 32
    assert manifest["certification"]["exact_match_rate"] == 1.0
    assert manifest["certification"]["context_conflicts"] == 0
    assert manifest["op_indices"]["gf2_forward_delta"] == FORWARD_OP_INDEX
    assert manifest["op_indices"]["gf2_antipodal_conjugate_delta"] == ANTIPODAL_OP_INDEX
    assert Path(manifest["row_path"]).exists()
    assert Path(manifest["model_path"]).exists()

    index = load_coordinate_index(root)
    assert index["counts_by_schema"]["rai.gf2_state_coordinate.v1"] == 1
    assert index["counts_by_schema"]["rai.vl_coordinate_curriculum.v1"] == 1
    assert verify_coordinate_memory_index(root)["verified"] is True
