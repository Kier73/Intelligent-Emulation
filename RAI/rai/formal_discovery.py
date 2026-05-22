"""RAI CP6n formal discovery gate.

The gate operationalizes the Math Exploration method at v1 rigor: executable
theorem-class receipts.  It consumes existing VL/Byte Channel coordinates,
replays the available mathematical checks, stores receipts in coordinate
memory, and keeps bounded evidence explicitly marked as candidate evidence.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Mapping

from rai.coordinate_memory import store_coordinate_artifact, verify_coordinate_memory_index
from rai.formal_discovery_receipt import (
    build_formal_discovery_receipt,
    build_structural_equivalence_receipt,
    verify_formal_discovery_receipt,
    verify_structural_equivalence_receipt,
)
from rai.gf2_state_coordinate import (
    navigate_gf2_linear_state,
    navigate_gf2_state_coordinate,
    verify_gf2_state_coordinate,
    width_mask,
)
from rai.ground_transform_receipt import digest_payload, jsonable


SCHEMA = "rai.checkpoint.cp6n_formal_discovery.v1"
THEOREM_INDEX_SCHEMA = "intelligent_emulation.theorem_class_index.v1"


def _workspace_root() -> Path:
    """Return the Intelligent Emulation workspace root."""
    # Math: RAI/rai/formal_discovery.py is two path edges below the shared
    # workspace coordinate, so parents[2] is the common origin W.
    return Path(__file__).resolve().parents[2]


def default_theorem_index_path() -> Path:
    """Return the canonical Math Exploration theorem-class index path."""
    # Math: the default index is a named coordinate W/Math Exploration/...;
    # callers may override it with another finite theorem-class relation.
    return _workspace_root() / "Math Exploration" / "formal_discovery_theorem_classes.json"


def _read_json(path: Path) -> dict[str, Any] | None:
    """Read a JSON object if it exists and parses."""
    # Math: bytes->JSON is a partial map; invalid theorem indices remain absent
    # evidence instead of being promoted to a class library.
    if not Path(path).is_file():
        return None
    try:
        value = json.loads(Path(path).read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None
    return value if isinstance(value, dict) else None


def _gate_without_digest(gate: Mapping[str, Any]) -> dict[str, Any]:
    """Remove self-references and coordinate-memory fields before hashing."""
    # Math: formal_discovery_digest=H(G without digest/store/verification)
    # content-addresses the finite receipt set and its proof predicates.
    return {
        str(key): value
        for key, value in gate.items()
        if str(key) not in {"formal_discovery_digest", "gate_store", "index_verification"}
    }


def _load_theorem_classes(path: Path | None) -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:
    """Load theorem classes by id from the Math Exploration index."""
    # Math: theorem class routing is a finite partial function id -> class row.
    active_path = Path(path or default_theorem_index_path()).resolve()
    index = _read_json(active_path) or {}
    rows = index.get("theorem_classes") if isinstance(index.get("theorem_classes"), list) else []
    by_id: dict[str, dict[str, Any]] = {}
    for row in rows:
        if isinstance(row, Mapping) and row.get("id"):
            by_id[str(row["id"])] = dict(row)
    return by_id, {
        "path": str(active_path),
        "schema": index.get("schema", ""),
        "digest": digest_payload(index, size=24) if index else "",
        "class_count": len(by_id),
    }


def _class_row(classes: Mapping[str, Mapping[str, Any]], class_id: str) -> dict[str, Any]:
    """Return a theorem-class row or a failed placeholder."""
    # Math: missing class rows set no_theorem_class in the downstream receipt.
    if class_id in classes:
        return dict(classes[class_id])
    return {"id": class_id, "status": "missing", "law": "", "invariants": [], "local_resource_paths": []}


def _receipt_summary(receipt: Mapping[str, Any], verification: Mapping[str, Any]) -> dict[str, Any]:
    """Return a compact receipt row for the CP6n gate."""
    # Math: projection pi(R,V) preserves the receipt digest and proof booleans
    # while keeping the gate summary finite.
    return {
        "claim_id": receipt.get("claim_id", ""),
        "theorem_class_id": receipt.get("theorem_class_id", ""),
        "proof_status": receipt.get("proof_status", ""),
        "receipt_digest": receipt.get("receipt_digest", ""),
        "receipt_verified": bool(verification.get("verified")),
        "theorem_proven": bool(verification.get("theorem_proven")),
    }


def _load_gf2_coordinate_from_suite(suite: Mapping[str, Any]) -> dict[str, Any] | None:
    """Load the CP6 GF(2) coordinate artifact when available."""
    # Math: the coordinate artifact contains (s_g,A,g); loading it gives CP6n
    # enough finite data to replay A^(t-g)s_g=A^t*s0.
    cp6 = suite.get("cp6_byte_channel_coordinate_memory")
    cp6 = cp6 if isinstance(cp6, Mapping) else {}
    path = cp6.get("coordinate_path")
    if not path:
        return None
    return _read_json(Path(str(path)))


def _affine_discovery_receipts(
    *,
    suite: Mapping[str, Any],
    classes: Mapping[str, Mapping[str, Any]],
) -> list[dict[str, Any]]:
    """Build receipts for CP3 post-ground affine operations."""
    # Math: each CP3 operation proves f^(t-g)(f^g(x0))=f^t(x0) for an affine
    # self-map over a finite ring, so every proven operation becomes a receipt.
    cp3 = suite.get("cp3_post_ground_navigation")
    cp3 = cp3 if isinstance(cp3, Mapping) else {}
    vl = cp3.get("vl_ground_operations") if isinstance(cp3.get("vl_ground_operations"), Mapping) else {}
    post_ground = vl.get("post_ground") if isinstance(vl.get("post_ground"), Mapping) else {}
    receipts: list[dict[str, Any]] = []
    theorem_class = _class_row(classes, "TC_affine_mod")
    if not post_ground:
        receipts.append(
            build_formal_discovery_receipt(
                claim_id="cp3.affine_post_ground.unavailable",
                informal_statement="No CP3 post-ground affine operation was available for executable proof.",
                formal_statement="f^(t-g)(f^g(x0)) = f^t(x0)",
                theorem_class=theorem_class,
                verifier={"id": "rai.vl_ground_operations", "verified": False},
                proof={"checker": "A_Infra/post_ground_compute.navigate_post_ground", "proven": False},
                proof_status="failed",
                failure_vector={"proof_checker_rejects": True},
                limitations=["CP3 did not expose a replayable post-ground operation set."],
            )
        )
        return receipts
    for name, summary in sorted(post_ground.items()):
        if not isinstance(summary, Mapping):
            continue
        proven = bool(summary.get("proven"))
        theorem = str(summary.get("theorem") or "f^(t-g)(f^g(x0)) = f^t(x0)")
        receipts.append(
            build_formal_discovery_receipt(
                claim_id=f"cp3.{name}.post_ground_navigation",
                informal_statement=f"CP3 {name} post-ground navigation reuses a confirmed ground instead of enumerating the target timestamp.",
                formal_statement=theorem,
                theorem_class=theorem_class,
                source={
                    "kind": "cp3_post_ground_navigation",
                    "operation": str(name),
                    "source_digest": digest_payload(summary, size=24),
                    "full_summary_path": summary.get("full_summary_path", ""),
                },
                coordinate={
                    "operation": summary.get("operation", name),
                    "navigation_steps": summary.get("navigation_steps"),
                    "hardware_steps_replaced": summary.get("hardware_steps_replaced"),
                    "collapse_ratio": summary.get("post_ground_collapse_ratio"),
                },
                verifier={
                    "id": "rai.vl_ground_operations",
                    "checker": "A_Infra/post_ground_compute.navigate_post_ground",
                    "verified": proven,
                    "checker_output_digest": digest_payload(summary, size=24),
                },
                proof={
                    "checker": "A_Infra/post_ground_compute.navigate_post_ground",
                    "artifact_digest": digest_payload(summary, size=24),
                    "proven": proven,
                },
                proof_status="proven" if proven else "failed",
                failure_vector={"proof_checker_rejects": not proven},
            )
        )
    return receipts


def _gf2_lfsr_receipt(
    *,
    suite: Mapping[str, Any],
    classes: Mapping[str, Mapping[str, Any]],
) -> dict[str, Any]:
    """Build the Byte Channel GF(2) theorem-class receipt."""
    # Math: CP6 supplies s_g=A^g*s0; CP6n replays navigation to t and accepts
    # only when A^(t-g)s_g=A^t*s0 and the Byte Channel bridge target matched.
    theorem_class = _class_row(classes, "TC_byte_gf2_lfsr")
    cp6 = suite.get("cp6_byte_channel_coordinate_memory")
    cp6 = cp6 if isinstance(cp6, Mapping) else {}
    coordinate = _load_gf2_coordinate_from_suite(suite)
    if coordinate is None:
        return build_formal_discovery_receipt(
            claim_id="cp6.byte_channel_gf2_lfsr.missing_coordinate",
            informal_statement="CP6 did not expose a GF(2) Byte Channel coordinate.",
            formal_statement="A^(t-g)*A^g*s0 = A^t*s0",
            theorem_class=theorem_class,
            verifier={"id": "rai.gf2_state_coordinate", "verified": False},
            proof={"checker": "rai.gf2_state_coordinate.navigate_gf2_state_coordinate", "proven": False},
            proof_status="failed",
            failure_vector={"proof_checker_rejects": True},
        )
    verification = verify_gf2_state_coordinate(coordinate)
    navigation: dict[str, Any]
    try:
        navigation = navigate_gf2_state_coordinate(
            coordinate,
            target_timestamp=int(cp6.get("target_timestamp", int(coordinate.get("timestamp", 0)) + 1)),
        )
    except (TypeError, ValueError) as exc:
        navigation = {"schema": "rai.gf2_state_coordinate.navigation.error.v1", "reason": repr(exc), "proof": {"proven": False}}
    proven = bool(
        verification.get("verified")
        and (navigation.get("proof") or {}).get("proven")
        and cp6.get("target_match", True)
    )
    return build_formal_discovery_receipt(
        claim_id="cp6.byte_channel_gf2_lfsr.coordinate_navigation",
        informal_statement="A Byte Channel Galois LFSR coordinate can navigate from ground timestamp g to target t over GF(2)^n.",
        formal_statement="A^(t-g)*s_g = A^t*s0 where s_g=A^g*s0",
        theorem_class=theorem_class,
        source={
            "kind": "cp6_byte_channel_coordinate_memory",
            "coordinate_path": cp6.get("coordinate_path", ""),
            "source_digest": cp6.get("coordinate_digest", ""),
        },
        coordinate={
            "coordinate_digest": coordinate.get("coordinate_digest", ""),
            "width": (coordinate.get("operation") or {}).get("width") if isinstance(coordinate.get("operation"), Mapping) else None,
            "ground_timestamp": coordinate.get("timestamp"),
            "target_timestamp": cp6.get("target_timestamp"),
            "navigation_digest": navigation.get("navigation_digest", ""),
        },
        verifier={
            "id": "rai.gf2_state_coordinate",
            "checker": "verify_gf2_state_coordinate + navigate_gf2_state_coordinate",
            "verified": proven,
            "coordinate_verification": verification,
            "navigation_proof": navigation.get("proof", {}),
        },
        proof={
            "checker": "rai.gf2_state_coordinate.navigate_gf2_state_coordinate",
            "artifact_digest": digest_payload({"verification": verification, "navigation": navigation}, size=24),
            "proven": proven,
        },
        proof_status="proven" if proven else "failed",
        failure_vector={"proof_checker_rejects": not proven},
    )


def _build_antipodal_equivalence(coordinate: Mapping[str, Any], *, samples: int = 8, max_delta: int = 8) -> dict[str, Any]:
    """Build a structural equivalence receipt for GF(2) antipodal conjugacy."""
    # Math: for C(s)=s XOR (2^w-1), the transported law is T'=C*T*C^-1.
    # Replaying C(T^d(s))=T'(C(s)) proves equivalence for the sampled schedule.
    verification = verify_gf2_state_coordinate(coordinate)
    operation = coordinate.get("operation") if isinstance(coordinate.get("operation"), Mapping) else {}
    n = int(operation.get("width", 0))
    rows = tuple(int(row) for row in operation.get("transition_rows", ()))
    mask = width_mask(n) if n > 0 else 0
    g = int(coordinate.get("timestamp", 0))
    witness_rows = []
    all_commute = bool(verification.get("verified") and n > 0 and len(rows) == n)
    for i in range(max(1, int(samples))):
        t = g + i
        delta = 1 + (i % max(1, int(max_delta)))
        try:
            source = navigate_gf2_state_coordinate(coordinate, target_timestamp=t)
            target = navigate_gf2_state_coordinate(coordinate, target_timestamp=t + delta)
            source_state = int(source["result_state_int"])
            target_state = int(target["result_state_int"])
            phi_source = source_state ^ mask
            phi_target = target_state ^ mask
            pulled_back = phi_source ^ mask
            transported = navigate_gf2_linear_state(state=pulled_back, rows=rows, delta=delta, width=n) ^ mask
            ok = transported == phi_target
        except (TypeError, ValueError, KeyError) as exc:
            source_state = 0
            target_state = 0
            phi_source = 0
            phi_target = 0
            transported = 0
            ok = False
            witness_rows.append({"timestamp": t, "delta": delta, "ok": False, "reason": repr(exc)})
            all_commute = False
            continue
        witness_rows.append(
            {
                "timestamp": t,
                "delta": delta,
                "source_state": source_state,
                "target_state": target_state,
                "phi_source": phi_source,
                "phi_target": phi_target,
                "transported_state": transported,
                "commutes": ok,
            }
        )
        all_commute = bool(all_commute and ok)
    witness = {
        "map": "C(s)=s XOR (2^w-1)",
        "map_type": "gf2_antipodal_affine_conjugacy",
        "width": n,
        "mask": mask,
        "involution": True,
        "source_law": "T(s)=A*s",
        "target_law": "T'=C*T*C^-1",
        "sample_rows": witness_rows,
    }
    replay = {
        "commuting_diagram": bool(all_commute),
        "invariants_preserved": bool(verification.get("verified") and n > 0),
        "target_checker_accepts": bool(all_commute),
        "sample_count": len(witness_rows),
        "identity": "C(T^d(s)) = (C*T^d*C^-1)(C(s))",
    }
    return build_structural_equivalence_receipt(
        source_digest=str(coordinate.get("coordinate_digest", "")),
        target_digest=digest_payload({"coordinate": coordinate.get("coordinate_digest", ""), "map": "antipodal"}, size=24),
        map_type="gf2_antipodal_affine_conjugacy",
        witness=witness,
        replay=replay,
        distance={"d_total": 0.0 if all_commute else 1.0, "metric": "commuting_diagram_replay"},
        limitations=["This proves the transported conjugate law, not that the raw LFSR law commutes with bitwise complement."],
    )


def _antipodal_formal_receipt(
    *,
    suite: Mapping[str, Any],
    classes: Mapping[str, Mapping[str, Any]],
) -> tuple[dict[str, Any], dict[str, Any] | None]:
    """Build the formal receipt for GF(2) antipodal conjugacy."""
    # Math: the formal claim is accepted only when the structural receipt proves
    # the commuting diagram and CP6b certified the generated antipodal rows.
    theorem_class = _class_row(classes, "TC_gf2_antipodal_conjugate")
    cp6b = suite.get("cp6b_vl_coordinate_curriculum")
    cp6b = cp6b if isinstance(cp6b, Mapping) else {}
    coordinate = _load_gf2_coordinate_from_suite(suite)
    if coordinate is None:
        receipt = build_formal_discovery_receipt(
            claim_id="cp6b.gf2_antipodal_conjugate.missing_coordinate",
            informal_statement="CP6b requested antipodal conjugacy, but no GF(2) coordinate was available.",
            formal_statement="C(T(s)) = (C*T*C^-1)(C(s))",
            theorem_class=theorem_class,
            verifier={"id": "rai.formal_discovery.antipodal_conjugacy", "verified": False},
            proof={"checker": "rai.formal_discovery._build_antipodal_equivalence", "proven": False},
            proof_status="failed",
            failure_vector={"equivalence_no_witness": True},
        )
        return receipt, None
    equivalence = _build_antipodal_equivalence(
        coordinate,
        samples=min(8, max(1, int(cp6b.get("samples", 8)))),
        max_delta=max(1, int(cp6b.get("max_delta", 8))),
    )
    eq_verification = verify_structural_equivalence_receipt(equivalence)
    proven = bool(cp6b.get("passed") and eq_verification.get("equivalence_proven"))
    receipt = build_formal_discovery_receipt(
        claim_id="cp6b.gf2_antipodal_conjugate.curriculum_transport",
        informal_statement="The GF(2) curriculum antipodal rows are transported by C(s)=s XOR mask as C*T*C^-1.",
        formal_statement="C(T^d(s)) = (C*T^d*C^-1)(C(s))",
        theorem_class=theorem_class,
        source={
            "kind": "cp6b_vl_coordinate_curriculum",
            "curriculum_digest": cp6b.get("curriculum_digest", ""),
            "row_count": cp6b.get("row_count", 0),
        },
        coordinate={
            "coordinate_digest": coordinate.get("coordinate_digest", ""),
            "curriculum_digest": cp6b.get("curriculum_digest", ""),
            "equivalence_digest": equivalence.get("equivalence_digest", ""),
        },
        equivalence={
            "status": equivalence.get("status", ""),
            "map_type": equivalence.get("map_type", ""),
            "witness_digest": equivalence.get("witness_digest", ""),
            "equivalence_digest": equivalence.get("equivalence_digest", ""),
            "replay": equivalence.get("replay", {}),
        },
        verifier={
            "id": "rai.formal_discovery.antipodal_conjugacy",
            "checker": "_build_antipodal_equivalence + CP6b certification",
            "verified": proven,
            "equivalence_verification": eq_verification,
            "curriculum_passed": bool(cp6b.get("passed")),
        },
        proof={
            "checker": "rai.formal_discovery._build_antipodal_equivalence",
            "artifact_digest": equivalence.get("equivalence_digest", ""),
            "proven": proven,
        },
        proof_status="proven" if proven else "failed",
        failure_vector={"equivalence_no_witness": not proven},
    )
    return receipt, equivalence


def _arx_candidate_receipt(
    *,
    suite: Mapping[str, Any],
    classes: Mapping[str, Mapping[str, Any]],
) -> dict[str, Any]:
    """Build a bounded candidate receipt for ARX chunk-map evidence."""
    # Math: bounded chunk maps prove local B_(a,b) forward/inverse equality, but
    # do not prove a general unbounded ARX theorem; the receipt remains candidate.
    theorem_class = _class_row(classes, "TC_arx_bounded_chunk_map")
    cp6g = suite.get("cp6g_chaotic_cpu_arx_chunk_map")
    cp6g = cp6g if isinstance(cp6g, Mapping) else {}
    verification = cp6g.get("verification") if isinstance(cp6g.get("verification"), Mapping) else {}
    bounded_ok = bool(cp6g.get("passed") and verification.get("verified", True))
    return build_formal_discovery_receipt(
        claim_id="cp6g.arx_bounded_chunk_map.candidate",
        informal_statement="ARX chunk maps provide bounded forward/inverse local-ground evidence, not a general theorem yet.",
        formal_statement="For stored chunks B_(a,b), B_(b,a)*B_(a,b)=I on the explicit schedule domain.",
        theorem_class=theorem_class,
        source={
            "kind": "cp6g_chaotic_cpu_arx_chunk_map",
            "chunk_map_digest": cp6g.get("chunk_map_digest", ""),
            "source_digest": digest_payload(cp6g, size=24) if cp6g else "",
        },
        coordinate={
            "chunk_map_digest": cp6g.get("chunk_map_digest", ""),
            "chunk_size": cp6g.get("chunk_size"),
            "max_local_step_count": cp6g.get("max_local_step_count"),
            "bounded_domain": True,
        },
        verifier={
            "id": "rai.chaotic_arx_chunk_map",
            "checker": "write_chaotic_cpu_arx_chunk_map",
            "verified": bounded_ok,
            "bounded_only": True,
        },
        proof={
            "checker": "rai.chaotic_arx_chunk_map.write_chaotic_cpu_arx_chunk_map",
            "artifact_digest": cp6g.get("chunk_map_digest", ""),
            "proven": False,
            "bounded_evidence_verified": bounded_ok,
        },
        proof_status="candidate",
        limitations=["Bounded ARX evidence is retained as candidate structure until a general schedule theorem is proven."],
    )


def run_formal_discovery_gate(
    state_root: Path,
    *,
    suite: Mapping[str, Any] | None = None,
    theorem_index_path: Path | None = None,
) -> dict[str, Any]:
    """Run CP6n formal discovery over existing executable theorem classes."""
    # Math: CP6n maps current verified coordinates S to a finite receipt set R;
    # passed iff required theorem classes have proven receipts and every receipt
    # digest replays through coordinate memory.
    root = Path(state_root).resolve()
    active_suite = dict(suite) if suite is not None else (_read_json(root / "latest_checkpoint_suite.json") or {})
    classes, index_info = _load_theorem_classes(theorem_index_path)
    receipts: list[dict[str, Any]] = []
    equivalences: list[dict[str, Any]] = []

    receipts.extend(_affine_discovery_receipts(suite=active_suite, classes=classes))
    receipts.append(_gf2_lfsr_receipt(suite=active_suite, classes=classes))
    antipodal_receipt, equivalence = _antipodal_formal_receipt(suite=active_suite, classes=classes)
    receipts.append(antipodal_receipt)
    if equivalence is not None:
        equivalences.append(equivalence)
    receipts.append(_arx_candidate_receipt(suite=active_suite, classes=classes))

    receipt_rows = []
    stores = []
    proven_by_class: dict[str, int] = {}
    failed_claims = 0
    candidate_claims = 0
    all_receipts_verified = True
    for receipt in receipts:
        verification = verify_formal_discovery_receipt(receipt)
        all_receipts_verified = bool(all_receipts_verified and verification.get("verified"))
        if verification.get("theorem_proven"):
            cid = str(receipt.get("theorem_class_id", ""))
            proven_by_class[cid] = proven_by_class.get(cid, 0) + 1
        if str(receipt.get("proof_status", "")) == "failed":
            failed_claims += 1
        if str(receipt.get("proof_status", "")) == "candidate":
            candidate_claims += 1
        stores.append(
            store_coordinate_artifact(
                root,
                receipt,
                family="formal_discovery",
                source="rai.formal_discovery.run_formal_discovery_gate",
                verified=bool(verification.get("verified")),
            )
        )
        receipt_rows.append(_receipt_summary(receipt, verification))

    equivalence_rows = []
    for eq in equivalences:
        eq_verification = verify_structural_equivalence_receipt(eq)
        all_receipts_verified = bool(all_receipts_verified and eq_verification.get("verified"))
        stores.append(
            store_coordinate_artifact(
                root,
                eq,
                family="structural_equivalence",
                source="rai.formal_discovery.run_formal_discovery_gate",
                verified=bool(eq_verification.get("verified")),
            )
        )
        equivalence_rows.append(
            {
                "map_type": eq.get("map_type", ""),
                "status": eq.get("status", ""),
                "equivalence_digest": eq.get("equivalence_digest", ""),
                "equivalence_verified": bool(eq_verification.get("verified")),
                "equivalence_proven": bool(eq_verification.get("equivalence_proven")),
            }
        )

    required = ("TC_affine_mod", "TC_byte_gf2_lfsr", "TC_gf2_antipodal_conjugate")
    required_proven = all(proven_by_class.get(item, 0) > 0 for item in required)
    gate: dict[str, Any] = {
        "schema": SCHEMA,
        "state_root": str(root),
        "theorem_index": index_info,
        "receipt_count": len(receipts),
        "equivalence_count": len(equivalences),
        "receipts": receipt_rows,
        "equivalences": equivalence_rows,
        "coordinate_stores": stores,
        "proof": {
            "identity": "formal_discovery_digest = H(gate without formal_discovery_digest)",
            "required_theorem_classes": list(required),
            "proven_by_class": proven_by_class,
            "required_claims_proven": bool(required_proven),
            "all_receipts_verified": bool(all_receipts_verified),
            "candidate_claim_count": candidate_claims,
            "failed_claim_count": failed_claims,
            "arx_remains_bounded_candidate": True,
        },
        "limitations": [
            "V1 proof success means executable receipts, not proof-assistant certification.",
            "ARX chunk-map evidence is retained as candidate evidence until a general theorem is proven.",
            "Structural similarity is not equivalence unless a replayed witness makes the diagram commute.",
        ],
    }
    gate["passed"] = bool(required_proven and all_receipts_verified)
    gate["status"] = "passed" if gate["passed"] else "failed"
    gate["formal_discovery_digest"] = digest_payload(_gate_without_digest(gate), size=32)
    out_dir = root / "formal_discovery"
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / "formal_discovery_gate.json"
    gate["manifest_path"] = str(path)
    gate["formal_discovery_digest"] = digest_payload(_gate_without_digest(gate), size=32)
    path.write_text(json.dumps(jsonable(gate), indent=2, sort_keys=True), encoding="utf-8")
    store = store_coordinate_artifact(
        root,
        gate,
        family="formal_discovery",
        source="rai.formal_discovery.run_formal_discovery_gate",
        verified=bool(required_proven and all_receipts_verified),
    )
    index_verification = verify_coordinate_memory_index(root)
    gate["gate_store"] = store
    gate["index_verification"] = index_verification
    gate["passed"] = bool(required_proven and all_receipts_verified and index_verification.get("verified"))
    gate["status"] = "passed" if gate["passed"] else "failed"
    gate["formal_discovery_digest"] = digest_payload(_gate_without_digest(gate), size=32)
    path.write_text(json.dumps(jsonable(gate), indent=2, sort_keys=True), encoding="utf-8")
    return jsonable(gate)


__all__ = [
    "SCHEMA",
    "THEOREM_INDEX_SCHEMA",
    "default_theorem_index_path",
    "run_formal_discovery_gate",
]
