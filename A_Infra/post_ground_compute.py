from __future__ import annotations

"""Post-ground compute navigation for the Virtual Layer.

The module proves one exact theorem-class from the compressed VL theory:
once hardware confirms a ground state for an affine byte-ring law, future
timestamps can be reached by algebraic navigation instead of sequential ticks.
"""

import hashlib
import json
import math
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, Sequence


SCHEMA = "intelligent_emulation.post_ground_compute.v1"
State = int | tuple[int, ...]


@dataclass(frozen=True)
class AffineLaw:
    """One affine transform x -> a*x+b over a finite modular byte ring."""

    multiplier: int
    increment: State
    modulus: int


@dataclass(frozen=True)
class PowerResult:
    """A powered affine law plus the algebraic navigation cost."""

    law: AffineLaw
    exponent: int
    bit_length: int
    popcount: int
    compose_steps: int
    square_steps: int


def jsonable(value: Any) -> Any:
    # Math: jsonable projects Python state into a finite JSON coordinate so
    # equal grounds, laws, and events hash to equal addresses.
    if isinstance(value, Mapping):
        return {str(key): jsonable(item) for key, item in value.items()}
    if isinstance(value, tuple):
        return [jsonable(item) for item in value]
    if isinstance(value, list):
        return [jsonable(item) for item in value]
    if isinstance(value, set):
        return [jsonable(item) for item in sorted(value, key=repr)]
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, bytes):
        return value.hex()
    return value


def canonical_json(value: Any) -> str:
    # Math: canonical JSON J(x) is the stable byte representation for the
    # ground-address and proof-event digest functions.
    return json.dumps(jsonable(value), sort_keys=True, separators=(",", ":"), ensure_ascii=True, default=repr)


def digest_payload(value: Any, *, size: int = 24) -> str:
    # Math: BLAKE2b(J(x)) maps each finite proof coordinate to a compact
    # cryptographic address in the Virtual Layer receipt space.
    return hashlib.blake2b(canonical_json(value).encode("utf-8"), digest_size=size).hexdigest()


def utc_now() -> str:
    # Math: UTC wall time is metadata only; proof identity comes from digests.
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _event_path(state_root: str | Path) -> Path:
    # Math: all post-ground events for one state root form one ordered chain.
    return Path(state_root).resolve() / "post_ground_compute" / "events.jsonl"


def _read_event_rows(path: Path) -> list[dict[str, Any]]:
    # Math: reading the JSONL chain recovers the finite event sequence E_0..E_n.
    if not path.exists():
        return []
    rows: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            raw = json.loads(line)
            if isinstance(raw, Mapping):
                rows.append(dict(raw))
    return rows


def _coerce_nonnegative_int(value: Any, *, name: str) -> int:
    # Math: timestamps and ring sizes are natural-number coordinates.
    n = int(value)
    if n < 0:
        raise ValueError(f"{name} must be nonnegative")
    return n


def _modulus_from_payload(payload: Mapping[str, Any]) -> tuple[int, int | None]:
    # Math: Z/mZ is the finite byte ring; bits select m=2^bits unless an
    # explicit positive modulus coordinate is supplied.
    if "modulus" in payload:
        modulus = int(payload["modulus"])
        if modulus <= 1:
            raise ValueError("modulus must be greater than 1")
        return modulus, None
    bits = int(payload.get("bits", 64))
    if bits <= 0:
        raise ValueError("bits must be positive")
    return 1 << bits, bits


def _coerce_state(value: Any, *, modulus: int, name: str = "state") -> State:
    # Math: every scalar or vector state is reduced into the ring Z/mZ.
    if isinstance(value, (list, tuple)):
        return tuple(int(item) % modulus for item in value)
    if isinstance(value, bool):
        return int(value) % modulus
    if isinstance(value, int):
        return value % modulus
    raise ValueError(f"{name} must be an int or list of ints")


def _state_width(state: State) -> int:
    # Math: scalar states have dimension 1; vector states have coordinate count.
    return len(state) if isinstance(state, tuple) else 1


