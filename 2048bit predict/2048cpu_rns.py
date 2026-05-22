"""
cpu2048_rns.py  --  2048-bit CPU Emulator via Residue Number System
====================================================================

CPU2048:          140 moduli -> ~2^4200 range  (covers 2048-bit products)

Architecture
------------
Word width:   2048 bits
Registers:    R0..R31  (R30=SP stack pointer, R31=FP frame pointer)
              IP kept as a scalar outside RNS (like RIP in the original)
RNS channels: NUM_CHANNELS = 140 independent ~30-bit residue lanes
Dynamic range: product(m_i) ~= 2^4200  (strictly > 2^4096, verified at import)

ISA (RISC-style, 3-register encoding)
--------------------------------------
Data:      MOV  LOAD  STORE  PUSH  POP
Arith:     ADD  SUB  MUL  DIV  MOD  NEG
Logic:     AND  OR   XOR  NOT  SHL  SHR
Crypto:    ADDMOD  MULMOD  POWMOD  INVMOD  GCD
Compare:   CMP  TEST
Flow:      JMP  JE  JNE  JL  JG  JLE  JGE  CALL  RET
IO:        IN   OUT  memory-mapped LOAD/STORE device hooks
System:    VEC  INT  IRET  EI  DI
Misc:      NOP  HALT  PRINT

Instruction encoding:  Instr(op, dst, src1, src2, src3, imm)
  2-op register:  ADD Rd, Ra, Rb       →  Instr("ADD", "R0","R1","R2")
  immediate:      ADD Rd, Ra, #k       →  Instr("ADD", "R0","R1", imm=k)
  4-op crypto:    POWMOD Rd, Ra, Rb, Rm →  Instr("POWMOD","R0","R1","R2","R3")
  jump:           JMP #addr            →  Instr("JMP", imm=addr)

Arithmetic model
----------------
ADD/SUB/MUL:  RNS channel law plus projection into Z/(2^2048)Z
SHL:          RNS multiply by 2^n  (exact when result < 2^2100)
AND/OR/XOR/NOT/SHR/DIV/MOD:  reconstruct via CRT → operate → re-project
  (these are not ring homomorphisms; exact, just more expensive)
POWMOD/MULMOD/ADDMOD:  Python bigint (arbitrary precision, exact)

MUL overflow note
-----------------
Two 2048-bit operands can produce a 4096-bit product.  The RNS product
space is ~2^4200, so MUL reconstructs the full product exactly and then
projects the result into the CPU word ring Z/(2^2048)Z.

Connection to VL
------------------------------
Registers in RNS are the natural σ_f column-law encoding: each residue
channel is an independent AR(1) lane.  CRT reconstruction is the
codon-chain address resolution step.  The Feistel thermal-key hook
(ThermalX86Decoder) can be wired in here identically -- just pass a
`thermal_key_fn` to CPU2048; it modulates the ADD/SUB result before
writeback
"""

import math
import random
import re
import secrets
import struct
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Any, Tuple

# ====================================================================
# Primality test
# Deterministic for n < 3,317,044,064,679,887,385,961,981 (> 2^81)
# via fixed witness set [2,3,5,7,11,13,17,19,23,29,31,37].
# All our candidate moduli are < 2^31, well within that bound.
# ====================================================================

_MR_WITNESSES = [2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37]


def _is_prime(n: int) -> bool:
    if n < 2:
        return False
    for p in _MR_WITNESSES:
        if n == p:
            return True
        if n % p == 0:
            return False
    r, d = 0, n - 1
    while d % 2 == 0:
        r += 1
        d //= 2
    for a in _MR_WITNESSES:
        if a >= n:
            continue
        x = pow(a, d, n)
        if x == 1 or x == n - 1:
            continue
        for _ in range(r - 1):
            x = x * x % n
            if x == n - 1:
                break
        else:
            return False
    return True


def _generate_moduli(count: int, start: int) -> List[int]:
    """
    Return the first `count` primes >= `start`, in ascending order.
    We step through odd candidates only (start is adjusted upward to odd).
    """
    primes: List[int] = []
    c = start | 1  # round up to odd
    while len(primes) < count:
        if _is_prime(c):
            primes.append(c)
        c += 2
    return primes


# ====================================================================
# RNS Configuration
# ====================================================================

WORD_BITS    = 2048
WORD_MODULUS = 1 << WORD_BITS
WORD_MASK    = WORD_MODULUS - 1
PRODUCT_BITS = 2 * WORD_BITS
NUM_CHANNELS = 140   # 140 primes x ~30 bits ~= 2^4200 > 2^4096

# Generate primes starting just above 2^30 = 1_073_741_824.
# Each prime is between 2^30 and ~2^31.  Their product is ~2^4200.
# Math: M = product_i m_i must exceed (2^2048 - 1)^2 so a full-width
# multiply can be reconstructed exactly before projection into Z/(2^2048)Z.
RNS_MODULI: List[int] = _generate_moduli(NUM_CHANNELS, 1_073_741_825)

# ---- Module-load invariant checks (fail fast if misconfigured) ----
_MODULI_PRODUCT = 1
for _m in RNS_MODULI:
    _MODULI_PRODUCT *= _m

assert _MODULI_PRODUCT > (1 << PRODUCT_BITS), (
    f"RNS product is only {_MODULI_PRODUCT.bit_length()} bits — "
    f"must exceed {PRODUCT_BITS}. Increase NUM_CHANNELS."
)
assert len(set(RNS_MODULI)) == NUM_CHANNELS, "Duplicate RNS moduli — generation error"
assert all(_is_prime(m) for m in RNS_MODULI), "Non-prime modulus detected"
del _m   # clean up loop variable


# ====================================================================
# RNS Core Arithmetic
# ====================================================================

def to_rns(value: int) -> List[int]:
    """
    Project a 2048-bit scalar into RNS space.

    Math:
        pi_W(X) = X mod W, where W = 2^2048
        RNS(X) = (pi_W(X) mod m_0, ..., pi_W(X) mod m_{k-1})

    The CPU word ring is Z/WZ.  The CRT product M = product_i m_i is
    only a coordinate chart, not the semantic overflow modulus.
    """
    v = int(value) & WORD_MASK
    return [v % m for m in RNS_MODULI]


def _crt_raw(residues: List[int]) -> int:
    """
    Reconstruct the raw CRT coordinate in Z/MZ using Garner's algorithm.

    Math:
        Given r_i = X mod m_i and pairwise-coprime m_i,
        CRT gives the unique X in [0, M), M = product_i m_i.

    Garner mixed-radix identity:
        x = r_0
        product = m_0
        for i = 1..k-1:
            diff  = (r_i - x) mod m_i
            inv   = product^(-1) mod m_i
            coeff = diff * inv mod m_i
            x     = x + coeff * product
            product *= m_i
    """
    if len(residues) != NUM_CHANNELS:
        raise ValueError(
            f"Expected {NUM_CHANNELS} RNS residues, got {len(residues)}"
        )
    x = int(residues[0]) % RNS_MODULI[0]
    product = RNS_MODULI[0]
    for i in range(1, NUM_CHANNELS):
        mi    = RNS_MODULI[i]
        diff  = (int(residues[i]) - x % mi) % mi
        inv   = pow(product % mi, mi - 2, mi)   # Fermat's little theorem
        coeff = diff * inv % mi
        x     = x + coeff * product
        product *= mi
    return x


def from_rns(residues: List[int]) -> int:
    """
    Reconstruct a CPU word from RNS residues.

    Math:
        CRT(residues) = X mod M
        CPU_word(X)   = X mod 2^2048 = X & (2^2048 - 1)

    This final projection is the semantic word-ring projection.  It is
    deliberately distinct from the CRT coordinate modulus M.
    """
    x = _crt_raw(residues)
    return x & WORD_MASK


def rns_add(a: List[int], b: List[int]) -> List[int]:
    """
    Add two canonical CPU words in RNS coordinates.

    Math:
        raw_i = (a_i + b_i) mod m_i
        raw   = CRT(raw_i) = A + B, because 0 <= A+B < 2^2049 < M
        out   = raw mod 2^2048

    The channel step is carry-free; the final projection restores the
    CPU word-ring invariant reg == RNS(from_RNS(reg)).
    """
    raw_residues = [(a[i] + b[i]) % RNS_MODULI[i] for i in range(NUM_CHANNELS)]
    raw = _crt_raw(raw_residues)
    return raw_residues if raw <= WORD_MASK else to_rns(raw)


def rns_sub(a: List[int], b: List[int]) -> List[int]:
    """
    Subtract two canonical CPU words in RNS coordinates.

    Math:
        raw_i = (a_i - b_i) mod m_i
        raw   = CRT(raw_i) = (A - B) mod M

    Since A,B in [0,2^2048), A-B lies in (-2^2048,2^2048).  Therefore:
        if raw <= 2^2048-1:         A >= B and out = raw
        if raw >= M-(2^2048-1):     A <  B and out = raw - M mod 2^2048

    Any value in the gap contradicts the canonical-word precondition and
    is reported instead of silently manufacturing a fake CPU result.
    """
    raw_residues = [
        (a[i] - b[i] + RNS_MODULI[i]) % RNS_MODULI[i]
        for i in range(NUM_CHANNELS)
    ]
    raw = _crt_raw(raw_residues)
    if raw <= WORD_MASK:
        return raw_residues
    if raw >= _MODULI_PRODUCT - WORD_MASK:
        return to_rns((raw - _MODULI_PRODUCT) & WORD_MASK)
    raise ArithmeticError(
        "RNS subtraction produced a CRT value outside the signed 2048-bit band"
    )


def rns_mul(a: List[int], b: List[int]) -> List[int]:
    """
    Multiply two canonical CPU words in RNS coordinates.

    Math:
        raw_i = (a_i * b_i) mod m_i
        raw   = CRT(raw_i) = A*B, because 0 <= A*B < 2^4096 < M
        out   = raw mod 2^2048

    The widened CRT product is what makes the low 2048-bit product exact.
    """
    raw_residues = [(a[i] * b[i]) % RNS_MODULI[i] for i in range(NUM_CHANNELS)]
    raw = _crt_raw(raw_residues)
    return raw_residues if raw <= WORD_MASK else to_rns(raw)


def rns_neg(a: List[int]) -> List[int]:
    """
    Additive inverse in the CPU word ring.

    Math:
        -A in Z/(2^2048)Z is (0 - A) mod 2^2048.
    """
    return rns_sub(rns_zero(), a)


def rns_zero() -> List[int]:
    """Math: additive identity 0 in Z/(2^2048)Z, projected to every m_i."""
    return [0] * NUM_CHANNELS


def rns_one() -> List[int]:
    """Math: multiplicative identity 1 in Z/(2^2048)Z, projected to every m_i."""
    return [1] * NUM_CHANNELS


# ====================================================================
# Register File
# ====================================================================

NUM_REGS = 32
GP_REGS  = [f"R{i}" for i in range(NUM_REGS)]
REG_SP   = "R30"    # stack pointer alias
REG_FP   = "R31"    # frame pointer alias

# Initial SP value (high memory, descending stack)
_SP_INIT = 0xFFFF


class RegisterFile2048:
    """
    32 × 2048-bit registers stored as NUM_CHANNELS-element RNS vectors.

    R0..R29  general-purpose
    R30 (SP) stack pointer   (scalar meaning: byte/word address)
    R31 (FP) frame pointer
    IP       instruction pointer  (kept as plain Python int, like RIP in original)
    FLAGS    ZF, SF, CF, OF  (topological booleans, cannot be RNS-encoded)

    Invariant:
        ∀ reg:  reg.rns == to_rns(from_rns(reg.rns))
        (maintains RNS consistency through all writes)
    """

    def __init__(self):
        self.regs: Dict[str, List[int]] = {r: rns_zero() for r in GP_REGS}
        self.regs[REG_SP] = to_rns(_SP_INIT)
        self.ip: int = 0
        self.flags: Dict[str, bool] = {
            "ZF": False, "SF": False, "CF": False, "OF": False
        }
        self.halted: bool = False

    # -- RNS-level access (no CRT cost) --
    def r(self, name: str) -> List[int]:
        return self.regs[name]

    def w(self, name: str, val: List[int]):
        self.regs[name] = val

    # -- Scalar-level access (CRT reconstruction on read) --
    def rs(self, name: str) -> int:
        return from_rns(self.regs[name])

    def ws(self, name: str, val: int):
        self.regs[name] = to_rns(int(val) & WORD_MASK)

    # -- Flag update --
    def set_flags(self, result: int, a: int = 0, b: int = 0, op: str = ""):
        r = result & WORD_MASK
        self.flags["ZF"] = r == 0
        self.flags["SF"] = bool((r >> (WORD_BITS - 1)) & 1)
        if op == "add":
            self.flags["CF"] = (a + b) > WORD_MASK
            # Signed overflow: both inputs same sign, result different sign
            self.flags["OF"] = bool(((~(a ^ b)) & (a ^ r)) >> (WORD_BITS - 1) & 1)
        elif op == "sub":
            self.flags["CF"] = a < b   # unsigned borrow
            self.flags["OF"] = bool(((a ^ b) & (a ^ r)) >> (WORD_BITS - 1) & 1)
        else:
            self.flags["CF"] = False
            self.flags["OF"] = False

    def snapshot(self) -> Dict[str, int]:
        """Return all registers as scalars (involves CRT for each)."""
        return {name: self.rs(name) for name in GP_REGS}


# ====================================================================
# Instruction
# ====================================================================

@dataclass
class Instr:
    """
    One decoded instruction for the 2048-bit CPU.

    Encoding:
        Instr(op, dst, src1)                    MOV R0, R1
        Instr(op, dst, imm=v)                   MOV R0, #42
        Instr(op, dst, src1, src2)              ADD R0, R1, R2
        Instr(op, dst, src1, src2, src3)        POWMOD R0, R1, R2, R3
        Instr(op, imm=addr)                     JMP #10

    For CMP / TEST:  dst=first operand, src1=second operand (nothing written to dst).
    For STORE:       dst=register being stored, src1=address register.
    """
    op:   str
    dst:  str = ""
    src1: str = ""
    src2: str = ""
    src3: str = ""
    imm:  Optional[int] = None

    def __repr__(self) -> str:
        parts = [self.op]
        for f in (self.dst, self.src1, self.src2, self.src3):
            if f:
                parts.append(f)
        if self.imm is not None:
            v = self.imm
            parts.append(f"#{v}" if v < 65536 else f"#0x{v:x}")
        return " ".join(parts)


# ====================================================================
# Assembly and Bytecode Boundary
# ====================================================================

_CPU2048_MAGIC = b"C2048RNS"
_CPU2048_BYTECODE_VERSION = 1

_OPCODES = [
    "NOP", "HALT", "PRINT",
    "MOV", "LOAD", "STORE", "PUSH", "POP",
    "ADD", "SUB", "MUL", "DIV", "UDIV", "MOD", "NEG",
    "ADD64", "SUB64", "MUL64",
    "AND", "OR", "XOR", "NOT", "SHL", "SHR",
    "AND64", "OR64", "XOR64", "SHL64", "SHR64",
    "ADDMOD", "MULMOD", "POWMOD", "INVMOD", "GCD",
    "CMP", "CMP64", "TEST",
    "JMP", "JE", "JNE", "JL", "JG", "JLE", "JGE", "JB", "JAE", "JA",
    "CALL", "RET",
    "IN", "OUT", "VEC", "INT", "IRET", "EI", "DI", "USER", "KERNEL",
]
OPCODE_TO_ID = {op: idx for idx, op in enumerate(_OPCODES)}
ID_TO_OPCODE = {idx: op for op, idx in OPCODE_TO_ID.items()}
_REG_TO_ID = {name: idx for idx, name in enumerate(GP_REGS)}
_REG_TO_ID.update({"SP": _REG_TO_ID[REG_SP], "FP": _REG_TO_ID[REG_FP]})
_ID_TO_REG = {idx: name for idx, name in enumerate(GP_REGS)}
_NO_REG = 0xFF


def _strip_asm_comment(line: str) -> str:
    """
    Remove assembly comments while preserving code before them.

    Grammar math:
        line = code (';' comment | '//' comment | epsilon)
        strip(line) = code.
    """
    semi = line.find(";")
    slash = line.find("//")
    cuts = [idx for idx in (semi, slash) if idx >= 0]
    return line[:min(cuts)].strip() if cuts else line.strip()


def _split_operands(text: str) -> List[str]:
    """
    Split comma-separated operands outside memory brackets.

    Grammar math:
        operands = atom (',' atom)*, bracket_depth in {0,1}.
        A comma is a separator iff bracket_depth = 0.
    """
    operands: List[str] = []
    start = 0
    depth = 0
    for idx, ch in enumerate(text):
        if ch == "[":
            depth += 1
        elif ch == "]":
            depth -= 1
            if depth < 0:
                raise ValueError(f"Unbalanced memory operand: {text!r}")
        elif ch == "," and depth == 0:
            operands.append(text[start:idx].strip())
            start = idx + 1
    if depth != 0:
        raise ValueError(f"Unbalanced memory operand: {text!r}")
    tail = text[start:].strip()
    if tail:
        operands.append(tail)
    return operands


def _parse_register(token: str) -> str:
    """
    Parse a register token into the canonical R0..R31 name.

    Math:
        register_id: {R0,...,R31,SP,FP} -> {0,...,31};
        canonical(token) = R_register_id(token).
    """
    name = token.strip().upper()
    if name not in _REG_TO_ID:
        raise ValueError(f"Unknown register {token!r}")
    return _ID_TO_REG[_REG_TO_ID[name]]


def _parse_int_literal(token: str) -> int:
    """
    Parse decimal, binary, octal, or hexadecimal integer syntax.

    Math:
        int(token, 0) evaluates sum_i digit_i * base^i for base inferred
        from the prefix; the CPU later projects immediates mod 2^2048.
    """
    text = token.strip()
    if text.startswith("#"):
        text = text[1:].strip()
    if not text:
        raise ValueError("Empty immediate literal")
    return int(text.replace("_", ""), 0)


def _resolve_immediate(token: str, labels: Dict[str, int]) -> int:
    """
    Resolve an immediate token or label to an integer.

    Math:
        address(label) = instruction index in the first-pass map L.
        imm(token) = L[token] if token in L else integer(token).
    """
    text = token.strip()
    if text.startswith("#"):
        text = text[1:].strip()
    key = text.upper()
    if key in labels:
        return labels[key]
    return _parse_int_literal(text)


