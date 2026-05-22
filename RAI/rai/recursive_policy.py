"""Recursive policy: three self-modifications (registry, training, proof) + autonomy."""

from __future__ import annotations

import json
import os
from copy import deepcopy
from pathlib import Path
from typing import Any

from rai.coordinate_memory import load_coordinate_index, verify_coordinate_memory_index

_PLAN_SCHEMA = "rai.next_cycle_plan.v1"
_GUIDANCE_SCHEMA = "rai.guidance.v1"


def _read_json(path: Path) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None


def _journal_tail(state_root: Path, limit: int = 48) -> list[dict[str, Any]]:
    path = Path(state_root).resolve() / "evolution_journal.jsonl"
    if not path.is_file():
        return []
    lines = path.read_text(encoding="utf-8").splitlines()[-limit:]
    out: list[dict[str, Any]] = []
    for ln in lines:
        if not ln.strip():
            continue
        try:
            out.append(json.loads(ln))
        except json.JSONDecodeError:
            continue
    return out


def _stagnation_same_digest(events: list[dict[str, Any]], need: int = 4) -> bool:
    digests: list[str] = []
    for e in reversed(events):
        d = str(e.get("suite_digest", ""))
        if not d:
            continue
        digests.append(d)
        if len(digests) >= need:
            break
    if len(digests) < need:
        return False
    return len(set(digests)) == 1


def _ceil_sqrt(value: int) -> int:
    """Return the least integer r with r*r >= value."""
    # Math: r=ceil(sqrt(n)) bounds an interval partition so the number of
    # anchors and the maximum local replay length both grow sublinearly.
    n = max(1, int(value))
    r = 1
    while r * r < n:
        r += 1
    return r


def default_plan() -> dict[str, Any]:
    return {
        "schema": _PLAN_SCHEMA,
        "autonomy": {"pre_recursion": True, "post_recursion": True},
        "training_distribution": {
            "samples_multiplier": 1.0,
            "seed_offset": 0,
            "ops_filter": None,
            "oof_second_shard": False,
        },
        "proof_obligations": {
            "min_cert_rate": 0.99,
            "fabric_proof": False,
            "cp7_experimental": False,
            "cp7_required": False,
        },
        "registry": {"apply_after_pass": []},
        "external": {"fetch": []},
        "coordinate_memory": {
            "inspect": True,
            "verified_entry_count": 0,
            "counts_by_schema": {},
        },
        "coordinate_curriculum": {
            "enabled": True,
            "samples": 64,
            "max_delta": 8,
            "include_antipodal": True,
            "chaotic_boundary_rounds": 10,
            "arx_chunk_size": 2,
        },
        "recursive_continuity": {
            "enabled": True,
            "present": False,
            "continuity_score": 0.0,
            "frontier_ids": [],
        },
        "emulation_offload": {
            "inspect": True,
            "present": False,
            "backend_count": 0,
            "ready_edge_count": 0,
            "ready_task_ids": [],
        },
        "external_observation": {
            "inspect": True,
            "present": False,
            "grounded": False,
            "observation_count": 0,
            "verified_observation_count": 0,
        },
        "learning_impulse": {
            "inspect": True,
            "present": False,
            "selected_impulse_id": "",
            "candidate_count": 0,
        },
        "virtual_substrate_scaffold": {
            "inspect": True,
            "present": False,
            "passed": False,
            "candidate_count": 0,
            "future_scaffold_count": 0,
            "candidate_ids": [],
        },
        "world_model_aperture": {
            "inspect": True,
            "present": False,
            "passed": False,
            "world_contact_status": "",
            "proof_debt": 0,
            "modality_count": 0,
            "action_gate_count": 0,
        },
        "formal_discovery": {
            "inspect": True,
            "present": False,
            "passed": False,
            "receipt_count": 0,
            "equivalence_count": 0,
            "required_claims_proven": False,
            "candidate_claim_count": 0,
        },
        "error_correction_accelerator": {
            "inspect": True,
            "present": False,
            "passed": False,
            "active_syndrome_count": 0,
            "active_syndrome_weight": 0.0,
            "selected_repair_route_id": "",
            "selected_frontier_id": "",
        },
        "rationale": [],
    }


def merge_dicts(base: Any, over: Any) -> Any:
    if isinstance(base, dict) and isinstance(over, dict):
        out = dict(base)
        for k, v in over.items():
            if k in out:
                out[k] = merge_dicts(out[k], v)
            else:
                out[k] = v
        return out
    return over


def load_guidance(state_root: Path) -> dict[str, Any] | None:
    path = Path(state_root).resolve() / "guidance" / "instructions.json"
    g = _read_json(path)
    if g is None:
        return None
    if g.get("schema") != _GUIDANCE_SCHEMA:
        return None
    return g


def merge_guidance_into_plan(plan: dict[str, Any], guidance: dict[str, Any] | None) -> dict[str, Any]:
    if not guidance:
        return plan
    plan = deepcopy(plan)
    m = guidance.get("merge_into_plan")
    if isinstance(m, dict) and m:
        plan = merge_dicts(plan, m)
    ext = guidance.get("external")
    if isinstance(ext, dict) and isinstance(ext.get("fetch"), list):
        fe = plan.setdefault("external", {}).setdefault("fetch", [])
        if isinstance(fe, list):
            fe.extend(ext["fetch"])
    return plan


def policy_fabric_from_plan_allowed() -> bool:
    return str(os.environ.get("RAI_ALLOW_POLICY_FABRIC", "")).strip() == "1"


def policy_cp7_from_plan_allowed() -> bool:
    return str(os.environ.get("RAI_ALLOW_POLICY_CP7", "")).strip() == "1"


