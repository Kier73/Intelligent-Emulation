"""Independent, bounded reader for VLD Genomic-Algebra .gtn v1.0 containers.

The reader verifies the documented byte-level integrity envelope and imports
locus metadata as a hypothesis. It does not decode model tensors, execute a
ribosome, authenticate a publisher, or establish mathematical Ground truth.
"""
from __future__ import annotations

import hashlib
import struct
from dataclasses import dataclass
from typing import Any

from .interchange import (
    InterchangeError,
    ModelEnvelope,
    ObservationEnvelope,
    VerificationOutcome,
    VerificationRecord,
)


GTN_MAGIC = b"GTN1\x00\x00\x00\x00"
GTN_VERSION = 1
GTN_HEADER_SIZE = 64
GTN_TOC_ENTRY_SIZE = 64
GTN_FOOTER_SIZE = 64
GTN_HEADER = struct.Struct("<8sIIIIQQQQQ")
GTN_TOC_ENTRY = struct.Struct("<32sIIIQQI")
GTN_MAX_CONTAINER_BYTES = 1024 * 1024 * 1024
GTN_MAX_LOCI = 65536
GTN_ALIGNMENT = 64
GTN_MASK32 = 0xFFFFFFFF
GTN_VAL5_MODULUS = 1220703125  # 5^13
GTN_CODECS = {
    1: "ABSORBED_DPLUS",
    2: "FWHT_Q4G32",
    3: "FWHT_TERNARY5",
    4: "DUAL_CONSENSUS_Q4",
    5: "EXACT_Q16",
    6: "FWHT_Q8G32",
}


class GTNAdapterError(InterchangeError):
    """A .gtn container is malformed, out of bounds, or fails integrity checks."""


@dataclass(frozen=True, slots=True)
class GTNHeader:
    version: int
    flags: int
    locus_count: int
    header_bytes: int
    toc_offset: int
    data_offset: int
    total_bytes: int
    val5_guard: int
    reserved: int


@dataclass(frozen=True, slots=True)
class GTNLocus:
    name: str
    codec_id: int
    codec: str
    rows: int
    cols: int
    payload_offset: int
    payload: bytes
    payload_digest: str
    payload_val5_crc: int


@dataclass(frozen=True, slots=True)
class GTNImport:
    header: GTNHeader
    loci: tuple[GTNLocus, ...]
    container_digest: str
    pre_seal_digest: str
    istar8_seal: tuple[int, ...]
    model: ModelEnvelope
    observation: ObservationEnvelope
    verification: VerificationRecord


def _align64(value: int) -> int:
    return (value + (GTN_ALIGNMENT - 1)) & ~(GTN_ALIGNMENT - 1)


def _compute_istar8_seal(data: bytes) -> tuple[int, ...]:
    """Independent reproduction of the source's eight-lane ARX integrity seal."""
    state = [
        0x6A09E667, 0xBB67AE85, 0x3C6EF372, 0xA54FF53A,
        0x510E527F, 0x9B05688C, 0x1F83D9AB, 0x5BE0CD19,
    ]
    padded = data + b"\x80" + (b"\x00" * ((32 - ((len(data) + 1) % 32)) % 32))
    for offset in range(0, len(padded), 32):
        words = struct.unpack_from("<8I", padded, offset)
        for index, word in enumerate(words):
            state[index] = (state[index] ^ word) & GTN_MASK32
        for round_index in range(8):
            for index in range(8):
                a = state[index]
                b = state[(index + 1) & 7]
                c = state[(index + 3) & 7]
                rotate_b = ((round_index + index) % 27) + 1
                rotate_c = ((2 * round_index + index) % 23) + 3
                rb = ((b ^ 0x9E3779B9) << rotate_b) & GTN_MASK32
                rb |= ((b ^ 0x9E3779B9) & GTN_MASK32) >> (32 - rotate_b)
                rc = ((c << rotate_c) & GTN_MASK32) | ((c & GTN_MASK32) >> (32 - rotate_c))
                mix = (a + rb) & GTN_MASK32
                state[index] = (mix ^ rc) & GTN_MASK32
    return tuple(state)


def _compute_val5_guard(data: bytes) -> int:
    """Reproduce the source's polynomial byte guard modulo 5^13."""
    accumulator = 1
    for byte in data:
        accumulator = (accumulator * 257 + byte + 1) % GTN_VAL5_MODULUS
    return accumulator


def _fail(reason: str) -> None:
    raise GTNAdapterError(f".gtn integrity or structure failure: {reason}")


