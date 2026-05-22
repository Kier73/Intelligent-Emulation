"""Recoverable coordinates for deterministic CPUs running chaotic programs.

The coordinate separates two facts that are easy to blur:

    1. A deterministic CPU trace is always addressable at an observed time.
    2. A future state is only navigable when the fitted lane law is proven.

This makes chaos useful without pretending it has been solved. The timestamp is
the ground key, the packed register snapshot is the byte signature, and each
register lane reports whether it admits a closed recurrence over Z/(2^w)Z.
"""

from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
from typing import Any, Mapping, Sequence

from rai.byte_state_coordinate import (
    ByteLaneLaw,
    build_byte_state_coordinate,
    navigate_byte_state_coordinate,
    verify_byte_state_coordinate,
)
from rai.ground_transform_receipt import digest_payload, jsonable


SCHEMA = "rai.chaotic_cpu_coordinate.v1"


def digest_bytes(value: bytes, *, size: int = 24) -> str:
    """Digest a concrete CPU snapshot."""
    # Math: BLAKE2b maps b in {0..255}^n to a compact finite address.
    return hashlib.blake2b(bytes(value), digest_size=size).hexdigest()


def canonical_json(value: Any) -> str:
    """Return the canonical JSON grammar used by wrapper digests."""
    # Math: J(x)=JSON(pi(x), sorted keys, compact separators) makes the digest
    # invariant under Python dictionary insertion order.
    return json.dumps(jsonable(value), sort_keys=True, separators=(",", ":"), ensure_ascii=True, default=repr)


def _coordinate_without_digest(coordinate: Mapping[str, Any]) -> dict[str, Any]:
    """Remove the self-referential digest field before hashing."""
    # Math: digest(x without digest(x)) avoids requiring a cryptographic fixed point.
    return {str(key): value for key, value in coordinate.items() if str(key) != "coordinate_digest"}


def _extended_gcd(a: int, b: int) -> tuple[int, int, int]:
    """Return Bezout coefficients for integers a and b."""
    # Math: Euclid's recurrence gives g,x,y with ax+by=g=gcd(a,b).
    old_r, r = abs(int(a)), abs(int(b))
    old_s, s = 1, 0
    old_t, t = 0, 1
    while r:
        q = old_r // r
        old_r, r = r, old_r - q * r
        old_s, s = s, old_s - q * s
        old_t, t = t, old_t - q * t
    if a < 0:
        old_s = -old_s
    if b < 0:
        old_t = -old_t
    return old_r, old_s, old_t


def _mod_inverse(value: int, modulus: int) -> int | None:
    """Return value^-1 modulo modulus when it exists."""
    # Math: a unit in Z/mZ has gcd(a,m)=1; Bezout gives ax+my=1, so ax=1 mod m.
    g, x, _ = _extended_gcd(int(value) % int(modulus), int(modulus))
    if g != 1:
        return None
    return x % int(modulus)


def _estimate_window_key(a0: int, a1: int, a2: int, a3: int, modulus: int) -> tuple[int, int] | None:
    """Estimate a second-order homogeneous key from four residues."""
    # Math: solve [a1 a0; a2 a1][c1;c2]=[a2;a3] over Z/mZ with Cramer's rule.
    m = int(modulus)
    values = [int(a0) % m, int(a1) % m, int(a2) % m, int(a3) % m]
    if values[0] == values[1] == values[2] == values[3]:
        return 1, 0
    d01 = (values[1] - values[0]) % m
    d12 = (values[2] - values[1]) % m
    d23 = (values[3] - values[2]) % m
    if d01 == d12 == d23:
        return 2 % m, (m - 1) % m
    det = (values[1] * values[1] - values[0] * values[2]) % m
    inv_det = _mod_inverse(det, m)
    if inv_det is None:
        return None
    c1 = ((values[1] * values[2] - values[0] * values[3]) * inv_det) % m
    c2 = ((values[1] * values[3] - values[2] * values[2]) * inv_det) % m
    return c1, c2


