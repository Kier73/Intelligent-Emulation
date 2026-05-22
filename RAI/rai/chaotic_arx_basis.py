"""Carry-aware ARX basis proof for Chaotic CPU SHA-style lanes.

The lane-wise recurrence basis left registers A and E unresolved. That is not
evidence of lawlessness; the SHA round law lives in a mixed basis of rotations,
XOR, Boolean choice/majority, and addition modulo 2^32. This module verifies
that richer basis exactly predicts those lanes across the observed trace.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Mapping, Sequence

from rai.chaotic_boundary_curriculum import sha256_round_trace
from rai.chaotic_cpu_coordinate import (
    build_chaotic_cpu_coordinate,
    digest_bytes,
    pack_snapshot_words,
    unpack_snapshot_words,
    verify_chaotic_cpu_coordinate,
)
from rai.coordinate_memory import store_coordinate_artifact, verify_coordinate_memory_index
from rai.ground_transform_receipt import digest_payload, jsonable


SCHEMA = "rai.chaotic_cpu_arx_basis.v1"
COORDINATE_SCHEMA = "rai.chaotic_cpu_arx_coordinate.v1"
MASK32 = (1 << 32) - 1
SHA256_K0_9 = (
    0x428A2F98,
    0x71374491,
    0xB5C0FBCF,
    0xE9B5DBA5,
    0x3956C25B,
    0x59F111F1,
    0x923F82A4,
    0xAB1C5ED5,
    0xD807AA98,
    0x12835B01,
)


def rotr32(value: int, count: int) -> int:
    """Rotate a 32-bit word right."""
    # Math: ROTR_n(x)=(x>>n) OR (x<<(32-n)) in GF(2)^32 bit coordinates.
    n = int(count) % 32
    x = int(value) & MASK32
    return ((x >> n) | ((x << (32 - n)) & MASK32)) & MASK32


def sigma0_32(value: int) -> int:
    """Return SHA-256 big Sigma0."""
    # Math: Sigma0(x)=ROTR_2(x) xor ROTR_13(x) xor ROTR_22(x).
    x = int(value) & MASK32
    return rotr32(x, 2) ^ rotr32(x, 13) ^ rotr32(x, 22)


def sigma1_32(value: int) -> int:
    """Return SHA-256 big Sigma1."""
    # Math: Sigma1(x)=ROTR_6(x) xor ROTR_11(x) xor ROTR_25(x).
    x = int(value) & MASK32
    return rotr32(x, 6) ^ rotr32(x, 11) ^ rotr32(x, 25)


def ch32(x: int, y: int, z: int) -> int:
    """Return SHA-256 choice."""
    # Math: Ch(x,y,z)=(x AND y) xor ((NOT x) AND z), bitwise over GF(2)^32.
    return ((int(x) & int(y)) ^ ((~int(x)) & int(z))) & MASK32


def maj32(x: int, y: int, z: int) -> int:
    """Return SHA-256 majority."""
    # Math: Maj(x,y,z)=(x AND y) xor (x AND z) xor (y AND z).
    return ((int(x) & int(y)) ^ (int(x) & int(z)) ^ (int(y) & int(z))) & MASK32


def add32_with_carry_trace(terms: Sequence[int]) -> dict[str, Any]:
    """Add 32-bit terms and expose sequential carry masks."""
    # Math: addition in Z/(2^32)Z is GF(2)^32 XOR plus a carry recurrence;
    # each pairwise carry mask records where the ring leaves pure GF(2).
    acc = 0
    carries = []
    for idx, term in enumerate(terms):
        x = acc & MASK32
        y = int(term) & MASK32
        total = x + y
        result = total & MASK32
        carry_mask = ((x & y) | ((x | y) & (~result & MASK32))) & MASK32
        carries.append(
            {
                "term_index": idx,
                "term": y,
                "carry_out": total >> 32,
                "carry_mask": carry_mask,
                "carry_popcount": int(carry_mask).bit_count(),
            }
        )
        acc = result
    return {"result": acc & MASK32, "carry_trace": carries}


def w_value_for_round(round_idx: int) -> int:
    """Return the synthetic message word used by the shared trace."""
    # Math: the deterministic trace fixes W_0=0x61626380 and W_t=0 for t>0,
    # so W is part of the finite operation coordinate.
    return 0x61626380 if int(round_idx) == 0 else 0


def sha256_trace_schedule(rounds: int) -> dict[str, Any]:
    """Return the explicit K/W schedule for the deterministic shared trace."""
    # Math: the time-dependent map F_t is made navigable by naming the finite
    # parameter sequence {(K_t,W_t)} over t in [0,rounds).
    active_rounds = int(rounds)
    if active_rounds < 1:
        raise ValueError("rounds must be positive")
    schedule = {
        "rounds": active_rounds,
        "k_words": [int(SHA256_K0_9[idx % len(SHA256_K0_9)]) for idx in range(active_rounds)],
        "w_words": [w_value_for_round(idx) for idx in range(active_rounds)],
        "domain": {"min_cycle": 0, "max_cycle": active_rounds},
    }
    schedule["schedule_digest"] = digest_payload(schedule, size=24)
    return schedule


def _schedule_words(schedule: Mapping[str, Any], round_idx: int) -> tuple[int, int]:
    """Read one round's K/W words from a schedule coordinate."""
    # Math: projection pi_t({(K_i,W_i)})=(K_t,W_t).
    k_words = schedule.get("k_words") if isinstance(schedule.get("k_words"), (list, tuple)) else ()
    w_words = schedule.get("w_words") if isinstance(schedule.get("w_words"), (list, tuple)) else ()
    idx = int(round_idx)
    if idx < 0 or idx >= len(k_words) or idx >= len(w_words):
        raise ValueError("round_idx is outside the schedule coordinate")
    return int(k_words[idx]) & MASK32, int(w_words[idx]) & MASK32