def parse_gtn_container(
    container: bytes,
    *,
    max_container_bytes: int = GTN_MAX_CONTAINER_BYTES,
    max_loci: int = GTN_MAX_LOCI,
) -> tuple[GTNHeader, tuple[GTNLocus, ...], tuple[int, ...], str]:
    """Verify the complete v1.0 seal and safely parse all locus payloads."""
    if type(container) is not bytes:
        raise GTNAdapterError("container must be immutable bytes")
    if type(max_container_bytes) is not int or max_container_bytes < 128:
        raise GTNAdapterError("max_container_bytes must be an integer >= 128")
    if type(max_loci) is not int or max_loci < 0:
        raise GTNAdapterError("max_loci must be a non-negative integer")
    size = len(container)
    if size > max_container_bytes:
        _fail("container exceeds configured size limit")
    if size < GTN_HEADER_SIZE + GTN_FOOTER_SIZE or size % GTN_ALIGNMENT:
        _fail("container size or 64-byte alignment is invalid")

    body = container[:-GTN_FOOTER_SIZE]
    footer = container[-GTN_FOOTER_SIZE:]
    stored_istar8 = struct.unpack_from("<8I", footer, 0)
    stored_sha256 = footer[32:64]
    calculated_sha256 = hashlib.sha256(body).digest()
    if calculated_sha256 != stored_sha256:
        _fail("pre-seal SHA-256 mismatch")
    calculated_istar8 = _compute_istar8_seal(body)
    if calculated_istar8 != stored_istar8:
        _fail("ARX eight-lane seal mismatch")

    (
        magic, version, flags, locus_count, header_bytes, toc_offset,
        data_offset, total_bytes, val5_guard, reserved,
    ) = GTN_HEADER.unpack_from(body, 0)
    if magic != GTN_MAGIC:
        _fail("magic mismatch")
    if version != GTN_VERSION:
        _fail("unsupported container version")
    if flags != 0 or reserved != 0:
        _fail("non-zero reserved header fields")
    if header_bytes != GTN_HEADER_SIZE or toc_offset != GTN_HEADER_SIZE:
        _fail("unsupported header or table-of-contents layout")
    if total_bytes != size:
        _fail("declared total size differs from actual size")
    if locus_count > max_loci:
        _fail("locus count exceeds configured limit")

    toc_end = toc_offset + locus_count * GTN_TOC_ENTRY_SIZE
    if toc_end > len(body):
        _fail("table of contents extends beyond the sealed body")
    if data_offset % GTN_ALIGNMENT or data_offset < _align64(toc_end):
        _fail("data section offset is misaligned or overlaps the table of contents")
    if data_offset > len(body):
        _fail("data section starts beyond the sealed body")
    if any(body[toc_end:data_offset]):
        _fail("non-zero padding between table of contents and data section")
    if _compute_val5_guard(body[GTN_HEADER_SIZE:]) != val5_guard:
        _fail("container 5-adic guard mismatch")

    entries: list[GTNLocus] = []
    occupied: list[tuple[int, int, str]] = []
    names: set[str] = set()
    for index in range(locus_count):
        offset = toc_offset + index * GTN_TOC_ENTRY_SIZE
        name_raw, codec_id, rows, cols, payload_offset, payload_length, payload_crc = (
            GTN_TOC_ENTRY.unpack_from(body, offset)
        )
        try:
            name = name_raw.split(b"\x00", 1)[0].decode("utf-8")
        except UnicodeDecodeError as exc:
            raise GTNAdapterError(f".gtn locus {index} has an invalid UTF-8 name") from exc
        if not name or name in names:
            _fail("locus names must be non-empty and unique")
        names.add(name)
        if codec_id not in GTN_CODECS:
            _fail(f"locus {name!r} uses unknown codec id {codec_id}")
        if payload_offset % GTN_ALIGNMENT:
            _fail(f"locus {name!r} payload offset is not 64-byte aligned")
        payload_end = payload_offset + payload_length
        padded_end = _align64(payload_end)
        if payload_offset < data_offset or payload_end > len(body) or padded_end > len(body):
            _fail(f"locus {name!r} payload range is outside the data section")
        payload = body[payload_offset:payload_end]
        calculated_crc = _compute_val5_guard(payload) & GTN_MASK32
        if calculated_crc != payload_crc:
            _fail(f"locus {name!r} payload CRC mismatch")
        if any(body[payload_end:padded_end]):
            _fail(f"locus {name!r} has non-zero payload alignment padding")
        occupied.append((payload_offset, padded_end, name))
        entries.append(GTNLocus(
            name=name,
            codec_id=codec_id,
            codec=GTN_CODECS[codec_id],
            rows=rows,
            cols=cols,
            payload_offset=payload_offset,
            payload=payload,
            payload_digest=hashlib.sha256(payload).hexdigest(),
            payload_val5_crc=payload_crc,
        ))

    occupied.sort()
    previous_end = data_offset
    for start, end, name in occupied:
        if start < previous_end:
            _fail(f"locus {name!r} overlaps another locus payload")
        if any(body[previous_end:start]):
            _fail("non-zero gap between locus payloads")
        previous_end = end
    if any(body[previous_end:]):
        _fail("non-zero trailing bytes after final locus payload")

    header = GTNHeader(
        version=version,
        flags=flags,
        locus_count=locus_count,
        header_bytes=header_bytes,
        toc_offset=toc_offset,
        data_offset=data_offset,
        total_bytes=total_bytes,
        val5_guard=val5_guard,
        reserved=reserved,
    )
    return header, tuple(entries), tuple(stored_istar8), stored_sha256.hex()


