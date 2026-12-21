"""Bounded adapter for the repository's existing MOS 6502 emulator.

The complete 64 KiB memory image is part of the emulated state. This is
intentionally correctness-first: full-memory receipts are expensive, but they
avoid pretending that a partial register snapshot is the whole machine.
"""
from __future__ import annotations

import hashlib
import sys
from pathlib import Path
from typing import Any, Mapping

from .kernel import EmulatedState, EmulationFault, ExecutionReceipt, Invariant, Operation, SystemDefinition, execute_step
from .microvm import VMRun


_CPU_DIR = Path(__file__).resolve().parents[1] / "8bit Predict"
if str(_CPU_DIR) not in sys.path:
    sys.path.insert(0, str(_CPU_DIR))

from emu6502 import CPU6502  # noqa: E402
from semantic_transition_predictor import predict_semantic_transition  # noqa: E402


MEMORY_BYTES = 65536
MEMORY_HEX_LENGTH = MEMORY_BYTES * 2


def _serialize(cpu: CPU6502) -> dict[str, Any]:
    return {
        "a": cpu.a,
        "x": cpu.x,
        "y": cpu.y,
        "sp": cpu.sp,
        "pc": cpu.pc,
        "p": cpu.p,
        "memory_hex": cpu.memory.hex(),
        "cycles": cpu.cycles,
        "halted": cpu.halted,
        "instruction_count": cpu.instruction_count,
    }


def _valid_state(state: Mapping[str, Any]) -> bool:
    for key in ("a", "x", "y", "sp", "p"):
        value = state.get(key)
        if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 255:
            return False
    pc = state.get("pc")
    if isinstance(pc, bool) or not isinstance(pc, int) or not 0 <= pc <= 0xFFFF:
        return False
    for key in ("cycles", "instruction_count"):
        value = state.get(key)
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            return False
    memory_hex = state.get("memory_hex")
    if not isinstance(memory_hex, str) or len(memory_hex) != MEMORY_HEX_LENGTH:
        return False
    try:
        bytes.fromhex(memory_hex)
    except ValueError:
        return False
    return isinstance(state.get("halted"), bool)


def pack_cpu6502_observation(state: Mapping[str, Any]) -> bytes:
    """Pack registers, counters and the complete memory image into a fixed-width frame."""
    registers = bytes(int(state[key]) for key in ("a", "x", "y", "sp", "p"))
    pc = int(state["pc"]).to_bytes(2, "little", signed=False)
    cycles = int(state["cycles"]).to_bytes(8, "little", signed=False)
    instruction_count = int(state["instruction_count"]).to_bytes(8, "little", signed=False)
    halted = bytes((int(bool(state["halted"])),))
    memory = bytes.fromhex(str(state["memory_hex"]))
    return registers + pc + cycles + instruction_count + halted + memory


def predict_cpu6502_semantic_transition(
    state: Mapping[str, Any],
    program: bytes,
    *,
    load_address: int = 0x0600,
) -> dict[str, Any]:
    """Bind a bounded semantic prediction to a full 64 KiB adapter state.

    The predictor's current semantic observation is the register/status/PC and
    zero-page projection. The wrapper binds that partial view to the digest of
    the complete 64 KiB source state and verifies that the static program image
    still matches the corresponding bytes in that state.
    """
    if not _valid_state(state):
        raise EmulationFault("state is not a valid full 6502 adapter state")
    if not isinstance(program, bytes):
        raise EmulationFault("program must be bytes")
    if isinstance(load_address, bool) or not isinstance(load_address, int):
        raise EmulationFault("load_address must be an integer")
    if not 0 <= load_address <= 0xFFFF or load_address + len(program) > MEMORY_BYTES:
        raise EmulationFault("program must fit in the 64 KiB address space")

    memory = bytes.fromhex(str(state["memory_hex"]))
    source_digest = hashlib.sha256(pack_cpu6502_observation(state)).hexdigest()
    program_digest = hashlib.sha256(program).hexdigest()
    if memory[load_address:load_address + len(program)] != program:
        prediction = {
            "schema": "intelligent_emulation.semantic_transition.v1",
            "supported": False,
            "opcode": None,
            "source_pc": int(state["pc"]),
            "next_pc": None,
            "register_updates": {},
            "status": None,
            "memory_writes": {},
            "reason": "static program image differs from the full observed memory state",
        }
    else:
        snapshot = (
            bytes(int(state[key]) for key in ("a", "x", "y", "sp"))
            + int(state["pc"]).to_bytes(2, "little")
            + bytes((int(state["p"]),))
            + memory[:256]
        )
        prediction = predict_semantic_transition(
            snapshot, program, load_address=load_address, memory=memory
        )
    return {
        "schema": "intelligent_emulation.cpu6502_semantic_prediction.v1",
        "source_state_digest": source_digest,
        "program_digest": program_digest,
        "load_address": load_address,
        "prediction": prediction,
    }


