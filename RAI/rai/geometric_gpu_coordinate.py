"""Recoverable coordinates for GeometricGPU thread-index navigation.

GeometricGPU trains spatial orbit keys:

    register_r(thread_id) = f_r(thread_id)

This module wraps those per-register recurrences in a durable coordinate so a
kernel state at a given thread index can be reloaded, verified, and navigated
to another thread index.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Mapping, Sequence

from rai.byte_state_coordinate import (
    ByteLaneLaw,
    build_byte_state_coordinate,
    navigate_byte_state_coordinate,
    verify_byte_state_coordinate,
)
from rai.ground_transform_receipt import digest_payload, jsonable


SCHEMA = "rai.geometric_gpu_thread_coordinate.v1"


def canonical_json(value: Any) -> str:
    """Return canonical JSON for GPU coordinate digests."""
    # Math: J(x)=JSON(pi(x), sorted keys, compact separators) is the stable
    # byte grammar for kernel/thread coordinate hashes.
    return json.dumps(jsonable(value), sort_keys=True, separators=(",", ":"), ensure_ascii=True, default=repr)


def digest_bytes(value: bytes, *, size: int = 24) -> str:
    """Digest register bytes for a GPU thread coordinate."""
    # Math: BLAKE2b(b) compactly names the register byte vector.
    return hashlib.blake2b(bytes(value), digest_size=size).hexdigest()


def _field(value: Any, name: str, default: Any = None) -> Any:
    """Read a field from either an object or mapping."""
    # Math: object and dict kernel geometries project to one coordinate schema.
    if isinstance(value, Mapping):
        return value.get(name, default)
    return getattr(value, name, default)


def _coordinate_without_digest(coordinate: Mapping[str, Any]) -> dict[str, Any]:
    """Remove self-referential digest before hashing."""
    # Math: digest(x without digest(x)) avoids a digest fixed-point problem.
    return {str(key): value for key, value in coordinate.items() if str(key) != "coordinate_digest"}


def _orbit_key_to_lane_law(key: Any, *, lane_index: int, fallback_value: int | None = None) -> ByteLaneLaw:
    """Convert a GeometricGPU OrbitKey into a ByteLaneLaw."""
    # Math: an OrbitKey is exactly a recurrence law over Z/mZ:
    # x_n=sum_j c_j x_(n-1-j) mod m.
    if key is None:
        return ByteLaneLaw(
            lane_index=lane_index,
            modulus=2,
            model_kind="fallback_last_observed",
            observed_values=(int(fallback_value or 0),),
            match_rate=0.0,
        )
    return ByteLaneLaw(
        lane_index=lane_index,
        modulus=int(_field(key, "modulus", 2**64)),
        model_kind="recurrence",
        coefficients=tuple(int(item) for item in _field(key, "coefficients", ())),
        initial_conditions=tuple(int(item) for item in _field(key, "initial_conditions", ())),
        match_rate=1.0,
    )


def lane_laws_from_kernel_geometry(
    kernel_geometry: Any,
    *,
    fallback_state: Sequence[int] | None = None,
) -> tuple[ByteLaneLaw, ...]:
    """Convert GeometricGPU kernel geometry into per-register lane laws."""
    # Math: the kernel state over thread ids is a direct product of register
    # recurrences, one lane per register.
    spatial_keys = list(_field(kernel_geometry, "spatial_keys", ()))
    if not spatial_keys:
        raise ValueError("kernel_geometry must expose spatial_keys")
    fallbacks = list(fallback_state or [])
    laws = []
    for idx, key in enumerate(spatial_keys):
        fallback = fallbacks[idx] if idx < len(fallbacks) else None
        laws.append(_orbit_key_to_lane_law(key, lane_index=idx, fallback_value=fallback))
    return tuple(laws)


def build_geometric_gpu_thread_coordinate(
    *,
    kernel_geometry: Any,
    thread_id: int,
    kernel_name: str | None = None,
    expected_register_state: Sequence[int] | None = None,
    metadata: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Build a recoverable coordinate for a GeometricGPU kernel thread."""
    # Math: register vector R_i at thread i is sigma_i for the spatial law
    # product L=(L_0,...,L_r); ByteStateCoordinate stores sigma_i and L.
    name = str(kernel_name or _field(kernel_geometry, "kernel_name", "geometric_gpu_kernel"))
    laws = lane_laws_from_kernel_geometry(kernel_geometry, fallback_state=expected_register_state)
    byte_coordinate = build_byte_state_coordinate(
        substrate_id=f"geometric_gpu.{name}",
        lane_laws=laws,
        timestamp=int(thread_id),
        algebra_basis={
            "kind": "direct_product",
            "rings": "GeometricGPU register lanes over Z/mZ",
            "coordinate_axis": "thread_id",
        },
        coherence={
            "spatial_coverage": float(_field(kernel_geometry, "spatial_coverage", 0.0)),
            "expected_state_available": expected_register_state is not None,
        },
        metadata={
            "kernel_name": name,
            "thread_id": int(thread_id),
            "coordinate_axis": "thread_id",
            "training_threads": int(_field(kernel_geometry, "training_threads", 0)),
            "compile_time_ms": float(_field(kernel_geometry, "compile_time_ms", 0.0)),
            **dict(metadata or {}),
        },
    )
    expected_match = None
    if expected_register_state is not None:
        expected = [int(item) % int(laws[idx].modulus) for idx, item in enumerate(expected_register_state)]
        expected_match = expected == list(byte_coordinate["state_vector"])

    coordinate: dict[str, Any] = {
        "schema": SCHEMA,
        "kernel_name": name,
        "coordinate_axis": "thread_id",
        "thread_id": int(thread_id),
        "byte_state_coordinate": byte_coordinate,
        "kernel_geometry": {
            "modulus": int(_field(kernel_geometry, "modulus", 0)),
            "n_registers": int(_field(kernel_geometry, "n_registers", len(laws))),
            "spatial_coverage": float(_field(kernel_geometry, "spatial_coverage", 0.0)),
            "training_threads": int(_field(kernel_geometry, "training_threads", 0)),
        },
        "expected_register_state": list(expected_register_state) if expected_register_state is not None else None,
        "proof": {
            "identity": "register_r(thread_id)=recurrence_r(thread_id)",
            "byte_coordinate_verified": verify_byte_state_coordinate(byte_coordinate)["verified"],
            "expected_state_match": expected_match,
            "proven": bool(
                verify_byte_state_coordinate(byte_coordinate)["verified"]
                and (expected_match is not False)
                and byte_coordinate.get("proof", {}).get("proven")
            ),
        },
        "metadata": dict(metadata or {}),
    }
    coordinate["coordinate_digest"] = digest_payload(_coordinate_without_digest(coordinate), size=32)
    return coordinate


