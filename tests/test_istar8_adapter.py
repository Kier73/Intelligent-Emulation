from __future__ import annotations

import hashlib

import pytest

from intelligent_emulation.istar8_adapter import (
    IStar8AdapterError,
    bind_istar8_descriptor_to_capsule,
    import_istar8_descriptor,
)
from intelligent_emulation.vl_capsule_adapter import import_vl_key_state_capsule


TABLE_SHA = "90e3d2062e8bed34f9b32c707e441c18a86d996e246a71238041dc9095a8183f"


def descriptor_for_lanes(lanes: tuple[int, ...]) -> dict:
    word = sum((lane & 0x7F) << (8 * index) for index, lane in enumerate(lanes))
    return {
        "seal_tag": "istar8_2i_u64",
        "wire_bytes": 8,
        "lanes": 8,
        "group": "2I_subset_SU2",
        "identity_u64_hex": "0000000000000000",
        "trap_range": [120, 127],
        "holonomy8_hex": f"{word:016x}",
        "has_trap": any(lane >= 120 for lane in lanes),
        "table_sha256": TABLE_SHA,
        "contains_float": False,
    }


def capsule_with_istar_seal(raw: bytes):
    strand_sha = hashlib.sha256(raw).hexdigest()
    state_digest = hashlib.sha256(f"{strand_sha}:A:24".encode()).hexdigest()
    body = {
        "capsule_id": "vdnat.istar-binding",
        "substrate": "vdnat_strand",
        "epistemic_status": "certified_ground",
        "observable_time": {"clock_id": "obs.vdnat", "origin": 0, "stride": 1, "tick": 24},
        "intention_scope": "test:istar-holonomy",
        "state": {
            "atp_used": 24,
            "conflict_h1": False,
            "k3_status": "true",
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
        "local_memory_budget": {"max_local_bytes": 65536, "resident_bytes": len(raw)},
        "parent_capsule_digest": None,
        "schema": "vl.key-state-capsule.v1",
    }
    encoded = __import__("json").dumps(
        body, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode()
    body["capsule_digest"] = hashlib.sha256(
        b"vl.key-state-capsule.v1\x00" + encoded
    ).hexdigest()
    return import_vl_key_state_capsule(
        body,
        source_revision="virtual-layer-main-commit",
        vdnat_strand_bytes=raw,
    )


def test_istar8_descriptor_validates_identity_and_nontrapping_lanes() -> None:
    lanes = (0, 1, 119, 2, 3, 4, 5, 6)
    result = import_istar8_descriptor(
        descriptor_for_lanes(lanes),
        source_revision="istar-main-commit",
    )
    assert result.lanes == lanes
    assert result.trap_lanes == ()
    assert result.has_trap is False
    assert result.model.semantics["continuation_allowed"] is True
    assert result.verification.outcome.value == "supported"


def test_istar8_descriptor_detects_trap_in_any_lane() -> None:
    lanes = (0, 1, 2, 120, 4, 5, 6, 127)
    result = import_istar8_descriptor(
        descriptor_for_lanes(lanes),
        source_revision="istar-main-commit",
    )
    assert result.trap_lanes == (3, 7)
    assert result.has_trap is True
    assert result.model.semantics["continuation_allowed"] is False


def test_istar8_descriptor_rejects_mismatched_trap_flag_and_reserved_bits() -> None:
    descriptor = descriptor_for_lanes((0, 1, 2, 120, 4, 5, 6, 7))
    descriptor["has_trap"] = False
    with pytest.raises(IStar8AdapterError, match="has_trap flag"):
        import_istar8_descriptor(descriptor, source_revision="istar-main-commit")

    descriptor = descriptor_for_lanes((0, 1, 2, 3, 4, 5, 6, 7))
    descriptor["holonomy8_hex"] = f"{int(descriptor['holonomy8_hex'], 16) | (1 << 63):016x}"
    with pytest.raises(IStar8AdapterError, match="reserved high bits"):
        import_istar8_descriptor(descriptor, source_revision="istar-main-commit")


def test_istar8_descriptor_rejects_wrong_table_hash_and_float_claim() -> None:
    descriptor = descriptor_for_lanes((0,) * 8)
    descriptor["table_sha256"] = "0" * 64
    with pytest.raises(IStar8AdapterError, match="table SHA-256"):
        import_istar8_descriptor(descriptor, source_revision="istar-main-commit")
    descriptor = descriptor_for_lanes((0,) * 8)
    descriptor["contains_float"] = True
    with pytest.raises(IStar8AdapterError, match="contains_float=false"):
        import_istar8_descriptor(descriptor, source_revision="istar-main-commit")


def test_istar8_descriptor_binds_to_capsule_declared_seal_family() -> None:
    capsule = capsule_with_istar_seal(b"raw-strand")
    descriptor = import_istar8_descriptor(
        descriptor_for_lanes((0, 1, 2, 3, 4, 5, 6, 7)),
        source_revision="istar-main-commit",
    )
    record = bind_istar8_descriptor_to_capsule(capsule, descriptor)
    assert record.outcome.value == "supported"
    assert record.scope["capsule_seal_tag"] == "istar8_2i_u64"
    assert record.scope["state_digest_linkage_defined"] is False


def test_istar8_descriptor_refuses_capsule_with_different_seal_family() -> None:
    raw = b"raw-strand"
    capsule = capsule_with_istar_seal(raw)
    # Mutate only the validated document view to emulate a caller attempting a cross-family bind.
    capsule.document["law"]["seal_tag"] = "sl2_z32_lane8"
    descriptor = import_istar8_descriptor(
        descriptor_for_lanes((0,) * 8),
        source_revision="istar-main-commit",
    )
    with pytest.raises(IStar8AdapterError, match="does not declare the IStar8"):
        bind_istar8_descriptor_to_capsule(capsule, descriptor)
