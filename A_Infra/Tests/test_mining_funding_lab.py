from __future__ import annotations

import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
A_INFRA = ROOT / "A_Infra"
sys.path.insert(0, str(A_INFRA))

from agent_machine_api import AgentMachineAPI
from mining_funding_lab import bitcoin_success_probability, build_mining_funding_lab, load_x402_receive_address, provider_policy


def _write_json(path: Path, payload: dict) -> None:
    # Math: fixture write creates a finite account/deposit coordinate.
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")


def _fake_project(tmp_path: Path) -> Path:
    # Math: project topology mirrors project/Coinbase/A_Infra for discovery.
    project = tmp_path / "project"
    (project / "A_Infra").mkdir(parents=True)
    _write_json(
        project / "Coinbase" / "virtual_layer_x402_receive_address.json",
        {
            "schema": "intelligent_emulation.x402_receive_address.v1",
            "asset": "USDC",
            "network": "base",
            "x402_network": "eip155:8453",
            "address": "0x0000000000000000000000000000000000000001",
            "spend_or_trade_attempted": False,
        },
    )
    return project


def test_receive_address_is_usdc_base_not_pow_coin(tmp_path: Path) -> None:
    # Math: deposit sink validity requires exact asset/network equality.
    project = _fake_project(tmp_path)
    receive = load_x402_receive_address(project)

    assert receive["valid_x402_usdc_base_receive"] is True
    assert receive["asset"] == "USDC"


def test_provider_policy_blocks_free_tier_mining() -> None:
    # Math: allowed activation set excludes forbidden provider classes.
    forbidden = {item["id"] for item in provider_policy()["forbidden_compute_classes"]}

    assert "github_actions" in forbidden
    assert "github_codespaces" in forbidden
    assert "third_party_unconsented_devices" in forbidden


def test_bitcoin_probability_requires_live_difficulty() -> None:
    # Math: P(success) is undefined without difficulty D in D*2^32.
    missing = bitcoin_success_probability(1000, 86400, None)
    present = bitcoin_success_probability(1000, 86400, 1.0)

    assert missing["available"] is False
    assert present["available"] is True
    assert 0 < present["success_probability"] < 1


def test_mining_lab_outputs_signal_map_not_activation(tmp_path: Path) -> None:
    # Math: activation_allowed requires owned hardware and viable route set.
    project = _fake_project(tmp_path)
    summary = build_mining_funding_lab(
        {
            "workspace": str(project),
            "output_root": str(tmp_path / "bench"),
            "run_local_hash_benchmark": False,
        }
    )

    assert summary["status"] == "signal_map_ready_mining_not_activated"
    assert summary["policy"]["activation_allowed"] is False
    assert summary["policy"]["free_tier_mining_attempted"] is False
    assert summary["x402_funnel"]["status"] == "ready_for_usdc_base_receipts"
    assert summary["viable_route_count"] == 0
    assert Path(summary["summary_path"]).exists()


def test_agent_api_exposes_mining_signal_lab(tmp_path: Path) -> None:
    # Math: API proof is valid for the signal map while mining activation stays false.
    project = _fake_project(tmp_path)
    api = AgentMachineAPI(root=A_INFRA, state_root=tmp_path / "agent_state")
    ids = {item["capability_id"] for item in api.discover()["capabilities"]}

    result = api.call(
        "funding.mining_signal_lab",
        {
            "workspace": str(project),
            "output_root": str(tmp_path / "api_bench"),
            "run_local_hash_benchmark": False,
        },
    )

    assert "funding.mining_signal_lab" in ids
    assert result["status"] == "modeled"
    assert result["receipt"]["proof"]["proven"] is True
    assert result["result"]["policy"]["activation_allowed"] is False