def import_gtn_container(
    container: bytes,
    *,
    source_revision: str,
    source_repository: str = "Kier73/VLD-Genomic-Algebra",
    source_path: str = "src/vld_genomic_algebra/gtn_container.py",
    source_locator: str = "inline:gtn-container",
    max_container_bytes: int = GTN_MAX_CONTAINER_BYTES,
) -> GTNImport:
    """Import a verified .gtn container as a hypothesis and integrity receipt."""
    for value, label in (
        (source_revision, "source_revision"),
        (source_repository, "source_repository"),
        (source_path, "source_path"),
        (source_locator, "source_locator"),
    ):
        if type(value) is not str or not value.strip():
            raise GTNAdapterError(f"{label} must be non-empty text")

    header, loci, istar8, pre_seal_digest = parse_gtn_container(
        container, max_container_bytes=max_container_bytes
    )
    container_digest = hashlib.sha256(container).hexdigest()
    target_id = f"gtn-container:{container_digest}"
    locus_records = [
        {
            "name": item.name,
            "codec_id": item.codec_id,
            "codec": item.codec,
            "rows": item.rows,
            "cols": item.cols,
            "payload_offset": item.payload_offset,
            "payload_bytes": len(item.payload),
            "payload_sha256": item.payload_digest,
            "payload_val5_crc": item.payload_val5_crc,
        }
        for item in loci
    ]
    model = ModelEnvelope(
        model_id="vld-genomic-algebra.gtn-container",
        version=str(header.version),
        target_id=target_id,
        model_class="sealed-genomic-tensor-container",
        domain={
            "format": "GTN1",
            "alignment_bytes": GTN_ALIGNMENT,
            "locus_count": header.locus_count,
            "codecs": sorted({item.codec for item in loci}),
            "loci": locus_records,
        },
        semantics={
            "integrity_status": "MASTER_SEAL_VERIFIED",
            "container_sha256": container_digest,
            "pre_seal_sha256": pre_seal_digest,
            "val5_guard": header.val5_guard,
            "istar8_seal": [f"{word:08x}" for word in istar8],
            "tensor_decoding_performed": False,
            "ribosome_execution_performed": False,
            "publisher_authentication_performed": False,
            "ground_truth_established": False,
        },
        assumptions=(
            "the VLD Genomic-Algebra .gtn v1.0 wire layout is the governing format",
            "the ARX, 5-adic, and SHA-256 fields are integrity checks, not publisher authentication",
            "payload bytes are opaque until a codec-specific decoder is independently validated",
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
        observer_id="intelligent-emulation.gtn-verifier",
        observer_version="1.0.0",
        source_digest=container_digest,
        source_locator={
            "kind": "gtn-container",
            "locator": source_locator,
            "total_bytes": len(container),
            "locus_count": header.locus_count,
            "format_version": header.version,
        },
        value={
            "integrity_status": "MASTER_SEAL_VERIFIED",
            "pre_seal_sha256": pre_seal_digest,
            "val5_guard": header.val5_guard,
            "loci": locus_records,
        },
        units="bytes-and-tensor-loci",
        uncertainty={
            "container_integrity_verified": True,
            "payload_semantics_verified": False,
            "tensor_decoding_performed": False,
            "ribosome_execution_performed": False,
            "publisher_authenticated": False,
            "ground_truth_established": False,
        },
    )
    verification = VerificationRecord(
        subject_digest=container_digest,
        verifier_id="intelligent-emulation.gtn-verifier",
        verifier_version="1.0.0",
        method="independent-gtn-v1-byte-integrity-verification",
        outcome=VerificationOutcome.SUPPORTED,
        scope={
            "format": "GTN1",
            "checks": [
                "container alignment and declared length",
                "pre-seal SHA-256",
                "eight-lane ARX integrity seal",
                "5-adic container guard",
                "table-of-contents and payload bounds",
                "per-locus 5-adic payload guard",
                "non-overlapping aligned payload ranges and zero padding",
            ],
            "excludes": [
                "publisher authentication",
                "codec numerical correctness",
                "model inference correctness",
                "physical execution",
                "mathematical Ground truth",
            ],
        },
        evidence_digests=(container_digest,),
        assumptions=(
            "verification applies only to this exact container byte sequence",
            "the source's custom ARX and 5-adic checks are treated as integrity mechanisms, not cryptographic authentication",
        ),
    )
    return GTNImport(
        header=header,
        loci=loci,
        container_digest=container_digest,
        pre_seal_digest=pre_seal_digest,
        istar8_seal=istar8,
        model=model,
        observation=observation,
        verification=verification,
    )


__all__ = [
    "GTNAdapterError",
    "GTNHeader",
    "GTNLocus",
    "GTNImport",
    "parse_gtn_container",
    "import_gtn_container",
]