def coordinate_memory_policy_summary(state_root: Path) -> dict[str, Any]:
    """Summarize coordinate memory for recursive policy decisions."""
    # Math: policy observes the finite coordinate-memory relation and projects
    # it to counts, proof status, and curriculum density.
    index = load_coordinate_index(state_root)
    verification = verify_coordinate_memory_index(state_root)
    entries = list(index.get("entries", []))
    verified_entries = [item for item in entries if item.get("verified") is True]
    curriculum_manifest = _read_json(Path(state_root).resolve() / "vl_curriculum" / "gf2_coordinate_curriculum.json")
    curriculum_rows = 0
    curriculum_exact_rate = 0.0
    curriculum_antipodal = False
    chaotic_boundary_rows = 0
    chaotic_fallback_lane_count = 0
    chaotic_boundary_exact_rate = 0.0
    chaotic_basis_cross_lane_laws = 0
    chaotic_basis_unresolved_lanes = 0
    chaotic_basis_expanded_ratio = 0.0
    chaotic_arx_recovered_lanes = 0
    chaotic_arx_transition_match_rate = 0.0
    chaotic_arx_all_transitions_match = False
    chaotic_arx_coordinate_verified = False
    chaotic_arx_coordinate_domain_cycles = 0
    chaotic_arx_chunk_map_verified = False
    chaotic_arx_chunk_map_block_count = 0
    chaotic_arx_chunk_map_max_local_steps = 0
    chaotic_arx_chunk_size = 0
    offload_present = False
    offload_passed = False
    offload_backend_count = 0
    offload_ready_edge_count = 0
    offload_ready_task_ids: list[str] = []
    runtime_present = False
    runtime_passed = False
    runtime_verified_receipt_count = 0
    runtime_unimplemented_ready_edges = 0
    runtime_backend_execution_count = 0
    runtime_verified_backend_execution_count = 0
    runtime_process_isolated_backend_execution_count = 0
    runtime_verified_process_isolated_backend_execution_count = 0
    external_observation_present = False
    external_observation_passed = False
    external_observation_grounded = False
    external_observation_count = 0
    external_verified_observation_count = 0
    impulse_present = False
    impulse_passed = False
    impulse_selected_id = ""
    impulse_candidate_count = 0
    virtual_substrate_present = False
    virtual_substrate_passed = False
    virtual_substrate_candidate_count = 0
    virtual_substrate_future_count = 0
    virtual_substrate_candidate_ids: list[str] = []
    world_model_present = False
    world_model_passed = False
    world_model_contact_status = ""
    world_model_proof_debt = 0
    world_model_modality_count = 0
    world_model_action_gate_count = 0
    formal_discovery_present = False
    formal_discovery_passed = False
    formal_discovery_receipt_count = 0
    formal_discovery_equivalence_count = 0
    formal_discovery_required_claims_proven = False
    formal_discovery_candidate_claim_count = 0
    error_correction_present = False
    error_correction_passed = False
    error_correction_active_syndrome_count = 0
    error_correction_active_syndrome_weight = 0.0
    error_correction_selected_route_id = ""
    error_correction_selected_frontier_id = ""
    if curriculum_manifest:
        curriculum_rows = int(curriculum_manifest.get("row_count", 0))
        cert = curriculum_manifest.get("certification") or {}
        curriculum_exact_rate = float(cert.get("exact_match_rate", 0.0))
        curriculum_antipodal = bool(curriculum_manifest.get("include_antipodal", False))
    chaotic_manifest = _read_json(Path(state_root).resolve() / "vl_curriculum" / "chaotic_cpu_boundary_curriculum.json")
    if chaotic_manifest:
        chaotic_boundary_rows = int(chaotic_manifest.get("row_count", 0))
        chaotic_fallback_lane_count = int(chaotic_manifest.get("fallback_lane_count", 0))
        cert = chaotic_manifest.get("certification") or {}
        chaotic_boundary_exact_rate = float(cert.get("exact_match_rate", 0.0))
    basis_manifest = _read_json(Path(state_root).resolve() / "vl_curriculum" / "chaotic_cpu_basis_search.json")
    if basis_manifest:
        chaotic_basis_cross_lane_laws = int(basis_manifest.get("cross_lane_law_count", 0))
        chaotic_basis_unresolved_lanes = int(basis_manifest.get("unresolved_fallback_lane_count", 0))
        chaotic_basis_expanded_ratio = float(basis_manifest.get("expanded_law_lane_ratio", 0.0))
    arx_manifest = _read_json(Path(state_root).resolve() / "vl_curriculum" / "chaotic_cpu_arx_basis.json")
    if arx_manifest:
        arx_verification = arx_manifest.get("verification") if isinstance(arx_manifest.get("verification"), dict) else {}
        chaotic_arx_recovered_lanes = int(arx_verification.get("recovered_unresolved_lane_count", 0))
        chaotic_arx_transition_match_rate = float(arx_verification.get("transition_match_rate", 0.0))
        chaotic_arx_all_transitions_match = bool(arx_verification.get("all_transitions_match"))
    arx_coordinate_manifest = _read_json(Path(state_root).resolve() / "vl_curriculum" / "chaotic_cpu_arx_coordinate.json")
    if arx_coordinate_manifest:
        arx_coord_verification = (
            arx_coordinate_manifest.get("verification")
            if isinstance(arx_coordinate_manifest.get("verification"), dict)
            else {}
        )
        schedule = arx_coordinate_manifest.get("schedule") if isinstance(arx_coordinate_manifest.get("schedule"), dict) else {}
        domain = schedule.get("domain") if isinstance(schedule.get("domain"), dict) else {}
        chaotic_arx_coordinate_verified = bool(arx_coord_verification.get("verified"))
        chaotic_arx_coordinate_domain_cycles = int(domain.get("max_cycle", 0)) - int(domain.get("min_cycle", 0))
    arx_chunk_manifest = _read_json(Path(state_root).resolve() / "vl_curriculum" / "chaotic_cpu_arx_chunk_map.json")
    if arx_chunk_manifest:
        arx_chunk_verification = (
            arx_chunk_manifest.get("verification")
            if isinstance(arx_chunk_manifest.get("verification"), dict)
            else {}
        )
        chaotic_arx_chunk_map_verified = bool(arx_chunk_verification.get("verified"))
        chaotic_arx_chunk_map_block_count = int(arx_chunk_manifest.get("block_count", 0))
        chaotic_arx_chunk_map_max_local_steps = int(arx_chunk_manifest.get("max_local_step_count", 0))
        chaotic_arx_chunk_size = int(arx_chunk_manifest.get("chunk_size", 0))
    offload_manifest = _read_json(Path(state_root).resolve() / "emulation_offload" / "topology.json")
    if offload_manifest:
        offload_present = True
        offload_passed = bool(offload_manifest.get("passed"))
        offload_backend_count = int(offload_manifest.get("backend_count", 0))
        offload_ready_edge_count = int(offload_manifest.get("ready_edge_count", 0))
        raw_tasks = offload_manifest.get("ready_task_ids") if isinstance(offload_manifest.get("ready_task_ids"), list) else []
        offload_ready_task_ids = [str(item) for item in raw_tasks]
    runtime_manifest = _read_json(Path(state_root).resolve() / "emulation_offload" / "runtime_receipts.json")
    if runtime_manifest:
        runtime_present = True
        runtime_passed = bool(runtime_manifest.get("passed"))
        runtime_verified_receipt_count = int(runtime_manifest.get("verified_receipt_count", 0))
        runtime_backend_execution_count = int(runtime_manifest.get("backend_execution_count", 0))
        runtime_verified_backend_execution_count = int(runtime_manifest.get("verified_backend_execution_count", 0))
        runtime_process_isolated_backend_execution_count = int(
            runtime_manifest.get("process_isolated_backend_execution_count", 0)
        )
        runtime_verified_process_isolated_backend_execution_count = int(
            runtime_manifest.get("verified_process_isolated_backend_execution_count", 0)
        )
        proof = runtime_manifest.get("proof") if isinstance(runtime_manifest.get("proof"), dict) else {}
        runtime_unimplemented_ready_edges = int(proof.get("unimplemented_ready_edges", 0))
    external_observation_manifest = _read_json(Path(state_root).resolve() / "external_grounding" / "observations.json")
    if external_observation_manifest:
        external_observation_present = True
        external_observation_passed = bool(external_observation_manifest.get("passed"))
        external_observation_grounded = bool(external_observation_manifest.get("grounded"))
        external_observation_count = int(external_observation_manifest.get("observation_count", 0))
        external_verified_observation_count = int(external_observation_manifest.get("verified_observation_count", 0))
    impulse_manifest = _read_json(Path(state_root).resolve() / "impulse" / "next_impulses.json")
    if impulse_manifest:
        impulse_present = True
        impulse_passed = bool(impulse_manifest.get("passed"))
        impulse_selected_id = str(impulse_manifest.get("selected_impulse_id", ""))
        impulse_proof = impulse_manifest.get("proof") if isinstance(impulse_manifest.get("proof"), dict) else {}
        impulse_candidate_count = int(impulse_proof.get("candidate_count", 0))
    virtual_substrate_manifest = _read_json(Path(state_root).resolve() / "virtual_substrates" / "scaffold.json")
    if virtual_substrate_manifest:
        virtual_substrate_present = True
        virtual_substrate_passed = bool(virtual_substrate_manifest.get("passed"))
        virtual_proof = (
            virtual_substrate_manifest.get("proof")
            if isinstance(virtual_substrate_manifest.get("proof"), dict)
            else {}
        )
        virtual_substrate_candidate_count = int(virtual_proof.get("candidate_count", 0))
        virtual_substrate_future_count = int(virtual_proof.get("future_scaffold_count", 0))
        raw_candidates = (
            virtual_substrate_manifest.get("candidates")
            if isinstance(virtual_substrate_manifest.get("candidates"), list)
            else []
        )
        virtual_substrate_candidate_ids = [
            str(item.get("id", "")) for item in raw_candidates if isinstance(item, dict) and item.get("id")
        ]
    world_model_manifest = _read_json(Path(state_root).resolve() / "world_model" / "aperture.json")
    if world_model_manifest:
        world_model_present = True
        world_model_passed = bool(world_model_manifest.get("passed"))
        world_proof = world_model_manifest.get("proof") if isinstance(world_model_manifest.get("proof"), dict) else {}
        world_belief = (
            world_model_manifest.get("belief_state") if isinstance(world_model_manifest.get("belief_state"), dict) else {}
        )
        world_model_contact_status = str(world_belief.get("world_contact_status", ""))
        world_model_proof_debt = int(world_proof.get("proof_debt", world_belief.get("proof_debt", 0)))
        world_model_modality_count = int(world_proof.get("modality_count", 0))
        world_model_action_gate_count = int(world_proof.get("action_gate_count", 0))
    formal_discovery_manifest = _read_json(Path(state_root).resolve() / "formal_discovery" / "formal_discovery_gate.json")
    if formal_discovery_manifest:
        formal_discovery_present = True
        formal_discovery_passed = bool(formal_discovery_manifest.get("passed"))
        formal_proof = (
            formal_discovery_manifest.get("proof")
            if isinstance(formal_discovery_manifest.get("proof"), dict)
            else {}
        )
        formal_discovery_receipt_count = int(formal_discovery_manifest.get("receipt_count", 0))
        formal_discovery_equivalence_count = int(formal_discovery_manifest.get("equivalence_count", 0))
        formal_discovery_required_claims_proven = bool(formal_proof.get("required_claims_proven"))
        formal_discovery_candidate_claim_count = int(formal_proof.get("candidate_claim_count", 0))
    error_correction_manifest = _read_json(Path(state_root).resolve() / "error_correction" / "accelerator.json")
    if error_correction_manifest:
        error_correction_present = True
        error_correction_passed = bool(error_correction_manifest.get("passed"))
        error_correction_active_syndrome_count = int(error_correction_manifest.get("active_syndrome_count", 0))
        error_correction_active_syndrome_weight = float(error_correction_manifest.get("active_syndrome_weight", 0.0))
        error_correction_selected_route_id = str(error_correction_manifest.get("selected_repair_route_id", ""))
        error_correction_selected_frontier_id = str(error_correction_manifest.get("selected_frontier_id", ""))
    return {
        "schema": "rai.coordinate_memory_policy_summary.v1",
        "index_verified": bool(verification.get("verified")),
        "entry_count": len(entries),
        "verified_entry_count": len(verified_entries),
        "counts_by_schema": dict(index.get("counts_by_schema", {})),
        "families": sorted({str(item.get("family", "")) for item in entries if item.get("family")}),
        "curriculum_rows": curriculum_rows,
        "curriculum_exact_match_rate": curriculum_exact_rate,
        "curriculum_antipodal": curriculum_antipodal,
        "chaotic_boundary_rows": chaotic_boundary_rows,
        "chaotic_fallback_lane_count": chaotic_fallback_lane_count,
        "chaotic_boundary_exact_match_rate": chaotic_boundary_exact_rate,
        "chaotic_basis_cross_lane_laws": chaotic_basis_cross_lane_laws,
        "chaotic_basis_unresolved_lanes": chaotic_basis_unresolved_lanes,
        "chaotic_basis_expanded_law_lane_ratio": chaotic_basis_expanded_ratio,
        "chaotic_arx_recovered_unresolved_lanes": chaotic_arx_recovered_lanes,
        "chaotic_arx_transition_match_rate": chaotic_arx_transition_match_rate,
        "chaotic_arx_all_transitions_match": chaotic_arx_all_transitions_match,
        "chaotic_arx_coordinate_verified": chaotic_arx_coordinate_verified,
        "chaotic_arx_coordinate_domain_cycles": chaotic_arx_coordinate_domain_cycles,
        "chaotic_arx_chunk_map_verified": chaotic_arx_chunk_map_verified,
        "chaotic_arx_chunk_map_block_count": chaotic_arx_chunk_map_block_count,
        "chaotic_arx_chunk_map_max_local_steps": chaotic_arx_chunk_map_max_local_steps,
        "chaotic_arx_chunk_size": chaotic_arx_chunk_size,
        "emulation_offload_present": offload_present,
        "emulation_offload_passed": offload_passed,
        "emulation_offload_backend_count": offload_backend_count,
        "emulation_offload_ready_edge_count": offload_ready_edge_count,
        "emulation_offload_ready_task_ids": offload_ready_task_ids,
        "emulation_offload_runtime_present": runtime_present,
        "emulation_offload_runtime_passed": runtime_passed,
        "emulation_offload_runtime_verified_receipt_count": runtime_verified_receipt_count,
        "emulation_offload_runtime_backend_execution_count": runtime_backend_execution_count,
        "emulation_offload_runtime_verified_backend_execution_count": runtime_verified_backend_execution_count,
        "emulation_offload_runtime_process_isolated_backend_execution_count": runtime_process_isolated_backend_execution_count,
        "emulation_offload_runtime_verified_process_isolated_backend_execution_count": (
            runtime_verified_process_isolated_backend_execution_count
        ),
        "emulation_offload_runtime_unimplemented_ready_edges": runtime_unimplemented_ready_edges,
        "external_observation_present": external_observation_present,
        "external_observation_passed": external_observation_passed,
        "external_observation_grounded": external_observation_grounded,
        "external_observation_count": external_observation_count,
        "external_verified_observation_count": external_verified_observation_count,
        "learning_impulse_present": impulse_present,
        "learning_impulse_passed": impulse_passed,
        "learning_impulse_selected_id": impulse_selected_id,
        "learning_impulse_candidate_count": impulse_candidate_count,
        "virtual_substrate_scaffold_present": virtual_substrate_present,
        "virtual_substrate_scaffold_passed": virtual_substrate_passed,
        "virtual_substrate_scaffold_candidate_count": virtual_substrate_candidate_count,
        "virtual_substrate_scaffold_future_count": virtual_substrate_future_count,
        "virtual_substrate_scaffold_candidate_ids": virtual_substrate_candidate_ids,
        "world_model_aperture_present": world_model_present,
        "world_model_aperture_passed": world_model_passed,
        "world_model_aperture_contact_status": world_model_contact_status,
        "world_model_aperture_proof_debt": world_model_proof_debt,
        "world_model_aperture_modality_count": world_model_modality_count,
        "world_model_aperture_action_gate_count": world_model_action_gate_count,
        "formal_discovery_present": formal_discovery_present,
        "formal_discovery_passed": formal_discovery_passed,
        "formal_discovery_receipt_count": formal_discovery_receipt_count,
        "formal_discovery_equivalence_count": formal_discovery_equivalence_count,
        "formal_discovery_required_claims_proven": formal_discovery_required_claims_proven,
        "formal_discovery_candidate_claim_count": formal_discovery_candidate_claim_count,
        "error_correction_accelerator_present": error_correction_present,
        "error_correction_accelerator_passed": error_correction_passed,
        "error_correction_active_syndrome_count": error_correction_active_syndrome_count,
        "error_correction_active_syndrome_weight": error_correction_active_syndrome_weight,
        "error_correction_selected_route_id": error_correction_selected_route_id,
        "error_correction_selected_frontier_id": error_correction_selected_frontier_id,
        "index_verification": {
            "entry_count": verification.get("entry_count"),
            "index_digest_match": verification.get("index_digest_match"),
            "artifacts_verified": verification.get("artifacts_verified"),
        },
    }


