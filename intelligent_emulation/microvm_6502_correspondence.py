"""Macro-step correspondence between the 8-bit microVM and a MOS 6502.

This deliberately small compiler maps a declared microVM subset to 6502
instructions. It projects 6502 state only at compiled micro-instruction
boundaries, hiding implementation registers, flags, cycles, stack traffic and
code storage while retaining the microVM register file, RAM, PC and halt state.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Any, Mapping, Sequence

from .correspondence import CorrespondenceReport, GroundCorrespondence, verify_correspondence
from .cpu6502_adapter import (
    build_cpu6502_system, pack_cpu6502_observation, run_cpu6502_program,
)
from .kernel import EmulationFault, EmulatedState
from .microvm import (
    Instruction, _pack_microvm_observation, build_microvm_system,
    reference_run_microvm, run_microvm,
)
from .model import Evidence, FiniteSystemGround, ModelError, TransitionEvidence
from .trace import load_trace_jsonl, trace_to_jsonl


REGISTERS = ("A", "B", "C", "D")
REGISTER_ZP = {name: index for index, name in enumerate(REGISTERS)}
RAM_ZP_BASE = 0x20
MICROVM_RAM_SIZE = 16
DEFAULT_LOAD_ADDRESS = 0x0600


def _register(value: object) -> int:
    if type(value) is not str or value not in REGISTER_ZP:
        raise ModelError(f"unsupported microVM register: {value!r}")
    return REGISTER_ZP[value]


def _byte(value: object, label: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 255:
        raise ModelError(f"{label} must be a byte")
    return value


def _ram_address(value: object) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value < MICROVM_RAM_SIZE:
        raise ModelError(f"microVM RAM address must be in [0, {MICROVM_RAM_SIZE - 1}]")
    return value


def _block_width(instruction: Instruction) -> int:
    widths = {
        "load_imm": 4, "add": 7, "xor": 6,
        "store": 4, "load": 4, "jump_if_zero": 4, "halt": 1,
    }
    if instruction.opcode not in widths:
        raise ModelError(f"6502 compiler does not support {instruction.opcode!r}")
    return widths[instruction.opcode]


def compile_microvm_subset_to_6502(
    instructions: Sequence[Instruction],
    *,
    load_address: int = DEFAULT_LOAD_ADDRESS,
) -> tuple[bytes, dict[int, int]]:
    """Compile a bounded microVM subset and return 6502-PC to microVM-PC map."""
    program = tuple(instructions)
    if not program or program[-1].opcode != "halt":
        raise ModelError("6502 comparison programs must end with halt")
    if any(instruction.opcode == "halt" for instruction in program[:-1]):
        raise ModelError("halt may appear only as the final microVM instruction")
    if isinstance(load_address, bool) or not isinstance(load_address, int):
        raise ModelError("load_address must be an integer")
    if not 0x30 <= load_address <= 0xFFFF:
        raise ModelError("load_address must be outside the reserved zero-page abstraction")

    widths = tuple(_block_width(instruction) for instruction in program)
    offsets: list[int] = []
    cursor = 0
    for width in widths:
        offsets.append(cursor)
        cursor += width
    if load_address + cursor + 1 > 0x10000:
        raise ModelError("compiled program does not fit in 6502 memory")

    blocks: list[bytes] = []
    for index, instruction in enumerate(program):
        args = instruction.arguments
        op = instruction.opcode
        if op == "load_imm":
            blocks.append(bytes((0xA9, _byte(args.get("value"), "load_imm value"),
                                 0x85, _register(args.get("dst")))))
        elif op == "add":
            dst, left, right = (_register(args.get(key)) for key in ("dst", "left", "right"))
            blocks.append(bytes((0x18, 0xA5, left, 0x65, right, 0x85, dst)))
        elif op == "xor":
            dst, left, right = (_register(args.get(key)) for key in ("dst", "left", "right"))
            blocks.append(bytes((0xA5, left, 0x45, right, 0x85, dst)))
        elif op == "store":
            src = _register(args.get("src"))
            address = RAM_ZP_BASE + _ram_address(args.get("address"))
            blocks.append(bytes((0xA5, src, 0x85, address)))
        elif op == "load":
            dst = _register(args.get("dst"))
            address = RAM_ZP_BASE + _ram_address(args.get("address"))
            blocks.append(bytes((0xA5, address, 0x85, dst)))
        elif op == "jump_if_zero":
            reg = _register(args.get("reg"))
            target = args.get("target")
            if isinstance(target, bool) or not isinstance(target, int) or not 0 <= target < len(program):
                raise ModelError("branch target must identify a microVM instruction")
            branch_after = offsets[index] + 4
            displacement = offsets[target] - branch_after
            if not -128 <= displacement <= 127:
                raise ModelError("6502 relative branch target is outside the signed 8-bit range")
            blocks.append(bytes((0xA5, reg, 0xF0, displacement & 0xFF)))
        elif op == "halt":
            blocks.append(bytes((0x00,)))
        else:
            raise ModelError(f"unsupported microVM instruction: {op!r}")

    code = b"".join(blocks)
    if len(code) != cursor:
        raise EmulationFault("6502 compiler block-width accounting failed")
    boundary_map = {
        load_address + offset: index for index, offset in enumerate(offsets)
    }
    # This emulator transfers BRK to the IRQ vector; its default vector is 0.
    # The compiler never writes the vector, so the halted macro-state maps to PC 0.
    boundary_map[0] = len(program)
    return code, boundary_map


def _project_6502_snapshot(
    observation: bytes, pc_to_micro_pc: Mapping[int, int],
) -> dict[str, Any]:
    if len(observation) != 24 + 65536:
        raise EmulationFault("unexpected 6502 observation width")
    pc = int.from_bytes(observation[5:7], "little")
    if pc not in pc_to_micro_pc:
        raise EmulationFault(f"6502 PC {pc:#06x} is not a compiled microVM boundary")
    memory = observation[24:]
    return {
        "registers": {name: memory[REGISTER_ZP[name]] for name in REGISTERS},
        "memory": list(memory[RAM_ZP_BASE:RAM_ZP_BASE + MICROVM_RAM_SIZE]),
        "io_input": [],
        "io_cursor": 0,
        "io_output": [],
        "pc": pc_to_micro_pc[pc],
        "halted": bool(observation[23]),
    }


def _ground_from_macro_snapshots(
    label: str,
    snapshots: Sequence[bytes],
    program: Sequence[Instruction],
    trace_digest: str,
) -> FiniteSystemGround:
    state_ids = tuple(hashlib.sha256(snapshot).hexdigest() for snapshot in snapshots)
    states = tuple(dict.fromkeys(state_ids))
    transitions: dict[tuple[str, str, str], TransitionEvidence] = {}
    complete_rows: set[tuple[str, str]] = set()
    actions: set[str] = set()
    for index in range(len(state_ids) - 1):
        before = _project_micro_pc(snapshots[index])
        if before >= len(program):
            raise EmulationFault("macro trace continues after the program's terminal state")
        action = program[before].opcode
        source, target = state_ids[index], state_ids[index + 1]
        actions.add(action)
        key = (source, action, target)
        transitions.setdefault(
            key, TransitionEvidence(source, action, target, Evidence(supports=True))
        )
        complete_rows.add((source, action))
    return FiniteSystemGround(
        ground_id=f"microvm-{label}-macro-ground",
        revision=trace_digest,
        states=states,
        actions=tuple(sorted(actions)),
        transitions=tuple(transitions.values()),
        observations={"microvm-semantic-state": {state: state for state in states}},
        closed_world=False,
        complete_rows=tuple(sorted(complete_rows)),
    )


def _project_micro_pc(snapshot: bytes) -> int:
    if len(snapshot) < 12:
        raise EmulationFault("microVM semantic observation is truncated")
    return int.from_bytes(snapshot[4:12], "little")


@dataclass(frozen=True, slots=True)
class MicroVM6502Comparison:
    status: str
    correspondence: CorrespondenceReport
    microvm_ground_digest: str
    cpu6502_ground_digest: str
    microvm_trace_digest: str
    cpu6502_trace_digest: str
    microvm_steps: int
    cpu6502_instructions: int
    microvm_reference_checks: int
    macro_reference_checks: int
    shared_states: int
    microvm_only_states: tuple[str, ...]
    cpu6502_only_states: tuple[str, ...]
    row_attestation: str = (
        "Only compiled macro-step rows observed in this fixed program are marked complete; "
        "the projection is not a claim of whole-ISA equivalence."
    )

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema": "intelligent_emulation.microvm-6502-comparison.v1",
            "status": self.status,
            "correspondence": self.correspondence.to_dict(),
            "microvm_ground_digest": self.microvm_ground_digest,
            "cpu6502_ground_digest": self.cpu6502_ground_digest,
            "microvm_trace_digest": self.microvm_trace_digest,
            "cpu6502_trace_digest": self.cpu6502_trace_digest,
            "microvm_steps": self.microvm_steps,
            "cpu6502_instructions": self.cpu6502_instructions,
            "microvm_reference_checks": self.microvm_reference_checks,
            "macro_reference_checks": self.macro_reference_checks,
            "shared_states": self.shared_states,
            "microvm_only_states": list(self.microvm_only_states),
            "cpu6502_only_states": list(self.cpu6502_only_states),
            "row_attestation": self.row_attestation,
        }


def compare_microvm_to_6502(
    instructions: Sequence[Instruction],
    *,
    cpu_program: bytes | None = None,
    max_steps: int = 256,
) -> MicroVM6502Comparison:
    """Compare a microVM program with its compiled 6502 realizer at macro steps."""
    program = tuple(instructions)
    if max_steps <= 0:
        raise ModelError("max_steps must be positive")
    generated, pc_to_micro_pc = compile_microvm_subset_to_6502(program)
    machine_code = generated if cpu_program is None else cpu_program
    if not isinstance(machine_code, bytes):
        raise ModelError("cpu_program must be bytes")

    micro_system = build_microvm_system()
    micro_initial = EmulatedState.initial(micro_system).data
    micro_run = run_microvm(
        program, max_steps=max_steps, system=micro_system, capture_observations=True,
    )
    if micro_run.stop_reason != "halted":
        raise EmulationFault("microVM program did not halt within max_steps")
    _, reference_trace, reference_reason = reference_run_microvm(
        program, max_steps=max_steps,
    )
    if reference_reason != "halted":
        raise EmulationFault("microVM reference interpreter did not halt")

    cpu_system = build_cpu6502_system(machine_code, load_address=DEFAULT_LOAD_ADDRESS)
    cpu_initial = EmulatedState.initial(cpu_system).data
    cpu_run = run_cpu6502_program(
        machine_code, load_address=DEFAULT_LOAD_ADDRESS,
        max_steps=max_steps * 8 + 1, capture_observations=True,
    )
    if cpu_run.stop_reason != "halted":
        raise EmulationFault("6502 realizer did not halt within its expanded step budget")

    micro_bundle = load_trace_jsonl(trace_to_jsonl(micro_run))
    cpu_bundle = load_trace_jsonl(trace_to_jsonl(cpu_run))
    micro_snapshots = (
        _pack_microvm_observation(micro_initial), *micro_run.observations,
    )
    reference_snapshots = tuple(_pack_microvm_observation(state) for state in reference_trace)
    micro_reference_ok = (
        len(reference_snapshots) == len(micro_run.observations)
        and reference_snapshots == micro_run.observations
    )

    cpu_snapshots: list[bytes] = [
        _pack_microvm_observation({
            "registers": {name: 0 for name in REGISTERS},
            "memory": [0] * MICROVM_RAM_SIZE,
            "io_input": [], "io_cursor": 0, "io_output": [],
            "pc": 0, "halted": False,
        })
    ]
    initial_cpu_observation = pack_cpu6502_observation(cpu_initial)
    initial_projected = _project_6502_snapshot(initial_cpu_observation, pc_to_micro_pc)
    cpu_snapshots[0] = _pack_microvm_observation(initial_projected)
    for observation in cpu_run.observations:
        pc = int.from_bytes(observation[5:7], "little")
        if pc in pc_to_micro_pc:
            projected = _project_6502_snapshot(observation, pc_to_micro_pc)
            cpu_snapshots.append(_pack_microvm_observation(projected))

    expected_reference_snapshots = (
        _pack_microvm_observation(micro_initial), *reference_snapshots,
    )
    macro_reference_ok = (
        len(cpu_snapshots) == len(expected_reference_snapshots)
        and tuple(cpu_snapshots) == tuple(expected_reference_snapshots)
    )
    micro_ground = _ground_from_macro_snapshots(
        "reference-microvm", micro_snapshots, program,
        micro_bundle.header["trace_digest"],
    )
    cpu_ground = _ground_from_macro_snapshots(
        "mos6502", cpu_snapshots, program,
        cpu_bundle.header["trace_digest"],
    )

    micro_states, cpu_states = set(micro_ground.states), set(cpu_ground.states)
    shared = micro_states & cpu_states
    if not shared:
        raise EmulationFault("microVM and 6502 projections have no shared semantic states")
    state_pairs = tuple((state, state) for state in sorted(shared))
    scoped_actions: list[tuple[str, str, str, str]] = []
    for state in sorted(shared):
        left = sorted({edge.action for edge in micro_ground.transitions if edge.source == state})
        right = sorted({edge.action for edge in cpu_ground.transitions if edge.source == state})
        for source_action, target_action in zip(left, right):
            scoped_actions.append((state, state, source_action, target_action))

    candidate = GroundCorrespondence(
        micro_ground, cpu_ground, state_pairs,
        source_observer="microvm-semantic-state",
        target_observer="microvm-semantic-state",
        require_total_coverage=micro_states == cpu_states,
        scoped_action_map=tuple(scoped_actions),
    )
    correspondence = verify_correspondence(candidate)
    status = (
        "reference_mismatch"
        if not micro_reference_ok
        else "not_equivalent"
        if not macro_reference_ok or micro_states != cpu_states
        or correspondence.status == "not_equivalent"
        else correspondence.status
    )
    return MicroVM6502Comparison(
        status=status,
        correspondence=correspondence,
        microvm_ground_digest=micro_ground.ground_digest,
        cpu6502_ground_digest=cpu_ground.ground_digest,
        microvm_trace_digest=micro_bundle.header["trace_digest"],
        cpu6502_trace_digest=cpu_bundle.header["trace_digest"],
        microvm_steps=len(micro_run.receipts),
        cpu6502_instructions=len(cpu_run.receipts),
        microvm_reference_checks=len(reference_snapshots),
        macro_reference_checks=len(cpu_snapshots),
        shared_states=len(shared),
        microvm_only_states=tuple(sorted(micro_states - cpu_states)),
        cpu6502_only_states=tuple(sorted(cpu_states - micro_states)),
    )