def verify_geometric_gpu_thread_coordinate(coordinate: Mapping[str, Any]) -> dict[str, Any]:
    """Verify a GeometricGPU thread coordinate."""
    # Math: verification delegates lane-law replay to ByteStateCoordinate and
    # checks the wrapper digest and optional closed-form expected state.
    active = dict(coordinate)
    byte_coordinate = active.get("byte_state_coordinate", {})
    byte_verification = verify_byte_state_coordinate(byte_coordinate)
    expected_raw = active.get("expected_register_state")
    expected_match = None
    if expected_raw is not None:
        expected = [int(item) for item in expected_raw]
        expected_match = expected == list(byte_coordinate.get("state_vector", []))
    expected_coordinate_digest = digest_payload(_coordinate_without_digest(active), size=32)
    verified = (
        active.get("schema") == SCHEMA
        and byte_verification["verified"]
        and active.get("coordinate_digest") == expected_coordinate_digest
        and expected_match is not False
    )
    return {
        "schema": "rai.geometric_gpu_thread_coordinate.verify.v1",
        "verified": bool(verified),
        "schema_match": active.get("schema") == SCHEMA,
        "byte_coordinate_verified": bool(byte_verification["verified"]),
        "expected_state_match": expected_match,
        "coordinate_digest_match": active.get("coordinate_digest") == expected_coordinate_digest,
        "expected_coordinate_digest": expected_coordinate_digest,
        "byte_verification": byte_verification,
    }


def navigate_geometric_gpu_thread_coordinate(
    coordinate: Mapping[str, Any],
    *,
    target_thread_id: int,
    expected_register_state: Sequence[int] | None = None,
) -> dict[str, Any]:
    """Navigate a GPU thread coordinate to another thread id."""
    # Math: thread navigation is the same recurrence read with coordinate
    # variable i instead of time t: R(target)=L^(target-source)R(source).
    active = dict(coordinate)
    verification = verify_geometric_gpu_thread_coordinate(active)
    if not verification["verified"]:
        raise ValueError("cannot navigate an unverified GeometricGPU thread coordinate")
    read = navigate_byte_state_coordinate(active["byte_state_coordinate"], target_timestamp=int(target_thread_id))
    expected_match = None
    if expected_register_state is not None:
        expected = [int(item) for item in expected_register_state]
        expected_match = expected == list(read["result_state_vector"])
    result = {
        "schema": "rai.geometric_gpu_thread_coordinate.navigation.v1",
        "source_coordinate_digest": active.get("coordinate_digest"),
        "kernel_name": active.get("kernel_name"),
        "coordinate_axis": "thread_id",
        "source_thread_id": int(active.get("thread_id", 0)),
        "target_thread_id": int(target_thread_id),
        "register_state": read["result_state_vector"],
        "register_state_hex": read["result_state_hex"],
        "byte_navigation": read,
        "expected_register_state": list(expected_register_state) if expected_register_state is not None else None,
        "proof": {
            "identity": "resumed spatial-orbit read equals absolute register recurrence",
            "byte_navigation_proven": bool(read.get("proof", {}).get("proven")),
            "expected_state_match": expected_match,
            "proven": bool(read.get("proof", {}).get("proven") and expected_match is not False),
        },
    }
    result["navigation_digest"] = digest_payload(result, size=32)
    return result


def save_geometric_gpu_thread_coordinate(path: Path, coordinate: Mapping[str, Any]) -> None:
    """Persist a GeometricGPU thread coordinate as JSON."""
    # Math: the wrapper and inner byte coordinate are finite JSON proof data.
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(jsonable(coordinate), indent=2, sort_keys=True), encoding="utf-8")


def load_geometric_gpu_thread_coordinate(path: Path) -> dict[str, Any]:
    """Load a GeometricGPU thread coordinate from JSON."""
    # Math: loading restores the finite proof coordinate for digest replay.
    return json.loads(path.read_text(encoding="utf-8"))


__all__ = [
    "SCHEMA",
    "build_geometric_gpu_thread_coordinate",
    "lane_laws_from_kernel_geometry",
    "load_geometric_gpu_thread_coordinate",
    "navigate_geometric_gpu_thread_coordinate",
    "save_geometric_gpu_thread_coordinate",
    "verify_geometric_gpu_thread_coordinate",
]
