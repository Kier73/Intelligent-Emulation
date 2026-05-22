"""RAI bridge for Byte Channel coordinate emission.

The Byte Channel LFSR is the cleanest substrate for proving that RAI can turn
an observed byte process into durable procedural memory. This bridge builds a
GF(2)^n coordinate, verifies it against Byte Channel's physical stepping model,
and stores the coordinate in RAI's coordinate memory.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from rai.coordinate_memory import store_coordinate_artifact, verify_coordinate_memory_index
from rai.gf2_state_coordinate import (
    build_galois_lfsr_coordinate,
    navigate_gf2_state_coordinate,
    verify_gf2_state_coordinate,
)
from rai.ground_transform_receipt import digest_payload, jsonable


SCHEMA = "rai.byte_channel_lfsr_coordinate_probe.v1"


def _workspace_root() -> Path:
    """Return the Intelligent Emulation workspace root."""
    # Math: RAI/rai/module.py has workspace root two parents above RAI.
    return Path(__file__).resolve().parents[2]


def _load_byte_channel_lfsr() -> tuple[Any, dict[int, int]]:
    """Import Byte Channel's Galois LFSR implementation."""
    # Math: this binds the coordinate proof to the same transition substrate
    # used by Byte Channel rather than to a duplicate local toy model.
    byte_channel = _workspace_root() / "Byte Channel"
    if str(byte_channel) not in sys.path:
        sys.path.insert(0, str(byte_channel))
    from reservoir_byte_interpreter import GaloisLFSR, MAXIMAL_POLYNOMIALS

    return GaloisLFSR, dict(MAXIMAL_POLYNOMIALS)


def _physical_lfsr_state(*, width: int, seed: int, polynomial: int, timestamp: int) -> tuple[int, int]:
    """Run Byte Channel's physical LFSR model to a timestamp."""
    # Math: repeated transition computes s_t=T^t(s_0), the sequential ground
    # truth used to check the closed GF(2) coordinate read.
    GaloisLFSR, _ = _load_byte_channel_lfsr()
    lfsr = GaloisLFSR(width=width, seed=seed, polynomial=polynomial)
    for _ in range(int(timestamp)):
        lfsr.step()
    return int(lfsr.state), int(lfsr.total_transistor_ops)


def run_byte_channel_lfsr_coordinate_probe(
    state_root: Path,
    *,
    width: int = 16,
    seed: int = 0xACE1,
    timestamp: int = 128,
    target_timestamp: int = 4096,
) -> dict[str, Any]:
    """Build, verify, navigate, and persist a Byte Channel LFSR coordinate."""
    # Math: coordinate state is s_g=A^g*s_0 over GF(2)^n; navigation proves
    # A^(t-g)s_g=A^t*s_0 while the physical LFSR provides sequential evidence.
    if target_timestamp < timestamp:
        raise ValueError("target_timestamp must be >= timestamp")
    state_root = Path(state_root).resolve()
    _, polynomials = _load_byte_channel_lfsr()
    if int(width) not in polynomials:
        raise ValueError(f"Byte Channel has no maximal polynomial for width {width}")
    polynomial = int(polynomials[int(width)])
    coordinate = build_galois_lfsr_coordinate(
        width=int(width),
        polynomial=polynomial,
        seed=int(seed),
        timestamp=int(timestamp),
        substrate_id="byte_channel.reservoir_galois_lfsr",
        metadata={
            "source_file": str(_workspace_root() / "Byte Channel" / "reservoir_byte_interpreter.py"),
            "emission": "rai_byte_channel_bridge",
        },
    )
    verification = verify_gf2_state_coordinate(coordinate)
    physical_ground, ground_ops = _physical_lfsr_state(
        width=int(width),
        seed=int(seed),
        polynomial=polynomial,
        timestamp=int(timestamp),
    )
    navigation = navigate_gf2_state_coordinate(coordinate, target_timestamp=int(target_timestamp))
    physical_target, target_ops = _physical_lfsr_state(
        width=int(width),
        seed=int(seed),
        polynomial=polynomial,
        timestamp=int(target_timestamp),
    )
    ground_match = physical_ground == int(coordinate["state_int"])
    target_match = physical_target == int(navigation["result_state_int"])
    store = store_coordinate_artifact(
        state_root,
        coordinate,
        family="byte_channel_lfsr",
        source="Byte Channel/reservoir_byte_interpreter.py",
        verified=bool(verification["verified"] and ground_match),
    )
    index_verification = verify_coordinate_memory_index(state_root)
    saved_ops = max(0, int(target_ops) - int(ground_ops))
    result: dict[str, Any] = {
        "schema": SCHEMA,
        "status": "passed"
        if verification["verified"] and ground_match and navigation["proof"]["proven"] and target_match and index_verification["verified"]
        else "failed",
        "passed": bool(
            verification["verified"]
            and ground_match
            and navigation["proof"]["proven"]
            and target_match
            and index_verification["verified"]
        ),
        "coordinate_digest": coordinate["coordinate_digest"],
        "coordinate_path": store["artifact_path"],
        "index_path": store["index_path"],
        "width": int(width),
        "seed": int(seed),
        "polynomial": polynomial,
        "timestamp": int(timestamp),
        "target_timestamp": int(target_timestamp),
        "ground_state_int": int(coordinate["state_int"]),
        "ground_state_hex": coordinate["state_hex"],
        "physical_ground_state_int": physical_ground,
        "ground_match": bool(ground_match),
        "target_state_int": int(navigation["result_state_int"]),
        "physical_target_state_int": physical_target,
        "target_match": bool(target_match),
        "transistor_ops_avoided_after_ground": saved_ops,
        "coordinate_verification": verification,
        "navigation": navigation,
        "coordinate_store": store,
        "index_verification": index_verification,
    }
    out_path = state_root / "coordinate_memory" / "byte_channel_lfsr_probe.json"
    result["probe_path"] = str(out_path)
    result["probe_digest"] = digest_payload({k: v for k, v in result.items() if k != "probe_digest"}, size=32)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(jsonable(result), indent=2, sort_keys=True), encoding="utf-8")
    return result


__all__ = [
    "SCHEMA",
    "run_byte_channel_lfsr_coordinate_probe",
]
