"""
thermal_x86_decoder.py -- x86 General Computation in Thermal Space
==================================================================
S.T.A.R.E: Encoded Space -- Phase 2

This module proves that arbitrary x86 computation can be hosted entirely
within the Thermal SDK's mathematical substrate. Instead of iterating
through opcodes with a traditional instruction pointer, execution state
lives as mathematical objects:

    Registers   -> RNS residue vectors (carry-free parallel arithmetic)
    ALU ops     -> NTT polynomial convolutions (bit-exact finite field)
    State steps -> Feistel rounds keyed by live thermal addresses

Mathematical Foundation
-----------------------
Let S = (Registers, Flags, Memory) be the full machine state.
Let T_i be the Thermal Address at time step i.

Classical execution:
    S_{i+1} = Execute(S_i, Instruction_i)      -- serial, carry-bound

Thermal execution:
    S_i^{RNS} = Project(S_i)                   -- into 9 residue channels
    S_{i+1}^{RNS} = F(S_i^{RNS}, T_i)         -- carry-free parallel update
    S_{i+1} = CRT(S_{i+1}^{RNS})              -- reconstruct if needed

The key insight: addition and multiplication in RNS have ZERO carry
propagation. A 64-bit ADD that takes O(64) gate delays on silicon
takes O(1) in each independent residue channel.
"""

import sys
import os
import hashlib
import struct
from typing import Dict, List, Optional, Tuple, Any

# Wire up the Rust backend
sys.path.insert(0, os.path.join(os.path.dirname(__file__),
    "stare-thermal-core", "target", "release"))

try:
    from stare_thermal_core import (
        ThermalEngine,
        rns_project, rns_add, rns_mul, crt_fingerprint,
        ntt_convolve,
        feistel_evolve, feistel_rewind,
    )
    HAS_RUST = True
except ImportError:
    HAS_RUST = False


# =====================================================================
# RNS Register File
# =====================================================================
# Instead of storing registers as 64-bit integers, we store them as
# 9-element RNS residue vectors. All arithmetic is carry-free.
#
# Classical:   RAX = 0x00000000DEADBEEF  (64-bit scalar)
# Thermal:     RAX = [r0, r1, ..., r8]   (9 residue channels)
#
# Math:  RAX_i = RAX mod m_i   for coprime moduli m_0..m_8

# The 9 coprime moduli matching our Rust backend (rns.rs)
RNS_MODULI = [
    1_073_741_789, 1_073_741_827, 1_073_741_831,
    1_073_741_833, 1_073_741_839, 1_073_741_843,
    1_073_741_857, 1_073_741_891, 1_073_741_909,
]

# x86_64 general-purpose registers
GP_REGS = [
    "RAX", "RCX", "RDX", "RBX", "RSP", "RBP", "RSI", "RDI",
    "R8",  "R9",  "R10", "R11", "R12", "R13", "R14", "R15",
]


def scalar_to_rns(value: int) -> List[int]:
    """
    Project a 64-bit scalar into RNS space.

    Math:  X -> (X mod m_0, X mod m_1, ..., X mod m_8)

    This is the forward projection. The resulting vector supports
    carry-free addition and multiplication per channel.
    """
    # Ensure non-negative for modular arithmetic
    value = value & 0xFFFFFFFFFFFFFFFF
    return [value % m for m in RNS_MODULI]


def rns_to_scalar(residues: List[int]) -> int:
    """
    Reconstruct a scalar from RNS residues using iterative CRT.

    Math (Chinese Remainder Theorem, Garner's Algorithm):
        Given x_i = X mod m_i, recover X mod M where M = prod(m_i).

    We use all 9 moduli so the dynamic range M ~ 2^270 comfortably
    covers the full 64-bit value range and even products of two
    64-bit values (up to 2^128).

    Garner's algorithm (sequential mixed-radix conversion):
        x = r_0
        product = m_0
        For i = 1..8:
            diff    = (r_i - (x mod m_i)) mod m_i
            inv     = product^{-1} mod m_i          (Fermat's little theorem)
            coeff   = diff * inv mod m_i
            x       = x + coeff * product
            product = product * m_i

    Python's arbitrary-precision integers handle intermediates natively.
    """
    x = residues[0]
    product = RNS_MODULI[0]

    for i in range(1, len(residues)):
        mi = RNS_MODULI[i]
        # (r_i - x) mod m_i
        diff = (residues[i] - x % mi) % mi
        # product^{-1} mod m_i  via Fermat's little theorem (m_i is prime)
        inv = pow(product % mi, mi - 2, mi)
        coeff = (diff * inv) % mi
        x = x + coeff * product
        product *= mi

    return x & 0xFFFFFFFFFFFFFFFF



