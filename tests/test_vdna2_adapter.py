from __future__ import annotations

import hashlib
import struct

import pytest

from intelligent_emulation.vdna2_adapter import (
    VDNA2_HEADER,
    VDNA2_HEADER_SIZE,
    VDNA2_MAGIC,
    VDNA2AdapterError,
    decode_vdna2_acgt,
    encode_vdna2_acgt,
    import_vdna2_acgt,
    parse_vdna2_bytecode,
    verify_vdna2_native_result,
)


MASK32 = 0xFFFFFFFF
VAL5_MODULUS = 1220703125


def val5(data: bytes) -> int:
    acc = 1
    for byte in data:
        acc = (acc * 257 + byte + 1) % VAL5_MODULUS
    return acc


def rotl32(value: int, rotation: int) -> int:
    return ((value << rotation) & MASK32) | ((value & MASK32) >> (32 - rotation))


def istar8(data: bytes) -> tuple[int, ...]:
    state = [
        0x6A09E667, 0xBB67AE85, 0x3C6EF372, 0xA54FF53A,
        0x510E527F, 0x9B05688C, 0x1F83D9AB, 0x5BE0CD19,
    ]
    padded = data + b"\x80" + b"\x00" * ((32 - ((len(data) + 1) % 32)) % 32)
    for offset in range(0, len(padded), 32):
        words = struct.unpack_from("<8I", padded, offset)
        for index, word in enumerate(words):
            state[index] = (state[index] ^ word) & MASK32
        for r in range(8):
            for i in range(8):
                a = state[i]
                rb = rotl32(state[(i + 1) & 7] ^ 0x9E3779B9, ((r + i) % 27) + 1)
                rc = rotl32(state[(i + 3) & 7], ((2 * r + i) % 23) + 3)
                state[i] = (((a + rb) & MASK32) ^ rc) & MASK32
    return tuple(state)


def payload_fixture(*, codec_id=2, cols=32, rho=520, params=32, h1=0):
    payload = bytearray(struct.pack("<IIII", 1, 1, 1, 1))
    payload.extend(struct.pack("<IIIIII", codec_id, 1, cols, 1, rho, params))
    payload.extend(struct.pack("<III", 2, 4, h1))
    payload.extend(struct.pack("<III", 5, 2, 49152))
    payload.extend(struct.pack("<II", 1, 3))
    return bytes(payload)


def bytecode_fixture(*, payload=None, rho=520, max_rho=98304, name=b"test-strand"):
    payload = payload if payload is not None else payload_fixture()
    seal = istar8(payload)
    header = VDNA2_HEADER.pack(
        VDNA2_MAGIC,
        2,
        rho,
        max_rho,
        len(payload),
        val5(payload),
        seal[0] | (seal[1] << 32),
        seal[2] | (seal[3] << 32),
        name.ljust(16, b"\x00"),
    )
    return header + payload


def test_acgt_codec_round_trips_every_byte_value() -> None:
    raw = bytes(range(256))
    assert decode_vdna2_acgt(encode_vdna2_acgt(raw)) == raw


def test_acgt_decoder_rejects_invalid_length_and_alphabet() -> None:
    with pytest.raises(VDNA2AdapterError, match="divisible by four"):
        decode_vdna2_acgt("AAA")
    with pytest.raises(VDNA2AdapterError, match="non-canonical"):
        decode_vdna2_acgt("AAAX")


def test_vdna2_parser_checks_header_static_records_and_reference_vm() -> None:
    raw = bytecode_fixture()
    result = parse_vdna2_bytecode(
        raw,
        source_revision="vld-v1.1-commit",
        source_locator="fixtures/test.vdnat",
    )
    assert result.header.strand_name == "test-strand"
    assert result.header.accumulated_rho_q16 == 520
    assert result.header.max_rho_q16 == 98304
    assert result.loci[0].codec == "FWHT_Q4G32"
    assert result.adapters[0].sheaf_h1_ppm == 0
    assert result.koopman_skips[0].ratio == 5
    assert result.pipeline_ops[0].atp == 3
    assert result.vm_result["status"] == "OK"
    assert result.vm_result["rho"] == 520
    assert len(result.vm_result["execution_sha256"]) == 64
    assert result.verification.outcome.value == "supported"


