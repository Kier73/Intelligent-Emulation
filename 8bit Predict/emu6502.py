"""
emu6502.py — Cycle-accurate MOS 6502 emulator for VL emulation ground.

Math: The 6502 is a finite automaton over (Z/256Z)^{65536+6}.
Each instruction is a deterministic transition: s_{t+1} = T(s_t).
H(s_{t+1} | s_t, ISA) = 0 — zero conditional entropy.
"""
from __future__ import annotations
import struct
from dataclasses import dataclass, field
from typing import List, Optional, Tuple

# Status register bit positions
FLAG_C = 0  # Carry
FLAG_Z = 1  # Zero
FLAG_I = 2  # Interrupt disable
FLAG_D = 3  # Decimal mode
FLAG_B = 4  # Break
FLAG_U = 5  # Unused (always 1)
FLAG_V = 6  # Overflow
FLAG_N = 7  # Negative

STACK_BASE = 0x0100
RESET_VECTOR = 0xFFFC
IRQ_VECTOR = 0xFFFE


@dataclass
class CPU6502:
    """MOS 6502 microprocessor — bit-exact emulation."""
    a: int = 0       # Accumulator
    x: int = 0       # X index
    y: int = 0       # Y index
    sp: int = 0xFD   # Stack pointer
    pc: int = 0x0600 # Program counter (default load address)
    p: int = 0x24    # Status: U always set, I set
    memory: bytearray = field(default_factory=lambda: bytearray(65536))
    cycles: int = 0
    halted: bool = False
    instruction_count: int = 0
    trace_memory_accesses: bool = False
    last_memory_accesses: List[Tuple[str, int, int]] = field(default_factory=list)

    # --- Status flag helpers ---
    def _flag(self, bit: int) -> bool:
        return bool(self.p & (1 << bit))

    def _set_flag(self, bit: int, val: bool) -> None:
        if val:
            self.p |= (1 << bit)
        else:
            self.p &= ~(1 << bit)

    def _update_nz(self, val: int) -> None:
        """Math: N = bit7(val), Z = [val == 0] in Z/256Z."""
        self._set_flag(FLAG_N, bool(val & 0x80))
        self._set_flag(FLAG_Z, (val & 0xFF) == 0)

    # --- Memory access ---
    def read(self, addr: int) -> int:
        address = addr & 0xFFFF
        value = self.memory[address]
        if self.trace_memory_accesses:
            self.last_memory_accesses.append(("read", address, value))
        return value

    def write(self, addr: int, val: int) -> None:
        address = addr & 0xFFFF
        value = val & 0xFF
        self.memory[address] = value
        if self.trace_memory_accesses:
            self.last_memory_accesses.append(("write", address, value))

    def read16(self, addr: int) -> int:
        lo = self.read(addr)
        hi = self.read((addr + 1) & 0xFFFF)
        return (hi << 8) | lo

    def read16_bug(self, addr: int) -> int:
        """6502 page-crossing bug for indirect JMP."""
        lo = self.read(addr)
        hi_addr = (addr & 0xFF00) | ((addr + 1) & 0xFF)
        hi = self.read(hi_addr)
        return (hi << 8) | lo

    # --- Stack ---
    def push(self, val: int) -> None:
        self.write(STACK_BASE + self.sp, val & 0xFF)
        self.sp = (self.sp - 1) & 0xFF

    def pull(self) -> int:
        self.sp = (self.sp + 1) & 0xFF
        return self.read(STACK_BASE + self.sp)

    def push16(self, val: int) -> None:
        self.push((val >> 8) & 0xFF)
        self.push(val & 0xFF)

    def pull16(self) -> int:
        lo = self.pull()
        hi = self.pull()
        return (hi << 8) | lo

    # --- Addressing modes (return address, extra cycle if page crossed) ---
    def _imm(self) -> Tuple[int, int]:
        addr = self.pc; self.pc = (self.pc + 1) & 0xFFFF; return addr, 0

    def _zp(self) -> Tuple[int, int]:
        addr = self.read(self.pc); self.pc = (self.pc + 1) & 0xFFFF; return addr, 0

    def _zpx(self) -> Tuple[int, int]:
        base = self.read(self.pc)
        self.pc = (self.pc + 1) & 0xFFFF
        self.read(base)  # discarded zero-page read before indexed access
        return (base + self.x) & 0xFF, 0

    def _zpy(self) -> Tuple[int, int]:
        base = self.read(self.pc)
        self.pc = (self.pc + 1) & 0xFFFF
        self.read(base)  # discarded zero-page read before indexed access
        return (base + self.y) & 0xFF, 0

    def _abs(self) -> Tuple[int, int]:
        addr = self.read16(self.pc); self.pc = (self.pc + 2) & 0xFFFF; return addr, 0

    def _abx(self, *, always_dummy: bool = False) -> Tuple[int, int]:
        base = self.read16(self.pc)
        self.pc = (self.pc + 2) & 0xFFFF
        addr = (base + self.x) & 0xFFFF
        cross = 1 if (base & 0xFF00) != (addr & 0xFF00) else 0
        if cross or always_dummy:
            self.read((base & 0xFF00) | (addr & 0x00FF))
        return addr, cross

    def _aby(self, *, always_dummy: bool = False) -> Tuple[int, int]:
        base = self.read16(self.pc)
        self.pc = (self.pc + 2) & 0xFFFF
        addr = (base + self.y) & 0xFFFF
        cross = 1 if (base & 0xFF00) != (addr & 0xFF00) else 0
        if cross or always_dummy:
            self.read((base & 0xFF00) | (addr & 0x00FF))
        return addr, cross

    def _izx(self) -> Tuple[int, int]:
        operand = self.read(self.pc)
        self.pc = (self.pc + 1) & 0xFFFF
        self.read(operand)  # discarded read at the unindexed zero-page operand
        zp = (operand + self.x) & 0xFF
        lo = self.read(zp)
        hi = self.read((zp + 1) & 0xFF)
        return (hi << 8) | lo, 0

    def _izy(self) -> Tuple[int, int]:
        zp = self.read(self.pc)
        self.pc = (self.pc + 1) & 0xFFFF
        lo = self.read(zp)
        hi = self.read((zp + 1) & 0xFF)
        base = (hi << 8) | lo
        addr = (base + self.y) & 0xFFFF
        cross = 1 if (base & 0xFF00) != (addr & 0xFF00) else 0
        if cross:
            self.read((base & 0xFF00) | (addr & 0x00FF))
        return addr, cross

    def _rel(self) -> Tuple[int, int]:
        offset = self.read(self.pc); self.pc = (self.pc + 1) & 0xFFFF
        if offset & 0x80:
            offset -= 256
        return (self.pc + offset) & 0xFFFF, 0

    # --- ALU operations ---
    def _adc(self, val: int) -> None:
        """Add with NMOS 6502 binary or BCD arithmetic and NMOS flag behavior."""
        a = self.a
        carry = 1 if self._flag(FLAG_C) else 0
        binary_result = a + val + carry
        self._set_flag(FLAG_V, bool(~(a ^ val) & (a ^ binary_result) & 0x80))

        if self._flag(FLAG_D):
            low = (a & 0x0F) + (val & 0x0F) + carry
            low_carry = low > 0x09
            if low_carry:
                low = (low - 0x0A) & 0x0F
            high = (a >> 4) + (val >> 4) + int(low_carry)
            intermediate_negative = bool(high & 0x08)
            overflow = bool(
                (((a >> 7) & 1) ^ int(intermediate_negative))
                & (((val >> 7) & 1) ^ int(intermediate_negative))
            )
            decimal_carry = high > 0x09
            if decimal_carry:
                high = (high - 0x0A) & 0x0F
            self._set_flag(FLAG_C, decimal_carry)
            self._set_flag(FLAG_V, overflow)
            self._set_flag(FLAG_N, intermediate_negative)
            # NMOS 6502 Z is taken from the unadjusted binary ALU result.
            self._set_flag(FLAG_Z, (binary_result & 0xFF) == 0)
            self.a = ((high << 4) | low) & 0xFF
            return

        self._set_flag(FLAG_C, binary_result > 0xFF)
        self.a = binary_result & 0xFF
        self._update_nz(self.a)

    def _sbc(self, val: int) -> None:
        """Subtract with NMOS 6502 binary or BCD arithmetic and NMOS flags."""
        a = self.a
        carry = 1 if self._flag(FLAG_C) else 0
        binary_result = a - val - (1 - carry)
        self._set_flag(FLAG_C, binary_result >= 0)
        self._set_flag(FLAG_V, bool((a ^ val) & (a ^ binary_result) & 0x80))
        # NMOS 6502 N and Z reflect the unadjusted binary ALU result.
        self._set_flag(FLAG_N, bool(binary_result & 0x80))
        self._set_flag(FLAG_Z, (binary_result & 0xFF) == 0)

        if self._flag(FLAG_D):
            low = (a & 0x0F) - (val & 0x0F) - (1 - carry)
            high = (a >> 4) - (val >> 4)
            if low < 0:
                low -= 0x06
                high -= 1
            if high < 0:
                high -= 0x06
            self.a = (((high << 4) & 0xF0) | (low & 0x0F)) & 0xFF
            return

        self.a = binary_result & 0xFF

    def _cmp(self, reg: int, val: int) -> None:
        """Math: set flags from (reg - val) mod 256 without storing result."""
        result = reg - val
        self._set_flag(FLAG_C, reg >= val)
        self._update_nz(result & 0xFF)

    def _branch(self, target: int, condition: bool) -> int:
        """Perform the bus reads for a taken branch and return extra cycles."""
        if not condition:
            return 0
        fallthrough_pc = self.pc
        # Every taken branch performs a discarded read at the fall-through PC.
        self.read(fallthrough_pc)
        extra = 1
        if (fallthrough_pc & 0xFF00) != (target & 0xFF00):
            # A page-crossing branch performs a second discarded read using
            # the original page and the target low byte.
            self.read((fallthrough_pc & 0xFF00) | (target & 0x00FF))
            extra = 2
        self.pc = target
        return extra

    # --- Snapshot: serialize CPU state to bytes ---
    def snapshot(self, zp_size: int = 256) -> bytes:
        """
        Serialize CPU state to a canonical byte vector.

        Math: s_t = (A, X, Y, SP, PC_lo, PC_hi, P, ZP[0..255])
        Total = 7 + zp_size bytes. This is the payload for VL ingestion.
        """
        regs = bytes([
            self.a & 0xFF,
            self.x & 0xFF,
            self.y & 0xFF,
            self.sp & 0xFF,
            self.pc & 0xFF,
            (self.pc >> 8) & 0xFF,
            self.p & 0xFF,
        ])
        zp = bytes(self.memory[0:zp_size])
        return regs + zp

    def load_program(self, program: bytes, addr: int = 0x0600) -> None:
        """Load machine code into memory at the given address."""
        for i, b in enumerate(program):
            self.memory[(addr + i) & 0xFFFF] = b
        self.pc = addr

    def step(self) -> int:
        """Execute one instruction. Return cycles consumed."""
        if self.halted:
            return 0
        if self.trace_memory_accesses:
            self.last_memory_accesses.clear()
        opcode = self.read(self.pc)
        self.pc = (self.pc + 1) & 0xFFFF
        extra = 0
        base_cycles = 2  # default

        # --- LDA ---
        if opcode == 0xA9:  # LDA #imm
            addr, _ = self._imm(); self.a = self.read(addr); self._update_nz(self.a); base_cycles = 2
        elif opcode == 0xA5:  # LDA zp
            addr, _ = self._zp(); self.a = self.read(addr); self._update_nz(self.a); base_cycles = 3
        elif opcode == 0xB5:  # LDA zp,X
            addr, _ = self._zpx(); self.a = self.read(addr); self._update_nz(self.a); base_cycles = 4
        elif opcode == 0xAD:  # LDA abs
            addr, _ = self._abs(); self.a = self.read(addr); self._update_nz(self.a); base_cycles = 4
        elif opcode == 0xBD:  # LDA abs,X
            addr, extra = self._abx(); self.a = self.read(addr); self._update_nz(self.a); base_cycles = 4
        elif opcode == 0xB9:  # LDA abs,Y
            addr, extra = self._aby(); self.a = self.read(addr); self._update_nz(self.a); base_cycles = 4
        elif opcode == 0xA1:  # LDA (zp,X)
            addr, _ = self._izx(); self.a = self.read(addr); self._update_nz(self.a); base_cycles = 6
        elif opcode == 0xB1:  # LDA (zp),Y
            addr, extra = self._izy(); self.a = self.read(addr); self._update_nz(self.a); base_cycles = 5

        # --- LDX ---
        elif opcode == 0xA2:  # LDX #imm
            addr, _ = self._imm(); self.x = self.read(addr); self._update_nz(self.x); base_cycles = 2
        elif opcode == 0xA6:  # LDX zp
            addr, _ = self._zp(); self.x = self.read(addr); self._update_nz(self.x); base_cycles = 3
        elif opcode == 0xAE:  # LDX abs
            addr, _ = self._abs(); self.x = self.read(addr); self._update_nz(self.x); base_cycles = 4

        # --- LDY ---
        elif opcode == 0xA0:  # LDY #imm
            addr, _ = self._imm(); self.y = self.read(addr); self._update_nz(self.y); base_cycles = 2
        elif opcode == 0xA4:  # LDY zp
            addr, _ = self._zp(); self.y = self.read(addr); self._update_nz(self.y); base_cycles = 3
        elif opcode == 0xAC:  # LDY abs
            addr, _ = self._abs(); self.y = self.read(addr); self._update_nz(self.y); base_cycles = 4

        # --- STA ---
        elif opcode == 0x85:  # STA zp
            addr, _ = self._zp(); self.write(addr, self.a); base_cycles = 3
        elif opcode == 0x95:  # STA zp,X
            addr, _ = self._zpx(); self.write(addr, self.a); base_cycles = 4
        elif opcode == 0x8D:  # STA abs
            addr, _ = self._abs(); self.write(addr, self.a); base_cycles = 4
        elif opcode == 0x9D:  # STA abs,X
            addr, _ = self._abx(always_dummy=True); self.write(addr, self.a); base_cycles = 5
        elif opcode == 0x99:  # STA abs,Y
            addr, _ = self._aby(always_dummy=True); self.write(addr, self.a); base_cycles = 5

        # --- STX ---
        elif opcode == 0x86:  # STX zp
            addr, _ = self._zp(); self.write(addr, self.x); base_cycles = 3
        elif opcode == 0x8E:  # STX abs
            addr, _ = self._abs(); self.write(addr, self.x); base_cycles = 4

        # --- STY ---
        elif opcode == 0x84:  # STY zp
            addr, _ = self._zp(); self.write(addr, self.y); base_cycles = 3
        elif opcode == 0x8C:  # STY abs
            addr, _ = self._abs(); self.write(addr, self.y); base_cycles = 4

        # --- ADC ---
        elif opcode == 0x69:  # ADC #imm
            addr, _ = self._imm(); self._adc(self.read(addr)); base_cycles = 2
        elif opcode == 0x65:  # ADC zp
            addr, _ = self._zp(); self._adc(self.read(addr)); base_cycles = 3
        elif opcode == 0x6D:  # ADC abs
            addr, _ = self._abs(); self._adc(self.read(addr)); base_cycles = 4

        # --- SBC ---
        elif opcode == 0xE9:  # SBC #imm
            addr, _ = self._imm(); self._sbc(self.read(addr)); base_cycles = 2
        elif opcode == 0xE5:  # SBC zp
            addr, _ = self._zp(); self._sbc(self.read(addr)); base_cycles = 3
        elif opcode == 0xED:  # SBC abs
            addr, _ = self._abs(); self._sbc(self.read(addr)); base_cycles = 4

        # --- INC/DEC memory ---
        elif opcode == 0xE6:  # INC zp
            addr, _ = self._zp(); old = self.read(addr); self.write(addr, old)
            v = (old + 1) & 0xFF; self.write(addr, v); self._update_nz(v); base_cycles = 5
        elif opcode == 0xEE:  # INC abs
            addr, _ = self._abs(); old = self.read(addr); self.write(addr, old)
            v = (old + 1) & 0xFF; self.write(addr, v); self._update_nz(v); base_cycles = 6
        elif opcode == 0xC6:  # DEC zp
            addr, _ = self._zp(); old = self.read(addr); self.write(addr, old)
            v = (old - 1) & 0xFF; self.write(addr, v); self._update_nz(v); base_cycles = 5
        elif opcode == 0xCE:  # DEC abs
            addr, _ = self._abs(); old = self.read(addr); self.write(addr, old)
            v = (old - 1) & 0xFF; self.write(addr, v); self._update_nz(v); base_cycles = 6

        elif opcode == 0xF6:  # INC zp,X
            addr, _ = self._zpx(); old = self.read(addr); self.write(addr, old)
            v = (old + 1) & 0xFF; self.write(addr, v); self._update_nz(v); base_cycles = 6
        elif opcode == 0xD6:  # DEC zp,X
            addr, _ = self._zpx(); old = self.read(addr); self.write(addr, old)
            v = (old - 1) & 0xFF; self.write(addr, v); self._update_nz(v); base_cycles = 6
        elif opcode == 0xFE:  # INC abs,X
            addr, _ = self._abx(always_dummy=True); old = self.read(addr); self.write(addr, old)
            v = (old + 1) & 0xFF; self.write(addr, v); self._update_nz(v); base_cycles = 7
        elif opcode == 0xDE:  # DEC abs,X
            addr, _ = self._abx(always_dummy=True); old = self.read(addr); self.write(addr, old)
            v = (old - 1) & 0xFF; self.write(addr, v); self._update_nz(v); base_cycles = 7

        # --- Register inc/dec ---
        elif opcode == 0xE8:  # INX
            self.read(self.pc); self.x = (self.x + 1) & 0xFF; self._update_nz(self.x); base_cycles = 2
        elif opcode == 0xC8:  # INY
            self.read(self.pc); self.y = (self.y + 1) & 0xFF; self._update_nz(self.y); base_cycles = 2
        elif opcode == 0xCA:  # DEX
            self.read(self.pc); self.x = (self.x - 1) & 0xFF; self._update_nz(self.x); base_cycles = 2
        elif opcode == 0x88:  # DEY
            self.read(self.pc); self.y = (self.y - 1) & 0xFF; self._update_nz(self.y); base_cycles = 2

        # --- Transfer ---
        elif opcode == 0xAA:  # TAX
            self.read(self.pc); self.x = self.a; self._update_nz(self.x); base_cycles = 2
        elif opcode == 0xA8:  # TAY
            self.read(self.pc); self.y = self.a; self._update_nz(self.y); base_cycles = 2
        elif opcode == 0x8A:  # TXA
            self.read(self.pc); self.a = self.x; self._update_nz(self.a); base_cycles = 2
        elif opcode == 0x98:  # TYA
            self.read(self.pc); self.a = self.y; self._update_nz(self.a); base_cycles = 2
        elif opcode == 0x9A:  # TXS
            self.read(self.pc); self.sp = self.x; base_cycles = 2
        elif opcode == 0xBA:  # TSX
            self.read(self.pc); self.x = self.sp; self._update_nz(self.x); base_cycles = 2

        # --- Compare ---
        elif opcode == 0xC9:  # CMP #imm
            addr, _ = self._imm(); self._cmp(self.a, self.read(addr)); base_cycles = 2
        elif opcode == 0xC5:  # CMP zp
            addr, _ = self._zp(); self._cmp(self.a, self.read(addr)); base_cycles = 3
        elif opcode == 0xCD:  # CMP abs
            addr, _ = self._abs(); self._cmp(self.a, self.read(addr)); base_cycles = 4
        elif opcode == 0xE0:  # CPX #imm
            addr, _ = self._imm(); self._cmp(self.x, self.read(addr)); base_cycles = 2
        elif opcode == 0xC0:  # CPY #imm
            addr, _ = self._imm(); self._cmp(self.y, self.read(addr)); base_cycles = 2

        # --- Logic ---
        elif opcode == 0x29:  # AND #imm
            addr, _ = self._imm(); self.a &= self.read(addr); self._update_nz(self.a); base_cycles = 2
        elif opcode == 0x25:  # AND zp
            addr, _ = self._zp(); self.a &= self.read(addr); self._update_nz(self.a); base_cycles = 3
        elif opcode == 0x09:  # ORA #imm
            addr, _ = self._imm(); self.a |= self.read(addr); self._update_nz(self.a); base_cycles = 2
        elif opcode == 0x05:  # ORA zp
            addr, _ = self._zp(); self.a |= self.read(addr); self._update_nz(self.a); base_cycles = 3
        elif opcode == 0x49:  # EOR #imm
            addr, _ = self._imm(); self.a ^= self.read(addr); self._update_nz(self.a); base_cycles = 2
        elif opcode == 0x45:  # EOR zp
            addr, _ = self._zp(); self.a ^= self.read(addr); self._update_nz(self.a); base_cycles = 3

        # --- Shifts (accumulator) ---
        elif opcode == 0x0A:  # ASL A
            self.read(self.pc)  # discarded second-cycle read
            self._set_flag(FLAG_C, bool(self.a & 0x80))
            self.a = (self.a << 1) & 0xFF; self._update_nz(self.a); base_cycles = 2
        elif opcode == 0x4A:  # LSR A
            self.read(self.pc)
            self._set_flag(FLAG_C, bool(self.a & 0x01))
            self.a = (self.a >> 1) & 0xFF; self._update_nz(self.a); base_cycles = 2
        elif opcode == 0x2A:  # ROL A
            self.read(self.pc)
            c = 1 if self._flag(FLAG_C) else 0
            self._set_flag(FLAG_C, bool(self.a & 0x80))
            self.a = ((self.a << 1) | c) & 0xFF; self._update_nz(self.a); base_cycles = 2
        elif opcode == 0x6A:  # ROR A
            self.read(self.pc)
            c = 0x80 if self._flag(FLAG_C) else 0
            self._set_flag(FLAG_C, bool(self.a & 0x01))
            self.a = ((self.a >> 1) | c) & 0xFF; self._update_nz(self.a); base_cycles = 2

        # --- Shifts (zero page) ---
        elif opcode == 0x06:  # ASL zp
            addr, _ = self._zp(); old = self.read(addr); self.write(addr, old)
            self._set_flag(FLAG_C, bool(old & 0x80))
            v = (old << 1) & 0xFF; self.write(addr, v); self._update_nz(v); base_cycles = 5
        elif opcode == 0x46:  # LSR zp
            addr, _ = self._zp(); old = self.read(addr); self.write(addr, old)
            self._set_flag(FLAG_C, bool(old & 0x01))
            v = (old >> 1) & 0xFF; self.write(addr, v); self._update_nz(v); base_cycles = 5
        elif opcode == 0x26:  # ROL zp
            addr, _ = self._zp(); old = self.read(addr); self.write(addr, old); c = 1 if self._flag(FLAG_C) else 0
            self._set_flag(FLAG_C, bool(old & 0x80))
            v = ((old << 1) | c) & 0xFF; self.write(addr, v); self._update_nz(v); base_cycles = 5
        elif opcode == 0x66:  # ROR zp
            addr, _ = self._zp(); old = self.read(addr); self.write(addr, old); c = 0x80 if self._flag(FLAG_C) else 0
            self._set_flag(FLAG_C, bool(old & 0x01))
            v = ((old >> 1) | c) & 0xFF; self.write(addr, v); self._update_nz(v); base_cycles = 5

        # --- Shifts and rotates (absolute and indexed memory) ---
        elif opcode == 0x0E:  # ASL abs
            addr, _ = self._abs(); old = self.read(addr); self.write(addr, old)
            self._set_flag(FLAG_C, bool(old & 0x80))
            v = (old << 1) & 0xFF; self.write(addr, v); self._update_nz(v); base_cycles = 6
        elif opcode == 0x16:  # ASL zp,X
            addr, _ = self._zpx(); old = self.read(addr); self.write(addr, old)
            self._set_flag(FLAG_C, bool(old & 0x80))
            v = (old << 1) & 0xFF; self.write(addr, v); self._update_nz(v); base_cycles = 6
        elif opcode == 0x1E:  # ASL abs,X
            addr, _ = self._abx(always_dummy=True); old = self.read(addr); self.write(addr, old)
            self._set_flag(FLAG_C, bool(old & 0x80))
            v = (old << 1) & 0xFF; self.write(addr, v); self._update_nz(v); base_cycles = 7
        elif opcode == 0x4E:  # LSR abs
            addr, _ = self._abs(); old = self.read(addr); self.write(addr, old)
            self._set_flag(FLAG_C, bool(old & 0x01))
            v = (old >> 1) & 0xFF; self.write(addr, v); self._update_nz(v); base_cycles = 6
        elif opcode == 0x56:  # LSR zp,X
            addr, _ = self._zpx(); old = self.read(addr); self.write(addr, old)
            self._set_flag(FLAG_C, bool(old & 0x01))
            v = (old >> 1) & 0xFF; self.write(addr, v); self._update_nz(v); base_cycles = 6
        elif opcode == 0x5E:  # LSR abs,X
            addr, _ = self._abx(always_dummy=True); old = self.read(addr); self.write(addr, old)
            self._set_flag(FLAG_C, bool(old & 0x01))
            v = (old >> 1) & 0xFF; self.write(addr, v); self._update_nz(v); base_cycles = 7
        elif opcode == 0x2E:  # ROL abs
            addr, _ = self._abs(); old = self.read(addr); self.write(addr, old); carry_in = 1 if self._flag(FLAG_C) else 0
            self._set_flag(FLAG_C, bool(old & 0x80))
            v = ((old << 1) | carry_in) & 0xFF; self.write(addr, v); self._update_nz(v); base_cycles = 6
        elif opcode == 0x36:  # ROL zp,X
            addr, _ = self._zpx(); old = self.read(addr); self.write(addr, old); carry_in = 1 if self._flag(FLAG_C) else 0
            self._set_flag(FLAG_C, bool(old & 0x80))
            v = ((old << 1) | carry_in) & 0xFF; self.write(addr, v); self._update_nz(v); base_cycles = 6
        elif opcode == 0x3E:  # ROL abs,X
            addr, _ = self._abx(always_dummy=True); old = self.read(addr); self.write(addr, old); carry_in = 1 if self._flag(FLAG_C) else 0
            self._set_flag(FLAG_C, bool(old & 0x80))
            v = ((old << 1) | carry_in) & 0xFF; self.write(addr, v); self._update_nz(v); base_cycles = 7
        elif opcode == 0x6E:  # ROR abs
            addr, _ = self._abs(); old = self.read(addr); self.write(addr, old); carry_in = 0x80 if self._flag(FLAG_C) else 0
            self._set_flag(FLAG_C, bool(old & 0x01))
            v = ((old >> 1) | carry_in) & 0xFF; self.write(addr, v); self._update_nz(v); base_cycles = 6
        elif opcode == 0x76:  # ROR zp,X
            addr, _ = self._zpx(); old = self.read(addr); self.write(addr, old); carry_in = 0x80 if self._flag(FLAG_C) else 0
            self._set_flag(FLAG_C, bool(old & 0x01))
            v = ((old >> 1) | carry_in) & 0xFF; self.write(addr, v); self._update_nz(v); base_cycles = 6
        elif opcode == 0x7E:  # ROR abs,X
            addr, _ = self._abx(always_dummy=True); old = self.read(addr); self.write(addr, old); carry_in = 0x80 if self._flag(FLAG_C) else 0
            self._set_flag(FLAG_C, bool(old & 0x01))
            v = ((old >> 1) | carry_in) & 0xFF; self.write(addr, v); self._update_nz(v); base_cycles = 7

        # --- Branches ---
        elif opcode == 0xF0:  # BEQ
            target, _ = self._rel(); extra = self._branch(target, self._flag(FLAG_Z)); base_cycles = 2
        elif opcode == 0xD0:  # BNE
            target, _ = self._rel(); extra = self._branch(target, not self._flag(FLAG_Z)); base_cycles = 2
        elif opcode == 0xB0:  # BCS
            target, _ = self._rel(); extra = self._branch(target, self._flag(FLAG_C)); base_cycles = 2
        elif opcode == 0x90:  # BCC
            target, _ = self._rel(); extra = self._branch(target, not self._flag(FLAG_C)); base_cycles = 2
        elif opcode == 0x10:  # BPL
            target, _ = self._rel(); extra = self._branch(target, not self._flag(FLAG_N)); base_cycles = 2
        elif opcode == 0x30:  # BMI
            target, _ = self._rel(); extra = self._branch(target, self._flag(FLAG_N)); base_cycles = 2
        elif opcode == 0x70:  # BVS
            target, _ = self._rel(); extra = self._branch(target, self._flag(FLAG_V)); base_cycles = 2
        elif opcode == 0x50:  # BVC
            target, _ = self._rel(); extra = self._branch(target, not self._flag(FLAG_V)); base_cycles = 2

        # --- Jumps ---
        elif opcode == 0x4C:  # JMP abs
            addr, _ = self._abs(); self.pc = addr; base_cycles = 3
        elif opcode == 0x6C:  # JMP (ind)
            addr, _ = self._abs(); self.pc = self.read16_bug(addr); base_cycles = 5
        elif opcode == 0x20:  # JSR abs
            low = self.read(self.pc)
            self.pc = (self.pc + 1) & 0xFFFF
            self.read(STACK_BASE + self.sp)  # discarded stack-page read
            self.push16(self.pc)  # return address is the high-operand byte
            high = self.read(self.pc)
            self.pc = (self.pc + 1) & 0xFFFF
            self.pc = (high << 8) | low
            base_cycles = 6
        elif opcode == 0x60:  # RTS
            self.read(self.pc)
            self.read(STACK_BASE + self.sp)
            return_address = self.pull16()
            self.read(return_address)  # discarded read before incrementing PC
            self.pc = (return_address + 1) & 0xFFFF
            base_cycles = 6
        elif opcode == 0x40:  # RTI
            self.read(self.pc)
            self.read(STACK_BASE + self.sp)
            self.p = (self.pull() & ~(1 << FLAG_B)) | (1 << FLAG_U)
            low = self.pull()
            high = self.pull()
            self.pc = (high << 8) | low
            base_cycles = 6

        # --- Stack ---
        elif opcode == 0x48:  # PHA
            self.read(self.pc)
            self.push(self.a); base_cycles = 3
        elif opcode == 0x68:  # PLA
            self.read(self.pc)
            self.read(STACK_BASE + self.sp)
            self.a = self.pull(); self._update_nz(self.a); base_cycles = 4
        elif opcode == 0x08:  # PHP
            self.read(self.pc)
            self.push(self.p | (1 << FLAG_B) | (1 << FLAG_U)); base_cycles = 3
        elif opcode == 0x28:  # PLP
            self.read(self.pc)
            self.read(STACK_BASE + self.sp)
            self.p = (self.pull() & ~(1 << FLAG_B)) | (1 << FLAG_U); base_cycles = 4

        # --- Flags ---
        elif opcode == 0x18:  # CLC
            self.read(self.pc); self._set_flag(FLAG_C, False); base_cycles = 2
        elif opcode == 0x38:  # SEC
            self.read(self.pc); self._set_flag(FLAG_C, True); base_cycles = 2
        elif opcode == 0xB8:  # CLV
            self.read(self.pc); self._set_flag(FLAG_V, False); base_cycles = 2
        elif opcode == 0xD8:  # CLD
            self.read(self.pc); self._set_flag(FLAG_D, False); base_cycles = 2
        elif opcode == 0xF8:  # SED
            self.read(self.pc); self._set_flag(FLAG_D, True); base_cycles = 2
        elif opcode == 0x58:  # CLI
            self.read(self.pc); self._set_flag(FLAG_I, False); base_cycles = 2
        elif opcode == 0x78:  # SEI
            self.read(self.pc); self._set_flag(FLAG_I, True); base_cycles = 2

        # --- NOP / BRK ---
        elif opcode == 0xEA:  # NOP
            self.read(self.pc)
            base_cycles = 2
        elif opcode == 0x00:  # BRK
            self.read(self.pc)  # padding-byte fetch
            self.pc = (self.pc + 1) & 0xFFFF
            self.push16(self.pc)
            self.push(self.p | (1 << FLAG_B) | (1 << FLAG_U))
            self._set_flag(FLAG_I, True)
            self.pc = self.read16(IRQ_VECTOR)
            self.halted = True  # For our experiment, BRK halts
            base_cycles = 7
        else:
            # Unknown opcode → treat as NOP (1 byte consumed already)
            base_cycles = 2

        total = base_cycles + extra
        self.cycles += total
        self.instruction_count += 1
        return total

    def run_instructions(self, n: int) -> List[bytes]:
        """Run n instructions, return snapshot after each one."""
        traces = []
        for _ in range(n):
            if self.halted:
                break
            self.step()
            traces.append(self.snapshot())
        return traces

    def state_summary(self) -> dict:
        """Human-readable CPU state."""
        flags = ""
        for name, bit in [("N", FLAG_N), ("V", FLAG_V), ("-", FLAG_U),
                          ("B", FLAG_B), ("D", FLAG_D), ("I", FLAG_I),
                          ("Z", FLAG_Z), ("C", FLAG_C)]:
            flags += name if self._flag(bit) else "."
        return {
            "A": f"${self.a:02X}", "X": f"${self.x:02X}", "Y": f"${self.y:02X}",
            "SP": f"${self.sp:02X}", "PC": f"${self.pc:04X}", "P": f"${self.p:02X}",
            "flags": flags, "cycles": self.cycles, "instructions": self.instruction_count,
        }
