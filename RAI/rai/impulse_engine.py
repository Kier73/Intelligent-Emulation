"""Receipted impulse engine for RAI learning frontiers.

The impulse engine is not a claim of desire. It is a deterministic preference
functional over possible next learnings: reduce failed prediction, compress
observations into laws, expand reachable coordinates, preserve continuity, and
open grounded world contact without accepting unverified action.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Mapping

from rai.coordinate_memory import load_coordinate_index, store_coordinate_artifact, verify_coordinate_memory_index
from rai.ground_transform_receipt import digest_payload, jsonable


SCHEMA = "rai.impulse_engine.v1"
IMPULSE_SCHEMA = "rai.learning_impulse.v1"

WEIGHTS = {
    "prediction_error": 1.35,
    "compression_gain": 1.05,
    "reachability_gain": 1.20,
    "continuity_gain": 1.10,
    "grounding_gain": 1.15,
    "risk_penalty": -0.90,
}


def _read_json(path: Path) -> dict[str, Any] | None:
    """Read one JSON object if it exists and parses."""
    # Math: failed parsing is an explicit absence of usable evidence; no
    # malformed state is promoted into an impulse source.
    if not Path(path).is_file():
        return None
    try:
        value = json.loads(Path(path).read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None
    return value if isinstance(value, dict) else None


def _impulse_without_digest(impulse: Mapping[str, Any]) -> dict[str, Any]:
    """Remove the self-reference before hashing one impulse."""
    # Math: impulse_digest=H(i without impulse_digest) names one possible next
    # learning action without requiring a hash fixed point.
    return {str(key): value for key, value in impulse.items() if str(key) != "impulse_digest"}


def _engine_without_digest(engine: Mapping[str, Any]) -> dict[str, Any]:
    """Remove self-references and coordinate-memory fields before hashing."""
    # Math: H(E without H(E)) content-addresses the ordered impulse set and its
    # evidence projection.
    return {
        str(key): value
        for key, value in engine.items()
        if str(key) not in {"impulse_digest", "impulse_store", "index_verification"}
    }


def _score(components: Mapping[str, float]) -> float:
    """Return the weighted impulse functional J."""
    # Math: J(a)=Σ_k w_k phi_k(a), where phi are normalized frontier features:
    # prediction error, compression, reachability, continuity, grounding, risk.
    total = 0.0
    for key, weight in WEIGHTS.items():
        total += float(weight) * float(components.get(key, 0.0))
    return round(total, 6)


def _make_impulse(
    *,
    impulse_id: str,
    trigger: str,
    description: str,
    components: Mapping[str, float],
    next_questions: list[str],
    experiments: list[str],
    substrate_targets: list[str],
    proof_obligations: list[str],
) -> dict[str, Any]:
    """Build one deterministic learning impulse."""
    # Math: an impulse is a candidate action a with score J(a); it is accepted
    # as guidance only after its evidence and proof obligations are explicit.
    impulse: dict[str, Any] = {
        "schema": IMPULSE_SCHEMA,
        "id": str(impulse_id),
        "trigger": str(trigger),
        "description": str(description),
        "score_components": {str(key): float(value) for key, value in components.items()},
        "impulse_score": _score(components),
        "next_questions": list(next_questions),
        "experiments": list(experiments),
        "substrate_targets": list(substrate_targets),
        "proof_obligations": list(proof_obligations),
        "math": "J=1.35*prediction_error + 1.05*compression + 1.20*reachability + 1.10*continuity + 1.15*grounding - 0.90*risk",
    }
    impulse["impulse_digest"] = digest_payload(_impulse_without_digest(impulse), size=24)
    return jsonable(impulse)


def _evidence_from_state(state_root: Path, suite: Mapping[str, Any] | None) -> dict[str, Any]:
    """Project the current state into impulse-engine evidence."""
    # Math: evidence e is a finite projection of suite/checkpoint coordinates;
    # the impulse engine is deterministic over e, not over hidden context.
    root = Path(state_root).resolve()
    active_suite = dict(suite) if suite is not None else (_read_json(root / "latest_checkpoint_suite.json") or {})
    index = load_coordinate_index(root)
    index_verification = verify_coordinate_memory_index(root)
    runtime = active_suite.get("cp6i_emulation_offload_runtime")
    external = active_suite.get("cp6j_external_observation_grounding")
    formal = active_suite.get("cp6n_formal_discovery")
    arx_chunk = active_suite.get("cp6g_chaotic_cpu_arx_chunk_map")
    byte_coord = active_suite.get("cp6_byte_channel_coordinate_memory")
    curriculum = active_suite.get("cp6b_vl_coordinate_curriculum")
    runtime = runtime if isinstance(runtime, Mapping) else (_read_json(root / "emulation_offload" / "runtime_receipts.json") or {})
    external = external if isinstance(external, Mapping) else (_read_json(root / "external_grounding" / "observations.json") or {})
    formal = formal if isinstance(formal, Mapping) else (_read_json(root / "formal_discovery" / "formal_discovery_gate.json") or {})
    arx_chunk = arx_chunk if isinstance(arx_chunk, Mapping) else (_read_json(root / "vl_curriculum" / "chaotic_cpu_arx_chunk_map.json") or {})
    byte_coord = byte_coord if isinstance(byte_coord, Mapping) else {}
    curriculum = curriculum if isinstance(curriculum, Mapping) else (_read_json(root / "vl_curriculum" / "gf2_coordinate_curriculum.json") or {})
    runtime_proof = runtime.get("proof") if isinstance(runtime.get("proof"), Mapping) else {}
    formal_proof = formal.get("proof") if isinstance(formal.get("proof"), Mapping) else {}
    return {
        "suite_status": active_suite.get("status", ""),
        "coordinate_memory_verified": bool(index_verification.get("verified")),
        "coordinate_entry_count": int(index.get("entry_count", len(index.get("entries", [])))),
        "byte_coordinate_passed": bool(byte_coord.get("passed")),
        "gf2_curriculum_passed": bool(curriculum.get("passed")),
        "arx_chunk_passed": bool(arx_chunk.get("passed")),
        "arx_chunk_navigation_verified": bool((arx_chunk.get("verification") or {}).get("verified"))
        if isinstance(arx_chunk.get("verification"), Mapping)
        else False,
        "offload_runtime_passed": bool(runtime.get("passed")),
        "process_isolated_backend_verified": bool(
            runtime_proof.get("all_backend_executions_process_isolated")
            and runtime_proof.get("all_process_isolated_backend_executions_verified")
        ),
        "external_observation_passed": bool(external.get("passed")),
        "external_observation_grounded": bool(external.get("grounded")),
        "external_observation_count": int(external.get("observation_count", 0)),
        "failed_external_observation_count": int(external.get("failed_observation_count", 0)),
        "formal_discovery_passed": bool(formal.get("passed")),
        "formal_discovery_required_claims_proven": bool(formal_proof.get("required_claims_proven")),
        "formal_discovery_receipt_count": int(formal.get("receipt_count", 0)),
    }


def build_impulse_engine_state(
    state_root: Path,
    *,
    suite: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Build the next-learning impulse coordinate."""
    # Math: impulse engine E chooses over candidate actions a using
    # argmax_a J(a), but keeps all scored candidates for audit and repair.
    root = Path(state_root).resolve()
    evidence = _evidence_from_state(root, suite)
    impulses: list[dict[str, Any]] = []

    if evidence["byte_coordinate_passed"] or evidence["arx_chunk_passed"]:
        impulses.append(
            _make_impulse(
                impulse_id="formalize_virtual_substrate_transition_interface",
                trigger="verified_byte_or_arx_coordinate_available",
                description="Promote any byte-encoded transition law S_(t+1)=F(S_t,I_t) into a reusable virtual substrate interface.",
                components={
                    "prediction_error": 0.15,
                    "compression_gain": 0.90,
                    "reachability_gain": 1.00,
                    "continuity_gain": 0.95,
                    "grounding_gain": 0.45,
                    "risk_penalty": 0.20,
                },
                next_questions=[
                    "What minimal schema represents state, input, transition law, inverse or replay bound, and proof predicate?",
                    "Which current Byte Channel and ARX coordinates already instantiate that schema?",
                ],
                experiments=[
                    "Wrap GF(2), ARX chunk-map, and external observations behind one substrate_law adapter contract.",
                    "Prove navigate(g,t)=state_t for each adapter before allowing policy to consume it.",
                ],
                substrate_targets=["byte_channel_gf2", "chaotic_cpu_arx", "external_observation_bytes"],
                proof_obligations=[
                    "state-transition law encoded as bytes",
                    "prediction equals observed operation on held-out coordinates",
                    "failed transition laws return explicit failed receipts",
                ],
            )
        )

    if evidence["formal_discovery_receipt_count"] > 0 and not evidence["formal_discovery_required_claims_proven"]:
        impulses.append(
            _make_impulse(
                impulse_id="formalize_existing_coordinate_theorem_classes",
                trigger="formal_discovery_receipts_present_but_required_claims_unproven",
                description="Repair or complete executable proof receipts for existing affine, GF(2), and conjugacy coordinate laws.",
                components={
                    "prediction_error": 0.65,
                    "compression_gain": 0.95,
                    "reachability_gain": 0.90,
                    "continuity_gain": 1.00,
                    "grounding_gain": 0.55,
                    "risk_penalty": 0.10,
                },
                next_questions=[
                    "Which receipt failed its digest, verifier, or structural witness predicate?",
                    "Can the failed theorem class be repaired from existing coordinate-memory artifacts?",
                ],
                experiments=[
                    "Re-run CP6n and isolate the first non-proven required theorem class.",
                    "Keep ARX chunk-map evidence candidate-bound until its general schedule theorem is proven.",
                ],
                substrate_targets=["formal_discovery", "byte_channel_gf2", "vl_post_ground_affine"],
                proof_obligations=[
                    "receipt_digest replays",
                    "required theorem classes have proof_status=proven",
                    "structural equivalence requires a commuting-diagram witness",
                ],
            )
        )

    if evidence["process_isolated_backend_verified"]:
        impulses.append(
            _make_impulse(
                impulse_id="parallelize_process_isolated_backend_fabric",
                trigger="process_isolated_backend_executions_verified",
                description="Schedule verified child-process backends as a parallel execution fabric while preserving receipt multiset equality.",
                components={
                    "prediction_error": 0.10,
                    "compression_gain": 0.35,
                    "reachability_gain": 0.85,
                    "continuity_gain": 0.80,
                    "grounding_gain": 0.25,
                    "risk_penalty": 0.35,
                },
                next_questions=[
                    "Can receipt order be made commutative so parallel completion order does not alter runtime_digest?",
                    "Which backend failures should retry, and which should be immediate verified=false coordinates?",
                ],
                experiments=[
                    "Run ready offload edges concurrently and sort receipts by task_id before hashing.",
                    "Inject timeout and bad-output backends to prove failure coordinates remain explicit.",
                ],
                substrate_targets=["byte_channel_reservoir", "chaotic_cpu_emulator", "a_infra_agent_machine"],
                proof_obligations=[
                    "parallel receipt multiset digest is invariant under completion order",
                    "each backend output preserves H(input), H(output), and predicate equality",
                ],
            )
        )

    if evidence["external_observation_passed"] and not evidence["external_observation_grounded"]:
        impulses.append(
            _make_impulse(
                impulse_id="open_receipted_external_observation_aperture",
                trigger="external_observation_coordinate_empty",
                description="Admit real world bytes as verified observation coordinates before claiming open-world learning.",
                components={
                    "prediction_error": 0.30,
                    "compression_gain": 0.40,
                    "reachability_gain": 0.55,
                    "continuity_gain": 0.55,
                    "grounding_gain": 1.00,
                    "risk_penalty": 0.25,
                },
                next_questions=[
                    "Which external source should be observed first, and what freshness limit makes the receipt honest?",
                    "What semantic verifier, if any, is needed after byte integrity is proven?",
                ],
                experiments=[
                    "Fetch one small declared HTTP(S) source through the existing channel plane and re-run CP6j.",
                    "Record freshness TTL and source authority separately from byte integrity.",
                ],
                substrate_targets=["external_bytes", "cp7_corpus", "channel_plane"],
                proof_obligations=[
                    "o=(source,b,H(b),|b|) verifies",
                    "freshness and authority are not collapsed into byte integrity",
                ],
            )
        )

    if evidence["external_observation_grounded"]:
        impulses.append(
            _make_impulse(
                impulse_id="distill_external_observations_into_virtual_substrate_rows",
                trigger=f"verified_external_observations={evidence['external_observation_count']}",
                description="Translate grounded external bytes into training rows and CP7 spans while preserving source observation digests.",
                components={
                    "prediction_error": 0.45,
                    "compression_gain": 0.75,
                    "reachability_gain": 0.70,
                    "continuity_gain": 0.60,
                    "grounding_gain": 0.90,
                    "risk_penalty": 0.35,
                },
                next_questions=[
                    "Which declared codec best preserves the external bytes' operational shape?",
                    "Can the distilled rows predict held-out external spans without erasing source provenance?",
                ],
                experiments=[
                    "Run distill_external over verified observations and carry observation_digest into the manifest.",
                    "Promote the distilled rows into CP7 only after certification passes.",
                ],
                substrate_targets=["external_observation", "distilled_rows", "cp7_translation"],
                proof_obligations=[
                    "distilled row digest is linked to observation_digest",
                    "codec proof passes on held-out rows",
                ],
            )
        )

    if evidence["failed_external_observation_count"] > 0 or not evidence["coordinate_memory_verified"]:
        impulses.append(
            _make_impulse(
                impulse_id="repair_contradicted_or_unverified_coordinates",
                trigger="failed_observation_or_coordinate_index",
                description="Prefer repair when receipts or coordinate memory contradict their bytes.",
                components={
                    "prediction_error": 1.00,
                    "compression_gain": 0.40,
                    "reachability_gain": 0.75,
                    "continuity_gain": 1.00,
                    "grounding_gain": 0.75,
                    "risk_penalty": 0.05,
                },
                next_questions=[
                    "Which digest, byte length, or artifact path first breaks equality?",
                    "Can the failure be reproduced from persisted bytes without network access?",
                ],
                experiments=[
                    "Recompute the failing receipt digests and isolate the first contradictory coordinate.",
                    "Keep the failed coordinate in memory as a boundary of the current model.",
                ],
                substrate_targets=["coordinate_memory", "external_observation"],
                proof_obligations=[
                    "first failed predicate is named",
                    "repair does not delete the failure evidence",
                ],
            )
        )

    impulses.sort(key=lambda item: (-float(item["impulse_score"]), str(item["id"])))
    selected = impulses[0] if impulses else {}
    engine: dict[str, Any] = {
        "schema": SCHEMA,
        "state_root": str(root),
        "definition": {
            "name": "open recursive coordinate intelligence impulse engine",
            "substrate_principle": "Any system whose state-transition law can be encoded in bytes can become a navigable virtual substrate.",
            "operation_loop": [
                "model it",
                "emulate it",
                "predict it",
                "enter any state coordinate",
                "run through that substrate",
                "compare prediction to operation",
                "repair the model",
                "continue",
            ],
            "intention_formula": "a* = argmax_a E[J(a)]",
        },
        "evidence": evidence,
        "weights": dict(WEIGHTS),
        "impulses": impulses,
        "selected_impulse_id": selected.get("id", ""),
        "selected_impulse_digest": selected.get("impulse_digest", ""),
        "proof": {
            "identity": "impulse_digest = H(engine without impulse_digest)",
            "deterministic_selection": "impulses sorted by (-J,id); selected = first",
            "candidate_count": len(impulses),
            "has_selected_impulse": bool(selected),
        },
        "limitations": [
            "This is a lawful preference over next learnings, not subjective desire.",
            "Scores are deterministic heuristics and must be revised when failure evidence accumulates.",
            "External grounding remains byte-integrity grounding until freshness, authority, and semantic truth are separately proven.",
        ],
        "passed": bool(impulses),
    }
    engine["impulse_digest"] = digest_payload(_engine_without_digest(engine), size=32)
    return jsonable(engine)


