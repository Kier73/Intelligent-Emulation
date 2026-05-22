"""Error-correction accelerator for continuous RAI operation.

Proof stays the stabilizer, but proof debt should not freeze the system.  This
module treats failed, missing, candidate, and ungrounded predicates as an error
syndrome.  The syndrome selects the next repair route while preserving the
failure evidence that made the route necessary.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Mapping

from rai.coordinate_memory import (
    load_coordinate_index,
    store_coordinate_artifact,
    verify_coordinate_memory_index,
)
from rai.ground_transform_receipt import digest_payload, jsonable


SCHEMA = "rai.error_correction_accelerator.v1"
SYNDROME_SCHEMA = "rai.error_correction_syndrome_bit.v1"
REPAIR_ROUTE_SCHEMA = "rai.error_correction_repair_route.v1"

SYNDROME_WEIGHTS = {
    "coordinate_memory_index_unverified": 3.00,
    "suite_blocked": 2.70,
    "external_observation_failed": 2.35,
    "external_observation_ungrounded": 1.00,
    "world_model_proof_debt_positive": 2.20,
    "world_model_aperture_ungrounded": 1.60,
    "formal_discovery_candidate_boundary": 0.95,
    "formal_discovery_failed_claim": 2.40,
    "formal_discovery_required_unproven": 2.10,
    "offload_unimplemented_ready_edges": 1.45,
    "virtual_substrate_future_scaffold_unpromoted": 1.05,
    "cp7_translation_blocked_or_failed": 1.70,
    "chaotic_boundary_law_unproven": 0.90,
    "chaotic_basis_unresolved_lanes": 1.80,
}

PARITY_CHECKS = (
    {
        "id": "coordinate_integrity_check",
        "bits": (
            "coordinate_memory_index_unverified",
            "suite_blocked",
            "external_observation_failed",
            "formal_discovery_failed_claim",
        ),
    },
    {
        "id": "world_grounding_check",
        "bits": (
            "external_observation_ungrounded",
            "world_model_proof_debt_positive",
            "world_model_aperture_ungrounded",
        ),
    },
    {
        "id": "substrate_translation_check",
        "bits": (
            "formal_discovery_candidate_boundary",
            "formal_discovery_required_unproven",
            "offload_unimplemented_ready_edges",
            "virtual_substrate_future_scaffold_unpromoted",
            "cp7_translation_blocked_or_failed",
            "chaotic_boundary_law_unproven",
            "chaotic_basis_unresolved_lanes",
        ),
    },
)

REPAIR_ROUTE_LIBRARY = (
    {
        "id": "repair_coordinate_memory_index",
        "covers": ("coordinate_memory_index_unverified",),
        "frontier_id": "repair_coordinate_memory_index",
        "description": "Restore coordinate-memory digest equality before expanding any downstream proof.",
        "proof_debt_reduction": 0.65,
        "reachability_gain": 0.55,
        "continuity_gain": 1.00,
        "grounding_gain": 0.15,
        "risk_penalty": 0.05,
        "cost_penalty": 0.20,
        "suggested_files": ("RAI/rai/coordinate_memory.py",),
    },
    {
        "id": "diagnose_blocked_checkpoint",
        "covers": ("suite_blocked", "cp7_translation_blocked_or_failed"),
        "frontier_id": "diagnose_blocked_checkpoint",
        "description": "Find the first blocked predicate in the ordered checkpoint chain.",
        "proof_debt_reduction": 0.85,
        "reachability_gain": 0.45,
        "continuity_gain": 0.75,
        "grounding_gain": 0.20,
        "risk_penalty": 0.10,
        "cost_penalty": 0.30,
        "suggested_files": ("RAI/rai/checkpoints.py", "RAI/rai/cp7_translation.py"),
    },
    {
        "id": "ground_external_observation_aperture",
        "covers": (
            "external_observation_failed",
            "external_observation_ungrounded",
            "world_model_aperture_ungrounded",
        ),
        "frontier_id": "open_receipted_external_observation_aperture",
        "description": "Admit receipted external bytes and keep byte integrity separate from semantics.",
        "proof_debt_reduction": 0.80,
        "reachability_gain": 0.60,
        "continuity_gain": 0.50,
        "grounding_gain": 1.00,
        "risk_penalty": 0.20,
        "cost_penalty": 0.35,
        "suggested_files": (
            "RAI/rai/external_channel.py",
            "RAI/rai/external_grounding.py",
            "RAI/rai/world_model_aperture.py",
        ),
    },
    {
        "id": "reduce_world_model_proof_debt",
        "covers": (
            "external_observation_ungrounded",
            "world_model_proof_debt_positive",
            "world_model_aperture_ungrounded",
        ),
        "frontier_id": "promote_world_model_aperture_to_multimodal_observation_coordinate",
        "description": "Convert world-model proof debt into implemented gates, typed observations, and repair receipts.",
        "proof_debt_reduction": 1.00,
        "reachability_gain": 0.70,
        "continuity_gain": 0.70,
        "grounding_gain": 0.95,
        "risk_penalty": 0.15,
        "cost_penalty": 0.40,
        "suggested_files": (
            "RAI/rai/world_model_aperture.py",
            "RAI/rai/external_grounding.py",
            "RAI/tests/test_world_model_aperture.py",
        ),
    },
    {
        "id": "complete_formal_discovery_boundaries",
        "covers": (
            "formal_discovery_candidate_boundary",
            "formal_discovery_failed_claim",
            "formal_discovery_required_unproven",
        ),
        "frontier_id": "formalize_existing_coordinate_theorem_classes",
        "description": "Promote candidate theorem receipts only when verifiers and witnesses replay.",
        "proof_debt_reduction": 0.90,
        "reachability_gain": 0.65,
        "continuity_gain": 0.70,
        "grounding_gain": 0.25,
        "risk_penalty": 0.10,
        "cost_penalty": 0.30,
        "suggested_files": (
            "RAI/rai/formal_discovery.py",
            "RAI/rai/formal_discovery_receipt.py",
            "Math Exploration/algorithm_logic_factory.py",
        ),
    },
    {
        "id": "implement_offload_receipt_adapters",
        "covers": ("offload_unimplemented_ready_edges",),
        "frontier_id": "implement_remaining_offload_receipt_adapters",
        "description": "Turn ready offload edges into adapters that return verified receipts or explicit failures.",
        "proof_debt_reduction": 0.55,
        "reachability_gain": 0.85,
        "continuity_gain": 0.55,
        "grounding_gain": 0.25,
        "risk_penalty": 0.20,
        "cost_penalty": 0.45,
        "suggested_files": ("RAI/rai/emulation_offload_runtime.py", "RAI/tests/test_emulation_offload.py"),
    },
    {
        "id": "promote_virtual_substrate_future_scaffolds",
        "covers": ("virtual_substrate_future_scaffold_unpromoted",),
        "frontier_id": "promote_virtual_substrate_scaffold_to_adapter_contracts",
        "description": "Promote future substrate links into executable c=(S,I,F,E,P) adapter contracts.",
        "proof_debt_reduction": 0.45,
        "reachability_gain": 0.90,
        "continuity_gain": 0.55,
        "grounding_gain": 0.30,
        "risk_penalty": 0.25,
        "cost_penalty": 0.40,
        "suggested_files": ("RAI/rai/virtual_substrate_scaffold.py", "RAI/rai/emulation_offload_runtime.py"),
    },
    {
        "id": "derive_unresolved_substrate_laws",
        "covers": ("chaotic_boundary_law_unproven", "chaotic_basis_unresolved_lanes"),
        "frontier_id": "derive_arx_or_gf2_carry_laws_for_unresolved_lanes",
        "description": "Use exposed chaotic boundary failures as the search pressure for richer transition laws.",
        "proof_debt_reduction": 0.60,
        "reachability_gain": 0.75,
        "continuity_gain": 0.60,
        "grounding_gain": 0.15,
        "risk_penalty": 0.15,
        "cost_penalty": 0.35,
        "suggested_files": ("RAI/rai/chaotic_arx_basis.py", "RAI/rai/chaotic_basis_search.py"),
    },
)


def _read_json(path: Path) -> dict[str, Any] | None:
    """Read one JSON object if it exists and parses."""
    # Math: bytes->JSON is a partial function.  Parse failure maps to None so
    # invalid evidence cannot masquerade as a valid syndrome input.
    if not Path(path).is_file():
        return None
    try:
        value = json.loads(Path(path).read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None
    return value if isinstance(value, dict) else None


def _accelerator_without_digest(accelerator: Mapping[str, Any]) -> dict[str, Any]:
    """Remove self-references and coordinate-memory fields before hashing."""
    # Math: error_correction_digest=H(A without digest/store/verification)
    # names the finite syndrome and selected route without a hash fixed point.
    return {
        str(key): value
        for key, value in accelerator.items()
        if str(key) not in {"error_correction_digest", "accelerator_store", "index_verification"}
    }


def _route_without_digest(route: Mapping[str, Any]) -> dict[str, Any]:
    """Remove the repair-route self-reference before hashing."""
    # Math: route_digest=H(r without route_digest) binds the cover set, score,
    # and proposed repair coordinate for deterministic replay.
    return {str(key): value for key, value in route.items() if str(key) != "route_digest"}


def _mapping(value: Any) -> dict[str, Any]:
    """Return ``value`` as a dictionary when it is a mapping."""
    # Math: this is the projection pi_M(x)=x for mapping values and empty set
    # otherwise, preserving finite evidence without inventing fields.
    return dict(value) if isinstance(value, Mapping) else {}


def _manifest_or_suite(root: Path, suite_value: Any, path: str) -> dict[str, Any]:
    """Choose a suite mapping first, then a persisted manifest."""
    # Math: evidence priority is suite coordinate S_i when present; otherwise
    # the persisted coordinate at W/path is the fallback projection.
    if isinstance(suite_value, Mapping):
        return dict(suite_value)
    return _read_json(root / path) or {}


def _is_cp7_blocked_or_failed(cp7: Mapping[str, Any]) -> bool:
    """Return whether CP7 produced an active translation failure."""
    # Math: skipped translation is the zero bit; only failed/blocked statuses
    # set e_i=1 because they contradict an attempted proof predicate.
    status = str(cp7.get("status", ""))
    return status.startswith("failed") or status.startswith("blocked") or bool(cp7.get("blocking"))


def _collect_evidence(state_root: Path, suite: Mapping[str, Any] | None) -> dict[str, Any]:
    """Project current RAI state into error-correction evidence."""
    # Math: evidence E is a finite projection of suite, manifests, and
    # coordinate memory; syndrome e=f(E) is deterministic over that projection.
    root = Path(state_root).resolve()
    active_suite = dict(suite) if suite is not None else (_read_json(root / "latest_checkpoint_suite.json") or {})
    index = load_coordinate_index(root)
    index_verification = verify_coordinate_memory_index(root)
    external = _manifest_or_suite(
        root,
        active_suite.get("cp6j_external_observation_grounding"),
        "external_grounding/observations.json",
    )
    runtime = _manifest_or_suite(
        root,
        active_suite.get("cp6i_emulation_offload_runtime"),
        "emulation_offload/runtime_receipts.json",
    )
    virtual_substrate = _manifest_or_suite(
        root,
        active_suite.get("cp6l_virtual_substrate_scaffold"),
        "virtual_substrates/scaffold.json",
    )
    world_model = _manifest_or_suite(
        root,
        active_suite.get("cp6m_world_model_aperture"),
        "world_model/aperture.json",
    )
    formal = _manifest_or_suite(
        root,
        active_suite.get("cp6n_formal_discovery"),
        "formal_discovery/formal_discovery_gate.json",
    )
    cp6c = _mapping(active_suite.get("cp6c_chaotic_cpu_boundary_curriculum"))
    cp6d = _mapping(active_suite.get("cp6d_chaotic_cpu_basis_search"))
    cp7 = _mapping(active_suite.get("cp7_internet_translation"))
    runtime_proof = _mapping(runtime.get("proof"))
    virtual_proof = _mapping(virtual_substrate.get("proof"))
    world_proof = _mapping(world_model.get("proof"))
    world_belief = _mapping(world_model.get("belief_state"))
    formal_proof = _mapping(formal.get("proof"))
    cp6c_proof = _mapping(cp6c.get("proof"))
    return {
        "suite_status": str(active_suite.get("status", "")),
        "suite_digest": active_suite.get("suite_digest", ""),
        "coordinate_index_digest": index.get("index_digest", ""),
        "coordinate_memory_verified": bool(index_verification.get("verified")),
        "coordinate_memory_entry_count": len(index.get("entries", [])),
        "external_observation_passed": bool(external.get("passed")),
        "external_observation_grounded": bool(external.get("grounded")),
        "external_observation_count": int(external.get("observation_count", 0)),
        "failed_external_observation_count": int(external.get("failed_observation_count", 0)),
        "external_observation_digest": external.get("external_observation_digest", ""),
        "world_model_passed": bool(world_model.get("passed")),
        "world_contact_status": str(world_belief.get("world_contact_status", "")),
        "world_model_proof_debt": int(world_proof.get("proof_debt", world_belief.get("proof_debt", 0))),
        "world_model_digest": world_model.get("world_model_digest", ""),
        "formal_discovery_passed": bool(formal.get("passed")),
        "formal_required_claims_proven": bool(formal_proof.get("required_claims_proven")),
        "formal_candidate_claim_count": int(formal_proof.get("candidate_claim_count", 0)),
        "formal_failed_claim_count": int(formal_proof.get("failed_claim_count", 0)),
        "formal_discovery_digest": formal.get("formal_discovery_digest", ""),
        "runtime_passed": bool(runtime.get("passed")),
        "runtime_unimplemented_ready_edges": int(runtime_proof.get("unimplemented_ready_edges", 0)),
        "runtime_digest": runtime.get("runtime_digest", ""),
        "virtual_substrate_passed": bool(virtual_substrate.get("passed")),
        "virtual_substrate_future_scaffold_count": int(virtual_proof.get("future_scaffold_count", 0)),
        "virtual_substrate_scaffold_digest": virtual_substrate.get("scaffold_digest", ""),
        "cp7_status": str(cp7.get("status", "")),
        "cp7_blocked_or_failed": _is_cp7_blocked_or_failed(cp7),
        "chaotic_boundary_passed": bool(cp6c.get("passed")),
        "chaotic_boundary_forward_proven": bool(cp6c_proof.get("coordinate_forward_proven")),
        "chaotic_basis_unresolved_lanes": int(cp6d.get("unresolved_fallback_lane_count", 0)),
    }


def _syndrome_bit(
    *,
    bit_id: str,
    active: bool,
    source: str,
    predicate: str,
    evidence: Any,
    repair_hint: str,
) -> dict[str, Any]:
    """Build one Boolean error-coordinate row."""
    # Math: e_i=1 iff predicate_i(E)=false or open; expected codeword is all
    # zero error bits, so every active bit accelerates a named repair route.
    bit = 1 if bool(active) else 0
    weight = float(SYNDROME_WEIGHTS[bit_id])
    row: dict[str, Any] = {
        "schema": SYNDROME_SCHEMA,
        "id": str(bit_id),
        "bit": bit,
        "active": bool(active),
        "weight": weight,
        "weighted_bit": round(weight * bit, 6),
        "source": str(source),
        "predicate": str(predicate),
        "evidence": evidence,
        "repair_hint": str(repair_hint),
        "math": "e_i=1 iff predicate_i(E) is unsatisfied; target codeword is e=0",
    }
    row["bit_digest"] = digest_payload(row, size=16)
    return jsonable(row)


def _build_syndrome_vector(evidence: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Build the ordered error syndrome vector."""
    # Math: e=(e_1,...,e_n) in {0,1}^n, with e_i derived from finite evidence
    # predicates.  The order fixes a stable coordinate basis for repair.
    suite_status = str(evidence.get("suite_status", ""))
    return [
        _syndrome_bit(
            bit_id="coordinate_memory_index_unverified",
            active=not bool(evidence.get("coordinate_memory_verified")),
            source="coordinate_memory",
            predicate="verify_coordinate_memory_index(state_root).verified",
            evidence={
                "verified": bool(evidence.get("coordinate_memory_verified")),
                "entry_count": int(evidence.get("coordinate_memory_entry_count", 0)),
            },
            repair_hint="repair_coordinate_memory_index",
        ),
        _syndrome_bit(
            bit_id="suite_blocked",
            active=bool(suite_status.startswith("blocked")),
            source="checkpoint_suite",
            predicate="suite.status does not start with blocked",
            evidence={"suite_status": suite_status},
            repair_hint="diagnose_blocked_checkpoint",
        ),
        _syndrome_bit(
            bit_id="external_observation_failed",
            active=int(evidence.get("failed_external_observation_count", 0)) > 0,
            source="external_grounding",
            predicate="failed_external_observation_count == 0",
            evidence={"failed_external_observation_count": int(evidence.get("failed_external_observation_count", 0))},
            repair_hint="ground_external_observation_aperture",
        ),
        _syndrome_bit(
            bit_id="external_observation_ungrounded",
            active=bool(evidence.get("external_observation_passed"))
            and not bool(evidence.get("external_observation_grounded")),
            source="external_grounding",
            predicate="external observations are grounded when the aperture is open",
            evidence={
                "passed": bool(evidence.get("external_observation_passed")),
                "grounded": bool(evidence.get("external_observation_grounded")),
                "observation_count": int(evidence.get("external_observation_count", 0)),
            },
            repair_hint="open_receipted_external_observation_aperture",
        ),
        _syndrome_bit(
            bit_id="world_model_proof_debt_positive",
            active=int(evidence.get("world_model_proof_debt", 0)) > 0,
            source="world_model_aperture",
            predicate="world_model_proof_debt == 0",
            evidence={"proof_debt": int(evidence.get("world_model_proof_debt", 0))},
            repair_hint="reduce_world_model_proof_debt",
        ),
        _syndrome_bit(
            bit_id="world_model_aperture_ungrounded",
            active=str(evidence.get("world_contact_status", "")) in {"aperture_empty", "contradicted"},
            source="world_model_aperture",
            predicate="world_contact_status == grounded",
            evidence={"world_contact_status": str(evidence.get("world_contact_status", ""))},
            repair_hint="promote_world_model_aperture_to_multimodal_observation_coordinate",
        ),
        _syndrome_bit(
            bit_id="formal_discovery_candidate_boundary",
            active=int(evidence.get("formal_candidate_claim_count", 0)) > 0,
            source="formal_discovery",
            predicate="formal candidate claims are resolved or explicitly bounded",
            evidence={"candidate_claim_count": int(evidence.get("formal_candidate_claim_count", 0))},
            repair_hint="complete_formal_discovery_boundaries",
        ),
        _syndrome_bit(
            bit_id="formal_discovery_failed_claim",
            active=int(evidence.get("formal_failed_claim_count", 0)) > 0,
            source="formal_discovery",
            predicate="formal_failed_claim_count == 0",
            evidence={"failed_claim_count": int(evidence.get("formal_failed_claim_count", 0))},
            repair_hint="complete_formal_discovery_boundaries",
        ),
        _syndrome_bit(
            bit_id="formal_discovery_required_unproven",
            active=bool(evidence.get("formal_discovery_passed"))
            and not bool(evidence.get("formal_required_claims_proven")),
            source="formal_discovery",
            predicate="required theorem classes are proven",
            evidence={
                "passed": bool(evidence.get("formal_discovery_passed")),
                "required_claims_proven": bool(evidence.get("formal_required_claims_proven")),
            },
            repair_hint="formalize_existing_coordinate_theorem_classes",
        ),
        _syndrome_bit(
            bit_id="offload_unimplemented_ready_edges",
            active=int(evidence.get("runtime_unimplemented_ready_edges", 0)) > 0,
            source="emulation_offload_runtime",
            predicate="every ready edge has a receipt adapter",
            evidence={"unimplemented_ready_edges": int(evidence.get("runtime_unimplemented_ready_edges", 0))},
            repair_hint="implement_remaining_offload_receipt_adapters",
        ),
        _syndrome_bit(
            bit_id="virtual_substrate_future_scaffold_unpromoted",
            active=int(evidence.get("virtual_substrate_future_scaffold_count", 0)) > 0,
            source="virtual_substrate_scaffold",
            predicate="future scaffold rows have executable F and P before use",
            evidence={"future_scaffold_count": int(evidence.get("virtual_substrate_future_scaffold_count", 0))},
            repair_hint="promote_virtual_substrate_scaffold_to_adapter_contracts",
        ),
        _syndrome_bit(
            bit_id="cp7_translation_blocked_or_failed",
            active=bool(evidence.get("cp7_blocked_or_failed")),
            source="cp7_translation",
            predicate="CP7 is not blocked or failed when attempted",
            evidence={"cp7_status": str(evidence.get("cp7_status", ""))},
            repair_hint="diagnose_blocked_checkpoint",
        ),
        _syndrome_bit(
            bit_id="chaotic_boundary_law_unproven",
            active=bool(evidence.get("chaotic_boundary_passed"))
            and not bool(evidence.get("chaotic_boundary_forward_proven")),
            source="chaotic_cpu_boundary_curriculum",
            predicate="coordinate_forward_proven is true for chaotic boundary law",
            evidence={
                "passed": bool(evidence.get("chaotic_boundary_passed")),
                "coordinate_forward_proven": bool(evidence.get("chaotic_boundary_forward_proven")),
            },
            repair_hint="derive_unresolved_substrate_laws",
        ),
        _syndrome_bit(
            bit_id="chaotic_basis_unresolved_lanes",
            active=int(evidence.get("chaotic_basis_unresolved_lanes", 0)) > 0,
            source="chaotic_basis_search",
            predicate="unresolved_fallback_lane_count == 0",
            evidence={"unresolved_fallback_lane_count": int(evidence.get("chaotic_basis_unresolved_lanes", 0))},
            repair_hint="derive_unresolved_substrate_laws",
        ),
    ]


