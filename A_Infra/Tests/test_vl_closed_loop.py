from __future__ import annotations

import sys
from pathlib import Path

from fastapi.testclient import TestClient


ROOT = Path(__file__).resolve().parents[2]
A_INFRA = ROOT / "A_Infra"
sys.path.insert(0, str(A_INFRA))

from agent_machine_api import AgentMachineAPI
from virtual_layer_service import ServiceSettings, create_app
from vl_closed_loop import closed_loop_improve


TASK = {
    "kind": "linear_seed_overlay",
    "inputs": [[0.0, 0.0], [1.0, 0.0], [0.0, 1.0], [1.0, 1.0]],
    "targets": [[0.0], [2.0], [3.0], [5.0]],
}


def test_closed_loop_improvement_reduces_failure_and_commits_state(tmp_path: Path) -> None:
    # Math: the target relation y=2x0+3x1 is exactly affine, so the VL seed
    # basis plus output bias should reduce the zero-origin MSE.
    result = closed_loop_improve(tmp_path / "state", {"task": TASK, "seed_dim": 16, "label": "unit"})

    assert result["status"] == "improved"
    assert result["verification"]["candidate_loss"] < result["failure"]["baseline_loss"]
    assert result["verification"]["accepted"] is True
    assert result["change"]["overlay_digest"]
    assert Path(result["state_receipt"]["journal_path"]).exists()


def test_closed_loop_classification_seed_overlay_is_verified(tmp_path: Path) -> None:
    # Math: OR is linearly separable, so simplex logits from the seed overlay
    # should increase class accuracy over the zero-logit baseline.
    task = {
        "kind": "classification_seed_overlay",
        "inputs": [[0.0, 0.0], [1.0, 0.0], [0.0, 1.0], [1.0, 1.0]],
        "labels": [0, 1, 1, 1],
        "class_count": 2,
    }

    result = closed_loop_improve(tmp_path / "state", {"task": task, "seed_dim": 16, "label": "class-unit"})

    assert result["status"] == "improved"
    assert result["change"]["operation"] == "classification_seed_solve"
    assert result["verification"]["candidate_accuracy"] > result["failure"]["baseline_accuracy"]
    assert result["materialized"]["predictions"] == [0, 1, 1, 1]


def test_closed_loop_byte_transition_overlay_materializes_emulator(tmp_path: Path) -> None:
    # Math: a repeated ABAB byte chain has deterministic first-order transition
    # rows A->B and B->A, so the materialized table predicts every target byte.
    task = {"kind": "byte_transition_overlay", "sequence": [65, 66, 65, 66, 65, 66]}

    result = closed_loop_improve(tmp_path / "state", {"task": task, "label": "byte-unit"})

    assert result["status"] == "improved"
    assert result["change"]["operation"] == "byte_transition_argmax"
    assert result["verification"]["candidate_accuracy"] == 1.0
    assert result["materialized"]["predictions"] == [66, 65, 66, 65, 66]


def test_agent_api_closed_loop_capability_returns_proof(tmp_path: Path) -> None:
    # Math: API proof succeeds when the exact and navigated projections share
    # the same improvement and state-entry digest coordinates.
    api = AgentMachineAPI(root=A_INFRA, state_root=tmp_path / "state")

    response = api.call("vl.closed_loop_improve", {"task": TASK, "seed_dim": 16, "label": "api-unit"})

    assert response["status"] == "modeled"
    assert response["receipt"]["proof"]["proven"] is True
    assert response["result"]["verification"]["accepted"] is True
    assert response["result"]["state_receipt"]["journal_length"] == 1


def test_service_closed_loop_route_is_machine_readable(tmp_path: Path) -> None:
    # Math: the HTTP route is a thin projection of the same capability into the
    # service usage ledger, preserving the improvement receipt.
    settings = ServiceSettings(root=A_INFRA, state_root=tmp_path / "state")
    client = TestClient(create_app(settings))

    response = client.post("/v1/vl/closed-loop/improve", json={"task": TASK, "seed_dim": 16, "label": "route-unit"}).json()

    assert response["status"] == "modeled"
    assert response["result"]["status"] == "improved"
    assert response["result"]["verification"]["candidate_loss"] < response["result"]["failure"]["baseline_loss"]
    assert response["usage"]["capability_id"] == "vl.closed_loop_improve"
