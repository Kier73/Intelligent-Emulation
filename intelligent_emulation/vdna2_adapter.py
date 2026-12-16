"""Independent decoder and bounded reference VM for VLD vDNA-Lang v2 bytecode.

This adapter verifies the compact VDNA2 envelope and executes its declarative
integer records. It is a separate format from vDNA-Lang v0.1 strands.
"""
from __future__ import annotations

import hashlib
import struct
from dataclasses import dataclass
from typing import Any, Mapping

from .kernel import canonical_bytes
from .interchange import (
    InterchangeError,
    ModelEnvelope,
    ObservationEnvelope,
    VerificationOutcome,
    VerificationRecord,
)


VDNA2_MAGIC = b"VDNA2\x00\x00\x00"
VDNA2_VERSION = 2
VDNA2_HEADER_SIZE = 64
VDNA2_HEADER = struct.Struct("<8sIIIIQQQ16s")
VDNA2_MASK32 = 0xFFFFFFFF
VDNA2_VAL5_MODULUS = 1220703125
VDNA2_MAX_PAYLOAD_BYTES = 16 * 1024 * 1024
VDNA2_MAX_RECORDS = 4096
VDNA2_CODECS = {
    1: ("ABSORBED_DPLUS", 0),
    2: ("FWHT_Q4G32", 520),
    3: ("FWHT_TERNARY5", 2400),
    4: ("DUAL_CONSENSUS_Q4", 320),
    5: ("EXACT_Q16", 24),
    6: ("FWHT_Q8G32", 48),
    7: ("CONTRAVARIANT_REF", 0),
}
VDNA2_FWHT_CODECS = {2, 3, 4, 6}
VDNA2_BASES = "ACGT"
VDNA2_BASE_VALUES = {base: index for index, base in enumerate(VDNA2_BASES)}


class VDNA2AdapterError(InterchangeError):
    """A VDNA2 bytecode stream is malformed, unsupported, or unsafe to evaluate."""


@dataclass(frozen=True, slots=True)
class VDNA2Header:
    version: int
    accumulated_rho_q16: int
    max_rho_q16: int
    payload_bytes: int
    val5_guard: int
    istar8_words: tuple[int, int, int, int]
    strand_name: str


@dataclass(frozen=True, slots=True)
class VDNA2Locus:
    index: int
    codec_id: int
    codec: str
    rows: int
    cols: int
    repeat: int
    rho_contrib_q16: int
    params: int


@dataclass(frozen=True, slots=True)
class VDNA2Adapter:
    domains: int
    rank: int
    sheaf_h1_ppm: int


@dataclass(frozen=True, slots=True)
class VDNA2KoopmanSkip:
    ratio: int
    blocks: int
    zonotope_guard_q16: int


@dataclass(frozen=True, slots=True)
class VDNA2PipelineOp:
    index: int
    atp: int


@dataclass(frozen=True, slots=True)
class VDNA2Import:
    header: VDNA2Header
    loci: tuple[VDNA2Locus, ...]
    adapters: tuple[VDNA2Adapter, ...]
    koopman_skips: tuple[VDNA2KoopmanSkip, ...]
    pipeline_ops: tuple[VDNA2PipelineOp, ...]
    payload: bytes
    source_digest: str
    model: ModelEnvelope
    observation: ObservationEnvelope
    vm_result: Mapping[str, Any]
    verification: VerificationRecord


def _val5_guard(data: bytes) -> int:
    accumulator = 1
    for byte in data:
        accumulator = (accumulator * 257 + byte + 1) % VDNA2_VAL5_MODULUS
    return accumulator


def _rotl32(value: int, rotation: int) -> int:
    return ((value << rotation) & VDNA2_MASK32) | ((value & VDNA2_MASK32) >> (32 - rotation))


def _istar8_words(data: bytes) -> tuple[int, ...]:
    state = [
        0x6A09E667, 0xBB67AE85, 0x3C6EF372, 0xA54FF53A,
        0x510E527F, 0x9B05688C, 0x1F83D9AB, 0x5BE0CD19,
    ]
    padded = data + b"\x80" + b"\x00" * ((32 - ((len(data) + 1) % 32)) % 32)
    for offset in range(0, len(padded), 32):
        words = struct.unpack_from("<8I", padded, offset)
        for index, word in enumerate(words):
            state[index] = (state[index] ^ word) & VDNA2_MASK32
        for round_index in range(8):
            for index in range(8):
                a = state[index]
                b = state[(index + 1) & 7]
                c = state[(index + 3) & 7]
                rb = _rotl32(b ^ 0x9E3779B9, ((round_index + index) % 27) + 1)
                rc = _rotl32(c, ((2 * round_index + index) % 23) + 3)
                state[index] = (((a + rb) & VDNA2_MASK32) ^ rc) & VDNA2_MASK32
    return tuple(state)


