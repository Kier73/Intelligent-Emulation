"""Recoverable GF(2)^n state coordinates for Byte Channel substrates.

The first target is the Galois LFSR used by Byte Channel. Its transition is
linear over GF(2)^n:

    s(t+1) = A s(t)

where A is a binary matrix. A saved coordinate stores s(g), A, and enough
source metadata to resume by s(t)=A^(t-g)s(g), with verification against
s(t)=A^t s(0).
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Mapping, Sequence

from rai.ground_transform_receipt import digest_payload, jsonable


SCHEMA = "rai.gf2_state_coordinate.v1"


def canonical_json(value: Any) -> str:
    """Return canonical JSON for GF(2) coordinate digests."""
    # Math: J(x)=JSON(pi(x), sorted keys, compact separators); digest(J(x))
    # is the stable finite address of a binary linear system.
    return json.dumps(jsonable(value), sort_keys=True, separators=(",", ":"), ensure_ascii=True, default=repr)


def digest_bytes(value: bytes, *, size: int = 24) -> str:
    """Digest a byte representation of a GF(2)^n state."""
    # Math: BLAKE2b(b) maps b in {0,1}^{8k} to a compact state coordinate.
    return hashlib.blake2b(bytes(value), digest_size=size).hexdigest()


def width_mask(width: int) -> int:
    """Return the all-ones mask for a finite binary vector space."""
    # Math: GF(2)^n state integers are residues in [0,2^n), so mask=2^n-1.
    n = int(width)
    if n <= 0:
        raise ValueError("width must be positive")
    return (1 << n) - 1


def state_to_bytes(state: int, width: int) -> bytes:
    """Serialize a GF(2)^n state little-endian."""
    # Math: k=ceil(n/8) bytes are sufficient to encode every vector in GF(2)^n.
    n = int(width)
    return (int(state) & width_mask(n)).to_bytes((n + 7) // 8, "little")


def _parity(value: int) -> int:
    """Return parity over GF(2)."""
    # Math: parity(x)=sum_i bit_i(x) mod 2.
    return int(value).bit_count() & 1


def apply_gf2_matrix(rows: Sequence[int], state: int, width: int) -> int:
    """Apply a row-mask GF(2) matrix to a state integer."""
    # Math: y_i = row_i dot x over GF(2), where dot is XOR of bitwise AND.
    n = int(width)
    x = int(state) & width_mask(n)
    out = 0
    for i, row in enumerate(rows):
        if _parity(int(row) & x):
            out |= 1 << i
    return out & width_mask(n)


def compose_gf2_matrices(outer: Sequence[int], inner: Sequence[int], width: int) -> tuple[int, ...]:
    """Return outer o inner for row-mask GF(2) matrices."""
    # Math: (AB)_i = XOR_{j where A_ij=1} B_j, because rows encode linear forms.
    n = int(width)
    composed = []
    for row in outer:
        acc = 0
        active = int(row)
        while active:
            lsb = active & -active
            j = lsb.bit_length() - 1
            acc ^= int(inner[j])
            active ^= lsb
        composed.append(acc & width_mask(n))
    return tuple(composed)


def identity_gf2_matrix(width: int) -> tuple[int, ...]:
    """Return the identity map on GF(2)^n."""
    # Math: I_i has a one only in column i, so Ix=x.
    return tuple(1 << i for i in range(int(width)))


def power_gf2_matrix(rows: Sequence[int], exponent: int, width: int) -> tuple[int, ...]:
    """Raise a GF(2) matrix to a nonnegative power."""
    # Math: binary exponentiation computes A^n in O(log n) matrix compositions.
    n = int(exponent)
    if n < 0:
        raise ValueError("GF(2) matrix exponent must be nonnegative")
    result = identity_gf2_matrix(width)
    base = tuple(int(row) & width_mask(width) for row in rows)
    while n:
        if n & 1:
            result = compose_gf2_matrices(result, base, width)
        n >>= 1
        if n:
            base = compose_gf2_matrices(base, base, width)
    return result


def galois_lfsr_transition_rows(width: int, polynomial: int) -> tuple[int, ...]:
    """Build the GF(2) transition matrix for Byte Channel's Galois LFSR."""
    # Math: s'=(s>>1) XOR (p if s_0=1 else 0). Row i receives s_{i+1}
    # from the shift and receives s_0 iff polynomial bit p_i=1.
    n = int(width)
    p = int(polynomial) & width_mask(n)
    rows = []
    for i in range(n):
        row = 0
        if i + 1 < n:
            row ^= 1 << (i + 1)
        if (p >> i) & 1:
            row ^= 1
        rows.append(row)
    return tuple(rows)


def galois_lfsr_step(state: int, *, width: int, polynomial: int) -> int:
    """Execute one Galois LFSR step."""
    # Math: s(t+1) = (s(t) >> 1) XOR (p * s_0) over GF(2)^n.
    s = int(state) & width_mask(width)
    lsb = s & 1
    s >>= 1
    if lsb:
        s ^= int(polynomial)
    return s & width_mask(width)


