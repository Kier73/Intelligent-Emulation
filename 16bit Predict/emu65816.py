"""
emu65816.py — WDC 65C816 for VL 16-bit emulation ground.

Runs exclusively in native mode with M=0 (16-bit accumulator) and
X=0 (16-bit index registers). Direct page register D=0x0000 throughout.
No bank switching — all code and data in bank 0.

State algebra:
    (Z/65536Z)^5 × (Z/256Z)^{1+256}
    Registers: A₁₆, X₁₆, Y₁₆, SP₁₆, PC₁₆, P₈
    Memory snapshot: ZP[0..255]

Snapshot = 11 register bytes + 256 ZP bytes = 267 bytes per capture.

The 16-bit registers create richer orbit structure in Z/65536Z:
orbit periods up to 65536 rather than 256, richer companion matrices.
"""
from __future__ import annotations
import struct
from dataclasses import dataclass, field
from typing import List

# Status register bit positions (65C816 native mode)
FLAG_C = 0   # Carry
FLAG_Z = 1   # Zero
FLAG_I = 2   # Interrupt disable
FLAG_D = 3   # Decimal mode (ignored in our programs)
FLAG_X = 4   # Index register size: 0 = 16-bit (held at 0)
FLAG_M = 5   # Accumulator size:    0 = 16-bit (held at 0)
FLAG_V = 6   # Overflow
FLAG_N = 7   # Negative (bit 15 in 16-bit mode)

LOAD_ADDR  = 0x1000  # Default program load address
STACK_TOP  = 0x01FD  # Initial 16-bit SP


