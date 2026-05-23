from __future__ import annotations

import json
from pathlib import Path

import agent_market_settlement_evidence as settlement
from agent_market_proof_campaign import digest_payload


def _valid_transcript() -> dict[str, object]:
    # Math: fixture body mirrors the paid response shape produced after a
    # facilitator-backed x402 settlement.
    body = {
        "status": "modeled",
        "x402_payment": {
            "valid": True,
            "reason": "facilitator_settled",
            "payment_id": "0x" + "1" * 64,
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
            "route": "/v1/x402/call/emulation.vector_add_i64",
        },
    }
    payment_response = {
        "x402Version": 2,
        "settled": True,
        "paymentId": "0x" + "1" * 64,
        "invoiceId": "x402_invoice",
        "amount": "1000",
        "asset": "USDC",
        "network": "eip155:8453",
        "facilitator": "https://api.cdp.coinbase.com/platform/v2/x402",
        "responseDigest": digest_payload(body),
    }
    return {
        "request": {"url": "https://vl.example/v1/x402/call/emulation.vector_add_i64"},
        "response": {
            "status": 200,
            "headers": {"PAYMENT-RESPONSE": json.dumps(payment_response)},
            "body": body,
        },
    }


def test_verify_settlement_transcript_accepts_facilitator_settlement() -> None:
    result = settlement.verify_settlement_transcript(_valid_transcript())

    assert result["valid_live_settlement"] is True
    assert result["blockers"] == []
    assert result["settlement"]["payment_id_digest"]
    assert "0x" + "1" * 64 not in json.dumps(result)


def test_verify_settlement_transcript_rejects_local_dev_payment() -> None:
    transcript = _valid_transcript()
    body = transcript["response"]["body"]
    assert isinstance(body, dict)
    body["x402_payment"]["reason"] = "settled"

    result = settlement.verify_settlement_transcript(transcript)

    assert result["valid_live_settlement"] is False
    assert "facilitator_settled" in result["blockers"]
    assert "not_local_dev_payment" in result["blockers"]


def test_verify_settlement_transcript_rejects_response_digest_mismatch() -> None:
    transcript = _valid_transcript()
    headers = transcript["response"]["headers"]
    assert isinstance(headers, dict)
    payment_response = json.loads(str(headers["PAYMENT-RESPONSE"]))
    payment_response["responseDigest"] = "wrong"
    headers["PAYMENT-RESPONSE"] = json.dumps(payment_response)

    result = settlement.verify_settlement_transcript(transcript)

    assert result["valid_live_settlement"] is False
    assert "response_digest_matches" in result["blockers"]


def test_write_settlement_evidence_writes_latest_and_run_artifact(tmp_path: Path) -> None:
    result = settlement.verify_settlement_transcript(_valid_transcript())

    run_path, latest_path = settlement.write_settlement_evidence(result, tmp_path)

    assert run_path.exists()
    assert latest_path.exists()
    assert json.loads(latest_path.read_text(encoding="utf-8"))["valid_live_settlement"] is True