def predict_sha256_arx_round(
    words: Sequence[int],
    *,
    round_idx: int,
    k_word: int | None = None,
    w_word: int | None = None,
) -> dict[str, Any]:
    """Predict one SHA-style ARX round from one unpacked state vector."""
    # Math: T1=H+Sigma1(E)+Ch(E,F,G)+K_t+W_t and
    # T2=Sigma0(A)+Maj(A,B,C), then A'=T1+T2 and E'=D+T1 in Z/(2^32)Z.
    if len(words) != 9:
        raise ValueError("expected PC,A,B,C,D,E,F,G,H state vector")
    pc, a, b, c, d, e, f, g, h = [int(item) & MASK32 for item in words]
    k_val = SHA256_K0_9[int(round_idx) % len(SHA256_K0_9)] if k_word is None else int(k_word) & MASK32
    w_val = w_value_for_round(int(round_idx)) if w_word is None else int(w_word) & MASK32
    s1 = sigma1_32(e)
    choice = ch32(e, f, g)
    t1_add = add32_with_carry_trace((h, s1, choice, k_val, w_val))
    t1 = int(t1_add["result"])
    s0 = sigma0_32(a)
    majority = maj32(a, b, c)
    t2_add = add32_with_carry_trace((s0, majority))
    t2 = int(t2_add["result"])
    a_add = add32_with_carry_trace((t1, t2))
    e_add = add32_with_carry_trace((d, t1))
    predicted = [
        (pc + 1) & MASK32,
        int(a_add["result"]),
        a,
        b,
        c,
        int(e_add["result"]),
        e,
        f,
        g,
    ]
    return {
        "round_idx": int(round_idx),
        "k": k_val,
        "w": w_val,
        "sigma0_a": s0,
        "sigma1_e": s1,
        "choice_efg": choice,
        "majority_abc": majority,
        "t1": t1,
        "t2": t2,
        "t1_carry_trace": t1_add["carry_trace"],
        "t2_carry_trace": t2_add["carry_trace"],
        "a_carry_trace": a_add["carry_trace"],
        "e_carry_trace": e_add["carry_trace"],
        "predicted_state_vector": predicted,
    }


