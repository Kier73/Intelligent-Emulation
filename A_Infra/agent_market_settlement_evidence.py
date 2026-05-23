from __future__ import annotations

"""Verify and redact a live x402 settlement transcript for market evidence."""

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, Sequence

from agent_market_proof_campaign import digest_payload


SCHEMA = "intelligent_emulation.agent_market_settlement_evidence.v1"


def utc_now() -> str:
    # Math: wall time labels evidence capture; identity is carried by content
    # digests so copied artifacts remain comparable.
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _jsonable(value: Any) -> Any:
    # Math: JSON evidence is normalized before hashing, so equal transcripts
    # map to equal digests even when Path objects or tuples appear.
    if isinstance(value, Mapping):
        return {str(key): _jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(item) for item in value]
    if isinstance(value, Path):
        return str(value)
    return value


def _mapping(value: Any) -> dict[str, Any]:
    # Math: the verifier treats absent/non-object transcript components as the
    # empty map, making every failed predicate explicit rather than exceptional.
    return dict(value) if isinstance(value, Mapping) else {}


def _header(headers: Mapping[str, Any], name: str) -> str:
    # Math: HTTP header names are case-insensitive; normalize before lookup.
    wanted = name.lower()
    for key, value in headers.items():
        if str(key).lower() == wanted:
            return str(value)
    return ""


def _positive_amount(value: Any) -> bool:
    # Math: settlement amount is a positive integer in token atomic units.
    try:
        return int(str(value or "0")) > 0
    except ValueError:
        return False


def _parse_payment_response(response: Mapping[str, Any], headers: Mapping[str, Any]) -> dict[str, Any]:
    # Math: PAYMENT-RESPONSE is the canonical settlement vector, with explicit
    # JSON fields binding payment id, invoice id, amount, and response digest.
    raw = _header(headers, "PAYMENT-RESPONSE")
    if raw:
        try:
            parsed = json.loads(raw)
            return _mapping(parsed)
        except json.JSONDecodeError:
            return {"parse_error": "payment_response_header_invalid_json"}
    return _mapping(response.get("payment_response"))


def normalize_transcript(transcript: Mapping[str, Any]) -> dict[str, Any]:
    # Math: transcripts may be captured as {response:{...}} or as a flat
    # response object; normalization projects both into one shape.
    response = _mapping(transcript.get("response") or transcript)
    body = _mapping(response.get("body") or response.get("json") or transcript.get("body"))
    headers = _mapping(response.get("headers") or transcript.get("headers"))
    try:
        status = int(response.get("status") or response.get("status_code") or transcript.get("status") or 0)
    except (TypeError, ValueError):
        status = 0
    return {
        "status": status,
        "headers": headers,
        "body": body,
        "request": _mapping(transcript.get("request")),
    }


