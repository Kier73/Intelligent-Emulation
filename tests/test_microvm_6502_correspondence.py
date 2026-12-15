from __future__ import annotations

from intelligent_emulation.microvm import Instruction
from intelligent_emulation.microvm_6502_correspondence import (
    compare_microvm_to_6502,
    compile_microvm_subset_to_6502,
)


def test_microvm_and_6502_correspond_at_macro_instruction_boundaries() -> None:
    program = (
        Instruction("load_imm", {"dst": "A", "value": 7}),
        Instruction("load_imm", {"dst": "B", "value": 5}),
        Instruction("add", {"dst": "C", "left": "A", "right": "B"}),
        Instruction("store", {"src": "C", "address": 2}),
        Instruction("load", {"dst": "D", "address": 2}),
        Instruction("halt", {}),
    )
    report = compare_microvm_to_6502(program)
    print("MICROVM_6502_DIAGNOSTIC", report.to_dict())
    assert report.status == "equivalent", report.to_dict()
    assert report.correspondence.status == "equivalent", report.to_dict()
    assert report.microvm_steps == 6
    assert report.cpu6502_instructions == 13
    assert report.macro_reference_checks == 7
    assert report.shared_states == 7


def test_microvm_to_6502_compiler_relocates_conditional_branches() -> None:
    program = (
        Instruction("load_imm", {"dst": "A", "value": 0}),
        Instruction("jump_if_zero", {"reg": "A", "target": 3}),
        Instruction("load_imm", {"dst": "B", "value": 99}),
        Instruction("load_imm", {"dst": "B", "value": 7}),
        Instruction("xor", {"dst": "C", "left": "A", "right": "B"}),
        Instruction("halt", {}),
    )
    code, boundaries = compile_microvm_subset_to_6502(program)
    assert code
    assert len(boundaries) == len(program) + 1
    report = compare_microvm_to_6502(program)
    assert report.status == "equivalent"
    assert report.microvm_steps == 5
    assert report.shared_states == 6


def test_microvm_to_6502_correspondence_detects_a_mutated_realizer() -> None:
    program = (
        Instruction("load_imm", {"dst": "A", "value": 7}),
        Instruction("halt", {}),
    )
    code, _ = compile_microvm_subset_to_6502(program)
    altered = bytearray(code)
    altered[1] = 9
    report = compare_microvm_to_6502(program, cpu_program=bytes(altered))
    assert report.status == "not_equivalent"
    assert report.correspondence.status == "not_equivalent"
    assert report.cpu6502_only_states
    assert any(
        witness.kind == "transition_mismatch"
        for witness in report.correspondence.witnesses
    )
