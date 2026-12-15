from __future__ import annotations

from intelligent_emulation.microvm import Instruction
from intelligent_emulation.microvm_correspondence import compare_microvm_realizers


def test_instruction_and_bytecode_realizers_correspond_across_pc_abstraction() -> None:
    program = (
        Instruction("load_imm", {"dst": "A", "value": 7}),
        Instruction("load_imm", {"dst": "B", "value": 5}),
        Instruction("add", {"dst": "C", "left": "A", "right": "B"}),
        Instruction("xor", {"dst": "D", "left": "C", "right": "B"}),
        Instruction("store", {"src": "D", "address": 2}),
        Instruction("load", {"dst": "A", "address": 2}),
        Instruction("halt", {}),
    )
    report = compare_microvm_realizers(program)
    assert report.status == "equivalent"
    assert report.correspondence.status == "equivalent"
    assert report.correspondence.checked_state_pairs == 8
    assert report.correspondence.checked_action_pairs == 7
    assert report.shared_states == 8
    assert report.instruction_reference_checks == 7
    assert report.bytecode_reference_checks == 7
    assert report.instruction_trace_digest
    assert report.bytecode_trace_digest


def test_cross_realizer_comparison_relocates_branch_targets() -> None:
    program = (
        Instruction("load_imm", {"dst": "A", "value": 0}),
        Instruction("jump_if_zero", {"reg": "A", "target": 3}),
        Instruction("load_imm", {"dst": "B", "value": 99}),
        Instruction("load_imm", {"dst": "B", "value": 7}),
        Instruction("halt", {}),
    )
    report = compare_microvm_realizers(program)
    assert report.status == "equivalent"
    assert report.shared_states == 5
    assert report.instruction_reference_checks == 4
    assert report.bytecode_reference_checks == 4


def test_cross_realizer_comparison_finds_a_bytecode_semantic_divergence() -> None:
    program = (
        Instruction("load_imm", {"dst": "A", "value": 7}),
        Instruction("halt", {}),
    )
    altered = bytearray((0x01, 0x00, 0x09, 0xFF))
    report = compare_microvm_realizers(program, bytecode_program=bytes(altered))
    assert report.status == "not_equivalent"
    assert report.correspondence.status == "not_equivalent"
    assert report.instruction_only_states
    assert report.bytecode_only_states
    assert any(w.kind == "transition_mismatch" for w in report.correspondence.witnesses)


def test_cross_realizer_comparison_checks_memory_mapped_io() -> None:
    program = (
        Instruction("load", {"dst": "A", "address": 12}),
        Instruction("store", {"src": "A", "address": 13}),
        Instruction("halt", {}),
    )
    report = compare_microvm_realizers(program, io_input=(42,))
    assert report.status == "equivalent"
    assert report.correspondence.status == "equivalent"
    assert report.instruction_reference_checks == 3
    assert report.bytecode_reference_checks == 3
