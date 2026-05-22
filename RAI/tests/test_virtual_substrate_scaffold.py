from __future__ import annotations

from pathlib import Path

from rai.coordinate_memory import load_coordinate_index, verify_coordinate_memory_index
from rai.virtual_substrate_scaffold import CANDIDATE_SCHEMA, SCHEMA, write_virtual_substrate_scaffold


def test_virtual_substrate_scaffold_links_general_and_future_surfaces(tmp_path: Path) -> None:
    # Math: V={c_i}; each c_i=(S,I,F,E,P) must expose a transition law and a
    # proof predicate before it can be promoted beyond scaffold status.
    scaffold = write_virtual_substrate_scaffold(tmp_path)
    by_id = {item["id"]: item for item in scaffold["candidates"]}

    assert scaffold["schema"] == SCHEMA
    assert scaffold["passed"] is True
    assert scaffold["proof"]["candidate_count"] >= 6
    assert scaffold["proof"]["implemented_seed_count"] >= 3
    assert scaffold["proof"]["future_scaffold_count"] >= 3
    assert scaffold["definition"]["substrate_principle"].startswith("Any system whose state-transition law")
    assert "S_(t+1)=F(S_t,I_t)" in scaffold["definition"]["dynamics"]

    assert by_id["byte_channel_gf2"]["schema"] == CANDIDATE_SCHEMA
    assert by_id["byte_channel_gf2"]["status"] == "implemented_adapter_seed"
    assert by_id["chaotic_cpu_arx"]["status"] == "implemented_adapter_seed"
    assert by_id["external_observation_bytes"]["status"] == "implemented_grounding_seed"
    assert by_id["bitmine_pow_search"]["status"] == "future_scaffold"
    assert by_id["bitmine_pow_search"]["sentinel_present"] is True
    assert by_id["x402_payment_protocol"]["status"] == "future_scaffold"
    assert by_id["x402_payment_protocol"]["sentinel_present"] is True
    assert by_id["general_task_logic_information"]["status"] == "abstract_scaffold"
    assert by_id["general_task_logic_information"]["sentinel_present"] is True

    index = load_coordinate_index(tmp_path)
    assert index["counts_by_schema"][SCHEMA] == 1
    assert verify_coordinate_memory_index(tmp_path)["verified"] is True
