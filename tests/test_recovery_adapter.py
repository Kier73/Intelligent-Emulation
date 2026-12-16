from __future__ import annotations

import copy
import hashlib

import pytest

from intelligent_emulation.kernel import canonical_bytes
from intelligent_emulation.recovery_adapter import (
    FILEVISOR_ARTIFACT_SCHEMA,
    FILEVISOR_JOURNAL_SCHEMA,
    FILEVISOR_RECOVERY_SCHEMA,
    FILEVISOR_SESSION_SCHEMA,
    RecoveryAdapterError,
    RecoveryCheckpointEnvelope,
    import_filevisor_recovery_envelope,
)


def filevisor_digest(domain: str, value) -> str:
    return hashlib.sha256(domain.encode("ascii") + b"\x00" + canonical_bytes(value)).hexdigest()


def artifact(value: str, byte_count: int) -> dict:
    return {"schema": FILEVISOR_ARTIFACT_SCHEMA, "sha256": value * 64, "byte_count": byte_count}


def make_envelope(*, operation_status="committed"):
    journal_body = {
        "schema": FILEVISOR_JOURNAL_SCHEMA,
        "data_offset": 128,
        "index_offset": 64,
        "sequence": 2,
        "last_time": 2,
        "previous_receipt": "d" * 64,
    }
    journal = {
        **journal_body,
        "digest": hashlib.sha256(canonical_bytes(journal_body)).hexdigest(),
    }
    snapshot = artifact("a", 32)
    source_pins = [{
        "source_id": "1" * 64,
        "revision_id": "2" * 64,
        "strength": "strong",
        "etag": '"rev-2"',
        "last_modified": None,
        "size": 4096,
    }]
    session_body = {
        "schema": FILEVISOR_SESSION_SCHEMA,
        "session_id": "session-17",
        "interpreter": "byte-window-interpreter",
        "backend_fingerprint": "3" * 64,
        "journal": journal,
        "snapshot": snapshot,
        "source_pins": source_pins,
        "cursors": {"parser": {"offset": 128}, "stream": {"sequence": 4}},
        "logical_time": 2,
    }
    session = {
        **session_body,
        "checkpoint_digest": filevisor_filevisor_digest(FILEVISOR_SESSION_SCHEMA, session_body),
    }
    descriptor = {
        "operation": "transform-window",
        "input_digest": "4" * 64,
        "version": "1",
    }
    operation = {
        "operation_id": "5" * 64,
        "descriptor_digest": filevisor_digest("filevisor.operation-descriptor.v1", descriptor),
        "descriptor": descriptor,
        "status": operation_status,
        "result": artifact("b", 12) if operation_status in {"committed", "published"} else None,
    }
    operations = [operation]
    body = {
        "schema": FILEVISOR_RECOVERY_SCHEMA,
        "session": session,
        "operations": operations,
        "observations": [],
        "observation_uses": [],
    }
    return {**body, "envelope_digest": filevisor_filevisor_digest(FILEVISOR_RECOVERY_SCHEMA, body)}


def test_filevisor_recovery_import_verifies_and_normalizes_nested_checkpoints() -> None:
    document = make_envelope()
    result = import_filevisor_recovery_envelope(
        document,
        source_revision="filevisor-commit-abc",
    )
    assert isinstance(result, RecoveryCheckpointEnvelope)
    assert result.session_id == "session-17"
    assert result.source_envelope_digest == document["envelope_digest"]
    assert result.journal_checkpoint["sequence"] == 2
    assert result.snapshot_ref["sha256"] == "a" * 64
    assert result.origin["revision"] == "filevisor-commit-abc"
    restored = RecoveryCheckpointEnvelope.from_dict(result.to_dict())
    assert restored == result
    assert restored.checkpoint_digest == result.checkpoint_digest


def test_committed_unpublished_operation_is_replayable_not_reexecutable() -> None:
    result = import_filevisor_recovery_envelope(
        make_envelope(operation_status="committed"),
        source_revision="filevisor-commit-abc",
    )
    assert result.pending_publication_ids == ("5" * 64,)
    assert result.prepared_operation_ids == ()
    assert result.published_operation_ids == ()
    assert result.restore_status == "integrity-verified-only"
    assert result.source_revalidation_required is True
    assert result.journal_prefix_verification_required is True
    assert result.artifact_availability_unverified is True
    assert result.backend_rebind_required is True
    assert result.authority_reauthorization_required is True


def test_prepared_and_published_operations_are_not_pending_publications() -> None:
    prepared = import_filevisor_recovery_envelope(
        make_envelope(operation_status="prepared"),
        source_revision="filevisor-commit-abc",
    )
    published = import_filevisor_recovery_envelope(
        make_envelope(operation_status="published"),
        source_revision="filevisor-commit-abc",
    )
    assert prepared.prepared_operation_ids == ("5" * 64,)
    assert prepared.pending_publication_ids == ()
    assert published.published_operation_ids == ("5" * 64,)
    assert published.pending_publication_ids == ()


def test_filevisor_import_rejects_outer_envelope_tampering() -> None:
    document = make_envelope()
    changed = copy.deepcopy(document)
    changed["observations"].append({"kind": "observation.recorded", "record": {"record_digest": "6" * 64}})
    with pytest.raises(RecoveryAdapterError, match="envelope digest"):
        import_filevisor_recovery_envelope(changed, source_revision="filevisor-commit-abc")


def test_filevisor_import_rejects_session_checkpoint_tampering() -> None:
    document = make_envelope()
    document["session"]["logical_time"] += 1
    with pytest.raises(RecoveryAdapterError, match="session checkpoint digest"):
        import_filevisor_recovery_envelope(document, source_revision="filevisor-commit-abc")


def test_filevisor_import_rejects_journal_checkpoint_tampering() -> None:
    document = make_envelope()
    document["session"]["journal"]["sequence"] += 1
    with pytest.raises(RecoveryAdapterError, match="journal checkpoint digest"):
        import_filevisor_recovery_envelope(document, source_revision="filevisor-commit-abc")


def test_filevisor_import_rejects_operation_descriptor_tampering() -> None:
    document = make_envelope()
    document["operations"][0]["descriptor"]["operation"] = "different-operation"
    with pytest.raises(RecoveryAdapterError, match="descriptor digest"):
        import_filevisor_recovery_envelope(document, source_revision="filevisor-commit-abc")


def test_filevisor_import_rejects_unknown_operation_lifecycle_state() -> None:
    document = make_envelope()
    document["operations"][0]["status"] = "executed"
    with pytest.raises(RecoveryAdapterError, match="unknown lifecycle"):
        import_filevisor_recovery_envelope(document, source_revision="filevisor-commit-abc")


def test_filevisor_import_rejects_unordered_source_pins() -> None:
    document = make_envelope()
    pin = copy.deepcopy(document["session"]["source_pins"][0])
    pin["source_id"] = "0" * 64
    document["session"]["source_pins"].append(pin)
    document["session"]["source_pins"].sort(key=lambda item: item["source_id"], reverse=True)
    session_body = {key: value for key, value in document["session"].items() if key != "checkpoint_digest"}
    document["session"]["checkpoint_digest"] = filevisor_digest(FILEVISOR_SESSION_SCHEMA, session_body)
    body = {key: value for key, value in document.items() if key != "envelope_digest"}
    document["envelope_digest"] = filevisor_digest(FILEVISOR_RECOVERY_SCHEMA, body)
    with pytest.raises(RecoveryAdapterError, match="canonical source-id order"):
        import_filevisor_recovery_envelope(document, source_revision="filevisor-commit-abc")