def decode_vdna2_acgt(text: str, *, max_bytes: int = VDNA2_HEADER_SIZE + VDNA2_MAX_PAYLOAD_BYTES) -> bytes:
    """Decode canonical A/C/G/T 2-bit symbols into exact bytes."""
    if type(text) is not str:
        raise VDNA2AdapterError("ACGT input must be text")
    if type(max_bytes) is not int or max_bytes < 0:
        raise VDNA2AdapterError("max_bytes must be a non-negative integer")
    sequence = "".join(text.split())
    if len(sequence) % 4:
        raise VDNA2AdapterError("ACGT sequence length must be divisible by four")
    if any(base not in VDNA2_BASE_VALUES for base in sequence):
        raise VDNA2AdapterError("ACGT sequence contains a non-canonical base")
    if len(sequence) // 4 > max_bytes:
        raise VDNA2AdapterError("decoded ACGT stream exceeds the configured byte limit")
    output = bytearray()
    for offset in range(0, len(sequence), 4):
        value = 0
        for base in sequence[offset:offset + 4]:
            value = (value << 2) | VDNA2_BASE_VALUES[base]
        output.append(value)
    return bytes(output)


def encode_vdna2_acgt(data: bytes, *, bases_per_line: int = 128) -> str:
    """Encode bytes as canonical A/C/G/T symbols (four bases per byte)."""
    if type(data) is not bytes:
        raise VDNA2AdapterError("bytecode must be immutable bytes")
    if type(bases_per_line) is not int or bases_per_line < 4 or bases_per_line % 4:
        raise VDNA2AdapterError("bases_per_line must be a positive multiple of four")
    symbols = []
    for value in data:
        symbols.extend(VDNA2_BASES[(value >> shift) & 3] for shift in (6, 4, 2, 0))
    return "\n".join(
        "".join(symbols[offset:offset + bases_per_line])
        for offset in range(0, len(symbols), bases_per_line)
    )


def _bounded_count(value: int, label: str) -> None:
    if value > VDNA2_MAX_RECORDS:
        raise VDNA2AdapterError(f"{label} exceeds the configured record limit")


def _execute_reference_vm(
    strand_name: str,
    loci: tuple[VDNA2Locus, ...],
    adapters: tuple[VDNA2Adapter, ...],
    koopman_skips: tuple[VDNA2KoopmanSkip, ...],
    pipeline_ops: tuple[VDNA2PipelineOp, ...],
    accumulated_rho: int,
) -> dict[str, Any]:
    acc = 0x13579BDF
    state = [((index + 1) * 4096) - 16384 for index in range(8)]
    rho = 0
    atp = 0

    def checked_state() -> None:
        if any(value < -0x80000000 or value > 0x7FFFFFFF for value in state):
            raise VDNA2AdapterError("VM state exceeds signed 32-bit range; C11 behavior would be undefined")

    for locus in loci:
        step_val = (
            (locus.codec_id * 13107)
            ^ (locus.rows * 257)
            ^ (locus.cols * 17)
            ^ (locus.repeat * 31)
        ) & VDNA2_MASK32
        acc = (_rotl32(acc ^ step_val, 7) + 0x9E3779B9) & VDNA2_MASK32
        rho += locus.rho_contrib_q16
        for index in range(8):
            delta = ((step_val >> (index * 3)) & 0xFF) - 128
            state[index] += delta * 19
        checked_state()

    for adapter in adapters:
        adapter_mix = ((adapter.domains * 997) ^ (adapter.rank * 509)) & VDNA2_MASK32
        acc = (_rotl32(acc ^ adapter_mix, 11) + 0x7F4A7C15) & VDNA2_MASK32
        for index in range(8):
            state[index] += (adapter.domains * (index + 1)) * 7
        checked_state()

    for skip in koopman_skips:
        skip_mix = (
            (skip.ratio * 4099)
            ^ (skip.blocks * 1021)
            ^ skip.zonotope_guard_q16
        ) & VDNA2_MASK32
        acc = (_rotl32(acc ^ skip_mix, 5) + 0x517CC1B7) & VDNA2_MASK32

    for operation in pipeline_ops:
        atp += operation.atp
        acc = _rotl32(acc + operation.atp * 65537, 3) & VDNA2_MASK32

    if rho != accumulated_rho:
        raise VDNA2AdapterError("header rho differs from the sum of locus rho contributions")
    if rho > VDNA2_MASK32 or atp > VDNA2_MASK32:
        raise VDNA2AdapterError("VM rho or ATP total exceeds its u32 execution field")

    state_bytes = struct.pack("<8iII", *(state + [acc, rho]))
    return {
        "status": "OK",
        "strand_name": strand_name,
        "acc_u32": acc,
        "acc_hex": f"0x{acc:08X}",
        "h0": state[0],
        "rho": rho,
        "atp_consumed": atp,
        "final_state_q16": state,
        "execution_sha256": hashlib.sha256(state_bytes).hexdigest(),
        "canonical_line": (
            f"VDNA_V2_C11_OK strand={strand_name} acc=0x{acc:08X} "
            f"h0={state[0]} rho={rho} atp={atp}"
        ),
    }


