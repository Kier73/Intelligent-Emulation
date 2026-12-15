from __future__ import annotations

from intelligent_emulation.correspondence import (
    GroundCorrespondence,
    verify_correspondence,
)
from intelligent_emulation.model import Evidence, FiniteSystemGround, TransitionEvidence


def edge(source: str, action: str, target: str, supports: bool = True, refutes: bool = False):
    return TransitionEvidence(source, action, target, Evidence(supports, refutes))


def test_correspondence_proves_two_abstractions_with_different_names() -> None:
    source = FiniteSystemGround(
        ground_id="bit-toggle", revision="1",
        states=("off", "on"), actions=("toggle",),
        transitions=(edge("off", "toggle", "on"), edge("on", "toggle", "off")),
        observations={"lamp": {"off": False, "on": True}}, closed_world=True,
    )
    target = FiniteSystemGround(
        ground_id="symbolic-switch", revision="r7",
        states=("zero", "one"), actions=("invert",),
        transitions=(edge("zero", "invert", "one"), edge("one", "invert", "zero")),
        observations={"display": {"zero": False, "one": True}}, closed_world=True,
    )
    candidate = GroundCorrespondence(
        source, target, (("off", "zero"), ("on", "one")),
        (("toggle", "invert"),), "lamp", "display",
        require_total_coverage=True,
    )
    report = verify_correspondence(candidate)
    assert report.status == "equivalent"
    assert report.is_equivalent
    assert report.checked_state_pairs == 2
    assert report.checked_action_pairs == 2
    assert report.verify_integrity(report.report_digest)


def test_correspondence_finds_complete_transition_mismatch() -> None:
    source = FiniteSystemGround(
        ground_id="source", revision="1", states=("a", "b"),
        actions=("step",), transitions=(edge("a", "step", "b"), edge("b", "step", "a")),
        observations={"o": {"a": 0, "b": 1}}, closed_world=True,
    )
    target = FiniteSystemGround(
        ground_id="target", revision="1", states=("x", "y"),
        actions=("advance",), transitions=(edge("x", "advance", "x"), edge("y", "advance", "x")),
        observations={"o": {"x": 0, "y": 1}}, closed_world=True,
    )
    candidate = GroundCorrespondence(
        source, target, (("a", "x"), ("b", "y")), (("step", "advance"),)
    )
    report = verify_correspondence(candidate)
    assert report.status == "not_equivalent"
    assert any(w.kind == "transition_mismatch" for w in report.witnesses)


def test_correspondence_preserves_relational_successor_matching() -> None:
    source = FiniteSystemGround(
        ground_id="source-branch", revision="1",
        states=("s", "a", "b"), actions=("step",),
        transitions=(
            edge("s", "step", "a"), edge("s", "step", "b"),
            edge("a", "step", "a"), edge("b", "step", "b"),
        ),
        observations={"o": {"s": "start", "a": "end", "b": "end"}},
        closed_world=True,
    )
    target = FiniteSystemGround(
        ground_id="target-branch", revision="1",
        states=("q", "x", "y"), actions=("advance",),
        transitions=(
            edge("q", "advance", "y"), edge("q", "advance", "x"),
            edge("x", "advance", "x"), edge("y", "advance", "y"),
        ),
        observations={"o": {"q": "start", "x": "end", "y": "end"}},
        closed_world=True,
    )
    candidate = GroundCorrespondence(
        source, target, (("s", "q"), ("a", "x"), ("b", "y")),
        (("step", "advance"),), "o", "o",
    )
    assert verify_correspondence(candidate).status == "equivalent"


def test_incomplete_rows_are_indeterminate_not_false_counterexamples() -> None:
    source = FiniteSystemGround(
        ground_id="partial-source", revision="1", states=("a", "b"),
        actions=("step",), transitions=(edge("a", "step", "b"),),
        observations={"o": {"a": 0, "b": 1}}, closed_world=False,
    )
    target = FiniteSystemGround(
        ground_id="complete-target", revision="1", states=("x", "y"),
        actions=("advance",), transitions=(edge("x", "advance", "x"),),
        observations={"o": {"x": 0, "y": 1}}, closed_world=True,
    )
    report = verify_correspondence(GroundCorrespondence(
        source, target, (("a", "x"), ("b", "y")), (("step", "advance"),)
    ))
    assert report.status == "indeterminate"
    assert report.unknown_obligations
    assert not report.witnesses


