from __future__ import annotations

from pathlib import Path

from rai.checkpoints import run_checkpoint_suite
from rai.recursive_loop import append_evolution_event, run_evolution_cycle


def test_run_checkpoint_suite_smoke(tmp_path: Path) -> None:
    suite = run_checkpoint_suite(tmp_path / "cp", samples_per_op=120, seed=3, honest_datacenter=False)
    assert suite["status"] == "passed"
    assert suite["cp0_registry_laws"]["passed"] is True
    assert suite["cp5_navigation_confidence"]["val_row_exact_rate_under_table"] >= 0.99
    assert suite["cp6_byte_channel_coordinate_memory"]["passed"] is True
    assert suite["cp6b_vl_coordinate_curriculum"]["passed"] is True
    assert suite["cp6b_vl_coordinate_curriculum"]["certification"]["exact_match_rate"] == 1.0
    assert suite["cp6c_chaotic_cpu_boundary_curriculum"]["passed"] is True
    assert suite["cp6c_chaotic_cpu_boundary_curriculum"]["proof"]["coordinate_forward_proven"] is False
    assert suite["cp6d_chaotic_cpu_basis_search"]["passed"] is True
    assert suite["cp6d_chaotic_cpu_basis_search"]["cross_lane_law_count"] >= 6
    assert suite["cp6e_chaotic_cpu_arx_basis"]["passed"] is True
    assert suite["cp6e_chaotic_cpu_arx_basis"]["verification"]["recovered_unresolved_lane_count"] == 2
    assert suite["cp6f_chaotic_cpu_arx_coordinate"]["passed"] is True
    assert suite["cp6f_chaotic_cpu_arx_coordinate"]["verification"]["observed_navigation_verified"] is True
    assert suite["cp6g_chaotic_cpu_arx_chunk_map"]["passed"] is True
    assert suite["cp6g_chaotic_cpu_arx_chunk_map"]["verification"]["block_forward_inverse_proven"] is True
    assert suite["cp6h_emulation_offload_topology"]["passed"] is True
    assert suite["cp6h_emulation_offload_topology"]["ready_edge_count"] >= 3
    assert suite["cp6i_emulation_offload_runtime"]["passed"] is True
    assert suite["cp6i_emulation_offload_runtime"]["verified_receipt_count"] >= 3
    assert suite["cp6i_emulation_offload_runtime"]["backend_execution_count"] >= 3
    assert (
        suite["cp6i_emulation_offload_runtime"]["verified_backend_execution_count"]
        == suite["cp6i_emulation_offload_runtime"]["backend_execution_count"]
    )
    assert (
        suite["cp6i_emulation_offload_runtime"]["process_isolated_backend_execution_count"]
        == suite["cp6i_emulation_offload_runtime"]["backend_execution_count"]
    )
    assert (
        suite["cp6i_emulation_offload_runtime"]["verified_process_isolated_backend_execution_count"]
        == suite["cp6i_emulation_offload_runtime"]["process_isolated_backend_execution_count"]
    )
    assert suite["cp6i_emulation_offload_runtime"]["proof"]["all_backend_executions_verified"] is True
    assert suite["cp6i_emulation_offload_runtime"]["proof"]["all_backend_executions_process_isolated"] is True
    assert suite["cp6j_external_observation_grounding"]["passed"] is True
    assert suite["cp6j_external_observation_grounding"]["grounded"] is False
    assert suite["cp6j_external_observation_grounding"]["observation_count"] == 0
    assert suite["cp6k_impulse_engine"]["passed"] is True
    assert suite["cp6k_impulse_engine"]["selected_impulse_id"] == "formalize_virtual_substrate_transition_interface"
    assert suite["cp6l_virtual_substrate_scaffold"]["passed"] is True
    assert suite["cp6l_virtual_substrate_scaffold"]["proof"]["bitmine_link_present"] is True
    assert suite["cp6l_virtual_substrate_scaffold"]["proof"]["x402_link_present"] is True
    assert suite["cp6m_world_model_aperture"]["passed"] is True
    assert suite["cp6m_world_model_aperture"]["belief_state"]["world_contact_status"] == "aperture_empty"
    assert suite["cp6m_world_model_aperture"]["proof"]["proof_debt"] > 0
    assert suite["cp6n_formal_discovery"]["passed"] is True
    assert suite["cp6n_formal_discovery"]["proof"]["required_claims_proven"] is True
    assert suite["cp6n_formal_discovery"]["proof"]["candidate_claim_count"] == 1
    assert suite["cp6o_error_correction_accelerator"]["passed"] is True
    assert suite["cp6o_error_correction_accelerator"]["active_syndrome_count"] > 0
    assert suite["cp6o_error_correction_accelerator"]["selected_repair_route_id"] == "reduce_world_model_proof_debt"
    assert (tmp_path / "cp" / "coordinate_memory" / "index.json").exists()


