from __future__ import annotations

"""Capture a real x402 paid-call transcript and verify settlement evidence."""

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, Sequence

from agent_market_proof_campaign import digest_payload
from agent_market_settlement_evidence import verify_settlement_transcript, write_settlement_evidence


SCHEMA = "intelligent_emulation.agent_market_settlement_capture.v1"
DEFAULT_CAPABILITY_ID = "emulation.geometric_fast_forward"
DEFAULT_PAYLOAD = {"kernel_name": "coulomb_lattice", "target_cycle": 1000000}


def utc_now() -> str:
    # Math: wall time labels the capture event; content digests carry identity.
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _jsonable(value: Any) -> Any:
    # Math: JSON projection maps paths, mappings, and sequences into a stable
    # finite object for hashing and artifact persistence.
    if isinstance(value, Mapping):
        return {str(key): _jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(item) for item in value]
    if isinstance(value, Path):
        return str(value)
    return value


def _decode_json(text: str) -> dict[str, Any]:
    # Math: a non-object or malformed HTTP JSON body is treated as the empty
    # object so downstream proof predicates fail explicitly.
    try:
        parsed = json.loads(text) if text else {}
    except json.JSONDecodeError:
        return {}
    return dict(parsed) if isinstance(parsed, Mapping) else {}


def _headers_dict(headers: Mapping[str, Any]) -> dict[str, str]:
    # Math: HTTP headers are normalized into a string map; case preservation is
    # enough because verifier lookup is case-insensitive.
    return {str(key): str(value) for key, value in headers.items()}


