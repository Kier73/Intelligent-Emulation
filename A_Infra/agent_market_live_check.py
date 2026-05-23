from __future__ import annotations

"""Live deployment readiness check for the Virtual Layer agent-market surface."""

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Mapping, Sequence
from urllib.parse import urlparse

from agent_market_proof_campaign import coinbase_readiness, digest_payload, discover_receive_address, validate_public_base_url


SCHEMA = "intelligent_emulation.agent_market_live_check.v1"


def _jsonable(value: Any) -> Any:
    # Math: readiness data is projected into JSON so the final decision can be
    # hashed and compared across repeated live checks.
    if isinstance(value, Mapping):
        return {str(key): _jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(item) for item in value]
    if isinstance(value, Path):
        return str(value)
    return value


def fetch_json(url: str, *, timeout: float = 10.0) -> tuple[int, dict[str, Any] | None, str]:
    # Math: a public endpoint check is a partial function URL -> JSON; failures
    # return an error coordinate rather than raising into the caller.
    try:
        request = urllib.request.Request(url, headers={"Accept": "application/json"})
        with urllib.request.urlopen(request, timeout=timeout) as response:
            text = response.read().decode("utf-8")
            return int(response.status), json.loads(text), ""
    except urllib.error.HTTPError as exc:
        return int(exc.code), None, f"HTTPError: {exc}"
    except Exception as exc:
        return 0, None, f"{type(exc).__name__}: {exc}"


