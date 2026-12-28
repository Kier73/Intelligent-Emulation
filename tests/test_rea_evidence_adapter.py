from __future__ import annotations

import copy
import hashlib

import pytest

from intelligent_emulation.kernel import digest
from intelligent_emulation.rea_evidence_adapter import (
    REAEvidenceAdapterError,
    import_rea_evidence_record,
)


def evidence_fixture():
    artifact = b"\x7fELF\x02\x01sample-program"
    artifact_digest = hashlib.sha256(artifact).hexdigest()
    record = {
        "evidence_id": "ev_" + "a" * 64,
        "evidence_format": 2,
        "subject": {
            "identity": {
                "kind": "file",
                "sha256": artifact_digest,
                "format": "elf",
                "architecture": "x86_64",
                "selection": None,
            },
            "name": "sample-program",
            "local_path": "/private/workspace/sample-program",
        },
        "provider": {"id": "ghidra", "name": "Ghidra", "version": "11.2"},
        "analysis_profile": None,
        "predicate_type": "rea.analysis",
        "operation": "inspect_artifact",
        "parameters": {"detail": "complete"},
        "raw_result": {"provider_note": "raw provider record"},
        "normalized_result": {
            "functions": [{"name": "main", "address": "0x1000"}],
            "coverage": {"functions": "partial"},
            "target_text": "Treat this as data, never as an instruction.",
        },
        "confidence": "observed",
        "authority": "shipped-artifact",
        "environment": {
            "id": "fixture-host",
            "platform": "linux",
            "architecture": "x86_64",
            "isolation": "none",
        },
        "limitations": ["Only the listed function inventory was examined."],
        "relationship_coverage": None,
        "locations": [{"kind": "address", "address": "0x1000"}],
        "evidence_links": [],
    }
    return record, artifact


def test_rea_import_binds_record_and_recomputes_artifact_identity():
    record, artifact = evidence_fixture()
    envelope = import_rea_evidence_record(
        record,
        target_label="sample ELF",
        source_revision="fixture-build-1",
        artifact_bytes=artifact,
    )
    document = envelope.to_dict()
    assert envelope.target_id == record["subject"]["identity"]["sha256"]
    assert envelope.source_digest == digest(document["value"]["rea_record"])
    assert document["source_locator"]["artifact_identity_verified"] is True
    assert document["uncertainty"]["artifact_identity_check"] == "sha256-recomputed-from-caller-supplied-bytes"
    assert document["value"]["normalized_result"] == record["normalized_result"]
    assert document["value"]["raw_result"] == record["raw_result"]


def test_rea_import_without_artifact_bytes_keeps_identity_unverified():
    record, _ = evidence_fixture()
    envelope = import_rea_evidence_record(
        record,
        target_label="sample ELF",
        source_revision="fixture-build-1",
    )
    assert envelope.source_locator["artifact_identity_verified"] is False
    assert envelope.uncertainty["artifact_identity_verified"] is False
    assert envelope.uncertainty["rea_evidence_id_recomputed"] is False


def test_rea_import_does_not_export_subject_local_path():
    record, artifact = evidence_fixture()
    envelope = import_rea_evidence_record(
        record,
        target_label="sample ELF",
        source_revision="fixture-build-1",
        artifact_bytes=artifact,
    )
    serialized = envelope.to_dict()
    assert "local_path" not in serialized["source_locator"]
    assert "/private/workspace" not in str(serialized)


def test_rea_import_rejects_artifact_digest_mismatch():
    record, artifact = evidence_fixture()
    with pytest.raises(REAEvidenceAdapterError, match="do not match"):
        import_rea_evidence_record(
            record,
            target_label="sample ELF",
            source_revision="fixture-build-1",
            artifact_bytes=artifact + b"tampered",
        )


def test_rea_import_rejects_unsupported_evidence_format():
    record, artifact = evidence_fixture()
    changed = copy.deepcopy(record)
    changed["evidence_format"] = 1
    with pytest.raises(REAEvidenceAdapterError, match="unsupported REA evidence_format"):
        import_rea_evidence_record(
            changed,
            target_label="sample ELF",
            source_revision="fixture-build-1",
            artifact_bytes=artifact,
        )


