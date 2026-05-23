from __future__ import annotations

"""Agent-market proof campaign for the Virtual Layer.

This script exercises the public service/API surfaces as an external agent
would: paid x402 route, exact/navigated receipts, GPU/FPGA/MathByte/ByteModel
fabrics, and 8/16/32/64-bit prediction demos. It writes a compact evidence
bundle suitable for publishing with the agent-market listing.
"""

import argparse
import hashlib
import ipaddress
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence
from urllib.parse import urlparse

from fastapi.testclient import TestClient

from agent_machine_api import AgentMachineAPI
from virtual_layer_service import ServiceSettings, create_app


SCHEMA = "intelligent_emulation.agent_market_proof_campaign.v1"
EVM_ADDRESS_RE = re.compile(r"^0x[0-9a-fA-F]{40}$")
SOLANA_ADDRESS_RE = re.compile(r"^[1-9A-HJ-NP-Za-km-z]{32,44}$")
CDP_KEY_FILENAMES = (
    "cdp_api_key_recieve.json",
    "cdp_api_key_receive.json",
    "cdp_api_key.json",
    "cdp_api_key_full_perm.json",
)
RECEIVE_ADDRESS_FILENAMES = (
    "virtual_layer_x402_receive_address.json",
    "x402_receive_address.json",
    "receive_address.json",
)


def jsonable(value: Any) -> Any:
    # Math: jsonable projects paths, bytes, mappings, and sequences into a
    # finite JSON coordinate so equal proof objects hash to equal digests.
    if isinstance(value, Mapping):
        return {str(key): jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [jsonable(item) for item in value]
    if isinstance(value, set):
        return [jsonable(item) for item in sorted(value, key=repr)]
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, bytes):
        return value.hex()
    return value


def canonical_json(value: Any) -> str:
    # Math: canonical JSON J(x) is the stable byte representation for proof
    # events and the final market evidence digest.
    return json.dumps(jsonable(value), sort_keys=True, separators=(",", ":"), ensure_ascii=True, default=repr)


def digest_payload(value: Any, *, size: int = 16) -> str:
    # Math: BLAKE2b(J(x)) maps every proof event to one compact coordinate.
    return hashlib.blake2b(canonical_json(value).encode("utf-8"), digest_size=size).hexdigest()


def validate_pay_to_address(pay_to: str, network: str) -> dict[str, Any]:
    # Math: a seller payment coordinate is valid only when its address grammar
    # matches the chain family advertised by the CAIP-2 network id.
    address = str(pay_to or "").strip()
    network_id = str(network or "").strip().lower()
    if not address:
        return {"present": False, "valid": False, "reason": "missing"}
    if network_id.startswith("eip155:"):
        valid = bool(EVM_ADDRESS_RE.fullmatch(address))
        return {"present": True, "valid": valid, "chain_family": "evm", "reason": "ok" if valid else "invalid_evm_address"}
    if network_id.startswith("solana"):
        valid = bool(SOLANA_ADDRESS_RE.fullmatch(address))
        return {"present": True, "valid": valid, "chain_family": "solana", "reason": "ok" if valid else "invalid_solana_address"}
    return {"present": True, "valid": False, "chain_family": "unknown", "reason": "unsupported_network_for_pay_to_validation"}


def validate_public_base_url(public_base_url: str) -> dict[str, Any]:
    # Math: agent-market reachability requires URL in the public HTTPS subset;
    # localhost and private IPs are excluded even if they can serve HTTP.
    base_url = str(public_base_url or "").strip().rstrip("/")
    if not base_url:
        return {"present": False, "valid": False, "reason": "missing"}
    parsed = urlparse(base_url)
    host = parsed.hostname or ""
    if parsed.scheme.lower() != "https" or not host:
        return {"present": True, "valid": False, "scheme": parsed.scheme, "host": host, "reason": "not_public_https"}
    lower_host = host.lower()
    if lower_host in {"localhost", "127.0.0.1", "::1"} or lower_host.endswith(".local"):
        return {"present": True, "valid": False, "scheme": parsed.scheme, "host": host, "reason": "local_host_not_public"}
    try:
        ip = ipaddress.ip_address(host)
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
            return {"present": True, "valid": False, "scheme": parsed.scheme, "host": host, "reason": "non_public_ip"}
    except ValueError:
        pass
    return {"present": True, "valid": True, "scheme": parsed.scheme, "host": host, "reason": "ok", "normalized": base_url}


