"""
programs_65816.py

Test programs for the 16-bit 65C816 VL emulator.
"""
from typing import Tuple

def linear_counter(step_val: int = 300, iterations: int = 200) -> Tuple[bytes, str]:
    """
    A 16-bit linear counter loop.
    A = A + step_val (default 300), breaking the 8-bit wrap limit.
    0x1000: 18          CLC
    0x1001: 69 2C 01    ADC #$012C
    0x1004: 80 FA       BRA $1000   (-6)
    """
    lo = step_val & 0xFF
    hi = (step_val >> 8) & 0xFF
    prog = bytes([
        0x18,           # CLC
        0x69, lo, hi,   # ADC #imm16
        0x80, 0xFA      # BRA -6
    ])
    return prog, f"16-bit A += {step_val} (wrap at 65536)"

def fibonacci(iterations: int = 200) -> Tuple[bytes, str]:
    """
    16-bit Fibonacci sequence.
    Z-page $00 = F(n-1)
    Z-page $02 = F(n)
    """
    prog = bytes([
        0xA9, 0x00, 0x00,   # LDA #0
        0x85, 0x00,         # STA $00
        0xA9, 0x01, 0x00,   # LDA #1
        0x85, 0x02,         # STA $02
        # Loop (0x100A):
        0x18,               # CLC
        0xA5, 0x00,         # LDA $00
        0x65, 0x02,         # ADC $02
        0xA6, 0x02,         # LDX $02
        0x86, 0x00,         # STX $00
        0x85, 0x02,         # STA $02
        0x80, 0xF3          # BRA Loop (-13)
    ])
    return prog, "16-bit Fibonacci in ZP"

def memory_scatter(count: int = 200) -> Tuple[bytes, str]:
    """
    16-bit memory scatter.
    Writes X to address indexed by Y.
    Increments X by 17, increments Y by 2.
    """
    prog = bytes([
        0xA2, 0x00, 0x00,   # LDX #0
        0xA0, 0x00, 0x00,   # LDY #0
        # Loop (0x1006):
        0x98,               # TYA
        0x85, 0x00,         # STA $00
        0x8A,               # TXA
        0x92, 0x00,         # STA ($00) - wait, indirect isn't standard in our naive emu list
        # Let's do something simpler: STA abs,X using a fixed base.
        # But we don't have STA abs,X with Y index.
        # So instead:
        0x9D, 0x00, 0x20,   # STA $2000,X
        0xE8,               # INX
        0xE8,               # INX
        0x8A,               # TXA
        0x18,               # CLC
        0x69, 0x11, 0x00,   # ADC #17
        0xAA,               # TAX
        0x80, 0xF4          # BRA (-12) -> Loop is at 0x1006. 0x1013 - 12 = 0x1007 (wait, let's fix offsets)
    ])
    # Let's rebuild memory_scatter carefully
    prog = bytes([
        0xA2, 0x00, 0x00,   # 1000: LDX #0
        # Loop:
        0x8A,               # 1003: TXA
        0x9D, 0x00, 0x20,   # 1004: STA $2000,X  (16-bit write)
        0xE8,               # 1007: INX
        0xE8,               # 1008: INX
        0x18,               # 1009: CLC
        0x69, 0x11, 0x00,   # 100A: ADC #17
        0xAA,               # 100D: TAX
        0x80, 0xF4          # 100E: BRA 1003 (1010 - 1003 = 0D -> 256-13 = 243 = F3)
    ])
    # Correction: BRA to 1003 from 1010. Next instruction is at 1010. 1003 - 1010 = -13 = 0xF3
    prog = bytearray(prog)
    prog[-1] = 0xF3
    return bytes(prog), "16-bit indexed memory writes"
