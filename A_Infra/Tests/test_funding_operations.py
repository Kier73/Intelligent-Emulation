from __future__ import annotations

"""Tests for receive-only funding operations planning.

Math: a funding operations plan is valid when proof coordinates, receive
address state, channel scores, and the buyer packet all hash into one receipt
without spending, trading, key export, or external account creation.
"""

import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from agent_machine_api import AgentMachineAPI
from funding_operations import (
    build_funding_operations_plan,
    build_saleable_capability_catalog,
    derive_funding_channels,
    run_pow_microbenchmark,
)
from virtual_layer_service import ServiceSettings, service_manifest


def _write_json(path: Path, payload: dict) -> None:
    # Math: each fixture occupies the same JSON evidence coordinate as a real
    # run artifact.
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")


def _fake_project(tmp_path: Path) -> Path:
    # Math: fake project geometry mirrors the production root with A_Infra,
    # coinbase, distribution, and .benchmarks as sibling coordinates.
    project = tmp_path / "project"
    (project / "A_Infra" / "distribution").mkdir(parents=True)
    (project / "coinbase").mkdir()
    _write_json(
        project / "coinbase" / "virtual_layer_x402_receive_address.json",
        {
            "address": "0x0000000000000000000000000000000000000001",
            "asset": "USDC",
            "network": "base",
            "x402_network": "eip155:8453",
            "spend_or_trade_attempted": False,
        },
    )
    _write_json(
        project / ".benchmarks" / "agent_market_proof_campaign" / "latest_summary.json",
        {"status": "passed", "failed_count": 0, "passed_count": 28, "evidence_digest": "proof-digest"},
    )
    _write_json(
        project / ".benchmarks" / "agent_market_live_check" / "latest_public_tunnel_check.json",
        {"ready_for_live_market": True, "check_digest": "public-digest"},
    )
    _write_json(
        project / ".benchmarks" / "agent_market_live_check" / "latest_market_posting_check.json",
        {"ready_for_live_market": False, "blockers": ["missing_valid_live_settlement_evidence"], "check_digest": "posting-digest"},
    )
    return project


def test_pow_microbenchmark_is_benchmark_only() -> None:
    """PoW benchmark should measure search capacity without activating mining."""
    result = run_pow_microbenchmark(64, seed="test")

    assert result["benchmark_only"] is True
    assert result["iterations"] == 64
    assert result["hash_rate_hps"] > 0
    assert result["best_leading_zero_bits"] >= 0


def test_funding_channels_keep_mining_inactive(tmp_path: Path) -> None:
    """Channel derivation should rank x402/direct paths above inactive mining."""
    project = _fake_project(tmp_path)
    summary = build_funding_operations_plan(project / "A_Infra", output_root=tmp_path / "ops", benchmark_iterations=64)
    saleable_ids = {item["capability_id"] for item in summary["buyer_packet"]["saleable_capabilities"]}

    assert summary["failed_count"] == 0
    assert summary["spend_trade_or_key_export_attempted"] is False
    assert summary["buyer_packet"]["pay_to"] == "0x0000000000000000000000000000000000000001"
    assert {
        "wasm.invoke",
        "chip.anf_compile",
        "gpu.process_run",
        "api_vli.field_map",
        "api_vli.economic_closure",
        "funding.operations_plan",
    } <= saleable_ids
    assert summary["buyer_packet"]["routes"]["api_vli_economic_closure"] == "/v1/call/api_vli.economic_closure"
    assert summary["channels"][0]["channel_id"] in {"direct_agent_compute_contract", "x402_agent_paid_compute"}
    assert any(channel["channel_id"] == "crypto_pow_mining" for channel in summary["channels"])
    assert summary["mining"]["activated"] is False
    assert Path(summary["latest_path"]).exists()
    assert Path(summary["buyer_packet_path"]).exists()
    assert Path(summary["private_log"]["log_path"]).exists()


def test_saleable_capability_catalog_prioritizes_closed_compute_surfaces(tmp_path: Path) -> None:
    """Buyer catalog should name exact x402 routes for newly closed surfaces."""
    project = _fake_project(tmp_path)
    catalog = build_saleable_capability_catalog(project, max_items=6)
    ids = [item["capability_id"] for item in catalog]

    assert ids[:4] == ["wasm.invoke", "chip.anf_compile", "gpu.process_run", "gpu.process_commit_mathbyte_state"]
    assert ids[5] == "api_vli.field_map"
    assert all(item["route"] == f"/v1/x402/call/{item['capability_id']}" for item in catalog)
    assert all(item["proof_contract_present"] for item in catalog)


def test_derive_funding_channels_reports_settlement_blocker() -> None:
    """Unsettled x402 channel must expose the funded-settlement blocker."""
    channels = derive_funding_channels(
        evidence={
            "agent_market_proof": {"present": True, "failed_count": 0},
            "public_tunnel_check": {"ready_for_live_market": True},
            "market_posting_check": {"ready_for_live_market": False},
            "settlement_evidence": {"present": False},
        },
        receive_address={"address": "0x0000000000000000000000000000000000000001", "network": "eip155:8453"},
        bazaar={"indexed_count": 0},
        mining={"status": "benchmark_only_not_activated", "requires_manual_inputs": ["target coin"]},
    )
    x402 = next(item for item in channels if item["channel_id"] == "x402_agent_paid_compute")

    assert x402["status"] == "blocked_until_funded_settlement"
    assert "missing_funded_live_x402_settlement" in x402["blockers"]
    assert "bazaar_not_indexed_until_successful_settlement" in x402["blockers"]


def test_agent_api_exposes_funding_operations_plan(tmp_path: Path) -> None:
    """Agent API should expose and receipt the funding operations plan."""
    project = _fake_project(tmp_path)
    api = AgentMachineAPI(root=project / "A_Infra", state_root=tmp_path / "agent_state")
    ids = {item["capability_id"] for item in api.discover()["capabilities"]}
    assert "funding.operations_plan" in ids

    result = api.call(
        "funding.operations_plan",
        {
            "output_root": str(tmp_path / "api_ops"),
            "benchmark_iterations": 64,
        },
    )

    assert result["status"] == "modeled"
    assert result["receipt"]["proof"]["proven"] is True
    assert result["result"]["buyer_packet"]["packet_digest"]
    assert result["result"]["spend_trade_or_key_export_attempted"] is False


def test_service_manifest_exposes_funding_operations_plan(tmp_path: Path) -> None:
    """HTTP manifest should advertise the funding operations route."""
    settings = ServiceSettings(root=ROOT, state_root=tmp_path / "state")
    manifest = service_manifest(settings)

    assert manifest["routes"]["funding_operations_plan"] == "/v1/call/funding.operations_plan"
