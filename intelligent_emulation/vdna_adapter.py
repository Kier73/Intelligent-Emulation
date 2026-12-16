"""vDNA-Lang strand envelope and .vdnat codec adapter.

This adapter validates the v0.1 binary envelope and preserves the strand as a
candidate program. It does not execute instructions, correct ECC, validate the
F2 affine syndrome, or interpret the epigenetic trailer.
"""
from __future__ import annotations

import hashlib
import struct
from dataclasses import dataclass
from typing import Any, Mapping

from .interchange import InterchangeError, ModelEnvelope, ObservationEnvelope


VDNA_MAGIC = b"vDNA"
VDNA_SPEC_VERSION = 1
VDNA_HEADER_SIZE = 64
VDNA_HEADER = struct.Struct("<4sHBBII32sQQ")
VDNA_MAX_PAYLOAD = 16 * 1024 * 1024
VDNA_MAX_TRAILER = 1024 * 1024
VDNA_BASE_TO_BITS = {"A": 0, "C": 1, "G": 2, "T": 3}
VDNA_BITS_TO_BASE = "ACGT"


class VDNAStrandAdapterError(InterchangeError):
    """A vDNA-Lang strand or text representation is malformed or unsupported."""


@dataclass(frozen=True, slots=True)
class VDNAStrandHeader:
    spec_version: int
    exec_profile: int
    ecc_mode: int
    codon_count: int
    directory_offset: int
    payload_digest: str
    affine_syndrome: int
    wal64_lineage: int

    @property
    def mutation_tolerant(self) -> bool:
        return bool(self.exec_profile & 0x08)

    @property
    def sequential_profile(self) -> bool:
        return bool(self.exec_profile & 0x01)

    @property
    def reversible_profile(self) -> bool:
        return bool(self.exec_profile & 0x02)

    @property
    def dataflow_profile(self) -> bool:
        return bool(self.exec_profile & 0x04)


@dataclass(frozen=True, slots=True)
class VDNAStrandImport:
    header: VDNAStrandHeader
    payload: bytes
    trailer: bytes
    model: ModelEnvelope
    observation: ObservationEnvelope


def decode_vdnat(
    text: str,
    *,
    allow_hex_operands: bool = False,
    max_bytes: int = VDNA_MAX_PAYLOAD + VDNA_HEADER_SIZE + VDNA_MAX_TRAILER,
) -> bytes:
    """Decode A/C/G/T quad-codons and explicit hexadecimal operand tokens."""
    if type(text) is not str:
        raise VDNAStrandAdapterError(".vdnat input must be text")
    if type(max_bytes) is not int or max_bytes < 0:
        raise VDNAStrandAdapterError("max_bytes must be a non-negative integer")
    output = bytearray()
    for line_number, line in enumerate(text.splitlines(), start=1):
        content = line.split(";", 1)[0]
        for token in content.split():
            if all(char in VDNA_BASE_TO_BITS for char in token) and len(token) % 4 == 0:
                for offset in range(0, len(token), 4):
                    value = 0
                    for base in token[offset:offset + 4]:
                        value = (value << 2) | VDNA_BASE_TO_BITS[base]
                    output.append(value)
            elif allow_hex_operands:
                try:
                    if len(token) % 2 != 0:
                        raise ValueError("odd hexadecimal token")
                    decoded = bytes.fromhex(token)
                except ValueError as exc:
                    raise VDNAStrandAdapterError(
                        f"invalid .vdnat token on line {line_number}: {token!r}"
                    ) from exc
                output.extend(decoded)
            else:
                raise VDNAStrandAdapterError(
                    f"invalid .vdnat token on line {line_number}: {token!r}"
                )
            if len(output) > max_bytes:
                raise VDNAStrandAdapterError(".vdnat input exceeds the configured byte limit")
    return bytes(output)