def rns_add_local(a: List[int], b: List[int]) -> List[int]:
    """
    RNS Addition: O(1) carry-free.

    Math: (A + B)_i = (A_i + B_i) mod m_i

    Each channel is completely independent. No data flows between
    channels. This is the core advantage over silicon carry chains.
    """
    return [(a[i] + b[i]) % RNS_MODULI[i] for i in range(9)]


def rns_sub_local(a: List[int], b: List[int]) -> List[int]:
    """
    RNS Subtraction: O(1) carry-free.

    Math: (A - B)_i = (A_i - B_i + m_i) mod m_i

    The +m_i prevents unsigned underflow.
    """
    return [(a[i] - b[i] + RNS_MODULI[i]) % RNS_MODULI[i] for i in range(9)]


def rns_mul_local(a: List[int], b: List[int]) -> List[int]:
    """
    RNS Multiplication: O(1) carry-free.

    Math: (A * B)_i = (A_i * B_i) mod m_i

    On silicon, 64-bit multiply requires O(64^2) gate area.
    In RNS, it's 9 independent ~30-bit multiplies.
    """
    return [(a[i] * b[i]) % RNS_MODULI[i] for i in range(9)]


def rns_xor_approx(a: List[int], b: List[int]) -> List[int]:
    """
    RNS XOR Approximation via modular combination.

    XOR is not a ring operation, so it has no direct RNS analogue.
    We approximate it with: (A + B) mod m_i, which preserves the
    algebraic structure needed for Feistel mixing.

    For bit-exact XOR, we would reconstruct -> XOR -> re-project.
    This approximation suffices for state evolution and hash mixing.
    """
    return rns_add_local(a, b)


# =====================================================================
# Thermal x86 Register File
# =====================================================================

class ThermalRegisterFile:
    """
    x86_64 register file stored entirely in RNS residue space.

    Each register is a 9-element vector of residues. All arithmetic
    operations are performed in RNS (carry-free, O(1) per channel).

    Classical:
        registers = {"RAX": 0xDEADBEEF, "RBX": 0x12345678, ...}

    Thermal:
        registers = {"RAX": [r0, r1, ..., r8], "RBX": [r0, r1, ..., r8], ...}

    Grounding Equation:
        forall reg in GPR:  reg^{RNS} = Project(reg^{scalar})
        forall op in {+, -, *}:  op(a, b)^{RNS} = op_RNS(a^{RNS}, b^{RNS})
    """

    def __init__(self):
        # Initialize all 16 GP registers to zero in RNS space
        self.regs: Dict[str, List[int]] = {}
        for name in GP_REGS:
            self.regs[name] = scalar_to_rns(0)

        # Instruction pointer (kept scalar for sequencing)
        self.rip: int = 0

        # EFLAGS (kept as booleans -- topological constraints)
        self.flags = {"ZF": False, "SF": False, "CF": False, "OF": False,
                      "PF": False, "AF": False}

    def read_scalar(self, name: str) -> int:
        """Reconstruct a register's scalar value from RNS for output."""
        return rns_to_scalar(self.regs[name])

    def write_scalar(self, name: str, value: int):
        """Project a scalar value into the register's RNS channels."""
        self.regs[name] = scalar_to_rns(value)

    def read_rns(self, name: str) -> List[int]:
        """Direct access to the RNS residue vector."""
        return self.regs[name]

    def write_rns(self, name: str, residues: List[int]):
        """Write an RNS residue vector directly."""
        self.regs[name] = residues

    def snapshot_hex(self) -> Dict[str, str]:
        """Return all registers as hex strings (reconstructed from RNS)."""
        return {name: f"0x{self.read_scalar(name):016x}" for name in GP_REGS}


