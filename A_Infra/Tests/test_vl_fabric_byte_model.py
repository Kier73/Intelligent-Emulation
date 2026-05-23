from __future__ import annotations

"""Tests for fabric-specialized ByteModels.

Math: GPU, CPU, and RAM fabric traces become dense byte strings; a useful
ByteModel must decode packets, reduce held-out byte entropy, and persist a
receipt-bearing MathByte commit.
"""

import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from agent_machine_api import AgentMachineAPI
from virtual_layer_service import ServiceSettings, service_manifest
from vl_fabric_byte_model import (
    decode_packet,
    encode_packet,
    generate_system_packets,
    predict_next_bytes,
    score_packets_with_adapter,
    train_fabric_byte_models,
    train_ngram_byte_model,
    validate_packets,
)


def test_dense_io_packet_codec_roundtrips() -> None:
    """Binary packet decode should invert encode and verify the checksum."""
    payload = b"abc123"
    packet = encode_packet("vlgpu", "gpu_vector_add_i64", 7, payload)
    decoded = decode_packet(packet)

    assert decoded["system"] == "vlgpu"
    assert decoded["op"] == "gpu_vector_add_i64"
    assert decoded["sequence"] == 7
    assert decoded["payload"] == payload
    assert decoded["checksum_valid"] is True


def test_system_packet_corpus_covers_gpu_cpu_ram() -> None:
    """Trace generation should produce checksum-valid corpora for each fabric."""
    packets = []
    for system in ("vlgpu", "vlcpu", "vlram"):
        system_packets = generate_system_packets(system, count=8)
        packets.extend(system_packets)
        assert decode_packet(system_packets[0])["system"] == system

    validation = validate_packets(packets)
    assert validation["all_checksums_valid"] is True
    assert validation["system_counts"] == {"vlcpu": 8, "vlgpu": 8, "vlram": 8}
    assert "gpu_ntt8_i64" in validation["op_counts"]
    assert "gpu_attention_prefill_i64" in validation["op_counts"]
    assert "cpu_syscall_digest" in validation["op_counts"]
    assert "cpu_branch_trace" in validation["op_counts"]
    assert "ram_rle_compress" in validation["op_counts"]
    assert "ram_memcopy_digest" in validation["op_counts"]
    assert validation["packet_bytes"] > 0


def test_ngram_adapter_improves_and_predicts_bytes() -> None:
    """Trained adapters should beat uniform 8 bits/byte on held-out packets."""
    packets = generate_system_packets("vlgpu", count=16)
    adapter = train_ngram_byte_model(packets, context_width=3, alpha=0.25)
    score = score_packets_with_adapter(adapter, [packets[-1]])
    predictions = predict_next_bytes(adapter, packets[0][:16], top_k=4)

    assert adapter["passed"] is True
    assert adapter["trained_bits_per_byte"] < adapter["baseline_bits_per_byte"]
    assert adapter["context_rows"]
    assert score["beats_uniform_baseline"] is True
    assert len(predictions) == 4
    assert all(0 <= item["byte"] <= 255 for item in predictions)


def test_fabric_bytemodel_smoke_proof_persists_artifacts(tmp_path: Path) -> None:
    """Full proof should train three ByteModels and commit MathByte state."""
    summary = train_fabric_byte_models(
        ROOT,
        profile="smoke",
        traces_per_system=8,
        super_shards=1,
        output_root=tmp_path / "fabric_bytemodel",
        state_root=tmp_path / "state",
    )

    assert summary["failed_count"] == 0
    assert [item["name"] for item in summary["models"]] == ["vlGPU-ByteModel", "vlCPU-ByteModel", "VL_RAM-ByteModel"]
    assert summary["commit"]["entry_digest"]
    assert summary["total_virtual_parameters"] >= 10_000_000_000_000
    for model in summary["models"]:
        assert model["adapter"]["trained_bits_per_byte"] < 8.0
        assert Path(model["artifact"]["corpus_path"]).exists()
        assert Path(model["artifact"]["model_path"]).exists()
        assert model["interactable_probe"]["next_byte_predictions"]


def test_agent_api_exposes_fabric_bytemodel(tmp_path: Path) -> None:
    """Agent API should expose bytemodel.fabric_specialize with a proof receipt."""
    api = AgentMachineAPI(root=ROOT, state_root=tmp_path / "agent_state")
    ids = {item["capability_id"] for item in api.discover()["capabilities"]}
    assert "bytemodel.fabric_specialize" in ids

    result = api.call(
        "bytemodel.fabric_specialize",
        {
            "profile": "smoke",
            "traces_per_system": 8,
            "super_shards": 1,
            "output_root": str(tmp_path / "api_bytemodel"),
            "state_root": str(tmp_path / "api_state"),
        },
    )

    assert result["status"] == "modeled"
    assert result["receipt"]["proof"]["proven"] is True
    assert result["result"]["failed_count"] == 0
    assert result["result"]["evidence"]["adapter_digests"]


def test_service_manifest_exposes_fabric_bytemodel_route(tmp_path: Path) -> None:
    """HTTP agent manifest should advertise the ByteModel specialization route."""
    settings = ServiceSettings(root=ROOT, state_root=tmp_path / "state")
    manifest = service_manifest(settings)

    assert manifest["routes"]["fabric_bytemodel_specialize"] == "/v1/call/bytemodel.fabric_specialize"