def coinbase_key_candidates(workspace: Path) -> list[Path]:
    # Math: key discovery is an ordered finite search; receive-scoped keys win
    # over generic or full-permission keys when multiple coordinates exist.
    candidates: list[Path] = []
    raw_path = os.environ.get("VL_X402_CDP_KEY_FILE", "").strip()
    if raw_path:
        candidates.append(Path(raw_path).expanduser())
    for folder_name in ("coinbase", "Coinbase"):
        folder = workspace / folder_name
        for filename in CDP_KEY_FILENAMES:
            candidates.append(folder / filename)
        if folder.exists():
            candidates.extend(sorted(folder.glob("cdp_api_key*.json")))
    deduped: list[Path] = []
    seen: set[str] = set()
    for candidate in candidates:
        key = str(candidate.resolve()) if candidate.exists() else str(candidate)
        if key not in seen:
            seen.add(key)
            deduped.append(candidate)
    return deduped


def coinbase_receive_address_candidates(workspace: Path) -> list[Path]:
    # Math: receive-address discovery is a finite search over public address
    # artifacts; lowercase and uppercase folder spellings are equivalent roots.
    candidates: list[Path] = []
    raw_path = os.environ.get("VL_X402_RECEIVE_ADDRESS_FILE", "").strip()
    if raw_path:
        candidates.append(Path(raw_path).expanduser())
    for folder_name in ("coinbase", "Coinbase"):
        folder = workspace / folder_name
        for filename in RECEIVE_ADDRESS_FILENAMES:
            candidates.append(folder / filename)
    deduped: list[Path] = []
    seen: set[str] = set()
    for candidate in candidates:
        key = str(candidate.resolve()) if candidate.exists() else str(candidate)
        if key not in seen:
            seen.add(key)
            deduped.append(candidate)
    return deduped


def discover_receive_address(workspace: Path) -> dict[str, Any]:
    # Math: a receive artifact projects to a public payTo coordinate plus
    # source metadata; invalid or missing files collapse to present=false.
    for candidate in coinbase_receive_address_candidates(workspace):
        if not candidate.exists():
            continue
        try:
            data = json.loads(candidate.read_text(encoding="utf-8"))
        except Exception as exc:
            return {"present": False, "path": str(candidate), "parse_error": f"{type(exc).__name__}: {exc}"}
        address = str(data.get("address") or data.get("payTo") or data.get("pay_to") or "").strip()
        return {
            "present": bool(address),
            "path": str(candidate),
            "address": address,
            "address_digest": digest_payload(address.lower(), size=12) if address else "",
            "network": str(data.get("x402_network") or data.get("network") or ""),
            "asset": str(data.get("asset") or ""),
            "source": str(data.get("source") or ""),
            "spend_or_trade_attempted": bool(data.get("spend_or_trade_attempted", False)),
        }
    return {"present": False}


def utc_now() -> str:
    # Math: wall time labels the campaign run; proof identity is carried by
    # receipt and evidence digests.
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def run_id(label: str) -> str:
    # Math: run id = timestamp plus entropy digest, providing a filesystem
    # coordinate while leaving content equality to evidence digests.
    return f"{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S')}_{digest_payload({'label': label, 't': time.time_ns()}, size=4)}"


def response_digest(response: Mapping[str, Any]) -> str:
    # Math: an API response digest binds result, receipt, and proof metadata
    # without depending on where the artifact is later copied.
    return digest_payload(response, size=24)


def receipt_digest(response: Mapping[str, Any]) -> str:
    # Math: receipt_digest is the existing AgentMachineAPI proof coordinate.
    return str(response.get("receipt", {}).get("receipt_digest", ""))


def proven(response: Mapping[str, Any]) -> bool:
    # Math: proven(response)=receipt.proof.proven; agent-market pass criteria
    # require exact and navigated projections to agree.
    return bool(response.get("receipt", {}).get("proof", {}).get("proven", False))


def event_from_call(
    api: AgentMachineAPI,
    capability_id: str,
    payload: Mapping[str, Any],
    *,
    predicate: Callable[[Mapping[str, Any]], bool] | None = None,
    category: str = "capability",
) -> dict[str, Any]:
    # Math: one capability event maps payload x through capability f and checks
    # predicate P(f(x)); default P is the exact/navigated proof predicate.
    started = time.perf_counter()
    try:
        response = api.call(capability_id, dict(payload))
        elapsed_ms = (time.perf_counter() - started) * 1000.0
        passed = proven(response)
        if predicate is not None:
            passed = passed and bool(predicate(response))
        return {
            "event": capability_id,
            "category": category,
            "passed": bool(passed),
            "elapsed_ms": round(elapsed_ms, 3),
            "receipt_digest": receipt_digest(response),
            "response_digest": response_digest(response),
            "status": response.get("status", ""),
            "proof": response.get("receipt", {}).get("proof", {}),
            "result_projection": compact_result(response.get("result", {})),
        }
    except Exception as exc:
        return {
            "event": capability_id,
            "category": category,
            "passed": False,
            "elapsed_ms": round((time.perf_counter() - started) * 1000.0, 3),
            "error": f"{type(exc).__name__}: {exc}",
        }


