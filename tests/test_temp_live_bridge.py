from __future__ import annotations

import json
import os
import re
from hashlib import sha256
from itertools import product
from pathlib import Path
from types import SimpleNamespace

from filevisor.http_range import HTTPResponse, RemoteHTTPSource
from tempsynth.boolean_source import (
    synthesize_boolean_source,
    synthesize_boolean_source_adaptive,
)

from intelligent_emulation.boolean_model_adapter import (
    boolean_evidence_to_genome,
    validate_boolean_evidence,
)
from intelligent_emulation.genome import compile_genome
from intelligent_emulation.kernel import EmulatedState, execute_step
from intelligent_emulation.structural_memory import MemoryStatus, StructuralMemoryStore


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


class DeterministicFileVisorTransport:
    """HTTP wire fixture that exercises FileVisor's actual range protocol parser."""

    def __init__(self, payload: bytes):
        self.payload = payload
        self.requests = []

    def request(self, method, url, headers, timeout, max_body_bytes):
        self.requests.append((method, dict(headers)))
        common = {
            "etag": '"fixture-strong-revision-1"',
            "content-type": "application/x-tbool1",
            "accept-ranges": "bytes",
        }
        if method == "HEAD":
            return HTTPResponse(
                200, {**common, "content-length": str(len(self.payload))}, b"",
            )
        match = re.fullmatch(r"bytes=(\d+)-(\d+)", headers["Range"])
        assert match is not None
        start, end = map(int, match.groups())
        end = min(end, len(self.payload) - 1)
        body = self.payload[start:end + 1]
        return HTTPResponse(
            206,
            {
                **common,
                "content-length": str(len(body)),
                "content-range": f"bytes {start}-{end}/{len(self.payload)}",
            },
            body,
        )


def test_filevisor_range_source_adaptive_learning_to_verified_genome():
    transport = DeterministicFileVisorTransport(_source_payload())

    def public_resolver(host, port, type):
        return [(None, None, None, None, ("93.184.216.34", port))]

    remote = RemoteHTTPSource(
        "https://example.test/transition.tbool",
        allowed_hosts={"example.test"},
        transport=transport,
        resolver=public_resolver,
    )
    envelope = synthesize_boolean_source_adaptive(
        remote,
        "fixture://filevisor-to-intelligent-emulation/nonlinear-2bit",
        grammar_ladder=(
            {"max_nodes": 3, "max_expressions": 128},
            {"max_nodes": 5, "max_expressions": 512},
        ),
    )

    verified = validate_boolean_evidence(envelope)
    assert verified["domain_size"] == 4
    assert verified["training_count"] + verified["heldout_count"] == 4
    assert envelope["search"]["grammar_ladder"][0]["outcome"] == "refuted_by_observation"
    assert envelope["search"]["grammar_ladder"][1]["outcome"] == "identified_and_heldout_passed"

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
            system, EmulatedState.initial(system), "evaluate",
            {"x0": x0, "x1": x1},
        )
        assert result.receipt.committed
        assert list(result.state.data["outputs"]) == [
            x0 & x1, (1 - x0) ^ x1,
        ]

    assert remote.range_read_count == 5
    assert len(transport.requests) == 6
    assert all("Range" in item[1] for item in transport.requests[1:])
    assert all(item[1].get("If-Match") == '"fixture-strong-revision-1"'
               for item in transport.requests[1:])


