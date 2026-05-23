from __future__ import annotations

import json
from pathlib import Path

import agent_market_live_check as live_check


def _write_coinbase_key(workspace: Path) -> None:
    # Math: a minimal key fixture gives readiness a CDP coordinate without
    # introducing real secret material.
    coinbase_dir = workspace / "coinbase"
    coinbase_dir.mkdir()
    (coinbase_dir / "cdp_api_key.json").write_text(
        json.dumps({"name": "organizations/test/apiKeys/key-live", "privateKey": "-----BEGIN KEY-----\nfixture\n-----END KEY-----"}),
        encoding="utf-8",
    )


def _payment_required_header(*, resource: str = "https://vl.example/v1/x402/call/emulation.vector_add_i64", pay_to: str = "0x0000000000000000000000000000000000000001") -> str:
    # Math: the fixture is the finite x402 requirement vector expected from an
    # unpaid probe against a live paid route.
    return json.dumps(
        {
            "x402Version": 2,
            "invoiceId": "invoice-test",
            "accepts": [
                {
                    "scheme": "exact",
                    "network": "eip155:8453",
                    "asset": "USDC",
                    "payTo": pay_to,
                    "resource": resource,
                    "maxAmountRequired": "1000",
                    "extensions": {
                        "bazaar": {
                            "description": "Virtual Layer test capability",
                            "info": {
                                "input": {"type": "http", "method": "POST", "bodyType": "json"},
                                "output": {"type": "json"},
                            },
                        }
                    },
                }
            ],
        }
    )


def _manifest_resource(resource: str = "https://vl.example/v1/x402/call/emulation.vector_add_i64") -> dict:
    # Math: a Bazaar-ready resource carries the route coordinate plus metadata
    # extension that discovery can index after settlement.
    return {
        "resource": resource,
        "metadata": {
            "bazaar": {
                "description": "Virtual Layer test capability",
                "info": {
                    "input": {"type": "http", "method": "POST", "bodyType": "json"},
                    "output": {"type": "json"},
                },
            }
        },
    }


def _fake_probe_402(url: str, payload, *, timeout: float = 10.0):
    # Math: a correct non-spending paid-route probe returns 402 plus the
    # PAYMENT-REQUIRED constraint header.
    return 402, {"detail": {"status": 402}}, {
        "PAYMENT-REQUIRED": _payment_required_header(resource=url),
        "X-Payment-Protocol": "x402",
    }, ""


def test_live_check_reports_manual_blockers_without_env(tmp_path: Path, monkeypatch) -> None:
    _write_coinbase_key(tmp_path)
    monkeypatch.delenv("VL_X402_PAY_TO", raising=False)
    monkeypatch.delenv("VL_PUBLIC_BASE_URL", raising=False)
    monkeypatch.delenv("VL_X402_FACILITATOR_BEARER", raising=False)
    monkeypatch.delenv("CDP_BEARER_TOKEN", raising=False)

    result = live_check.run_live_check(tmp_path)

    assert result["ready_for_live_market"] is False
    assert "missing_receive_wallet_address_VL_X402_PAY_TO" in result["blockers"]
    assert "missing_public_base_url_for_bazaar_crawl" in result["blockers"]
    assert "missing_facilitator_auth" not in result["blockers"]
    assert result["facilitator_auth_available"] is True
    assert result["remote"]["checked"] is False


