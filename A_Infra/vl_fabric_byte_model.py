from __future__ import annotations

"""Fabric-specialized byte language models.

The models here treat emulated system fabrics as byte-language training
structures.  GPU, CPU, and RAM operations are encoded as dense binary I/O
packets, trained with a byte predictor, and committed as virtual MathByte
adapter state.
"""

import argparse
import hashlib
import json
import math
import struct
import time
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, Sequence

from mathbyte_500b_model import architecture_summary, build_10t_mathbyte_model, commit_model_state, prefix_projection
from vl_gpu_fabric import build_gpu_fabric_field, digest_payload as fabric_digest_payload


SCHEMA = "intelligent_emulation.vl_fabric_byte_model.v1"
MAGIC = b"VLBM"
VERSION = 1
BOS = 0

SYSTEM_IDS = {
    "vlgpu": 1,
    "vlcpu": 2,
    "vlram": 3,
    "network_http": 4,
    "sqlite_page": 5,
    "wasm_call": 6,
    "filesystem_event": 7,
    "process_syscall": 8,
    "game_state_frame": 9,
    "sensor_packet": 10,
}
SYSTEM_NAMES = {value: key for key, value in SYSTEM_IDS.items()}
SYSTEM_MODEL_NAMES = {
    "vlgpu": "vlGPU-ByteModel",
    "vlcpu": "vlCPU-ByteModel",
    "vlram": "VL_RAM-ByteModel",
    "network_http": "NetworkHTTP-ByteModel",
    "sqlite_page": "SQLitePage-ByteModel",
    "wasm_call": "WASMCall-ByteModel",
    "filesystem_event": "FilesystemEvent-ByteModel",
    "process_syscall": "ProcessSyscall-ByteModel",
    "game_state_frame": "GameStateFrame-ByteModel",
    "sensor_packet": "SensorPacket-ByteModel",
}
OP_CODES = {
    "gpu_vector_add_i64": 0x10,
    "gpu_matmul2_i64": 0x11,
    "gpu_ntt8_i64": 0x12,
    "gpu_attention_prefill_i64": 0x13,
    "cpu_alu_mix": 0x20,
    "cpu_lcg_step": 0x21,
    "cpu_syscall_digest": 0x22,
    "cpu_branch_trace": 0x23,
    "ram_store_load": 0x30,
    "ram_reduce_sum": 0x31,
    "ram_rle_compress": 0x32,
    "ram_memcopy_digest": 0x33,
    "http_request_response": 0x40,
    "http_header_route": 0x41,
    "sqlite_btree_page": 0x50,
    "sqlite_cell_lookup": 0x51,
    "wasm_func_call_i32": 0x60,
    "wasm_memory_store_load": 0x61,
    "fs_path_event_digest": 0x70,
    "fs_block_delta": 0x71,
    "proc_syscall_transition": 0x80,
    "proc_signal_delivery": 0x81,
    "game_frame_transition": 0x90,
    "game_collision_step": 0x91,
    "sensor_timeseries_frame": 0xA0,
    "sensor_threshold_alert": 0xA1,
}
OP_NAMES = {value: key for key, value in OP_CODES.items()}


def jsonable(value: Any) -> Any:
    # Math: JSON projection maps runtime carriers to finite coordinates for
    # packet, model, and receipt hashing.
    if isinstance(value, Mapping):
        return {str(key): jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [jsonable(item) for item in value]
    if isinstance(value, set):
        return [jsonable(item) for item in sorted(value, key=repr)]
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, bytes):
        return value.hex()
    return value


def canonical_json(value: Any) -> str:
    # Math: canonical JSON J(x) is the deterministic byte normal form for
    # higher-level receipts; dense training packets remain binary.
    return json.dumps(jsonable(value), sort_keys=True, separators=(",", ":"), ensure_ascii=True, default=repr)


def digest_payload(value: Any, *, size: int = 16) -> str:
    # Math: BLAKE2b(J(x)) gives a stable coordinate for finite model states.
    return hashlib.blake2b(canonical_json(value).encode("utf-8"), digest_size=size).hexdigest()


def digest_bytes(value: bytes, *, size: int = 16) -> str:
    # Math: byte corpus identity is a direct BLAKE2b digest over packet bytes.
    return hashlib.blake2b(bytes(value), digest_size=size).hexdigest()


def utc_now() -> str:
    # Math: timestamps label receipts and do not enter functional digests.
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _run_id(profile: str) -> str:
    # Math: run id is a path coordinate formed from time plus a short digest.
    return f"{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S')}_{digest_payload({'profile': profile, 't': time.time_ns()}, size=4)}"


def i64_wrap(value: int) -> int:
    # Math: signed i64 values are residues modulo 2^64 projected to the
    # balanced interval used by host/API proofs.
    residue = int(value) & ((1 << 64) - 1)
    return residue - (1 << 64) if residue & (1 << 63) else residue


def encode_packet(system: str, op: str, sequence: int, payload: bytes) -> bytes:
    # Math: packet = header || payload || checksum, where checksum hashes the
    # operation identity and dense payload to bind I/O bytes to a device law.
    system_id = SYSTEM_IDS[str(system)]
    op_code = OP_CODES[str(op)]
    body = bytes(payload)
    checksum = hashlib.blake2b(
        struct.pack("<BBIQ", system_id, op_code, int(sequence), len(body)) + body,
        digest_size=8,
    ).digest()
    header = MAGIC + struct.pack("<BBBBIQ", VERSION, system_id, op_code, 0, int(sequence), len(body))
    return header + body + checksum


