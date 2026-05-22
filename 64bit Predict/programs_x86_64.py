"""
programs_x86_64.py

Test programs for the 64-bit AMD64 VL emulator.
Uses Keystone Engine to assemble x86-64 instructions dynamically.
"""
from typing import Tuple
from keystone import Ks, KS_ARCH_X86, KS_MODE_64

def assemble(code: str) -> bytes:
    ks = Ks(KS_ARCH_X86, KS_MODE_64)
    encoding, count = ks.asm(code)
    return bytes(encoding)

def linear_counter() -> Tuple[bytes, str]:
    """
    64-bit linear counter loop.
    RAX = RAX + 0x123456789ABCDEF0
    Triggers massive cascades across the 8-byte boundaries.
    """
    code = """
    mov rax, 0
    movabs rbx, 0x123456789ABCDEF0

    .loop:
    add rax, rbx
    jmp .loop
    """
    return assemble(code), "64-bit x86-64 Linear Counter (RAX += 0x12345678...)"

def fibonacci() -> Tuple[bytes, str]:
    """
    64-bit Fibonacci sequence in registers.
    RAX = F(n-1)
    RBX = F(n)
    RCX = temp
    """
    code = """
    mov rax, 0
    mov rbx, 1

    .loop:
    mov rcx, rax
    add rcx, rbx
    mov rax, rbx
    mov rbx, rcx
    jmp .loop
    """
    return assemble(code), "64-bit x86-64 Fibonacci (RAX, RBX)"

def memory_scatter() -> Tuple[bytes, str]:
    """
    64-bit SIB indexed memory writes.
    RDI = base pointer (0x1100000)
    RSI = index
    """
    code = """
    mov rdi, 0x1100000
    mov rsi, 0

    .loop:
    mov [rdi + rsi*8], rsi
    inc rsi
    jmp .loop
    """
    return assemble(code), "64-bit x86-64 Indexed Memory Scatter (SIB)"

def xorshift() -> Tuple[bytes, str]:
    """
    64-bit Xorshift PRNG.
    Highly non-linear bitwise scrambling using SHL, SHR, and XOR.
    """
    code = """
    movabs rax, 0x8817264546332525
    .loop:
    mov rbx, rax
    shl rbx, 13
    xor rax, rbx
    mov rbx, rax
    shr rbx, 7
    xor rax, rbx
    mov rbx, rax
    shl rbx, 17
    xor rax, rbx
    jmp .loop
    """
    return assemble(code), "64-bit x86-64 Xorshift PRNG (Chaos)"

def collatz() -> Tuple[bytes, str]:
    """
    Collatz Conjecture (3n+1).
    Wild data-dependent branching.
    """
    code = """
    mov rax, 27
    .loop:
    cmp rax, 1
    je .end
    test rax, 1
    jz .even
    .odd:
    mov rbx, rax
    shl rax, 1
    add rax, rbx
    inc rax
    jmp .loop
    .even:
    shr rax, 1
    jmp .loop
    .end:
    jmp .end
    """
    return assemble(code), "64-bit x86-64 Collatz Conjecture (Branching)"

def recursive_factorial() -> Tuple[bytes, str]:
    """
    Recursive Subroutine.
    Tests RSP stack manipulation and memory mutations.
    """
    code = """
    mov rax, 5
    call .fact
    .end:
    jmp .end

    .fact:
    cmp rax, 1
    jle .base
    push rax
    dec rax
    call .fact
    pop rbx
    imul rax, rbx
    ret
    .base:
    mov rax, 1
    ret
    """
    return assemble(code), "64-bit x86-64 Recursive Factorial (Stack)"
