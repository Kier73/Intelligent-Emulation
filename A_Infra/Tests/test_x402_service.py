from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from virtual_layer_service import ServiceSettings, create_app


A_INFRA = Path(__file__).resolve().parents[1]


def _client(tmp_path: Path, monkeypatch) -> TestClient:
    # Math: pricing makes vector_add a paid test coordinate while the service
    # state root remains isolated, so payment and usage ledgers cannot leak.
    monkeypatch.setenv("VL_X402_PRICE_TABLE", json.dumps({"emulation.vector_add_i64": "$0.001"}))
    monkeypatch.setenv("VL_X402_ENABLE_DEV_PAY", "1")
    settings = ServiceSettings(
        root=A_INFRA,
        state_root=tmp_path / "state",
        unit_price_usd=0.01,
        public_base_url="https://vl.example.test",
    )
    return TestClient(create_app(settings))


def test_x402_manifest_advertises_paid_agent_market_resources(tmp_path: Path, monkeypatch) -> None:
    client = _client(tmp_path, monkeypatch)
    index = client.get("/").json()
    manifest = client.get("/v1/x402/manifest").json()

    assert index["routes"]["x402_manifest"] == "/v1/x402/manifest"
    assert index["routes"]["public_endpoint_model"] == "/v1/public-endpoint-model"
    assert index["billing"]["x402"]["payment_required_header"] == "PAYMENT-REQUIRED"
    assert manifest["schema"] == "intelligent_emulation.x402_marketplace.v1"
    assert manifest["x402Version"] == 2
    assert manifest["headers"]["payment_signature"] == "PAYMENT-SIGNATURE"
    assert manifest["routes"]["public_endpoint_model"] == "/v1/public-endpoint-model"
    assert any(resource["resource"].endswith("/v1/x402/call/emulation.vector_add_i64") for resource in manifest["resources"])
    assert any(resource["resource"].endswith("/v1/x402/call/fabric.distributed_agent_frame") for resource in manifest["resources"])
    assert any(resource["resource"].endswith("/v1/x402/call/compute.post_ground_navigate") for resource in manifest["resources"])
    assert any(resource["resource"].endswith("/v1/x402/call/compute.universal_frontier") for resource in manifest["resources"])
    assert any(resource["resource"].endswith("/v1/x402/call/training.closed_form_adapter") for resource in manifest["resources"])
    assert any(resource["resource"].endswith("/v1/x402/call/bitpredict.byte_trace_expand") for resource in manifest["resources"])
    assert any(resource["resource"].endswith("/v1/x402/call/compute.byte_task_runtime") for resource in manifest["resources"])
    assert any(resource["resource"].endswith("/v1/x402/call/benchmark.byte_task_runtime") for resource in manifest["resources"])
    assert any(resource["resource"].endswith("/v1/x402/call/wasm.invoke") for resource in manifest["resources"])
    assert any(resource["resource"].endswith("/v1/x402/call/chip.anf_compile") for resource in manifest["resources"])
    assert any(resource["resource"].endswith("/v1/x402/call/gpu.process_run") for resource in manifest["resources"])
    assert any(resource["resource"].endswith("/v1/x402/call/gpu.process_commit_mathbyte_state") for resource in manifest["resources"])
    assert any(resource["resource"].endswith("/v1/x402/call/procedural.proof_demo") for resource in manifest["resources"])
    assert any("bazaar" in resource.get("metadata", {}) for resource in manifest["resources"])
    byte_runtime = next(resource for resource in manifest["resources"] if resource["resource"].endswith("/v1/x402/call/compute.byte_task_runtime"))
    bazaar = byte_runtime["metadata"]["bazaar"]
    assert bazaar["category"] == "receipt_backed_compute"
    assert bazaar["agent_selection"]["proof_acceptance_rule"].startswith("Accept result only")
    assert bazaar["info"]["input"]["schema"]["type"] == "object"
    assert byte_runtime["proof_contract"]
    assert manifest["local_development"]["enabled"] is True
    public_model = client.get("/v1/public-endpoint-model").json()
    assert public_model["schema"] == "intelligent_emulation.virtual_layer_public_endpoint_model.v1"
    assert public_model["mathbyte_encoding"]["byte_profile"]["byte_length"] > 0


