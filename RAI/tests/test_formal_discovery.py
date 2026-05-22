from __future__ import annotations

import json
from pathlib import Path

from rai.checkpoints import run_checkpoint_suite
from rai.continuity_daemon import build_continuity_state
from rai.coordinate_memory import load_coordinate_index, verify_coordinate_memory_index
from rai.formal_discovery import SCHEMA, run_formal_discovery_gate
from rai.formal_discovery_receipt import (
    EQUIVALENCE_SCHEMA,
    build_formal_discovery_receipt,
    build_structural_equivalence_receipt,
    verify_formal_discovery_receipt,
    verify_structural_equivalence_receipt,
)


def test_formal_discovery_receipt_exposes_tampering() -> None:
    # Math: R=H(receipt without receipt_digest), so changing a theorem-class
    # coordinate after signing must break digest replay.
    receipt = build_formal_discovery_receipt(
        claim_id="test.affine",
        informal_statement="Affine post-ground navigation composes timestamps.",
        formal_statement="f^(t-g)(f^g(x0)) = f^t(x0)",
        theorem_class={"id": "TC_affine_mod", "law": "f(x)=a*x+b mod m"},
        verifier={"id": "test", "verified": True},
        proof={"checker": "test", "proven": True},
        proof_status="proven",
    )
    assert verify_formal_discovery_receipt(receipt)["theorem_proven"] is True

    tampered = json.loads(json.dumps(receipt))
    tampered["theorem_class"]["law"] = "broken law"
    verification = verify_formal_discovery_receipt(tampered)
    assert verification["verified"] is False
    assert verification["receipt_digest_match"] is False


def test_structural_equivalence_receipt_requires_replayed_witness() -> None:
    # Math: equivalence requires Phi(L_A(x))=L_B(Phi(x)); the witness digest
    # makes a later witness edit a failed receipt, not a near pass.
    receipt = build_structural_equivalence_receipt(
        source_digest="source",
        target_digest="target",
        map_type="gf2_antipodal_affine_conjugacy",
        witness={"map": "C(s)=s XOR mask", "mask": 255},
        replay={
            "commuting_diagram": True,
            "invariants_preserved": True,
            "target_checker_accepts": True,
        },
    )
    verification = verify_structural_equivalence_receipt(receipt)
    assert receipt["schema"] == EQUIVALENCE_SCHEMA
    assert verification["equivalence_proven"] is True

    tampered = json.loads(json.dumps(receipt))
    tampered["witness"]["mask"] = 0
    assert verify_structural_equivalence_receipt(tampered)["verified"] is False


def test_cp6n_formal_discovery_gate_proves_existing_theorem_classes(tmp_path: Path) -> None:
    # Math: CP6n accepts existing exact classes only when executable receipts
    # prove affine, GF(2) LFSR, and antipodal conjugacy laws.
    suite = run_checkpoint_suite(tmp_path, samples_per_op=80, seed=31, honest_datacenter=False)
    gate = suite["cp6n_formal_discovery"]

    assert gate["schema"] == SCHEMA
    assert gate["passed"] is True
    assert gate["proof"]["required_claims_proven"] is True
    assert gate["proof"]["proven_by_class"]["TC_affine_mod"] >= 1
    assert gate["proof"]["proven_by_class"]["TC_byte_gf2_lfsr"] == 1
    assert gate["proof"]["proven_by_class"]["TC_gf2_antipodal_conjugate"] == 1
    assert gate["proof"]["candidate_claim_count"] == 1
    assert gate["proof"]["arx_remains_bounded_candidate"] is True
    assert any(item["status"] == "equivalent" for item in gate["equivalences"])

    index = load_coordinate_index(tmp_path)
    assert index["counts_by_schema"]["rai.formal_discovery_receipt.v1"] >= 4
    assert index["counts_by_schema"]["rai.structural_equivalence_receipt.v1"] == 1
    assert index["counts_by_schema"][SCHEMA] == 1
    assert verify_coordinate_memory_index(tmp_path)["verified"] is True


def test_run_formal_discovery_gate_reports_missing_sources(tmp_path: Path) -> None:
    # Math: absent source coordinates are failed proof predicates, not silent
    # successes; CP6n keeps the failed receipt replayable.
    gate = run_formal_discovery_gate(tmp_path, suite={"schema": "rai.checkpoint_suite.v1", "status": "passed"})

    assert gate["passed"] is False
    assert gate["proof"]["required_claims_proven"] is False
    assert gate["proof"]["failed_claim_count"] >= 1
    assert any(item["proof_status"] == "failed" for item in gate["receipts"])


def test_continuity_frontier_when_formal_discovery_missing(tmp_path: Path) -> None:
    # Math: if no formal-discovery coordinate exists, continuity adds the
    # frontier that turns exact coordinate laws into receipts.
    state = build_continuity_state(tmp_path, suite={"schema": "rai.checkpoint_suite.v1", "status": "passed"})
    assert any(item["id"] == "formalize_existing_coordinate_theorem_classes" for item in state["frontier"])
