from __future__ import annotations

import json
from pathlib import Path

from rai.byte_channel_bridge import run_byte_channel_lfsr_coordinate_probe
from rai.coordinate_memory import coordinate_index_path, load_coordinate_index, verify_coordinate_memory_index


def test_byte_channel_lfsr_coordinate_probe_persists_memory(tmp_path: Path) -> None:
    # Math: the probe stores s_g=A^g*s_0 and proves navigation to t by
    # comparing A^(t-g)s_g with Byte Channel's sequential LFSR state.
    root = tmp_path / "state"
    result = run_byte_channel_lfsr_coordinate_probe(
        root,
        width=8,
        seed=0x5A,
        timestamp=17,
        target_timestamp=255,
    )

    assert result["passed"] is True
    assert result["ground_match"] is True
    assert result["target_match"] is True
    assert result["navigation"]["proof"]["proven"] is True
    assert Path(result["coordinate_path"]).exists()
    assert Path(result["probe_path"]).exists()

    index = load_coordinate_index(root)
    assert index["counts_by_schema"]["rai.gf2_state_coordinate.v1"] == 1
    assert verify_coordinate_memory_index(root)["verified"] is True

    # Math: the index digest binds the finite artifact relation; deleting it
    # must fail verification rather than silently accepting the memory map.
    index_path = coordinate_index_path(root)
    tampered = json.loads(index_path.read_text(encoding="utf-8"))
    tampered.pop("index_digest", None)
    index_path.write_text(json.dumps(tampered), encoding="utf-8")
    assert verify_coordinate_memory_index(root)["verified"] is False