def test_public_endpoint_model_route_returns_operator_artifact(tmp_path: Path, monkeypatch) -> None:
    # Math: when the durable operator has written a model artifact, the service
    # route is the public projection of that exact model coordinate.
    model_path = tmp_path / "operator_model.json"
    model_path.write_text(
        json.dumps(
            {
                "schema": "intelligent_emulation.virtual_layer_public_endpoint_model.v1",
                "kind": "public_mathbyte_endpoint_model",
                "status": "ready_for_funded_payer_signature",
                "model_digest": "operator-model-digest",
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("VL_PUBLIC_ENDPOINT_MODEL_PATH", str(model_path))
    client = _client(tmp_path, monkeypatch)

    public_model = client.get("/v1/public-endpoint-model").json()

    assert public_model["model_digest"] == "operator-model-digest"


def test_x402_manifest_uses_receive_address_file_when_pay_to_env_missing(tmp_path: Path, monkeypatch) -> None:
    # Math: payTo discovery maps the public receive-address artifact into the
    # x402 requirement vector when the environment does not override it.
    monkeypatch.delenv("VL_X402_PAY_TO", raising=False)
    client = _client(tmp_path, monkeypatch)
    manifest = client.get("/v1/x402/manifest").json()
    accepts = [resource["accepts"][0] for resource in manifest["resources"] if resource["accepts"]]

    assert any(item["payTo"] == "0x51460A54743427D277F578D573abbab71464F845" for item in accepts)


def test_x402_paid_call_returns_402_then_accepts_payment_signature(tmp_path: Path, monkeypatch) -> None:
    client = _client(tmp_path, monkeypatch)
    payload = {"left": [1, 2], "right": [3, 4]}

    first = client.post("/v1/x402/call/emulation.vector_add_i64", json=payload)
    assert first.status_code == 402
    assert first.headers["X-Payment-Protocol"] == "x402"
    requirement = json.loads(first.headers["PAYMENT-REQUIRED"])
    invoice_id = requirement["invoiceId"]
    assert requirement["accepts"][0]["resource"] == "https://vl.example.test/v1/x402/call/emulation.vector_add_i64"
    assert "bazaar" in requirement["accepts"][0]["extensions"]
    assert "receipt.proof" in requirement["accepts"][0]["extensions"]["bazaar"]["proof"]["receipt_field"]
    amount = first.json()["detail"]["invoice"]["amount"]

    paid = client.post(
        "/v1/x402/dev/pay",
        json={"invoice_id": invoice_id, "amount": amount, "payer": "agent.test"},
    ).json()
    assert paid["status"] == 200
    assert paid["payment"]["invoiceId"] == invoice_id

    retry = client.post(
        "/v1/x402/call/emulation.vector_add_i64",
        json=payload,
        headers={"PAYMENT-SIGNATURE": paid["token"], "X-Request-ID": "x402-paid-vector"},
    )
    data = retry.json()
    payment_response = json.loads(retry.headers["PAYMENT-RESPONSE"])

    assert retry.status_code == 200
    assert data["status"] == "modeled"
    assert data["result"]["result"] == [4, 6]
    assert data["receipt"]["proof"]["proven"] is True
    assert data["x402_payment"]["invoice_id"] == invoice_id
    assert data["usage"]["request_id"] == "x402-paid-vector"
    assert payment_response["settled"] is True
    assert payment_response["invoiceId"] == invoice_id

    usage = client.get("/v1/metering/usage").json()
    assert usage["row_count"] == 1


def test_x402_dev_pay_is_disabled_for_public_production_origin(tmp_path: Path, monkeypatch) -> None:
    # Math: production readiness requires the local payment simulator edge to
    # be absent when the deployment is represented by a public origin.
    monkeypatch.setenv("VL_X402_PRICE_TABLE", json.dumps({"emulation.vector_add_i64": "$0.001"}))
    monkeypatch.delenv("VL_X402_ENABLE_DEV_PAY", raising=False)
    settings = ServiceSettings(
        root=A_INFRA,
        state_root=tmp_path / "state",
        unit_price_usd=0.01,
        public_base_url="https://virtual-layer.example",
    )
    client = TestClient(create_app(settings))

    manifest = client.get("/v1/x402/manifest").json()
    dev_pay = client.post("/v1/x402/dev/pay", json={})

    assert manifest["local_development"]["enabled"] is False
    assert "local_dev_pay" not in manifest["routes"]
    assert dev_pay.status_code == 404
