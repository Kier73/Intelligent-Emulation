from __future__ import annotations

import json
from pathlib import Path

from agent_machine_api import AgentMachineAPI
from funding_lead_engine import build_confirmed_ground_buyer_packet, build_funding_lead_engine, derive_funding_leads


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
            "x402_network": "eip155:8453",
            "spend_or_trade_attempted": False,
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
            "navigational_capital": {
                "confirmed_grounds": [
                    {
                        "equivalence_key": "eip155:8453.block.42.0x1111",
                        "status": "confirmed",
                        "independent_source_count": 2,
                        "required_confirmations": 2,
                        "source_ids": ["rpc_a", "rpc_b"],
                        "confirmation_digest": "ground-digest",
                        "consensus_classes": ["cryptographic"],
                    }
                ]
            },
        },
    )
    _write_json(
        project / ".benchmarks" / "autonomous_revenue_router" / "latest_summary.json",
        {
            "schema": "intelligent_emulation.autonomous_revenue_router.v1",
            "status": "awaiting_first_settlement",
            "blockers": ["missing_cdp_paymaster_url", "no_usdc_gas_reserve"],
        },
    )
    return project


def test_build_confirmed_ground_buyer_packet_marks_public_origin_blocker(tmp_path: Path) -> None:
    project = _fake_project(tmp_path)
    packet = build_confirmed_ground_buyer_packet(project, output_root=tmp_path / "buyer")

    assert packet["status"] == "ready_for_buyer_when_unblocked"
    assert packet["offer"]["display_price"] == "$0.003"
    assert packet["proof_summary"]["confirmed_ground_count"] == 1
    assert "missing_public_https_origin" in packet["blockers"]
    assert (project / "A_Infra" / "distribution" / "confirmed_ground_buyer_packet.json").exists()


def test_funding_lead_engine_ranks_direct_x402_path_first(tmp_path: Path) -> None:
    project = _fake_project(tmp_path)
    summary = build_funding_lead_engine({"workspace": str(project), "output_root": str(tmp_path / "leads")})

    assert summary["status"] == "leads_ready"
    assert summary["ranked_leads"][0]["lead_id"] == "x402_confirmed_ground_catalog"
    assert summary["ranked_leads"][0]["score"] > 0.75
    assert summary["buyer_packet"]["packet_digest"]
    assert summary["no_human_loop_policy"]["provider_gate_bypass_attempted"] is False
    assert (tmp_path / "leads" / "latest_summary.json").exists()
    assert (project / "A_Infra" / "distribution" / "funding_lead_packet.json").exists()


def test_funding_leads_keep_authorized_security_scope_explicit() -> None:
    leads = derive_funding_leads(
        {
            "confirmed_ground_count": 1,
            "pay_to_validation": {"valid": True},
            "x402_public_base_url": "https://vl.example.test",
            "x402_blockers": [],
            "cloudflared": {"present": True},
            "revenue_blockers": [],
        }
    )
    security = next(item for item in leads if item["lead_id"] == "authorized_web3_security_earnings")

    assert security["policy"]["authorized_only"] is True
    assert "strict_scope_required" in security["blockers"]
    assert "responsible_disclosure_required" in security["policy"]


def test_agent_api_exposes_funding_lead_engine(tmp_path: Path) -> None:
    project = _fake_project(tmp_path)
    api = AgentMachineAPI(root=A_INFRA, state_root=tmp_path / "state")
    ids = {item["capability_id"] for item in api.discover()["capabilities"]}
    assert "funding.lead_engine" in ids

    result = api.call("funding.lead_engine", {"workspace": str(project), "output_root": str(tmp_path / "api")})

    assert result["status"] == "modeled"
    assert result["receipt"]["proof"]["proven"] is True
    assert result["result"]["ranked_leads"][0]["lead_id"] == "x402_confirmed_ground_catalog"
