from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

from fastapi.testclient import TestClient

from agent_machine_api import AgentMachineAPI
from api_vli_bridge import API_VLI_SOURCE_FILES, build_api_vli_bridge
from virtual_layer_service import ServiceSettings, create_app, service_manifest, x402_default_pricing_catalog


A_INFRA = Path(__file__).resolve().parents[1]
WORKSPACE = A_INFRA.parent
if str(WORKSPACE) not in sys.path:
    sys.path.insert(0, str(WORKSPACE))

from API_VLI.Interstice import FullObservation, HTTPObservation, ReservoirCore, ReservoirMatrix


def _fake_api_vli_project(tmp_path: Path) -> Path:
    # Math: the fixture copies only the API_VLI source surface S into a temp
    # project coordinate, preserving checksums while isolating generated state.
    project = tmp_path / "api_vli_project"
    source_root = project / "API_VLI"
    source_root.mkdir(parents=True)
    (project / "A_Infra" / "distribution").mkdir(parents=True)
    for name in API_VLI_SOURCE_FILES:
        shutil.copyfile(WORKSPACE / "API_VLI" / name, source_root / name)
    return project


def test_api_vli_bridge_models_graph_finance_and_side_effect_policy(tmp_path: Path) -> None:
    # Math: default schemas form a bipartite API-field graph with shared-field
    # wormholes; all live membrane coordinates remain Boolean false.
    project = _fake_api_vli_project(tmp_path)

    summary = build_api_vli_bridge(
        workspace=project,
        output_root=tmp_path / "bridge_out",
        payload={
            "intent": "proof_digest",
            "from_fields": ["capability_id", "timestamp"],
            "public_base_url": "https://vl.example.test",
        },
    )

    assert summary["status"] == "modeled"
    assert summary["field_graph_nodes"] > 0
    assert summary["wormhole_count"] >= 2
    assert summary["evidence_digest"]
    assert summary["reservoir_contract"]["update_law"] == "x[t] = tanh(W_in*u[t] + W_res*x[t-1])"
    assert summary["reservoir_contract"]["state_bytes"] == 256
    assert all(item["present"] for item in summary["source_surface"])
    assert "api_vli_x402_field_map" in {item["channel_id"] for item in summary["financial_channels"]}
    assert summary["policy"]["live_network_attempted"] is False
    assert summary["policy"]["account_creation_attempted"] is False
    assert summary["policy"]["publication_attempted"] is False
    assert summary["policy"]["spend_trade_or_key_export_attempted"] is False
    assert Path(summary["summary_path"]).exists()
    assert Path(summary["distribution_path"]).exists()


def test_agent_machine_api_exposes_api_vli_field_map_receipt(tmp_path: Path) -> None:
    # Math: the AgentMachine receipt proves exact=navigated over the bridge
    # digest projection rather than over mutable crawler side effects.
    project = _fake_api_vli_project(tmp_path)
    api = AgentMachineAPI(root=A_INFRA, state_root=tmp_path / "agent_state")

    result = api.call(
        "api_vli.field_map",
        {
            "workspace": str(project),
            "output_root": str(tmp_path / "agent_bridge_out"),
            "public_base_url": "https://vl.example.test",
            "intent": "proof_digest",
        },
    )

    capability_ids = {item["capability_id"] for item in api.discover()["capabilities"]}
    assert "api_vli.field_map" in capability_ids
    assert result["status"] == "modeled"
    assert result["receipt"]["proof"]["proven"] is True
    assert result["receipt"]["proof"]["digest_match"] is True
    assert result["result"]["field_graph_nodes"] > 0
    assert "api_vli_x402_field_map" in {
        item["channel_id"] for item in result["result"]["financial_channels"]
    }
    assert result["result"]["reservoir_contract"]["default_state_encoding"] == "little_endian_int16_quantized_tanh_state"


def test_reservoir_core_recurrence_byte_drain_and_action_decode() -> None:
    # Math: repeated equal inputs must still produce a different second byte
    # state when W_res*x[t-1] contributes recurrent memory.
    obs = FullObservation(url="https://api.example.test", session_id="unit")
    obs.http = HTTPObservation(status=200, latency_ms=12.0, response_size_b=512, strict_transport=True)
    obs.content.content_entropy = 4.0
    vector = obs.to_reservoir_vector()
    core = ReservoirCore(state_dim=16, spectral_radius=0.72, sparsity=0.25, seed="unit-reservoir")

    first = core.step(vector)
    second = core.step(vector)
    action = core.bytes_to_action(
        second,
        candidate_urls=["https://a.example", "https://b.example"],
        candidate_fields=["proof_digest", "price"],
    )
    matrix = ReservoirMatrix()
    matrix.add(obs)
    driven = matrix.drive_core(ReservoirCore(state_dim=8, seed="matrix-drive"))

    assert len(first) == 32
    assert len(second) == 32
    assert first != second
    assert core.recurrent_row_l1_max <= 0.720000000001
    assert core.drain().startswith(b"RVCR")
    assert len(ReservoirCore.observation_token(obs)) == 32
    assert action["next_urls"][0] in {"https://a.example", "https://b.example"}
    assert action["intent"] in {"proof_digest", "price"}
    assert len(driven) == 1
    assert len(driven[0]) == 16


def test_api_vli_field_map_is_x402_payable(tmp_path: Path, monkeypatch) -> None:
    # Math: the paid route composes payment verification V with capability
    # evaluation B, so a valid local-dev token unlocks the same receipt proof.
    project = _fake_api_vli_project(tmp_path)
    monkeypatch.delenv("VL_X402_PRICE_TABLE", raising=False)
    monkeypatch.setenv("VL_X402_ENABLE_DEV_PAY", "1")
    settings = ServiceSettings(
        root=A_INFRA,
        state_root=tmp_path / "service_state",
        unit_price_usd=0.01,
        public_base_url="https://vl.example.test",
    )
    manifest = service_manifest(settings)
    client = TestClient(create_app(settings))

    x402_manifest = client.get("/v1/x402/manifest").json()
    resource = next(
        item
        for item in x402_manifest["resources"]
        if item["resource"].endswith("/v1/x402/call/api_vli.field_map")
    )
    payload = {
        "workspace": str(project),
        "output_root": str(tmp_path / "paid_bridge_out"),
        "public_base_url": "https://vl.example.test",
        "intent": "proof_digest",
    }

    first = client.post("/v1/x402/call/api_vli.field_map", json=payload)
    requirement = json.loads(first.headers["PAYMENT-REQUIRED"])
    paid = client.post(
        "/v1/x402/dev/pay",
        json={"invoice_id": requirement["invoiceId"], "amount": first.json()["detail"]["invoice"]["amount"]},
    ).json()
    retry = client.post("/v1/x402/call/api_vli.field_map", json=payload, headers={"PAYMENT-SIGNATURE": paid["token"]})

    assert manifest["routes"]["api_vli_field_map"] == "/v1/call/api_vli.field_map"
    assert x402_default_pricing_catalog()["api_vli.field_map"] == "$0.006"
    assert resource["price"] == "$0.006"
    assert resource["metadata"]["bazaar"]["capability_id"] == "api_vli.field_map"
    assert first.status_code == 402
    assert retry.status_code == 200
    assert retry.json()["receipt"]["proof"]["proven"] is True
