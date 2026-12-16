from __future__ import annotations

import base64
import hashlib
import json

import pytest

from intelligent_emulation.external_ground_adapters import (
    ExternalGroundAdapterError,
    import_vgi_signal8_ground,
    import_vl64_affine_ground,
)
from intelligent_emulation.interchange import VerificationOutcome


def canonical_ascii(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False).encode()


def domain_digest(domain, value):
    raw = value if isinstance(value, bytes) else canonical_ascii(value)
    return hashlib.sha256(domain.encode() + b"\x00" + raw).hexdigest()


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def vgi_document():
    ground = {
        "ground_id": "virtual-ground.signal-state.z8",
        "version": "0.1.0",
        "domain_id": "signal.phase.cyclic.z8.v1",
        "observer_profiles": [1, 3, 5, 7],
        "instruction_set": ["LOAD", "STORE", "MOVE", "REFRAME", "ADD", "SUB", "BRANCH_EQ", "BRANCH_IDENTITY", "JUMP", "EMIT", "HALT"],
        "branch_ambiguity_policy": "trap",
        "assumptions": ["finite cyclic Z/8Z", "ambiguous guards trap"],
        "evidence": ["finite exhaustive algebra checks", "no physical analog implementation claim"],
    }
    return {"fingerprint": sha(canonical_ascii(ground)), "ground": ground}


def vl64_fixture():
    values = [3, 7, 15, 31, 63, 127, 255, 255]
    frames = [b"HEAD" + bytes([value]) + b"TAIL" for value in values]
    training, heldout = frames[:5], frames[5:]
    template = b"HEAD\x00TAIL"
    ground = {
        "schema": "vl64.compressive-orbit-ground.v1",
        "scope": "single-fixed-template-affine-observed-hypothesis",
        "interpreter": {"offset": 4, "width": 1, "encoding": "u-le"},
        "template_b64": base64.b64encode(template).decode(),
        "template_length": len(template),
        "initial_state": values[0],
        "modulus": 256,
        "a": 2,
        "b": 1,
        "training_frames": len(training),
        "heldout_frames": len(heldout),
        "training_evidence_digest": domain_digest("vl64.orbit-training-evidence.v1", [sha(x) for x in training]),
        "heldout_evidence_digest": domain_digest("vl64.orbit-heldout-evidence.v1", [sha(x) for x in heldout]),
    }
    ground["ground_digest"] = domain_digest("vl64.compressive-orbit-ground.v1", ground)
    return {"ground": ground, "measurement": {"future_states_proven": False}}, training, heldout


def test_vgi_ground_import_preserves_declaration_as_hypothesis() -> None:
    result = import_vgi_signal8_ground(
        vgi_document(),
        source_repository="Kier73/Virtual-Ground-Interpreter",
        source_path="virtual_ground_interpreter/specs/signal8_ground.json",
        source_revision="abc123",
        source_digest="a" * 64,
    )
    assert result.source_schema == "vgi.signal8-ground.v1"
    assert result.model.status == "hypothesis"
    assert result.model.domain["carrier"] == "finite-cyclic-Z/8Z"
    assert result.model.semantics["branch_ambiguity_policy"] == "trap"
    assert result.model.origin["revision"] == "abc123"
    assert result.observations == ()
    assert result.verification is None


def test_vgi_import_rejects_fingerprint_tampering() -> None:
    document = vgi_document()
    document["ground"]["instruction_set"].append("EXECUTE_UNKNOWN")
    with pytest.raises(ExternalGroundAdapterError, match="fingerprint"):
        import_vgi_signal8_ground(
            document,
            source_repository="Kier73/Virtual-Ground-Interpreter",
            source_path="specs/signal8_ground.json",
            source_revision="abc123",
            source_digest="a" * 64,
        )


def test_vl64_import_builds_observations_and_independent_bounded_verification() -> None:
    document, training, heldout = vl64_fixture()
    result = import_vl64_affine_ground(
        document,
        training_frames=training,
        heldout_frames=heldout,
        target_id="byte-fixture",
        source_revision="def456",
    )
    assert result.model.status == "fitted"
    assert len(result.observations) == 8
    assert len(result.model.fit_observation_digests) == 5
    assert len(result.model.validation_observation_digests) == 3
    assert set(result.model.fit_observation_digests).isdisjoint(result.model.validation_observation_digests)
    assert result.verification is not None
    assert result.verification.outcome is VerificationOutcome.SUPPORTED
    assert result.verification.scope["future_states_proven"] is False
    assert len(result.verification.evidence_digests) == 8


def test_vl64_import_rejects_descriptor_digest_tampering() -> None:
    document, training, heldout = vl64_fixture()
    document["ground"]["a"] = 3
    with pytest.raises(ExternalGroundAdapterError, match="descriptor digest"):
        import_vl64_affine_ground(
            document, training_frames=training, heldout_frames=heldout,
            target_id="byte-fixture", source_revision="def456",
        )


def test_vl64_import_rejects_heldout_data_that_does_not_match_descriptor() -> None:
    document, training, heldout = vl64_fixture()
    altered = list(heldout)
    altered[-1] = b"HEAD\x00TAIL"
    with pytest.raises(ExternalGroundAdapterError, match="affine transition|held-out evidence digest"):
        import_vl64_affine_ground(
            document, training_frames=training, heldout_frames=altered,
            target_id="byte-fixture", source_revision="def456",
        )


def test_vl64_import_refuses_descriptor_without_raw_evidence() -> None:
    document, _, _ = vl64_fixture()
    with pytest.raises(ExternalGroundAdapterError, match="at least five training"):
        import_vl64_affine_ground(
            document, training_frames=(), heldout_frames=(),
            target_id="byte-fixture", source_revision="def456",
        )