def test_evolution_journal_append(tmp_path: Path) -> None:
    p = append_evolution_event(tmp_path / "st", {"k": 1})
    assert p.exists()
    assert p.read_text(encoding="utf-8").strip()


def test_evolution_cycle_writes_journal(tmp_path: Path) -> None:
    root = tmp_path / "evo"
    suite = run_evolution_cycle(root, samples_per_op=100, seed=9, honest_datacenter=False)
    assert suite["status"] == "passed"
    assert suite["cp6_byte_channel_coordinate_memory"]["passed"] is True
    assert suite["cp6b_vl_coordinate_curriculum"]["passed"] is True
    assert suite["cp6c_chaotic_cpu_boundary_curriculum"]["passed"] is True
    assert suite["cp6d_chaotic_cpu_basis_search"]["passed"] is True
    assert suite["cp6e_chaotic_cpu_arx_basis"]["passed"] is True
    assert suite["cp6f_chaotic_cpu_arx_coordinate"]["passed"] is True
    assert suite["cp6g_chaotic_cpu_arx_chunk_map"]["passed"] is True
    assert suite["cp6h_emulation_offload_topology"]["passed"] is True
    assert suite["cp6i_emulation_offload_runtime"]["passed"] is True
    assert suite["cp6n_formal_discovery"]["passed"] is True
    assert suite["cp6o_error_correction_accelerator"]["passed"] is True
    assert suite["recursive_continuity"]["continuity_score"] >= 1.0
    assert "extend_arx_chunk_map_schedule_and_chunk_size" in suite["recursive_continuity"]["frontier_ids"]
    assert "execute_selected_error_correction_repair_route" in suite["recursive_continuity"]["frontier_ids"]
    assert "execute_selected_learning_impulse" in suite["recursive_continuity"]["frontier_ids"]
    assert "open_receipted_external_observation_aperture" in suite["recursive_continuity"]["frontier_ids"]
    assert (
        "promote_process_isolated_backends_to_parallel_fabric_scheduler"
        in suite["recursive_continuity"]["frontier_ids"]
    )
    assert (
        "promote_virtual_substrate_scaffold_to_adapter_contracts"
        in suite["recursive_continuity"]["frontier_ids"]
    )
    assert (
        "promote_world_model_aperture_to_multimodal_observation_coordinate"
        in suite["recursive_continuity"]["frontier_ids"]
    )
    assert "open_grounded_world_observation_aperture" in suite["recursive_continuity"]["frontier_ids"]
    assert "formalize_existing_coordinate_theorem_classes" not in suite["recursive_continuity"]["frontier_ids"]
    assert suite["agent_handoff"]["work_order_count"] >= 1
    assert (root / "evolution_journal.jsonl").exists()
    assert (root / "recursive_continuity" / "latest_continuity_state.json").exists()
    assert (root / "recursive_continuity" / "agent_handoff.md").exists()


