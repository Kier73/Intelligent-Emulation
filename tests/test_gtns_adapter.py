from __future__ import annotations

import hashlib
import json
import struct

import pytest

from intelligent_emulation.gtns_adapter import (
    GTNS_HEADER,
    GTNS_MAGIC,
    GTNS_VERSION,
    GTNSAdapterError,
    import_gtns_container,
    parse_gtns_container,
    verify_gtns_native_result,
)
from intelligent_emulation.vdna_adapter import encode_vdnat


def canonical_orf() -> bytes:
    code = bytearray([0x03])
    code.extend(struct.pack("<III", 1, 0, 5000))  # motif, in/out types, gene ATP cap
    code.append(0x18)
    code.extend(struct.pack("<i", 98304))
    code.append(0x18)
    code.extend(struct.pack("<i", 147456))
    code.append(0x4A)  # Q16.16 multiply, ties-to-even
    code.append(0x18)
    code.extend(struct.pack("<i", 3))
    code.append(0x18)
    code.extend(struct.pack("<i", 32768))
    code.append(0x4A)
    code.append(0x48)  # saturating Q16 add
    code.append(0x18)
    code.extend(struct.pack("<i", 0x57))
    code.append(0x18)
    code.extend(struct.pack("<i", 0x83))
    code.append(0x72)  # GF(2^8) multiply
    code.append(0x40)  # wrapping i32 add
    code.append(0x0C)  # ORF_STOP
    return bytes(code)