def build_cpu6502_system(program: bytes, *, load_address: int = 0x0600) -> SystemDefinition:
    """Build a 6502 system whose complete mutable memory is explicit state."""
    if not isinstance(program, bytes):
        raise EmulationFault("program must be bytes")
    if isinstance(load_address, bool) or not isinstance(load_address, int):
        raise EmulationFault("load_address must be an integer")
    if not 0 <= load_address <= 0xFFFF or load_address + len(program) > MEMORY_BYTES:
        raise EmulationFault("program must fit in the 64 KiB address space")

    cpu = CPU6502()
    cpu.load_program(program, addr=load_address)
    initial_state = _serialize(cpu)

    def step_handler(state: dict[str, Any], args: dict[str, Any]) -> Mapping[str, Any]:
        memory = bytearray.fromhex(state["memory_hex"])
        cpu = CPU6502(
            a=state["a"], x=state["x"], y=state["y"], sp=state["sp"],
            pc=state["pc"], p=state["p"], memory=memory,
            cycles=state["cycles"], halted=state["halted"],
            instruction_count=state["instruction_count"],
        )
        cpu.step()
        return _serialize(cpu)

    return SystemDefinition(
        system_id="intelligent_emulation.mos6502",
        version="adapter-v1",
        initial_state=initial_state,
        operations={"step": Operation("step", step_handler, "Execute one MOS 6502 instruction.")},
        invariants=(Invariant("6502_state_well_formed", _valid_state),),
        implementation_digest=hashlib.sha256(program).hexdigest(),
    )


def run_cpu6502_program(
    program: bytes,
    *,
    load_address: int = 0x0600,
    max_steps: int = 10000,
    capture_observations: bool = False,
) -> VMRun:
    """Run the existing CPU6502 through the v2 receipt and invariant kernel."""
    if max_steps < 0:
        raise EmulationFault("max_steps cannot be negative")
    system = build_cpu6502_system(program, load_address=load_address)
    state = EmulatedState.initial(system)
    receipts: list[ExecutionReceipt] = []
    observations: list[bytes] = []
    previous = ""

    while not bool(state.data["halted"]):
        if len(receipts) >= max_steps:
            return VMRun(state, tuple(receipts), "step_limit", tuple(observations), system.system_id, system.version, system.contract_digest)
        result = execute_step(
            system, state, "step", {}, previous_receipt_digest=previous,
        )
        receipts.append(result.receipt)
        if not result.receipt.committed:
            if capture_observations:
                observations.append(pack_cpu6502_observation(state.data))
            return VMRun(state, tuple(receipts), "invariant_rejected", tuple(observations), system.system_id, system.version, system.contract_digest)
        state = result.state
        previous = result.receipt.receipt_digest
        if capture_observations:
            observations.append(pack_cpu6502_observation(state.data))
    return VMRun(state, tuple(receipts), "halted", tuple(observations), system.system_id, system.version, system.contract_digest)