def test_filevisor_tbool2_12bit_anf_active_synthesis_to_verified_genome():
    from filevisor.contracts import ResourceBudget
    from tempsynth.anf_synthesis import (
        encode_tbool2,
        synthesize_boolean_anf_source_adaptive,
    )

    def _nl12(state: tuple[int, ...]) -> tuple[int, ...]:
        fb = state[11] ^ state[7] ^ (state[0] & state[3]) ^ (state[2] & state[9]) ^ 1
        return (fb,) + state[:11]

    payload = encode_tbool2(12, _nl12)
    transport = DeterministicFileVisorTransport(payload)

    def public_resolver(host, port, type):
        return [(None, None, None, None, ("93.184.216.34", port))]

    remote = RemoteHTTPSource(
        "https://example.test/nonlinear-12bit.tbool2",
        allowed_hosts={"example.test"},
        transport=transport,
        resolver=public_resolver,
        budget=ResourceBudget(max_requests=256),
    )
    envelope = synthesize_boolean_anf_source_adaptive(
        remote,
        "fixture://filevisor-to-intelligent-emulation/nonlinear-12bit.tbool2",
        degree_ladder=(1, 2),
        heldout_challenges=16,
    )

    verified = validate_boolean_evidence(envelope)
    assert verified["dimension"] == 12
    assert verified["domain_size"] == 4096
    assert envelope["search"]["max_degree"] == 2
    assert envelope["search"]["bytes_transferred"] < 250  # < 3% of 8,204-byte table

    genome = boolean_evidence_to_genome(envelope)
    system = compile_genome(genome)
    samples = (
        (0,) * 12,
        (1,) * 12,
        (1, 0, 1, 1, 0, 1, 0, 1, 0, 1, 0, 1),
        (0, 1, 1, 0, 1, 0, 0, 1, 1, 1, 0, 0),
    )
    for sample in samples:
        result = execute_step(
            system, EmulatedState.initial(system), "evaluate",
            {f"x{i}": sample[i] for i in range(12)},
        )
        assert result.receipt.committed
        assert tuple(result.state.data["outputs"]) == _nl12(sample)

    assert all("Range" in item[1] for item in transport.requests[1:])
    assert all(item[1].get("If-Match") == '"fixture-strong-revision-1"'
               for item in transport.requests[1:])

    # Emit a portable, source-pinned receipt only when the CI workflow requests it.
    # The receipt records the exact producer/consumer evidence without treating
    # the synthetic HTTP fixture as a live external-source attestation.
    receipt_path = os.environ.get("TEMP_ANF_BRIDGE_RECEIPT")
    if receipt_path:
        receipt = {
            "schema": "kier73.cross-repo-capability-receipt.v1",
            "capability_id": "tempsynth.boolean_anf_to_intelligent_emulation_genome",
            "source": {
                "repository": "Kier73/temp",
                "commit": os.environ.get("TEMP_SYNTHESIS_COMMIT"),
                "schema": envelope["schema"],
                "source_revision": envelope["source"]["revision"],
                "revision_strength": envelope["source"]["revision_strength"],
                "address_fingerprint": verified["source_address_fingerprint"],
                "model_fingerprint": verified["model_fingerprint"],
                "envelope_fingerprint": envelope["envelope_fingerprint"],
                "payload_sha256": sha256(payload).hexdigest(),
                "payload_bytes": len(payload),
            },
            "consumer": {
                "repository": "Kier73/Intelligent-Emulation",
                "operation": "boolean_evidence_to_genome",
                "dimension": verified["dimension"],
                "domain_size": verified["domain_size"],
                "genome_system_id": genome.system_id,
            },
            "execution": {
                "verified_samples": len(samples),
                "committed": True,
                "source_range_reads": remote.range_read_count,
                "http_requests": len(transport.requests),
                "if_match_on_every_range": all(
                    item[1].get("If-Match") == '"fixture-strong-revision-1"'
                    for item in transport.requests[1:]
                ),
            },
            "verification": {
                "heldout_passed": envelope["verification"]["heldout_passed"],
                "heldout_count": verified["heldout_count"],
                "max_degree": envelope["search"]["max_degree"],
                "bytes_transferred": envelope["search"]["bytes_transferred"],
                "transfer_compression_milli": envelope["search"]["transfer_compression_milli"],
                "independent_genome_execution": True,
            },
            "limitations": [
                "The source is a deterministic synthetic TBOOL2 fixture transported through FileVisor's real HTTP range parser.",
                "Held-out checks are finite and do not prove behavior outside the declared ANF degree class.",
                "The receipt is a CI artifact, not a cryptographic attestation of the GitHub runner."
            ]
        }
        path = Path(receipt_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(receipt, sort_keys=True, indent=2, allow_nan=False) + "\n",
            encoding="utf-8",
        )
