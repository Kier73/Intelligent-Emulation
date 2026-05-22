from __future__ import annotations

import json
from pathlib import Path

from rai.checkpoints import run_checkpoint_suite
from rai.continuity_daemon import SCHEMA, continuity_journal_path, continuity_state_path, write_continuity_state
from rai.coordinate_memory import load_coordinate_index, verify_coordinate_memory_index
from rai.ground_transform_receipt import digest_payload


def test_write_continuity_state_persists_digest_bound_frontier(tmp_path: Path) -> None:
    # Math: continuity C is a content-addressed projection
    # H(suite, policy, coordinate_memory, curricula, basis_search, journal_tail).
    suite = run_checkpoint_suite(tmp_path, samples_per_op=80, seed=12, honest_datacenter=False)
    plan = {
        "schema": "rai.next_cycle_plan.v1",
        "rationale": ["test_continuity"],
        "coordinate_curriculum": {"samples": 64, "max_delta": 8, "include_antipodal": True},
    }

    state = write_continuity_state(tmp_path, suite=suite, plan=plan)

    assert state["schema"] == SCHEMA
    assert state["continuity_score"] >= 1.0
    assert state["proof"]["proven"] is True
    assert any(item["id"] == "extend_arx_chunk_map_schedule_and_chunk_size" for item in state["frontier"])
    assert state["score_terms"]["emulation_offload_backend_modules_verified"] is True
    assert state["score_terms"]["emulation_offload_process_isolated_backends_verified"] is True
    assert state["score_terms"]["external_observation_index_consistent"] is True
    assert state["score_terms"]["learning_impulse_selected"] is True
    assert state["score_terms"]["virtual_substrate_scaffold_available"] is True
    assert state["score_terms"]["world_model_aperture_available"] is True
    assert state["score_terms"]["formal_discovery_required_theorems_proven"] is True
    assert state["score_terms"]["error_correction_accelerator_available"] is True
    assert any(item["id"] == "execute_selected_learning_impulse" for item in state["frontier"])
    assert any(item["id"] == "execute_selected_error_correction_repair_route" for item in state["frontier"])
    assert any(
        item["id"] == "promote_process_isolated_backends_to_parallel_fabric_scheduler"
        for item in state["frontier"]
    )
    assert any(item["id"] == "open_receipted_external_observation_aperture" for item in state["frontier"])
    assert any(item["id"] == "promote_virtual_substrate_scaffold_to_adapter_contracts" for item in state["frontier"])
    assert any(
        item["id"] == "promote_world_model_aperture_to_multimodal_observation_coordinate"
        for item in state["frontier"]
    )
    assert any(item["id"] == "open_grounded_world_observation_aperture" for item in state["frontier"])
    runtime_axis = state["continuity_axes"]["emulation_offload_runtime"]
    assert runtime_axis["backend_execution_count"] >= 3
    assert runtime_axis["verified_backend_execution_count"] == runtime_axis["backend_execution_count"]
    assert runtime_axis["process_isolated_backend_execution_count"] == runtime_axis["backend_execution_count"]
    assert (
        runtime_axis["verified_process_isolated_backend_execution_count"]
        == runtime_axis["process_isolated_backend_execution_count"]
    )
    external_axis = state["continuity_axes"]["external_observation_grounding"]
    assert external_axis["passed"] is True
    assert external_axis["grounded"] is False
    assert external_axis["observation_count"] == 0
    impulse_axis = state["continuity_axes"]["learning_impulse"]
    assert impulse_axis["passed"] is True
    assert impulse_axis["selected_impulse_id"] == "formalize_virtual_substrate_transition_interface"
    scaffold_axis = state["continuity_axes"]["virtual_substrate_scaffold"]
    assert scaffold_axis["passed"] is True
    assert "bitmine_pow_search" in scaffold_axis["candidate_ids"]
    assert "x402_payment_protocol" in scaffold_axis["candidate_ids"]
    world_axis = state["continuity_axes"]["world_model_aperture"]
    assert world_axis["passed"] is True
    assert world_axis["world_contact_status"] == "aperture_empty"
    assert world_axis["proof_debt"] > 0
    assert "perception_shape_stream" in world_axis["modality_ids"]
    formal_axis = state["continuity_axes"]["formal_discovery"]
    assert formal_axis["passed"] is True
    assert formal_axis["required_claims_proven"] is True
    assert formal_axis["candidate_claim_count"] == 1
    error_axis = state["continuity_axes"]["error_correction_accelerator"]
    assert error_axis["passed"] is True
    assert error_axis["active_syndrome_count"] > 0
    assert error_axis["selected_repair_route_id"] == "reduce_world_model_proof_debt"
    assert continuity_state_path(tmp_path).exists()
    assert continuity_journal_path(tmp_path).exists()

    persisted = json.loads(continuity_state_path(tmp_path).read_text(encoding="utf-8"))
    without_digest = {key: value for key, value in persisted.items() if key != "continuity_digest"}
    assert persisted["continuity_digest"] == digest_payload(without_digest, size=32)

    index = load_coordinate_index(tmp_path)
    assert index["counts_by_schema"]["rai.recursive_continuity_state.v1"] == 1
    assert verify_coordinate_memory_index(tmp_path)["verified"] is True
