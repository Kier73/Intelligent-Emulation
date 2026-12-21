from __future__ import annotations

from intelligent_emulation.kernel import EmulatedState
from intelligent_emulation.cpu6502_adapter import (
    build_cpu6502_system, predict_cpu6502_semantic_transition,
    run_cpu6502_program,
)


def test_existing_6502_runs_through_kernel_with_full_memory_receipts() -> None:
    # LDA #$05; ADC #$03; STA $10
    program = bytes([0xA9, 0x05, 0x69, 0x03, 0x85, 0x10])
    result = run_cpu6502_program(program, max_steps=3, capture_observations=True)

    assert result.stop_reason == "step_limit"
    assert result.state.revision == 3
    assert result.state.data["a"] == 8
    assert result.state.data["pc"] == 0x0606
    assert result.state.data["cycles"] == 7
    assert result.state.data["instruction_count"] == 3
    assert len(result.observations) == 3
    assert {len(frame) for frame in result.observations} == {65560}
    assert result.observations[0][:5] == bytes([5, 0, 0, 0xFD, 0x24])
    assert result.observations[2][24 + 0x10] == 8
    assert result.system_id == "intelligent_emulation.mos6502"
    assert len(result.contract_digest) == 64

    memory = bytearray.fromhex(result.state.data["memory_hex"])
    assert memory[0x10] == 8
    assert memory[0x0600:0x0606] == program

    # Independently construct the expected post-state after each instruction.
    expected_memory = bytearray(65536)
    expected_memory[0x0600:0x0606] = program
    expected_states = [
        {
            "a": 5, "x": 0, "y": 0, "sp": 0xFD, "pc": 0x0602, "p": 0x24,
            "memory_hex": expected_memory.hex(), "cycles": 2, "halted": False,
            "instruction_count": 1,
        },
        {
            "a": 8, "x": 0, "y": 0, "sp": 0xFD, "pc": 0x0604, "p": 0x24,
            "memory_hex": expected_memory.hex(), "cycles": 4, "halted": False,
            "instruction_count": 2,
        },
    ]
    expected_memory[0x10] = 8
    expected_states.append({
        "a": 8, "x": 0, "y": 0, "sp": 0xFD, "pc": 0x0606, "p": 0x24,
        "memory_hex": expected_memory.hex(), "cycles": 7, "halted": False,
        "instruction_count": 3,
    })

    for index, receipt in enumerate(result.receipts):
        expected = EmulatedState(revision=index + 1, data=expected_states[index])
        assert receipt.after_digest == expected.state_digest
        assert receipt.committed is True


def test_semantic_prediction_is_bound_to_full_6502_state_and_program() -> None:
    program = bytes([0xA9, 0x05])
    system = build_cpu6502_system(program)
    report = predict_cpu6502_semantic_transition(system.initial_state, program)

    assert report["schema"] == "intelligent_emulation.cpu6502_semantic_prediction.v1"
    assert len(report["source_state_digest"]) == 64
    assert len(report["program_digest"]) == 64
    assert report["prediction"]["supported"] is True
    assert report["prediction"]["register_updates"] == {"A": 5}
    assert report["prediction"]["next_pc"] == 0x0602


def test_semantic_prediction_refuses_stale_static_program_image() -> None:
    program = bytes([0xA9, 0x05])
    system = build_cpu6502_system(program)
    state = dict(system.initial_state)
    memory = bytearray.fromhex(state["memory_hex"])
    memory[0x0601] = 0x06
    state["memory_hex"] = memory.hex()

    report = predict_cpu6502_semantic_transition(state, program)
    assert report["prediction"]["supported"] is False
    assert "differs from the full observed memory state" in report["prediction"]["reason"]


def test_full_state_semantic_prediction_reads_absolute_memory() -> None:
    program = bytes([0xAD, 0x34, 0x12])  # LDA $1234
    system = build_cpu6502_system(program)
    state = dict(system.initial_state)
    memory = bytearray.fromhex(state["memory_hex"])
    memory[0x1234] = 0x9A
    state["memory_hex"] = memory.hex()

    report = predict_cpu6502_semantic_transition(state, program)
    assert report["prediction"]["supported"] is True
    assert report["prediction"]["register_updates"] == {"A": 0x9A}
    assert report["prediction"]["next_pc"] == 0x0603