def post_json(
    url: str,
    payload: Mapping[str, Any],
    *,
    headers: Mapping[str, str] | None = None,
    timeout: float = 30.0,
) -> tuple[int, dict[str, Any], dict[str, str], str]:
    # Math: one HTTP call evaluates a resource coordinate at payload x; errors
    # are still response coordinates when the server returns an HTTP body.
    encoded = json.dumps(dict(payload), sort_keys=True).encode("utf-8")
    active_headers = {"Accept": "application/json", "Content-Type": "application/json"}
    active_headers.update(dict(headers or {}))
    request = urllib.request.Request(url, data=encoded, headers=active_headers, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            text = response.read().decode("utf-8", errors="replace")
            return int(response.status), _decode_json(text), _headers_dict(response.headers), ""
    except urllib.error.HTTPError as exc:
        text = exc.read().decode("utf-8", errors="replace")
        return int(exc.code), _decode_json(text), _headers_dict(exc.headers), ""
    except Exception as exc:
        return 0, {}, {}, f"{type(exc).__name__}: {exc}"


def _header(headers: Mapping[str, Any], name: str) -> str:
    # Math: header lookup folds case so PAYMENT-REQUIRED and payment-required
    # represent the same HTTP coordinate.
    wanted = name.lower()
    for key, value in headers.items():
        if str(key).lower() == wanted:
            return str(value)
    return ""


def _payment_required(headers: Mapping[str, Any], body: Mapping[str, Any]) -> dict[str, Any]:
    # Math: PAYMENT-REQUIRED is the authoritative payment constraint vector;
    # FastAPI detail is retained as a fallback projection.
    raw = _header(headers, "PAYMENT-REQUIRED")
    if raw:
        parsed = _decode_json(raw)
        return parsed
    detail = body.get("detail") if isinstance(body, Mapping) else {}
    return dict(detail) if isinstance(detail, Mapping) else {}


def _load_payload(payload_json: str = "", payload_file: str = "") -> dict[str, Any]:
    # Math: payload source selection is a priority function: file > JSON text >
    # default proof payload.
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


def _load_payment_signature(args: argparse.Namespace) -> str:
    # Math: payment signature source selection is explicit argument, then file,
    # then environment; the captured request stores only its digest.
    if getattr(args, "payment_signature", ""):
        return str(args.payment_signature)
    if getattr(args, "payment_signature_file", ""):
        return Path(args.payment_signature_file).read_text(encoding="utf-8").strip()
    env_name = str(getattr(args, "payment_signature_env", "") or "PAYMENT_SIGNATURE")
    return os.environ.get(env_name, "").strip()


def _write_json(path: Path, value: Mapping[str, Any]) -> None:
    # Math: writing canonical-ish sorted JSON makes artifact diffs and digest
    # recomputation stable enough for operator audits.
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(_jsonable(value), indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _run_id(label: str) -> str:
    # Math: run_id combines UTC time with a digest nonce so separate captures
    # have unique filesystem coordinates.
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S") + "_" + digest_payload({"label": label, "t": time.time_ns()}, size=4)


def capture_payment_requirement(
    *,
    base_url: str,
    capability_id: str,
    payload: Mapping[str, Any],
    timeout: float = 30.0,
) -> dict[str, Any]:
    # Math: an unpaid paid-call probe must return 402 plus a requirement vector
    # without executing the target computation.
    resource = f"{base_url.rstrip('/')}/v1/x402/call/{capability_id}"
    status, body, headers, error = post_json(resource, payload, timeout=timeout)
    requirement = _payment_required(headers, body)
    return {
        "schema": SCHEMA + ".requirement",
        "created_at": utc_now(),
        "resource": resource,
        "capability_id": capability_id,
        "payload_digest": digest_payload(dict(payload), size=24),
        "status": status,
        "error": error,
        "payment_required_header_present": bool(_header(headers, "PAYMENT-REQUIRED")),
        "x_payment_protocol": _header(headers, "X-Payment-Protocol"),
        "requirement": requirement,
        "requirement_digest": digest_payload(requirement, size=24) if requirement else "",
        "body_digest": digest_payload(body, size=24) if body else "",
    }


def capture_paid_transcript(
    *,
    base_url: str,
    capability_id: str,
    payload: Mapping[str, Any],
    payment_signature: str,
    timeout: float = 60.0,
) -> dict[str, Any]:
    # Math: paid capture retries the same resource coordinate with a payment
    # vector satisfying the previously emitted requirement.
    resource = f"{base_url.rstrip('/')}/v1/x402/call/{capability_id}"
    status, body, headers, error = post_json(
        resource,
        payload,
        headers={"PAYMENT-SIGNATURE": payment_signature, "X-Request-ID": "agent-market-live-settlement"},
        timeout=timeout,
    )
    return {
        "request": {
            "url": resource,
            "method": "POST",
            "capability_id": capability_id,
            "payload_digest": digest_payload(dict(payload), size=24),
            "payment_signature_present": bool(payment_signature),
            "payment_signature_digest": digest_payload(payment_signature, size=16) if payment_signature else "",
        },
        "response": {
            "status": status,
            "headers": headers,
            "body": body,
            "error": error,
        },
    }


def capture_settlement(
    *,
    base_url: str,
    capability_id: str,
    payload: Mapping[str, Any],
    payment_signature: str,
    output_root: str | Path,
    timeout: float = 60.0,
    expected_network: str = "eip155:8453",
    expected_asset: str = "USDC",
    verify: bool = True,
) -> dict[str, Any]:
    # Math: full capture = requirement probe + paid retry + optional verifier;
    # the verifier reduces the transcript to a redacted settlement proof.
    output_path = Path(output_root).resolve()
    run_id = _run_id("settlement_capture")
    run_dir = output_path / "transcripts" / run_id
    requirement = capture_payment_requirement(
        base_url=base_url,
        capability_id=capability_id,
        payload=payload,
        timeout=timeout,
    )
    _write_json(run_dir / "payment_requirement.json", requirement)
    transcript = capture_paid_transcript(
        base_url=base_url,
        capability_id=capability_id,
        payload=payload,
        payment_signature=payment_signature,
        timeout=timeout,
    )
    transcript_path = run_dir / "live_settlement_transcript.json"
    _write_json(transcript_path, transcript)
    result: dict[str, Any] = {
        "schema": SCHEMA,
        "created_at": utc_now(),
        "run_id": run_id,
        "base_url": base_url.rstrip("/"),
        "capability_id": capability_id,
        "payload_digest": digest_payload(dict(payload), size=24),
        "requirement_path": str(run_dir / "payment_requirement.json"),
        "transcript_path": str(transcript_path),
        "requirement_status": requirement.get("status"),
        "paid_status": transcript.get("response", {}).get("status"),
    }
    if verify:
        evidence = verify_settlement_transcript(
            transcript,
            expected_network=expected_network,
            expected_asset=expected_asset,
        )
        evidence_path, latest_path = write_settlement_evidence(evidence, output_path)
        result["settlement_evidence_path"] = str(evidence_path)
        result["settlement_latest_path"] = str(latest_path)
        result["valid_live_settlement"] = bool(evidence.get("valid_live_settlement"))
        result["settlement_blockers"] = list(evidence.get("blockers", []))
        result["settlement_evidence_digest"] = str(evidence.get("evidence_digest") or "")
    result["capture_digest"] = digest_payload(result, size=32)
    _write_json(run_dir / "capture_summary.json", result)
    _write_json(output_path / "latest_capture_summary.json", result)
    return result


def main(argv: Sequence[str] | None = None) -> int:
    # Math: CLI mode is a two-state automaton: without a payment signature it
    # captures the 402 requirement; with one it captures and verifies settlement.
    parser = argparse.ArgumentParser(description="Capture a live x402 settlement transcript")
    parser.add_argument("--base-url", default=os.environ.get("VL_PUBLIC_BASE_URL", ""), help="Public Virtual Layer base URL")
    parser.add_argument("--capability-id", default=DEFAULT_CAPABILITY_ID)
    parser.add_argument("--payload-json", default="")
    parser.add_argument("--payload-file", default="")
    parser.add_argument("--payment-signature", default="")
    parser.add_argument("--payment-signature-file", default="")
    parser.add_argument("--payment-signature-env", default="PAYMENT_SIGNATURE")
    parser.add_argument("--require-payment-signature", action="store_true")
    parser.add_argument("--timeout", type=float, default=60.0)
    parser.add_argument("--expected-network", default="eip155:8453")
    parser.add_argument("--expected-asset", default="USDC")
    parser.add_argument("--no-verify", action="store_true")
    parser.add_argument("--output-root", default=str(Path(__file__).resolve().parents[1] / ".benchmarks" / "agent_market_settlement"))
    args = parser.parse_args(argv)
    if not args.base_url:
        raise SystemExit("--base-url or VL_PUBLIC_BASE_URL is required")
    payload = _load_payload(args.payload_json, args.payload_file)
    payment_signature = _load_payment_signature(args)
    if not payment_signature:
        requirement = capture_payment_requirement(
            base_url=args.base_url,
            capability_id=args.capability_id,
            payload=payload,
            timeout=args.timeout,
        )
        output_root = Path(args.output_root).resolve()
        _write_json(output_root / "latest_payment_requirement.json", requirement)
        print(json.dumps(requirement, indent=2, sort_keys=True))
        return 1 if args.require_payment_signature else 0
    result = capture_settlement(
        base_url=args.base_url,
        capability_id=args.capability_id,
        payload=payload,
        payment_signature=payment_signature,
        output_root=args.output_root,
        timeout=args.timeout,
        expected_network=args.expected_network,
        expected_asset=args.expected_asset,
        verify=not args.no_verify,
    )
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result.get("valid_live_settlement") or args.no_verify else 1


if __name__ == "__main__":
    raise SystemExit(main())