def parse_vdna2_bytecode(
    raw: bytes,
    *,
    source_revision: str,
    source_repository: str = "Kier73/VLD-Genomic-Algebra",
    source_path: str = "src/vld_genomic_algebra/vdna_lang_v2.py",
    source_locator: str = "inline:vdna2-bytecode",
    max_payload_bytes: int = VDNA2_MAX_PAYLOAD_BYTES,
) -> VDNA2Import:
    """Validate the VDNA2 header, bytecode records, static invariants and reference VM."""
    for value, label in (
        (source_revision, "source_revision"),
        (source_repository, "source_repository"),
        (source_path, "source_path"),
        (source_locator, "source_locator"),
    ):
        if type(value) is not str or not value.strip():
            raise VDNA2AdapterError(f"{label} must be non-empty text")
    if type(raw) is not bytes:
        raise VDNA2AdapterError("VDNA2 bytecode must be immutable bytes")
    if type(max_payload_bytes) is not int or max_payload_bytes < 0:
        raise VDNA2AdapterError("max_payload_bytes must be a non-negative integer")
    if len(raw) < VDNA2_HEADER_SIZE:
        raise VDNA2AdapterError("VDNA2 stream is shorter than its 64-byte header")

    (
        magic, version, accumulated_rho, max_rho, payload_length,
        stored_val5, stored_istar_a, stored_istar_b, name_raw,
    ) = VDNA2_HEADER.unpack_from(raw, 0)
    if magic != VDNA2_MAGIC:
        raise VDNA2AdapterError("VDNA2 magic mismatch")
    if version != VDNA2_VERSION:
        raise VDNA2AdapterError("unsupported VDNA2 version")
    if payload_length > max_payload_bytes:
        raise VDNA2AdapterError("VDNA2 payload exceeds configured size limit")
    if len(raw) != VDNA2_HEADER_SIZE + payload_length:
        raise VDNA2AdapterError("VDNA2 payload length does not match stream size")
    if any(raw[VDNA2_HEADER_SIZE + payload_length:]):
        raise VDNA2AdapterError("unexpected trailing bytes after VDNA2 payload")
    payload = raw[VDNA2_HEADER_SIZE:]
    if _val5_guard(payload) != stored_val5:
        raise VDNA2AdapterError("VDNA2 payload 5-adic guard mismatch")
    seal = _istar8_words(payload)
    expected_a = seal[0] | (seal[1] << 32)
    expected_b = seal[2] | (seal[3] << 32)
    if (expected_a, expected_b) != (stored_istar_a, stored_istar_b):
        raise VDNA2AdapterError("VDNA2 payload ARX seal mismatch")
    if accumulated_rho > max_rho:
        raise VDNA2AdapterError("VDNA2 accumulated rho exceeds declared maximum")
    if accumulated_rho > VDNA2_MASK32 or max_rho > VDNA2_MASK32:
        raise VDNA2AdapterError("VDNA2 rho fields exceed u32")

    try:
        strand_name = name_raw.split(b"\x00", 1)[0].decode("utf-8")
    except UnicodeDecodeError as exc:
        raise VDNA2AdapterError("VDNA2 strand name is not valid UTF-8") from exc
    if not strand_name:
        raise VDNA2AdapterError("VDNA2 strand name is empty")
    if b"\x00" in name_raw and any(name_raw[name_raw.index(0) + 1:]):
        raise VDNA2AdapterError("VDNA2 strand-name padding must be zero")

    if len(payload) < 16:
        raise VDNA2AdapterError("VDNA2 payload is shorter than its record-count header")
    locus_count, adapter_count, koopman_count, pipeline_count = struct.unpack_from("<IIII", payload, 0)
    for value, label in (
        (locus_count, "locus_count"),
        (adapter_count, "adapter_count"),
        (koopman_count, "koopman_count"),
        (pipeline_count, "pipeline_count"),
    ):
        _bounded_count(value, label)
    expected_length = (
        16 + locus_count * 24 + adapter_count * 12
        + koopman_count * 12 + pipeline_count * 8
    )
    if expected_length != len(payload):
        raise VDNA2AdapterError("VDNA2 record counts do not match payload length")

    cursor = 16
    loci: list[VDNA2Locus] = []
    for index in range(locus_count):
        codec_id, rows, cols, repeat, rho_contrib, params = struct.unpack_from("<IIIIII", payload, cursor)
        cursor += 24
        if codec_id not in VDNA2_CODECS:
            raise VDNA2AdapterError(f"VDNA2 locus {index} has unknown codec id {codec_id}")
        codec, rho_per_repeat = VDNA2_CODECS[codec_id]
        if rows == 0 or cols == 0 or repeat == 0:
            raise VDNA2AdapterError(f"VDNA2 locus {index} has non-positive shape or repeat")
        if codec_id in VDNA2_FWHT_CODECS and cols % 32:
            raise VDNA2AdapterError(f"VDNA2 FWHT locus {index} columns are not a multiple of 32")
        calculated_params = rows * cols * repeat
        if calculated_params > VDNA2_MASK32 or params != calculated_params:
            raise VDNA2AdapterError(f"VDNA2 locus {index} parameter count mismatch or overflow")
        if rho_contrib != rho_per_repeat * repeat:
            raise VDNA2AdapterError(f"VDNA2 locus {index} zonotope contribution mismatch")
        loci.append(VDNA2Locus(index, codec_id, codec, rows, cols, repeat, rho_contrib, params))

    adapters: list[VDNA2Adapter] = []
    for index in range(adapter_count):
        domains, rank, sheaf_h1_ppm = struct.unpack_from("<III", payload, cursor)
        cursor += 12
        if domains == 0 or rank == 0:
            raise VDNA2AdapterError(f"VDNA2 adapter {index} has non-positive domains or rank")
        if sheaf_h1_ppm != 0:
            raise VDNA2AdapterError(f"VDNA2 adapter {index} has a non-zero Sheaf H1 obstruction")
        adapters.append(VDNA2Adapter(domains, rank, sheaf_h1_ppm))

    koopman_skips: list[VDNA2KoopmanSkip] = []
    for index in range(koopman_count):
        ratio, blocks, guard = struct.unpack_from("<III", payload, cursor)
        cursor += 12
        if ratio == 0 or blocks == 0:
            raise VDNA2AdapterError(f"VDNA2 Koopman skip {index} has a zero ratio or block count")
        koopman_skips.append(VDNA2KoopmanSkip(ratio, blocks, guard))

    pipeline_ops: list[VDNA2PipelineOp] = []
    for index in range(pipeline_count):
        op_index, atp = struct.unpack_from("<II", payload, cursor)
        cursor += 8
        if op_index != index + 1:
            raise VDNA2AdapterError("VDNA2 pipeline operation indices are not sequential")
        pipeline_ops.append(VDNA2PipelineOp(op_index, atp))

    loci_tuple = tuple(loci)
    adapters_tuple = tuple(adapters)
    koopman_tuple = tuple(koopman_skips)
    pipeline_tuple = tuple(pipeline_ops)
    vm_result = _execute_reference_vm(
        strand_name, loci_tuple, adapters_tuple, koopman_tuple,
        pipeline_tuple, accumulated_rho,
    )
    source_digest = hashlib.sha256(raw).hexdigest()
    target_id = f"vdna2-bytecode:{source_digest}"
    locus_metadata = [
        {
            "index": item.index,
            "codec_id": item.codec_id,
            "codec": item.codec,
            "rows": item.rows,
            "cols": item.cols,
            "repeat": item.repeat,
            "rho_contrib_q16": item.rho_contrib_q16,
            "params": item.params,
        }
        for item in loci_tuple
    ]
    model = ModelEnvelope(
        model_id="vld-genomic-algebra.vdna2-bytecode",
        version=str(version),
        target_id=target_id,
        model_class="zero-float-declarative-bytecode",
        domain={
            "format": "VDNA2",
            "strand_name": strand_name,
            "loci": locus_metadata,
            "adapter_count": adapter_count,
            "koopman_skip_count": koopman_count,
            "pipeline_operation_count": pipeline_count,
        },
        semantics={
            "accumulated_rho_q16": accumulated_rho,
            "max_rho_q16": max_rho,
            "val5_guard": stored_val5,
            "vm_result": vm_result,
            "static_checks_passed": True,
            "source_atp_budget_available_in_bytecode": False,
            "atp_budget_compliance_reverified": False,
            "native_c11_execution_performed": False,
            "physical_execution_performed": False,
        },
        assumptions=(
            "the VDNA2 v2.0 64-byte header and compact record layout are the governing bytecode contract",
            "the stored 5-adic and ARX fields are integrity checks, not publisher authentication",
            "the reference VM implements the documented integer state transition semantics",
            "the reference VM result is not an independent native C11 parity result",
        ),
        origin={
            "repository": source_repository,
            "path": source_path,
            "revision": source_revision,
            "source_digest": source_digest,
        },
        status="hypothesis",
    )
    observation = ObservationEnvelope(
        target_id=target_id,
        source_revision=source_revision,
        observer_id="intelligent-emulation.vdna2-bytecode-parser",
        observer_version="1.0.0",
        source_digest=source_digest,
        source_locator={
            "kind": "vdna2-bytecode",
            "locator": source_locator,
            "header_bytes": VDNA2_HEADER_SIZE,
            "payload_bytes": payload_length,
            "strand_name": strand_name,
        },
        value={
            "version": version,
            "accumulated_rho_q16": accumulated_rho,
            "max_rho_q16": max_rho,
            "locus_count": locus_count,
            "adapter_count": adapter_count,
            "koopman_skip_count": koopman_count,
            "pipeline_operation_count": pipeline_count,
            "vm_execution_sha256": vm_result["execution_sha256"],
        },
        units="bytecode-records-and-q16-state",
        uncertainty={
            "payload_integrity_verified": True,
            "static_invariants_verified": True,
            "reference_vm_executed": True,
            "native_c11_parity_verified": False,
            "publisher_authenticated": False,
            "ground_truth_established": False,
        },
    )
    verification = VerificationRecord(
        subject_digest=source_digest,
        verifier_id="intelligent-emulation.vdna2-bytecode-verifier",
        verifier_version="1.0.0",
        method="independent-vdna2-integrity-static-checks-and-reference-vm",
        outcome=VerificationOutcome.SUPPORTED,
        scope={
            "checks": [
                "VDNA2 header and exact payload length",
                "5-adic payload guard",
                "stored four-word ARX seal prefix",
                "record counts and exact record layout",
                "codec, shape, parameter and rho invariants",
                "Sheaf H1 zero gate",
                "sequential pipeline indices",
                "bounded reference VM state transition",
            ],
            "excludes": [
                "native C11 parity",
                "generated C11 compilation",
                "publisher authentication",
                "physical execution",
                "mathematical Ground truth",
            ],
        },
        evidence_digests=(source_digest,),
        assumptions=(
            "the VDNA2 source format and VM transition equations are interpreted as specified",
            "integer state bounds are enforced to avoid undefined signed C arithmetic",
        ),
    )
    return VDNA2Import(
        header=VDNA2Header(
            version, accumulated_rho, max_rho, payload_length,
            stored_val5, (seal[0], seal[1], seal[2], seal[3]), strand_name,
        ),
        loci=loci_tuple,
        adapters=adapters_tuple,
        koopman_skips=koopman_tuple,
        pipeline_ops=pipeline_tuple,
        payload=payload,
        source_digest=source_digest,
        model=model,
        observation=observation,
        vm_result=vm_result,
        verification=verification,
    )


