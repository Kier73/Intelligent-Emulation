from __future__ import annotations

import json
from pathlib import Path

from rai.agent_geometry import append_channel_packet, sync_channel_to_guidance
from rai.byte_channel_bridge import run_byte_channel_lfsr_coordinate_probe
from rai.chaotic_basis_search import write_chaotic_cpu_basis_search
from rai.recursive_policy import (
    compute_next_cycle_plan,
    coordinate_memory_policy_summary,
    default_plan,
    materialize_suite_kwargs,
    merge_guidance_into_plan,
)
from rai.registry_state import load_registry_for_evolution, persist_registry_extension
from rai.vl_curriculum import write_gf2_coordinate_curriculum


def test_merge_guidance_into_plan() -> None:
    p = default_plan()
    g = {"schema": "rai.guidance.v1", "merge_into_plan": {"training_distribution": {"samples_multiplier": 1.5}}}
    m = merge_guidance_into_plan(p, g)
    assert m["training_distribution"]["samples_multiplier"] == 1.5


def test_channel_sync_to_guidance(tmp_path: Path) -> None:
    append_channel_packet(tmp_path, agent_id="tester", kind="human_guidance", payload_text="raise samples")
    n = sync_channel_to_guidance(tmp_path)
    assert n == 1
    g = json.loads((tmp_path / "guidance" / "instructions.json").read_text(encoding="utf-8"))
    assert "raise samples" in g.get("channel_notes", [])


def test_registry_rotate_persist(tmp_path: Path) -> None:
    assert persist_registry_extension(tmp_path, ref_key="rotate_left_lane") is True
    assert persist_registry_extension(tmp_path, ref_key="rotate_left_lane") is True
    reg = load_registry_for_evolution(tmp_path)
    assert "rotate_left_lane" in reg.op_ids()


def test_policy_reads_coordinate_memory_and_expands_curriculum(tmp_path: Path) -> None:
    # Math: a verified coordinate memory plus exact curriculum should cause the
    # next policy to widen the generated schedule S={(t,d)}.
    probe = run_byte_channel_lfsr_coordinate_probe(
        tmp_path,
        width=8,
        seed=0x5A,
        timestamp=11,
        target_timestamp=128,
    )
    write_gf2_coordinate_curriculum(
        tmp_path,
        coordinate_path=Path(probe["coordinate_path"]),
        samples=16,
        max_delta=4,
        include_antipodal=True,
    )
    write_chaotic_cpu_basis_search(tmp_path, rounds=10, timestamp=4)

    summary = coordinate_memory_policy_summary(tmp_path)
    assert summary["index_verified"] is True
    assert summary["counts_by_schema"]["rai.gf2_state_coordinate.v1"] == 1
    assert summary["counts_by_schema"]["rai.vl_coordinate_curriculum.v1"] == 1
    assert summary["counts_by_schema"]["rai.chaotic_cpu_basis_search.v1"] == 1
    assert summary["curriculum_exact_match_rate"] == 1.0
    assert summary["chaotic_basis_cross_lane_laws"] >= 6
    assert summary["chaotic_arx_recovered_unresolved_lanes"] == 0
    assert summary["chaotic_arx_coordinate_verified"] is False
    assert summary["chaotic_arx_chunk_map_verified"] is False

    plan = compute_next_cycle_plan(tmp_path)
    assert plan["coordinate_memory"]["verified_entry_count"] >= 2
    assert plan["coordinate_curriculum"]["samples"] >= 96
    assert plan["coordinate_curriculum"]["max_delta"] >= 16
    assert "verified_coordinate_curriculum_expand_rows_and_delta" in plan["rationale"]
    assert "chaotic_basis_search_promote_cross_lane_copy" in plan["rationale"]

    kwargs = materialize_suite_kwargs(plan, cli_samples=100, cli_seed=1, cli_fabric=False, cli_cp7=None)
    assert kwargs["curriculum_samples"] == plan["coordinate_curriculum"]["samples"]
    assert kwargs["curriculum_max_delta"] == plan["coordinate_curriculum"]["max_delta"]
    assert kwargs["curriculum_include_antipodal"] is True
    assert kwargs["arx_chunk_size"] == plan["coordinate_curriculum"]["arx_chunk_size"]
