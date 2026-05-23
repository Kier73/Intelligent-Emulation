from __future__ import annotations

import json
from pathlib import Path

from x402_settlement_request import build_settlement_request, resource_base_url, settlement_request_status


def test_resource_base_url_extracts_origin() -> None:
    # Math: the origin is the route prefix before the capability coordinate.
    assert resource_base_url("https://vl.example/v1/x402/call/emulation.geometric_fast_forward") == "https://vl.example"


def test_settlement_request_marks_inactive_quick_invoice_as_blocked() -> None:
    # Math: a 402 requirement is not sufficient when its issuer is no longer
    # running; invoice liveness is a separate Boolean gate.
    status, blockers = settlement_request_status(
        {"status": 402, "active_for_payment": False},
        "https://demo.trycloudflare.com",
    )

    assert status == "needs_active_requirement_capture"
    assert "quick_tunnel_not_durable" in blockers
    assert "requirement_invoice_inactive_after_process_exit" in blockers


def test_build_settlement_request_writes_buyer_packet(tmp_path: Path) -> None:
    # Math: the packet binds requirement, payload, and capture commands into a
    # reproducible buyer handoff digest.
    requirement = {
        "status": 402,
        "capability_id": "emulation.geometric_fast_forward",
        "resource": "https://vl.example/v1/x402/call/emulation.geometric_fast_forward",
        "payTo": "0x51460A54743427D277F578D573abbab71464F845",
        "network": "eip155:8453",
        "asset": "USDC",
        "amount": "5000",
        "requirement_digest": "req-digest",
    }
    path = tmp_path / ".benchmarks" / "agent_market_settlement" / "latest_payment_requirement.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(requirement), encoding="utf-8")

    packet = build_settlement_request(
        tmp_path,
        public_base_url="https://vl.example",
        output_root=tmp_path / ".benchmarks" / "settlement_request",
        payment_signature_file="buyer_payment_signature.json",
    )

    dist_packet = tmp_path / "A_Infra" / "distribution" / "x402_buyer_settlement_request.json"
    assert dist_packet.exists()
    assert packet["status"] == "ready_for_buyer_payment"
    assert packet["payment"]["requirement_digest"] == "req-digest"
    assert packet["operator_drop"]["payment_signature_file"] == "buyer_payment_signature.json"
    assert packet["commands"]["capture_requirement"][0] == "python"
    assert ":" not in packet["commands"]["capture_requirement"][0]
    assert packet["commands"]["capture_paid_settlement"][-1] == "buyer_payment_signature.json"
    assert packet["request_digest"]
