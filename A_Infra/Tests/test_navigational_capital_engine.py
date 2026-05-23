from __future__ import annotations

from pathlib import Path

from agent_machine_api import AgentMachineAPI
from navigational_capital_engine import run_navigational_capital_engine


A_INFRA = Path(__file__).resolve().parents[1]


def _observations() -> list[dict]:
    # Math: two independent sources with one equivalence key satisfy
    # confirmation predicate |sources(key)| >= 2.
    response = {
        "jsonrpc": "2.0",
        "result": {
            "number": "0x10",
            "hash": "0x" + "ab" * 32,
            "stateRoot": "0x" + "cd" * 32,
        },
    }
    return [
        {
            "source_id": "base_rpc_a",
            "endpoint": "eth_getBlockByNumber",
            "equivalence_key": "base.block.16",
            "consensus": "cryptographic",
            "response": response,
        },
        {
            "source_id": "base_rpc_b",
            "endpoint": "eth_getBlockByNumber",
            "equivalence_key": "base.block.16",
            "consensus": "cryptographic",
            "response": response,
        },
    ]


def test_navigational_capital_confirms_independent_ground(tmp_path: Path) -> None:
    summary = run_navigational_capital_engine(
        {
            "observations": _observations(),
            "min_confirmations": 2,
            "max_depth": 3,
            "output_root": str(tmp_path),
        }
    )

    assert summary["status"] == "modeled"
    assert summary["candidate_ground_count"] == 2
    assert summary["confirmed_ground_count"] == 1
    assert summary["confirmed_grounds"][0]["independent_source_count"] == 2
    assert summary["composition_frontier"]["unordered_counts"]["2"] > 0
    assert summary["no_human_loop_policy"]["spend_trade_or_key_export_attempted"] is False
    assert (tmp_path / "navigational_capital_summary.json").exists()


def test_navigational_capital_keeps_single_source_candidate() -> None:
    summary = run_navigational_capital_engine({"observations": _observations()[:1], "min_confirmations": 2})

    assert summary["confirmed_ground_count"] == 0
    assert summary["candidate_confirmation_groups"][0]["status"] == "candidate"
    assert "single public API response" in summary["non_claims"][0]


def test_agent_machine_exposes_navigational_capital_capability(tmp_path: Path) -> None:
    api = AgentMachineAPI(root=A_INFRA, state_root=tmp_path / "state")
    discovered = api.discover()
    capability_ids = {item["capability_id"] for item in discovered["capabilities"]}
    assert "capital.navigational_ground_engine" in capability_ids

    result = api.call("capital.navigational_ground_engine", {"observations": _observations()})
    assert result["status"] == "modeled"
    assert result["receipt"]["proof"]["proven"] is True
    assert result["result"]["confirmed_ground_count"] == 1
