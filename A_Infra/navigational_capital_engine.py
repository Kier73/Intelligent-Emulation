from __future__ import annotations

"""Navigational capital engine for agent-first ground formation.

The engine treats every public observation as a candidate ground, extracts its
shape, groups independent confirmations, and ranks bridge/composition frontiers
without requiring accounts, spend, trading, or human verification.
"""

import argparse
import hashlib
import json
import math
import time
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence


SCHEMA = "intelligent_emulation.navigational_capital_engine.v1"


DEFAULT_API_SURFACES: tuple[dict[str, Any], ...] = (
    {
        "surface_id": "evm_public_rpc",
        "kind": "onchain_state",
        "auth": "none",
        "consensus": "cryptographic",
        "bridge_laws": ["block_hash_equality", "event_topic_isomorphism", "storage_slot_mapping"],
        "human_gate": 0.0,
        "x402_fit": 0.80,
    },
    {
        "surface_id": "the_graph_public_subgraph",
        "kind": "indexed_graphql",
        "auth": "none",
        "consensus": "indexed_public",
        "bridge_laws": ["schema_path_conjugacy", "entity_edge_pullback"],
        "human_gate": 0.0,
        "x402_fit": 0.65,
    },
    {
        "surface_id": "defillama_no_auth_api",
        "kind": "public_dataset",
        "auth": "none",
        "consensus": "public_aggregate",
        "bridge_laws": ["time_series_alignment", "protocol_slug_isomorphism"],
        "human_gate": 0.0,
        "x402_fit": 0.55,
    },
    {
        "surface_id": "x402_paid_endpoint",
        "kind": "agent_payment",
        "auth": "payment_in_request",
        "consensus": "settlement_receipt",
        "bridge_laws": ["receipt_digest_equality", "priced_ground_orbit"],
        "human_gate": 0.0,
        "x402_fit": 1.0,
    },
    {
        "surface_id": "siwe_service",
        "kind": "wallet_identity",
        "auth": "wallet_signature",
        "consensus": "signature_challenge",
        "bridge_laws": ["address_identity", "challenge_response_bijection"],
        "human_gate": 0.15,
        "x402_fit": 0.70,
    },
)


def jsonable(value: Any) -> Any:
    """Project x into JSON coordinates J(x) so equality is byte-stable."""
    if isinstance(value, Mapping):
        return {str(key): jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [jsonable(item) for item in value]
    if isinstance(value, set):
        return [jsonable(item) for item in sorted(value, key=repr)]
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, bytes):
        return value.hex()
    return value


def canonical_json(value: Any) -> str:
    """Return canonical JSON C(x)=sort_keys(J(x)) for digest invariance."""
    return json.dumps(jsonable(value), sort_keys=True, separators=(",", ":"), ensure_ascii=True, default=repr)


def digest_payload(value: Any, *, size: int = 16) -> str:
    """Compute d(x)=BLAKE2b(C(x)) as the finite address of a ground."""
    return hashlib.blake2b(canonical_json(value).encode("utf-8"), digest_size=size).hexdigest()


def utc_now() -> str:
    """Return UTC wall time; proof identity is still carried by digests d(x)."""
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def type_label(value: Any) -> str:
    """Map Python values to a finite type alphabet tau(x)."""
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "bool"
    if isinstance(value, int) and not isinstance(value, bool):
        return "int"
    if isinstance(value, float):
        return "float"
    if isinstance(value, str):
        return "str"
    if isinstance(value, Mapping):
        return "object"
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
        return "array"
    return type(value).__name__


def iter_shape_paths(value: Any, prefix: str = "$", *, max_paths: int = 512) -> list[str]:
    """Extract shape paths P(x)={(path,tau(value_path))}; |P| is bounded."""
    paths: list[str] = []

    def walk(item: Any, path: str) -> None:
        # Math: DFS is truncated to max_paths so shape extraction remains O(max_paths).
        if len(paths) >= max_paths:
            return
        label = type_label(item)
        paths.append(f"{path}:{label}")
        if isinstance(item, Mapping):
            for key in sorted(item.keys(), key=str):
                walk(item[key], f"{path}.{key}")
        elif isinstance(item, Sequence) and not isinstance(item, (str, bytes, bytearray)):
            if item:
                walk(item[0], f"{path}[]")
            paths.append(f"{path}.length:int")

    walk(value, prefix)
    return paths


