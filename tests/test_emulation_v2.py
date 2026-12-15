from __future__ import annotations

from intelligent_emulation import (
    EmulatedState, Invariant, Operation, SystemDefinition,
    execute_step, run_program,
)
from intelligent_emulation.byte_language import infer_byte_trace


def _counter_system() -> SystemDefinition:
    return SystemDefinition(
        system_id="counter",
        version="1",
        initial_state={"value": 0},
        operations={
            "add": Operation(
                "add",
                lambda state, args: {"value": state["value"] + int(args["amount"])},
            ),
        },
        invariants=(Invariant("nonnegative", lambda state: state["value"] >= 0),),
    )


def test_operation_commits_and_receipt_chain_is_replayable() -> None:
    system = _counter_system()
    state, receipts = run_program(system, [("add", {"amount": 2}), ("add", {"amount": 3})])
    assert state.data == {"value": 5}
    assert state.revision == 2
    assert len(receipts) == 2
    assert receipts[1].previous_receipt_digest == receipts[0].receipt_digest
    assert receipts[0].committed and receipts[1].committed


def test_invariant_failure_does_not_commit_candidate_state() -> None:
    system = _counter_system()
    result = execute_step(system, EmulatedState.initial(system), "add", {"amount": -1})
    assert result.receipt.committed is False
    assert result.state.revision == 0
    assert result.state.data == {"value": 0}
    assert result.receipt.candidate_digest != result.receipt.after_digest


def test_execution_is_bounded() -> None:
    system = _counter_system()
    try:
        run_program(system, [("add", {"amount": 1})] * 2, max_steps=1)
    except ValueError as exc:
        assert "max_steps" in str(exc)
    else:
        raise AssertionError("expected a bounded-execution failure")


def test_byte_trace_discovers_affine_and_periodic_lanes() -> None:
    snapshots = [
        bytes([(7 + 3 * t) & 255, [4, 9, 2][t % 3]])
        for t in range(12)
    ]
    model = infer_byte_trace(snapshots, holdout=2)
    assert model.modeled_lanes == 2
    assert model.lanes[0] is not None and model.lanes[0].kind == "affine"
    assert model.lanes[1] is not None and model.lanes[1].kind == "periodic"
    assert bytes.fromhex(str(model.predict(100)["bytes"])) == bytes([(7 + 3 * 100) & 255, 9])


def test_byte_trace_recovers_exact_second_order_recurrence() -> None:
    values = [7, 11]
    for _ in range(12):
        values.append((3 * values[-1] + 5 * values[-2]) & 255)
    model = infer_byte_trace([bytes([v]) for v in values], holdout=2)
    assert model.modeled_lanes == 1
    lane = model.lanes[0]
    assert lane is not None and lane.kind == "recurrence2"
    expected = values[0], values[1]
    a, b = expected
    for _ in range(18):
        a, b = b, (3 * b + 5 * a) & 255
    assert model.predict(19)["bytes"] == bytes([b]).hex()


def test_second_order_search_respects_lane_budget() -> None:
    left = [7, 11]
    right = [19, 23]
    for _ in range(12):
        left.append((3 * left[-1] + 5 * left[-2]) & 255)
        right.append((3 * right[-1] + 5 * right[-2]) & 255)
    snapshots = [bytes([left[i], right[i]]) for i in range(len(left))]
    model = infer_byte_trace(snapshots, holdout=2, max_recurrence_lanes=1)
    assert model.lanes[0] is not None
    assert model.lanes[1] is None
    assert model.max_recurrence_lanes == 1


def test_system_contract_is_deeply_immutable_and_digest_cached() -> None:
    from intelligent_emulation import EmulatedState, Operation, SystemDefinition

    initial = {"nested": {"value": 1}, "items": [1, 2]}
    system = SystemDefinition(
        system_id="immutable-contract",
        version="1",
        initial_state=initial,
        operations={"noop": Operation("noop", lambda state, args: state)},
    )
    contract_digest = system.contract_digest
    initial["nested"]["value"] = 9
    initial["items"][0] = 9

    assert system.contract_digest == contract_digest
    assert system.initial_state["nested"]["value"] == 1
    assert system.initial_state["items"] == (1, 2)
    assert EmulatedState.initial(system).data == {"nested": {"value": 1}, "items": [1, 2]}

    try:
        system.initial_state["nested"]["value"] = 2
    except TypeError:
        pass
    else:
        raise AssertionError("nested contract data must be immutable")