def _parse_memory_operand(token: str, labels: Dict[str, int]) -> Tuple[str, int]:
    """
    Parse [base +/- offset] memory operands.

    Grammar math:
        mem = '[' reg (('+'|'-') imm)? ']'
        address = value(reg) + signed_offset mod 2^2048.
    """
    text = token.strip()
    if not (text.startswith("[") and text.endswith("]")):
        raise ValueError(f"Expected memory operand [R + #off], got {token!r}")
    inner = text[1:-1].strip()
    match = re.fullmatch(r"([A-Za-z][A-Za-z0-9]*)(?:\s*([+-])\s*(#?[-+]?(?:0[xX][0-9A-Fa-f_]+|0[bB][01_]+|0[oO][0-7_]+|\d[\d_]*|[A-Za-z_][A-Za-z0-9_]*)))?", inner)
    if not match:
        raise ValueError(f"Invalid memory operand {token!r}")
    base = _parse_register(match.group(1))
    if match.group(2) is None:
        return base, 0
    offset = _resolve_immediate(match.group(3), labels)
    return base, offset if match.group(2) == "+" else -offset


def _as_src_or_imm(token: str, labels: Dict[str, int]) -> Tuple[str, Optional[int]]:
    """
    Classify an operand as either a register source or an immediate value.

    Grammar math:
        operand in Registers -> (reg, None)
        operand in Literals union Labels -> ("", value)
    """
    text = token.strip()
    upper = text.upper()
    if upper in _REG_TO_ID:
        return _parse_register(text), None
    return "", _resolve_immediate(text, labels)


def _parse_instruction_line(line: str, labels: Dict[str, int]) -> Instr:
    """
    Parse one assembly instruction into an Instr object.

    Grammar math:
        instruction = opcode operands;
        the parser maps each opcode family onto Instr(op,dst,src1,src2,src3,imm)
        so execution is a homomorphism from assembly syntax to CPU state updates.
    """
    text = _strip_asm_comment(line)
    if not text:
        raise ValueError("Cannot parse an empty instruction line")
    parts = text.split(None, 1)
    op = parts[0].upper()
    operands = _split_operands(parts[1]) if len(parts) > 1 else []

    if op not in OPCODE_TO_ID:
        raise ValueError(f"Unknown opcode {op!r}")

    if op in {"NOP", "HALT", "RET", "IRET", "EI", "DI", "USER", "KERNEL"}:
        if operands:
            raise ValueError(f"{op} takes no operands")
        return Instr(op)

    if op in {"JMP", "JE", "JNE", "JL", "JG", "JLE", "JGE", "JB", "JAE", "JA", "CALL"}:
        if len(operands) != 1:
            raise ValueError(f"{op} takes one target operand")
        return Instr(op, imm=_resolve_immediate(operands[0], labels))

    if op in {"PRINT", "PUSH", "POP"}:
        if len(operands) != 1:
            raise ValueError(f"{op} takes one register operand")
        return Instr(op, _parse_register(operands[0]))

    if op == "INT":
        if len(operands) != 1:
            raise ValueError("INT takes one vector operand")
        vector_reg, imm = _as_src_or_imm(operands[0], labels)
        return Instr(op, dst=vector_reg, imm=imm)

    if op == "IN":
        if len(operands) != 2:
            raise ValueError("IN takes dst, port")
        dst = _parse_register(operands[0])
        port_reg, imm = _as_src_or_imm(operands[1], labels)
        return Instr(op, dst, src1=port_reg, imm=imm)

    if op == "OUT":
        if len(operands) != 2:
            raise ValueError("OUT takes port, src")
        port_reg, imm = _as_src_or_imm(operands[0], labels)
        src = _parse_register(operands[1])
        return Instr(op, src, src1=port_reg, imm=imm)

    if op == "VEC":
        if len(operands) != 2:
            raise ValueError("VEC takes vector_reg, target_reg")
        return Instr(op, _parse_register(operands[0]), _parse_register(operands[1]))

    if op == "MOV":
        if len(operands) != 2:
            raise ValueError("MOV takes dst, src")
        dst = _parse_register(operands[0])
        src, imm = _as_src_or_imm(operands[1], labels)
        return Instr(op, dst, src1=src, imm=imm)

    if op == "LOAD":
        if len(operands) != 2:
            raise ValueError("LOAD takes dst, [base +/- offset]")
        dst = _parse_register(operands[0])
        base, offset = _parse_memory_operand(operands[1], labels)
        return Instr(op, dst, src1=base, imm=offset if offset else None)

    if op == "STORE":
        if len(operands) != 2:
            raise ValueError("STORE takes src, [base +/- offset]")
        src = _parse_register(operands[0])
        base, offset = _parse_memory_operand(operands[1], labels)
        return Instr(op, src, src1=base, imm=offset if offset else None)

    if op in {"NEG", "NOT"}:
        if len(operands) != 2:
            raise ValueError(f"{op} takes dst, src")
        return Instr(op, _parse_register(operands[0]), _parse_register(operands[1]))

    if op in {"CMP", "TEST"}:
        if len(operands) != 2:
            raise ValueError(f"{op} takes lhs, rhs")
        lhs = _parse_register(operands[0])
        rhs, imm = _as_src_or_imm(operands[1], labels)
        return Instr(op, lhs, src1=rhs, imm=imm)

    if op in {
        "ADD", "SUB", "MUL", "DIV", "UDIV", "MOD",
        "ADD64", "SUB64", "MUL64",
        "AND", "OR", "XOR", "SHL", "SHR",
        "AND64", "OR64", "XOR64", "SHL64", "SHR64",
        "GCD",
    }:
        if len(operands) != 3:
            raise ValueError(f"{op} takes dst, src1, src2")
        dst = _parse_register(operands[0])
        src1 = _parse_register(operands[1])
        src2, imm = _as_src_or_imm(operands[2], labels)
        return Instr(op, dst, src1, src2=src2, imm=imm)

    if op == "CMP64":
        if len(operands) != 2:
            raise ValueError("CMP64 takes lhs, rhs")
        lhs = _parse_register(operands[0])
        rhs, imm = _as_src_or_imm(operands[1], labels)
        return Instr(op, lhs, src1=rhs, imm=imm)

    if op in {"ADDMOD", "MULMOD", "POWMOD"}:
        if len(operands) != 4:
            raise ValueError(f"{op} takes dst, src1, src2, modulus")
        return Instr(
            op,
            _parse_register(operands[0]),
            _parse_register(operands[1]),
            _parse_register(operands[2]),
            _parse_register(operands[3]),
        )

    if op == "INVMOD":
        if len(operands) != 3:
            raise ValueError("INVMOD takes dst, src, modulus")
        dst = _parse_register(operands[0])
        src = _parse_register(operands[1])
        mod_reg, imm = _as_src_or_imm(operands[2], labels)
        return Instr(op, dst, src, src2=mod_reg, imm=imm)

    raise ValueError(f"Opcode {op!r} is known but has no parser rule")


def assemble_program(source: str) -> List[Instr]:
    """
    Assemble CPU2048 text into Instr objects with label resolution.

    Two-pass assembler math:
        Pass 1 builds L: label -> instruction_index.
        Pass 2 maps each instruction line s_i to Instr_i using L.
    """
    labels: Dict[str, int] = {}
    lines: List[str] = []
    pc = 0

    for raw in source.splitlines():
        line = _strip_asm_comment(raw)
        while line and ":" in line:
            label, rest = line.split(":", 1)
            name = label.strip().upper()
            if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name):
                break
            if name in labels:
                raise ValueError(f"Duplicate label {label!r}")
            labels[name] = pc
            line = rest.strip()
        if line:
            lines.append(line)
            pc += 1

    return [_parse_instruction_line(line, labels) for line in lines]


def _reg_id(name: str) -> int:
    """
    Encode a register name as an 8-bit field.

    Math:
        id: {R0,...,R31,""} -> {0,...,31,255}.
    """
    if not name:
        return _NO_REG
    return _REG_TO_ID[_parse_register(name)]


def _reg_name(reg_id: int) -> str:
    """
    Decode an 8-bit register field.

    Math:
        id^(-1)(255) = "", id^(-1)(n) = Rn for 0 <= n < 32.
    """
    if reg_id == _NO_REG:
        return ""
    if reg_id not in _ID_TO_REG:
        raise ValueError(f"Invalid register id {reg_id}")
    return _ID_TO_REG[reg_id]