def iter_numbers(value: Any, *, limit: int = 1024) -> list[float]:
    """Collect numeric leaves N(x) for moment vector mu=[n,min,max,mean,var]."""
    numbers: list[float] = []

    def walk(item: Any) -> None:
        # Math: numeric extraction is bounded so cost is O(limit) per response.
        if len(numbers) >= limit:
            return
        if isinstance(item, bool):
            return
        if isinstance(item, (int, float)):
            if math.isfinite(float(item)):
                numbers.append(float(item))
            return
        if isinstance(item, Mapping):
            for child in item.values():
                walk(child)
        elif isinstance(item, Sequence) and not isinstance(item, (str, bytes, bytearray)):
            for child in item:
                walk(child)

    walk(value)
    return numbers


def numeric_moments(value: Any) -> dict[str, Any]:
    """Compute mu(N)=count,min,max,mean,var over numeric leaves."""
    nums = iter_numbers(value)
    if not nums:
        return {"count": 0, "min": None, "max": None, "mean": None, "variance": None}
    mean = sum(nums) / len(nums)
    variance = sum((item - mean) ** 2 for item in nums) / len(nums)
    return {
        "count": len(nums),
        "min": min(nums),
        "max": max(nums),
        "mean": mean,
        "variance": variance,
    }


def byte_profile(value: Any) -> dict[str, Any]:
    """Compute byte geometry b(x): length, entropy H=-sum p_i log2 p_i, digest."""
    data = canonical_json(value).encode("utf-8")
    if not data:
        return {"byte_length": 0, "unique_byte_count": 0, "entropy_bits_per_byte": 0.0, "sha256": hashlib.sha256(data).hexdigest()}
    counts: dict[int, int] = defaultdict(int)
    for byte in data:
        counts[byte] += 1
    total = float(len(data))
    entropy = -sum((count / total) * math.log2(count / total) for count in counts.values())
    return {
        "byte_length": len(data),
        "unique_byte_count": len(counts),
        "entropy_bits_per_byte": entropy,
        "sha256": hashlib.sha256(data).hexdigest(),
    }


def observation_payload(observation: Mapping[str, Any]) -> Any:
    """Select response coordinate r from observation o using r=o.response or o."""
    if "response" in observation:
        return observation.get("response")
    if "body" in observation:
        return observation.get("body")
    if "result" in observation:
        return observation.get("result")
    return observation


def observation_invariants(observation: Mapping[str, Any]) -> dict[str, Any]:
    """Compute invariant tuple I(o)=[P(r),mu(r),b(r)] for a public response."""
    response = observation_payload(observation)
    paths = iter_shape_paths(response)
    return {
        "shape_paths": paths,
        "shape_fingerprint": digest_payload(paths, size=16),
        "numeric_moments": numeric_moments(response),
        "byte_profile": byte_profile(response),
        "response_digest": digest_payload(response, size=24),
    }


def form_candidate_ground(observation: Mapping[str, Any]) -> dict[str, Any]:
    """Map observation o to ground g=(key,I(o),source) with address d(g)."""
    invariants = observation_invariants(observation)
    source_id = str(observation.get("source_id") or observation.get("endpoint") or "unknown_source")
    equivalence_key = str(observation.get("equivalence_key") or invariants["shape_fingerprint"])
    ground_basis = {
        "equivalence_key": equivalence_key,
        "source_id": source_id,
        "invariants": invariants,
        "consensus": str(observation.get("consensus") or "unknown"),
    }
    ground_id = "ground_" + digest_payload(ground_basis, size=12)
    return {
        "ground_id": ground_id,
        "equivalence_key": equivalence_key,
        "source_id": source_id,
        "endpoint": str(observation.get("endpoint") or ""),
        "source_kind": str(observation.get("source_kind") or observation.get("kind") or "public_observation"),
        "consensus": str(observation.get("consensus") or "unknown"),
        "invariants": invariants,
        "ground_digest": digest_payload(ground_basis, size=24),
        "status": "candidate",
    }