def pack_gtns(
    text: str,
    *,
    profile: str = "A",
    atp_budget: int = 10000,
    manifest_override: bytes | None = None,
) -> bytes:
    vdnat_bytes = text.encode("utf-8")
    manifest = {
        "schema": "gtn.seed-container.v2.2",
        "container_version": "2.2",
        "codec_profile": "vdnat_embedded_v22",
        "embedded_vdnat_profile": profile,
        "embedded_vdnat_atp_budget": atp_budget,
        "embedded_vdnat_bytes": len(vdnat_bytes),
        "embedded_vdnat_sha256": hashlib.sha256(vdnat_bytes).hexdigest(),
    }
    manifest_bytes = manifest_override or json.dumps(
        manifest, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    seal = hashlib.sha256(GTNS_MAGIC + manifest_bytes + vdnat_bytes).digest()
    header = GTNS_HEADER.pack(GTNS_MAGIC, GTNS_VERSION, len(manifest_bytes), len(vdnat_bytes))
    return header + manifest_bytes + vdnat_bytes + seal


def test_gtns_v22_import_executes_embedded_stage1_orf() -> None:
    text = encode_vdnat(canonical_orf())
    result = import_gtns_container(
        pack_gtns(text),
        source_revision="virtual-layer-main-commit",
        source_locator="fixture/mt2.vdnat.gtns",
    )
    assert result.manifest.schema == "gtn.seed-container.v2.2"
    assert result.manifest.embedded_vdnat_profile == "A"
    assert result.raw_orf == canonical_orf()
    assert result.vm_result.status == "OK"
    assert result.vm_result.fault_code == "NONE"
    assert result.vm_result.stack_depth == 1
    assert result.vm_result.stack_top == 221379
    assert result.vm_result.atp_used == 24
    assert result.model.status == "hypothesis"
    assert result.model.ground_digest == ""
    assert result.verification.outcome.value == "supported"
    assert result.observation.uncertainty["native_cross_substrate_parity_verified"] is False


def test_gtns_native_result_verifier_supports_and_refutes_cross_substrate_tuple() -> None:
    imported = import_gtns_container(
        pack_gtns(encode_vdnat(canonical_orf())),
        source_revision="virtual-layer-main-commit",
    )
    exact = verify_gtns_native_result(
        imported,
        {"status": "OK", "sp": 1, "stack_top": 221379},
    )
    assert exact.outcome.value == "supported"
    altered = verify_gtns_native_result(
        imported,
        {"status": "OK", "sp": 1, "stack_top": 221378},
    )
    assert altered.outcome.value == "refuted"


def test_gtns_rejects_single_byte_tampering() -> None:
    raw = bytearray(pack_gtns(encode_vdnat(canonical_orf())))
    raw[-1] ^= 1
    with pytest.raises(GTNSAdapterError, match="triple-seal mismatch"):
        parse_gtns_container(bytes(raw))


def test_gtns_rejects_wrong_magic_version_and_declared_length() -> None:
    raw = bytearray(pack_gtns(encode_vdnat(canonical_orf())))
    raw[0] ^= 1
    with pytest.raises(GTNSAdapterError, match="magic"):
        parse_gtns_container(bytes(raw))
    raw = bytearray(pack_gtns(encode_vdnat(canonical_orf())))
    struct.pack_into("<H", raw, 4, GTNS_VERSION + 1)
    with pytest.raises(GTNSAdapterError, match="version"):
        parse_gtns_container(bytes(raw))
    with pytest.raises(GTNSAdapterError, match="exact container size"):
        parse_gtns_container(pack_gtns(encode_vdnat(canonical_orf())) + b"x")


def test_gtns_rejects_noncanonical_and_duplicate_manifest_keys() -> None:
    text = encode_vdnat(canonical_orf())
    vdnat_bytes = text.encode("utf-8")
    manifest_document = {
        "schema": "gtn.seed-container.v2.2",
        "container_version": "2.2",
        "codec_profile": "vdnat_embedded_v22",
        "embedded_vdnat_profile": "A",
        "embedded_vdnat_atp_budget": 10000,
        "embedded_vdnat_bytes": len(vdnat_bytes),
        "embedded_vdnat_sha256": hashlib.sha256(vdnat_bytes).hexdigest(),
    }
    noncanonical = json.dumps(manifest_document, separators=(", ", ": ")).encode()
    with pytest.raises(GTNSAdapterError, match="canonical sorted compact JSON"):
        parse_gtns_container(pack_gtns(text, manifest_override=noncanonical))
    duplicate = (
        b'{"schema":"gtn.seed-container.v2.2","schema":"gtn.seed-container.v2.2",'
        b'"container_version":"2.2"}'
    )
    with pytest.raises(GTNSAdapterError, match="duplicate key"):
        parse_gtns_container(pack_gtns(text, manifest_override=duplicate))


def test_gtns_rejects_manifest_embedded_hash_mismatch() -> None:
    text = encode_vdnat(canonical_orf())
    manifest = {
        "schema": "gtn.seed-container.v2.2",
        "container_version": "2.2",
        "codec_profile": "vdnat_embedded_v22",
        "embedded_vdnat_profile": "A",
        "embedded_vdnat_atp_budget": 10000,
        "embedded_vdnat_bytes": len(text.encode()),
        "embedded_vdnat_sha256": "0" * 64,
    }
    encoded = json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode()
    with pytest.raises(GTNSAdapterError, match="embedded vdnat SHA-256"):
        parse_gtns_container(pack_gtns(text, manifest_override=encoded))


def test_gtns_rejects_invalid_embedded_alphabet() -> None:
    raw = pack_gtns("ACGT ACNX")
    with pytest.raises(GTNSAdapterError, match="cannot be decoded"):
        import_gtns_container(raw, source_revision="virtual-layer-main-commit")


def test_gtns_interpreter_fails_closed_on_unsupported_opcode() -> None:
    code = bytearray(canonical_orf())
    code[code.index(0x72)] = 0x99
    result = import_gtns_container(
        pack_gtns(encode_vdnat(bytes(code))),
        source_revision="virtual-layer-main-commit",
    )
    assert result.vm_result.status == "REFUSED"
    assert result.vm_result.fault_code == "ILLEGAL_INSTRUCTION_HALT"


def test_gtns_interpreter_enforces_atp_budget_and_gene_cap() -> None:
    text = encode_vdnat(canonical_orf())
    budget_exhausted = import_gtns_container(
        pack_gtns(text, atp_budget=10),
        source_revision="virtual-layer-main-commit",
    )
    assert budget_exhausted.vm_result.status == "APOPTOSIS"
    assert budget_exhausted.vm_result.fault_code == "METABOLIC_EXHAUSTION"

    code = bytearray(canonical_orf())
    struct.pack_into("<I", code, 9, 1)  # gene ATP cap below the first instruction cost
    gene_exhausted = import_gtns_container(
        pack_gtns(encode_vdnat(bytes(code))),
        source_revision="virtual-layer-main-commit",
    )
    assert gene_exhausted.vm_result.status == "APOPTOSIS"
    assert gene_exhausted.vm_result.fault_code == "METABOLIC_EXHAUSTION"


def test_gtns_interpreter_rejects_truncated_immediate_and_stack_underflow() -> None:
    truncated = bytes([0x03]) + struct.pack("<III", 1, 0, 5000) + bytes([0x18, 0x01, 0x02]) + bytes([0x0C])
    result = import_gtns_container(
        pack_gtns(encode_vdnat(truncated)),
        source_revision="virtual-layer-main-commit",
    )
    assert result.vm_result.status == "REFUSED"
    assert result.vm_result.fault_code == "FATAL_TRUNCATION_FAULT"

    underflow = bytes([0x03]) + struct.pack("<III", 1, 0, 5000) + bytes([0x40, 0x0C])
    result = import_gtns_container(
        pack_gtns(encode_vdnat(underflow)),
        source_revision="virtual-layer-main-commit",
    )
    assert result.vm_result.status == "APOPTOSIS"
    assert result.vm_result.fault_code == "STACK_UNDERFLOW"


def test_gtns_resource_ceilings_and_native_result_schema() -> None:
    raw = pack_gtns(encode_vdnat(canonical_orf()))
    with pytest.raises(GTNSAdapterError, match="size limit"):
        parse_gtns_container(raw, max_container_bytes=64)
    imported = import_gtns_container(raw, source_revision="virtual-layer-main-commit")
    with pytest.raises(GTNSAdapterError, match="missing"):
        verify_gtns_native_result(imported, {"status": "OK"})