def _expand_state(value: State, *, width: int, modulus: int, name: str) -> State:
    # Math: scalar increments broadcast to every vector coordinate; vector
    # increments must live in the same product ring dimension as the state.
    if width == 1:
        if isinstance(value, tuple):
            if len(value) != 1:
                raise ValueError(f"{name} vector width does not match scalar state")
            return int(value[0]) % modulus
        return int(value) % modulus
    if isinstance(value, tuple):
        if len(value) != width:
            raise ValueError(f"{name} vector width does not match state")
        return tuple(int(item) % modulus for item in value)
    return tuple(int(value) % modulus for _ in range(width))


def _state_to_json(state: State) -> int | list[int]:
    # Math: JSON output preserves scalar rank and projects vectors to arrays.
    return list(state) if isinstance(state, tuple) else int(state)


def _map_state(state: State, fn: Any) -> State:
    # Math: product-ring maps apply the same scalar function to each coordinate.
    if isinstance(state, tuple):
        return tuple(fn(item, index) for index, item in enumerate(state))
    return int(fn(int(state), 0))


def _add_states(left: State, right: State, *, modulus: int) -> State:
    # Math: addition in Z/mZ or (Z/mZ)^d is coordinate-wise modulo m.
    if isinstance(left, tuple) or isinstance(right, tuple):
        left_tuple = left if isinstance(left, tuple) else tuple(int(left) for _ in range(len(right)))  # type: ignore[arg-type]
        right_tuple = right if isinstance(right, tuple) else tuple(int(right) for _ in range(len(left_tuple)))
        if len(left_tuple) != len(right_tuple):
            raise ValueError("state widths do not match")
        return tuple((int(a) + int(b)) % modulus for a, b in zip(left_tuple, right_tuple))
    return (int(left) + int(right)) % modulus


def _mul_state_scalar(scalar: int, state: State, *, modulus: int) -> State:
    # Math: scalar multiplication in the product ring distributes over each
    # state coordinate modulo m.
    return _map_state(state, lambda item, _index: (int(scalar) * int(item)) % modulus)


def _law_to_dict(law: AffineLaw) -> dict[str, Any]:
    # Math: the affine law coordinate is (a,b,m), where b may be a vector.
    return {"multiplier": law.multiplier, "increment": _state_to_json(law.increment), "modulus": law.modulus}


def _power_to_dict(power: PowerResult) -> dict[str, Any]:
    # Math: exponentiation cost is the bit-length plus set-bit composition
    # count required to compute f^n by repeated squaring.
    return {
        "law": _law_to_dict(power.law),
        "exponent": power.exponent,
        "bit_length": power.bit_length,
        "popcount": power.popcount,
        "compose_steps": power.compose_steps,
        "square_steps": power.square_steps,
        "navigation_steps": power.compose_steps + power.square_steps,
    }


def coerce_affine_law(payload: Mapping[str, Any], *, initial: State, modulus: int) -> AffineLaw:
    # Math: payload bytes select one affine codonic law f(x)=a*x+b over Z/mZ.
    width = _state_width(initial)
    multiplier = int(payload.get("multiplier", payload.get("a", 1))) % modulus
    raw_increment = payload.get("increment", payload.get("b", 0))
    increment = _expand_state(_coerce_state(raw_increment, modulus=modulus, name="increment"), width=width, modulus=modulus, name="increment")
    return AffineLaw(multiplier=multiplier, increment=increment, modulus=modulus)


def apply_affine_once(state: State, law: AffineLaw) -> State:
    # Math: one hardware tick applies f(x)=a*x+b mod m to each state coordinate.
    scaled = _mul_state_scalar(law.multiplier, state, modulus=law.modulus)
    return _add_states(scaled, law.increment, modulus=law.modulus)


def compose_affine(outer: AffineLaw, inner: AffineLaw) -> AffineLaw:
    # Math: (outer o inner)(x)=a_o*(a_i*x+b_i)+b_o, so composition is
    # (a_o*a_i, a_o*b_i+b_o) over the same finite ring.
    if outer.modulus != inner.modulus:
        raise ValueError("cannot compose laws with different moduli")
    modulus = outer.modulus
    multiplier = (outer.multiplier * inner.multiplier) % modulus
    increment = _add_states(_mul_state_scalar(outer.multiplier, inner.increment, modulus=modulus), outer.increment, modulus=modulus)
    return AffineLaw(multiplier=multiplier, increment=increment, modulus=modulus)