def verify_settlement_transcript(
    transcript: Mapping[str, Any],
    *,
    expected_network: str = "eip155:8453",
    expected_asset: str = "USDC",
    allow_local: bool = False,
) -> dict[str, Any]:
    # Math: a live settlement is the conjunction of HTTP success, settled
    # PAYMENT-RESPONSE, facilitator-backed x402_payment, and proven compute.
    normalized = normalize_transcript(transcript)
    body = _mapping(normalized["body"])
    headers = _mapping(normalized["headers"])
    payment_response = _parse_payment_response(transcript, headers)
    x402_payment = _mapping(body.get("x402_payment"))
    receipt = _mapping(body.get("receipt"))
    proof = _mapping(receipt.get("proof"))
    usage = _mapping(body.get("usage"))

    response_digest = digest_payload(body)
    payment_id = str(payment_response.get("paymentId") or x402_payment.get("payment_id") or "")
    invoice_id = str(payment_response.get("invoiceId") or x402_payment.get("invoice_id") or "")
    amount = payment_response.get("amount") or x402_payment.get("amount")
    asset = str(payment_response.get("asset") or x402_payment.get("asset") or "")
    network = str(payment_response.get("network") or x402_payment.get("network") or "")
    reason = str(x402_payment.get("reason") or "")

    checks = {
        "status_200": normalized["status"] == 200,
        "payment_response_present": bool(payment_response),
        "payment_response_parseable": "parse_error" not in payment_response,
        "payment_response_settled": bool(payment_response.get("settled")),
        "payment_id_present": bool(payment_id),
        "invoice_id_present": bool(invoice_id),
        "amount_positive": _positive_amount(amount),
        "asset_matches": asset == expected_asset,
        "network_matches": network == expected_network,
        "x402_payment_valid": bool(x402_payment.get("valid")),
        "facilitator_settled": allow_local or reason == "facilitator_settled",
        "not_local_dev_payment": allow_local or reason != "settled",
        "receipt_proven": bool(proof.get("proven")),
        "response_digest_matches": str(payment_response.get("responseDigest") or "") == response_digest,
        "usage_is_paid_route": str(usage.get("route") or "").startswith("/v1/x402/call/"),
    }
    blockers = [name for name, passed in checks.items() if not passed]
    result = {
        "schema": SCHEMA,
        "created_at": utc_now(),
        "valid_live_settlement": not blockers,
        "blockers": blockers,
        "checks": checks,
        "settlement": {
            "payment_id_digest": digest_payload(payment_id, size=16) if payment_id else "",
            "invoice_id_digest": digest_payload(invoice_id, size=16) if invoice_id else "",
            "amount": str(amount or ""),
            "asset": asset,
            "network": network,
            "reason": reason,
            "receipt_digest": str(receipt.get("receipt_digest") or ""),
            "usage_route": str(usage.get("route") or ""),
        },
        "transcript_digest": digest_payload(_jsonable(transcript), size=32),
        "body_digest": response_digest,
    }
    result["evidence_digest"] = digest_payload(result, size=32)
    return result


def write_settlement_evidence(result: Mapping[str, Any], output_root: str | Path) -> tuple[Path, Path]:
    # Math: latest and run-specific files are two coordinates for the same
    # evidence object: stable history plus easy operator lookup.
    root = Path(output_root).resolve()
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S") + "_" + digest_payload(result, size=4)
    run_dir = root / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    run_path = run_dir / "settlement_evidence.json"
    latest_path = root / "latest_settlement_evidence.json"
    text = json.dumps(result, indent=2, sort_keys=True)
    run_path.write_text(text + "\n", encoding="utf-8")
    latest_path.write_text(text + "\n", encoding="utf-8")
    return run_path, latest_path


def main(argv: Sequence[str] | None = None) -> int:
    # Math: the CLI exits 0 exactly when the transcript satisfies every live
    # settlement predicate and writes a redacted evidence artifact.
    parser = argparse.ArgumentParser(description="Verify a live x402 settlement transcript")
    parser.add_argument("transcript", help="JSON file containing response status, headers, and body")
    parser.add_argument("--expected-network", default="eip155:8453")
    parser.add_argument("--expected-asset", default="USDC")
    parser.add_argument("--allow-local", action="store_true", help="Allow local dev settlement reason; not for market proof")
    parser.add_argument("--output-root", default=str(Path(__file__).resolve().parents[1] / ".benchmarks" / "agent_market_settlement"))
    args = parser.parse_args(argv)
    transcript = json.loads(Path(args.transcript).read_text(encoding="utf-8"))
    if not isinstance(transcript, Mapping):
        raise SystemExit("transcript JSON must be an object")
    result = verify_settlement_transcript(
        transcript,
        expected_network=args.expected_network,
        expected_asset=args.expected_asset,
        allow_local=args.allow_local,
    )
    run_path, latest_path = write_settlement_evidence(result, args.output_root)
    result = dict(result)
    result["output_path"] = str(run_path)
    result["latest_path"] = str(latest_path)
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result.get("valid_live_settlement") else 1


if __name__ == "__main__":
    raise SystemExit(main())