def recursive_continuity_policy_summary(state_root: Path) -> dict[str, Any]:
    """Summarize the latest recursive-continuity coordinate for policy."""
    # Math: policy reads C_i as a finite state coordinate and projects it to
    # scalar score plus frontier labels; it never treats C_i as an oracle.
    state = _read_json(Path(state_root).resolve() / "recursive_continuity" / "latest_continuity_state.json")
    if not state:
        return {
            "schema": "rai.recursive_continuity_policy_summary.v1",
            "present": False,
            "continuity_digest": "",
            "continuity_score": 0.0,
            "frontier_ids": [],
            "proof_proven": False,
        }
    frontier = state.get("frontier") if isinstance(state.get("frontier"), list) else []
    return {
        "schema": "rai.recursive_continuity_policy_summary.v1",
        "present": True,
        "continuity_digest": str(state.get("continuity_digest", "")),
        "continuity_score": float(state.get("continuity_score", 0.0)),
        "frontier_ids": [str(item.get("id", "")) for item in frontier if isinstance(item, dict) and item.get("id")],
        "proof_proven": bool((state.get("proof") or {}).get("proven")) if isinstance(state.get("proof"), dict) else False,
    }


def compute_next_cycle_plan(state_root: Path) -> dict[str, Any]:
    """
    Autonomous pre-recursion plan from last suite + journal (then merge guidance).

    Self-modifying axes:
    - **training_distribution**: multipliers, OOF second shard, ops_filter, seed.
    - **proof_obligations**: min cert rate, optional fabric/cp7 when env allows.
    - **registry**: post-pass extensions (whitelisted keys only).
    - **external**: URLs to translate into bytes when ``RAI_ALLOW_EXTERNAL_FETCH=1``.
    """
    plan = default_plan()
    suite = _read_json(Path(state_root).resolve() / "latest_checkpoint_suite.json")
    if suite:
        nav = suite.get("cp5_navigation_confidence") or {}
        val = float(nav.get("val_row_exact_rate_under_table", 1.0))
        if val < 0.995:
            plan["training_distribution"]["oof_second_shard"] = True
            plan["training_distribution"]["samples_multiplier"] = max(
                float(plan["training_distribution"]["samples_multiplier"]), 1.12
            )
            plan["rationale"].append("navigation_val_below_0_995_enable_oof_and_samples")
        cert = (suite.get("cp2_train_certify") or {}).get("certification") or {}
        if not cert.get("aggregate_passed", True):
            plan["proof_obligations"]["min_cert_rate"] = min(
                float(plan["proof_obligations"]["min_cert_rate"]), 0.985
            )
            plan["rationale"].append("prior_cert_failed_tighten_min_cert_rate")

    tail = _journal_tail(state_root)
    if _stagnation_same_digest(tail, 4):
        plan["training_distribution"]["seed_offset"] = int(plan["training_distribution"].get("seed_offset", 0)) + 19
        plan["rationale"].append("digest_stagnation_bump_seed")

    coord = coordinate_memory_policy_summary(state_root)
    plan["coordinate_memory"] = {
        "inspect": True,
        "index_verified": coord["index_verified"],
        "verified_entry_count": coord["verified_entry_count"],
        "counts_by_schema": coord["counts_by_schema"],
        "families": coord["families"],
        "curriculum_rows": coord["curriculum_rows"],
        "curriculum_exact_match_rate": coord["curriculum_exact_match_rate"],
        "chaotic_boundary_rows": coord["chaotic_boundary_rows"],
        "chaotic_fallback_lane_count": coord["chaotic_fallback_lane_count"],
        "chaotic_boundary_exact_match_rate": coord["chaotic_boundary_exact_match_rate"],
        "chaotic_basis_cross_lane_laws": coord["chaotic_basis_cross_lane_laws"],
        "chaotic_basis_unresolved_lanes": coord["chaotic_basis_unresolved_lanes"],
        "chaotic_basis_expanded_law_lane_ratio": coord["chaotic_basis_expanded_law_lane_ratio"],
        "chaotic_arx_recovered_unresolved_lanes": coord["chaotic_arx_recovered_unresolved_lanes"],
        "chaotic_arx_transition_match_rate": coord["chaotic_arx_transition_match_rate"],
        "chaotic_arx_all_transitions_match": coord["chaotic_arx_all_transitions_match"],
        "chaotic_arx_coordinate_verified": coord["chaotic_arx_coordinate_verified"],
        "chaotic_arx_coordinate_domain_cycles": coord["chaotic_arx_coordinate_domain_cycles"],
        "chaotic_arx_chunk_map_verified": coord["chaotic_arx_chunk_map_verified"],
        "chaotic_arx_chunk_map_block_count": coord["chaotic_arx_chunk_map_block_count"],
        "chaotic_arx_chunk_map_max_local_steps": coord["chaotic_arx_chunk_map_max_local_steps"],
        "chaotic_arx_chunk_size": coord["chaotic_arx_chunk_size"],
        "emulation_offload": {
            "present": coord["emulation_offload_present"],
            "passed": coord["emulation_offload_passed"],
            "backend_count": coord["emulation_offload_backend_count"],
            "ready_edge_count": coord["emulation_offload_ready_edge_count"],
            "ready_task_ids": coord["emulation_offload_ready_task_ids"],
            "runtime_present": coord["emulation_offload_runtime_present"],
            "runtime_passed": coord["emulation_offload_runtime_passed"],
            "runtime_verified_receipt_count": coord["emulation_offload_runtime_verified_receipt_count"],
            "runtime_backend_execution_count": coord["emulation_offload_runtime_backend_execution_count"],
            "runtime_verified_backend_execution_count": coord[
                "emulation_offload_runtime_verified_backend_execution_count"
            ],
            "runtime_process_isolated_backend_execution_count": coord[
                "emulation_offload_runtime_process_isolated_backend_execution_count"
            ],
            "runtime_verified_process_isolated_backend_execution_count": coord[
                "emulation_offload_runtime_verified_process_isolated_backend_execution_count"
            ],
            "runtime_unimplemented_ready_edges": coord["emulation_offload_runtime_unimplemented_ready_edges"],
        },
        "external_observation": {
            "present": coord["external_observation_present"],
            "passed": coord["external_observation_passed"],
            "grounded": coord["external_observation_grounded"],
            "observation_count": coord["external_observation_count"],
            "verified_observation_count": coord["external_verified_observation_count"],
        },
        "learning_impulse": {
            "present": coord["learning_impulse_present"],
            "passed": coord["learning_impulse_passed"],
            "selected_impulse_id": coord["learning_impulse_selected_id"],
            "candidate_count": coord["learning_impulse_candidate_count"],
        },
        "virtual_substrate_scaffold": {
            "present": coord["virtual_substrate_scaffold_present"],
            "passed": coord["virtual_substrate_scaffold_passed"],
            "candidate_count": coord["virtual_substrate_scaffold_candidate_count"],
            "future_scaffold_count": coord["virtual_substrate_scaffold_future_count"],
            "candidate_ids": coord["virtual_substrate_scaffold_candidate_ids"],
        },
        "world_model_aperture": {
            "present": coord["world_model_aperture_present"],
            "passed": coord["world_model_aperture_passed"],
            "world_contact_status": coord["world_model_aperture_contact_status"],
            "proof_debt": coord["world_model_aperture_proof_debt"],
            "modality_count": coord["world_model_aperture_modality_count"],
            "action_gate_count": coord["world_model_aperture_action_gate_count"],
        },
        "formal_discovery": {
            "present": coord["formal_discovery_present"],
            "passed": coord["formal_discovery_passed"],
            "receipt_count": coord["formal_discovery_receipt_count"],
            "equivalence_count": coord["formal_discovery_equivalence_count"],
            "required_claims_proven": coord["formal_discovery_required_claims_proven"],
            "candidate_claim_count": coord["formal_discovery_candidate_claim_count"],
        },
        "error_correction_accelerator": {
            "present": coord["error_correction_accelerator_present"],
            "passed": coord["error_correction_accelerator_passed"],
            "active_syndrome_count": coord["error_correction_active_syndrome_count"],
            "active_syndrome_weight": coord["error_correction_active_syndrome_weight"],
            "selected_repair_route_id": coord["error_correction_selected_route_id"],
            "selected_frontier_id": coord["error_correction_selected_frontier_id"],
        },
    }
    if coord["index_verified"] and coord["counts_by_schema"].get("rai.gf2_state_coordinate.v1", 0) >= 1:
        plan["coordinate_curriculum"]["enabled"] = True
        if coord["curriculum_rows"] <= 0:
            plan["coordinate_curriculum"]["samples"] = 64
            plan["coordinate_curriculum"]["max_delta"] = 8
            plan["rationale"].append("coordinate_memory_has_gf2_coordinate_generate_initial_curriculum")
        elif coord["curriculum_exact_match_rate"] >= 1.0:
            plan["coordinate_curriculum"]["samples"] = max(
                int(plan["coordinate_curriculum"]["samples"]),
                min(512, max(96, coord["curriculum_rows"])),
            )
            plan["coordinate_curriculum"]["max_delta"] = max(int(plan["coordinate_curriculum"]["max_delta"]), 16)
            plan["rationale"].append("verified_coordinate_curriculum_expand_rows_and_delta")
        else:
            plan["coordinate_curriculum"]["samples"] = max(int(plan["coordinate_curriculum"]["samples"]), 96)
            plan["coordinate_curriculum"]["max_delta"] = min(int(plan["coordinate_curriculum"]["max_delta"]), 8)
            plan["training_distribution"]["samples_multiplier"] = max(
                float(plan["training_distribution"]["samples_multiplier"]), 1.08
            )
            plan["rationale"].append("coordinate_curriculum_not_exact_hold_delta_and_raise_samples")
    elif coord["entry_count"] > 0 and not coord["index_verified"]:
        plan["coordinate_curriculum"]["enabled"] = False
        plan["rationale"].append("coordinate_memory_index_unverified_block_curriculum_expansion")

    if coord["chaotic_boundary_rows"] > 0 and coord["chaotic_boundary_exact_match_rate"] >= 1.0:
        plan["rationale"].append("chaotic_boundary_curriculum_available_for_basis_search")
    if coord["chaotic_basis_cross_lane_laws"] > 0:
        plan["rationale"].append("chaotic_basis_search_promote_cross_lane_copy")
    if coord["chaotic_basis_unresolved_lanes"] > 0:
        plan["rationale"].append("chaotic_basis_search_unresolved_lanes_need_arx_or_gf2_carry")
    if coord["chaotic_arx_recovered_unresolved_lanes"] >= 2 and coord["chaotic_arx_all_transitions_match"]:
        plan["rationale"].append("chaotic_arx_basis_resolves_A_E_lanes")
    if coord["chaotic_arx_coordinate_verified"]:
        plan["rationale"].append("chaotic_arx_coordinate_navigation_available")
    if coord["chaotic_arx_chunk_map_verified"]:
        # Math: verified chunk map over n cycles licenses the next finite
        # schedule domain to widen to 2n while preserving checkpoint gates.
        current_rounds = int(plan["coordinate_curriculum"].get("chaotic_boundary_rounds", 10))
        proven_rounds = int(coord["chaotic_arx_coordinate_domain_cycles"])
        widened_rounds = min(80, max(current_rounds, 20, 2 * max(1, proven_rounds)))
        current_chunk = int(plan["coordinate_curriculum"].get("arx_chunk_size", 2))
        tuned_chunk = max(2, min(8, _ceil_sqrt(widened_rounds)))
        plan["coordinate_curriculum"]["chaotic_boundary_rounds"] = widened_rounds
        plan["coordinate_curriculum"]["arx_chunk_size"] = tuned_chunk
        plan["rationale"].append("chaotic_arx_chunk_map_navigation_available")
        if widened_rounds > current_rounds:
            plan["rationale"].append("chaotic_arx_chunk_map_expand_schedule_rounds")
        if tuned_chunk != current_chunk:
            plan["rationale"].append("chaotic_arx_chunk_map_tune_anchor_spacing")
    if coord["emulation_offload_present"]:
        plan["emulation_offload"] = {
            "inspect": True,
            "present": coord["emulation_offload_present"],
            "passed": coord["emulation_offload_passed"],
            "backend_count": coord["emulation_offload_backend_count"],
            "ready_edge_count": coord["emulation_offload_ready_edge_count"],
            "ready_task_ids": coord["emulation_offload_ready_task_ids"],
        }
        plan["rationale"].append("emulation_offload_topology_available")
        if coord["emulation_offload_passed"]:
            plan["rationale"].append("emulation_offload_ready_edges_receipt_gated")
    if coord["emulation_offload_runtime_present"]:
        plan["emulation_offload"]["runtime_present"] = coord["emulation_offload_runtime_present"]
        plan["emulation_offload"]["runtime_passed"] = coord["emulation_offload_runtime_passed"]
        plan["emulation_offload"]["runtime_verified_receipt_count"] = coord[
            "emulation_offload_runtime_verified_receipt_count"
        ]
        plan["emulation_offload"]["runtime_backend_execution_count"] = coord[
            "emulation_offload_runtime_backend_execution_count"
        ]
        plan["emulation_offload"]["runtime_verified_backend_execution_count"] = coord[
            "emulation_offload_runtime_verified_backend_execution_count"
        ]
        plan["emulation_offload"]["runtime_process_isolated_backend_execution_count"] = coord[
            "emulation_offload_runtime_process_isolated_backend_execution_count"
        ]
        plan["emulation_offload"]["runtime_verified_process_isolated_backend_execution_count"] = coord[
            "emulation_offload_runtime_verified_process_isolated_backend_execution_count"
        ]
        plan["emulation_offload"]["runtime_unimplemented_ready_edges"] = coord[
            "emulation_offload_runtime_unimplemented_ready_edges"
        ]
        plan["rationale"].append("emulation_offload_runtime_receipts_available")
        if coord["emulation_offload_runtime_passed"]:
            plan["rationale"].append("emulation_offload_runtime_receipts_verified")
        if coord["emulation_offload_runtime_backend_execution_count"] > 0:
            plan["rationale"].append("emulation_offload_backend_modules_available")
        if coord["emulation_offload_runtime_verified_backend_execution_count"] > 0:
            plan["rationale"].append("emulation_offload_backend_modules_verified")
        if coord["emulation_offload_runtime_verified_process_isolated_backend_execution_count"] > 0:
            plan["rationale"].append("emulation_offload_process_isolated_backend_modules_verified")
    if coord["external_observation_present"]:
        plan["external_observation"] = {
            "inspect": True,
            "present": coord["external_observation_present"],
            "passed": coord["external_observation_passed"],
            "grounded": coord["external_observation_grounded"],
            "observation_count": coord["external_observation_count"],
            "verified_observation_count": coord["external_verified_observation_count"],
        }
        plan["rationale"].append("external_observation_coordinate_available")
        if coord["external_observation_grounded"]:
            plan["rationale"].append("external_observations_available_for_distillation")
        elif coord["external_observation_passed"]:
            plan["rationale"].append("external_observation_aperture_open_but_empty")
    if coord["learning_impulse_present"]:
        plan["learning_impulse"] = {
            "inspect": True,
            "present": coord["learning_impulse_present"],
            "passed": coord["learning_impulse_passed"],
            "selected_impulse_id": coord["learning_impulse_selected_id"],
            "candidate_count": coord["learning_impulse_candidate_count"],
        }
        plan["rationale"].append("learning_impulse_coordinate_available")
        if coord["learning_impulse_selected_id"]:
            plan["rationale"].append(f"learning_impulse_selected:{coord['learning_impulse_selected_id']}")
    if coord["virtual_substrate_scaffold_present"]:
        plan["virtual_substrate_scaffold"] = {
            "inspect": True,
            "present": coord["virtual_substrate_scaffold_present"],
            "passed": coord["virtual_substrate_scaffold_passed"],
            "candidate_count": coord["virtual_substrate_scaffold_candidate_count"],
            "future_scaffold_count": coord["virtual_substrate_scaffold_future_count"],
            "candidate_ids": coord["virtual_substrate_scaffold_candidate_ids"],
        }
        plan["rationale"].append("virtual_substrate_scaffold_available")
        if coord["virtual_substrate_scaffold_future_count"] > 0:
            plan["rationale"].append("virtual_substrate_future_links_available")
        if "bitmine_pow_search" in coord["virtual_substrate_scaffold_candidate_ids"]:
            plan["rationale"].append("virtual_substrate_bitmine_link_scaffolded")
        if "x402_payment_protocol" in coord["virtual_substrate_scaffold_candidate_ids"]:
            plan["rationale"].append("virtual_substrate_x402_link_scaffolded")
    if coord["world_model_aperture_present"]:
        plan["world_model_aperture"] = {
            "inspect": True,
            "present": coord["world_model_aperture_present"],
            "passed": coord["world_model_aperture_passed"],
            "world_contact_status": coord["world_model_aperture_contact_status"],
            "proof_debt": coord["world_model_aperture_proof_debt"],
            "modality_count": coord["world_model_aperture_modality_count"],
            "action_gate_count": coord["world_model_aperture_action_gate_count"],
        }
        plan["rationale"].append("world_model_aperture_available")
        if coord["world_model_aperture_contact_status"] == "aperture_empty":
            plan["rationale"].append("world_model_aperture_open_but_ungrounded")
        if coord["world_model_aperture_proof_debt"] > 0:
            plan["rationale"].append("world_model_proof_debt_requires_gate_reduction")
    if coord["formal_discovery_present"]:
        plan["formal_discovery"] = {
            "inspect": True,
            "present": coord["formal_discovery_present"],
            "passed": coord["formal_discovery_passed"],
            "receipt_count": coord["formal_discovery_receipt_count"],
            "equivalence_count": coord["formal_discovery_equivalence_count"],
            "required_claims_proven": coord["formal_discovery_required_claims_proven"],
            "candidate_claim_count": coord["formal_discovery_candidate_claim_count"],
        }
        plan["rationale"].append("formal_discovery_coordinate_available")
        if coord["formal_discovery_required_claims_proven"]:
            plan["rationale"].append("formal_discovery_required_theorem_classes_proven")
        if coord["formal_discovery_candidate_claim_count"] > 0:
            plan["rationale"].append("formal_discovery_candidate_boundaries_retained")
    if coord["error_correction_accelerator_present"]:
        plan["error_correction_accelerator"] = {
            "inspect": True,
            "present": coord["error_correction_accelerator_present"],
            "passed": coord["error_correction_accelerator_passed"],
            "active_syndrome_count": coord["error_correction_active_syndrome_count"],
            "active_syndrome_weight": coord["error_correction_active_syndrome_weight"],
            "selected_repair_route_id": coord["error_correction_selected_route_id"],
            "selected_frontier_id": coord["error_correction_selected_frontier_id"],
        }
        plan["rationale"].append("error_correction_accelerator_available")
        if coord["error_correction_active_syndrome_count"] > 0:
            plan["rationale"].append(
                f"error_correction_active_syndromes:{coord['error_correction_active_syndrome_count']}"
            )
        if coord["error_correction_selected_route_id"]:
            plan["rationale"].append(f"error_correction_selected:{coord['error_correction_selected_route_id']}")

    continuity = recursive_continuity_policy_summary(state_root)
    plan["recursive_continuity"] = {
        "enabled": True,
        "present": continuity["present"],
        "continuity_digest": continuity["continuity_digest"],
        "continuity_score": continuity["continuity_score"],
        "frontier_ids": continuity["frontier_ids"],
        "proof_proven": continuity["proof_proven"],
    }
    if continuity["present"]:
        plan["rationale"].append("recursive_continuity_state_available")
    if "derive_arx_or_gf2_carry_laws_for_unresolved_lanes" in continuity["frontier_ids"]:
        plan["rationale"].append("recursive_continuity_arx_frontier_active")
    if continuity["present"] and float(continuity["continuity_score"]) < 1.0:
        plan["rationale"].append("recursive_continuity_score_has_open_predicates")

    if suite and suite.get("status") == "passed":
        n = len(tail)
        if n >= 6 and all(str(e.get("suite_status")) == "passed" for e in tail[-6:]):
            if policy_fabric_from_plan_allowed():
                plan["proof_obligations"]["fabric_proof"] = True
                plan["rationale"].append("sustained_pass_policy_may_request_fabric_proof")
            if policy_cp7_from_plan_allowed():
                plan["proof_obligations"]["cp7_experimental"] = True
                plan["rationale"].append("sustained_pass_policy_may_request_cp7")

    g = load_guidance(state_root)
    plan = merge_guidance_into_plan(plan, g)

    # Self-modifying registry proposal: sustained success → add rotate lane once.
    rsp = Path(state_root).resolve() / "registry_state.json"
    has_rotate = False
    if rsp.is_file():
        try:
            st = json.loads(rsp.read_text(encoding="utf-8"))
            has_rotate = any(
                isinstance(o, dict) and o.get("ref") == "rotate_left_lane" for o in (st.get("ops") or [])
            )
        except (json.JSONDecodeError, OSError):
            pass
    if suite and suite.get("status") == "passed" and len(tail) >= 3 and not has_rotate:
        if all(str(e.get("suite_status")) == "passed" for e in tail[-3:]):
            q = plan.setdefault("registry", {}).setdefault("apply_after_pass", [])
            if isinstance(q, list) and "rotate_left_lane" not in q:
                q.append("rotate_left_lane")
                plan["rationale"].append("sustained_pass_propose_rotate_left_registry_extension")

    out_path = Path(state_root).resolve() / "next_cycle_plan.json"
    out_path.write_text(json.dumps(plan, indent=2), encoding="utf-8")
    hist = Path(state_root).resolve() / "policy_history.jsonl"
    hist.parent.mkdir(parents=True, exist_ok=True)
    with hist.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps({"plan_schema": plan.get("schema"), "rationale": plan.get("rationale")}, sort_keys=True) + "\n")
    return plan


