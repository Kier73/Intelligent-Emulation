from __future__ import annotations

import hashlib
import struct

import pytest

from intelligent_emulation.gtn_adapter import (
    GTN_ALIGNMENT,
    GTN_FOOTER_SIZE,
    GTN_HEADER,
    GTN_HEADER_SIZE,
    GTN_MAGIC,
    GTN_TOC_ENTRY,
    GTNAdapterError,
    import_gtn_container,
    parse_gtn_container,
)


MASK32 = 0xFFFFFFFF
VAL5_MODULUS = 1220703125


def align64(value: int) -> int:
    return (value + 63) & ~63


def val5(data: bytes) -> int:
    acc = 1
    for byte in data:
        acc = (acc * 257 + byte + 1) % VAL5_MODULUS
    return acc


def istar8(data: bytes) -> tuple[int, ...]:
    state = [
        0x6A09E667, 0xBB67AE85, 0x3C6EF372, 0xA54FF53A,
        0x510E527F, 0x9B05688C, 0x1F83D9AB, 0x5BE0CD19,
    ]
    padded = data + b"\x80" + b"\x00" * ((32 - ((len(data) + 1) % 32)) % 32)
    for offset in range(0, len(padded), 32):
        words = struct.unpack_from("<8I", padded, offset)
        for i, word in enumerate(words):
            state[i] = (state[i] ^ word) & MASK32
        for r in range(8):
            for i in range(8):
                b = state[(i + 1) & 7] ^ 0x9E3779B9
                c = state[(i + 3) & 7]
                rb = ((b << (((r + i) % 27) + 1)) & MASK32) | (b >> (32 - (((r + i) % 27) + 1)))
                rc_shift = ((2 * r + i) % 23) + 3
                rc = ((c << rc_shift) & MASK32) | (c >> (32 - rc_shift))
                state[i] = (((state[i] + rb) & MASK32) ^ rc) & MASK32
    return tuple(state)


def reseal(body: bytes) -> bytes:
    mutable = bytearray(body)
    # Header val5_guard occupies bytes 48..55 as an unsigned little-endian u64.
    struct.pack_into("<Q", mutable, 48, val5(bytes(mutable[64:])))
    body = bytes(mutable)
    footer = struct.pack("<8I", *istar8(body)) + hashlib.sha256(body).digest()
    return body + footer


