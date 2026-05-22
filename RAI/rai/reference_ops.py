"""Deterministic reference operations (16-byte lanes)."""

from __future__ import annotations

from rai.byte_codec import LANE, pad_lane

RAIL = bytes((0xA7, 0x3C, 0x91, 0x22, 0x55, 0x08, 0xEE, 0x41, 0xB0, 0x6D, 0x12, 0x99, 0x04, 0x77, 0x2A, 0xC5))


def inv_same_length(inp: bytes, out: bytes) -> bool:
    return len(inp) == len(out) == LANE


def ref_identity(inp: bytes) -> bytes:
    return pad_lane(inp)


def ref_xor_rail(inp: bytes) -> bytes:
    p = pad_lane(inp)
    return bytes(a ^ b for a, b in zip(p, RAIL))


def ref_reverse_lane(inp: bytes) -> bytes:
    p = pad_lane(inp)
    return bytes(reversed(p))


def ref_add_u8_lane(inp: bytes) -> bytes:
    p = pad_lane(inp)
    return bytes((int(p[i]) + int(p[(i + 1) % LANE])) & 0xFF for i in range(LANE))


def ref_rotate_left_lane(inp: bytes) -> bytes:
    p = pad_lane(inp)
    return p[1:] + p[:1]
