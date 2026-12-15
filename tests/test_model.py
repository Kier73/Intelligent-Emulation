from __future__ import annotations

import pytest

from intelligent_emulation.adapters import compile_finite_ground
from intelligent_emulation.kernel import EmulationFault, run_program
from intelligent_emulation.model import (
    Evidence,
    EvidenceStatus,
    FiniteSystemGround,
    ModelError,
    TransitionEvidence,
)


def _edge(source: str, action: str, target: str, supports: bool = True, refutes: bool = False):
    return TransitionEvidence(source, action, target, Evidence(supports, refutes))


def test_four_valued_evidence_preserves_conflict_and_join_is_idempotent() -> None:
    positive = Evidence(supports=True)
    negative = Evidence(refutes=True)
    conflict = positive.join(negative)
    assert conflict.status is EvidenceStatus.CONFLICT
    assert conflict.join(positive) == conflict
    assert Evidence.unknown().status is EvidenceStatus.NEITHER
    assert Evidence.conflict().status is EvidenceStatus.CONFLICT


def test_observational_similarity_is_not_enough_for_a_transition_quotient() -> None:
    ground = FiniteSystemGround(
        ground_id="hidden-control",
        revision="1",
        states=("s0", "s1", "red", "blue"),
        actions=("step",),
        transitions=(
            _edge("s0", "step", "red"),
            _edge("s1", "step", "blue"),
        ),
        observations={
            "coarse": {
                "s0": "same-current-view",
                "s1": "same-current-view",
                "red": "red-output",
                "blue": "blue-output",
            }
        },
        closed_world=True,
    )
    report = ground.check_observer_congruence("coarse")
    assert report.status == "not_congruent"
    assert report.witnesses[0].left_state == "s0"
    assert report.witnesses[0].right_state == "s1"
    assert report.witnesses[0].action == "step"


def test_nondeterministic_successors_can_be_congruent_at_observer_level() -> None:
    ground = FiniteSystemGround(
        ground_id="nondeterministic-quotient",
        revision="1",
        states=("s0", "s1", "x0", "x1"),
        actions=("step",),
        transitions=(
            _edge("s0", "step", "x0"),
            _edge("s1", "step", "x1"),
        ),
        observations={
            "coarse": {
                "s0": "source",
                "s1": "source",
                "x0": "same-successor-class",
                "x1": "same-successor-class",
            }
        },
        closed_world=True,
    )
    report = ground.check_observer_congruence("coarse")
    assert report.status == "congruent"
    assert report.is_congruence


def test_open_world_absence_is_indeterminate_not_false() -> None:
    ground = FiniteSystemGround(
        ground_id="partial-capture",
        revision="1",
        states=("s0", "s1", "x"),
        actions=("step",),
        transitions=(),
        observations={"coarse": {"s0": "same", "s1": "same", "x": "x"}},
        closed_world=False,
    )
    report = ground.check_observer_congruence("coarse")
    assert report.status == "indeterminate"
    assert report.unknown_obligations


def test_conflicting_transition_evidence_is_not_silently_resolved() -> None:
    ground = FiniteSystemGround(
        ground_id="conflicting-ground",
        revision="1",
        states=("s0", "s1", "x"),
        actions=("step",),
        transitions=(
            _edge("s0", "step", "x", supports=True, refutes=True),
        ),
        observations={"coarse": {"s0": "same", "s1": "same", "x": "x"}},
        closed_world=True,
    )
    report = ground.check_observer_congruence("coarse")
    assert report.status == "conflicted"
    assert report.conflicts


def test_ground_round_trip_digest_and_deep_immutability() -> None:
    ground = FiniteSystemGround(
        ground_id="round-trip",
        revision="7",
        states=("a", "b"),
        actions=("go",),
        transitions=(_edge("a", "go", "b"),),
        observations={"screen": {"a": {"pixels": [1, 2]}, "b": {"pixels": [3, 4]}}},
        closed_world=True,
    )
    restored = FiniteSystemGround.from_dict(ground.to_dict())
    assert restored.to_dict() == ground.to_dict()
    assert restored.ground_digest == ground.ground_digest
    with pytest.raises(TypeError):
        ground.observations["screen"]["a"]["pixels"] = (9, 9)
    with pytest.raises(TypeError):
        ground.observations["screen"]["a"]["pixels"][0] = 9


def test_ground_rejects_duplicate_or_out_of_scope_edges() -> None:
    edge = _edge("a", "go", "b")
    with pytest.raises(ModelError, match="duplicate"):
        FiniteSystemGround(
            ground_id="duplicate",
            revision="1",
            states=("a", "b"),
            actions=("go",),
            transitions=(edge, edge),
            observations={"o": {"a": 0, "b": 1}},
            closed_world=True,
        )
    with pytest.raises(ModelError, match="outside"):
        FiniteSystemGround(
            ground_id="outside",
            revision="1",
            states=("a",),
            actions=("go",),
            transitions=(edge,),
            observations={"o": {"a": 0}},
            closed_world=True,
        )


def test_open_world_positive_mismatch_is_not_a_counterexample_until_rows_are_complete() -> None:
    ground = FiniteSystemGround(
        ground_id="partial-positive-mismatch",
        revision="1",
        states=("s0", "s1", "x", "y"),
        actions=("step",),
        transitions=(
            _edge("s0", "step", "x"),
            _edge("s1", "step", "y"),
        ),
        observations={"coarse": {"s0": "same", "s1": "same", "x": "x", "y": "y"}},
        closed_world=False,
    )
    report = ground.check_observer_congruence("coarse")
    assert report.status == "indeterminate"
    assert not report.witnesses
    assert report.unknown_obligations


