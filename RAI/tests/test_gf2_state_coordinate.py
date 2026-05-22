from __future__ import annotations

import json
import sys
from pathlib import Path

from rai.gf2_state_coordinate import (
    build_galois_lfsr_coordinate,
    galois_lfsr_step,
    galois_lfsr_transition_rows,
    load_gf2_state_coordinate,
    navigate_gf2_linear_state,
    navigate_gf2_state_coordinate,
    save_gf2_state_coordinate,
    verify_gf2_state_coordinate,
)


def test_gf2_transition_rows_match_direct_galois_lfsr_step() -> None:
    # Math: the row-mask matrix A must satisfy A*s == LFSR_step(s) for every
    # state checked; this confirms the GF(2)^n representation of the circuit.
    width = 8
    polynomial = 0xB8
    rows = galois_lfsr_transition_rows(width, polynomial)

    for state in range(1, 256):
        matrix_state = navigate_gf2_linear_state(state=state, rows=rows, delta=1, width=width)
        direct_state = galois_lfsr_step(state, width=width, polynomial=polynomial)
        assert matrix_state == direct_state


def test_gf2_lfsr_coordinate_matches_byte_channel_lfsr_and_reloads(tmp_path) -> None:
    # Math: Byte Channel's GaloisLFSR and the coordinate's A^t navigation are
    # two presentations of the same map over GF(2)^16.
    root = Path(__file__).resolve().parents[2]
    byte_channel = root / "Byte Channel"
    if str(byte_channel) not in sys.path:
        sys.path.insert(0, str(byte_channel))
    from reservoir_byte_interpreter import GaloisLFSR, MAXIMAL_POLYNOMIALS

    width = 16
    seed = 0xACE1
    polynomial = MAXIMAL_POLYNOMIALS[width]
    coordinate = build_galois_lfsr_coordinate(
        width=width,
        polynomial=polynomial,
        seed=seed,
        timestamp=128,
    )

    physical = GaloisLFSR(width=width, seed=seed, polynomial=polynomial)
    state_at_128 = seed
    for _ in range(128):
        physical.step()
        state_at_128 = physical.state

    assert coordinate["state_int"] == state_at_128
    assert verify_gf2_state_coordinate(coordinate)["verified"] is True

    path = tmp_path / "gf2_coordinate.json"
    save_gf2_state_coordinate(path, coordinate)
    reloaded = load_gf2_state_coordinate(path)
    assert verify_gf2_state_coordinate(reloaded)["verified"] is True

    read = navigate_gf2_state_coordinate(reloaded, target_timestamp=512)
    for _ in range(128, 512):
        physical.step()
    assert read["proof"]["proven"] is True
    assert read["result_state_int"] == physical.state


def test_gf2_lfsr_coordinate_jumps_full_period() -> None:
    # Math: a maximal 8-bit LFSR returns to its nonzero seed after 2^8-1 steps;
    # the coordinate verifies that cycle by A^(255)*s0=s0 without gate replay.
    width = 8
    seed = 0x5A
    polynomial = 0xB8
    coordinate = build_galois_lfsr_coordinate(
        width=width,
        polynomial=polynomial,
        seed=seed,
        timestamp=0,
    )
    read = navigate_gf2_state_coordinate(coordinate, target_timestamp=(1 << width) - 1)

    assert read["proof"]["proven"] is True
    assert read["result_state_int"] == seed


def test_gf2_lfsr_coordinate_exposes_tampering() -> None:
    # Math: changing the saved state breaks s_g=A^g*s0 and therefore fails the
    # digest/proof gate instead of pretending the coordinate is recoverable.
    coordinate = build_galois_lfsr_coordinate(width=8, polynomial=0xB8, seed=1, timestamp=20)
    tampered = json.loads(json.dumps(coordinate))
    tampered["state_int"] = 0

    verification = verify_gf2_state_coordinate(tampered)
    assert verification["verified"] is False
    assert verification["state_match"] is False
    assert verification["coordinate_digest_match"] is False