def test_second_evolution_cycle_expands_coordinate_curriculum(tmp_path: Path) -> None:
    # Math: cycle 1 creates coordinate curriculum; cycle 2's policy reads that
    # finite relation and widens the generated schedule.
    root = tmp_path / "evo2"
    first = run_evolution_cycle(root, samples_per_op=80, seed=4, honest_datacenter=False)
    second = run_evolution_cycle(root, samples_per_op=80, seed=5, honest_datacenter=False)

    assert first["status"] == "passed"
    assert second["status"] == "passed"
    assert first["cp6b_vl_coordinate_curriculum"]["samples"] == 64
    assert second["cp6b_vl_coordinate_curriculum"]["samples"] >= 128
    assert second["cp6b_vl_coordinate_curriculum"]["max_delta"] >= 16
    assert first["cp6g_chaotic_cpu_arx_chunk_map"]["domain"]["max_cycle"] == 10
    assert first["cp6g_chaotic_cpu_arx_chunk_map"]["chunk_size"] == 2
    assert second["cp6g_chaotic_cpu_arx_chunk_map"]["domain"]["max_cycle"] >= 20
    assert second["cp6g_chaotic_cpu_arx_chunk_map"]["chunk_size"] >= 4
    assert second["cp6c_chaotic_cpu_boundary_curriculum"]["passed"] is True
    assert second["cp6d_chaotic_cpu_basis_search"]["passed"] is True
    assert second["cp6e_chaotic_cpu_arx_basis"]["passed"] is True
    assert second["cp6f_chaotic_cpu_arx_coordinate"]["passed"] is True
    assert second["cp6g_chaotic_cpu_arx_chunk_map"]["passed"] is True
    assert second["cp6h_emulation_offload_topology"]["passed"] is True
    assert second["cp6i_emulation_offload_runtime"]["passed"] is True
    assert second["cp6i_emulation_offload_runtime"]["proof"]["all_backend_executions_verified"] is True
    assert second["cp6i_emulation_offload_runtime"]["proof"]["all_backend_executions_process_isolated"] is True
    assert second["cp6j_external_observation_grounding"]["passed"] is True
    assert second["cp6k_impulse_engine"]["passed"] is True
    assert second["cp6l_virtual_substrate_scaffold"]["passed"] is True
    assert second["cp6m_world_model_aperture"]["passed"] is True
    assert second["cp6n_formal_discovery"]["passed"] is True
    assert second["cp6o_error_correction_accelerator"]["passed"] is True
    assert second["recursive_continuity"]["frontier_count"] >= 1
    plan = (root / "next_cycle_plan.json").read_text(encoding="utf-8")
    assert "verified_coordinate_curriculum_expand_rows_and_delta" in plan
    assert "chaotic_arx_chunk_map_expand_schedule_rounds" in plan
    assert "chaotic_arx_chunk_map_tune_anchor_spacing" in plan
    assert "emulation_offload_topology_available" in plan
    assert "emulation_offload_runtime_receipts_verified" in plan
    assert "emulation_offload_backend_modules_verified" in plan
    assert "emulation_offload_process_isolated_backend_modules_verified" in plan
    assert "external_observation_coordinate_available" in plan
    assert "external_observation_aperture_open_but_empty" in plan
    assert "learning_impulse_coordinate_available" in plan
    assert "learning_impulse_selected:formalize_virtual_substrate_transition_interface" in plan
    assert "virtual_substrate_scaffold_available" in plan
    assert "virtual_substrate_bitmine_link_scaffolded" in plan
    assert "virtual_substrate_x402_link_scaffolded" in plan
    assert "world_model_aperture_available" in plan
    assert "world_model_aperture_open_but_ungrounded" in plan
    assert "world_model_proof_debt_requires_gate_reduction" in plan
    assert "formal_discovery_coordinate_available" in plan
    assert "formal_discovery_required_theorem_classes_proven" in plan
    assert "error_correction_accelerator_available" in plan
    assert "error_correction_selected:reduce_world_model_proof_debt" in plan
    assert "recursive_continuity_state_available" in plan
