"""Semantic metadata for the opcode subset implemented by the local 6502 emulator.

This is a descriptive context map, not a complete 6502 disassembler or an
independent ISA conformance claim. The emulator remains the execution oracle.
"""
from __future__ import annotations

from typing import TypedDict


class OpcodeContext(TypedDict):
    operation: str
    addressing_mode: str
    operation_family: str
    memory_effect: str
    destination: str
    operation_mode: str


_TABLE: dict[int, tuple[str, str, str, str, str]] = {}


def _add(
    opcodes: str,
    operation: str,
    mode: str,
    family: str,
    memory_effect: str,
    destination: str,
) -> None:
    for token in opcodes.split():
        _TABLE[int(token, 16)] = (operation, mode, family, memory_effect, destination)


# Loads and stores
_add("A9 A5 B5 AD BD B9 A1 B1", "LDA", "imm/zp/zpx/abs/absx/absy/indx/indy", "data-move", "read", "A")
_add("A2 A6 AE", "LDX", "imm/zp/abs", "data-move", "read", "X")
_add("A0 A4 AC", "LDY", "imm/zp/abs", "data-move", "read", "Y")
_add("85 95 8D 9D 99", "STA", "zp/zpx/abs/absx/absy", "data-move", "write", "memory")
_add("86 8E", "STX", "zp/abs", "data-move", "write", "memory")
_add("84 8C", "STY", "zp/abs", "data-move", "write", "memory")

# Arithmetic, compare and logical operations
_add("69 65 6D", "ADC", "imm/zp/abs", "arithmetic", "read", "A")
_add("E9 E5 ED", "SBC", "imm/zp/abs", "arithmetic", "read", "A")
_add("E6 EE", "INC", "zp/abs", "arithmetic", "read-write", "memory")
_add("C6 CE", "DEC", "zp/abs", "arithmetic", "read-write", "memory")
_add("E8 CA", "INX/DEX", "impl", "arithmetic", "none", "X")
_add("C8 88", "INY/DEY", "impl", "arithmetic", "none", "Y")
_add("C9 C5 CD", "CMP", "imm/zp/abs", "compare", "read", "flags")
_add("E0", "CPX", "imm", "compare", "none", "flags")
_add("C0", "CPY", "imm", "compare", "none", "flags")
_add("29 25", "AND", "imm/zp", "logic", "read", "A")
_add("09 05", "ORA", "imm/zp", "logic", "read", "A")
_add("49 45", "EOR", "imm/zp", "logic", "read", "A")

# Shifts and rotates
_add("0A 4A 2A 6A", "SHIFT/ROTATE", "acc", "bit-shift", "none", "A")
_add("06 46 26 66", "SHIFT/ROTATE", "zp", "bit-shift", "read-write", "memory")

# Conditional and unconditional control flow
_add("F0 D0 B0 90 10 30 70 50", "BRANCH", "rel", "control-flow", "none", "PC")
_add("4C", "JMP", "abs", "control-flow", "read", "PC")
_add("6C", "JMP", "ind", "control-flow", "read", "PC")
_add("20", "JSR", "abs", "control-flow", "stack-write", "PC")
_add("60", "RTS", "impl", "control-flow", "stack-read", "PC")

# Stack, transfers and status
_add("48 08", "PUSH", "impl", "stack", "stack-write", "stack")
_add("68 28", "PULL", "impl", "stack", "stack-read", "registers")
_add("AA A8 8A 98 9A BA", "TRANSFER", "impl", "register-transfer", "none", "registers")
_add("18 38 B8 D8 F8 58 78", "FLAG", "impl", "status", "none", "status")
_add("EA", "NOP", "impl", "control", "none", "none")
_add("00", "BRK", "impl", "control-flow", "stack-write", "PC")


def describe_opcode(opcode: int) -> OpcodeContext:
    """Return normalized semantic context for an implemented opcode."""
    if not isinstance(opcode, int) or not 0 <= opcode <= 0xFF:
        raise ValueError("opcode must be an integer byte")
    metadata = _TABLE.get(opcode)
    if metadata is None:
        operation, mode, family, effect, destination = (
            "UNKNOWN", "unknown", "unknown", "unknown", "unknown"
        )
    else:
        operation, mode, family, effect, destination = metadata
    return {
        "operation": operation,
        "addressing_mode": mode,
        "operation_family": family,
        "memory_effect": effect,
        "destination": destination,
        "operation_mode": f"{operation}:{mode}",
    }


def implemented_opcodes() -> frozenset[int]:
    """Return the opcode keys explicitly described by this emulator subset."""
    return frozenset(_TABLE)