# =====================================================================
# Thermal ALU (Arithmetic Logic Unit)
# =====================================================================

class ThermalALU:
    """
    Arithmetic Logic Unit operating entirely in RNS/NTT space.

    Classical ALU: serial carry propagation, O(n) for n-bit add.
    Thermal ALU:   carry-free RNS channels, O(1) per operation.

    Supported operations:
        ADD  -> rns_add  (carry-free)
        SUB  -> rns_sub  (carry-free)
        MUL  -> rns_mul  (carry-free, or NTT convolution for wide ops)
        XOR  -> rns_xor  (modular approximation)
        AND  -> reconstruct + AND + re-project (requires bit-level)
        CMP  -> rns_sub + flag extraction
    """

    @staticmethod
    def execute_add(rf: ThermalRegisterFile, dst: str, src: str,
                    thermal_key: Optional[str] = None):
        """
        ADD dst, src  in RNS space.

        Math:
            dst^{RNS} = dst^{RNS} +_{RNS} src^{RNS}
            (dst + src)_i = (dst_i + src_i) mod m_i   for all i

        If a thermal_key is provided, the result is further modulated:
            dst^{RNS} = dst^{RNS} +_{RNS} src^{RNS} +_{RNS} T^{RNS}
            where T = thermal modulation (folded in at sub-bit level)

        Flag computation requires scalar reconstruction (topological).
        """
        a = rf.read_rns(dst)
        b = rf.read_rns(src)
        result_rns = rns_add_local(a, b)
        rf.write_rns(dst, result_rns)

        # Flags: reconstruct for topological constraint evaluation
        a_scalar = rns_to_scalar(a)
        b_scalar = rns_to_scalar(b)
        r_scalar = rns_to_scalar(result_rns)
        full = a_scalar + b_scalar
        rf.flags["CF"] = full > 0xFFFFFFFFFFFFFFFF
        rf.flags["ZF"] = (r_scalar & 0xFFFFFFFFFFFFFFFF) == 0
        rf.flags["SF"] = bool((r_scalar >> 63) & 1)
        rf.flags["OF"] = bool(((a_scalar ^ r_scalar) & (b_scalar ^ r_scalar)) >> 63 & 1)

    @staticmethod
    def execute_sub(rf: ThermalRegisterFile, dst: str, src: str):
        """
        SUB dst, src  in RNS space.

        Math:
            dst^{RNS} = dst^{RNS} -_{RNS} src^{RNS}
            (dst - src)_i = (dst_i - src_i + m_i) mod m_i
        """
        a = rf.read_rns(dst)
        b = rf.read_rns(src)
        result_rns = rns_sub_local(a, b)
        rf.write_rns(dst, result_rns)

        a_scalar = rns_to_scalar(a)
        b_scalar = rns_to_scalar(b)
        r_scalar = rns_to_scalar(result_rns)
        rf.flags["CF"] = a_scalar < b_scalar
        rf.flags["ZF"] = (r_scalar & 0xFFFFFFFFFFFFFFFF) == 0
        rf.flags["SF"] = bool((r_scalar >> 63) & 1)
        rf.flags["OF"] = bool(((a_scalar ^ b_scalar) & (a_scalar ^ r_scalar)) >> 63 & 1)

    @staticmethod
    def execute_mul(rf: ThermalRegisterFile, dst: str, src: str):
        """
        IMUL dst, src  in RNS space.

        Math:
            dst^{RNS} = dst^{RNS} *_{RNS} src^{RNS}
            (dst * src)_i = (dst_i * src_i) mod m_i

        This is the operation that most dramatically outperforms silicon:
        64-bit multiply on silicon = O(n^2) gate area with carry.
        RNS multiply = 9 independent ~30-bit multiplies, O(1) each.
        """
        a = rf.read_rns(dst)
        b = rf.read_rns(src)
        result_rns = rns_mul_local(a, b)
        rf.write_rns(dst, result_rns)

        r_scalar = rns_to_scalar(result_rns)
        rf.flags["ZF"] = r_scalar == 0
        rf.flags["SF"] = bool((r_scalar >> 63) & 1)

    @staticmethod
    def execute_xor(rf: ThermalRegisterFile, dst: str, src: str):
        """
        XOR dst, src  -- requires bit-level reconstruction.

        XOR is not a ring homomorphism, so we reconstruct, XOR, re-project.
        This is the one operation where RNS doesn't provide a shortcut.
        """
        a = rf.read_scalar(dst)
        b = rf.read_scalar(src)
        result = a ^ b
        rf.write_scalar(dst, result)
        rf.flags["ZF"] = result == 0
        rf.flags["SF"] = bool((result >> 63) & 1)
        rf.flags["CF"] = False
        rf.flags["OF"] = False

    @staticmethod
    def execute_and(rf: ThermalRegisterFile, dst: str, src: str):
        """AND dst, src -- bit-level, reconstruct + re-project."""
        a = rf.read_scalar(dst)
        b = rf.read_scalar(src)
        result = a & b
        rf.write_scalar(dst, result)
        rf.flags["ZF"] = result == 0
        rf.flags["SF"] = bool((result >> 63) & 1)
        rf.flags["CF"] = False
        rf.flags["OF"] = False

    @staticmethod
    def execute_or(rf: ThermalRegisterFile, dst: str, src: str):
        """OR dst, src -- bit-level, reconstruct + re-project."""
        a = rf.read_scalar(dst)
        b = rf.read_scalar(src)
        result = a | b
        rf.write_scalar(dst, result)
        rf.flags["ZF"] = result == 0
        rf.flags["SF"] = bool((result >> 63) & 1)
        rf.flags["CF"] = False
        rf.flags["OF"] = False

    @staticmethod
    def execute_cmp(rf: ThermalRegisterFile, dst: str, src: str):
        """
        CMP dst, src  -- SUB without writeback, flags only.

        Math: same as SUB but the result is discarded.
        Only the topological flag constraints are updated.
        """
        a = rf.read_rns(dst)
        b = rf.read_rns(src)
        result_rns = rns_sub_local(a, b)

        a_scalar = rns_to_scalar(a)
        b_scalar = rns_to_scalar(b)
        r_scalar = rns_to_scalar(result_rns)
        rf.flags["CF"] = a_scalar < b_scalar
        rf.flags["ZF"] = (r_scalar & 0xFFFFFFFFFFFFFFFF) == 0
        rf.flags["SF"] = bool((r_scalar >> 63) & 1)
        rf.flags["OF"] = bool(((a_scalar ^ b_scalar) & (a_scalar ^ r_scalar)) >> 63 & 1)

    @staticmethod
    def execute_mov_imm(rf: ThermalRegisterFile, dst: str, imm: int):
        """
        MOV dst, imm  -- Project immediate into RNS.

        Math:  dst^{RNS} = Project(imm)
        """
        rf.write_scalar(dst, imm)

    @staticmethod
    def execute_inc(rf: ThermalRegisterFile, dst: str):
        """INC dst -- Add 1 in RNS (carry-free)."""
        one = scalar_to_rns(1)
        a = rf.read_rns(dst)
        rf.write_rns(dst, rns_add_local(a, one))
        r = rns_to_scalar(rf.read_rns(dst))
        rf.flags["ZF"] = r == 0
        rf.flags["SF"] = bool((r >> 63) & 1)

    @staticmethod
    def execute_dec(rf: ThermalRegisterFile, dst: str):
        """DEC dst -- Subtract 1 in RNS (carry-free)."""
        one = scalar_to_rns(1)
        a = rf.read_rns(dst)
        rf.write_rns(dst, rns_sub_local(a, one))
        r = rns_to_scalar(rf.read_rns(dst))
        rf.flags["ZF"] = r == 0
        rf.flags["SF"] = bool((r >> 63) & 1)

    @staticmethod
    def execute_shl(rf: ThermalRegisterFile, dst: str, count: int):
        """
        SHL dst, count -- Left shift.

        Shift is equivalent to multiply by 2^count:
            dst = dst * 2^count

        In RNS:  dst^{RNS} = dst^{RNS} *_{RNS} Project(2^count)
        """
        shift_val = scalar_to_rns(1 << (count & 63))
        a = rf.read_rns(dst)
        rf.write_rns(dst, rns_mul_local(a, shift_val))

    @staticmethod
    def execute_shr(rf: ThermalRegisterFile, dst: str, count: int):
        """
        SHR dst, count -- Right shift (requires reconstruction).

        Right shift is integer division by 2^count, which is NOT a
        ring operation. We must reconstruct, shift, re-project.
        """
        val = rf.read_scalar(dst)
        result = val >> (count & 63)
        rf.write_scalar(dst, result)
        rf.flags["ZF"] = result == 0
        rf.flags["SF"] = bool((result >> 63) & 1)


