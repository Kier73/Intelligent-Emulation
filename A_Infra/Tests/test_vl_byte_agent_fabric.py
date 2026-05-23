from __future__ import annotations

"""Tests for the persisted byte-agent GPU fabric.

Math: a valid byte-agent field must schedule at least 10T virtual agents,
persist a finite replayable sample, and commit the field state to MathByte.
"""

import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from agent_machine_api import AgentMachineAPI
from virtual_layer_service import ServiceSettings, service_manifest
from vl_byte_agent_fabric import TEN_TRILLION_AGENTS, emulate_packet_with_agent, load_agent_artifact, run_byte_agent_fabric
from vl_fabric_byte_model import generate_system_packets


def test_byte_agent_field_persists_10t_virtual_agents(tmp_path: Path) -> None:
    """A compact sample should bind to a 10T virtual agent schedule."""
    summary = run_byte_agent_fabric(
        ROOT,
        profile="smoke",
        systems=("vlgpu", "vlcpu"),
        gpu_count=64,
        virtual_agent_count=TEN_TRILLION_AGENTS,
        actual_agent_count=6,
        traces_per_system=8,
        super_shards=1,
        output_root=tmp_path / "byte_agents",
        state_root=tmp_path / "state",
    )

    manifest_path = Path(summary["manifest_path"])
    assert summary["failed_count"] == 0
    assert summary["schedule"]["total_items"] == TEN_TRILLION_AGENTS
    assert summary["evidence"]["virtual_agent_count"] >= TEN_TRILLION_AGENTS
    assert summary["evidence"]["actual_agent_count"] == 6
    assert summary["evidence"]["total_virtual_parameters"] >= 10_000_000_000_000
    assert summary["agent_field_state"]["agent_field_digest"]
    assert summary["commit"]["entry_digest"]
    assert manifest_path.exists()
    assert len(manifest_path.read_text(encoding="utf-8").splitlines()) == 6


def test_persisted_byte_agent_reopens_and_emulates_packet(tmp_path: Path) -> None:
    """An agent artifact should reopen its adapter and score fresh bytes."""
    summary = run_byte_agent_fabric(
        ROOT,
        profile="smoke",
        systems=("vlram",),
        gpu_count=16,
        actual_agent_count=2,
        traces_per_system=8,
        super_shards=1,
        output_root=tmp_path / "byte_agents",
        state_root=tmp_path / "state",
    )
    agent = load_agent_artifact(summary["agents"][0]["agent_path"])
    packet = generate_system_packets("vlram", count=8)[-1]
    emulation = emulate_packet_with_agent(agent, packet)

    assert emulation["passed"] is True
    assert emulation["checksum_valid"] is True
    assert emulation["system_supported"] is True
    assert emulation["score"]["beats_uniform_baseline"] is True
    assert emulation["next_byte_predictions"]


def test_agent_api_and_service_manifest_expose_byte_agent_fabric(tmp_path: Path) -> None:
    """The byte-agent field should be callable through the agent/service API."""
    api = AgentMachineAPI(root=ROOT, state_root=tmp_path / "agent_state")
    ids = {item["capability_id"] for item in api.discover()["capabilities"]}
    assert "byteagent.fabric_field" in ids

    result = api.call(
        "byteagent.fabric_field",
        {
            "profile": "smoke",
            "systems": "vlgpu",
            "gpu_count": 16,
            "actual_agent_count": 3,
            "traces_per_system": 8,
            "super_shards": 1,
            "output_root": str(tmp_path / "api_byte_agents"),
            "state_root": str(tmp_path / "api_state"),
        },
    )
    settings = ServiceSettings(root=ROOT, state_root=tmp_path / "service_state")
    manifest = service_manifest(settings)

    assert result["status"] == "modeled"
    assert result["receipt"]["proof"]["proven"] is True
    assert result["result"]["failed_count"] == 0
    assert result["result"]["evidence"]["virtual_agent_count"] >= TEN_TRILLION_AGENTS
    assert manifest["routes"]["byte_agent_fabric"] == "/v1/call/byteagent.fabric_field"
