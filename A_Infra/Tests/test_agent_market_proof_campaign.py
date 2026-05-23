from __future__ import annotations

import json
from pathlib import Path

import agent_market_proof_campaign as campaign


def test_coinbase_readiness_redacts_secret_material(tmp_path: Path, monkeypatch) -> None:
    # Math: readiness is a projection from a secret-bearing key file to a
    # publishable vector; the private scalar must collapse to metadata only.
    coinbase_dir = tmp_path / "coinbase"
    coinbase_dir.mkdir()
    secret = "-----BEGIN TEST PRIVATE KEY-----\nabc123\n-----END TEST PRIVATE KEY-----"
    (coinbase_dir / "cdp_api_key.json").write_text(
        json.dumps({"name": "organizations/test/apiKeys/key-1", "privateKey": secret}),
        encoding="utf-8",
    )
    monkeypatch.delenv("VL_X402_PAY_TO", raising=False)
    monkeypatch.delenv("VL_PUBLIC_BASE_URL", raising=False)
    monkeypatch.delenv("VL_X402_FACILITATOR_BEARER", raising=False)
    monkeypatch.delenv("CDP_BEARER_TOKEN", raising=False)

    readiness = campaign.coinbase_readiness(tmp_path)
    encoded = json.dumps(readiness, sort_keys=True)

    assert readiness["cdp_api_key"]["present"] is True
    assert readiness["cdp_api_key"]["has_private_key"] is True
    assert readiness["facilitator_auth_available"] is True
    assert "missing_facilitator_auth" not in readiness["manual_blockers"]
    assert "missing_receive_wallet_address_VL_X402_PAY_TO" in readiness["manual_blockers"]
    assert secret not in encoded
    assert "abc123" not in encoded


def test_coinbase_readiness_rejects_invalid_live_coordinates(tmp_path: Path, monkeypatch) -> None:
    # Math: live-market coordinates must satisfy address and URL grammars, not
    # merely be non-empty strings.
    coinbase_dir = tmp_path / "coinbase"
    coinbase_dir.mkdir()
    (coinbase_dir / "cdp_api_key.json").write_text(
        json.dumps({"name": "organizations/test/apiKeys/key-1", "privateKey": "-----BEGIN KEY-----\nsecret\n-----END KEY-----"}),
        encoding="utf-8",
    )
    monkeypatch.setenv("VL_X402_PAY_TO", "not-an-address")
    monkeypatch.setenv("VL_X402_NETWORK", "eip155:8453")
    monkeypatch.setenv("VL_PUBLIC_BASE_URL", "http://localhost:8080")

    readiness = campaign.coinbase_readiness(tmp_path)

    assert readiness["pay_to_validation"]["valid"] is False
    assert readiness["public_base_url_validation"]["valid"] is False
    assert "invalid_receive_wallet_address:invalid_evm_address" in readiness["manual_blockers"]
    assert "invalid_public_base_url:not_public_https" in readiness["manual_blockers"]


def test_coinbase_readiness_discovers_receive_scoped_key_filename(tmp_path: Path, monkeypatch) -> None:
    # Math: when multiple CDP key coordinates exist, receive-scoped filenames
    # are preferred over full-permission fallback files.
    coinbase_dir = tmp_path / "coinbase"
    coinbase_dir.mkdir()
    (coinbase_dir / "cdp_api_key_full_perm.json").write_text(
        json.dumps({"name": "organizations/test/apiKeys/full", "privateKey": "-----BEGIN KEY-----\nfull\n-----END KEY-----"}),
        encoding="utf-8",
    )
    (coinbase_dir / "cdp_api_key_recieve.json").write_text(
        json.dumps({"name": "organizations/test/apiKeys/receive", "privateKey": "-----BEGIN KEY-----\nreceive\n-----END KEY-----"}),
        encoding="utf-8",
    )
    monkeypatch.delenv("VL_X402_CDP_KEY_FILE", raising=False)

    readiness = campaign.coinbase_readiness(tmp_path)

    assert readiness["cdp_api_key"]["present"] is True
    assert readiness["cdp_api_key"]["path"].endswith("cdp_api_key_recieve.json")
    assert readiness["facilitator_auth_available"] is True


