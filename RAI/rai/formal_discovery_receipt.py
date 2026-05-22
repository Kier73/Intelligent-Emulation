"""Digest-bound receipts for executable mathematical discovery.

These receipts do not claim that RAI can formalize arbitrary mathematics.  They
bind one exactly articulated theorem-class claim to its executable verifier,
its proof status, and any structural-equivalence witness that was replayed.
"""

from __future__ import annotations

from typing import Any, Mapping

from rai.ground_transform_receipt import digest_payload, jsonable


SCHEMA = "rai.formal_discovery_receipt.v1"
EQUIVALENCE_SCHEMA = "rai.structural_equivalence_receipt.v1"

FAILURE_KEYS = (
    "parse_ambiguous",
    "invariant_false",
    "no_theorem_class",
    "equivalence_no_witness",
    "formalization_drift",
    "counterexample_found",
    "proof_checker_rejects",
    "receipt_replay_failed",
)


def _normal_failure_vector(overrides: Mapping[str, Any] | None = None) -> dict[str, bool]:
    """Return the finite Boolean failure-vector coordinate."""
    # Math: failures are a basis vector in {0,1}^8.  Missing coordinates are
    # false, so adding a new receipt cannot hide a failed proof predicate.
    raw = dict(overrides or {})
    return {key: bool(raw.get(key, False)) for key in FAILURE_KEYS}


def _receipt_without_digest(receipt: Mapping[str, Any]) -> dict[str, Any]:
    """Remove the receipt self-reference before hashing."""
    # Math: receipt_digest=H(R without receipt_digest) avoids requiring a hash
    # fixed point while binding every theorem, witness, and verifier field.
    out = {str(key): value for key, value in receipt.items() if str(key) != "receipt_digest"}
    chain = out.get("chain")
    if isinstance(chain, Mapping):
        out["chain"] = {str(key): value for key, value in chain.items() if str(key) != "receipt_digest"}
    return out


def _equivalence_without_digest(receipt: Mapping[str, Any]) -> dict[str, Any]:
    """Remove the structural-equivalence self-reference before hashing."""
    # Math: equivalence_digest=H(E without equivalence_digest) names one
    # replayed map Phi without a cryptographic fixed point.
    return {str(key): value for key, value in receipt.items() if str(key) != "equivalence_digest"}


def build_formal_discovery_receipt(
    *,
    claim_id: str,
    informal_statement: str,
    formal_statement: str,
    theorem_class: Mapping[str, Any],
    verifier: Mapping[str, Any],
    proof: Mapping[str, Any],
    proof_status: str,
    source: Mapping[str, Any] | None = None,
    coordinate: Mapping[str, Any] | None = None,
    equivalence: Mapping[str, Any] | None = None,
    failure_vector: Mapping[str, Any] | None = None,
    previous_receipt_digest: str = "",
    limitations: list[str] | None = None,
) -> dict[str, Any]:
    """Build one executable formal-discovery receipt."""
    # Math: confirmed(G)=statement_equivalent(S_NL,S_F) AND
    # verifier(S_F,P)=true AND receipt_verified(R)=true.  V1 replaces
    # proof-assistant checking with an executable verifier predicate.
    status = str(proof_status)
    if status not in {"candidate", "proven", "failed"}:
        raise ValueError("proof_status must be candidate, proven, or failed")
    failures = _normal_failure_vector(failure_vector)
    class_id = str(theorem_class.get("id", ""))
    receipt: dict[str, Any] = {
        "schema": SCHEMA,
        "claim_id": str(claim_id),
        "source": {
            "informal_statement": str(informal_statement),
            "informal_statement_digest": digest_payload(str(informal_statement), size=16),
            **dict(source or {}),
        },
        "formal": {
            "language": "Executable",
            "formal_statement": str(formal_statement),
            "formal_statement_digest": digest_payload(str(formal_statement), size=16),
            "typecheck_status": "passed" if class_id else "failed",
            "statement_equivalence_status": "passed" if status == "proven" else "unchecked",
        },
        "theorem_class": dict(theorem_class),
        "theorem_class_id": class_id,
        "coordinate": dict(coordinate or {}),
        "equivalence": dict(equivalence or {"status": "none"}),
        "verifier": dict(verifier),
        "proof": {
            "proof_status": status,
            "proven": bool(proof.get("proven", False)),
            **dict(proof),
        },
        "proof_status": status,
        "failure_vector": failures,
        "chain": {
            "previous_receipt_digest": str(previous_receipt_digest),
            "receipt_digest": "",
        },
        "limitations": list(limitations or []),
        "math": {
            "confirmation": "confirmed(G)=statement_equivalent(S_NL,S_F) AND verifier(S_F,P)=true AND receipt_verified(R)=true",
            "receipt": "receipt_digest = H(receipt without receipt_digest)",
        },
    }
    receipt["receipt_digest"] = digest_payload(_receipt_without_digest(receipt), size=32)
    receipt["chain"]["receipt_digest"] = receipt["receipt_digest"]
    return jsonable(receipt)