def test_vdna2_acgt_import_preserves_bytecode_and_source_provenance() -> None:
    raw = bytecode_fixture()
    result = import_vdna2_acgt(
        encode_vdna2_acgt(raw),
        source_revision="vld-v1.1-commit",
        source_locator="fixtures/test.vdnat",
    )
    assert result.source_digest == hashlib.sha256(raw).hexdigest()
    assert result.observation.source_digest == result.source_digest
    assert result.model.status == "hypothesis"
    assert result.model.semantics["native_c11_execution_performed"] is False
    assert result.model.semantics["atp_budget_compliance_reverified"] is False


def test_vdna2_native_result_verifier_supports_exact_and_refutes_changed_output() -> None:
    imported = parse_vdna2_bytecode(
        bytecode_fixture(),
        source_revision="vld-v1.1-commit",
    )
    exact = verify_vdna2_native_result(imported, imported.vm_result)
    assert exact.outcome.value == "supported"
    altered = dict(imported.vm_result)
    altered["acc_u32"] ^= 1
    refuted = verify_vdna2_native_result(imported, altered)
    assert refuted.outcome.value == "refuted"


def test_vdna2_rejects_payload_guard_and_seal_tampering() -> None:
    raw = bytearray(bytecode_fixture())
    raw[-1] ^= 1
    with pytest.raises(VDNA2AdapterError, match="5-adic guard"):
        parse_vdna2_bytecode(
            bytes(raw),
            source_revision="vld-v1.1-commit",
        )


def test_vdna2_rejects_wrong_magic_version_and_trailing_bytes() -> None:
    raw = bytearray(bytecode_fixture())
    raw[0] ^= 1
    with pytest.raises(VDNA2AdapterError, match="magic"):
        parse_vdna2_bytecode(bytes(raw), source_revision="vld-v1.1-commit")
    raw = bytearray(bytecode_fixture())
    struct.pack_into("<I", raw, 8, 3)
    with pytest.raises(VDNA2AdapterError, match="version"):
        parse_vdna2_bytecode(bytes(raw), source_revision="vld-v1.1-commit")
    with pytest.raises(VDNA2AdapterError, match="payload length"):
        parse_vdna2_bytecode(
            bytecode_fixture() + b"extra",
            source_revision="vld-v1.1-commit",
        )


def test_vdna2_rejects_record_count_length_mismatch() -> None:
    payload = bytearray(payload_fixture())
    struct.pack_into("<I", payload, 0, 2)
    with pytest.raises(VDNA2AdapterError, match="record counts"):
        parse_vdna2_bytecode(
            bytecode_fixture(payload=bytes(payload)),
            source_revision="vld-v1.1-commit",
        )


def test_vdna2_rejects_invalid_codec_shape_and_parameter_count() -> None:
    with pytest.raises(VDNA2AdapterError, match="unknown codec"):
        parse_vdna2_bytecode(
            bytecode_fixture(payload=payload_fixture(codec_id=99)),
            source_revision="vld-v1.1-commit",
        )
    with pytest.raises(VDNA2AdapterError, match="multiple of 32"):
        parse_vdna2_bytecode(
            bytecode_fixture(payload=payload_fixture(cols=31, params=31, rho=520)),
            source_revision="vld-v1.1-commit",
        )
    with pytest.raises(VDNA2AdapterError, match="parameter count"):
        parse_vdna2_bytecode(
            bytecode_fixture(payload=payload_fixture(params=31)),
            source_revision="vld-v1.1-commit",
        )


def test_vdna2_rejects_rho_mismatch_and_budget_overrun() -> None:
    with pytest.raises(VDNA2AdapterError, match="rho differs"):
        parse_vdna2_bytecode(
            bytecode_fixture(rho=519),
            source_revision="vld-v1.1-commit",
        )
    with pytest.raises(VDNA2AdapterError, match="exceeds declared maximum"):
        parse_vdna2_bytecode(
            bytecode_fixture(rho=520, max_rho=500),
            source_revision="vld-v1.1-commit",
        )


