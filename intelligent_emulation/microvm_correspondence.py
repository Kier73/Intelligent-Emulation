"""Bounded cross-realizer experiments for the instruction and bytecode microVMs.

The experiment normalizes byte-addressed PCs to instruction ordinals, verifies
both kernel traces against their separately written reference interpreters,
and then constructs two trace-derived Grounds over the shared semantic state
projection. Completeness is asserted only for concrete observed state/opcode
rows in this bounded program experiment; it is not a global ISA proof.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Any, Mapping, Sequence

from .correspondence import CorrespondenceReport, GroundCorrespondence, verify_correspondence
from .kernel import EmulationFault, EmulatedState
from .model import Evidence, FiniteSystemGround, ModelError, TransitionEvidence
from .microvm import (
    Instruction,
    _pack_microvm_observation,
    build_microvm_system,
    decode_instruction,
    encode_instruction,
    reference_run_bytecode_microvm,
    reference_run_microvm,
    run_bytecode_microvm,
    run_microvm,
)
from .trace import load_trace_jsonl, trace_to_jsonl


def _canonical(value: Any) -> bytes:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"),
        ensure_ascii=False, allow_nan=False,
    ).encode("utf-8")


def _sha256(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _encode_with_pc_map(program: Sequence[Instruction]) -> tuple[bytes, dict[int, int]]:
    """Encode instruction-index branches as byte-addressed branch targets."""
    widths = [len(encode_instruction(instruction)) for instruction in program]
    offsets: list[int] = []
    cursor = 0
    for width in widths:
        offsets.append(cursor)
        cursor += width
    pc_map = {offset: index for index, offset in enumerate(offsets)}
    pc_map[cursor] = len(program)

    encoded: list[bytes] = []
    for instruction in program:
        if instruction.opcode == "jump_if_zero":
            args = dict(instruction.arguments)
            target = args.get("target")
            if isinstance(target, bool) or not isinstance(target, int) or not 0 <= target <= len(program):
                raise EmulationFault("instruction branch target must identify an instruction or program end")
            args["target"] = offsets[target] if target < len(program) else cursor
            encoded.append(encode_instruction(Instruction(instruction.opcode, args)))
        else:
            encoded.append(encode_instruction(instruction))
    result = b"".join(encoded)
    if len(result) != cursor:
        raise EmulationFault("bytecode encoding width changed during branch relocation")
    return result, pc_map


def _normalize_snapshot(snapshot: bytes, pc_to_ordinal: Mapping[int, int]) -> bytes:
    if len(snapshot) < 12:
        raise EmulationFault("microVM observation is too short to contain its program counter")
    byte_pc = int.from_bytes(snapshot[4:12], "little")
    if byte_pc not in pc_to_ordinal:
        raise EmulationFault(f"program counter {byte_pc} is not an instruction boundary")
    ordinal = pc_to_ordinal[byte_pc]
    return snapshot[:4] + ordinal.to_bytes(8, "little") + snapshot[12:]


def _ground_from_run(
    *,
    label: str,
    run: Any,
    program: Sequence[Instruction] | bytes,
    initial_state: Mapping[str, Any],
    pc_to_ordinal: Mapping[int, int],
    bytecode: bool,
    trace_root: str,
) -> FiniteSystemGround:
    snapshots = (_pack_microvm_observation(initial_state), *run.observations)
    normalized = tuple(_normalize_snapshot(item, pc_to_ordinal) for item in snapshots)
    state_ids = tuple(_sha256(item) for item in normalized)
    states = tuple(dict.fromkeys(state_ids))
    transitions: dict[tuple[str, str, str], TransitionEvidence] = {}
    complete_rows: set[tuple[str, str]] = set()
    actions: set[str] = set()

    for index, receipt in enumerate(run.receipts):
        raw_pc = int.from_bytes(snapshots[index][4:12], "little")
        if bytecode:
            assert isinstance(program, bytes)
            instruction = decode_instruction(program, raw_pc)
        else:
            assert not isinstance(program, bytes)
            if raw_pc >= len(program):
                raise EmulationFault("instruction realizer trace points beyond its program")
            instruction = program[raw_pc]
        action = instruction.opcode
        source, target = state_ids[index], state_ids[index + 1]
        actions.add(action)
        key = (source, action, target)
        transitions.setdefault(
            key,
            TransitionEvidence(source, action, target, Evidence(supports=True)),
        )
        complete_rows.add((source, action))

    return FiniteSystemGround(
        ground_id=f"microvm-{label}-trace",
        revision=trace_root,
        states=states,
        actions=tuple(sorted(actions)),
        transitions=tuple(transitions.values()),
        observations={"normalized-machine-state": {state: state for state in states}},
        closed_world=False,
        complete_rows=tuple(sorted(complete_rows)),
    )


@dataclass(frozen=True, slots=True)
class MicroVMRealizerComparison:
    status: str
    correspondence: CorrespondenceReport
    instruction_ground_digest: str
    bytecode_ground_digest: str
    instruction_trace_digest: str
    bytecode_trace_digest: str
    instruction_reference_checks: int
    bytecode_reference_checks: int
    shared_states: int
    instruction_only_states: tuple[str, ...]
    bytecode_only_states: tuple[str, ...]
    action_scope_mismatches: tuple[str, ...]
    row_attestation: str = (
        "Observed state/opcode rows were reference-checked for this fixed program; "
        "no claim is made about unobserved states or global ISA completeness."
    )

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema": "intelligent_emulation.microvm-realizer-comparison.v1",
            "status": self.status,
            "correspondence": self.correspondence.to_dict(),
            "instruction_ground_digest": self.instruction_ground_digest,
            "bytecode_ground_digest": self.bytecode_ground_digest,
            "instruction_trace_digest": self.instruction_trace_digest,
            "bytecode_trace_digest": self.bytecode_trace_digest,
            "instruction_reference_checks": self.instruction_reference_checks,
            "bytecode_reference_checks": self.bytecode_reference_checks,
            "shared_states": self.shared_states,
            "instruction_only_states": list(self.instruction_only_states),
            "bytecode_only_states": list(self.bytecode_only_states),
            "action_scope_mismatches": list(self.action_scope_mismatches),
            "row_attestation": self.row_attestation,
        }


def compare_microvm_realizers(
    instructions: Sequence[Instruction],
    *,
    bytecode_program: bytes | None = None,
    io_input: Sequence[int] | bytes = (),
    max_steps: int = 256,
) -> MicroVMRealizerComparison:
    """Compare instruction and bytecode realizers on one finite halted program.

    The bytecode is generated with correct branch-target relocation unless an
    explicit bytecode image is supplied. Each kernel execution is checked
    frame-by-frame against its independent reference interpreter. State
    correspondence is then inferred only from exact equality of normalized
    full-state observations, with byte PCs converted to instruction ordinals.
    """
    program = tuple(instructions)
    if not program:
        raise ModelError("instructions must contain at least one instruction")
    if max_steps < 0:
        raise ModelError("max_steps cannot be negative")
    encoded, byte_pc_map = _encode_with_pc_map(program)
    bytecode = encoded if bytecode_program is None else bytecode_program
    if not isinstance(bytecode, bytes):
        raise ModelError("bytecode_program must be bytes")

    system = build_microvm_system(io_input)
    initial_state = EmulatedState.initial(system).data
    instruction_run = run_microvm(
        program, max_steps=max_steps, system=system, capture_observations=True,
    )
    bytecode_run = run_bytecode_microvm(
        bytecode, max_steps=max_steps, system=system, capture_observations=True,
    )
    if instruction_run.stop_reason != "halted" or bytecode_run.stop_reason != "halted":
        raise EmulationFault(
            "cross-realizer comparison currently requires both executions to halt "
            "within max_steps"
        )

    _, instruction_reference, instruction_reason = reference_run_microvm(
        program, max_steps=max_steps, io_input=io_input,
    )
    _, bytecode_reference, bytecode_reason = reference_run_bytecode_microvm(
        bytecode, max_steps=max_steps, io_input=io_input,
    )
    if instruction_reason != "halted" or bytecode_reason != "halted":
        raise EmulationFault("reference interpreters did not reach the halted state")
    instruction_checks = tuple(
        _pack_microvm_observation(state) == observation
        for state, observation in zip(instruction_reference, instruction_run.observations)
    )
    bytecode_checks = tuple(
        _pack_microvm_observation(state) == observation
        for state, observation in zip(bytecode_reference, bytecode_run.observations)
    )
    instruction_reference_ok = (
        len(instruction_checks) == len(instruction_run.receipts)
        and all(instruction_checks)
    )
    bytecode_reference_ok = (
        len(bytecode_checks) == len(bytecode_run.receipts)
        and all(bytecode_checks)
    )

    instruction_bundle = load_trace_jsonl(trace_to_jsonl(instruction_run))
    bytecode_bundle = load_trace_jsonl(trace_to_jsonl(bytecode_run))
    instruction_ground = _ground_from_run(
        label="instruction", run=instruction_run, program=program,
        initial_state=initial_state,
        pc_to_ordinal={index: index for index in range(len(program) + 1)},
        bytecode=False, trace_root=instruction_bundle.header["trace_digest"],
    )
    bytecode_ground = _ground_from_run(
        label="bytecode", run=bytecode_run, program=bytecode,
        initial_state=initial_state, pc_to_ordinal=byte_pc_map,
        bytecode=True, trace_root=bytecode_bundle.header["trace_digest"],
    )

    instruction_states = set(instruction_ground.states)
    bytecode_states = set(bytecode_ground.states)
    shared = instruction_states & bytecode_states
    state_pairs = tuple((state, state) for state in sorted(shared))
    if not state_pairs:
        raise EmulationFault("the two realizers have no shared normalized machine states")

    scoped_actions: list[tuple[str, str, str, str]] = []
    action_mismatches: list[str] = []
    for state in sorted(shared):
        left_actions = sorted({
            edge.action for edge in instruction_ground.transitions if edge.source == state
        })
        right_actions = sorted({
            edge.action for edge in bytecode_ground.transitions if edge.source == state
        })
        if len(left_actions) != len(right_actions):
            action_mismatches.append(
                f"{state}: instruction actions {left_actions!r} vs bytecode actions {right_actions!r}"
            )
            continue
        scoped_actions.extend(
            (state, state, left_action, right_action)
            for left_action, right_action in zip(left_actions, right_actions)
        )

    candidate = GroundCorrespondence(
        instruction_ground, bytecode_ground, state_pairs,
        source_observer="normalized-machine-state",
        target_observer="normalized-machine-state",
        require_total_coverage=instruction_states == bytecode_states,
        scoped_action_map=tuple(scoped_actions),
    )
    correspondence = verify_correspondence(candidate)

    if not instruction_reference_ok or not bytecode_reference_ok:
        status = "reference_mismatch"
    elif action_mismatches or instruction_states != bytecode_states:
        status = "not_equivalent"
    else:
        status = correspondence.status

    return MicroVMRealizerComparison(
        status=status,
        correspondence=correspondence,
        instruction_ground_digest=instruction_ground.ground_digest,
        bytecode_ground_digest=bytecode_ground.ground_digest,
        instruction_trace_digest=instruction_bundle.header["trace_digest"],
        bytecode_trace_digest=bytecode_bundle.header["trace_digest"],
        instruction_reference_checks=len(instruction_checks),
        bytecode_reference_checks=len(bytecode_checks),
        shared_states=len(shared),
        instruction_only_states=tuple(sorted(instruction_states - bytecode_states)),
        bytecode_only_states=tuple(sorted(bytecode_states - instruction_states)),
        action_scope_mismatches=tuple(action_mismatches),
    )
