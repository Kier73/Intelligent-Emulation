"""Bounded integer interpreter for the vDNA-Lang Stage-1 ORF instruction subset.

The implementation is intentionally small and fail-closed. Unsupported opcodes
are refused rather than approximated or silently treated as NOPs.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .interchange import InterchangeError


class VDNAORFAdapterError(InterchangeError):
    """Malformed ORF bytecode or invalid interpreter configuration."""


OP_NOP_JUNK = 0x00
OP_ORF_START = 0x03
OP_ORF_STOP = 0x0C
OP_OPERON_BOUNDARY = 0x0F
OP_EPIGENETIC_ANCHOR = 0x15
OP_IMM_32 = 0x18
OP_MEMBRANE_ENTER = 0x28
OP_MEMBRANE_EXIT = 0x29
OP_I32_ADD = 0x40
OP_Q16_ADD_SAT = 0x48
OP_Q16_MUL_TIE_EVEN = 0x4A
OP_GF256_MUL = 0x72

MASK32 = 0xFFFFFFFF
I32_MIN = -0x80000000
I32_MAX = 0x7FFFFFFF


@dataclass(frozen=True, slots=True)
class VDNAORFResult:
    status: str
    fault_code: str
    stack: tuple[int, ...]
    stack_depth: int
    stack_top: int
    atp_used: int
    atp_remaining: int
    genes_executed: int
    steps_executed: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "fault_code": self.fault_code,
            "stack": list(self.stack),
            "stack_depth": self.stack_depth,
            "stack_top": self.stack_top,
            "atp_used": self.atp_used,
            "atp_remaining": self.atp_remaining,
            "genes_executed": self.genes_executed,
            "steps_executed": self.steps_executed,
        }


def _wrap_i32(value: int) -> int:
    value &= MASK32
    return value - 0x100000000 if value >= 0x80000000 else value


def _clamp_i32(value: int) -> int:
    return min(I32_MAX, max(I32_MIN, value))


def _q16_mul_tie_even(a: int, b: int) -> int:
    product = a * b
    negative = product < 0
    absolute = -product if negative else product
    quotient = absolute >> 16
    remainder = absolute & 0xFFFF
    if remainder > 0x8000 or (remainder == 0x8000 and (quotient & 1)):
        quotient += 1
    return _clamp_i32(-quotient if negative else quotient)


def _gf256_mul(a: int, b: int) -> int:
    a &= 0xFF
    b &= 0xFF
    product = 0
    for _ in range(8):
        if b & 1:
            product ^= a
        high = a & 0x80
        a = (a << 1) & 0xFF
        if high:
            a ^= 0x1B
        b >>= 1
    return product


def execute_vdna_orf(
    raw_orf: bytes,
    *,
    atp_budget: int = 10000,
    max_steps: int = 100000,
    max_stack_depth: int = 1024,
    max_genes: int = 1024,
) -> VDNAORFResult:
    """Execute the documented Stage-1 subset with explicit instruction and memory ceilings."""
    if type(raw_orf) is not bytes:
        raise VDNAORFAdapterError("raw_orf must be immutable bytes")
    for value, label, minimum in (
        (atp_budget, "atp_budget", 0),
        (max_steps, "max_steps", 1),
        (max_stack_depth, "max_stack_depth", 1),
        (max_genes, "max_genes", 1),
    ):
        if type(value) is not int or value < minimum:
            raise VDNAORFAdapterError(f"{label} must be an integer >= {minimum}")
    if atp_budget > 0xFFFFFFFF:
        raise VDNAORFAdapterError("atp_budget exceeds the supported u32 range")

    stack: list[int] = []
    atp_used = 0
    genes_executed = 0
    steps_executed = 0
    pc = 0
    length = len(raw_orf)

    def result(status: str, fault: str) -> VDNAORFResult:
        return VDNAORFResult(
            status=status,
            fault_code=fault,
            stack=tuple(stack),
            stack_depth=len(stack),
            stack_top=stack[-1] if stack else 0,
            atp_used=atp_used,
            atp_remaining=max(0, atp_budget - atp_used),
            genes_executed=genes_executed,
            steps_executed=steps_executed,
        )

    def debit(cost: int, gene_used: int, gene_cap: int) -> tuple[bool, int]:
        nonlocal atp_used
        if atp_used + cost > atp_budget or gene_used + cost > gene_cap:
            return False, gene_used
        atp_used += cost
        return True, gene_used + cost

    while pc < length:
        if raw_orf[pc] != OP_ORF_START:
            pc += 1
            continue
        pc += 1
        if genes_executed >= max_genes:
            return result("APOPTOSIS", "GENE_LIMIT_EXCEEDED")
        if pc + 12 > length:
            return result("REFUSED", "FATAL_TRUNCATION_FAULT")
        motif_id, input_type, output_type, gene_cap = __import__("struct").unpack_from("<IHHI", raw_orf, pc)
        pc += 12
        # The Stage-1 execution contract currently treats these as descriptive gene metadata.
        _ = motif_id, input_type, output_type
        genes_executed += 1
        gene_used = 0
        closed = False

        while pc < length:
            steps_executed += 1
            if steps_executed > max_steps:
                return result("APOPTOSIS", "STEP_LIMIT_EXCEEDED")
            opcode = raw_orf[pc]
            pc += 1
            if opcode == OP_ORF_STOP:
                closed = True
                break

            if opcode in (OP_NOP_JUNK, OP_OPERON_BOUNDARY, OP_EPIGENETIC_ANCHOR, OP_MEMBRANE_ENTER, OP_MEMBRANE_EXIT):
                cost = 1
            elif opcode in (OP_IMM_32, OP_I32_ADD, OP_Q16_ADD_SAT, OP_Q16_MUL_TIE_EVEN):
                cost = 2
            elif opcode == OP_GF256_MUL:
                cost = 4
            else:
                return result("REFUSED", "ILLEGAL_INSTRUCTION_HALT")

            ok, gene_used = debit(cost, gene_used, gene_cap)
            if not ok:
                return result("APOPTOSIS", "METABOLIC_EXHAUSTION")

            if opcode in (OP_NOP_JUNK, OP_OPERON_BOUNDARY, OP_EPIGENETIC_ANCHOR, OP_MEMBRANE_ENTER, OP_MEMBRANE_EXIT):
                continue
            if opcode == OP_IMM_32:
                if pc + 4 > length:
                    return result("REFUSED", "FATAL_TRUNCATION_FAULT")
                value = int.from_bytes(raw_orf[pc:pc + 4], "little", signed=True)
                pc += 4
                if len(stack) >= max_stack_depth:
                    return result("APOPTOSIS", "STACK_OVERFLOW")
                stack.append(value)
                continue

            if len(stack) < 2:
                return result("APOPTOSIS", "STACK_UNDERFLOW")
            right = stack.pop()
            left = stack.pop()
            if opcode == OP_I32_ADD:
                value = _wrap_i32(left + right)
            elif opcode == OP_Q16_ADD_SAT:
                value = _clamp_i32(left + right)
            elif opcode == OP_Q16_MUL_TIE_EVEN:
                value = _q16_mul_tie_even(left, right)
            else:
                value = _gf256_mul(left, right)
            if len(stack) >= max_stack_depth:
                return result("APOPTOSIS", "STACK_OVERFLOW")
            stack.append(value)

        if not closed:
            return result("REFUSED", "UNTERMINATED_ORF_FAULT")

    return result("OK", "NONE")


__all__ = [
    "VDNAORFAdapterError",
    "VDNAORFResult",
    "execute_vdna_orf",
]