def build_gtn(loci: list[dict]) -> bytes:
    toc_offset = GTN_HEADER_SIZE
    data_offset = align64(toc_offset + len(loci) * 64)
    current = data_offset
    toc_entries = []
    payload_blocks = []
    for locus in loci:
        payload = locus["payload"]
        name = locus["name"].encode("utf-8")[:31]
        name = name + b"\x00" * (32 - len(name))
        toc_entries.append(GTN_TOC_ENTRY.pack(
            name,
            locus.get("codec_id", 5),
            locus.get("rows", 1),
            locus.get("cols", len(payload) // 4),
            current,
            len(payload),
            val5(payload) & MASK32,
        ))
        padded = payload + b"\x00" * (align64(len(payload)) - len(payload))
        payload_blocks.append(padded)
        current += len(padded)
    toc_and_data = (
        b"".join(toc_entries)
        + b"\x00" * (data_offset - toc_offset - len(toc_entries) * 64)
        + b"".join(payload_blocks)
    )
    header = GTN_HEADER.pack(
        GTN_MAGIC, 1, 0, len(loci), 64, 64, data_offset,
        current + GTN_FOOTER_SIZE, val5(toc_and_data), 0,
    )
    return reseal(header + toc_and_data)


def test_gtn_parser_verifies_and_extracts_multiple_loci() -> None:
    raw = build_gtn([
        {"name": "embedding", "codec_id": 6, "rows": 2, "cols": 4, "payload": bytes(range(32))},
        {"name": "norm", "codec_id": 5, "rows": 1, "cols": 3, "payload": b"\x01\x00\x00\x00" * 3},
    ])
    header, loci, seal, preseal_digest = parse_gtn_container(raw)
    assert header.version == 1
    assert header.locus_count == 2
    assert header.total_bytes == len(raw)
    assert tuple(item.name for item in loci) == ("embedding", "norm")
    assert loci[0].codec == "FWHT_Q8G32"
    assert loci[1].payload == b"\x01\x00\x00\x00" * 3
    assert len(seal) == 8
    assert preseal_digest == hashlib.sha256(raw[:-GTN_FOOTER_SIZE]).hexdigest()
    assert len(raw) % GTN_ALIGNMENT == 0


def test_gtn_import_emits_hypothesis_observation_and_scoped_integrity_record() -> None:
    raw = build_gtn([{"name": "weights", "payload": b"\x00\x01\x02\x03" * 8}])
    result = import_gtn_container(
        raw,
        source_revision="vld-commit-123",
        source_locator="samples/model.gtn",
    )
    assert result.model.status == "hypothesis"
    assert result.model.ground_digest == ""
    assert result.model.semantics["integrity_status"] == "MASTER_SEAL_VERIFIED"
    assert result.model.semantics["ground_truth_established"] is False
    assert result.observation.source_digest == hashlib.sha256(raw).hexdigest()
    assert result.observation.uncertainty["publisher_authenticated"] is False
    assert result.verification.outcome.value == "supported"
    assert "mathematical Ground truth" in result.verification.scope["excludes"]


def test_gtn_rejects_single_bit_tampering() -> None:
    raw = bytearray(build_gtn([{"name": "weights", "payload": b"abc"}]))
    raw[GTN_HEADER_SIZE + 64] ^= 0x01
    with pytest.raises(GTNAdapterError, match="SHA-256"):
        parse_gtn_container(bytes(raw))


def test_gtn_rejects_bad_magic_even_with_recomputed_integrity_seals() -> None:
    raw = build_gtn([{"name": "weights", "payload": b"abc"}])
    body = bytearray(raw[:-GTN_FOOTER_SIZE])
    body[0] ^= 0x01
    with pytest.raises(GTNAdapterError, match="magic"):
        parse_gtn_container(reseal(bytes(body)))


def test_gtn_rejects_unknown_codec_even_with_valid_outer_seals() -> None:
    raw = build_gtn([{"name": "weights", "payload": b"abc"}])
    body = bytearray(raw[:-GTN_FOOTER_SIZE])
    struct.pack_into("<I", body, 64 + 32, 99)
    with pytest.raises(GTNAdapterError, match="unknown codec"):
        parse_gtn_container(reseal(bytes(body)))


def test_gtn_rejects_overlapping_payload_ranges_even_with_valid_seals() -> None:
    raw = build_gtn([
        {"name": "first", "payload": b"same"},
        {"name": "second", "payload": b"same"},
    ])
    body = bytearray(raw[:-GTN_FOOTER_SIZE])
    first_offset = struct.unpack_from("<Q", body, 64 + 44)[0]
    struct.pack_into("<Q", body, 128 + 44, first_offset)
    with pytest.raises(GTNAdapterError, match="overlaps"):
        parse_gtn_container(reseal(bytes(body)))


def test_gtn_rejects_nonzero_payload_padding_even_with_valid_seals() -> None:
    raw = build_gtn([{"name": "weights", "payload": b"abc"}])
    body = bytearray(raw[:-GTN_FOOTER_SIZE])
    payload_offset = struct.unpack_from("<Q", body, 64 + 44)[0]
    body[payload_offset + 3] = 0x7F
    with pytest.raises(GTNAdapterError, match="padding"):
        parse_gtn_container(reseal(bytes(body)))


def test_gtn_enforces_container_size_and_locus_count_limits() -> None:
    raw = build_gtn([{"name": "weights", "payload": b"abc"}])
    with pytest.raises(GTNAdapterError, match="size limit"):
        parse_gtn_container(raw, max_container_bytes=128)
    with pytest.raises(GTNAdapterError, match="locus count"):
        parse_gtn_container(raw, max_loci=0)


def test_gtn_accepts_empty_container() -> None:
    raw = build_gtn([])
    header, loci, _, _ = parse_gtn_container(raw)
    assert header.locus_count == 0
    assert loci == ()
    assert len(raw) == 128


def test_gtn1_parser_explicitly_rejects_gtn2vld_variant() -> None:
    raw = build_gtn([])
    body = bytearray(raw[:-GTN_FOOTER_SIZE])
    body[:8] = b"GTN2VLD\\x00"
    with pytest.raises(GTNAdapterError, match="magic mismatch"):
        parse_gtn_container(reseal(bytes(body)))
