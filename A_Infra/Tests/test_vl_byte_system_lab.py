from __future__ import annotations

"""Tests for the Byte System Lab.

Math: the lab is valid when every system card decodes checksum-valid byte
packets and the composed byte-agent fabric persists a 10T virtual field.
"""

import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from agent_machine_api import AgentMachineAPI
from virtual_layer_service import ServiceSettings, service_manifest
from vl_byte_agent_fabric import TEN_TRILLION_AGENTS
from vl_byte_system_lab import LAB_SYSTEMS, build_system_card, run_byte_system_lab
from vl_fabric_byte_model import decode_packet, generate_system_packets, validate_packets


def test_lab_packet_generators_cover_all_named_systems() -> None:
    """Every lab system should generate valid VLBM packets."""
    packets = []
    for system in LAB_SYSTEMS:
        system_packets = generate_system_packets(system, count=4)
        packets.extend(system_packets)
        decoded = decode_packet(system_packets[0])
        assert decoded["system"] == system
        assert decoded["checksum_valid"] is True

    validation = validate_packets(packets)
    assert validation["all_checksums_valid"] is True
    assert set(validation["system_counts"]) == set(LAB_SYSTEMS)


def test_byte_system_card_is_digest_bound() -> None:
    """A card should expose codec ops, packet proof, and a stable digest."""
    card = build_system_card("network_http", traces_per_system=6)

    assert card["system"] == "network_http"
    assert card["codec"]["ops"] == ["http_request_response", "http_header_route"]
    assert card["corpus"]["all_checksums_valid"] is True
    assert card["first_packet"]["checksum_valid"] is True
    assert card["card_digest"]


def test_byte_system_lab_smoke_persists_index_and_agents(tmp_path: Path) -> None:
    """The full lab should build all cards and persist a byte-agent fabric."""
    summary = run_byte_system_lab(
        ROOT,
        profile="smoke",
        systems=LAB_SYSTEMS,
        gpu_count=128,
        actual_agent_count=len(LAB_SYSTEMS),
        traces_per_system=8,
        super_shards=1,
        output_root=tmp_path / "byte_system_lab",
        state_root=tmp_path / "state",
    )

    assert summary["failed_count"] == 0
    assert len(summary["system_cards"]) == len(LAB_SYSTEMS)
    assert summary["byte_agent_fabric"]["failed_count"] == 0
    assert summary["evidence"]["virtual_agent_count"] >= TEN_TRILLION_AGENTS
    assert summary["evidence"]["total_virtual_parameters"] >= 10_000_000_000_000
    assert Path(summary["lab_index_path"]).exists()
    assert Path(summary["byte_agent_fabric"]["manifest_path"]).exists()
    assert summary["commit"]["entry_digest"]


def test_agent_api_and_service_manifest_expose_byte_system_lab(tmp_path: Path) -> None:
    """The lab should be callable through the agent API and advertised by HTTP."""
    api = AgentMachineAPI(root=ROOT, state_root=tmp_path / "agent_state")
    ids = {item["capability_id"] for item in api.discover()["capabilities"]}
    assert "byte.system_lab" in ids

    result = api.call(
        "byte.system_lab",
        {
            "profile": "smoke",
            "systems": "network_http,sqlite_page,wasm_call",
            "gpu_count": 32,
            "actual_agent_count": 3,
            "traces_per_system": 8,
            "super_shards": 1,
            "output_root": str(tmp_path / "api_lab"),
            "state_root": str(tmp_path / "api_state"),
        },
    )
    settings = ServiceSettings(root=ROOT, state_root=tmp_path / "service_state")
    manifest = service_manifest(settings)

    assert result["status"] == "modeled"
    assert result["receipt"]["proof"]["proven"] is True
    assert result["result"]["failed_count"] == 0
    assert result["result"]["systems"] == ["network_http", "sqlite_page", "wasm_call"]
    assert manifest["routes"]["byte_system_lab"] == "/v1/call/byte.system_lab"