def encode_vdnat(data: bytes, *, codons_per_line: int = 16) -> str:
    """Encode bytes into the canonical four-base representation."""
    if type(data) is not bytes:
        raise VDNAStrandAdapterError("vDNA data must be immutable bytes")
    if type(codons_per_line) is not int or codons_per_line < 1:
        raise VDNAStrandAdapterError("codons_per_line must be a positive integer")
    codons = []
    for value in data:
        codons.append("".join(
            VDNA_BITS_TO_BASE[(value >> shift) & 0x03]
            for shift in (6, 4, 2, 0)
        ))
    return "\n".join(
        " ".join(codons[index:index + codons_per_line])
        for index in range(0, len(codons), codons_per_line)
    )


def parse_vdna_strand(raw: bytes) -> tuple[VDNAStrandHeader, bytes, bytes]:
    """Verify the fixed v0.1 header and payload SHA-256; preserve any trailer."""
    if type(raw) is not bytes:
        raise VDNAStrandAdapterError(".vdna strand must be immutable bytes")
    if len(raw) < VDNA_HEADER_SIZE:
        raise VDNAStrandAdapterError("vDNA strand is shorter than its 64-byte header")
    if len(raw) > VDNA_HEADER_SIZE + VDNA_MAX_PAYLOAD + VDNA_MAX_TRAILER:
        raise VDNAStrandAdapterError("vDNA strand exceeds the configured payload and trailer limits")
    (
        magic, spec_version, exec_profile, ecc_mode, codon_count,
        directory_offset, payload_digest_bytes, affine_syndrome, wal64_lineage,
    ) = VDNA_HEADER.unpack(raw[:VDNA_HEADER_SIZE])
    if magic != VDNA_MAGIC:
        raise VDNAStrandAdapterError("vDNA strand magic mismatch")
    if spec_version != VDNA_SPEC_VERSION:
        raise VDNAStrandAdapterError("unsupported vDNA spec version")
    if exec_profile & 0xF0:
        raise VDNAStrandAdapterError("vDNA execution profile uses reserved bits")
    if ecc_mode not in {0, 1, 2, 3}:
        raise VDNAStrandAdapterError("unknown vDNA ECC mode")
    if codon_count > VDNA_MAX_PAYLOAD:
        raise VDNAStrandAdapterError("vDNA payload exceeds the 16 MiB adapter limit")
    payload_end = VDNA_HEADER_SIZE + codon_count
    if len(raw) < payload_end:
        raise VDNAStrandAdapterError("vDNA payload is truncated")
    if directory_offset > codon_count:
        raise VDNAStrandAdapterError("gene directory offset is outside the payload")
    payload = raw[VDNA_HEADER_SIZE:payload_end]
    trailer = raw[payload_end:]
    supplied_digest = payload_digest_bytes.hex()
    computed_digest = hashlib.sha256(payload).hexdigest()
    if computed_digest != supplied_digest:
        raise VDNAStrandAdapterError("vDNA payload SHA-256 mismatch")
    header = VDNAStrandHeader(
        spec_version=spec_version,
        exec_profile=exec_profile,
        ecc_mode=ecc_mode,
        codon_count=codon_count,
        directory_offset=directory_offset,
        payload_digest=supplied_digest,
        affine_syndrome=affine_syndrome,
        wal64_lineage=wal64_lineage,
    )
    return header, payload, trailer


