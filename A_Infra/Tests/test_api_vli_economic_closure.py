from __future__ import annotations

import json
import sys
from pathlib import Path

from fastapi.testclient import TestClient


A_INFRA = Path(__file__).resolve().parents[1]
WORKSPACE = A_INFRA.parent
if str(A_INFRA) not in sys.path:
    sys.path.insert(0, str(A_INFRA))

from agent_machine_api import AgentMachineAPI
from api_vli_economic_closure import build_api_vli_economic_closure
from funding_operations import build_agent_buyer_packet, build_saleable_capability_catalog
from virtual_layer_service import ServiceSettings, create_app, service_manifest, x402_default_pricing_catalog


def test_api_vli_economic_closure_maps_byte_lm_without_fake_revenue(tmp_path: Path) -> None:
    # Math: with no external settled event, the closure predicate is false even
    # when the byte-LM, reservoir, MathByte, CPU, RAI, and x402 support basis is present.
    summary = build_api_vli_economic_closure(
        workspace=WORKSPACE,
        output_root=tmp_path / "closure",
        payload={},
    )
    loop = summary["first_value_loop"]
    byte_lm = summary["byte_lm_architecture"]

    assert summary["status"] == "mapped"
    assert summary["economic_closure_claimed"] is False
    assert loop["economic_closure_achieved"] is False
    assert "missing_durable_public_https_origin" in loop["blockers"]
    assert "missing_external_funded_payment_signature_and_settlement" in loop["blockers"]
    assert byte_lm["trained_byte_lm_code_present"] is True
    assert byte_lm["reservoir_core_present"] is True
    assert byte_lm["procedural_transformer_present"] is True
    assert byte_lm["mathbyte_10t_present"] is True
    assert byte_lm["cpu_bitpredict_rai_present"] is True
    assert all(value is False for value in summary["policy"].values())
    assert summary["evidence_digest"]
    assert Path(summary["summary_path"]).exists()


def test_api_vli_economic_closure_predicate_requires_public_https_and_settlement(tmp_path: Path) -> None:
    # Math: first value closure is exists(e) where e is external, valid,
    # settled, and amount(e)>0, intersected with durable public HTTPS readiness.
    summary = build_api_vli_economic_closure(
        workspace=WORKSPACE,
        output_root=tmp_path / "closure",
        payload={
            "public_base_url": "https://vl.example.test",
            "payment_events": [{"external": True, "valid": True, "settled": True, "amount_atomic": 1}],
        },
    )
    loop = summary["first_value_loop"]

    assert summary["economic_closure_claimed"] is True
    assert loop["economic_closure_achieved"] is True
    assert loop["closure_level"] == "level_5_primitive_metabolism"
    assert loop["external_settlement_count"] == 1
    assert loop["blockers"] == []


def test_agent_machine_exposes_api_vli_economic_closure_receipt(tmp_path: Path) -> None:
    # Math: AgentMachine proves exact=navigated over the closure digest
    # projection; proof true means the map is coherent, not that money arrived.
    api = AgentMachineAPI(root=A_INFRA, state_root=tmp_path / "agent_state")
    capability_ids = {item["capability_id"] for item in api.discover()["capabilities"]}

    result = api.call(
        "api_vli.economic_closure",
        {"workspace": str(WORKSPACE), "output_root": str(tmp_path / "api_closure")},
    )

    assert "api_vli.economic_closure" in capability_ids
    assert result["result"]["status"] == "mapped"
    assert result["result"]["economic_closure_claimed"] is False
    assert result["receipt"]["proof"]["proven"] is True
    assert result["receipt"]["proof"]["digest_match"] is True
    assert result["receipt"]["proof"]["exact_digest"] == result["receipt"]["proof"]["navigated_digest"]


def test_api_vli_economic_closure_is_x402_payable(tmp_path: Path, monkeypatch) -> None:
    # Math: x402 composes payment verification V with capability call C; a
    # valid local-dev token unlocks C while preserving the no-revenue blocker.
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
        if item["resource"].endswith("/v1/x402/call/api_vli.economic_closure")
    )
    payload = {"workspace": str(WORKSPACE), "output_root": str(tmp_path / "paid_closure")}

    first = client.post("/v1/x402/call/api_vli.economic_closure", json=payload)
    requirement = json.loads(first.headers["PAYMENT-REQUIRED"])
    paid = client.post(
        "/v1/x402/dev/pay",
        json={"invoice_id": requirement["invoiceId"], "amount": first.json()["detail"]["invoice"]["amount"]},
    ).json()
    retry = client.post(
        "/v1/x402/call/api_vli.economic_closure",
        json=payload,
        headers={"PAYMENT-SIGNATURE": paid["token"]},
    )
    data = retry.json()

    assert manifest["routes"]["api_vli_economic_closure"] == "/v1/call/api_vli.economic_closure"
    assert x402_default_pricing_catalog()["api_vli.economic_closure"] == "$0.008"
    assert resource["price"] == "$0.008"
    assert resource["metadata"]["bazaar"]["capability_id"] == "api_vli.economic_closure"
    assert first.status_code == 402
    assert retry.status_code == 200
    assert data["receipt"]["proof"]["proven"] is True
    assert data["result"]["economic_closure_claimed"] is False


def test_funding_packet_lists_api_vli_economic_closure_route(tmp_path: Path) -> None:
    # Math: the funding packet projects the payable capability intersection
    # P cap A into buyer-visible routes without exposing signing authority.
    catalog = build_saleable_capability_catalog(WORKSPACE, max_items=8)
    packet = build_agent_buyer_packet(
        project_root=WORKSPACE,
        evidence={},
        receive_address={"address": "0x0000000000000000000000000000000000000001", "network": "eip155:8453"},
        channels=[],
    )
    ids = {item["capability_id"] for item in catalog}

    assert "api_vli.economic_closure" in ids
    assert packet["routes"]["api_vli_economic_closure"] == "/v1/call/api_vli.economic_closure"
