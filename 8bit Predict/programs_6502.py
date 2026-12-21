"""
programs_6502.py — Test programs for the 6502 emulation ground experiment.

Four graduated programs testing increasing complexity of CPU state evolution:
1. Linear counter — affine map, analytically predictable
2. Fibonacci — carry-dependent recurrence
3. Memory scatter — address-dependent state transitions
4. Memory transform — carry-coupled read-modify-write transitions
"""
from __future__ import annotations
from typing import List, Tuple


def assemble(instructions: List[int]) -> bytes:
    """Convert a list of byte values to a program binary."""
    return bytes(b & 0xFF for b in instructions)


def linear_counter(step_val: int = 3, iterations: int = 20) -> Tuple[bytes, str]:
    """
    Linear counter: A += step_val each iteration, X counts down.

    Math: A(n) = (step_val * n) mod 256. This is an affine map on Z/256Z.
    The VL rotor should learn this as a fixed rotation on S³.

    Assembly:
        CLC             ; $18
        LDA #$00        ; $A9 $00
        LDX #iterations ; $A2 <n>
    loop:
        ADC #step_val   ; $69 <step>
        STA $10         ; $85 $10    ; store accumulator to ZP $10
        DEX             ; $CA
        BNE loop        ; $D0 $FA    ; branch back (-6)
        BRK             ; $00
    """
    loop_offset = -6 & 0xFF  # Two's complement of -6
    program = [
        0x18,                    # CLC
        0xA9, 0x00,              # LDA #$00
        0xA2, iterations & 0xFF, # LDX #iterations
        # loop:
        0x69, step_val & 0xFF,   # ADC #step_val
        0x85, 0x10,              # STA $10
        0xCA,                    # DEX
        0xD0, loop_offset,       # BNE loop
        0x00,                    # BRK
    ]
    desc = f"Linear counter: A += {step_val} for {iterations} iterations"
    return assemble(program), desc


def fibonacci(iterations: int = 20, seed_a: int = 1, seed_b: int = 1) -> Tuple[bytes, str]:
    """
    Seeded Fibonacci-style recurrence mod 256 in zero-page memory.

    Math: fib(n) = fib(n-1) + fib(n-2) mod 256, initialized from
    (seed_a, seed_b). Stores results at ZP $20 and $21.

    Assembly:
        LDA #$01        ; $A9 $01   ; fib(1) = 1
        STA $20         ; $85 $20
        LDA #$01        ; $A9 $01   ; fib(2) = 1
        STA $21         ; $85 $21
        LDX #iterations ; $A2 <n>
    loop:
        CLC             ; $18
        LDA $20         ; $A5 $20   ; load fib(n-2)
        ADC $21         ; $65 $21   ; + fib(n-1)
        STA $22         ; $85 $22   ; store to temp
        LDA $21         ; $A5 $21   ; fib(n-1) becomes fib(n-2)
        STA $20         ; $85 $20
        LDA $22         ; $A5 $22   ; new fib becomes fib(n-1)
        STA $21         ; $85 $21
        DEX             ; $CA
        BNE loop        ; $D0 $EE   ; branch back
        BRK             ; $00
    """
    # loop body is 14 bytes, branch offset = -14 - 2 = -16? Let me count:
    # CLC(1) + LDA zp(2) + ADC zp(2) + STA zp(2) + LDA zp(2) + STA zp(2) + LDA zp(2) + STA zp(2) + DEX(1) = 16 bytes
    # BNE branches back 18 bytes from end of BNE: offset = -(18) = -18
    loop_offset = (-18) & 0xFF
    program = [
        0xA9, seed_a & 0xFF,     # LDA #seed_a
        0x85, 0x20,              # STA $20
        0xA9, seed_b & 0xFF,     # LDA #seed_b
        0x85, 0x21,              # STA $21
        0xA2, iterations & 0xFF, # LDX #iterations
        # loop: (offset 10 from start)
        0x18,                    # CLC
        0xA5, 0x20,              # LDA $20
        0x65, 0x21,              # ADC $21
        0x85, 0x22,              # STA $22
        0xA5, 0x21,              # LDA $21
        0x85, 0x20,              # STA $20
        0xA5, 0x22,              # LDA $22
        0x85, 0x21,              # STA $21
        0xCA,                    # DEX
        0xD0, loop_offset,       # BNE loop
        0x00,                    # BRK
    ]
    desc = f"Fibonacci mod 256 from seeds ({seed_a & 0xFF}, {seed_b & 0xFF}) for {iterations} iterations"
    return assemble(program), desc