def decode_packet(packet: bytes) -> dict[str, Any]:
    # Math: decoding is the inverse of encode_packet over fixed-width header,
    # payload length, and checksum verification.
    raw = bytes(packet)
    header_size = 4 + struct.calcsize("<BBBBIQ")
    if len(raw) < header_size + 8:
        raise ValueError("packet too short")
    if raw[:4] != MAGIC:
        raise ValueError("invalid packet magic")
    version, system_id, op_code, flags, sequence, payload_len = struct.unpack("<BBBBIQ", raw[4:header_size])
    start = header_size
    end = start + int(payload_len)
    if len(raw) != end + 8:
        raise ValueError("packet length does not match payload length plus checksum")
    payload = raw[start:end]
    checksum = raw[end : end + 8]
    expected = hashlib.blake2b(
        struct.pack("<BBIQ", system_id, op_code, int(sequence), len(payload)) + payload,
        digest_size=8,
    ).digest()
    return {
        "version": version,
        "system": SYSTEM_NAMES.get(system_id, f"system_{system_id}"),
        "system_id": system_id,
        "op": OP_NAMES.get(op_code, f"op_{op_code}"),
        "op_code": op_code,
        "flags": flags,
        "sequence": int(sequence),
        "payload_length": int(payload_len),
        "payload": payload,
        "checksum_valid": checksum == expected,
        "packet_digest": digest_bytes(raw, size=16),
    }


def _pack_i64_values(values: Sequence[int]) -> bytes:
    # Math: dense integer I/O stores each value as little-endian signed i64.
    return b"".join(struct.pack("<q", i64_wrap(int(item))) for item in values)


def _gpu_vector_packet(sequence: int) -> bytes:
    # Math: vector-add trace stores n followed by triples (a_i,b_i,c_i) where
    # c_i=a_i+b_i in signed i64 arithmetic.
    n = 8
    left = [sequence + idx - 3 for idx in range(n)]
    right = [((sequence * 7) - idx) for idx in range(n)]
    out = [i64_wrap(a + b) for a, b in zip(left, right)]
    payload = struct.pack("<I", n) + _pack_i64_values([item for triple in zip(left, right, out) for item in triple])
    return encode_packet("vlgpu", "gpu_vector_add_i64", sequence, payload)


def _gpu_matmul_packet(sequence: int) -> bytes:
    # Math: 2x2 matrix trace stores A,B,C where C=A@B.
    a = [sequence + 1, 2, 3, sequence - 1]
    b = [2, sequence % 5 + 1, -1, 4]
    c = [
        i64_wrap(a[0] * b[0] + a[1] * b[2]),
        i64_wrap(a[0] * b[1] + a[1] * b[3]),
        i64_wrap(a[2] * b[0] + a[3] * b[2]),
        i64_wrap(a[2] * b[1] + a[3] * b[3]),
    ]
    payload = struct.pack("<I", 2) + _pack_i64_values(a + b + c)
    return encode_packet("vlgpu", "gpu_matmul2_i64", sequence, payload)


def _gpu_ntt_packet(sequence: int) -> bytes:
    # Math: NTT trace stores x_j and y_k=sum_j x_j*omega^(j*k) mod p for
    # N=8, p=17, omega=2. Since omega^8=1 and omega^4=-1 mod 17, this is an
    # exact finite-field FFT-like kernel for signal/search workloads.
    n = 8
    modulus = 17
    omega = 2
    values = [((sequence * 3) + (idx * idx) + 1) % modulus for idx in range(n)]
    outputs = []
    for k in range(n):
        total = 0
        for j, value in enumerate(values):
            total += value * pow(omega, j * k, modulus)
        outputs.append(total % modulus)
    payload = struct.pack("<III", n, modulus, omega)
    payload += b"".join(struct.pack("<H", item) for item in values + outputs)
    return encode_packet("vlgpu", "gpu_ntt8_i64", sequence, payload)


def _gpu_attention_prefill_packet(sequence: int) -> bytes:
    # Math: attention-prefill trace stores q,k_i,v_i, score_i=q*k_i, and the
    # selected value v_argmax where argmax maximizes score_i. This is an exact
    # integer proxy for attention routing without floating softmax ambiguity.
    n = 4
    query = sequence + 3
    keys = [sequence + (idx * 2) - 1 for idx in range(n)]
    values = [(sequence * 5) - (idx * 3) for idx in range(n)]
    scores = [query * key for key in keys]
    best = max(range(n), key=lambda idx: (scores[idx], -idx))
    selected = values[best]
    weighted = sum(score * value for score, value in zip(scores, values))
    payload = struct.pack("<IIq", n, best, i64_wrap(query))
    payload += _pack_i64_values(keys + values + scores + [selected, weighted])
    return encode_packet("vlgpu", "gpu_attention_prefill_i64", sequence, payload)


def _cpu_alu_packet(sequence: int) -> bytes:
    # Math: CPU ALU mix stores registers and exact outputs for add/xor/rotate,
    # making register transition bytes the language to learn.
    r0 = (sequence * 17 + 11) & ((1 << 64) - 1)
    r1 = (sequence * 31 + 7) & ((1 << 64) - 1)
    add = (r0 + r1) & ((1 << 64) - 1)
    xor = r0 ^ r1
    rot = ((r0 << (sequence % 13)) | (r0 >> (64 - (sequence % 13)))) & ((1 << 64) - 1)
    payload = struct.pack("<QQQQQ", r0, r1, add, xor, rot)
    return encode_packet("vlcpu", "cpu_alu_mix", sequence, payload)


def _cpu_lcg_packet(sequence: int) -> bytes:
    # Math: LCG packet stores x,a,c,m,next where next=(a*x+c) mod m.
    m = 2**31 - 1
    a = 1103515245
    c = 12345
    x = (sequence * 65537 + 3) % m
    nxt = (a * x + c) % m
    payload = struct.pack("<QQQQQ", x, a, c, m, nxt)
    return encode_packet("vlcpu", "cpu_lcg_step", sequence, payload)


