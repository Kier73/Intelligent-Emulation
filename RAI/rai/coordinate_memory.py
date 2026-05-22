"""Persistent coordinate memory for RAI evolution cycles.

Coordinate builders prove local mathematical facts. This module gives those
facts a durable address book under a RAI state root, so later cycles can reuse
them instead of rediscovering or re-running the same substrate proof.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Mapping

from rai.ground_transform_receipt import digest_payload, jsonable


SCHEMA = "rai.coordinate_memory_index.v1"


def coordinate_memory_root(state_root: Path) -> Path:
    """Return the root directory for persisted coordinates."""
    # Math: the memory root is the base set C; each artifact is an addressed
    # element c in C keyed by a digest coordinate.
    return Path(state_root).resolve() / "coordinate_memory"


def coordinate_index_path(state_root: Path) -> Path:
    """Return the coordinate-memory index path."""
    # Math: the index is a finite relation digest -> artifact coordinate.
    return coordinate_memory_root(state_root) / "index.json"


def _index_without_digest(index: Mapping[str, Any]) -> dict[str, Any]:
    """Remove the self-referential index digest before hashing."""
    # Math: H(I without H(I)) avoids requiring a hash fixed point.
    return {str(key): value for key, value in index.items() if str(key) != "index_digest"}


def _slug(value: str) -> str:
    """Map arbitrary family/schema names to stable path components."""
    # Math: this is a quotient from string labels onto a filesystem-safe
    # alphabet, preserving equality of already-safe labels.
    text = re.sub(r"[^A-Za-z0-9_.-]+", "_", str(value)).strip("._")
    return text or "coordinate"


def _coordinate_digest(coordinate: Mapping[str, Any]) -> str:
    """Return the strongest available digest for a coordinate-like object."""
    # Math: prefer existing coordinate digests; otherwise hash the canonical
    # finite coordinate payload to obtain a content address.
    for key in (
        "coordinate_digest",
        "continuity_digest",
        "handoff_digest",
        "arx_basis_digest",
        "arx_coordinate_digest",
        "chunk_map_digest",
        "offload_digest",
        "runtime_digest",
        "external_observation_digest",
        "impulse_digest",
        "scaffold_digest",
        "world_model_digest",
        "formal_discovery_digest",
        "error_correction_digest",
        "equivalence_digest",
        "curriculum_digest",
        "basis_search_digest",
        "navigation_digest",
        "receipt_digest",
        "suite_digest",
    ):
        value = coordinate.get(key)
        if value:
            return str(value)
    return digest_payload(coordinate, size=32)


def _coordinate_schema(coordinate: Mapping[str, Any]) -> str:
    """Return a coordinate schema label."""
    # Math: schema labels partition coordinate memory into typed subspaces.
    return str(coordinate.get("schema", "unknown"))


def _default_index(state_root: Path) -> dict[str, Any]:
    """Build an empty coordinate-memory index."""
    # Math: the empty index is the identity element for append/idempotent union.
    root = coordinate_memory_root(state_root)
    return {
        "schema": SCHEMA,
        "state_root": str(Path(state_root).resolve()),
        "coordinate_root": str(root),
        "entries": [],
        "counts_by_schema": {},
    }


def _read_index(state_root: Path) -> dict[str, Any]:
    """Read an index or return the empty index."""
    # Math: loading maps the persisted finite relation back into memory; missing
    # storage is the empty relation.
    path = coordinate_index_path(state_root)
    if not path.exists():
        return _default_index(state_root)
    return json.loads(path.read_text(encoding="utf-8"))


def _write_index(state_root: Path, index: Mapping[str, Any]) -> Path:
    """Write an index with a recomputed digest."""
    # Math: index_digest=H(index without index_digest) binds all artifact entries.
    path = coordinate_index_path(state_root)
    path.parent.mkdir(parents=True, exist_ok=True)
    active = dict(index)
    active["index_digest"] = digest_payload(_index_without_digest(active), size=32)
    path.write_text(json.dumps(jsonable(active), indent=2, sort_keys=True), encoding="utf-8")
    return path


def load_coordinate_index(state_root: Path) -> dict[str, Any]:
    """Load the coordinate-memory index and recompute summary counts."""
    # Math: counts_by_schema is the projection of entries onto schema labels.
    index = _read_index(state_root)
    counts: dict[str, int] = {}
    for entry in index.get("entries", []):
        schema = str(entry.get("schema", "unknown"))
        counts[schema] = counts.get(schema, 0) + 1
    index["counts_by_schema"] = counts
    return index


def store_coordinate_artifact(
    state_root: Path,
    coordinate: Mapping[str, Any],
    *,
    family: str = "coordinate",
    source: str = "",
    verified: bool | None = None,
) -> dict[str, Any]:
    """Persist one coordinate and idempotently register it in the index."""
    # Math: artifact identity is content address d=H(coordinate); index update
    # is set union on d within the chosen coordinate family.
    root = coordinate_memory_root(state_root)
    digest = _coordinate_digest(coordinate)
    schema = _coordinate_schema(coordinate)
    family_slug = _slug(family or schema)
    artifact_path = root / family_slug / f"{digest}.json"
    artifact_path.parent.mkdir(parents=True, exist_ok=True)
    artifact_path.write_text(json.dumps(jsonable(coordinate), indent=2, sort_keys=True), encoding="utf-8")

    index = load_coordinate_index(state_root)
    relative = artifact_path.relative_to(root)
    entry = {
        "coordinate_digest": digest,
        "schema": schema,
        "family": family_slug,
        "source": str(source),
        "path": str(relative),
        "verified": verified,
        "timestamp": coordinate.get("timestamp"),
        "byte_signature": coordinate.get("byte_signature") or coordinate.get("observed_snapshot_signature"),
    }
    entries = [
        item
        for item in index.get("entries", [])
        if not (item.get("coordinate_digest") == digest and item.get("family") == family_slug)
    ]
    entries.append(entry)
    entries.sort(key=lambda item: (str(item.get("family", "")), str(item.get("coordinate_digest", ""))))
    index["entries"] = entries
    counts: dict[str, int] = {}
    for item in entries:
        item_schema = str(item.get("schema", "unknown"))
        counts[item_schema] = counts.get(item_schema, 0) + 1
    index["counts_by_schema"] = counts
    index_path = _write_index(state_root, index)
    return {
        "schema": "rai.coordinate_memory_store.v1",
        "stored": True,
        "coordinate_digest": digest,
        "coordinate_schema": schema,
        "family": family_slug,
        "artifact_path": str(artifact_path),
        "index_path": str(index_path),
        "entry": entry,
    }


def verify_coordinate_memory_index(state_root: Path) -> dict[str, Any]:
    """Verify that the index digest and every referenced artifact still match."""
    # Math: verification checks H(I\H(I)) plus, for each entry e, that
    # digest(artifact_e)=e.coordinate_digest.
    root = coordinate_memory_root(state_root)
    index_path = coordinate_index_path(state_root)
    index = load_coordinate_index(state_root)
    expected_index_digest = digest_payload(_index_without_digest(index), size=32)
    stored_index_digest = index.get("index_digest")
    index_digest_match = stored_index_digest == expected_index_digest if index_path.exists() else stored_index_digest is None
    artifact_results = []
    for entry in index.get("entries", []):
        path = root / str(entry.get("path", ""))
        exists = path.exists()
        digest_match = False
        schema_match = False
        actual_digest = ""
        actual_schema = ""
        if exists:
            artifact = json.loads(path.read_text(encoding="utf-8"))
            actual_digest = _coordinate_digest(artifact)
            actual_schema = _coordinate_schema(artifact)
            digest_match = actual_digest == str(entry.get("coordinate_digest", ""))
            schema_match = actual_schema == str(entry.get("schema", ""))
        artifact_results.append(
            {
                "path": str(path),
                "exists": exists,
                "digest_match": digest_match,
                "schema_match": schema_match,
                "expected_digest": entry.get("coordinate_digest"),
                "actual_digest": actual_digest,
                "expected_schema": entry.get("schema"),
                "actual_schema": actual_schema,
            }
        )
    artifacts_verified = all(
        item["exists"] and item["digest_match"] and item["schema_match"]
        for item in artifact_results
    )
    return {
        "schema": "rai.coordinate_memory_index.verify.v1",
        "verified": bool(index_digest_match and artifacts_verified),
        "index_digest_match": bool(index_digest_match),
        "stored_index_digest": stored_index_digest,
        "expected_index_digest": expected_index_digest,
        "entry_count": len(index.get("entries", [])),
        "artifacts_verified": bool(artifacts_verified),
        "artifact_results": artifact_results,
    }


__all__ = [
    "SCHEMA",
    "coordinate_index_path",
    "coordinate_memory_root",
    "load_coordinate_index",
    "store_coordinate_artifact",
    "verify_coordinate_memory_index",
]