def test_vdna2_rejects_nonzero_sheaf_obstruction_and_nonsequential_pipeline() -> None:
    with pytest.raises(VDNA2AdapterError, match="Sheaf H1"):
        parse_vdna2_bytecode(
            bytecode_fixture(payload=payload_fixture(h1=1)),
            source_revision="vld-v1.1-commit",
        )
    payload = bytearray(payload_fixture())
    struct.pack_into("<I", payload, 64, 2)
    with pytest.raises(VDNA2AdapterError, match="indices are not sequential"):
        parse_vdna2_bytecode(
            bytecode_fixture(payload=bytes(payload)),
            source_revision="vld-v1.1-commit",
        )


def test_vdna2_rejects_c11_signed_state_overflow() -> None:
    # 4096 copies of one adapter with a huge domain count exceed signed int32 state.
    payload = bytearray(struct.pack("<IIII", 0, 1, 0, 0))
    payload.extend(struct.pack("<III", 0xFFFFFFFF, 0xFFFFFFFF, 0))
    with pytest.raises(VDNA2AdapterError, match="signed 32-bit range"):
        parse_vdna2_bytecode(
            bytecode_fixture(payload=bytes(payload), rho=0),
            source_revision="vld-v1.1-commit",
        )


def test_upstream_vld_eg2_v11_unified_golden_bytecode() -> None:
    import base64

    # Exact public fixture: VLD-Genomic-Algebra/vdna/eg2_v11_unified.vdnat
    encoded = (
        "VkROQTIAAAACAAAAiL4AAACAAQCYAQAAO9XhAgAAAADmysz9zTmCswQGvMwe"
        "MWXFZWcyX3YxMV91bmlmaWVkAA0AAAABAAAAAQAAAAcAAAACAAAAAAAEAAAC"
        "AAABAAAACAIAAAAAAAgBAAAAAQAAAAACAAABAAAAAAAAAAACAAAGAAAAAAMA"
        "AAACAAABAAAAMAAAAAAABgAGAAAAABgAAAAEAAABAAAAMAAAAAAAYAAGAAAA"
        "AAQAAAADAAAQAAAAAAMAAAAAwAAGAAAAAAIAAAADAABQAAAAAA8AAAAA4AEG"
        "AAAAAAQAAAADAAAYAAAAgAQAAAAAIAECAAAAAAQAAAADAAAwAAAAgGEAAAAA"
        "QAIFAAAAAQAAAAADAABAAAAAAAYAAADAAAAGAAAAAAMAAAADAAAQAAAAAAMA"
        "AAAAkAACAAAAAAYAAAADAAAQAAAAgCAAAAAAIAEGAAAAAAMAAAADAAAMAAAA"
        "QAIAAAAAbAACAAAAAAYAAAADAAAMAAAAYBgAAAAA2AAIAAAAEAAAAAAAAAAF"
        "AAAABAAAAADAAAABAAAAAQAAAAIAAAADAAAAAwAAAAIAAAAEAAAAAQAAAAUA"
        "AAACAAAABgAAAAIAAAAHAAAAAQAAAA=="
    )
    raw = base64.b64decode(encoded)
    result = parse_vdna2_bytecode(
        raw,
        source_revision="c76e9bbd90ed0f434d2a0d73357c53bda374ad0b",
        source_locator="vdna/eg2_v11_unified.vdnat",
    )
    assert result.header.strand_name == "eg2_v11_unified"
    assert len(result.loci) == 13
    assert len(result.adapters) == 1
    assert len(result.koopman_skips) == 1
    assert len(result.pipeline_ops) == 7
    assert result.vm_result["acc_u32"] == 477260911
    assert result.vm_result["h0"] == -15842
    assert result.vm_result["rho"] == 48776
    assert result.vm_result["atp_consumed"] == 12
    assert result.vm_result["execution_sha256"] == (
        "26dac908e4b7e610a3c4be344052e35c25d8a379b390f82244584a3589f0582f"
    )


def test_vdna2_native_result_verifier_rejects_malformed_result_records() -> None:
    imported = parse_vdna2_bytecode(
        bytecode_fixture(),
        source_revision="vld-v1.1-commit",
    )
    malformed = dict(imported.vm_result)
    malformed["final_state_q16"] = [0, 1]
    with pytest.raises(VDNA2AdapterError, match="eight signed 32-bit"):
        verify_vdna2_native_result(imported, malformed)
    malformed = dict(imported.vm_result)
    malformed["execution_sha256"] = "z" * 64
    with pytest.raises(VDNA2AdapterError, match="lowercase SHA-256"):
        verify_vdna2_native_result(imported, malformed)
