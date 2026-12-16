"""GTNS v2.2 wrapper verifier for embedded vDNA-Lang Stage-1 ORF text.

This format is distinct from GTN1 tensor containers and GTN2VLD sample files.
It binds a canonical JSON manifest and embedded A/C/G/T .vdnat text with a
SHA-256 triple seal, then invokes the bounded Stage-1 ORF interpreter.
"""
from __future__ import annotations

import hashlib
import json
import re
import struct
from dataclasses import dataclass
from typing import Any, Mapping

from .interchange import (
    InterchangeError,
    ModelEnvelope,
    ObservationEnvelope,
    VerificationOutcome,
    VerificationRecord,
)
from .vdna_adapter import VDNAStrandAdapterError, decode_vdnat
from .vdna_orf_adapter import VDNAORFResult, execute_vdna_orf


GTNS_MAGIC = b"GTNS"
GTNS_VERSION = 22
GTNS_HEADER = struct.Struct("<4sHII")
GTNS_HEADER_SIZE = GTNS_HEADER.size
GTNS_SEAL_SIZE = 32
GTNS_MAX_CONTAINER_BYTES = 16 * 1024 * 1024
GTNS_MAX_MANIFEST_BYTES = 1024 * 1024
GTNS_MAX_VDNAT_BYTES = 8 * 1024 * 1024
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_MANIFEST_KEYS = {
    "schema",
    "container_version",
    "codec_profile",
    "embedded_vdnat_profile",
    "embedded_vdnat_atp_budget",
    "embedded_vdnat_bytes",
    "embedded_vdnat_sha256",
}


class GTNSAdapterError(InterchangeError):
    """Malformed GTNS v2.2 wrapper, invalid embedded strand, or failed triple seal."""


@dataclass(frozen=True, slots=True)
class GTNSManifest:
    schema: str
    container_version: str
    codec_profile: str
    embedded_vdnat_profile: str
    embedded_vdnat_atp_budget: int
    embedded_vdnat_bytes: int
    embedded_vdnat_sha256: str


@dataclass(frozen=True, slots=True)
class GTNSImport:
    manifest: GTNSManifest
    container_digest: str
    manifest_digest: str
    embedded_text_digest: str
    embedded_text: str
    embedded_text_bytes: bytes
    raw_orf: bytes
    triple_seal_hex: str
    vm_result: VDNAORFResult
    model: ModelEnvelope
    observation: ObservationEnvelope
    verification: VerificationRecord


def _canonical_manifest_bytes(value: Mapping[str, Any]) -> bytes:
    try:
        return json.dumps(
            dict(value),
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=True,
            allow_nan=False,
        ).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise GTNSAdapterError(f"manifest is not canonical JSON: {exc}") from exc


def _parse_manifest(raw: bytes) -> dict[str, Any]:
    def no_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for key, value in pairs:
            if key in result:
                raise GTNSAdapterError(f"manifest contains duplicate key {key!r}")
            result[key] = value
        return result

    def reject_constant(value: str) -> None:
        raise GTNSAdapterError(f"manifest contains forbidden JSON constant {value}")

    try:
        text = raw.decode("utf-8", errors="strict")
        document = json.loads(
            text,
            object_pairs_hook=no_duplicate_keys,
            parse_constant=reject_constant,
        )
    except GTNSAdapterError:
        raise
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise GTNSAdapterError(f"manifest is not valid UTF-8 JSON: {exc}") from exc
    if type(document) is not dict:
        raise GTNSAdapterError("manifest must be a JSON object")
    if set(document) != _MANIFEST_KEYS:
        raise GTNSAdapterError("manifest has missing or unexpected fields")
    if _canonical_manifest_bytes(document) != raw:
        raise GTNSAdapterError("manifest bytes are not canonical sorted compact JSON")
    return document