def materialize_suite_kwargs(plan: dict[str, Any], *, cli_samples: int, cli_seed: int, cli_fabric: bool, cli_cp7: bool | None) -> dict[str, Any]:
    """Turn plan + CLI into ``run_checkpoint_suite`` kwargs (CLI wins on fabric/cp7 if set)."""
    td = plan.get("training_distribution") or {}
    mult = float(td.get("samples_multiplier", 1.0))
    samples = max(40, int(round(cli_samples * mult)))
    seed = int(cli_seed) + int(td.get("seed_offset", 0))
    ops = td.get("ops_filter")
    ops_filter: tuple[str, ...] | None = None
    if isinstance(ops, list) and ops:
        ops_filter = tuple(str(x) for x in ops)
    oof = bool(td.get("oof_second_shard", False))
    po = plan.get("proof_obligations") or {}
    min_cert = float(po.get("min_cert_rate", 0.99))
    fabric = bool(cli_fabric or (bool(po.get("fabric_proof")) and policy_fabric_from_plan_allowed()))
    if cli_cp7 is True:
        cp7: bool | None = True
    elif cli_cp7 is False:
        cp7 = False
    else:
        cp7 = True if (bool(po.get("cp7_experimental")) and policy_cp7_from_plan_allowed()) else None
    return {
        "samples_per_op": samples,
        "seed": seed,
        "ops_filter": ops_filter,
        "oof_second_shard": oof,
        "min_cert_rate": min_cert,
        "honest_datacenter": fabric,
        "cp7_experimental": cp7,
        "curriculum_samples": int((plan.get("coordinate_curriculum") or {}).get("samples", 64)),
        "curriculum_max_delta": int((plan.get("coordinate_curriculum") or {}).get("max_delta", 8)),
        "curriculum_include_antipodal": bool(
            (plan.get("coordinate_curriculum") or {}).get("include_antipodal", True)
        ),
        "chaotic_boundary_rounds": int((plan.get("coordinate_curriculum") or {}).get("chaotic_boundary_rounds", 10)),
        "arx_chunk_size": int((plan.get("coordinate_curriculum") or {}).get("arx_chunk_size", 2)),
    }


def registry_apply_queue(plan: dict[str, Any]) -> list[str]:
    reg = plan.get("registry") or {}
    raw = reg.get("apply_after_pass") or []
    if not isinstance(raw, list):
        return []
    return [str(x) for x in raw if isinstance(x, str)]
