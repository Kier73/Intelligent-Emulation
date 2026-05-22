from __future__ import annotations

from pathlib import Path

from rai.checkpoints import run_checkpoint_suite
from rai.coordinate_memory import load_coordinate_index, verify_coordinate_memory_index
from rai.impulse_engine import IMPULSE_SCHEMA, SCHEMA, build_impulse_engine_state, write_impulse_engine_state


def test_impulse_engine_selects_virtual_substrate_frontier(tmp_path: Path) -> None:
    # Math: the selected action is a*=argmax_a J(a), where J combines
    # prediction error, compression, reachability, continuity, grounding, risk.
    suite = run_checkpoint_suite(tmp_path, samples_per_op=80, seed=17, honest_datacenter=False)
    impulse = suite["cp6k_impulse_engine"]

    assert impulse["schema"] == SCHEMA
    assert impulse["passed"] is True
    assert impulse["selected_impulse_id"] == "formalize_virtual_substrate_transition_interface"
    assert impulse["definition"]["substrate_principle"].startswith("Any system whose state-transition law")
    assert impulse["proof"]["candidate_count"] >= 3
    assert impulse["impulses"][0]["schema"] == IMPULSE_SCHEMA
    assert impulse["impulses"][0]["id"] == impulse["selected_impulse_id"]
    assert "model it" in impulse["definition"]["operation_loop"]
    assert "repair the model" in impulse["definition"]["operation_loop"]

    index = load_coordinate_index(tmp_path)
    assert index["counts_by_schema"][SCHEMA] == 1
    assert verify_coordinate_memory_index(tmp_path)["verified"] is True


def test_impulse_engine_prefers_repair_when_coordinate_memory_fails(tmp_path: Path) -> None:
    # Math: a broken coordinate-memory proof raises prediction_error and
    # continuity pressure, so repair dominates exploratory expansion.
    suite = run_checkpoint_suite(tmp_path, samples_per_op=80, seed=18, honest_datacenter=False)
    index_path = tmp_path / "coordinate_memory" / "index.json"
    index_path.write_text(index_path.read_text(encoding="utf-8").replace("rai.impulse_engine.v1", "broken.schema"), encoding="utf-8")

    impulse = build_impulse_engine_state(tmp_path, suite=suite)

    assert impulse["passed"] is True
    assert impulse["selected_impulse_id"] == "repair_contradicted_or_unverified_coordinates"
    assert impulse["impulses"][0]["score_components"]["prediction_error"] == 1.0


def test_write_impulse_engine_state_indexes_coordinate(tmp_path: Path) -> None:
    # Math: write(E) persists the impulse set by impulse_digest so future policy
    # can compare selected learning actions across cycles.
    impulse = write_impulse_engine_state(tmp_path)

    assert impulse["schema"] == SCHEMA
    assert impulse["passed"] is False
    assert impulse["proof"]["candidate_count"] == 0
    assert (tmp_path / "impulse" / "next_impulses.json").exists()
