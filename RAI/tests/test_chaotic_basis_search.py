from __future__ import annotations

from pathlib import Path

from rai.chaotic_basis_search import write_chaotic_cpu_basis_search
from rai.coordinate_memory import load_coordinate_index, verify_coordinate_memory_index


def test_chaotic_basis_search_recovers_sha_register_shifts(tmp_path: Path) -> None:
    # Math: SHA round register shifts satisfy target(t+1)=source(t), so a
    # cross-lane product basis recovers laws that lane-wise recurrence misses.
    search = write_chaotic_cpu_basis_search(tmp_path, rounds=10, timestamp=4)

    assert search["passed"] is True
    assert search["cross_lane_law_count"] >= 6
    assert search["recovered_fallback_lane_count"] >= 6
    assert search["unresolved_fallback_lane_count"] == 2
    assert search["expanded_law_lane_ratio"] > search["prior_global_law_lane_ratio"]

    laws = {
        (item["target_register"], item["source_register"])
        for item in search["cross_lane_laws"]
    }
    assert ("B", "A") in laws
    assert ("C", "B") in laws
    assert ("D", "C") in laws
    assert ("F", "E") in laws
    assert ("G", "F") in laws
    assert ("H", "G") in laws

    unresolved = {item["register"] for item in search["unresolved_fallback_lanes"]}
    assert unresolved == {"A", "E"}

    index = load_coordinate_index(tmp_path)
    assert index["counts_by_schema"]["rai.chaotic_cpu_coordinate.v1"] == 1
    assert index["counts_by_schema"]["rai.chaotic_cpu_basis_search.v1"] == 1
    assert verify_coordinate_memory_index(tmp_path)["verified"] is True