def group_confirmations(grounds: Sequence[Mapping[str, Any]], *, min_confirmations: int) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Confirm groups when |unique_sources(key)| >= m."""
    groups: dict[str, list[Mapping[str, Any]]] = defaultdict(list)
    for ground in grounds:
        groups[str(ground.get("equivalence_key") or ground.get("ground_id"))].append(ground)

    confirmed: list[dict[str, Any]] = []
    candidates: list[dict[str, Any]] = []
    for key, members in sorted(groups.items()):
        sources = sorted({str(item.get("source_id") or "") for item in members if item.get("source_id")})
        status = "confirmed" if len(sources) >= min_confirmations else "candidate"
        record = {
            "equivalence_key": key,
            "status": status,
            "independent_source_count": len(sources),
            "required_confirmations": min_confirmations,
            "source_ids": sources,
            "ground_ids": [str(item.get("ground_id")) for item in members],
            "ground_digests": [str(item.get("ground_digest")) for item in members],
            "confirmation_digest": digest_payload({"key": key, "sources": sources, "digests": [item.get("ground_digest") for item in members]}, size=24),
            "consensus_classes": sorted({str(item.get("consensus") or "unknown") for item in members}),
        }
        if status == "confirmed":
            confirmed.append(record)
        else:
            candidates.append(record)
    return confirmed, candidates


def jaccard(left: Iterable[str], right: Iterable[str]) -> float:
    """Compute J(A,B)=|A intersection B|/|A union B| for shape overlap."""
    a = set(left)
    b = set(right)
    if not a and not b:
        return 1.0
    union = a | b
    return (len(a & b) / len(union)) if union else 0.0


def detect_bridge_laws(grounds: Sequence[Mapping[str, Any]], *, threshold: float = 0.72) -> list[dict[str, Any]]:
    """Detect bridge candidates where J(P_i,P_j)>=theta or digests match."""
    bridges: list[dict[str, Any]] = []
    for idx, left in enumerate(grounds):
        left_paths = left.get("invariants", {}).get("shape_paths", [])
        for right in grounds[idx + 1:]:
            if left.get("ground_id") == right.get("ground_id"):
                continue
            right_paths = right.get("invariants", {}).get("shape_paths", [])
            similarity = jaccard(left_paths, right_paths)
            same_digest = left.get("invariants", {}).get("response_digest") == right.get("invariants", {}).get("response_digest")
            if similarity >= threshold or same_digest:
                bridge_kind = "exact_response_equivalence" if same_digest else "schema_conjugacy_candidate"
                bridges.append(
                    {
                        "bridge_id": "bridge_" + digest_payload([left.get("ground_id"), right.get("ground_id"), bridge_kind], size=10),
                        "left_ground_id": left.get("ground_id"),
                        "right_ground_id": right.get("ground_id"),
                        "kind": bridge_kind,
                        "shape_jaccard": similarity,
                        "response_digest_equal": bool(same_digest),
                        "law": "A o B^{-1} is candidate-conjugate when observable shape paths share a high-Jaccard invariant.",
                    }
                )
    return bridges


def ordered_composition_count(surface_count: int, depth: int) -> int:
    """Count ordered chains P(n,d)=n!/(n-d)! for d distinct surfaces."""
    if depth <= 0 or surface_count <= 0:
        return 0
    if depth > surface_count:
        return 0
    total = 1
    for offset in range(depth):
        total *= surface_count - offset
    return total


def unordered_composition_count(surface_count: int, depth: int) -> int:
    """Count unordered chains C(n,d)=n!/(d!(n-d)!) for frontier size estimates."""
    if depth < 0 or depth > surface_count:
        return 0
    return math.comb(surface_count, depth)


def surface_score(surface: Mapping[str, Any], bridge_degree: float = 0.0) -> float:
    """Score S=.35c+.25a+.20b+.20x-.15h for ground-first traversal."""
    consensus_weight = {
        "cryptographic": 1.0,
        "settlement_receipt": 0.95,
        "signature_challenge": 0.85,
        "indexed_public": 0.70,
        "public_aggregate": 0.60,
    }.get(str(surface.get("consensus") or ""), 0.40)
    auth_free = 1.0 if str(surface.get("auth") or "") in {"none", "payment_in_request", "wallet_signature"} else 0.0
    x402_fit = float(surface.get("x402_fit") or 0.0)
    human_gate = float(surface.get("human_gate") or 0.0)
    raw = 0.35 * consensus_weight + 0.25 * auth_free + 0.20 * bridge_degree + 0.20 * x402_fit - 0.15 * human_gate
    return max(0.0, min(1.0, raw))


def rank_api_surfaces(surfaces: Sequence[Mapping[str, Any]], bridges: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Rank surfaces by S and observed bridge degree deg(v)/max_deg."""
    degree: dict[str, int] = defaultdict(int)
    for bridge in bridges:
        for side in ("left_ground_id", "right_ground_id"):
            degree[str(bridge.get(side) or "")] += 1
    max_degree = max(degree.values(), default=1)
    ranked: list[dict[str, Any]] = []
    for surface in surfaces:
        surface_id = str(surface.get("surface_id") or surface.get("id") or "")
        bridge_degree = degree.get(surface_id, 0) / max_degree
        item = dict(surface)
        item["score"] = surface_score(surface, bridge_degree=bridge_degree)
        item["score_formula"] = "S=.35*consensus+.25*auth_free+.20*bridge_degree+.20*x402_fit-.15*human_gate"
        ranked.append(item)
    return sorted(ranked, key=lambda item: (-float(item.get("score", 0.0)), str(item.get("surface_id") or "")))


