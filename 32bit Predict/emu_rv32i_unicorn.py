"""
emu_rv32i_unicorn.py — RISC-V 32-bit Emulator for Virtual Layer

Leverages the Unicorn Engine (QEMU-based) for 100% bit-exact hardware behavior.
Provides instruction-level hooks to extract structural byte snapshots (132 bytes).

State Algebra:
    (Z/2^32 Z)^33
    Registers: x0 - x31, PC
    Snapshot = 33 * 4 = 132 bytes.
"""
import struct
from typing import List
from unicorn import Uc, UC_ARCH_RISCV, UC_MODE_RISCV32, UC_HOOK_CODE
from unicorn.riscv_const import (
    UC_RISCV_REG_PC,
    UC_RISCV_REG_X0, UC_RISCV_REG_X1, UC_RISCV_REG_X2, UC_RISCV_REG_X3,
    UC_RISCV_REG_X4, UC_RISCV_REG_X5, UC_RISCV_REG_X6, UC_RISCV_REG_X7,
    UC_RISCV_REG_X8, UC_RISCV_REG_X9, UC_RISCV_REG_X10, UC_RISCV_REG_X11,
    UC_RISCV_REG_X12, UC_RISCV_REG_X13, UC_RISCV_REG_X14, UC_RISCV_REG_X15,
    UC_RISCV_REG_X16, UC_RISCV_REG_X17, UC_RISCV_REG_X18, UC_RISCV_REG_X19,
    UC_RISCV_REG_X20, UC_RISCV_REG_X21, UC_RISCV_REG_X22, UC_RISCV_REG_X23,
    UC_RISCV_REG_X24, UC_RISCV_REG_X25, UC_RISCV_REG_X26, UC_RISCV_REG_X27,
    UC_RISCV_REG_X28, UC_RISCV_REG_X29, UC_RISCV_REG_X30, UC_RISCV_REG_X31
)

# Ordered mapping for contiguous byte extraction
RV32_REGS = [
    UC_RISCV_REG_X0, UC_RISCV_REG_X1, UC_RISCV_REG_X2, UC_RISCV_REG_X3,
    UC_RISCV_REG_X4, UC_RISCV_REG_X5, UC_RISCV_REG_X6, UC_RISCV_REG_X7,
    UC_RISCV_REG_X8, UC_RISCV_REG_X9, UC_RISCV_REG_X10, UC_RISCV_REG_X11,
    UC_RISCV_REG_X12, UC_RISCV_REG_X13, UC_RISCV_REG_X14, UC_RISCV_REG_X15,
    UC_RISCV_REG_X16, UC_RISCV_REG_X17, UC_RISCV_REG_X18, UC_RISCV_REG_X19,
    UC_RISCV_REG_X20, UC_RISCV_REG_X21, UC_RISCV_REG_X22, UC_RISCV_REG_X23,
    UC_RISCV_REG_X24, UC_RISCV_REG_X25, UC_RISCV_REG_X26, UC_RISCV_REG_X27,
    UC_RISCV_REG_X28, UC_RISCV_REG_X29, UC_RISCV_REG_X30, UC_RISCV_REG_X31,
    UC_RISCV_REG_PC
]

LOAD_ADDR = 0x10000
MEMORY_SIZE = 2 * 1024 * 1024  # 2MB


class RV32IEmulator:
    def __init__(self):
        # Initialize Unicorn Engine for RV32
        self.mu = Uc(UC_ARCH_RISCV, UC_MODE_RISCV32)
        # Map 2MB of memory
        self.mu.mem_map(LOAD_ADDR, MEMORY_SIZE)

        self.snapshots: List[bytes] = []
        self.max_instructions = 0
        self.instruction_count = 0

        # Setup instruction hook to capture state before each execution
        self.mu.hook_add(UC_HOOK_CODE, self._hook_code)

    def _hook_code(self, uc: Uc, address: int, size: int, user_data):
        """
        Hook called before every instruction execution.
        We capture the state vector here to feed the Virtual Layer.
        """
        if self.instruction_count >= self.max_instructions:
            uc.emu_stop()
            return

        snap = bytearray()
        # Extract all 32 GPRs + PC (33 * 4 = 132 bytes)
        for reg in RV32_REGS:
            val = uc.reg_read(reg)
            snap.extend(struct.pack('<I', val & 0xFFFFFFFF))

        self.snapshots.append(bytes(snap))
        self.instruction_count += 1

    def load_and_run(self, program: bytes, num_instructions: int = 100) -> List[bytes]:
        """
        Loads the binary payload and executes the emulation.
        Returns a list of 132-byte canonical snapshots.
        """
        # Reset state
        self.snapshots = []
        self.instruction_count = 0
        self.max_instructions = num_instructions

        # Write code to memory
        self.mu.mem_write(LOAD_ADDR, program)

        # Initialize SP (x2) to the end of memory, and PC to LOAD_ADDR
        self.mu.reg_write(UC_RISCV_REG_X2, LOAD_ADDR + MEMORY_SIZE - 4)

        try:
            # We start execution at LOAD_ADDR and run indefinitely
            # (it will stop when max_instructions is reached via the hook)
            self.mu.emu_start(LOAD_ADDR, LOAD_ADDR + len(program))
        except Exception as e:
            # It might fault if we execute past the end, but test loops usually branch infinitely.
            print(f"Emulation stopped: {e}")

        return self.snapshots