def memory_scatter(count: int = 16, start_value: int = 0x41, base_address: int = 0x30) -> Tuple[bytes, str]:
    """
    Write computed values to scattered zero-page addresses.

    Math: ZP[base_address + i] = (i + start_value) mod 256 for i in [0, count).
    Tests indexed addressing and memory-dependent state.

    Assembly:
        LDX #$00        ; $A2 $00
        LDY #count      ; $A0 <count>
    loop:
        TXA             ; $8A       ; A = X (index)
        ASL A           ; $0A       ; A *= 2
        ADC #$03        ; $69 $03   ; A += 3
        ADC #$00        ; $69 $00   ; absorb any extra from ASL (we want i*7+3)
        ; Actually simpler: compute (X * 7 + 3) step by step
        ; Let's just do a simpler pattern: A = X*3 + 5
        STA $30,X       ; $95 $30   ; store to ZP[$30 + X]
        INX             ; $E8
        DEY             ; $88
        BNE loop        ; $D0 ??
        BRK             ; $00
    """
    if count < 1 or count > 255:
        raise ValueError("count must be between 1 and 255")
    if base_address < 0 or base_address > 255 or base_address + count > 256:
        raise ValueError("zero-page base plus count must fit without wrapping")
    # Store (X + start_value) at ZP[base_address + X].
    # loop body: TXA(1) + CLC(1) + ADC#(2) + STA zp,X(2) + INX(1) + DEY(1) = 8 bytes
    # BNE offset = -(8) = -8
    loop_offset = (-8) & 0xFF
    program = [
        0xA2, 0x00,              # LDX #$00
        0xA0, count & 0xFF,      # LDY #count
        # loop:
        0x8A,                    # TXA         ; A = X
        0x18,                    # CLC
        0x69, start_value & 0xFF, # ADC #start_value
        0x95, base_address & 0xFF, # STA base_address,X
        0xE8,                    # INX
        0x88,                    # DEY
        0xD0, loop_offset,       # BNE loop
        0x00,                    # BRK
    ]
    desc = f"Memory scatter: {count} indexed writes from {start_value & 0xFF:#04x} at ZP {base_address:#04x}"
    return assemble(program), desc


def memory_transform(
    iterations: int = 20,
    step_value: int = 3,
    initial: tuple[int, int, int, int, int] = (0x7F, 0xFF, 0x00, 0x81, 0x01),
) -> Tuple[bytes, str]:
    """Exercise zero-page RMW, carry coupling, register control and branches.

    The loop updates $20 arithmetically, increments $21, decrements $22,
    shifts $23, rotates $24 through the carry produced by the shift, then
    counts down X. Every state effect is within the 263-byte rollout view.
    """
    if iterations < 1 or iterations > 255:
        raise ValueError("iterations must be between 1 and 255")
    if len(initial) != 5 or any(not 0 <= value <= 255 for value in initial):
        raise ValueError("initial must contain five byte values")
    loop_offset = (-17) & 0xFF
    program = [
        0xA9, initial[0], 0x85, 0x20,
        0xA9, initial[1], 0x85, 0x21,
        0xA9, initial[2], 0x85, 0x22,
        0xA9, initial[3], 0x85, 0x23,
        0xA9, initial[4], 0x85, 0x24,
        0xA2, iterations & 0xFF,
        0x18,                    # CLC
        0xA5, 0x20,              # LDA $20
        0x69, step_value & 0xFF, # ADC #step
        0x85, 0x20,              # STA $20
        0xE6, 0x21,              # INC $21
        0xC6, 0x22,              # DEC $22
        0x06, 0x23,              # ASL $23
        0x26, 0x24,              # ROL $24 (carry from ASL)
        0xCA,                    # DEX
        0xD0, loop_offset,       # BNE loop
        0x00,                    # BRK
    ]
    desc = (
        f"Memory transform: {iterations} carry-coupled RMW rounds "
        f"with step {step_value & 0xFF}"
    )
    return assemble(program), desc


PROGRAMS = {
    "linear": linear_counter,
    "fibonacci": fibonacci,
    "scatter": memory_scatter,
    "memory_transform": memory_transform,
}