def test_complete_deterministic_ground_compiles_into_execution_kernel() -> None:
    ground = FiniteSystemGround(
        ground_id="toggle-machine",
        revision="1",
        states=("off", "on"),
        actions=("toggle",),
        transitions=(
            _edge("off", "toggle", "on"),
            _edge("on", "toggle", "off"),
        ),
        observations={"lamp": {"off": False, "on": True}},
        closed_world=True,
    )
    system = compile_finite_ground(ground, initial_state="off")
    final_state, receipts = run_program(
        system,
        [("toggle", {}), ("toggle", {}), ("toggle", {})],
    )
    assert final_state.data == {"state_id": "on"}
    assert len(receipts) == 3
    assert all(receipt.committed for receipt in receipts)
    assert system.implementation_digest == ground.ground_digest


def test_finite_ground_compiler_refuses_incomplete_or_nondeterministic_models() -> None:
    partial = FiniteSystemGround(
        ground_id="partial",
        revision="1",
        states=("a", "b"),
        actions=("go",),
        transitions=(_edge("a", "go", "b"),),
        observations={"o": {"a": 0, "b": 1}},
        closed_world=False,
    )
    with pytest.raises(EmulationFault, match="every state/action row"):
        compile_finite_ground(partial)

    nondeterministic = FiniteSystemGround(
        ground_id="nondeterministic",
        revision="1",
        states=("a", "b", "c"),
        actions=("go",),
        transitions=(_edge("a", "go", "b"), _edge("a", "go", "c"),
                     _edge("b", "go", "b"), _edge("c", "go", "c")),
        observations={"o": {"a": 0, "b": 1, "c": 2}},
        closed_world=True,
    )
    with pytest.raises(EmulationFault, match="exactly one successor"):
        compile_finite_ground(nondeterministic)


def test_relational_runtime_preserves_nondeterministic_branches() -> None:
    from intelligent_emulation.relational import FiniteGroundRuntime

    ground = FiniteSystemGround(
        ground_id="branching-machine",
        revision="1",
        states=("start", "left", "right"),
        actions=("choose",),
        transitions=(
            _edge("start", "choose", "left"),
            _edge("start", "choose", "right"),
            _edge("left", "choose", "left"),
            _edge("right", "choose", "right"),
        ),
        observations={"o": {"start": "start", "left": "done", "right": "done"}},
        closed_world=True,
    )
    runtime = FiniteGroundRuntime(ground)
    result = runtime.step(runtime.initial("start"), "choose")
    assert result.status == "nondeterministic"
    assert {branch.state_id for branch in result.branches} == {"left", "right"}
    assert result.receipt.verify()
    assert all(branch.previous_receipt_digest == result.receipt.receipt_digest
               for branch in result.branches)


def test_relational_runtime_does_not_commit_partial_or_conflicted_edges() -> None:
    from intelligent_emulation.relational import FiniteGroundRuntime

    partial = FiniteSystemGround(
        ground_id="partial-runtime",
        revision="1",
        states=("start", "known", "unknown"),
        actions=("go",),
        transitions=(_edge("start", "go", "known"),),
        observations={"o": {"start": 0, "known": 1, "unknown": 2}},
        closed_world=False,
    )
    result = FiniteGroundRuntime(partial).step(
        FiniteGroundRuntime(partial).initial("start"), "go"
    )
    assert result.status == "indeterminate"
    assert result.receipt.supported_successors == ("known",)
    assert result.branches == ()

    conflicted = FiniteSystemGround(
        ground_id="conflicted-runtime",
        revision="1",
        states=("start", "next"),
        actions=("go",),
        transitions=(_edge("start", "go", "next", supports=True, refutes=True),),
        observations={"o": {"start": 0, "next": 1}},
        closed_world=True,
    )
    runtime = FiniteGroundRuntime(conflicted)
    result = runtime.step(runtime.initial("start"), "go")
    assert result.status == "conflicted"
    assert result.receipt.conflict_targets == ("next",)
    assert result.branches == ()


def test_relational_runtime_distinguishes_disabled_actions_and_ground_identity() -> None:
    from intelligent_emulation.relational import FiniteGroundRuntime, GroundRuntimeState

    ground = FiniteSystemGround(
        ground_id="disabled-action",
        revision="1",
        states=("a", "b"),
        actions=("go",),
        transitions=(_edge("a", "go", "b"),),
        observations={"o": {"a": 0, "b": 1}},
        closed_world=True,
    )
    runtime = FiniteGroundRuntime(ground)
    disabled = runtime.step(runtime.initial("b"), "go")
    assert disabled.status == "disabled"
    assert disabled.branches == ()

    foreign = FiniteGroundRuntime(FiniteSystemGround(
        ground_id="other-ground",
        revision="1",
        states=("a", "b"),
        actions=("go",),
        transitions=(_edge("a", "go", "b"),),
        observations={"o": {"a": 0, "b": 1}},
        closed_world=True,
    ))
    with pytest.raises(ModelError, match="different Ground"):
        foreign.step(runtime.initial("a"), "go")
