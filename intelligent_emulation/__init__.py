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
from .adapters import compile_finite_ground
from .correspondence import (\n    CorrespondenceReport, CorrespondenceWitness, GroundCorrespondence,\n    verify_correspondence,\n)\nfrom .relational import (
    FiniteGroundRuntime, GroundRuntimeState, GroundStepReceipt, GroundStepResult,
)
from .model import (
    CongruenceReport, CongruenceWitness, Evidence, EvidenceStatus,
    FiniteSystemGround, ModelError, TransitionEvidence,
)
from .genome import EmulationGenome, compile_genome
from .trace import TraceBundle, TraceComparison, compare_trace_bundles, load_trace_jsonl, trace_to_jsonl
from .cpu6502_adapter import build_cpu6502_system, run_cpu6502_program
from .microvm import (
    Instruction, VMRun, build_microvm_system, reference_run_microvm, run_microvm,
    encode_instruction, encode_program, decode_instruction,
    run_bytecode_microvm, reference_run_bytecode_microvm, run_genome_microvm,
)

__all__ = [
    "EmulatedState", "EmulationFault", "ExecutionReceipt", "Invariant",
    "Operation", "StepResult", "SystemDefinition", "execute_step",
    "run_program", "ByteTraceModel", "infer_byte_trace",
    "Evidence", "EvidenceStatus", "TransitionEvidence", "FiniteSystemGround",
    "CongruenceWitness", "CongruenceReport", "ModelError", "compile_finite_ground",
    "FiniteGroundRuntime", "GroundRuntimeState", "GroundStepReceipt", "GroundStepResult",\n    "GroundCorrespondence", "CorrespondenceWitness", "CorrespondenceReport", "verify_correspondence",
    "Instruction", "VMRun",
    "build_microvm_system", "reference_run_microvm", "run_microvm",
    "encode_instruction", "encode_program", "decode_instruction",
    "run_bytecode_microvm", "reference_run_bytecode_microvm", "run_genome_microvm",
    "EmulationGenome", "compile_genome", "TraceBundle", "TraceComparison", "compare_trace_bundles", "load_trace_jsonl", "trace_to_jsonl",
    "build_cpu6502_system", "run_cpu6502_program",
]
