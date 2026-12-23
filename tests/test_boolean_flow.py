from __future__ import annotations

import pytest

from intelligent_emulation.boolean_flow import (
    BooleanFlowRefused,
    infer_boolean_observable_flow,
)


def _step(transition: tuple[tuple[int, ...], ...], state: int) -> int:
    result = 0
    for i, polynomial in enumerate(transition):
        bit = 0
        for monomial in polynomial:
            if monomial & state == monomial:
                bit ^= 1
        result |= bit << i
    return result


def _observe(observer: tuple[int, ...], state: int) -> int:
    result = 0
    for monomial in observer:
        if monomial & state == monomial:
            result ^= 1
    return result


def test_nonlinear_coupled_boolean_flow_matches_direct_execution() -> None:
    # x0' = x1; x1' = x2; x2' = x0 XOR (x0 AND x1).
    transition = ((2,), (4,), (1, 3))
    observer = (4,)
    model = infer_boolean_observable_flow(transition, observer)
    assert model.rank == 4
    assert model.verified_source_states == 8
    for initial in range(8):
        state = initial
        for coordinate in range(80):
            assert model.observe(initial, coordinate) == _observe(observer, state)
            state = _step(transition, state)


def test_carry_coupled_bit_machine_is_a_boolean_flow() -> None:
    # A 4-bit incrementer: x0 toggles, higher bits toggle on carry.
    transition = (
        (0, 1),
        (1, 2),
        (4, 3),
        (8, 7),
    )
    observer = (8,)
    model = infer_boolean_observable_flow(transition, observer)
    for initial in range(16):
        state = initial
        for coordinate in range(40):
            assert model.observe(initial, coordinate) == ((state >> 3) & 1)
            state = _step(transition, state)


def _state_at(transition: tuple[tuple[int, ...], ...], initial: int, coordinate: int) -> int:
    seen: dict[int, int] = {}
    states: list[int] = []
    state = initial
    while state not in seen:
        seen[state] = len(states)
        states.append(state)
        state = _step(transition, state)
    cycle_start = seen[state]
    cycle_length = len(states) - cycle_start
    if coordinate < len(states):
        return states[coordinate]
    return states[cycle_start + (coordinate - cycle_start) % cycle_length]


def test_random_access_is_consistent_at_huge_coordinates() -> None:
    transition = ((2,), (4,), (1, 3))
    observer = (4,)
    model = infer_boolean_observable_flow(transition, observer)
    for initial in range(8):
        expected_state = _state_at(transition, initial, 10**9)
        assert model.observe(initial, 10**9) == _observe(observer, expected_state)


def test_rank_budget_refuses_exponential_increment_closure() -> None:
    # Eight-bit increment has a scalar observable closure whose rank exceeds 32.
    transition = tuple(
        (1 << i, (1 << i) - 1) for i in range(8)
    )
    with pytest.raises(BooleanFlowRefused):
        infer_boolean_observable_flow(
            transition, (1 << 7,), max_rank=32, max_width=8
        )


def test_invalid_state_and_coordinate_are_rejected() -> None:
    model = infer_boolean_observable_flow(((2,), (1,)), (1,))
    with pytest.raises(ValueError):
        model.observe(4, 0)
    with pytest.raises(ValueError):
        model.observe(0, -1)


def test_zero_observer_and_width_budget_refuse() -> None:
    with pytest.raises(BooleanFlowRefused):
        infer_boolean_observable_flow(((2,), (1,)), ())
    with pytest.raises(BooleanFlowRefused):
        infer_boolean_observable_flow(
            tuple((1 << ((i + 1) % 11),) for i in range(11)),
            (1,), max_width=10,
        )



def test_observer_bundle_reconstructs_coupled_machine_state() -> None:
    from intelligent_emulation.boolean_flow import infer_boolean_state_flow

    transition = ((2,), (4,), (1, 3))
    observers = ((1,), (2,), (4,))
    model = infer_boolean_state_flow(transition, observers)
    assert all(lane is not None for lane in model.models)
    for initial in range(8):
        state = initial
        for coordinate in range(100):
            prediction = model.predict(initial, coordinate)
            assert prediction.complete
            assert prediction.value == state
            state = _step(transition, state)


def test_state_flow_preserves_unknown_lanes_instead_of_guessing() -> None:
    from intelligent_emulation.boolean_flow import infer_boolean_state_flow

    transition = tuple(
        (1 << i, (1 << i) - 1) for i in range(8)
    )
    observers = ((1,), (1 << 7,))
    model = infer_boolean_state_flow(
        transition, observers, max_width=8, max_rank=32
    )
    prediction = model.predict(0, 100)
    assert prediction.known_mask & 1
    assert not (prediction.known_mask & 2)
    assert not prediction.complete
    assert model.lane_refusals[1] is not None


def test_factored_boolean_observable_flow_product_exact() -> None:
    from intelligent_emulation.boolean_flow import infer_factored_boolean_observable_flow

    # Two independent 4-bit nonlinear shifts whose product observable x_0 * x_4 factors cleanly
    transition = (
        (1, 6, 8), (1,), (2,), (4,),
        (16, 96, 128), (16,), (32,), (64,),
    )
    observer = (1 | 16,)
    flow = infer_factored_boolean_observable_flow(transition, observer, max_factor_width=4, max_rank=32)
    assert len(flow.factor_flows) == 2
    state = 0b1101_0110
    cur = state
    for t in range(50):
        assert flow.observe(state, t) == ((cur & 1) & ((cur >> 4) & 1))
        cur = _step(transition, cur)


def test_unwalled_width_20_symbolic_anf_verification_exact() -> None:
    # 20-bit (> 16-bit former exhaustive wall) triangular nonlinear shift register:
    # x_0' = x_0 ^ 1, x_1' = x_1 ^ x_0, x_i' = x_i ^ x_{i-1}, ..., x_19' = x_19 ^ x_0 * x_1
    transition = tuple(
        [(0, 1)]
        + [(1 << i, 1 << (i - 1)) for i in range(1, 19)]
        + [(1 << 19, (1 << 0) | (1 << 1))]
    )
    flow = infer_boolean_observable_flow(
        transition,
        (1 << 19,),
        max_width=None,
        max_rank=None,
    )
    assert flow.width == 20
    assert flow.rank >= 2
    state = 0b10110_01011_11001_00111
    cur = state
    for t in range(128):
        assert flow.observe(state, t) == ((cur >> 19) & 1)
        cur = _step(transition, cur)