def post_json(url: str, payload: Mapping[str, Any], *, timeout: float = 10.0) -> tuple[int, dict[str, Any] | None, dict[str, str], str]:
    # Math: paid-route probing is a safe partial function because it sends no
    # payment signature; a correct paid resource returns a requirement, not work.
    encoded = json.dumps(dict(payload), sort_keys=True).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=encoded,
        headers={"Accept": "application/json", "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            text = response.read().decode("utf-8")
            body = json.loads(text) if text else {}
            return int(response.status), body if isinstance(body, dict) else None, dict(response.headers.items()), ""
    except urllib.error.HTTPError as exc:
        text = exc.read().decode("utf-8", errors="replace")
        try:
            body = json.loads(text) if text else {}
        except json.JSONDecodeError:
            body = None
        return int(exc.code), body if isinstance(body, dict) else None, dict(exc.headers.items()), ""
    except Exception as exc:
        return 0, None, {}, f"{type(exc).__name__}: {exc}"


def _header(headers: Mapping[str, str], name: str) -> str:
    # Math: HTTP header lookup is case-insensitive, so normalize names before
    # comparing the finite header map.
    wanted = name.lower()
    for key, value in headers.items():
        if str(key).lower() == wanted:
            return str(value)
    return ""


def _capability_from_resource(resource: str) -> str:
    # Math: capability id is the path suffix after the paid-call route basis.
    path = urlparse(str(resource)).path
    marker = "/v1/x402/call/"
    if marker in path:
        return path.split(marker, 1)[1]
    return ""


def _first_paid_resource(manifest: Mapping[str, Any], base_url: str) -> tuple[str, str]:
    # Math: the first advertised resource gives a concrete point in the payable
    # capability set for a non-spending 402 probe.
    resources = manifest.get("resources", [])
    if isinstance(resources, list):
        for item in resources:
            if isinstance(item, Mapping):
                resource = str(item.get("resource") or "")
                capability_id = _capability_from_resource(resource)
                if resource and capability_id:
                    if resource.startswith("/"):
                        resource = f"{base_url}{resource}"
                    return resource, capability_id
    capability_id = os.environ.get("VL_X402_PROBE_CAPABILITY", "emulation.geometric_fast_forward")
    return f"{base_url}/v1/x402/call/{capability_id}", capability_id


def _payment_requirement_from_probe(body: Mapping[str, Any] | None, headers: Mapping[str, str]) -> dict[str, Any]:
    # Math: PAYMENT-REQUIRED is the authoritative requirement vector; the JSON
    # body detail is a fallback projection emitted by FastAPI.
    raw = _header(headers, "PAYMENT-REQUIRED")
    if raw:
        try:
            parsed = json.loads(raw)
            return dict(parsed) if isinstance(parsed, Mapping) else {}
        except json.JSONDecodeError:
            return {"parse_error": "payment_required_header_invalid_json"}
    if isinstance(body, Mapping):
        detail = body.get("detail")
        if isinstance(detail, Mapping):
            return dict(detail)
    return {}


def _has_bazaar_extension(value: Mapping[str, Any] | None) -> bool:
    # Math: Bazaar-readiness is true when the finite metadata map carries the
    # official bazaar extension coordinate, either directly or under metadata.
    if not isinstance(value, Mapping):
        return False
    direct = value.get("bazaar")
    if isinstance(direct, Mapping):
        return True
    extensions = value.get("extensions")
    if isinstance(extensions, Mapping) and isinstance(extensions.get("bazaar"), Mapping):
        return True
    metadata = value.get("metadata")
    if isinstance(metadata, Mapping):
        return _has_bazaar_extension(metadata)
    return False


def _probe_payload() -> dict[str, Any]:
    # Math: the probe payload is arbitrary for unpaid calls because the
    # gateway must return 402 before executing the target capability.
    raw = os.environ.get("VL_X402_PROBE_PAYLOAD", "")
    if raw.strip():
        try:
            parsed = json.loads(raw)
            if isinstance(parsed, Mapping):
                return dict(parsed)
        except json.JSONDecodeError:
            pass
    return {"agent_market_probe": True}


def _positive_amount(value: Any) -> bool:
    # Math: x402 amounts are positive integer token units; malformed scalars
    # are treated as zero for readiness purposes.
    try:
        return int(str(value or "0")) > 0
    except ValueError:
        return False


def _cdp_supported_url(facilitator_url: str) -> str:
    # Math: the facilitator base URL is the origin coordinate; /supported is
    # the read-only projection of schemes and networks the oracle can settle.
    return str(facilitator_url or "https://api.cdp.coinbase.com/platform/v2/x402").rstrip("/") + "/supported"


def _cdp_platform_url(path: str) -> str:
    # Math: CDP platform API endpoints share one origin; the path is the REST
    # coordinate signed into the request-specific JWT.
    return "https://api.cdp.coinbase.com/platform" + path


def _coinbase_app_url(path: str) -> str:
    # Math: Coinbase App API endpoints share one origin; the path is the
    # account/receive-address coordinate signed into the request JWT.
    return "https://api.coinbase.com" + path


def _load_cdp_key_pair(workspace: Path, readiness: Mapping[str, Any]) -> tuple[str, str, Path]:
    # Math: a CDP key file maps to a public key id plus signing scalar; every
    # live read probe reuses that finite credential coordinate.
    cdp_key = readiness.get("cdp_api_key", {}) if isinstance(readiness.get("cdp_api_key"), Mapping) else {}
    key_path = Path(str(cdp_key.get("path") or ""))
    if not key_path.exists():
        raise FileNotFoundError("missing_cdp_api_key")
    x402_path = workspace / "x402"
    if str(x402_path) not in sys.path:
        sys.path.insert(0, str(x402_path))
    from cdp_jwt import load_cdp_api_key

    key_name, private_key_pem = load_cdp_api_key(key_path)
    return key_name, private_key_pem, key_path


def _signed_cdp_get_json(
    *,
    workspace: Path,
    readiness: Mapping[str, Any],
    url: str,
    timeout: float = 10.0,
) -> tuple[int, dict[str, Any]]:
    # Math: one authenticated read is GET(url, JWT_K(GET,url)); it returns only
    # public API JSON and never includes the bearer in artifacts.
    key_name, private_key_pem, _key_path = _load_cdp_key_pair(workspace, readiness)
    x402_path = workspace / "x402"
    if str(x402_path) not in sys.path:
        sys.path.insert(0, str(x402_path))
    from cdp_jwt import generate_cdp_jwt_for_url

    bearer = generate_cdp_jwt_for_url(
        key_name=key_name,
        private_key_pem=private_key_pem,
        request_method="GET",
        url=url,
        expires_in=120,
    )
    request = urllib.request.Request(
        url,
        headers={"Authorization": f"Bearer {bearer}", "Accept": "application/json"},
        method="GET",
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        text = response.read().decode("utf-8")
        body = json.loads(text) if text else {}
        return int(response.status), body if isinstance(body, dict) else {}


def _redact_address(address: str, *, reveal: bool = False) -> dict[str, Any]:
    # Math: address redaction preserves equality and chain grammar via digest
    # while hiding the full coordinate unless explicit reveal is requested.
    text = str(address or "")
    redacted = {
        "present": bool(text),
        "digest": digest_payload(text.lower(), size=16) if text else "",
        "prefix": text[:6] if len(text) >= 6 else "",
        "suffix": text[-4:] if len(text) >= 4 else "",
    }
    if reveal:
        redacted["address"] = text
    return redacted


def fetch_cdp_evm_accounts(
    *,
    workspace: Path,
    readiness: Mapping[str, Any],
    reveal_addresses: bool = False,
    timeout: float = 10.0,
) -> dict[str, Any]:
    # Math: listing EVM accounts is a read-only projection from the CDP project
    # wallet set to public receive coordinates; it performs no wallet writes.
    try:
        url = _cdp_platform_url("/v2/evm/accounts")
        status, body = _signed_cdp_get_json(workspace=workspace, readiness=readiness, url=url, timeout=timeout)
    except urllib.error.HTTPError as exc:
        error_text = exc.read().decode("utf-8", errors="replace")
        return {
            "checked": True,
            "authenticated": False,
            "status": int(exc.code),
            "read_only": True,
            "wallet_auth_used": False,
            "write_attempted": False,
            "reason": "cdp_evm_accounts_http_error",
            "error_digest": digest_payload(error_text, size=16),
        }
    except Exception as exc:
        return {
            "checked": True,
            "authenticated": False,
            "read_only": True,
            "wallet_auth_used": False,
            "write_attempted": False,
            "reason": f"{type(exc).__name__}: {exc}",
        }
    raw_accounts = body.get("accounts", [])
    accounts = [dict(item) for item in raw_accounts if isinstance(item, Mapping)] if isinstance(raw_accounts, list) else []
    redacted_accounts: list[dict[str, Any]] = []
    for item in accounts:
        address = str(item.get("address") or "")
        redacted_accounts.append(
            {
                "address": _redact_address(address, reveal=reveal_addresses),
                "name_digest": digest_payload(str(item.get("name") or ""), size=12) if item.get("name") else "",
                "created_at_present": bool(item.get("createdAt")),
                "updated_at_present": bool(item.get("updatedAt")),
                "policy_count": len(item.get("policies", [])) if isinstance(item.get("policies"), list) else 0,
            }
        )
    result: dict[str, Any] = {
        "checked": True,
        "authenticated": True,
        "status": status,
        "read_only": True,
        "wallet_auth_used": False,
        "write_attempted": False,
        "account_count": len(redacted_accounts),
        "accounts": redacted_accounts,
        "next_page_present": bool(body.get("nextPageToken")),
        "response_digest": digest_payload(body, size=24),
    }
    if reveal_addresses and redacted_accounts:
        first_address = redacted_accounts[0].get("address", {})
        if isinstance(first_address, Mapping) and first_address.get("address"):
            result["candidate_pay_to"] = first_address["address"]
    elif redacted_accounts:
        result["candidate_pay_to_note"] = "Run with --reveal-cdp-addresses to show the full first receive address."
    return result


def _currency_code(account: Mapping[str, Any]) -> str:
    # Math: Coinbase account currency can be a nested object or scalar; both
    # project to the same uppercase asset code for matching.
    currency = account.get("currency")
    if isinstance(currency, Mapping):
        return str(currency.get("code") or "").upper()
    return str(currency or "").upper()


def fetch_coinbase_app_receive_address(
    *,
    workspace: Path,
    readiness: Mapping[str, Any],
    receive_address: Mapping[str, Any],
    timeout: float = 10.0,
) -> dict[str, Any]:
    # Math: Coinbase App verification is read-only: list accounts, select the
    # asset wallet, then list receive addresses and compare against local payTo.
    expected_address = str(receive_address.get("address") or "").strip()
    expected_asset = str(receive_address.get("asset") or readiness.get("asset") or "USDC").upper()
    if not expected_address:
        return {
            "checked": True,
            "authenticated": False,
            "read_only": True,
            "write_attempted": False,
            "reason": "missing_local_receive_address",
        }
    try:
        accounts_status, accounts_body = _signed_cdp_get_json(
            workspace=workspace,
            readiness=readiness,
            url=_coinbase_app_url("/v2/accounts"),
            timeout=timeout,
        )
        raw_accounts = accounts_body.get("data", [])
        accounts = [dict(item) for item in raw_accounts if isinstance(item, Mapping)] if isinstance(raw_accounts, list) else []
        wallet = next(
            (
                account
                for account in accounts
                if _currency_code(account) == expected_asset and str(account.get("type") or "") == "wallet"
            ),
            {},
        )
        account_id = str(wallet.get("id") or "")
        if not account_id:
            return {
                "checked": True,
                "authenticated": True,
                "accounts_status": accounts_status,
                "read_only": True,
                "write_attempted": False,
                "address_found": False,
                "reason": f"missing_{expected_asset.lower()}_wallet",
                "account_count": len(accounts),
            }
        addresses_status, addresses_body = _signed_cdp_get_json(
            workspace=workspace,
            readiness=readiness,
            url=_coinbase_app_url(f"/v2/accounts/{account_id}/addresses"),
            timeout=timeout,
        )
    except urllib.error.HTTPError as exc:
        error_text = exc.read().decode("utf-8", errors="replace")
        return {
            "checked": True,
            "authenticated": False,
            "status": int(exc.code),
            "read_only": True,
            "write_attempted": False,
            "reason": "coinbase_app_receive_address_http_error",
            "error_digest": digest_payload(error_text, size=16),
        }
    except Exception as exc:
        return {
            "checked": True,
            "authenticated": False,
            "read_only": True,
            "write_attempted": False,
            "reason": f"{type(exc).__name__}: {exc}",
        }
    raw_addresses = addresses_body.get("data", [])
    addresses = [dict(item) for item in raw_addresses if isinstance(item, Mapping)] if isinstance(raw_addresses, list) else []
    expected_lower = expected_address.lower()
    match = next((item for item in addresses if str(item.get("address") or "").lower() == expected_lower), {})
    matched_address = str(match.get("address") or "")
    return {
        "checked": True,
        "authenticated": True,
        "accounts_status": accounts_status,
        "addresses_status": addresses_status,
        "read_only": True,
        "write_attempted": False,
        "asset": expected_asset,
        "account_id_digest": digest_payload(account_id, size=12),
        "account_name_digest": digest_payload(str(wallet.get("name") or ""), size=12) if wallet.get("name") else "",
        "address_count": len(addresses),
        "address_found": bool(match),
        "address": _redact_address(matched_address or expected_address),
        "address_id_digest": digest_payload(str(match.get("id") or ""), size=12) if match.get("id") else "",
        "address_network": str(match.get("network") or ""),
        "resource": str(match.get("resource") or ""),
        "response_digest": digest_payload({"accounts": accounts_body, "addresses": addresses_body}, size=24),
    }


def load_settlement_evidence(workspace: Path) -> dict[str, Any]:
    # Math: settlement evidence is a persisted proof vector; live-market
    # posting readiness can require this coordinate in addition to deployment.
    raw_path = os.environ.get("VL_X402_SETTLEMENT_EVIDENCE_FILE", "").strip()
    evidence_path = Path(raw_path).expanduser() if raw_path else workspace / ".benchmarks" / "agent_market_settlement" / "latest_settlement_evidence.json"
    if not evidence_path.exists():
        return {"checked": True, "present": False, "path": str(evidence_path), "valid_live_settlement": False}
    try:
        data = json.loads(evidence_path.read_text(encoding="utf-8"))
    except Exception as exc:
        return {
            "checked": True,
            "present": True,
            "path": str(evidence_path),
            "valid_live_settlement": False,
            "parse_error": f"{type(exc).__name__}: {exc}",
        }
    if not isinstance(data, Mapping):
        return {"checked": True, "present": True, "path": str(evidence_path), "valid_live_settlement": False, "parse_error": "not_json_object"}
    settlement = data.get("settlement", {}) if isinstance(data.get("settlement"), Mapping) else {}
    return {
        "checked": True,
        "present": True,
        "path": str(evidence_path),
        "valid_live_settlement": bool(data.get("valid_live_settlement")),
        "evidence_digest": str(data.get("evidence_digest") or ""),
        "amount": str(settlement.get("amount") or ""),
        "asset": str(settlement.get("asset") or ""),
        "network": str(settlement.get("network") or ""),
        "reason": str(settlement.get("reason") or ""),
        "blockers": list(data.get("blockers", [])) if isinstance(data.get("blockers"), list) else [],
    }


def fetch_cdp_supported(
    *,
    workspace: Path,
    readiness: Mapping[str, Any],
    timeout: float = 10.0,
) -> dict[str, Any]:
    # Math: this safe live probe signs GET /supported and returns only public
    # capability facts plus digests, never the bearer or the CDP private key.
    try:
        facilitator = str(readiness.get("production_facilitator") or "https://api.cdp.coinbase.com/platform/v2/x402")
        url = _cdp_supported_url(facilitator)
        status, body = _signed_cdp_get_json(workspace=workspace, readiness=readiness, url=url, timeout=timeout)
    except urllib.error.HTTPError as exc:
        error_text = exc.read().decode("utf-8", errors="replace")
        return {
            "checked": True,
            "authenticated": False,
            "status": int(exc.code),
            "reason": "cdp_supported_http_error",
            "error_digest": digest_payload(error_text, size=16),
        }
    except Exception as exc:
        return {"checked": True, "authenticated": False, "reason": f"{type(exc).__name__}: {exc}"}
    if not isinstance(body, Mapping):
        return {"checked": True, "authenticated": False, "status": status, "reason": "invalid_supported_response"}
    kinds = body.get("kinds", [])
    kinds_list = [dict(item) for item in kinds if isinstance(item, Mapping)] if isinstance(kinds, list) else []
    network = str(readiness.get("network") or os.environ.get("VL_X402_NETWORK", "eip155:8453"))
    scheme = os.environ.get("VL_X402_SCHEME", "exact")
    version = int(os.environ.get("VL_X402_VERSION", "2"))
    return {
        "checked": True,
        "authenticated": True,
        "status": status,
        "supported_count": len(kinds_list),
        "has_bazaar_extension": "bazaar" in (body.get("extensions", []) if isinstance(body.get("extensions"), list) else []),
        "supports_configured_kind": any(
            int(item.get("x402Version", 0) or 0) == version
            and str(item.get("scheme") or "") == scheme
            and str(item.get("network") or "") == network
            for item in kinds_list
        ),
        "supports_base_mainnet_v2_exact": any(
            int(item.get("x402Version", 0) or 0) == 2
            and str(item.get("scheme") or "") == "exact"
            and str(item.get("network") or "") in {"eip155:8453", "base"}
            for item in kinds_list
        ),
        "networks_sample": sorted({str(item.get("network")) for item in kinds_list})[:12],
        "response_digest": digest_payload(body, size=24),
    }


def run_live_check(
    workspace: str | Path,
    *,
    public_base_url: str | None = None,
    check_cdp_supported: bool = False,
    discover_cdp_evm_accounts: bool = False,
    reveal_cdp_addresses: bool = False,
    require_settlement_evidence: bool = False,
    verify_coinbase_app_receive_address: bool = False,
) -> dict[str, Any]:
    # Math: live readiness is a conjunction over local seller config and remote
    # manifest constraints; every false term becomes a blocker.
    workspace_path = Path(workspace).resolve()
    readiness = coinbase_readiness(workspace_path)
    receive_address = discover_receive_address(workspace_path)
    expected_pay_to = os.environ.get("VL_X402_PAY_TO", "").strip() or str(receive_address.get("address") or "")
    base_url = (public_base_url or os.environ.get("VL_PUBLIC_BASE_URL", "")).rstrip("/")
    if public_base_url is not None:
        # Math: a CLI-supplied public URL is the active deployment coordinate
        # for this check, even if the process env does not persist it.
        readiness = dict(readiness)
        manual_blockers = [
            str(item)
            for item in readiness.get("manual_blockers", [])
            if not str(item).startswith("missing_public_base_url")
            and not str(item).startswith("invalid_public_base_url")
        ]
        public_validation = validate_public_base_url(base_url)
        readiness["public_base_url_present"] = bool(base_url)
        readiness["public_base_url_validation"] = public_validation
        if not base_url:
            manual_blockers.append("missing_public_base_url_for_bazaar_crawl")
        elif not public_validation.get("valid"):
            manual_blockers.append(f"invalid_public_base_url:{public_validation.get('reason')}")
        readiness["manual_blockers"] = manual_blockers
    blockers = list(readiness.get("manual_blockers", []))
    settlement_mode = os.environ.get("VL_X402_MODE", "facilitator").strip().lower() or "facilitator"
    facilitator_bearer_present = bool(os.environ.get("VL_X402_FACILITATOR_BEARER") or os.environ.get("CDP_BEARER_TOKEN"))
    facilitator_auth_available = bool(readiness.get("facilitator_auth_available") or facilitator_bearer_present)
    if settlement_mode != "facilitator":
        blockers.append("production_settlement_mode_not_facilitator")
    if not facilitator_auth_available:
        blockers.append("missing_facilitator_auth")
    cdp_supported = {"checked": False}
    if check_cdp_supported:
        cdp_supported = fetch_cdp_supported(workspace=workspace_path, readiness=readiness)
        if not cdp_supported.get("authenticated"):
            blockers.append("cdp_facilitator_supported_auth_failed")
        if cdp_supported.get("authenticated") and not cdp_supported.get("supports_configured_kind"):
            blockers.append("cdp_facilitator_does_not_support_configured_x402_kind")
    cdp_evm_accounts = {"checked": False}
    if discover_cdp_evm_accounts:
        cdp_evm_accounts = fetch_cdp_evm_accounts(
            workspace=workspace_path,
            readiness=readiness,
            reveal_addresses=reveal_cdp_addresses,
        )
    coinbase_app_receive_address = {"checked": False}
    if verify_coinbase_app_receive_address:
        coinbase_app_receive_address = fetch_coinbase_app_receive_address(
            workspace=workspace_path,
            readiness=readiness,
            receive_address=receive_address,
        )
        if not coinbase_app_receive_address.get("authenticated"):
            blockers.append("coinbase_app_receive_address_auth_failed")
        elif not coinbase_app_receive_address.get("address_found"):
            blockers.append("coinbase_app_receive_address_not_found")
    settlement_evidence = {"checked": False}
    if require_settlement_evidence:
        settlement_evidence = load_settlement_evidence(workspace_path)
        if not settlement_evidence.get("valid_live_settlement"):
            blockers.append("missing_valid_live_settlement_evidence")
    remote: dict[str, Any] = {
        "checked": bool(base_url),
        "base_url": base_url,
        "manifest_status": 0,
        "manifest_reachable": False,
        "resource_count": 0,
        "dev_pay_disabled": False,
        "paid_call_route_present": False,
        "paid_route_probe": {"checked": False},
    }

    if base_url:
        status, manifest, error = fetch_json(f"{base_url}/v1/x402/manifest")
        remote["manifest_status"] = status
        remote["manifest_reachable"] = status == 200 and isinstance(manifest, Mapping)
        if error:
            remote["error"] = error
        if isinstance(manifest, Mapping):
            routes = dict(manifest.get("routes", {}))
            resources_raw = manifest.get("resources", [])
            resources = [dict(item) for item in resources_raw if isinstance(item, Mapping)] if isinstance(resources_raw, list) else []
            remote["resource_count"] = int(manifest.get("resource_count") or len(manifest.get("resources", [])) or 0)
            remote["dev_pay_disabled"] = not bool(manifest.get("local_development", {}).get("enabled")) and "local_dev_pay" not in routes
            remote["paid_call_route_present"] = "paid_call" in routes
            remote["manifest_digest"] = digest_payload(manifest, size=24)
            remote["manifest_bazaar_metadata_present"] = any(_has_bazaar_extension(item) for item in resources)
            if remote["paid_call_route_present"] and int(remote["resource_count"]) > 0:
                resource, capability_id = _first_paid_resource(manifest, base_url)
                probe_status, probe_body, probe_headers, probe_error = post_json(resource, _probe_payload())
                requirement = _payment_requirement_from_probe(probe_body, probe_headers)
                accepts = requirement.get("accepts", [])
                accept = accepts[0] if isinstance(accepts, list) and accepts and isinstance(accepts[0], Mapping) else {}
                remote["paid_route_probe"] = {
                    "checked": True,
                    "capability_id": capability_id,
                    "resource": resource,
                    "status": probe_status,
                    "error": probe_error,
                    "payment_required_header_present": bool(_header(probe_headers, "PAYMENT-REQUIRED")),
                    "x_payment_protocol": _header(probe_headers, "X-Payment-Protocol"),
                    "requirement_digest": digest_payload(requirement, size=24) if requirement else "",
                    "requirement_pay_to_matches": bool(expected_pay_to) and accept.get("payTo") == expected_pay_to,
                    "requirement_network_matches": accept.get("network") == os.environ.get("VL_X402_NETWORK", "eip155:8453"),
                    "requirement_asset_matches": accept.get("asset") == os.environ.get("VL_X402_ASSET", "USDC"),
                    "requirement_resource_public": str(accept.get("resource") or "").startswith(base_url),
                    "requirement_bazaar_extension_present": _has_bazaar_extension(accept),
                    "amount_positive": _positive_amount(accept.get("maxAmountRequired") or accept.get("amount")),
                }
    if base_url and not remote["manifest_reachable"]:
        blockers.append("public_x402_manifest_not_reachable")
    if remote["manifest_reachable"] and int(remote["resource_count"]) <= 0:
        blockers.append("public_x402_manifest_has_no_paid_resources")
    if remote["manifest_reachable"] and not remote["dev_pay_disabled"]:
        blockers.append("public_x402_dev_pay_not_disabled")
    if remote["manifest_reachable"] and not remote["paid_call_route_present"]:
        blockers.append("public_x402_paid_call_route_missing")
    if remote["manifest_reachable"] and not remote.get("manifest_bazaar_metadata_present"):
        blockers.append("public_x402_manifest_missing_bazaar_metadata")
    probe = remote.get("paid_route_probe", {})
    if isinstance(probe, Mapping) and probe.get("checked"):
        if int(probe.get("status") or 0) != 402:
            blockers.append("public_x402_paid_call_did_not_return_402")
        if not probe.get("payment_required_header_present"):
            blockers.append("public_x402_payment_required_header_missing")
        if not probe.get("requirement_pay_to_matches"):
            blockers.append("public_x402_requirement_pay_to_mismatch")
        if not probe.get("requirement_network_matches"):
            blockers.append("public_x402_requirement_network_mismatch")
        if not probe.get("requirement_asset_matches"):
            blockers.append("public_x402_requirement_asset_mismatch")
        if not probe.get("requirement_resource_public"):
            blockers.append("public_x402_requirement_resource_not_public_url")
        if not probe.get("requirement_bazaar_extension_present"):
            blockers.append("public_x402_requirement_missing_bazaar_extension")
        if not probe.get("amount_positive"):
            blockers.append("public_x402_requirement_amount_not_positive")

    result = {
        "schema": SCHEMA,
        "workspace": str(workspace_path),
        "ready_for_live_market": len(blockers) == 0,
        "blockers": sorted(set(str(item) for item in blockers)),
        "coinbase": readiness,
        "settlement_mode": settlement_mode,
        "facilitator_bearer_present": facilitator_bearer_present,
        "facilitator_auth_available": facilitator_auth_available,
        "cdp_facilitator_supported": cdp_supported,
        "cdp_evm_accounts": cdp_evm_accounts,
        "coinbase_app_receive_address": coinbase_app_receive_address,
        "settlement_evidence": settlement_evidence,
        "remote": remote,
    }
    result["check_digest"] = digest_payload(_jsonable(result), size=32)
    return result


def main(argv: Sequence[str] | None = None) -> int:
    # Math: the CLI evaluates one readiness vector and exits 0 exactly when all
    # required live-market predicates are true.
    parser = argparse.ArgumentParser(description="Check live Virtual Layer agent-market readiness")
    parser.add_argument("--workspace", default=str(Path(__file__).resolve().parents[1]))
    parser.add_argument("--public-base-url", default=None)
    parser.add_argument(
        "--check-cdp-supported",
        action="store_true",
        help="Safely authenticate to CDP and confirm facilitator-supported x402 schemes/networks.",
    )
    parser.add_argument(
        "--discover-cdp-evm-accounts",
        action="store_true",
        help="Read-only list existing CDP EVM accounts as possible receive addresses; no wallet writes.",
    )
    parser.add_argument(
        "--reveal-cdp-addresses",
        action="store_true",
        help="Include full public EVM account addresses in the output instead of only digests/suffixes.",
    )
    parser.add_argument(
        "--require-settlement-evidence",
        action="store_true",
        help="Require .benchmarks/agent_market_settlement/latest_settlement_evidence.json to contain a valid live settlement.",
    )
    parser.add_argument(
        "--verify-coinbase-app-receive-address",
        action="store_true",
        help="Read-only verify the local payTo appears in the Coinbase App USDC receive-address list.",
    )
    parser.add_argument("--output", default="", help="Optional JSON artifact path for the redacted readiness result.")
    args = parser.parse_args(argv)
    result = run_live_check(
        args.workspace,
        public_base_url=args.public_base_url,
        check_cdp_supported=args.check_cdp_supported,
        discover_cdp_evm_accounts=args.discover_cdp_evm_accounts,
        reveal_cdp_addresses=args.reveal_cdp_addresses,
        require_settlement_evidence=args.require_settlement_evidence,
        verify_coinbase_app_receive_address=args.verify_coinbase_app_receive_address,
    )
    rendered = json.dumps(result, indent=2, sort_keys=True)
    print(rendered)
    if args.output:
        # Math: artifact write stores the exact readiness vector whose digest is
        # printed, so future audits can recompute the same check coordinate.
        output_path = Path(args.output)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(rendered + "\n", encoding="utf-8")
    return 0 if result.get("ready_for_live_market") else 1


if __name__ == "__main__":
    raise SystemExit(main())
