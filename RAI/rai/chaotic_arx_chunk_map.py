"""Chunked navigation map for SHA-style ARX coordinates.

CP6f made one ARX ground navigable. This module adds a sparse map of verified
anchors and composed round blocks so RAI can navigate from the nearest local
ground while preserving exact forward/inverse proofs.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Mapping, Sequence

from rai.chaotic_arx_basis import (
    MASK32,
    build_sha256_arx_coordinate,
    invert_sha256_arx_round,
    navigate_sha256_arx_coordinate,
    predict_sha256_arx_round,
    verify_sha256_arx_coordinate,
)
from rai.chaotic_boundary_curriculum import sha256_round_trace
from rai.chaotic_cpu_coordinate import digest_bytes, pack_snapshot_words, unpack_snapshot_words
from rai.coordinate_memory import store_coordinate_artifact, verify_coordinate_memory_index
from rai.ground_transform_receipt import digest_payload, jsonable


SCHEMA = "rai.chaotic_cpu_arx_chunk_map.v1"


def _chunk_map_without_digest(chunk_map: Mapping[str, Any]) -> dict[str, Any]:
    """Remove self-referential and derived fields before hashing."""
    # Math: H(M without H(M)) names the chunk map without a hash fixed point;
    # derived verification fields are recomputable predicates over M.
    return {
        str(key): value
        for key, value in chunk_map.items()
        if str(key)
        not in {
            "chunk_map_digest",
            "verification",
            "navigation_checks",
            "manifest_path",
            "passed",
            "chunk_map_store",
            "index_verification",
        }
    }


def _schedule_words(schedule: Mapping[str, Any], round_idx: int) -> tuple[int, int]:
    """Read K/W words for one round from a finite schedule."""
    # Math: pi_t({(K_i,W_i)})=(K_t,W_t) is the time-coordinate projection.
    k_words = schedule.get("k_words") if isinstance(schedule.get("k_words"), (list, tuple)) else ()
    w_words = schedule.get("w_words") if isinstance(schedule.get("w_words"), (list, tuple)) else ()
    idx = int(round_idx)
    if idx < 0 or idx >= len(k_words) or idx >= len(w_words):
        raise ValueError("round_idx is outside schedule")
    return int(k_words[idx]) & MASK32, int(w_words[idx]) & MASK32


def anchor_cycles(*, min_cycle: int, max_cycle: int, chunk_size: int) -> list[int]:
    """Return deterministic anchor cycles for a bounded domain."""
    # Math: anchors A={min+k*c} union {max}; they partition the cycle interval
    # into blocks of length <= c.
    lo = int(min_cycle)
    hi = int(max_cycle)
    c = int(chunk_size)
    if c <= 0:
        raise ValueError("chunk_size must be positive")
    if hi < lo:
        raise ValueError("max_cycle must be >= min_cycle")
    anchors = set(range(lo, hi + 1, c))
    anchors.add(lo)
    anchors.add(hi)
    return sorted(anchors)


def apply_arx_round_block(
    state_vector: Sequence[int],
    *,
    schedule: Mapping[str, Any],
    start_cycle: int,
    end_cycle: int,
) -> dict[str, Any]:
    """Apply a composed ARX round block between two cycles."""
    # Math: block B_(a,b)=F_(b-1)o...oF_a for b>a, identity for b=a, and
    # B_(a,b)=F_b^-1 o...o F_(a-1)^-1 for b<a.
    state = [int(item) & MASK32 for item in state_vector]
    start = int(start_cycle)
    end = int(end_cycle)
    steps = []
    if end >= start:
        for round_idx in range(start, end):
            k_word, w_word = _schedule_words(schedule, round_idx)
            pred = predict_sha256_arx_round(state, round_idx=round_idx, k_word=k_word, w_word=w_word)
            state = [int(item) & MASK32 for item in pred["predicted_state_vector"]]
            steps.append({"round_idx": round_idx, "direction": "forward", "t1": pred["t1"], "t2": pred["t2"]})
    else:
        for round_idx in range(start - 1, end - 1, -1):
            k_word, w_word = _schedule_words(schedule, round_idx)
            pred = invert_sha256_arx_round(state, round_idx=round_idx, k_word=k_word, w_word=w_word)
            state = [int(item) & MASK32 for item in pred["prior_state_vector"]]
            steps.append({"round_idx": round_idx, "direction": "inverse", "t1": pred["t1"], "t2": pred["t2"]})
    result = {
        "schema": "rai.chaotic_cpu_arx_block_apply.v1",
        "start_cycle": start,
        "end_cycle": end,
        "direction": "identity" if start == end else ("forward" if end > start else "inverse"),
        "step_count": len(steps),
        "state_vector": state,
        "step_head": steps[:8],
    }
    result["block_apply_digest"] = digest_payload(result, size=24)
    return jsonable(result)


def _nearest_anchor(anchors: Sequence[Mapping[str, Any]], target_cycle: int) -> Mapping[str, Any]:
    """Return the nearest anchor to a target cycle."""
    # Math: choose argmin_a |target-a| with cycle as deterministic tie-breaker.
    if not anchors:
        raise ValueError("chunk map has no anchors")
    target = int(target_cycle)
    return min(anchors, key=lambda item: (abs(target - int(item.get("cycle", 0))), int(item.get("cycle", 0))))


def build_sha256_arx_chunk_map(
    coordinate: Mapping[str, Any],
    *,
    chunk_size: int = 2,
) -> dict[str, Any]:
    """Build a chunked navigation map from a verified ARX coordinate."""
    # Math: M=(A,B) where A are anchor states and B are composed blocks between
    # adjacent anchors; each block is proven by forward and inverse endpoint equality.
    verification = verify_sha256_arx_coordinate(coordinate)
    if not verification["verified"]:
        raise ValueError("cannot chunk an unverified ARX coordinate")
    schedule = coordinate.get("schedule") if isinstance(coordinate.get("schedule"), Mapping) else {}
    domain = schedule.get("domain") if isinstance(schedule.get("domain"), Mapping) else {}
    min_cycle = int(domain.get("min_cycle", 0))
    max_cycle = int(domain.get("max_cycle", 0))
    layout = coordinate.get("register_layout", ())
    observed = coordinate.get("observed_snapshot_hex") if isinstance(coordinate.get("observed_snapshot_hex"), (list, tuple)) else ()
    words = unpack_snapshot_words(observed, layout)
    anchors = []
    for cycle in anchor_cycles(min_cycle=min_cycle, max_cycle=max_cycle, chunk_size=int(chunk_size)):
        state = [int(item) & MASK32 for item in words[cycle]]
        snapshot = pack_snapshot_words(state, layout)
        anchors.append(
            {
                "cycle": cycle,
                "state_vector": state,
                "snapshot_hex": snapshot.hex(),
                "snapshot_signature": digest_bytes(snapshot, size=16),
            }
        )
    by_cycle = {int(item["cycle"]): item for item in anchors}
    blocks = []
    for left, right in zip(anchors, anchors[1:]):
        start = int(left["cycle"])
        end = int(right["cycle"])
        forward = apply_arx_round_block(left["state_vector"], schedule=schedule, start_cycle=start, end_cycle=end)
        inverse = apply_arx_round_block(right["state_vector"], schedule=schedule, start_cycle=end, end_cycle=start)
        forward_match = list(forward["state_vector"]) == list(right["state_vector"])
        inverse_match = list(inverse["state_vector"]) == list(left["state_vector"])
        block = {
            "start_cycle": start,
            "end_cycle": end,
            "round_count": end - start,
            "start_snapshot_signature": left["snapshot_signature"],
            "end_snapshot_signature": right["snapshot_signature"],
            "forward_match": forward_match,
            "inverse_match": inverse_match,
            "schedule_slice": {
                "k_words": list(schedule.get("k_words", []))[start:end],
                "w_words": list(schedule.get("w_words", []))[start:end],
            },
        }
        block["block_digest"] = digest_payload(block, size=24)
        blocks.append(block)
    max_local_steps = max(
        min(abs(cycle - int(anchor["cycle"])) for anchor in anchors)
        for cycle in range(min_cycle, max_cycle + 1)
    )
    chunk_map: dict[str, Any] = {
        "schema": SCHEMA,
        "source_arx_coordinate_digest": coordinate.get("arx_coordinate_digest") or coordinate.get("coordinate_digest"),
        "program_id": coordinate.get("program_id"),
        "coordinate_axis": "cycle_count",
        "chunk_size": int(chunk_size),
        "domain": {"min_cycle": min_cycle, "max_cycle": max_cycle},
        "register_layout": list(layout),
        "schedule": schedule,
        "observed_snapshot_hex": list(observed),
        "anchors": anchors,
        "blocks": blocks,
        "block_count": len(blocks),
        "max_local_step_count": max_local_steps,
        "cost_model": {
            "direct_from_ground": "O(|target-ground|)",
            "chunked_from_nearest_anchor": "O(min_anchor |target-anchor|)",
            "current_max_local_steps": max_local_steps,
        },
        "proof": {
            "identity": "each block B_(a,b) equals composed ARX rounds and has verified inverse B_(b,a)",
            "block_forward_inverse_proven": all(item["forward_match"] and item["inverse_match"] for item in blocks),
            "proven": False,
        },
    }
    chunk_map["chunk_map_digest"] = digest_payload(_chunk_map_without_digest(chunk_map), size=32)
    if not by_cycle:
        raise ValueError("chunk map has no cycle anchors")
    return jsonable(chunk_map)


def navigate_sha256_arx_chunk_map(chunk_map: Mapping[str, Any], *, target_cycle: int) -> dict[str, Any]:
    """Navigate to a target cycle from the nearest verified anchor."""
    # Math: result = B_(a,t)(sigma_a), where a=argmin_anchor |t-a|.
    active = dict(chunk_map)
    verification = verify_sha256_arx_chunk_map(active, check_all_observed=False)
    if not verification["verified"]:
        raise ValueError("cannot navigate an unverified ARX chunk map")
    schedule = active.get("schedule") if isinstance(active.get("schedule"), Mapping) else {}
    domain = active.get("domain") if isinstance(active.get("domain"), Mapping) else {}
    target = int(target_cycle)
    if target < int(domain.get("min_cycle", 0)) or target > int(domain.get("max_cycle", 0)):
        raise ValueError("target_cycle is outside chunk-map domain")
    anchors = active.get("anchors") if isinstance(active.get("anchors"), list) else []
    anchor = _nearest_anchor([item for item in anchors if isinstance(item, Mapping)], target)
    read = apply_arx_round_block(
        anchor.get("state_vector", []),
        schedule=schedule,
        start_cycle=int(anchor.get("cycle", 0)),
        end_cycle=target,
    )
    layout = active.get("register_layout", ())
    snapshot = pack_snapshot_words(read["state_vector"], layout)
    observed = active.get("observed_snapshot_hex") if isinstance(active.get("observed_snapshot_hex"), (list, tuple)) else ()
    observed_match = None
    if 0 <= target < len(observed):
        observed_match = snapshot.hex() == str(observed[target])
    result = {
        "schema": "rai.chaotic_cpu_arx_chunk_map.navigation.v1",
        "source_chunk_map_digest": active.get("chunk_map_digest"),
        "target_cycle": target,
        "source_anchor_cycle": int(anchor.get("cycle", 0)),
        "navigation_step_count": int(read["step_count"]),
        "state_vector": read["state_vector"],
        "snapshot_hex": snapshot.hex(),
        "snapshot_signature": digest_bytes(snapshot, size=16),
        "observed_snapshot_match": observed_match,
        "proof": {
            "identity": "target state is nearest-anchor composed ARX block read",
            "observed_snapshot_match": observed_match,
            "proven": observed_match is not False,
        },
    }
    result["navigation_digest"] = digest_payload(result, size=32)
    return jsonable(result)


def verify_sha256_arx_chunk_map(
    chunk_map: Mapping[str, Any],
    *,
    check_all_observed: bool = True,
) -> dict[str, Any]:
    """Verify chunk-map digest, block endpoints, and optional observed reads."""
    # Math: verification checks H(M\H(M)), all adjacent block endpoint
    # equalities, and optionally forall t, nearest_anchor_read(t)=sigma_t.
    active = dict(chunk_map)
    expected_digest = digest_payload(_chunk_map_without_digest(active), size=32)
    digest_match = active.get("chunk_map_digest") == expected_digest
    schema_match = active.get("schema") == SCHEMA
    blocks = active.get("blocks") if isinstance(active.get("blocks"), list) else []
    block_proven = bool(blocks) and all(
        isinstance(item, Mapping) and bool(item.get("forward_match")) and bool(item.get("inverse_match"))
        for item in blocks
    )
    observed_results = []
    observed_verified = True
    if check_all_observed:
        observed = active.get("observed_snapshot_hex") if isinstance(active.get("observed_snapshot_hex"), (list, tuple)) else ()
        for cycle in range(len(observed)):
            read = navigate_sha256_arx_chunk_map(active, target_cycle=cycle)
            observed_results.append(
                {
                    "cycle": cycle,
                    "match": bool(read.get("observed_snapshot_match")),
                    "source_anchor_cycle": read.get("source_anchor_cycle"),
                    "navigation_step_count": read.get("navigation_step_count"),
                }
            )
        observed_verified = bool(observed_results) and all(item["match"] for item in observed_results)
    verified = bool(schema_match and digest_match and block_proven and observed_verified)
    return {
        "schema": "rai.chaotic_cpu_arx_chunk_map.verify.v1",
        "verified": verified,
        "schema_match": schema_match,
        "chunk_map_digest_match": digest_match,
        "block_forward_inverse_proven": block_proven,
        "observed_navigation_verified": observed_verified,
        "observed_results": observed_results[:16],
        "expected_chunk_map_digest": expected_digest,
    }


def write_chaotic_cpu_arx_chunk_map(
    state_root: Path,
    *,
    rounds: int = 10,
    ground_cycle: int = 4,
    chunk_size: int = 2,
    source_arx_basis_digest: str = "",
) -> dict[str, Any]:
    """Generate, write, verify, and index a chunked ARX navigation map."""
    # Math: this writes M=(anchors, blocks) where every block is a composed
    # ARX operator with verified inverse endpoint equality.
    root = Path(state_root).resolve()
    snapshots, layout = sha256_round_trace(rounds=rounds)
    coordinate = build_sha256_arx_coordinate(
        snapshots=snapshots,
        register_layout=layout,
        ground_cycle=int(ground_cycle),
        source_arx_basis_digest=str(source_arx_basis_digest),
        metadata={"rounds": int(rounds), "coordinate": "sha256_arx_round_navigation"},
    )
    chunk_map = build_sha256_arx_chunk_map(coordinate, chunk_size=int(chunk_size))
    verification = verify_sha256_arx_chunk_map(chunk_map)
    checks = [
        navigate_sha256_arx_chunk_map(chunk_map, target_cycle=cycle)
        for cycle in sorted({0, int(ground_cycle), int(rounds), min(int(rounds), int(chunk_size) + 1)})
    ]
    out_dir = root / "vl_curriculum"
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / "chaotic_cpu_arx_chunk_map.json"
    chunk_map["verification"] = verification
    chunk_map["navigation_checks"] = checks
    chunk_map["manifest_path"] = str(path)
    chunk_map["passed"] = bool(verification["verified"] and all(item["proof"]["proven"] for item in checks))
    path.write_text(json.dumps(jsonable(chunk_map), indent=2, sort_keys=True), encoding="utf-8")
    store = store_coordinate_artifact(
        root,
        chunk_map,
        family="chaotic_cpu_arx_chunk_map",
        source="rai.chaotic_arx_chunk_map.write_chaotic_cpu_arx_chunk_map",
        verified=bool(chunk_map["passed"]),
    )
    index_verification = verify_coordinate_memory_index(root)
    chunk_map["chunk_map_store"] = store
    chunk_map["index_verification"] = index_verification
    chunk_map["passed"] = bool(chunk_map["passed"] and index_verification["verified"])
    path.write_text(json.dumps(jsonable(chunk_map), indent=2, sort_keys=True), encoding="utf-8")
    return chunk_map


__all__ = [
    "SCHEMA",
    "anchor_cycles",
    "apply_arx_round_block",
    "build_sha256_arx_chunk_map",
    "navigate_sha256_arx_chunk_map",
    "verify_sha256_arx_chunk_map",
    "write_chaotic_cpu_arx_chunk_map",
]
