from __future__ import annotations

import pytest

from intelligent_emulation.model import Evidence, FiniteSystemGround, ModelError, TransitionEvidence
from intelligent_emulation.observer_quotient import (
    ObserverGroundQuotientRefused,
    minimize_observer_ground,
)


def edge(source, action, target, evidence=None):
    return TransitionEvidence(
        source, action, target, evidence if evidence is not None else Evidence(supports=True)
    )


def test_future_observer_quotient_merges_states_with_identical_future_behavior() -> None:
    ground = FiniteSystemGround(
        ground_id="duplicated-switch", revision="r1",
        states=("off-left", "off-right", "on-left", "on-right"),
        actions=("toggle",),
        transitions=(
            edge("off-left", "toggle", "on-left"),
            edge("off-right", "toggle", "on-right"),
            edge("on-left", "toggle", "off-left"),
            edge("on-right", "toggle", "off-right"),
        ),
        observations={
            "lamp": {
                "off-left": False, "off-right": False,
                "on-left": True, "on-right": True,
            }
        },
        complete_rows=(
            ("off-left", "toggle"), ("off-right", "toggle"),
            ("on-left", "toggle"), ("on-right", "toggle"),
        ),
    )
    quotient = minimize_observer_ground(ground, observer_id="lamp")
    assert quotient.state_count == 2
    assert quotient.reduction == 2
    assert quotient.state_to_class["off-left"] == quotient.state_to_class["off-right"]
    assert quotient.state_to_class["on-left"] == quotient.state_to_class["on-right"]
    assert quotient.state_to_class["off-left"] != quotient.state_to_class["on-left"]
    assert quotient.correspondence.status == "equivalent"
    assert quotient.correspondence.checked_state_pairs == 4
    assert quotient.verify(ground)


def test_future_refinement_separates_equal_present_observations() -> None:
    ground = FiniteSystemGround(
        ground_id="future-distinction", revision="r1",
        states=("a", "b", "x", "y"), actions=("step",),
        transitions=(
            edge("a", "step", "x"), edge("b", "step", "y"),
            edge("x", "step", "x"), edge("y", "step", "y"),
        ),
        observations={"coarse": {"a": "same", "b": "same", "x": "left", "y": "right"}},
        closed_world=True,
    )
    quotient = minimize_observer_ground(ground, observer_id="coarse")
    assert quotient.state_to_class["a"] != quotient.state_to_class["b"]
    assert quotient.state_count == 4
    assert quotient.refinement_rounds >= 2
    assert quotient.verify(ground)


def test_open_world_ground_can_be_quotiented_when_every_row_is_explicitly_complete() -> None:
    ground = FiniteSystemGround(
        ground_id="row-complete", revision="r1",
        states=("a", "b"), actions=("flip",),
        transitions=(edge("a", "flip", "b"), edge("b", "flip", "a")),
        observations={"o": {"a": 0, "b": 1}},
        closed_world=False,
        complete_rows=(("a", "flip"), ("b", "flip")),
    )
    result = minimize_observer_ground(ground, observer_id="o")
    assert result.ground.closed_world
    assert result.state_count == 2
    assert result.correspondence.is_equivalent


def test_incomplete_rows_are_refused_without_inventing_missing_transitions() -> None:
    ground = FiniteSystemGround(
        ground_id="incomplete", revision="r1",
        states=("a", "b"), actions=("step",),
        transitions=(edge("a", "step", "b"),),
        observations={"o": {"a": 0, "b": 1}},
        closed_world=False,
    )
    with pytest.raises(ObserverGroundQuotientRefused, match="incomplete"):
        minimize_observer_ground(ground, observer_id="o")


def test_nondeterministic_rows_are_refused_instead_of_collapsed() -> None:
    ground = FiniteSystemGround(
        ground_id="nondeterministic", revision="r1",
        states=("s", "a", "b"), actions=("go",),
        transitions=(
            edge("s", "go", "a"), edge("s", "go", "b"),
            edge("a", "go", "a"), edge("b", "go", "b"),
        ),
        observations={"o": {"s": 0, "a": 1, "b": 1}},
        closed_world=True,
    )
    with pytest.raises(ObserverGroundQuotientRefused, match="exactly one supported successor"):
        minimize_observer_ground(ground, observer_id="o")


def test_conflicting_rows_are_refused() -> None:
    ground = FiniteSystemGround(
        ground_id="conflicted", revision="r1",
        states=("a", "b"), actions=("go",),
        transitions=(
            edge("a", "go", "b", Evidence(supports=True, refutes=True)),
            edge("b", "go", "b"),
        ),
        observations={"o": {"a": 0, "b": 1}},
        closed_world=True,
    )
    with pytest.raises(ObserverGroundQuotientRefused, match="conflicting"):
        minimize_observer_ground(ground, observer_id="o")


def test_disabled_rows_are_not_misrepresented_as_total_transitions() -> None:
    ground = FiniteSystemGround(
        ground_id="disabled", revision="r1",
        states=("a", "b"), actions=("go",),
        transitions=(edge("b", "go", "b"),),
        observations={"o": {"a": 0, "b": 1}},
        closed_world=True,
    )
    with pytest.raises(ObserverGroundQuotientRefused, match="exactly one supported successor"):
        minimize_observer_ground(ground, observer_id="o")