def parse_gtns_container(
    container: bytes,
    *,
    max_container_bytes: int = GTNS_MAX_CONTAINER_BYTES,
    max_manifest_bytes: int = GTNS_MAX_MANIFEST_BYTES,
    max_vdnat_bytes: int = GTNS_MAX_VDNAT_BYTES,
) -> tuple[GTNSManifest, bytes, bytes, str]:
    """Verify GTNS framing, canonical manifest, embedded text digest and triple seal."""
    if type(container) is not bytes:
        raise GTNSAdapterError("container must be immutable bytes")
    for value, label, minimum in (
        (max_container_bytes, "max_container_bytes", GTNS_HEADER_SIZE + GTNS_SEAL_SIZE),
        (max_manifest_bytes, "max_manifest_bytes", 1),
        (max_vdnat_bytes, "max_vdnat_bytes", 1),
    ):
        if type(value) is not int or value < minimum:
            raise GTNSAdapterError(f"{label} must be an integer >= {minimum}")
    if len(container) > max_container_bytes:
        raise GTNSAdapterError("container exceeds configured size limit")
    if len(container) < GTNS_HEADER_SIZE + GTNS_SEAL_SIZE:
        raise GTNSAdapterError("container is shorter than header and triple seal")

    magic, version, manifest_length, vdnat_length = GTNS_HEADER.unpack_from(container, 0)
    if magic != GTNS_MAGIC:
        raise GTNSAdapterError("GTNS magic mismatch")
    if version != GTNS_VERSION:
        raise GTNSAdapterError("unsupported GTNS container version")
    if manifest_length == 0 or manifest_length > max_manifest_bytes:
        raise GTNSAdapterError("manifest length is zero or exceeds configured limit")
    if vdnat_length == 0 or vdnat_length > max_vdnat_bytes:
        raise GTNSAdapterError("embedded vdnat length is zero or exceeds configured limit")

    expected_length = GTNS_HEADER_SIZE + manifest_length + vdnat_length + GTNS_SEAL_SIZE
    if len(container) != expected_length:
        raise GTNSAdapterError("GTNS declared lengths do not match exact container size")

    manifest_start = GTNS_HEADER_SIZE
    manifest_end = manifest_start + manifest_length
    vdnat_end = manifest_end + vdnat_length
    manifest_bytes = container[manifest_start:manifest_end]
    vdnat_bytes = container[manifest_end:vdnat_end]
    supplied_seal = container[vdnat_end:]
    calculated_seal = hashlib.sha256(GTNS_MAGIC + manifest_bytes + vdnat_bytes).digest()
    if supplied_seal != calculated_seal:
        raise GTNSAdapterError("GTNS triple-seal mismatch")

    document = _parse_manifest(manifest_bytes)
    if document["schema"] != "gtn.seed-container.v2.2":
        raise GTNSAdapterError("unsupported GTNS manifest schema")
    if document["container_version"] != "2.2":
        raise GTNSAdapterError("manifest container_version mismatch")
    if document["codec_profile"] != "vdnat_embedded_v22":
        raise GTNSAdapterError("unsupported GTNS codec profile")
    profile = document["embedded_vdnat_profile"]
    budget = document["embedded_vdnat_atp_budget"]
    embedded_bytes = document["embedded_vdnat_bytes"]
    embedded_digest = document["embedded_vdnat_sha256"]
    if type(profile) is not str or not profile.strip():
        raise GTNSAdapterError("embedded_vdnat_profile must be non-empty text")
    if type(budget) is not int or not 0 <= budget <= 0xFFFFFFFF:
        raise GTNSAdapterError("embedded_vdnat_atp_budget must be a u32 integer")
    if type(embedded_bytes) is not int or embedded_bytes != vdnat_length:
        raise GTNSAdapterError("manifest embedded_vdnat_bytes differs from the framed payload length")
    if type(embedded_digest) is not str or not _SHA256_RE.fullmatch(embedded_digest):
        raise GTNSAdapterError("embedded_vdnat_sha256 must be lowercase SHA-256 hex")
    if hashlib.sha256(vdnat_bytes).hexdigest() != embedded_digest:
        raise GTNSAdapterError("embedded vdnat SHA-256 mismatch")

    manifest = GTNSManifest(
        schema=document["schema"],
        container_version=document["container_version"],
        codec_profile=document["codec_profile"],
        embedded_vdnat_profile=profile,
        embedded_vdnat_atp_budget=budget,
        embedded_vdnat_bytes=embedded_bytes,
        embedded_vdnat_sha256=embedded_digest,
    )
    return manifest, manifest_bytes, vdnat_bytes, supplied_seal.hex()


