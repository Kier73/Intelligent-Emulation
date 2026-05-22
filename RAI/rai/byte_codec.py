"""Fixed-width byte framing for training and inference."""

from __future__ import annotations

LANE = 16
OP_BYTES = 2
SAMPLE_BYTES = 2
ROW_BYTES = OP_BYTES + SAMPLE_BYTES + LANE + LANE  # 36


def pad_lane(data: bytes, *, width: int = LANE) -> bytes:
    if len(data) > width:
        return data[:width]
    return data + bytes(width - len(data))


def pack_training_row(op_index: int, sample_index: int, input_lane: bytes, output_lane: bytes) -> bytes:
    """Row: op_idx || sample_u16be || input(16) || output(16)."""
    if len(input_lane) != LANE or len(output_lane) != LANE:
        raise ValueError("lanes must be LANE bytes")
    if not (0 <= sample_index < 65536):
        raise ValueError("sample_index must fit u16")
    return (
        int(op_index).to_bytes(OP_BYTES, "big")
        + int(sample_index).to_bytes(SAMPLE_BYTES, "big")
        + input_lane
        + output_lane
    )


def prompt_prefix(op_index: int, sample_index: int, input_lane: bytes) -> bytes:
    if len(input_lane) != LANE:
        raise ValueError("input lane must be LANE bytes")
    return (
        int(op_index).to_bytes(OP_BYTES, "big")
        + int(sample_index).to_bytes(SAMPLE_BYTES, "big")
        + input_lane
    )


def output_suffix(row: bytes) -> bytes:
    if len(row) != ROW_BYTES:
        raise ValueError("bad row length")
    return row[-LANE:]


def row_sample_index(row: bytes) -> int:
    if len(row) < OP_BYTES + SAMPLE_BYTES:
        raise ValueError("row too short")
    return int.from_bytes(row[OP_BYTES : OP_BYTES + SAMPLE_BYTES], "big")


def parse_training_row(row: bytes) -> tuple[int, int, bytes, bytes]:
    """Unpack a 36-byte training row: op_index, sample_index, input_lane, output_lane."""
    if len(row) != ROW_BYTES:
        raise ValueError(f"row must be {ROW_BYTES} bytes")
    op_index = int.from_bytes(row[0:OP_BYTES], "big")
    sample_index = int.from_bytes(row[OP_BYTES : OP_BYTES + SAMPLE_BYTES], "big")
    inp = row[OP_BYTES + SAMPLE_BYTES : OP_BYTES + SAMPLE_BYTES + LANE]
    out = row[OP_BYTES + SAMPLE_BYTES + LANE :]
    return op_index, sample_index, inp, out
