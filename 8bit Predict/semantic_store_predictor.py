"""Deterministic zero-page store prediction from pre-instruction 6502 state.

This is a narrow semantic predictor, not a general CPU emulator. It decodes
only STA/STX/STY forms whose effective address and source register are
available in the declared 263-byte snapshot and static program image.
"""
from __future__ import annotations


_SOURCES = {
    0x85: ("A", "zp"), 0x95: ("A", "zpx"),
    0x8D: ("A", "abs"), 0x9D: ("A", "absx"), 0x99: ("A", "absy"),
    0x86: ("X", "zp"), 0x8E: ("X", "abs"),
    0x84: ("Y", "zp"), 0x8C: ("Y", "abs"),
}


def predict_zero_page_store(
    snapshot: bytes,
    program: bytes,
    *,
    load_address: int = 0x0600,
) -> dict[int, int]:
    """Return {zero_page_address: value} for a supported next store.

    Inputs are the source state only. No execution trace, target snapshot, or
    observed memory footprint is consulted. Stores outside zero page are
    omitted because the current snapshot schema does not represent them.
    """
    if len(snapshot) != 263:
        raise ValueError("6502 store prediction requires a 263-byte snapshot")
    pc = snapshot[4] | (snapshot[5] << 8)
    offset = pc - load_address
    if offset < 0 or offset >= len(program):
        return {}
    opcode = program[offset]
    decoded = _SOURCES.get(opcode)
    if decoded is None:
        return {}
    source, mode = decoded
    operand_width = 1 if mode in ("zp", "zpx") else 2
    if offset + operand_width >= len(program):
        return {}
    low = program[offset + 1]
    base = low if operand_width == 1 else low | (program[offset + 2] << 8)
    if mode == "zpx":
        address = (base + snapshot[1]) & 0xFF
    elif mode == "absx":
        address = (base + snapshot[1]) & 0xFFFF
    elif mode == "absy":
        address = (base + snapshot[2]) & 0xFFFF
    else:
        address = base
    if not 0 <= address < 256:
        return {}
    register_index = {"A": 0, "X": 1, "Y": 2}[source]
    return {address: snapshot[register_index]}
