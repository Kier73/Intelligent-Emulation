"""General virtual-substrate scaffold for RAI.

This module names the broad intelligence surface without claiming finished
integration. A substrate is admitted as a scaffold when its state, input,
transition law, observation bytes, and proof obligations can be articulated.
BitMine and x402 are intentionally loose future links here: they are important
state-transition families, but this checkpoint only anchors them for later work.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Mapping

from rai.coordinate_memory import store_coordinate_artifact, verify_coordinate_memory_index
from rai.ground_transform_receipt import digest_payload, jsonable


SCHEMA = "rai.virtual_substrate_scaffold.v1"
CANDIDATE_SCHEMA = "rai.virtual_substrate_candidate.v1"


def _workspace_root() -> Path:
    """Return the repository/workspace root that contains RAI, BitMine, x402."""
    # Math: root is the common ancestor in the path tree; every relative source
    # coordinate p is resolved by the affine map p -> root / p.
    return Path(__file__).resolve().parents[2]


def _scaffold_path(state_root: Path) -> Path:
    """Return the persisted scaffold manifest path."""
    # Math: the latest scaffold is a named pointer to one content-addressed
    # object V; the object identity remains scaffold_digest.
    return Path(state_root).resolve() / "virtual_substrates" / "scaffold.json"


def _candidate_without_digest(candidate: Mapping[str, Any]) -> dict[str, Any]:
    """Remove the candidate self-reference before hashing."""
    # Math: candidate_digest=H(c without candidate_digest) avoids requiring a
    # cryptographic fixed point for one substrate row.
    return {str(key): value for key, value in candidate.items() if str(key) != "candidate_digest"}


def _scaffold_without_digest(scaffold: Mapping[str, Any]) -> dict[str, Any]:
    """Remove self-references and coordinate-memory fields before hashing."""
    # Math: scaffold_digest=H(V without scaffold_digest/store/verification)
    # content-addresses the finite substrate set and its declared proof rules.
    return {
        str(key): value
        for key, value in scaffold.items()
        if str(key) not in {"scaffold_digest", "scaffold_store", "index_verification"}
    }


def _sentinel_report(workspace_root: Path, paths: list[str]) -> dict[str, Any]:
    """Return file-existence evidence for relative source paths."""
    # Math: sentinel_present = forall p in P, exists(root/p). This is only a
    # link predicate, not an operational proof of the future substrate.
    resolved = []
    for rel in paths:
        path = workspace_root / rel
        resolved.append({"path": rel, "exists": path.exists(), "is_file": path.is_file()})
    return {
        "paths": resolved,
        "present": bool(paths) and all(item["exists"] for item in resolved),
        "present_count": sum(1 for item in resolved if item["exists"]),
        "required_count": len(paths),
    }


def _candidate(
    *,
    workspace_root: Path,
    candidate_id: str,
    status: str,
    domain: str,
    source_paths: list[str],
    transition_law: str,
    state_coordinate: str,
    input_space: str,
    output_space: str,
    proof_obligations: list[str],
    scale_axis: str,
    capability_vector: Mapping[str, float],
    future_work: list[str],
    limitation: str,
) -> dict[str, Any]:
    """Build one virtual-substrate candidate row."""
    # Math: each row c=(S,I,F,E,P) describes a partial dynamical system
    # S_(t+1)=F(S_t,I_t), observed through bytes E(S_t), accepted only by P.
    sentinel = _sentinel_report(workspace_root, source_paths)
    candidate: dict[str, Any] = {
        "schema": CANDIDATE_SCHEMA,
        "id": str(candidate_id),
        "status": str(status),
        "domain": str(domain),
        "source_paths": list(source_paths),
        "sentinel_present": bool(sentinel["present"]),
        "sentinels": sentinel,
        "transition_law": str(transition_law),
        "state_coordinate": str(state_coordinate),
        "input_space": str(input_space),
        "output_space": str(output_space),
        "proof_obligations": list(proof_obligations),
        "scale_axis": str(scale_axis),
        "capability_vector": {str(key): float(value) for key, value in capability_vector.items()},
        "future_work": list(future_work),
        "limitation": str(limitation),
        "math": "substrate row c=(S,I,F,E,P), S_(t+1)=F(S_t,I_t), b_t=E(S_t), accept iff P(F,S,I,b)=true",
    }
    candidate["candidate_digest"] = digest_payload(_candidate_without_digest(candidate), size=24)
    return jsonable(candidate)


def _candidate_set(workspace_root: Path) -> list[dict[str, Any]]:
    """Return the current general substrate candidate set."""
    # Math: V={c_i} is a finite cover of substrate shapes; future integration
    # widens V and replaces scaffold rows by executable adapter contracts.
    return [
        _candidate(
            workspace_root=workspace_root,
            candidate_id="byte_channel_gf2",
            status="implemented_adapter_seed",
            domain="state_transition",
            source_paths=["RAI/rai/byte_channel_bridge.py", "RAI/rai/gf2_state_coordinate.py"],
            transition_law="s_(t+d)=A^d s_t over GF(2)^n",
            state_coordinate="ground cycle g, state s_g, generator A, width n",
            input_space="timestamp delta d and byte-state coordinate",
            output_space="predicted byte state s_(t+d)",
            proof_obligations=[
                "A^d*s_t equals physical LFSR stepping on held-out timestamps",
                "coordinate digest binds state, generator, and verification rows",
            ],
            scale_axis="widen width n, timestamp span d, and curriculum row count",
            capability_vector={
                "model": 1.0,
                "emulate": 1.0,
                "predict": 1.0,
                "enter_state": 1.0,
                "repair": 0.65,
            },
            future_work=[
                "promote GF(2) transition rows behind a common substrate adapter interface",
                "add sparse-matrix and block-power representations for larger n",
            ],
            limitation="Linear GF(2) dynamics are exact here, but they do not cover nonlinear carry-bearing systems.",
        ),
        _candidate(
            workspace_root=workspace_root,
            candidate_id="chaotic_cpu_arx",
            status="implemented_adapter_seed",
            domain="hardware_execution",
            source_paths=["RAI/rai/chaotic_arx_basis.py", "RAI/rai/chaotic_arx_chunk_map.py"],
            transition_law="F_ARX,t uses rotate, XOR, Ch/Maj, and addition modulo 2^32 with carry traces",
            state_coordinate="cycle t, ARX lanes, W/K schedule, chunk anchors",
            input_space="round index, local chunk coordinate, inverse-or-forward direction",
            output_space="next or previous ARX lane state",
            proof_obligations=[
                "observed A/E fallback lanes are recovered by ARX/carry equations",
                "each chunk map proves forward/inverse equality inside its domain",
            ],
            scale_axis="extend schedule domain, widen chunk maps, and reduce local replay distance",
            capability_vector={
                "model": 0.9,
                "emulate": 0.9,
                "predict": 0.85,
                "enter_state": 0.8,
                "repair": 0.75,
            },
            future_work=[
                "turn chunk maps into reusable virtual-substrate adapters",
                "generalize carry traces into richer nonlinear byte dynamics",
            ],
            limitation="The current ARX coordinate is bounded by stored schedule evidence until schedule expansion is proven.",
        ),
        _candidate(
            workspace_root=workspace_root,
            candidate_id="external_observation_bytes",
            status="implemented_grounding_seed",
            domain="information_transform",
            source_paths=["RAI/rai/external_grounding.py", "RAI/rai/external_channel.py"],
            transition_law="o=(source,b,H(b),|b|) verifies persisted external bytes against receipts",
            state_coordinate="observation index O={o_i}",
            input_space="persisted body bytes and external-fetch receipt",
            output_space="verified, contradicted, or empty observation coordinate",
            proof_obligations=[
                "SHA256(body) equals receipt.sha256_hex",
                "len(body) equals receipt.byte_len",
                "freshness, authority, and semantic truth remain separate predicates",
            ],
            scale_axis="increase observation count, codecs, source classes, and semantic verifiers",
            capability_vector={
                "model": 0.65,
                "emulate": 0.3,
                "predict": 0.35,
                "enter_state": 0.55,
                "repair": 0.8,
            },
            future_work=[
                "distill verified observations into substrate rows with source digests",
                "separate byte integrity, freshness, authority, and semantic truth",
            ],
            limitation="This is byte-integrity grounding, not proof that the source is fresh or semantically true.",
        ),
        _candidate(
            workspace_root=workspace_root,
            candidate_id="bitmine_pow_search",
            status="future_scaffold",
            domain="search_optimization",
            source_paths=[
                "BitMine/pow_algorithm_interface.py",
                "BitMine/sha256_ground_probe.py",
                "BitMine/sha256d_gpu_verifier.py",
                "BitMine/bitmine_core.py",
            ],
            transition_law="valid block candidate iff SHA256d(header||nonce) < target",
            state_coordinate="header bytes, nonce/search coordinate, target, device/backend receipt",
            input_space="candidate nonce ranges, pool/stratum work, GPU or CPU execution configuration",
            output_space="hash digest, acceptance predicate, receipt-bound mining attempt",
            proof_obligations=[
                "hash bytes equal a reference SHA256d implementation",
                "target inequality is verified independently of device execution",
                "GPU/runtime receipts expose failed work instead of treating absence as success",
            ],
            scale_axis="nonce volume, device count, stratum work cadence, and verifier throughput",
            capability_vector={
                "model": 0.55,
                "emulate": 0.45,
                "predict": 0.2,
                "enter_state": 0.4,
                "repair": 0.65,
            },
            future_work=[
                "map BitMine PoW jobs into a virtual-substrate adapter contract",
                "connect mining verifier receipts to RAI coordinate memory without importing mining operations into CP6",
                "separate lawful deterministic hash verification from economic or operational deployment decisions",
            ],
            limitation="Loose link only: RAI does not yet operate BitMine as a general substrate adapter.",
        ),
        _candidate(
            workspace_root=workspace_root,
            candidate_id="x402_payment_protocol",
            status="future_scaffold",
            domain="protocol_transaction",
            source_paths=["x402/x402_gateway.py", "x402/x402_wallet.py", "x402/cdp_jwt.py"],
            transition_law="request -> HTTP 402 challenge -> payment proof -> receipt-backed response",
            state_coordinate="request bytes, challenge, wallet/payment proof, gateway receipt",
            input_space="HTTP request, payment authorization bytes, JWT or wallet proof",
            output_space="accepted response, rejected proof, or explicit payment-required coordinate",
            proof_obligations=[
                "challenge bytes are bound to the request and payment proof",
                "wallet signature/JWT predicates verify before response bytes are consumed",
                "payment failure remains an explicit protocol state, not a hidden exception",
            ],
            scale_axis="request volume, service count, proof types, and settlement backends",
            capability_vector={
                "model": 0.5,
                "emulate": 0.35,
                "predict": 0.35,
                "enter_state": 0.45,
                "repair": 0.6,
            },
            future_work=[
                "treat x402 interactions as protocol-state transition rows",
                "connect paid external observations to receipts while preserving budget and consent gates",
                "separate payment validity, service truth, and byte-integrity proofs",
            ],
            limitation="Loose link only: RAI does not yet transact through x402 as an operational substrate.",
        ),
        _candidate(
            workspace_root=workspace_root,
            candidate_id="general_task_logic_information",
            status="abstract_scaffold",
            domain="general_task_operation_logic_information",
            source_paths=["RAI/rai/virtual_substrate_scaffold.py"],
            transition_law="T:X->Y with y=T(x) and proof P(T,x,y)",
            state_coordinate="typed task state x, transform T, proof predicate P, result y",
            input_space="any byte-encoded task, logic program, operation, dataset, or device state",
            output_space="result bytes plus proof or explicit failed predicate",
            proof_obligations=[
                "state and transition law are exactly articulated in bytes",
                "prediction is compared to observed operation when observation exists",
                "model repair changes the law or state coordinate rather than erasing failure evidence",
            ],
            scale_axis="task count, dimensionality, modality, backend count, and proof depth",
            capability_vector={
                "model": 0.35,
                "emulate": 0.2,
                "predict": 0.2,
                "enter_state": 0.25,
                "repair": 0.5,
            },
            future_work=[
                "define adapter contracts for arbitrary task-state transitions",
                "add typed proof predicates for logic, planning, transformation, and hardware execution",
                "score unknown domains by articulation completeness before execution",
            ],
            limitation="Abstract scaffold only: this names the super-scale target but does not make arbitrary systems solved.",
        ),
    ]


def build_virtual_substrate_scaffold(state_root: Path) -> dict[str, Any]:
    """Build the general virtual-substrate scaffold coordinate."""
    # Math: V is a finite atlas of substrate charts. A chart is usable only when
    # its transition law F, observation encoding E, and proof predicate P are
    # explicit; future charts are named as scaffolds until executable.
    root = Path(state_root).resolve()
    workspace = _workspace_root()
    candidates = _candidate_set(workspace)
    statuses: dict[str, int] = {}
    domains: dict[str, int] = {}
    for item in candidates:
        statuses[str(item.get("status", ""))] = statuses.get(str(item.get("status", "")), 0) + 1
        domains[str(item.get("domain", ""))] = domains.get(str(item.get("domain", "")), 0) + 1
    future = [item for item in candidates if str(item.get("status", "")).endswith("scaffold")]
    implemented = [item for item in candidates if str(item.get("status", "")).startswith("implemented")]
    bitmine = next((item for item in candidates if item.get("id") == "bitmine_pow_search"), {})
    x402 = next((item for item in candidates if item.get("id") == "x402_payment_protocol"), {})
    scaffold: dict[str, Any] = {
        "schema": SCHEMA,
        "state_root": str(root),
        "workspace_root": str(workspace),
        "definition": {
            "name": "general virtual substrate scaffold",
            "substrate_principle": "Any system whose state-transition law can be encoded in bytes can become a navigable virtual substrate.",
            "dynamics": "S_(t+1)=F(S_t,I_t), b_t=E(S_t), accepted iff P(F,S_t,I_t,b_t)=true",
            "super_scale_goal": "model any task, operation, logic, information transform, protocol, or hardware law as a byte-encoded state-transition surface",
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
        },
        "candidates": candidates,
        "proof": {
            "identity": "scaffold_digest = H(scaffold without scaffold_digest)",
            "candidate_count": len(candidates),
            "implemented_seed_count": len(implemented),
            "future_scaffold_count": len(future),
            "status_counts": statuses,
            "domain_counts": domains,
            "bitmine_link_present": bool(bitmine.get("sentinel_present")),
            "x402_link_present": bool(x402.get("sentinel_present")),
            "all_candidates_have_digests": all(bool(item.get("candidate_digest")) for item in candidates),
            "all_future_links_explicitly_scaffolded": all(
                str(item.get("status", "")).endswith("scaffold") for item in future
            ),
        },
        "limitations": [
            "BitMine and x402 are future substrate links, not accepted operational adapters.",
            "The abstract general-task row names the needed shape but does not solve arbitrary tasks by declaration.",
            "Prediction remains meaningful only where a transition law and comparison predicate are explicit.",
            "Scale requires adapter contracts, typed proof predicates, and failure-preserving repair loops.",
        ],
    }
    proof = scaffold["proof"]
    scaffold["passed"] = bool(
        proof["candidate_count"] >= 6
        and proof["implemented_seed_count"] >= 3
        and proof["bitmine_link_present"]
        and proof["x402_link_present"]
        and proof["all_candidates_have_digests"]
        and proof["all_future_links_explicitly_scaffolded"]
    )
    scaffold["scaffold_digest"] = digest_payload(_scaffold_without_digest(scaffold), size=32)
    return jsonable(scaffold)


def write_virtual_substrate_scaffold(state_root: Path) -> dict[str, Any]:
    """Persist and index the virtual-substrate scaffold."""
    # Math: write(V) stores the substrate atlas by scaffold_digest, making loose
    # future links auditable before any adapter is allowed to execute.
    root = Path(state_root).resolve()
    path = _scaffold_path(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    scaffold = build_virtual_substrate_scaffold(root)
    scaffold["manifest_path"] = str(path)
    scaffold["scaffold_digest"] = digest_payload(_scaffold_without_digest(scaffold), size=32)
    path.write_text(json.dumps(jsonable(scaffold), indent=2, sort_keys=True), encoding="utf-8")
    store = store_coordinate_artifact(
        root,
        scaffold,
        family="virtual_substrate_scaffold",
        source="rai.virtual_substrate_scaffold.write_virtual_substrate_scaffold",
        verified=bool(scaffold.get("passed")),
    )
    verification = verify_coordinate_memory_index(root)
    scaffold["scaffold_store"] = store
    scaffold["index_verification"] = verification
    scaffold["passed"] = bool(scaffold.get("passed") and verification.get("verified"))
    path.write_text(json.dumps(jsonable(scaffold), indent=2, sort_keys=True), encoding="utf-8")
    return jsonable(scaffold)


__all__ = [
    "CANDIDATE_SCHEMA",
    "SCHEMA",
    "build_virtual_substrate_scaffold",
    "write_virtual_substrate_scaffold",
]
