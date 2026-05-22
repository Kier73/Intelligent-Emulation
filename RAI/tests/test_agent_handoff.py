from __future__ import annotations

from pathlib import Path

from rai.agent_handoff import SCHEMA, handoff_json_path, handoff_markdown_path, write_agent_handoff
from rai.checkpoints import run_checkpoint_suite
from rai.continuity_daemon import write_continuity_state
from rai.coordinate_memory import load_coordinate_index, verify_coordinate_memory_index


def test_agent_handoff_projects_continuity_into_work_orders(tmp_path: Path) -> None:
    # Math: handoff h=psi(C) must preserve the continuity digest and transform
    # open frontier predicates into ordered work orders.
    suite = run_checkpoint_suite(tmp_path, samples_per_op=80, seed=21, honest_datacenter=False)
    continuity = write_continuity_state(tmp_path, suite=suite, plan={"schema": "rai.next_cycle_plan.v1"})

    handoff = write_agent_handoff(tmp_path, agent_id="test_agent")

    assert handoff["schema"] == SCHEMA
    assert handoff["entry_coordinate"]["continuity_digest"] == continuity["continuity_digest"]
    assert handoff["work_orders"]
    assert handoff["work_orders"][0]["id"] == "execute_selected_error_correction_repair_route"
    assert any(order["id"] == "execute_selected_learning_impulse" for order in handoff["work_orders"])
    assert any(order["id"] == "extend_arx_chunk_map_schedule_and_chunk_size" for order in handoff["work_orders"])
    assert any(
        order["id"] == "promote_process_isolated_backends_to_parallel_fabric_scheduler"
        for order in handoff["work_orders"]
    )
    assert any(order["id"] == "open_receipted_external_observation_aperture" for order in handoff["work_orders"])
    assert any(
        order["id"] == "promote_virtual_substrate_scaffold_to_adapter_contracts"
        for order in handoff["work_orders"]
    )
    assert any(
        order["id"] == "promote_world_model_aperture_to_multimodal_observation_coordinate"
        for order in handoff["work_orders"]
    )
    assert any(order["id"] == "open_grounded_world_observation_aperture" for order in handoff["work_orders"])
    assert "virtual_substrate_scaffold" in handoff["known_exact_structure"]
    assert "world_model_aperture" in handoff["known_exact_structure"]
    assert "formal_discovery" in handoff["known_exact_structure"]
    assert "error_correction_accelerator" in handoff["known_exact_structure"]
    assert handoff_json_path(tmp_path).exists()
    assert handoff_markdown_path(tmp_path).exists()
    md = handoff_markdown_path(tmp_path).read_text(encoding="utf-8")
    assert "RAI Agent Handoff" in md
    assert "anchor spacing" in md
    assert "argmax_a J(a)" in md
    assert "parallel execution preserves receipt multiset digest" in md
    assert "c=(S,I,F,E,P)" in md
    assert "belief b_t" in md
    assert "sigma=H_ecc*e mod 2" in md

    index = load_coordinate_index(tmp_path)
    assert index["counts_by_schema"]["rai.agent_handoff.v1"] == 1
    assert verify_coordinate_memory_index(tmp_path)["verified"] is True
