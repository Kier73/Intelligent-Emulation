from __future__ import annotations

import json
import sys
from pathlib import Path

from rai.chaotic_cpu_coordinate import (
    build_chaotic_cpu_coordinate,
    load_chaotic_cpu_coordinate,
    navigate_chaotic_cpu_coordinate,
    save_chaotic_cpu_coordinate,
    unpack_snapshot_words,
    verify_chaotic_cpu_coordinate,
)


ROOT = Path(__file__).resolve().parents[2]
CHAOTIC_CPU_ROOT = ROOT / "Chaotic CPU"
if str(CHAOTIC_CPU_ROOT) not in sys.path:
    sys.path.insert(0, str(CHAOTIC_CPU_ROOT))


def _linear_trace(cycles: int = 12) -> tuple[list[bytes], list[tuple[str, int]]]:
    # Math: PC=t, A=3t, B=7t, C=13t are arithmetic progressions over Z/(2^32)Z.
    from chaotic_cpu_emulator import ChaoticCPUSubstrate

    layout = [("PC", 32), ("A", 32), ("B", 32), ("C", 32)]
    cpu = ChaoticCPUSubstrate(reg_widths={"A": 32, "B": 32, "C": 32})
    snapshots = [cpu.snapshot()]
    for _ in range(cycles):
        cpu.registers["A"].add(3)
        cpu.registers["B"].add(7)
        cpu.registers["C"].add(13)
        cpu.pc.add(1)
        snapshots.append(cpu.snapshot())
    return snapshots, layout


def _sha_round_trace(rounds: int = 10) -> tuple[list[bytes], list[tuple[str, int]]]:
    # Math: SHA-256 round state mixes Boolean functions and modular addition,
    # producing deterministic but locally high-entropy register trajectories.
    from chaotic_cpu_emulator import ChaoticCPUSubstrate, ChaoticProgram

    layout = [
        ("PC", 32),
        ("A", 32),
        ("B", 32),
        ("C", 32),
        ("D", 32),
        ("E", 32),
        ("F", 32),
        ("G", 32),
        ("H", 32),
    ]
    cpu = ChaoticCPUSubstrate(reg_widths={name: 32 for name, _ in layout[1:]})
    initial = {
        "A": 0x6A09E667,
        "B": 0xBB67AE85,
        "C": 0x3C6EF372,
        "D": 0xA54FF53A,
        "E": 0x510E527F,
        "F": 0x9B05688C,
        "G": 0x1F83D9AB,
        "H": 0x5BE0CD19,
    }
    for name, value in initial.items():
        cpu.registers[name].set(value)
    program = ChaoticProgram()
    snapshots = [cpu.snapshot()]
    for idx in range(rounds):
        program.step(cpu, round_idx=idx, W_val=(0x61626380 if idx == 0 else 0))
        snapshots.append(cpu.snapshot())
    return snapshots, layout


def test_chaotic_cpu_coordinate_recovers_and_navigates_linear_trace(tmp_path) -> None:
    # Math: if every lane is x_t=2x_(t-1)-x_(t-2), the CPU snapshot is
    # navigable in O(log t) through companion matrix exponentiation.
    snapshots, layout = _linear_trace(cycles=12)
    coordinate = build_chaotic_cpu_coordinate(
        substrate_id="test.linear_cpu",
        snapshots=snapshots,
        register_layout=layout,
        timestamp=5,
        program_id="linear_stride_cpu",
    )

    assert verify_chaotic_cpu_coordinate(coordinate)["verified"] is True
    assert coordinate["proof"]["proven_forward"] is True
    assert coordinate["chaotic_metrics"]["fallback_lane_count"] == 0

    path = tmp_path / "chaotic_cpu_linear_coordinate.json"
    save_chaotic_cpu_coordinate(path, coordinate)
    reloaded = load_chaotic_cpu_coordinate(path)
    assert verify_chaotic_cpu_coordinate(reloaded)["verified"] is True

    target = 1_000
    mask = (1 << 32) - 1
    expected_state = [target & mask, (3 * target) & mask, (7 * target) & mask, (13 * target) & mask]
    read = navigate_chaotic_cpu_coordinate(
        reloaded,
        target_cycle=target,
        expected_state_vector=expected_state,
    )
    assert read["proof"]["proven"] is True
    assert read["state_vector"] == expected_state


def test_chaotic_cpu_coordinate_addresses_sha_trace_without_fake_prediction() -> None:
    # Math: observed SHA cycles are addressable as sigma_g, but fallback lanes
    # prevent extrapolative proof beyond the finite trace.
    snapshots, layout = _sha_round_trace(rounds=10)
    coordinate = build_chaotic_cpu_coordinate(
        substrate_id="test.sha_round_cpu",
        snapshots=snapshots,
        register_layout=layout,
        timestamp=4,
        program_id="sha256_round_sweep",
    )

    verification = verify_chaotic_cpu_coordinate(coordinate)
    assert verification["verified"] is True
    assert coordinate["proof"]["proven"] is True
    assert coordinate["proof"]["proven_forward"] is False
    assert coordinate["chaos_boundary"]["fallback_lane_count"] > 0

    read = navigate_chaotic_cpu_coordinate(
        coordinate,
        target_cycle=9,
        expected_snapshot=snapshots[9],
    )
    assert read["expected_snapshot_match"] is True
    assert read["proof"]["proven"] is False


def test_chaotic_cpu_coordinate_exposes_tampering() -> None:
    # Math: the wrapper digest binds observed sigma_g to the inner byte-law
    # coordinate, so changing either side breaks verification.
    snapshots, layout = _linear_trace(cycles=8)
    coordinate = build_chaotic_cpu_coordinate(
        substrate_id="test.tamper_cpu",
        snapshots=snapshots,
        register_layout=layout,
        timestamp=3,
    )
    tampered = json.loads(json.dumps(coordinate))
    tampered["observed_state_vector"][1] = 0

    verification = verify_chaotic_cpu_coordinate(tampered)
    assert verification["verified"] is False
    assert verification["observed_state_match"] is False
    assert verification["coordinate_digest_match"] is False


def test_unpack_snapshot_words_matches_chaotic_cpu_layout() -> None:
    # Math: big-endian unpacking is the inverse of Chaotic CPU snapshot packing
    # for the fixed product order PC,A,B,C.
    snapshots, layout = _linear_trace(cycles=2)
    words = unpack_snapshot_words(snapshots, layout)
    assert words[0] == [0, 0, 0, 0]
    assert words[2] == [2, 6, 14, 26]
