"""I_Star (I*)^8 zero-float seal descriptor importer.

Validates the canonical 8-byte packed eight-lane descriptor from
I_Star/istar-subos/python/receipt_utils.py and istar_lane8.h. It verifies
descriptor structure and trap projection, not the full Cayley table or a
transaction history.
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from typing import Any, Mapping

from .interchange import (
    InterchangeError,
    ModelEnvelope,
    ObservationEnvelope,
    VerificationOutcome,
    VerificationRecord,
)


ISTAR8_SEAL_TAG = "istar8_2i_u64"
ISTAR8_TABLE_SHA256 = "90e3d2062e8bed34f9b32c707e441c18a86d996e246a71238041dc9095a8183f"
ISTAR8_DESCRIPTOR_KEYS = {
    "seal_tag",
    "wire_bytes",
    "lanes",
    "group",
    "identity_u64_hex",
    "trap_range",
    "holonomy8_hex",
    "has_trap",
    "table_sha256",
    "contains_float",
}
_HEX64 = re.compile(r"^[0-9a-f]{16}$")


class IStar8AdapterError(InterchangeError):
    """Malformed I_Star eight-lane descriptor or capsule binding."""


@dataclass(frozen=True, slots=True)
class IStar8Import:
    holonomy8_u64: int
    holonomy8_hex: str
    lanes: tuple[int, ...]
    trap_lanes: tuple[int, ...]
    has_trap: bool
    descriptor_digest: str
    descriptor: Mapping[str, Any]
    model: ModelEnvelope
    observation: ObservationEnvelope
    verification: VerificationRecord


def _canonical_json(value: Mapping[str, Any]) -> bytes:
    try:
        return json.dumps(
            dict(value),
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=True,
            allow_nan=False,
        ).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise IStar8AdapterError(f"descriptor is not canonical JSON: {exc}") from exc


def _has_trap_bitwise(word: int) -> bool:
    masked = word & 0x7F7F7F7F7F7F7F7F
    return ((masked + 0x0808080808080808) & 0x8080808080808080) != 0


def import_istar8_descriptor(
    descriptor: Mapping[str, Any],
    *,
    source_revision: str,
    source_repository: str = "Kier73/I_Star",
    source_path: str = "istar-subos/python/receipt_utils.py",
    source_locator: str = "inline:istar8-seal-descriptor",
) -> IStar8Import:
    """Validate an IStar8 seal descriptor and compute its exact lane/trap projection."""
    for value, label in (
        (source_revision, "source_revision"),
        (source_repository, "source_repository"),
        (source_path, "source_path"),
        (source_locator, "source_locator"),
    ):
        if type(value) is not str or not value.strip():
            raise IStar8AdapterError(f"{label} must be non-empty text")
    if not isinstance(descriptor, Mapping) or set(descriptor) != ISTAR8_DESCRIPTOR_KEYS:
        raise IStar8AdapterError("IStar8 descriptor has missing or unexpected fields")

    if descriptor["seal_tag"] != ISTAR8_SEAL_TAG:
        raise IStar8AdapterError("unsupported IStar8 seal tag")
    if type(descriptor["wire_bytes"]) is not int or descriptor["wire_bytes"] != 8:
        raise IStar8AdapterError("IStar8 wire_bytes must be exactly 8")
    if type(descriptor["lanes"]) is not int or descriptor["lanes"] != 8:
        raise IStar8AdapterError("IStar8 descriptor must contain eight lanes")
    if descriptor["group"] != "2I_subset_SU2":
        raise IStar8AdapterError("IStar8 group identifier mismatch")
    if descriptor["identity_u64_hex"] != "0000000000000000":
        raise IStar8AdapterError("IStar8 identity encoding mismatch")
    if type(descriptor["trap_range"]) is not list or descriptor["trap_range"] != [120, 127]:
        raise IStar8AdapterError("IStar8 trap range must be [120, 127]")
    word_hex = descriptor["holonomy8_hex"]
    if type(word_hex) is not str or not _HEX64.fullmatch(word_hex):
        raise IStar8AdapterError("holonomy8_hex must be 16 lowercase hexadecimal characters")
    if type(descriptor["has_trap"]) is not bool:
        raise IStar8AdapterError("has_trap must be a strict boolean")
    if descriptor["table_sha256"] != ISTAR8_TABLE_SHA256:
        raise IStar8AdapterError("canonical IStar Cayley-table SHA-256 mismatch")
    if descriptor["contains_float"] is not False:
        raise IStar8AdapterError("IStar8 descriptor must declare contains_float=false")

    word = int(word_hex, 16)
    if word & 0x8080808080808080:
        raise IStar8AdapterError("IStar8 packed lanes have non-zero reserved high bits")
    lanes = tuple((word >> (8 * index)) & 0x7F for index in range(8))
    trap_lanes = tuple(index for index, lane in enumerate(lanes) if lane >= 120)
    has_trap = _has_trap_bitwise(word)
    if has_trap != bool(trap_lanes):
        raise IStar8AdapterError("IStar8 trap projection implementation mismatch")
    if descriptor["has_trap"] is not has_trap:
        raise IStar8AdapterError("descriptor has_trap flag does not match packed lane values")

    clean_descriptor = dict(descriptor)
    descriptor_digest = hashlib.sha256(_canonical_json(clean_descriptor)).hexdigest()
    target_id = f"istar8-descriptor:{descriptor_digest}"
    model = ModelEnvelope(
        model_id="i-star.istar8-seal-descriptor",
        version="1",
        target_id=target_id,
        model_class="nonabelian-eight-lane-holonomy",
        domain={
            "group": "2I_subset_SU2",
            "lane_count": 8,
            "wire_bytes": 8,
            "lane_state_range": [0, 119],
            "trap_range": [120, 127],
            "table_sha256": ISTAR8_TABLE_SHA256,
        },
        semantics={
            "holonomy8_hex": word_hex,
            "lanes": list(lanes),
            "trap_lanes": list(trap_lanes),
            "has_trap": has_trap,
            "continuation_allowed": not has_trap,
            "contains_float": False,
        },
        assumptions=(
            "the canonical IStar Cayley-table digest identifies the upstream group table",
            "the descriptor is a state receipt, not a complete transaction log",
            "lane/trap validation does not independently re-prove the full I* group axioms",
        ),
        origin={
            "repository": source_repository,
            "path": source_path,
            "revision": source_revision,
            "descriptor_sha256": descriptor_digest,
        },
        status="hypothesis",
    )
    observation = ObservationEnvelope(
        target_id=target_id,
        source_revision=source_revision,
        observer_id="intelligent-emulation.istar8-descriptor-verifier",
        observer_version="1.0.0",
        source_digest=descriptor_digest,
        source_locator={
            "kind": "istar8-seal-descriptor",
            "locator": source_locator,
            "wire_bytes": 8,
            "table_sha256": ISTAR8_TABLE_SHA256,
        },
        value={
            "holonomy8_hex": word_hex,
            "lanes": list(lanes),
            "trap_lanes": list(trap_lanes),
            "has_trap": has_trap,
            "continuation_allowed": not has_trap,
        },
        units="packed-seven-bit-nonabelian-lanes",
        uncertainty={
            "descriptor_schema_verified": True,
            "lane_encoding_verified": True,
            "trap_projection_verified": True,
            "full_cayley_table_reverified": False,
            "transaction_history_verified": False,
        },
    )
    verification = VerificationRecord(
        subject_digest=descriptor_digest,
        verifier_id="intelligent-emulation.istar8-descriptor-verifier",
        verifier_version="1.0.0",
        method="canonical-istar8-descriptor-and-trap-projection",
        outcome=VerificationOutcome.SUPPORTED,
        scope={
            "checks": [
                "exact descriptor schema and fixed wire constants",
                "pinned canonical IStar table digest",
                "eight packed 7-bit lane values",
                "reserved high-bit zero condition",
                "computed sticky trap projection",
                "zero-float declaration",
            ],
            "has_trap": has_trap,
            "continuation_allowed": not has_trap,
            "excludes": [
                "full Cayley table re-generation",
                "group-axiom re-proof",
                "transaction history or rollback correctness",
                "publisher authentication",
                "physical execution",
            ],
        },
        evidence_digests=(descriptor_digest,),
        assumptions=(
            "the upstream IStar table digest is pinned to the audited v0.2 table",
            "this result validates descriptor consistency, not the history that produced the holonomy word",
        ),
    )
    return IStar8Import(
        holonomy8_u64=word,
        holonomy8_hex=word_hex,
        lanes=lanes,
        trap_lanes=trap_lanes,
        has_trap=has_trap,
        descriptor_digest=descriptor_digest,
        descriptor=clean_descriptor,
        model=model,
        observation=observation,
        verification=verification,
    )


def bind_istar8_descriptor_to_capsule(
    capsule: Any,
    descriptor: IStar8Import,
) -> VerificationRecord:
    """Bind the descriptor's schema tag to a VL Key State Capsule's declared seal tag."""
    if not isinstance(descriptor, IStar8Import):
        raise IStar8AdapterError("descriptor must be an IStar8Import")
    document = getattr(capsule, "document", None)
    capsule_digest = getattr(capsule, "capsule_digest", None)
    if not isinstance(document, Mapping) or type(capsule_digest) is not str:
        raise IStar8AdapterError("capsule must be a validated VL Key State Capsule import")
    law = document.get("law")
    if not isinstance(law, Mapping) or law.get("seal_tag") != ISTAR8_SEAL_TAG:
        raise IStar8AdapterError("capsule does not declare the IStar8 seal schema")
    evidence = tuple(dict.fromkeys((capsule_digest, descriptor.descriptor_digest)))
    return VerificationRecord(
        subject_digest=capsule_digest,
        verifier_id="intelligent-emulation.istar8-capsule-binding",
        verifier_version="1.0.0",
        method="capsule-seal-tag-to-istar8-descriptor-binding",
        outcome=VerificationOutcome.SUPPORTED,
        scope={
            "capsule_seal_tag": ISTAR8_SEAL_TAG,
            "descriptor_digest": descriptor.descriptor_digest,
            "has_trap": descriptor.has_trap,
            "continuation_allowed": not descriptor.has_trap,
            "state_digest_linkage_defined": False,
            "excludes": [
                "cryptographic linkage between descriptor and capsule state_digest",
                "transaction history",
                "full Cayley table re-verification",
                "mathematical Ground truth",
            ],
        },
        evidence_digests=evidence,
        assumptions=(
            "the capsule's seal_tag declares the intended IStar descriptor family",
            "the current capsule schema does not define a direct holonomy8-to-state_digest binding",
        ),
    )


__all__ = [
    "IStar8AdapterError",
    "IStar8Import",
    "import_istar8_descriptor",
    "bind_istar8_descriptor_to_capsule",
]