def build_worklist(ranked_surfaces: Sequence[Mapping[str, Any]], confirmed: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Build next actions by maximizing delta confirmed_grounds per spend-free call."""
    confirmed_count = len(confirmed)
    actions = [
        {
            "action_id": "confirm_onchain_state_multi_rpc",
            "objective": "Query the same Base state through at least two independent public RPCs and confirm equality of block hash, slot value, or event topic.",
            "capital_type": "navigational",
            "human_in_loop": False,
            "cash_required_usd": 0.0,
            "acceptance_predicate": "independent_source_count >= 2 and response_digest equality or cryptographic state commitment equality",
        },
        {
            "action_id": "map_schema_compositions_depth_2",
            "objective": "Compose no-auth API schemas pairwise, record response shape paths, and detect schema conjugacy candidates.",
            "capital_type": "navigational",
            "human_in_loop": False,
            "cash_required_usd": 0.0,
            "acceptance_predicate": "shape_jaccard >= threshold and no ToS/account gate encountered",
        },
        {
            "action_id": "sell_confirmed_ground_x402",
            "objective": "Expose confirmed ground lookup through the x402 paid call layer so buyer agents pay for navigation, not raw scraping.",
            "capital_type": "financial_feedback",
            "human_in_loop": False,
            "cash_required_usd": 0.0,
            "acceptance_predicate": "PAYMENT-RESPONSE settlement evidence exists and receipt.proof.proven == true",
        },
    ]
    if confirmed_count == 0:
        actions.insert(
            0,
            {
                "action_id": "first_confirmed_ground",
                "objective": "Create one real confirmed ground before optimizing revenue: two independent observations, one invariant key, one proof digest.",
                "capital_type": "navigational",
                "human_in_loop": False,
                "cash_required_usd": 0.0,
                "acceptance_predicate": "confirmed_ground_count >= 1",
            },
        )
    if ranked_surfaces:
        actions.append(
            {
                "action_id": "highest_score_surface_next",
                "objective": f"Traverse highest score surface: {ranked_surfaces[0].get('surface_id')}",
                "capital_type": "navigational",
                "human_in_loop": False,
                "cash_required_usd": 0.0,
                "acceptance_predicate": "new candidate ground with replayable invariant digest",
            }
        )
    return actions


def run_navigational_capital_engine(payload: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Run NCE: observations -> grounds -> bridges -> worklist, all deterministic."""
    active = dict(payload or {})
    observations = [dict(item) for item in active.get("observations", []) if isinstance(item, Mapping)]
    surfaces = [dict(item) for item in active.get("api_surfaces", DEFAULT_API_SURFACES) if isinstance(item, Mapping)]
    min_confirmations = max(1, int(active.get("min_confirmations") or 2))
    max_depth = max(1, min(6, int(active.get("max_depth") or 4)))
    bridge_threshold = float(active.get("bridge_threshold") or 0.72)

    grounds = [form_candidate_ground(item) for item in observations]
    confirmed, candidates = group_confirmations(grounds, min_confirmations=min_confirmations)
    bridges = detect_bridge_laws(grounds, threshold=bridge_threshold)
    ranked_surfaces = rank_api_surfaces(surfaces, bridges)
    composition_frontier = {
        "surface_count": len(surfaces),
        "max_depth": max_depth,
        "ordered_counts": {str(depth): ordered_composition_count(len(surfaces), depth) for depth in range(1, max_depth + 1)},
        "unordered_counts": {str(depth): unordered_composition_count(len(surfaces), depth) for depth in range(1, max_depth + 1)},
    }
    worklist = build_worklist(ranked_surfaces, confirmed)
    proof_basis = {
        "confirmed": confirmed,
        "candidate_count": len(candidates),
        "bridge_count": len(bridges),
        "frontier": composition_frontier,
        "actions": [item["action_id"] for item in worklist],
    }
    summary = {
        "schema": SCHEMA,
        "created_at": utc_now(),
        "status": "modeled",
        "objective": str(active.get("objective") or "bootstrap navigational capital without human-in-loop funding"),
        "input_observation_count": len(observations),
        "candidate_ground_count": len(grounds),
        "confirmed_ground_count": len(confirmed),
        "candidate_confirmation_groups": candidates,
        "confirmed_grounds": confirmed,
        "ground_candidates": grounds,
        "bridge_laws": bridges,
        "composition_frontier": composition_frontier,
        "ranked_api_surfaces": ranked_surfaces,
        "worklist": worklist,
        "non_claims": [
            "A single public API response is not a confirmed ground unless the payload explicitly lowers min_confirmations.",
            "Schema conjugacy is a bridge candidate, not proof of economic value.",
            "x402 payment is a value signal after settlement; it is not the source of navigational capital.",
        ],
        "no_human_loop_policy": {
            "spend_trade_or_key_export_attempted": False,
            "account_creation_attempted": False,
            "external_outreach_attempted": False,
            "allowed_actions": ["read public observations", "form grounds", "rank bridge laws", "expose paid proof endpoints"],
        },
        "evidence_digest": digest_payload(proof_basis, size=32),
    }

    output_root = active.get("output_root")
    if output_root:
        path = Path(str(output_root))
        path.mkdir(parents=True, exist_ok=True)
        (path / "navigational_capital_summary.json").write_text(canonical_json(summary) + "\n", encoding="utf-8")

    return summary


def main(argv: Sequence[str] | None = None) -> int:
    """CLI: parse payload JSON p, run f(p), write canonical JSON summary."""
    parser = argparse.ArgumentParser(description="Run the navigational capital engine")
    parser.add_argument("--payload", default="", help="Path to a JSON payload file")
    parser.add_argument("--output-root", default="", help="Directory for summary artifact")
    args = parser.parse_args(argv)

    payload: dict[str, Any] = {}
    if args.payload:
        payload = json.loads(Path(args.payload).read_text(encoding="utf-8"))
    if args.output_root:
        payload["output_root"] = args.output_root
    payload.setdefault("run_nonce", time.time_ns())
    print(canonical_json(run_navigational_capital_engine(payload)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
