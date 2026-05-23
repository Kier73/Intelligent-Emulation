from __future__ import annotations

import json
import sys
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec


X402_ROOT = Path(__file__).resolve().parents[2] / "x402"
if str(X402_ROOT) not in sys.path:
    sys.path.insert(0, str(X402_ROOT))

from x402_gateway import X402Gateway


def _fixture_private_key_pem() -> str:
    # Math: an ephemeral signing scalar proves JWT generation without storing
    # or exposing any Coinbase account key material.
    private_key = ec.generate_private_key(ec.SECP256R1())
    return private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    ).decode("ascii")


def test_facilitator_mode_fails_closed_without_bearer() -> None:
    # Math: without facilitator auth, a production-mode payment cannot be
    # accepted by local JSON shape alone.
    gateway = X402Gateway(
        pricing_table={"emulation.vector_add_i64": "$0.001"},
        settlement_mode="facilitator",
        facilitator_bearer="",
        pay_to="0x0000000000000000000000000000000000000001",
    )
    payload = {"left": [1], "right": [2]}
    requirement = gateway.build_requirement("emulation.vector_add_i64", payload)
    payment_payload = {
        "x402Version": 2,
        "accepted": {"extra": {"invoiceId": requirement.invoice_id}},
        "payload": {"signature": "0x0"},
    }

    verification = gateway.verify_payment(json.dumps(payment_payload), "emulation.vector_add_i64", payload)

    assert verification["valid"] is False
    assert verification["reason"] == "missing_facilitator_auth"


def test_facilitator_mode_can_generate_bearer_from_cdp_key() -> None:
    # Math: when no constant bearer is supplied, the gateway maps the CDP
    # signing key to a fresh endpoint-bound JWT bearer.
    gateway = X402Gateway(
        pricing_table={"emulation.vector_add_i64": "$0.001"},
        settlement_mode="facilitator",
        cdp_key_name="organizations/test/apiKeys/key-1",
        cdp_private_key_pem=_fixture_private_key_pem(),
        pay_to="0x0000000000000000000000000000000000000001",
    )

    token = gateway._facilitator_bearer_for("/verify")

    assert len(token.split(".")) == 3


def test_facilitator_mode_requires_verify_and_settle(monkeypatch) -> None:
    # Math: production validity is the conjunction verify=True and
    # settle.success=True, producing a settled transaction id.
    gateway = X402Gateway(
        pricing_table={"emulation.vector_add_i64": "$0.001"},
        settlement_mode="facilitator",
        facilitator_bearer="bearer-fixture",
        pay_to="0x0000000000000000000000000000000000000001",
    )
    calls: list[str] = []

    def fake_post(endpoint: str, body):
        calls.append(endpoint)
        assert body["paymentRequirements"]["payTo"] == "0x0000000000000000000000000000000000000001"
        assert body["paymentRequirements"]["resource"] == "https://vl.example/v1/x402/call/emulation.vector_add_i64"
        assert "bazaar" in body["paymentRequirements"]["extensions"]
        assert body["paymentPayload"]["resource"] == "https://vl.example/v1/x402/call/emulation.vector_add_i64"
        if endpoint == "/verify":
            return {"isValid": True, "payer": "0x0000000000000000000000000000000000000002"}
        return {
            "success": True,
            "payer": "0x0000000000000000000000000000000000000002",
            "transaction": "0x" + "1" * 64,
            "amount": "1000",
            "network": "base",
        }

    monkeypatch.setattr(gateway, "_post_facilitator", fake_post)
    payload = {"left": [1], "right": [2]}
    requirement = gateway.build_requirement(
        "emulation.vector_add_i64",
        payload,
        resource="https://vl.example/v1/x402/call/emulation.vector_add_i64",
    )
    payment_payload = {
        "x402Version": 2,
        "accepted": {"extra": {"invoiceId": requirement.invoice_id}},
        "payload": {"signature": "0x0"},
    }

    verification = gateway.verify_payment(json.dumps(payment_payload), "emulation.vector_add_i64", payload)

    assert calls == ["/verify", "/settle"]
    assert verification["valid"] is True
    assert verification["reason"] == "facilitator_settled"
    assert verification["payment_id"] == "0x" + "1" * 64


def test_bazaar_metadata_is_attached_to_requirement_and_facilitator_body() -> None:
    # Math: Bazaar indexing needs the resource coordinate and metadata to
    # survive the projection from 402 requirement to facilitator verify/settle.
    gateway = X402Gateway(
        pricing_table={"funding.operations_plan": "$0.005"},
        settlement_mode="facilitator",
        pay_to="0x0000000000000000000000000000000000000001",
    )
    requirement = gateway.build_requirement(
        "funding.operations_plan",
        {"profile": "proof"},
        resource="https://vl.example/v1/x402/call/funding.operations_plan",
    )

    accepts_entry = requirement.accepts_entry()
    requirements = gateway.payment_requirements(requirement)
    body = gateway.facilitator_body({"x402Version": 2, "accepted": {"extra": {"invoiceId": requirement.invoice_id}}}, requirement)

    assert "bazaar" in accepts_entry["extensions"]
    assert accepts_entry["extensions"]["bazaar"]["agent_selection"]["short_name"] == "funding.operations_plan"
    assert accepts_entry["extensions"]["bazaar"]["info"]["input"]["example"] == {"profile": "proof"}
    assert requirements["resource"] == "https://vl.example/v1/x402/call/funding.operations_plan"
    assert "bazaar" in requirements["extensions"]
    assert body["paymentPayload"]["resource"] == "https://vl.example/v1/x402/call/funding.operations_plan"


def test_marketplace_listing_advertises_facilitator_mode() -> None:
    # Math: discovery includes settlement mode so agents can distinguish a
    # local proof simulator from a live facilitator-backed service.
    gateway = X402Gateway(
        pricing_table={"emulation.vector_add_i64": "$0.001"},
        settlement_mode="facilitator",
        pay_to="0x0000000000000000000000000000000000000001",
    )

    listing = gateway.marketplace_listing(base_url="https://vl.example")

    assert listing["settlementMode"] == "facilitator"
    assert listing["resources"][0]["accepts"][0]["amount"] == "1000"
    assert listing["resources"][0]["resource"] == "https://vl.example/v1/x402/call/emulation.vector_add_i64"
    assert listing["resources"][0]["metadata"]["bazaar"]["agent_selection"]["cost"] == "$0.001"
