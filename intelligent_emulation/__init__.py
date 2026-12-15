"""Intelligent Emulation v2: bounded, evidence-bearing system emulation."""

from .kernel import (
    EmulatedState,
    EmulationFault,
    ExecutionReceipt,
    Invariant,
    Operation,
    StepResult,
    SystemDefinition,
    execute_step,
    run_program,
)
from .byte_language import ByteTraceModel, infer_byte_trace
from .cpu6502_adapter import build_cpu6502_system, run_cpu6502_program
from .microvm import (
    Instruction, VMRun, build_microvm_system, reference_run_microvm, run_microvm,
    encode_instruction, encode_program, decode_instruction,
    run_bytecode_microvm, reference_run_bytecode_microvm,
)

__all__ = [
    "EmulatedState", "EmulationFault", "ExecutionReceipt", "Invariant",
    "Operation", "StepResult", "SystemDefinition", "execute_step",
    "run_program", "ByteTraceModel", "infer_byte_trace", "Instruction", "VMRun",
    "build_microvm_system", "reference_run_microvm", "run_microvm",
    "encode_instruction", "encode_program", "decode_instruction",
    "run_bytecode_microvm", "reference_run_bytecode_microvm",
    "build_cpu6502_system", "run_cpu6502_program",
]
