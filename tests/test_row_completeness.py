from __future__ import annotations

import pytest

from intelligent_emulation.adapters import compile_finite_ground
from intelligent_emulation.kernel import run_program
from intelligent_emulation.model import (
    Evidence, EvidenceStatus, FiniteSystemGround, ModelError, TransitionEvidence,
)
from intelligent_emulation.relational import FiniteGroundRuntime


def edge(source, action, target, supports=True, refutes=False):
    return TransitionEvidence(source, action, target, Evidence(supports, refutes))


def test_row_scoped_completeness_refutes_absence_only_in_declared_rows() -> None:
    ground = FiniteSystemGround(
        ground_id="partial-coverage", revision="1",
        states=("a", "b", "c"), actions=("go",),
        transitions=(edge("a", "go", "b"),),
        observations={"o": {"a": 0, "b": 1, "c": 2}},
        complete_rows=(("a", "go"),),
    )
    assert ground.edge_evidence("a", "go", "b").status is EvidenceStatus.SUPPORT_ONLY
    assert ground.edge_evidence("a", "go", "c").status is EvidenceStatus.REFUTATION_ONLY
    assert ground.edge_evidence("b", "go", "a").status is EvidenceStatus.NEITHER
    assert not ground.fully_specified


def test_relational_runtime_executes_complete_rows_and_preserves_unknown_rows() -> None:
    ground = FiniteSystemGround(
        ground_id="row-runtime", revision="1",
        states=("a", "b"), actions=("go",),
        transitions=(edge("a", "go", "b"),),
        observations={"o": {"a": 0, "b": 1}},
        complete_rows=(("a", "go"),),
    )
    runtime = FiniteGroundRuntime(ground)
    known = runtime.step(runtime.initial("a"), "go")
    unknown = runtime.step(runtime.initial("b"), "go")
    assert known.status == "deterministic"
    assert tuple(branch.state_id for branch in known.branches) == ("b",)
    assert unknown.status == "indeterminate"
    assert unknown.branches == ()


def test_observer_congruence_can_be_decided_from_complete_rows_only() -> None:
    ground = FiniteSystemGround(
        ground_id="local-quotient", revision="1",
        states=("s0", "s1", "x"), actions=("step",),
        transitions=(edge("s0", "step", "x"), edge("s1", "step", "x")),
        observations={"coarse": {"s0": "same", "s1": "same", "x": "next"}},
        complete_rows=(("s0", "step"), ("s1", "step")),
    )
    report = ground.check_observer_congruence("coarse")
    assert report.status == "congruent"


def test_complete_rows_round_trip_and_conflicts_survive() -> None:
    ground = FiniteSystemGround(
        ground_id="round-trip", revision="2",
        states=("a", "b"), actions=("go",),
        transitions=(edge("a", "go", "b", True, True),),
        observations={"o": {"a": 0, "b": 1}},
        complete_rows=(("a", "go"),),
    )
    restored = FiniteSystemGround.from_dict(ground.to_dict())
    assert restored.ground_digest == ground.ground_digest
    assert restored.complete_rows == (("a", "go"),)
    assert restored.edge_evidence("a", "go", "b").status is EvidenceStatus.CONFLICT


def test_complete_rows_can_compile_when_every_state_action_pair_is_covered() -> None:
    ground = FiniteSystemGround(
        ground_id="row-complete-toggle", revision="1",
        states=("off", "on"), actions=("toggle",),
        transitions=(edge("off", "toggle", "on"), edge("on", "toggle", "off")),
        observations={"lamp": {"off": False, "on": True}},
        complete_rows=(("off", "toggle"), ("on", "toggle")),
    )
    assert ground.fully_specified
    system = compile_finite_ground(ground, initial_state="off")
    final_state, _ = run_program(system, [("toggle", {}), ("toggle", {})])
    assert final_state.data == {"state_id": "off"}


def test_compiler_rejects_any_uncovered_state_action_row() -> None:
    ground = FiniteSystemGround(
        ground_id="not-quite-complete", revision="1",
        states=("a", "b"), actions=("go",),
        transitions=(edge("a", "go", "b"),),
        observations={"o": {"a": 0, "b": 1}},
        complete_rows=(("a", "go"),),
    )
    with pytest.raises(ValueError, match="every state/action row"):
        compile_finite_ground(ground)
