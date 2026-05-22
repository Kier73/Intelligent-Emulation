from __future__ import annotations

"""Tests for the executable Virtual Layer goal completion audit.

Math: completion is the conjunction of all required checklist predicates; one
missing live-settlement coordinate must keep the global goal incomplete.
"""

import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from goal_completion_audit import REQUIRED_EVENT_GROUPS, build_completion_audit


def _write_json(path: Path, payload: dict) -> None:
    # Math: each fixture is one finite artifact coordinate in the audit graph.
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")


def _all_events() -> list[dict]:
    # Math: event coverage is the union of every required capability basis.
    events = []
    for names in REQUIRED_EVENT_GROUPS.values():
        for name in names:
            events.append({"event": name, "passed": True})
    return events


def _fake_project(tmp_path: Path, *, complete: bool) -> Path:
    # Math: the fake project mirrors the production artifact coordinates while
    # toggling only the live-settlement/durable-host/indexing predicates.
    project = tmp_path / ("complete" if complete else "blocked")
    public_base = "https://virtual-layer.example" if complete else "https://demo.trycloudflare.com"
    proof_digest = "proof-digest"
    public_digest = "public-digest"
    posting_digest = "posting-digest"
    funding_digest = "funding-digest"
    packet_digest = "packet-digest"
    endpoint_model_digest = "endpoint-model-digest"
    _write_json(
        project / ".benchmarks" / "agent_market_proof_campaign" / "latest_summary.json",
        {
            "status": "passed",
            "run_id": "run",
            "passed_count": len(_all_events()),
            "failed_count": 0,
            "evidence_digest": proof_digest,
            "events": _all_events(),
        },
    )
    _write_json(
        project / ".benchmarks" / "agent_market_live_check" / "latest_public_tunnel_check.json",
        {
            "ready_for_live_market": True,
            "check_digest": public_digest,
            "blockers": [],
            "remote": {
                "base_url": public_base,
                "dev_pay_disabled": True,
                "manifest_bazaar_metadata_present": True,
                "paid_route_probe": {
                    "status": 402,
                    "requirement_pay_to_matches": True,
                    "requirement_network_matches": True,
                    "requirement_asset_matches": True,
                    "requirement_resource_public": True,
                    "amount_positive": True,
                    "requirement_bazaar_extension_present": True,
                },
            },
        },
    )
    _write_json(
        project / ".benchmarks" / "agent_market_live_check" / "latest_market_posting_check.json",
        {
            "ready_for_live_market": complete,
            "check_digest": posting_digest,
            "blockers": [] if complete else ["missing_valid_live_settlement_evidence"],
        },
    )
    if complete:
        _write_json(
            project / ".benchmarks" / "agent_market_settlement" / "latest_settlement_evidence.json",
            {"valid_live_settlement": True},
        )
        _write_json(
            project / "A_Infra" / "distribution" / "x402_buyer_settlement_request.json",
            {
                "schema": "intelligent_emulation.x402_buyer_settlement_request.v1",
                "status": "ready_for_buyer_payment",
                "request_digest": "settlement-request-digest",
                "payment": {
                    "requirement_status": 402,
                    "requirement_digest": "payment-requirement-digest",
                },
            },
        )
    _write_json(
        project / ".benchmarks" / "funding_operations" / "latest_summary.json",
        {
            "evidence_digest": funding_digest,
            "spend_trade_or_key_export_attempted": False,
            "receive_address": {
                "present": True,
                "asset": "USDC",
                "network": "eip155:8453",
                "address_digest": "addr",
                "spend_or_trade_attempted": False,
            },
            "bazaar": {"status": 200 if complete else 404, "indexed_count": 1 if complete else 0},
            "mining": {
                "status": "benchmark_only_not_activated",
                "activated": False,
                "spend_or_trade_attempted": False,
                "pow_benchmark": {"hash_rate_hps": 1.0},
                "requires_manual_inputs": [] if complete else ["target coin"],
            },
        },
    )
    _write_json(project / "A_Infra" / "distribution" / "agent_funding_operations_packet.json", {"packet_digest": packet_digest})
    _write_json(project / "A_Infra" / "distribution" / "agent_market_deployment_packet.json", {"schema": "deployment"})
    endpoint_model = {
        "schema": "intelligent_emulation.virtual_layer_public_endpoint_model.v1",
        "status": "bazaar_indexed_and_revenue_ready" if complete else "payment_requirement_captured_but_inactive",
        "model_digest": endpoint_model_digest,
        "mathbyte_encoding": {"byte_profile": {"byte_length": 123}},
    }
    _write_json(project / "A_Infra" / "distribution" / "virtual_layer_public_endpoint_model.json", endpoint_model)
    _write_json(
        project / ".benchmarks" / "x402_durable_endpoint_operator" / "latest_summary.json",
        {
            "status": endpoint_model["status"],
            "model_digest": endpoint_model_digest,
            "public_endpoint_model": endpoint_model,
            "state": {"status": endpoint_model["status"]},
        },
    )
    _write_json(
        project / "A_Infra" / "distribution" / "agent_product_manifest.json",
        {
            "evidence": {
                "latest_evidence_digest": proof_digest,
                "latest_live_check_digest": public_digest,
                "latest_market_posting_check_digest": posting_digest,
                "latest_funding_operations_digest": funding_digest,
                "latest_agent_funding_packet_digest": packet_digest,
                "latest_public_endpoint_model_digest": endpoint_model_digest,
                "latest_regression_tests": "202 passed",
            }
        },
    )
    return project


def test_completion_audit_blocks_without_live_settlement_and_durable_host(tmp_path: Path) -> None:
    """Missing production settlement and durable host should keep the goal open."""
    summary = build_completion_audit(_fake_project(tmp_path, complete=False))

    assert summary["goal_complete"] is False
    assert summary["status"] == "blocked"
    assert "missing_valid_live_settlement_evidence" in summary["blockers"]
    assert "durable_public_https_host_not_selected" in summary["blockers"]
    assert "bazaar_merchant_not_indexed_until_successful_settlement" in summary["blockers"]


def test_completion_audit_can_mark_complete_when_required_evidence_exists(tmp_path: Path) -> None:
    """All required predicates covered should produce a complete audit."""
    summary = build_completion_audit(_fake_project(tmp_path, complete=True))

    assert summary["goal_complete"] is True
    assert summary["status"] == "complete"
    assert summary["blockers"] == []