def import_gtns_container(
    container: bytes,
    *,
    source_revision: str,
    source_repository: str = "Kier73/The-Virtual-Layer",
    source_path: str = "The Virtual Layer/adapters/ecosystem_bridge/substrate_parity.py",
    source_locator: str = "inline:gtns-container",
    max_container_bytes: int = GTNS_MAX_CONTAINER_BYTES,
    max_steps: int = 100000,
) -> GTNSImport:
    """Verify and import a GTNS wrapper, decode its ORF, and run the bounded reference VM."""
    for value, label in (
        (source_revision, "source_revision"),
        (source_repository, "source_repository"),
        (source_path, "source_path"),
        (source_locator, "source_locator"),
    ):
        if type(value) is not str or not value.strip():
            raise GTNSAdapterError(f"{label} must be non-empty text")

    manifest, manifest_bytes, vdnat_bytes, triple_seal_hex = parse_gtns_container(
        container,
        max_container_bytes=max_container_bytes,
    )
    try:
        embedded_text = vdnat_bytes.decode("utf-8", errors="strict")
        raw_orf = decode_vdnat(embedded_text)
    except (UnicodeDecodeError, VDNAStrandAdapterError) as exc:
        raise GTNSAdapterError(f"embedded vdnat text cannot be decoded: {exc}") from exc
    vm_result = execute_vdna_orf(
        raw_orf,
        atp_budget=manifest.embedded_vdnat_atp_budget,
        max_steps=max_steps,
    )

    container_digest = hashlib.sha256(container).hexdigest()
    manifest_digest = hashlib.sha256(manifest_bytes).hexdigest()
    embedded_text_digest = hashlib.sha256(vdnat_bytes).hexdigest()
    raw_orf_digest = hashlib.sha256(raw_orf).hexdigest()
    target_id = f"gtns-vdna-orf:{container_digest}"
    vm_document = vm_result.to_dict()
    model = ModelEnvelope(
        model_id="virtual-layer.gtns-vdna-stage1",
        version=manifest.container_version,
        target_id=target_id,
        model_class="embedded-vdna-stage1-orf-program",
        domain={
            "container_format": "GTNS",
            "container_version": manifest.container_version,
            "codec_profile": manifest.codec_profile,
            "embedded_vdnat_profile": manifest.embedded_vdnat_profile,
            "embedded_vdnat_bytes": manifest.embedded_vdnat_bytes,
            "raw_orf_bytes": len(raw_orf),
        },
        semantics={
            "triple_seal_hex": triple_seal_hex,
            "embedded_vdnat_sha256": manifest.embedded_vdnat_sha256,
            "raw_orf_sha256": raw_orf_digest,
            "reference_vm_result": vm_document,
            "native_cross_substrate_parity_verified": False,
            "publisher_authenticated": False,
            "ground_truth_established": False,
        },
        assumptions=(
            "the GTNS v2.2 wrapper layout and manifest contract are the governing format",
            "the embedded A/C/G/T text uses the Stage-1 vDNA-Lang base mapping",
            "only the explicitly implemented Stage-1 ORF opcode subset is executable",
            "the SHA-256 triple seal binds bytes but does not authenticate the publisher",
        ),
        origin={
            "repository": source_repository,
            "path": source_path,
            "revision": source_revision,
            "container_sha256": container_digest,
        },
        status="hypothesis",
    )
    observation = ObservationEnvelope(
        target_id=target_id,
        source_revision=source_revision,
        observer_id="intelligent-emulation.gtns-vdna-observer",
        observer_version="1.0.0",
        source_digest=container_digest,
        source_locator={
            "kind": "gtns-container",
            "locator": source_locator,
            "container_bytes": len(container),
            "manifest_sha256": manifest_digest,
            "embedded_vdnat_sha256": embedded_text_digest,
            "raw_orf_sha256": raw_orf_digest,
        },
        value={
            "manifest": {
                "schema": manifest.schema,
                "container_version": manifest.container_version,
                "codec_profile": manifest.codec_profile,
                "embedded_vdnat_profile": manifest.embedded_vdnat_profile,
                "embedded_vdnat_atp_budget": manifest.embedded_vdnat_atp_budget,
                "embedded_vdnat_bytes": manifest.embedded_vdnat_bytes,
                "embedded_vdnat_sha256": manifest.embedded_vdnat_sha256,
            },
            "reference_vm_result": vm_document,
        },
        units="bytes-instructions-atp",
        uncertainty={
            "container_integrity_verified": True,
            "embedded_text_integrity_verified": True,
            "reference_vm_executed": True,
            "native_cross_substrate_parity_verified": False,
            "publisher_authenticated": False,
            "ground_truth_established": False,
        },
    )
    evidence = tuple(dict.fromkeys((container_digest, manifest_digest, embedded_text_digest, raw_orf_digest)))
    verification = VerificationRecord(
        subject_digest=container_digest,
        verifier_id="intelligent-emulation.gtns-vdna-verifier",
        verifier_version="1.0.0",
        method="gtns-v2.2-triple-seal-and-bounded-vdna-stage1-reference-vm",
        outcome=VerificationOutcome.SUPPORTED,
        scope={
            "checks": [
                "GTNS v2.2 magic, version, exact length and configured bounds",
                "canonical JSON manifest with exact schema and fields",
                "SHA-256 triple seal over magic, manifest and embedded text",
                "embedded text length and SHA-256",
                "strict A/C/G/T decoding",
                "bounded Stage-1 ORF interpretation with ATP and stack ceilings",
            ],
            "reference_vm_status": vm_result.status,
            "reference_vm_fault": vm_result.fault_code,
            "excludes": [
                "publisher authentication",
                "native C11, Rust, or WASM parity unless separately supplied",
                "full Stage-1 opcode coverage",
                "physical execution",
                "mathematical Ground truth",
            ],
        },
        evidence_digests=evidence,
        assumptions=(
            "verification applies only to this exact GTNS container",
            "unsupported ORF instructions are refused rather than approximated",
        ),
    )
    return GTNSImport(
        manifest=manifest,
        container_digest=container_digest,
        manifest_digest=manifest_digest,
        embedded_text_digest=embedded_text_digest,
        embedded_text=embedded_text,
        embedded_text_bytes=vdnat_bytes,
        raw_orf=raw_orf,
        triple_seal_hex=triple_seal_hex,
        vm_result=vm_result,
        model=model,
        observation=observation,
        verification=verification,
    )


