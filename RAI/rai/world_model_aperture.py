"""World-model aperture scaffold for RAI.

This module does not claim a complete world model. It records the first honest
bridge from byte-encoded substrates into external-world modeling: typed
observations, hidden state, belief updates, action gates, receipts, and proof
debt. The result is a coordinate-memory artifact that can later be promoted
into multimodal observation adapters.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Mapping

from rai.coordinate_memory import store_coordinate_artifact, verify_coordinate_memory_index
from rai.ground_transform_receipt import digest_payload, jsonable


SCHEMA = "rai.world_model_aperture.v1"
MODALITY_SCHEMA = "rai.world_model_modality_scaffold.v1"
ACTION_GATE_SCHEMA = "rai.world_model_action_gate.v1"


def _workspace_root() -> Path:
    """Return the shared workspace root containing RAI and sibling substrates."""
    # Math: workspace root W is the common coordinate origin; each source path
    # is interpreted as p -> W/p so cross-repo anchors remain comparable.
    return Path(__file__).resolve().parents[2]


def _manifest_path(state_root: Path) -> Path:
    """Return the world-model aperture manifest path."""
    # Math: latest_world_model is a pointer; world_model_digest is the identity.
    return Path(state_root).resolve() / "world_model" / "aperture.json"


def _read_json(path: Path) -> dict[str, Any] | None:
    """Read a JSON object if it exists and parses."""
    # Math: bytes->JSON is a partial map; parse failure is absence of usable
    # evidence, not a license to invent world state.
    if not Path(path).is_file():
        return None
    try:
        value = json.loads(Path(path).read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None
    return value if isinstance(value, dict) else None


def _source_report(workspace_root: Path, paths: list[str]) -> dict[str, Any]:
    """Return source-anchor existence evidence."""
    # Math: anchor_present(P)=forall p in P, exists(W/p). This proves only that
    # a named surface exists, not that its semantics are integrated.
    items = []
    for rel in paths:
        path = workspace_root / rel
        items.append({"path": rel, "exists": path.exists(), "is_file": path.is_file()})
    return {
        "paths": items,
        "present": bool(paths) and all(item["exists"] for item in items),
        "present_count": sum(1 for item in items if item["exists"]),
        "required_count": len(paths),
    }


def _modality_without_digest(modality: Mapping[str, Any]) -> dict[str, Any]:
    """Remove the modality self-reference before hashing."""
    # Math: modality_digest=H(m without modality_digest) names one evidence
    # channel without requiring a hash fixed point.
    return {str(key): value for key, value in modality.items() if str(key) != "modality_digest"}


def _gate_without_digest(gate: Mapping[str, Any]) -> dict[str, Any]:
    """Remove the gate self-reference before hashing."""
    # Math: gate_digest=H(g without gate_digest) names one proof predicate.
    return {str(key): value for key, value in gate.items() if str(key) != "gate_digest"}


def _aperture_without_digest(aperture: Mapping[str, Any]) -> dict[str, Any]:
    """Remove self-references and coordinate-memory fields before hashing."""
    # Math: H(A without digest/store/verification) gives the aperture coordinate
    # a stable identity over finite evidence and declared proof obligations.
    return {
        str(key): value
        for key, value in aperture.items()
        if str(key) not in {"world_model_digest", "aperture_store", "index_verification"}
    }


def _modality(
    *,
    workspace_root: Path,
    modality_id: str,
    kind: str,
    status: str,
    source_paths: list[str],
    observation_space: str,
    latent_space: str,
    transition_role: str,
    proof_predicates: list[str],
    upgrade_path: list[str],
    limitation: str,
) -> dict[str, Any]:
    """Build one typed modality scaffold."""
    # Math: modality m=(O,Z,E,P) maps raw observations O into latent evidence Z
    # through encoder E and admits it only when predicate set P verifies.
    sources = _source_report(workspace_root, source_paths)
    modality: dict[str, Any] = {
        "schema": MODALITY_SCHEMA,
        "id": str(modality_id),
        "kind": str(kind),
        "status": str(status),
        "source_paths": list(source_paths),
        "source_present": bool(sources["present"]),
        "sources": sources,
        "observation_space": str(observation_space),
        "latent_space": str(latent_space),
        "transition_role": str(transition_role),
        "proof_predicates": list(proof_predicates),
        "upgrade_path": list(upgrade_path),
        "limitation": str(limitation),
        "math": "m=(O,Z,E,P), z=E(o), accept z iff all predicates in P verify",
    }
    modality["modality_digest"] = digest_payload(_modality_without_digest(modality), size=24)
    return jsonable(modality)


def _gate(
    *,
    gate_id: str,
    implemented: bool,
    predicate: str,
    formula: str,
    accepts: str,
    blocks: str,
    next_proof: str,
) -> dict[str, Any]:
    """Build one external-action gate."""
    # Math: a gate is a Boolean predicate G_i:evidence->true/false; action is
    # permitted only by conjunction over the required gates.
    gate: dict[str, Any] = {
        "schema": ACTION_GATE_SCHEMA,
        "id": str(gate_id),
        "implemented": bool(implemented),
        "predicate": str(predicate),
        "formula": str(formula),
        "accepts": str(accepts),
        "blocks": str(blocks),
        "next_proof": str(next_proof),
        "math": "permit(action)=AND_i G_i(evidence), with failed G_i preserved as proof debt",
    }
    gate["gate_digest"] = digest_payload(_gate_without_digest(gate), size=20)
    return jsonable(gate)


def _modality_set(workspace_root: Path) -> list[dict[str, Any]]:
    """Return the initial modality/world-surface atlas."""
    # Math: modalities form an observation cover {m_i}; shared world belief is
    # a product/mixture over their latent coordinates, not a single raw channel.
    return [
        _modality(
            workspace_root=workspace_root,
            modality_id="byte_dynamics",
            kind="byte_state_transition",
            status="linked_coordinate_seed",
            source_paths=[
                "Byte Channel/reservoir_byte_interpreter.py",
                "RAI/rai/byte_channel_bridge.py",
                "RAI/rai/gf2_state_coordinate.py",
            ],
            observation_space="finite byte traces b_0..b_t",
            latent_space="GF(2)^n state coordinates and transition matrices",
            transition_role="closed substrate dynamics and exact replay",
            proof_predicates=[
                "s_(t+d)=A^d*s_t matches physical stepping",
                "coordinate digest binds state and transition law",
            ],
            upgrade_path=[
                "wrap Byte Channel coordinates as world-model observation adapters",
                "track when external observations collapse to closed byte dynamics",
            ],
            limitation="Excellent for closed byte systems; does not by itself identify external entities or semantics.",
        ),
        _modality(
            workspace_root=workspace_root,
            modality_id="geometric_law_atlas",
            kind="structural_geometry",
            status="linked_atlas_seed",
            source_paths=[
                "General Bit Predict/general_bit_predict.py",
                "General Bit Predict/living_atlas.py",
                "General Bit Predict/io_boundary.py",
                "Byte Channel/living_atlas_projection.py",
            ],
            observation_space="execution traces and orbit keys",
            latent_space="S3 coordinates, recurrence laws, holonomy/curvature metadata",
            transition_role="recognize structural law equivalence across traces and ISAs",
            proof_predicates=[
                "recurrence or holonomic correction predicts held-out trace",
                "S3 geodesic match stays below declared threshold",
            ],
            upgrade_path=[
                "index world-model process laws by geometric signature",
                "use atlas distance as a prior for adapter reuse",
            ],
            limitation="Geometry can suggest structural similarity, but external truth still needs observation receipts.",
        ),
        _modality(
            workspace_root=workspace_root,
            modality_id="external_text_logic",
            kind="language_logic",
            status="grounding_seed",
            source_paths=[
                "RAI/rai/external_grounding.py",
                "RAI/rai/distill_external.py",
                "RAI/rai/cp7_translation.py",
            ],
            observation_space="receipted external text/byte spans",
            latent_space="claims, schemas, code spans, and translation rows",
            transition_role="convert described systems into typed substrate laws",
            proof_predicates=[
                "SHA256(body) and length match receipt",
                "semantic claims remain separate from byte integrity until verified",
            ],
            upgrade_path=[
                "extract typed claims with source/freshness metadata",
                "compare claims against later observations and action receipts",
            ],
            limitation="Text can describe the world; it is not the world without grounding and freshness predicates.",
        ),
        _modality(
            workspace_root=workspace_root,
            modality_id="perception_shape_stream",
            kind="multimodal_perception",
            status="future_scaffold",
            source_paths=[
                "A_Infra/VL_Perception/VL_Perception_V0_1_0.py",
                "A_Infra/VL_Perception/VL_Perception_V0_1_0.manifest.json",
            ],
            observation_space="image/audio/video/sensor-derived shape events",
            latent_space="objects, relations, geometry splats, attention routes",
            transition_role="lift sensor bytes into world-state hypotheses",
            proof_predicates=[
                "raw modality bytes are content-addressed",
                "detected entities retain source observation digests",
            ],
            upgrade_path=[
                "admit perception outputs as typed observations",
                "bind entity claims to source bytes and uncertainty",
            ],
            limitation="Linked as a future perception surface; RAI has not yet verified multimodal semantic extraction.",
        ),
        _modality(
            workspace_root=workspace_root,
            modality_id="task_action_runtime",
            kind="action_receipt",
            status="linked_action_seed",
            source_paths=[
                "A_Infra/task_translation_layer.py",
                "A_Infra/byte_task_runtime.py",
                "A_Infra/agent_machine_api.py",
            ],
            observation_space="host/web/browser/kernel/agent task envelopes and responses",
            latent_space="action affordances, routes, receipts, and execution predicates",
            transition_role="turn planned actions into receipt-backed external effects",
            proof_predicates=[
                "translated envelope route digest is stable",
                "execution response digest and receipt are stored before model update",
            ],
            upgrade_path=[
                "route only permissioned actions through action gates",
                "use receipts to compare predicted and observed effects",
            ],
            limitation="Action surfaces exist, but world navigation requires explicit permission and causality gates.",
        ),
        _modality(
            workspace_root=workspace_root,
            modality_id="world_program_roadmap",
            kind="world_program",
            status="linked_roadmap_seed",
            source_paths=["A_Infra/vl_world_change_lab.py", "A_Infra/VIRTUAL_LAYER_GOAL_VECTOR.md"],
            observation_space="ranked impact programs and bridge laws",
            latent_space="goals, domains, non-claims, first steps, and value/risk vectors",
            transition_role="prioritize world-model applications without suppressing non-claims",
            proof_predicates=[
                "program rankings remain tied to local receipt-backed evidence",
                "non-claims are preserved beside value estimates",
            ],
            upgrade_path=[
                "convert impact programs into action-gated world-model tasks",
                "feed failure evidence back into program ranking",
            ],
            limitation="A roadmap is not external deployment proof; every program still needs observation and action receipts.",
        ),
    ]


def _action_gates() -> list[dict[str, Any]]:
    """Return the external-world gate set."""
    # Math: action safety is a conjunction of predicates. Missing gates increase
    # proof debt rather than silently permitting world action.
    return [
        _gate(
            gate_id="observation_integrity",
            implemented=True,
            predicate="H(body)=receipt.sha256 and |body|=receipt.byte_len",
            formula="G_integrity(o)=1 iff digest and length match",
            accepts="persisted bytes whose receipt equals the observed body",
            blocks="missing body, schema mismatch, digest mismatch, byte-length mismatch",
            next_proof="extend from bytes to modality-specific canonical encodings",
        ),
        _gate(
            gate_id="semantic_parse",
            implemented=False,
            predicate="claim graph C is derived from observation bytes by declared parser",
            formula="G_semantic(o,C)=1 iff parser(o)=C and C carries source digest",
            accepts="typed claims/entities/relations with provenance",
            blocks="unattributed interpretation or parser-free semantic assertion",
            next_proof="build text/code/perception claim extraction receipts",
        ),
        _gate(
            gate_id="freshness",
            implemented=False,
            predicate="now - observed_at <= ttl(source,claim)",
            formula="G_fresh(o,t)=1 iff age(o,t)<=TTL_o",
            accepts="observations still valid under declared TTL",
            blocks="stale observations used as current world state",
            next_proof="record source timestamp, fetch timestamp, and TTL policy",
        ),
        _gate(
            gate_id="authority",
            implemented=False,
            predicate="source is authorized for the claim type",
            formula="G_authority(source,claim)=1 iff source in Authority(claim.kind)",
            accepts="claims whose source class is allowed for that domain",
            blocks="byte-valid but untrusted source claims",
            next_proof="define authority classes and contradiction handling",
        ),
        _gate(
            gate_id="causality",
            implemented=False,
            predicate="intervention model predicts action effect with bounded error",
            formula="G_causal(a)=1 iff E[d(T(x,a), observed)] <= epsilon",
            accepts="actions with tested intervention predictions",
            blocks="correlation-only plans treated as causal control",
            next_proof="compare planned action effects to receipts over repeated trials",
        ),
        _gate(
            gate_id="permission",
            implemented=False,
            predicate="action is within explicit user/system consent boundary",
            formula="G_permission(a)=1 iff a in AllowedActions(context)",
            accepts="operations permitted by current instruction and environment policy",
            blocks="unapproved external effects, spending, messaging, or mutation",
            next_proof="add action class allowlists and cost/risk envelopes",
        ),
        _gate(
            gate_id="action_receipt",
            implemented=False,
            predicate="external action returns receipt binding input, output, and effect",
            formula="G_receipt(a,r)=1 iff H(input,output,effect,proof)=r.digest",
            accepts="effects with replayable receipts",
            blocks="hidden side effects or unobserved action completion",
            next_proof="standardize action receipt schemas across A_Infra and RAI",
        ),
        _gate(
            gate_id="repair_update",
            implemented=True,
            predicate="failed prediction is retained and changes belief/model state",
            formula="G_repair(error)=1 iff failure is stored and repair frontier is generated",
            accepts="explicit failed predicates that update proof debt",
            blocks="silent overwrite of contradiction evidence",
            next_proof="make repair deltas first-class world-model coordinates",
        ),
    ]


def _belief_summary(
    *,
    external: Mapping[str, Any],
    virtual_substrate: Mapping[str, Any],
    modalities: list[Mapping[str, Any]],
    gates: list[Mapping[str, Any]],
) -> dict[str, Any]:
    """Return the current world-belief scaffold summary."""
    # Math: hidden state X is represented by a belief b_t over possible states;
    # without grounded observations b_t remains a scaffold, not a claimed world.
    observation_count = int(external.get("observation_count", 0))
    failed_count = int(external.get("failed_observation_count", 0))
    grounded = bool(external.get("grounded"))
    implemented_gate_count = sum(1 for gate in gates if bool(gate.get("implemented")))
    source_anchor_count = sum(1 for modality in modalities if bool(modality.get("source_present")))
    scaffolded_claim_count = len(modalities) + len(gates)
    verified_predicate_count = implemented_gate_count + source_anchor_count
    if bool(external.get("passed")):
        verified_predicate_count += 1
    if bool(virtual_substrate.get("passed")):
        verified_predicate_count += 1
    proof_debt = max(0, scaffolded_claim_count - verified_predicate_count)
    return {
        "hidden_state": "X_world is latent; RAI observes bytes o_t and maintains belief b_t over possible states.",
        "belief_update_formula": "b_(t+1)(x') = eta * O(o_(t+1)|x') * sum_x T(x'|x,a_t) b_t(x)",
        "transition_model": "T(x'|x,a) remains scaffolded until action receipts compare prediction to effect.",
        "observation_model": "O(o|x) begins as byte-integrity grounding and must be extended by modality parsers.",
        "action_model": "A contains only permissioned, receipt-backed actions; unpermissioned actions remain blocked.",
        "world_contact_status": "grounded" if grounded else ("contradicted" if failed_count else "aperture_empty"),
        "external_observation_count": observation_count,
        "failed_observation_count": failed_count,
        "modality_count": len(modalities),
        "action_gate_count": len(gates),
        "implemented_gate_count": implemented_gate_count,
        "source_anchor_count": source_anchor_count,
        "scaffolded_claim_count": scaffolded_claim_count,
        "verified_predicate_count": verified_predicate_count,
        "proof_debt": proof_debt,
        "math": "world navigation is a POMDP-like belief update plus receipt-gated actions, not direct access to X_world",
    }


def build_world_model_aperture(
    state_root: Path,
    *,
    suite: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Build the world-model aperture coordinate."""
    # Math: A_world=(O,M,G,B,P) where O are observations, M modality maps, G
    # action gates, B belief state scaffold, and P proof/debt predicates.
    root = Path(state_root).resolve()
    workspace = _workspace_root()
    active_suite = dict(suite) if suite is not None else (_read_json(root / "latest_checkpoint_suite.json") or {})
    external = active_suite.get("cp6j_external_observation_grounding")
    virtual_substrate = active_suite.get("cp6l_virtual_substrate_scaffold")
    external = (
        external
        if isinstance(external, Mapping)
        else (_read_json(root / "external_grounding" / "observations.json") or {})
    )
    virtual_substrate = (
        virtual_substrate
        if isinstance(virtual_substrate, Mapping)
        else (_read_json(root / "virtual_substrates" / "scaffold.json") or {})
    )
    modalities = _modality_set(workspace)
    gates = _action_gates()
    belief = _belief_summary(external=external, virtual_substrate=virtual_substrate, modalities=modalities, gates=gates)
    aperture: dict[str, Any] = {
        "schema": SCHEMA,
        "state_root": str(root),
        "workspace_root": str(workspace),
        "definition": {
            "name": "world model aperture",
            "purpose": "bridge typed byte observations into belief-state world modeling without claiming complete world access",
            "core_identity": "world_model_digest = H(aperture without world_model_digest)",
            "dynamics": "b_(t+1)(x') = eta * O(o_(t+1)|x') * sum_x T(x'|x,a_t) b_t(x)",
            "navigation_loop": [
                "observe bytes",
                "verify byte integrity",
                "parse modality claims",
                "update belief state",
                "simulate candidate futures",
                "gate external actions",
                "compare receipts to predictions",
                "repair model or retain failed predicate",
            ],
        },
        "source_digests": {
            "external_observation_digest": external.get("external_observation_digest"),
            "virtual_substrate_scaffold_digest": virtual_substrate.get("scaffold_digest"),
        },
        "modalities": modalities,
        "action_gates": gates,
        "belief_state": belief,
        "proof": {
            "identity": "world_model_digest = H(aperture without world_model_digest)",
            "modality_count": len(modalities),
            "action_gate_count": len(gates),
            "all_modality_sources_present": all(bool(item.get("source_present")) for item in modalities),
            "all_modalities_digest_bound": all(bool(item.get("modality_digest")) for item in modalities),
            "all_gates_digest_bound": all(bool(item.get("gate_digest")) for item in gates),
            "external_observation_consistent": bool(external.get("passed", True)),
            "world_contact_grounded": bool(external.get("grounded", False)),
            "proof_debt": int(belief.get("proof_debt", 0)),
            "implemented_gate_count": int(belief.get("implemented_gate_count", 0)),
        },
        "limitations": [
            "This is a world-model aperture, not a complete world model.",
            "A closed byte coordinate can be exact; external world state is latent and must be represented as belief.",
            "Semantic truth, freshness, source authority, causality, permission, and action receipts remain distinct gates.",
            "Proof debt is expected at this stage and must decrease before external action autonomy expands.",
        ],
    }
    proof = aperture["proof"]
    aperture["passed"] = bool(
        proof["modality_count"] >= 6
        and proof["action_gate_count"] >= 8
        and proof["all_modality_sources_present"]
        and proof["all_modalities_digest_bound"]
        and proof["all_gates_digest_bound"]
        and proof["external_observation_consistent"]
    )
    aperture["world_model_digest"] = digest_payload(_aperture_without_digest(aperture), size=32)
    return jsonable(aperture)


