from __future__ import annotations

import json
from pathlib import Path

from intelligent_emulation.genome import EmulationGenome, compile_genome
from intelligent_emulation.kernel import EmulationFault
from intelligent_emulation.microvm import (
    Instruction,
    encode_program,
    reference_run_bytecode_microvm,
    reference_run_microvm,
    run_genome_microvm,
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


GENOME_PATH = Path(__file__).resolve().parents[1] / "examples" / "microvm8_genome.json"


def _genome() -> EmulationGenome:
    return EmulationGenome.from_dict(json.loads(GENOME_PATH.read_text(encoding="utf-8")))


def test_genome_round_trip_and_compiled_identity() -> None:
    genome = _genome()
    round_trip = EmulationGenome.from_dict(genome.to_dict())
    assert round_trip.to_dict() == genome.to_dict()
    assert round_trip.genome_digest == genome.genome_digest
    system = compile_genome(genome)
    assert system.system_id == genome.system_id
    assert system.implementation_digest == genome.genome_digest


def test_declarative_genome_matches_structured_microvm_reference() -> None:
    genome = _genome()
    result = run_genome_microvm(_program(), genome)
    expected, _, reason = reference_run_microvm(_program())
    assert result.stop_reason == reason == "halted"
    assert dict(result.state.data) == expected
    assert all(receipt.committed for receipt in result.receipts)


def test_declarative_genome_matches_bytecode_reference() -> None:
    genome = _genome()
    program = _bytecode_program()
    result = run_genome_microvm(program, genome, bytecode=True)
    expected, trace, reason = reference_run_bytecode_microvm(program)
    assert result.stop_reason == reason == "halted"
    assert dict(result.state.data) == expected
    assert len(result.receipts) == len(trace)
    assert all(receipt.committed for receipt in result.receipts)


def test_genome_invariants_reject_out_of_range_register_write() -> None:
    genome = _genome()
    result = run_genome_microvm(
        [Instruction("load_imm", {"dst": "A", "value": 256})],
        genome,
    )
    assert result.stop_reason == "invariant_rejected"
    assert result.state.revision == 0
    assert result.state.data["registers"]["A"] == 0
    assert result.receipts[0].committed is False


def _io_program() -> list[Instruction]:
    return [
        Instruction("load", {"dst": "A", "address": 14}),
        Instruction("load", {"dst": "B", "address": 12}),
        Instruction("store", {"src": "B", "address": 13}),
        Instruction("load", {"dst": "C", "address": 14}),
        Instruction("load", {"dst": "D", "address": 15}),
        Instruction("halt", {}),
    ]


def test_genome_exposes_replayable_memory_mapped_io() -> None:
    genome = _genome()
    program = _io_program()
    result = run_genome_microvm(program, genome, io_input=[65])
    expected, _, reason = reference_run_microvm(program, io_input=[65])
    assert result.stop_reason == reason == "halted"
    assert dict(result.state.data) == expected
    assert result.state.data["io_output"] == [65]
    assert result.state.data["io_cursor"] == 1


def test_genome_bytecode_io_matches_independent_reference() -> None:
    genome = _genome()
    bytecode = encode_program(_io_program())
    result = run_genome_microvm(bytecode, genome, bytecode=True, io_input=[65])
    expected, trace, reason = reference_run_bytecode_microvm(bytecode, io_input=[65])
    assert result.stop_reason == reason == "halted"
    assert dict(result.state.data) == expected
    assert len(result.receipts) == len(trace)


def test_genome_rejects_unknown_executable_primitive() -> None:
    document = json.loads(GENOME_PATH.read_text(encoding="utf-8"))
    document["operations"][0]["steps"][0]["op"] = "execute_python"
    try:
        EmulationGenome.from_dict(document)
    except EmulationFault as exc:
        assert "unknown primitive" in str(exc)
    else:
        raise AssertionError("unknown primitives must not be admitted")