def write_impulse_engine_state(
    state_root: Path,
    *,
    suite: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Persist and index the impulse-engine state."""
    # Math: write(E) stores the ordered impulse set as a coordinate so future
    # policy can decide whether it followed or contradicted its own frontier law.
    root = Path(state_root).resolve()
    out_dir = root / "impulse"
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / "next_impulses.json"
    engine = build_impulse_engine_state(root, suite=suite)
    engine["manifest_path"] = str(path)
    engine["impulse_digest"] = digest_payload(_engine_without_digest(engine), size=32)
    path.write_text(json.dumps(jsonable(engine), indent=2, sort_keys=True), encoding="utf-8")
    store = store_coordinate_artifact(
        root,
        engine,
        family="learning_impulse",
        source="rai.impulse_engine.write_impulse_engine_state",
        verified=bool(engine.get("passed")),
    )
    verification = verify_coordinate_memory_index(root)
    engine["impulse_store"] = store
    engine["index_verification"] = verification
    engine["passed"] = bool(engine.get("passed") and verification.get("verified"))
    path.write_text(json.dumps(jsonable(engine), indent=2, sort_keys=True), encoding="utf-8")
    return jsonable(engine)


__all__ = [
    "IMPULSE_SCHEMA",
    "SCHEMA",
    "build_impulse_engine_state",
    "write_impulse_engine_state",
]
