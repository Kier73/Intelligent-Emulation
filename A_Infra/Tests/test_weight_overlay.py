from __future__ import annotations

import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient


ROOT = Path(__file__).resolve().parents[2]
A_INFRA = ROOT / "A_Infra"
sys.path.insert(0, str(A_INFRA))

from agent_machine_api import AgentMachineAPI
from virtual_layer_service import ServiceSettings, create_app
from weight_byte_overlay import apply_weight_overlay, inspect_checkpoint, plan_weight_overlay


torch = pytest.importorskip("torch")


def _checkpoint(path: Path) -> Path:
    # Math: the checkpoint is a finite tensor map with one weight matrix and one
    # bias vector, small enough for exact overlay verification in tests.
    torch.save(
        {
            "model": {
                "linear.weight": torch.arange(6, dtype=torch.float32).reshape(2, 3),
                "linear.bias": torch.zeros(2, dtype=torch.float32),
            }
        },
        path,
    )
    return path


def test_weight_overlay_plans_and_materializes_sparse_tensor_delta(tmp_path: Path) -> None:
    source = _checkpoint(tmp_path / "source.pth")
    output = tmp_path / "target.pth"
    deltas = [{"tensor_name": "linear.weight", "op": "add", "indices": [0, 3], "values": [0.5, -1.0]}]

    manifest = inspect_checkpoint(source)
    overlay = plan_weight_overlay(source, deltas=deltas, label="unit-test")
    result = apply_weight_overlay(source, overlay=overlay, output_path=output)

    source_state = torch.load(source, map_location="cpu", weights_only=False)["model"]
    target_state = torch.load(output, map_location="cpu", weights_only=False)["model"]

    assert manifest["parameter_count"] == 8
    assert overlay["touched_tensors"] == ["linear.weight"]
    assert result["verification"]["base_changed"] is True
    assert float(source_state["linear.weight"].reshape(-1)[0]) == 0.0
    assert float(target_state["linear.weight"].reshape(-1)[0]) == 0.5
    assert float(target_state["linear.weight"].reshape(-1)[3]) == 2.0


def test_agent_api_weight_overlay_flare_round_trip(tmp_path: Path) -> None:
    source = _checkpoint(tmp_path / "source.pth")
    api = AgentMachineAPI(root=A_INFRA, state_root=tmp_path / "state")
    flare = {
        "tensor_name": "linear.weight",
        "start": 0,
        "length": 3,
        "amplitude": 0.001,
        "error_signal": 0.5,
        "codon_chain": ["wt", "ld", "mf"],
        "seed": "test",
    }

    plan = api.call("weights.overlay_plan", {"checkpoint_path": str(source), "flare": flare})
    applied = api.call("weights.overlay_apply", {"checkpoint_path": str(source), "overlay": plan["result"]})

    assert plan["status"] == "modeled"
    assert plan["receipt"]["proof"]["proven"] is True
    assert applied["status"] == "modeled"
    assert Path(applied["result"]["output_path"]).exists()
    assert applied["result"]["verification"]["target_exists"] is True


def test_weight_overlay_service_routes(tmp_path: Path) -> None:
    source = _checkpoint(tmp_path / "source.pth")
    settings = ServiceSettings(root=A_INFRA, state_root=tmp_path / "state")
    client = TestClient(create_app(settings))

    response = client.post("/v1/weights/inspect", json={"checkpoint_path": str(source), "max_tensors": 1}).json()

    assert response["status"] == "modeled"
    assert response["result"]["tensor_count"] == 2
    assert response["result"]["shown_count"] == 1
    assert response["receipt"]["proof"]["proven"] is True


def test_vl_flare_linear_generates_adaptive_weight_and_delta() -> None:
    from vl_flare import VLFlareLinear

    layer = VLFlareLinear(3, 2, seed_dim=4, field_id="test.flare")
    x = torch.ones(5, 3)

    y1 = layer(x)
    y2 = layer(x)
    delta = layer.overlay_delta("linear.weight", start=0, length=4, amplitude=0.01)
    summary = layer.summary()

    assert tuple(y1.shape) == (5, 2)
    assert torch.allclose(y1, y2)
    assert delta["tensor_name"] == "linear.weight"
    assert len(delta["values"]) == 4
    assert summary["adaptive_parameter_count"] < summary["dense_parameter_equivalent"]


def test_vl_flare_byte_language_model_runs_causal_generation() -> None:
    from vl_flare import VLFlareByteLanguageModel

    torch.manual_seed(7)
    model = VLFlareByteLanguageModel(vocab_size=16, d_model=8, n_layers=2, n_heads=2, hidden_dim=16, seed_dim=4)
    token_ids = torch.tensor([[1, 2, 3]], dtype=torch.long)

    logits1, kvs = model(token_ids)
    logits2, _ = model(token_ids)
    generated = model.generate(token_ids, max_new_tokens=2)
    summary = model.summary()

    assert tuple(logits1.shape) == (1, 3, 16)
    assert torch.allclose(logits1, logits2)
    assert len(kvs) == 2
    assert tuple(generated.shape) == (1, 5)
    assert int(generated.max()) < 16
    assert summary["adaptive_parameter_count"] < summary["dense_parameter_equivalent"]
