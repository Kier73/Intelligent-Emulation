"""
programs_rv32i.py

Test programs for the 32-bit RISC-V VL emulator.
Includes a minimal, bit-exact RV32I assembler to avoid external dependencies.
"""
import struct
from typing import Tuple

# --- Minimal RV32I Assembler ---
def add(rd, rs1, rs2):
    inst = (rs2 << 20) | (rs1 << 15) | (rd << 7) | 0x33
    return struct.pack('<I', inst)

def addi(rd, rs1, imm):
    inst = ((imm & 0xFFF) << 20) | (rs1 << 15) | (rd << 7) | 0x13
    return struct.pack('<I', inst)

def lui(rd, imm):
    inst = ((imm & 0xFFFFF) << 12) | (rd << 7) | 0x37
    return struct.pack('<I', inst)

def jal(rd, offset):
    offset = offset & 0x1FFFFF
    imm_enc = (((offset >> 20) & 1) << 31) | \
              (((offset >> 1) & 0x3FF) << 21) | \
              (((offset >> 11) & 1) << 20) | \
              (((offset >> 12) & 0xFF) << 12)
    inst = imm_enc | (rd << 7) | 0x6F
    return struct.pack('<I', inst)

def sw(rs2, offset, rs1):
    imm = offset & 0xFFF
    imm11_5 = (imm >> 5) & 0x7F
    imm4_0 = imm & 0x1F
    inst = (imm11_5 << 25) | (rs2 << 20) | (rs1 << 15) | (2 << 12) | (imm4_0 << 7) | 0x23
    return struct.pack('<I', inst)

# --- Test Programs ---

def linear_counter() -> Tuple[bytes, str]:
    """
    32-bit linear counter loop.
    x1 = x1 + 0x12345 (74565)
    Triggers cascades across 4-byte boundaries.
    """
    prog = bytearray()
    prog += add(1, 0, 0)         # add x1, x0, x0
    prog += lui(2, 0x12)         # lui x2, 0x12
    prog += addi(2, 2, 0x345)    # addi x2, x2, 0x345
    # Loop:
    prog += add(1, 1, 2)         # add x1, x1, x2
    prog += jal(0, -4)           # jal x0, -4
    return bytes(prog), "32-bit RV32I Linear Counter (x1 += 0x12345)"

def fibonacci() -> Tuple[bytes, str]:
    """
    32-bit Fibonacci sequence in registers.
    x1 = F(n-1), x2 = F(n), x3 = temp
    """
    prog = bytearray()
    prog += addi(1, 0, 0)        # addi x1, x0, 0
    prog += addi(2, 0, 1)        # addi x2, x0, 1
    # Loop:
    prog += add(3, 1, 2)         # add x3, x1, x2
    prog += add(1, 0, 2)         # add x1, x0, x2
    prog += add(2, 0, 3)         # add x2, x0, x3
    prog += jal(0, -12)          # jal x0, -12 (jump back 3 instructions)
    return bytes(prog), "32-bit RV32I Fibonacci (x1, x2)"

def memory_scatter() -> Tuple[bytes, str]:
    """
    32-bit indexed memory writes.
    x4 = pointer (0x11000)
    x5 = counter
    """
    prog = bytearray()
    prog += lui(4, 0x11)         # lui x4, 0x11 (0x11000)
    prog += add(5, 0, 0)         # add x5, x0, x0
    # Loop:
    prog += sw(5, 0, 4)          # sw x5, 0(x4)
    prog += addi(5, 5, 1)        # addi x5, x5, 1
    prog += addi(4, 4, 4)        # addi x4, x4, 4
    prog += jal(0, -12)          # jal x0, -12
    return bytes(prog), "32-bit RV32I Indexed Memory Scatter"
