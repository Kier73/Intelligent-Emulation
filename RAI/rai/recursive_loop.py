"""Append-only evolution journal: each cycle is a ground coordinate + suite digest."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from rai.agent_handoff import write_agent_handoff
from rai.channel_commands import process_channel_inbox
from rai.checkpoints import run_checkpoint_suite
from rai.continuity_daemon import write_continuity_state
from rai.external_channel import execute_external_fetch_plan
from rai.global_budget import load_evolution_budget
from rai.recursive_policy import (
    compute_next_cycle_plan,
    materialize_suite_kwargs,
    registry_apply_queue,
)
from rai.registry_state import persist_registry_extension


def append_evolution_event(state_root: Path, payload: dict[str, Any]) -> Path:
    state_root = Path(state_root).resolve()
    state_root.mkdir(parents=True, exist_ok=True)
    path = state_root / "evolution_journal.jsonl"
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(payload, sort_keys=True) + "\n")
    return path


def apply_post_recursion(state_root: Path, plan: dict[str, Any], suite: dict[str, Any]) -> dict[str, Any]:
    """Autonomy after recursion: persist whitelisted registry extensions when the suite passed."""
    out: dict[str, Any] = {"schema": "rai.post_recursion.v1", "registry_updates": []}
    if suite.get("status") != "passed":
        return out
    for key in registry_apply_queue(plan):
        if key == "rotate_left_lane":
            if persist_registry_extension(state_root, ref_key="rotate_left_lane"):
                out["registry_updates"].append("rotate_left_lane")
    return out


def run_evolution_cycle(
    state_root: Path,
    *,
    samples_per_op: int = 500,
    seed: int = 1,
    honest_datacenter: bool = False,
    cp7_experimental: bool | None = None,
    apply_recursive_policy: bool = True,
) -> dict[str, Any]:
    state_root = Path(state_root).resolve()
    state_root.mkdir(parents=True, exist_ok=True)

    plan: dict[str, Any] | None = None
    if apply_recursive_policy:
        process_channel_inbox(state_root)
        plan = compute_next_cycle_plan(state_root)
        ext = plan.get("external") or {}
        fetches = ext.get("fetch") if isinstance(ext.get("fetch"), list) else []
        execute_external_fetch_plan(state_root, fetches, budget=load_evolution_budget())
        kw = materialize_suite_kwargs(
            plan,
            cli_samples=samples_per_op,
            cli_seed=seed,
            cli_fabric=honest_datacenter,
            cli_cp7=cp7_experimental,
        )
        suite = run_checkpoint_suite(state_root, **kw)
        post = apply_post_recursion(state_root, plan, suite)
    else:
        suite = run_checkpoint_suite(
            state_root,
            samples_per_op=samples_per_op,
            seed=seed,
            honest_datacenter=honest_datacenter,
            cp7_experimental=cp7_experimental,
        )
        post = {"schema": "rai.post_recursion.v1", "registry_updates": [], "skipped": True}

    continuity = write_continuity_state(state_root, suite=suite, plan=plan or {}, post_recursion=post)
    continuity_summary = {
        "schema": continuity.get("schema"),
        "continuity_digest": continuity.get("continuity_digest"),
        "continuity_score": continuity.get("continuity_score"),
        "frontier_count": len(continuity.get("frontier", [])),
        "frontier_ids": [str(item.get("id", "")) for item in continuity.get("frontier", []) if item.get("id")],
        "path": continuity.get("paths", {}).get("latest_state"),
    }
    suite["recursive_continuity"] = continuity_summary
    handoff = write_agent_handoff(state_root, agent_id="rai_recursive_loop")
    handoff_summary = {
        "schema": handoff.get("schema"),
        "handoff_digest": handoff.get("handoff_digest"),
        "path": str(state_root / "recursive_continuity" / "agent_handoff.md"),
        "work_order_count": len(handoff.get("work_orders", [])),
    }
    suite["agent_handoff"] = handoff_summary

    event = {
        "schema": "rai.evolution_event.v1",
        "suite_digest": suite.get("suite_digest"),
        "suite_status": suite.get("status"),
        "navigation": suite.get("cp5_navigation_confidence"),
        "coordinate_memory": suite.get("cp6_byte_channel_coordinate_memory"),
        "coordinate_curriculum": suite.get("cp6b_vl_coordinate_curriculum"),
        "emulation_offload": suite.get("cp6h_emulation_offload_topology"),
        "emulation_offload_runtime": suite.get("cp6i_emulation_offload_runtime"),
        "external_grounding": suite.get("cp6j_external_observation_grounding"),
        "impulse_engine": suite.get("cp6k_impulse_engine"),
        "virtual_substrate_scaffold": suite.get("cp6l_virtual_substrate_scaffold"),
        "world_model_aperture": suite.get("cp6m_world_model_aperture"),
        "formal_discovery": suite.get("cp6n_formal_discovery"),
        "error_correction_accelerator": suite.get("cp6o_error_correction_accelerator"),
        "post_ground": suite.get("cp3_post_ground_navigation"),
        "datacenter": suite.get("cp4_datacenter_honest"),
        "cp7": suite.get("cp7_internet_translation"),
        "recursive_continuity": continuity_summary,
        "agent_handoff": handoff_summary,
        "recursive_policy": {"rationale": (plan or {}).get("rationale"), "post_recursion": post},
    }
    append_evolution_event(state_root, event)
    return suite
