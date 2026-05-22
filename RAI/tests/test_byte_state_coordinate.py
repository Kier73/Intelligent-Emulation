from __future__ import annotations

import json
import sys
from pathlib import Path

from rai.byte_state_coordinate import (
    ByteLaneLaw,
    build_byte_state_coordinate,
    build_byte_state_coordinate_from_trace_model,
    load_byte_state_coordinate,
    navigate_byte_state_coordinate,
    save_byte_state_coordinate,
    verify_byte_state_coordinate,
)


def test_byte_state_coordinate_recovers_and_navigates_recurrence_lanes(tmp_path) -> None:
    # Math: lane 0 is arithmetic progression x_n=2x_{n-1}-x_{n-2} over Z/256Z.
    # With initial (5,8), this is x_n=5+3n mod 256.
    lane0 = ByteLaneLaw(
        lane_index=0,
        modulus=256,
        model_kind="recurrence",
        coefficients=(2, 255),
        initial_conditions=(5, 8),
        match_rate=1.0,
    )

    # Math: lane 1 is Fibonacci recurrence x_n=x_{n-1}+x_{n-2} over Z/256Z.
    lane1 = ByteLaneLaw(
        lane_index=1,
        modulus=256,
        model_kind="recurrence",
        coefficients=(1, 1),
        initial_conditions=(1, 1),
        match_rate=1.0,
    )

    coordinate = build_byte_state_coordinate(
        substrate_id="test.6502.byte-daemon",
        lane_laws=(lane0, lane1),
        timestamp=32,
        algebra_basis={"kind": "direct_product", "rings": ["Z/256Z", "Z/256Z"]},
        coherence={"observed_exact_match_rate": 1.0},
    )

    verification = verify_byte_state_coordinate(coordinate)
    assert verification["verified"] is True
    assert coordinate["state_vector"] == [lane0.predict(32), lane1.predict(32)]
    assert coordinate["coherence"]["all_lanes_recoverable"] is True

    path = tmp_path / "coordinate.json"
    save_byte_state_coordinate(path, coordinate)
    reloaded = load_byte_state_coordinate(path)
    assert verify_byte_state_coordinate(reloaded)["verified"] is True

    read = navigate_byte_state_coordinate(reloaded, target_timestamp=1000)
    assert read["proof"]["proven"] is True
    assert read["result_state_vector"] == [lane0.predict(1000), lane1.predict(1000)]
    assert read["delta_from_coordinate"] == 968


def test_byte_state_coordinate_supports_finite_cycle_lanes() -> None:
    # Math: x_t=x_(t mod 3) is a finite orbit with mu=0 and lambda=3.
    lane = ByteLaneLaw(
        lane_index=0,
        modulus=256,
        model_kind="cycle",
        cycle_mu=0,
        cycle_lambda=3,
        observed_values=(1, 7, 3),
        match_rate=1.0,
    )
    coordinate = build_byte_state_coordinate(
        substrate_id="test.cycle.byte-trace",
        lane_laws=(lane,),
        timestamp=5,
    )

    assert verify_byte_state_coordinate(coordinate)["verified"] is True
    read = navigate_byte_state_coordinate(coordinate, target_timestamp=10_001)
    assert read["proof"]["proven"] is True
    assert read["result_state_vector"] == [lane.predict(10_001)]


def test_byte_state_coordinate_exposes_tampering() -> None:
    # Math: a coordinate digest binds the state vector to the law, so changing
    # sigma_g without changing the law breaks verification instead of faking pass.
    lane = ByteLaneLaw(
        lane_index=0,
        modulus=256,
        model_kind="recurrence",
        coefficients=(2, 255),
        initial_conditions=(9, 14),
        match_rate=1.0,
    )
    coordinate = build_byte_state_coordinate(
        substrate_id="test.tamper",
        lane_laws=(lane,),
        timestamp=12,
    )
    tampered = json.loads(json.dumps(coordinate))
    tampered["state_vector"] = [0]

    verification = verify_byte_state_coordinate(tampered)
    assert verification["verified"] is False
    assert verification["state_match"] is False
    assert verification["coordinate_digest_match"] is False


def test_byte_state_coordinate_wraps_a_infra_byte_trace_model() -> None:
    # Math: A_Infra's byte trace model fits b_t=(7+3t,11+5t,42) over Z/256Z;
    # the coordinate wrapper then persists the fitted lane laws as sigma_g.
    root = Path(__file__).resolve().parents[2]
    a_infra = root / "A_Infra"
    if str(a_infra) not in sys.path:
        sys.path.insert(0, str(a_infra))
    from bit_predict_expansion import fit_byte_trace

    trace = [
        bytes([(7 + 3 * t) & 0xFF, (11 + 5 * t) & 0xFF, 42]).hex()
        for t in range(16)
    ]
    model = fit_byte_trace(trace, word_bits=8)
    coordinate = build_byte_state_coordinate_from_trace_model(
        substrate_id="a_infra.byte_affine_trace",
        trace_model=model,
    )

    assert verify_byte_state_coordinate(coordinate)["verified"] is True
    read = navigate_byte_state_coordinate(coordinate, target_timestamp=1_000_000)
    assert read["proof"]["proven"] is True
    assert read["result_state_hex"] == bytes([
        (7 + 3 * 1_000_000) & 0xFF,
        (11 + 5 * 1_000_000) & 0xFF,
        42,
    ]).hex()
