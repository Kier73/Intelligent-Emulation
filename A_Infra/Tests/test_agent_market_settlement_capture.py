from __future__ import annotations

import json
from pathlib import Path

import agent_market_settlement_capture as capture
from agent_market_proof_campaign import digest_payload


def _payment_required_header(resource: str) -> str:
    # Math: the fixture requirement is the finite x402 constraint vector for
    # one unpaid resource coordinate.
    return json.dumps(
        {
            "x402Version": 2,
            "invoiceId": "x402_invoice",
            "accepts": [
                {
                    "scheme": "exact",
                    "network": "eip155:8453",
                    "asset": "USDC",
                    "payTo": "0x0000000000000000000000000000000000000001",
                    "resource": resource,
                    "maxAmountRequired": "1000",
                }
            ],
        }
    )


def _paid_body() -> dict[str, object]:
    # Math: paid body mirrors the minimal response facts required by the
    # settlement verifier: payment, receipt proof, and paid usage route.
    return {
        "status": "modeled",
        "x402_payment": {
            "valid": True,
            "reason": "facilitator_settled",
            "payment_id": "0x" + "2" * 64,
            "invoice_id": "x402_invoice",
            "amount": 1000,
            "asset": "USDC",
            "network": "eip155:8453",
        },
        "receipt": {
            "receipt_digest": "receipt-fixture",
            "proof": {"proven": True},
        },
        "usage": {
            "route": "/v1/x402/call/emulation.geometric_fast_forward",
        },
    }


def test_capture_payment_requirement_extracts_402_vector(monkeypatch) -> None:
    def fake_post_json(url: str, payload, *, headers=None, timeout: float = 30.0):
        return 402, {"detail": {"status": 402}}, {
            "PAYMENT-REQUIRED": _payment_required_header(url),
            "X-Payment-Protocol": "x402",
        }, ""

    monkeypatch.setattr(capture, "post_json", fake_post_json)
    result = capture.capture_payment_requirement(
        base_url="https://vl.example",
        capability_id="emulation.geometric_fast_forward",
        payload={"target_cycle": 100},
    )

    assert result["status"] == 402
    assert result["payment_required_header_present"] is True
    assert result["x_payment_protocol"] == "x402"
    assert result["requirement"]["invoiceId"] == "x402_invoice"


def test_capture_settlement_writes_transcript_and_valid_evidence(tmp_path: Path, monkeypatch) -> None:
    def fake_post_json(url: str, payload, *, headers=None, timeout: float = 30.0):
        if headers and headers.get("PAYMENT-SIGNATURE"):
            body = _paid_body()
            payment_response = {
                "x402Version": 2,
                "settled": True,
                "paymentId": "0x" + "2" * 64,
                "invoiceId": "x402_invoice",
                "amount": "1000",
                "asset": "USDC",
                "network": "eip155:8453",
                "facilitator": "https://api.cdp.coinbase.com/platform/v2/x402",
                "responseDigest": digest_payload(body),
            }
            return 200, body, {"PAYMENT-RESPONSE": json.dumps(payment_response)}, ""
        return 402, {"detail": {"status": 402}}, {
            "PAYMENT-REQUIRED": _payment_required_header(url),
            "X-Payment-Protocol": "x402",
        }, ""

    monkeypatch.setattr(capture, "post_json", fake_post_json)
    result = capture.capture_settlement(
        base_url="https://vl.example",
        capability_id="emulation.geometric_fast_forward",
        payload={"target_cycle": 100},
        payment_signature='{"invoiceId":"x402_invoice"}',
        output_root=tmp_path,
    )

    assert result["valid_live_settlement"] is True
    assert Path(result["transcript_path"]).exists()
    assert Path(result["settlement_latest_path"]).exists()
    evidence = json.loads(Path(result["settlement_latest_path"]).read_text(encoding="utf-8"))
    assert evidence["valid_live_settlement"] is True
    transcript = json.loads(Path(result["transcript_path"]).read_text(encoding="utf-8"))
    assert transcript["request"]["payment_signature_present"] is True
    assert "invoiceId" not in json.dumps(transcript["request"])