@dataclass
class CPU65816:
    """WDC 65C816 — native mode, 16-bit A/X/Y/SP/PC."""
    a:  int = 0           # 16-bit accumulator
    x:  int = 0           # 16-bit X index register
    y:  int = 0           # 16-bit Y index register
    sp: int = STACK_TOP   # 16-bit stack pointer
    pc: int = LOAD_ADDR   # program counter
    p:  int = 0x20        # status: M=0, X=0, Unused=1
    memory: bytearray = field(default_factory=lambda: bytearray(65536))
    cycles: int = 0
    halted: bool = False
    instruction_count: int = 0

    # ------------------------------------------------------------------ flags
    def _flag(self, bit: int) -> bool:
        return bool(self.p & (1 << bit))

    def _set_flag(self, bit: int, val: bool) -> None:
        if val:
            self.p |= (1 << bit)
        else:
            self.p &= ~(1 << bit) & 0xFF

    def _update_nz16(self, val: int) -> None:
        """Math: N = bit15(val), Z = [val == 0] in Z/65536Z."""
        self._set_flag(FLAG_N, bool(val & 0x8000))
        self._set_flag(FLAG_Z, (val & 0xFFFF) == 0)

    # ----------------------------------------------------------------- memory
    def read8(self, addr: int) -> int:
        return self.memory[addr & 0xFFFF]

    def write8(self, addr: int, val: int) -> None:
        self.memory[addr & 0xFFFF] = val & 0xFF

    def read16(self, addr: int) -> int:
        """Little-endian 16-bit read."""
        lo = self.memory[addr & 0xFFFF]
        hi = self.memory[(addr + 1) & 0xFFFF]
        return (hi << 8) | lo

    def write16(self, addr: int, val: int) -> None:
        """Little-endian 16-bit write."""
        self.memory[addr & 0xFFFF]        = val & 0xFF
        self.memory[(addr + 1) & 0xFFFF] = (val >> 8) & 0xFF

    # ----------------------------------------------------------- PC fetch helpers
    def _fetch8(self) -> int:
        v = self.memory[self.pc & 0xFFFF]
        self.pc = (self.pc + 1) & 0xFFFF
        return v

    def _fetch16(self) -> int:
        lo = self._fetch8()
        hi = self._fetch8()
        return (hi << 8) | lo

    # --------------------------------------------------------------- stack ops
    def _push8(self, val: int) -> None:
        self.write8(self.sp, val & 0xFF)
        self.sp = (self.sp - 1) & 0xFFFF

    def _pull8(self) -> int:
        self.sp = (self.sp + 1) & 0xFFFF
        return self.read8(self.sp)

    def _push16(self, val: int) -> None:
        self._push8((val >> 8) & 0xFF)
        self._push8(val & 0xFF)

    def _pull16(self) -> int:
        lo = self._pull8()
        hi = self._pull8()
        return (hi << 8) | lo

    # -------------------------------------------------------------------- ALU
    def _adc16(self, val: int) -> None:
        """Math: A = A + val + C in Z/65536Z, sets C and V."""
        a = self.a
        c = 1 if self._flag(FLAG_C) else 0
        result = a + (val & 0xFFFF) + c
        self._set_flag(FLAG_C, result > 0xFFFF)
        # V: same-sign inputs → different-sign output (bit 15)
        self._set_flag(FLAG_V, bool(~(a ^ val) & (a ^ result) & 0x8000))
        self.a = result & 0xFFFF
        self._update_nz16(self.a)

    def _sbc16(self, val: int) -> None:
        """Math: A - val - (1-C) ≡ ADC(ones_complement(val))."""
        self._adc16((~val) & 0xFFFF)

    def _cmp16(self, reg: int, val: int) -> None:
        """Set flags from (reg - val) mod 65536, no store."""
        result = reg - (val & 0xFFFF)
        self._set_flag(FLAG_C, reg >= (val & 0xFFFF))
        self._update_nz16(result & 0xFFFF)

    def _branch(self, target: int, cond: bool) -> int:
        if not cond:
            return 0
        self.pc = target & 0xFFFF
        return 1

    # --------------------------------------------------------------- snapshot
    def snapshot(self, zp_size: int = 256) -> bytes:
        """
        Canonical state serialisation.

        Layout: A(LE16), X(LE16), Y(LE16), SP(LE16), PC(LE16), P(8), ZP[0..255]
        = 10 + 1 + 256 = 267 bytes.

        16-bit registers are in Z/65536Z; ZP bytes in Z/256Z.
        """
        regs = struct.pack('<HHHHHB',
            self.a  & 0xFFFF,
            self.x  & 0xFFFF,
            self.y  & 0xFFFF,
            self.sp & 0xFFFF,
            self.pc & 0xFFFF,
            self.p  & 0xFF,
        )
        zp = bytes(self.memory[0:zp_size])
        return regs + zp

    def load_program(self, program: bytes, addr: int = LOAD_ADDR) -> None:
        for i, b in enumerate(program):
            self.memory[(addr + i) & 0xFFFF] = b
        self.pc = addr

    # -------------------------------------------------------------- step/run
    def step(self) -> int:
        """Execute one instruction. Returns cycle count."""
        if self.halted:
            return 0
        op = self._fetch8()
        extra = 0
        base = 2

        # === LDA ===
        if   op == 0xA9:  # LDA #imm16
            self.a = self._fetch16();                         self._update_nz16(self.a); base = 3
        elif op == 0xA5:  # LDA dp
            self.a = self.read16(self._fetch8());              self._update_nz16(self.a); base = 4
        elif op == 0xB5:  # LDA dp,X
            self.a = self.read16((self._fetch8()+self.x)&0xFFFF); self._update_nz16(self.a); base = 5
        elif op == 0xAD:  # LDA abs
            self.a = self.read16(self._fetch16());             self._update_nz16(self.a); base = 5
        elif op == 0xBD:  # LDA abs,X
            self.a = self.read16((self._fetch16()+self.x)&0xFFFF); self._update_nz16(self.a); base = 6

        # === LDX ===
        elif op == 0xA2:  # LDX #imm16
            self.x = self._fetch16();                         self._update_nz16(self.x); base = 3
        elif op == 0xA6:  # LDX dp
            self.x = self.read16(self._fetch8());              self._update_nz16(self.x); base = 4
        elif op == 0xAE:  # LDX abs
            self.x = self.read16(self._fetch16());             self._update_nz16(self.x); base = 5

        # === LDY ===
        elif op == 0xA0:  # LDY #imm16
            self.y = self._fetch16();                         self._update_nz16(self.y); base = 3
        elif op == 0xA4:  # LDY dp
            self.y = self.read16(self._fetch8());              self._update_nz16(self.y); base = 4
        elif op == 0xAC:  # LDY abs
            self.y = self.read16(self._fetch16());             self._update_nz16(self.y); base = 5

        # === STA ===
        elif op == 0x85:  # STA dp (16-bit write)
            self.write16(self._fetch8(), self.a);             base = 4
        elif op == 0x95:  # STA dp,X
            self.write16((self._fetch8()+self.x)&0xFFFF, self.a); base = 5
        elif op == 0x8D:  # STA abs
            self.write16(self._fetch16(), self.a);            base = 5
        elif op == 0x9D:  # STA abs,X
            self.write16((self._fetch16()+self.x)&0xFFFF, self.a); base = 6

        # === STX / STY ===
        elif op == 0x86:  # STX dp
            self.write16(self._fetch8(), self.x);             base = 4
        elif op == 0x8E:  # STX abs
            self.write16(self._fetch16(), self.x);            base = 5
        elif op == 0x84:  # STY dp
            self.write16(self._fetch8(), self.y);             base = 4
        elif op == 0x8C:  # STY abs
            self.write16(self._fetch16(), self.y);            base = 5

        # === ADC ===
        elif op == 0x69:  # ADC #imm16
            self._adc16(self._fetch16());                     base = 3
        elif op == 0x65:  # ADC dp
            self._adc16(self.read16(self._fetch8()));         base = 4
        elif op == 0x6D:  # ADC abs
            self._adc16(self.read16(self._fetch16()));        base = 5

        # === SBC ===
        elif op == 0xE9:  # SBC #imm16
            self._sbc16(self._fetch16());                     base = 3
        elif op == 0xE5:  # SBC dp
            self._sbc16(self.read16(self._fetch8()));         base = 4

        # === CMP / CPX / CPY ===
        elif op == 0xC9:  # CMP #imm16
            self._cmp16(self.a, self._fetch16());             base = 3
        elif op == 0xC5:  # CMP dp
            self._cmp16(self.a, self.read16(self._fetch8())); base = 4
        elif op == 0xCD:  # CMP abs
            self._cmp16(self.a, self.read16(self._fetch16())); base = 5
        elif op == 0xE0:  # CPX #imm16
            self._cmp16(self.x, self._fetch16());             base = 3
        elif op == 0xC0:  # CPY #imm16
            self._cmp16(self.y, self._fetch16());             base = 3

        # === Register INC/DEC (16-bit) ===
        elif op == 0xE8:  # INX
            self.x = (self.x + 1) & 0xFFFF; self._update_nz16(self.x); base = 2
        elif op == 0xC8:  # INY
            self.y = (self.y + 1) & 0xFFFF; self._update_nz16(self.y); base = 2
        elif op == 0xCA:  # DEX
            self.x = (self.x - 1) & 0xFFFF; self._update_nz16(self.x); base = 2
        elif op == 0x88:  # DEY
            self.y = (self.y - 1) & 0xFFFF; self._update_nz16(self.y); base = 2
        elif op == 0x1A:  # INC A  (65C816 native)
            self.a = (self.a + 1) & 0xFFFF; self._update_nz16(self.a); base = 2
        elif op == 0x3A:  # DEC A
            self.a = (self.a - 1) & 0xFFFF; self._update_nz16(self.a); base = 2

        # === Memory INC/DEC (16-bit in native mode) ===
        elif op == 0xE6:  # INC dp
            dp = self._fetch8(); v = (self.read16(dp) + 1) & 0xFFFF; self.write16(dp, v); self._update_nz16(v); base = 7
        elif op == 0xC6:  # DEC dp
            dp = self._fetch8(); v = (self.read16(dp) - 1) & 0xFFFF; self.write16(dp, v); self._update_nz16(v); base = 7

        # === Transfers ===
        elif op == 0xAA:  # TAX
            self.x = self.a; self._update_nz16(self.x); base = 2
        elif op == 0xA8:  # TAY
            self.y = self.a; self._update_nz16(self.y); base = 2
        elif op == 0x8A:  # TXA
            self.a = self.x; self._update_nz16(self.a); base = 2
        elif op == 0x98:  # TYA
            self.a = self.y; self._update_nz16(self.a); base = 2
        elif op == 0x9A:  # TXS
            self.sp = self.x; base = 2
        elif op == 0xBA:  # TSX
            self.x = self.sp; self._update_nz16(self.x); base = 2

        # === Logic ===
        elif op == 0x29:  # AND #imm16
            self.a &= self._fetch16(); self._update_nz16(self.a); base = 3
        elif op == 0x09:  # ORA #imm16
            self.a |= self._fetch16(); self._update_nz16(self.a); base = 3
        elif op == 0x49:  # EOR #imm16
            self.a ^= self._fetch16(); self._update_nz16(self.a); base = 3

        # === Shifts (accumulator, 16-bit) ===
        elif op == 0x0A:  # ASL A
            self._set_flag(FLAG_C, bool(self.a & 0x8000))
            self.a = (self.a << 1) & 0xFFFF; self._update_nz16(self.a); base = 2
        elif op == 0x4A:  # LSR A
            self._set_flag(FLAG_C, bool(self.a & 0x0001))
            self.a = (self.a >> 1) & 0xFFFF; self._update_nz16(self.a); base = 2
        elif op == 0x2A:  # ROL A
            c = 1 if self._flag(FLAG_C) else 0
            self._set_flag(FLAG_C, bool(self.a & 0x8000))
            self.a = ((self.a << 1) | c) & 0xFFFF; self._update_nz16(self.a); base = 2
        elif op == 0x6A:  # ROR A
            c = 0x8000 if self._flag(FLAG_C) else 0
            self._set_flag(FLAG_C, bool(self.a & 0x0001))
            self.a = ((self.a >> 1) | c) & 0xFFFF; self._update_nz16(self.a); base = 2

        # === XBA: exchange accumulator bytes ===
        elif op == 0xEB:
            self.a = ((self.a & 0xFF) << 8) | ((self.a >> 8) & 0xFF)
            self._update_nz16(self.a); base = 3

        # === Branches ===
        elif op == 0xF0:  # BEQ
            off = self._fetch8(); off -= 256 if off & 0x80 else 0
            extra = self._branch((self.pc + off) & 0xFFFF, self._flag(FLAG_Z)); base = 2
        elif op == 0xD0:  # BNE
            off = self._fetch8(); off -= 256 if off & 0x80 else 0
            extra = self._branch((self.pc + off) & 0xFFFF, not self._flag(FLAG_Z)); base = 2
        elif op == 0xB0:  # BCS
            off = self._fetch8(); off -= 256 if off & 0x80 else 0
            extra = self._branch((self.pc + off) & 0xFFFF, self._flag(FLAG_C)); base = 2
        elif op == 0x90:  # BCC
            off = self._fetch8(); off -= 256 if off & 0x80 else 0
            extra = self._branch((self.pc + off) & 0xFFFF, not self._flag(FLAG_C)); base = 2
        elif op == 0x10:  # BPL
            off = self._fetch8(); off -= 256 if off & 0x80 else 0
            extra = self._branch((self.pc + off) & 0xFFFF, not self._flag(FLAG_N)); base = 2
        elif op == 0x30:  # BMI
            off = self._fetch8(); off -= 256 if off & 0x80 else 0
            extra = self._branch((self.pc + off) & 0xFFFF, self._flag(FLAG_N)); base = 2
        elif op == 0x80:  # BRA (always, 65C816)
            off = self._fetch8(); off -= 256 if off & 0x80 else 0
            self.pc = (self.pc + off) & 0xFFFF; base = 3

        # === Jumps ===
        elif op == 0x4C:  # JMP abs
            self.pc = self._fetch16(); base = 3
        elif op == 0x20:  # JSR abs
            addr = self._fetch16(); self._push16((self.pc - 1) & 0xFFFF); self.pc = addr; base = 6
        elif op == 0x60:  # RTS
            self.pc = (self._pull16() + 1) & 0xFFFF; base = 6

        # === Stack ===
        elif op == 0x48:  # PHA (16-bit in native mode)
            self._push16(self.a); base = 4
        elif op == 0x68:  # PLA
            self.a = self._pull16(); self._update_nz16(self.a); base = 5
        elif op == 0xDA:  # PHX (65C816)
            self._push16(self.x); base = 4
        elif op == 0xFA:  # PLX
            self.x = self._pull16(); self._update_nz16(self.x); base = 5
        elif op == 0x5A:  # PHY
            self._push16(self.y); base = 4
        elif op == 0x7A:  # PLY
            self.y = self._pull16(); self._update_nz16(self.y); base = 5
        elif op == 0x08:  # PHP
            self._push8(self.p | 0x30); base = 3
        elif op == 0x28:  # PLP
            self.p = (self._pull8() & ~0x30) | (self.p & 0x30) | 0x20; base = 4

        # === Flag control ===
        elif op == 0x18: self._set_flag(FLAG_C, False); base = 2  # CLC
        elif op == 0x38: self._set_flag(FLAG_C, True);  base = 2  # SEC
        elif op == 0xB8: self._set_flag(FLAG_V, False); base = 2  # CLV
        elif op == 0xD8: self._set_flag(FLAG_D, False); base = 2  # CLD
        elif op == 0xF8: self._set_flag(FLAG_D, True);  base = 2  # SED
        elif op == 0x58: self._set_flag(FLAG_I, False); base = 2  # CLI
        elif op == 0x78: self._set_flag(FLAG_I, True);  base = 2  # SEI
        elif op == 0xC2:  # REP — clear status bits
            self.p &= (~self._fetch8()) & 0xFF; base = 3
        elif op == 0xE2:  # SEP — set status bits
            self.p |= self._fetch8(); base = 3

        # === NOP / BRK ===
        elif op == 0xEA: base = 2  # NOP
        elif op == 0x00:           # BRK — treat as halt for experiments
            self.pc = (self.pc + 1) & 0xFFFF
            self.halted = True; base = 8
        else:
            base = 2  # unknown opcode treated as NOP

        self.cycles += base + extra
        self.instruction_count += 1
        return base + extra

    def run_instructions(self, n: int) -> List[bytes]:
        """Execute up to n instructions, returning a snapshot after each."""
        traces = []
        for _ in range(n):
            if self.halted:
                break
            self.step()
            traces.append(self.snapshot())
        return traces

    def state_summary(self) -> dict:
        flags = ""
        for name, bit in [("N", FLAG_N), ("V", FLAG_V), ("M", FLAG_M),
                          ("X_", FLAG_X), ("D_", FLAG_D), ("I", FLAG_I),
                          ("Z", FLAG_Z), ("C", FLAG_C)]:
            flags += name.rstrip("_") if self._flag(bit) else "."
        return {
            "A":  f"${self.a:04X}", "X":  f"${self.x:04X}", "Y":  f"${self.y:04X}",
            "SP": f"${self.sp:04X}", "PC": f"${self.pc:04X}", "P":  f"${self.p:02X}",
            "flags": flags, "cycles": self.cycles, "instructions": self.instruction_count,
        }
