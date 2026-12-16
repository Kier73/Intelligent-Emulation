"""Structural Vision peer-report adapter for source-linked observations.

This adapter imports only the peer's structural graph. Heuristic predictions,
attention rankings, and latent feature-hash coordinates remain explicitly
qualified; they are not promoted to semantic truth or independent verification.
"""
from __future__ import annotations

import hashlib
import math
from typing import Any, Mapping, Sequence

from .interchange import InterchangeError, ObservationEnvelope


STRUCTURAL_VISION_PEER_CONTRACT = "structural-vision.agent-interoperability.v1"
STRUCTURAL_VISION_GRAPH_SCHEMA = "structural-vision.observation-graph.v1"


class StructuralVisionAdapterError(InterchangeError):
    """A Structural Vision peer report is incomplete or inconsistent."""


def _text(value: Any, label: str) -> str:
    if type(value) is not str or not value.strip():
        raise StructuralVisionAdapterError(f"{label} must be non-empty text")
    return value


def _finite_number(value: Any, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise StructuralVisionAdapterError(f"{label} must be numeric")
    result = float(value)
    if not math.isfinite(result):
        raise StructuralVisionAdapterError(f"{label} must be finite")
    return result


def _source_id(source: str, payload: bytes) -> str:
    digest = hashlib.sha256()
    digest.update(source.encode("utf-8", errors="replace"))
    digest.update(b"\x00")
    digest.update(payload)
    return digest.hexdigest()[:24]


def _validate_numeric_map(value: Any, label: str) -> None:
    if not isinstance(value, Mapping):
        raise StructuralVisionAdapterError(f"{label} must be an object")
    for key, item in value.items():
        _text(key, f"{label} key")
        _finite_number(item, f"{label}.{key}")


def import_structural_vision_report(
    report: Mapping[str, Any],
    *,
    source_bytes: bytes,
    source_revision: str,
    parent_observation_digests: Sequence[str] = (),
) -> ObservationEnvelope:
    """Validate a Structural Vision MCP report against caller-retained source bytes."""
    if not isinstance(report, Mapping):
        raise StructuralVisionAdapterError("Structural Vision report must be an object")
    if type(source_bytes) is not bytes:
        raise StructuralVisionAdapterError("source_bytes must be immutable bytes")
    _text(source_revision, "source_revision")

    peer = report.get("peer_contract")
    if not isinstance(peer, Mapping) or peer.get("schema") != STRUCTURAL_VISION_PEER_CONTRACT:
        raise StructuralVisionAdapterError("unsupported Structural Vision peer contract")
    if peer.get("source_content_included") is not False:
        raise StructuralVisionAdapterError("peer report must explicitly exclude raw source content")
    if peer.get("persistence_performed") is not False or peer.get("realizer_execution_performed") is not False:
        raise StructuralVisionAdapterError("peer report exceeds the admitted read-only observation boundary")

    source_metadata = report.get("source_metadata")
    if not isinstance(source_metadata, Mapping):
        raise StructuralVisionAdapterError("report is missing source metadata")
    source_label = _text(source_metadata.get("source"), "source_metadata.source")
    modality = _text(report.get("modality"), "modality")
    if modality in {"text", "html", "table", "json"}:
        identity_bytes = source_bytes.decode("utf-8-sig", errors="replace").encode("utf-8")
    elif modality in {"bytes", "image"}:
        identity_bytes = source_bytes
    else:
        raise StructuralVisionAdapterError("unsupported resolved Structural Vision modality")
    expected_source_id = _source_id(source_label, identity_bytes)
    if report.get("source_id") != expected_source_id:
        raise StructuralVisionAdapterError("source_id does not match the supplied source bytes and label")
    graph = report.get("structural_graph")
    if not isinstance(graph, Mapping) or graph.get("schema") != STRUCTURAL_VISION_GRAPH_SCHEMA:
        raise StructuralVisionAdapterError("unsupported Structural Vision graph schema")
    units = graph.get("units")
    relationships = graph.get("relationships")
    if not isinstance(units, list) or not isinstance(relationships, list):
        raise StructuralVisionAdapterError("graph units and relationships must be arrays")
    if type(graph.get("unit_count")) is not int or type(graph.get("relationship_count")) is not int:
        raise StructuralVisionAdapterError("structural graph counts must be exact integers")
    if graph["unit_count"] != len(units):
        raise StructuralVisionAdapterError("structural graph unit count mismatch")
    if graph["relationship_count"] != len(relationships):
        raise StructuralVisionAdapterError("structural graph relationship count mismatch")
    if graph["unit_count"] <= 0:
        raise StructuralVisionAdapterError("structural graph must contain at least one observation unit")

    latent_field = report.get("latent_field")
    if not isinstance(latent_field, Mapping):
        raise StructuralVisionAdapterError("report is missing latent-field metadata")
    dimension = latent_field.get("dimension")
    if type(dimension) is not int or not 1 <= dimension <= 256:
        raise StructuralVisionAdapterError("latent dimension is outside the peer contract")
    _text(latent_field.get("encoder_id"), "latent_field.encoder_id")
    if latent_field.get("node_count") != graph["unit_count"]:
        raise StructuralVisionAdapterError("latent node count does not match graph units")
    if latent_field.get("relationship_count") != graph["relationship_count"]:
        raise StructuralVisionAdapterError("latent relationship count does not match graph")

    global_vector = graph.get("global_latent_vector")
    if not isinstance(global_vector, list) or len(global_vector) != dimension:
        raise StructuralVisionAdapterError("global latent vector has the wrong dimension")
    for index, value in enumerate(global_vector):
        _finite_number(value, f"global_latent_vector[{index}]")

    unit_ids: set[str] = set()
    for index, unit in enumerate(units):
        if not isinstance(unit, Mapping):
            raise StructuralVisionAdapterError(f"unit {index} must be an object")
        unit_id = _text(unit.get("id"), f"unit[{index}].id")
        if unit_id in unit_ids:
            raise StructuralVisionAdapterError("structural graph unit identifiers must be unique")
        unit_ids.add(unit_id)
        if _text(unit.get("modality"), f"unit[{index}].modality") != modality:
            raise StructuralVisionAdapterError("unit modality differs from report modality")
        _text(unit.get("kind"), f"unit[{index}].kind")
        _validate_numeric_map(unit.get("features"), f"unit[{index}].features")
        _validate_numeric_map(unit.get("position"), f"unit[{index}].position")
        provenance = unit.get("provenance")
        if not isinstance(provenance, Mapping):
            raise StructuralVisionAdapterError(f"unit {index} is missing provenance")
        if provenance.get("source") != source_label:
            raise StructuralVisionAdapterError("unit provenance source differs from report source label")
        if provenance.get("byte_start") is not None:
            if type(provenance["byte_start"]) is not int or provenance["byte_start"] < 0:
                raise StructuralVisionAdapterError("unit byte_start is invalid")
        if provenance.get("byte_end") is not None:
            if type(provenance["byte_end"]) is not int or provenance["byte_end"] < 0:
                raise StructuralVisionAdapterError("unit byte_end is invalid")
        if (
            provenance.get("byte_start") is not None
            and provenance.get("byte_end") is not None
            and provenance["byte_end"] < provenance["byte_start"]
        ):
            raise StructuralVisionAdapterError("unit byte range is reversed")
        vector = unit.get("latent_vector")
        if not isinstance(vector, list) or len(vector) != dimension:
            raise StructuralVisionAdapterError(f"unit {unit_id!r} latent vector has the wrong dimension")
        for coordinate, value in enumerate(vector):
            _finite_number(value, f"unit[{index}].latent_vector[{coordinate}]")
        neighbors = unit.get("neighbor_ids")
        if not isinstance(neighbors, list) or any(
            type(neighbor) is not str or not neighbor for neighbor in neighbors
        ):
            raise StructuralVisionAdapterError(f"unit {unit_id!r} neighbor_ids must be text identifiers")

    if any(neighbor not in unit_ids for unit in units for neighbor in unit["neighbor_ids"]):
        raise StructuralVisionAdapterError("latent neighbor index references an unknown unit")

    top_units = report.get("observation_units")
    if not isinstance(top_units, list) or len(top_units) != len(units):
        raise StructuralVisionAdapterError("top-level observation unit catalogue does not match graph")
    graph_by_id = {unit["id"]: unit for unit in units}
    for index, top in enumerate(top_units):
        if not isinstance(top, Mapping) or top.get("id") not in graph_by_id:
            raise StructuralVisionAdapterError(f"top-level observation unit {index} is invalid")
        unit = graph_by_id[top["id"]]
        if (
            top.get("kind") != unit["kind"]
            or top.get("modality") != unit["modality"]
            or top.get("position") != unit["position"]
            or top.get("provenance") != unit["provenance"]
        ):
            raise StructuralVisionAdapterError("top-level observation unit disagrees with structural graph")

    for index, edge in enumerate(relationships):
        if not isinstance(edge, Mapping):
            raise StructuralVisionAdapterError(f"relationship {index} must be an object")
        if edge.get("source_id") not in unit_ids or edge.get("target_id") not in unit_ids:
            raise StructuralVisionAdapterError(f"relationship {index} references an unknown unit")
        _text(edge.get("kind"), f"relationship[{index}].kind")
        weight = _finite_number(edge.get("weight"), f"relationship[{index}].weight")
        if weight <= 0:
            raise StructuralVisionAdapterError("relationship weights must be positive")

    truncation_reported = "truncated" in source_metadata
    truncated = source_metadata.get("truncated", False)
    if type(truncated) is not bool:
        raise StructuralVisionAdapterError("source_metadata.truncated must be boolean")
    original_count = source_metadata.get("original_byte_count")
    observed_count = source_metadata.get("observed_byte_count")
    if original_count is not None and (type(original_count) is not int or original_count != len(source_bytes)):
        raise StructuralVisionAdapterError("original byte count does not match supplied source bytes")
    if observed_count is not None and (
        type(observed_count) is not int or observed_count < 0 or observed_count > len(source_bytes)
    ):
        raise StructuralVisionAdapterError("observed byte count is invalid")

    return ObservationEnvelope(
        target_id=expected_source_id,
        source_revision=source_revision,
        observer_id="structural-vision.observation-graph",
        observer_version=STRUCTURAL_VISION_PEER_CONTRACT,
        source_digest=hashlib.sha256(source_bytes).hexdigest(),
        source_locator={
            "kind": "inline-source",
            "source_label": source_label,
            "source_id": expected_source_id,
            "modality": modality,
            "coverage": "partial-capture" if truncated else "complete-inline-bytes",
        },
        value=dict(graph),
        units="structural-observation-units",
        uncertainty={
            "source_truncated": truncated,
            "truncation_reported_by_adapter": truncation_reported,
            "latent_encoder": latent_field["encoder_id"],
            "latent_vectors_are_semantic_embeddings": False,
            "predictions_imported_as_observations": False,
            "attention_imported_as_observations": False,
            "prediction_and_attention_boundary": (
                "Structural Vision prediction residuals and attention priorities are heuristic inspection signals, not calibrated probabilities or independent proof."
            ),
            "package_version": report.get("version", "unknown"),
            "unit_count": graph["unit_count"],
            "relationship_count": graph["relationship_count"],
        },
        parent_observation_digests=tuple(parent_observation_digests),
    )
