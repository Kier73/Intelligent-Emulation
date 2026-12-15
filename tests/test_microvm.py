from __future__ import annotations

from intelligent_emulation.kernel import EmulatedState
from intelligent_emulation.microvm import (
    Instruction,
    build_microvm_system,
    reference_run_microvm,
    run_microvm,
)


def _program() -> list[Instruction]:
    return [
        Instruction("load_imm", {"dst": "A", "value": 7}),
        Instruction("load_imm", {"dst": "B", "value": 5}),
        Instruction("add", {"dst": "C", "left": "A", "right": "B"}),
        Instruction("store", {"src": "C", "address": 3}),
        Instruction("xor", {"dst": "D", "left": "A", "right": "B"}),
        Instruction("load", {"dst": "A", "address": 3}),
        Instruction("jump_if_zero", {"reg": "A", "target": 9}),
        Instruction("load_imm", {"dst": "B", "value": 0}),
        Instruction("jump_if_zero", {"reg": "B", "target": 10}),
        Instruction("load_imm", {"dst": "D", "value": 255}),
        Instruction("halt", {}),
    ]


def test_microvm_matches_independent_reference_after_every_instruction() -> None:
    program = _program()
    vm = run_microvm(program)
    reference, reference_trace, reason = reference_run_microvm(program)

    assert vm.stop_reason == reason == "halted"
    assert len(vm.receipts) == len(reference_trace)
    assert dict(vm.state.data) == reference

    for index, receipt in enumerate(vm.receipts):
        reference_state = EmulatedState(revision=index + 1, data=reference_trace[index])
        assert receipt.after_digest == reference_state.state_digest
        assert receipt.committed is True


def test_microvm_rejects_invariant_breaking_negative_jump() -> None:
    program = [
        Instruction("jump_if_zero", {"reg": "A", "target": -1}),
    ]
    vm = run_microvm(program)
    assert vm.stop_reason == "invariant_rejected"
    assert vm.state.revision == 0
    assert vm.state.data["pc"] == 0
    assert vm.receipts[0].committed is False
    assert vm.receipts[0].invariant_results == (("machine_state_well_formed", False),)


def test_microvm_enforces_step_budget() -> None:
    program = [
        Instruction("load_imm", {"dst": "A", "value": 1}),
        Instruction("load_imm", {"dst": "B", "value": 2}),
        Instruction("halt", {}),
    ]
    vm = run_microvm(program, max_steps=2)
    assert vm.stop_reason == "step_limit"
    assert vm.state.revision == 2
    assert vm.state.data["registers"]["A"] == 1
    assert vm.state.data["registers"]["B"] == 2


def test_microvm_contract_is_versioned_and_stable() -> None:
    system = build_microvm_system()
    assert system.system_id == "intelligent_emulation.microvm8"
    assert system.version == "1.0.0"
    assert len(system.contract_digest) == 64
