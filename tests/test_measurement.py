from __future__ import annotations

from dataclasses import replace

import pytest

from intelligent_emulation.measurement import (
    assess_composed_observer,
    check_task_sufficiency,
    compose_observer,
    plan_observer_acquisition,
)
from intelligent_emulation.model import FiniteSystemGround, ModelError, TransitionEvidence, Evidence


def fixture():
    states = tuple(f"{x}{p}{r}" for x in (0, 1) for p in (0, 1) for r in (0, 1))
    transitions = []
    observations = {"A": {}, "B": {}, "C": {}}
    outputs = {"current_x": {}, "next_x": {}, "mixed_next": {}}
    for state in states:
        x, p, r = (int(bit) for bit in state)
        observations["A"][state] = x
        observations["B"][state] = p
        observations["C"][state] = r
        outputs["current_x"][state] = x
        outputs["next_x"][state] = x ^ p
        outputs["mixed_next"][state] = x ^ p ^ r
        transitions.append(TransitionEvidence(
            state, "advance", f"{x ^ p}{p}{r}", Evidence(supports=True),
        ))
        transitions.append(TransitionEvidence(
            state, "toggle_phase", f"{x}{p ^ 1}{r}", Evidence(supports=True),
        ))
    ground = FiniteSystemGround(
        ground_id="dcp002-compositional-measurement",
        revision="1",
        states=states,
        actions=("advance", "toggle_phase"),
        transitions=tuple(transitions),
        observations=observations,
        closed_world=True,
    )
    return ground, outputs


def test_current_observer_can_be_task_sufficient_without_being_navigable() -> None:
    ground, tasks = fixture()
    current = check_task_sufficiency(
        ground, ("A",), task_id="current_x", task_outputs=tasks["current_x"],
    )
    future = check_task_sufficiency(
        ground, ("A",), task_id="next_x", task_outputs=tasks["next_x"],
    )
    assert current.sufficient
    assert not future.sufficient
    assert future.witnesses
    assert future.witnesses[0].left_required_result != future.witnesses[0].right_required_result
    assert future.verify(ground, tasks["next_x"])


def test_composed_xor_coordinate_is_task_sufficient_but_not_transition_congruent() -> None:
    ground, tasks = fixture()
    assessment = assess_composed_observer(
        ground, ("A", "B"), observer_id="D_AB", operator="xor",
        task_id="next_x", task_outputs=tasks["next_x"],
    )
    assert assessment.sufficiency.sufficient
    assert assessment.transition_congruence.status != "congruent"
    assert not assessment.to_dict()["reusable_state"]
    assert assessment.verify(ground, tasks["next_x"])


def test_joint_source_measurement_is_transition_congruent() -> None:
    ground, tasks = fixture()
    assessment = assess_composed_observer(
        ground, ("A", "B"), observer_id="AB", operator="tuple",
        task_id="next_x", task_outputs=tasks["next_x"],
    )
    assert assessment.sufficiency.sufficient
    assert assessment.transition_congruence.status == "congruent"
    assert assessment.to_dict()["reusable_state"]


def test_derived_xor_adds_no_source_distinctions_beyond_its_inputs() -> None:
    ground, _ = fixture()
    ab = compose_observer(ground, ("A", "B"), observer_id="AB", operator="tuple")
    d = compose_observer(ab.ground, ("A", "B"), observer_id="D_AB", operator="xor")
    for left in ground.states:
        for right in ground.states:
            if ab.ground.observations["AB"][left] == ab.ground.observations["AB"][right]:
                assert d.ground.observations["D_AB"][left] == d.ground.observations["D_AB"][right]
    assert ab.verify(ground)
    assert d.verify(ab.ground)


def test_cost_aware_acquisition_changes_with_task_intention() -> None:
    ground, tasks = fixture()
    current = plan_observer_acquisition(
        ground, ("A",), ("B", "C"), task_id="current_x",
        task_outputs=tasks["current_x"],
    )
    next_value = plan_observer_acquisition(
        ground, ("A",), ("B", "C"), task_id="next_x",
        task_outputs=tasks["next_x"],
    )
    mixed = plan_observer_acquisition(
        ground, ("A",), ("B", "C"), task_id="mixed_next",
        task_outputs=tasks["mixed_next"],
    )
    assert current.selected_observers == ()
    assert current.total_cost == 0
    assert next_value.selected_observers == ("B",)
    assert next_value.total_cost == 1
    assert mixed.selected_observers == ("B", "C")
    assert mixed.total_cost == 2
    assert next_value.verify(ground, tasks["next_x"])


def test_cost_budget_distinguishes_unaffordable_from_insufficient_measurement() -> None:
    ground, tasks = fixture()
    unaffordable = plan_observer_acquisition(
        ground, ("A",), ("B", "C"), task_id="mixed_next",
        task_outputs=tasks["mixed_next"], max_total_cost=1,
    )
    impossible = plan_observer_acquisition(
        ground, ("A",), ("C",), task_id="next_x",
        task_outputs=tasks["next_x"],
    )
    assert unaffordable.status == "budget_exhausted"
    assert unaffordable.sufficiency.sufficient
    assert impossible.status == "insufficient"
    assert not impossible.sufficiency.sufficient


def test_wrong_derived_coordinate_is_rejected_by_a_concrete_witness() -> None:
    ground, tasks = fixture()
    wrong = assess_composed_observer(
        ground, ("A", "C"), observer_id="WRONG_XOR", operator="xor",
        task_id="next_x", task_outputs=tasks["next_x"],
    )
    assert not wrong.sufficiency.sufficient
    assert wrong.sufficiency.witnesses
    assert wrong.sufficiency.witnesses[0].left_required_result != wrong.sufficiency.witnesses[0].right_required_result


def test_xor_composition_is_associative_on_the_complete_finite_ground() -> None:
    ground, _ = fixture()
    left = compose_observer(ground, ("A", "B"), observer_id="D_AB", operator="xor")
    left = compose_observer(left.ground, ("D_AB", "C"), observer_id="M_LEFT", operator="xor")
    right = compose_observer(ground, ("B", "C"), observer_id="D_BC", operator="xor")
    right = compose_observer(right.ground, ("A", "D_BC"), observer_id="M_RIGHT", operator="xor")
    for state in ground.states:
        assert left.ground.observations["M_LEFT"][state] == right.ground.observations["M_RIGHT"][state]


def test_measurement_plan_tampering_and_invalid_composition_are_rejected() -> None:
    ground, tasks = fixture()
    plan = plan_observer_acquisition(
        ground, ("A",), ("B", "C"), task_id="next_x",
        task_outputs=tasks["next_x"],
    )
    altered = replace(plan, selected_observers=("C",))
    assert not altered.verify(ground, tasks["next_x"])
    with pytest.raises(ModelError, match="non-binary"):
        compose_observer(
            FiniteSystemGround(
                ground_id="non-binary", revision="1",
                states=("s", "t"), actions=("go",),
                transitions=(
                    TransitionEvidence("s", "go", "t", Evidence(supports=True)),
                    TransitionEvidence("t", "go", "s", Evidence(supports=True)),
                ),
                observations={"text": {"s": "x", "t": "y"}},
                closed_world=True,
            ),
            ("text",), observer_id="xor", operator="xor",
        )