def power_affine_law(law: AffineLaw, exponent: int) -> PowerResult:
    # Math: exponentiation by squaring computes f^n under function composition
    # in O(log n), replacing n sequential applications when n is large.
    n = _coerce_nonnegative_int(exponent, name="exponent")
    identity_increment = tuple(0 for _ in range(_state_width(law.increment))) if isinstance(law.increment, tuple) else 0
    result = AffineLaw(multiplier=1 % law.modulus, increment=identity_increment, modulus=law.modulus)
    base = law
    compose_steps = 0
    square_steps = 0
    remaining = n
    while remaining:
        if remaining & 1:
            result = compose_affine(base, result)
            compose_steps += 1
        remaining >>= 1
        if remaining:
            base = compose_affine(base, base)
            square_steps += 1
    return PowerResult(
        law=result,
        exponent=n,
        bit_length=n.bit_length(),
        popcount=n.bit_count(),
        compose_steps=compose_steps,
        square_steps=square_steps,
    )


def apply_powered_law(state: State, power: PowerResult) -> State:
    # Math: applying f^n to a ground state is one affine map application after
    # the powered law has been navigated algebraically.
    return apply_affine_once(state, power.law)


def iterate_affine(state: State, law: AffineLaw, steps: int) -> State:
    # Math: exact hardware grounding is the sequential recurrence x_{t+1}=f(x_t).
    current = state
    for _ in range(_coerce_nonnegative_int(steps, name="steps")):
        current = apply_affine_once(current, law)
    return current


def _event_digest_basis(event: Mapping[str, Any]) -> dict[str, Any]:
    # Math: event digests exclude their own digest field, making the chain
    # self-referentially verifiable without a fixed point.
    return {str(key): value for key, value in event.items() if str(key) != "event_digest"}


def append_post_ground_event(state_root: str | Path, event: Mapping[str, Any]) -> dict[str, Any]:
    # Math: E_i binds previous_event_digest, ground_digest, and result_digest,
    # creating an append-only proof chain for post-ground navigation.
    path = _event_path(state_root)
    rows = _read_event_rows(path)
    previous = str(rows[-1].get("event_digest", "")) if rows else ""
    row = dict(event)
    row.update(
        {
            "schema": SCHEMA,
            "kind": "post_ground_navigation_event",
            "sequence": len(rows),
            "created_at": utc_now(),
            "previous_event_digest": previous,
        }
    )
    row["event_digest"] = digest_payload(_event_digest_basis(row), size=24)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(canonical_json(row) + "\n")
    row["event_path"] = str(path)
    return row


def read_post_ground_events(state_root: str | Path, *, limit: int = 20) -> dict[str, Any]:
    # Math: verification recomputes each event hash and previous pointer, so
    # the JSONL chain is a finite proof sequence rather than a plain log.
    path = _event_path(state_root)
    rows = _read_event_rows(path)
    verified = True
    previous = ""
    for index, row in enumerate(rows):
        expected = digest_payload(_event_digest_basis(row), size=24)
        verified = verified and row.get("event_digest") == expected and row.get("previous_event_digest", "") == previous and int(row.get("sequence", -1)) == index
        previous = str(row.get("event_digest", ""))
    return {
        "schema": SCHEMA,
        "kind": "post_ground_event_chain",
        "event_path": str(path),
        "event_count": len(rows),
        "verified": verified,
        "latest_event_digest": previous,
        "events": rows[-int(limit) :],
    }