def compact_result(result: Any) -> Any:
    # Math: compact_result keeps scalar proof facts and digests while avoiding
    # large nested artifacts in the market summary.
    if isinstance(result, Mapping):
        keys = (
            "result",
            "output",
            "passed_count",
            "failed_count",
            "evidence_digest",
            "run_id",
            "summary_path",
            "field_digest",
            "lab_index_digest",
            "agent_field_digest",
            "world_state_digest",
            "projection_digest",
            "functional_evidence_digest",
        )
        compact: dict[str, Any] = {}
        for key in keys:
            if key in result:
                compact[key] = compact_result(result[key])
        for nested_key in ("summary", "field", "lab_index", "agent_field_state", "world_state", "projection", "commit"):
            nested = result.get(nested_key)
            if isinstance(nested, Mapping):
                compact[nested_key] = {
                    key: compact_result(value)
                    for key, value in nested.items()
                    if key.endswith("_digest")
                    or key in {"total_parameters", "target_reached", "gpu_count", "entry_digest", "journal_length"}
                }
        return compact or {"digest": digest_payload(result, size=16), "keys": sorted(str(key) for key in result.keys())[:24]}
    if isinstance(result, Sequence) and not isinstance(result, (str, bytes, bytearray)):
        seq = list(result)
        return seq[:12] + ([{"truncated_count": len(seq) - 12}] if len(seq) > 12 else [])
    return result


def coinbase_readiness(workspace: Path) -> dict[str, Any]:
    # Math: readiness vector checks presence of seller-side coordinates without
    # exposing secret key material or attempting to spend funds.
    candidates = coinbase_key_candidates(workspace)
    key_path = next((candidate for candidate in candidates if candidate.exists()), candidates[0] if candidates else workspace / "coinbase" / "cdp_api_key.json")
    key_state: dict[str, Any] = {"present": key_path.exists(), "path": str(key_path)}
    if key_path.exists():
        try:
            data = json.loads(key_path.read_text(encoding="utf-8"))
            name = str(data.get("name", ""))
            private_key = str(data.get("privateKey", ""))
            key_state.update(
                {
                    "has_name": bool(name),
                    "name_digest": digest_payload(name, size=12),
                    "has_private_key": bool(private_key),
                    "private_key_length": len(private_key),
                    "private_key_format": "pem" if "BEGIN" in private_key else "unknown",
                }
            )
        except Exception as exc:
            key_state.update({"parse_error": f"{type(exc).__name__}: {exc}"})
    receive_address = discover_receive_address(workspace)
    env_pay_to = os.environ.get("VL_X402_PAY_TO", "")
    pay_to = env_pay_to or str(receive_address.get("address") or "")
    facilitator = os.environ.get("VL_X402_FACILITATOR_URL", "https://api.cdp.coinbase.com/platform/v2/x402")
    network = os.environ.get("VL_X402_NETWORK", "eip155:8453")
    asset = os.environ.get("VL_X402_ASSET", "USDC")
    public_base_url = os.environ.get("VL_PUBLIC_BASE_URL", "")
    facilitator_bearer = os.environ.get("VL_X402_FACILITATOR_BEARER") or os.environ.get("CDP_BEARER_TOKEN", "")
    facilitator_auth_available = bool(facilitator_bearer) or bool(key_state.get("has_name") and key_state.get("has_private_key"))
    pay_to_validation = validate_pay_to_address(pay_to, network)
    public_base_url_validation = validate_public_base_url(public_base_url)
    blockers = []
    if not key_state.get("present"):
        blockers.append("missing_cdp_api_key_json")
    if not pay_to:
        blockers.append("missing_receive_wallet_address_VL_X402_PAY_TO")
    elif not pay_to_validation.get("valid"):
        blockers.append(f"invalid_receive_wallet_address:{pay_to_validation.get('reason')}")
    if not public_base_url:
        blockers.append("missing_public_base_url_for_bazaar_crawl")
    elif not public_base_url_validation.get("valid"):
        blockers.append(f"invalid_public_base_url:{public_base_url_validation.get('reason')}")
    if not facilitator_auth_available:
        blockers.append("missing_facilitator_auth")
    return {
        "cdp_api_key": key_state,
        "receive_only_policy": True,
        "spend_or_trade_attempted": False,
        "production_facilitator": facilitator,
        "network": network,
        "asset": asset,
        "pay_to_present": bool(pay_to),
        "pay_to_source": "env" if env_pay_to else ("coinbase_receive_address_file" if pay_to else "missing"),
        "receive_address": {
            key: value
            for key, value in receive_address.items()
            if key != "address"
        },
        "pay_to_validation": pay_to_validation,
        "public_base_url_present": bool(public_base_url),
        "public_base_url_validation": public_base_url_validation,
        "facilitator_bearer_present": bool(facilitator_bearer),
        "facilitator_auth_available": facilitator_auth_available,
        "manual_blockers": blockers,
        "bazaar_requirements": [
            "set VL_X402_PAY_TO to a real receiving wallet address",
            "serve /v1/x402/call/{capability_id} at a public HTTPS URL",
            "use CDP facilitator https://api.cdp.coinbase.com/platform/v2/x402 for verify and settle",
            "provide facilitator auth with VL_X402_FACILITATOR_BEARER or a CDP API key file for per-request JWTs",
            "complete one successful settlement with paymentPayload.resource set before Bazaar indexes the endpoint",
        ],
    }


