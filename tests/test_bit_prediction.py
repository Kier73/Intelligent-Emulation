from __future__ import annotations

import pytest

from intelligent_emulation.bit_prediction import infer_bit_trace


def _sequence(seed: list[int], coefficients: tuple[int, ...], count: int) -> list[int]:
    values = list(seed)
    while len(values) < count:
        next_bit = 0
        for offset, coefficient in enumerate(coefficients):
            next_bit ^= coefficient & values[-offset - 1]
        values.append(next_bit)
    return values[:count]


def test_gf2_recurrence_is_identified_and_predicts_heldout() -> None:
    values = _sequence([1, 0, 1], (1, 0, 1), 40)
    model = infer_bit_trace(values, holdout=8, max_order=6, max_period=2)
    assert model is not None
    assert model.kind == "gf2_recurrence"
    assert model.coefficients == (1, 0, 1)
    assert model.heldout_exact
    assert [model.evaluate(i) for i in range(len(values))] == values


def test_gf2_recurrence_supports_random_access() -> None:
    values = _sequence([1, 1, 0, 1], (1, 0, 0, 1), 80)
    model = infer_bit_trace(values, holdout=10, max_order=8, max_period=4)
    assert model is not None
    assert model.kind == "gf2_recurrence"
    assert model.evaluate(79) == values[79]
    extended = _sequence([1, 1, 0, 1], (1, 0, 0, 1), 1001)
    assert model.evaluate(1000) == extended[1000]
    assert model.evaluate(10**9) in (0, 1)


def test_constant_and_periodic_laws_are_preferred() -> None:
    constant = infer_bit_trace([1] * 20, holdout=4)
    periodic = infer_bit_trace([0, 1] * 12, holdout=4)
    assert constant is not None and constant.kind == "constant"
    assert periodic is not None and periodic.kind == "periodic"


def test_unpredictable_holdout_is_not_promoted() -> None:
    values = [0, 0, 1, 1, 0, 1, 1, 0, 1, 0, 0, 1, 0, 1]
    assert infer_bit_trace(values, holdout=4, max_order=4, max_period=3) is None


def test_invalid_inputs_fail_closed() -> None:
    with pytest.raises(ValueError):
        infer_bit_trace([0, 1, 2, 0])
    with pytest.raises(ValueError):
        infer_bit_trace([0, 1, 0], holdout=3)
    with pytest.raises(ValueError):
        infer_bit_trace([False, 1, 0])
