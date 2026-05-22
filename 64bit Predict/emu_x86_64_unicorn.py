"""
emu_x86_64_unicorn.py — x86-64 (AMD64) Emulator for Virtual Layer

Leverages the Unicorn Engine (QEMU-based) for 100% bit-exact hardware behavior.
Provides instruction-level hooks to extract structural byte snapshots (144 bytes).

State Algebra:
    (Z/2^64 Z)^18
    Registers: RAX, RBX, RCX, RDX, RSI, RDI, RBP, RSP, R8-R15, RIP, EFLAGS
    Snapshot = 18 * 8 = 144 bytes.
"""
import struct
from typing import List
from unicorn import Uc, UC_ARCH_X86, UC_MODE_64, UC_HOOK_CODE
from unicorn.x86_const import (
    UC_X86_REG_RAX, UC_X86_REG_RBX, UC_X86_REG_RCX, UC_X86_REG_RDX,
    UC_X86_REG_RSI, UC_X86_REG_RDI, UC_X86_REG_RBP, UC_X86_REG_RSP,
    UC_X86_REG_R8, UC_X86_REG_R9, UC_X86_REG_R10, UC_X86_REG_R11,
    UC_X86_REG_R12, UC_X86_REG_R13, UC_X86_REG_R14, UC_X86_REG_R15,
    UC_X86_REG_RIP, UC_X86_REG_EFLAGS
)

# Ordered mapping for contiguous byte extraction
X86_64_REGS = [
    UC_X86_REG_RAX, UC_X86_REG_RBX, UC_X86_REG_RCX, UC_X86_REG_RDX,
    UC_X86_REG_RSI, UC_X86_REG_RDI, UC_X86_REG_RBP, UC_X86_REG_RSP,
    UC_X86_REG_R8, UC_X86_REG_R9, UC_X86_REG_R10, UC_X86_REG_R11,
    UC_X86_REG_R12, UC_X86_REG_R13, UC_X86_REG_R14, UC_X86_REG_R15,
    UC_X86_REG_RIP, UC_X86_REG_EFLAGS
]

LOAD_ADDR = 0x1000000
MEMORY_SIZE = 2 * 1024 * 1024  # 2MB


class X86_64Emulator:
    def __init__(self):
        # Initialize Unicorn Engine for x86-64
        self.mu = Uc(UC_ARCH_X86, UC_MODE_64)
        # Map 2MB of memory
        self.mu.mem_map(LOAD_ADDR, MEMORY_SIZE)

        self.snapshots: List[bytes] = []
        self.max_instructions = 0
        self.instruction_count = 0

        # Setup instruction hook
        self.mu.hook_add(UC_HOOK_CODE, self._hook_code)

    def _hook_code(self, uc: Uc, address: int, size: int, user_data):
        if self.instruction_count >= self.max_instructions:
            uc.emu_stop()
            return

        snap = bytearray()
        # Extract all 16 GPRs + RIP + EFLAGS (18 * 8 = 144 bytes)
        for reg in X86_64_REGS:
            val = uc.reg_read(reg)
            # Pack as 64-bit unsigned little-endian
            snap.extend(struct.pack('<Q', val & 0xFFFFFFFFFFFFFFFF))

        self.snapshots.append(bytes(snap))
        self.instruction_count += 1

    def load_and_run(self, program: bytes, num_instructions: int = 100) -> List[bytes]:
        # Reset state
        self.snapshots = []
        self.instruction_count = 0
        self.max_instructions = num_instructions

        # Write code to memory
        self.mu.mem_write(LOAD_ADDR, program)

        # Initialize RSP to the end of mapped memory
        self.mu.reg_write(UC_X86_REG_RSP, LOAD_ADDR + MEMORY_SIZE - 8)

        try:
            self.mu.emu_start(LOAD_ADDR, LOAD_ADDR + len(program))
        except Exception as e:
            print(f"Emulation stopped: {e}")

        return self.snapshots
