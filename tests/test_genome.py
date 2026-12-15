from __future__ import annotations

import json
from pathlib import Path

from intelligent_emulation.genome import EmulationGenome, compile_genome
from intelligent_emulation.kernel import EmulationFault
from intelligent_emulation.microvm import (
    reference_run_bytecode_microvm,
    reference_run_microvm,
    run_genome_microvm,
)
from test_microvm import _bytecode_program, _program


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
    from intelligent_emulation.microvm import Instruction

    result = run_genome_microvm(
        [Instruction("load_imm", {"dst": "A", "value": 256})],
        genome,
    )
    assert result.stop_reason == "invariant_rejected"
    assert result.state.revision == 0
    assert result.state.data["registers"]["A"] == 0
    assert result.receipts[0].committed is False


def test_genome_rejects_unknown_executable_primitive() -> None:
    document = json.loads(GENOME_PATH.read_text(encoding="utf-8"))
    document["operations"][0]["steps"][0]["op"] = "execute_python"
    try:
        EmulationGenome.from_dict(document)
    except EmulationFault as exc:
        assert "unknown primitive" in str(exc)
    else:
        raise AssertionError("unknown primitives must not be admitted")