def encode_instruction(instr: Instr) -> bytes:
    """
    Encode one instruction into CPU2048 binary bytecode.

    Byte layout math:
        packet = opcode u8 || dst u8 || src1 u8 || src2 u8 || src3 u8
                 || sign u8 || imm_len u16 || abs(imm)_bytes.
        sign is 0 for no imm, 1 for imm >= 0, 2 for imm < 0.
    """
    op = instr.op.upper()
    if op not in OPCODE_TO_ID:
        raise ValueError(f"Unknown opcode {instr.op!r}")
    regs = [_reg_id(instr.dst), _reg_id(instr.src1), _reg_id(instr.src2), _reg_id(instr.src3)]
    sign = 0
    imm_bytes = b""
    if instr.imm is not None:
        imm = int(instr.imm)
        sign = 2 if imm < 0 else 1
        magnitude = abs(imm)
        width = max(1, (magnitude.bit_length() + 7) // 8)
        if width > 256:
            raise ValueError("CPU2048 bytecode immediates are limited to 2048 bits")
        imm_bytes = magnitude.to_bytes(width, "big")
    header = struct.pack(">BBBBBBH", OPCODE_TO_ID[op], regs[0], regs[1], regs[2], regs[3], sign, len(imm_bytes))
    return header + imm_bytes


def decode_instruction(data: bytes, offset: int = 0) -> Tuple[Instr, int]:
    """
    Decode one bytecode packet.

    Math:
        decode is the inverse map of encode_instruction over the packet
        domain: decode(encode(i),0) = (i, len(encode(i))).
    """
    header_size = struct.calcsize(">BBBBBBH")
    if offset + header_size > len(data):
        raise ValueError("Truncated CPU2048 instruction header")
    op_id, dst, src1, src2, src3, sign, imm_len = struct.unpack_from(">BBBBBBH", data, offset)
    offset += header_size
    if offset + imm_len > len(data):
        raise ValueError("Truncated CPU2048 immediate payload")
    if op_id not in ID_TO_OPCODE:
        raise ValueError(f"Invalid opcode id {op_id}")
    if sign not in (0, 1, 2):
        raise ValueError(f"Invalid immediate sign field {sign}")
    imm: Optional[int] = None
    if sign:
        magnitude = int.from_bytes(data[offset:offset + imm_len], "big") if imm_len else 0
        imm = -magnitude if sign == 2 else magnitude
    elif imm_len:
        raise ValueError("Immediate length present with sign=0")
    offset += imm_len
    return Instr(
        ID_TO_OPCODE[op_id],
        _reg_name(dst),
        _reg_name(src1),
        _reg_name(src2),
        _reg_name(src3),
        imm,
    ), offset


def encode_program(program: List[Instr]) -> bytes:
    """
    Encode a whole program with a magic/version/count header.

    Math:
        bytecode = magic || version || count || concat_i encode(Instr_i).
        count = |program| gives a finite decode boundary.
    """
    if len(program) > 0xFFFFFFFF:
        raise ValueError("Program too large for CPU2048 bytecode count field")
    body = b"".join(encode_instruction(instr) for instr in program)
    return _CPU2048_MAGIC + struct.pack(">BI", _CPU2048_BYTECODE_VERSION, len(program)) + body


def decode_program(bytecode: bytes) -> List[Instr]:
    """
    Decode CPU2048 bytecode into instructions.

    Math:
        decode_program(encode_program(P)) = P when all instruction packets
        are valid and the consumed byte count equals len(bytecode).
    """
    header_len = len(_CPU2048_MAGIC) + struct.calcsize(">BI")
    if len(bytecode) < header_len:
        raise ValueError("Truncated CPU2048 program header")
    if bytecode[:len(_CPU2048_MAGIC)] != _CPU2048_MAGIC:
        raise ValueError("Bad CPU2048 bytecode magic")
    version, count = struct.unpack_from(">BI", bytecode, len(_CPU2048_MAGIC))
    if version != _CPU2048_BYTECODE_VERSION:
        raise ValueError(f"Unsupported CPU2048 bytecode version {version}")
    offset = header_len
    program: List[Instr] = []
    for _ in range(count):
        instr, offset = decode_instruction(bytecode, offset)
        program.append(instr)
    if offset != len(bytecode):
        raise ValueError("Trailing bytes after CPU2048 program")
    return program


def _fmt_imm(value: int) -> str:
    """
    Format an immediate as assembly syntax.

    Math:
        text(value) is an injective decimal representation with prefix '#',
        so parse(text(value)) = value.
    """
    return f"#{int(value)}"


def _fmt_mem(base: str, offset: Optional[int]) -> str:
    """
    Format an address expression [base +/- offset].

    Math:
        address = base + offset mod 2^2048; offset=0 is the identity term.
    """
    off = int(offset or 0)
    if off == 0:
        return f"[{base}]"
    sign = "+" if off >= 0 else "-"
    return f"[{base} {sign} #{abs(off)}]"


def format_instruction(instr: Instr) -> str:
    """
    Render one instruction as parseable CPU2048 assembly.

    Math:
        parse(format(i)) = i for the supported instruction algebra, modulo
        canonical register aliases SP=R30 and FP=R31.
    """
    op = instr.op.upper()
    if op in {"NOP", "HALT", "RET", "IRET", "EI", "DI", "USER", "KERNEL"}:
        return op
    if op in {"JMP", "JE", "JNE", "JL", "JG", "JLE", "JGE", "JB", "JAE", "JA", "CALL"}:
        return f"{op} {_fmt_imm(instr.imm or 0)}"
    if op in {"PRINT", "PUSH", "POP"}:
        return f"{op} {instr.dst}"
    if op == "INT":
        target = _fmt_imm(instr.imm) if instr.imm is not None else instr.dst
        return f"{op} {target}"
    if op == "IN":
        port = _fmt_imm(instr.imm) if instr.imm is not None else instr.src1
        return f"{op} {instr.dst}, {port}"
    if op == "OUT":
        port = _fmt_imm(instr.imm) if instr.imm is not None else instr.src1
        return f"{op} {port}, {instr.dst}"
    if op == "VEC":
        return f"{op} {instr.dst}, {instr.src1}"
    if op == "MOV":
        rhs = _fmt_imm(instr.imm) if instr.imm is not None else instr.src1
        return f"{op} {instr.dst}, {rhs}"
    if op == "LOAD":
        return f"{op} {instr.dst}, {_fmt_mem(instr.src1, instr.imm)}"
    if op == "STORE":
        return f"{op} {instr.dst}, {_fmt_mem(instr.src1, instr.imm)}"
    if op in {"NEG", "NOT"}:
        return f"{op} {instr.dst}, {instr.src1}"
    if op in {"CMP", "CMP64", "TEST"}:
        rhs = _fmt_imm(instr.imm) if instr.imm is not None else instr.src1
        return f"{op} {instr.dst}, {rhs}"
    if op in {
        "ADD", "SUB", "MUL", "DIV", "UDIV", "MOD",
        "ADD64", "SUB64", "MUL64",
        "AND", "OR", "XOR", "SHL", "SHR",
        "AND64", "OR64", "XOR64", "SHL64", "SHR64",
        "GCD",
    }:
        rhs = _fmt_imm(instr.imm) if instr.imm is not None else instr.src2
        return f"{op} {instr.dst}, {instr.src1}, {rhs}"
    if op in {"ADDMOD", "MULMOD", "POWMOD"}:
        return f"{op} {instr.dst}, {instr.src1}, {instr.src2}, {instr.src3}"
    if op == "INVMOD":
        rhs = _fmt_imm(instr.imm) if instr.imm is not None else instr.src2
        return f"{op} {instr.dst}, {instr.src1}, {rhs}"
    raise ValueError(f"Cannot format unknown opcode {instr.op!r}")


def disassemble_program(program: List[Instr]) -> str:
    """
    Render instructions as parseable assembly.

    Math:
        disassemble is a right inverse for assembly over label-free code:
        assemble_program(disassemble_program(P)) = P.
    """
    return "\n".join(format_instruction(instr) for instr in program)


# ====================================================================
# Thermal x86 Semantic Bridge
# ====================================================================

THERMAL_X86_REGS = [
    "RAX", "RCX", "RDX", "RBX", "RSP", "RBP", "RSI", "RDI",
    "R8", "R9", "R10", "R11", "R12", "R13", "R14", "R15",
]
THERMAL_X86_WORD_MASK = (1 << 64) - 1
THERMAL_X86_TO_CPU2048_REG = {
    name: GP_REGS[idx] for idx, name in enumerate(THERMAL_X86_REGS)
}
CPU2048_TO_THERMAL_X86_REG = {
    cpu_reg: x86_reg for x86_reg, cpu_reg in THERMAL_X86_TO_CPU2048_REG.items()
}


def thermal_x86_register_to_cpu2048(name: str) -> str:
    """
    Embed one thermal x86 register into the CPU2048 register space.

    Geometry/math:
        e: {RAX,...,R15} -> {R0,...,R15} is an injective coordinate map.
        The x86 state space (Z/2^64Z)^16 sits inside CPU2048 as the
        low-word submanifold of (Z/2^2048Z)^32.
    """
    reg = str(name).upper()
    if reg not in THERMAL_X86_TO_CPU2048_REG:
        raise ValueError(f"Unsupported thermal x86 register {name!r}")
    return THERMAL_X86_TO_CPU2048_REG[reg]


def _thermal_src_to_cpu2048(src: str) -> str:
    """
    Map an optional thermal source register to CPU2048 syntax.

    Math:
        src="" is the zero operand absence; otherwise src is mapped by
        the embedding e from thermal_x86_register_to_cpu2048.
    """
    return thermal_x86_register_to_cpu2048(src) if src else ""


def translate_thermal_instruction(instr: Any) -> Instr:
    """
    Translate one semantic ThermalInstruction into one CPU2048 instruction.

    Translation law:
        MOV embeds pi_64(x) into Z/(2^2048)Z.
        Arithmetic and bitwise x86 ops map to CPU2048 *64 opcodes, which
        compute in Z/(2^64)Z and update flags from bit 63.
        Jcc reads those hosted 64-bit flags.
    """
    op = str(getattr(instr, "mnemonic")).upper()
    dst_raw = str(getattr(instr, "dst", "") or "").upper()
    src_raw = str(getattr(instr, "src", "") or "").upper()
    imm = getattr(instr, "imm", None)

    if op == "IMUL":
        op = "MUL"

    if op in {"NOP"}:
        return Instr("NOP")

    if op in {"JMP", "JE", "JNE", "JL", "JG"}:
        if imm is None:
            raise ValueError(f"Thermal x86 {op} requires an immediate target")
        return Instr(op, imm=int(imm))

    if op == "MOV":
        dst = thermal_x86_register_to_cpu2048(dst_raw)
        if imm is not None:
            return Instr("MOV", dst, imm=int(imm) & THERMAL_X86_WORD_MASK)
        return Instr("MOV", dst, _thermal_src_to_cpu2048(src_raw))

    if op in {"ADD", "SUB", "MUL", "XOR", "AND", "OR"}:
        dst = thermal_x86_register_to_cpu2048(dst_raw)
        cpu_op = f"{op}64"
        if imm is not None:
            return Instr(cpu_op, dst, dst, imm=int(imm) & THERMAL_X86_WORD_MASK)
        return Instr(cpu_op, dst, dst, _thermal_src_to_cpu2048(src_raw))

    if op == "CMP":
        dst = thermal_x86_register_to_cpu2048(dst_raw)
        if imm is not None:
            return Instr("CMP64", dst, imm=int(imm) & THERMAL_X86_WORD_MASK)
        return Instr("CMP64", dst, _thermal_src_to_cpu2048(src_raw))

    if op == "INC":
        dst = thermal_x86_register_to_cpu2048(dst_raw)
        return Instr("ADD64", dst, dst, imm=1)

    if op == "DEC":
        dst = thermal_x86_register_to_cpu2048(dst_raw)
        return Instr("SUB64", dst, dst, imm=1)

    if op in {"SHL", "SHR"}:
        dst = thermal_x86_register_to_cpu2048(dst_raw)
        count = int(imm) if imm is not None else 1
        return Instr(f"{op}64", dst, dst, imm=count & 63)

    raise ValueError(f"Cannot translate thermal x86 opcode {op!r} to CPU2048")


def translate_thermal_program(program: List[Any]) -> List[Instr]:
    """
    Translate a semantic thermal x86 program into CPU2048 instructions.

    Math:
        T(P) = [T(p_0),...,T(p_n)] and execution follows
        gamma_CPU(t) = e(gamma_x86(t)) on the embedded coordinate axes.
    """
    return [translate_thermal_instruction(instr) for instr in program]


def cpu2048_snapshot_to_thermal_hex(snapshot: Dict[str, int]) -> Dict[str, str]:
    """
    Project a CPU2048 snapshot back to thermal x86 hex registers.

    Math:
        pi_64(x) = x mod 2^64.  For each x86 register r,
        out[r] = pi_64(snapshot[e(r)]).
    """
    return {
        x86_reg: f"0x{(int(snapshot[cpu_reg]) & THERMAL_X86_WORD_MASK):016x}"
        for x86_reg, cpu_reg in THERMAL_X86_TO_CPU2048_REG.items()
    }


def run_thermal_program_on_cpu2048(
    program: List[Any],
    trace: bool = False,
) -> Tuple["CPU2048", Dict[str, str]]:
    """
    Execute a semantic ThermalInstruction program on CPU2048.

    Math:
        Load T(P) into CPU2048, run it, then project with pi_64 o e^{-1}
        to compare against ThermalX86Decoder snapshots.
    """
    cpu = CPU2048()
    cpu.load_program(translate_thermal_program(program))
    trace_regs = list(THERMAL_X86_TO_CPU2048_REG.values()) if trace else None
    snapshot = cpu.run(trace=trace, trace_registers=trace_regs)
    return cpu, cpu2048_snapshot_to_thermal_hex(snapshot)


@dataclass
class X86DecodeRecord:
    """
    One decoded x86-64 byte instruction before relative branches are resolved.

    Math:
        bytes[offset:next_offset] -> semantic instruction.
        For relative branches, target_offset = next_offset + displacement.
    """
    offset: int
    next_offset: int
    instr: Any
    target_offset: Optional[int] = None


def _x86_reg_name(reg_id: int) -> str:
    """
    Decode an x86-64 general-register id.

    Math:
        reg_id in [0,15] indexes the standard x86 order
        (RAX,RCX,RDX,RBX,RSP,RBP,RSI,RDI,R8,...,R15).
    """
    if not 0 <= int(reg_id) < len(THERMAL_X86_REGS):
        raise ValueError(f"Invalid x86 register id {reg_id}")
    return THERMAL_X86_REGS[int(reg_id)]


def _read_int_le(data: bytes, offset: int, width: int, signed: bool = False) -> Tuple[int, int]:
    """
    Read a little-endian integer from bytecode.

    Math:
        value = sum_{i=0}^{width-1} data[offset+i] * 256^i,
        optionally interpreted in two's-complement when signed=True.
    """
    end = offset + width
    if end > len(data):
        raise ValueError("Truncated x86 immediate/displacement")
    return int.from_bytes(data[offset:end], "little", signed=signed), end


def _decode_modrm_registers(modrm: int, rex_r: int, rex_b: int) -> Tuple[int, str, str]:
    """
    Decode a register-only ModRM byte.

    Math:
        mod = bits_7..6, reg = REX.R*8 + bits_5..3, rm = REX.B*8 + bits_2..0.
        This bridge supports mod=3, the register-register subspace.
    """
    mod = (modrm >> 6) & 0b11
    reg_id = ((rex_r & 1) << 3) | ((modrm >> 3) & 0b111)
    rm_id = ((rex_b & 1) << 3) | (modrm & 0b111)
    if mod != 0b11:
        raise ValueError("x86 byte bridge currently supports register ModRM only")
    return (modrm >> 3) & 0b111, _x86_reg_name(reg_id), _x86_reg_name(rm_id)


def _decode_x86_records(data: bytes) -> List[X86DecodeRecord]:
    """
    Decode x86-64 bytes into unresolved semantic records.

    Supported byte algebra:
        REX.W MOV r64,imm64; MOV/ADD/SUB/XOR/AND/OR/CMP reg-reg;
        83 group imm8 for ADD/SUB/CMP/AND/OR/XOR; FF INC/DEC;
        C1/D1 SHL/SHR; short and near JE/JNE/JL/JG/JMP.
    """
    from thermal_x86_decoder import ThermalInstruction

    records: List[X86DecodeRecord] = []
    offset = 0
    jcc_short = {0x74: "JE", 0x75: "JNE", 0x7C: "JL", 0x7F: "JG"}
    jcc_near = {0x84: "JE", 0x85: "JNE", 0x8C: "JL", 0x8F: "JG"}

    while offset < len(data):
        start = offset
        rex = 0
        while offset < len(data) and 0x40 <= data[offset] <= 0x4F:
            rex = data[offset]
            offset += 1
        rex_w = (rex >> 3) & 1
        rex_r = (rex >> 2) & 1
        rex_b = rex & 1

        if offset >= len(data):
            raise ValueError("Dangling REX prefix at end of x86 byte stream")
        opcode = data[offset]
        offset += 1

        if opcode == 0x90:
            records.append(X86DecodeRecord(start, offset, ThermalInstruction("NOP")))
            continue

        if opcode == 0x0F:
            if offset >= len(data):
                raise ValueError("Truncated two-byte x86 opcode")
            second = data[offset]
            offset += 1
            if second not in jcc_near:
                raise ValueError(f"Unsupported x86 0F opcode 0x{second:02x}")
            rel, offset = _read_int_le(data, offset, 4, signed=True)
            records.append(X86DecodeRecord(
                start, offset, ThermalInstruction(jcc_near[second], imm=0), offset + rel
            ))
            continue

        if opcode in jcc_short or opcode == 0xEB:
            rel, offset = _read_int_le(data, offset, 1, signed=True)
            mnemonic = "JMP" if opcode == 0xEB else jcc_short[opcode]
            records.append(X86DecodeRecord(
                start, offset, ThermalInstruction(mnemonic, imm=0), offset + rel
            ))
            continue

        if 0xB8 <= opcode <= 0xBF:
            if rex_w != 1:
                raise ValueError("MOV r64, imm64 requires REX.W in this bridge")
            reg = _x86_reg_name(((rex_b & 1) << 3) | (opcode - 0xB8))
            imm, offset = _read_int_le(data, offset, 8, signed=False)
            records.append(X86DecodeRecord(start, offset, ThermalInstruction("MOV", reg, imm=imm)))
            continue

        if opcode in {0x89, 0x8B, 0x01, 0x03, 0x29, 0x2B, 0x31, 0x33, 0x21, 0x23, 0x09, 0x0B, 0x39, 0x3B}:
            if rex_w != 1:
                raise ValueError(f"x86 opcode 0x{opcode:02x} requires REX.W in this bridge")
            if offset >= len(data):
                raise ValueError("Truncated ModRM byte")
            _, reg, rm = _decode_modrm_registers(data[offset], rex_r, rex_b)
            offset += 1
            dst_is_rm = opcode in {0x89, 0x01, 0x29, 0x31, 0x21, 0x09, 0x39}
            dst, src = (rm, reg) if dst_is_rm else (reg, rm)
            mnemonic = {
                0x89: "MOV", 0x8B: "MOV",
                0x01: "ADD", 0x03: "ADD",
                0x29: "SUB", 0x2B: "SUB",
                0x31: "XOR", 0x33: "XOR",
                0x21: "AND", 0x23: "AND",
                0x09: "OR",  0x0B: "OR",
                0x39: "CMP", 0x3B: "CMP",
            }[opcode]
            records.append(X86DecodeRecord(start, offset, ThermalInstruction(mnemonic, dst, src)))
            continue

        if opcode == 0x83:
            if rex_w != 1:
                raise ValueError("x86 83 group requires REX.W in this bridge")
            if offset >= len(data):
                raise ValueError("Truncated ModRM byte")
            group, _reg, rm = _decode_modrm_registers(data[offset], rex_r, rex_b)
            offset += 1
            imm, offset = _read_int_le(data, offset, 1, signed=True)
            group_ops = {0: "ADD", 1: "OR", 4: "AND", 5: "SUB", 6: "XOR", 7: "CMP"}
            if group not in group_ops:
                raise ValueError(f"Unsupported x86 83 group /{group}")
            records.append(X86DecodeRecord(start, offset, ThermalInstruction(group_ops[group], rm, imm=imm)))
            continue

        if opcode == 0xFF:
            if rex_w != 1:
                raise ValueError("x86 FF group requires REX.W in this bridge")
            if offset >= len(data):
                raise ValueError("Truncated ModRM byte")
            group, _reg, rm = _decode_modrm_registers(data[offset], rex_r, rex_b)
            offset += 1
            if group == 0:
                records.append(X86DecodeRecord(start, offset, ThermalInstruction("INC", rm)))
            elif group == 1:
                records.append(X86DecodeRecord(start, offset, ThermalInstruction("DEC", rm)))
            else:
                raise ValueError(f"Unsupported x86 FF group /{group}")
            continue

        if opcode in {0xC1, 0xD1}:
            if rex_w != 1:
                raise ValueError(f"x86 shift opcode 0x{opcode:02x} requires REX.W in this bridge")
            if offset >= len(data):
                raise ValueError("Truncated ModRM byte")
            group, _reg, rm = _decode_modrm_registers(data[offset], rex_r, rex_b)
            offset += 1
            count = 1
            if opcode == 0xC1:
                count, offset = _read_int_le(data, offset, 1, signed=False)
            if group == 4:
                records.append(X86DecodeRecord(start, offset, ThermalInstruction("SHL", rm, imm=count)))
            elif group == 5:
                records.append(X86DecodeRecord(start, offset, ThermalInstruction("SHR", rm, imm=count)))
            else:
                raise ValueError(f"Unsupported x86 shift group /{group}")
            continue

        raise ValueError(f"Unsupported x86 opcode 0x{opcode:02x} at byte offset {start}")

    return records


def decode_x86_64_bytes_to_thermal(data: bytes) -> List[Any]:
    """
    Decode a supported x86-64 byte stream into ThermalInstruction objects.

    Math:
        First pass produces records with byte offsets.  Second pass maps each
        relative branch target byte offset through offset_to_instruction_index,
        giving the absolute instruction index expected by ThermalX86Decoder.
    """
    records = _decode_x86_records(bytes(data))
    offset_to_index = {record.offset: idx for idx, record in enumerate(records)}
    offset_to_index[len(data)] = len(records)
    program: List[Any] = []
    for record in records:
        instr = record.instr
        if record.target_offset is not None:
            if record.target_offset not in offset_to_index:
                raise ValueError(
                    f"x86 branch target byte offset {record.target_offset} does not align to an instruction"
                )
            instr.imm = offset_to_index[record.target_offset]
        program.append(instr)
    return program


def decode_x86_64_bytes_to_cpu2048(data: bytes) -> List[Instr]:
    """
    Decode supported x86-64 bytes directly into CPU2048 instructions.

    Math:
        CPU_program = translate_thermal_program(decode_x86_64_bytes_to_thermal(bytes)).
    """
    return translate_thermal_program(decode_x86_64_bytes_to_thermal(data))


def run_x86_64_bytes_on_cpu2048(
    data: bytes,
    trace: bool = False,
) -> Tuple["CPU2048", Dict[str, str]]:
    """
    Execute supported x86-64 machine bytes on CPU2048.

    Math:
        bytes -> thermal semantic program -> CPU2048 program -> pi_64 snapshot.
    """
    cpu = CPU2048()
    cpu.load_program(decode_x86_64_bytes_to_cpu2048(data))
    trace_regs = list(THERMAL_X86_TO_CPU2048_REG.values()) if trace else None
    snapshot = cpu.run(trace=trace, trace_registers=trace_regs)
    return cpu, cpu2048_snapshot_to_thermal_hex(snapshot)




# ====================================================================
# 2048-bit CPU
# ====================================================================

_FLAG_PACK_BITS = {"ZF": 0, "SF": 1, "CF": 2, "OF": 3}
_INTERRUPT_ENABLE_BIT = 4
_PRIVILEGE_USER_BIT = 5

PRIV_KERNEL = "kernel"
PRIV_USER = "user"
FAULT_VECTOR = 0xFF
FAULT_EXECUTE = 1
FAULT_READ = 2
FAULT_WRITE = 3
FAULT_PRIVILEGE = 4
REG_FAULT_CAUSE = "R28"
REG_FAULT_ADDR = "R29"


@dataclass(frozen=True)
class MemoryRegion2048:
    """
    Protected interval in the CPU2048 word-address space.

    Math:
        region = [start, end).  Permission is a predicate
        P(region, access, privilege) -> {true,false}.
    """
    start: int
    end: int
    read: bool = True
    write: bool = True
    execute: bool = True
    supervisor: bool = False
    name: str = ""

    def contains(self, address: int) -> bool:
        """
        Test interval membership.

        Math:
            contains(a) iff start <= (a mod 2^2048) < end.
        """
        a = int(address) & WORD_MASK
        return self.start <= a < self.end


class CPUTrapEntered(Exception):
    """
    Internal control marker for fault-to-trap transitions.

    Math:
        This represents a nonlocal machine transition IP := IVT[fault].
        It is caught by the run loop and is not exposed as a host failure.
    """


class CPU2048:
    """
    2048-bit RISC CPU emulator with RNS arithmetic substrate.

    Execution loop:
        while not halted and ip in bounds:
            fetch instruction at ip
            dispatch to handler
            update registers / flags
            advance ip (or branch)

    Memory: flat dict  address (int) → value (2048-bit int, stored as scalar).
            PUSH/POP use SP (R30) as a descending word-addressed stack.

    Thermal key hook:
        Pass thermal_key_fn=<callable returning bytes/int> to wire in the
        S.T.A.R.E thermal modulation.  If provided, ADD/SUB results are
        XOR'd (in RNS: channel-wise add) with the projected key value,
        preserving the Phase 2 Feistel contract from the original.

    Instruction limit: 1_000_000  (raise RuntimeError on overflow).
    """

    INSTR_LIMIT = 1_000_000

    def __init__(self, thermal_key_fn: Optional[Any] = None):
        self.rf   = RegisterFile2048()
        self.mem: Dict[int, int] = {}
        self.program: List[Instr] = []
        self.instructions_executed: int = 0
        self.thermal_key_fn = thermal_key_fn
        self.thermal_keys_consumed: int = 0
        self.trace: List[Dict[str, Any]] = []
        self._trace_registers: List[str] = []
        self.io_ports: Dict[int, int] = {}
        self.port_readers: Dict[int, Callable[["CPU2048", int], int]] = {}
        self.port_writers: Dict[int, Callable[["CPU2048", int, int], None]] = {}
        self.mmio_readers: Dict[int, Callable[["CPU2048", int], int]] = {}
        self.mmio_writers: Dict[int, Callable[["CPU2048", int, int], None]] = {}
        self.interrupt_vectors: Dict[int, int] = {}
        self.interrupt_queue: List[int] = []
        self.interrupt_enabled: bool = True
        self.last_interrupt_vector: Optional[int] = None
        self.privilege: str = PRIV_KERNEL
        self.memory_regions: List[MemoryRegion2048] = []
        self.protection_enabled: bool = True
        self.fault_vector: int = FAULT_VECTOR
        self.last_fault: Optional[Dict[str, int]] = None

    def reset(self):
        self.rf   = RegisterFile2048()
        self.mem  = {}
        self.instructions_executed = 0
        self.thermal_keys_consumed = 0
        self.trace = []
        self._trace_registers = []
        self.interrupt_queue = []
        self.interrupt_enabled = True
        self.last_interrupt_vector = None
        self.privilege = PRIV_KERNEL
        self.last_fault = None

    def load_program(self, program: List[Instr]):
        self.program = list(program)

    def load_assembly(self, source: str):
        """
        Assemble text and load the resulting program.

        Math:
            program = assemble(source), where labels are resolved by
            address(label)=instruction_index.
        """
        self.load_program(assemble_program(source))

    def load_bytecode(self, bytecode: bytes):
        """
        Decode CPU2048 bytecode and load the resulting program.

        Math:
            program = decode(bytecode), with decode(encode(P)) = P.
        """
        self.load_program(decode_program(bytecode))

    def to_bytecode(self) -> bytes:
        """
        Serialize the currently loaded program.

        Math:
            bytecode = encode(program) = header || concat_i encode(instr_i).
        """
        return encode_program(self.program)

    def attach_port(
        self,
        port: int,
        read_fn: Optional[Callable[["CPU2048", int], int]] = None,
        write_fn: Optional[Callable[["CPU2048", int, int], None]] = None,
        initial: int = 0,
    ):
        """
        Attach a host device to an IO port.

        Math:
            port_id = port mod 2^2048.
            IN reads D(port_id); OUT writes value mod 2^2048 to D(port_id).
        """
        port_id = int(port) & WORD_MASK
        self.io_ports[port_id] = int(initial) & WORD_MASK
        if read_fn is not None:
            self.port_readers[port_id] = read_fn
        if write_fn is not None:
            self.port_writers[port_id] = write_fn

    def attach_mmio(
        self,
        address: int,
        read_fn: Optional[Callable[["CPU2048", int], int]] = None,
        write_fn: Optional[Callable[["CPU2048", int, int], None]] = None,
        initial: int = 0,
    ):
        """
        Attach a host device to a memory-mapped word address.

        Math:
            addr = address mod 2^2048.  LOAD observes f_read(addr), while
            STORE sends value mod 2^2048 to f_write(addr,value).
        """
        addr = int(address) & WORD_MASK
        self.mem[addr] = int(initial) & WORD_MASK
        if read_fn is not None:
            self.mmio_readers[addr] = read_fn
        if write_fn is not None:
            self.mmio_writers[addr] = write_fn

    def set_interrupt_vector(self, vector: int, target_ip: int):
        """
        Set an interrupt vector entry.

        Math:
            IVT[vector mod 2^2048] = target_ip, where target_ip is an
            instruction index in the loaded program.
        """
        self.interrupt_vectors[int(vector) & WORD_MASK] = int(target_ip)

    def request_interrupt(self, vector: int):
        """
        Queue a host-requested hardware interrupt.

        Math:
            queue := queue ++ [vector mod 2^2048].  If interrupts are enabled,
            the next fetch transfers control through IVT[vector].
        """
        self.interrupt_queue.append(int(vector) & WORD_MASK)

    def add_memory_region(
        self,
        start: int,
        end: int,
        read: bool = True,
        write: bool = True,
        execute: bool = True,
        supervisor: bool = False,
        name: str = "",
    ):
        """
        Install a protected memory or code interval.

        Math:
            region = [start,end) with access predicate bits R,W,X and
            optional supervisor condition privilege=kernel.
        """
        lo = int(start) & WORD_MASK
        hi = int(end) & WORD_MASK
        if hi <= lo:
            raise ValueError(f"Memory region end must exceed start: {start}..{end}")
        self.memory_regions.append(MemoryRegion2048(
            lo, hi, bool(read), bool(write), bool(execute), bool(supervisor), name
        ))

    def clear_memory_regions(self):
        """
        Remove all explicit protection regions.

        Math:
            protection predicate falls back to allow-all when the region set is empty.
        """
        self.memory_regions = []

    def run(
        self,
        verbose: bool = False,
        trace: bool = False,
        trace_registers: Optional[List[str]] = None,
    ) -> Dict[str, int]:
        """
        Execute the loaded program from IP=0.
        Returns a dict of register name -> scalar value at halt/end.

        Trace math:
            For each selected register r, the trace records x_r(t) in
            Z/(2^2048)Z after each instruction.  The VL fitter can then
            seek laws x(t+2) = c1*x(t+1) + c2*x(t) mod 2^2048.
        """
        self.rf.ip = 0
        self.rf.halted = False
        self.instructions_executed = 0
        self.trace = []
        self._trace_registers = list(trace_registers or GP_REGS) if trace else []

        if trace:
            self._record_trace(None)

        while (0 <= self.rf.ip < len(self.program)
               and not self.rf.halted
               and self.instructions_executed < self.INSTR_LIMIT):

            trace_instr: Optional[Instr] = None
            try:
                self._service_pending_interrupt()
                self._check_execute(self.rf.ip)
                instr = self.program[self.rf.ip]
                trace_instr = instr
                if verbose:
                    print(f"  [{self.rf.ip:04d}] {instr!r:<46s}  "
                          f"R0={self.rf.rs('R0')}  R1={self.rf.rs('R1')}")

                self._execute(instr)
                self.instructions_executed += 1
            except CPUTrapEntered:
                trace_instr = Instr("TRAP")
                pass
            if trace:
                self._record_trace(trace_instr)

        if self.instructions_executed >= self.INSTR_LIMIT:
            raise RuntimeError(
                f"Instruction limit ({self.INSTR_LIMIT}) reached — possible infinite loop"
            )
        return self.rf.snapshot()

    def _record_trace(self, instr: Optional[Instr]):
        """
        Append one VL observation of the CPU state.

        Math:
            snapshot(t) = (IP(t), FLAGS(t), {r -> x_r(t) mod 2^2048}).
            This is a point in the product space (Z/(2^2048)Z)^k.
        """
        regs = {name: self.rf.rs(name) for name in self._trace_registers}
        self.trace.append({
            "cycle": self.instructions_executed,
            "ip": self.rf.ip,
            "op": "INIT" if instr is None else instr.op.upper(),
            "regs": regs,
            "flags": dict(self.rf.flags),
        })

    def fit_virtual_layer(
        self,
        registers: Optional[List[str]] = None,
    ) -> Dict[str, "VirtualLayerFit2048"]:
        """
        Fit second-order VL orbit laws to the recorded CPU trace.

        Math:
            Find c1,c2 in Z/(2^2048)Z such that
            x(t+2) = c1*x(t+1) + c2*x(t) mod 2^2048
            over the longest validated suffix/window available.
        """
        if not self.trace:
            raise ValueError("No CPU trace recorded; run with trace=True first")
        return VirtualLayer2048.fit_trace(self.trace, registers or self._trace_registers)

    def segment_virtual_layer(
        self,
        registers: Optional[List[str]] = None,
    ) -> List["TraceSegment2048"]:
        """
        Segment the recorded trace into branch-aware VL trajectory blocks.

        Math:
            A program path gamma(t) is piecewise smooth in IP-space.  A new
            block begins when IP(t) != IP(t-1)+1, i.e. when control flow
            changes the affine instruction-coordinate law.
        """
        if not self.trace:
            raise ValueError("No CPU trace recorded; run with trace=True first")
        return VirtualLayer2048.segment_trace(self.trace, registers or self._trace_registers)

    # ----------------------------------------------------------------
    # Internal helpers
    # ----------------------------------------------------------------

    def _rrns(self, name: str) -> List[int]:
        assert name in self.rf.regs, f"Unknown register: {name!r}"
        return self.rf.r(name)

    def _rs(self, name: str) -> int:
        return from_rns(self._rrns(name))

    def _imm_rns(self, val: int) -> List[int]:
        return to_rns(val & WORD_MASK)

    def _src_rns(self, i: Instr, which: str) -> List[int]:
        """Return RNS vector from named src field or immediate."""
        name = getattr(i, which)
        if name:
            return self._rrns(name)
        if i.imm is not None:
            return self._imm_rns(i.imm)
        raise ValueError(f"Instruction {i!r}: expected register in {which} or imm")

    def _src_s(self, i: Instr, which: str) -> int:
        """Return scalar from named src field or immediate."""
        name = getattr(i, which)
        if name:
            return self._rs(name)
        if i.imm is not None:
            return int(i.imm) & WORD_MASK
        raise ValueError(f"Instruction {i!r}: expected register in {which} or imm")

    def _set_flags_width(
        self,
        result: int,
        a: int = 0,
        b: int = 0,
        op: str = "",
        bits: int = WORD_BITS,
    ):
        """
        Update flags using a finite-width word ring.

        Math:
            W = 2^bits, mask = W-1, r = result mod W.
            ZF = [r=0], SF = bit_{bits-1}(r).
            ADD: CF = [a+b >= W],
                 OF = sign(a)=sign(b) and sign(r)!=sign(a).
            SUB: CF = [a mod W < b mod W],
                 OF = sign(a)!=sign(b) and sign(r)!=sign(a).
        """
        modulus = 1 << bits
        mask = modulus - 1
        sign_bit = bits - 1
        aa = int(a) & mask
        bb = int(b) & mask
        rr = int(result) & mask
        self.rf.flags["ZF"] = rr == 0
        self.rf.flags["SF"] = bool((rr >> sign_bit) & 1)
        if op == "add":
            self.rf.flags["CF"] = (aa + bb) >= modulus
            self.rf.flags["OF"] = bool(((~(aa ^ bb)) & (aa ^ rr)) >> sign_bit & 1)
        elif op == "sub":
            self.rf.flags["CF"] = aa < bb
            self.rf.flags["OF"] = bool(((aa ^ bb) & (aa ^ rr)) >> sign_bit & 1)
        else:
            self.rf.flags["CF"] = False
            self.rf.flags["OF"] = False

    def _write_width(self, name: str, value: int, bits: int):
        """
        Write a finite-width subword into a 2048-bit register.

        Math:
            reg[name] = value mod 2^bits, embedded into Z/(2^2048)Z.
        """
        self.rf.ws(name, int(value) & ((1 << bits) - 1))

    def _thermal_modulate(self, result_rns: List[int]) -> List[int]:
        """
        Optional S.T.A.R.E thermal modulation: mix in a live thermal key.
        If no key function is provided, this is a no-op.
        """
        if self.thermal_key_fn is None:
            return result_rns
        key_raw = self.thermal_key_fn()
        if isinstance(key_raw, (bytes, bytearray)):
            key_int = int.from_bytes(key_raw, "big")
        else:
            key_int = int(key_raw)
        self.thermal_keys_consumed += 1
        return rns_add(result_rns, to_rns(key_int & WORD_MASK))

    def _read_memory(self, addr: int) -> int:
        """
        Read a word from RAM or a memory-mapped device.

        Math:
            addr' = addr mod 2^2048.
            value = MMIO_read(addr') if installed, else mem[addr'] or 0.
        """
        a = int(addr) & WORD_MASK
        if not self._check_memory_access(a, "read"):
            return 0
        if a in self.mmio_readers:
            return int(self.mmio_readers[a](self, a)) & WORD_MASK
        return int(self.mem.get(a, 0)) & WORD_MASK

    def _write_memory(self, addr: int, value: int):
        """
        Write a word to RAM or a memory-mapped device.

        Math:
            mem[addr mod 2^2048] := value mod 2^2048 unless an MMIO writer
            replaces the storage map with an external transition.
        """
        a = int(addr) & WORD_MASK
        v = int(value) & WORD_MASK
        if not self._check_memory_access(a, "write"):
            return
        if a in self.mmio_writers:
            self.mmio_writers[a](self, a, v)
        else:
            self.mem[a] = v

    def _region_for(self, address: int) -> Optional[MemoryRegion2048]:
        """
        Return the most specific region containing an address.

        Math:
            Regions are ordered by installation; the last matching interval
            overrides earlier broad intervals.
        """
        a = int(address) & WORD_MASK
        for region in reversed(self.memory_regions):
            if region.contains(a):
                return region
        return None

    def _check_memory_access(self, address: int, access: str) -> bool:
        """
        Enforce read/write/execute permissions and privilege.

        Math:
            allow iff no region contains address, or
            permission(access)=1 and (not supervisor or privilege=kernel).
        """
        if not self.protection_enabled:
            return True
        region = self._region_for(address)
        if region is None:
            return True
        if region.supervisor and self.privilege != PRIV_KERNEL:
            self._raise_fault(FAULT_PRIVILEGE, address, f"{access}:{region.name or 'region'}")
            return False
        allowed = {
            "read": region.read,
            "write": region.write,
            "execute": region.execute,
        }[access]
        if allowed:
            return True
        cause = {"read": FAULT_READ, "write": FAULT_WRITE, "execute": FAULT_EXECUTE}[access]
        self._raise_fault(cause, address, f"{access}:{region.name or 'region'}")
        return False

    def _check_execute(self, ip: int) -> bool:
        """
        Check execute permission for an instruction address.

        Math:
            execute permission is the same interval predicate as memory X,
            applied to the scalar instruction coordinate IP.
        """
        return self._check_memory_access(int(ip), "execute")

    def _raise_fault(self, cause: int, address: int, access: str):
        """
        Raise a protection fault as a trap interrupt.

        Math:
            R28 := cause, R29 := bad_address, IVT[fault_vector] receives
            control with return_ip equal to the faulting IP.
        """
        fault = {
            "cause": int(cause) & WORD_MASK,
            "address": int(address) & WORD_MASK,
            "ip": int(self.rf.ip) & WORD_MASK,
        }
        self.last_fault = fault
        self.rf.ws(REG_FAULT_CAUSE, fault["cause"])
        self.rf.ws(REG_FAULT_ADDR, fault["address"])
        if self.fault_vector not in self.interrupt_vectors:
            raise PermissionError(
                f"CPU2048 protection fault {access} at {fault['address']} with no trap vector"
            )
        self._enter_interrupt(self.fault_vector, self.rf.ip)
        raise CPUTrapEntered(access)

    def _read_port(self, port: int) -> int:
        """
        Read a 2048-bit word from an IO port.

        Math:
            port' = port mod 2^2048.
            IN(port') = reader(port') if present, else latched_port_value.
        """
        p = int(port) & WORD_MASK
        if p in self.port_readers:
            return int(self.port_readers[p](self, p)) & WORD_MASK
        return int(self.io_ports.get(p, 0)) & WORD_MASK

    def _write_port(self, port: int, value: int):
        """
        Write a 2048-bit word to an IO port.

        Math:
            OUT(port',x) stores x mod 2^2048 in the latch and applies the
            optional device transition writer(port',x).
        """
        p = int(port) & WORD_MASK
        v = int(value) & WORD_MASK
        self.io_ports[p] = v
        if p in self.port_writers:
            self.port_writers[p](self, p, v)

    def _push_scalar(self, value: int):
        """
        Push one scalar word onto the descending stack.

        Math:
            SP' = SP - 1 mod 2^2048; mem[SP'] = value mod 2^2048.
        """
        sp = (self._rs(REG_SP) - 1) & WORD_MASK
        self._write_memory(sp, value)
        self.rf.ws(REG_SP, sp)

    def _pop_scalar(self) -> int:
        """
        Pop one scalar word from the descending stack.

        Math:
            value = mem[SP]; SP' = SP + 1 mod 2^2048.
        """
        sp = self._rs(REG_SP)
        value = self._read_memory(sp)
        self.rf.ws(REG_SP, (sp + 1) & WORD_MASK)
        return value

    def _pack_status(self) -> int:
        """
        Pack flags and interrupt-enable state into one 2048-bit status word.

        Math:
            status = sum_{flag true} 2^bit(flag) + IE*2^4.
        """
        status = 0
        for name, bit in _FLAG_PACK_BITS.items():
            if self.rf.flags.get(name, False):
                status |= 1 << bit
        if self.interrupt_enabled:
            status |= 1 << _INTERRUPT_ENABLE_BIT
        if self.privilege == PRIV_USER:
            status |= 1 << _PRIVILEGE_USER_BIT
        return status

    def _unpack_status(self, status: int):
        """
        Restore flags and interrupt-enable state from a status word.

        Math:
            flag = bool(status & 2^bit(flag)); IE = bool(status & 2^4).
        """
        s = int(status)
        for name, bit in _FLAG_PACK_BITS.items():
            self.rf.flags[name] = bool((s >> bit) & 1)
        self.interrupt_enabled = bool((s >> _INTERRUPT_ENABLE_BIT) & 1)
        self.privilege = PRIV_USER if ((s >> _PRIVILEGE_USER_BIT) & 1) else PRIV_KERNEL

    def _enter_interrupt(self, vector: int, return_ip: int):
        """
        Enter an interrupt handler through the interrupt vector table.

        Math:
            stack := stack ++ [return_ip,status];
            IP := IVT[vector]; IE := 0.  IRET is the inverse transition.
        """
        v = int(vector) & WORD_MASK
        if v not in self.interrupt_vectors:
            raise ValueError(f"Interrupt vector {v} has no handler")
        target = self.interrupt_vectors[v]
        if not (0 <= target < len(self.program)):
            raise ValueError(f"Interrupt vector {v} targets invalid IP {target}")
        self._push_scalar(return_ip)
        self._push_scalar(self._pack_status())
        self.interrupt_enabled = False
        self.privilege = PRIV_KERNEL
        self.last_interrupt_vector = v
        self.rf.ip = target

    def _service_pending_interrupt(self) -> bool:
        """
        Service one queued hardware interrupt before instruction fetch.

        Math:
            If IE=1 and queue=[v|rest], then queue:=rest and the transition
            is _enter_interrupt(v, current_IP); otherwise state is unchanged.
        """
        if not self.interrupt_enabled or not self.interrupt_queue:
            return False
        vector = self.interrupt_queue.pop(0)
        self._enter_interrupt(vector, self.rf.ip)
        return True

    # ----------------------------------------------------------------
    # Instruction dispatch
    # ----------------------------------------------------------------

    def _execute(self, i: Instr):
        op = i.op.upper()
        rf = self.rf

        # ---- Misc ----
        if op == "NOP":
            rf.ip += 1

        elif op == "HALT":
            rf.halted = True

        elif op == "PRINT":
            # Debug print: PRINT Rd  →  prints register value
            val = self._rs(i.dst)
            nbits = val.bit_length() if val else 0
            print(f"  [PRINT] {i.dst} = {val}  ({nbits}-bit)")
            rf.ip += 1

        # ---- Data movement ----
        elif op == "MOV":
            # MOV Rd, Rs  or  MOV Rd, #imm
            val = self._imm_rns(i.imm) if i.imm is not None else self._rrns(i.src1)
            rf.w(i.dst, val)
            rf.ip += 1

        elif op == "LOAD":
            # LOAD Rd, [Ra + #off?]
            addr = self._rs(i.src1)
            if i.imm is not None:
                addr = (addr + i.imm) & WORD_MASK
            rf.ws(i.dst, self._read_memory(addr))
            rf.ip += 1

        elif op == "STORE":
            # STORE Rs, [Ra + #off?]   (dst field holds the source register)
            val  = self._rs(i.dst)
            addr = self._rs(i.src1)
            if i.imm is not None:
                addr = (addr + i.imm) & WORD_MASK
            self._write_memory(addr, val)
            rf.ip += 1

        elif op == "PUSH":
            self._push_scalar(self._rs(i.dst))
            rf.ip += 1

        elif op == "POP":
            rf.ws(i.dst, self._pop_scalar())
            rf.ip += 1

        elif op == "IN":
            port = self._src_s(i, "src1")
            r = self._read_port(port)
            rf.ws(i.dst, r)
            rf.set_flags(r)
            rf.ip += 1

        elif op == "OUT":
            port = self._src_s(i, "src1")
            self._write_port(port, self._rs(i.dst))
            rf.ip += 1

        # ---- Arithmetic (RNS channel law, projected to Z/(2^2048)Z) ----
        elif op == "ADD":
            a_rns = self._rrns(i.src1)
            b_rns = self._imm_rns(i.imm) if i.imm is not None else self._rrns(i.src2)
            res   = self._thermal_modulate(rns_add(a_rns, b_rns))
            rf.w(i.dst, res)
            a_s = from_rns(a_rns)
            b_s = i.imm if i.imm is not None else from_rns(b_rns)
            rf.set_flags(from_rns(res), a_s, b_s, "add")
            rf.ip += 1

        elif op == "SUB":
            a_rns = self._rrns(i.src1)
            b_rns = self._imm_rns(i.imm) if i.imm is not None else self._rrns(i.src2)
            res   = self._thermal_modulate(rns_sub(a_rns, b_rns))
            rf.w(i.dst, res)
            a_s = from_rns(a_rns)
            b_s = i.imm if i.imm is not None else from_rns(b_rns)
            rf.set_flags(from_rns(res), a_s, b_s, "sub")
            rf.ip += 1

        elif op == "MUL":
            # MUL result is (A*B) mod 2^2048.
            # Math: CRT product M > 2^4096, so A*B is recovered before masking.
            a_rns = self._rrns(i.src1)
            b_rns = self._imm_rns(i.imm) if i.imm is not None else self._rrns(i.src2)
            res   = rns_mul(a_rns, b_rns)
            rf.w(i.dst, res)
            rf.set_flags(from_rns(res))
            rf.ip += 1

        elif op in ("ADD64", "SUB64", "MUL64"):
            # Compatibility submanifold: arithmetic in Z/(2^64)Z embedded in R2048.
            bits = 64
            mask = (1 << bits) - 1
            a_s = self._rs(i.src1) & mask
            b_s = self._src_s(i, "src2") & mask
            if op == "ADD64":
                r = (a_s + b_s) & mask
                flag_op = "add"
            elif op == "SUB64":
                r = (a_s - b_s) & mask
                flag_op = "sub"
            else:
                r = (a_s * b_s) & mask
                flag_op = ""
            self._write_width(i.dst, r, bits)
            self._set_flags_width(r, a_s, b_s, flag_op, bits)
            rf.ip += 1

        elif op == "NEG":
            # NEG Rd, Ra  →  Rd = -Ra mod 2^2048
            a_rns = self._rrns(i.src1)
            res   = rns_neg(a_rns)
            rf.w(i.dst, res)
            rf.set_flags(from_rns(res))
            rf.ip += 1

        elif op in ("DIV", "UDIV"):
            # Requires reconstruction — not a ring op
            a_s = self._rs(i.src1)
            b_s = self._src_s(i, "src2")
            if b_s == 0:
                raise ZeroDivisionError(f"DIV by zero at IP={rf.ip}")
            r = a_s // b_s
            rf.ws(i.dst, r)
            rf.set_flags(r)
            rf.ip += 1

        elif op == "MOD":
            a_s = self._rs(i.src1)
            b_s = self._src_s(i, "src2")
            if b_s == 0:
                raise ZeroDivisionError(f"MOD by zero at IP={rf.ip}")
            r = a_s % b_s
            rf.ws(i.dst, r)
            rf.set_flags(r)
            rf.ip += 1

        # ---- Bitwise (reconstruct → operate → re-project) ----
        elif op == "AND":
            a_s = self._rs(i.src1)
            b_s = self._src_s(i, "src2")
            r = a_s & b_s
            rf.ws(i.dst, r)
            rf.set_flags(r)
            rf.ip += 1

        elif op == "OR":
            a_s = self._rs(i.src1)
            b_s = self._src_s(i, "src2")
            r = a_s | b_s
            rf.ws(i.dst, r)
            rf.set_flags(r)
            rf.ip += 1

        elif op == "XOR":
            a_s = self._rs(i.src1)
            b_s = self._src_s(i, "src2")
            r = a_s ^ b_s
            rf.ws(i.dst, r)
            rf.set_flags(r)
            rf.ip += 1

        elif op in ("AND64", "OR64", "XOR64"):
            # Bitwise compatibility on the x86 low-word submanifold.
            bits = 64
            mask = (1 << bits) - 1
            a_s = self._rs(i.src1) & mask
            b_s = self._src_s(i, "src2") & mask
            if op == "AND64":
                r = a_s & b_s
            elif op == "OR64":
                r = a_s | b_s
            else:
                r = a_s ^ b_s
            self._write_width(i.dst, r, bits)
            self._set_flags_width(r, bits=bits)
            rf.ip += 1

        elif op == "NOT":
            a_s = self._rs(i.src1)
            r = (~a_s) & WORD_MASK
            rf.ws(i.dst, r)
            rf.set_flags(r)
            rf.ip += 1

        elif op == "SHL":
            # SHL: multiply by 2^n in RNS (exact when result < 2^2100)
            a_rns = self._rrns(i.src1)
            cnt   = i.imm if i.imm is not None else self._rs(i.src2)
            cnt   = int(cnt) & (WORD_BITS - 1)
            shift_rns = to_rns(1 << cnt)
            res   = rns_mul(a_rns, shift_rns)
            rf.w(i.dst, res)
            rf.set_flags(from_rns(res))
            rf.ip += 1

        elif op == "SHR":
            # SHR: integer division by 2^n — must reconstruct
            a_s = self._rs(i.src1)
            cnt = i.imm if i.imm is not None else self._rs(i.src2)
            cnt = int(cnt) & (WORD_BITS - 1)
            r   = a_s >> cnt
            rf.ws(i.dst, r)
            rf.set_flags(r)
            rf.ip += 1

        elif op in ("SHL64", "SHR64"):
            # Shift compatibility: x86 count masked to 6 bits, result in Z/(2^64)Z.
            bits = 64
            mask = (1 << bits) - 1
            a_s = self._rs(i.src1) & mask
            cnt = i.imm if i.imm is not None else self._rs(i.src2)
            cnt = int(cnt) & 63
            r = ((a_s << cnt) if op == "SHL64" else (a_s >> cnt)) & mask
            self._write_width(i.dst, r, bits)
            self._set_flags_width(r, bits=bits)
            rf.ip += 1

        # ---- Crypto-native instructions ----
        #
        # These are the reason to want a 2048-bit word size: RSA-2048,
        # Diffie-Hellman, Schnorr signatures all operate on 2048-bit
        # values mod a 2048-bit prime.  Each of these is a single
        # instruction here, backed by Python's arbitrary-precision bigint.

        elif op == "ADDMOD":
            # ADDMOD Rd, Ra, Rb, Rm  →  Rd = (Ra + Rb) mod Rm
            a_s = self._rs(i.src1)
            b_s = self._rs(i.src2)
            m_s = self._rs(i.src3)
            if m_s == 0:
                raise ZeroDivisionError("ADDMOD: modulus is zero")
            rf.ws(i.dst, (a_s + b_s) % m_s)
            rf.ip += 1

        elif op == "MULMOD":
            # MULMOD Rd, Ra, Rb, Rm  →  Rd = (Ra × Rb) mod Rm
            a_s = self._rs(i.src1)
            b_s = self._rs(i.src2)
            m_s = self._rs(i.src3)
            if m_s == 0:
                raise ZeroDivisionError("MULMOD: modulus is zero")
            rf.ws(i.dst, (a_s * b_s) % m_s)
            rf.ip += 1

        elif op == "POWMOD":
            # POWMOD Rd, Ra, Rb, Rm  →  Rd = Ra^Rb mod Rm
            # Core of RSA encryption/decryption, Diffie-Hellman, etc.
            a_s = self._rs(i.src1)
            b_s = self._rs(i.src2)
            m_s = self._rs(i.src3)
            if m_s == 0:
                raise ZeroDivisionError("POWMOD: modulus is zero")
            rf.ws(i.dst, pow(a_s, b_s, m_s))
            rf.ip += 1

        elif op == "INVMOD":
            # INVMOD Rd, Ra, Rm  →  Rd = Ra^{-1} mod Rm
            a_s = self._rs(i.src1)
            m_s = self._src_s(i, "src2")
            rf.ws(i.dst, pow(a_s, -1, m_s))
            rf.ip += 1

        elif op == "GCD":
            # GCD Rd, Ra, Rb  →  Rd = gcd(Ra, Rb)
            a_s = self._rs(i.src1)
            b_s = self._rs(i.src2)
            rf.ws(i.dst, math.gcd(a_s, b_s))
            rf.ip += 1

        # ---- Compare / test ----
        elif op == "CMP":
            # CMP Ra, Rb  —  compute Ra − Rb, set flags, discard result
            # dst = first operand, src1 = second operand
            a_rns = self._rrns(i.dst)
            b_rns = self._imm_rns(i.imm) if i.imm is not None else self._rrns(i.src1)
            a_s   = from_rns(a_rns)
            b_s   = i.imm if i.imm is not None else from_rns(b_rns)
            r_rns = rns_sub(a_rns, b_rns)
            rf.set_flags(from_rns(r_rns), a_s, b_s, "sub")
            rf.ip += 1

        elif op == "CMP64":
            # Compare in Z/(2^64)Z for exact thermal x86 flag hosting.
            bits = 64
            mask = (1 << bits) - 1
            a_s = self._rs(i.dst) & mask
            b_s = self._src_s(i, "src1") & mask
            r = (a_s - b_s) & mask
            self._set_flags_width(r, a_s, b_s, "sub", bits)
            rf.ip += 1

        elif op == "TEST":
            # TEST Ra, Rb  —  compute Ra & Rb, set ZF/SF, discard
            a_s = self._rs(i.dst)
            b_s = self._src_s(i, "src1")
            r   = a_s & b_s
            rf.set_flags(r)
            rf.ip += 1

        # ---- System / interrupts ----
        elif op == "EI":
            self.interrupt_enabled = True
            rf.ip += 1

        elif op == "DI":
            self.interrupt_enabled = False
            rf.ip += 1

        elif op == "USER":
            self.privilege = PRIV_USER
            rf.ip += 1

        elif op == "KERNEL":
            if self.privilege != PRIV_KERNEL:
                self._raise_fault(FAULT_PRIVILEGE, rf.ip, "kernel-op")
            else:
                rf.ip += 1

        elif op == "VEC":
            self.set_interrupt_vector(self._rs(i.dst), self._rs(i.src1))
            rf.ip += 1

        elif op == "INT":
            vector = i.imm if i.imm is not None else self._rs(i.dst)
            self._enter_interrupt(vector, rf.ip + 1)

        elif op == "IRET":
            status = self._pop_scalar()
            return_ip = self._pop_scalar()
            self._unpack_status(status)
            rf.ip = return_ip

        # ---- Control flow ----
        elif op == "JMP":
            rf.ip = i.imm

        elif op == "JE":    # jump if ZF
            rf.ip = i.imm if rf.flags["ZF"] else rf.ip + 1

        elif op == "JNE":   # jump if not ZF
            rf.ip = i.imm if not rf.flags["ZF"] else rf.ip + 1

        elif op == "JL":    # jump if SF ≠ OF  (signed less-than)
            rf.ip = i.imm if (rf.flags["SF"] != rf.flags["OF"]) else rf.ip + 1

        elif op == "JLE":   # jump if ZF or SF ≠ OF
            rf.ip = i.imm if (rf.flags["ZF"] or rf.flags["SF"] != rf.flags["OF"]) else rf.ip + 1

        elif op == "JG":    # jump if not ZF and SF == OF  (signed greater-than)
            rf.ip = i.imm if (not rf.flags["ZF"] and rf.flags["SF"] == rf.flags["OF"]) else rf.ip + 1

        elif op == "JGE":   # jump if SF == OF
            rf.ip = i.imm if (rf.flags["SF"] == rf.flags["OF"]) else rf.ip + 1

        elif op == "JB":    # jump if CF  (unsigned below)
            rf.ip = i.imm if rf.flags["CF"] else rf.ip + 1

        elif op == "JAE":   # jump if not CF  (unsigned above-or-equal)
            rf.ip = i.imm if not rf.flags["CF"] else rf.ip + 1

        elif op == "JA":    # jump if not CF and not ZF  (unsigned above)
            rf.ip = i.imm if (not rf.flags["CF"] and not rf.flags["ZF"]) else rf.ip + 1

        elif op == "CALL":
            # Push return address (IP+1) onto stack, jump to target
            self._push_scalar(rf.ip + 1)
            rf.ip = i.imm

        elif op == "RET":
            # Pop return address from stack, jump to it
            rf.ip = self._pop_scalar()

        else:
            raise ValueError(f"Unknown opcode {op!r} at IP={rf.ip}")


# ====================================================================
# Virtual Layer Dynamics over Z/(2^2048)Z
# ====================================================================

def _mod_inv_or_none(a: int, modulus: int) -> Optional[int]:
    """
    Return the modular inverse of a, or None when it does not exist.

    Math:
        a^(-1) mod m exists if and only if gcd(a, m) = 1.
        The inverse satisfies a*a^(-1) = 1 mod m.
    """
    a = int(a) % modulus
    if math.gcd(a, modulus) != 1:
        return None
    return pow(a, -1, modulus)


def _crt_raw_for_moduli(residues: List[int], moduli: List[int]) -> int:
    """
    Reconstruct a raw CRT coordinate for an arbitrary coprime modulus list.

    Math:
        Given r_i = X mod m_i and gcd(m_i,m_j)=1, CRT gives a unique
        X in [0, product_i m_i).  Garner's recurrence is the same mixed
        radix identity used by _crt_raw.
    """
    if len(residues) != len(moduli):
        raise ValueError("CRT residue/modulus length mismatch")
    if not residues:
        raise ValueError("CRT requires at least one residue")
    x = int(residues[0]) % moduli[0]
    product = moduli[0]
    for i in range(1, len(moduli)):
        mi = moduli[i]
        diff = (int(residues[i]) - x % mi) % mi
        inv = pow(product % mi, mi - 2, mi)
        coeff = diff * inv % mi
        x = x + coeff * product
        product *= mi
    return x


@dataclass(frozen=True)
class OrbitKey2048:
    """
    A second-order VL orbit law over the 2048-bit CPU word ring.

    Math:
        x(t+2) = c1*x(t+1) + c2*x(t) mod 2^2048
        key = (c1, c2, x(0), x(1)).
    """
    c1: int
    c2: int
    a0: int
    a1: int
    modulus: int = WORD_MODULUS

    @property
    def signature(self) -> Tuple[int, int]:
        """Math: the structural law is the coefficient pair (c1,c2)."""
        return (self.c1 % self.modulus, self.c2 % self.modulus)


@dataclass
class WordDaemon2048:
    """
    O(log n) evaluator for a 2048-bit second-order orbit law.

    Math:
        [x(t+1), x(t)]^T = A^t [x(1), x(0)]^T
        A = [[c1, c2], [1, 0]] over Z/(2^2048)Z.
    """
    key: OrbitKey2048

    def _mat_mul(
        self,
        left: Tuple[int, int, int, int],
        right: Tuple[int, int, int, int],
    ) -> Tuple[int, int, int, int]:
        """
        Multiply 2x2 matrices over Z/(2^2048)Z.

        Math:
            (AB)_{ij} = sum_k A_{ik} B_{kj} mod 2^2048.
        """
        m = self.key.modulus
        return (
            (left[0] * right[0] + left[1] * right[2]) % m,
            (left[0] * right[1] + left[1] * right[3]) % m,
            (left[2] * right[0] + left[3] * right[2]) % m,
            (left[2] * right[1] + left[3] * right[3]) % m,
        )

    def _mat_pow(self, exponent: int) -> Tuple[int, int, int, int]:
        """
        Binary exponentiation of the companion matrix.

        Math:
            A^n is accumulated from the binary expansion
            n = sum_j bit_j 2^j, so A^n = product_j (A^(2^j))^bit_j.
        """
        if exponent < 0:
            raise ValueError("Matrix exponent must be non-negative")
        m = self.key.modulus
        result = (1, 0, 0, 1)
        base = (self.key.c1 % m, self.key.c2 % m, 1, 0)
        n = exponent
        while n:
            if n & 1:
                result = self._mat_mul(result, base)
            base = self._mat_mul(base, base)
            n >>= 1
        return result

    def state_at(self, n: int) -> int:
        """
        Evaluate x(n) in O(log n).

        Math:
            x(0)=a0, x(1)=a1, and for n>=2:
            x(n) = [1,0] A^(n-1) [a1,a0]^T mod 2^2048.
        """
        if n < 0:
            raise ValueError("State index must be non-negative")
        m = self.key.modulus
        if n == 0:
            return self.key.a0 % m
        if n == 1:
            return self.key.a1 % m
        mat = self._mat_pow(n - 1)
        return (mat[0] * self.key.a1 + mat[1] * self.key.a0) % m

    def generate(self, length: int) -> List[int]:
        """
        Generate the first length states by recurrence.

        Math:
            x_{t+2} = c1*x_{t+1} + c2*x_t mod 2^2048.
        """
        if length <= 0:
            return []
        if length == 1:
            return [self.key.a0 % self.key.modulus]
        out = [self.key.a0 % self.key.modulus, self.key.a1 % self.key.modulus]
        while len(out) < length:
            nxt = (self.key.c1 * out[-1] + self.key.c2 * out[-2]) % self.key.modulus
            out.append(nxt)
        return out


@dataclass
class VirtualLayerFit2048:
    """
    Fit report for one register trajectory.

    Math:
        match_rate = |{t : daemon(t-start) = x(t)}| / sample_count.
    """
    register: str
    key: Optional[OrbitKey2048]
    start_index: int
    sample_count: int
    matches: int
    match_rate: float
    first_mismatch: Optional[int] = None

    def predict_at(self, trace_index: int) -> int:
        """
        Predict the register value at an absolute trace index.

        Math:
            x(trace_index) = daemon(trace_index - start_index).
        """
        if self.key is None:
            raise ValueError(f"No orbit key fitted for {self.register}")
        return WordDaemon2048(self.key).state_at(trace_index - self.start_index)


@dataclass
class TraceSegment2048:
    """
    One branch-aware VL trajectory block from a CPU trace.

    Math:
        segment = gamma[start:end], where gamma(t) is the CPU state path.
        Within a straight-line block, IP(t+1)=IP(t)+1; branch/call/ret
        boundaries create a new piecewise component.
    """
    start_index: int
    end_index: int
    entry_ip: int
    exit_ip: int
    terminal_op: str
    fits: Dict[str, VirtualLayerFit2048]

    @property
    def length(self) -> int:
        """
        Number of trace samples in the segment.

        Math:
            length = end_index - start_index.
        """
        return self.end_index - self.start_index

    def to_dict(self) -> Dict[str, Any]:
        """
        Summarize the segment without dumping full 2048-bit trajectories.

        Math:
            fit_quality(reg) = matches / sample_count for each coordinate law.
        """
        return {
            "start_index": self.start_index,
            "end_index": self.end_index,
            "length": self.length,
            "entry_ip": self.entry_ip,
            "exit_ip": self.exit_ip,
            "terminal_op": self.terminal_op,
            "fits": {
                reg: {
                    "has_key": fit.key is not None,
                    "match_rate": fit.match_rate,
                    "samples": fit.sample_count,
                    "signature": None if fit.key is None else fit.key.signature,
                }
                for reg, fit in self.fits.items()
            },
        }


class OrbitEstimator2048:
    """
    Estimate second-order VL orbit keys from 2048-bit word samples.

    Governing theorem:
        Four consecutive samples x0,x1,x2,x3 determine c1,c2 when
        det = x1^2 - x0*x2 is invertible in the base ring, by Cramer's rule:

        c1 = (x1*x2 - x0*x3) * det^(-1)
        c2 = (x1*x3 - x2^2) * det^(-1)

    Over Z/(2^2048)Z the determinant is often non-invertible, so the
    estimator also solves the same equations in odd prime RNS channels
    and validates the reconstructed candidate back in the word ring.
    """

    def estimate(self, a0: int, a1: int, a2: int, a3: int) -> Optional[OrbitKey2048]:
        """
        Estimate one orbit key from a four-sample window.

        Math:
            Solve [[a1,a0],[a2,a1]] [c1,c2]^T = [a2,a3]^T
            in Z/(2^2048)Z, then validate the recurrence.
        """
        vals = [int(v) & WORD_MASK for v in (a0, a1, a2, a3)]
        a0, a1, a2, a3 = vals
        m = WORD_MODULUS

        if a0 == a1 == a2 == a3:
            return OrbitKey2048(1, 0, a0, a1)

        d01 = (a1 - a0) % m
        d12 = (a2 - a1) % m
        d23 = (a3 - a2) % m
        if d01 == d12 == d23:
            return OrbitKey2048(2, m - 1, a0, a1)

        inv_a0 = _mod_inv_or_none(a0, m) if a0 else None
        if inv_a0 is not None:
            ratio = (a1 * inv_a0) % m
            if (ratio * a1) % m == a2 and (ratio * a2) % m == a3:
                return OrbitKey2048(ratio, 0, a0, a1)

        det = (a1 * a1 - a0 * a2) % m
        inv_det = _mod_inv_or_none(det, m)
        if inv_det is not None:
            c1 = ((a1 * a2 - a0 * a3) * inv_det) % m
            c2 = ((a1 * a3 - a2 * a2) * inv_det) % m
            key = OrbitKey2048(c1, c2, a0, a1)
            if self._validates(key, vals):
                return key

        return self._estimate_via_prime_crt(vals)

    def _estimate_via_prime_crt(self, vals: List[int]) -> Optional[OrbitKey2048]:
        """
        Estimate c1,c2 by solving the window in odd prime RNS channels.

        Math:
            For each prime p_i with nonzero determinant, solve by Cramer's
            rule in GF(p_i).  Once product(p_i) > 2^2048, CRT reconstructs
            a unique candidate coefficient in [0,2^2048).
        """
        a0, a1, a2, a3 = vals
        c1_residues: List[int] = []
        c2_residues: List[int] = []
        valid_moduli: List[int] = []
        product = 1

        for prime in RNS_MODULI:
            r0, r1, r2, r3 = a0 % prime, a1 % prime, a2 % prime, a3 % prime
            det = (r1 * r1 - r0 * r2) % prime
            if det == 0:
                continue
            inv_det = pow(det, prime - 2, prime)
            c1 = ((r1 * r2 - r0 * r3) * inv_det) % prime
            c2 = ((r1 * r3 - r2 * r2) * inv_det) % prime
            c1_residues.append(c1)
            c2_residues.append(c2)
            valid_moduli.append(prime)
            product *= prime
            if product > WORD_MODULUS:
                cand_c1 = _crt_raw_for_moduli(c1_residues, valid_moduli) & WORD_MASK
                cand_c2 = _crt_raw_for_moduli(c2_residues, valid_moduli) & WORD_MASK
                key = OrbitKey2048(cand_c1, cand_c2, a0, a1)
                if self._validates(key, vals):
                    return key
        return None

    def _validates(self, key: OrbitKey2048, values: List[int]) -> bool:
        """
        Check a key against a finite sample window.

        Math:
            For all t in [0,n-3],
            x(t+2) == c1*x(t+1) + c2*x(t) mod 2^2048.
        """
        m = key.modulus
        for idx in range(len(values) - 2):
            want = values[idx + 2] % m
            got = (key.c1 * values[idx + 1] + key.c2 * values[idx]) % m
            if got != want:
                return False
        return True

    def fit_sequence(self, register: str, values: List[int]) -> VirtualLayerFit2048:
        """
        Find the best validated orbit law in one register sequence.

        Math:
            argmax_key match_rate(key), where
            match_rate = matches / number_of_samples_from_window_start.
        """
        canonical = [int(v) & WORD_MASK for v in values]
        if len(canonical) < 4:
            return VirtualLayerFit2048(register, None, 0, len(canonical), 0, 0.0)

        best = VirtualLayerFit2048(register, None, 0, len(canonical), 0, 0.0)
        for start in range(len(canonical) - 3):
            key = self.estimate(*canonical[start:start + 4])
            if key is None:
                continue
            daemon = WordDaemon2048(key)
            matches = 0
            first_mismatch: Optional[int] = None
            total = len(canonical) - start
            for offset, want in enumerate(canonical[start:]):
                got = daemon.state_at(offset)
                if got == want:
                    matches += 1
                elif first_mismatch is None:
                    first_mismatch = start + offset
            rate = matches / total if total else 0.0
            if rate > best.match_rate or (rate == best.match_rate and total > best.sample_count):
                best = VirtualLayerFit2048(
                    register=register,
                    key=key,
                    start_index=start,
                    sample_count=total,
                    matches=matches,
                    match_rate=rate,
                    first_mismatch=first_mismatch,
                )
        return best


class VirtualLayer2048:
    """
    CPU trace-to-orbit adapter for the 2048-bit virtual layer.

    Math:
        A CPU trace is a path gamma(t) in (Z/(2^2048)Z)^k.  Fitting each
        coordinate extracts local daemon laws that can extrapolate straight
        segments of that path without replaying every instruction.
    """

    @staticmethod
    def fit_trace(
        trace: List[Dict[str, Any]],
        registers: List[str],
    ) -> Dict[str, VirtualLayerFit2048]:
        """
        Fit each requested register independently.

        Math:
            gamma(t) = (x_0(t),...,x_{k-1}(t)); each coordinate x_j is fit
            to x_j(t+2)=c1*x_j(t+1)+c2*x_j(t) mod 2^2048.
        """
        estimator = OrbitEstimator2048()
        fits: Dict[str, VirtualLayerFit2048] = {}
        for reg in registers:
            values = [row["regs"][reg] for row in trace if reg in row.get("regs", {})]
            fits[reg] = estimator.fit_sequence(reg, values)
        return fits

    @staticmethod
    def _is_control_boundary(prev_row: Dict[str, Any], row: Dict[str, Any]) -> bool:
        """
        Detect whether row starts a new control-flow block.

        Math:
            sequential execution satisfies IP_t = IP_{t-1} + 1.
            A boundary is present when that affine law is violated.
        """
        prev_ip = int(prev_row.get("ip", 0))
        ip = int(row.get("ip", 0))
        if row.get("op") == "INIT":
            return False
        return ip != prev_ip + 1

    @staticmethod
    def segment_trace(
        trace: List[Dict[str, Any]],
        registers: List[str],
    ) -> List[TraceSegment2048]:
        """
        Split a CPU trace into branch-aware trajectory blocks.

        Math:
            gamma is partitioned at indices b where IP_b != IP_{b-1}+1.
            Each segment gamma[b_i:b_{i+1}] is then fit independently.
        """
        if not trace:
            return []
        boundaries = [0]
        for idx in range(1, len(trace)):
            if VirtualLayer2048._is_control_boundary(trace[idx - 1], trace[idx]):
                boundaries.append(idx)
        if boundaries[-1] != len(trace):
            boundaries.append(len(trace))

        segments: List[TraceSegment2048] = []
        for left, right in zip(boundaries, boundaries[1:]):
            if right <= left:
                continue
            block = trace[left:right]
            raw_fits = VirtualLayer2048.fit_trace(block, registers)
            fits = {
                reg: VirtualLayerFit2048(
                    register=fit.register,
                    key=fit.key,
                    start_index=fit.start_index + left,
                    sample_count=fit.sample_count,
                    matches=fit.matches,
                    match_rate=fit.match_rate,
                    first_mismatch=None if fit.first_mismatch is None else fit.first_mismatch + left,
                )
                for reg, fit in raw_fits.items()
            }
            segments.append(TraceSegment2048(
                start_index=left,
                end_index=right,
                entry_ip=int(block[0].get("ip", 0)),
                exit_ip=int(block[-1].get("ip", 0)),
                terminal_op=str(block[-1].get("op", "")),
                fits=fits,
            ))
        return segments


# ====================================================================
# Test Suite
# ====================================================================
#
# Every test here will FAIL if the implementation is broken.
# No mocks, no faked expected values: ground truth is always
# Python's native bigint arithmetic.

def _test_rns_product_bound():
    """
    INVARIANT: product_i m_i must exceed 2^4096.
    Fails at import via assert; this test double-checks with a message.
    """
    bits = _MODULI_PRODUCT.bit_length()
    assert _MODULI_PRODUCT > (1 << PRODUCT_BITS), \
        f"Product is only {bits} bits - need > {PRODUCT_BITS}"
    print(f"  [PASS] Moduli product: {bits} bits  (need > {PRODUCT_BITS})")


def _test_moduli_are_prime():
    """All 70 moduli must be prime (Miller-Rabin deterministic)."""
    bad = [m for m in RNS_MODULI if not _is_prime(m)]
    assert not bad, f"Non-prime moduli found: {bad}"
    print(f"  [PASS] All {NUM_CHANNELS} moduli are prime")


def _test_roundtrip_random():
    """
    CRT reconstruction must exactly recover any 2048-bit value.
    Uses 40 independent random trials — any CRT error will surface here.
    """
    failures = []
    for _ in range(40):
        val = secrets.randbits(WORD_BITS)
        recovered = from_rns(to_rns(val))
        if recovered != val:
            failures.append((val, recovered))
    assert not failures, \
        f"Roundtrip failed on {len(failures)} trials: first={failures[0]}"
    print(f"  [PASS] Roundtrip: 40 random 2048-bit values exact")


def _test_rns_arithmetic_correctness():
    """
    RNS ADD, SUB, MUL must match Python bigint for deterministic cases.
    These will fail immediately if modular arithmetic is wrong.
    """
    # ADD: near-maximum values
    a = (1 << 2000) - 1
    b = (1 << 1500) + 0xDEAD_BEEF

    got_add  = from_rns(rns_add(to_rns(a), to_rns(b)))
    want_add = (a + b) & WORD_MASK
    assert got_add == want_add, f"ADD fail: got {got_add}, want {want_add}"

    # SUB: a - b (no wrap)
    got_sub  = from_rns(rns_sub(to_rns(a), to_rns(b)))
    want_sub = (a - b) & WORD_MASK
    assert got_sub == want_sub, f"SUB fail: got {got_sub}, want {want_sub}"

    # SUB with wrap: 5 - 7 in 2048-bit = 2^2048 - 2
    got_wrap  = from_rns(rns_sub(to_rns(5), to_rns(7)))
    want_wrap = (5 - 7) & WORD_MASK   # = 2^2048 - 2
    assert got_wrap == want_wrap, f"SUB wrap fail: got {got_wrap}, want {want_wrap}"

    # MUL: 64-bit operands (product stays below the widened CRT range)
    x, y = 0xDEAD_BEEF_CAFE_BABE, 0x0123_4567_89AB_CDEF
    got_mul  = from_rns(rns_mul(to_rns(x), to_rns(y)))
    want_mul = (x * y) & WORD_MASK
    assert got_mul == want_mul, f"MUL fail: got {got_mul}, want {want_mul}"

    print("  [PASS] RNS arithmetic: ADD, SUB (with wrap), MUL - all exact")


def _test_mul_full_width_wrap():
    """
    Full-width MUL must be exact in the CPU word ring.

    Math:
        (2^2048 - 1)^2 = 2^4096 - 2^2049 + 1
        (2^2048 - 1)^2 mod 2^2048 = 1
    """
    a = WORD_MASK
    b = WORD_MASK
    got = from_rns(rns_mul(to_rns(a), to_rns(b)))
    want = (a * b) & WORD_MASK
    assert got == want == 1, f"Full-width MUL wrap fail: got {got}, want {want}"
    print("  [PASS] Full-width MUL: (2^2048-1)^2 mod 2^2048 = 1")


def _test_neg():
    """NEG: -a mod 2^2048 == 2^2048 - a for a > 0."""
    a   = 0xABCDEF_1234
    got = from_rns(rns_neg(to_rns(a)))
    want = (WORD_MASK + 1 - a) & WORD_MASK
    assert got == want, f"NEG fail: got {got}, want {want}"
    # Double-neg is identity
    assert from_rns(rns_neg(rns_neg(to_rns(a)))) == a, "Double-NEG not identity"
    print("  [PASS] NEG: additive inverse correct")


def _test_fibonacci_small():
    """
    Execute fib(30) on the CPU.  Expected: R1 = fib(31) = 1_346_269.
    (Loop runs 30 times starting from current=1, prev=0.)
    """
    prog = [
        Instr("MOV", "R0", imm=30),         # 0: counter = 30
        Instr("MOV", "R1", imm=1),           # 1: current = 1
        Instr("MOV", "R2", imm=0),           # 2: prev = 0
        # ---- loop body (IP 3..8) ----
        Instr("MOV", "R3", "R1"),            # 3: temp = current
        Instr("ADD", "R1", "R1", "R2"),      # 4: current += prev
        Instr("MOV", "R2", "R3"),            # 5: prev = temp
        Instr("SUB", "R0", "R0", imm=1),     # 6: counter--
        Instr("CMP", "R0", imm=0),           # 7: cmp counter, 0
        Instr("JNE", imm=3),                  # 8: if counter != 0 → loop
        Instr("HALT"),                        # 9: done
    ]
    cpu = CPU2048()
    cpu.load_program(prog)
    result = cpu.run()
    got = result["R1"]
    # Ground truth: Python fib
    a, b = 1, 0
    for _ in range(30):
        a, b = a + b, a
    want = a
    assert got == want, f"Fibonacci(30) fail: got {got}, want {want}"
    print(f"  [PASS] Fibonacci(30) in CPU: R1 = {got} = fib(31)")


def _test_fibonacci_large():
    """
    fib(300): result is ~208 bits — well within 2048-bit registers.
    Verifies multi-iteration ADD correctness for growing values.
    """
    N = 300
    prog = [
        Instr("MOV", "R0", imm=N),
        Instr("MOV", "R1", imm=1),
        Instr("MOV", "R2", imm=0),
        Instr("MOV", "R3", "R1"),
        Instr("ADD", "R1", "R1", "R2"),
        Instr("MOV", "R2", "R3"),
        Instr("SUB", "R0", "R0", imm=1),
        Instr("CMP", "R0", imm=0),
        Instr("JNE", imm=3),
        Instr("HALT"),
    ]
    cpu = CPU2048()
    cpu.load_program(prog)
    result = cpu.run()
    got = result["R1"]

    # Ground truth
    a, b = 1, 0
    for _ in range(N):
        a, b = a + b, a
    want = a

    assert got == want, f"Fibonacci({N}) fail: got {got}, want {want}"
    print(f"  [PASS] Fibonacci({N}): {got.bit_length()}-bit result correct")


def _test_powmod_toy_rsa():
    """
    Encrypt and decrypt a message with toy RSA.
    p=61, q=53, n=3233, e=17, d=2753, message=65.
    """
    p, q   = 61, 53
    n      = p * q          # 3233
    phi_n  = (p-1) * (q-1)  # 3120
    e      = 17
    d      = pow(e, -1, phi_n)  # 2753
    msg    = 65             # 'A'

    prog = [
        Instr("MOV", "R1", imm=msg),           # 0
        Instr("MOV", "R2", imm=e),              # 1
        Instr("MOV", "R3", imm=n),              # 2
        Instr("POWMOD", "R4", "R1", "R2", "R3"), # 3: cipher = msg^e mod n
        Instr("MOV",   "R5", imm=d),             # 4
        Instr("POWMOD", "R6", "R4", "R5", "R3"), # 5: plain  = cipher^d mod n
        Instr("HALT"),                           # 6
    ]
    cpu = CPU2048()
    cpu.load_program(prog)
    result = cpu.run()

    cipher    = result["R4"]
    decrypted = result["R6"]

    want_cipher = pow(msg, e, n)
    assert cipher == want_cipher, \
        f"RSA encrypt fail: got {cipher}, want {want_cipher}"
    assert decrypted == msg, \
        f"RSA decrypt fail: got {decrypted}, want {msg}"
    print(f"  [PASS] POWMOD toy-RSA: {msg} -> encrypt {cipher} -> decrypt {decrypted}")


def _test_powmod_512bit():
    """
    POWMOD with a 512-bit prime modulus.  Verifies 2048-bit register
    width actually handles large inputs without truncation.
    """
    # Oakley Group 1 prime (RFC 2412 Appendix E.1) -- well-known 768-bit prime
    # Using its lower 512 bits as our modulus for simplicity
    # We'll just use 2^521 - 1 (Mersenne prime M521)
    m521 = (1 << 521) - 1      # 157-decimal-digit Mersenne prime

    base = 0xDEAD_BEEF_0000_CAFE_BABE_1234
    exp  = 65537               # common RSA exponent
    want = pow(base, exp, m521)

    prog = [
        Instr("MOV", "R1", imm=base),
        Instr("MOV", "R2", imm=exp),
        Instr("MOV", "R3", imm=m521),
        Instr("POWMOD", "R0", "R1", "R2", "R3"),
        Instr("HALT"),
    ]
    cpu = CPU2048()
    cpu.load_program(prog)
    result = cpu.run()
    got = result["R0"]

    assert got == want, f"POWMOD 512-bit fail: got {got}, want {want}"
    print(f"  [PASS] POWMOD with 521-bit Mersenne prime: correct "
          f"({want.bit_length()}-bit result)")


def _test_mulmod_large():
    """MULMOD with 1024-bit operands and a 1024-bit modulus."""
    a = (1 << 1023) + 0xDEAD
    b = (1 << 512)  + 0xBEEF
    m = (1 << 1024) - 159     # arbitrary large odd number (not necessarily prime)
    want = (a * b) % m

    prog = [
        Instr("MOV", "R1", imm=a),
        Instr("MOV", "R2", imm=b),
        Instr("MOV", "R3", imm=m),
        Instr("MULMOD", "R0", "R1", "R2", "R3"),
        Instr("HALT"),
    ]
    cpu = CPU2048()
    cpu.load_program(prog)
    result = cpu.run()
    got = result["R0"]

    assert got == want, f"MULMOD 1024-bit fail: got {got}, want {want}"
    print(f"  [PASS] MULMOD with 1024-bit operands: {got.bit_length()}-bit result")


def _test_gcd_large():
    """GCD of two numbers with a known large common factor."""
    factor = (1 << 256) + 7
    a = factor * ((1 << 512) + 3)
    b = factor * ((1 << 512) + 11)
    want = math.gcd(a, b)   # should be factor or a multiple

    prog = [
        Instr("MOV", "R1", imm=a),
        Instr("MOV", "R2", imm=b),
        Instr("GCD",  "R0", "R1", "R2"),
        Instr("HALT"),
    ]
    cpu = CPU2048()
    cpu.load_program(prog)
    result = cpu.run()
    got = result["R0"]

    assert got == want, f"GCD fail: got {got}, want {want}"
    # Verify it actually divides both inputs
    assert a % got == 0 and b % got == 0, f"GCD result {got} does not divide inputs"
    print(f"  [PASS] GCD: {got.bit_length()}-bit common divisor verified")


def _test_call_ret():
    """CALL/RET: subroutine that computes R1 = R1 * 2 + 1."""
    # 0: MOV R1, #100
    # 1: CALL #3
    # 2: HALT
    # Subroutine at 3:
    # 3: ADD R1, R1, R1   (R1 *= 2)
    # 4: ADD R1, R1, #1   (R1 += 1)
    # 5: RET
    prog = [
        Instr("MOV", "R1", imm=100),           # 0
        Instr("CALL", imm=3),                   # 1
        Instr("HALT"),                           # 2
        Instr("ADD",  "R1", "R1", "R1"),         # 3: R1 = 200
        Instr("ADD",  "R1", "R1", imm=1),        # 4: R1 = 201
        Instr("RET"),                             # 5
    ]
    cpu = CPU2048()
    cpu.load_program(prog)
    result = cpu.run()
    got = result["R1"]
    assert got == 201, f"CALL/RET fail: got {got}, want 201"
    print(f"  [PASS] CALL/RET: subroutine 100->201 correct")


def _test_nested_calls():
    """Nested CALL/RET: two-level subroutine call."""
    # main → double → quadruple → back
    # 0: MOV R1, #7
    # 1: CALL #4    (call quadruple at 4)
    # 2: HALT
    # double (addr 3):
    # 3: ADD R1, R1, R1 → RET (overlap trick fails; use dedicated addresses)
    # Let's be explicit:
    # main:
    # 0: MOV R1, #7
    # 1: CALL #5           → call quad
    # 2: HALT
    # double (addr 3):
    # 3: ADD R1, R1, R1
    # 4: RET
    # quad (addr 5):
    # 5: CALL #3           → call double (R1 *= 2)
    # 6: CALL #3           → call double again (R1 *= 2)
    # 7: RET
    prog = [
        Instr("MOV", "R1", imm=7),         # 0
        Instr("CALL", imm=5),               # 1 → quad
        Instr("HALT"),                       # 2
        # double:
        Instr("ADD", "R1", "R1", "R1"),     # 3: R1 *= 2
        Instr("RET"),                         # 4
        # quad:
        Instr("CALL", imm=3),               # 5 → double
        Instr("CALL", imm=3),               # 6 → double
        Instr("RET"),                         # 7
    ]
    cpu = CPU2048()
    cpu.load_program(prog)
    result = cpu.run()
    got = result["R1"]
    want = 7 * 4  # 28
    assert got == want, f"Nested CALL fail: got {got}, want {want}"
    print(f"  [PASS] Nested CALL/RET: 7 -> 28 (x4)")


def _test_branch_max():
    """Branching: implement max(a, b) using CMP + JG."""
    def run_max(a: int, b: int) -> int:
        # R1=a, R2=b, R0=max
        # if R1 > R2 → R0 = R1 else R0 = R2
        prog = [
            Instr("MOV", "R1", imm=a),           # 0
            Instr("MOV", "R2", imm=b),            # 1
            Instr("CMP", "R1", "R2"),              # 2: R1 - R2, set flags
            Instr("JG",  imm=6),                    # 3: if R1>R2 goto 6
            Instr("MOV", "R0", "R2"),              # 4: R0 = R2
            Instr("JMP", imm=7),                    # 5
            Instr("MOV", "R0", "R1"),              # 6: R0 = R1
            Instr("HALT"),                          # 7
        ]
        cpu = CPU2048()
        cpu.load_program(prog)
        return cpu.run()["R0"]

    assert run_max(100, 200) == 200, "max(100,200) failed"
    assert run_max(500, 200) == 500, "max(500,200) failed"
    assert run_max(42,   42) ==  42, "max(42,42) failed"
    print("  [PASS] CMP+JG: max(a,b) correct for all three cases")


def _test_shift_operations():
    """SHL and SHR must match Python << and >> for 2048-bit values."""
    val  = 0xABCD_EF01_2345_6789
    want_l = (val << 100) & WORD_MASK
    want_r = val >> 13

    prog = [
        Instr("MOV", "R1", imm=val),
        Instr("MOV", "R2", imm=val),
        Instr("SHL", "R1", "R1", imm=100),   # R1 = val << 100
        Instr("SHR", "R2", "R2", imm=13),    # R2 = val >> 13
        Instr("HALT"),
    ]
    cpu = CPU2048()
    cpu.load_program(prog)
    result = cpu.run()
    assert result["R1"] == want_l, f"SHL fail: got {result['R1']}, want {want_l}"
    assert result["R2"] == want_r, f"SHR fail: got {result['R2']}, want {want_r}"
    print(f"  [PASS] SHL 100 bits and SHR 13 bits: exact")


def _test_memory_load_store():
    """LOAD and STORE round-trip with a 2048-bit value."""
    val  = (1 << 2000) + 0xC0FFEE
    addr = 42

    prog = [
        Instr("MOV",   "R1", imm=val),    # 0: R1 = large value
        Instr("MOV",   "R2", imm=addr),   # 1: R2 = address
        Instr("STORE", "R1", "R2"),        # 2: mem[42] = R1
        Instr("MOV",   "R1", imm=0),      # 3: clobber R1
        Instr("LOAD",  "R1", "R2"),        # 4: R1 = mem[42]
        Instr("HALT"),
    ]
    cpu = CPU2048()
    cpu.load_program(prog)
    result = cpu.run()
    got = result["R1"]
    assert got == val, f"LOAD/STORE fail: got {got}, want {val}"
    print(f"  [PASS] LOAD/STORE: {val.bit_length()}-bit value round-trips")


def _test_xor_not():
    """XOR and NOT are inverses: NOT(a) XOR NOT(b) == a XOR b."""
    a = 0xDEAD_BEEF_1234_5678
    b = 0xCAFE_BABE_ABCD_EF01

    want_xor = (a ^ b) & WORD_MASK
    na = (~a) & WORD_MASK
    nb = (~b) & WORD_MASK
    want_xor_neg = na ^ nb  # should equal a ^ b

    prog = [
        Instr("MOV", "R1", imm=a),
        Instr("MOV", "R2", imm=b),
        Instr("XOR", "R0", "R1", "R2"),    # R0 = a ^ b
        Instr("NOT", "R3", "R1"),           # R3 = ~a
        Instr("NOT", "R4", "R2"),           # R4 = ~b
        Instr("XOR", "R5", "R3", "R4"),    # R5 = ~a ^ ~b  (should == R0)
        Instr("HALT"),
    ]
    cpu = CPU2048()
    cpu.load_program(prog)
    result = cpu.run()

    assert result["R0"] == want_xor, f"XOR fail: got {result['R0']}, want {want_xor}"
    assert result["R5"] == result["R0"], \
        f"NOT/XOR identity fail: R5={result['R5']} != R0={result['R0']}"
    print(f"  [PASS] XOR, NOT: identity (~a ^ ~b == a ^ b) holds")


def _test_invmod():
    """INVMOD: a × a^{-1} ≡ 1 (mod p)."""
    # p = 2^127 - 1  (Mersenne prime M127)
    p = (1 << 127) - 1
    a = 0xFEED_FACE_DEAD_BEEF_1234_5678
    want_inv = pow(a, -1, p)
    want_product = (a * want_inv) % p   # must be 1

    prog = [
        Instr("MOV",    "R1", imm=a),
        Instr("MOV",    "R2", imm=p),
        Instr("INVMOD", "R0", "R1", "R2"),     # R0 = a^{-1} mod p
        Instr("MULMOD", "R3", "R1", "R0", "R2"), # R3 = a × a^{-1} mod p
        Instr("HALT"),
    ]
    cpu = CPU2048()
    cpu.load_program(prog)
    result = cpu.run()

    got_inv     = result["R0"]
    got_product = result["R3"]
    assert got_inv     == want_inv,     f"INVMOD fail: got {got_inv}, want {want_inv}"
    assert got_product == 1,            f"INVMOD product fail: a × a^(-1) = {got_product}, want 1"
    print(f"  [PASS] INVMOD: a * a^{{-1}} == 1 (mod M127)")


def _test_vl_orbit_estimator_linear():
    """
    VL estimator recovers an arithmetic progression over Z/(2^2048)Z.

    Math:
        x(n)=a+n*d has recurrence x(n+2)=2*x(n+1)-x(n),
        so (c1,c2)=(2,-1 mod 2^2048).
    """
    a = WORD_MASK - 9
    d = (1 << 2000) + 123
    seq = [(a + n * d) & WORD_MASK for n in range(12)]
    fit = OrbitEstimator2048().fit_sequence("R1", seq)
    assert fit.key is not None, "VL linear fit failed to produce an orbit key"
    assert fit.key.signature == (2, WORD_MODULUS - 1), \
        f"VL linear key mismatch: got {fit.key.signature}"
    assert fit.match_rate == 1.0, f"VL linear match rate {fit.match_rate}, want 1.0"
    assert fit.predict_at(11) == seq[11], "VL linear daemon prediction mismatch"
    print("  [PASS] VL orbit estimator: arithmetic progression recovered")


def _test_vl_orbit_estimator_geometric():
    """
    VL estimator recovers a geometric progression over Z/(2^2048)Z.

    Math:
        x(n)=a*r^n has recurrence x(n+2)=r*x(n+1)+0*x(n),
        so (c1,c2)=(r,0) when a is invertible in Z/(2^2048)Z.
    """
    a = 5
    ratio = 3
    seq = [(a * pow(ratio, n, WORD_MODULUS)) & WORD_MASK for n in range(10)]
    fit = OrbitEstimator2048().fit_sequence("R2", seq)
    assert fit.key is not None, "VL geometric fit failed to produce an orbit key"
    assert fit.key.signature == (ratio, 0), \
        f"VL geometric key mismatch: got {fit.key.signature}"
    assert WordDaemon2048(fit.key).state_at(9) == seq[9], \
        "VL geometric daemon prediction mismatch"
    print("  [PASS] VL orbit estimator: geometric progression recovered")


def _test_cpu_trace_virtual_layer_fit():
    """
    CPU trace is fit into a register daemon after ordinary execution.

    Math:
        Repeated ADD #7 creates R1(t)=10+7*t after the MOV sample,
        hence the fitted law is x(t+2)=2*x(t+1)-x(t) mod 2^2048.
    """
    prog = [
        Instr("MOV", "R1", imm=10),
        Instr("ADD", "R1", "R1", imm=7),
        Instr("ADD", "R1", "R1", imm=7),
        Instr("ADD", "R1", "R1", imm=7),
        Instr("ADD", "R1", "R1", imm=7),
        Instr("ADD", "R1", "R1", imm=7),
    ]
    cpu = CPU2048()
    cpu.load_program(prog)
    cpu.run(trace=True, trace_registers=["R1"])
    fit = cpu.fit_virtual_layer(["R1"])["R1"]
    assert fit.key is not None, "CPU trace VL fit failed"
    assert fit.start_index == 1, f"Expected VL fit to start after MOV, got {fit.start_index}"
    assert fit.match_rate == 1.0, f"CPU trace VL match rate {fit.match_rate}, want 1.0"
    assert fit.predict_at(6) == 45, f"CPU trace VL prediction got {fit.predict_at(6)}, want 45"
    print("  [PASS] CPU trace -> VL daemon fit: R1 linear law recovered")


def _test_assembler_bytecode_roundtrip():
    """
    Assembly, bytecode, and execution must agree on one program.

    Math:
        decode(encode(assemble(S))) = assemble(S)
        run(assemble(S)) = run(decode(encode(assemble(S)))).
    """
    source = """
        MOV R1, #5
        MOV R2, #0
    loop:
        ADD R2, R2, R1
        SUB R1, R1, #1
        CMP R1, #0
        JNE loop
        MOV R10, #100
        STORE R2, [R10 + #3]
        LOAD R3, [R10 + #3]
        HALT
    """
    program = assemble_program(source)
    bytecode = encode_program(program)
    decoded = decode_program(bytecode)
    disassembled = disassemble_program(program)
    reparsed = assemble_program(disassembled)

    assert decoded == program, "Bytecode decode(encode(program)) mismatch"
    assert reparsed == program, "Disassembly did not parse back to the same program"

    cpu_from_asm = CPU2048()
    cpu_from_asm.load_assembly(source)
    got_asm = cpu_from_asm.run()

    cpu_from_bc = CPU2048()
    cpu_from_bc.load_bytecode(bytecode)
    got_bc = cpu_from_bc.run()

    assert got_asm["R2"] == 15 and got_asm["R3"] == 15, \
        f"Assembly execution mismatch: R2={got_asm['R2']} R3={got_asm['R3']}"
    assert got_bc["R2"] == got_asm["R2"] and got_bc["R3"] == got_asm["R3"], \
        "Bytecode execution diverged from assembly execution"
    print("  [PASS] Assembly -> bytecode -> execution round-trip verified")


def _test_bytecode_large_immediate_and_negative_offset():
    """
    Bytecode must preserve full-width immediates and signed offsets.

    Math:
        imm = 2^2047 + 123 is encoded as abs(imm) bytes and decoded exactly;
        memory address = R2 - 7 mod 2^2048.
    """
    val = (1 << 2047) + 123
    source = f"""
        MOV R1, #{val}
        MOV R2, #500
        STORE R1, [R2 - #7]
        LOAD R3, [R2 - #7]
        HALT
    """
    program = assemble_program(source)
    bytecode = encode_program(program)
    decoded = decode_program(bytecode)
    assert decoded == program, "Large-immediate bytecode round-trip mismatch"

    cpu = CPU2048()
    cpu.load_bytecode(bytecode)
    result = cpu.run()
    assert result["R3"] == val, f"Large immediate load/store got {result['R3']}, want {val}"
    assert cpu.mem[493] == val, "Negative memory offset did not address R2-7"
    print("  [PASS] Bytecode large immediate and negative memory offset verified")


def _test_vl_branch_segmentation():
    """
    VL segmentation must split a trace at taken control-flow jumps.

    Math:
        Inside a straight-line segment IP(t+1)=IP(t)+1.
        A taken loop branch violates that affine law and starts a new segment.
    """
    source = """
        MOV R1, #4
        MOV R2, #0
    loop:
        ADD R2, R2, R1
        SUB R1, R1, #1
        CMP R1, #0
        JNE loop
        HALT
    """
    cpu = CPU2048()
    cpu.load_assembly(source)
    cpu.run(trace=True, trace_registers=["R1", "R2"])
    segments = cpu.segment_virtual_layer(["R1", "R2"])

    assert len(segments) >= 2, "Loop trace did not create multiple VL segments"
    assert any(seg.entry_ip == 2 and seg.start_index > 0 for seg in segments), \
        "Taken JNE did not start a segment at loop entry IP=2"

    for seg in segments:
        for idx in range(seg.start_index + 1, seg.end_index):
            prev_ip = cpu.trace[idx - 1]["ip"]
            ip = cpu.trace[idx]["ip"]
            assert ip == prev_ip + 1, \
                f"Segment {seg.start_index}:{seg.end_index} contains IP discontinuity {prev_ip}->{ip}"

    assert cpu.rf.rs("R2") == 10, f"Loop sum result got {cpu.rf.rs('R2')}, want 10"
    print("  [PASS] VL branch segmentation: taken loop jumps split trajectory blocks")


def _test_io_ports_assembly_bytecode():
    """
    IN/OUT must connect assembly and bytecode programs to host devices.

    Math:
        IN R1,#7 = D_in(7), ADD projects into Z/(2^2048)Z,
        OUT #8,R2 applies D_out(8,R2).
    """
    writes: List[Tuple[int, int]] = []
    source = """
        IN R1, #7
        ADD R2, R1, #1
        OUT #8, R2
        HALT
    """
    program = assemble_program(source)
    bytecode = encode_program(program)
    assert decode_program(bytecode) == program, "IO bytecode round-trip mismatch"

    cpu = CPU2048()
    cpu.attach_port(7, read_fn=lambda _cpu, _port: 41)
    cpu.attach_port(8, write_fn=lambda _cpu, port, value: writes.append((port, value)))
    cpu.load_bytecode(bytecode)
    result = cpu.run()

    assert result["R1"] == 41, f"IN got {result['R1']}, want 41"
    assert result["R2"] == 42, f"ADD after IN got {result['R2']}, want 42"
    assert writes == [(8, 42)], f"OUT writes mismatch: {writes}"
    print("  [PASS] IO ports: assembly/bytecode IN and OUT verified")


def _test_mmio_load_store_device():
    """
    LOAD/STORE must route memory-mapped addresses through device hooks.

    Math:
        LOAD at address 100 observes f_read(100)=11.
        STORE at address 101 sends 42 mod 2^2048 to f_write.
    """
    writes: List[Tuple[int, int]] = []
    source = """
        LOAD R1, [R0 + #100]
        ADD R2, R1, #31
        STORE R2, [R0 + #101]
        HALT
    """
    cpu = CPU2048()
    cpu.attach_mmio(100, read_fn=lambda _cpu, _addr: 11)
    cpu.attach_mmio(101, write_fn=lambda _cpu, addr, value: writes.append((addr, value)))
    cpu.load_assembly(source)
    result = cpu.run()

    assert result["R1"] == 11, f"MMIO LOAD got {result['R1']}, want 11"
    assert result["R2"] == 42, f"MMIO computed {result['R2']}, want 42"
    assert writes == [(101, 42)], f"MMIO write mismatch: {writes}"
    print("  [PASS] Memory-mapped IO: LOAD/STORE device hooks verified")


def _test_software_interrupt_iret():
    """
    INT/VEC/IRET must call a handler and return to the interrupted program.

    Math:
        INT v pushes (IP+1,status), sets IP=IVT[v], and IRET restores
        status then IP.  The net control path is main -> handler -> main+1.
    """
    source = """
        MOV R10, #5
        MOV R11, #handler
        VEC R10, R11
        MOV R1, #10
        INT #5
        ADD R2, R1, #1
        HALT
    handler:
        ADD R1, R1, #32
        IRET
    """
    cpu = CPU2048()
    cpu.load_assembly(source)
    result = cpu.run()

    assert result["R1"] == 42, f"Interrupt handler got R1={result['R1']}, want 42"
    assert result["R2"] == 43, f"Post-IRET instruction got R2={result['R2']}, want 43"
    assert result[REG_SP] == _SP_INIT, f"IRET did not restore SP: {result[REG_SP]}"
    print("  [PASS] Software interrupt: VEC/INT/IRET round-trip verified")


def _test_external_interrupt_queue():
    """
    Host-requested interrupts must be serviced before instruction fetch.

    Math:
        If queue=[v] and IE=1 before fetch at IP=k, then the CPU transitions
        to IVT[v] with return_ip=k; IRET resumes the original instruction.
    """
    program = assemble_program("""
        MOV R1, #1
        ADD R1, R1, #1
        HALT
    irq:
        ADD R5, R5, #99
        IRET
    """)
    cpu = CPU2048()
    cpu.load_program(program)
    cpu.set_interrupt_vector(9, 3)
    cpu.request_interrupt(9)
    result = cpu.run()

    assert result["R5"] == 99, f"External IRQ handler got R5={result['R5']}, want 99"
    assert result["R1"] == 2, f"External IRQ did not resume main program: R1={result['R1']}"
    assert cpu.last_interrupt_vector == 9, f"Last IRQ vector {cpu.last_interrupt_vector}, want 9"
    print("  [PASS] External interrupt queue: pre-fetch IRQ service verified")


def _test_thermal_x86_bridge_fibonacci_equivalence():
    """
    Thermal x86 Fibonacci must execute equivalently on CPU2048.

    Math:
        e(gamma_x86(t)) = gamma_CPU2048(t) for the embedded registers
        RAX, RBX, RCX, RDX on this low-word, non-overflowing program.
    """
    from thermal_x86_decoder import ThermalInstruction, ThermalX86Decoder

    fib_program = [
        ThermalInstruction("MOV", "RCX", imm=10),
        ThermalInstruction("MOV", "RAX", imm=1),
        ThermalInstruction("MOV", "RBX", imm=0),
        ThermalInstruction("MOV", "RDX", "RAX"),
        ThermalInstruction("ADD", "RAX", "RBX"),
        ThermalInstruction("MOV", "RBX", "RDX"),
        ThermalInstruction("DEC", "RCX"),
        ThermalInstruction("CMP", "RCX", imm=0),
        ThermalInstruction("JNE", imm=3),
        ThermalInstruction("NOP"),
    ]

    thermal = ThermalX86Decoder()
    thermal_snapshot = thermal.execute_program(fib_program, verbose=False)

    cpu, cpu_snapshot = run_thermal_program_on_cpu2048(fib_program, trace=True)
    for reg in ("RAX", "RBX", "RCX", "RDX"):
        assert cpu_snapshot[reg] == thermal_snapshot[reg], \
            f"Thermal bridge mismatch {reg}: CPU2048={cpu_snapshot[reg]} thermal={thermal_snapshot[reg]}"

    encoded = encode_program(translate_thermal_program(fib_program))
    cpu_from_bytecode = CPU2048()
    cpu_from_bytecode.load_bytecode(encoded)
    bytecode_snapshot = cpu2048_snapshot_to_thermal_hex(cpu_from_bytecode.run())
    assert bytecode_snapshot["RAX"] == thermal_snapshot["RAX"], \
        "Thermal bridge bytecode path changed RAX"

    segments = cpu.segment_virtual_layer([
        THERMAL_X86_TO_CPU2048_REG["RAX"],
        THERMAL_X86_TO_CPU2048_REG["RCX"],
    ])
    assert any(seg.entry_ip == 3 and seg.start_index > 0 for seg in segments), \
        "Translated thermal loop did not create a VL segment at loop entry"
    print("  [PASS] Thermal x86 bridge: Fibonacci matches CPU2048 and bytecode path")


def _test_thermal_x86_bridge_arithmetic_equivalence():
    """
    Shared arithmetic thermal x86 ops must match on CPU2048.

    Math:
        For values below 2^64 without overflow-observed flags,
        pi_64(CPU2048(T(op))(e(x))) = ThermalX86(op)(x).
    """
    from thermal_x86_decoder import ThermalInstruction, ThermalX86Decoder

    program = [
        ThermalInstruction("MOV", "RAX", imm=0x1234),
        ThermalInstruction("MOV", "RBX", imm=0x55),
        ThermalInstruction("ADD", "RAX", "RBX"),
        ThermalInstruction("XOR", "RAX", "RBX"),
        ThermalInstruction("AND", "RAX", "RBX"),
        ThermalInstruction("OR", "RAX", "RBX"),
        ThermalInstruction("SHL", "RAX", imm=2),
        ThermalInstruction("SHR", "RAX", imm=1),
        ThermalInstruction("CMP", "RAX", imm=0),
        ThermalInstruction("JG", imm=11),
        ThermalInstruction("MOV", "RDX", imm=0),
        ThermalInstruction("MOV", "RDX", imm=1),
    ]

    thermal = ThermalX86Decoder()
    thermal_snapshot = thermal.execute_program(program, verbose=False)
    _, cpu_snapshot = run_thermal_program_on_cpu2048(program)

    for reg in ("RAX", "RBX", "RDX"):
        assert cpu_snapshot[reg] == thermal_snapshot[reg], \
            f"Thermal arithmetic bridge mismatch {reg}: CPU2048={cpu_snapshot[reg]} thermal={thermal_snapshot[reg]}"
    print("  [PASS] Thermal x86 bridge: arithmetic/control subset matches")


def _test_thermal_x86_bridge_64bit_overflow_equivalence():
    """
    Thermal x86 bridge must preserve 64-bit wraparound and branch flags.

    Math:
        In Z/(2^64)Z, (2^64-1)+1 = 0 and 0-1 = 2^64-1.
        The translated CPU2048 program uses ADD64/SUB64/CMP64 so ZF and
        low-word results match the thermal x86 execution.
    """
    from thermal_x86_decoder import ThermalInstruction, ThermalX86Decoder

    program = [
        ThermalInstruction("MOV", "RAX", imm=0xFFFF_FFFF_FFFF_FFFF),
        ThermalInstruction("ADD", "RAX", imm=1),
        ThermalInstruction("JNE", imm=8),
        ThermalInstruction("MOV", "RDX", imm=1),
        ThermalInstruction("SUB", "RAX", imm=1),
        ThermalInstruction("CMP", "RAX", imm=-1),
        ThermalInstruction("JE", imm=9),
        ThermalInstruction("MOV", "RDX", imm=0),
        ThermalInstruction("MOV", "RDX", imm=0),
        ThermalInstruction("NOP"),
    ]

    thermal = ThermalX86Decoder()
    thermal_snapshot = thermal.execute_program(program, verbose=False)

    translated = translate_thermal_program(program)
    assert any(instr.op == "ADD64" for instr in translated), "Bridge did not emit ADD64"
    assert any(instr.op == "SUB64" for instr in translated), "Bridge did not emit SUB64"
    assert any(instr.op == "CMP64" for instr in translated), "Bridge did not emit CMP64"

    cpu = CPU2048()
    cpu.load_bytecode(encode_program(translated))
    cpu_snapshot = cpu2048_snapshot_to_thermal_hex(cpu.run())

    for reg in ("RAX", "RDX"):
        assert cpu_snapshot[reg] == thermal_snapshot[reg], \
            f"Thermal overflow bridge mismatch {reg}: CPU2048={cpu_snapshot[reg]} thermal={thermal_snapshot[reg]}"
    assert cpu_snapshot["RAX"] == "0xffffffffffffffff", \
        f"Expected wrapped RAX=2^64-1, got {cpu_snapshot['RAX']}"
    assert cpu_snapshot["RDX"] == "0x0000000000000001", \
        f"Expected branch-confirmed RDX=1, got {cpu_snapshot['RDX']}"
    print("  [PASS] Thermal x86 bridge: 64-bit overflow and branch flags match")


def _test_x86_byte_decoder_fibonacci_bridge():
    """
    Raw x86-64 bytes must decode into the thermal bridge and run on CPU2048.

    Math:
        The short branch displacement satisfies target_byte = next_byte + rel8.
        The decoder maps target_byte=30 to instruction index 3 before execution.
    """
    from thermal_x86_decoder import ThermalX86Decoder

    x86_bytes = (
        b"\x48\xb9" + (10).to_bytes(8, "little") +          # mov rcx, 10
        b"\x48\xb8" + (1).to_bytes(8, "little") +           # mov rax, 1
        b"\x48\xbb" + (0).to_bytes(8, "little") +           # mov rbx, 0
        b"\x48\x89\xc2" +                                   # mov rdx, rax
        b"\x48\x01\xd8" +                                   # add rax, rbx
        b"\x48\x89\xd3" +                                   # mov rbx, rdx
        b"\x48\xff\xc9" +                                   # dec rcx
        b"\x48\x83\xf9\x00" +                               # cmp rcx, 0
        b"\x75\xee" +                                       # jne byte offset 30
        b"\x90"                                             # nop
    )

    thermal_program = decode_x86_64_bytes_to_thermal(x86_bytes)
    assert thermal_program[8].imm == 3, f"JNE target got {thermal_program[8].imm}, want 3"

    thermal_snapshot = ThermalX86Decoder().execute_program(thermal_program, verbose=False)
    cpu, cpu_snapshot = run_x86_64_bytes_on_cpu2048(x86_bytes, trace=True)
    assert cpu_snapshot["RAX"] == thermal_snapshot["RAX"] == "0x0000000000000059", \
        f"Decoded x86 Fibonacci mismatch: CPU={cpu_snapshot['RAX']} thermal={thermal_snapshot['RAX']}"

    segments = cpu.segment_virtual_layer([
        THERMAL_X86_TO_CPU2048_REG["RAX"],
        THERMAL_X86_TO_CPU2048_REG["RCX"],
    ])
    assert any(seg.entry_ip == 3 and seg.start_index > 0 for seg in segments), \
        "Decoded x86 loop did not produce a VL segment at instruction index 3"
    print("  [PASS] x86 byte decoder: Fibonacci bytes execute through CPU2048 bridge")


def _test_x86_byte_decoder_overflow_bytecode_path():
    """
    Raw x86-64 overflow bytes must preserve low-word semantics through bytecode.

    Math:
        Decode(bytes)=P, encode(T(P)) round-trips through CPU2048 bytecode,
        and pi_64(RAX)=2^64-1 after ADD/SUB wraparound.
    """
    from thermal_x86_decoder import ThermalX86Decoder

    x86_bytes = (
        b"\x48\xb8" + (0xFFFF_FFFF_FFFF_FFFF).to_bytes(8, "little") +  # mov rax,-1
        b"\x48\x83\xc0\x01" +                                          # add rax,1
        b"\x75\x14" +                                                  # jne bad
        b"\x48\xba" + (1).to_bytes(8, "little") +                      # mov rdx,1
        b"\x48\x83\xe8\x01" +                                          # sub rax,1
        b"\x48\x83\xf8\xff" +                                          # cmp rax,-1
        b"\x74\x0a" +                                                  # je done
        b"\x48\xba" + (0).to_bytes(8, "little") +                      # bad: mov rdx,0
        b"\x90"                                                        # done: nop
    )

    thermal_program = decode_x86_64_bytes_to_thermal(x86_bytes)
    thermal_snapshot = ThermalX86Decoder().execute_program(thermal_program, verbose=False)
    cpu_program = decode_x86_64_bytes_to_cpu2048(x86_bytes)
    assert any(instr.op == "ADD64" for instr in cpu_program), "Decoded byte program did not emit ADD64"
    assert any(instr.op == "CMP64" for instr in cpu_program), "Decoded byte program did not emit CMP64"

    cpu = CPU2048()
    cpu.load_bytecode(encode_program(cpu_program))
    cpu_snapshot = cpu2048_snapshot_to_thermal_hex(cpu.run())

    assert cpu_snapshot["RAX"] == thermal_snapshot["RAX"] == "0xffffffffffffffff", \
        f"Decoded overflow RAX mismatch: CPU={cpu_snapshot['RAX']} thermal={thermal_snapshot['RAX']}"
    assert cpu_snapshot["RDX"] == thermal_snapshot["RDX"] == "0x0000000000000001", \
        f"Decoded overflow RDX mismatch: CPU={cpu_snapshot['RDX']} thermal={thermal_snapshot['RDX']}"
    print("  [PASS] x86 byte decoder: overflow bytes survive CPU2048 bytecode path")


def _test_protected_memory_read_trap():
    """
    User-mode LOAD from a no-read region must trap before writeback.

    Math:
        P([200,201), read)=0 implies transition to IVT[FAULT_VECTOR],
        with R28=FAULT_READ and R29=200.
    """
    source = """
        MOV R10, #255
        MOV R11, #handler
        VEC R10, R11
        USER
        LOAD R1, [R0 + #200]
        MOV R2, #999
        HALT
    handler:
        MOV R3, R28
        MOV R4, R29
        HALT
    """
    cpu = CPU2048()
    cpu.load_assembly(source)
    cpu.add_memory_region(200, 201, read=False, write=True, execute=True, name="no-read")
    result = cpu.run(trace=True, trace_registers=["R1", "R3", "R4"])

    assert result["R1"] == 0, "Faulting LOAD wrote a value to R1"
    assert result["R2"] == 0, "Instruction after trapped LOAD executed unexpectedly"
    assert result["R3"] == FAULT_READ, f"Fault cause got {result['R3']}, want {FAULT_READ}"
    assert result["R4"] == 200, f"Fault address got {result['R4']}, want 200"
    assert cpu.privilege == PRIV_KERNEL, "Trap handler did not run in kernel mode"
    assert any(row["op"] == "TRAP" for row in cpu.trace), "Fault trap was not recorded in trace"
    print("  [PASS] Protection: user LOAD no-read region traps with cause/address")


def _test_protected_memory_write_trap():
    """
    User-mode STORE to a no-write region must trap and leave memory unchanged.

    Math:
        P([300,301), write)=0 implies mem[300] is invariant under STORE.
    """
    source = """
        MOV R10, #255
        MOV R11, #handler
        VEC R10, R11
        MOV R1, #1234
        USER
        STORE R1, [R0 + #300]
        HALT
    handler:
        MOV R3, R28
        MOV R4, R29
        HALT
    """
    cpu = CPU2048()
    cpu.load_assembly(source)
    cpu.mem[300] = 77
    cpu.add_memory_region(300, 301, read=True, write=False, execute=True, name="no-write")
    result = cpu.run()

    assert cpu.mem[300] == 77, f"Faulting STORE changed memory to {cpu.mem[300]}"
    assert result["R3"] == FAULT_WRITE, f"Fault cause got {result['R3']}, want {FAULT_WRITE}"
    assert result["R4"] == 300, f"Fault address got {result['R4']}, want 300"
    print("  [PASS] Protection: user STORE no-write region traps without mutation")


def _test_execute_protection_trap():
    """
    Execute permission must be checked before fetching an instruction.

    Math:
        P([4,5), execute)=0 prevents instruction 4 from executing and
        transfers control to IVT[FAULT_VECTOR].
    """
    source = """
        MOV R10, #255
        MOV R11, #handler
        VEC R10, R11
        USER
        MOV R1, #123
    handler:
        MOV R2, R28
        MOV R3, R29
        HALT
    """
    cpu = CPU2048()
    cpu.load_assembly(source)
    cpu.add_memory_region(4, 5, read=True, write=True, execute=False, name="no-exec")
    result = cpu.run()

    assert result["R1"] == 0, "No-execute instruction ran unexpectedly"
    assert result["R2"] == FAULT_EXECUTE, f"Fault cause got {result['R2']}, want {FAULT_EXECUTE}"
    assert result["R3"] == 4, f"Fault IP got {result['R3']}, want 4"
    print("  [PASS] Protection: no-execute instruction traps before fetch")


def _test_user_interrupt_iret_restores_privilege():
    """
    IRET must restore the interrupted privilege mode.

    Math:
        status includes bit PRIV_USER.  INT from user pushes that bit,
        handler runs as kernel, and IRET restores privilege=user.
    """
    source = """
        MOV R10, #5
        MOV R11, #handler
        VEC R10, R11
        USER
        INT #5
        MOV R2, #1
        HALT
    handler:
        MOV R1, #42
        IRET
    """
    cpu = CPU2048()
    cpu.load_assembly(source)
    result = cpu.run()

    assert result["R1"] == 42, f"Handler result got {result['R1']}, want 42"
    assert result["R2"] == 1, "Main program did not resume after IRET"
    assert cpu.privilege == PRIV_USER, f"IRET restored privilege {cpu.privilege}, want user"
    print("  [PASS] Protection: IRET restores interrupted user privilege")


def run_tests(verbose: bool = False):
    print("=" * 68)
    print("cpu2048_rns  Test Suite")
    print(f"  Word width  : {WORD_BITS} bits")
    print(f"  RNS channels: {NUM_CHANNELS}")
    print(f"  Moduli range: [{RNS_MODULI[0]}, {RNS_MODULI[-1]}]")
    print(f"  Dynamic range: {_MODULI_PRODUCT.bit_length()} bits "
          f"(product of {NUM_CHANNELS} primes)")
    print("=" * 68)

    suite = [
        _test_rns_product_bound,
        _test_moduli_are_prime,
        _test_roundtrip_random,
        _test_rns_arithmetic_correctness,
        _test_mul_full_width_wrap,
        _test_neg,
        _test_fibonacci_small,
        _test_fibonacci_large,
        _test_powmod_toy_rsa,
        _test_powmod_512bit,
        _test_mulmod_large,
        _test_gcd_large,
        _test_call_ret,
        _test_nested_calls,
        _test_branch_max,
        _test_shift_operations,
        _test_memory_load_store,
        _test_xor_not,
        _test_invmod,
        _test_vl_orbit_estimator_linear,
        _test_vl_orbit_estimator_geometric,
        _test_cpu_trace_virtual_layer_fit,
        _test_assembler_bytecode_roundtrip,
        _test_bytecode_large_immediate_and_negative_offset,
        _test_vl_branch_segmentation,
        _test_io_ports_assembly_bytecode,
        _test_mmio_load_store_device,
        _test_software_interrupt_iret,
        _test_external_interrupt_queue,
        _test_thermal_x86_bridge_fibonacci_equivalence,
        _test_thermal_x86_bridge_arithmetic_equivalence,
        _test_thermal_x86_bridge_64bit_overflow_equivalence,
        _test_x86_byte_decoder_fibonacci_bridge,
        _test_x86_byte_decoder_overflow_bytecode_path,
        _test_protected_memory_read_trap,
        _test_protected_memory_write_trap,
        _test_execute_protection_trap,
        _test_user_interrupt_iret_restores_privilege,
    ]

    passed = failed = 0
    for test in suite:
        try:
            test()
            passed += 1
        except Exception as exc:
            failed += 1
            print(f"  [FAIL] {test.__name__}: {exc}")

    print("=" * 68)
    print(f"  Results: {passed}/{passed + failed} passed, {failed} failed")
    print("=" * 68)
    return failed


# ====================================================================
# Entry point
# ====================================================================

if __name__ == "__main__":
    import sys
    failures = run_tests(verbose="--verbose" in sys.argv)
    sys.exit(failures)