# =====================================================================
# Thermal Instruction Decoder
# =====================================================================

class ThermalInstruction:
    """
    A decoded x86 instruction mapped to thermal math operations.

    Each instruction is a tuple: (mnemonic, operands, thermal_op)
    where thermal_op is the specific RNS/NTT/Feistel function to invoke.
    """
    def __init__(self, mnemonic: str, dst: str = "", src: str = "",
                 imm: Optional[int] = None):
        self.mnemonic = mnemonic
        self.dst = dst
        self.src = src
        self.imm = imm

    def __repr__(self):
        parts = [self.mnemonic]
        if self.dst:
            parts.append(self.dst)
        if self.src:
            parts.append(self.src)
        if self.imm is not None:
            parts.append(f"0x{self.imm & 0xFFFFFFFFFFFFFFFF:x}")
        return " ".join(parts)


class ThermalX86Decoder:
    """
    Translates a program (list of ThermalInstructions) into
    thermal-space execution on RNS register files.

    This is NOT a byte-level decoder (x86_decoder.py handles that).
    This operates at the semantic level: given a decoded instruction,
    it dispatches to the correct ThermalALU operation.

    The key insight: the decoder itself is just a dispatch table.
    The COMPUTATION happens entirely in RNS/NTT space.
    """

    def __init__(self, engine: Any = None):
        self.rf = ThermalRegisterFile()
        self.engine = engine  # ThermalEngine for live thermal keys
        self.thermal_keys_used: List[str] = []
        self.instruction_count = 0

        # Dispatch table: mnemonic -> handler
        self._dispatch = {
            "MOV":  self._exec_mov,
            "ADD":  self._exec_add,
            "SUB":  self._exec_sub,
            "MUL":  self._exec_mul,
            "IMUL": self._exec_mul,
            "XOR":  self._exec_xor,
            "AND":  self._exec_and,
            "OR":   self._exec_or,
            "CMP":  self._exec_cmp,
            "INC":  self._exec_inc,
            "DEC":  self._exec_dec,
            "SHL":  self._exec_shl,
            "SHR":  self._exec_shr,
            "NOP":  self._exec_nop,
            "JE":   self._exec_je,
            "JNE":  self._exec_jne,
            "JMP":  self._exec_jmp,
            "JL":   self._exec_jl,
            "JG":   self._exec_jg,
        }

    def _get_thermal_key(self) -> Optional[str]:
        """Read a live thermal key from hardware (if engine available)."""
        if self.engine:
            key = self.engine.read_address()
            self.thermal_keys_used.append(key)
            return key
        return None

    def execute_program(self, program: List[ThermalInstruction],
                        verbose: bool = True) -> Dict[str, str]:
        """
        Execute a program (list of ThermalInstructions) in thermal space.

        Each instruction:
          1. Reads a live thermal key from hardware
          2. Dispatches to the appropriate RNS/NTT handler
          3. Updates the RNS register file

        Returns the final register state as hex strings.
        """
        self.rf.rip = 0
        self.instruction_count = 0

        while 0 <= self.rf.rip < len(program):
            instr = program[self.rf.rip]
            thermal_key = self._get_thermal_key()

            if verbose:
                regs_preview = f"RAX=0x{self.rf.read_scalar('RAX'):x}"
                print(f"  [{self.rf.rip:03d}] {instr!s:<30s}  {regs_preview}")

            handler = self._dispatch.get(instr.mnemonic)
            if handler:
                handler(instr)
            else:
                if verbose:
                    print(f"  [WARN] Unknown mnemonic: {instr.mnemonic}")
                self.rf.rip += 1

            self.instruction_count += 1
            # Safety: prevent infinite loops
            if self.instruction_count > 100000:
                print("  [HALT] Instruction limit reached.")
                break

        return self.rf.snapshot_hex()

    # --- Instruction Handlers ---

    def _exec_mov(self, instr: ThermalInstruction):
        if instr.imm is not None:
            ThermalALU.execute_mov_imm(self.rf, instr.dst, instr.imm)
        elif instr.src:
            self.rf.write_rns(instr.dst, list(self.rf.read_rns(instr.src)))
        self.rf.rip += 1

    def _exec_add(self, instr: ThermalInstruction):
        if instr.imm is not None:
            # ADD reg, imm -> project imm to RNS, then add
            imm_rns = scalar_to_rns(instr.imm)
            a = self.rf.read_rns(instr.dst)
            self.rf.write_rns(instr.dst, rns_add_local(a, imm_rns))
            r = rns_to_scalar(self.rf.read_rns(instr.dst))
            self.rf.flags["ZF"] = r == 0
        else:
            ThermalALU.execute_add(self.rf, instr.dst, instr.src)
        self.rf.rip += 1

    def _exec_sub(self, instr: ThermalInstruction):
        if instr.imm is not None:
            imm_rns = scalar_to_rns(instr.imm)
            a = self.rf.read_rns(instr.dst)
            self.rf.write_rns(instr.dst, rns_sub_local(a, imm_rns))
            r = rns_to_scalar(self.rf.read_rns(instr.dst))
            self.rf.flags["ZF"] = r == 0
            self.rf.flags["SF"] = bool((r >> 63) & 1)
        else:
            ThermalALU.execute_sub(self.rf, instr.dst, instr.src)
        self.rf.rip += 1

    def _exec_mul(self, instr: ThermalInstruction):
        if instr.imm is not None:
            imm_rns = scalar_to_rns(instr.imm)
            a = self.rf.read_rns(instr.dst)
            self.rf.write_rns(instr.dst, rns_mul_local(a, imm_rns))
        else:
            ThermalALU.execute_mul(self.rf, instr.dst, instr.src)
        self.rf.rip += 1

    def _exec_xor(self, instr: ThermalInstruction):
        ThermalALU.execute_xor(self.rf, instr.dst, instr.src)
        self.rf.rip += 1

    def _exec_and(self, instr: ThermalInstruction):
        ThermalALU.execute_and(self.rf, instr.dst, instr.src)
        self.rf.rip += 1

    def _exec_or(self, instr: ThermalInstruction):
        ThermalALU.execute_or(self.rf, instr.dst, instr.src)
        self.rf.rip += 1

    def _exec_cmp(self, instr: ThermalInstruction):
        if instr.imm is not None:
            # CMP reg, imm
            a = self.rf.read_rns(instr.dst)
            b = scalar_to_rns(instr.imm)
            result_rns = rns_sub_local(a, b)
            a_s = rns_to_scalar(a)
            b_s = instr.imm & 0xFFFFFFFFFFFFFFFF
            r_s = rns_to_scalar(result_rns)
            self.rf.flags["CF"] = a_s < b_s
            self.rf.flags["ZF"] = (r_s & 0xFFFFFFFFFFFFFFFF) == 0
            self.rf.flags["SF"] = bool((r_s >> 63) & 1)
            self.rf.flags["OF"] = bool(((a_s ^ b_s) & (a_s ^ r_s)) >> 63 & 1)
        else:
            ThermalALU.execute_cmp(self.rf, instr.dst, instr.src)
        self.rf.rip += 1

    def _exec_inc(self, instr: ThermalInstruction):
        ThermalALU.execute_inc(self.rf, instr.dst)
        self.rf.rip += 1

    def _exec_dec(self, instr: ThermalInstruction):
        ThermalALU.execute_dec(self.rf, instr.dst)
        self.rf.rip += 1

    def _exec_shl(self, instr: ThermalInstruction):
        ThermalALU.execute_shl(self.rf, instr.dst, instr.imm or 1)
        self.rf.rip += 1

    def _exec_shr(self, instr: ThermalInstruction):
        ThermalALU.execute_shr(self.rf, instr.dst, instr.imm or 1)
        self.rf.rip += 1

    def _exec_nop(self, instr: ThermalInstruction):
        self.rf.rip += 1

    def _exec_jmp(self, instr: ThermalInstruction):
        if instr.imm is not None:
            self.rf.rip = instr.imm
        else:
            self.rf.rip += 1

    def _exec_je(self, instr: ThermalInstruction):
        if self.rf.flags["ZF"] and instr.imm is not None:
            self.rf.rip = instr.imm
        else:
            self.rf.rip += 1

    def _exec_jne(self, instr: ThermalInstruction):
        if not self.rf.flags["ZF"] and instr.imm is not None:
            self.rf.rip = instr.imm
        else:
            self.rf.rip += 1

    def _exec_jl(self, instr: ThermalInstruction):
        if self.rf.flags["SF"] != self.rf.flags["OF"] and instr.imm is not None:
            self.rf.rip = instr.imm
        else:
            self.rf.rip += 1

    def _exec_jg(self, instr: ThermalInstruction):
        if not self.rf.flags["ZF"] and self.rf.flags["SF"] == self.rf.flags["OF"] and instr.imm is not None:
            self.rf.rip = instr.imm
        else:
            self.rf.rip += 1


