from __future__ import annotations

import copy
import hashlib

import pytest

from intelligent_emulation.ecpu_checkpoint_adapter import (
    ECPU_CHECKPOINT_FORMAT,
    ECPUCheckpointAdapterError,
    ECPUNavigableCheckpointEnvelope,
    import_ecpu_navigable_checkpoint,
)
from intelligent_emulation.kernel import canonical_bytes


def checkpoint(version=3, *, capture_mode="quiescent"):
    state = {
        "version": version,
        "session": {"version": 3, "phase": "idle", "worker": {"authority_pid": 7}},
        "client_request_channel": {"source": "client", "channel": "compute", "next_sequence": 4},
        "client_response_channel": {"source": "worker", "channel": "compute", "next_sequence": 4},
        "catalogue": {"digest": "a" * 64, "edges": []},
        "route_request": {"digest": "b" * 64, "source": {"id": "source"}, "target": {"id": "target"}},
        "route_result": {
            "schema": "mailcpu.evidence-path-result.v1",
            "status": "found",
            "authoritative": False,
            "request_digest": "b" * 64,
            "catalogue_digest": "a" * 64,
            "edge_ids": ["c" * 64],
        },
        "retry_event": {"request": {"operation": "measure", "resource": "fixture", "payload": {}}},
    }
    if version in {2, 3}:
        state["capture_mode"] = "inflight" if version == 2 else capture_mode
    if version == 3:
        state["computation_dag"] = {"version": 1, "nodes": [], "edges": []}
    return {
        "format": ECPU_CHECKPOINT_FORMAT,
        "digest": hashlib.sha256(canonical_bytes(state)).hexdigest(),
        "state": state,
    }


def test_ecpu_checkpoint_v3_import_preserves_route_and_dag_scope() -> None:
    result = import_ecpu_navigable_checkpoint(
        checkpoint(version=3, capture_mode="quiescent"),
        source_revision="ecpu-commit-xyz",
    )
    assert isinstance(result, ECPUNavigableCheckpointEnvelope)
    assert result.state_version == 3
    assert result.capture_mode == "quiescent"
    assert result.route_status == "found"
    assert result.route_authoritative is False
    assert result.retry_operation == "measure"
    assert result.has_computation_dag is True
    assert result.dag_frontier_revalidation_required is True
    assert result.restore_status == "integrity-verified-only"


def test_ecpu_checkpoint_versions_preserve_capture_mode() -> None:
    legacy = import_ecpu_navigable_checkpoint(
        checkpoint(version=1), source_revision="ecpu-commit-xyz"
    )
    inflight = import_ecpu_navigable_checkpoint(
        checkpoint(version=2), source_revision="ecpu-commit-xyz"
    )
    assert legacy.capture_mode == "legacy-quiescent"
    assert inflight.capture_mode == "inflight"
    assert inflight.has_computation_dag is False


def test_ecpu_normalized_checkpoint_round_trip() -> None:
    result = import_ecpu_navigable_checkpoint(
        checkpoint(version=3), source_revision="ecpu-commit-xyz"
    )
    restored = ECPUNavigableCheckpointEnvelope.from_dict(result.to_dict())
    assert restored == result
    assert restored.checkpoint_digest == result.checkpoint_digest


def test_ecpu_checkpoint_requires_live_authority_route_and_transport_checks() -> None:
    result = import_ecpu_navigable_checkpoint(
        checkpoint(version=3), source_revision="ecpu-commit-xyz"
    )
    assert result.current_receiver_authorization_required is True
    assert result.live_route_resolution_required is True
    assert result.empty_replacement_transports_required is True
    assert result.retry_identity_revalidation_required is True


def test_ecpu_import_rejects_state_tampering() -> None:
    document = checkpoint(version=3)
    document["state"]["session"]["phase"] = "active"
    with pytest.raises(ECPUCheckpointAdapterError, match="state digest mismatch"):
        import_ecpu_navigable_checkpoint(document, source_revision="ecpu-commit-xyz")


def test_ecpu_import_rejects_authoritative_route_claim() -> None:
    document = checkpoint(version=3)
    document["state"]["route_result"]["authoritative"] = True
    document["digest"] = hashlib.sha256(canonical_bytes(document["state"])).hexdigest()
    with pytest.raises(ECPUCheckpointAdapterError, match="non-authoritative"):
        import_ecpu_navigable_checkpoint(document, source_revision="ecpu-commit-xyz")


def test_ecpu_import_rejects_non_found_route() -> None:
    document = checkpoint(version=3)
    document["state"]["route_result"]["status"] = "unreachable"
    document["digest"] = hashlib.sha256(canonical_bytes(document["state"])).hexdigest()
    with pytest.raises(ECPUCheckpointAdapterError, match="FOUND"):
        import_ecpu_navigable_checkpoint(document, source_revision="ecpu-commit-xyz")


def test_ecpu_import_rejects_missing_dag_in_version_three() -> None:
    document = checkpoint(version=3)
    del document["state"]["computation_dag"]
    document["digest"] = hashlib.sha256(canonical_bytes(document["state"])).hexdigest()
    with pytest.raises(ECPUCheckpointAdapterError, match="state version or fields"):
        import_ecpu_navigable_checkpoint(document, source_revision="ecpu-commit-xyz")


def test_ecpu_import_rejects_invalid_capture_mode_for_version_two() -> None:
    document = checkpoint(version=2)
    document["state"]["capture_mode"] = "quiescent"
    document["digest"] = hashlib.sha256(canonical_bytes(document["state"])).hexdigest()
    with pytest.raises(ECPUCheckpointAdapterError, match="state version or fields"):
        import_ecpu_navigable_checkpoint(document, source_revision="ecpu-commit-xyz")


def test_ecpu_normalized_envelope_rejects_origin_or_state_digest_tampering() -> None:
    result = import_ecpu_navigable_checkpoint(
        checkpoint(version=3), source_revision="ecpu-commit-xyz"
    )
    changed = copy.deepcopy(result.to_dict())
    changed["state"]["retry_event"]["request"]["operation"] = "different"
    with pytest.raises(ECPUCheckpointAdapterError, match="source digest"):
        ECPUNavigableCheckpointEnvelope.from_dict(changed)
