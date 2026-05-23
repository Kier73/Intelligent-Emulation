from __future__ import annotations

"""Public exports for the standalone 256-bit VL CPU package."""

from .codonic import Codon, CodonRegistry, CodonicAddress, compile_codon_address, hash64
from .cpu import (
    CPUConfig,
    ComboReceipt,
    ExecutionReceipt,
    I,
    INSTRUCTION_BY_NAME,
    INSTRUCTION_BY_OPCODE,
    INSTRUCTION_SIZE,
    InstructionSpec,
    InstructionWord,
    RunReport,
    VLCPU,
)
from .memory import ByteMemory, MemoryReceipt
from .programs import (
    build_countdown_program,
    build_dot_product_program,
    build_explicit_memcpy_program,
    build_memcpy_loop_program,
    console_demo_report,
    countdown_demo_report,
    demo_report,
    dot_product_demo_report,
    explicit_combo_demo_report,
    memcpy_demo_report,
    pack_u64_vector,
)
from .seed import Seed256, build_seed, parse_seed, verify_seed

__all__ = [
    "ByteMemory",
    "CPUConfig",
    "Codon",
    "CodonRegistry",
    "CodonicAddress",
    "ComboReceipt",
    "ExecutionReceipt",
    "I",
    "INSTRUCTION_BY_NAME",
    "INSTRUCTION_BY_OPCODE",
    "INSTRUCTION_SIZE",
    "InstructionSpec",
    "InstructionWord",
    "MemoryReceipt",
    "RunReport",
    "Seed256",
    "VLCPU",
    "build_countdown_program",
    "build_dot_product_program",
    "build_explicit_memcpy_program",
    "build_memcpy_loop_program",
    "build_seed",
    "compile_codon_address",
    "console_demo_report",
    "countdown_demo_report",
    "demo_report",
    "dot_product_demo_report",
    "explicit_combo_demo_report",
    "hash64",
    "memcpy_demo_report",
    "pack_u64_vector",
    "parse_seed",
    "verify_seed",
]