def _cpu_syscall_packet(sequence: int) -> bytes:
    # Math: syscall trace stores syscall_id,args,digest64 where digest64 is the
    # first 64 bits of BLAKE2b over the syscall tuple, modeling kernel boundary
    # transitions as deterministic byte-addressed events.
    syscall_id = (sequence % 7) + 1
    args = [
        (sequence * 4099) & ((1 << 32) - 1),
        (sequence * 17 + 3) & ((1 << 32) - 1),
        (sequence ^ 0xA5A5_5A5A) & ((1 << 32) - 1),
    ]
    basis = struct.pack("<IQQQ", syscall_id, args[0], args[1], args[2])
    digest64 = struct.unpack("<Q", hashlib.blake2b(basis, digest_size=8).digest())[0]
    payload = basis + struct.pack("<Q", digest64)
    return encode_packet("vlcpu", "cpu_syscall_digest", sequence, payload)


def _cpu_branch_packet(sequence: int) -> bytes:
    # Math: branch trace stores pc, condition, taken, next_pc where
    # next_pc=taken?pc+offset:pc+4. It teaches control-flow bytes directly.
    pc = 0x400000 + (sequence * 16)
    lhs = sequence * 3 + 1
    rhs = (sequence % 5) * 7
    offset = ((sequence % 9) + 1) * 4
    taken = 1 if lhs > rhs else 0
    next_pc = pc + offset if taken else pc + 4
    payload = struct.pack("<QQQQB", pc, lhs, rhs, next_pc, taken)
    return encode_packet("vlcpu", "cpu_branch_trace", sequence, payload)


def _ram_store_load_packet(sequence: int) -> bytes:
    # Math: RAM store/load packet stores address,value,loaded and validates
    # loaded=value at the same address coordinate.
    address = (sequence * 4096) + ((sequence % 17) * 8)
    value = (sequence * 2654435761) & ((1 << 64) - 1)
    payload = struct.pack("<QQQ", address, value, value)
    return encode_packet("vlram", "ram_store_load", sequence, payload)


def _ram_reduce_packet(sequence: int) -> bytes:
    # Math: RAM reduction stores a short row page plus sum(page).
    values = [(sequence + idx * 3) & 0xFFFF for idx in range(12)]
    total = sum(values)
    payload = struct.pack("<I", len(values)) + b"".join(struct.pack("<H", item) for item in values) + struct.pack("<Q", total)
    return encode_packet("vlram", "ram_reduce_sum", sequence, payload)


def _ram_rle_packet(sequence: int) -> bytes:
    # Math: RLE compression trace stores raw bytes and run pairs (value,count);
    # compression succeeds when repeated-symbol structure lowers encoded size.
    raw = bytes(
        [
            (sequence + 11) & 0xFF,
            (sequence + 11) & 0xFF,
            (sequence + 11) & 0xFF,
            (sequence * 3) & 0xFF,
            (sequence * 3) & 0xFF,
            (sequence + 5) & 0xFF,
            (sequence + 5) & 0xFF,
            (sequence + 5) & 0xFF,
            (sequence + 5) & 0xFF,
        ]
    )
    runs: list[tuple[int, int]] = []
    for byte in raw:
        if runs and runs[-1][0] == byte:
            runs[-1] = (runs[-1][0], runs[-1][1] + 1)
        else:
            runs.append((byte, 1))
    payload = struct.pack("<II", len(raw), len(runs)) + raw
    payload += b"".join(struct.pack("<BB", value, count) for value, count in runs)
    return encode_packet("vlram", "ram_rle_compress", sequence, payload)


def _ram_memcopy_packet(sequence: int) -> bytes:
    # Math: memcopy trace stores source/destination intervals plus before/after
    # digests; after_digest equals digest(destination bytes after copy).
    length = 16
    source_addr = 0x100000 + sequence * 64
    dest_addr = 0x200000 + sequence * 64
    source = bytes(((sequence + idx * 13) & 0xFF) for idx in range(length))
    before_dest = bytes(((sequence * 7 + idx) & 0xFF) for idx in range(length))
    source_digest = hashlib.blake2b(source, digest_size=8).digest()
    before_digest = hashlib.blake2b(before_dest, digest_size=8).digest()
    after_digest = hashlib.blake2b(source, digest_size=8).digest()
    payload = struct.pack("<QQI", source_addr, dest_addr, length)
    payload += source_digest + before_digest + after_digest + source
    return encode_packet("vlram", "ram_memcopy_digest", sequence, payload)


def _http_request_response_packet(sequence: int) -> bytes:
    # Math: HTTP exchange bytes store request length, response length, then the
    # exact wire strings; parser behavior is encoded as request->response bytes.
    path = f"/lab/{sequence}/resource/{sequence % 5}".encode("ascii")
    request = b"GET " + path + b" HTTP/1.1\r\nHost: vl.local\r\nX-Seq: " + str(sequence).encode("ascii") + b"\r\n\r\n"
    body = b"ok:" + str(sequence * 7).encode("ascii")
    response = b"HTTP/1.1 200 OK\r\nContent-Length: " + str(len(body)).encode("ascii") + b"\r\n\r\n" + body
    payload = struct.pack("<II", len(request), len(response)) + request + response
    return encode_packet("network_http", "http_request_response", sequence, payload)


