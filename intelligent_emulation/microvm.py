"""A tiny 8-bit virtual machine used as the first reference-backed emulator.

The production path executes transitions through the v2 kernel. A deliberately
separate reference interpreter implements the same small ISA directly so
per-instruction state can be compared without sharing the kernel handlers.
"""
from __future__ import annotations

import copy
import hashlib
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
IO_INPUT_PORT = 12
IO_OUTPUT_PORT = 13
IO_READY_PORT = 14
IO_OUTPUT_COUNT_PORT = 15

INITIAL_STATE: dict[str, Any] = {
    "registers": {name: 0 for name in REGISTERS},
    "memory": [0] * MEMORY_SIZE,
    "io_input": [],
    "io_cursor": 0,
    "io_output": [],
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
    observations: tuple[bytes, ...] = ()
    system_id: str = ""
    system_version: str = ""
    contract_digest: str = ""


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


def _normalize_io_input(values: Sequence[int] | bytes) -> list[int]:
    result = list(values)
    if any(isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 255 for value in result):
        raise EmulationFault("I/O input observations must be bytes")
    return result

def _pack_microvm_observation(state: Mapping[str, Any]) -> bytes:
    """Fixed-width projection of registers, PC, RAM and I/O commitments."""
    registers = bytes(int(state["registers"][name]) for name in REGISTERS)
    pc = int(state["pc"]).to_bytes(8, "little", signed=False)
    halted = bytes((int(bool(state["halted"])),))
    cursor = int(state["io_cursor"]).to_bytes(8, "little", signed=False)
    input_len = len(state["io_input"]).to_bytes(8, "little", signed=False)
    output_len = len(state["io_output"]).to_bytes(8, "little", signed=False)
    memory = bytes(state["memory"])
    input_digest = hashlib.sha256(bytes(state["io_input"])).digest()
    output_digest = hashlib.sha256(bytes(state["io_output"])).digest()
    return registers + pc + halted + cursor + input_len + output_len + memory + input_digest + output_digest




def _next(state: Mapping[str, Any]) -> dict[str, Any]:
    return copy.deepcopy(dict(state))


def _advance_pc(state: Mapping[str, Any], args: Mapping[str, Any]) -> int:
    advance = args.get("_pc_advance", 1)
    if isinstance(advance, bool) or not isinstance(advance, int) or advance < 1:
        raise EmulationFault("_pc_advance must be a positive integer")
    return int(state["pc"]) + advance


def _load_imm(state: dict[str, Any], args: dict[str, Any]) -> Mapping[str, Any]:
    result = _next(state)
    result["registers"][_reg(args, "dst")] = _byte(args, "value")
    result["pc"] = _advance_pc(state, args)
    return result


def _add(state: dict[str, Any], args: dict[str, Any]) -> Mapping[str, Any]:
    result = _next(state)
    dst, left, right = (_reg(args, key) for key in ("dst", "left", "right"))
    result["registers"][dst] = (
        int(state["registers"][left]) + int(state["registers"][right])
    ) & 0xFF
    result["pc"] = _advance_pc(state, args)
    return result


def _xor(state: dict[str, Any], args: dict[str, Any]) -> Mapping[str, Any]:
    result = _next(state)
    dst, left, right = (_reg(args, key) for key in ("dst", "left", "right"))
    result["registers"][dst] = (
        int(state["registers"][left]) ^ int(state["registers"][right])
    )
    result["pc"] = _advance_pc(state, args)
    return result


def _store(state: dict[str, Any], args: dict[str, Any]) -> Mapping[str, Any]:
    result = _next(state)
    src = _reg(args, "src")
    address = _address(args)
    value = int(state["registers"][src])
    if address == IO_OUTPUT_PORT:
        result["io_output"].append(value)
    elif address >= IO_INPUT_PORT:
        raise EmulationFault(f"I/O port {address} is not writable")
    else:
        result["memory"][address] = value
    result["pc"] = _advance_pc(state, args)
    return result


def _load(state: dict[str, Any], args: dict[str, Any]) -> Mapping[str, Any]:
    result = _next(state)
    dst = _reg(args, "dst")
    address = _address(args)
    if address == IO_INPUT_PORT:
        cursor = int(state["io_cursor"])
        if cursor >= len(state["io_input"]):
            raise EmulationFault("I/O input queue is exhausted")
        value = int(state["io_input"][cursor])
        result["io_cursor"] = cursor + 1
    elif address == IO_OUTPUT_PORT:
        raise EmulationFault("I/O output port is write-only")
    elif address == IO_READY_PORT:
        value = int(int(state["io_cursor"]) < len(state["io_input"]))
    elif address == IO_OUTPUT_COUNT_PORT:
        value = len(state["io_output"]) & 0xFF
    elif address < IO_INPUT_PORT:
        value = int(state["memory"][address])
    else:
        raise EmulationFault(f"reserved I/O port {address}")
    result["registers"][dst] = value
    result["pc"] = _advance_pc(state, args)
    return result


def _jump_if_zero(state: dict[str, Any], args: dict[str, Any]) -> Mapping[str, Any]:
    result = _next(state)
    reg = _reg(args, "reg")
    target = args.get("target")
    if isinstance(target, bool) or not isinstance(target, int):
        raise EmulationFault("target must be an integer")
    result["pc"] = target if int(state["registers"][reg]) == 0 else _advance_pc(state, args)
    return result


def _halt(state: dict[str, Any], args: dict[str, Any]) -> Mapping[str, Any]:
    result = _next(state)
    result["halted"] = True
    result["pc"] = _advance_pc(state, args)
    return result


def build_microvm_system(io_input: Sequence[int] | bytes = ()) -> SystemDefinition:
    """Return the 8-bit machine contract with replayable memory-mapped I/O."""
    input_observations = _normalize_io_input(io_input)
    initial_state = copy.deepcopy(INITIAL_STATE)
    initial_state["io_input"] = input_observations

    def valid_state(state: Mapping[str, Any]) -> bool:
        registers = state.get("registers")
        memory = state.get("memory")
        io_input_state = state.get("io_input")
        io_output_state = state.get("io_output")
        io_cursor = state.get("io_cursor")
        return (
            isinstance(registers, Mapping)
            and set(registers) == set(REGISTERS)
            and all(isinstance(v, int) and not isinstance(v, bool) and 0 <= v <= 255 for v in registers.values())
            and isinstance(memory, list)
            and len(memory) == MEMORY_SIZE
            and all(isinstance(v, int) and not isinstance(v, bool) and 0 <= v <= 255 for v in memory)
            and isinstance(io_input_state, list)
            and all(isinstance(v, int) and not isinstance(v, bool) and 0 <= v <= 255 for v in io_input_state)
            and isinstance(io_output_state, list)
            and all(isinstance(v, int) and not isinstance(v, bool) and 0 <= v <= 255 for v in io_output_state)
            and isinstance(io_cursor, int) and not isinstance(io_cursor, bool)
            and 0 <= io_cursor <= len(io_input_state)
            and isinstance(state.get("pc"), int)
            and not isinstance(state.get("pc"), bool)
            and state["pc"] >= 0
            and isinstance(state.get("halted"), bool)
        )

    operations = {
        "load_imm": Operation("load_imm", _load_imm, "Load an 8-bit immediate into a register."),
        "add": Operation("add", _add, "Add two registers modulo 256."),
        "xor": Operation("xor", _xor, "XOR two registers."),
        "store": Operation("store", _store, "Write RAM or the output device port."),
        "load": Operation("load", _load, "Read RAM or an observed input/status port."),
        "jump_if_zero": Operation("jump_if_zero", _jump_if_zero, "Branch when a register is zero."),
        "halt": Operation("halt", _halt, "Stop execution."),
    }
    return SystemDefinition(
        system_id="intelligent_emulation.microvm8",
        version="1.1.0",
        initial_state=initial_state,
        operations=operations,
        invariants=(
            Invariant("machine_state_well_formed", valid_state),
        ),
        implementation_digest="microvm8-reference-adapter-v1.1.0",
    )


def run_microvm(
    program: Sequence[Instruction],
    *,
    max_steps: int = 256,
    system: SystemDefinition | None = None,
    io_input: Sequence[int] | bytes = (),
    capture_observations: bool = False,
) -> VMRun:
    """Execute instructions through the invariant-gated kernel."""
    if max_steps < 0:
        raise EmulationFault("max_steps cannot be negative")
    if system is not None and io_input:
        raise EmulationFault("provide I/O observations through the supplied system state")
    system = system or build_microvm_system(io_input)
    state = EmulatedState.initial(system)
    receipts: list[ExecutionReceipt] = []
    observations: list[bytes] = []
    previous = ""

    while not bool(state.data["halted"]):
        pc = int(state.data["pc"])
        if pc >= len(program):
            return VMRun(state, tuple(receipts), "program_end", tuple(observations), system.system_id, system.version, system.contract_digest)
        if len(receipts) >= max_steps:
            return VMRun(state, tuple(receipts), "step_limit", tuple(observations), system.system_id, system.version, system.contract_digest)

        instruction = program[pc]
        if "_pc_advance" in instruction.arguments:
            raise EmulationFault("_pc_advance is reserved for the bytecode decoder")
        execution_arguments = dict(instruction.arguments)
        execution_arguments["_pc_advance"] = 1
        result = execute_step(
            system,
            state,
            instruction.opcode,
            execution_arguments,
            previous_receipt_digest=previous,
        )
        receipts.append(result.receipt)
        if not result.receipt.committed:
            if capture_observations:
                observations.append(_pack_microvm_observation(state.data))
            return VMRun(state, tuple(receipts), "invariant_rejected", tuple(observations), system.system_id, system.version, system.contract_digest)
        state = result.state
        previous = result.receipt.receipt_digest
        if capture_observations:
            observations.append(_pack_microvm_observation(state.data))

    return VMRun(state, tuple(receipts), "halted", tuple(observations), system.system_id, system.version, system.contract_digest)


def reference_run_microvm(
    program: Sequence[Instruction],
    *,
    max_steps: int = 256,
    io_input: Sequence[int] | bytes = (),
) -> tuple[dict[str, Any], tuple[dict[str, Any], ...], str]:
    """Independent reference interpreter; it does not call kernel handlers."""
    if max_steps < 0:
        raise ValueError("max_steps cannot be negative")
    state = copy.deepcopy(INITIAL_STATE)
    state["io_input"] = _normalize_io_input(io_input)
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
            if address == IO_OUTPUT_PORT:
                state["io_output"].append(registers[src])
            elif address >= IO_INPUT_PORT:
                raise ValueError("write to read-only or reserved I/O port")
            else:
                memory[address] = registers[src]
            state["pc"] += 1
        elif op == "load":
            dst, address = str(args["dst"]), int(args["address"])
            if dst not in REGISTERS or not 0 <= address < MEMORY_SIZE:
                raise ValueError("invalid load")
            if address == IO_INPUT_PORT:
                cursor = state["io_cursor"]
                if cursor >= len(state["io_input"]):
                    raise ValueError("I/O input queue exhausted")
                registers[dst] = state["io_input"][cursor]
                state["io_cursor"] += 1
            elif address == IO_OUTPUT_PORT:
                raise ValueError("read from write-only I/O port")
            elif address == IO_READY_PORT:
                registers[dst] = int(state["io_cursor"] < len(state["io_input"]))
            elif address == IO_OUTPUT_COUNT_PORT:
                registers[dst] = len(state["io_output"]) & 0xFF
            else:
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


# Byte-addressed encoding. PC coordinates are byte offsets in this format.
BYTE_OPCODES = {
    "load_imm": 0x01,
    "add": 0x02,
    "xor": 0x03,
    "store": 0x04,
    "load": 0x05,
    "jump_if_zero": 0x06,
    "halt": 0xFF,
}
OPCODE_NAMES = {value: key for key, value in BYTE_OPCODES.items()}
REGISTER_IDS = {name: index for index, name in enumerate(REGISTERS)}
ID_REGISTERS = {value: key for key, value in REGISTER_IDS.items()}


def encode_instruction(instruction: Instruction) -> bytes:
    """Encode one instruction into the v1 bytecode format."""
    op = instruction.opcode
    args = instruction.arguments
    if op == "load_imm":
        return bytes((BYTE_OPCODES[op], REGISTER_IDS[_reg(args, "dst")], _byte(args, "value")))
    if op in {"add", "xor"}:
        return bytes((
            BYTE_OPCODES[op],
            REGISTER_IDS[_reg(args, "dst")],
            REGISTER_IDS[_reg(args, "left")],
            REGISTER_IDS[_reg(args, "right")],
        ))
    if op == "store":
        return bytes((BYTE_OPCODES[op], REGISTER_IDS[_reg(args, "src")], _address(args)))
    if op == "load":
        return bytes((BYTE_OPCODES[op], REGISTER_IDS[_reg(args, "dst")], _address(args)))
    if op == "jump_if_zero":
        reg = REGISTER_IDS[_reg(args, "reg")]
        target = args.get("target")
        if isinstance(target, bool) or not isinstance(target, int) or not 0 <= target <= 0xFFFF:
            raise EmulationFault("bytecode branch target must be in [0, 65535]")
        return bytes((BYTE_OPCODES[op], reg, target & 0xFF, (target >> 8) & 0xFF))
    if op == "halt":
        return bytes((BYTE_OPCODES[op],))
    raise EmulationFault(f"unknown opcode for bytecode encoding: {op}")


def encode_program(instructions: Sequence[Instruction]) -> bytes:
    """Concatenate encoded instructions into one immutable byte image."""
    return b"".join(encode_instruction(instruction) for instruction in instructions)


def decode_instruction(program: bytes, pc: int) -> Instruction:
    """Decode one bytecode instruction at a byte-addressed program counter."""
    if not isinstance(program, bytes):
        raise EmulationFault("program must be bytes")
    if pc < 0 or pc >= len(program):
        raise EmulationFault("program counter is outside the bytecode image")
    opcode = program[pc]
    name = OPCODE_NAMES.get(opcode)
    if name is None:
        raise EmulationFault(f"unknown bytecode opcode: 0x{opcode:02x}")

    widths = {
        "load_imm": 3, "add": 4, "xor": 4, "store": 3,
        "load": 3, "jump_if_zero": 4, "halt": 1,
    }
    width = widths[name]
    if pc + width > len(program):
        raise EmulationFault(f"truncated {name} instruction at byte offset {pc}")
    raw = program[pc:pc + width]

    def register(index: int) -> str:
        if index not in ID_REGISTERS:
            raise EmulationFault(f"invalid register id: {index}")
        return ID_REGISTERS[index]

    if name == "load_imm":
        args = {"dst": register(raw[1]), "value": raw[2]}
    elif name in {"add", "xor"}:
        args = {"dst": register(raw[1]), "left": register(raw[2]), "right": register(raw[3])}
    elif name == "store":
        args = {"src": register(raw[1]), "address": raw[2]}
    elif name == "load":
        args = {"dst": register(raw[1]), "address": raw[2]}
    elif name == "jump_if_zero":
        args = {"reg": register(raw[1]), "target": raw[2] | (raw[3] << 8)}
    else:
        args = {}
    args["_pc_advance"] = width
    return Instruction(name, args)


def run_bytecode_microvm(
    program: bytes,
    *,
    max_steps: int = 256,
    system: SystemDefinition | None = None,
    io_input: Sequence[int] | bytes = (),
    capture_observations: bool = False,
) -> VMRun:
    """Execute a byte-addressed program through the same invariant-gated kernel."""
    if not isinstance(program, bytes):
        raise EmulationFault("program must be bytes")
    if max_steps < 0:
        raise EmulationFault("max_steps cannot be negative")
    if system is not None and io_input:
        raise EmulationFault("provide I/O observations through the supplied system state")
    system = system or build_microvm_system(io_input)
    state = EmulatedState.initial(system)
    receipts: list[ExecutionReceipt] = []
    observations: list[bytes] = []
    previous = ""

    while not bool(state.data["halted"]):
        pc = int(state.data["pc"])
        if pc >= len(program):
            return VMRun(state, tuple(receipts), "program_end", tuple(observations), system.system_id, system.version, system.contract_digest)
        if len(receipts) >= max_steps:
            return VMRun(state, tuple(receipts), "step_limit", tuple(observations), system.system_id, system.version, system.contract_digest)
        instruction = decode_instruction(program, pc)
        result = execute_step(
            system, state, instruction.opcode, instruction.arguments,
            previous_receipt_digest=previous,
        )
        receipts.append(result.receipt)
        if not result.receipt.committed:
            if capture_observations:
                observations.append(_pack_microvm_observation(state.data))
            return VMRun(state, tuple(receipts), "invariant_rejected", tuple(observations), system.system_id, system.version, system.contract_digest)
        state = result.state
        previous = result.receipt.receipt_digest
        if capture_observations:
            observations.append(_pack_microvm_observation(state.data))
    return VMRun(state, tuple(receipts), "halted", tuple(observations), system.system_id, system.version, system.contract_digest)


def reference_run_bytecode_microvm(
    program: bytes,
    *,
    max_steps: int = 256,
    io_input: Sequence[int] | bytes = (),
) -> tuple[dict[str, Any], tuple[dict[str, Any], ...], str]:
    """Independent byte-fetch/decode interpreter for differential checking."""
    if not isinstance(program, bytes):
        raise ValueError("program must be bytes")
    if max_steps < 0:
        raise ValueError("max_steps cannot be negative")
    state = copy.deepcopy(INITIAL_STATE)
    state["io_input"] = _normalize_io_input(io_input)
    trace: list[dict[str, Any]] = []

    while not state["halted"]:
        pc = state["pc"]
        if pc >= len(program):
            return state, tuple(trace), "program_end"
        if len(trace) >= max_steps:
            return state, tuple(trace), "step_limit"
        opcode = program[pc]
        registers = state["registers"]
        memory = state["memory"]

        if opcode == 0x01:
            if pc + 3 > len(program):
                raise ValueError("truncated load_imm")
            dst_id, value = program[pc + 1], program[pc + 2]
            if dst_id not in ID_REGISTERS:
                raise ValueError("invalid register id")
            registers[ID_REGISTERS[dst_id]] = value
            state["pc"] += 3
        elif opcode in (0x02, 0x03):
            if pc + 4 > len(program):
                raise ValueError("truncated binary operation")
            dst_id, left_id, right_id = program[pc + 1:pc + 4]
            if any(item not in ID_REGISTERS for item in (dst_id, left_id, right_id)):
                raise ValueError("invalid register id")
            dst, left, right = (ID_REGISTERS[item] for item in (dst_id, left_id, right_id))
            if opcode == 0x02:
                registers[dst] = (registers[left] + registers[right]) & 0xFF
            else:
                registers[dst] = registers[left] ^ registers[right]
            state["pc"] += 4
        elif opcode == 0x04:
            if pc + 3 > len(program):
                raise ValueError("truncated store")
            src_id, address = program[pc + 1:pc + 3]
            if src_id not in ID_REGISTERS or address >= MEMORY_SIZE:
                raise ValueError("invalid store operand")
            if address == IO_OUTPUT_PORT:
                state["io_output"].append(registers[ID_REGISTERS[src_id]])
            elif address >= IO_INPUT_PORT:
                raise ValueError("write to read-only or reserved I/O port")
            else:
                memory[address] = registers[ID_REGISTERS[src_id]]
            state["pc"] += 3
        elif opcode == 0x05:
            if pc + 3 > len(program):
                raise ValueError("truncated load")
            dst_id, address = program[pc + 1:pc + 3]
            if dst_id not in ID_REGISTERS or address >= MEMORY_SIZE:
                raise ValueError("invalid load operand")
            if address == IO_INPUT_PORT:
                cursor = state["io_cursor"]
                if cursor >= len(state["io_input"]):
                    raise ValueError("I/O input queue exhausted")
                registers[ID_REGISTERS[dst_id]] = state["io_input"][cursor]
                state["io_cursor"] += 1
            elif address == IO_OUTPUT_PORT:
                raise ValueError("read from write-only I/O port")
            elif address == IO_READY_PORT:
                registers[ID_REGISTERS[dst_id]] = int(state["io_cursor"] < len(state["io_input"]))
            elif address == IO_OUTPUT_COUNT_PORT:
                registers[ID_REGISTERS[dst_id]] = len(state["io_output"]) & 0xFF
            else:
                registers[ID_REGISTERS[dst_id]] = memory[address]
            state["pc"] += 3
        elif opcode == 0x06:
            if pc + 4 > len(program):
                raise ValueError("truncated conditional branch")
            reg_id = program[pc + 1]
            if reg_id not in ID_REGISTERS:
                raise ValueError("invalid branch register")
            target = program[pc + 2] | (program[pc + 3] << 8)
            state["pc"] = target if registers[ID_REGISTERS[reg_id]] == 0 else pc + 4
        elif opcode == 0xFF:
            state["halted"] = True
            state["pc"] += 1
        else:
            raise ValueError(f"unknown bytecode opcode: 0x{opcode:02x}")

        trace.append(copy.deepcopy(state))
    return state, tuple(trace), "halted"


def run_genome_microvm(
    program: Sequence[Instruction] | bytes,
    genome: Any,
    *,
    max_steps: int = 256,
    bytecode: bool = False,
    io_input: Sequence[int] | bytes | None = None,
    capture_observations: bool = False,
) -> VMRun:
    """Execute the microVM using a portable data-only Emulation Genome."""
    from .genome import EmulationGenome, compile_genome

    if not isinstance(genome, EmulationGenome):
        raise EmulationFault("genome must be an EmulationGenome")
    if io_input is not None:
        document = genome.to_dict()
        document["initial_state"]["io_input"] = _normalize_io_input(io_input)
        genome = EmulationGenome.from_dict(document)
    system = compile_genome(genome)
    if bytecode:
        if not isinstance(program, bytes):
            raise EmulationFault("bytecode=True requires a bytes program image")
        return run_bytecode_microvm(program, max_steps=max_steps, system=system, capture_observations=capture_observations)
    if isinstance(program, bytes):
        raise EmulationFault("structured execution requires Instruction objects")
    return run_microvm(program, max_steps=max_steps, system=system, capture_observations=capture_observations)
