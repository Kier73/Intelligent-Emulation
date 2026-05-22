from __future__ import annotations

from pathlib import Path

from rai.chaotic_arx_basis import (
    ch32,
    maj32,
    navigate_sha256_arx_coordinate,
    rotr32,
    sigma0_32,
    sigma1_32,
    verify_sha256_arx_coordinate,
    write_chaotic_cpu_arx_basis,
    write_chaotic_cpu_arx_coordinate,
)
from rai.chaotic_arx_chunk_map import (
    navigate_sha256_arx_chunk_map,
    verify_sha256_arx_chunk_map,
    write_chaotic_cpu_arx_chunk_map,
)
from rai.chaotic_boundary_curriculum import sha256_round_trace
from rai.coordinate_memory import load_coordinate_index, verify_coordinate_memory_index


def test_chaotic_arx_basis_resolves_a_e_fallback_lanes(tmp_path: Path) -> None:
    # Math: SHA-style A/E lanes are exact in the ARX/carry basis even when
    # lane-local recurrences over Z/(2^32)Z fail.
    manifest = write_chaotic_cpu_arx_basis(tmp_path, rounds=10, timestamp=4)

    assert manifest["passed"] is True
    assert manifest["proof"]["proven"] is True
    assert manifest["verification"]["all_transitions_match"] is True
    assert manifest["verification"]["transition_match_rate"] == 1.0
    assert manifest["verification"]["recovered_unresolved_lane_count"] == 2
    assert manifest["verification"]["recovered_unresolved_lanes"]["A"]["proven"] is True
    assert manifest["verification"]["recovered_unresolved_lanes"]["E"]["proven"] is True

    index = load_coordinate_index(tmp_path)
    assert index["counts_by_schema"]["rai.chaotic_cpu_coordinate.v1"] == 1
    assert index["counts_by_schema"]["rai.chaotic_cpu_arx_basis.v1"] == 1
    assert verify_coordinate_memory_index(tmp_path)["verified"] is True


def test_sha_arx_primitives_are_known_vectors() -> None:
    # Math: these primitive identities pin the GF(2)^32 rotation/XOR and
    # Boolean polynomial basis used by the ARX proof.
    x = 0x6A09E667
    y = 0xBB67AE85
    z = 0x3C6EF372

    assert rotr32(x, 0) == x
    assert rotr32(x, 32) == x
    assert sigma0_32(x) == (rotr32(x, 2) ^ rotr32(x, 13) ^ rotr32(x, 22))
    assert sigma1_32(x) == (rotr32(x, 6) ^ rotr32(x, 11) ^ rotr32(x, 25))
    assert ch32(x, y, z) == ((x & y) ^ ((~x) & z)) & 0xFFFFFFFF
    assert maj32(x, y, z) == ((x & y) ^ (x & z) ^ (y & z)) & 0xFFFFFFFF


def test_chaotic_arx_coordinate_navigates_forward_and_backward(tmp_path: Path) -> None:
    # Math: coordinate C=(g,s_g,{F_t,F_t^-1}) should recover every observed
    # timestamp by forward or inverse composition from the ground cycle.
    coordinate = write_chaotic_cpu_arx_coordinate(tmp_path, rounds=10, ground_cycle=4)
    snapshots, _ = sha256_round_trace(rounds=10)

    assert coordinate["passed"] is True
    assert verify_sha256_arx_coordinate(coordinate)["verified"] is True
    for target, direction in ((0, "inverse"), (4, "identity"), (10, "forward")):
        read = navigate_sha256_arx_coordinate(coordinate, target_cycle=target)
        assert read["direction"] == direction
        assert read["snapshot_hex"] == snapshots[target].hex()
        assert read["proof"]["proven"] is True

    index = load_coordinate_index(tmp_path)
    assert index["counts_by_schema"]["rai.chaotic_cpu_arx_coordinate.v1"] == 1
    assert verify_coordinate_memory_index(tmp_path)["verified"] is True


def test_chaotic_arx_chunk_map_uses_nearest_anchor(tmp_path: Path) -> None:
    # Math: a chunk map M=(anchors,blocks) navigates by B_(a,t)(sigma_a),
    # where a is the nearest verified anchor to target t.
    chunk_map = write_chaotic_cpu_arx_chunk_map(tmp_path, rounds=10, ground_cycle=4, chunk_size=3)
    snapshots, _ = sha256_round_trace(rounds=10)

    assert chunk_map["passed"] is True
    assert chunk_map["proof"]["block_forward_inverse_proven"] is True
    assert chunk_map["max_local_step_count"] <= 1
    assert verify_sha256_arx_chunk_map(chunk_map)["verified"] is True

    read = navigate_sha256_arx_chunk_map(chunk_map, target_cycle=7)
    assert read["source_anchor_cycle"] == 6
    assert read["navigation_step_count"] == 1
    assert read["snapshot_hex"] == snapshots[7].hex()
    assert read["proof"]["proven"] is True

    index = load_coordinate_index(tmp_path)
    assert index["counts_by_schema"]["rai.chaotic_cpu_arx_chunk_map.v1"] == 1
    assert verify_coordinate_memory_index(tmp_path)["verified"] is True
