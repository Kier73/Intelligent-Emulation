from __future__ import annotations

"""Build a buyer-facing request packet for the first real x402 settlement."""

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, Sequence

from agent_market_settlement_capture import DEFAULT_CAPABILITY_ID, DEFAULT_PAYLOAD
from x402_durable_endpoint_operator import (
    canonical_json,
    digest_payload,
    is_quick_tunnel,
    jsonable,
    latest_public_base_url,
    requirement_from_latest,
    write_json,
    workspace_root_from,
)


SCHEMA = "intelligent_emulation.x402_buyer_settlement_request.v1"
PYTHON_COMMAND = "python"


def utc_now() -> str:
    # Math: time labels the request packet; content identity comes from digest.
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def resource_base_url(resource: str) -> str:
    # Math: the base origin is the prefix before the payable route coordinate.
    text = str(resource or "").strip()
    marker = "/v1/x402/call/"
    if marker in text:
        return text.split(marker, 1)[0].rstrip("/")
    return text.rstrip("/")


def load_payload(payload_json: str = "", payload_file: str = "") -> dict[str, Any]:
    # Math: payload source selection is file > inline JSON > canonical default
    # so the request hash names exactly the task the payer will satisfy.
    if payload_file:
        parsed = json.loads(Path(payload_file).read_text(encoding="utf-8"))
        if not isinstance(parsed, Mapping):
            raise ValueError("payload file must contain a JSON object")
        return dict(parsed)
    if payload_json:
        parsed = json.loads(payload_json)
        if not isinstance(parsed, Mapping):
            raise ValueError("payload JSON must be an object")
        return dict(parsed)
    return dict(DEFAULT_PAYLOAD)


def settlement_request_status(requirement: Mapping[str, Any], public_base_url: str) -> tuple[str, list[str]]:
    # Math: status is a classifier over requirement visibility, invoice
    # liveness, and durable-origin identity.
    blockers: list[str] = []
    if int(requirement.get("status") or 0) != 402:
        blockers.append("missing_payment_required_requirement")
    if not str(public_base_url or "").startswith("https://"):
        blockers.append("missing_public_https_origin")
    if is_quick_tunnel(public_base_url):
        blockers.append("quick_tunnel_not_durable")
    if requirement.get("active_for_payment") is False:
        blockers.append("requirement_invoice_inactive_after_process_exit")
    if blockers:
        if "missing_payment_required_requirement" in blockers:
            return "needs_live_requirement_capture", blockers
        if "requirement_invoice_inactive_after_process_exit" in blockers:
            return "needs_active_requirement_capture", blockers
        return "needs_durable_public_origin", blockers
    return "ready_for_buyer_payment", blockers