def _recurrence_matches(values: Sequence[int], c1: int, c2: int, modulus: int) -> bool:
    """Return whether x_t=c1*x_(t-1)+c2*x_(t-2) holds for all observations."""
    # Math: exactness is universal quantification over the observed finite trace.
    m = int(modulus)
    observed = [int(item) % m for item in values]
    for idx in range(2, len(observed)):
        expected = (int(c1) * observed[idx - 1] + int(c2) * observed[idx - 2]) % m
        if expected != observed[idx]:
            return False
    return True


def _bit_entropy(value: int, width: int) -> float:
    """Return the binary Shannon entropy of one fixed-width word."""
    # Math: H_2(p)=-p log2(p)-(1-p)log2(1-p), where p=popcount(x)/w.
    w = int(width)
    if w <= 0:
        raise ValueError("width must be positive")
    p1 = (int(value).bit_count() / float(w))
    if p1 <= 0.0 or p1 >= 1.0:
        return 0.0
    p0 = 1.0 - p1
    return -(p0 * math.log2(p0) + p1 * math.log2(p1))


def _mean_transition_entropy(values: Sequence[int], width: int, modulus: int) -> float:
    """Return the mean entropy of modular first differences."""
    # Math: H_path=(1/(n-1))*sum_t H_2((x_(t+1)-x_t) mod m).
    if len(values) < 2:
        return 0.0
    m = int(modulus)
    entropies = [
        _bit_entropy((int(values[idx + 1]) - int(values[idx])) % m, int(width))
        for idx in range(len(values) - 1)
    ]
    return sum(entropies) / len(entropies)


def _local_groundable_window_ratio(values: Sequence[int], width: int) -> tuple[float, int, int]:
    """Measure how often four-point windows admit a local recurrence key."""
    # Math: rho_J=(number of windows with a Cramer/arithmetic key)/(n-3).
    if len(values) < 4:
        return 0.0, 0, 0
    m = 1 << int(width)
    hits = 0
    total = len(values) - 3
    for idx in range(total):
        if _estimate_window_key(values[idx], values[idx + 1], values[idx + 2], values[idx + 3], m) is not None:
            hits += 1
    return hits / float(total), hits, total


def _normalize_register_layout(register_layout: Sequence[tuple[str, int] | Mapping[str, Any]]) -> tuple[dict[str, Any], ...]:
    """Normalize CPU register names and widths into a finite product layout."""
    # Math: the CPU state space is prod_i Z/(2^w_i)Z; layout fixes product order.
    if not register_layout:
        raise ValueError("register_layout must contain at least one register")
    out: list[dict[str, Any]] = []
    for idx, item in enumerate(register_layout):
        if isinstance(item, Mapping):
            name = str(item.get("name", f"lane_{idx}"))
            width = int(item.get("width", 32))
        else:
            name = str(item[0])
            width = int(item[1])
        if width <= 0 or width % 8 != 0:
            raise ValueError("register widths must be positive byte-aligned bit widths")
        out.append({"index": idx, "name": name, "width": width, "modulus": 1 << width})
    return tuple(out)