def run_x402_local_proof(root: Path, state_root: Path) -> dict[str, Any]:
    # Math: local x402 proof exercises the HTTP payment loop:
    # unpaid request -> 402 -> signed retry -> receipt + usage + payment header.
    old_price = os.environ.get("VL_X402_PRICE_TABLE")
    old_public = os.environ.get("VL_PUBLIC_BASE_URL")
    old_dev_pay = os.environ.get("VL_X402_ENABLE_DEV_PAY")
    os.environ["VL_X402_PRICE_TABLE"] = json.dumps({"emulation.vector_add_i64": "$0.001"})
    os.environ["VL_X402_ENABLE_DEV_PAY"] = "1"
    os.environ.setdefault("VL_PUBLIC_BASE_URL", "https://virtual-layer.local.test")
    try:
        client = TestClient(create_app(ServiceSettings(root=root, state_root=state_root, unit_price_usd=0.01, public_base_url=os.environ["VL_PUBLIC_BASE_URL"])))
        manifest = client.get("/v1/x402/manifest").json()
        payload = {"left": [8, 13], "right": [21, 34]}
        first = client.post("/v1/x402/call/emulation.vector_add_i64", json=payload)
        try:
            payment_required = json.loads(first.headers.get("PAYMENT-REQUIRED", "{}"))
        except json.JSONDecodeError:
            payment_required = {}
        accepts = payment_required.get("accepts", []) if isinstance(payment_required, Mapping) else []
        accept = accepts[0] if isinstance(accepts, list) and accepts and isinstance(accepts[0], Mapping) else {}
        requirement_resource = str(accept.get("resource") or "")
        detail = first.json().get("detail", {})
        invoice = detail.get("invoice", {})
        paid = client.post("/v1/x402/dev/pay", json={"invoice_id": invoice.get("id", ""), "amount": invoice.get("amount", 0), "payer": "agent-market-proof"}).json()
        retry = client.post(
            "/v1/x402/call/emulation.vector_add_i64",
            json=payload,
            headers={"PAYMENT-SIGNATURE": paid.get("token", ""), "X-Request-ID": "agent-market-x402-proof"},
        )
        response = retry.json()
        return {
            "event": "x402.local_paid_loop",
            "category": "x402",
            "passed": first.status_code == 402
            and retry.status_code == 200
            and response.get("result", {}).get("result") == [29, 47]
            and requirement_resource.startswith(os.environ["VL_PUBLIC_BASE_URL"])
            and bool(retry.headers.get("PAYMENT-RESPONSE")),
            "manifest_resource_count": manifest.get("resource_count", 0),
            "first_status": first.status_code,
            "retry_status": retry.status_code,
            "payment_required_header_present": bool(first.headers.get("PAYMENT-REQUIRED")),
            "payment_required_resource_digest": digest_payload(requirement_resource, size=16),
            "payment_required_resource_public": requirement_resource.startswith(os.environ["VL_PUBLIC_BASE_URL"]),
            "payment_response_header_present": bool(retry.headers.get("PAYMENT-RESPONSE")),
            "receipt_digest": receipt_digest(response),
            "usage": response.get("usage", {}),
            "x402_payment": response.get("x402_payment", {}),
            "response_digest": response_digest(response),
        }
    finally:
        if old_price is None:
            os.environ.pop("VL_X402_PRICE_TABLE", None)
        else:
            os.environ["VL_X402_PRICE_TABLE"] = old_price
        if old_public is None:
            os.environ.pop("VL_PUBLIC_BASE_URL", None)
        else:
            os.environ["VL_PUBLIC_BASE_URL"] = old_public
        if old_dev_pay is None:
            os.environ.pop("VL_X402_ENABLE_DEV_PAY", None)
        else:
            os.environ["VL_X402_ENABLE_DEV_PAY"] = old_dev_pay


