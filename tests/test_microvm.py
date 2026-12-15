from __future__ import annotations

from intelligent_emulation.kernel import EmulatedState, EmulationFault
from intelligent_emulation.microvm import (
    Instruction,
    build_microvm_system,
    reference_run_microvm,
    run_microvm,
    encode_program,
    decode_instruction,
    run_bytecode_microvm,
    reference_run_bytecode_microvm,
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


def _bytecode_program() -> bytes:
    instructions = _program()
    instructions[6] = Instruction("jump_if_zero", {"reg": "A", "target": 31})
    instructions[8] = Instruction("jump_if_zero", {"reg": "B", "target": 34})
    return encode_program(instructions)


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
    assert system.version == "1.1.0"
    assert len(system.contract_digest) == 64


def test_bytecode_microvm_matches_independent_reference_per_instruction() -> None:
    bytecode = _bytecode_program()
    vm = run_bytecode_microvm(bytecode)
    reference, reference_trace, reason = reference_run_bytecode_microvm(bytecode)

    assert vm.stop_reason == reason == "halted"
    assert dict(vm.state.data) == reference
    assert len(vm.receipts) == len(reference_trace)
    assert vm.state.data["pc"] == len(bytecode)

    for index, receipt in enumerate(vm.receipts):
        reference_state = EmulatedState(revision=index + 1, data=reference_trace[index])
        assert receipt.after_digest == reference_state.state_digest
        assert receipt.committed is True


def test_bytecode_decoder_uses_byte_offsets() -> None:
    bytecode = encode_program(_program())
    first = decode_instruction(bytecode, 0)
    second = decode_instruction(bytecode, 3)
    assert first.opcode == "load_imm"
    assert first.arguments["_pc_advance"] == 3
    assert second.opcode == "load_imm"
    assert second.arguments["_pc_advance"] == 3


def test_bytecode_decoder_rejects_truncated_and_unknown_instructions() -> None:
    for bytecode in (b"\x01\x00", b"\x7f"):
        try:
            run_bytecode_microvm(bytecode)
        except EmulationFault:
            pass
        else:
            raise AssertionError("invalid bytecode should be rejected")


def test_structured_microvm_rejects_reserved_bytecode_pc_metadata() -> None:
    program = [
        Instruction("load_imm", {"dst": "A", "value": 1, "_pc_advance": 2}),
    ]
    try:
        run_microvm(program)
    except EmulationFault as exc:
        assert "_pc_advance" in str(exc)
    else:
        raise AssertionError("reserved bytecode metadata must not alter instruction-list execution")


def _io_program() -> list[Instruction]:
    return [
        Instruction("load", {"dst": "A", "address": 14}),
        Instruction("load", {"dst": "B", "address": 12}),
        Instruction("store", {"src": "B", "address": 13}),
        Instruction("load", {"dst": "C", "address": 14}),
        Instruction("load", {"dst": "D", "address": 15}),
        Instruction("halt", {}),
    ]


def test_memory_mapped_io_is_replayable_and_receipted() -> None:
    program = _io_program()
    system = build_microvm_system(io_input=[65])
    result = run_microvm(program, system=system)
    expected, trace, reason = reference_run_microvm(program, io_input=[65])

    assert result.stop_reason == reason == "halted"
    assert dict(result.state.data) == expected
    assert result.state.data["io_cursor"] == 1
    assert result.state.data["io_output"] == [65]
    assert result.state.data["registers"] == {"A": 1, "B": 65, "C": 0, "D": 1}
    for index, receipt in enumerate(result.receipts):
        assert receipt.after_digest == EmulatedState(index + 1, trace[index]).state_digest


def test_bytecode_memory_mapped_io_matches_independent_reference() -> None:
    bytecode = encode_program(_io_program())
    result = run_bytecode_microvm(bytecode, io_input=bytes([65]))
    expected, trace, reason = reference_run_bytecode_microvm(bytecode, io_input=bytes([65]))

    assert result.stop_reason == reason == "halted"
    assert dict(result.state.data) == expected
    assert result.state.data["io_output"] == [65]
    assert len(result.receipts) == len(trace)
    for index, receipt in enumerate(result.receipts):
        assert receipt.after_digest == EmulatedState(index + 1, trace[index]).state_digest


def test_memory_mapped_input_exhaustion_is_explicit() -> None:
    program = [Instruction("load", {"dst": "A", "address": 12})]
    try:
        run_microvm(program, system=build_microvm_system())
    except EmulationFault as exc:
        assert "input queue is exhausted" in str(exc)
    else:
        raise AssertionError("empty external input must not silently become zero")

def test_receipts_bind_the_explicit_operation_inputs() -> None:
    from intelligent_emulation import EmulatedState, Operation, SystemDefinition, execute_step

    system = SystemDefinition(
        system_id="input-binding",
        version="1",
        initial_state={"value": 0},
        operations={"set": Operation("set", lambda state, args: {"value": args["value"]})},
    )
    state = EmulatedState.initial(system)
    first = execute_step(system, state, "set", {"value": 7}).receipt
    second = execute_step(system, state, "set", {"value": 8}).receipt
    assert first.inputs_digest != second.inputs_digest
    assert first.before_digest == second.before_digest
    assert first.receipt_digest != second.receipt_digest
