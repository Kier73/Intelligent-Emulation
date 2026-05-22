from __future__ import annotations

from pathlib import Path

from rai.coordinate_memory import load_coordinate_index, verify_coordinate_memory_index
from rai.external_grounding import write_external_observation_index
from rai.virtual_substrate_scaffold import write_virtual_substrate_scaffold
from rai.world_model_aperture import ACTION_GATE_SCHEMA, MODALITY_SCHEMA, SCHEMA, write_world_model_aperture


def test_world_model_aperture_builds_belief_and_gate_scaffold(tmp_path: Path) -> None:
    # Math: external-world state X is latent, so CP6m records belief b_t and
    # gate predicates instead of claiming direct access to X.
    write_external_observation_index(tmp_path)
    write_virtual_substrate_scaffold(tmp_path)
    aperture = write_world_model_aperture(tmp_path)

    modality_ids = {item["id"] for item in aperture["modalities"]}
    gate_ids = {item["id"] for item in aperture["action_gates"]}

    assert aperture["schema"] == SCHEMA
    assert aperture["passed"] is True
    assert aperture["belief_state"]["world_contact_status"] == "aperture_empty"
    assert aperture["proof"]["world_contact_grounded"] is False
    assert aperture["proof"]["proof_debt"] > 0
    assert "b_(t+1)(x')" in aperture["belief_state"]["belief_update_formula"]
    assert "byte_dynamics" in modality_ids
    assert "geometric_law_atlas" in modality_ids
    assert "perception_shape_stream" in modality_ids
    assert "task_action_runtime" in modality_ids
    assert "observation_integrity" in gate_ids
    assert "permission" in gate_ids
    assert aperture["modalities"][0]["schema"] == MODALITY_SCHEMA
    assert aperture["action_gates"][0]["schema"] == ACTION_GATE_SCHEMA

    index = load_coordinate_index(tmp_path)
    assert index["counts_by_schema"][SCHEMA] == 1
    assert verify_coordinate_memory_index(tmp_path)["verified"] is True
