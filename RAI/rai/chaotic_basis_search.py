"""Basis search over Chaotic CPU fallback lanes.

Lane-wise recurrence can fail even when the deterministic system still has a
simple law in a richer geometry. SHA-style register shifts are the immediate
case: B(t+1)=A(t), C(t+1)=B(t), and so on. This module searches the observed
boundary trace for exact cross-lane laws before proposing harder ARX bases.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Mapping, Sequence

from rai.chaotic_boundary_curriculum import sha256_round_trace
from rai.chaotic_cpu_coordinate import (
    build_chaotic_cpu_coordinate,
    unpack_snapshot_words,
    verify_chaotic_cpu_coordinate,
)
from rai.coordinate_memory import store_coordinate_artifact, verify_coordinate_memory_index
from rai.ground_transform_receipt import digest_payload, jsonable


SCHEMA = "rai.chaotic_cpu_basis_search.v1"


def _register_name(layout: Sequence[Mapping[str, Any]], lane_index: int) -> str:
    """Return the register name for a lane."""
    # Math: lane index projects the product state prod_i R_i onto component i.
    if 0 <= int(lane_index) < len(layout):
        return str(layout[int(lane_index)].get("name", f"lane_{lane_index}"))
    return f"lane_{lane_index}"


def _fallback_lane_indices(coordinate: Mapping[str, Any]) -> list[int]:
    """Return fallback lane indices from a Chaotic CPU coordinate."""
    # Math: fallback lanes are components not covered by the current direct
    # product of one-dimensional laws.
    metrics = coordinate.get("chaotic_metrics", {})
    lanes = []
    for item in metrics.get("lane_metrics", []):
        if isinstance(item, Mapping) and not bool(item.get("proven", False)):
            lanes.append(int(item.get("lane_index", -1)))
    return [idx for idx in lanes if idx >= 0]


def discover_cross_lane_copy_laws(
    coordinate: Mapping[str, Any],
    snapshots: Sequence[bytes | bytearray | str],
) -> list[dict[str, Any]]:
    """Find exact laws target(t+1)=source(t) among fallback lanes."""
    # Math: for each fallback target j and source i, test universal equality
    # x_j(t+1)=x_i(t) over all observed transitions.
    verification = verify_chaotic_cpu_coordinate(coordinate)
    if not verification["verified"]:
        raise ValueError("cannot search basis for an unverified Chaotic CPU coordinate")
    layout = tuple(coordinate.get("register_layout", ()))
    words = unpack_snapshot_words(snapshots, layout)
    if len(words) < 2:
        raise ValueError("basis search requires at least two snapshots")
    fallback = set(_fallback_lane_indices(coordinate))
    laws: list[dict[str, Any]] = []
    for target_idx in sorted(fallback):
        target_width = int(layout[target_idx].get("width", 32))
        target_modulus = 1 << target_width
        best: dict[str, Any] | None = None
        for source_idx in range(len(layout)):
            source_width = int(layout[source_idx].get("width", 32))
            if source_width != target_width:
                continue
            matches = 0
            total = len(words) - 1
            for cycle in range(total):
                lhs = int(words[cycle + 1][target_idx]) % target_modulus
                rhs = int(words[cycle][source_idx]) % target_modulus
                matches += int(lhs == rhs)
            match_rate = matches / float(total)
            if best is None or match_rate > float(best["match_rate"]):
                best = {
                    "basis_kind": "cross_lane_copy",
                    "target_lane_index": target_idx,
                    "target_register": _register_name(layout, target_idx),
                    "source_lane_index": source_idx,
                    "source_register": _register_name(layout, source_idx),
                    "formula": "x_target(t+1)=x_source(t)",
                    "match_count": matches,
                    "sample_count": total,
                    "match_rate": match_rate,
                    "proven": matches == total,
                }
        if best is not None and bool(best["proven"]):
            laws.append(best)
    return laws


def build_chaotic_cpu_basis_search(
    *,
    coordinate: Mapping[str, Any],
    snapshots: Sequence[bytes | bytearray | str],
) -> dict[str, Any]:
    """Build a basis-search receipt for one Chaotic CPU trace."""
    # Math: recovered_ratio=(proven_lane_count + exact cross-lane laws)/lanes,
    # measuring how much of the state becomes law-bearing after lifting basis.
    verification = verify_chaotic_cpu_coordinate(coordinate)
    if not verification["verified"]:
        raise ValueError("cannot build basis search from an unverified coordinate")
    metrics = coordinate.get("chaotic_metrics", {})
    lane_count = int(metrics.get("lane_count", 0))
    proven_lane_count = int(metrics.get("proven_lane_count", 0))
    fallback = _fallback_lane_indices(coordinate)
    cross_lane = discover_cross_lane_copy_laws(coordinate, snapshots)
    recovered_targets = {int(item["target_lane_index"]) for item in cross_lane if item.get("proven")}
    unresolved = [idx for idx in fallback if idx not in recovered_targets]
    layout = tuple(coordinate.get("register_layout", ()))
    unresolved_lanes = [
        {
            "lane_index": idx,
            "register": _register_name(layout, idx),
            "suggested_next_basis": [
                "ARX decomposition over add/rotate/xor",
                "GF(2) affine lift with carry features",
                "wider trace-window recurrence",
            ],
        }
        for idx in unresolved
    ]
    expanded_proven = proven_lane_count + len(recovered_targets)
    search: dict[str, Any] = {
        "schema": SCHEMA,
        "source_coordinate_digest": coordinate.get("coordinate_digest"),
        "program_id": coordinate.get("program_id"),
        "lane_count": lane_count,
        "prior_proven_lane_count": proven_lane_count,
        "prior_fallback_lane_count": len(fallback),
        "cross_lane_laws": cross_lane,
        "cross_lane_law_count": len(cross_lane),
        "recovered_fallback_lane_count": len(recovered_targets),
        "unresolved_fallback_lane_count": len(unresolved),
        "unresolved_fallback_lanes": unresolved_lanes,
        "prior_global_law_lane_ratio": (proven_lane_count / float(lane_count)) if lane_count else 0.0,
        "expanded_law_lane_ratio": (expanded_proven / float(lane_count)) if lane_count else 0.0,
        "proof": {
            "identity": "exact cross-lane law verifies x_target(t+1)=x_source(t) for every observed transition",
            "all_cross_lane_laws_exact": all(bool(item.get("proven")) for item in cross_lane),
            "proven": bool(cross_lane and all(bool(item.get("proven")) for item in cross_lane)),
        },
        "basis_recommendation": {
            "promote": "cross_lane_copy",
            "remaining": "search ARX/GF(2)-carry/wider-window bases for unresolved lanes",
        },
    }
    search["basis_search_digest"] = digest_payload({k: v for k, v in search.items() if k != "basis_search_digest"}, size=32)
    return search


def write_chaotic_cpu_basis_search(
    state_root: Path,
    *,
    rounds: int = 10,
    timestamp: int = 4,
) -> dict[str, Any]:
    """Generate, write, and index a Chaotic CPU basis-search receipt."""
    # Math: the trace and coordinate define a finite equality search over
    # target/source lane pairs; exact matches become candidate basis laws.
    root = Path(state_root).resolve()
    snapshots, layout = sha256_round_trace(rounds=rounds)
    coordinate = build_chaotic_cpu_coordinate(
        substrate_id="byte_channel.chaotic_cpu.sha256_basis_search",
        snapshots=snapshots,
        register_layout=layout,
        timestamp=int(timestamp),
        program_id="sha256_round_basis_search",
        metadata={"rounds": int(rounds), "basis_search": "cross_lane_copy"},
    )
    coordinate_verification = verify_chaotic_cpu_coordinate(coordinate)
    coordinate_store = store_coordinate_artifact(
        root,
        coordinate,
        family="chaotic_cpu",
        source="Chaotic CPU/chaotic_cpu_emulator.py",
        verified=bool(coordinate_verification["verified"]),
    )
    search = build_chaotic_cpu_basis_search(coordinate=coordinate, snapshots=snapshots)
    search["coordinate_store"] = coordinate_store
    out_dir = root / "vl_curriculum"
    out_dir.mkdir(parents=True, exist_ok=True)
    search_path = out_dir / "chaotic_cpu_basis_search.json"
    search["manifest_path"] = str(search_path)
    search_path.write_text(json.dumps(jsonable(search), indent=2, sort_keys=True), encoding="utf-8")
    store = store_coordinate_artifact(
        root,
        search,
        family="chaotic_cpu_basis_search",
        source="rai.chaotic_basis_search.write_chaotic_cpu_basis_search",
        verified=bool(search.get("proof", {}).get("proven")),
    )
    index_verification = verify_coordinate_memory_index(root)
    search["basis_search_store"] = store
    search["index_verification"] = index_verification
    search["passed"] = bool(
        coordinate_verification["verified"]
        and search.get("proof", {}).get("proven")
        and index_verification["verified"]
        and int(search.get("recovered_fallback_lane_count", 0)) > 0
    )
    search_path.write_text(json.dumps(jsonable(search), indent=2, sort_keys=True), encoding="utf-8")
    return search


__all__ = [
    "SCHEMA",
    "build_chaotic_cpu_basis_search",
    "discover_cross_lane_copy_laws",
    "write_chaotic_cpu_basis_search",
]