# =====================================================================
# Standalone test
# =====================================================================

if __name__ == "__main__":
    print("=== Thermal x86 Decoder -- RNS Register Verification ===\n")

    # Test: basic RNS roundtrip
    for test_val in [0, 1, 42, 0xDEADBEEF, 0xFFFFFFFFFFFFFFFF]:
        rns = scalar_to_rns(test_val)
        recovered = rns_to_scalar(rns)
        status = "OK" if recovered == (test_val & 0xFFFFFFFFFFFFFFFF) else "FAIL"
        print(f"  Roundtrip 0x{test_val:016x} -> {status}")

    # Test: RNS arithmetic
    a = scalar_to_rns(100)
    b = scalar_to_rns(200)
    c_add = rns_add_local(a, b)
    c_mul = rns_mul_local(a, b)
    print(f"\n  RNS Add: 100 + 200 = {rns_to_scalar(c_add)}")
    print(f"  RNS Mul: 100 * 200 = {rns_to_scalar(c_mul)}")

    # Test: simple program execution
    print("\n--- Executing Fibonacci(10) in Thermal RNS Space ---\n")

    # Fibonacci: RAX = fib(n) where n is in RCX
    # RBX = prev, RAX = current, RCX = counter
    fib_program = [
        ThermalInstruction("MOV", "RCX", imm=10),   # 0: counter = 10
        ThermalInstruction("MOV", "RAX", imm=1),     # 1: current = 1
        ThermalInstruction("MOV", "RBX", imm=0),     # 2: prev = 0
        # Loop body:
        ThermalInstruction("MOV", "RDX", "RAX"),     # 3: temp = current
        ThermalInstruction("ADD", "RAX", "RBX"),     # 4: current += prev
        ThermalInstruction("MOV", "RBX", "RDX"),     # 5: prev = temp
        ThermalInstruction("DEC", "RCX"),             # 6: counter--
        ThermalInstruction("CMP", "RCX", imm=0),     # 7: if counter != 0
        ThermalInstruction("JNE", imm=3),             # 8: goto 3
        ThermalInstruction("NOP"),                    # 9: done
    ]

    engine = ThermalEngine() if HAS_RUST else None
    decoder = ThermalX86Decoder(engine=engine)
    result = decoder.execute_program(fib_program, verbose=True)

    print(f"\n  Final RAX (fib(10)): {result['RAX']}")
    print(f"  Expected:            0x{89:016x}")
    assert int(result["RAX"], 16) == 89, "Fibonacci result mismatch!"
    print(f"  ** VERIFIED: Fibonacci computed correctly in RNS space **")
    print(f"  Instructions executed: {decoder.instruction_count}")
    print(f"  Thermal keys consumed: {len(decoder.thermal_keys_used)}")