def import_vdna2_acgt(
    text: str,
    *,
    source_revision: str,
    source_repository: str = "Kier73/VLD-Genomic-Algebra",
    source_path: str = "src/vld_genomic_algebra/vdna_lang_v2.py",
    source_locator: str = "inline:vdna2-acgt",
    max_payload_bytes: int = VDNA2_MAX_PAYLOAD_BYTES,
) -> VDNA2Import:
    raw = decode_vdna2_acgt(text, max_bytes=VDNA2_HEADER_SIZE + max_payload_bytes)
    return parse_vdna2_bytecode(
        raw,
        source_revision=source_revision,
        source_repository=source_repository,
        source_path=source_path,
        source_locator=source_locator,
        max_payload_bytes=max_payload_bytes,
    )


def verify_vdna2_native_result(
    imported: VDNA2Import,
    native_result: Mapping[str, Any],
) -> VerificationRecord:
    """Compare an external C11/native host result with the independent reference VM."""
    if not isinstance(imported, VDNA2Import):
        raise VDNA2AdapterError("imported must be a VDNA2Import")
    if not isinstance(native_result, Mapping):
        raise VDNA2AdapterError("native_result must be a mapping")
    required = {
        "status", "strand_name", "acc_u32", "acc_hex", "h0", "rho",
        "atp_consumed", "final_state_q16", "execution_sha256", "canonical_line",
    }
    if not required.issubset(native_result):
        raise VDNA2AdapterError("native result is missing required fields")
    try:
        candidate = {
            "status": native_result["status"],
            "strand_name": native_result["strand_name"],
            "acc_u32": native_result["acc_u32"],
            "acc_hex": native_result["acc_hex"],
            "h0": native_result["h0"],
            "rho": native_result["rho"],
            "atp_consumed": native_result["atp_consumed"],
            "final_state_q16": list(native_result["final_state_q16"]),
            "execution_sha256": native_result["execution_sha256"],
            "canonical_line": native_result["canonical_line"],
        }
    except (TypeError, ValueError) as exc:
        raise VDNA2AdapterError("native result fields have invalid types") from exc
    for field in ("status", "strand_name", "acc_hex", "execution_sha256", "canonical_line"):
        if type(candidate[field]) is not str:
            raise VDNA2AdapterError(f"native result {field} must be text")
    for field in ("acc_u32", "h0", "rho", "atp_consumed"):
        if type(candidate[field]) is not int:
            raise VDNA2AdapterError(f"native result {field} must be an integer")
    if not 0 <= candidate["acc_u32"] <= VDNA2_MASK32:
        raise VDNA2AdapterError("native acc_u32 is outside u32")
    if not -0x80000000 <= candidate["h0"] <= 0x7FFFFFFF:
        raise VDNA2AdapterError("native h0 is outside i32")
    if not 0 <= candidate["rho"] <= VDNA2_MASK32 or not 0 <= candidate["atp_consumed"] <= VDNA2_MASK32:
        raise VDNA2AdapterError("native rho or ATP total is outside u32")
    if (
        type(candidate["final_state_q16"]) is not list
        or len(candidate["final_state_q16"]) != 8
        or any(type(x) is not int or x < -0x80000000 or x > 0x7FFFFFFF for x in candidate["final_state_q16"])
    ):
        raise VDNA2AdapterError("native final_state_q16 must contain eight signed 32-bit integers")
    if len(candidate["execution_sha256"]) != 64 or any(
        char not in "0123456789abcdef" for char in candidate["execution_sha256"]
    ):
        raise VDNA2AdapterError("native execution_sha256 must be a lowercase SHA-256 hex digest")
    reference = dict(imported.vm_result)
    matches = candidate == reference
    evidence_digest = hashlib.sha256(canonical_bytes(candidate)).hexdigest()
    return VerificationRecord(
        subject_digest=imported.source_digest,
        verifier_id="intelligent-emulation.vdna2-native-parity-verifier",
        verifier_version="1.0.0",
        method="exact-native-result-to-independent-reference-vm-comparison",
        outcome=VerificationOutcome.SUPPORTED if matches else VerificationOutcome.REFUTED,
        scope={
            "fields_compared": sorted(required),
            "exact_match": matches,
            "native_result_digest": evidence_digest,
            "excludes": ["native compiler correctness", "host process integrity", "physical execution"],
        },
        evidence_digests=(imported.source_digest, evidence_digest),
        assumptions=(
            "the supplied native result is honestly attributed to the intended bytecode and host build",
            "this check verifies only the supplied result record, not the native executable as a whole",
        ),
    )


__all__ = [
    "VDNA2AdapterError",
    "VDNA2Header",
    "VDNA2Locus",
    "VDNA2Adapter",
    "VDNA2KoopmanSkip",
    "VDNA2PipelineOp",
    "VDNA2Import",
    "decode_vdna2_acgt",
    "encode_vdna2_acgt",
    "parse_vdna2_bytecode",
    "import_vdna2_acgt",
    "verify_vdna2_native_result",
]
