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


def test_affine_coupled_bit_machine_is_a_boolean_flow() -> None:
    # A 4-bit incrementer: x0 toggles, higher bits toggle on carry.
    transition = (
        (0, 1),
        (1, 2),
        (2, 3),
        (3, 7),
    )
    observer = (8,)
    model = infer_boolean_observable_flow(transition, observer)
    for initial in range(16):
        state = initial
        for coordinate in range(40):
            assert model.observe(initial, coordinate) == ((state >> 3) & 1)
            state = _step(transition, state)


def test_random_access_is_consistent_at_huge_coordinates() -> None:
    transition = ((2,), (4,), (1, 3))
    model = infer_boolean_observable_flow(transition, (4,))
    for state in range(8):
        assert model.observe(state, 10**9) in (0, 1)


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