def run_command_event(
    *,
    workspace: Path,
    label: str,
    command: Sequence[str],
    cwd: Path,
    timeout: int = 90,
    required_markers: Sequence[str] = (),
) -> dict[str, Any]:
    # Math: command event treats an emulator demo as an external black-box
    # function; success is exit_code=0 plus expected proof markers in stdout.
    started = time.perf_counter()
    try:
        completed = subprocess.run(
            list(command),
            cwd=str(cwd),
            text=True,
            capture_output=True,
            timeout=timeout,
            check=False,
        )
        output = (completed.stdout or "") + (("\nSTDERR:\n" + completed.stderr) if completed.stderr else "")
        marker_pass = all(marker in output for marker in required_markers)
        return {
            "event": label,
            "category": "bit_predict",
            "passed": completed.returncode == 0 and marker_pass,
            "exit_code": completed.returncode,
            "elapsed_ms": round((time.perf_counter() - started) * 1000.0, 3),
            "command": list(command),
            "cwd": str(cwd.relative_to(workspace) if cwd.is_relative_to(workspace) else cwd),
            "output_digest": digest_payload(output, size=24),
            "output_tail": output[-1800:],
            "required_markers": list(required_markers),
        }
    except Exception as exc:
        return {
            "event": label,
            "category": "bit_predict",
            "passed": False,
            "elapsed_ms": round((time.perf_counter() - started) * 1000.0, 3),
            "command": list(command),
            "cwd": str(cwd),
            "error": f"{type(exc).__name__}: {exc}",
        }