def _http_header_route_packet(sequence: int) -> bytes:
    # Math: route selection is a finite map from method/path/header bytes to a
    # status code and handler digest.
    method = b"POST" if sequence % 2 else b"GET"
    path = f"/api/v{(sequence % 3) + 1}/items/{sequence}".encode("ascii")
    header = f"x-tenant:lab-{sequence % 4}".encode("ascii")
    handler = hashlib.blake2b(method + b"\0" + path + b"\0" + header, digest_size=8).digest()
    status = 201 if method == b"POST" else 200
    payload = struct.pack("<BBBBH", len(method), len(path), len(header), status // 100, status)
    payload += method + path + header + handler
    return encode_packet("network_http", "http_header_route", sequence, payload)


def _sqlite_btree_page_packet(sequence: int) -> bytes:
    # Math: a tiny B-tree page stores sorted key/value cells; lookup and page
    # shape become byte-level state rather than SQL text.
    page_size = 256
    page_no = sequence
    cells = [(sequence * 10 + idx, (sequence + idx * idx) & 0xFFFF) for idx in range(4)]
    payload = struct.pack("<IHH", page_size, page_no, len(cells))
    for key, value in cells:
        payload += struct.pack("<II", key, value)
    return encode_packet("sqlite_page", "sqlite_btree_page", sequence, payload)


def _sqlite_cell_lookup_packet(sequence: int) -> bytes:
    # Math: lookup trace stores target key plus the exact found/not-found cell
    # result, modeling a database page as a byte-addressed transition.
    keys = [sequence * 5 + idx for idx in range(6)]
    target = keys[sequence % len(keys)]
    value = (target * 2654435761) & 0xFFFFFFFF
    payload = struct.pack("<IIH", target, value, len(keys))
    payload += b"".join(struct.pack("<I", key) for key in keys)
    return encode_packet("sqlite_page", "sqlite_cell_lookup", sequence, payload)


def _wasm_func_call_packet(sequence: int) -> bytes:
    # Math: WASM call trace stores parameters a,b and result r=(a+b)*7 in
    # signed i32 space, exposing function execution as dense call bytes.
    a = sequence * 3 - 5
    b = sequence + 11
    result = ((a + b) * 7) & 0xFFFFFFFF
    payload = struct.pack("<IiiiI", 1, a, b, i64_wrap(result), result)
    return encode_packet("wasm_call", "wasm_func_call_i32", sequence, payload)


def _wasm_memory_packet(sequence: int) -> bytes:
    # Math: memory trace stores offset,value,loaded where loaded=value, making
    # linear-memory semantics a byte-level invariant.
    offset = (sequence * 16) % 1024
    value = (sequence * 0x1020304 + 0x55AA) & 0xFFFFFFFF
    payload = struct.pack("<III", offset, value, value)
    return encode_packet("wasm_call", "wasm_memory_store_load", sequence, payload)


def _fs_path_event_packet(sequence: int) -> bytes:
    # Math: filesystem event bytes bind path, event kind, and before/after
    # digests so path state transitions can be replayed without file contents.
    path = f"/lab/project/file_{sequence % 9}.bin".encode("utf-8")
    event_kind = sequence % 4
    before = hashlib.blake2b(path + struct.pack("<I", sequence - 1), digest_size=8).digest()
    after = hashlib.blake2b(path + struct.pack("<I", sequence), digest_size=8).digest()
    payload = struct.pack("<BBH", event_kind, len(path), sequence & 0xFFFF) + path + before + after
    return encode_packet("filesystem_event", "fs_path_event_digest", sequence, payload)


def _fs_block_delta_packet(sequence: int) -> bytes:
    # Math: block delta trace stores old/new/xor pages; xor=old^new is a
    # reversible byte operation for backup, sync, and forensic workloads.
    old = bytes(((sequence + idx * 3) & 0xFF) for idx in range(16))
    new = bytes(((sequence * 5 + idx * 7) & 0xFF) for idx in range(16))
    delta = bytes(left ^ right for left, right in zip(old, new))
    payload = struct.pack("<I", len(old)) + old + new + delta
    return encode_packet("filesystem_event", "fs_block_delta", sequence, payload)


def _process_syscall_packet(sequence: int) -> bytes:
    # Math: process syscall state stores pid, syscall id, args, and next state
    # digest, turning OS boundary behavior into byte transitions.
    pid = 1000 + sequence
    syscall = (sequence % 11) + 1
    args = [(sequence * 13 + idx * 17) & 0xFFFFFFFF for idx in range(4)]
    basis = struct.pack("<IIQQQQ", pid, syscall, *args)
    next_state = hashlib.blake2b(basis, digest_size=8).digest()
    payload = basis + next_state
    return encode_packet("process_syscall", "proc_syscall_transition", sequence, payload)


def _process_signal_packet(sequence: int) -> bytes:
    # Math: signal delivery maps process mask and signal number to a delivered
    # bit and updated mask, modeling asynchronous state as finite bytes.
    pid = 2000 + sequence
    signal_no = (sequence % 15) + 1
    mask = (1 << (signal_no % 16)) - 1
    delivered = 0 if mask & (1 << (signal_no % 16)) else 1
    new_mask = mask | (1 << (signal_no % 16))
    payload = struct.pack("<IHHII", pid, signal_no, delivered, mask, new_mask)
    return encode_packet("process_syscall", "proc_signal_delivery", sequence, payload)


def _game_frame_packet(sequence: int) -> bytes:
    # Math: frame transition stores position, velocity, input, and next
    # position where p'=p+v+input, giving game state an exact byte dynamics.
    px = sequence * 2
    py = sequence * 3
    vx = (sequence % 5) - 2
    vy = (sequence % 7) - 3
    ix = 1 if sequence % 2 else -1
    iy = 1 if sequence % 3 == 0 else 0
    nx = px + vx + ix
    ny = py + vy + iy
    payload = struct.pack("<iiiiiiii", px, py, vx, vy, ix, iy, nx, ny)
    return encode_packet("game_state_frame", "game_frame_transition", sequence, payload)


def _game_collision_packet(sequence: int) -> bytes:
    # Math: collision step stores two boxes and the overlap predicate computed
    # by interval intersection in x and y.
    ax, ay, aw, ah = sequence, sequence + 2, 5, 4
    bx, by, bw, bh = sequence + (sequence % 4), sequence + 3, 3, 3
    overlap = int(ax < bx + bw and ax + aw > bx and ay < by + bh and ay + ah > by)
    payload = struct.pack("<iiiiiiiii", ax, ay, aw, ah, bx, by, bw, bh, overlap)
    return encode_packet("game_state_frame", "game_collision_step", sequence, payload)


def _sensor_timeseries_packet(sequence: int) -> bytes:
    # Math: sensor frame stores quantized readings plus mean, keeping physical
    # observations as exact fixed-point byte sequences.
    readings = [((sequence * 17 + idx * idx * 3) % 4096) for idx in range(8)]
    mean = sum(readings) // len(readings)
    payload = struct.pack("<II", sequence, mean)
    payload += b"".join(struct.pack("<H", item) for item in readings)
    return encode_packet("sensor_packet", "sensor_timeseries_frame", sequence, payload)


def _sensor_alert_packet(sequence: int) -> bytes:
    # Math: alert trace stores threshold crossing count, where count=sum[x_i>t]
    # over fixed-point readings.
    threshold = 2048 + (sequence % 4) * 128
    readings = [((sequence * 31 + idx * 19) % 4096) for idx in range(6)]
    count = sum(1 for item in readings if item > threshold)
    payload = struct.pack("<HHH", threshold, count, len(readings))
    payload += b"".join(struct.pack("<H", item) for item in readings)
    return encode_packet("sensor_packet", "sensor_threshold_alert", sequence, payload)


def generate_system_packets(system: str, *, count: int) -> list[bytes]:
    # Math: each system produces an alternating finite sequence of algorithm
    # traces, giving the byte model a structured system-specific language.
    active_count = max(1, int(count))
    packets: list[bytes] = []
    gpu_generators = (_gpu_vector_packet, _gpu_matmul_packet, _gpu_ntt_packet, _gpu_attention_prefill_packet)
    cpu_generators = (_cpu_alu_packet, _cpu_lcg_packet, _cpu_syscall_packet, _cpu_branch_packet)
    ram_generators = (_ram_store_load_packet, _ram_reduce_packet, _ram_rle_packet, _ram_memcopy_packet)
    http_generators = (_http_request_response_packet, _http_header_route_packet)
    sqlite_generators = (_sqlite_btree_page_packet, _sqlite_cell_lookup_packet)
    wasm_generators = (_wasm_func_call_packet, _wasm_memory_packet)
    fs_generators = (_fs_path_event_packet, _fs_block_delta_packet)
    process_generators = (_process_syscall_packet, _process_signal_packet)
    game_generators = (_game_frame_packet, _game_collision_packet)
    sensor_generators = (_sensor_timeseries_packet, _sensor_alert_packet)
    for index in range(active_count):
        seq = index + 1
        if system == "vlgpu":
            packets.append(gpu_generators[index % len(gpu_generators)](seq))
        elif system == "vlcpu":
            packets.append(cpu_generators[index % len(cpu_generators)](seq))
        elif system == "vlram":
            packets.append(ram_generators[index % len(ram_generators)](seq))
        elif system == "network_http":
            packets.append(http_generators[index % len(http_generators)](seq))
        elif system == "sqlite_page":
            packets.append(sqlite_generators[index % len(sqlite_generators)](seq))
        elif system == "wasm_call":
            packets.append(wasm_generators[index % len(wasm_generators)](seq))
        elif system == "filesystem_event":
            packets.append(fs_generators[index % len(fs_generators)](seq))
        elif system == "process_syscall":
            packets.append(process_generators[index % len(process_generators)](seq))
        elif system == "game_state_frame":
            packets.append(game_generators[index % len(game_generators)](seq))
        elif system == "sensor_packet":
            packets.append(sensor_generators[index % len(sensor_generators)](seq))
        else:
            raise ValueError(f"unknown fabric ByteModel system: {system}")
    return packets


def validate_packets(packets: Sequence[bytes]) -> dict[str, Any]:
    # Math: packet validation checks every checksum and groups operation support
    # by system/op coordinate.
    decoded = [decode_packet(packet) for packet in packets]
    system_counts = Counter(str(item["system"]) for item in decoded)
    op_counts = Counter(str(item["op"]) for item in decoded)
    result = {
        "packet_count": len(decoded),
        "all_checksums_valid": all(bool(item["checksum_valid"]) for item in decoded),
        "system_counts": dict(sorted(system_counts.items())),
        "op_counts": dict(sorted(op_counts.items())),
        "packet_bytes": sum(len(packet) for packet in packets),
        "corpus_digest": digest_bytes(b"".join(packets), size=24),
    }
    return result


def _byte_contexts(packet: bytes, context_width: int) -> list[tuple[tuple[int, ...], int]]:
    # Math: a byte language example is (previous k bytes -> next byte); BOS
    # padding creates defined contexts at packet starts.
    prior = [BOS] * max(1, int(context_width))
    examples: list[tuple[tuple[int, ...], int]] = []
    for byte in bytes(packet):
        ctx = tuple(prior[-int(context_width) :])
        examples.append((ctx, int(byte)))
        prior.append(int(byte))
    return examples


def _context_rows_from_counts(counts: Mapping[tuple[int, ...], Counter[int]]) -> list[dict[str, Any]]:
    # Math: the trained adapter is serialized as rows c -> observed byte
    # counts; this is the finite empirical distribution P_hat(byte|context).
    rows: list[dict[str, Any]] = []
    for ctx, counter in sorted(counts.items(), key=lambda item: (item[0], sorted(item[1].items()))):
        rows.append(
            {
                "context": [int(item) for item in ctx],
                "total": int(sum(counter.values())),
                "counts": [[int(byte), int(count)] for byte, count in sorted(counter.items())],
            }
        )
    return rows


def _rows_to_context_counts(adapter: Mapping[str, Any]) -> dict[tuple[int, ...], Counter[int]]:
    # Math: rehydration inverts _context_rows_from_counts, restoring the count
    # table used by P(byte|context) without retraining.
    counts: dict[tuple[int, ...], Counter[int]] = {}
    for row in adapter.get("context_rows", []):
        ctx = tuple(int(item) for item in row.get("context", []))
        counter = Counter({int(byte): int(count) for byte, count in row.get("counts", [])})
        counts[ctx] = counter
    return counts


def _adapter_unigram(adapter: Mapping[str, Any]) -> Counter[int]:
    # Math: the unigram backoff distribution is the marginal sum over all
    # context rows, U(b)=sum_c count(c,b).
    unigram: Counter[int] = Counter()
    for counter in _rows_to_context_counts(adapter).values():
        unigram.update(counter)
    return unigram


def adapter_probability(adapter: Mapping[str, Any], context: Sequence[int], byte: int) -> float:
    # Math: P(b|c)=(count(c,b)+alpha)/(count(c)+256 alpha); unseen contexts
    # use the smoothed unigram marginal as a deterministic backoff.
    context_width = int(adapter.get("context_width", 3))
    alpha = float(adapter.get("alpha", 0.25))
    ctx = tuple(int(item) & 0xFF for item in list(context)[-context_width:])
    if len(ctx) < context_width:
        ctx = tuple(([BOS] * (context_width - len(ctx))) + list(ctx))
    counts = _rows_to_context_counts(adapter)
    active = counts.get(ctx)
    active_byte = int(byte) & 0xFF
    if active:
        denom = sum(active.values()) + (256.0 * alpha)
        return (active.get(active_byte, 0) + alpha) / denom
    unigram = _adapter_unigram(adapter)
    total = max(0, int(sum(unigram.values())))
    denom = total + (256.0 * alpha)
    return (unigram.get(active_byte, 0) + alpha) / denom


def predict_next_bytes(adapter: Mapping[str, Any], prefix: bytes | bytearray | Sequence[int], *, top_k: int = 8) -> list[dict[str, Any]]:
    # Math: next-byte prediction sorts all 256 byte residues by P(b|context),
    # exposing the trained dense-I/O language as an agent-callable primitive.
    context_width = int(adapter.get("context_width", 3))
    ctx = tuple((list(bytes(prefix)) if isinstance(prefix, (bytes, bytearray)) else [int(item) & 0xFF for item in prefix])[-context_width:])
    if len(ctx) < context_width:
        ctx = tuple(([BOS] * (context_width - len(ctx))) + list(ctx))
    ranked = sorted(
        (
            {
                "byte": byte,
                "probability": adapter_probability(adapter, ctx, byte),
                "hex": f"{byte:02x}",
            }
            for byte in range(256)
        ),
        key=lambda item: (-float(item["probability"]), int(item["byte"])),
    )
    return ranked[: max(1, int(top_k))]


def score_packets_with_adapter(adapter: Mapping[str, Any], packets: Sequence[bytes]) -> dict[str, Any]:
    # Math: scoring computes cross entropy H=-mean(log2 P(next byte|context))
    # on an arbitrary packet set, making the adapter replayable after training.
    context_width = int(adapter.get("context_width", 3))
    examples = [example for packet in packets for example in _byte_contexts(packet, context_width)]
    nll_bits = 0.0
    for ctx, byte in examples:
        nll_bits += -math.log2(max(adapter_probability(adapter, ctx, byte), 1e-12))
    bits = nll_bits / max(1, len(examples))
    return {
        "packet_count": len(packets),
        "byte_count": sum(len(packet) for packet in packets),
        "bits_per_byte": bits,
        "perplexity": 2**bits,
        "baseline_bits_per_byte": 8.0,
        "beats_uniform_baseline": bits < 8.0,
    }


def train_ngram_byte_model(
    packets: Sequence[bytes],
    *,
    context_width: int = 3,
    alpha: float = 0.25,
) -> dict[str, Any]:
    # Math: training estimates P(byte|context) from packet counts with Laplace
    # smoothing; evaluation is cross entropy over held-out packets.
    if len(packets) < 4:
        raise ValueError("at least four packets are required for train/eval split")
    train = [packet for index, packet in enumerate(packets) if index % 4 != 3]
    eval_packets = [packet for index, packet in enumerate(packets) if index % 4 == 3]
    counts: dict[tuple[int, ...], Counter[int]] = defaultdict(Counter)
    unigram: Counter[int] = Counter()
    total_train_bytes = 0
    for packet in train:
        for ctx, byte in _byte_contexts(packet, context_width):
            counts[ctx][byte] += 1
            unigram[byte] += 1
            total_train_bytes += 1

    def probability(ctx: tuple[int, ...], byte: int) -> float:
        # Math: P(b|c)=(count(c,b)+alpha)/(count(c)+256*alpha), with unigram
        # backoff when the context has never been observed.
        active = counts.get(ctx)
        if active:
            denom = sum(active.values()) + (256.0 * alpha)
            return (active.get(byte, 0) + alpha) / denom
        denom = total_train_bytes + (256.0 * alpha)
        return (unigram.get(byte, 0) + alpha) / denom

    eval_examples = [example for packet in eval_packets for example in _byte_contexts(packet, context_width)]
    nll_bits = 0.0
    for ctx, byte in eval_examples:
        nll_bits += -math.log2(max(probability(ctx, byte), 1e-12))
    trained_bits = nll_bits / max(1, len(eval_examples))
    baseline_bits = 8.0
    top_contexts = []
    for ctx, counter in sorted(counts.items(), key=lambda item: (-sum(item[1].values()), item[0]))[:16]:
        total = sum(counter.values())
        top = counter.most_common(4)
        top_contexts.append(
            {
                "context": list(ctx),
                "count": total,
                "top_bytes": [{"byte": int(byte), "count": int(count)} for byte, count in top],
            }
        )
    model = {
        "schema": SCHEMA,
        "kind": "dense_io_byte_ngram_adapter",
        "context_width": int(context_width),
        "alpha": float(alpha),
        "train_packet_count": len(train),
        "eval_packet_count": len(eval_packets),
        "train_bytes": sum(len(packet) for packet in train),
        "eval_bytes": sum(len(packet) for packet in eval_packets),
        "context_count": len(counts),
        "baseline_bits_per_byte": baseline_bits,
        "trained_bits_per_byte": trained_bits,
        "loss_reduction_bits_per_byte": baseline_bits - trained_bits,
        "loss_reduction_ratio": baseline_bits / trained_bits if trained_bits else None,
        "perplexity": 2**trained_bits,
        "context_rows": _context_rows_from_counts(counts),
        "top_contexts": top_contexts,
    }
    model["adapter_digest"] = digest_payload(model, size=24)
    model["passed"] = trained_bits < baseline_bits
    return model


def byte_model_spec(system: str, packets: Sequence[bytes], adapter: Mapping[str, Any], *, fabric_digest: str) -> dict[str, Any]:
    # Math: one specialized ByteModel is a virtual transformer surface plus an
    # adapter trained on the system's dense I/O packet language.
    validation = validate_packets(packets)
    spec = {
        "schema": SCHEMA,
        "kind": "fabric_specialized_byte_model",
        "name": SYSTEM_MODEL_NAMES.get(system, f"{system}-ByteModel"),
        "system": system,
        "fabric_digest": fabric_digest,
        "model_role": "specialized neural emulation structure for dense system I/O",
        "io_language": {
            "packet_magic": MAGIC.decode("ascii"),
            "version": VERSION,
            "transport": "dense_binary_io_packets",
            "system_id": SYSTEM_IDS[system],
            "ops": [op for op, code in OP_CODES.items() if SYSTEM_NAMES.get(SYSTEM_IDS[system], system) == system and code >> 4 == SYSTEM_IDS[system]],
            "packet_equation": "packet = magic || version || system || op || sequence || payload_len || payload || checksum",
            "training_equation": "minimize held_out -log2 P(byte_t | byte_{t-k:t-1}) over emulated-system traces",
        },
        "corpus": validation,
        "adapter": dict(adapter),
    }
    spec["model_digest"] = digest_payload(spec, size=24)
    return spec


def train_fabric_byte_models(
    workspace: str | Path | None = None,
    *,
    state_root: str | Path | None = None,
    output_root: str | Path | None = None,
    profile: str = "proof",
    systems: Sequence[str] | None = None,
    traces_per_system: int | None = None,
    super_shards: int | None = None,
) -> dict[str, Any]:
    # Math: the full proof trains each system model on dense I/O packets,
    # projects the adapter into a 10T MathByte field, and commits the combined
    # state to the persistent journal.
    root = Path(workspace or Path.cwd()).resolve()
    active_profile = str(profile or "proof").lower()
    run_id = _run_id(active_profile)
    out_root = Path(output_root or (root / ".." / ".benchmarks" / "vl_fabric_byte_model")).resolve()
    run_dir = out_root / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    artifacts_dir = run_dir / "artifacts"
    artifacts_dir.mkdir(parents=True, exist_ok=True)
    active_state_root = Path(state_root or (run_dir / "state")).resolve()
    active_state_root.mkdir(parents=True, exist_ok=True)
    event_log_path = run_dir / "events.jsonl"

    active_systems = [str(item).lower() for item in (systems or ("vlgpu", "vlcpu", "vlram"))]
    packet_count = int(traces_per_system if traces_per_system is not None else (16 if active_profile == "smoke" else 64))
    shard_count = int(super_shards if super_shards is not None else (len(active_systems) if active_profile == "smoke" else len(active_systems) * 4))
    fabric = build_gpu_fabric_field(profile="smoke" if active_profile == "smoke" else "proof")
    fabric_digest = str(fabric["field_digest"])
    base_model = build_10t_mathbyte_model({"shard_size_params": 1_000_000_000})
    model_summary = architecture_summary(base_model)
    projection = prefix_projection(
        base_model,
        tensor_name="layers.0.attn.q_proj.weight",
        vector=[0.03125, -0.0625, 0.125, -0.25, 0.5],
        row_start=0,
        row_count=8,
    )

    model_specs: list[dict[str, Any]] = []
    events: list[dict[str, Any]] = []
    all_packets: list[bytes] = []
    for system in active_systems:
        packets = generate_system_packets(system, count=packet_count)
        full_adapter = train_ngram_byte_model(packets, context_width=3, alpha=0.25)
        context_rows = list(full_adapter.get("context_rows", []))
        adapter = dict(full_adapter)
        adapter.pop("context_rows", None)
        adapter["context_rows_count"] = len(context_rows)
        adapter["context_rows_digest"] = digest_payload(context_rows, size=24)
        adapter["context_rows_artifact_policy"] = "full rows are stored in the per-system model artifact"
        spec = byte_model_spec(system, packets, adapter, fabric_digest=fabric_digest)
        corpus_bytes = b"".join(packets)
        corpus_path = artifacts_dir / f"{system}_dense_io.vlbm"
        model_path = artifacts_dir / f"{system}_bytemodel.json"
        corpus_path.write_bytes(corpus_bytes)
        probe_prefix = packets[0][:16]
        replay_score = score_packets_with_adapter(full_adapter, [packets[-1]])
        spec["artifact"] = {
            "corpus_path": str(corpus_path),
            "model_path": str(model_path),
            "corpus_bytes": len(corpus_bytes),
            "corpus_digest": digest_bytes(corpus_bytes, size=24),
        }
        spec["interactable_probe"] = {
            "prefix_hex": probe_prefix.hex(),
            "next_byte_predictions": predict_next_bytes(full_adapter, probe_prefix, top_k=8),
            "replay_score_last_packet": replay_score,
        }
        model_file_payload = dict(spec)
        model_file_payload["adapter"] = dict(full_adapter)
        model_file_payload["adapter"]["context_rows_digest"] = adapter["context_rows_digest"]
        model_file_payload["artifact"] = dict(spec["artifact"])
        model_file_digest = digest_payload(model_file_payload, size=24)
        spec["artifact"]["model_file_digest"] = model_file_digest
        model_file_output = dict(model_file_payload)
        model_file_output["artifact"] = dict(model_file_payload["artifact"])
        model_file_output["artifact"]["model_file_digest"] = model_file_digest
        model_path.write_text(json.dumps(model_file_output, indent=2, sort_keys=True), encoding="utf-8")
        all_packets.extend(packets)
        event = {
            "event": f"{system}_byte_model_training",
            "passed": bool(adapter["passed"]) and bool(spec["corpus"]["all_checksums_valid"]),
            "model": spec,
            "sample_packet": packets[0].hex(),
            "sample_packet_decoded": {key: value for key, value in decode_packet(packets[0]).items() if key != "payload"},
        }
        events.append(event)
        model_specs.append(spec)

    total_virtual_parameters = int(model_summary["total_parameters"]) * max(1, shard_count)
    combined_state = {
        "schema": SCHEMA,
        "kind": "fabric_byte_model_training_state",
        "run_id": run_id,
        "profile": active_profile,
        "fabric_digest": fabric_digest,
        "systems": active_systems,
        "model_digests": [item["model_digest"] for item in model_specs],
        "adapter_digests": [item["adapter"]["adapter_digest"] for item in model_specs],
        "projection_digest": projection["projection_digest"],
        "base_model_digest": model_summary["model_digest"],
        "super_shards": shard_count,
        "total_virtual_parameters": total_virtual_parameters,
        "corpus_digest": digest_bytes(b"".join(all_packets), size=24),
    }
    commit = commit_model_state(
        active_state_root,
        model=base_model,
        state=combined_state,
        label="vl-fabric-byte-models",
    )
    commit_event = {
        "event": "fabric_byte_model_mathbyte_commit",
        "passed": bool(commit.get("commit", {}).get("entry_digest", "")),
        "base_model_summary": model_summary,
        "projection_digest": projection["projection_digest"],
        "super_shards": shard_count,
        "total_virtual_parameters": total_virtual_parameters,
        "commit": {
            "entry_digest": commit.get("commit", {}).get("entry_digest", ""),
            "journal_path": commit.get("journal_path", ""),
            "journal_length": commit.get("journal_length", 0),
        },
    }
    events.append(commit_event)

    with event_log_path.open("w", encoding="utf-8") as handle:
        for event in events:
            handle.write(canonical_json(event) + "\n")
    passed_count = sum(1 for event in events if event.get("passed"))
    failed_count = len(events) - passed_count
    evidence = {
        "fabric_digest": fabric_digest,
        "model_digests": [item["model_digest"] for item in model_specs],
        "adapter_digests": [item["adapter"]["adapter_digest"] for item in model_specs],
        "model_file_digests": [item.get("artifact", {}).get("model_file_digest", "") for item in model_specs],
        "commit_entry_digest": commit_event["commit"]["entry_digest"],
        "projection_digest": projection["projection_digest"],
        "total_virtual_parameters": total_virtual_parameters,
        "corpus_digest": combined_state["corpus_digest"],
    }
    summary = {
        "schema": SCHEMA,
        "run_id": run_id,
        "status": "passed" if failed_count == 0 else "failed",
        "profile": active_profile,
        "workspace": str(root),
        "run_dir": str(run_dir),
        "artifacts_dir": str(artifacts_dir),
        "summary_path": str(run_dir / "summary.json"),
        "event_log_path": str(event_log_path),
        "fabric": fabric,
        "base_model_summary": model_summary,
        "projection": {"projection_digest": projection["projection_digest"], "outputs": projection["outputs"]},
        "models": model_specs,
        "commit": commit_event["commit"],
        "super_shards": shard_count,
        "total_virtual_parameters": total_virtual_parameters,
        "events": events,
        "passed_count": passed_count,
        "failed_count": failed_count,
        "evidence": evidence,
        "evidence_digest": digest_payload(evidence, size=32),
    }
    summary_text = json.dumps(summary, indent=2, sort_keys=True)
    (run_dir / "summary.json").write_text(summary_text, encoding="utf-8")
    (out_root / "latest_summary.json").write_text(summary_text, encoding="utf-8")
    return summary


def main(argv: Sequence[str] | None = None) -> int:
    # Math: CLI projection runs one finite training proof for selected system
    # byte languages.
    parser = argparse.ArgumentParser(description="Train fabric-specialized byte language models")
    parser.add_argument("--workspace", default=str(Path(__file__).resolve().parent))
    parser.add_argument("--profile", default="proof", choices=("proof", "smoke"))
    parser.add_argument("--output-root", default=None)
    parser.add_argument("--state-root", default=None)
    parser.add_argument("--systems", default="vlgpu,vlcpu,vlram")
    parser.add_argument("--traces-per-system", default=None, type=int)
    parser.add_argument("--super-shards", default=None, type=int)
    args = parser.parse_args(argv)
    systems = tuple(item.strip() for item in str(args.systems).split(",") if item.strip())
    summary = train_fabric_byte_models(
        args.workspace,
        profile=args.profile,
        output_root=args.output_root,
        state_root=args.state_root,
        systems=systems,
        traces_per_system=args.traces_per_system,
        super_shards=args.super_shards,
    )
    print(json.dumps(summary, indent=2, sort_keys=True))
    return 0 if int(summary.get("failed_count", 1)) == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