def test_live_check_accepts_safe_public_manifest(tmp_path: Path, monkeypatch) -> None:
    # Math: readiness becomes true when local seller coordinates exist and the
    # public manifest exposes paid resources while hiding the dev pay edge.
    _write_coinbase_key(tmp_path)
    monkeypatch.setenv("VL_X402_PAY_TO", "0x0000000000000000000000000000000000000001")
    monkeypatch.setenv("VL_PUBLIC_BASE_URL", "https://vl.example")
    monkeypatch.delenv("VL_X402_FACILITATOR_BEARER", raising=False)
    monkeypatch.delenv("CDP_BEARER_TOKEN", raising=False)

    def fake_fetch_json(url: str, *, timeout: float = 10.0):
        return 200, {
            "schema": "intelligent_emulation.x402_marketplace.v1",
            "resource_count": 1,
            "routes": {"paid_call": "/v1/x402/call/{capability_id}"},
            "local_development": {"enabled": False},
            "resources": [_manifest_resource()],
        }, ""

    monkeypatch.setattr(live_check, "fetch_json", fake_fetch_json)
    monkeypatch.setattr(live_check, "post_json", _fake_probe_402)
    result = live_check.run_live_check(tmp_path)

    assert result["ready_for_live_market"] is True
    assert result["blockers"] == []
    assert result["facilitator_bearer_present"] is False
    assert result["facilitator_auth_available"] is True
    assert result["remote"]["dev_pay_disabled"] is True
    assert result["remote"]["paid_call_route_present"] is True
    assert result["remote"]["paid_route_probe"]["status"] == 402
    assert result["remote"]["paid_route_probe"]["requirement_pay_to_matches"] is True
    assert result["remote"]["paid_route_probe"]["requirement_resource_public"] is True
    assert result["remote"]["manifest_bazaar_metadata_present"] is True
    assert result["remote"]["paid_route_probe"]["requirement_bazaar_extension_present"] is True


def test_live_check_blocks_public_dev_pay_route(tmp_path: Path, monkeypatch) -> None:
    _write_coinbase_key(tmp_path)
    monkeypatch.setenv("VL_X402_PAY_TO", "0x0000000000000000000000000000000000000001")
    monkeypatch.setenv("VL_PUBLIC_BASE_URL", "https://vl.example")
    monkeypatch.delenv("VL_X402_FACILITATOR_BEARER", raising=False)
    monkeypatch.delenv("CDP_BEARER_TOKEN", raising=False)

    def fake_fetch_json(url: str, *, timeout: float = 10.0):
        return 200, {
            "resource_count": 1,
            "routes": {"paid_call": "/v1/x402/call/{capability_id}", "local_dev_pay": "/v1/x402/dev/pay"},
            "local_development": {"enabled": True},
        }, ""

    monkeypatch.setattr(live_check, "fetch_json", fake_fetch_json)
    monkeypatch.setattr(live_check, "post_json", _fake_probe_402)
    result = live_check.run_live_check(tmp_path)

    assert result["ready_for_live_market"] is False
    assert "public_x402_dev_pay_not_disabled" in result["blockers"]


def test_live_check_blocks_paid_route_requirement_mismatch(tmp_path: Path, monkeypatch) -> None:
    # Math: public readiness requires the live 402 requirement to bind the same
    # seller address and public resource advertised by the manifest.
    _write_coinbase_key(tmp_path)
    monkeypatch.setenv("VL_X402_PAY_TO", "0x0000000000000000000000000000000000000001")
    monkeypatch.setenv("VL_PUBLIC_BASE_URL", "https://vl.example")

    def fake_fetch_json(url: str, *, timeout: float = 10.0):
        return 200, {
            "resource_count": 1,
            "routes": {"paid_call": "/v1/x402/call/{capability_id}"},
            "local_development": {"enabled": False},
            "resources": [_manifest_resource()],
        }, ""

    def fake_post_json(url: str, payload, *, timeout: float = 10.0):
        return 402, {"detail": {}}, {
            "PAYMENT-REQUIRED": _payment_required_header(resource="/v1/x402/call/emulation.vector_add_i64", pay_to="0x0000000000000000000000000000000000000002"),
            "X-Payment-Protocol": "x402",
        }, ""

    monkeypatch.setattr(live_check, "fetch_json", fake_fetch_json)
    monkeypatch.setattr(live_check, "post_json", fake_post_json)
    result = live_check.run_live_check(tmp_path)

    assert result["ready_for_live_market"] is False
    assert "public_x402_requirement_pay_to_mismatch" in result["blockers"]
    assert "public_x402_requirement_resource_not_public_url" in result["blockers"]