def invert_sha256_arx_round(
    next_words: Sequence[int],
    *,
    round_idx: int,
    k_word: int | None = None,
    w_word: int | None = None,
) -> dict[str, Any]:
    """Invert one SHA-style ARX round from the next state."""
    # Math: the round is bijective because B'=A,C'=B,D'=C,F'=E,G'=F,H'=G
    # expose A,B,C,E,F,G; T2 follows from A,B,C, T1=A'-T2, then D=E'-T1
    # and H=T1-Sigma1(E)-Ch(E,F,G)-K_t-W_t in Z/(2^32)Z.
    if len(next_words) != 9:
        raise ValueError("expected PC,A,B,C,D,E,F,G,H next-state vector")
    pc1, a1, b1, c1, d1, e1, f1, g1, h1 = [int(item) & MASK32 for item in next_words]
    k_val = SHA256_K0_9[int(round_idx) % len(SHA256_K0_9)] if k_word is None else int(k_word) & MASK32
    w_val = w_value_for_round(int(round_idx)) if w_word is None else int(w_word) & MASK32
    a0 = b1
    b0 = c1
    c0 = d1
    e0 = f1
    f0 = g1
    g0 = h1
    t2 = (sigma0_32(a0) + maj32(a0, b0, c0)) & MASK32
    t1 = (a1 - t2) & MASK32
    d0 = (e1 - t1) & MASK32
    h0 = (t1 - sigma1_32(e0) - ch32(e0, f0, g0) - k_val - w_val) & MASK32
    predicted_prior = [(pc1 - 1) & MASK32, a0, b0, c0, d0, e0, f0, g0, h0]
    return {
        "round_idx": int(round_idx),
        "k": k_val,
        "w": w_val,
        "t1": t1,
        "t2": t2,
        "prior_state_vector": predicted_prior,
        "inverse_identity": "F_ARX,t^-1(A',B',C',D',E',F',G',H')=(A,B,C,D,E,F,G,H)",
    }


def verify_arx_rounds(
    snapshots: Sequence[bytes | bytearray | str],
    register_layout: Sequence[tuple[str, int] | Mapping[str, Any]],
) -> dict[str, Any]:
    """Verify the ARX round law against every adjacent trace transition."""
    # Math: universal equality over observed transitions:
    # forall t, sigma_(t+1)=F_ARX,t(sigma_t).
    words = unpack_snapshot_words(snapshots, register_layout)
    if len(words) < 2:
        raise ValueError("ARX verification requires at least two snapshots")
    lane_names = [str(item.get("name", f"lane_{idx}")) if isinstance(item, Mapping) else str(item[0]) for idx, item in enumerate(register_layout)]
    transition_results = []
    lane_matches = {name: 0 for name in lane_names}
    total = len(words) - 1
    for cycle in range(total):
        pred = predict_sha256_arx_round(words[cycle], round_idx=cycle)
        expected = [int(item) & MASK32 for item in words[cycle + 1]]
        predicted = list(pred["predicted_state_vector"])
        matches = [predicted[idx] == expected[idx] for idx in range(len(expected))]
        for idx, ok in enumerate(matches):
            lane_matches[lane_names[idx]] += int(ok)
        transition_results.append(
            {
                "cycle": cycle,
                "match": all(matches),
                "predicted_A": predicted[1],
                "expected_A": expected[1],
                "predicted_E": predicted[5],
                "expected_E": expected[5],
                "a_match": matches[1],
                "e_match": matches[5],
                "t1_carry_popcount_sum": sum(int(item["carry_popcount"]) for item in pred["t1_carry_trace"]),
                "a_carry_popcount_sum": sum(int(item["carry_popcount"]) for item in pred["a_carry_trace"]),
                "e_carry_popcount_sum": sum(int(item["carry_popcount"]) for item in pred["e_carry_trace"]),
            }
        )
    lane_proofs = {
        name: {
            "matches": lane_matches[name],
            "total": total,
            "match_rate": lane_matches[name] / float(total),
            "proven": lane_matches[name] == total,
        }
        for name in lane_names
    }
    unresolved_targets = {name: lane_proofs[name] for name in ("A", "E") if name in lane_proofs}
    return {
        "schema": "rai.chaotic_cpu_arx_basis.verify.v1",
        "transition_count": total,
        "transition_match_count": sum(int(item["match"]) for item in transition_results),
        "transition_match_rate": sum(int(item["match"]) for item in transition_results) / float(total),
        "all_transitions_match": all(bool(item["match"]) for item in transition_results),
        "lane_proofs": lane_proofs,
        "recovered_unresolved_lanes": unresolved_targets,
        "recovered_unresolved_lane_count": sum(1 for item in unresolved_targets.values() if item["proven"]),
        "transition_head": transition_results[:8],
    }


