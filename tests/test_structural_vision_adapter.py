from __future__ import annotations

import copy
import hashlib

import pytest

from intelligent_emulation.structural_vision_adapter import (
    StructuralVisionAdapterError,
    import_structural_vision_report,
)


def source_id(label: str, payload: bytes) -> str:
    digest = hashlib.sha256()
    digest.update(label.encode("utf-8", errors="replace"))
    digest.update(b"\x00")
    digest.update(payload)
    return digest.hexdigest()[:24]


def report_fixture():
    payload = b"alpha\nbeta"
    label = "fixture:notes"
    sid = source_id(label, payload)
    units = [
        {
            "id": "text:0",
            "modality": "text",
            "kind": "text_block",
            "features": {"text.char_count": 5.0, "text.word_count": 1.0},
            "position": {"offset": 0.0},
            "provenance": {"source": label, "locator": "text[0:5]", "byte_start": 0, "byte_end": 5},
            "latent_vector": [0.1, 0.2, 0.3, 0.4],
            "neighbor_ids": ["text:1"],
        },
        {
            "id": "text:1",
            "modality": "text",
            "kind": "text_block",
            "features": {"text.char_count": 4.0, "text.word_count": 1.0},
            "position": {"offset": 6.0},
            "provenance": {"source": label, "locator": "text[6:10]", "byte_start": 6, "byte_end": 10},
            "latent_vector": [0.4, 0.3, 0.2, 0.1],
            "neighbor_ids": ["text:0"],
        },
    ]
    graph = {
        "schema": "structural-vision.observation-graph.v1",
        "unit_count": 2,
        "relationship_count": 1,
        "global_latent_vector": [0.25, 0.25, 0.25, 0.25],
        "units": units,
        "relationships": [
            {"source_id": "text:0", "target_id": "text:1", "kind": "follows", "weight": 1.0}
        ],
    }
    top_units = [
        {
            "id": unit["id"],
            "kind": unit["kind"],
            "modality": unit["modality"],
            "position": unit["position"],
            "provenance": unit["provenance"],
        }
        for unit in units
    ]
    report = {
        "version": "0.0.2",
        "source_id": sid,
        "modality": "text",
        "summary": {"unit_count": 2, "relationship_count": 1},
        "latent_field": {
            "dimension": 4,
            "encoder_id": "structural-vision.feature-hash.v1",
            "node_count": 2,
            "relationship_count": 1,
        },
        "predictions": [{"target_id": "text:1", "confidence": 0.8, "uncertainty": 0.2}],
        "attention": {"targets": [{"unit_id": "text:1", "rank": 1, "priority": 0.7}]},
        "observation_units": top_units,
        "source_metadata": {
            "source": label,
            "original_byte_count": len(payload),
            "observed_byte_count": len(payload),
            "truncated": False,
        },
        "structural_graph": graph,
        "peer_contract": {
            "schema": "structural-vision.agent-interoperability.v1",
            "source_content_included": False,
            "persistence_performed": False,
            "realizer_execution_performed": False,
        },
    }
    return report, payload


def test_structural_vision_graph_import_binds_original_source() -> None:
    report, payload = report_fixture()
    envelope = import_structural_vision_report(
        report, source_bytes=payload, source_revision="source-rev-1"
    )
    assert envelope.source_digest == hashlib.sha256(payload).hexdigest()
    assert envelope.target_id == report["source_id"]
    assert envelope.value["schema"] == "structural-vision.observation-graph.v1"
    assert envelope.source_locator["coverage"] == "complete-inline-bytes"
    assert envelope.observer_version == "structural-vision.agent-interoperability.v1"


def test_structural_vision_heuristics_are_not_promoted_to_observations() -> None:
    report, payload = report_fixture()
    envelope = import_structural_vision_report(
        report, source_bytes=payload, source_revision="source-rev-1"
    )
    assert "predictions" not in envelope.value
    assert "attention" not in envelope.value
    assert envelope.uncertainty["latent_vectors_are_semantic_embeddings"] is False
    assert envelope.uncertainty["predictions_imported_as_observations"] is False
    assert envelope.uncertainty["attention_imported_as_observations"] is False


def test_structural_vision_import_rejects_wrong_source_bytes() -> None:
    report, payload = report_fixture()
    with pytest.raises(StructuralVisionAdapterError, match="source_id"):
        import_structural_vision_report(
            report, source_bytes=payload + b"!", source_revision="source-rev-1"
        )


def test_structural_vision_import_rejects_latent_dimension_mismatch() -> None:
    report, payload = report_fixture()
    changed = copy.deepcopy(report)
    changed["structural_graph"]["units"][0]["latent_vector"].append(0.5)
    with pytest.raises(StructuralVisionAdapterError, match="wrong dimension"):
        import_structural_vision_report(
            changed, source_bytes=payload, source_revision="source-rev-1"
        )


def test_structural_vision_import_rejects_dangling_relationships() -> None:
    report, payload = report_fixture()
    changed = copy.deepcopy(report)
    changed["structural_graph"]["relationships"][0]["target_id"] = "missing"
    with pytest.raises(StructuralVisionAdapterError, match="unknown unit"):
        import_structural_vision_report(
            changed, source_bytes=payload, source_revision="source-rev-1"
        )


def test_structural_vision_import_rejects_peer_claim_of_source_echo() -> None:
    report, payload = report_fixture()
    changed = copy.deepcopy(report)
    changed["peer_contract"]["source_content_included"] = True
    with pytest.raises(StructuralVisionAdapterError, match="exclude raw source"):
        import_structural_vision_report(
            changed, source_bytes=payload, source_revision="source-rev-1"
        )


def test_structural_vision_import_preserves_partial_capture_scope() -> None:
    report, payload = report_fixture()
    changed = copy.deepcopy(report)
    changed["source_metadata"]["truncated"] = True
    changed["source_metadata"]["observed_byte_count"] = len(payload) - 1
    envelope = import_structural_vision_report(
        changed, source_bytes=payload, source_revision="source-rev-1"
    )
    assert envelope.source_locator["coverage"] == "partial-capture"
    assert envelope.uncertainty["source_truncated"] is True


def test_structural_vision_import_rejects_nonfinite_features() -> None:
    report, payload = report_fixture()
    changed = copy.deepcopy(report)
    changed["structural_graph"]["units"][0]["features"]["text.char_count"] = float("nan")
    with pytest.raises(StructuralVisionAdapterError, match="finite"):
        import_structural_vision_report(
            changed, source_bytes=payload, source_revision="source-rev-1"
        )


def test_text_source_identity_matches_structural_visions_utf8_bom_normalization() -> None:
    report, payload = report_fixture()
    with_bom = b"\\xef\\xbb\\xbf" + payload
    report["source_metadata"]["original_byte_count"] = len(with_bom)
    envelope = import_structural_vision_report(
        report, source_bytes=with_bom, source_revision="source-rev-2"
    )
    assert envelope.source_digest == hashlib.sha256(with_bom).hexdigest()
