from __future__ import annotations

from hashlib import sha256
from itertools import product
from types import SimpleNamespace

from intelligent_emulation.boolean_model_adapter import (
    boolean_evidence_to_genome, validate_boolean_evidence,
)
from intelligent_emulation.genome import compile_genome
from intelligent_emulation.kernel import EmulatedState, execute_step
from intelligent_emulation.structural_memory import MemoryStatus, StructuralMemoryStore
from tempsynth.boolean_source import synthesize_boolean_source


class InMemoryRevisionPinnedSource:
    """Minimal FileVisor-compatible fixture implementing TEMP's range contract."""

    def __init__(self, payload: bytes):
        self.payload = payload
        self.revision = "fixture-revision-001"
        self.media_type = "application/x-tbool1"

    def describe(self):
        return SimpleNamespace(
            revision_id=self.revision,
            revision_strength="strong",
            media_type=self.media_type,
            size=len(self.payload),
        )

    def read_range(self, start: int, length: int):
        data = self.payload[start:start + length]
        return SimpleNamespace(
            revision_id=self.revision,
            start=start,
            end=start + length - 1,
            total_length=len(self.payload),
            data=data,
            content_digest=sha256(data).hexdigest(),
        )


def _source_payload() -> bytes:
    dimension = 2
    rows = []
    for x0, x1 in product((0, 1), repeat=dimension):
        output0 = x0 & x1
        output1 = (1 - x0) ^ x1
        rows.append(output0 | (output1 << 1))
    return b"TBOOL1\0" + bytes([dimension]) + bytes(rows)


def test_temp_active_synthesis_to_intelligent_emulation_execution():
    remote = InMemoryRevisionPinnedSource(_source_payload())
    envelope = synthesize_boolean_source(
        remote,
        "fixture://temp-to-ie/nonlinear-2bit",
        max_nodes=5,
        max_expressions=512,
    )

    verified = validate_boolean_evidence(envelope)
    assert verified["domain_size"] == 4
    assert verified["training_count"] + verified["heldout_count"] == 4

    # TEMP's self-contained evidence is a hypothesis, not an independent witness.
    memory = StructuralMemoryStore()
    decision = memory.record_observation(
        subject_digest=verified["model_fingerprint"],
        residual_ppm=0,
        threshold_ppm=0,
    )
    assert decision.status is MemoryStatus.HYPOTHESIS
    assert decision.authoritative_mutation is False
    assert len(memory.verify_wal()) == 1

    genome = boolean_evidence_to_genome(envelope)
    system = compile_genome(genome)
    for x0, x1 in product((0, 1), repeat=2):
        result = execute_step(
            system,
            EmulatedState.initial(system),
            "evaluate",
            {"x0": x0, "x1": x1},
        )
        assert result.receipt.committed
        assert list(result.state.data["outputs"]) == [
            x0 & x1, (1 - x0) ^ x1,
        ]
