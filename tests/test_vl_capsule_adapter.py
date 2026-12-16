from __future__ import annotations

import hashlib
import json

import pytest

from intelligent_emulation.vl_capsule_adapter import (
    VLCapsuleAdapterError,
    import_vl_key_state_capsule,
)


SCHEMA = "vl.key-state-capsule.v1"


def seal_capsule(body: dict) -> dict:
    encoded = json.dumps(
        body,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")
    digest = hashlib.sha256(SCHEMA.encode() + b"\x00" + encoded).hexdigest()
    return {**body, "capsule_digest": digest}


def vdnat_capsule(raw: bytes, *, conflict=False, k3="true") -> dict:
    strand_sha = hashlib.sha256(raw).hexdigest()
    state_digest = hashlib.sha256(f"{strand_sha}:A:24".encode()).hexdigest()
    body = {
        "capsule_id": "vdnat.test.001",
        "substrate": "vdnat_strand",
        "epistemic_status": "certified_ground",
        "observable_time": {
            "clock_id": "obs.vdnat",
            "origin": 0,
            "stride": 1,
            "tick": 24,
        },
        "intention_scope": "mt2:embedded-vdnat-in-gtns",
        "state": {
            "atp_used": 24,
            "conflict_h1": conflict,
            "k3_status": k3,
            "lineage_hi32": 0,
            "lineage_lo32": 1,
            "state_digest": state_digest,
        },
        "law": {
            "profile": "A",
            "seal_tag": "istar8_2i_u64",
            "strand_length": len(raw),
            "strand_sha256": strand_sha,
        },
        "external_anchors": [],
        "local_memory_budget": {
            "max_local_bytes": 65536,
            "resident_bytes": len(raw),
        },
        "parent_capsule_digest": None,
        "schema": SCHEMA,
    }
    return seal_capsule(body)


def gtns_capsule(*, parent=None) -> dict:
    triple = "a" * 64
    codec = "FWHT_Q4G32"
    bucket = 7
    state_digest = hashlib.sha256(f"{triple}:{codec}:{bucket}".encode()).hexdigest()
    body = {
        "capsule_id": "gtns.test.001",
        "substrate": "gtns_container",
        "epistemic_status": "certified_ground",
        "observable_time": {
            "clock_id": "obs.gtns",
            "origin": 0,
            "stride": 1,
            "tick": bucket,
        },
        "intention_scope": "genomic:gtn-container",
        "state": {
            "conflict_h1": False,
            "k3_status": "true",
            "rho_ppm": 120,
            "state_digest": state_digest,
        },
        "law": {
            "codec_profile": codec,
            "container_version": "2.2",
            "five_adic_bucket": bucket,
            "seal_tag": "arx_involution_u32x8",
            "triple_seal_digest": triple,
        },
        "external_anchors": [],
        "local_memory_budget": {
            "max_local_bytes": 65536,
            "resident_bytes": 4096,
        },
        "parent_capsule_digest": parent,
        "schema": SCHEMA,
    }
    return seal_capsule(body)


def test_vdnat_capsule_import_verifies_digest_and_binds_raw_strand() -> None:
    raw = b"\x03\x00\x00\x00"
    document = vdnat_capsule(raw)
    result = import_vl_key_state_capsule(
        document,
        source_revision="virtual-layer-main-commit",
        vdnat_strand_bytes=raw,
    )
    assert result.substrate == "vdnat_strand"
    assert result.artifact_bound is True
    assert result.artifact_digest == hashlib.sha256(raw).hexdigest()
    assert result.verification.outcome.value == "supported"
    assert result.model.status == "hypothesis"
    assert result.claimed_epistemic_status == "certified_ground"
    assert result.observation.uncertainty["claimed_epistemic_status_independently_verified"] is False


def test_vdnat_capsule_rejects_mismatched_raw_strand() -> None:
    document = vdnat_capsule(b"expected")
    with pytest.raises(VLCapsuleAdapterError, match="length/SHA-256"):
        import_vl_key_state_capsule(
            document,
            source_revision="virtual-layer-main-commit",
            vdnat_strand_bytes=b"unexpected",
        )


def test_gtns_capsule_import_preserves_claimed_ground_without_accepting_it() -> None:
    result = import_vl_key_state_capsule(
        gtns_capsule(),
        source_revision="virtual-layer-main-commit",
    )
    assert result.substrate == "gtns_container"
    assert result.claimed_epistemic_status == "certified_ground"
    assert result.model.status == "hypothesis"
    assert result.artifact_bound is False
    assert result.verification.outcome.value == "supported"
    assert result.verification.scope["artifact_bound"] is False


def test_capsule_digest_tampering_is_rejected() -> None:
    document = gtns_capsule()
    document["state"]["rho_ppm"] += 1
    with pytest.raises(VLCapsuleAdapterError, match="domain-separated digest"):
        import_vl_key_state_capsule(document, source_revision="virtual-layer-main-commit")


def test_capsule_rejects_invalid_observable_time_frame() -> None:
    document = gtns_capsule()
    document["observable_time"]["stride"] = 3
    with pytest.raises(VLCapsuleAdapterError, match="coordinate frame"):
        import_vl_key_state_capsule(document, source_revision="virtual-layer-main-commit")


def test_capsule_rejects_memory_budget_violation() -> None:
    document = gtns_capsule()
    document["local_memory_budget"]["resident_bytes"] = 70000
    with pytest.raises(VLCapsuleAdapterError, match="memory budget"):
        import_vl_key_state_capsule(document, source_revision="virtual-layer-main-commit")


def test_capsule_conflict_requires_unknown_k3_projection() -> None:
    document = vdnat_capsule(b"raw", conflict=True, k3="true")
    with pytest.raises(VLCapsuleAdapterError, match="requires canonical K3 status 'unknown'"):
        import_vl_key_state_capsule(document, source_revision="virtual-layer-main-commit")


def test_capsule_accepts_valid_conflict_as_unknown_plus_h1() -> None:
    document = vdnat_capsule(b"raw", conflict=True, k3="unknown")
    result = import_vl_key_state_capsule(document, source_revision="virtual-layer-main-commit")
    assert result.verification.outcome.value == "supported"


def test_capsule_rejects_unregistered_seal_tag_and_unknown_substrate() -> None:
    document = gtns_capsule()
    document["law"]["seal_tag"] = "made_up_seal"
    with pytest.raises(VLCapsuleAdapterError, match="seal_tag is not registered"):
        import_vl_key_state_capsule(document, source_revision="virtual-layer-main-commit")
    document = gtns_capsule()
    document["substrate"] = "unrecognized_substrate"
    with pytest.raises(VLCapsuleAdapterError, match="only gtns_container and vdnat_strand"):
        import_vl_key_state_capsule(document, source_revision="virtual-layer-main-commit")


def test_capsule_validates_external_anchor_schema() -> None:
    document = gtns_capsule()
    document["external_anchors"] = [{
        "space_id": "remote:weights",
        "offset": 0,
        "length": 16,
        "sha256": "b" * 64,
        "scope": "OBSERVED_RANGE",
    }]
    document = seal_capsule({k: v for k, v in document.items() if k != "capsule_digest"})
    result = import_vl_key_state_capsule(document, source_revision="virtual-layer-main-commit")
    assert result.observation.value["external_anchors"][0]["space_id"] == "remote:weights"


def test_capsule_rejects_wrong_types_for_enum_fields_without_type_errors() -> None:
    document = vdnat_capsule(b"raw")
    document["state"]["k3_status"] = []
    with pytest.raises(VLCapsuleAdapterError, match="canonical K3"):
        import_vl_key_state_capsule(document, source_revision="virtual-layer-main-commit")
    document = vdnat_capsule(b"raw")
    document["law"]["profile"] = []
    with pytest.raises(VLCapsuleAdapterError, match="profile must be"):
        import_vl_key_state_capsule(document, source_revision="virtual-layer-main-commit")
    document = vdnat_capsule(b"raw")
    document["epistemic_status"] = []
    with pytest.raises(VLCapsuleAdapterError, match="epistemic_status"):
        import_vl_key_state_capsule(document, source_revision="virtual-layer-main-commit")
