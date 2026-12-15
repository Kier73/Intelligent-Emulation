"""A tiny 8-bit virtual machine used as the first reference-backed emulator.

The production path executes transitions through the v2 kernel. A deliberately
separate reference interpreter implements the same small ISA directly so
per-instruction state can be compared without sharing the kernel handlers.
"""
from __future__ import annotations

import copy
from dataclasses import dataclass
from typing import Any, Mapping, Sequence

from .kernel import (
    EmulatedState,
    EmulationFault,
    ExecutionReceipt,
    Invariant,
    Operation,
    SystemDefinition,
    execute_step,
)


REGISTERS = ("A", "B", "C", "D")
MEMORY_SIZE = 16
INITIAL_STATE: dict[str, Any] = {
    "registers": {name: 0 for name in REGISTERS},
    "memory": [0] * MEMORY_SIZE,
    "pc": 0,
    "halted": False,
}


@dataclass(frozen=True)
class Instruction:
    opcode: str
    arguments: Mapping[str, Any]


@dataclass(frozen=True)
class VMRun:
    state: EmulatedState
    receipts: tuple[ExecutionReceipt, ...]
    stop_reason: str


def _reg(arguments: Mapping[str, Any], key: str) -> str:
    value = str(arguments.get(key, ""))
    if value not in REGISTERS:
        raise EmulationFault(f"invalid register for {key}: {value!r}")
    return value


def _byte(arguments: Mapping[str, Any], key: str) -> int:
    value = arguments.get(key)
    if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 255:
        raise EmulationFault(f"{key} must be an integer in [0, 255]")
    return value


def _address(arguments: Mapping[str, Any]) -> int:
    value = arguments.get("address")
    if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value < MEMORY_SIZE:
        raise EmulationFault(f"address must be an integer in [0, {MEMORY_SIZE - 1}]")
    return value


def _next(state: Mapping[str, Any]) -> dict[str, Any]:
    return copy.deepcopy(dict(state))


def _load_imm(state: dict[str, Any], args: dict[str, Any]) -> Mapping[str, Any]:
    result = _next(state)
    result["registers"][_reg(args, "dst")] = _byte(args, "value")
    result["pc"] = int(state["pc"]) + 1
    return result


def _add(state: dict[str, Any], args: dict[str, Any]) -> Mapping[str, Any]:
    result = _next(state)
    dst, left, right = (_reg(args, key) for key in ("dst", "left", "right"))
    result["registers"][dst] = (
        int(state["registers"][left]) + int(state["registers"][right])
    ) & 0xFF
    result["pc"] = int(state["pc"]) + 1
    return result


def _xor(state: dict[str, Any], args: dict[str, Any]) -> Mapping[str, Any]:
    result = _next(state)
    dst, left, right = (_reg(args, key) for key in ("dst", "left", "right"))
    result["registers"][dst] = (
        int(state["registers"][left]) ^ int(state["registers"][right])
    )
    result["pc"] = int(state["pc"]) + 1
    return result


def _store(state: dict[str, Any], args: dict[str, Any]) -> Mapping[str, Any]:
    result = _next(state)
    src = _reg(args, "src")
    result["memory"][_address(args)] = int(state["registers"][src])
    result["pc"] = int(state["pc"]) + 1
    return result


def _load(state: dict[str, Any], args: dict[str, Any]) -> Mapping[str, Any]:
    result = _next(state)
    dst = _reg(args, "dst")
    result["registers"][dst] = int(state["memory"][_address(args)])
    result["pc"] = int(state["pc"]) + 1
    return result


def _jump_if_zero(state: dict[str, Any], args: dict[str, Any]) -> Mapping[str, Any]:
    result = _next(state)
    reg = _reg(args, "reg")
    target = args.get("target")
    if isinstance(target, bool) or not isinstance(target, int):
        raise EmulationFault("target must be an integer")
    result["pc"] = target if int(state["registers"][reg]) == 0 else int(state["pc"]) + 1
    return result


def _halt(state: dict[str, Any], args: dict[str, Any]) -> Mapping[str, Any]:
    result = _next(state)
    result["halted"] = True
    result["pc"] = int(state["pc"]) + 1
    return result