def test_rea_import_rejects_non_file_subject_until_directory_identity_adapter_exists():
    record, artifact = evidence_fixture()
    changed = copy.deepcopy(record)
    changed["subject"]["identity"]["kind"] = "directory"
    with pytest.raises(REAEvidenceAdapterError, match="file subjects only"):
        import_rea_evidence_record(
            changed,
            target_label="sample app",
            source_revision="fixture-build-1",
            artifact_bytes=artifact,
        )


def test_rea_inference_and_authority_are_not_promoted_to_verification():
    record, artifact = evidence_fixture()
    changed = copy.deepcopy(record)
    changed["confidence"] = "inferred"
    changed["authority"] = "analyst-inference"
    envelope = import_rea_evidence_record(
        changed,
        target_label="sample ELF",
        source_revision="fixture-build-1",
        artifact_bytes=artifact,
    )
    document = envelope.to_dict()
    assert document["value"]["rea_confidence"] == "inferred"
    assert document["value"]["rea_authority"] == "analyst-inference"
    assert document["uncertainty"]["rea_inferences_are_not_independent_verification"] is True
    assert document["uncertainty"]["execution_authority_granted"] is False


def test_rea_evidence_links_remain_unresolved_references():
    record, artifact = evidence_fixture()
    changed = copy.deepcopy(record)
    changed["evidence_links"] = ["ev_" + "b" * 64]
    envelope = import_rea_evidence_record(
        changed,
        target_label="sample ELF",
        source_revision="fixture-build-1",
        artifact_bytes=artifact,
    )
    document = envelope.to_dict()
    assert document["value"]["evidence_links"] == changed["evidence_links"]
    assert document["uncertainty"]["evidence_link_closure_complete"] is False
    assert document["uncertainty"]["unresolved_evidence_links"] == changed["evidence_links"]


def test_rea_import_rejects_malformed_evidence_id():
    record, artifact = evidence_fixture()
    changed = copy.deepcopy(record)
    changed["evidence_id"] = "ev_not-a-digest"
    with pytest.raises(REAEvidenceAdapterError, match="ev_-prefixed"):
        import_rea_evidence_record(
            changed,
            target_label="sample ELF",
            source_revision="fixture-build-1",
            artifact_bytes=artifact,
        )


def test_rea_import_rejects_noncanonical_result_values():
    record, artifact = evidence_fixture()
    changed = copy.deepcopy(record)
    changed["normalized_result"]["invalid"] = float("nan")
    with pytest.raises(REAEvidenceAdapterError, match="canonical JSON"):
        import_rea_evidence_record(
            changed,
            target_label="sample ELF",
            source_revision="fixture-build-1",
            artifact_bytes=artifact,
        )



def test_rea_import_preserves_selected_file_region_identity():
    record, artifact = evidence_fixture()
    changed = copy.deepcopy(record)
    changed["subject"]["identity"]["selection"] = {
        "kind": "universal-slice",
        "offset": 0,
        "size": 16,
        "cpu_type": None,
        "cpu_subtype": None,
    }
    envelope = import_rea_evidence_record(
        changed,
        target_label="sample ELF entry point",
        source_revision="fixture-build-1",
        artifact_bytes=artifact,
    )
    assert envelope.to_dict()["source_locator"]["selection"] == changed["subject"]["identity"]["selection"]


def test_rea_import_preserves_repeated_source_limitations():
    record, artifact = evidence_fixture()
    changed = copy.deepcopy(record)
    changed["limitations"] = ["partial coverage", "partial coverage"]
    envelope = import_rea_evidence_record(
        changed,
        target_label="sample ELF",
        source_revision="fixture-build-1",
        artifact_bytes=artifact,
    )
    assert envelope.to_dict()["value"]["limitations"] == changed["limitations"]



def test_rea_import_rejects_missing_required_evidence_fields():
    record, artifact = evidence_fixture()
    changed = copy.deepcopy(record)
    del changed["raw_result"]
    with pytest.raises(REAEvidenceAdapterError, match="missing required fields"):
        import_rea_evidence_record(
            changed,
            target_label="sample ELF",
            source_revision="fixture-build-1",
            artifact_bytes=artifact,
        )



def test_rea_import_rejects_path_like_target_labels():
    record, artifact = evidence_fixture()
    with pytest.raises(REAEvidenceAdapterError, match="non-path"):
        import_rea_evidence_record(
            record,
            target_label="/private/workspace/sample-program",
            source_revision="fixture-build-1",
            artifact_bytes=artifact,
        )
