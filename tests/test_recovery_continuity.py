from __future__ import annotations

import hashlib

import pytest

from intelligent_emulation.ecpu_checkpoint_adapter import (
    ECPU_CHECKPOINT_FORMAT, import_ecpu_navigable_checkpoint,
)
from intelligent_emulation.kernel import canonical_bytes
from intelligent_emulation.recovery_adapter import (
    FILEVISOR_ARTIFACT_SCHEMA, FILEVISOR_JOURNAL_SCHEMA,
    FILEVISOR_RECOVERY_SCHEMA, FILEVISOR_SESSION_SCHEMA,
    import_filevisor_recovery_envelope,
)
from intelligent_emulation.recovery_continuity import (
    RecoveryContinuityError, RecoveryContinuityGate,
)


def _fv_digest(domain, value):
    return hashlib.sha256(domain.encode("ascii") + bytes((0,)) + canonical_bytes(value)).hexdigest()


def _artifact(value, byte_count):
    return {"schema": FILEVISOR_ARTIFACT_SCHEMA, "sha256": value * 64, "byte_count": byte_count}


def _filevisor_checkpoint():
    journal_body = {
        "schema": FILEVISOR_JOURNAL_SCHEMA, "data_offset": 128,
        "index_offset": 64, "sequence": 2, "last_time": 2,
        "previous_receipt": "d" * 64,
    }
    journal = {
        **journal_body,
        "digest": hashlib.sha256(canonical_bytes(journal_body)).hexdigest(),
    }
    snapshot = _artifact("a", 32)
    source_pins = [{
        "source_id": "1" * 64, "revision_id": "2" * 64,
        "strength": "strong", "etag": '"rev-2"',
        "last_modified": None, "size": 4096,
    }]
    session_body = {
        "schema": FILEVISOR_SESSION_SCHEMA, "session_id": "session-17",
        "interpreter": "byte-window-interpreter",
        "backend_fingerprint": "3" * 64, "journal": journal,
        "snapshot": snapshot, "source_pins": source_pins,
        "cursors": {"parser": {"offset": 128}, "stream": {"sequence": 4}},
        "logical_time": 2,
    }
    session = {
        **session_body,
        "checkpoint_digest": _fv_digest(FILEVISOR_SESSION_SCHEMA, session_body),
    }
    descriptor = {"operation": "transform-window", "input_digest": "4" * 64, "version": "1"}
    operation = {
        "operation_id": "5" * 64,
        "descriptor_digest": _fv_digest("filevisor.operation-descriptor.v1", descriptor),
        "descriptor": descriptor, "status": "committed", "result": _artifact("b", 12),
    }
    body = {
        "schema": FILEVISOR_RECOVERY_SCHEMA, "session": session,
        "operations": [operation], "observations": [], "observation_uses": [],
    }
    document = {
        **body, "envelope_digest": _fv_digest(FILEVISOR_RECOVERY_SCHEMA, body),
    }
    return import_filevisor_recovery_envelope(
        document, source_revision="filevisor-rev-1",
    )


def _ecpu_checkpoint(version=3):
    state = {
        "version": version,
        "session": {"version": 3, "phase": "idle", "worker": {"authority_pid": 7}},
        "client_request_channel": {"source": "client", "channel": "compute", "next_sequence": 4},
        "client_response_channel": {"source": "worker", "channel": "compute", "next_sequence": 4},
        "catalogue": {"digest": "a" * 64, "edges": []},
        "route_request": {"digest": "b" * 64, "source": {"id": "source"}, "target": {"id": "target"}},
        "route_result": {
            "schema": "mailcpu.evidence-path-result.v1", "status": "found",
            "authoritative": False, "request_digest": "b" * 64,
            "catalogue_digest": "a" * 64, "edge_ids": ["c" * 64],
        },
        "retry_event": {"request": {"operation": "measure", "resource": "fixture", "payload": {}}},
    }
    if version in {2, 3}:
        state["capture_mode"] = "inflight" if version == 2 else "quiescent"
    if version == 3:
        state["computation_dag"] = {"version": 1, "nodes": [], "edges": []}
    document = {
        "format": ECPU_CHECKPOINT_FORMAT,
        "digest": hashlib.sha256(canonical_bytes(state)).hexdigest(),
        "state": state,
    }
    return import_ecpu_navigable_checkpoint(document, source_revision="ecpu-rev-1")


def test_gate_binds_both_checkpoints_and_preserves_pending_publication():
    gate = RecoveryContinuityGate.from_checkpoints(
        _filevisor_checkpoint(), _ecpu_checkpoint(),
    )
    assert gate.pending_publication_ids == ("5" * 64,)
    assert gate.retry_operation == "measure"
    assert "ecpu.computation_dag_frontier_revalidation" in gate.required_checks
    assert len(gate.gate_digest) == 64
    assert gate.to_dict()["replay_policy"] == "publish-committed-results-without-reexecuting-effects"


def test_missing_live_checks_leave_gate_incomplete():
    gate = RecoveryContinuityGate.from_checkpoints(
        _filevisor_checkpoint(), _ecpu_checkpoint(),
    )
    assessment = gate.evaluate({})
    assert assessment.status == "incomplete"
    assert assessment.native_restore_may_be_attempted is False
    assert set(assessment.missing_checks) == set(gate.required_checks)
    assert assessment.authority_granted is False
    assert assessment.restore_performed is False


def test_any_failed_live_check_blocks_native_restore():
    gate = RecoveryContinuityGate.from_checkpoints(
        _filevisor_checkpoint(), _ecpu_checkpoint(),
    )
    results = {key: True for key in gate.required_checks}
    results["filevisor.source_revision_revalidation"] = False
    assessment = gate.evaluate(results)
    assert assessment.status == "blocked"
    assert assessment.failed_checks == ("filevisor.source_revision_revalidation",)
    assert assessment.native_restore_may_be_attempted is False


def test_all_live_checks_only_make_native_restore_eligible_not_authorized():
    gate = RecoveryContinuityGate.from_checkpoints(
        _filevisor_checkpoint(), _ecpu_checkpoint(),
    )
    assessment = gate.evaluate({key: True for key in gate.required_checks})
    assert assessment.status == "ready-for-native-restore"
    assert assessment.native_restore_may_be_attempted is True
    assert assessment.authority_granted is False
    assert assessment.restore_performed is False
    assert assessment.pending_publication_ids == ("5" * 64,)


def test_checkpoint_without_dag_does_not_require_dag_frontier_check():
    gate = RecoveryContinuityGate.from_checkpoints(
        _filevisor_checkpoint(), _ecpu_checkpoint(version=1),
    )
    assert "ecpu.computation_dag_frontier_revalidation" not in gate.required_checks


def test_gate_rejects_unknown_or_non_boolean_live_results():
    gate = RecoveryContinuityGate.from_checkpoints(
        _filevisor_checkpoint(), _ecpu_checkpoint(),
    )
    with pytest.raises(RecoveryContinuityError, match="unknown"):
        gate.evaluate({"surprise": True})
    with pytest.raises(RecoveryContinuityError, match="exact booleans"):
        gate.evaluate({gate.required_checks[0]: 1})