def navigate_post_ground(payload: Mapping[str, Any], *, state_root: str | Path) -> dict[str, Any]:
    # Math: the theorem path is initial x_0, paid ground x_g=f^g(x_0), and
    # target x_t=f^(t-g)(x_g), with equality certified by f^(t-g)o f^g=f^t.
    active = dict(payload or {})
    operation = str(active.get("operation", "affine_mod"))
    if operation not in {"affine_mod", "repeated_add_mod", "lcg"}:
        raise ValueError("operation must be affine_mod, repeated_add_mod, or lcg")
    modulus, bits = _modulus_from_payload(active)
    initial = _coerce_state(active.get("initial", active.get("initial_state", 0)), modulus=modulus, name="initial")
    law = coerce_affine_law(active, initial=initial, modulus=modulus)
    ground_timestamp = _coerce_nonnegative_int(active.get("ground_timestamp", 0), name="ground_timestamp")
    target_timestamp = _coerce_nonnegative_int(active.get("target_timestamp", active.get("timestamp", ground_timestamp)), name="target_timestamp")
    if target_timestamp < ground_timestamp:
        raise ValueError("target_timestamp must be greater than or equal to ground_timestamp")
    max_exact_ground_steps = _coerce_nonnegative_int(active.get("max_exact_ground_steps", 1_000_000), name="max_exact_ground_steps")
    if ground_timestamp > max_exact_ground_steps:
        raise ValueError("ground_timestamp exceeds max_exact_ground_steps for local proof")

    ground_state = iterate_affine(initial, law, ground_timestamp)
    delta_timestamp = target_timestamp - ground_timestamp
    ground_power = power_affine_law(law, ground_timestamp)
    delta_power = power_affine_law(law, delta_timestamp)
    target_power = power_affine_law(law, target_timestamp)
    composed = compose_affine(delta_power.law, ground_power.law)
    result_state = apply_powered_law(ground_state, delta_power)
    algebraic_state = apply_powered_law(initial, target_power)

    max_exact_verification_steps = _coerce_nonnegative_int(active.get("max_exact_verification_steps", 100_000), name="max_exact_verification_steps")
    exact_target_state: State | None = None
    exact_target_match: bool | None = None
    if target_timestamp <= max_exact_verification_steps:
        exact_target_state = iterate_affine(initial, law, target_timestamp)
        exact_target_match = exact_target_state == result_state

    ground_digest = digest_payload({"law": _law_to_dict(law), "timestamp": ground_timestamp, "state": _state_to_json(ground_state)}, size=24)
    result_digest = digest_payload({"law": _law_to_dict(law), "timestamp": target_timestamp, "state": _state_to_json(result_state)}, size=24)
    algebraic_identity = composed == target_power.law
    algebraic_match = algebraic_state == result_state
    range_closed = all(0 <= int(item) < modulus for item in (result_state if isinstance(result_state, tuple) else (result_state,)))
    proven = bool(algebraic_identity and algebraic_match and range_closed and (exact_target_match is not False))

    navigation_steps = delta_power.compose_steps + delta_power.square_steps
    replaced_steps = delta_timestamp
    event = append_post_ground_event(
        state_root,
        {
            "operation": operation,
            "law_digest": digest_payload(_law_to_dict(law), size=16),
            "ground_timestamp": ground_timestamp,
            "target_timestamp": target_timestamp,
            "ground_digest": ground_digest,
            "result_digest": result_digest,
            "algebraic_identity": algebraic_identity,
            "proven": proven,
        },
    )
    return {
        "schema": SCHEMA,
        "kind": "post_ground_navigation_result",
        "status": "modeled" if proven else "failed",
        "operation": operation,
        "ring": {"modulus": modulus, "bits": bits},
        "law": _law_to_dict(law),
        "initial": {"timestamp": 0, "state": _state_to_json(initial)},
        "ground": {
            "timestamp": ground_timestamp,
            "state": _state_to_json(ground_state),
            "ground_digest": ground_digest,
            "hardware_steps_paid": ground_timestamp,
        },
        "navigation": {
            "target_timestamp": target_timestamp,
            "delta_timestamp": delta_timestamp,
            "delta_power": _power_to_dict(delta_power),
            "result": _state_to_json(result_state),
            "result_digest": result_digest,
        },
        "proof": {
            "theorem": "f^(t-g)(f^g(x0)) = f^t(x0) for affine maps over Z/mZ under composition",
            "ground_power": _power_to_dict(ground_power),
            "target_power": _power_to_dict(target_power),
            "composed_delta_ground_law": _law_to_dict(composed),
            "algebraic_identity": algebraic_identity,
            "algebraic_match": algebraic_match,
            "range_closed": range_closed,
            "exact_target_checked": exact_target_state is not None,
            "exact_target_match": exact_target_match,
            "proven": proven,
        },
        "economics": {
            "hardware_steps_paid": ground_timestamp,
            "hardware_steps_replaced": replaced_steps,
            "navigation_steps": navigation_steps,
            "sequential_steps_from_initial": target_timestamp,
            "post_ground_collapse_ratio": float(replaced_steps / max(1, navigation_steps)),
            "amortization_note": "ground is paid once; future timestamps reuse the same law and ground coordinate",
        },
        "event": event,
        "event_chain": read_post_ground_events(state_root, limit=5),
        "result": _state_to_json(result_state),
    }


__all__ = [name for name in globals() if not name.startswith("_")]