def _parity_syndrome(rows: list[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Project error bits through fixed parity checks."""
    # Math: sigma=H_ecc*e mod 2.  Each parity row groups related proof bits;
    # the full e vector is retained because even parity can still hide debt.
    bits = {str(row.get("id")): int(row.get("bit", 0)) for row in rows}
    out = []
    for check in PARITY_CHECKS:
        names = tuple(str(item) for item in check["bits"])
        parity = sum(bits.get(name, 0) for name in names) % 2
        out.append(
            {
                "id": str(check["id"]),
                "bits": list(names),
                "parity": int(parity),
                "active_bit_count": sum(bits.get(name, 0) for name in names),
                "math": "sigma_j = sum_i H_ji e_i mod 2",
            }
        )
    return out


def _route_score(route: Mapping[str, Any], rows: list[Mapping[str, Any]]) -> float:
    """Score one repair route against the active syndrome."""
    # Math: A(r)=sum_i w_i e_i cover(r,i)+0.65*debt+0.45*reach
    # +0.40*continuity+0.35*grounding-0.30*risk-0.20*cost.
    covers = {str(item) for item in route.get("covers", ())}
    covered_weight = sum(float(row.get("weighted_bit", 0.0)) for row in rows if str(row.get("id", "")) in covers)
    if covered_weight <= 0.0:
        return 0.0
    score = (
        covered_weight
        + 0.65 * float(route.get("proof_debt_reduction", 0.0))
        + 0.45 * float(route.get("reachability_gain", 0.0))
        + 0.40 * float(route.get("continuity_gain", 0.0))
        + 0.35 * float(route.get("grounding_gain", 0.0))
        - 0.30 * float(route.get("risk_penalty", 0.0))
        - 0.20 * float(route.get("cost_penalty", 0.0))
    )
    return round(score, 6)


def _repair_routes(rows: list[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Build and rank repair routes from the syndrome vector."""
    # Math: selected route r*=argmax_r A(r|e).  Inactive routes remain visible
    # with score 0 so absence of selection is auditably deterministic.
    active_ids = {str(row.get("id", "")) for row in rows if int(row.get("bit", 0))}
    routes = []
    for source in REPAIR_ROUTE_LIBRARY:
        covers = tuple(str(item) for item in source.get("covers", ()))
        active_covers = [item for item in covers if item in active_ids]
        route: dict[str, Any] = {
            "schema": REPAIR_ROUTE_SCHEMA,
            "id": str(source["id"]),
            "frontier_id": str(source["frontier_id"]),
            "description": str(source["description"]),
            "covers": list(covers),
            "active_covers": active_covers,
            "suggested_files": list(source.get("suggested_files", ())),
            "score_components": {
                "covered_syndrome_weight": round(
                    sum(float(row.get("weighted_bit", 0.0)) for row in rows if str(row.get("id", "")) in covers),
                    6,
                ),
                "proof_debt_reduction": float(source.get("proof_debt_reduction", 0.0)),
                "reachability_gain": float(source.get("reachability_gain", 0.0)),
                "continuity_gain": float(source.get("continuity_gain", 0.0)),
                "grounding_gain": float(source.get("grounding_gain", 0.0)),
                "risk_penalty": float(source.get("risk_penalty", 0.0)),
                "cost_penalty": float(source.get("cost_penalty", 0.0)),
            },
            "route_score": _route_score(source, rows),
            "math": "r*=argmax_r A(r|e), where A rewards covered syndrome weight and expected debt reduction",
        }
        route["route_digest"] = digest_payload(_route_without_digest(route), size=20)
        routes.append(route)
    if not active_ids:
        route = {
            "schema": REPAIR_ROUTE_SCHEMA,
            "id": "maintain_error_correction_monitor",
            "frontier_id": "maintain_error_correction_monitor",
            "description": "No active syndrome bits; keep the correction monitor attached to continuity.",
            "covers": [],
            "active_covers": [],
            "suggested_files": ["RAI/rai/error_correction_accelerator.py"],
            "score_components": {
                "covered_syndrome_weight": 0.0,
                "proof_debt_reduction": 0.0,
                "reachability_gain": 0.0,
                "continuity_gain": 0.25,
                "grounding_gain": 0.0,
                "risk_penalty": 0.0,
                "cost_penalty": 0.05,
            },
            "route_score": 0.09,
            "math": "if e=0 then r*=monitor; no repair is fabricated",
        }
        route["route_digest"] = digest_payload(_route_without_digest(route), size=20)
        routes.append(route)
    routes.sort(key=lambda item: (-float(item["route_score"]), str(item["id"])))
    return jsonable(routes)


def build_error_correction_accelerator(
    state_root: Path,
    *,
    suite: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Build the active error-correction acceleration coordinate."""
    # Math: A_ec=(E,sigma,R,r*) with e_i in {0,1}, sigma=H_ecc*e mod 2,
    # and r*=argmax_r A(r|e).  Active errors accelerate repair; they do not
    # cause a fake pass or erase the failed predicate.
    root = Path(state_root).resolve()
    evidence = _collect_evidence(root, suite)
    syndrome = _build_syndrome_vector(evidence)
    parity = _parity_syndrome(syndrome)
    routes = _repair_routes(syndrome)
    selected = routes[0] if routes else {}
    active_ids = [str(row["id"]) for row in syndrome if int(row.get("bit", 0))]
    active_weight = round(sum(float(row.get("weighted_bit", 0.0)) for row in syndrome), 6)
    accelerator: dict[str, Any] = {
        "schema": SCHEMA,
        "state_root": str(root),
        "definition": {
            "name": "error correction as acceleration",
            "principle": "failure is a syndrome that selects the next repair route",
            "predicate_vector": "p_i=1 iff proof predicate i is satisfied",
            "error_vector": "e_i=1-p_i",
            "syndrome": "sigma = H_ecc * e mod 2",
            "selection": "r* = argmax_r A(r|e)",
            "acceleration": "active proof debt raises repair priority without being counted as repaired",
        },
        "source_digests": {
            "suite_digest": evidence.get("suite_digest", ""),
            "coordinate_index_digest": evidence.get("coordinate_index_digest", ""),
            "external_observation_digest": evidence.get("external_observation_digest", ""),
            "runtime_digest": evidence.get("runtime_digest", ""),
            "virtual_substrate_scaffold_digest": evidence.get("virtual_substrate_scaffold_digest", ""),
            "world_model_digest": evidence.get("world_model_digest", ""),
            "formal_discovery_digest": evidence.get("formal_discovery_digest", ""),
        },
        "evidence": evidence,
        "syndrome_vector": syndrome,
        "active_syndrome_ids": active_ids,
        "active_syndrome_count": len(active_ids),
        "active_syndrome_weight": active_weight,
        "parity_syndrome": parity,
        "repair_routes": routes,
        "selected_repair_route_id": selected.get("id", ""),
        "selected_frontier_id": selected.get("frontier_id", ""),
        "selected_route_digest": selected.get("route_digest", ""),
        "proof": {
            "identity": "error_correction_digest = H(accelerator without error_correction_digest)",
            "syndrome_formula": "e=1-p; sigma=H_ecc*e mod 2",
            "route_formula": "r*=argmax_r A(r|e)",
            "deterministic_selection": "repair_routes sorted by (-route_score,id); selected = first",
            "syndrome_bit_count": len(syndrome),
            "parity_check_count": len(parity),
            "route_count": len(routes),
            "has_selected_route": bool(selected),
            "failure_preserved": True,
        },
        "limitations": [
            "Active syndrome bits are not repaired merely because this accelerator observes them.",
            "Route scores are deterministic engineering priorities, not guarantees of successful repair.",
            "Parity checks summarize failure geometry, but the full syndrome vector remains the source of action.",
        ],
        "passed": bool(syndrome and routes and selected),
    }
    accelerator["status"] = "accelerating" if active_ids else "stable"
    accelerator["error_correction_digest"] = digest_payload(_accelerator_without_digest(accelerator), size=32)
    return jsonable(accelerator)


def write_error_correction_accelerator(
    state_root: Path,
    *,
    suite: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Persist and index the error-correction accelerator."""
    # Math: write(A_ec) stores the current syndrome coordinate so continuity
    # can compare later repair deltas against the exact failure vector it saw.
    root = Path(state_root).resolve()
    path = root / "error_correction" / "accelerator.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    accelerator = build_error_correction_accelerator(root, suite=suite)
    accelerator["manifest_path"] = str(path)
    accelerator["error_correction_digest"] = digest_payload(_accelerator_without_digest(accelerator), size=32)
    path.write_text(json.dumps(jsonable(accelerator), indent=2, sort_keys=True), encoding="utf-8")
    store = store_coordinate_artifact(
        root,
        accelerator,
        family="error_correction",
        source="rai.error_correction_accelerator.write_error_correction_accelerator",
        verified=bool(accelerator.get("passed")),
    )
    verification = verify_coordinate_memory_index(root)
    accelerator["accelerator_store"] = store
    accelerator["index_verification"] = verification
    accelerator["passed"] = bool(accelerator.get("passed") and verification.get("verified"))
    accelerator["error_correction_digest"] = digest_payload(_accelerator_without_digest(accelerator), size=32)
    path.write_text(json.dumps(jsonable(accelerator), indent=2, sort_keys=True), encoding="utf-8")
    return jsonable(accelerator)


__all__ = [
    "REPAIR_ROUTE_SCHEMA",
    "SCHEMA",
    "SYNDROME_SCHEMA",
    "build_error_correction_accelerator",
    "write_error_correction_accelerator",
]
