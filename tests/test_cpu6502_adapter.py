from __future__ import annotations

from intelligent_emulation.kernel import EmulatedState
from intelligent_emulation.cpu6502_adapter import run_cpu6502_program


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