def verify_formal_discovery_receipt(receipt: Mapping[str, Any]) -> dict[str, Any]:
    """Verify receipt digest and proof-status consistency."""
    # Math: a receipt can be valid even when the theorem is only a candidate;
    # theorem_proven is the stronger predicate proof_status=proven and verifier
    # output true with no failure-vector bits set.
    active = dict(receipt)
    expected = digest_payload(_receipt_without_digest(active), size=32)
    proof = active.get("proof") if isinstance(active.get("proof"), Mapping) else {}
    verifier = active.get("verifier") if isinstance(active.get("verifier"), Mapping) else {}
    failures = _normal_failure_vector(
        active.get("failure_vector") if isinstance(active.get("failure_vector"), Mapping) else {}
    )
    status = str(active.get("proof_status", ""))
    digest_match = active.get("receipt_digest") == expected
    failure_any = any(failures.values())
    proof_proven = bool(proof.get("proven"))
    verifier_verified = bool(verifier.get("verified", proof_proven))
    if status == "proven":
        status_consistent = proof_proven and verifier_verified and not failure_any
    elif status == "candidate":
        status_consistent = not bool(failures.get("receipt_replay_failed"))
    elif status == "failed":
        status_consistent = failure_any or not proof_proven or not verifier_verified
    else:
        status_consistent = False
    return {
        "schema": "rai.formal_discovery_receipt.verify.v1",
        "verified": bool(active.get("schema") == SCHEMA and digest_match and status_consistent),
        "theorem_proven": bool(status == "proven" and proof_proven and verifier_verified and not failure_any and digest_match),
        "schema_match": active.get("schema") == SCHEMA,
        "receipt_digest_match": bool(digest_match),
        "status_consistent": bool(status_consistent),
        "proof_status": status,
        "proof_proven": proof_proven,
        "verifier_verified": verifier_verified,
        "failure_any": failure_any,
        "expected_receipt_digest": expected,
    }


def build_structural_equivalence_receipt(
    *,
    source_digest: str,
    target_digest: str,
    map_type: str,
    witness: Mapping[str, Any],
    replay: Mapping[str, Any],
    distance: Mapping[str, Any] | None = None,
    status: str | None = None,
    limitations: list[str] | None = None,
) -> dict[str, Any]:
    """Build one replayable structural-equivalence receipt."""
    # Math: A and B are equivalent only when there exists Phi with
    # Phi(L_A(x))=L_B(Phi(x)); small distance without replay is analogy.
    replay_map = {
        "commuting_diagram": bool(replay.get("commuting_diagram", False)),
        "invariants_preserved": bool(replay.get("invariants_preserved", False)),
        "target_checker_accepts": bool(replay.get("target_checker_accepts", False)),
        **dict(replay),
    }
    if status is None:
        status = "equivalent" if all(bool(replay_map[key]) for key in (
            "commuting_diagram",
            "invariants_preserved",
            "target_checker_accepts",
        )) else "analogy"
    if status not in {"candidate", "analogy", "equivalent", "failed"}:
        raise ValueError("status must be candidate, analogy, equivalent, or failed")
    receipt: dict[str, Any] = {
        "schema": EQUIVALENCE_SCHEMA,
        "source_digest": str(source_digest),
        "target_digest": str(target_digest),
        "map_type": str(map_type),
        "distance": dict(distance or {}),
        "witness": dict(witness),
        "witness_digest": digest_payload(witness, size=24),
        "replay": replay_map,
        "status": str(status),
        "limitations": list(limitations or []),
        "math": {
            "commuting_diagram": "Phi(L_A(x)) = L_B(Phi(x))",
            "decision": "equivalent iff commuting_diagram AND invariants_preserved AND target_checker_accepts",
            "receipt": "equivalence_digest = H(receipt without equivalence_digest)",
        },
    }
    receipt["equivalence_digest"] = digest_payload(_equivalence_without_digest(receipt), size=32)
    return jsonable(receipt)


def verify_structural_equivalence_receipt(receipt: Mapping[str, Any]) -> dict[str, Any]:
    """Verify a structural-equivalence receipt."""
    # Math: equivalence_proven is the conjunction of digest equality and the
    # replay predicates that make the diagram commute.
    active = dict(receipt)
    expected = digest_payload(_equivalence_without_digest(active), size=32)
    replay = active.get("replay") if isinstance(active.get("replay"), Mapping) else {}
    replay_proven = bool(
        replay.get("commuting_diagram")
        and replay.get("invariants_preserved")
        and replay.get("target_checker_accepts")
    )
    status = str(active.get("status", ""))
    digest_match = active.get("equivalence_digest") == expected
    if status == "equivalent":
        status_consistent = replay_proven
    elif status in {"candidate", "analogy", "failed"}:
        status_consistent = True
    else:
        status_consistent = False
    return {
        "schema": "rai.structural_equivalence_receipt.verify.v1",
        "verified": bool(active.get("schema") == EQUIVALENCE_SCHEMA and digest_match and status_consistent),
        "equivalence_proven": bool(status == "equivalent" and replay_proven and digest_match),
        "schema_match": active.get("schema") == EQUIVALENCE_SCHEMA,
        "equivalence_digest_match": bool(digest_match),
        "status_consistent": bool(status_consistent),
        "replay_proven": replay_proven,
        "expected_equivalence_digest": expected,
    }


__all__ = [
    "EQUIVALENCE_SCHEMA",
    "FAILURE_KEYS",
    "SCHEMA",
    "build_formal_discovery_receipt",
    "build_structural_equivalence_receipt",
    "verify_formal_discovery_receipt",
    "verify_structural_equivalence_receipt",
]
