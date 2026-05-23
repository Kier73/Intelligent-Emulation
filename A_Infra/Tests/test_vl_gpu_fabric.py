from __future__ import annotations

"""Tests for the Virtual Layer GPU fabric.

Math: the fabric is valid when a compact field law generates GPU twins,
schedules a grounded kernel, and commits a loss-reducing 10T overlay.
"""

import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from agent_machine_api import AgentMachineAPI
from vl_gpu_fabric import build_gpu_fabric_field, gpu_twin_at, gpu_twin_window, plan_law_kernel, run_vl_gpu_fabric_proof


def test_gpu_twin_field_is_coordinate_stable() -> None:
    """Twin generation should be O(1) and deterministic by field digest/id."""
    field = build_gpu_fabric_field(profile="smoke", gpu_count=128)
    first = gpu_twin_at(field, 7)
    second = gpu_twin_at(field, 7)
    window = gpu_twin_window(field, start=4, limit=4)

    assert first == second
    assert first["gpu_id"] == 7
    assert len(window["twins"]) == 4
    assert window["twins"][3]["gpu_id"] == 7


def test_law_kernel_schedule_maps_tiles_to_field() -> None:
    """Tile t must map to gpu_id=t mod gpu_count."""
    field = build_gpu_fabric_field(profile="smoke", gpu_count=16)
    schedule = plan_law_kernel(field, kernel_name="affine_vector_add_i64", total_items=10_000, tile_items=512)

    assert schedule["tile_count"] == 20
    assert schedule["active_gpu_count"] == 16
    for assignment in schedule["sample_assignments"]:
        assert assignment["gpu_id"] == assignment["tile_id"] % 16
        assert assignment["twin_digest"]


def test_vl_gpu_fabric_smoke_proof(tmp_path: Path) -> None:
    """Fabric proof should build field, ground kernel, and reduce overlay loss."""
    summary = run_vl_gpu_fabric_proof(
        ROOT,
        profile="smoke",
        gpu_count=256,
        kernel_length=1_000_000,
        model_super_shards=2,
        output_root=tmp_path / "fabric",
        state_root=tmp_path / "state",
    )

    assert summary["failed_count"] == 0
    assert summary["field"]["gpu_count"] == 256
    assert summary["ground"]["passed"] is True
    assert summary["schedule"]["tile_count"] > 0
    assert summary["training"]["loss"]["after"] < summary["training"]["loss"]["baseline"]
    assert summary["training"]["commit"]["entry_digest"]
    assert summary["training"]["superfield"]["total_virtual_parameters"] >= 20_000_000_000_000
    assert Path(summary["summary_path"]).exists()


def test_agent_api_exposes_gpu_fabric(tmp_path: Path) -> None:
    """Agent API should expose fabric.gpu_field as a receipt-bearing route."""
    api = AgentMachineAPI(root=ROOT, state_root=tmp_path / "agent_state")
    ids = {item["capability_id"] for item in api.discover()["capabilities"]}
    assert "fabric.gpu_field" in ids

    result = api.call(
        "fabric.gpu_field",
        {
            "profile": "smoke",
            "gpu_count": 128,
            "kernel_length": 100_000,
            "model_super_shards": 1,
            "output_root": str(tmp_path / "api_fabric"),
            "state_root": str(tmp_path / "api_state"),
        },
    )

    assert result["status"] == "modeled"
    assert result["receipt"]["proof"]["proven"] is True
    assert result["result"]["failed_count"] == 0
    assert result["result"]["training"]["loss"]["after"] < result["result"]["training"]["loss"]["baseline"]
