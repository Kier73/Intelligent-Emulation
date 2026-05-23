from __future__ import annotations

import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
A_INFRA = ROOT / "A_Infra"
sys.path.insert(0, str(A_INFRA))

from agent_machine_api import AgentMachineAPI
from training_acceleration import train_closed_form_adapter
from universal_compute_frontier import frontier_report
from virtual_layer_service import ServiceSettings, service_manifest


def test_frontier_separates_representation_from_speedup_claims() -> None:
    # Math: unclassified computation remains byte-representable, but the report
    # must not assign a universal acceleration theorem without a law.
    report = frontier_report({"operation": "unknown_black_box"})
    assessment = report["operation_assessment"]

    assert report["core_boundary"]["universal_representation"]
    assert "No system can guarantee faster execution" in report["core_boundary"]["not_claimed"]
    assert assessment["proof_status"] == "representable_not_accelerated"
    assert assessment["recommended_route"] == "representation_only"
    assert report["report_digest"]


def test_frontier_routes_affine_descriptor_to_post_ground_capability() -> None:
    # Math: affine descriptors with a target timestamp match the implemented
    # post-ground theorem f^(t-g)(f^g(x0))=f^t(x0).
    report = frontier_report({"operation": "repeated_add_mod", "increment": 3, "ground_timestamp": 32, "target_timestamp": 1000})
    assessment = report["operation_assessment"]

    assert assessment["theorem_class"] == "affine_byte_ring_post_ground"
    assert assessment["proof_status"] == "executable"
    assert assessment["recommended_route"] == "compute.post_ground_navigate"
    assert any(item["capability_id"] == "training.closed_form_adapter" for item in report["current_executable_classes"])


def test_closed_form_adapter_beats_gradient_replay_on_convex_linear_task() -> None:
    # Math: y=2x+3 is exactly in the adapter hypothesis class, so the normal
    # equation optimum has zero loss while short gradient replay has residual.
    summary = train_closed_form_adapter(
        {
            "features": [[0], [1], [2], [3], [4], [5]],
            "targets": [3, 5, 7, 9, 11, 13],
            "gradient_steps": 8,
            "learning_rate": 0.01,
        }
    )

    assert summary["status"] == "modeled"
    assert summary["proof"]["proven"] is True
    assert summary["closed_form"]["loss"] <= 1e-18
    assert summary["gradient_baseline"]["loss"] > summary["closed_form"]["loss"]
    assert summary["economics"]["iterative_steps_replaced"] == 7


def test_agent_api_and_service_manifest_expose_frontier_and_training(tmp_path: Path) -> None:
    # Math: theorem surfaces become useful to agents only when discovery,
    # receipt projection, and service routing expose the same capability ids.
    api = AgentMachineAPI(root=A_INFRA, state_root=tmp_path / "agent_state")
    ids = {item["capability_id"] for item in api.discover()["capabilities"]}
    frontier = api.call("compute.universal_frontier", {"operation": "linear_regression"})
    training = api.call(
        "training.closed_form_adapter",
        {"features": [[0], [1], [2]], "targets": [3, 5, 7], "gradient_steps": 4},
    )
    manifest = service_manifest(ServiceSettings(root=A_INFRA, state_root=tmp_path / "service_state"))

    assert "compute.universal_frontier" in ids
    assert "training.closed_form_adapter" in ids
    assert frontier["receipt"]["proof"]["proven"] is True
    assert training["receipt"]["proof"]["proven"] is True
    assert manifest["routes"]["universal_compute_frontier"] == "/v1/call/compute.universal_frontier"
    assert manifest["routes"]["training_closed_form_adapter"] == "/v1/call/training.closed_form_adapter"