def run_api_campaign(root: Path, state_root: Path, output_root: Path, *, profile: str) -> list[dict[str, Any]]:
    # Math: API campaign samples each marketed compute surface with a finite
    # proof predicate over its result.
    api = AgentMachineAPI(root=root, state_root=state_root / "agent_machine")
    events: list[dict[str, Any]] = []
    events.append(
        event_from_call(
            api,
            "emulation.vector_add_i64",
            {"left": [1, 2, 3], "right": [10, 20, 30]},
            predicate=lambda r: r.get("result", {}).get("result") == [11, 22, 33],
            category="math_utility",
        )
    )
    events.append(
        event_from_call(
            api,
            "emulation.matmul_i64",
            {"size": 2, "left": [1, 2, 3, 4], "right": [5, 6, 7, 8]},
            predicate=lambda r: r.get("result", {}).get("result") == [19, 22, 43, 50],
            category="math_utility",
        )
    )
    wat = '(module (func $add_mul (export "add_mul") (param $a i32) (param $b i32) (result i32) local.get $a local.get $b i32.add i32.const 3 i32.mul))'
    events.append(
        event_from_call(
            api,
            "wasm.invoke",
            {"wat": wat, "export": "add_mul", "args": [4, 5]},
            predicate=lambda r: r.get("result", {}).get("exact", {}).get("invocation", {}).get("result") == 27,
            category="byte_math_host",
        )
    )
    events.append(
        event_from_call(
            api,
            "chip.anf_compile",
            {"input_bits": 2, "output_bits": 1, "truth_table": {"0": 0, "1": 0, "2": 0, "3": 1}, "module_name": "VL_AND_Cell"},
            predicate=lambda r: r.get("result", {}).get("validation", {}).get("mismatch_count") == 0,
            category="fpga_chip_math",
        )
    )
    events.append(
        event_from_call(
            api,
            "fpga.benchmark",
            {"sample_count": 16},
            predicate=lambda r: bool(r.get("result", {})),
            category="fpga_chip_math",
        )
    )
    events.append(
        event_from_call(
            api,
            "procedural.proof_demo",
            {
                "description": "emulate a linear congruential generator",
                "constraints": {"system_kind": "linear_congruential_generator", "a": 5, "c": 1, "m": 16},
                "input": {"seed": 7, "steps": 5},
            },
            predicate=lambda r: r.get("result", {}).get("interaction", {}).get("output", {}).get("sequence") == [4, 5, 10, 3, 0],
            category="byte_model_hypervisor",
        )
    )
    events.append(
        event_from_call(
            api,
            "mathbyte10t.architecture",
            {"constraints": {}},
            predicate=lambda r: bool(r.get("result", {}).get("summary", {}).get("target_reached")),
            category="byte_model_hypervisor",
        )
    )
    events.append(
        event_from_call(
            api,
            "mathbyte500b.architecture",
            {"constraints": {}},
            predicate=lambda r: int(r.get("result", {}).get("summary", {}).get("total_parameters", 0)) >= 500_000_000_000,
            category="byte_model_hypervisor",
        )
    )
    events.append(
        event_from_call(
            api,
            "gpu.process_create",
            {"description": {"purpose": "agent market proof"}, "config": {"process_id": "agent_market_gpu"}},
            predicate=lambda r: r.get("result", {}).get("process", {}).get("process_id") == "agent_market_gpu",
            category="gpu_process",
        )
    )
    events.append(
        event_from_call(
            api,
            "gpu.process_run",
            {"process_id": "agent_market_gpu", "operation": "vector_add_i64", "inputs": {"left": [5, 8], "right": [13, 21]}},
            predicate=lambda r: r.get("result", {}).get("output", {}).get("result") == [18, 29],
            category="gpu_process",
        )
    )
    events.append(
        event_from_call(
            api,
            "self.offload_execute",
            {
                "objective": "scale vector addition through recursive self-offload",
                "task": {"kind": "compute", "operation": "vector_add", "inputs": {"left": [1, 2, 3, 4], "right": [10, 20, 30, 40]}},
                "constraints": {"max_shard_items": 2},
            },
            predicate=lambda r: r.get("result", {}).get("execution", {}).get("output") == [11, 22, 33, 44],
            category="agent_recursive_compute",
        )
    )
    events.append(
        event_from_call(
            api,
            "fabric.distributed_agent_frame",
            {
                "objective": "agent-market distributed vector frame",
                "operation": "vector_add",
                "inputs": {"left": [1, 2, 3, 4], "right": [10, 20, 30, 40]},
                "max_shard_items": 2,
                "state_root": str(state_root / "distributed_agent_frame"),
            },
            predicate=lambda r: bool(r.get("result", {}).get("aggregate_proof", {}).get("all_proven"))
            and r.get("result", {}).get("output") == [11, 22, 33, 44],
            category="agent_recursive_compute",
        )
    )
    events.append(
        event_from_call(
            api,
            "compute.post_ground_navigate",
            {
                "operation": "repeated_add_mod",
                "bits": 64,
                "initial": 7,
                "increment": 3,
                "ground_timestamp": 32,
                "target_timestamp": 1_000_000_000_000,
                "state_root": str(state_root / "post_ground_compute"),
            },
            predicate=lambda r: bool(r.get("receipt", {}).get("proof", {}).get("proven"))
            and r.get("result", {}).get("result") == 3_000_000_000_007,
            category="post_ground_compute",
        )
    )
    # Math: nested reproducible proof launches VM receipts under its state root.
    # Deriving a short root from the outer evidence coordinate keeps subproofs
    # isolated while bounding path length as O(1) with respect to campaign names.
    reproducible_short_id = digest_payload(str(output_root / "reproducible_proof"), size=8)
    reproducible_short_root = root.parent / ".benchmarks" / "amp_nested" / reproducible_short_id
    events.append(
        event_from_call(
            api,
            "benchmark.reproducible_proof",
            {
                "profile": "smoke",
                "output_root": str(output_root / "reproducible_proof"),
                "state_root": str(reproducible_short_root / "state_reproducible_proof"),
            },
            predicate=lambda r: int(r.get("result", {}).get("failed_count", 1)) == 0,
            category="benchmark",
        )
    )
    events.append(
        event_from_call(
            api,
            "benchmark.vl_navigation_advantage",
            {"profile": "smoke", "output_root": str(output_root / "navigation"), "state_root": str(state_root / "navigation")},
            predicate=lambda r: int(r.get("result", {}).get("failed_count", 1)) == 0,
            category="benchmark",
        )
    )
    events.append(
        event_from_call(
            api,
            "fabric.gpu_field",
            {"profile": "smoke", "gpu_count": 64, "kernel_length": 512, "model_super_shards": 1, "output_root": str(output_root / "gpu_fabric"), "state_root": str(state_root / "gpu_fabric")},
            predicate=lambda r: int(r.get("result", {}).get("failed_count", 1)) == 0,
            category="gpu_fabric",
        )
    )
    events.append(
        event_from_call(
            api,
            "bytemodel.fabric_specialize",
            {"profile": "smoke", "systems": "vlgpu,vlcpu,vlram", "traces_per_system": 8, "super_shards": 1, "output_root": str(output_root / "fabric_bytemodel"), "state_root": str(state_root / "fabric_bytemodel")},
            predicate=lambda r: int(r.get("result", {}).get("failed_count", 1)) == 0,
            category="byte_model_fabric",
        )
    )
    events.append(
        event_from_call(
            api,
            "byte.system_lab",
            {"profile": "smoke", "systems": "network_http,sensor_packet,filesystem_event,process_syscall,wasm_call", "gpu_count": 64, "actual_agent_count": 5, "traces_per_system": 8, "super_shards": 1, "output_root": str(output_root / "byte_system_lab"), "state_root": str(state_root / "byte_system_lab")},
            predicate=lambda r: int(r.get("result", {}).get("failed_count", 1)) == 0,
            category="byte_model_fabric",
        )
    )
    events.append(
        event_from_call(
            api,
            "emulation.geometric_fast_forward",
            {"kernel_name": "phonon_chain", "target_cycle": 10**6},
            predicate=lambda r: bool(r.get("result", {}).get("extrapolated_state")),
            category="geometric_fast_forward",
        )
    )
    events.append(
        event_from_call(
            api,
            "funding.operations_plan",
            {
                "profile": "smoke",
                "benchmark_iterations": 512,
                "output_root": str(output_root / "funding_operations"),
                "state_root": str(state_root / "funding_operations"),
            },
            predicate=lambda r: bool(r.get("result", {}).get("buyer_packet", {}).get("packet_digest"))
            and not bool(r.get("result", {}).get("spend_trade_or_key_export_attempted", True)),
            category="funding_operations",
        )
    )
    if profile == "proof":
        # Math: nested labs create artifact paths by composing sub-run ids.
        # A short external evidence root preserves the same graph while keeping
        # every materialized byte-model artifact addressable on Windows.
        proof_short_id = digest_payload(str(output_root), size=8)
        proof_short_root = root.parent / ".benchmarks" / "amp_nested" / proof_short_id
        events.append(
            event_from_call(
                api,
                "agent.usecase_lab",
                {"profile": "smoke", "output_root": str(proof_short_root / "usecase"), "state_root": str(proof_short_root / "state_usecase")},
                predicate=lambda r: int(r.get("result", {}).get("failed_count", 1)) == 0,
                category="benchmark",
            )
        )
        events.append(
            event_from_call(
                api,
                "impact.world_change_lab",
                {"profile": "smoke", "systems": "network_http,sensor_packet,filesystem_event,process_syscall,wasm_call", "gpu_count": 64, "actual_agent_count": 5, "traces_per_system": 8, "super_shards": 1, "output_root": str(proof_short_root / "world"), "state_root": str(proof_short_root / "state_world")},
                predicate=lambda r: int(r.get("result", {}).get("failed_count", 1)) == 0,
                category="benchmark",
            )
        )
    return events