def test_coinbase_readiness_uses_receive_address_file_when_env_missing(tmp_path: Path, monkeypatch) -> None:
    # Math: a public receive-address artifact can supply the seller payTo
    # coordinate without embedding it in process environment variables.
    coinbase_dir = tmp_path / "coinbase"
    coinbase_dir.mkdir()
    (coinbase_dir / "cdp_api_key_recieve.json").write_text(
        json.dumps({"name": "organizations/test/apiKeys/receive", "privateKey": "-----BEGIN KEY-----\nreceive\n-----END KEY-----"}),
        encoding="utf-8",
    )
    (coinbase_dir / "virtual_layer_x402_receive_address.json").write_text(
        json.dumps(
            {
                "address": "0x0000000000000000000000000000000000000001",
                "x402_network": "eip155:8453",
                "asset": "USDC",
                "spend_or_trade_attempted": False,
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.delenv("VL_X402_PAY_TO", raising=False)
    monkeypatch.setenv("VL_X402_NETWORK", "eip155:8453")

    readiness = campaign.coinbase_readiness(tmp_path)

    assert readiness["pay_to_present"] is True
    assert readiness["pay_to_source"] == "coinbase_receive_address_file"
    assert readiness["pay_to_validation"]["valid"] is True
    assert "missing_receive_wallet_address_VL_X402_PAY_TO" not in readiness["manual_blockers"]


def test_run_campaign_writes_market_bundle_with_stubbed_events(tmp_path: Path, monkeypatch) -> None:
    # Math: the campaign fold maps finite proof events to a stable market
    # evidence digest and human-readable markdown projection.
    workspace = tmp_path / "workspace"
    (workspace / "A_Infra").mkdir(parents=True)
    (workspace / "coinbase").mkdir()
    (workspace / "coinbase" / "cdp_api_key.json").write_text(
        json.dumps({"name": "organizations/test/apiKeys/key-2", "privateKey": "-----BEGIN KEY-----\nsecret\n-----END KEY-----"}),
        encoding="utf-8",
    )

    monkeypatch.setattr(
        campaign,
        "run_x402_local_proof",
        lambda root, state_root: {"event": "x402.local_paid_loop", "category": "x402", "passed": True, "receipt_digest": "x"},
    )
    monkeypatch.setattr(
        campaign,
        "run_api_campaign",
        lambda root, state_root, output_root, profile: [
            {"event": "emulation.vector_add_i64", "category": "math_utility", "passed": True, "receipt_digest": "r"}
        ],
    )
    monkeypatch.setattr(
        campaign,
        "run_bit_predict_campaign",
        lambda workspace, profile: [{"event": "8bit.vl_emulator", "category": "bit_predict", "passed": True, "output_digest": "b"}],
    )

    summary = campaign.run_campaign(workspace, output_root=tmp_path / "out", profile="smoke")
    summary_path = Path(summary["summary_path"])
    markdown_path = Path(summary["market_markdown_path"])

    assert summary["status"] == "passed"
    assert summary["passed_count"] == 3
    assert summary["failed_count"] == 0
    assert summary_path.exists()
    assert markdown_path.exists()
    assert (tmp_path / "out" / "latest_summary.json").exists()
    assert "secret" not in summary_path.read_text(encoding="utf-8")
    assert "Passed: `3` / `3`" in markdown_path.read_text(encoding="utf-8")


def test_run_api_campaign_compacts_nested_reproducible_proof_state(tmp_path: Path, monkeypatch) -> None:
    # Math: a nested proof state coordinate should depend on H(output_root)
    # rather than on the full outer campaign path, so VM receipt paths stay
    # bounded even when the parent proof run has a long name.
    class DummyAPI:
        def __init__(self, **_: object) -> None:
            pass

    calls: list[tuple[str, dict[str, object]]] = []

    def fake_event_from_call(api: object, capability_id: str, payload: dict[str, object], **_: object) -> dict[str, object]:
        calls.append((capability_id, payload))
        return {"event": capability_id, "category": "stub", "passed": True}

    monkeypatch.setattr(campaign, "AgentMachineAPI", DummyAPI)
    monkeypatch.setattr(campaign, "event_from_call", fake_event_from_call)

    root = tmp_path / "workspace"
    output_root = tmp_path / ("outer_market_proof_" + ("x" * 80))
    state_root = tmp_path / ("outer_market_state_" + ("y" * 80))

    campaign.run_api_campaign(root, state_root, output_root, profile="smoke")

    payload = next(payload for capability_id, payload in calls if capability_id == "benchmark.reproducible_proof")
    compact_id = campaign.digest_payload(str(output_root / "reproducible_proof"), size=8)
    expected_state_root = tmp_path / ".benchmarks" / "amp_nested" / compact_id / "state_reproducible_proof"

    assert payload["output_root"] == str(output_root / "reproducible_proof")
    assert payload["state_root"] == str(expected_state_root)
    assert len(compact_id) == 16