def build_settlement_request(
    workspace: str | Path | None = None,
    *,
    output_root: str | Path | None = None,
    public_base_url: str = "",
    payload_json: str = "",
    payload_file: str = "",
    payment_signature_file: str = "payment_signature.json",
) -> dict[str, Any]:
    # Math: the buyer request packet is R=(requirement,payload,commands);
    # R is sufficient for a funded agent to produce PAYMENT-SIGNATURE and for
    # the operator to verify the resulting settlement transcript.
    root = workspace_root_from(workspace)
    payload = load_payload(payload_json, payload_file)
    requirement = requirement_from_latest(root)
    base = str(public_base_url or latest_public_base_url(root) or resource_base_url(str(requirement.get("resource") or ""))).rstrip("/")
    status, blockers = settlement_request_status(requirement, base)
    capability_id = str(requirement.get("capability_id") or DEFAULT_CAPABILITY_ID)
    resource = str(requirement.get("resource") or (f"{base}/v1/x402/call/{capability_id}" if base else ""))
    request = {
        "schema": SCHEMA,
        "kind": "x402_buyer_settlement_request",
        "created_at": utc_now(),
        "status": status,
        "blockers": blockers,
        "service": "The Virtual Layer",
        "public_base_url": base,
        "resource": resource,
        "capability_id": capability_id,
        "payload": payload,
        "payload_digest": digest_payload(payload, size=24),
        "payment": {
            "protocol": "x402",
            "network": str(requirement.get("network") or "eip155:8453"),
            "asset": str(requirement.get("asset") or "USDC"),
            "amount": requirement.get("amount"),
            "pay_to": str(requirement.get("pay_to") or ""),
            "requirement_digest": str(requirement.get("requirement_digest") or ""),
            "requirement_status": int(requirement.get("status") or 0),
            "active_for_payment": bool(requirement.get("active_for_payment")),
            "activity_note": str(requirement.get("activity_note") or ""),
            "signature_header": "PAYMENT-SIGNATURE",
            "response_header": "PAYMENT-RESPONSE",
        },
        "buyer_steps": [
            "Verify the resource, network, asset, amount, pay_to, and payload_digest.",
            "Fund/pay the x402 requirement with a buyer wallet or facilitator-supported client.",
            "Write the resulting PAYMENT-SIGNATURE payload to the configured payment_signature_file.",
            "Run the capture command while the public endpoint remains reachable.",
        ],
        "operator_drop": {
            "payment_signature_file": payment_signature_file,
            "watched_paths": [
                payment_signature_file,
                ".benchmarks/agent_market_settlement/payment_signature.json",
                "_private_ops/secrets/payment_signature.json",
            ],
        },
        "commands": {
            "capture_requirement": [
                PYTHON_COMMAND,
                "A_Infra/agent_market_settlement_capture.py",
                "--base-url",
                base or "${VL_PUBLIC_BASE_URL}",
                "--capability-id",
                capability_id,
            ],
            "capture_paid_settlement": [
                PYTHON_COMMAND,
                "A_Infra/agent_market_settlement_capture.py",
                "--base-url",
                base or "${VL_PUBLIC_BASE_URL}",
                "--capability-id",
                capability_id,
                "--payment-signature-file",
                payment_signature_file,
            ],
            "operator_watch": [
                PYTHON_COMMAND,
                "A_Infra/x402_durable_endpoint_operator.py",
                "--public-base-url",
                base or "${VL_PUBLIC_BASE_URL}",
                "--execute-live-checks",
                "--payment-signature-file",
                payment_signature_file,
            ],
        },
        "non_claims": [
            "This packet is a request for a funded buyer action, not settlement evidence.",
            "No spend, trade, key export, account creation, or fake payment is performed by this packet.",
            "Bazaar indexing still requires a successful facilitator-backed settlement.",
        ],
    }
    digest_basis = {key: value for key, value in request.items() if key not in {"created_at", "request_digest"}}
    request["request_digest"] = digest_payload(digest_basis, size=32)
    out_root = Path(output_root or (root / ".benchmarks" / "x402_settlement_request")).resolve()
    write_json(out_root / "latest_settlement_request.json", request)
    write_json(root / "A_Infra" / "distribution" / "x402_buyer_settlement_request.json", request)
    return request


def main(argv: Sequence[str] | None = None) -> int:
    # Math: CLI emits a request packet; exit remains zero even when live
    # blockers exist because blockers are the packet's purpose.
    parser = argparse.ArgumentParser(description="Build a buyer-facing x402 settlement request packet")
    parser.add_argument("--workspace", default=str(Path(__file__).resolve().parents[1]))
    parser.add_argument("--output-root", default="")
    parser.add_argument("--public-base-url", default="")
    parser.add_argument("--payload-json", default="")
    parser.add_argument("--payload-file", default="")
    parser.add_argument("--payment-signature-file", default="payment_signature.json")
    args = parser.parse_args(argv)
    packet = build_settlement_request(
        args.workspace,
        output_root=args.output_root or None,
        public_base_url=args.public_base_url,
        payload_json=args.payload_json,
        payload_file=args.payload_file,
        payment_signature_file=args.payment_signature_file,
    )
    print(json.dumps(jsonable(packet), indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
