from __future__ import annotations

import json
from pathlib import Path

from agent_machine_api import AgentMachineAPI
from autonomous_revenue_router import allocate_revenue, build_autonomous_revenue_router


A_INFRA = Path(__file__).resolve().parents[1]


def _write_json(path: Path, payload: dict) -> None:
    # Math: fixtures are finite JSON coordinates matching production artifacts.
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")


def _fake_project(tmp_path: Path) -> Path:
    # Math: project topology mirrors root/A_Infra/Coinbase/.benchmarks.
    project = tmp_path / "project"
    (project / "A_Infra").mkdir(parents=True)
    (project / "Coinbase").mkdir()
    _write_json(
        project / "Coinbase" / "virtual_layer_x402_receive_address.json",
        {
            "address": "0x0000000000000000000000000000000000000001",
            "asset": "USDC",
            "network": "base",
            "x402_network": "eip155:8453",
            "spend_or_trade_attempted": False,
        },
    )
    _write_json(
        project / "Coinbase" / "extraction_config.json",
        {
            "network": {"chain_id": 8453},
            "contracts": {
                "smart_account": "0x0000000000000000000000000000000000000002",
                "profit_receiver": "0x0000000000000000000000000000000000000001",
            },
            "execution": {
                "enable_live_execution": False,
                "cdp_paymaster_url": "",
                "require_zero_cost_proof": True,
                "zero_cost_sponsorship_proven": False,
            },
        },
    )
    _write_json(
        project / ".benchmarks" / "public_rpc_quorum" / "latest_summary.json",
        {
            "schema": "intelligent_emulation.public_rpc_quorum_collector.v1",
            "status": "confirmed",
            "target_block": 42,
            "confirmed_ground_count": 1,
            "evidence_digest": "quorum-digest",
        },
    )
    return project


def test_allocate_revenue_preserves_integer_total() -> None:
    result = allocate_revenue(10_003, {"gas_reserve": 0.5, "execution_relay_reserve": 0.25, "proof_expansion": 0.25})

    assert sum(result["allocations_atomic"].values()) == 10_003
    assert result["allocations_atomic"]["gas_reserve"] > 0


def test_autonomous_revenue_router_unlocks_post_settlement_routes(tmp_path: Path) -> None:
    project = _fake_project(tmp_path)
    summary = build_autonomous_revenue_router(
        {
            "workspace": str(project / "A_Infra"),
            "payment_events": [
                {
                    "amount_atomic": 4000,
                    "asset": "USDC",
                    "network": "eip155:8453",
                    "valid": True,
                    "settled": True,
                    "capability_id": "capital.confirmed_ground_catalog",
                }
            ],
            "public_base_url": "https://vl.example.test",
            "output_root": str(tmp_path / "router"),
        }
    )

    providers = {item["provider_id"]: item for item in summary["provider_matrix"]}

    assert summary["status"] == "revenue_ready"
    assert summary["payment_totals"]["total_usdc_atomic"] == 4000
    assert providers["circle_usdc_paymaster"]["status"] == "ready_after_first_usdc"
    assert providers["x402_ground_seller"]["status"] == "ready_for_public_origin"
    assert providers["cdp_paymaster"]["status"] == "blocked_by_cdp_policy_or_cost_evidence"
    assert summary["no_human_loop_policy"]["spend_trade_or_key_export_attempted"] is False
    assert (tmp_path / "router" / "latest_summary.json").exists()


def test_agent_api_exposes_autonomous_revenue_router(tmp_path: Path) -> None:
    project = _fake_project(tmp_path)
    api = AgentMachineAPI(root=A_INFRA, state_root=tmp_path / "state")
    ids = {item["capability_id"] for item in api.discover()["capabilities"]}
    assert "funding.autonomous_revenue_router" in ids

    result = api.call(
        "funding.autonomous_revenue_router",
        {
            "workspace": str(project / "A_Infra"),
            "payment_events": [{"amount_atomic": 3000, "asset": "USDC", "network": "eip155:8453", "settled": True}],
            "public_base_url": "https://vl.example.test",
        },
    )

    assert result["status"] == "modeled"
    assert result["receipt"]["proof"]["proven"] is True
    assert result["result"]["payment_totals"]["eligible_event_count"] == 1