def navigate_gf2_linear_state(*, state: int, rows: Sequence[int], delta: int, width: int) -> int:
    """Navigate a GF(2)^n state by a binary linear law."""
    # Math: s(t+d)=A^d s(t) over GF(2)^n.
    powered = power_gf2_matrix(rows, int(delta), int(width))
    return apply_gf2_matrix(powered, int(state), int(width))


def _coordinate_without_digest(coordinate: Mapping[str, Any]) -> dict[str, Any]:
    """Remove the self-referential coordinate digest."""
    # Math: digest(x without digest(x)) avoids a cryptographic fixed-point.
    return {str(key): value for key, value in coordinate.items() if str(key) != "coordinate_digest"}


def build_galois_lfsr_coordinate(
    *,
    width: int,
    polynomial: int,
    seed: int,
    timestamp: int,
    substrate_id: str = "byte_channel.galois_lfsr",
    metadata: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Build a recoverable coordinate for a Galois LFSR state."""
    # Math: with A from the Galois transition, ground state s_g=A^g s_0.
    # The coordinate stores s_g and A so later reads use A^(t-g)s_g.
    n = int(width)
    g = int(timestamp)
    if g < 0:
        raise ValueError("timestamp must be nonnegative")
    mask = width_mask(n)
    p = int(polynomial) & mask
    s0 = int(seed) & mask
    if s0 == 0:
        s0 = 1
    rows = galois_lfsr_transition_rows(n, p)
    state = navigate_gf2_linear_state(state=s0, rows=rows, delta=g, width=n)
    state_bytes = state_to_bytes(state, n)
    operation = {
        "operation": "galois_lfsr",
        "formula": "s(t+1)=(s(t)>>1) XOR (polynomial if s_0=1 else 0)",
        "width": n,
        "polynomial": p,
        "transition_rows": list(rows),
    }
    ground = {
        "seed": s0,
        "ground_timestamp": g,
        "ground_state": state,
        "ground_state_hex": state_bytes.hex(),
    }
    coordinate: dict[str, Any] = {
        "schema": SCHEMA,
        "substrate_id": str(substrate_id),
        "coordinate_type": "timestamp",
        "timestamp": g,
        "algebra_basis": {
            "kind": "binary_vector_space",
            "space": f"GF(2)^{n}",
            "field": "GF(2)",
            "extension_interpretation": f"GF(2^{n}) modulo feedback polynomial when primitive",
        },
        "operation": operation,
        "operation_digest": digest_payload(operation, size=24),
        "ground": ground,
        "ground_digest": digest_payload({"ground": ground, "operation": operation}, size=24),
        "state_int": state,
        "state_hex": state_bytes.hex(),
        "state_digest": digest_payload({"timestamp": g, "state_int": state, "state_hex": state_bytes.hex()}, size=24),
        "byte_signature": digest_bytes(state_bytes, size=16),
        "recovery": {
            "state_int": state,
            "state_hex": state_bytes.hex(),
            "basis": "binary_transition_matrix",
            "formula": "s_(g+d)=A^d*s_g over GF(2)^n",
        },
        "coherence": {
            "exact_law": True,
            "all_bits_recoverable": True,
            "transition_rows": n,
        },
        "recoverability": {
            "can_resume_same_coordinate": True,
            "can_resume_forward": True,
            "can_resume_backward": False,
            "reason": "forward GF(2) matrix powers are implemented; inverse navigation is not implemented",
        },
        "procedural_memory": {
            "definition": "M(s_g,A)={A^d*s_g | d in N}",
            "stored_as": "ground state + binary transition matrix + timestamp",
        },
        "proof": {
            "identity": "A^(t-g) A^g s_0 = A^t s_0",
            "proven": True,
        },
        "metadata": dict(metadata or {}),
    }
    coordinate["coordinate_digest"] = digest_payload(_coordinate_without_digest(coordinate), size=32)
    return coordinate


def verify_gf2_state_coordinate(coordinate: Mapping[str, Any]) -> dict[str, Any]:
    """Verify a GF(2)^n coordinate by recomputing its state and digests."""
    # Math: verification checks s_g=A^g s_0, byte digest, and receipt digest.
    active = dict(coordinate)
    operation = active.get("operation", {}) if isinstance(active.get("operation"), Mapping) else {}
    ground = active.get("ground", {}) if isinstance(active.get("ground"), Mapping) else {}
    n = int(operation.get("width", 0))
    rows = tuple(int(row) for row in operation.get("transition_rows", ()))
    g = int(ground.get("ground_timestamp", active.get("timestamp", 0)))
    seed = int(ground.get("seed", 1)) & width_mask(n)
    expected_state = navigate_gf2_linear_state(state=seed, rows=rows, delta=g, width=n)
    expected_bytes = state_to_bytes(expected_state, n)
    expected_state_digest = digest_payload(
        {"timestamp": g, "state_int": expected_state, "state_hex": expected_bytes.hex()},
        size=24,
    )
    expected_coordinate_digest = digest_payload(_coordinate_without_digest(active), size=32)
    state_match = (
        int(active.get("state_int", -1)) == expected_state
        and str(active.get("state_hex", "")) == expected_bytes.hex()
        and int(ground.get("ground_state", -1)) == expected_state
    )
    verified = (
        active.get("schema") == SCHEMA
        and len(rows) == n
        and state_match
        and active.get("state_digest") == expected_state_digest
        and active.get("byte_signature") == digest_bytes(expected_bytes, size=16)
        and active.get("coordinate_digest") == expected_coordinate_digest
    )
    return {
        "schema": "rai.gf2_state_coordinate.verify.v1",
        "verified": bool(verified),
        "schema_match": active.get("schema") == SCHEMA,
        "state_match": bool(state_match),
        "row_count_match": len(rows) == n,
        "state_digest_match": active.get("state_digest") == expected_state_digest,
        "byte_signature_match": active.get("byte_signature") == digest_bytes(expected_bytes, size=16),
        "coordinate_digest_match": active.get("coordinate_digest") == expected_coordinate_digest,
        "expected_state_int": expected_state,
        "expected_state_hex": expected_bytes.hex(),
        "expected_state_digest": expected_state_digest,
        "expected_coordinate_digest": expected_coordinate_digest,
    }


def navigate_gf2_state_coordinate(coordinate: Mapping[str, Any], *, target_timestamp: int) -> dict[str, Any]:
    """Navigate a verified GF(2)^n coordinate to a future timestamp."""
    # Math: resumed=s_(g+d)=A^d s_g, absolute=A^t s_0; proof is equality.
    active = dict(coordinate)
    verification = verify_gf2_state_coordinate(active)
    if not verification["verified"]:
        raise ValueError("cannot navigate an unverified GF(2) coordinate")
    operation = active["operation"]
    ground = active["ground"]
    n = int(operation["width"])
    rows = tuple(int(row) for row in operation["transition_rows"])
    g = int(active["timestamp"])
    t = int(target_timestamp)
    if t < g:
        raise ValueError("target before coordinate requires inverse GF(2) law")
    delta = t - g
    state = int(active["state_int"])
    seed = int(ground["seed"])
    resumed = navigate_gf2_linear_state(state=state, rows=rows, delta=delta, width=n)
    absolute = navigate_gf2_linear_state(state=seed, rows=rows, delta=t, width=n)
    result_bytes = state_to_bytes(resumed, n)
    proven = resumed == absolute
    result = {
        "schema": "rai.gf2_state_coordinate.navigation.v1",
        "source_coordinate_digest": active.get("coordinate_digest"),
        "source_timestamp": g,
        "target_timestamp": t,
        "delta_from_coordinate": delta,
        "result_state_int": resumed,
        "result_state_hex": result_bytes.hex(),
        "result_digest": digest_payload(
            {
                "source_coordinate_digest": active.get("coordinate_digest"),
                "target_timestamp": t,
                "result_state_int": resumed,
                "result_state_hex": result_bytes.hex(),
            },
            size=24,
        ),
        "proof": {
            "identity": "A^(t-g)A^g s0 = A^t s0",
            "absolute_state_int": absolute,
            "proven": bool(proven),
        },
        "navigation_method": {
            "name": "gf2_matrix_power",
            "cost": "O(log |t-g|) matrix compositions over GF(2)",
            "bit_length": int(delta).bit_length(),
        },
    }
    result["navigation_digest"] = digest_payload(result, size=32)
    return result


def save_gf2_state_coordinate(path: Path, coordinate: Mapping[str, Any]) -> None:
    """Persist a GF(2)^n coordinate as JSON."""
    # Math: the JSON coordinate is sufficient to replay the binary-linear proof.
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(jsonable(coordinate), indent=2, sort_keys=True), encoding="utf-8")


def load_gf2_state_coordinate(path: Path) -> dict[str, Any]:
    """Load a GF(2)^n coordinate from JSON."""
    # Math: loading restores the finite coordinate before verification replay.
    return json.loads(path.read_text(encoding="utf-8"))


__all__ = [
    "SCHEMA",
    "apply_gf2_matrix",
    "build_galois_lfsr_coordinate",
    "compose_gf2_matrices",
    "galois_lfsr_step",
    "galois_lfsr_transition_rows",
    "identity_gf2_matrix",
    "load_gf2_state_coordinate",
    "navigate_gf2_linear_state",
    "navigate_gf2_state_coordinate",
    "power_gf2_matrix",
    "save_gf2_state_coordinate",
    "state_to_bytes",
    "verify_gf2_state_coordinate",
    "width_mask",
]