def _arx_coordinate_without_digest(coordinate: Mapping[str, Any]) -> dict[str, Any]:
    """Remove self-referential ARX coordinate digest fields."""
    # Math: H(C without H(C)) names the coordinate without requiring a fixed point.
    return {
        str(key): value
        for key, value in coordinate.items()
        if str(key)
        not in {
            "coordinate_digest",
            "arx_coordinate_digest",
            "verification",
            "navigation_checks",
            "manifest_path",
            "passed",
            "arx_coordinate_store",
            "index_verification",
        }
    }


def build_sha256_arx_coordinate(
    *,
    snapshots: Sequence[bytes | bytearray | str],
    register_layout: Sequence[tuple[str, int] | Mapping[str, Any]],
    ground_cycle: int = 4,
    program_id: str = "sha256_round_arx_coordinate",
    source_arx_basis_digest: str = "",
    metadata: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Build a navigable timestamp coordinate for the SHA-style ARX trace."""
    # Math: coordinate C=(g,s_g,{F_t}) with s_(t+1)=F_t(s_t). Navigation from
    # ground g uses F_g...F_(t-1) forward or F_t^-1...F_(g-1)^-1 backward.
    layout = list(register_layout)
    words = unpack_snapshot_words(snapshots, layout)
    rounds = len(words) - 1
    g = int(ground_cycle)
    if g < 0 or g > rounds:
        raise ValueError("ground_cycle must be inside the observed cycle domain")
    schedule = sha256_trace_schedule(rounds)
    ground_state = [int(item) & MASK32 for item in words[g]]
    ground_snapshot = pack_snapshot_words(ground_state, layout)
    observed_snapshots = [
        (bytes.fromhex(item) if isinstance(item, str) else bytes(item)).hex()
        for item in snapshots
    ]
    coordinate: dict[str, Any] = {
        "schema": COORDINATE_SCHEMA,
        "program_id": str(program_id),
        "coordinate_axis": "cycle_count",
        "ground_cycle": g,
        "ground_state_vector": ground_state,
        "ground_snapshot_hex": ground_snapshot.hex(),
        "ground_snapshot_signature": digest_bytes(ground_snapshot, size=16),
        "register_layout": layout,
        "schedule": schedule,
        "observed_snapshot_hex": observed_snapshots,
        "observed_trace_digest": digest_payload({"snapshots": observed_snapshots, "register_layout": layout}, size=24),
        "source_arx_basis_digest": str(source_arx_basis_digest),
        "operation_law": {
            "kind": "time_indexed_arx_round",
            "identity": "s_(t+1)=F_ARX,t(s_t)",
            "inverse_identity": "s_t=F_ARX,t^-1(s_(t+1))",
            "cost": "O(|target_cycle-ground_cycle|) exact replay over bounded schedule",
        },
        "proof": {
            "identity": "navigate(g,t) equals observed sigma_t for every stored cycle t",
            "forward_inverse_available": True,
            "bounded_schedule": True,
            "proven": False,
        },
        "metadata": dict(metadata or {}),
    }
    digest = digest_payload(_arx_coordinate_without_digest(coordinate), size=32)
    coordinate["coordinate_digest"] = digest
    coordinate["arx_coordinate_digest"] = digest
    return jsonable(coordinate)


def navigate_sha256_arx_coordinate(coordinate: Mapping[str, Any], *, target_cycle: int) -> dict[str, Any]:
    """Navigate an ARX coordinate to a target cycle."""
    # Math: apply the ordered composition F_(t-1)o...oF_g for t>g, and
    # F_t^-1 o...o F_(g-1)^-1 for t<g.
    active = dict(coordinate)
    verification = verify_sha256_arx_coordinate(active, check_all_observed=False)
    if not verification["verified"]:
        raise ValueError("cannot navigate an unverified ARX coordinate")
    schedule = active.get("schedule") if isinstance(active.get("schedule"), Mapping) else {}
    domain = schedule.get("domain") if isinstance(schedule.get("domain"), Mapping) else {}
    target = int(target_cycle)
    min_cycle = int(domain.get("min_cycle", 0))
    max_cycle = int(domain.get("max_cycle", 0))
    if target < min_cycle or target > max_cycle:
        raise ValueError("target_cycle is outside the ARX schedule domain")
    ground = int(active.get("ground_cycle", 0))
    state = [int(item) & MASK32 for item in active.get("ground_state_vector", [])]
    steps = []
    if target >= ground:
        for round_idx in range(ground, target):
            k_word, w_word = _schedule_words(schedule, round_idx)
            pred = predict_sha256_arx_round(state, round_idx=round_idx, k_word=k_word, w_word=w_word)
            state = [int(item) & MASK32 for item in pred["predicted_state_vector"]]
            steps.append({"round_idx": round_idx, "direction": "forward", "t1": pred["t1"], "t2": pred["t2"]})
    else:
        for round_idx in range(ground - 1, target - 1, -1):
            k_word, w_word = _schedule_words(schedule, round_idx)
            pred = invert_sha256_arx_round(state, round_idx=round_idx, k_word=k_word, w_word=w_word)
            state = [int(item) & MASK32 for item in pred["prior_state_vector"]]
            steps.append({"round_idx": round_idx, "direction": "inverse", "t1": pred["t1"], "t2": pred["t2"]})
    layout = active.get("register_layout", ())
    snapshot = pack_snapshot_words(state, layout)
    observed = active.get("observed_snapshot_hex") if isinstance(active.get("observed_snapshot_hex"), (list, tuple)) else ()
    observed_match = None
    if 0 <= target < len(observed):
        observed_match = snapshot.hex() == str(observed[target])
    result = {
        "schema": "rai.chaotic_cpu_arx_coordinate.navigation.v1",
        "source_coordinate_digest": active.get("coordinate_digest"),
        "ground_cycle": ground,
        "target_cycle": target,
        "direction": "identity" if target == ground else ("forward" if target > ground else "inverse"),
        "navigation_step_count": len(steps),
        "state_vector": state,
        "snapshot_hex": snapshot.hex(),
        "snapshot_signature": digest_bytes(snapshot, size=16),
        "observed_snapshot_match": observed_match,
        "step_head": steps[:8],
        "proof": {
            "identity": "result = composed ARX round maps from ground to target",
            "schedule_digest": schedule.get("schedule_digest"),
            "observed_snapshot_match": observed_match,
            "proven": observed_match is not False,
        },
    }
    result["navigation_digest"] = digest_payload(result, size=32)
    return jsonable(result)


def verify_sha256_arx_coordinate(
    coordinate: Mapping[str, Any],
    *,
    check_all_observed: bool = True,
) -> dict[str, Any]:
    """Verify an ARX coordinate digest and optional observed navigation."""
    # Math: verification checks H(C\H(C)) and, when requested, universal
    # equality navigate(g,t)=sigma_t over every stored observed cycle.
    active = dict(coordinate)
    expected_digest = digest_payload(_arx_coordinate_without_digest(active), size=32)
    digest_match = active.get("coordinate_digest") == expected_digest and active.get("arx_coordinate_digest") == expected_digest
    schema_match = active.get("schema") == COORDINATE_SCHEMA
    schedule = active.get("schedule") if isinstance(active.get("schedule"), Mapping) else {}
    schedule_digest = digest_payload(
        {
            "rounds": schedule.get("rounds"),
            "k_words": schedule.get("k_words"),
            "w_words": schedule.get("w_words"),
            "domain": schedule.get("domain"),
        },
        size=24,
    )
    schedule_match = schedule.get("schedule_digest") == schedule_digest
    observed_results = []
    observed_verified = True
    if check_all_observed:
        observed = active.get("observed_snapshot_hex") if isinstance(active.get("observed_snapshot_hex"), (list, tuple)) else ()
        for cycle in range(len(observed)):
            read = navigate_sha256_arx_coordinate(active, target_cycle=cycle)
            match = bool(read.get("observed_snapshot_match"))
            observed_results.append({"cycle": cycle, "match": match, "navigation_digest": read.get("navigation_digest")})
        observed_verified = bool(observed_results) and all(item["match"] for item in observed_results)
    verified = bool(schema_match and digest_match and schedule_match and observed_verified)
    return {
        "schema": "rai.chaotic_cpu_arx_coordinate.verify.v1",
        "verified": verified,
        "schema_match": schema_match,
        "coordinate_digest_match": digest_match,
        "schedule_digest_match": schedule_match,
        "observed_navigation_verified": observed_verified,
        "observed_results": observed_results[:16],
        "expected_coordinate_digest": expected_digest,
        "expected_schedule_digest": schedule_digest,
    }


def write_chaotic_cpu_arx_coordinate(
    state_root: Path,
    *,
    rounds: int = 10,
    ground_cycle: int = 4,
    source_arx_basis_digest: str = "",
) -> dict[str, Any]:
    """Generate, write, verify, and index a navigable ARX coordinate."""
    # Math: the written artifact is a ground-plus-time-indexed-law coordinate:
    # (g,s_g,{F_t,F_t^-1}) over the finite SHA-style schedule.
    root = Path(state_root).resolve()
    snapshots, layout = sha256_round_trace(rounds=rounds)
    coordinate = build_sha256_arx_coordinate(
        snapshots=snapshots,
        register_layout=layout,
        ground_cycle=int(ground_cycle),
        source_arx_basis_digest=str(source_arx_basis_digest),
        metadata={"rounds": int(rounds), "coordinate": "sha256_arx_round_navigation"},
    )
    verification = verify_sha256_arx_coordinate(coordinate)
    navigation_checks = [
        navigate_sha256_arx_coordinate(coordinate, target_cycle=cycle)
        for cycle in sorted({0, int(ground_cycle), int(rounds)})
    ]
    out_dir = root / "vl_curriculum"
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / "chaotic_cpu_arx_coordinate.json"
    coordinate["verification"] = verification
    coordinate["navigation_checks"] = navigation_checks
    coordinate["manifest_path"] = str(path)
    coordinate["passed"] = bool(verification["verified"] and all(item["proof"]["proven"] for item in navigation_checks))
    path.write_text(json.dumps(jsonable(coordinate), indent=2, sort_keys=True), encoding="utf-8")
    store = store_coordinate_artifact(
        root,
        coordinate,
        family="chaotic_cpu_arx_coordinate",
        source="rai.chaotic_arx_basis.write_chaotic_cpu_arx_coordinate",
        verified=bool(coordinate["passed"]),
    )
    index_verification = verify_coordinate_memory_index(root)
    coordinate["arx_coordinate_store"] = store
    coordinate["index_verification"] = index_verification
    coordinate["passed"] = bool(coordinate["passed"] and index_verification["verified"])
    path.write_text(json.dumps(jsonable(coordinate), indent=2, sort_keys=True), encoding="utf-8")
    return coordinate


def build_chaotic_cpu_arx_basis(
    *,
    coordinate: Mapping[str, Any],
    snapshots: Sequence[bytes | bytearray | str],
) -> dict[str, Any]:
    """Build an ARX-basis proof manifest from a Chaotic CPU trace."""
    # Math: the ARX basis lifts fallback lanes from scalar recurrence to the
    # mixed algebra Z/(2^32)Z x GF(2)^32 x carry-state.
    verification = verify_chaotic_cpu_coordinate(coordinate)
    if not verification["verified"]:
        raise ValueError("cannot build ARX basis from an unverified coordinate")
    layout = coordinate.get("register_layout", ())
    arx_verification = verify_arx_rounds(snapshots, layout)
    manifest: dict[str, Any] = {
        "schema": SCHEMA,
        "source_coordinate_digest": coordinate.get("coordinate_digest"),
        "program_id": coordinate.get("program_id"),
        "basis_kind": "sha256_arx_carry",
        "operation_law": {
            "ring": "Z/(2^32)Z with GF(2)^32 bit operations",
            "formulae": {
                "T1": "H + Sigma1(E) + Ch(E,F,G) + K_t + W_t mod 2^32",
                "T2": "Sigma0(A) + Maj(A,B,C) mod 2^32",
                "A_next": "T1 + T2 mod 2^32",
                "E_next": "D + T1 mod 2^32",
                "shifts": "B'=A, C'=B, D'=C, F'=E, G'=F, H'=G, PC'=PC+1",
            },
        },
        "verification": arx_verification,
        "proof": {
            "identity": "forall observed t, sigma_(t+1)=F_ARX,t(sigma_t)",
            "recovered_unresolved_lanes": ["A", "E"],
            "all_transitions_match": bool(arx_verification["all_transitions_match"]),
            "proven": bool(
                arx_verification["all_transitions_match"]
                and int(arx_verification["recovered_unresolved_lane_count"]) == 2
            ),
        },
        "basis_recommendation": {
            "promote": "sha256_arx_carry",
            "next": "convert ARX proof into navigable coordinate family with explicit W/K schedule coordinates",
        },
    }
    manifest["arx_basis_digest"] = digest_payload({k: v for k, v in manifest.items() if k != "arx_basis_digest"}, size=32)
    return manifest


def write_chaotic_cpu_arx_basis(
    state_root: Path,
    *,
    rounds: int = 10,
    timestamp: int = 4,
) -> dict[str, Any]:
    """Generate, write, and index the Chaotic CPU ARX-basis proof."""
    # Math: a deterministic trace plus explicit ARX law produces a finite proof
    # object for the previously unresolved A/E transition coordinates.
    root = Path(state_root).resolve()
    snapshots, layout = sha256_round_trace(rounds=rounds)
    coordinate = build_chaotic_cpu_coordinate(
        substrate_id="byte_channel.chaotic_cpu.sha256_arx_basis",
        snapshots=snapshots,
        register_layout=layout,
        timestamp=int(timestamp),
        program_id="sha256_round_arx_basis",
        metadata={"rounds": int(rounds), "basis": "sha256_arx_carry"},
    )
    coordinate_verification = verify_chaotic_cpu_coordinate(coordinate)
    coordinate_store = store_coordinate_artifact(
        root,
        coordinate,
        family="chaotic_cpu",
        source="Chaotic CPU/chaotic_cpu_emulator.py",
        verified=bool(coordinate_verification["verified"]),
    )
    manifest = build_chaotic_cpu_arx_basis(coordinate=coordinate, snapshots=snapshots)
    manifest["coordinate_store"] = coordinate_store
    out_dir = root / "vl_curriculum"
    out_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = out_dir / "chaotic_cpu_arx_basis.json"
    manifest["manifest_path"] = str(manifest_path)
    manifest_path.write_text(json.dumps(jsonable(manifest), indent=2, sort_keys=True), encoding="utf-8")
    arx_store = store_coordinate_artifact(
        root,
        manifest,
        family="chaotic_cpu_arx_basis",
        source="rai.chaotic_arx_basis.write_chaotic_cpu_arx_basis",
        verified=bool(manifest.get("proof", {}).get("proven")),
    )
    index_verification = verify_coordinate_memory_index(root)
    manifest["arx_basis_store"] = arx_store
    manifest["index_verification"] = index_verification
    manifest["passed"] = bool(
        coordinate_verification["verified"]
        and manifest.get("proof", {}).get("proven")
        and index_verification["verified"]
    )
    manifest_path.write_text(json.dumps(jsonable(manifest), indent=2, sort_keys=True), encoding="utf-8")
    return manifest


__all__ = [
    "SCHEMA",
    "add32_with_carry_trace",
    "build_chaotic_cpu_arx_basis",
    "build_sha256_arx_coordinate",
    "ch32",
    "COORDINATE_SCHEMA",
    "invert_sha256_arx_round",
    "maj32",
    "navigate_sha256_arx_coordinate",
    "predict_sha256_arx_round",
    "rotr32",
    "sigma0_32",
    "sigma1_32",
    "sha256_trace_schedule",
    "verify_arx_rounds",
    "verify_sha256_arx_coordinate",
    "w_value_for_round",
    "write_chaotic_cpu_arx_basis",
    "write_chaotic_cpu_arx_coordinate",
]
