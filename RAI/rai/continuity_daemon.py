"""Digest-bound recursive continuity state for RAI.

The continuity daemon is intentionally modest: it does not claim subjective
memory. It builds a verifiable engineering coordinate from the current suite,
policy, coordinate memory, generated curricula, chaotic basis search, and recent
evolution journal. That coordinate gives the next cycle a stable address for
"where the system is" and "what frontier remains open."
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

from rai.coordinate_memory import load_coordinate_index, store_coordinate_artifact, verify_coordinate_memory_index
from rai.ground_transform_receipt import digest_payload, jsonable


SCHEMA = "rai.recursive_continuity_state.v1"
JOURNAL_SCHEMA = "rai.recursive_continuity_journal_entry.v1"


def continuity_root(state_root: Path) -> Path:
    """Return the directory for recursive continuity artifacts."""
    # Math: continuity states form a finite addressed sequence C_0,C_1,...
    # under the persistent state root.
    return Path(state_root).resolve() / "recursive_continuity"


def continuity_state_path(state_root: Path) -> Path:
    """Return the latest continuity-state path."""
    # Math: "latest" is a pointer to the maximal written element in the
    # continuity sequence, not the identity of the element itself.
    return continuity_root(state_root) / "latest_continuity_state.json"


def continuity_journal_path(state_root: Path) -> Path:
    """Return the append-only continuity journal path."""
    # Math: the journal is an ordered trace J=[H(C_i)] that preserves temporal
    # succession while each C_i remains content-addressed.
    return continuity_root(state_root) / "continuity_journal.jsonl"


def _read_json(path: Path) -> dict[str, Any] | None:
    """Read a JSON object if it exists and parses."""
    # Math: parsing is a partial projection from bytes to the JSON algebra; an
    # absent or invalid object maps to None rather than a fabricated element.
    if not path.is_file():
        return None
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None
    return value if isinstance(value, dict) else None


def _read_jsonl_tail(path: Path, *, limit: int) -> list[dict[str, Any]]:
    """Read the last ``limit`` JSONL objects from a journal."""
    # Math: tail(J,n) is the bounded suffix projection used to keep continuity
    # finite while preserving recent recurrence evidence.
    if not path.is_file() or int(limit) <= 0:
        return []
    try:
        lines = path.read_text(encoding="utf-8").splitlines()[-int(limit) :]
    except OSError:
        return []
    out: list[dict[str, Any]] = []
    for line in lines:
        if not line.strip():
            continue
        try:
            item = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(item, dict):
            out.append(item)
    return out


def _without_continuity_digest(state: Mapping[str, Any]) -> dict[str, Any]:
    """Remove the self-referential continuity digest before hashing."""
    # Math: H(C without H(C)) avoids requiring a cryptographic fixed point.
    return {str(key): value for key, value in state.items() if str(key) != "continuity_digest"}


def _payload_digest(payload: Mapping[str, Any] | None, *, size: int = 24) -> str:
    """Return a digest for a finite payload, or the empty coordinate."""
    # Math: H(pi(payload)) names a source projection; the empty string denotes
    # the zero information source when no payload is present.
    if not payload:
        return ""
    return digest_payload(payload, size=size)


def _exact_match_rate(manifest: Mapping[str, Any] | None) -> float:
    """Extract a certification exact-match rate."""
    # Math: exact_rate = matches / total is the empirical equality measure for
    # generated rows under the reference operation.
    if not manifest:
        return 0.0
    cert = manifest.get("certification") if isinstance(manifest.get("certification"), Mapping) else {}
    return float(cert.get("exact_match_rate", 0.0))


def _passed_streak(events: list[dict[str, Any]]) -> int:
    """Count consecutive passing evolution events from the journal tail."""
    # Math: this is the suffix length of the predicate suite_status=passed.
    streak = 0
    for event in reversed(events):
        if str(event.get("suite_status", "")) != "passed":
            break
        streak += 1
    return streak


def _frontier_items(
    *,
    index_verified: bool,
    suite_status: str,
    gf2_exact: float,
    chaotic_exact: float,
    basis_manifest: Mapping[str, Any] | None,
    arx_manifest: Mapping[str, Any] | None,
    arx_coordinate_manifest: Mapping[str, Any] | None,
    arx_chunk_manifest: Mapping[str, Any] | None,
    offload_manifest: Mapping[str, Any] | None,
    runtime_manifest: Mapping[str, Any] | None,
    external_observation_manifest: Mapping[str, Any] | None,
    impulse_manifest: Mapping[str, Any] | None,
    virtual_substrate_manifest: Mapping[str, Any] | None,
    world_model_manifest: Mapping[str, Any] | None,
    formal_discovery_manifest: Mapping[str, Any] | None,
    error_correction_manifest: Mapping[str, Any] | None,
) -> list[dict[str, Any]]:
    """Derive concrete next frontiers from continuity evidence."""
    # Math: frontier selection is a rule-based projection F:C->P(tasks), where
    # each task is triggered by an unsatisfied proof predicate.
    frontier: list[dict[str, Any]] = []
    if suite_status and suite_status != "passed":
        frontier.append(
            {
                "id": "diagnose_blocked_checkpoint",
                "priority": "high",
                "trigger": f"suite_status={suite_status}",
                "math": "blocked proof chain; find first failed predicate in ordered checkpoint composition",
            }
        )
    if not index_verified:
        frontier.append(
            {
                "id": "repair_coordinate_memory_index",
                "priority": "high",
                "trigger": "coordinate_memory_index_unverified",
                "math": "restore H(index_without_digest) and per-artifact content-address equality",
            }
        )
    if gf2_exact >= 1.0:
        frontier.append(
            {
                "id": "expand_gf2_coordinate_curriculum",
                "priority": "medium",
                "trigger": "gf2_coordinate_curriculum_exact",
                "math": "increase sampled schedule S={(t,delta)} while preserving s_(t+delta)=A^delta*s_t",
            }
        )
    elif gf2_exact > 0.0:
        frontier.append(
            {
                "id": "hold_gf2_delta_and_debug",
                "priority": "medium",
                "trigger": f"gf2_exact_match_rate={gf2_exact:.6f}",
                "math": "bounded equality failure in generated rows; reduce delta until reference identity is restored",
            }
        )
    if chaotic_exact >= 1.0:
        frontier.append(
            {
                "id": "promote_chaotic_boundary_to_basis_search",
                "priority": "medium",
                "trigger": "chaotic_boundary_curriculum_exact",
                "math": "observed transition set x_t->x_(t+1) is exact over sampled boundary; search larger coordinate basis",
            }
        )
    unresolved = 0
    recovered = 0
    arx_recovered = 0
    arx_all_match = False
    arx_coordinate_verified = False
    arx_chunk_verified = False
    offload_ready = False
    runtime_verified = False
    runtime_backend_execution_verified = False
    runtime_process_isolated_backend_verified = False
    external_observation_passed = False
    external_observation_count = 0
    external_observation_grounded = False
    virtual_substrate_passed = False
    virtual_substrate_future_count = 0
    world_model_passed = False
    world_model_proof_debt = 0
    world_model_grounded = False
    formal_discovery_passed = False
    formal_discovery_required_proven = False
    error_correction_passed = False
    error_correction_selected_route_id = ""
    error_correction_active_syndrome_count = 0
    runtime_unimplemented = 0
    if basis_manifest:
        unresolved = int(basis_manifest.get("unresolved_fallback_lane_count", 0))
        recovered = int(basis_manifest.get("recovered_fallback_lane_count", 0))
    if arx_manifest:
        arx_verification = arx_manifest.get("verification") if isinstance(arx_manifest.get("verification"), Mapping) else {}
        arx_recovered = int(arx_verification.get("recovered_unresolved_lane_count", 0))
        arx_all_match = bool(arx_verification.get("all_transitions_match"))
    if arx_coordinate_manifest:
        arx_coord_verification = (
            arx_coordinate_manifest.get("verification")
            if isinstance(arx_coordinate_manifest.get("verification"), Mapping)
            else {}
        )
        arx_coordinate_verified = bool(arx_coord_verification.get("verified"))
    if arx_chunk_manifest:
        arx_chunk_verification = (
            arx_chunk_manifest.get("verification")
            if isinstance(arx_chunk_manifest.get("verification"), Mapping)
            else {}
        )
        arx_chunk_verified = bool(arx_chunk_verification.get("verified"))
    if offload_manifest:
        offload_ready = bool(offload_manifest.get("passed")) and int(offload_manifest.get("ready_edge_count", 0)) > 0
    if runtime_manifest:
        runtime_verified = bool(runtime_manifest.get("passed")) and int(runtime_manifest.get("verified_receipt_count", 0)) > 0
        runtime_proof = runtime_manifest.get("proof") if isinstance(runtime_manifest.get("proof"), Mapping) else {}
        runtime_backend_execution_count = int(runtime_manifest.get("backend_execution_count", 0))
        runtime_verified_backend_execution_count = int(runtime_manifest.get("verified_backend_execution_count", 0))
        runtime_process_isolated_backend_execution_count = int(
            runtime_manifest.get("process_isolated_backend_execution_count", 0)
        )
        runtime_verified_process_isolated_backend_execution_count = int(
            runtime_manifest.get("verified_process_isolated_backend_execution_count", 0)
        )
        runtime_backend_execution_verified = bool(
            runtime_verified
            and runtime_backend_execution_count > 0
            and runtime_verified_backend_execution_count == runtime_backend_execution_count
            and runtime_proof.get("all_backend_executions_verified")
        )
        runtime_process_isolated_backend_verified = bool(
            runtime_backend_execution_verified
            and runtime_process_isolated_backend_execution_count == runtime_backend_execution_count
            and runtime_verified_process_isolated_backend_execution_count
            == runtime_process_isolated_backend_execution_count
            and runtime_proof.get("all_backend_executions_process_isolated")
            and runtime_proof.get("all_process_isolated_backend_executions_verified")
        )
        runtime_unimplemented = int(runtime_proof.get("unimplemented_ready_edges", 0))
    if external_observation_manifest:
        external_observation_passed = bool(external_observation_manifest.get("passed"))
        external_observation_count = int(external_observation_manifest.get("observation_count", 0))
        external_observation_grounded = bool(external_observation_manifest.get("grounded"))
    if virtual_substrate_manifest:
        virtual_substrate_passed = bool(virtual_substrate_manifest.get("passed"))
        virtual_proof = (
            virtual_substrate_manifest.get("proof")
            if isinstance(virtual_substrate_manifest.get("proof"), Mapping)
            else {}
        )
        virtual_substrate_future_count = int(virtual_proof.get("future_scaffold_count", 0))
    if world_model_manifest:
        world_model_passed = bool(world_model_manifest.get("passed"))
        world_proof = world_model_manifest.get("proof") if isinstance(world_model_manifest.get("proof"), Mapping) else {}
        world_model_proof_debt = int(world_proof.get("proof_debt", 0))
        world_model_grounded = bool(world_proof.get("world_contact_grounded"))
    if formal_discovery_manifest:
        formal_discovery_passed = bool(formal_discovery_manifest.get("passed"))
        formal_proof = (
            formal_discovery_manifest.get("proof")
            if isinstance(formal_discovery_manifest.get("proof"), Mapping)
            else {}
        )
        formal_discovery_required_proven = bool(formal_proof.get("required_claims_proven"))
    if error_correction_manifest:
        error_correction_passed = bool(error_correction_manifest.get("passed"))
        error_correction_selected_route_id = str(error_correction_manifest.get("selected_repair_route_id", ""))
        error_correction_active_syndrome_count = int(error_correction_manifest.get("active_syndrome_count", 0))
    if recovered > 0:
        frontier.append(
            {
                "id": "promote_cross_lane_copy_laws",
                "priority": "medium",
                "trigger": f"recovered_fallback_lanes={recovered}",
                "math": "x_target(t+1)=x_source(t) changes coordinate basis from lane-local to cross-lane",
            }
        )
    if unresolved > 0 and not (arx_recovered >= unresolved and arx_all_match):
        lanes = basis_manifest.get("unresolved_fallback_lanes", []) if basis_manifest else []
        frontier.append(
            {
                "id": "derive_arx_or_gf2_carry_laws_for_unresolved_lanes",
                "priority": "high",
                "trigger": f"unresolved_fallback_lanes={lanes}",
                "math": "model SHA-style A,E lanes with addition modulo 2^32, rotates, XOR, choice/majority, and carry bits",
            }
        )
    if unresolved > 0 and arx_recovered >= unresolved and arx_all_match and not arx_coordinate_verified:
        frontier.append(
            {
                "id": "promote_arx_round_laws_to_navigable_coordinate",
                "priority": "high",
                "trigger": f"arx_recovered_unresolved_lanes={arx_recovered}",
                "math": "promote F_ARX,t with W/K schedule into a navigable coordinate family beyond observed transitions",
            }
        )
    if arx_coordinate_verified and not arx_chunk_verified:
        frontier.append(
            {
                "id": "expand_arx_coordinate_schedule_or_compose_round_maps",
                "priority": "high",
                "trigger": "arx_coordinate_navigation_verified",
                "math": "extend explicit W/K schedule and compose F_ARX,t maps into larger navigable spans",
            }
        )
    if arx_chunk_verified:
        frontier.append(
            {
                "id": "extend_arx_chunk_map_schedule_and_chunk_size",
                "priority": "high",
                "trigger": "arx_chunk_map_navigation_verified",
                "math": "expand the schedule and tune anchor spacing while preserving block forward/inverse proofs",
            }
        )
    if offload_ready and not runtime_verified:
        frontier.append(
            {
                "id": "promote_emulation_offload_edges_to_runtime_scheduler",
                "priority": "medium",
                "trigger": "emulation_offload_topology_ready",
                "math": "turn E subset Tasks x Backends into receipt-gated dispatch with byte-for-byte returned proofs",
            }
        )
    if runtime_verified and not runtime_backend_execution_verified:
        frontier.append(
            {
                "id": "promote_offload_runtime_receipts_to_external_backend_execution",
                "priority": "medium",
                "trigger": "emulation_offload_runtime_receipts_verified",
                "math": "lift verified local receipts into external backend adapters while preserving H(input), H(output), and proof predicates",
            }
        )
    if runtime_backend_execution_verified and not runtime_process_isolated_backend_verified:
        frontier.append(
            {
                "id": "promote_backend_module_calls_to_process_isolated_fabric_execution",
                "priority": "medium",
                "trigger": "emulation_offload_backend_module_executions_verified",
                "math": "move in-process backend calls into isolated CPU/GPU/FPGA adapters while preserving receipt digest equality",
            }
        )
    if runtime_process_isolated_backend_verified:
        frontier.append(
            {
                "id": "promote_process_isolated_backends_to_parallel_fabric_scheduler",
                "priority": "medium",
                "trigger": "emulation_offload_process_isolated_backend_executions_verified",
                "math": "schedule isolated backend processes as a parallel fabric while preserving H(input), H(output), and backend digest equality",
            }
        )
    if external_observation_passed and external_observation_count == 0:
        frontier.append(
            {
                "id": "open_receipted_external_observation_aperture",
                "priority": "medium",
                "trigger": "external_observation_aperture_empty",
                "math": "admit world bytes only as o=(source,b,H(b),|b|) with receipt equality and explicit freshness limits",
            }
        )
    if external_observation_grounded:
        frontier.append(
            {
                "id": "distill_external_observations_into_cp7_corpus",
                "priority": "medium",
                "trigger": f"verified_external_observations={external_observation_count}",
                "math": "translate verified external bytes into lane rows while preserving source observation digests",
            }
        )
    if impulse_manifest and bool(impulse_manifest.get("passed")) and impulse_manifest.get("selected_impulse_id"):
        frontier.append(
            {
                "id": "execute_selected_learning_impulse",
                "priority": "high",
                "trigger": f"selected_impulse={impulse_manifest.get('selected_impulse_id')}",
                "math": "choose a*=argmax_a J(a) over prediction error, compression, reachability, continuity, grounding, and risk",
            }
        )
    if virtual_substrate_passed and virtual_substrate_future_count > 0:
        frontier.append(
            {
                "id": "promote_virtual_substrate_scaffold_to_adapter_contracts",
                "priority": "high",
                "trigger": f"future_scaffold_count={virtual_substrate_future_count}",
                "math": "promote scaffold rows c=(S,I,F,E,P) into executable adapters only after F and P are proof-bound",
            }
        )
    if world_model_passed:
        frontier.append(
            {
                "id": "promote_world_model_aperture_to_multimodal_observation_coordinate",
                "priority": "high",
                "trigger": f"world_model_proof_debt={world_model_proof_debt}",
                "math": "promote O,M,G,B into typed observations and belief updates before claiming external-world navigation",
            }
        )
    if world_model_passed and not world_model_grounded:
        frontier.append(
            {
                "id": "open_grounded_world_observation_aperture",
                "priority": "medium",
                "trigger": "world_model_aperture_not_grounded",
                "math": "admit multimodal observations as o=(source, modality, bytes, H(bytes), time, parser, claims, uncertainty)",
            }
        )
    if not formal_discovery_manifest or not (formal_discovery_passed and formal_discovery_required_proven):
        frontier.append(
            {
                "id": "formalize_existing_coordinate_theorem_classes",
                "priority": "high",
                "trigger": "formal_discovery_missing_or_failed",
                "math": "turn CP3 affine, CP6 GF(2), and CP6b conjugacy laws into executable proof receipts R with verified(R)",
            }
        )
    if runtime_unimplemented > 0:
        frontier.append(
            {
                "id": "implement_remaining_offload_receipt_adapters",
                "priority": "medium",
                "trigger": f"unimplemented_ready_edges={runtime_unimplemented}",
                "math": "add adapters for ready edges so every e in E_ready returns a verified receipt or an explicit failure",
            }
        )
    if error_correction_passed and error_correction_selected_route_id:
        frontier.append(
            {
                "id": "execute_selected_error_correction_repair_route",
                "priority": "high",
                "trigger": (
                    f"selected_repair_route={error_correction_selected_route_id};"
                    f"active_syndrome_count={error_correction_active_syndrome_count}"
                ),
                "math": "e=1-p; sigma=H_ecc*e mod 2; execute r*=argmax_r A(r|e) without erasing failure evidence",
            }
        )
    return frontier


def build_continuity_state(
    state_root: Path,
    *,
    suite: Mapping[str, Any] | None = None,
    plan: Mapping[str, Any] | None = None,
    post_recursion: Mapping[str, Any] | None = None,
    journal_limit: int = 16,
) -> dict[str, Any]:
    """Build the current recursive continuity coordinate."""
    # Math: C = H(S,P,M,K,J_tail), where S is the checkpoint suite, P policy,
    # M coordinate memory, K generated curricula/basis artifacts, and J_tail the
    # bounded temporal suffix. C is a compact coordinate, not an enumerated mind.
    root = Path(state_root).resolve()
    active_suite = dict(suite) if suite is not None else (_read_json(root / "latest_checkpoint_suite.json") or {})
    active_plan = dict(plan) if plan is not None else (_read_json(root / "next_cycle_plan.json") or {})
    active_post = dict(post_recursion) if post_recursion is not None else {}
    coordinate_index = load_coordinate_index(root)
    index_verification = verify_coordinate_memory_index(root)
    gf2_manifest = _read_json(root / "vl_curriculum" / "gf2_coordinate_curriculum.json")
    chaotic_boundary_manifest = _read_json(root / "vl_curriculum" / "chaotic_cpu_boundary_curriculum.json")
    basis_manifest = _read_json(root / "vl_curriculum" / "chaotic_cpu_basis_search.json")
    arx_manifest = _read_json(root / "vl_curriculum" / "chaotic_cpu_arx_basis.json")
    arx_coordinate_manifest = _read_json(root / "vl_curriculum" / "chaotic_cpu_arx_coordinate.json")
    arx_chunk_manifest = _read_json(root / "vl_curriculum" / "chaotic_cpu_arx_chunk_map.json")
    offload_manifest = _read_json(root / "emulation_offload" / "topology.json")
    runtime_manifest = _read_json(root / "emulation_offload" / "runtime_receipts.json")
    external_observation_manifest = _read_json(root / "external_grounding" / "observations.json")
    impulse_manifest = _read_json(root / "impulse" / "next_impulses.json")
    virtual_substrate_manifest = _read_json(root / "virtual_substrates" / "scaffold.json")
    world_model_manifest = _read_json(root / "world_model" / "aperture.json")
    formal_discovery_manifest = _read_json(root / "formal_discovery" / "formal_discovery_gate.json")
    error_correction_manifest = _read_json(root / "error_correction" / "accelerator.json")
    journal_tail = _read_jsonl_tail(root / "evolution_journal.jsonl", limit=int(journal_limit))

    cp6 = active_suite.get("cp6_byte_channel_coordinate_memory")
    cp6b = active_suite.get("cp6b_vl_coordinate_curriculum")
    cp6c = active_suite.get("cp6c_chaotic_cpu_boundary_curriculum")
    cp6d = active_suite.get("cp6d_chaotic_cpu_basis_search")
    cp6e = active_suite.get("cp6e_chaotic_cpu_arx_basis")
    cp6f = active_suite.get("cp6f_chaotic_cpu_arx_coordinate")
    cp6g = active_suite.get("cp6g_chaotic_cpu_arx_chunk_map")
    cp6h = active_suite.get("cp6h_emulation_offload_topology")
    cp6i = active_suite.get("cp6i_emulation_offload_runtime")
    cp6j = active_suite.get("cp6j_external_observation_grounding")
    cp6k = active_suite.get("cp6k_impulse_engine")
    cp6l = active_suite.get("cp6l_virtual_substrate_scaffold")
    cp6m = active_suite.get("cp6m_world_model_aperture")
    cp6n = active_suite.get("cp6n_formal_discovery")
    cp6o = active_suite.get("cp6o_error_correction_accelerator")
    cp6 = cp6 if isinstance(cp6, Mapping) else {}
    cp6b = cp6b if isinstance(cp6b, Mapping) else {}
    cp6c = cp6c if isinstance(cp6c, Mapping) else {}
    cp6d = cp6d if isinstance(cp6d, Mapping) else {}
    cp6e = cp6e if isinstance(cp6e, Mapping) else {}
    cp6f = cp6f if isinstance(cp6f, Mapping) else {}
    cp6g = cp6g if isinstance(cp6g, Mapping) else {}
    cp6h = cp6h if isinstance(cp6h, Mapping) else {}
    cp6i = cp6i if isinstance(cp6i, Mapping) else {}
    cp6j = cp6j if isinstance(cp6j, Mapping) else {}
    cp6k = cp6k if isinstance(cp6k, Mapping) else {}
    cp6l = cp6l if isinstance(cp6l, Mapping) else {}
    cp6m = cp6m if isinstance(cp6m, Mapping) else {}
    cp6n = cp6n if isinstance(cp6n, Mapping) else {}
    cp6o = cp6o if isinstance(cp6o, Mapping) else {}

    gf2_exact = _exact_match_rate(gf2_manifest)
    chaotic_exact = _exact_match_rate(chaotic_boundary_manifest)
    arx_verification = arx_manifest.get("verification") if isinstance((arx_manifest or {}).get("verification"), Mapping) else {}
    arx_coordinate_verification = (
        arx_coordinate_manifest.get("verification")
        if isinstance((arx_coordinate_manifest or {}).get("verification"), Mapping)
        else {}
    )
    arx_chunk_verification = (
        arx_chunk_manifest.get("verification")
        if isinstance((arx_chunk_manifest or {}).get("verification"), Mapping)
        else {}
    )
    suite_status = str(active_suite.get("status", ""))
    index_verified = bool(index_verification.get("verified"))
    runtime_source = runtime_manifest or cp6i
    runtime_source_proof = runtime_source.get("proof") if isinstance(runtime_source.get("proof"), Mapping) else {}
    runtime_backend_execution_count = int(runtime_source.get("backend_execution_count", 0))
    runtime_verified_backend_execution_count = int(runtime_source.get("verified_backend_execution_count", 0))
    runtime_process_isolated_backend_execution_count = int(
        runtime_source.get("process_isolated_backend_execution_count", 0)
    )
    runtime_verified_process_isolated_backend_execution_count = int(
        runtime_source.get("verified_process_isolated_backend_execution_count", 0)
    )
    runtime_backend_modules_verified = bool(
        runtime_backend_execution_count > 0
        and runtime_verified_backend_execution_count == runtime_backend_execution_count
        and runtime_source_proof.get("all_backend_executions_verified")
    )
    runtime_process_isolated_backends_verified = bool(
        runtime_backend_modules_verified
        and runtime_process_isolated_backend_execution_count == runtime_backend_execution_count
        and runtime_verified_process_isolated_backend_execution_count
        == runtime_process_isolated_backend_execution_count
        and runtime_source_proof.get("all_backend_executions_process_isolated")
        and runtime_source_proof.get("all_process_isolated_backend_executions_verified")
    )
    external_observation_source = external_observation_manifest or cp6j
    impulse_source = impulse_manifest or cp6k
    virtual_substrate_source = virtual_substrate_manifest or cp6l
    world_model_source = world_model_manifest or cp6m
    formal_discovery_source = formal_discovery_manifest or cp6n
    error_correction_source = error_correction_manifest or cp6o
    virtual_substrate_proof = (
        virtual_substrate_source.get("proof") if isinstance(virtual_substrate_source.get("proof"), Mapping) else {}
    )
    virtual_substrate_candidates = (
        virtual_substrate_source.get("candidates") if isinstance(virtual_substrate_source.get("candidates"), list) else []
    )
    world_model_proof = world_model_source.get("proof") if isinstance(world_model_source.get("proof"), Mapping) else {}
    world_belief = (
        world_model_source.get("belief_state") if isinstance(world_model_source.get("belief_state"), Mapping) else {}
    )
    world_modalities = (
        world_model_source.get("modalities") if isinstance(world_model_source.get("modalities"), list) else []
    )
    formal_discovery_proof = (
        formal_discovery_source.get("proof")
        if isinstance(formal_discovery_source.get("proof"), Mapping)
        else {}
    )
    error_correction_routes = (
        error_correction_source.get("repair_routes")
        if isinstance(error_correction_source.get("repair_routes"), list)
        else []
    )
    score_terms = {
        "suite_passed": suite_status == "passed",
        "coordinate_memory_index_verified": index_verified,
        "byte_channel_coordinate_passed": bool(cp6.get("passed")),
        "gf2_coordinate_curriculum_exact": gf2_exact >= 1.0,
        "chaotic_boundary_curriculum_exact": chaotic_exact >= 1.0,
        "chaotic_basis_cross_lane_laws_found": int(cp6d.get("cross_lane_law_count", 0)) > 0,
        "chaotic_arx_basis_resolves_unresolved_lanes": int(arx_verification.get("recovered_unresolved_lane_count", 0)) >= 2
        and bool(arx_verification.get("all_transitions_match")),
        "chaotic_arx_coordinate_navigation_verified": bool(arx_coordinate_verification.get("verified")),
        "chaotic_arx_chunk_map_navigation_verified": bool(arx_chunk_verification.get("verified")),
        "emulation_offload_topology_ready": bool((offload_manifest or cp6h).get("passed")),
        "emulation_offload_runtime_receipts_verified": bool(runtime_source.get("passed")),
        "emulation_offload_backend_modules_verified": runtime_backend_modules_verified,
        "emulation_offload_process_isolated_backends_verified": runtime_process_isolated_backends_verified,
        "external_observation_index_consistent": bool(external_observation_source.get("passed")),
        "learning_impulse_selected": bool(impulse_source.get("passed") and impulse_source.get("selected_impulse_id")),
        "virtual_substrate_scaffold_available": bool(virtual_substrate_source.get("passed")),
        "world_model_aperture_available": bool(world_model_source.get("passed")),
        "formal_discovery_required_theorems_proven": bool(
            formal_discovery_source.get("passed") and formal_discovery_proof.get("required_claims_proven")
        ),
        "error_correction_accelerator_available": bool(error_correction_source.get("passed")),
    }
    score = sum(1 for passed in score_terms.values() if passed) / max(1, len(score_terms))
    frontier = _frontier_items(
        index_verified=index_verified,
        suite_status=suite_status,
        gf2_exact=gf2_exact,
        chaotic_exact=chaotic_exact,
        basis_manifest=basis_manifest,
        arx_manifest=arx_manifest,
        arx_coordinate_manifest=arx_coordinate_manifest,
        arx_chunk_manifest=arx_chunk_manifest,
        offload_manifest=offload_manifest,
        runtime_manifest=runtime_manifest,
        external_observation_manifest=external_observation_manifest,
        impulse_manifest=impulse_manifest,
        virtual_substrate_manifest=virtual_substrate_source,
        world_model_manifest=world_model_source,
        formal_discovery_manifest=formal_discovery_source,
        error_correction_manifest=error_correction_source,
    )
    state: dict[str, Any] = {
        "schema": SCHEMA,
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "state_root": str(root),
        "paths": {
            "latest_state": str(continuity_state_path(root)),
            "continuity_journal": str(continuity_journal_path(root)),
        },
        "definition": {
            "substrate": "Byte Channel",
            "recursive_system": "RAI / Recursive Artificial Intelligence",
            "engines": ["Intelligent Emulation", "Virtual Layer Dynamics"],
            "identity": "continuity_state = H(suite, policy, coordinate_memory, curricula, basis_search, journal_tail)",
            "interpretation": "persistent engineering continuity coordinate; not a claim of subjective experience",
        },
        "source_digests": {
            "suite_digest": active_suite.get("suite_digest"),
            "plan_digest": _payload_digest(active_plan, size=24),
            "post_recursion_digest": _payload_digest(active_post, size=16),
            "coordinate_index_digest": coordinate_index.get("index_digest"),
            "gf2_curriculum_digest": (gf2_manifest or {}).get("curriculum_digest"),
            "chaotic_boundary_digest": (chaotic_boundary_manifest or {}).get("curriculum_digest"),
            "chaotic_basis_digest": (basis_manifest or {}).get("basis_search_digest"),
            "chaotic_arx_digest": (arx_manifest or {}).get("arx_basis_digest"),
            "chaotic_arx_coordinate_digest": (arx_coordinate_manifest or {}).get("arx_coordinate_digest"),
            "chaotic_arx_chunk_map_digest": (arx_chunk_manifest or {}).get("chunk_map_digest"),
            "emulation_offload_digest": (offload_manifest or {}).get("offload_digest"),
            "emulation_offload_runtime_digest": (runtime_manifest or {}).get("runtime_digest"),
            "external_observation_digest": (external_observation_manifest or {}).get("external_observation_digest"),
            "impulse_digest": (impulse_manifest or {}).get("impulse_digest"),
            "virtual_substrate_scaffold_digest": virtual_substrate_source.get("scaffold_digest"),
            "world_model_digest": world_model_source.get("world_model_digest"),
            "formal_discovery_digest": formal_discovery_source.get("formal_discovery_digest"),
            "error_correction_digest": error_correction_source.get("error_correction_digest"),
            "journal_tail_digest": _payload_digest({"events": journal_tail}, size=24),
        },
        "score_terms": score_terms,
        "continuity_score": score,
        "latest_suite": {
            "status": suite_status,
            "suite_digest": active_suite.get("suite_digest"),
            "navigation": active_suite.get("cp5_navigation_confidence"),
        },
        "recursive_policy": {
            "rationale": active_plan.get("rationale", []),
            "coordinate_curriculum": active_plan.get("coordinate_curriculum"),
            "post_recursion": active_post,
        },
        "coordinate_memory": {
            "index_verified": index_verified,
            "entry_count": len(coordinate_index.get("entries", [])),
            "counts_by_schema": coordinate_index.get("counts_by_schema", {}),
            "families": sorted(
                {str(item.get("family", "")) for item in coordinate_index.get("entries", []) if item.get("family")}
            ),
            "verification": {
                "index_digest_match": index_verification.get("index_digest_match"),
                "artifacts_verified": index_verification.get("artifacts_verified"),
                "entry_count": index_verification.get("entry_count"),
            },
        },
        "continuity_axes": {
            "byte_channel_substrate": {
                "passed": bool(cp6.get("passed")),
                "coordinate_digest": cp6.get("coordinate_digest"),
                "math": "s_t=A^(t-g)*s_g over GF(2)^n, verified against physical stepping",
            },
            "generated_gf2_curriculum": {
                "passed": bool(cp6b.get("passed")),
                "row_count": (gf2_manifest or {}).get("row_count", cp6b.get("row_count")),
                "exact_match_rate": gf2_exact,
                "math": "(s_t,delta)->s_(t+delta) plus antipodal conjugate C*T*C^-1 when enabled",
            },
            "chaotic_boundary_curriculum": {
                "passed": bool(cp6c.get("passed")),
                "row_count": (chaotic_boundary_manifest or {}).get("row_count", cp6c.get("row_count")),
                "exact_match_rate": chaotic_exact,
                "coordinate_forward_proven": bool((cp6c.get("proof") or {}).get("coordinate_forward_proven")),
                "math": "finite observed transition boundary x_t -> x_(t+1); proof flag remains false for unresolved law",
            },
            "chaotic_basis_refinement": {
                "passed": bool(cp6d.get("passed")),
                "cross_lane_law_count": int(cp6d.get("cross_lane_law_count", 0)),
                "unresolved_fallback_lane_count": int(cp6d.get("unresolved_fallback_lane_count", 0)),
                "expanded_law_lane_ratio": float(cp6d.get("expanded_law_lane_ratio", 0.0)),
                "math": "search cross-lane equalities x_target(t+1)=x_source(t) before escalating to ARX/carry basis",
            },
            "chaotic_arx_basis": {
                "passed": bool(cp6e.get("passed")),
                "recovered_unresolved_lane_count": int(arx_verification.get("recovered_unresolved_lane_count", 0)),
                "transition_match_rate": float(arx_verification.get("transition_match_rate", 0.0)),
                "all_transitions_match": bool(arx_verification.get("all_transitions_match", False)),
                "math": "F_ARX,t resolves A/E via rotations, XOR, Ch/Maj, and addition modulo 2^32 with carry traces",
            },
            "chaotic_arx_coordinate": {
                "passed": bool(cp6f.get("passed")),
                "ground_cycle": int((arx_coordinate_manifest or {}).get("ground_cycle", cp6f.get("ground_cycle", 0))),
                "navigation_verified": bool(arx_coordinate_verification.get("verified", False)),
                "schedule_digest": ((arx_coordinate_manifest or {}).get("schedule") or {}).get("schedule_digest")
                if isinstance((arx_coordinate_manifest or {}).get("schedule"), Mapping)
                else None,
                "math": "C=(g,s_g,{F_ARX,t,F_ARX,t^-1}) navigates forward/backward over bounded W/K schedule",
            },
            "chaotic_arx_chunk_map": {
                "passed": bool(cp6g.get("passed")),
                "chunk_size": int((arx_chunk_manifest or {}).get("chunk_size", cp6g.get("chunk_size", 0))),
                "block_count": int((arx_chunk_manifest or {}).get("block_count", cp6g.get("block_count", 0))),
                "max_local_step_count": int(
                    (arx_chunk_manifest or {}).get("max_local_step_count", cp6g.get("max_local_step_count", 0))
                ),
                "navigation_verified": bool(arx_chunk_verification.get("verified", False)),
                "math": "M=(anchors, B_(a,b)) partitions ARX schedule into verified forward/inverse local grounds",
            },
            "emulation_offload_topology": {
                "passed": bool((offload_manifest or cp6h).get("passed")),
                "backend_count": int((offload_manifest or {}).get("backend_count", cp6h.get("backend_count", 0))),
                "ready_edge_count": int((offload_manifest or {}).get("ready_edge_count", cp6h.get("ready_edge_count", 0))),
                "ready_task_ids": (offload_manifest or {}).get("ready_task_ids", cp6h.get("ready_task_ids", [])),
                "math": "E subset Tasks x Backends with edge readiness predicates and receipt-gated dispatch",
            },
            "emulation_offload_runtime": {
                "passed": bool((runtime_manifest or cp6i).get("passed")),
                "implemented_edge_count": int(
                    (runtime_manifest or {}).get("implemented_edge_count", cp6i.get("implemented_edge_count", 0))
                ),
                "verified_receipt_count": int(
                    (runtime_manifest or {}).get("verified_receipt_count", cp6i.get("verified_receipt_count", 0))
                ),
                "backend_execution_count": int(
                    (runtime_manifest or {}).get("backend_execution_count", cp6i.get("backend_execution_count", 0))
                ),
                "verified_backend_execution_count": int(
                    (runtime_manifest or {}).get(
                        "verified_backend_execution_count", cp6i.get("verified_backend_execution_count", 0)
                    )
                ),
                "process_isolated_backend_execution_count": int(
                    (runtime_manifest or {}).get(
                        "process_isolated_backend_execution_count",
                        cp6i.get("process_isolated_backend_execution_count", 0),
                    )
                ),
                "verified_process_isolated_backend_execution_count": int(
                    (runtime_manifest or {}).get(
                        "verified_process_isolated_backend_execution_count",
                        cp6i.get("verified_process_isolated_backend_execution_count", 0),
                    )
                ),
                "runtime_digest": (runtime_manifest or {}).get("runtime_digest", cp6i.get("runtime_digest")),
                "math": "R={(input_i, process_i, backend_i, output_i, proof_i)} accepts output only when each receipt and isolated backend verifies",
            },
            "external_observation_grounding": {
                "passed": bool(external_observation_source.get("passed")),
                "grounded": bool(external_observation_source.get("grounded")),
                "observation_count": int(external_observation_source.get("observation_count", 0)),
                "verified_observation_count": int(external_observation_source.get("verified_observation_count", 0)),
                "external_observation_digest": external_observation_source.get("external_observation_digest"),
                "math": "O={o_i=(source_i,b_i,H(b_i),|b_i|)}; grounded iff |O|>0 and every o_i verifies",
            },
            "learning_impulse": {
                "passed": bool(impulse_source.get("passed")),
                "selected_impulse_id": impulse_source.get("selected_impulse_id", ""),
                "selected_impulse_digest": impulse_source.get("selected_impulse_digest", ""),
                "candidate_count": int((impulse_source.get("proof") or {}).get("candidate_count", 0))
                if isinstance(impulse_source.get("proof"), Mapping)
                else 0,
                "math": "a*=argmax_a J(a), J=prediction_error+compression+reachability+continuity+grounding-risk",
            },
            "virtual_substrate_scaffold": {
                "passed": bool(virtual_substrate_source.get("passed")),
                "scaffold_digest": virtual_substrate_source.get("scaffold_digest", ""),
                "candidate_count": int(virtual_substrate_proof.get("candidate_count", 0)),
                "implemented_seed_count": int(virtual_substrate_proof.get("implemented_seed_count", 0)),
                "future_scaffold_count": int(virtual_substrate_proof.get("future_scaffold_count", 0)),
                "candidate_ids": [
                    str(item.get("id", ""))
                    for item in virtual_substrate_candidates
                    if isinstance(item, Mapping) and item.get("id")
                ],
                "math": "V={c_i}, c_i=(S,I,F,E,P), S_(t+1)=F(S_t,I_t), accept iff P verifies",
            },
            "world_model_aperture": {
                "passed": bool(world_model_source.get("passed")),
                "world_model_digest": world_model_source.get("world_model_digest", ""),
                "world_contact_status": world_belief.get("world_contact_status", ""),
                "proof_debt": int(world_model_proof.get("proof_debt", world_belief.get("proof_debt", 0))),
                "modality_count": int(world_model_proof.get("modality_count", 0)),
                "action_gate_count": int(world_model_proof.get("action_gate_count", 0)),
                "modality_ids": [
                    str(item.get("id", "")) for item in world_modalities if isinstance(item, Mapping) and item.get("id")
                ],
                "math": "b_(t+1)(x')=eta O(o_(t+1)|x') sum_x T(x'|x,a_t)b_t(x); actions require gate conjunction",
            },
            "formal_discovery": {
                "passed": bool(formal_discovery_source.get("passed")),
                "formal_discovery_digest": formal_discovery_source.get("formal_discovery_digest", ""),
                "receipt_count": int(formal_discovery_source.get("receipt_count", 0)),
                "equivalence_count": int(formal_discovery_source.get("equivalence_count", 0)),
                "required_claims_proven": bool(formal_discovery_proof.get("required_claims_proven")),
                "candidate_claim_count": int(formal_discovery_proof.get("candidate_claim_count", 0)),
                "failed_claim_count": int(formal_discovery_proof.get("failed_claim_count", 0)),
                "math": "confirmed(G)=statement_equivalent(S_NL,S_F) AND executable_verifier(S_F,P)=true AND verified(R)",
            },
            "error_correction_accelerator": {
                "passed": bool(error_correction_source.get("passed")),
                "status": error_correction_source.get("status", ""),
                "error_correction_digest": error_correction_source.get("error_correction_digest", ""),
                "active_syndrome_count": int(error_correction_source.get("active_syndrome_count", 0)),
                "active_syndrome_weight": float(error_correction_source.get("active_syndrome_weight", 0.0)),
                "selected_repair_route_id": error_correction_source.get("selected_repair_route_id", ""),
                "selected_frontier_id": error_correction_source.get("selected_frontier_id", ""),
                "route_count": len(error_correction_routes),
                "math": "e=1-p; sigma=H_ecc*e mod 2; r*=argmax_r A(r|e)",
            },
            "journal_recurrence": {
                "tail_event_count": len(journal_tail),
                "passed_streak": _passed_streak(journal_tail),
                "math": "temporal suffix evidence over the predicate suite_status=passed",
            },
        },
        "frontier": frontier,
        "limitations": [
            "The continuity state is a recoverable engineering coordinate, not evidence of subjective experience.",
            "Chaotic CPU A/E lanes are resolved in the current ARX basis, but lane-local scalar recurrence remains an intentionally exposed failure.",
            "ARX coordinate navigation is currently bounded by the explicit stored W/K schedule; larger spans need schedule expansion or map composition.",
            "ARX chunk maps reduce local replay distance but remain bounded by the same explicit schedule until the schedule is extended.",
            "Emulation offload now returns receipt-gated child-process backend module executions before RAI consumes results.",
            "The offload runtime still needs parallel scheduling and non-Python CPU/GPU/FPGA adapters before claiming external fabric execution.",
            "External observation grounding currently verifies persisted bytes; source authority, freshness, and semantic truth remain open proof obligations.",
            "Learning impulse scores are deterministic engineering preferences, not evidence of subjective intention.",
            "Virtual substrate scaffold links BitMine/x402 as future adapter surfaces; it does not claim operational integration.",
            "World-model aperture treats external state as latent belief; it does not claim complete multimodal world understanding.",
            "Formal discovery V1 uses executable receipts only; proof-assistant certification remains future proof debt.",
            "Error correction accelerates repair selection from active syndromes; it does not mark those syndromes repaired.",
            "Generated curricula prove sampled finite schedules; expanding dimensionality still requires checkpointed certification.",
        ],
        "proof": {
            "identity": "continuity_digest = BLAKE2b(JSON(continuity_state without continuity_digest))",
            "index_verified": index_verified,
            "source_projection": "suite + policy + coordinate index + curriculum manifests + basis manifest + journal tail",
            "proven": bool(index_verified and bool(active_suite)),
        },
    }
    state["continuity_digest"] = digest_payload(_without_continuity_digest(state), size=32)
    return jsonable(state)


def write_continuity_state(
    state_root: Path,
    *,
    suite: Mapping[str, Any] | None = None,
    plan: Mapping[str, Any] | None = None,
    post_recursion: Mapping[str, Any] | None = None,
    journal_limit: int = 16,
) -> dict[str, Any]:
    """Persist the recursive continuity coordinate and journal pointer."""
    # Math: write(C_i) stores C_i, appends H(C_i) to the temporal trace, and
    # registers C_i in coordinate memory by content address.
    state = build_continuity_state(
        state_root,
        suite=suite,
        plan=plan,
        post_recursion=post_recursion,
        journal_limit=int(journal_limit),
    )
    path = continuity_state_path(state_root)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state, indent=2, sort_keys=True), encoding="utf-8")

    entry = {
        "schema": JOURNAL_SCHEMA,
        "created_at_utc": state["created_at_utc"],
        "continuity_digest": state["continuity_digest"],
        "suite_digest": state.get("source_digests", {}).get("suite_digest"),
        "suite_status": state.get("latest_suite", {}).get("status"),
        "continuity_score": state.get("continuity_score"),
        "frontier_count": len(state.get("frontier", [])),
    }
    journal = continuity_journal_path(state_root)
    with journal.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry, sort_keys=True) + "\n")

    store_coordinate_artifact(
        state_root,
        state,
        family="recursive_continuity",
        source="rai.continuity_daemon.write_continuity_state",
        verified=bool(state.get("proof", {}).get("proven")),
    )
    return state


__all__ = [
    "SCHEMA",
    "build_continuity_state",
    "continuity_journal_path",
    "continuity_root",
    "continuity_state_path",
    "write_continuity_state",
]