def verify_gtns_native_result(
    imported: GTNSImport,
    native_result: Mapping[str, Any],
) -> VerificationRecord:
    """Compare the documented cross-substrate status/stack tuple to the reference VM."""
    if not isinstance(imported, GTNSImport):
        raise GTNSAdapterError("imported must be a GTNSImport")
    if not isinstance(native_result, Mapping):
        raise GTNSAdapterError("native_result must be a mapping")
    required = {"status", "sp", "stack_top"}
    if not required.issubset(native_result):
        raise GTNSAdapterError("native result is missing status, sp, or stack_top")
    if type(native_result["status"]) is not str:
        raise GTNSAdapterError("native status must be text")
    if type(native_result["sp"]) is not int or type(native_result["stack_top"]) is not int:
        raise GTNSAdapterError("native sp and stack_top must be integers")
    candidate = {
        "status": native_result["status"],
        "sp": native_result["sp"],
        "stack_top": native_result["stack_top"],
    }
    reference = {
        "status": imported.vm_result.status,
        "sp": imported.vm_result.stack_depth,
        "stack_top": imported.vm_result.stack_top,
    }
    matches = candidate == reference
    native_digest = hashlib.sha256(
        json.dumps(candidate, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")
    ).hexdigest()
    evidence = tuple(dict.fromkeys((imported.container_digest, native_digest)))
    return VerificationRecord(
        subject_digest=imported.container_digest,
        verifier_id="intelligent-emulation.gtns-native-parity-verifier",
        verifier_version="1.0.0",
        method="exact-native-status-stack-result-comparison",
        outcome=VerificationOutcome.SUPPORTED if matches else VerificationOutcome.REFUTED,
        scope={
            "fields_compared": ["status", "sp", "stack_top"],
            "exact_match": matches,
            "native_result_sha256": native_digest,
            "excludes": ["native binary integrity", "host integrity", "physical execution"],
        },
        evidence_digests=evidence,
        assumptions=(
            "the supplied native result is honestly attributed to the embedded strand and intended runtime",
            "the comparison covers only the three documented cross-substrate result fields",
        ),
    )


__all__ = [
    "GTNSAdapterError",
    "GTNSManifest",
    "GTNSImport",
    "parse_gtns_container",
    "import_gtns_container",
    "verify_gtns_native_result",
]
