"""External observation coordinates for RAI.

This module turns persisted ``external_bytes`` fetch artifacts into a durable
coordinate-memory object. It does not perform network access; it verifies the
bytes already admitted through the external channel and records whether the
world aperture is empty, grounded, or contradictory.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Mapping

from rai.coordinate_memory import store_coordinate_artifact, verify_coordinate_memory_index
from rai.ground_transform_receipt import digest_payload, jsonable


SCHEMA = "rai.external_observation_index.v1"
OBSERVATION_SCHEMA = "rai.external_observation.v1"


def _read_json(path: Path) -> dict[str, Any] | None:
    """Read one JSON object from disk if it exists and parses."""
    # Math: JSON parsing is a partial map bytes -> object; invalid receipts are
    # kept as failed observations instead of inferred absence.
    try:
        value = json.loads(Path(path).read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None
    return value if isinstance(value, dict) else None


def _index_without_digest(index: Mapping[str, Any]) -> dict[str, Any]:
    """Remove the self-reference before hashing an observation index."""
    # Math: H(O without H(O)) gives the observation coordinate a content address
    # without requiring a cryptographic fixed point.
    return {
        str(key): value
        for key, value in index.items()
        if str(key) not in {"external_observation_digest", "observation_store", "index_verification"}
    }


def _sha256_hex(data: bytes) -> str:
    """Return the SHA-256 digest of observed bytes."""
    # Math: sha256 maps the finite byte string b to an external content label
    # used for equality against the fetch receipt.
    return hashlib.sha256(data).hexdigest()


def _receipt_pairs(state_root: Path) -> list[tuple[Path, Path]]:
    """Return ``(body_path, receipt_path)`` pairs under ``external_bytes``."""
    # Math: the external observation relation pairs a receipt r with a byte body
    # b when both share the same persisted stem.
    root = Path(state_root).resolve() / "external_bytes"
    if not root.is_dir():
        return []
    pairs: list[tuple[Path, Path]] = []
    for receipt_path in sorted(root.glob("*.receipt.json")):
        stem = receipt_path.name.removesuffix(".receipt.json")
        pairs.append((root / f"{stem}.bin", receipt_path))
    return pairs


def _observation_from_pair(body_path: Path, receipt_path: Path) -> dict[str, Any]:
    """Verify one persisted external byte artifact against its receipt."""
    # Math: an observation o=(source,b,H(b),len(b)) verifies iff the declared
    # digest and declared length equal the observed body bytes on disk.
    receipt = _read_json(receipt_path) or {}
    body_exists = Path(body_path).is_file()
    body = body_path.read_bytes() if body_exists else b""
    observed_sha256 = _sha256_hex(body) if body_exists else ""
    declared_sha256 = str(receipt.get("sha256_hex", "")).lower()
    declared_len = int(receipt.get("byte_len", -1)) if str(receipt.get("byte_len", "")).lstrip("-").isdigit() else -1
    schema_match = receipt.get("schema") == "rai.external_fetch.v1"
    sha256_match = bool(body_exists and declared_sha256 and observed_sha256 == declared_sha256)
    byte_len_match = bool(body_exists and declared_len == len(body))
    verified = bool(schema_match and sha256_match and byte_len_match)
    observation: dict[str, Any] = {
        "schema": OBSERVATION_SCHEMA,
        "source_schema": receipt.get("schema", ""),
        "url": receipt.get("url", ""),
        "body_path": str(body_path),
        "receipt_path": str(receipt_path),
        "body_exists": body_exists,
        "byte_len": len(body) if body_exists else 0,
        "declared_byte_len": declared_len,
        "sha256_hex": observed_sha256,
        "declared_sha256_hex": declared_sha256,
        "verified": verified,
        "proof": {
            "schema_match": schema_match,
            "sha256_match": sha256_match,
            "byte_len_match": byte_len_match,
            "identity": "verified iff receipt.schema matches and SHA256(body), len(body) equal declared receipt fields",
        },
        "math": "o=(source,b,H(b),|b|); verified(o) iff H(b)=receipt.sha256 and |b|=receipt.byte_len",
    }
    observation["observation_digest"] = digest_payload(observation, size=24)
    return jsonable(observation)


def build_external_observation_index(state_root: Path) -> dict[str, Any]:
    """Build a digest-bound index of persisted external observations."""
    # Math: O={o_i} is a finite world-contact coordinate. The aperture is
    # grounded when |O|>0 and every o_i verifies against its bytes.
    root = Path(state_root).resolve()
    observations = [_observation_from_pair(body, receipt) for body, receipt in _receipt_pairs(root)]
    verified = [item for item in observations if bool(item.get("verified"))]
    failed = [item for item in observations if not bool(item.get("verified"))]
    grounded = bool(observations) and len(verified) == len(observations)
    index: dict[str, Any] = {
        "schema": SCHEMA,
        "state_root": str(root),
        "observation_count": len(observations),
        "verified_observation_count": len(verified),
        "failed_observation_count": len(failed),
        "grounded": grounded,
        "passed": len(failed) == 0,
        "observations": observations,
        "world_aperture": {
            "mode": "persisted_external_bytes",
            "status": "grounded" if grounded else ("empty" if not observations else "contradicted"),
            "math": "external_contact = exists o in O with verified(o); contradiction = exists o in O with not verified(o)",
        },
        "proof": {
            "identity": "external_observation_digest = H(index without external_observation_digest)",
            "all_observations_verified": bool(observations) and len(verified) == len(observations),
            "no_contradicted_observations": len(failed) == 0,
        },
        "limitations": [
            "This coordinate verifies persisted external bytes; it does not itself perform network access.",
            "An empty aperture passes consistency but is not grounded world contact.",
            "Freshness, source authority, and semantic truth remain separate proof obligations.",
        ],
    }
    index["external_observation_digest"] = digest_payload(_index_without_digest(index), size=32)
    return jsonable(index)


def write_external_observation_index(state_root: Path) -> dict[str, Any]:
    """Persist the external observation index and register it in coordinate memory."""
    # Math: write(O) gives the current world-contact aperture a durable address
    # so policy can distinguish closed, grounded, and contradictory observation.
    root = Path(state_root).resolve()
    out_dir = root / "external_grounding"
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / "observations.json"
    index = build_external_observation_index(root)
    index["manifest_path"] = str(path)
    index["external_observation_digest"] = digest_payload(_index_without_digest(index), size=32)
    path.write_text(json.dumps(jsonable(index), indent=2, sort_keys=True), encoding="utf-8")
    store = store_coordinate_artifact(
        root,
        index,
        family="external_observation",
        source="rai.external_grounding.write_external_observation_index",
        verified=bool(index.get("passed")),
    )
    verification = verify_coordinate_memory_index(root)
    index["observation_store"] = store
    index["index_verification"] = verification
    index["passed"] = bool(index.get("passed") and verification.get("verified"))
    path.write_text(json.dumps(jsonable(index), indent=2, sort_keys=True), encoding="utf-8")
    return jsonable(index)


__all__ = [
    "OBSERVATION_SCHEMA",
    "SCHEMA",
    "build_external_observation_index",
    "write_external_observation_index",
]