def test_live_check_blocks_missing_bazaar_metadata(tmp_path: Path, monkeypatch) -> None:
    """Bazaar readiness requires manifest and 402 requirement extensions."""
    _write_coinbase_key(tmp_path)
    monkeypatch.setenv("VL_X402_PAY_TO", "0x0000000000000000000000000000000000000001")
    monkeypatch.setenv("VL_PUBLIC_BASE_URL", "https://vl.example")

    def fake_fetch_json(url: str, *, timeout: float = 10.0):
        return 200, {
            "resource_count": 1,
            "routes": {"paid_call": "/v1/x402/call/{capability_id}"},
            "local_development": {"enabled": False},
            "resources": [{"resource": "https://vl.example/v1/x402/call/emulation.vector_add_i64"}],
        }, ""

    def fake_post_json(url: str, payload, *, timeout: float = 10.0):
        return 402, {"detail": {}}, {
            "PAYMENT-REQUIRED": json.dumps(
                {
                    "x402Version": 2,
                    "invoiceId": "invoice-test",
                    "accepts": [
                        {
                            "scheme": "exact",
                            "network": "eip155:8453",
                            "asset": "USDC",
                            "payTo": "0x0000000000000000000000000000000000000001",
                            "resource": url,
                            "maxAmountRequired": "1000",
                        }
                    ],
                }
            ),
            "X-Payment-Protocol": "x402",
        }, ""

    monkeypatch.setattr(live_check, "fetch_json", fake_fetch_json)
    monkeypatch.setattr(live_check, "post_json", fake_post_json)
    result = live_check.run_live_check(tmp_path)

    assert result["ready_for_live_market"] is False
    assert "public_x402_manifest_missing_bazaar_metadata" in result["blockers"]
    assert "public_x402_requirement_missing_bazaar_extension" in result["blockers"]


def test_live_check_blocks_malformed_wallet_and_local_url(tmp_path: Path, monkeypatch) -> None:
    # Math: a non-empty seller coordinate is still invalid if it sits outside
    # the address grammar or public-HTTPS URL subset.
    _write_coinbase_key(tmp_path)
    monkeypatch.setenv("VL_X402_PAY_TO", "0x-not-a-wallet")
    monkeypatch.setenv("VL_PUBLIC_BASE_URL", "http://127.0.0.1:8080")
    monkeypatch.delenv("VL_X402_FACILITATOR_BEARER", raising=False)
    monkeypatch.delenv("CDP_BEARER_TOKEN", raising=False)

    result = live_check.run_live_check(tmp_path)

    assert result["ready_for_live_market"] is False
    assert "invalid_receive_wallet_address:invalid_evm_address" in result["blockers"]
    assert "invalid_public_base_url:not_public_https" in result["blockers"]


def test_live_check_discovers_cdp_evm_accounts_read_only_and_redacted(tmp_path: Path, monkeypatch) -> None:
    # Math: account discovery is evidence only: GET account coordinates, avoid
    # wallet-auth/write paths, and redact full addresses unless explicitly asked.
    _write_coinbase_key(tmp_path)
    monkeypatch.delenv("VL_X402_PAY_TO", raising=False)
    monkeypatch.delenv("VL_PUBLIC_BASE_URL", raising=False)

    def fake_signed_get_json(*, workspace: Path, readiness, url: str, timeout: float = 10.0):
        assert url == "https://api.cdp.coinbase.com/platform/v2/evm/accounts"
        return 200, {
            "accounts": [
                {
                    "address": "0x0000000000000000000000000000000000000001",
                    "name": "treasury",
                    "policies": ["123e4567-e89b-12d3-a456-426614174000"],
                    "createdAt": "2026-05-12T20:00:00Z",
                    "updatedAt": "2026-05-12T20:00:00Z",
                }
            ]
        }

    monkeypatch.setattr(live_check, "_signed_cdp_get_json", fake_signed_get_json)
    result = live_check.run_live_check(tmp_path, discover_cdp_evm_accounts=True)
    accounts = result["cdp_evm_accounts"]

    assert accounts["authenticated"] is True
    assert accounts["read_only"] is True
    assert accounts["wallet_auth_used"] is False
    assert accounts["write_attempted"] is False
    assert accounts["account_count"] == 1
    assert accounts["accounts"][0]["address"]["suffix"] == "0001"
    assert "address" not in accounts["accounts"][0]["address"]
    assert "candidate_pay_to" not in accounts