def write_world_model_aperture(
    state_root: Path,
    *,
    suite: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Persist and index the world-model aperture."""
    # Math: write(A_world) stores the current observation/belief/action-gate
    # scaffold as a coordinate so later cycles can reduce proof debt.
    root = Path(state_root).resolve()
    path = _manifest_path(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    aperture = build_world_model_aperture(root, suite=suite)
    aperture["manifest_path"] = str(path)
    aperture["world_model_digest"] = digest_payload(_aperture_without_digest(aperture), size=32)
    path.write_text(json.dumps(jsonable(aperture), indent=2, sort_keys=True), encoding="utf-8")
    store = store_coordinate_artifact(
        root,
        aperture,
        family="world_model_aperture",
        source="rai.world_model_aperture.write_world_model_aperture",
        verified=bool(aperture.get("passed")),
    )
    verification = verify_coordinate_memory_index(root)
    aperture["aperture_store"] = store
    aperture["index_verification"] = verification
    aperture["passed"] = bool(aperture.get("passed") and verification.get("verified"))
    path.write_text(json.dumps(jsonable(aperture), indent=2, sort_keys=True), encoding="utf-8")
    return jsonable(aperture)


__all__ = [
    "ACTION_GATE_SCHEMA",
    "MODALITY_SCHEMA",
    "SCHEMA",
    "build_world_model_aperture",
    "write_world_model_aperture",
]
