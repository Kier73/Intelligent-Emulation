import pytest

from intelligent_emulation.adaptive_interpreter import (
    AdaptiveSynthesisError,
    build_capability_envelope,
    validate_capability_envelope,
)


def _build(**overrides):
    values = {
        "identity": "intelligent-emulation.test-capability",
        "version": "1.0.0",
        "source_repository": "Kier73/Intelligent-Emulation",
        "source_revision": "c" * 40,
        "intention": {
            "goal": "Verify builder interoperability",
            "domain": "capability-envelope",
            "operations": ["normalize", "hash", "validate"],
            "tags": ["zero-float", "typed-contract"],
        },
        "input_contract": {
            "type": "object",
            "required": ["sequence"],
            "properties": {"sequence": {"type": "array"}},
        },
        "output_contract": {
            "type": "object",
            "required": ["result"],
            "properties": {"result": {"type": "object"}},
        },
        "invariants": ["bounded", "deterministic"],
        "dependencies": [],
        "executable_artifacts": [
            {
                "id": "test-runner",
                "kind": "python_module",
                "path": "intelligent_emulation/experiment_b.py",
                "entrypoint": "intelligent_emulation.experiment_b:capability_run_adaptive_synthesis",
                "sha256": "a" * 64,
                "size_bytes": 123,
            }
        ],
        "verification_evidence": {
            "status": "verified",
            "accuracy": 0.875,
            "calibration_error": 0.125,
            "evidence_sha256": "b" * 64,
            "test_vectors": ["independent-holdout"],
        },
        "resource_requirements": {
            "max_memory_bytes": 1024 * 1024,
            "max_wall_seconds": 5,
            "network_policy": "none",
        },
        "compatibility": {"platforms": ["linux"], "zero_float_wire": False},
        "provenance": {"lineage_kind": "atomic_peer"},
    }
    values.update(overrides)
    return build_capability_envelope(**values)


def _contains_float(value):
    if isinstance(value, float):
        return True
    if isinstance(value, dict):
        return any(_contains_float(k) or _contains_float(v) for k, v in value.items())
    if isinstance(value, list):
        return any(_contains_float(item) for item in value)
    return False


def test_builder_emits_zero_float_typed_cross_repo_envelope():
    envelope = _build()
    assert envelope["intention"].startswith("Verify builder interoperability")
    assert envelope["input_contract"]["schema"] == "vl.contract.v1"
    assert envelope["input_contract"]["media_type"] == "application/json"
    assert envelope["input_contract"]["required_fields"] == ["sequence"]
    assert envelope["input_contract"]["field_types"]["sequence"] == "list"
    assert envelope["output_contract"]["provided_fields"] == ["result"]
    assert envelope["output_contract"]["field_types"]["result"] == "dict"
    assert envelope["verification_evidence"]["accuracy"] == "0.875"
    assert envelope["verification_evidence"]["calibration_error"] == "0.125"
    assert len(envelope["verification_evidence"]["evidence_digest"]) == 64
    assert envelope["resource_requirements"]["max_bytes_transferred"] > 0
    assert envelope["resource_requirements"]["max_time_ms"] == 5000
    assert envelope["compatibility"]["protocol_version"] == "vl.capability-envelope.v1"
    assert envelope["provenance"]["created_by"]
    assert not _contains_float(envelope)
    assert validate_capability_envelope(envelope)["identity"] == envelope["identity"]


def test_builder_refuses_unverified_evidence_and_float_contract_bounds():
    with pytest.raises(AdaptiveSynthesisError, match="only VERIFIED"):
        _build(verification_evidence={"status": "FAILED", "test_vectors": ["failed"]})
    bad_input = {
        "type": "object",
        "required": ["ratio"],
        "properties": {"ratio": {"type": "number", "minimum": 0.5}},
    }
    with pytest.raises(AdaptiveSynthesisError, match="floating-point"):
        _build(input_contract=bad_input)