def unpack_snapshot_words(
    snapshots: Sequence[bytes | bytearray | str],
    register_layout: Sequence[tuple[str, int] | Mapping[str, Any]],
) -> list[list[int]]:
    """Unpack big-endian CPU snapshots into register-word vectors."""
    # Math: each snapshot is the product coordinate (x_0,...,x_k), with
    # x_i in Z/(2^w_i)Z and byte length w_i/8.
    layout = _normalize_register_layout(register_layout)
    expected_bytes = sum(int(item["width"]) // 8 for item in layout)
    unpacked: list[list[int]] = []
    for snapshot in snapshots:
        raw = bytes.fromhex(snapshot) if isinstance(snapshot, str) else bytes(snapshot)
        if len(raw) != expected_bytes:
            raise ValueError(f"snapshot has {len(raw)} bytes; layout expects {expected_bytes}")
        offset = 0
        words = []
        for reg in layout:
            width_bytes = int(reg["width"]) // 8
            chunk = raw[offset : offset + width_bytes]
            words.append(int.from_bytes(chunk, byteorder="big") % int(reg["modulus"]))
            offset += width_bytes
        unpacked.append(words)
    if not unpacked:
        raise ValueError("at least one snapshot is required")
    return unpacked


def pack_snapshot_words(
    words: Sequence[int],
    register_layout: Sequence[tuple[str, int] | Mapping[str, Any]],
) -> bytes:
    """Pack register-word vectors into the Chaotic CPU big-endian snapshot form."""
    # Math: serialize prod_i Z/(2^w_i)Z by canonical big-endian representatives.
    layout = _normalize_register_layout(register_layout)
    if len(words) != len(layout):
        raise ValueError("word count does not match register layout")
    chunks = []
    for value, reg in zip(words, layout):
        width_bytes = int(reg["width"]) // 8
        chunks.append((int(value) % int(reg["modulus"])).to_bytes(width_bytes, "big"))
    return b"".join(chunks)


def fit_word_lane_law(
    values: Sequence[int],
    *,
    lane_index: int,
    width: int,
) -> ByteLaneLaw:
    """Fit one register lane as an exact law or honest fallback."""
    # Math: try constants, arithmetic recurrence x_t=2x_(t-1)-x_(t-2),
    # then homogeneous second-order recurrences over Z/(2^w)Z; otherwise keep
    # the observed finite orbit without claiming extrapolative proof.
    if not values:
        raise ValueError("values must not be empty")
    m = 1 << int(width)
    observed = tuple(int(item) % m for item in values)
    if len(set(observed)) == 1:
        return ByteLaneLaw(
            lane_index=int(lane_index),
            modulus=m,
            model_kind="constant",
            coefficients=(1,),
            initial_conditions=(observed[0],),
            observed_values=observed,
            match_rate=1.0,
        )
    if len(observed) >= 3:
        diffs = [((observed[idx + 1] - observed[idx]) % m) for idx in range(len(observed) - 1)]
        if len(set(diffs)) == 1:
            return ByteLaneLaw(
                lane_index=int(lane_index),
                modulus=m,
                model_kind="recurrence",
                coefficients=(2 % m, (m - 1) % m),
                initial_conditions=observed[:2],
                observed_values=observed,
                match_rate=1.0,
            )
    if len(observed) >= 4:
        for idx in range(len(observed) - 3):
            key = _estimate_window_key(observed[idx], observed[idx + 1], observed[idx + 2], observed[idx + 3], m)
            if key is None:
                continue
            c1, c2 = key
            if _recurrence_matches(observed, c1, c2, m):
                return ByteLaneLaw(
                    lane_index=int(lane_index),
                    modulus=m,
                    model_kind="recurrence",
                    coefficients=(c1, c2),
                    initial_conditions=observed[:2],
                    observed_values=observed,
                    match_rate=1.0,
                )
    return ByteLaneLaw(
        lane_index=int(lane_index),
        modulus=m,
        model_kind="fallback_last_observed",
        observed_values=observed,
        match_rate=0.0,
    )


def lane_laws_from_snapshots(
    snapshots: Sequence[bytes | bytearray | str],
    register_layout: Sequence[tuple[str, int] | Mapping[str, Any]],
) -> tuple[ByteLaneLaw, ...]:
    """Fit all CPU register lanes from a deterministic snapshot trace."""
    # Math: fitting is lane-wise over prod_i Z/(2^w_i)Z, so the state law is
    # the direct product L=(L_0,...,L_k).
    layout = _normalize_register_layout(register_layout)
    words_by_time = unpack_snapshot_words(snapshots, layout)
    laws = []
    for lane_idx, reg in enumerate(layout):
        values = [row[lane_idx] for row in words_by_time]
        laws.append(fit_word_lane_law(values, lane_index=lane_idx, width=int(reg["width"])))
    return tuple(laws)


def chaotic_trace_metrics(
    snapshots: Sequence[bytes | bytearray | str],
    register_layout: Sequence[tuple[str, int] | Mapping[str, Any]],
    lane_laws: Sequence[ByteLaneLaw | Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    """Compute trace-level chaos and recoverability metrics."""
    # Math: global recoverability is proven_lanes/lanes; local Jenga density is
    # mean_i rho_J(i); entropy uses Shannon bit entropy on states and deltas.
    layout = _normalize_register_layout(register_layout)
    words_by_time = unpack_snapshot_words(snapshots, layout)
    laws = tuple(
        law if isinstance(law, ByteLaneLaw) else ByteLaneLaw.from_mapping(law)
        for law in (lane_laws or lane_laws_from_snapshots(snapshots, layout))
    )
    lane_metrics = []
    for lane_idx, reg in enumerate(layout):
        values = [row[lane_idx] for row in words_by_time]
        rho, hits, total = _local_groundable_window_ratio(values, int(reg["width"]))
        state_entropy = sum(_bit_entropy(value, int(reg["width"])) for value in values) / len(values)
        transition_entropy = _mean_transition_entropy(values, int(reg["width"]), int(reg["modulus"]))
        law = laws[lane_idx]
        lane_metrics.append(
            {
                "lane_index": lane_idx,
                "register": reg["name"],
                "width": int(reg["width"]),
                "model_kind": law.model_kind,
                "proven": bool(law.is_proven_law),
                "local_groundable_window_ratio": rho,
                "local_groundable_windows": hits,
                "local_window_count": total,
                "mean_state_entropy": state_entropy,
                "mean_transition_entropy": transition_entropy,
            }
        )
    lane_count = len(lane_metrics)
    proven_lane_count = sum(1 for item in lane_metrics if item["proven"])
    return {
        "lane_count": lane_count,
        "proven_lane_count": proven_lane_count,
        "fallback_lane_count": lane_count - proven_lane_count,
        "global_law_lane_ratio": proven_lane_count / float(lane_count),
        "mean_local_groundable_window_ratio": sum(item["local_groundable_window_ratio"] for item in lane_metrics)
        / float(lane_count),
        "mean_state_entropy": sum(item["mean_state_entropy"] for item in lane_metrics) / float(lane_count),
        "mean_transition_entropy": sum(item["mean_transition_entropy"] for item in lane_metrics) / float(lane_count),
        "lane_metrics": lane_metrics,
    }


def build_chaotic_cpu_coordinate(
    *,
    substrate_id: str,
    snapshots: Sequence[bytes | bytearray | str],
    register_layout: Sequence[tuple[str, int] | Mapping[str, Any]],
    timestamp: int | None = None,
    program_id: str = "chaotic_cpu_program",
    source_digest: str = "",
    metadata: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Build an addressable coordinate for a deterministic CPU trace."""
    # Math: for observed time g, sigma_g is the register product state. The
    # wrapper stores sigma_g plus lane laws L_i; forward proof exists iff every
    # L_i is a proven recurrence/cycle/constant law.
    layout = _normalize_register_layout(register_layout)
    words_by_time = unpack_snapshot_words(snapshots, layout)
    g = len(words_by_time) - 1 if timestamp is None else int(timestamp)
    if g < 0 or g >= len(words_by_time):
        raise ValueError("timestamp must address an observed snapshot")
    laws = lane_laws_from_snapshots(snapshots, layout)
    metrics = chaotic_trace_metrics(snapshots, layout, laws)
    observed_state = list(words_by_time[g])
    observed_snapshot = pack_snapshot_words(observed_state, layout)
    trace_hex = [
        (bytes.fromhex(item) if isinstance(item, str) else bytes(item)).hex()
        for item in snapshots
    ]
    byte_coordinate = build_byte_state_coordinate(
        substrate_id=f"chaotic_cpu.{substrate_id}",
        lane_laws=laws,
        timestamp=g,
        algebra_basis={
            "kind": "direct_product",
            "rings": [f"Z/(2^{int(reg['width'])})Z" for reg in layout],
            "coordinate_axis": "cycle_count",
            "register_order": [str(reg["name"]) for reg in layout],
        },
        source_digest=source_digest or digest_payload({"snapshots": trace_hex, "register_layout": layout}, size=24),
        coherence={
            "global_law_lane_ratio": metrics["global_law_lane_ratio"],
            "mean_local_groundable_window_ratio": metrics["mean_local_groundable_window_ratio"],
            "mean_transition_entropy": metrics["mean_transition_entropy"],
            "all_lanes_recoverable": metrics["fallback_lane_count"] == 0,
        },
        metadata={
            "program_id": program_id,
            "coordinate_axis": "cycle_count",
            "snapshot_count": len(words_by_time),
            **dict(metadata or {}),
        },
    )
    byte_verification = verify_byte_state_coordinate(byte_coordinate)
    observed_match = observed_state == list(byte_coordinate.get("state_vector", []))
    fallback_lanes = [
        {
            "lane_index": item["lane_index"],
            "register": item["register"],
            "model_kind": item["model_kind"],
            "mean_transition_entropy": item["mean_transition_entropy"],
        }
        for item in metrics["lane_metrics"]
        if not item["proven"]
    ]
    coordinate: dict[str, Any] = {
        "schema": SCHEMA,
        "substrate_id": str(substrate_id),
        "program_id": str(program_id),
        "coordinate_axis": "cycle_count",
        "timestamp": g,
        "register_layout": list(layout),
        "snapshot_count": len(words_by_time),
        "observed_state_vector": observed_state,
        "observed_snapshot_hex": observed_snapshot.hex(),
        "observed_snapshot_signature": digest_bytes(observed_snapshot, size=16),
        "trace_digest": digest_payload({"snapshots": trace_hex, "register_layout": layout}, size=24),
        "byte_state_coordinate": byte_coordinate,
        "chaotic_metrics": metrics,
        "chaos_boundary": {
            "fallback_lane_count": metrics["fallback_lane_count"],
            "fallback_lanes": fallback_lanes,
            "interpretation": "timestamped trace is addressable; extrapolation is proven only for non-fallback lanes",
        },
        "proof": {
            "identity": "sigma_g=(register_0(g),...,register_n(g)); forward proof requires every lane law L_i to be exact",
            "byte_coordinate_verified": bool(byte_verification["verified"]),
            "observed_state_match": bool(observed_match),
            "proven_forward": bool(byte_coordinate.get("proof", {}).get("proven")),
            "proven": bool(byte_verification["verified"] and observed_match),
        },
        "procedural_memory": {
            "definition": "M(trace,g,L)={observed sigma_t plus proven L_i(t) where available}",
            "time_as_key": "cycle_count g selects the coherent finite state inside a deterministic but possibly chaotic trace",
        },
        "metadata": dict(metadata or {}),
    }
    coordinate["coordinate_digest"] = digest_payload(_coordinate_without_digest(coordinate), size=32)
    return coordinate


def verify_chaotic_cpu_coordinate(coordinate: Mapping[str, Any]) -> dict[str, Any]:
    """Verify a Chaotic CPU coordinate wrapper and its inner byte coordinate."""
    # Math: replay inner lane laws at g, repack sigma_g as big-endian CPU bytes,
    # then compare wrapper digest and observed finite state.
    active = dict(coordinate)
    layout = _normalize_register_layout(active.get("register_layout", ()))
    byte_coordinate = active.get("byte_state_coordinate", {})
    byte_verification = verify_byte_state_coordinate(byte_coordinate)
    observed_state = [int(item) for item in active.get("observed_state_vector", [])]
    inner_state = [int(item) for item in byte_coordinate.get("state_vector", [])]
    expected_snapshot_hex = pack_snapshot_words(observed_state, layout).hex() if observed_state else ""
    expected_coordinate_digest = digest_payload(_coordinate_without_digest(active), size=32)
    observed_state_match = observed_state == inner_state
    observed_snapshot_match = str(active.get("observed_snapshot_hex", "")) == expected_snapshot_hex
    coordinate_digest_match = active.get("coordinate_digest") == expected_coordinate_digest
    verified = (
        active.get("schema") == SCHEMA
        and byte_verification["verified"]
        and observed_state_match
        and observed_snapshot_match
        and coordinate_digest_match
    )
    return {
        "schema": "rai.chaotic_cpu_coordinate.verify.v1",
        "verified": bool(verified),
        "schema_match": active.get("schema") == SCHEMA,
        "byte_coordinate_verified": bool(byte_verification["verified"]),
        "observed_state_match": bool(observed_state_match),
        "observed_snapshot_match": bool(observed_snapshot_match),
        "coordinate_digest_match": bool(coordinate_digest_match),
        "expected_observed_snapshot_hex": expected_snapshot_hex,
        "expected_coordinate_digest": expected_coordinate_digest,
        "byte_verification": byte_verification,
    }


def navigate_chaotic_cpu_coordinate(
    coordinate: Mapping[str, Any],
    *,
    target_cycle: int,
    expected_snapshot: bytes | bytearray | str | None = None,
    expected_state_vector: Sequence[int] | None = None,
) -> dict[str, Any]:
    """Navigate a Chaotic CPU coordinate to a target cycle."""
    # Math: navigation delegates to the direct-product lane read L_i(t). The
    # result is marked proven only when every lane proof is non-fallback.
    active = dict(coordinate)
    verification = verify_chaotic_cpu_coordinate(active)
    if not verification["verified"]:
        raise ValueError("cannot navigate an unverified Chaotic CPU coordinate")
    layout = _normalize_register_layout(active.get("register_layout", ()))
    read = navigate_byte_state_coordinate(active["byte_state_coordinate"], target_timestamp=int(target_cycle))
    snapshot = pack_snapshot_words(read["result_state_vector"], layout)
    expected_snapshot_match = None
    if expected_snapshot is not None:
        expected_raw = bytes.fromhex(expected_snapshot) if isinstance(expected_snapshot, str) else bytes(expected_snapshot)
        expected_snapshot_match = expected_raw == snapshot
    expected_state_match = None
    if expected_state_vector is not None:
        expected_state_match = [int(item) for item in expected_state_vector] == list(read["result_state_vector"])
    proven = bool(
        read.get("proof", {}).get("proven")
        and expected_snapshot_match is not False
        and expected_state_match is not False
    )
    result = {
        "schema": "rai.chaotic_cpu_coordinate.navigation.v1",
        "source_coordinate_digest": active.get("coordinate_digest"),
        "program_id": active.get("program_id"),
        "coordinate_axis": "cycle_count",
        "source_cycle": int(active.get("timestamp", 0)),
        "target_cycle": int(target_cycle),
        "state_vector": read["result_state_vector"],
        "snapshot_hex": snapshot.hex(),
        "snapshot_signature": digest_bytes(snapshot, size=16),
        "byte_navigation": read,
        "expected_snapshot_match": expected_snapshot_match,
        "expected_state_match": expected_state_match,
        "proof": {
            "identity": "target snapshot equals packed direct-product lane read at cycle t",
            "byte_navigation_proven": bool(read.get("proof", {}).get("proven")),
            "expected_snapshot_match": expected_snapshot_match,
            "expected_state_match": expected_state_match,
            "proven": proven,
        },
    }
    result["navigation_digest"] = digest_payload(result, size=32)
    return result


def save_chaotic_cpu_coordinate(path: Path, coordinate: Mapping[str, Any]) -> None:
    """Persist a Chaotic CPU coordinate as canonical JSON."""
    # Math: persistence stores finite proof data; verification recomputes all digests.
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(jsonable(coordinate), indent=2, sort_keys=True), encoding="utf-8")


def load_chaotic_cpu_coordinate(path: Path) -> dict[str, Any]:
    """Load a persisted Chaotic CPU coordinate from JSON."""
    # Math: JSON decoding restores the finite coordinate for deterministic replay.
    return json.loads(path.read_text(encoding="utf-8"))


__all__ = [
    "SCHEMA",
    "build_chaotic_cpu_coordinate",
    "canonical_json",
    "chaotic_trace_metrics",
    "digest_bytes",
    "fit_word_lane_law",
    "lane_laws_from_snapshots",
    "load_chaotic_cpu_coordinate",
    "navigate_chaotic_cpu_coordinate",
    "pack_snapshot_words",
    "save_chaotic_cpu_coordinate",
    "unpack_snapshot_words",
    "verify_chaotic_cpu_coordinate",
]