def build_microvm_system() -> SystemDefinition:
    """Return the v1 8-bit machine contract."""
    def valid_state(state: Mapping[str, Any]) -> bool:
        registers = state.get("registers")
        memory = state.get("memory")
        return (
            isinstance(registers, Mapping)
            and set(registers) == set(REGISTERS)
            and all(isinstance(v, int) and 0 <= v <= 255 for v in registers.values())
            and isinstance(memory, list)
            and len(memory) == MEMORY_SIZE
            and all(isinstance(v, int) and 0 <= v <= 255 for v in memory)
            and isinstance(state.get("pc"), int)
            and not isinstance(state.get("pc"), bool)
            and state["pc"] >= 0
            and isinstance(state.get("halted"), bool)
        )

    operations = {
        "load_imm": Operation("load_imm", _load_imm, "Load an 8-bit immediate into a register."),
        "add": Operation("add", _add, "Add two registers modulo 256."),
        "xor": Operation("xor", _xor, "XOR two registers."),
        "store": Operation("store", _store, "Store a register in 16-byte memory."),
        "load": Operation("load", _load, "Load a memory byte into a register."),
        "jump_if_zero": Operation("jump_if_zero", _jump_if_zero, "Branch when a register is zero."),
        "halt": Operation("halt", _halt, "Stop execution."),
    }
    return SystemDefinition(
        system_id="intelligent_emulation.microvm8",
        version="1.0.0",
        initial_state=INITIAL_STATE,
        operations=operations,
        invariants=(
            Invariant("machine_state_well_formed", valid_state),
        ),
        implementation_digest="microvm8-reference-adapter-v1",
    )


def run_microvm(
    program: Sequence[Instruction],
    *,
    max_steps: int = 256,
) -> VMRun:
    """Execute instructions through the invariant-gated kernel."""
    if max_steps < 0:
        raise EmulationFault("max_steps cannot be negative")
    system = build_microvm_system()
    state = EmulatedState.initial(system)
    receipts: list[ExecutionReceipt] = []
    previous = ""

    while not bool(state.data["halted"]):
        pc = int(state.data["pc"])
        if pc >= len(program):
            return VMRun(state, tuple(receipts), "program_end")
        if len(receipts) >= max_steps:
            return VMRun(state, tuple(receipts), "step_limit")

        instruction = program[pc]
        result = execute_step(
            system,
            state,
            instruction.opcode,
            instruction.arguments,
            previous_receipt_digest=previous,
        )
        receipts.append(result.receipt)
        if not result.receipt.committed:
            return VMRun(state, tuple(receipts), "invariant_rejected")
        state = result.state
        previous = result.receipt.receipt_digest

    return VMRun(state, tuple(receipts), "halted")


def reference_run_microvm(
    program: Sequence[Instruction],
    *,
    max_steps: int = 256,
) -> tuple[dict[str, Any], tuple[dict[str, Any], ...], str]:
    """Independent reference interpreter; it does not call kernel handlers."""
    if max_steps < 0:
        raise ValueError("max_steps cannot be negative")
    state = copy.deepcopy(INITIAL_STATE)
    trace: list[dict[str, Any]] = []

    while not state["halted"]:
        pc = state["pc"]
        if pc >= len(program):
            return state, tuple(trace), "program_end"
        if len(trace) >= max_steps:
            return state, tuple(trace), "step_limit"

        instruction = program[pc]
        args = instruction.arguments
        op = instruction.opcode
        registers = state["registers"]
        memory = state["memory"]

        if op == "load_imm":
            dst = str(args["dst"])
            value = int(args["value"])
            if dst not in REGISTERS or not 0 <= value <= 255:
                raise ValueError("invalid load_imm")
            registers[dst] = value
            state["pc"] += 1
        elif op == "add":
            dst, left, right = (str(args[k]) for k in ("dst", "left", "right"))
            if any(reg not in REGISTERS for reg in (dst, left, right)):
                raise ValueError("invalid add register")
            registers[dst] = (registers[left] + registers[right]) & 0xFF
            state["pc"] += 1
        elif op == "xor":
            dst, left, right = (str(args[k]) for k in ("dst", "left", "right"))
            if any(reg not in REGISTERS for reg in (dst, left, right)):
                raise ValueError("invalid xor register")
            registers[dst] = registers[left] ^ registers[right]
            state["pc"] += 1
        elif op == "store":
            src, address = str(args["src"]), int(args["address"])
            if src not in REGISTERS or not 0 <= address < MEMORY_SIZE:
                raise ValueError("invalid store")
            memory[address] = registers[src]
            state["pc"] += 1
        elif op == "load":
            dst, address = str(args["dst"]), int(args["address"])
            if dst not in REGISTERS or not 0 <= address < MEMORY_SIZE:
                raise ValueError("invalid load")
            registers[dst] = memory[address]
            state["pc"] += 1
        elif op == "jump_if_zero":
            reg, target = str(args["reg"]), int(args["target"])
            if reg not in REGISTERS or target < 0:
                raise ValueError("invalid jump")
            state["pc"] = target if registers[reg] == 0 else state["pc"] + 1
        elif op == "halt":
            state["halted"] = True
            state["pc"] += 1
        else:
            raise ValueError(f"unknown opcode: {op}")

        trace.append(copy.deepcopy(state))

    return state, tuple(trace), "halted"
