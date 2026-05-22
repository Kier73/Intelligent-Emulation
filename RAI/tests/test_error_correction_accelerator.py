from __future__ import annotations

from pathlib import Path

from rai.checkpoints import run_checkpoint_suite
from rai.coordinate_memory import load_coordinate_index, verify_coordinate_memory_index
from rai.error_correction_accelerator import SCHEMA, write_error_correction_accelerator


def test_error_correction_accelerator_turns_proof_debt_into_selected_repair(tmp_path: Path) -> None:
    # Math: active proof debt is e_i=1-p_i; the accelerator keeps e_i active
    # while selecting r*=argmax_r A(r|e) as the next repair coordinate.
    suite = run_checkpoint_suite(tmp_path, samples_per_op=80, seed=42, honest_datacenter=False)
    accelerator = suite["cp6o_error_correction_accelerator"]

    assert accelerator["schema"] == SCHEMA
    assert accelerator["passed"] is True
    assert accelerator["status"] == "accelerating"
    assert accelerator["active_syndrome_count"] > 0
    assert "world_model_proof_debt_positive" in accelerator["active_syndrome_ids"]
    assert accelerator["selected_repair_route_id"] == "reduce_world_model_proof_debt"
    assert accelerator["selected_frontier_id"] == "promote_world_model_aperture_to_multimodal_observation_coordinate"
    assert accelerator["proof"]["syndrome_formula"] == "e=1-p; sigma=H_ecc*e mod 2"

    index = load_coordinate_index(tmp_path)
    assert index["counts_by_schema"][SCHEMA] == 1
    assert verify_coordinate_memory_index(tmp_path)["verified"] is True


def test_error_correction_reports_failures_without_fake_repair(tmp_path: Path) -> None:
    # Math: a blocked suite and failed discovery receipt set syndrome bits, but
    # passed remains the accelerator's ability to represent the failure vector.
    accelerator = write_error_correction_accelerator(
        tmp_path,
        suite={
            "schema": "rai.checkpoint_suite.v1",
            "status": "blocked_at_cp2",
            "cp6n_formal_discovery": {
                "schema": "rai.checkpoint.cp6n_formal_discovery.v1",
                "passed": False,
                "proof": {"failed_claim_count": 1, "required_claims_proven": False},
            },
        },
    )

    assert accelerator["passed"] is True
    assert "suite_blocked" in accelerator["active_syndrome_ids"]
    assert "formal_discovery_failed_claim" in accelerator["active_syndrome_ids"]
    assert accelerator["proof"]["failure_preserved"] is True
    assert accelerator["selected_repair_route_id"] in {
        "diagnose_blocked_checkpoint",
        "complete_formal_discovery_boundaries",
    }