def test_live_check_verifies_coinbase_app_receive_address_read_only(tmp_path: Path, monkeypatch) -> None:
    # Math: Coinbase App receive-address verification proves the local payTo
    # still appears in the exchange receive-address list without writes.
    _write_coinbase_key(tmp_path)
    coinbase_dir = tmp_path / "coinbase"
    (coinbase_dir / "virtual_layer_x402_receive_address.json").write_text(
        json.dumps(
            {
                "address": "0x0000000000000000000000000000000000000001",
                "asset": "USDC",
                "x402_network": "eip155:8453",
                "spend_or_trade_attempted": False,
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.delenv("VL_X402_PAY_TO", raising=False)

    def fake_signed_get_json(*, workspace: Path, readiness, url: str, timeout: float = 10.0):
        if url == "https://api.coinbase.com/v2/accounts":
            return 200, {
                "data": [
                    {
                        "id": "account-usdc",
                        "name": "USDC Wallet",
                        "type": "wallet",
                        "currency": {"code": "USDC"},
                    }
                ]
            }
        assert url == "https://api.coinbase.com/v2/accounts/account-usdc/addresses"
        return 200, {
            "data": [
                {
                    "id": "address-1",
                    "address": "0x0000000000000000000000000000000000000001",
                    "network": "base",
                    "resource": "addresses",
                }
            ]
        }

    monkeypatch.setattr(live_check, "_signed_cdp_get_json", fake_signed_get_json)
    result = live_check.run_live_check(tmp_path, verify_coinbase_app_receive_address=True)
    proof = result["coinbase_app_receive_address"]

    assert proof["authenticated"] is True
    assert proof["read_only"] is True
    assert proof["write_attempted"] is False
    assert proof["address_found"] is True
    assert proof["address"]["suffix"] == "0001"
    assert "address" not in proof["address"]
    assert "coinbase_app_receive_address_not_found" not in result["blockers"]


def test_live_check_can_require_valid_settlement_evidence(tmp_path: Path, monkeypatch) -> None:
    # Math: posting readiness can be strengthened by requiring the persisted
    # live-settlement proof coordinate, not only public deployment reachability.
    _write_coinbase_key(tmp_path)
    monkeypatch.setenv("VL_X402_PAY_TO", "0x0000000000000000000000000000000000000001")
    monkeypatch.setenv("VL_PUBLIC_BASE_URL", "https://vl.example")

    def fake_fetch_json(url: str, *, timeout: float = 10.0):
        return 200, {
            "resource_count": 1,
            "routes": {"paid_call": "/v1/x402/call/{capability_id}"},
            "local_development": {"enabled": False},
            "resources": [_manifest_resource()],
        }, ""

    monkeypatch.setattr(live_check, "fetch_json", fake_fetch_json)
    monkeypatch.setattr(live_check, "post_json", _fake_probe_402)

    missing = live_check.run_live_check(tmp_path, require_settlement_evidence=True)
    assert missing["ready_for_live_market"] is False
    assert "missing_valid_live_settlement_evidence" in missing["blockers"]

    evidence_dir = tmp_path / ".benchmarks" / "agent_market_settlement"
    evidence_dir.mkdir(parents=True)
    (evidence_dir / "latest_settlement_evidence.json").write_text(
        json.dumps(
            {
                "valid_live_settlement": True,
                "evidence_digest": "settlement-digest",
                "settlement": {"amount": "1000", "asset": "USDC", "network": "eip155:8453", "reason": "facilitator_settled"},
                "blockers": [],
            }
        ),
        encoding="utf-8",
    )
    present = live_check.run_live_check(tmp_path, require_settlement_evidence=True)
    assert "missing_valid_live_settlement_evidence" not in present["blockers"]
    assert present["settlement_evidence"]["valid_live_settlement"] is True
