from __future__ import annotations

import pytest

from intelligent_emulation.correspondence import GroundCorrespondence, verify_correspondence
from intelligent_emulation.model import EvidenceStatus, ModelError
from intelligent_emulation.microvm import Instruction, run_microvm
from intelligent_emulation.trace import trace_to_jsonl
from intelligent_emulation.trace_ground import ground_from_traces


def trace(program, *, io_input=()):
    run = run_microvm(
        program, io_input=io_input, capture_observations=True,
    )
    assert run.receipts
    assert run.observations
    return trace_to_jsonl(run)


def test_verified_trace_becomes_open_world_ground() -> None:
    serialized = trace((
        Instruction("load_imm", {"dst": "A", "value": 7}),
        Instruction("halt", {}),
    ))
    ground = ground_from_traces((serialized,))
    assert ground.ground_id == "trace-ground:intelligent_emulation.microvm8"
    assert not ground.closed_world
    assert len(ground.states) == 3
    assert len(ground.actions) == 2
    assert len(ground.transitions) == 2

    observed = ground.transitions[0]
    assert ground.edge_evidence(
        observed.source, observed.action, observed.target
    ).status is EvidenceStatus.SUPPORT_ONLY
    absent_target = next(state for state in ground.states if state != observed.target)
    assert ground.edge_evidence(
        observed.source, observed.action, absent_target
    ).status is EvidenceStatus.NEITHER
    assert ground.observation_key("verified-trace", ground.states[0]).startswith("unobserved:")


def test_trace_corpus_merges_runs_without_merging_parameterized_actions() -> None:
    first = trace((
        Instruction("load_imm", {"dst": "A", "value": 7}),
        Instruction("halt", {}),
    ))
    second = trace((
        Instruction("load_imm", {"dst": "A", "value": 9}),
        Instruction("halt", {}),
    ))
    ground = ground_from_traces((first, second))
    load_actions = [action for action in ground.actions if action.startswith("load_imm@")]
    assert len(load_actions) == 2
    assert len(ground.states) == 5
    assert not ground.closed_world

    duplicate = ground_from_traces((first, first))
    single = ground_from_traces((first,))
    assert duplicate.ground_digest == single.ground_digest


def test_trace_ground_rejects_incompatible_contracts_and_unverified_input() -> None:
    program = (Instruction("halt", {}),)
    first = trace(program)
    incompatible = trace(program, io_input=(3,))
    with pytest.raises(ModelError, match="incompatible"):
        ground_from_traces((first, incompatible))

    with pytest.raises(ValueError):
        ground_from_traces(("not a verified trace",))


def test_trace_derived_ground_does_not_claim_equivalence_from_one_observed_path() -> None:
    serialized = trace((
        Instruction("load_imm", {"dst": "A", "value": 1}),
        Instruction("halt", {}),
    ))
    ground = ground_from_traces((serialized,))
    state_relation = tuple((state, state) for state in ground.states)
    action_map = tuple((action, action) for action in ground.actions)
    report = verify_correspondence(GroundCorrespondence(
        ground, ground, state_relation, action_map,
    ))
    assert report.status == "indeterminate"
    assert report.unknown_obligations



def test_trace_ground_accepts_explicit_row_completeness_attestations() -> None:
    serialized = trace((
        Instruction("load_imm", {"dst": "A", "value": 5}),
        Instruction("halt", {}),
    ))
    observed = ground_from_traces((serialized,))
    edge = observed.transitions[0]
    declared = ground_from_traces(
        (serialized,), complete_rows=((edge.source, edge.action),)
    )
    assert declared.edge_evidence(edge.source, edge.action, edge.target).status is EvidenceStatus.SUPPORT_ONLY
    other_target = next(state for state in declared.states if state != edge.target)
    assert declared.edge_evidence(edge.source, edge.action, other_target).status is EvidenceStatus.REFUTATION_ONLY
    assert declared.edge_evidence(edge.target, edge.action, edge.source).status is EvidenceStatus.NEITHER
