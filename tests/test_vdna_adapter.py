from __future__ import annotations

import hashlib

import pytest

from intelligent_emulation.vdna_adapter import (
    VDNA_HEADER,
    VDNA_HEADER_SIZE,
    VDNA_MAGIC,
    VDNA_SPEC_VERSION,
    VDNAStrandAdapterError,
    decode_vdnat,
    encode_vdnat,
    import_vdna_strand,
    import_vdna_text,
    parse_vdna_strand,
)


def make_strand(
    payload=b"\x03\x18\x04\x00\x00\x00\x40\x0c",
    *,
    version=VDNA_SPEC_VERSION,
    profile=1,
    ecc=0,
    directory_offset=0,
    trailer=b"",
):
    header = VDNA_HEADER.pack(
        VDNA_MAGIC,
        version,
        profile,
        ecc,
        len(payload),
        directory_offset,
        hashlib.sha256(payload).digest(),
        0x0123456789ABCDEF,
        0xFEDCBA9876543210,
    )
    return header + payload + trailer


def test_vdnat_example_decodes_base_codons_and_hex_operands() -> None:
    text = """
    AAAT            ; 0x03: ORF_START
    ACGA 04000000   ; IMM_32 and its immediate payload
    CAAA            ; 0x40: I32_ADD
    AATA            ; 0x0C: ORF_STOP
    """
    assert decode_vdnat(text, allow_hex_operands=True) == bytes([0x03, 0x18, 0x04, 0, 0, 0, 0x40, 0x0C])


def test_vdnat_codec_round_trips_all_byte_values() -> None:
    data = bytes(range(256))
    assert decode_vdnat(encode_vdnat(data)) == data


def test_vdnat_codec_rejects_invalid_alphabet_and_partial_codon() -> None:
    with pytest.raises(VDNAStrandAdapterError, match="invalid .vdnat token"):
        decode_vdnat("AAAX")
    with pytest.raises(VDNAStrandAdapterError, match="invalid .vdnat token"):
        decode_vdnat("AAA")


def test_vdna_binary_envelope_parses_header_and_payload_digest() -> None:
    raw = make_strand()
    header, payload, trailer = parse_vdna_strand(raw)
    assert header.spec_version == 1
    assert header.exec_profile == 1
    assert header.sequential_profile is True
    assert header.reversible_profile is False
    assert header.dataflow_profile is False
    assert header.mutation_tolerant is False
    assert header.codon_count == len(payload) == 8
    assert header.payload_digest == hashlib.sha256(payload).hexdigest()
    assert header.affine_syndrome == 0x0123456789ABCDEF
    assert header.wal64_lineage == 0xFEDCBA9876543210
    assert trailer == b""


def test_vdna_import_creates_hypothesis_and_source_linked_observation() -> None:
    raw = make_strand(trailer=b"\x01\x00\x02\x00\x00")
    result = import_vdna_strand(
        raw,
        source_revision="strand-revision-7",
        spec_revision="vdna-spec-commit",
        source_locator="fixtures/sample.vdna",
    )
    assert result.model.status == "hypothesis"
    assert result.model.model_class == "vdna-codon-strand"
    assert result.model.ground_digest == ""
    assert result.model.semantics["payload_digest"] == result.header.payload_digest
    assert result.model.origin["payload_digest"] == result.header.payload_digest
    assert result.observation.source_digest == hashlib.sha256(raw).hexdigest()
    assert result.observation.source_revision == "strand-revision-7"
    assert result.trailer == b"\x01\x00\x02\x00\x00"
    assert result.observation.uncertainty["instructions_executed"] is False
    assert result.observation.uncertainty["trailer_interpreted"] is False


def test_vdna_text_import_round_trips_into_binary_envelope() -> None:
    raw = make_strand()
    text = encode_vdnat(raw)
    result = import_vdna_text(
        text,
        source_revision="text-source-1",
        spec_revision="vdna-spec-commit",
    )
    assert result.payload == raw[VDNA_HEADER_SIZE:]
    assert result.header.payload_digest == hashlib.sha256(result.payload).hexdigest()


def test_vdna_import_rejects_payload_digest_mismatch() -> None:
    raw = bytearray(make_strand())
    raw[-1] ^= 0x01
    with pytest.raises(VDNAStrandAdapterError, match="payload SHA-256"):
        parse_vdna_strand(bytes(raw))


def test_vdna_import_rejects_truncated_payload() -> None:
    raw = make_strand()
    with pytest.raises(VDNAStrandAdapterError, match="payload is truncated"):
        parse_vdna_strand(raw[:-1])


def test_vdna_import_rejects_wrong_magic_and_unknown_version() -> None:
    raw = bytearray(make_strand())
    raw[0] ^= 0x01
    with pytest.raises(VDNAStrandAdapterError, match="magic"):
        parse_vdna_strand(bytes(raw))
    with pytest.raises(VDNAStrandAdapterError, match="spec version"):
        parse_vdna_strand(make_strand(version=2))


def test_vdna_import_rejects_reserved_profile_and_unknown_ecc_mode() -> None:
    with pytest.raises(VDNAStrandAdapterError, match="reserved bits"):
        parse_vdna_strand(make_strand(profile=0x10))
    with pytest.raises(VDNAStrandAdapterError, match="ECC mode"):
        parse_vdna_strand(make_strand(ecc=4))


def test_vdna_import_rejects_directory_offset_outside_payload() -> None:
    with pytest.raises(VDNAStrandAdapterError, match="directory offset"):
        parse_vdna_strand(make_strand(directory_offset=9))


def test_vdna_import_preserves_known_ecc_mode_without_claiming_correction() -> None:
    result = import_vdna_strand(
        make_strand(ecc=1),
        source_revision="strand-revision-7",
        spec_revision="vdna-spec-commit",
    )
    assert result.header.ecc_mode == 1
    assert result.observation.uncertainty["ecc_corrected"] is False


def test_vdnat_canonical_mode_rejects_hex_operand_tokens() -> None:
    with pytest.raises(VDNAStrandAdapterError, match="invalid .vdnat token"):
        decode_vdnat("AAAT 04000000 AATA")


def test_upstream_g01_text_fixture_is_rejected_when_payload_digest_drifts() -> None:
    # Public G01 text fixture currently contains one extra zero-valued codon
    # relative to its paired binary strand's 29-byte payload declaration.
    g01_text = """
    CTCG CACA CATG CAAC AAAC AAAA AAAC AAAA ACTC AAAA AAAA AAAA AAAA AAAA AAAA AAAA
    TTGG GTTT CCAT CCTA AGAA AGAG GTCA GGGT CCTC AGAA AAAA GGTT TTTC GTAT ATAT AGTG
    ACGA CTCT GCGG CAAT ATAA CGAA GCAC GCAT CATC ATGT ATTA TCAC ACGA TCAT AACA TGCG
    AGCA CTCC CTGA ACAG ACAT GACG AGGG TGGC AAAA AAAA AAAA AAAA AAAA AAAA AAAA AAAA
    AAAT AAAC ACAA AAAA AAAA AAAC AAAA AAAC AAAA TGGA AAAT AAAA AAAA ACGA AGGG AAAA
    AAAA AAAA AGCC AAAT ACGA CGCA AAAA AAAA AAAA AAAA AGCA AAAT CAAA AATA
    """
    with pytest.raises(VDNAStrandAdapterError, match="payload SHA-256"):
        import_vdna_text(
            g01_text,
            source_revision="golden-fixture-rev",
            spec_revision="vdna-spec-commit",
        )