def run_bit_predict_campaign(workspace: Path, *, profile: str) -> list[dict[str, Any]]:
    # Math: these demos prove the bit-width emulation claim as independent
    # executable programs over 8/16/32/64/general bit structures.
    py = sys.executable
    specs = [
        ("general.multiwidth", [py, "benchmark_multiwidth.py"], workspace / "General Bit Predict", ("ALL WIDTHS, ALL SCALES PASSED",)),
        ("general.geometric_gpu", [py, "geometric_gpu.py"], workspace / "General Bit Predict", ("All thread IDs correct: YES", "tests complete")),
        ("8bit.vl_emulator", [py, "vl_emulator.py"], workspace / "8bit Predict", ("VIRTUAL LAYER EMULATOR",)),
        ("16bit.vl_emulator", [py, "vl_emulator_16bit.py"], workspace / "16bit Predict", ("VIRTUAL LAYER 16-BIT",)),
        ("32bit.vl_emulator", [py, "vl_emulator_32bit.py"], workspace / "32bit Predict", ("VIRTUAL LAYER 32-BIT",)),
        ("64bit.vl_emulator", [py, "vl_emulator_64bit.py"], workspace / "64bit Predict", ("VIRTUAL LAYER 64-BIT",)),
    ]
    if profile == "proof":
        specs.extend(
            [
                ("general.atlas_compiler", [py, "atlas_compiler.py"], workspace / "General Bit Predict", ("Atlas Compiler tests complete",)),
                ("general.holographic_heap", [py, "holographic_heap.py"], workspace / "General Bit Predict", ("Holographic Heap tests complete",)),
            ]
        )
    return [
        run_command_event(workspace=workspace, label=label, command=command, cwd=cwd, timeout=120, required_markers=markers)
        for label, command, cwd, markers in specs
    ]


def write_markdown(summary: Mapping[str, Any], path: Path) -> None:
    # Math: markdown is a human-readable projection of the same evidence vector
    # whose digest is stored in the JSON summary.
    lines = [
        "# Virtual Layer Agent-Market Proof",
        "",
        f"Run id: `{summary['run_id']}`",
        f"Created: `{summary['created_at']}`",
        f"Status: `{summary['status']}`",
        f"Passed: `{summary['passed_count']}` / `{summary['event_count']}`",
        f"Evidence digest: `{summary['evidence_digest']}`",
        "",
        "## Coinbase/x402 Readiness",
        "",
        f"- CDP key present: `{summary['coinbase']['cdp_api_key'].get('present')}`",
        f"- Receive-only policy: `{summary['coinbase']['receive_only_policy']}`",
        f"- Spend/trade attempted: `{summary['coinbase']['spend_or_trade_attempted']}`",
        f"- `payTo` present: `{summary['coinbase']['pay_to_present']}`",
        f"- Public base URL present: `{summary['coinbase']['public_base_url_present']}`",
        f"- Facilitator auth available: `{summary['coinbase'].get('facilitator_auth_available')}`",
        f"- Manual blockers: `{', '.join(summary['coinbase']['manual_blockers']) or 'none'}`",
        "",
        "## Surface Results",
        "",
    ]
    by_category: dict[str, list[Mapping[str, Any]]] = {}
    for event in summary["events"]:
        by_category.setdefault(str(event.get("category", "other")), []).append(event)
    for category, events in sorted(by_category.items()):
        lines.append(f"### {category}")
        for event in events:
            mark = "PASS" if event.get("passed") else "FAIL"
            detail = event.get("receipt_digest") or event.get("output_digest") or event.get("error", "")
            lines.append(f"- `{mark}` `{event.get('event')}` `{detail}`")
        lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")