def import_vdna_strand(
    raw: bytes,
    *,
    source_revision: str,
    spec_revision: str,
    source_locator: str = "inline:vdna-strand",
    source_repository: str = "Kier73/vDNA-Lang",
    spec_path: str = "01_Codon_ISA_and_Framing_Spec.md",
) -> VDNAStrandImport:
    """Import a vDNA strand as a hypothesis and a source-linked header observation."""
    for value, label in (
        (source_revision, "source_revision"),
        (spec_revision, "spec_revision"),
        (source_locator, "source_locator"),
        (source_repository, "source_repository"),
        (spec_path, "spec_path"),
    ):
        if type(value) is not str or not value.strip():
            raise VDNAStrandAdapterError(f"{label} must be non-empty text")
    header, payload, trailer = parse_vdna_strand(raw)
    source_digest = hashlib.sha256(raw).hexdigest()
    target_id = f"vdna-payload:{header.payload_digest}"
    domain = {
        "codon_width_bits": 8,
        "codon_bases": ["A", "C", "G", "T"],
        "base_bit_order": "big-endian-two-bit-pairs",
        "payload_byte_count": len(payload),
        "codon_count": header.codon_count,
        "exec_profile": header.exec_profile,
        "ecc_mode": header.ecc_mode,
    }
    semantics = {
        "payload_digest": header.payload_digest,
        "gene_directory_offset": header.directory_offset,
        "affine_observer_syndrome": f"{header.affine_syndrome:016x}",
        "wal64_lineage_prefix": f"{header.wal64_lineage:016x}",
        "trailer_byte_count": len(trailer),
        "execution_performed": False,
        "ecc_correction_performed": False,
        "affine_syndrome_verified": False,
        "orf_translation_performed": False,
        "epigenetic_overlay_interpreted": False,
    }
    model = ModelEnvelope(
        model_id="vdna-langk-strand",
        version=str(header.spec_version),
        target_id=target_id,
        model_class="vdna-codon-strand",
        domain=domain,
        semantics=semantics,
        assumptions=(
            "the vDNA v0.1 64-byte header is the governing envelope",
            "the payload SHA-256 binds the exact wire payload bytes",
            "the affine observer syndrome is preserved but not independently verified",
            "ECC correction, ORF translation, and epigenetic overlay interpretation are outside this adapter",
        ),
        origin={
            "repository": source_repository,
            "path": spec_path,
            "revision": spec_revision,
            "source_digest": source_digest,
            "payload_digest": header.payload_digest,
        },
        status="hypothesis",
    )
    observation = ObservationEnvelope(
        target_id=target_id,
        source_revision=source_revision,
        observer_id="vdna-langk.strand-envelope-parser",
        observer_version="vDNA-Lang.spec.v0.1",
        source_digest=source_digest,
        source_locator={
            "kind": "vdna-strand",
            "locator": source_locator,
            "header_bytes": VDNA_HEADER_SIZE,
            "payload_bytes": len(payload),
            "trailer_bytes": len(trailer),
            "payload_digest": header.payload_digest,
        },
        value={
            "magic": VDNA_MAGIC.decode("ascii"),
            "spec_version": header.spec_version,
            "exec_profile": header.exec_profile,
            "ecc_mode": header.ecc_mode,
            "codon_count": header.codon_count,
            "directory_offset": header.directory_offset,
            "payload_digest": header.payload_digest,
            "affine_syndrome": f"{header.affine_syndrome:016x}",
            "wal64_lineage": f"{header.wal64_lineage:016x}",
        },
        units="bytes-and-quad-codons",
        uncertainty={
            "ecc_corrected": False,
            "affine_syndrome_verified": False,
            "orf_parsed": False,
            "instructions_executed": False,
            "trailer_interpreted": False,
            "trailer_is_opaque": bool(trailer),
        },
    )
    return VDNAStrandImport(
        header=header,
        payload=payload,
        trailer=trailer,
        model=model,
        observation=observation,
    )


def import_vdna_text(
    text: str,
    *,
    allow_hex_operands: bool = False,
    **kwargs: Any,
) -> VDNAStrandImport:
    """Decode canonical .vdnat text (or explicit hex-operand form) and import it."""
    return import_vdna_strand(
        decode_vdnat(text, allow_hex_operands=allow_hex_operands), **kwargs
    )


__all__ = [
    "VDNAStrandAdapterError",
    "VDNAStrandHeader",
    "VDNAStrandImport",
    "decode_vdnat",
    "encode_vdnat",
    "parse_vdna_strand",
    "import_vdna_strand",
    "import_vdna_text",
]