def test_conflict_is_not_flattened_into_a_transition_mismatch() -> None:
    source = FiniteSystemGround(
        ground_id="conflicted-source", revision="1", states=("a", "b"),
        actions=("step",), transitions=(edge("a", "step", "b", True, True),),
        observations={"o": {"a": 0, "b": 1}}, closed_world=True,
    )
    target = FiniteSystemGround(
        ground_id="target", revision="1", states=("x", "y"),
        actions=("advance",), transitions=(),
        observations={"o": {"x": 0, "y": 1}}, closed_world=True,
    )
    report = verify_correspondence(GroundCorrespondence(
        source, target, (("a", "x"), ("b", "y")), (("step", "advance"),)
    ))
    assert report.status == "conflicted"
    assert report.conflicts
    assert not report.witnesses


def test_total_coverage_is_explicit_and_checked() -> None:
    source = FiniteSystemGround(
        ground_id="source", revision="1", states=("a", "b"),
        actions=("step",), transitions=(),
        observations={"o": {"a": 0, "b": 1}}, closed_world=True,
    )
    target = FiniteSystemGround(
        ground_id="target", revision="1", states=("x", "y"),
        actions=("advance",), transitions=(),
        observations={"o": {"x": 0, "y": 1}}, closed_world=True,
    )
    import pytest
    from intelligent_emulation.model import ModelError

    with pytest.raises(ModelError, match="total coverage"):
        GroundCorrespondence(
            source, target, (("a", "x"),), (("step", "advance"),),
            require_total_coverage=True,
        )



def test_state_scoped_action_map_limits_obligations_to_enabled_contextual_actions() -> None:
    source = FiniteSystemGround(
        ground_id="instruction-stream", revision="1",
        states=("pc0", "pc1"), actions=("load", "halt"),
        transitions=(edge("pc0", "load", "pc1"), edge("pc1", "halt", "pc1")),
        observations={"state": {"pc0": 0, "pc1": 1}}, closed_world=True,
    )
    target = FiniteSystemGround(
        ground_id="byte-stream", revision="1",
        states=("b0", "b1"), actions=("fetch_load", "stop"),
        transitions=(edge("b0", "fetch_load", "b1"), edge("b1", "stop", "b1")),
        observations={"state": {"b0": 0, "b1": 1}}, closed_world=True,
    )
    candidate = GroundCorrespondence(
        source, target, (("pc0", "b0"), ("pc1", "b1")),
        source_observer="state", target_observer="state",
        scoped_action_map=(
            ("pc0", "b0", "load", "fetch_load"),
            ("pc1", "b1", "halt", "stop"),
        ),
    )
    report = verify_correspondence(candidate)
    assert report.status == "equivalent"
    assert report.checked_action_pairs == 2
    assert report.scope == "finite-declared-ground-pairs-and-state-scoped-actions"


def test_correspondence_rejects_mixing_global_and_scoped_action_maps() -> None:
    import pytest
    from intelligent_emulation.model import ModelError

    source = FiniteSystemGround(
        ground_id="s", revision="1", states=("a",), actions=("step",),
        transitions=(), observations={"o": {"a": 0}}, closed_world=True,
    )
    target = FiniteSystemGround(
        ground_id="t", revision="1", states=("x",), actions=("go",),
        transitions=(), observations={"o": {"x": 0}}, closed_world=True,
    )
    with pytest.raises(ModelError, match="either a global action_map or a scoped_action_map"):
        GroundCorrespondence(
            source, target, (("a", "x"),), (("step", "go"),),
            scoped_action_map=(("a", "x", "step", "go"),),
        )
