from __future__ import annotations

from pathlib import Path

from agent_machine_api import AgentMachineAPI
from public_rpc_quorum_collector import collect_public_rpc_quorum, load_confirmed_ground_catalog


A_INFRA = Path(__file__).resolve().parents[1]


def _block(number_hex: str) -> dict:
    # Math: all roots/hash are fixed finite field-like coordinates; equality
    # across independent endpoints should collapse to one confirmed ground.
    return {
        "number": number_hex,
        "hash": "0x" + "11" * 32,
        "parentHash": "0x" + "22" * 32,
        "stateRoot": "0x" + "33" * 32,
        "receiptsRoot": "0x" + "44" * 32,
        "transactionsRoot": "0x" + "55" * 32,
        "timestamp": "0x10",
    }


def _transport(endpoint: str, method: str, params: list, timeout: float):
    # Math: fake transport is a deterministic function of (endpoint,method)
    # so the quorum algorithm can be tested without live network dependence.
    if endpoint == "https://rpc.fail":
        raise TimeoutError("fixture_timeout")
    if method == "eth_blockNumber":
        return "0x20" if endpoint.endswith("a") else "0x21"
    if method == "eth_getBlockByNumber":
        return _block(params[0])
    raise ValueError(method)


def test_public_rpc_quorum_confirms_lagged_block(tmp_path: Path) -> None:
    summary = collect_public_rpc_quorum(
        {
            "rpc_urls": ["https://rpc.a", "https://rpc.b", "https://rpc.fail"],
            "finality_lag_blocks": 2,
            "min_confirmations": 2,
            "output_root": str(tmp_path),
        },
        rpc_transport=_transport,
    )

    assert summary["status"] == "confirmed"
    assert summary["target_block"] == 30
    assert summary["confirmed_ground_count"] == 1
    assert summary["observation_count"] == 2
    assert summary["saleable_ground_packet"]["ground_count"] == 1
    assert any(probe["ok"] is False for probe in summary["block_probes"])
    assert (tmp_path / "latest_summary.json").exists()


def test_confirmed_ground_catalog_reads_quorum_artifact(tmp_path: Path) -> None:
    collect_public_rpc_quorum(
        {
            "rpc_urls": ["https://rpc.a", "https://rpc.b"],
            "block_number": "0x2a",
            "min_confirmations": 2,
            "output_root": str(tmp_path),
        },
        rpc_transport=_transport,
    )

    catalog = load_confirmed_ground_catalog({"summary_paths": [str(tmp_path / "latest_summary.json")]})

    assert catalog["status"] == "ready"
    assert catalog["confirmed_ground_count"] == 1
    assert catalog["saleable_ground_packet"]["resource_hint"] == "/v1/x402/call/capital.confirmed_ground_catalog"


def test_agent_discovers_public_rpc_and_catalog_capabilities(tmp_path: Path) -> None:
    api = AgentMachineAPI(root=A_INFRA, state_root=tmp_path / "state")
    ids = {item["capability_id"] for item in api.discover()["capabilities"]}

    assert "capital.public_rpc_quorum_collector" in ids
    assert "capital.confirmed_ground_catalog" in ids
