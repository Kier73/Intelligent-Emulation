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


# Loads and stores; each opcode carries one exact addressing mode.
_add("A9", "LDA", "imm", "data-move", "none", "A")
_add("A5", "LDA", "zp", "data-move", "read", "A")
_add("B5", "LDA", "zpx", "data-move", "read", "A")
_add("AD", "LDA", "abs", "data-move", "read", "A")
_add("BD", "LDA", "absx", "data-move", "read", "A")
_add("B9", "LDA", "absy", "data-move", "read", "A")
_add("A1", "LDA", "indx", "data-move", "read", "A")
_add("B1", "LDA", "indy", "data-move", "read", "A")
_add("A2", "LDX", "imm", "data-move", "none", "X")
_add("A6", "LDX", "zp", "data-move", "read", "X")
_add("AE", "LDX", "abs", "data-move", "read", "X")
_add("A0", "LDY", "imm", "data-move", "none", "Y")
_add("A4", "LDY", "zp", "data-move", "read", "Y")
_add("AC", "LDY", "abs", "data-move", "read", "Y")
_add("85", "STA", "zp", "data-move", "write", "memory")
_add("95", "STA", "zpx", "data-move", "write", "memory")
_add("8D", "STA", "abs", "data-move", "write", "memory")
_add("9D", "STA", "absx", "data-move", "write", "memory")
_add("99", "STA", "absy", "data-move", "write", "memory")
_add("86", "STX", "zp", "data-move", "write", "memory")
_add("8E", "STX", "abs", "data-move", "write", "memory")
_add("84", "STY", "zp", "data-move", "write", "memory")
_add("8C", "STY", "abs", "data-move", "write", "memory")

# Arithmetic, compare and logical operations
_add("69", "ADC", "imm", "arithmetic", "none", "A")
_add("65", "ADC", "zp", "arithmetic", "read", "A")
_add("6D", "ADC", "abs", "arithmetic", "read", "A")
_add("E9", "SBC", "imm", "arithmetic", "none", "A")
_add("E5", "SBC", "zp", "arithmetic", "read", "A")
_add("ED", "SBC", "abs", "arithmetic", "read", "A")
_add("E6", "INC", "zp", "arithmetic", "read-write", "memory")
_add("EE", "INC", "abs", "arithmetic", "read-write", "memory")
_add("C6", "DEC", "zp", "arithmetic", "read-write", "memory")
_add("CE", "DEC", "abs", "arithmetic", "read-write", "memory")
_add("F6", "INC", "zpx", "arithmetic", "read-write", "memory")
_add("FE", "INC", "absx", "arithmetic", "read-write", "memory")
_add("D6", "DEC", "zpx", "arithmetic", "read-write", "memory")
_add("DE", "DEC", "absx", "arithmetic", "read-write", "memory")
_add("E8", "INX", "impl", "arithmetic", "none", "X")
_add("CA", "DEX", "impl", "arithmetic", "none", "X")
_add("C8", "INY", "impl", "arithmetic", "none", "Y")
_add("88", "DEY", "impl", "arithmetic", "none", "Y")
_add("C9", "CMP", "imm", "compare", "none", "flags")
_add("C5", "CMP", "zp", "compare", "read", "flags")
_add("CD", "CMP", "abs", "compare", "read", "flags")
_add("E0", "CPX", "imm", "compare", "none", "flags")
_add("C0", "CPY", "imm", "compare", "none", "flags")
_add("29", "AND", "imm", "logic", "none", "A")
_add("25", "AND", "zp", "logic", "read", "A")
_add("09", "ORA", "imm", "logic", "none", "A")
_add("05", "ORA", "zp", "logic", "read", "A")
_add("49", "EOR", "imm", "logic", "none", "A")
_add("45", "EOR", "zp", "logic", "read", "A")

# Shifts and rotates
_add("0A", "ASL", "acc", "bit-shift", "none", "A")
_add("4A", "LSR", "acc", "bit-shift", "none", "A")
_add("2A", "ROL", "acc", "bit-shift", "none", "A")
_add("6A", "ROR", "acc", "bit-shift", "none", "A")
_add("06", "ASL", "zp", "bit-shift", "read-write", "memory")
_add("46", "LSR", "zp", "bit-shift", "read-write", "memory")
_add("26", "ROL", "zp", "bit-shift", "read-write", "memory")
_add("66", "ROR", "zp", "bit-shift", "read-write", "memory")
_add("0E", "ASL", "abs", "bit-shift", "read-write", "memory")
_add("16", "ASL", "zpx", "bit-shift", "read-write", "memory")
_add("1E", "ASL", "absx", "bit-shift", "read-write", "memory")
_add("4E", "LSR", "abs", "bit-shift", "read-write", "memory")
_add("56", "LSR", "zpx", "bit-shift", "read-write", "memory")
_add("5E", "LSR", "absx", "bit-shift", "read-write", "memory")
_add("2E", "ROL", "abs", "bit-shift", "read-write", "memory")
_add("36", "ROL", "zpx", "bit-shift", "read-write", "memory")
_add("3E", "ROL", "absx", "bit-shift", "read-write", "memory")
_add("6E", "ROR", "abs", "bit-shift", "read-write", "memory")
_add("76", "ROR", "zpx", "bit-shift", "read-write", "memory")
_add("7E", "ROR", "absx", "bit-shift", "read-write", "memory")

# Conditional and unconditional control flow
_add("F0", "BEQ", "rel", "control-flow", "none", "PC")
_add("D0", "BNE", "rel", "control-flow", "none", "PC")
_add("B0", "BCS", "rel", "control-flow", "none", "PC")
_add("90", "BCC", "rel", "control-flow", "none", "PC")
_add("10", "BPL", "rel", "control-flow", "none", "PC")
_add("30", "BMI", "rel", "control-flow", "none", "PC")
_add("70", "BVS", "rel", "control-flow", "none", "PC")
_add("50", "BVC", "rel", "control-flow", "none", "PC")
_add("4C", "JMP", "abs", "control-flow", "none", "PC")
_add("6C", "JMP", "ind", "control-flow", "read", "PC")
_add("20", "JSR", "abs", "control-flow", "stack-write", "PC")
_add("60", "RTS", "impl", "control-flow", "stack-read", "PC")
_add("40", "RTI", "impl", "control-flow", "stack-read", "PC/status")

# Stack, transfers and status
_add("48", "PHA", "impl", "stack", "stack-write", "stack")
_add("08", "PHP", "impl", "stack", "stack-write", "stack")
_add("68", "PLA", "impl", "stack", "stack-read", "A")
_add("28", "PLP", "impl", "stack", "stack-read", "status")
_add("AA", "TAX", "impl", "register-transfer", "none", "X")
_add("A8", "TAY", "impl", "register-transfer", "none", "Y")
_add("8A", "TXA", "impl", "register-transfer", "none", "A")
_add("98", "TYA", "impl", "register-transfer", "none", "A")
_add("9A", "TXS", "impl", "register-transfer", "none", "SP")
_add("BA", "TSX", "impl", "register-transfer", "none", "X")
_add("18", "CLC", "impl", "status", "none", "C")
_add("38", "SEC", "impl", "status", "none", "C")
_add("B8", "CLV", "impl", "status", "none", "V")
_add("D8", "CLD", "impl", "status", "none", "D")
_add("F8", "SED", "impl", "status", "none", "D")
_add("58", "CLI", "impl", "status", "none", "I")
_add("78", "SEI", "impl", "status", "none", "I")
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