def run_campaign(
    workspace: str | Path,
    *,
    output_root: str | Path | None = None,
    state_root: str | Path | None = None,
    profile: str = "proof",
) -> dict[str, Any]:
    # Math: the full campaign composes Coinbase readiness, local x402 proof,
    # API proofs, and emulator command proofs into one evidence vector.
    workspace_path = Path(workspace).resolve()
    root = workspace_path / "A_Infra" if (workspace_path / "A_Infra").exists() else workspace_path
    campaign_id = run_id(profile)
    out_root = Path(output_root or (workspace_path / ".benchmarks" / "agent_market_proof_campaign")).resolve()
    run_dir = out_root / campaign_id
    run_dir.mkdir(parents=True, exist_ok=True)
    # Math: campaign state is kept on a short path because nested receipt
    # coordinates add digest subdirectories; shortening the base path preserves
    # the same proof graph while avoiding Windows MAX_PATH failures.
    active_state_root = Path(state_root or (workspace_path / ".benchmarks" / "amp_state" / campaign_id)).resolve()
    active_state_root.mkdir(parents=True, exist_ok=True)

    events: list[dict[str, Any]] = []
    coinbase = coinbase_readiness(workspace_path)
    events.append(run_x402_local_proof(root, active_state_root / "x402"))
    events.extend(run_api_campaign(root, active_state_root, run_dir / "proofs", profile=profile))
    events.extend(run_bit_predict_campaign(workspace_path, profile=profile))
    for event in events:
        event["event_digest"] = digest_payload(event, size=24)
    passed_count = sum(1 for event in events if event.get("passed"))
    failed_count = len(events) - passed_count
    evidence = {
        "event_digests": [event["event_digest"] for event in events],
        "passed_count": passed_count,
        "failed_count": failed_count,
        "coinbase_readiness_digest": digest_payload(coinbase, size=24),
        "market_claim": "agent-callable compute provider for byte/math encodable systems",
    }
    summary = {
        "schema": SCHEMA,
        "run_id": campaign_id,
        "created_at": utc_now(),
        "status": "passed" if failed_count == 0 else "needs_attention",
        "profile": profile,
        "workspace": str(workspace_path),
        "run_dir": str(run_dir),
        "summary_path": str(run_dir / "summary.json"),
        "market_markdown_path": str(run_dir / "AGENT_MARKET_PROOF.md"),
        "coinbase": coinbase,
        "events": events,
        "event_count": len(events),
        "passed_count": passed_count,
        "failed_count": failed_count,
        "evidence": evidence,
        "evidence_digest": digest_payload(evidence, size=32),
    }
    summary_text = json.dumps(summary, indent=2, sort_keys=True)
    (run_dir / "summary.json").write_text(summary_text, encoding="utf-8")
    (out_root / "latest_summary.json").write_text(summary_text, encoding="utf-8")
    write_markdown(summary, run_dir / "AGENT_MARKET_PROOF.md")
    write_markdown(summary, out_root / "AGENT_MARKET_PROOF.latest.md")
    return summary


def main(argv: Sequence[str] | None = None) -> int:
    # Math: CLI args select one finite campaign over the marketed capability
    # basis and output a summary JSON for automation.
    parser = argparse.ArgumentParser(description="Run the Virtual Layer agent-market proof campaign")
    parser.add_argument("--workspace", default=str(Path(__file__).resolve().parents[1]))
    parser.add_argument("--output-root", default=None)
    parser.add_argument("--state-root", default=None)
    parser.add_argument("--profile", choices=("smoke", "proof"), default="proof")
    args = parser.parse_args(argv)
    summary = run_campaign(args.workspace, output_root=args.output_root, state_root=args.state_root, profile=args.profile)
    print(json.dumps(summary, indent=2, sort_keys=True))
    return 0 if int(summary.get("failed_count", 1)) == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
