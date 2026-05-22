"""Ground-transform receipts for Virtual Layer procedural memory.

The receipt formalizes the crux:

    confirmed ground + defined operation law + coordinate domain
    -> procedurally generated memory of reachable transforms.

The first implemented theorem-class is intentionally narrow and exact:
affine maps over a finite ring.  It is the same algebraic family used by
``A_Infra/post_ground_compute.py``, but packaged as a reusable receipt schema.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, Sequence


SCHEMA = "rai.ground_transform_receipt.v1"


def jsonable(value: Any) -> Any:
    """Project runtime values into finite JSON coordinates."""
    # Math: pi maps Python objects into the JSON algebra so J(pi(x)) is stable
    # under replay for receipt digest computation.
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
    """Return the canonical byte grammar used for receipt addresses."""
    # Math: J(x) = JSON(pi(x), sorted keys, compact separators); digest(J(x))
    # is the cryptographic coordinate of the receipt state.
    return json.dumps(jsonable(value), sort_keys=True, separators=(",", ":"), ensure_ascii=True, default=repr)


def digest_payload(value: Any, *, size: int = 24) -> str:
    """Digest a finite receipt coordinate."""
    # Math: BLAKE2b(J(x)) -> {0,1}^{8*size}; this names grounds, laws, and
    # procedural memories without storing the full transform space.
    return hashlib.blake2b(canonical_json(value).encode("utf-8"), digest_size=size).hexdigest()


@dataclass(frozen=True)
class AffineTransformLaw:
    """Affine law f(x)=a*x+b over Z/mZ."""

    multiplier: int
    increment: int
    modulus: int

    def apply(self, state: int) -> int:
        """Apply one transform step."""
        # Math: f(x)=a*x+b mod m.
        return (int(self.multiplier) * int(state) + int(self.increment)) % int(self.modulus)

    def compose_after(self, inner: "AffineTransformLaw") -> "AffineTransformLaw":
        """Return self o inner."""
        # Math: (a_o,b_o) o (a_i,b_i) =
        # (a_o*a_i, a_o*b_i+b_o) mod m.
        if int(self.modulus) != int(inner.modulus):
            raise ValueError("cannot compose affine laws with different moduli")
        m = int(self.modulus)
        return AffineTransformLaw(
            multiplier=(int(self.multiplier) * int(inner.multiplier)) % m,
            increment=(int(self.multiplier) * int(inner.increment) + int(self.increment)) % m,
            modulus=m,
        )

    def inverse(self) -> "AffineTransformLaw" | None:
        """Return f^-1 when a is invertible in Z/mZ."""
        # Math: f^{-1}(y)=a^{-1}(y-b) mod m exists iff gcd(a,m)=1.
        inv = modular_inverse(int(self.multiplier), int(self.modulus))
        if inv is None:
            return None
        m = int(self.modulus)
        return AffineTransformLaw(multiplier=inv, increment=(-inv * int(self.increment)) % m, modulus=m)

    def to_dict(self) -> dict[str, Any]:
        """Return the finite operation coordinate."""
        # Math: the affine law is fully specified by (a,b,m).
        return {
            "operation": "affine_mod",
            "formula": "f(x)=a*x+b mod m",
            "multiplier": int(self.multiplier),
            "increment": int(self.increment),
            "modulus": int(self.modulus),
        }


@dataclass(frozen=True)
class PoweredAffineLaw:
    """Powered affine law f^n plus navigation cost metadata."""

    law: AffineTransformLaw
    exponent: int
    square_steps: int
    compose_steps: int

    def to_dict(self) -> dict[str, Any]:
        """Return the finite powered-law coordinate."""
        # Math: exponentiation by squaring costs O(log n), recorded by
        # square_steps + compose_steps.
        return {
            "law": self.law.to_dict(),
            "exponent": int(self.exponent),
            "bit_length": int(self.exponent).bit_length(),
            "popcount": int(self.exponent).bit_count(),
            "square_steps": int(self.square_steps),
            "compose_steps": int(self.compose_steps),
            "navigation_steps": int(self.square_steps) + int(self.compose_steps),
        }


def modular_inverse(value: int, modulus: int) -> int | None:
    """Return value^-1 mod modulus when it exists."""
    # Math: extended Euclid yields x where value*x + modulus*y = gcd(value,m).
    a = int(value) % int(modulus)
    m = int(modulus)
    old_r, r = a, m
    old_s, s = 1, 0
    while r:
        quotient = old_r // r
        old_r, r = r, old_r - quotient * r
        old_s, s = s, old_s - quotient * s
    if old_r != 1:
        return None
    return old_s % m


def power_affine_law(law: AffineTransformLaw, exponent: int) -> PoweredAffineLaw:
    """Compute f^exponent by repeated squaring under composition."""
    # Math: binary exponentiation in the affine function monoid replaces n
    # sequential applications with O(log n) compositions.
    n = int(exponent)
    if n < 0:
        inverse = law.inverse()
        if inverse is None:
            raise ValueError("negative timestamp delta requires invertible affine law")
        law = inverse
        n = -n
    identity = AffineTransformLaw(multiplier=1 % int(law.modulus), increment=0, modulus=int(law.modulus))
    result = identity
    base = law
    square_steps = 0
    compose_steps = 0
    remaining = n
    while remaining:
        if remaining & 1:
            result = base.compose_after(result)
            compose_steps += 1
        remaining >>= 1
        if remaining:
            base = base.compose_after(base)
            square_steps += 1
    return PoweredAffineLaw(law=result, exponent=int(exponent), square_steps=square_steps, compose_steps=compose_steps)


def iterate_law(law: AffineTransformLaw, initial: int, steps: int) -> int:
    """Sequentially apply an affine law for a small verification window."""
    # Math: x_{t+1}=f(x_t); this is the hardware-style recurrence used only to
    # confirm the ground and bounded tests.
    if int(steps) < 0:
        raise ValueError("sequential verification steps must be nonnegative")
    state = int(initial) % int(law.modulus)
    for _ in range(int(steps)):
        state = law.apply(state)
    return state


def _receipt_without_digest(receipt: Mapping[str, Any]) -> dict[str, Any]:
    """Remove the self-referential digest field before recomputing a receipt id."""
    # Math: digest(receipt_without_digest) avoids a cryptographic fixed-point
    # requirement while binding every other coordinate.
    return {str(key): value for key, value in receipt.items() if str(key) != "receipt_digest"}


def build_affine_ground_transform_receipt(
    *,
    initial_state: int,
    law: AffineTransformLaw,
    ground_timestamp: int,
    operation_id: str = "affine_mod",
    codonic_chain: Sequence[str] = ("mx", "ad", "mod"),
    max_ground_steps: int = 1_000_000,
) -> dict[str, Any]:
    """Build a ground-transform receipt from a paid affine ground."""
    # Math: G=(g,x_g) where x_g=f^g(x_0).  The procedural memory is the orbit
    # M_G={f^d(x_g) | d in Z or N depending on invertibility}.
    g = int(ground_timestamp)
    if g < 0:
        raise ValueError("ground_timestamp must be nonnegative")
    if g > int(max_ground_steps):
        raise ValueError("ground_timestamp exceeds max_ground_steps")
    ground_state = iterate_law(law, int(initial_state), g)
    inverse = law.inverse()
    operation = law.to_dict()
    ground = {
        "initial_state": int(initial_state) % int(law.modulus),
        "ground_timestamp": g,
        "ground_state": ground_state,
    }
    ground_digest = digest_payload({"ground": ground, "operation": operation}, size=24)
    law_digest = digest_payload(operation, size=16)
    receipt: dict[str, Any] = {
        "schema": SCHEMA,
        "ground_digest": ground_digest,
        "operation_id": str(operation_id),
        "codonic_chain": list(codonic_chain),
        "algebra_basis": {
            "kind": "finite_ring",
            "ring": "Z/mZ",
            "modulus": int(law.modulus),
        },
        "coordinate_type": "timestamp",
        "coordinate_domain": "Z" if inverse is not None else "N>=ground_timestamp",
        "ground": ground,
        "operation": operation,
        "operation_digest": law_digest,
        "free_structure": [
            "closure in Z/mZ",
            "associative composition of affine maps",
            "timestamp navigation by exponentiation under composition",
        ],
        "earned_structure": {
            "ground_state": ground_state,
            "ground_timestamp": g,
            "orbit_entry_digest": ground_digest,
        },
        "richness": {
            "earned_property_count": 3,
            "bridge_law_count": 2 if inverse is not None else 1,
            "specificity": "ground_state + timestamp + law parameters",
        },
        "bridge_laws": [
            {
                "name": "affine_composition",
                "identity": "(a_o,b_o) o (a_i,b_i) = (a_o*a_i, a_o*b_i+b_o) mod m",
            },
            {
                "name": "affine_inverse",
                "identity": "f^-1(y)=a^-1*(y-b) mod m",
                "available": inverse is not None,
            },
        ],
        "inverse_available": inverse is not None,
        "navigation_method": {
            "name": "post_ground_affine_timestamp_navigation",
            "formula": "x_t = f^(t-g)(x_g)",
            "cost": "O(log |t-g|)",
        },
        "verification_gate": {
            "ground_confirmed_by": "bounded sequential iteration",
            "future_verified_by": "algebraic identity f^(t-g)(f^g(x0)) = f^t(x0)",
        },
        "procedural_memory": {
            "definition": "M(G,f)={f^d(G) | d in coordinate_domain}",
            "stored_as": "ground + operation + navigation law, not enumerated states",
        },
    }
    receipt["receipt_digest"] = digest_payload(_receipt_without_digest(receipt), size=32)
    return receipt


def verify_ground_transform_receipt(receipt: Mapping[str, Any]) -> dict[str, Any]:
    """Verify the receipt digest and affine ground consistency."""
    # Math: verification recomputes receipt_digest and checks x_g=f^g(x_0) for
    # the affine law encoded by the operation coordinate.
    active = dict(receipt)
    expected_digest = digest_payload(_receipt_without_digest(active), size=32)
    op = active.get("operation", {}) if isinstance(active.get("operation"), Mapping) else {}
    ground = active.get("ground", {}) if isinstance(active.get("ground"), Mapping) else {}
    law = AffineTransformLaw(
        multiplier=int(op.get("multiplier", 1)),
        increment=int(op.get("increment", 0)),
        modulus=int(op.get("modulus", 2)),
    )
    expected_ground = iterate_law(law, int(ground.get("initial_state", 0)), int(ground.get("ground_timestamp", 0)))
    ground_match = expected_ground == int(ground.get("ground_state", -1))
    return {
        "schema": "rai.ground_transform_receipt.verify.v1",
        "receipt_digest_match": active.get("receipt_digest") == expected_digest,
        "ground_match": ground_match,
        "verified": bool(active.get("receipt_digest") == expected_digest and ground_match),
        "expected_receipt_digest": expected_digest,
        "expected_ground_state": expected_ground,
    }


def navigate_ground_transform(receipt: Mapping[str, Any], *, target_coordinate: int) -> dict[str, Any]:
    """Navigate a ground-transform receipt to a target timestamp."""
    # Math: given ground G=(g,x_g), compute d=t-g and x_t=f^d(x_g).  Certify by
    # comparing to f^t(x_0) under affine exponentiation.
    active = dict(receipt)
    op = active.get("operation", {}) if isinstance(active.get("operation"), Mapping) else {}
    ground = active.get("ground", {}) if isinstance(active.get("ground"), Mapping) else {}
    law = AffineTransformLaw(
        multiplier=int(op.get("multiplier", 1)),
        increment=int(op.get("increment", 0)),
        modulus=int(op.get("modulus", 2)),
    )
    g = int(ground.get("ground_timestamp", 0))
    t = int(target_coordinate)
    delta = t - g
    if delta < 0 and law.inverse() is None:
        raise ValueError("target before ground requires invertible operation")
    ground_state = int(ground.get("ground_state", 0)) % int(law.modulus)
    initial_state = int(ground.get("initial_state", 0)) % int(law.modulus)
    delta_power = power_affine_law(law, delta)
    target_power = power_affine_law(law, t)
    result_state = delta_power.law.apply(ground_state)
    algebraic_state = target_power.law.apply(initial_state)
    proven = result_state == algebraic_state
    result = {
        "schema": "rai.ground_transform_navigation.v1",
        "source_receipt_digest": active.get("receipt_digest"),
        "ground_digest": active.get("ground_digest"),
        "coordinate_type": active.get("coordinate_type"),
        "target_coordinate": t,
        "delta_from_ground": delta,
        "result_state": result_state,
        "result_digest": digest_payload({"ground_digest": active.get("ground_digest"), "target": t, "state": result_state}, size=24),
        "delta_power": delta_power.to_dict(),
        "proof": {
            "identity": "f^(t-g)(f^g(x0)) = f^t(x0)",
            "algebraic_state": algebraic_state,
            "algebraic_match": proven,
            "proven": proven,
        },
        "procedural_memory_read": {
            "address": {"ground_digest": active.get("ground_digest"), "coordinate": t},
            "method": "navigate, do not enumerate",
        },
    }
    result["navigation_digest"] = digest_payload(result, size=32)
    return result


__all__ = [
    "AffineTransformLaw",
    "PoweredAffineLaw",
    "build_affine_ground_transform_receipt",
    "canonical_json",
    "digest_payload",
    "iterate_law",
    "jsonable",
    "modular_inverse",
    "navigate_ground_transform",
    "power_affine_law",
    "verify_ground_transform_receipt",
]
